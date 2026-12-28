# -*- coding: utf-8 -*-
"""运行时 DB 自动更新（读取 GitHub Releases 的 db-* 产物）。

- 公开产物来自 GitHub Releases（manifest.json + fgo.db）；
- 只写 GsCore 数据目录里的运行时 DB，不修改仓库里的 bootstrap 库；
- 下载后校验 sha256 / size / schema / SQLite integrity / manifest 里的表行数；
- 原子替换并保留 fgo.db.prev，失败/不兼容都保留旧库；
- 其他 GsCore 机器人主人不需要任何操作。

调度（与每日 20:00 的数据发布对齐，见 docs/modules/wiki-data.md）：
- 启动时强制检查一次；
- 每天 20:00–20:40（Asia/Shanghai）发布窗口内每 5 分钟检查一次；
- 窗口外每小时兜底一次（覆盖延迟发布 / 失败修复重跑 / 手工发布）；
- 失败按 10 / 20 / 30 分钟退避重试，成功或已是最新则清零；
- 检查只取 manifest.json 比对 sha256，变化才下载 fgo.db；GitHub API 走 ETag 条件请求。
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import db, store
from .db_version import DB_SCHEMA_VERSION

REPO = "karl2829/FgoUID"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
TAG_PREFIX = "db-"
MAX_DB_BYTES = 128 * 1024 * 1024
STATE = "db_update.json"
UA = {"User-Agent": "FGOUID/0.1 (db-update)"}

# 每日数据发布在 20:00（Asia/Shanghai）由 daily_sync 触发；插件据此安排检查节奏。
_CST = timezone(timedelta(hours=8))
WINDOW_HOUR = 20
WINDOW_MINUTE_END = 40
WINDOW_INTERVAL = 5 * 60          # 发布窗口内每 5 分钟
FALLBACK_INTERVAL = 60 * 60       # 窗口外每小时兜底
RETRY_DELAYS = (10 * 60, 20 * 60, 30 * 60)   # 失败退避：10 / 20 / 30 分钟

_LOCK = threading.Lock()
logger = logging.getLogger(__name__)


def _in_publish_window(now: float) -> bool:
    local = datetime.fromtimestamp(now, _CST)
    return local.hour == WINDOW_HOUR and local.minute < WINDOW_MINUTE_END


def check_delay(now: float, state: dict) -> int:
    """距上次检查至少多久后允许再次检查（秒）。

    失败优先走退避（10/20/30 分钟封顶）；否则发布窗口内 5 分钟、窗口外 1 小时。
    """
    failures = int(state.get("consecutive_failures") or 0)
    if failures > 0:
        return RETRY_DELAYS[min(failures, len(RETRY_DELAYS)) - 1]
    if _in_publish_window(now):
        return WINDOW_INTERVAL
    return FALLBACK_INTERVAL


def _http_get(url: str, *, timeout: int = 30, max_bytes: int = MAX_DB_BYTES,
              etag: str = "") -> tuple[int, str, bytes]:
    """GET 并支持 If-None-Match；304 返回空 body（不算 API 配额）。"""
    headers = dict(UA)
    if etag:
        headers["If-None-Match"] = etag
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError("下载内容超过大小上限")
            status = int(getattr(r, "status", 200) or 200)
            return status, (r.headers.get("ETag") or ""), data
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, etag, b""
        raise


def _get_bytes(url: str, timeout: int = 30, max_bytes: int = MAX_DB_BYTES) -> bytes:
    _, _, data = _http_get(url, timeout=timeout, max_bytes=max_bytes)
    return data


def _get_json(url: str, timeout: int = 30):
    return json.loads(_get_bytes(url, timeout=timeout, max_bytes=2 * 1024 * 1024))


def _latest_asset_urls(etag: str = "") -> tuple[str, str, str, bool]:
    """返回最新公开 DB Release 的 (manifest url, db url, 新 ETag, 是否 304)。

    优先用 Releases API 只筛选 db-*，避免以后代码 Release 抢走 latest；
    API 304 时返回空 URL 且 not_modified=True（由调用方复用缓存的资产地址）；
    API 限流/网络失败时退回 releases/latest/download 固定地址兜底。
    """
    try:
        status, new_etag, raw = _http_get(
            RELEASES_API, timeout=30, max_bytes=2 * 1024 * 1024, etag=etag)
        if status == 304:
            return "", "", etag, True
        releases = json.loads(raw)
        if isinstance(releases, list):
            for rel in releases:
                if not isinstance(rel, dict) or rel.get("draft"):
                    continue
                tag = str(rel.get("tag_name") or "")
                if not tag.startswith(TAG_PREFIX):
                    continue
                assets = {str(a.get("name") or ""): a for a in (rel.get("assets") or [])
                          if isinstance(a, dict)}
                man = assets.get("manifest.json") or {}
                db_asset = assets.get("fgo.db") or {}
                murl = str(man.get("browser_download_url") or "")
                durl = str(db_asset.get("browser_download_url") or "")
                if murl and durl:
                    return murl, durl, new_etag, False
        base = f"https://github.com/{REPO}/releases/latest/download"
        return base + "/manifest.json", base + "/fgo.db", new_etag, False
    except Exception:
        base = f"https://github.com/{REPO}/releases/latest/download"
        return base + "/manifest.json", base + "/fgo.db", etag, False


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_manifest(manifest: dict) -> dict:
    """校验 manifest 结构并返回规范化结果；schema 不兼容时抛出 ValueError。"""
    if not isinstance(manifest, dict):
        raise ValueError("manifest 格式异常")
    version = str(manifest.get("db_version") or "").strip()
    schema = int(manifest.get("schema_version") or 0)
    sha = str(manifest.get("sha256") or "").strip().lower()
    size = int(manifest.get("size") or 0)
    if not version:
        raise ValueError("manifest 缺少 db_version")
    if schema != DB_SCHEMA_VERSION:
        raise ValueError(
            f"DB schema={schema} 与当前插件支持版本 {DB_SCHEMA_VERSION} 不兼容")
    if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("manifest sha256 格式异常")
    if not (0 < size <= MAX_DB_BYTES):
        raise ValueError("manifest size 异常")
    return {"db_version": version, "schema_version": schema,
            "sha256": sha, "size": size,
            "counts": manifest.get("counts") if isinstance(manifest.get("counts"), dict) else {}}


def _verify_db(path: Path, manifest: dict) -> None:
    if path.stat().st_size != int(manifest["size"]):
        raise ValueError("DB 文件大小与 manifest 不一致")
    if _sha256_file(path) != manifest["sha256"]:
        raise ValueError("DB sha256 与 manifest 不一致")
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        ok = con.execute("PRAGMA integrity_check").fetchone()
        if not ok or str(ok[0]).lower() != "ok":
            raise ValueError(f"SQLite integrity_check 失败：{ok}")
        user_ver = int(con.execute("PRAGMA user_version").fetchone()[0] or 0)
        if user_ver != int(manifest["schema_version"]):
            raise ValueError(f"DB user_version={user_ver} 与 manifest schema 不一致")
        for table, expected in (manifest.get("counts") or {}).items():
            try:
                n = int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            except sqlite3.Error as e:
                raise ValueError(f"DB 缺少表 {table}：{e}") from e
            if n != int(expected):
                raise ValueError(f"表 {table} 行数 {n} 与 manifest {expected} 不一致")
    finally:
        con.close()


def _read_state(state_path: Path) -> dict:
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_state(state_path: Path, state: dict) -> None:
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = state_path.with_suffix(state_path.suffix + ".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, state_path)
    except Exception:
        pass


def _download_db(url: str, dest: Path, max_bytes: int = MAX_DB_BYTES,
                 timeout: int = 120) -> None:
    req = urllib.request.Request(url, headers=UA)
    dest.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(1024 * 1024)
            if not chunk:
                break
            n += len(chunk)
            if n > max_bytes:
                raise ValueError("下载 DB 超过大小上限")
            f.write(chunk)


def _install(runtime: Path, manifest: dict, db_url: str) -> dict:
    tmp = runtime.with_name(runtime.name + ".download")
    prev = runtime.with_name(runtime.name + ".prev")
    try:
        _download_db(db_url, tmp)
        _verify_db(tmp, manifest)
        if runtime.is_file():
            try:
                prev_tmp = prev.with_name(prev.name + ".tmp")
                with open(runtime, "rb") as f:
                    prev_tmp.write_bytes(f.read())
                os.replace(prev_tmp, prev)
            except Exception:
                pass
        os.replace(tmp, runtime)
        return {"updated": True, "db_version": manifest["db_version"],
                "sha256": manifest["sha256"]}
    finally:
        tmp.unlink(missing_ok=True)


def check_and_update(*, force: bool = False,
                     runtime_path: Path | None = None,
                     state_path: Path | None = None,
                     interval: int | None = None,
                     now: float | None = None) -> dict:
    """检查并安装最新运行时 DB；任何失败都保留当前 DB。"""
    runtime = runtime_path if runtime_path is not None else db.RUNTIME_DB_PATH
    if runtime is None:
        return {"updated": False, "skipped": "no runtime db path"}
    state_file = state_path if state_path is not None else store.file(STATE)
    if not _LOCK.acquire(blocking=False):
        return {"updated": False, "skipped": "another update in progress"}
    try:
        now = time.time() if now is None else float(now)
        state = _read_state(state_file)
        last = float(state.get("last_check") or 0)
        delay = int(interval) if interval is not None else check_delay(now, state)
        if not force and last and now - last < delay:
            return {"updated": False, "skipped": "cooldown"}
        try:
            etag = str(state.get("releases_etag") or "")
            manifest_url, db_url, new_etag, not_modified = _latest_asset_urls(etag)
            if not_modified:
                cached = state.get("latest_assets") or {}
                manifest_url = str(cached.get("manifest_url") or "")
                db_url = str(cached.get("db_url") or "")
                if not manifest_url or not db_url:
                    manifest_url, db_url, new_etag, _ = _latest_asset_urls("")
            raw = _get_json(manifest_url)
            manifest = validate_manifest(raw)
            state["last_check"] = now
            if new_etag:
                state["releases_etag"] = new_etag
            state["latest_assets"] = {"manifest_url": manifest_url, "db_url": db_url}
            if runtime.is_file() and _sha256_file(runtime) == manifest["sha256"]:
                state["installed_version"] = manifest["db_version"]
                state["installed_sha256"] = manifest["sha256"]
                state.pop("last_error", None)
                state["consecutive_failures"] = 0
                state["updated_at"] = state.get("updated_at") or now
                _write_state(state_file, state)
                return {"updated": False, "up_to_date": True,
                        "db_version": manifest["db_version"]}
            result = _install(runtime, manifest, db_url)
            state.update({
                "installed_version": manifest["db_version"],
                "installed_sha256": manifest["sha256"],
                "updated_at": now,
                "last_check": now,
                "consecutive_failures": 0,
            })
            state.pop("last_error", None)
            _write_state(state_file, state)
            return result
        except Exception as e:  # noqa: BLE001
            state["last_check"] = now
            state["consecutive_failures"] = int(state.get("consecutive_failures") or 0) + 1
            state["last_error"] = str(e)[:300]
            _write_state(state_file, state)
            logger.warning(f"[FGOUID] 运行时 DB 自动更新跳过：{e}")
            return {"updated": False, "error": str(e)}
    finally:
        _LOCK.release()

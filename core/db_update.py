# -*- coding: utf-8 -*-
"""运行时 DB 自动更新（读取 GitHub Releases 的 db-* 产物）。

- 公开产物来自 GitHub Releases（manifest.json + fgo.db）；
- 只写 GsCore 数据目录里的运行时 DB，不修改仓库里的 bootstrap 库；
- 下载后校验 sha256 / size / schema / SQLite integrity / manifest 里的表行数；
- 原子替换并保留 fgo.db.prev，失败/不兼容都保留旧库；
- 其他 GsCore 机器人主人不需要任何操作。
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path

from . import db, store
from .db_version import DB_SCHEMA_VERSION

REPO = "karl2829/FgoUID"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
TAG_PREFIX = "db-"
CHECK_INTERVAL = 6 * 3600
MAX_DB_BYTES = 128 * 1024 * 1024
STATE = "db_update.json"
UA = {"User-Agent": "FGOUID/0.1 (db-update)"}

_LOCK = threading.Lock()
logger = logging.getLogger(__name__)


def _get_bytes(url: str, timeout: int = 30, max_bytes: int = MAX_DB_BYTES) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("下载内容超过大小上限")
    return data


def _get_json(url: str, timeout: int = 30):
    return json.loads(_get_bytes(url, timeout=timeout, max_bytes=2 * 1024 * 1024))


def _latest_asset_urls() -> tuple[str, str]:
    """返回最新公开 DB Release 的 (manifest.json URL, fgo.db URL)。

    优先用 Releases API 只筛选 db-*，避免以后代码 Release 抢走 latest；
    API 限流/网络失败时退回 releases/latest/download 固定地址兜底。
    """
    try:
        releases = _get_json(RELEASES_API)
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
                    return murl, durl
    except Exception:
        pass
    base = f"https://github.com/{REPO}/releases/latest/download"
    return base + "/manifest.json", base + "/fgo.db"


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
        if user_ver and user_ver != int(manifest["schema_version"]):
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
                     interval: int = CHECK_INTERVAL) -> dict:
    """检查并安装最新运行时 DB；任何失败都保留当前 DB。"""
    runtime = runtime_path if runtime_path is not None else db.RUNTIME_DB_PATH
    if runtime is None:
        return {"updated": False, "skipped": "no runtime db path"}
    state_file = state_path if state_path is not None else store.file(STATE)
    if not _LOCK.acquire(blocking=False):
        return {"updated": False, "skipped": "another update in progress"}
    try:
        state = _read_state(state_file)
        now = time.time()
        last = float(state.get("last_check") or 0)
        if not force and last and now - last < interval:
            return {"updated": False, "skipped": "cooldown"}
        state["last_check"] = now
        try:
            manifest_url, db_url = _latest_asset_urls()
            raw = _get_json(manifest_url)
            manifest = validate_manifest(raw)
            if runtime.is_file() and _sha256_file(runtime) == manifest["sha256"]:
                state["installed_version"] = manifest["db_version"]
                state["installed_sha256"] = manifest["sha256"]
                state.pop("last_error", None)
                state["updated_at"] = state.get("updated_at") or now
                _write_state(state_file, state)
                return {"updated": False, "up_to_date": True,
                        "db_version": manifest["db_version"]}
            result = _install(runtime, manifest, db_url)
            state.update({
                "installed_version": manifest["db_version"],
                "installed_sha256": manifest["sha256"],
                "updated_at": now,
            })
            state.pop("last_error", None)
            _write_state(state_file, state)
            return result
        except Exception as e:  # noqa: BLE001
            state["last_error"] = str(e)[:300]
            _write_state(state_file, state)
            logger.warning(f"[FGOUID] 运行时 DB 自动更新跳过：{e}")
            return {"updated": False, "error": str(e)}
    finally:
        _LOCK.release()

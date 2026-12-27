#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把生成好的 fgo.db 发布为 GitHub Release 产物并更新线上运行时 DB。

设计目标：
  * FGOUID master 不再提交 data/fgo.db 的每日版本（仓库只保留冻结 bootstrap）；
  * Release 资产：manifest.json + fgo.db；
  * 服务器运行时 DB 放到 GsCore 数据目录（/gsuid_core/data/FGOUID/fgo.db），
    校验 sha256 / schema / integrity / 表行数后原子替换，保留 fgo.db.prev；
  * token 从 ~/.config/fgouid/github_token 读取，永不打印。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.db_version import DB_SCHEMA_VERSION  # noqa: E402

REPO = "karl2829/FgoUID"
TAG_PREFIX = "db-"
API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
TOKEN_PATH = Path.home() / ".config" / "fgouid" / "github_token"
SSH_KEY = Path.home() / ".ssh" / "id_ed25519_gscore"
CONTAINER = os.environ.get("FGOUID_CONTAINER") or "ng-gscore"
RUNTIME_DB = "/gsuid_core/data/FGOUID/fgo.db"
MAX_DB_BYTES = 128 * 1024 * 1024

# 这些表是关键内容：发布前与上一版对比，异常下降直接拒绝
CRITICAL_TABLES = (
    "servant_entities", "servant_card_entities", "craft_essences",
    "item_names", "bond_ce", "quest_names", "servant_materials",
    "material_drop_quests", "gacha_names",
)
COUNTS_TABLES = CRITICAL_TABLES


class ReleaseError(RuntimeError):
    pass


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def db_count(con: sqlite3.Connection, table: str) -> int:
    try:
        return int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    except sqlite3.Error as e:
        raise ReleaseError(f"DB 缺少表 {table}：{e}") from e


def db_counts(path: Path, tables=COUNTS_TABLES) -> dict[str, int]:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return {t: db_count(con, t) for t in tables}
    finally:
        con.close()


def check_integrity(path: Path) -> None:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        row = con.execute("PRAGMA integrity_check").fetchone()
        if not row or str(row[0]).lower() != "ok":
            raise ReleaseError(f"SQLite integrity_check 失败：{row}")
    finally:
        con.close()


def stamp_schema(path: Path) -> None:
    """把当前 DB 的 PRAGMA user_version 写成插件支持的 schema 版本。"""
    con = sqlite3.connect(str(path))
    try:
        con.execute(f"PRAGMA user_version = {int(DB_SCHEMA_VERSION)}")
        con.commit()
    finally:
        con.close()


def compare_counts(prev: Path, new: Path, max_drop: float = 0.2) -> dict[str, tuple[int, int]]:
    """对比上一版与新版关键表行数；单表异常下降超过 max_drop 抛错。"""
    if not prev.is_file():
        return {}
    a, b = db_counts(prev), db_counts(new)
    diffs: dict[str, tuple[int, int]] = {}
    for table, old in a.items():
        new_n = b.get(table, 0)
        diffs[table] = (old, new_n)
        if old > 0 and new_n < old * (1.0 - max_drop):
            raise ReleaseError(
                f"关键表 {table} 行数异常下降：{old} → {new_n}")
    return diffs


def make_manifest(db_path: Path, *, version: str, wiki_commit: str = "",
                  fgouid_commit: str = "", counts: dict[str, int] | None = None) -> dict:
    size = db_path.stat().st_size
    if not (0 < size <= MAX_DB_BYTES):
        raise ReleaseError(f"DB 大小异常：{size}")
    return {
        "db_version": version,
        "schema_version": int(DB_SCHEMA_VERSION),
        "sha256": file_sha256(db_path),
        "size": int(size),
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source_wiki_commit": wiki_commit,
        "source_fgouid_commit": fgouid_commit,
        "counts": counts if counts is not None else db_counts(db_path),
    }


def validate_release_db(db_path: Path, manifest: dict) -> None:
    if db_path.stat().st_size != int(manifest.get("size") or 0):
        raise ReleaseError("发布 DB 大小与 manifest 不一致")
    if file_sha256(db_path) != str(manifest.get("sha256") or ""):
        raise ReleaseError("发布 DB sha256 与 manifest 不一致")
    if int(manifest.get("schema_version") or 0) != int(DB_SCHEMA_VERSION):
        raise ReleaseError("发布 manifest schema 与当前代码不一致")
    check_integrity(db_path)
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        uv = int(con.execute("PRAGMA user_version").fetchone()[0] or 0)
        if uv != int(DB_SCHEMA_VERSION):
            raise ReleaseError(f"DB user_version={uv}，应为 {DB_SCHEMA_VERSION}")
    finally:
        con.close()
    counts = manifest.get("counts") or {}
    actual = db_counts(db_path)
    for table, expected in counts.items():
        if actual.get(table) != int(expected):
            raise ReleaseError(f"表 {table} 行数与 manifest 不一致")


# ---------------------------------------------------------------------------
# GitHub Releases
# ---------------------------------------------------------------------------

def _token() -> str:
    p = TOKEN_PATH
    try:
        tok = p.read_text(encoding="utf-8").strip()
    except OSError as e:
        raise ReleaseError(f"缺少 GitHub token：{p}（{e}）") from e
    if not tok:
        raise ReleaseError(f"GitHub token 为空：{p}")
    return tok


def _api(method: str, path: str, *, body: dict | None = None,
         data: bytes | None = None, content_type: str | None = None,
         base: str = API, timeout: int = 180) -> tuple[int, dict | list | None]:
    url = path if path.startswith("http") else base + path
    headers = {
        "Authorization": "Bearer " + _token(),
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "FGOUID-db-release",
    }
    payload = data
    if body is not None:
        payload = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=payload, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            parsed = json.loads(raw.decode("utf-8")) if raw else None
            return r.status, parsed
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw) if raw else None
        except Exception:
            parsed = raw[:300]
        msg = parsed.get("message") if isinstance(parsed, dict) else parsed
        raise ReleaseError(f"GitHub API {method} {path} 失败：{e.code} {msg}") from e


def _delete_release(rel: dict) -> None:
    rid = rel.get("id")
    if rid:
        try:
            _api("DELETE", f"/repos/{REPO}/releases/{rid}")
        except ReleaseError:
            pass
    tag = str(rel.get("tag_name") or "")
    if tag:
        _delete_tag(tag)


def _delete_tag(tag: str) -> None:
    try:
        _api("DELETE", f"/repos/{REPO}/git/refs/tags/{urllib.parse.quote(tag, safe='')}")
    except ReleaseError:
        pass


def _existing_release(tag: str) -> dict | None:
    try:
        _, rel = _api("GET", f"/repos/{REPO}/releases/tags/{urllib.parse.quote(tag, safe='')}")
        return rel if isinstance(rel, dict) else None
    except ReleaseError as e:
        if "404" in str(e):
            return None
        raise


def _prune_releases(keep: int) -> None:
    _, rels = _api("GET", f"/repos/{REPO}/releases?per_page=100")
    if not isinstance(rels, list):
        return
    db_rels = [r for r in rels
               if isinstance(r, dict) and not r.get("draft")
               and str(r.get("tag_name") or "").startswith(TAG_PREFIX)]
    db_rels.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    for rel in db_rels[max(1, int(keep)):]:
        _delete_release(rel)


def publish_release(db_path: Path, manifest: dict, *, keep: int = 7,
                    body_extra: str = "") -> dict:
    """创建（或替换同日）db-YYYYMMDD Release 并上传 manifest.json + fgo.db。"""
    validate_release_db(db_path, manifest)
    version = str(manifest.get("db_version") or "")
    tag = TAG_PREFIX + version
    old = _existing_release(tag)
    if old:
        _delete_release(old)
    _delete_tag(tag)

    commit = str(manifest.get("source_fgouid_commit") or "master")
    body = (f"FGOUID 数据库产物\n\n"
            f"- db_version: {version}\n"
            f"- schema_version: {manifest.get('schema_version')}\n"
            f"- sha256: {manifest.get('sha256')}\n"
            f"- size: {manifest.get('size')}\n"
            f"- source_wiki_commit: {manifest.get('source_wiki_commit') or '-'}\n"
            f"- source_fgouid_commit: {manifest.get('source_fgouid_commit') or '-'}\n")
    if body_extra:
        body += "\n" + body_extra
    _, rel = _api("POST", f"/repos/{REPO}/releases", body={
        "tag_name": tag,
        "target_commitish": commit,
        "name": f"数据库 {version}",
        "body": body,
        "draft": False,
        "prerelease": False,
    })
    if not isinstance(rel, dict) or not rel.get("id"):
        raise ReleaseError("GitHub Release 创建响应异常")
    rid = rel["id"]
    try:
        mbytes = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
        _api("POST", f"/repos/{REPO}/releases/{rid}/assets?name=manifest.json",
             data=mbytes, content_type="application/json", base=UPLOADS)
        _api("POST", f"/repos/{REPO}/releases/{rid}/assets?name=fgo.db",
             data=db_path.read_bytes(), content_type="application/octet-stream",
             base=UPLOADS)
    except Exception:
        try:
            _api("DELETE", f"/repos/{REPO}/releases/{rid}")
        except Exception:
            pass
        _delete_tag(tag)
        raise
    try:
        _prune_releases(keep)
    except Exception as e:  # 清理失败不应让已成功的发布变失败
        print(f"警告：旧 DB Release 清理失败：{e}", file=sys.stderr)
    return {"id": rid, "tag": tag, "version": version}


# ---------------------------------------------------------------------------
# 服务器运行时 DB
# ---------------------------------------------------------------------------

def _ssh(server: str, remote_cmd: str, *, input_bytes: bytes | None = None,
         timeout: int = 300) -> subprocess.CompletedProcess:
    cmd = ["ssh", "-i", str(SSH_KEY), "-o", "BatchMode=yes",
           "-o", "ConnectTimeout=15", server, remote_cmd]
    return subprocess.run(cmd, input=input_bytes, capture_output=True, timeout=timeout)


def server_schema_version(server: str, container: str = CONTAINER) -> int:
    """读取线上插件代码支持的 DB_SCHEMA_VERSION；读不到则报错。"""
    script = (
        "import sys\n"
        "sys.path.insert(0, '/gsuid_core/gsuid_core/plugins/FGOUID')\n"
        "from core.db import DB_SCHEMA_VERSION\n"
        "print(DB_SCHEMA_VERSION)\n"
    ).encode("utf-8")
    r = _ssh(server, f"docker exec -i {shlex.quote(container)} python3 -",
             input_bytes=script, timeout=60)
    if r.returncode != 0:
        raise ReleaseError(
            f"读取线上 DB_SCHEMA_VERSION 失败：{(r.stderr or r.stdout).decode('utf-8', 'replace')[-300:]}")
    lines = [ln.strip() for ln in r.stdout.decode("utf-8", "replace").splitlines() if ln.strip()]
    if not lines or not lines[-1].isdigit():
        raise ReleaseError("线上 DB_SCHEMA_VERSION 输出异常")
    return int(lines[-1])


def check_server_schema(server: str, expected: int, container: str = CONTAINER) -> None:
    actual = server_schema_version(server, container)
    if int(actual) != int(expected):
        raise ReleaseError(
            f"线上插件 DB_SCHEMA_VERSION={actual} 与产物 schema={expected} 不一致；请先部署插件代码")


def server_update_db(server: str, db_path: Path, manifest: dict,
                     container: str = CONTAINER) -> None:
    """上传 DB 到容器临时文件，校验后原子替换运行时 DB；失败自动恢复上一版。"""
    data = db_path.read_bytes()
    up_cmd = (f"docker exec -i {shlex.quote(container)} sh -c "
              f"'cat > /gsuid_core/data/FGOUID/fgo.db.upload'")
    r = _ssh(server, up_cmd, input_bytes=data, timeout=300)
    if r.returncode != 0:
        raise ReleaseError(
            f"上传运行时 DB 失败：{(r.stderr or r.stdout).decode('utf-8', 'replace')[-300:]}")
    counts = manifest.get("counts") or {}
    script = f"""import hashlib, os, pathlib, shutil, sqlite3, sys
up = pathlib.Path('/gsuid_core/data/FGOUID/fgo.db.upload')
dst = pathlib.Path('/gsuid_core/data/FGOUID/fgo.db')
prev = pathlib.Path('/gsuid_core/data/FGOUID/fgo.db.prev')
expected_sha = {manifest.get('sha256')!r}
expected_size = {int(manifest.get('size') or 0)!r}
expected_schema = {int(manifest.get('schema_version') or 0)!r}
counts = {json.dumps(counts, ensure_ascii=False)}
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()
def verify(p):
    if not p.is_file() or p.stat().st_size != expected_size:
        raise ValueError('size mismatch')
    if sha(p) != expected_sha:
        raise ValueError('sha mismatch')
    con = sqlite3.connect(f'file:{{p}}?mode=ro', uri=True)
    try:
        if str(con.execute('PRAGMA integrity_check').fetchone()[0]).lower() != 'ok':
            raise ValueError('integrity_check failed')
        uv = int(con.execute('PRAGMA user_version').fetchone()[0] or 0)
        if uv != expected_schema:
            raise ValueError(f'user_version={{uv}} expected={{expected_schema}}')
        for t, n in counts.items():
            got = int(con.execute(f'SELECT COUNT(*) FROM {{t}}').fetchone()[0])
            if got != int(n):
                raise ValueError(f'table {{t}} count {{got}} != {{n}}')
    finally:
        con.close()
old_exists = dst.exists()
replaced = False
try:
    verify(up)
    if old_exists:
        tmp = dst.with_name('fgo.db.prev.tmp')
        shutil.copy2(dst, tmp)
        os.replace(tmp, prev)
    os.replace(up, dst)
    replaced = True
    try:
        os.chmod(dst, 0o644)
    except OSError:
        pass
    verify(dst)
    print('OK')
except Exception as e:
    try:
        if replaced and old_exists and prev.exists():
            tmp = dst.with_name('fgo.db.restore.tmp')
            shutil.copy2(prev, tmp)
            os.replace(tmp, dst)
        elif replaced:
            dst.unlink(missing_ok=True)
        up.unlink(missing_ok=True)
    except Exception:
        pass
    print('ERROR:', repr(e), file=sys.stderr)
    raise
"""
    r = _ssh(server, f"docker exec -i {shlex.quote(container)} python3 -",
             input_bytes=script.encode("utf-8"), timeout=300)
    if r.returncode != 0 or "OK" not in r.stdout.decode("utf-8", "replace"):
        raise ReleaseError(
            f"运行时 DB 替换/校验失败：{(r.stderr or r.stdout).decode('utf-8', 'replace')[-400:]}")


# ---------------------------------------------------------------------------
# CLI（手动补发/调试；日常由 daily_sync.py 调用）
# ---------------------------------------------------------------------------

def _main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="发布已构建的 fgo.db 为 Release 产物")
    ap.add_argument("--db", default=str(ROOT / "data" / "fgo.db"))
    ap.add_argument("--version", default="")
    ap.add_argument("--server", default="")
    ap.add_argument("--keep", type=int, default=7)
    ap.add_argument("--no-release", action="store_true")
    ap.add_argument("--no-server", action="store_true")
    ap.add_argument("--stamp", action="store_true", help="允许直接写入 --db 的 user_version")
    a = ap.parse_args(argv)
    db_path = Path(a.db).expanduser().resolve()
    version = a.version or time.strftime("%Y%m%d")
    tmp = None
    try:
        if not a.stamp:
            tmp = Path(tempfile.mkdtemp(prefix="fgouid-release-")) / "fgo.db"
            shutil.copy2(db_path, tmp)
            db_path = tmp
        stamp_schema(db_path)
        check_integrity(db_path)
        manifest = make_manifest(db_path, version=version)
        print("manifest:", json.dumps({k: manifest[k] for k in ("db_version", "schema_version", "sha256", "size")}, ensure_ascii=False))
        if not a.no_release:
            rel = publish_release(db_path, manifest, keep=a.keep)
            print("release:", rel["tag"], "id=", rel["id"])
        if a.server and not a.no_server:
            check_server_schema(a.server, int(manifest["schema_version"]))
            server_update_db(a.server, db_path, manifest)
            print("server runtime DB updated")
        return 0
    except Exception as e:  # noqa: BLE001
        print(f"发布失败：{e}", file=sys.stderr)
        return 1
    finally:
        if tmp is not None:
            shutil.rmtree(tmp.parent, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))

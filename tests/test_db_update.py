# -*- coding: utf-8 -*-
"""运行时 DB 自动更新：校验、替换、失败保留旧库。"""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

from core import db_update
from core.db_version import DB_SCHEMA_VERSION


def _make_db(path: Path, n: int = 1) -> bytes:
    con = sqlite3.connect(str(path))
    try:
        con.execute("CREATE TABLE t (x INTEGER)")
        con.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(n)])
        con.execute(f"PRAGMA user_version = {DB_SCHEMA_VERSION}")
        con.commit()
    finally:
        con.close()
    return path.read_bytes()


def _manifest(data: bytes, *, version: str = "2026-12-27") -> dict:
    return {
        "db_version": version,
        "schema_version": DB_SCHEMA_VERSION,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "counts": {"t": 1},
    }


def test_install_and_skip_up_to_date(monkeypatch, tmp_path):
    new = tmp_path / "new.db"
    data = _make_db(new)
    runtime = tmp_path / "runtime" / "fgo.db"
    runtime.parent.mkdir()
    runtime.write_bytes(b"old")
    state = tmp_path / "db_update.json"
    manifest = _manifest(data)

    monkeypatch.setattr(db_update, "_latest_asset_urls",
                        lambda etag="": ("m", "d", "", False))
    monkeypatch.setattr(db_update, "_get_json", lambda url: manifest)
    monkeypatch.setattr(db_update, "_download_db",
                        lambda url, dest, **kw: dest.write_bytes(data))
    r = db_update.check_and_update(force=True, runtime_path=runtime, state_path=state)
    assert r["updated"] is True
    assert runtime.read_bytes() == data
    assert (runtime.parent / "fgo.db.prev").read_bytes() == b"old"

    r2 = db_update.check_and_update(force=True, runtime_path=runtime, state_path=state)
    assert r2["updated"] is False and r2.get("up_to_date") is True


def test_bad_hash_keeps_old_db(monkeypatch, tmp_path):
    new = tmp_path / "new.db"
    data = _make_db(new)
    runtime = tmp_path / "fgo.db"
    runtime.write_bytes(b"old")
    state = tmp_path / "db_update.json"
    manifest = _manifest(data)
    manifest["sha256"] = "0" * 64

    monkeypatch.setattr(db_update, "_latest_asset_urls",
                        lambda etag="": ("m", "d", "", False))
    monkeypatch.setattr(db_update, "_get_json", lambda url: manifest)
    monkeypatch.setattr(db_update, "_download_db",
                        lambda url, dest, **kw: dest.write_bytes(data))
    r = db_update.check_and_update(force=True, runtime_path=runtime, state_path=state)
    assert r["updated"] is False and "sha256" in r["error"]
    assert runtime.read_bytes() == b"old"


def test_schema_mismatch_is_rejected(monkeypatch, tmp_path):
    runtime = tmp_path / "fgo.db"
    runtime.write_bytes(b"old")
    state = tmp_path / "db_update.json"
    manifest = _manifest(b"whatever")
    manifest["schema_version"] = DB_SCHEMA_VERSION + 1

    monkeypatch.setattr(db_update, "_latest_asset_urls",
                        lambda etag="": ("m", "d", "", False))
    monkeypatch.setattr(db_update, "_get_json", lambda url: manifest)
    r = db_update.check_and_update(force=True, runtime_path=runtime, state_path=state)
    assert r["updated"] is False and "schema" in r["error"]
    assert runtime.read_bytes() == b"old"


def test_cooldown_skips_network(monkeypatch, tmp_path):
    runtime = tmp_path / "fgo.db"
    state = tmp_path / "db_update.json"
    state.write_text('{"last_check": 9999999999}', encoding="utf-8")
    monkeypatch.setattr(db_update, "_latest_asset_urls",
                        lambda: (_ for _ in ()).throw(AssertionError("network")))
    r = db_update.check_and_update(runtime_path=runtime, state_path=state)
    assert r["updated"] is False and r.get("skipped") == "cooldown"


def test_bootstrap_runtime_copies_package_db(monkeypatch, tmp_path):
    from core import db

    src = tmp_path / "pkg.db"
    src.write_bytes(b"bootstrap")
    monkeypatch.setattr(db, "PACKAGE_DB_PATH", src)
    runtime = tmp_path / "data" / "fgo.db"
    runtime.parent.mkdir()
    assert db._bootstrap_runtime(runtime) == runtime
    assert runtime.read_bytes() == b"bootstrap"
    runtime.write_bytes(b"existing")
    assert db._bootstrap_runtime(runtime) == runtime
    assert runtime.read_bytes() == b"existing"


def test_published_db_requires_schema_user_version(monkeypatch, tmp_path):
    new = tmp_path / "new.db"
    import sqlite3
    con = sqlite3.connect(str(new))
    try:
        con.execute("CREATE TABLE t (x INTEGER)")
        con.execute("INSERT INTO t VALUES (1)")
        con.commit()
    finally:
        con.close()
    data = new.read_bytes()
    runtime = tmp_path / "fgo.db"
    runtime.write_bytes(b"old")
    state = tmp_path / "db_update.json"
    manifest = _manifest(data)

    monkeypatch.setattr(db_update, "_latest_asset_urls",
                        lambda etag="": ("m", "d", "", False))
    monkeypatch.setattr(db_update, "_get_json", lambda url: manifest)
    monkeypatch.setattr(db_update, "_download_db",
                        lambda url, dest, **kw: dest.write_bytes(data))
    r = db_update.check_and_update(force=True, runtime_path=runtime, state_path=state)
    assert r["updated"] is False and "user_version" in r["error"]
    assert runtime.read_bytes() == b"old"


def _cst(h: int, m: int) -> float:
    from datetime import datetime, timedelta, timezone

    return datetime(2026, 12, 28, h, m, tzinfo=timezone(timedelta(hours=8))).timestamp()


def test_schedule_delays_align_to_publish_window():
    assert db_update.check_delay(_cst(19, 59), {}) == db_update.FALLBACK_INTERVAL
    assert db_update.check_delay(_cst(20, 0), {}) == db_update.WINDOW_INTERVAL
    assert db_update.check_delay(_cst(20, 39), {}) == db_update.WINDOW_INTERVAL
    assert db_update.check_delay(_cst(20, 40), {}) == db_update.FALLBACK_INTERVAL
    assert db_update.check_delay(_cst(10, 0), {}) == db_update.FALLBACK_INTERVAL


def test_failure_backoff_is_10_20_30_minutes():
    for n, expected in ((1, 600), (2, 1200), (3, 1800), (4, 1800)):
        assert db_update.check_delay(_cst(10, 0), {"consecutive_failures": n}) == expected


def test_window_interval_skips_until_five_minutes_elapsed(monkeypatch, tmp_path):
    import json

    runtime = tmp_path / "fgo.db"
    runtime.write_bytes(b"old")
    state = tmp_path / "db_update.json"
    state.write_text(json.dumps({"last_check": _cst(19, 59)}), encoding="utf-8")
    monkeypatch.setattr(
        db_update, "_latest_asset_urls",
        lambda etag="": (_ for _ in ()).throw(AssertionError("network")))
    assert db_update.check_and_update(
        runtime_path=runtime, state_path=state, now=_cst(20, 3)).get("skipped") == "cooldown"
    r = db_update.check_and_update(
        runtime_path=runtime, state_path=state, now=_cst(20, 4))
    assert "error" in r


def test_failure_increments_and_backs_off_then_success_resets(monkeypatch, tmp_path):
    import json

    runtime = tmp_path / "fgo.db"
    runtime.write_bytes(b"old")
    state = tmp_path / "db_update.json"
    monkeypatch.setattr(
        db_update, "_latest_asset_urls",
        lambda etag="": (_ for _ in ()).throw(RuntimeError("boom")))
    r = db_update.check_and_update(
        force=True, runtime_path=runtime, state_path=state, now=1000)
    assert "error" in r
    st = json.loads(state.read_text(encoding="utf-8"))
    assert st["consecutive_failures"] == 1 and st["last_check"] == 1000
    r2 = db_update.check_and_update(
        runtime_path=runtime, state_path=state, now=1000 + 599)
    assert r2.get("skipped") == "cooldown"
    r3 = db_update.check_and_update(
        runtime_path=runtime, state_path=state, now=1000 + 600)
    assert "error" in r3
    st = json.loads(state.read_text(encoding="utf-8"))
    assert st["consecutive_failures"] == 2

    new = tmp_path / "new.db"
    data = _make_db(new)
    manifest = _manifest(data)
    monkeypatch.setattr(db_update, "_latest_asset_urls",
                        lambda etag="": ("m", "d", "", False))
    monkeypatch.setattr(db_update, "_get_json", lambda url: manifest)
    monkeypatch.setattr(db_update, "_download_db",
                        lambda url, dest, **kw: dest.write_bytes(data))
    r4 = db_update.check_and_update(
        force=True, runtime_path=runtime, state_path=state, now=2000)
    assert r4["updated"] is True
    st = json.loads(state.read_text(encoding="utf-8"))
    assert st["consecutive_failures"] == 0
    assert st["latest_assets"] == {"manifest_url": "m", "db_url": "d"}


def test_latest_asset_urls_304_is_not_modified(monkeypatch):
    seen = []

    def fake_http(url, *, timeout=30, max_bytes=0, etag=""):
        seen.append((url, etag))
        if etag == "abc":
            return 304, "abc", b""
        raise AssertionError("unexpected request")

    monkeypatch.setattr(db_update, "_http_get", fake_http)
    assert db_update._latest_asset_urls("abc") == ("", "", "abc", True)
    assert seen and seen[0][1] == "abc"


def test_304_reuses_cached_asset_urls(monkeypatch, tmp_path):
    data = _make_db(tmp_path / "new.db")
    runtime = tmp_path / "fgo.db"
    runtime.write_bytes(data)
    state = tmp_path / "db_update.json"
    state.write_text(
        '{"releases_etag":"E","latest_assets":{"manifest_url":"m-cached","db_url":"d"}}',
        encoding="utf-8",
    )
    manifest = _manifest(data)
    fetched = []
    monkeypatch.setattr(db_update, "_latest_asset_urls",
                        lambda etag="": ("", "", "E", True))
    monkeypatch.setattr(db_update, "_get_json",
                        lambda url: fetched.append(url) or manifest)
    r = db_update.check_and_update(
        force=True, runtime_path=runtime, state_path=state, now=1000)
    assert r["updated"] is False and r.get("up_to_date") is True
    assert fetched == ["m-cached"]

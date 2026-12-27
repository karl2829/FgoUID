# -*- coding: utf-8 -*-
"""预热/预取的局部性与限流行为。"""
from __future__ import annotations

import asyncio
from datetime import datetime

from core import db, prewarm
from core.art_names import art_cache_name
from card import fetch


def test_status_uses_real_files_not_old_done_state(monkeypatch):
    plan = [
        {"name": "a.png", "url": "u-a", "tier": 0, "owner": "1",
         "kind": "avatar", "bytes": 100},
        {"name": "b.png", "url": "u-b", "tier": 0, "owner": "1",
         "kind": "avatar", "bytes": 100},
    ]
    monkeypatch.setattr(prewarm, "get_plan", lambda tiers=None: plan)
    monkeypatch.setattr(prewarm, "install_pins", lambda: None)
    monkeypatch.setattr(prewarm, "_cached", lambda name: name == "a.png")
    now = datetime.now().isoformat(timespec="seconds")
    monkeypatch.setattr(prewarm, "_load", lambda: {
        "done": {"b.png": now}, "failed": {"b.png": now}, "bytes": 0,
        "bps": 0, "updated": now})
    st = prewarm.status((0, 1))
    assert st["files_total"] == 2
    assert st["files_done"] == 1
    assert st["files_pending"] == 1
    assert st["failed"] == 1


def test_next_art_skips_cached_canonical(monkeypatch):
    sid = "1"
    model = {"art_urls": ["u1", "u2"], "art_url": "u2"}
    monkeypatch.setattr(db, "load_card_model", lambda s, region=None: model)
    monkeypatch.setattr(prewarm, "_load", lambda: {"failed": {}})
    monkeypatch.setattr(
        prewarm, "_cached",
        lambda name: name == art_cache_name(sid, "u2", "u2"))
    pick = prewarm._next_uncached_art(sid)
    assert pick is not None
    assert pick[1] == "u1"


def test_run_all_does_not_mark_rate_limited_files_failed(monkeypatch):
    plan = [{"name": "a.png", "url": "u-a", "tier": 0, "owner": "1",
             "kind": "avatar", "bytes": 100}]
    monkeypatch.setattr(prewarm, "get_plan", lambda tiers=None: plan)
    monkeypatch.setattr(prewarm, "_cached", lambda name: False)
    monkeypatch.setattr(prewarm, "install_pins", lambda: None)
    monkeypatch.setattr(prewarm, "_load",
                        lambda: {"failed": {}, "bytes": 0, "bps": 0})
    saved = []
    monkeypatch.setattr(prewarm, "_save", lambda state: saved.append(dict(state)))
    monkeypatch.setattr(prewarm, "status", lambda tiers=None: {"files_pending": 1})
    calls = {"n": 0}

    def backoff():
        calls["n"] += 1
        return 0 if calls["n"] == 1 else 300

    async def no_sleep(*_a, **_k):
        return None

    monkeypatch.setattr(fetch, "backoff_left", backoff)
    monkeypatch.setattr(fetch, "ensure_remote", lambda name, url: None)
    monkeypatch.setattr(prewarm.asyncio, "sleep", no_sleep)
    r = asyncio.run(prewarm.run_all(tiers=(0,), time_budget=60, workers=1))
    assert r["failed"] == 0
    assert saved and not saved[-1]["failed"]

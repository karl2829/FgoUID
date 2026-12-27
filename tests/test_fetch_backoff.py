# -*- coding: utf-8 -*-
"""CDN 429/403 退避：到期前不再请求。"""
import time

from card import fetch


def test_backoff_blocks_and_expires(monkeypatch):
    monkeypatch.setattr(fetch, "_BACKOFF_UNTIL", 0.0)
    assert fetch.backoff_left() == 0
    fetch._note_rate_limited(2)
    assert fetch.backoff_left() > 1
    # 退避期间 _download 应直接失败、不发请求
    assert fetch._download("https://example.invalid/a.png", fetch.cache_dir() / "x.png") is False
    monkeypatch.setattr(fetch, "_BACKOFF_UNTIL", time.time() - 1)
    assert fetch.backoff_left() == 0


def test_evict_if_needed_exists(monkeypatch, tmp_path):
    """缓存淘汰函数不能被重构误删（曾导致 ensure() NameError）。"""
    assert callable(fetch._evict_if_needed)
    monkeypatch.setattr(fetch, "cache_dir", lambda: tmp_path)
    (tmp_path / "a.png").write_bytes(b"x")
    fetch._evict_if_needed()          # 不应抛 NameError
    assert (tmp_path / "a.png").exists()


def test_fallback_url_supports_both_regions():
    assert fetch._fallback_url("https://x/JP/Items/1.png") == "https://x/CN/Items/1.png"
    assert fetch._fallback_url("https://x/CN/Items/1.png") == "https://x/JP/Items/1.png"
    assert fetch._fallback_url("https://x/other/Items/1.png") == ""


def test_evict_skips_pinned_files(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch, "cache_dir", lambda: tmp_path)
    (tmp_path / "pin.png").write_bytes(b"x" * 10)
    (tmp_path / "old.png").write_bytes(b"x" * 10)
    monkeypatch.setattr(fetch, "CACHE_LIMIT_MB", 0)
    fetch.set_pinned({"pin.png"})
    fetch._evict_if_needed()
    assert (tmp_path / "pin.png").exists()
    assert not (tmp_path / "old.png").exists()
    fetch.set_pinned(set())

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

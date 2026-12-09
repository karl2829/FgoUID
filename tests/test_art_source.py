# -*- coding: utf-8 -*-
"""立绘来源：优先日服原版（CN 和谐前），灵衣也进随机池。"""
import sqlite3

from core import card, db


def test_servant_art_prefers_jp_and_has_pool():
    m = db.load_card_model("304400")          # 枪 4★ 雏罂（虞美人）
    assert "/JP/CharaGraph/" in m["art_url"]
    urls = m.get("art_urls") or []
    assert len(urls) >= 4
    assert all("/JP/CharaGraph/" in u for u in urls)


def test_costume_art_in_pool():
    m = db.load_card_model("100100")          # 阿尔托莉雅（含灵衣）
    urls = m.get("art_urls") or []
    assert any("100130" in u for u in urls)   # 灵衣立绘


def test_ce_art_prefers_jp():
    con = sqlite3.connect(f"file:{db.DB_PATH}?mode=ro", uri=True)
    try:
        art = con.execute("SELECT art_url FROM ce_details WHERE id='9400480'").fetchone()[0]
    finally:
        con.close()
    assert "/JP/CharaGraph/" in art           # 黑之圣杯日服原版


def test_pick_art_switches_url_and_cache_name(monkeypatch):
    model = {"art_urls": ["https://x/JP/1.png", "https://x/JP/2.png"]}
    monkeypatch.setattr(card.random, "choice", lambda seq: seq[-1])
    card._pick_art(model, "100100")
    assert model["art_url"].endswith("/2.png")
    assert model["art_name"].startswith("art_100100_")

# -*- coding: utf-8 -*-
"""从者立绘：前 4 张、赠送重复、缺图占位与玛修补 URL。"""
from core import servant_art


def test_first_four_arts_and_info():
    b = servant_art.build("100100")
    assert b["missing"] is False
    assert len(b["arts"]) == 4
    assert all(a["url"] for a in b["arts"])
    assert "100130" not in " ".join(a["url"] for a in b["arts"])   # 第 5 张灵衣不取
    assert b["name"] and b["no"] == "002"
    assert b["artist"] and b["cv"]
    assert b["class_icon"] == "cls_saber.png"
    assert "star5.png" in b["stars_html"]


def test_welfare_duplicate_arts_not_deduped(monkeypatch):
    model = {
        "servant_id": "100300", "name": "测试赠送四星", "no": "004",
        "rarity": 4, "class": "saber", "artist": "A", "cv": "B",
        "art_urls": ["u1", "u1", "u1", "u2", "costume"],
    }
    monkeypatch.setattr(servant_art.db, "load_card_model", lambda *a, **k: model)
    b = servant_art.build("100300")
    assert [a["url"] for a in b["arts"]] == ["u1", "u1", "u1", "u2"]


def test_mash_zero_art_urls_falls_back_to_four():
    b = servant_art.build("800100")
    urls = [a["url"] for a in b["arts"]]
    assert len(urls) == 4 and all(urls)
    assert urls[0].endswith("800100a@1.png")
    assert urls[3].endswith("800100b@2.png")


def test_one_art_keeps_placeholders():
    b = servant_art.build("1700100")        # 所罗门：只有 1 张
    assert len(b["arts"]) == 4
    assert sum(1 for a in b["arts"] if a["url"]) == 1
    assert sum(1 for a in b["arts"] if not a["url"]) == 3
    text = servant_art.format_text(b)
    assert text.count("立绘暂缺") == 3


def test_missing_servant():
    assert servant_art.build("999999")["missing"] is True

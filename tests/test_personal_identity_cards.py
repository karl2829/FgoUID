# -*- coding: utf-8 -*-
"""个人数据卡：硬币/图鉴身份条与新指令命名。"""
from __future__ import annotations

from core import coins_card, collection_card

OWNER = {
    "name": "卡尔", "uid": "100100996323",
    "face": "face_100100.png", "face_url": "https://example/face.png",
    "push_name": "阿尔托莉雅",
}


def test_coins_card_identity_block():
    html = coins_card.coins_html([], 5, owner=OWNER)
    assert "卡尔" in html and "UID 100100996323" in html
    assert "中意从者" not in html
    assert "face_100100.png" in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html


def test_collection_card_identity_block():
    html = collection_card.html({
        "title": "五星", "items": [], "got": 0, "total": 0,
        "owner": OWNER, "saved_at": 0,
    })
    assert "卡尔" in html and "UID 100100996323" in html
    assert "中意从者" not in html
    assert "face_100100.png" in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html


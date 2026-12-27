# -*- coding: utf-8 -*-
"""个人数据卡：硬币/图鉴身份条与新指令命名。"""
from __future__ import annotations

from core import coins_card, collection_card

OWNER = {
    "name": "卡尔", "uid": "100000000001",
    "face": "face_100100.png", "face_url": "https://example/face.png",
    "push_name": "阿尔托莉雅",
}


def test_coins_card_identity_block():
    html = coins_card.coins_html([], 5, owner=OWNER)
    assert "卡尔" in html and "UID 100000000001" in html
    assert "中意从者" not in html
    assert "face_100100.png" in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html


def test_collection_card_identity_block():
    html = collection_card.html({
        "title": "五星", "items": [], "got": 0, "total": 0,
        "owner": OWNER, "saved_at": 0,
    })
    assert "卡尔" in html and "UID 100000000001" in html
    assert "中意从者" not in html
    assert "face_100100.png" in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html



def test_collection_stats_below_identity_and_rule_before_grid():
    html = collection_card.html({
        "title": "五星", "items": [], "got": 144, "total": 192,
        "owner": OWNER, "saved_at": 0,
    })
    assert html.find('class="owner-row"') < html.find('class="stats"') < \
        html.find('class="rule"') < html.find('class="grid"')
    assert "144 / 192" in html and "75.0%" in html


def test_coins_ranking_top_three_uses_rank_badges():
    rows = [{"svt_id": i, "num": 100 - i * 10, "name": f"从者{i}",
             "total": 100, "no_total": False} for i in range(1, 5)]
    html = coins_card.coins_html(rows, 5, owner=OWNER)
    for i in (1, 2, 3):
        assert f'src="../assets/rank_{i}.png"' in html
    assert 'src="../assets/rank_4.png"' not in html
    assert '<div class="rk">4</div>' in html


def test_profile_no_longer_renders_quest_top():
    from core import account_card
    model = {
        "name": "卡尔", "lv": 188, "friend_code": "1", "start": "2016-10-15",
        "login_days": 3650, "seq_days": 1650, "class_cnt": [],
        "five_owned": 144, "five": 192,
        "quest_top": [{"name": f"副本{i}", "war": "w", "n": i} for i in range(1, 5)],
    }
    html = account_card.profile_html(model)
    assert "通关一览" not in html
    assert "副本1" not in html
    assert 'rank_1.png' not in html


def test_profile_magic_prism_uses_mana_prism_icon_not_quartz():
    from core import account_card, item_icons
    model = {
        "name": "卡尔", "lv": 188, "friend_code": "1", "start": "2016-10-15",
        "login_days": 3650, "seq_days": 1650, "class_cnt": [],
        "five_owned": 144, "five": 192,
    }
    html = account_card.profile_html(model)
    mana = item_icons.asset_for_id(3)
    quartz = item_icons.asset_for_id(7)
    assert mana != quartz
    assert f'<img src="../assets/{mana}"><span class="lb">魔力棱镜</span>' in html
    assert f'<img src="../assets/{quartz}"><span class="lb">魔力棱镜</span>' not in html

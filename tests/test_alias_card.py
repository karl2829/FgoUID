# -*- coding: utf-8 -*-
"""别名卡模型：从者/礼装/御主衣服都能出，且内置叫法来自统一别名表。"""
from core import alias_card, db


def _row(etype, eid):
    return db.load_entity(etype, eid)


def test_servant_model_has_icon_and_stars():
    row = _row("servant", "2800100")          # 奥伯龙
    m = alias_card.model_for("servant", row, [])
    assert m["name"] == "奥伯龙"
    assert "star_gold.png" in m["sub"] and "pretender" in m["sub"]   # 职阶图标 + 图片星级
    assert "奥伯龙" not in m["builtin"]          # 正式名不再当别名
    assert "奥宝" in m["builtin"]


def test_ce_model_builtin_from_alias_table():
    row = _row("ce", "9400340")               # 万华镜
    m = alias_card.model_for("ce", row, [])
    assert m["name"] == "万华镜"
    assert "宝石翁" in m["builtin"]            # overrides 里的手工叫法
    assert "概念礼装" in m["sub"]


def test_mystic_model():
    row = _row("mystic", "210")               # 决战用迦勒底制服
    m = alias_card.model_for("mystic", row, [])
    assert m["name"] and not m["builtin"]       # 正式名不再当别名


def test_custom_alias_shown_separately():
    row = _row("servant", "2800100")
    m = alias_card.model_for("servant", row, [{"alias": "蛾子王", "by": "1"}])
    assert [a["alias"] for a in m["aliases"]] == ["蛾子王"]
    assert "蛾子王" not in m["builtin"]

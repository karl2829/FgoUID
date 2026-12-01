# -*- coding: utf-8 -*-
"""本地库：图鉴编号解析、别名反查、召唤台词、羁绊表。"""
import pytest

from core import db


@pytest.mark.parametrize("q,n", [("2", 2), ("#2", 2), ("No.2", 2), ("图鉴2", 2), ("002", 2)])
def test_parse_cno(q, n):
    assert db.parse_cno(q) == n


def test_parse_cno_rejects_words():
    assert db.parse_cno("摩根") is None
    assert db.parse_cno("") is None


def test_alias_targets_points_to_saber_artoria():
    """蓝呆是剑阶阿尔托莉雅（No.2），不是 Ruler（No.265）——踩过这个坑。"""
    targets = db.alias_targets("蓝呆")
    assert targets
    cno = {str(r["cno"]) for r in db.find_servant("阿尔托莉雅·潘德拉贡")} if False else None
    assert all(t[0] == "servant" for t in targets)
    row = db.load_entity("servant", targets[0][1])
    assert row["name"] == "阿尔托莉雅·潘德拉贡"
    assert row["servant_class"] == "saber"


def test_find_servant_by_alias():
    row = db.find_servant("C呆")
    assert row and "卡斯特" in row["name"]


def test_summon_text_available():
    txt = db.summon_text("100100")
    assert txt and "御主" in txt
    assert db.summon_text("999999999") == ""


def test_bond_tables_have_data():
    ces = db.bond_bonus_list()
    assert len(ces) >= 8
    one = db.bond_bonus_one("献给幸福的新娘")
    assert one and one["ce_no"] == "2233"
    svts = db.bond_bonus_servants("2233")
    assert len(svts) > 50


def test_bond_class_filter():
    rows = db.bond_bonus_by_class("魔术师")
    assert rows and all(r["cls"] == "魔术师" for r in rows)


def test_unobtainable_excluded_from_bond_lists():
    bad = db._unobtainable_ids()
    assert bad
    for r in db.bond_bonus_servants("2052"):
        assert str(r["svt_id"]) not in bad

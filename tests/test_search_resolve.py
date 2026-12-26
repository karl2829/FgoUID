# -*- coding: utf-8 -*-
"""统一检索：内置别名、自定义别名、图鉴编号与默认项选择。"""
from core import aliases, db, search


def test_resolve_builtin_alias_to_servant():
    hits = search.resolve("C呆", "u:1")
    assert hits and hits[0][0] == "servant"
    assert "卡斯特" in hits[0][1][0]["name"]


def test_resolve_ce_alias():
    hits = search.resolve("宝石翁", "u:1")
    assert hits and hits[0][0] == "ce"
    assert hits[0][1][0]["name"] == "万华镜"
    assert db.is_override_alias("宝石翁")


def test_resolve_custom_alias(tmp_data):
    aliases.add("u:1", "我的叫法", "servant", "100100", "阿尔托莉雅")
    hits = search.resolve("我的叫法", "u:1")
    assert hits and str(hits[0][1][0]["id"]) == "100100"


def test_resolve_cno():
    hits = search.resolve("2", "u:1")
    assert hits and hits[0][1][0]["name"].startswith("阿尔托莉雅")


def test_resolve_miss():
    assert search.resolve("绝对不存在的词xyz", "u:1") == []


def test_default_pick_prefers_servant_over_ce():
    hits = search.resolve("天之衣", "u:1", allow_cno=False)
    assert {t for t, _ in hits} == {"servant", "ce"}
    picked = search.pick_default(hits)
    assert picked and picked[0] == "servant"
    assert str(picked[1]["id"]) == "502000"


def test_default_pick_servant_is_lowest_collection_no():
    for q, expected in (
        ("宫本武藏", "101700"),
        ("玉藻前", "500300"),
        ("阿尔托莉雅", "100100"),
        ("阿尔托莉雅·潘德拉贡", "100100"),
        ("所罗门", "1700100"),
        ("美露莘", "304800"),
    ):
        hits = search.resolve(q, "u:1", allow_cno=False)
        picked = search.pick_default(hits)
        assert picked and picked[0] == "servant" and str(picked[1]["id"]) == expected, q
        # find_servants 自身也按本体优先返回，调用方 rows[0] 即可
        assert str(db.find_servants(q, allow_cno=False)[0]["id"]) == expected, q


def test_default_pick_prefix_cross_type_is_servant():
    hits = search.resolve("伊什", "u:1", allow_cno=False)
    assert {t for t, _ in hits} == {"servant", "ce"}
    picked = search.pick_default(hits)
    assert picked and picked[0] == "servant" and str(picked[1]["id"]) == "202000"


def test_default_pick_ce_is_lowest_collection_no():
    rows = db.find_ces("女神的闪耀")
    assert [str(r["id"]) for r in rows] == ["9300250", "9300890"]
    picked = search.resolve_default("女神的闪耀", "u:1", allow_cno=False)
    assert picked and picked[0] == "ce" and str(picked[1]["id"]) == "9300250"
    rows = db.find_ces("英灵正装：阿尔托莉雅·潘德拉贡")
    assert str(rows[0]["id"]) == "9301830"


def test_default_pick_mystic_and_explicit_type():
    rows = db.find_mystic_codes("迦勒底")
    assert str(rows[0]["id"]) == "1"
    picked = search.resolve_default("决战用迦勒底制服", "u:1", allow_cno=False)
    assert picked and picked[0] == "mystic" and str(picked[1]["id"]) == "210"


def test_default_pick_class_filter_still_disambiguates():
    assert [str(r["id"]) for r in db.find_servants("狂 宫本武藏")] == ["703600"]
    assert [str(r["id"]) for r in db.find_servants("剑 宫本武藏")] == ["101700"]

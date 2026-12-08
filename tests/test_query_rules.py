# -*- coding: utf-8 -*-
"""查询规则：只有 fgo从者/fgo礼装 支持编号，自由查询 fgo<词> 只认名称/别名。"""
from core import db, search


def test_explicit_servant_supports_cno():
    assert [r["id"] for r in db.find_servants("215")] == ["503900"]


def test_free_query_does_not_treat_number_as_cno():
    # 215 是剑式（Saber 两仪式，No.91）的真实别名 → 自由查询按别名命中
    assert [r["id"] for r in db.find_servants("215", allow_cno=False)] == ["102800"]
    # 34 只是莎士比亚的图鉴编号，没有别名含义 → 自由查询不命中
    assert db.find_servants("34", allow_cno=False) == []
    assert search.resolve("34", "u:1", allow_cno=False) == []


def test_explicit_ce_supports_cno():
    assert [r["id"] for r in db.find_ces("34")] == ["9400340"]


def test_free_query_does_not_treat_number_as_ce_cno():
    assert db.find_ces("34", allow_cno=False) == []
    assert search.resolve("34", "u:1", allow_cno=False) == []


def test_numeric_alias_equal_to_cno_is_not_stored():
    """NO.id 不再写进别名表；真实数字别名（两仪式 215）保留。"""
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT alias, entity_id FROM aliases"
            " WHERE entity_type='servant' AND alias GLOB '[0-9]*'"
            "   AND alias NOT GLOB '*[^0-9]*'").fetchall()
        cn = {r[1]: r[0] for r in con.execute("SELECT id, cno FROM servant_cno")}
    finally:
        con.close()
    bad = [(a, sid) for a, sid in rows if str(cn.get(int(sid))) == a]
    assert not bad, f"图鉴编号仍被当成别名：{bad[:5]}"


def test_alias_card_shows_real_numeric_alias():
    assert "215" in db.builtin_aliases("servant", "102800")   # 剑式
    assert "215" not in db.builtin_aliases("servant", "602300")  # 杀式
    assert "215" not in db.builtin_aliases("servant", "503900")  # 斯卡蒂（No.215）


def test_gray_alias_points_to_gray_not_lily():
    """グレイ 是格蕾（603900）的日文名，不能挂在格蕾·Lily 上。"""
    from core.db import alias_targets

    assert ("servant", "603900") in alias_targets("グレイ")
    assert all(i != "106700" for _t, i in alias_targets("グレイ"))

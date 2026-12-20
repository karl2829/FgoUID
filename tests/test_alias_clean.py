# -*- coding: utf-8 -*-
"""内置别名唯一性：一个别名只能命中一个条目，且不能是任何正式名/拼音缩写。"""
import sqlite3

from core.db import DB_PATH, alias_targets


def _con():
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)


def test_no_multi_target_alias():
    con = _con()
    try:
        rows = con.execute(
            "SELECT alias FROM aliases GROUP BY alias"
            " HAVING COUNT(DISTINCT entity_id) > 1").fetchall()
    finally:
        con.close()
    assert not rows, f"仍有别名指向多个条目：{rows[:10]}"


def test_alias_is_not_formal_name():
    con = _con()
    try:
        names = set()
        for table, cols in (
                ("servant_entities", ("name_cn", "name_jp")),
                ("craft_essences", ("name", "name_jp")),
                ("mystic_codes", ("name", "name_jp"))):
            for row in con.execute(f"SELECT {','.join(cols)} FROM {table}"):
                for v in row:
                    if v:
                        names.add(v.strip().casefold())
        rows = con.execute("SELECT alias FROM aliases").fetchall()
    finally:
        con.close()
    bad = [r[0] for r in rows if r[0].strip().casefold() in names]
    assert not bad, f"正式名仍被当别名：{bad[:10]}"


def test_altria_alter_aliases():
    """黑无毛 = Saber Alter（No.3）；骑无毛 = Rider Alter（No.179）。"""
    assert alias_targets("黑无毛") == [("servant", "100200")]
    assert alias_targets("骑无毛") == [("servant", "402700")]
    assert alias_targets("黑呆") == [("servant", "100200")]
    assert alias_targets("黑saber") == [("servant", "100200")]


def test_pinyin_abbreviations_removed_but_numbers_kept():
    for word in ("aetly", "abby", "kql", "lys", "gl"):   # 拼音简写
        assert alias_targets(word) == [], word
    assert alias_targets("215")                          # 数字别名保留
    assert len(alias_targets("215")) == 1
    assert len(alias_targets("C呆")) == 1


def test_override_alias_keeps_builtin_targets():
    """「所长」这类 overrides 手工叫法也要能被内置别名检索/放行（fgo所长）。"""
    from core.db import alias_types

    assert alias_targets("所长") == [("servant", "4000100")]
    assert alias_types("所长") == {"servant"}


def test_sync_formal_names_from_canonical_titles(tmp_path):
    from tools import sync_from_wiki

    svt = tmp_path / "entities" / "servants"
    ce = tmp_path / "entities" / "craft-essences"
    svt.mkdir(parents=True); ce.mkdir(parents=True)
    (svt / "9947530.md").write_text("# 马里斯·迦勒底亚斯｜マリス・カルデアス\n", encoding="utf-8")
    (ce / "1.md").write_text("# 测试礼装｜テスト礼装\n", encoding="utf-8")
    names = sync_from_wiki.load_formal_names(tmp_path)
    assert {"马里斯·迦勒底亚斯", "マリス・カルデアス", "测试礼装", "テスト礼装"} <= names

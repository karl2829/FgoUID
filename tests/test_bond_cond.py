# -*- coding: utf-8 -*-
"""羁绊加成条件判定：集合词（七骑士职阶）、点名（所罗门）、阵营属性，以及名单兜底。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from core import bond_rank
from core.db import (bond_bonus_ids_for_svt, cond_matches, svt_trait_set)

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"


def _cond(ce_no: str) -> str:
    con = sqlite3.connect(DB)
    try:
        return con.execute("SELECT cond FROM bond_bonus WHERE ce_no = ?",
                           (ce_no,)).fetchone()[0]
    finally:
        con.close()


def _traits_of(sid: str) -> set[str]:
    con = sqlite3.connect(DB)
    try:
        r = con.execute("SELECT traits, alignment, gender, servant_class, camp"
                        " FROM servant_entities WHERE id = ?", (sid,)).fetchone()
    finally:
        con.close()
    out = set()
    for part in str(r[0] or "").split("、"):
        if part.strip():
            out.add(part.strip())
    for part in str(r[1] or "").split("·"):
        if part.strip():
            out.add(part.strip())
    if r[2]:
        out.add(r[2])
    if r[4]:
        out.add(str(r[4]))
        out.add(f"{r[4]}属性")
    return out


def test_class_group_term():
    cond = _cond("2509")          # （〔混沌〕且〔七骑士职阶〕）或特指从者「所罗门」
    assert cond_matches(cond, {"混沌", "弓兵"}) is True
    assert cond_matches(cond, {"混沌", "他人格"}) is False   # 额外职阶不算七骑士
    assert cond_matches(cond, {"秩序", "剑士"}) is False


def test_named_servant_term():
    cond = _cond("2509")
    assert cond_matches(cond, {"秩序"}, name="所罗门") is True
    assert cond_matches(cond, {"秩序"}, name="所罗门〔冠位〕") is True
    assert cond_matches(cond, {"秩序"}, name="盖提亚") is False
    assert cond_matches(cond, {"秩序"}) is False             # 不传名字不命中


def test_camp_attribute_term():
    cond = _cond("2437")          # 〔恶〕或〔星属性〕
    assert cond_matches(cond, {"星", "星属性"}) is True
    assert cond_matches(cond, {"地", "地属性"}) is False


def test_bond_ids_union_list_for_special_conditions():
    # 兽科从者（条件文本判不出来，靠 wiki 名单）
    assert "1949" in bond_bonus_ids_for_svt("200500")
    # 拥有灵衣之人
    assert "2209" in bond_bonus_ids_for_svt("704000")


def test_bond_ids_include_chaldea_man_for_chaos_seven():
    ids = bond_bonus_ids_for_svt("205400")     # 弓阶 混沌
    assert "2509" in ids
    # 额外职阶的混沌从者不吃这张
    assert "2509" not in bond_bonus_ids_for_svt("1001600")


def test_bond_rank_counts_chaldea_man():
    rows = {r["svt_id"]: r for r in bond_rank.build(force=True)}
    archer = rows.get(205400)
    assert archer is not None
    assert "迦勒底之人" in [c["name"] for c in archer["ces"]]
    ae = rows.get(1001600)
    assert ae is not None
    assert "迦勒底之人" not in [c["name"] for c in ae["ces"]]


def test_bond_rank_counts_costume_ce_from_list():
    rows = {r["svt_id"]: r for r in bond_rank.build()}
    morgan = rows.get(704000)
    assert morgan is not None
    assert "至诚的一针" in [c["name"] for c in morgan["ces"]]


def test_multi_ascension_matches_all_stages_and_shows_combos():
    """梣：灵基1 秩序·善、灵基2 中庸、灵基3 夏 —— 三档都要匹配，组合都列出来。"""
    rows = {r["svt_id"]: r for r in bond_rank.build()}
    ash = rows.get(505300)
    assert ash is not None
    names = {c["name"] for c in ash["ces"]}
    assert {"检查报告", "献给幸福的新娘", "手稿之翼"} <= names
    assert ash["count"] == 3                      # 并集
    labels = {cb["stage_label"]: [c["name"] for c in cb["ces"]] for cb in ash["combos"]}
    assert "灵基1" in labels and "灵基2·3" in labels
    assert "检查报告" in labels["灵基1"]           # 只有灵基1（秩序·善）吃得到


def test_multi_ascension_servant_appears_in_each_combo_group():
    model = bond_rank.rank_grouped("caster")
    hits = [s for g in model["groups"] for s in g["svts"] if s["svt_id"] == 505300]
    assert len(hits) >= 2                          # 灵基1 与 灵基2·3 两组都出现
    assert {h["asc"] for h in hits} == {"灵基1", "灵基2·3"}


def test_jp_only_servants_included():
    rows = {r["svt_id"]: r for r in bond_rank.build()}
    hana = rows.get(505900)                        # 花咲翁：日服已实装、国服未上
    assert hana is not None and hana["jp"] is True
    assert bond_rank.rank_grouped()["jp_total"] >= 1


def test_bond_query_parse_default_count_and_class():
    assert bond_rank.parse_query("") == ("", None, 15, "")
    assert bond_rank.parse_query("5") == ("", 5, 0, "")
    assert bond_rank.parse_query("术 5") == ("caster", 5, 0, "")
    assert bond_rank.parse_query("5 术") == ("caster", 5, 0, "")
    assert bond_rank.parse_query("尺") == ("ruler", None, 0, "")


def test_bond_query_parse_special_groups():
    for text, key in (("盾", "shielder"), ("月癌", "mooncancer"),
                      ("复仇", "avenger"), ("丑", "alterego"),
                      ("外星人", "foreigner"), ("降临者", "foreigner"),
                      ("外星人(降临者)", "foreigner"),
                      ("伪", "pretender"), ("兽", "beast"),
                      ("ex1", "ex1"), ("EX2", "ex2")):
        assert bond_rank.parse_query(text)[0] == key, text


def test_bond_query_parse_rejects_removed_extra():
    for text in ("额外", "extra", "ex"):
        assert bond_rank.parse_query(text)[3], text


def test_bond_query_grouped_count_and_default():
    m = bond_rank.rank_grouped("", top=15)
    assert len(m["groups"]) == 15
    assert m["total_groups"] > 15
    m5 = bond_rank.rank_grouped("", count=5)
    assert m5["groups"] and all(g["count"] == 5 for g in m5["groups"])
    assert m5["total_groups"] == len(m5["groups"])
    for key in ("ex1", "ex2", "beast"):
        m = bond_rank.rank_grouped(key)
        assert m["groups"], key
        assert m["cls_cn"], key

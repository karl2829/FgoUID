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
    """梣：第1阶段 秩序·善、第2阶段 中庸、第3阶段 夏 —— 逐形态匹配。"""
    rows = {r["svt_id"]: r for r in bond_rank.build()}
    ash = rows.get(505300)
    assert ash is not None
    names = {c["name"] for c in ash["ces"]}
    assert {"检查报告", "献给幸福的新娘", "手稿之翼"} <= names
    assert ash["count"] == 3                      # 并集（排序/筛选用）
    labels = {cb["form_label"]: [c["name"] for c in cb["ces"]] for cb in ash["combos"]}
    assert "战斗形象「第1阶段」" in labels
    assert "战斗形象「第2阶段」、战斗形象「第3阶段」" in labels
    assert "检查报告" in labels["战斗形象「第1阶段」"]  # 只有第1阶段（秩序·善）


def test_multi_ascension_servant_appears_in_each_combo_group():
    model = bond_rank.rank_grouped("caster")
    hits = [s for g in model["groups"] for s in g["svts"] if s["svt_id"] == 505300]
    assert len(hits) >= 2
    assert {h["form_label"] for h in hits} == {
        "战斗形象「第1阶段」",
        "战斗形象「第2阶段」、战斗形象「第3阶段」",
    }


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
    m4 = bond_rank.rank_grouped("", count=4)
    assert m4["groups"] and all(g["count"] == 4 for g in m4["groups"])
    assert m4["total_groups"] == len(m4["groups"])
    # 修正属性覆盖后，不再存在「单形态 5 户口」组合（旧 bug 的假 5 户口）
    assert bond_rank.rank_grouped("", count=5)["groups"] == []
    for key in ("ex1", "ex2", "beast"):
        m = bond_rank.rank_grouped(key)
        assert m["groups"], key
        assert m["cls_cn"], key


def test_olga_attribute_override_per_battle_form():
    """U-奥尔加玛丽 asc3/4 属性被人为覆盖为「人」：第3阶段不再命中星属性/异星之神。"""
    rows = {r["svt_id"]: r for r in bond_rank.build(force=True)}
    olga = rows[4000100]
    by_label = {cb["form_label"]: {c["name"] for c in cb["ces"]}
                for cb in olga["combos"]}
    assert "战斗形象「第3阶段」" in by_label
    assert "异星之神" not in by_label["战斗形象「第3阶段」"]
    assert "检查报告" in by_label["战斗形象「第3阶段」"]
    assert any("简易灵衣：地球总统" in lab and "异星之神" in ces
               for lab, ces in by_label.items())
    assert bond_rank.rank_grouped("", count=5)["groups"] == []


def test_costume_changes_trait_in_bond_rank():
    """斯卡哈 Lancer 只有穿「穿刺兔女郎」灵衣才有兽科从者。"""
    rows = {r["svt_id"]: r for r in bond_rank.build(force=True)}
    skadi = rows[301300]
    assert "来自ＮＦＦ的爱" in {c["name"] for c in skadi["ces"]}
    labels = {cb["form_label"]: {c["name"] for c in cb["ces"]}
              for cb in skadi["combos"]}
    assert "来自ＮＦＦ的爱" in labels["战斗形象「穿刺兔女郎」"]
    assert all("来自ＮＦＦ的爱" not in ces
               for lab, ces in labels.items() if lab != "战斗形象「穿刺兔女郎」")


def test_mooncell_aoko_error_excluded():
    """Mooncell 副属性:星页误收 #413 苍崎青子；异星之神不应包含她。"""
    from core import db

    ids = db.bond_bonus_ids_for_svt("2501400")
    assert "2437" not in ids
    rows = {r["svt_id"]: r for r in bond_rank.build(force=True)}
    assert "异星之神" not in {c["name"] for c in rows[2501400]["ces"]}
    names = {r["name"] for r in db.bond_bonus_servants("2437")}
    assert "苍崎青子" not in names


def test_jekyll_hyde_special_forms():
    """Jekyll/Hyde：海德形态吃恶/混沌七骑士/兽科；杰基尔形态吃秩序善。"""
    rows = {r["svt_id"]: r for r in bond_rank.build(force=True)}
    jekyll = rows[600700]
    labels = {cb["form_label"]: {c["name"] for c in cb["ces"]}
              for cb in jekyll["combos"]}
    assert "异星之神" in labels["战斗形象「未知灵基11」"]
    assert "检查报告" in labels["灵基为〔杰基尔〕"]
    assert "来自ＮＦＦ的爱" in labels["战斗形象「小红帽＆大坏狼」"]


def _srow(sid, name, key_sets):
    union = {}
    combos = []
    for keys in key_sets:
        ces = []
        for k in keys:
            c = {"ce_no": str(k), "ce_id": f"ce{k}", "name": f"礼装{k}",
                 "cond": f"条件{k}", "server": "国服"}
            ces.append(c)
            union[str(k)] = c
        combos.append({"ces": ces, "count": len(ces),
                       "form_label": "", "forms": []})
    return {"svt_id": sid, "name": name, "cls": "saber", "cls_cn": "剑士",
            "rarity": 5, "jp": False, "count": len(union),
            "ces": list(union.values()), "combos": combos}


def test_servant_model_match_ranges_and_down_limit(monkeypatch):
    rows = [
        _srow(1, "目标", [[1, 2, 3]]),
        _srow(2, "同户口", [[1, 2, 3]]),
        _srow(3, "四户口", [[1, 2, 3, 4]]),
        _srow(4, "五户口", [[1, 2, 3, 4, 5]]),
        _srow(5, "子集12", [[1, 2]]),
        _srow(6, "子集13", [[1, 3]]),
        _srow(7, "子集23", [[2, 3]]),
        _srow(8, "子集1", [[1]]),
        _srow(9, "子集2", [[2]]),
        _srow(10, "子集3", [[3]]),
    ]
    monkeypatch.setattr(bond_rank, "build", lambda: rows)
    m = bond_rank.servant_model(1)
    assert m["mode"] == "servant" and len(m["combos"]) == 1
    sec = m["combos"][0]
    # 展示按户口数从高到低
    assert [g["count"] for g in sec["groups"]] == [5, 4, 3, 2, 2, 2, 1, 1]
    assert [g["match"] for g in sec["groups"]] == [
        "full", "full", "exact", "half", "half", "half", "half", "half"]
    exact = [g for g in sec["groups"] if g["match"] == "exact"][0]
    assert {s["name"] for s in exact["svts"]} == {"目标", "同户口"}
    assert exact["match_label"] == "完全一致"
    assert sec["full_groups"] == 3          # exact + 两个更高户口
    assert sec["half_groups"] == 5          # 向下合计最多 5 行
    assert sec["half_total"] == 6
    assert all(g["count"] < 3 for g in sec["groups"] if g["match"] == "half")
    assert all(g["count"] > 3 for g in sec["groups"] if g["match"] == "full")
    txt = bond_rank.servant_text(m)
    assert "【完全一致】" in txt
    assert "【完全匹配】" in txt and "【半匹配】" in txt
    assert "仅列前 5 / 共 6 组" in txt


def test_servant_model_returns_each_target_combo():
    m = bond_rank.servant_model(505300)      # 雨之魔女梣：3 户口 + 2 户口
    assert [c["target"]["count"] for c in m["combos"]] == [3, 2]
    sec2 = m["combos"][1]
    assert any(g["count"] == 3 and g["match"] == "full"
               for g in sec2["groups"])


def test_servant_model_zero_bond_and_alias(monkeypatch):
    monkeypatch.setattr(bond_rank, "build", lambda: [_srow(1, "无户口", [])])
    m = bond_rank.servant_model(1)
    assert m["combos"] == []
    assert "0 户口" in bond_rank.servant_text(m)
    assert [r["id"] for r in bond_rank.resolve_servant("青子")] == ["2501400"]


def test_servant_model_aoko_real_data():
    m = bond_rank.servant_model(2501400)     # 苍崎青子：3 户口
    sec = m["combos"][0]
    assert {c["ce_no"] for c in sec["target"]["ces"]} == {"2020", "2052", "2233"}
    exact = [g for g in sec["groups"] if g["match"] == "exact"][0]
    assert "苍崎青子" in {s["name"] for s in exact["svts"]}
    assert any(s["name"] == "美游·艾德费尔特"
               for g in sec["groups"] if g["match"] == "full"
               for s in g["svts"])
    half = [g for g in sec["groups"] if g["match"] == "half"]
    assert 0 < len(half) <= bond_rank.SERVANT_DOWN_LIMIT
    assert [g["count"] for g in half] == sorted(
        (g["count"] for g in half), reverse=True)

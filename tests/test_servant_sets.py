# -*- coding: utf-8 -*-
"""从者卡多套技能/宝具：套号切换、形态过滤与提示文案。

依赖 data/fgo.db 里由 tools/sync_special_servants.py 同步好的模组数据。
"""
from __future__ import annotations

import json
import sqlite3
import zlib
from pathlib import Path

import pytest

from core.card import apply_set

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"


def _model(sid: str) -> dict:
    con = sqlite3.connect(DB)
    try:
        row = con.execute(
            "SELECT current_data AS data FROM servant_card_entities WHERE id = ?", (sid,)).fetchone()
    finally:
        con.close()
    if not row:
        pytest.skip(f"库里没有 {sid}")
    return json.loads(zlib.decompress(row[0]))


def test_mash_has_three_forms():
    m = _model("800100")
    labels = []
    for n in (1, 2, 3):
        v, idx, total = apply_set(m, n)
        labels.append(v.get("_form_label"))
    assert total == 3
    assert labels == ["基础形象", "奥特瑙斯", "Paladin"]


def test_olga_has_two_skill_sets_single_np():
    m = _model("4000100")
    v1, _i, total = apply_set(m, 1)
    v2, _j, _t = apply_set(m, 2)
    assert total == 2
    assert [s["name"] for s in v1["skills"]][:1] == ["空前绝后"]
    assert [s["name"] for s in v2["skills"]][:1] == ["究极宣言"]
    assert v1["np"]["name"] == v2["np"]["name"]
    assert "技能 2 套" in v1["_set_hint"]
    assert v1["_form_label"] == "第1/2阶段"
    assert v2["_form_label"] == "第3阶段"
    # 共用宝具不挂阶段标签，NP 标题不重复长形态名
    assert v1["_np_label"] == "" and v2["_np_label"] == ""
    assert v1["_hint_tag"] == "套装 1 / 2" and v1["_hint_act"] == "下一套"
    assert v1["_hint_ctx"] == "第1/2阶段" and v2["_hint_ctx"] == "第3阶段"
    assert v1["_hint_cmd"] == "fgo所长 2" and v2["_hint_cmd"] == "fgo所长 1"
    assert "第1/2阶段" in v1["_set_hint"]


def test_ptolemy_switches_np_and_filters_skill_phase():
    m = _model("205000")
    v1, _i, total = apply_set(m, 1)
    v2, _j, _t = apply_set(m, 2)
    assert total == 2
    assert v1["np"]["name"] == "月所未知，久远之光"
    assert v2["np"]["name"] == "王之书库"
    assert "技能 2 套" in v1["_set_hint"] and "宝具 2 套" in v1["_set_hint"]
    assert v1["_np_label"] == "宝具 1" and v2["_np_label"] == "宝具 2"
    assert v1["_hint_ctx"] == "第1/2阶段" and v2["_hint_ctx"] == "第3阶段"

    def effs(v):
        sk = next(s for s in v["skills"] if s["name"].startswith("与睿智的接触"))
        return [str(e.get("desc") or "") for e in sk.get("effects") or []]

    e1, e2 = effs(v1), effs(v2)
    assert any("自身变化为第3阶段形象" in x for x in e1)
    assert not any("自身变化为第1阶段形象" in x for x in e1)
    assert any("自身变化为第1阶段形象" in x for x in e2)
    assert not any("自身变化为第3阶段形象" in x for x in e2)
    # 分段标题本身也不该再出现
    assert not any(x.startswith(">") for x in e1 + e2)


def test_ptolemy_jp_phase_filtered():
    from core import db

    m = db.load_card_model("205000", "JP")
    assert m is not None
    v1, _i, total = apply_set(m, 1)
    v2, _j, _t = apply_set(m, 2)
    assert total == 2
    assert v1["np"]["name"] == "月は知らず、久遠の光"
    assert v2["np"]["name"] == "王の書庫"

    def effs(v):
        sk = next(s for s in v["skills"] if s["name"].startswith("叡智"))
        return [str(e.get("desc") or "") for e in sk.get("effects") or []]

    e1, e2 = effs(v1), effs(v2)
    assert any(x.startswith("自身を第3段階の姿に変貌") for x in e1)
    assert not any("第1・第2段階の姿の時" in x for x in e1 + e2)
    assert any(x.startswith("自身を第1段階の姿") for x in e2)
    assert not any("自身を第3段階の姿" in x for x in e2)


def test_requested_np_card_values_cn_jp_and_no488():
    from core import db

    def skill_effects(model, idx):
        return model["skills"][idx]["effects"]

    # 托勒密技能3：两形态的 NP 增加/获得量在 CN/JP 都要有数值
    for region in (None, "JP"):
        m = db.load_card_model("205000", region)
        effs = skill_effects(m, 2)
        np_up = [e for e in effs if e.get("desc") in ("宝具值增加", "NPを増やす")]
        assert np_up and np_up[0]["values"][0] == "20%"
        assert any(e.get("values") and e["values"][0] == "30%"
                   and "暴击威力" in (e.get("desc") or "") or
                   e.get("values") and e["values"][0] == "30%"
                   and "クリティカル威力" in (e.get("desc") or "")
                   for e in effs)

    # 奥伯龙技能2：延迟宝具值减少 20%（JP 不能错绑暴击星）
    for region in (None, "JP"):
        m = db.load_card_model("2800100", region)
        effs = skill_effects(m, 1)
        loss = [e for e in effs if "宝具值减少" in (e.get("desc") or "")
                or "NPを減らす" in (e.get("desc") or "")]
        assert loss and (loss[0].get("fixed") == "20%" or loss[0].get("values") == ["20%"])
        star = [e for e in effs if "暴击星" in (e.get("desc") or "")
                or "スター" in (e.get("desc") or "")]
        assert star and star[0]["values"][0] == "10"

    # No.488 日服先行：CN_TL 的 HP 回复应为点数、技能3 NP 有数值且无 0.1%
    m = db.load_card_model("306500")
    assert m and m.get("translated") is True
    assert skill_effects(m, 1)[-1]["values"][0] == "1000"
    effs3 = skill_effects(m, 2)
    assert not any(e.get("fixed") == "0.1%" for e in effs3)
    assert any(e.get("desc") == "增加自身宝具值" and e["values"][0] == "30%"
               for e in effs3)


def test_melusine_switches_np():
    m = _model("304800")
    v1, _i, total = apply_set(m, 1)
    v2, _j, _t = apply_set(m, 2)
    assert total == 2
    assert v1["np"]["name"] != v2["np"]["name"]
    assert "宝具 2 套" in v1["_set_hint"]


def test_elizabeth_two_form_nps_ordered_by_rank():
    m = _model("306200")
    v1, _i, total = apply_set(m, 1)
    v2, _j, _t = apply_set(m, 2)
    assert total == 2
    assert v1["np"]["name"] == "不完整·鲜血行星"      # B- 在前
    assert v2["np"]["name"] == "成为完整的血之行星"    # EX 在后
    assert "宝具 2 套" in v1["_set_hint"]
    assert "技能" not in v1["_set_hint"]


def test_set_no_clamped_and_wraps_hint():
    m = _model("306200")
    v, idx, total = apply_set(m, 9)
    assert idx == total == 2 and v["_set_hint"].endswith("1")


def test_ambiguous_name_hint_includes_class_and_rarity():
    """同名从者（伊丽莎白 5 位 / 卫宫 3 位）的「查第 N 套」提示要能直接用。"""
    v, _i, _t = apply_set(_model("306200"), 1)
    assert "fgo从者 枪 5星 伊丽莎白·巴托里 2" in v["_set_hint"]
    v2, _j, _k = apply_set(_model("200100"), 1)
    assert "fgo从者 弓 4星 卫宫 2" in v2["_set_hint"]

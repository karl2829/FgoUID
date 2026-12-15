# -*- coding: utf-8 -*-
"""特攻从者 / 从者特攻对象模型与卡片。"""
from __future__ import annotations

from core import tokou, tokou_card


def test_tokou_list_and_samples():
    items = tokou.list_servants()
    assert len(items) >= 200
    by_id = {it["id"]: it for it in items}
    # 当前数据核对样本
    assert by_id["2300500"]["name"] == "Archetype：Earth"
    assert "alignmentChaotic" in by_id["2300500"]["target_groups"]
    assert by_id["2300300"]["name"] == "吉娜可·加里吉利"
    assert "alignmentLawful" in by_id["2300300"]["target_groups"]
    murasaki = by_id["504200"]
    assert {"alignmentChaotic", "alignmentGood", "demonic"} <= set(murasaki["target_groups"])
    assert murasaki["multiple"] is True
    # 职阶技能特攻（旧脚本会漏）
    assert by_id["104900"]["target_groups"]
    # JP 先行也在数据里
    assert any(it.get("jp_only") for it in items)


def test_kama_universal_state_targets():
    model = tokou.for_servant("1101100")
    assert model
    item = model["item"]
    assert item["universal"] is True
    assert set(item["universal_states"]) == {"burningLove", "buffCharm"}
    assert model["targets"]["burningLove"]["kind"] == "state"
    assert model["targets"]["buffCharm"]["kind"] == "state"
    assert model["targets"]["burningLove"]["count"] == 0
    assert "无固定从者列表" in model["targets"]["burningLove"]["note"]


def test_combined_target_group_and_non_trait_target():
    musashi = tokou.for_servant("101700")["item"]
    assert any(g.startswith("combo:") for g in musashi["target_groups"])
    earth = tokou.for_servant("2300500")
    assert earth["targets"]["alignmentChaotic"]["kind"] == "trait"
    assert earth["targets"]["alignmentChaotic"]["count"] > 0
    # 地之力等条件目标不是特性页，但有从者名单
    rider_murasaki = tokou.for_servant("404100")
    condition = next(t for t in rider_murasaki["targets"].values()
                     if t["kind"] == "condition")
    assert condition["count"] > 0 and condition["servants"]


def test_tokou_unknown_servant_and_text_fallback():
    assert tokou.for_servant("999999") is None
    items = tokou.list_servants()
    text = tokou.format_list(items)
    assert "【特攻从者】" in text and "[万物]" in text and "[多重]" in text
    model = tokou.for_servant("1101100")
    text = tokou.format_targets(model)
    assert "【从者特攻】" in text and "迦摩" in text
    assert "爱炎" in text and "魅惑" in text and "万物特攻" in text
    # 默认列表最多 100 位，顶部标明未展示完全
    listed = tokou.format_list(items)
    assert "仅展示前 100 位" in listed and "未展示完全" in listed
    # 按职阶筛选 + 目标卡每个目标最多 100 位
    earth = tokou.for_servant("2300500")
    text = tokou.format_targets(earth)
    assert "仅展示前 100 位" in text and "混沌" in text
    filtered = tokou.format_targets(earth, "saber", "剑士")
    assert "已按职阶筛选：剑士" in filtered


def test_tokou_command_registration():
    from pathlib import Path

    src = (Path(__file__).resolve().parent.parent / "__init__.py").read_text(encoding="utf-8")
    assert '@sv.on_command("特攻", block=True)' in src
    assert '@sv.on_fullmatch("特攻", block=True)' not in src
    assert '@sv.on_fullmatch("特攻从者"' not in src
    # 完全式由既有「从者」指令承接，避免与从者卡指令抢匹配
    assert '@sv.on_command("从者特攻对象"' not in src
    assert 'name.startswith("特攻")' in src
    assert "tokou.parse_target_query" not in src
    assert "split_class_filter" in src


def test_tokou_cards_have_no_placeholders_or_personal_time():
    items = tokou.list_servants()
    html = tokou_card.list_html(items)
    assert "{{" not in html
    assert "特攻从者" in html and "万物" in html and "多重" in html
    assert "cls_saber.png" in html
    assert '<div class="grid">' in html and '<div class="cell">' in html
    assert html.count("../assets/face_") == 100
    assert '<div class="warn">' in html and "未展示完全" in html
    assert "仅展示前 100 位" in html
    assert "数据截至" not in html
    assert "fgo-wiki" in html and "TYPE-MOON" in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html
    ex1 = tokou_card.list_html(items, "ex1", "EX1")
    assert "仅看 EX1" in ex1 and "cls_mooncancer.png" in ex1
    assert ex1.count("../assets/face_") == sum(
        1 for it in items if str(it.get("class")).lower() in
        {"shielder", "ruler", "avenger", "mooncancer"})

    model = tokou.for_servant("1101100")
    html = tokou_card.target_html(model)
    assert "{{" not in html
    assert "从者特攻" in html
    assert "face_1101100.png" in html
    assert "万物特攻" in html and "爱炎" in html and "魅惑" in html
    assert "无固定名单" in html
    assert "数据截至" not in html

    # 紫式部（术）多目标
    html = tokou_card.target_html(tokou.for_servant("504200"))
    assert "混沌" in html and "善" in html and "魔性" in html
    assert "多重特攻" in html
    # 特性目标有按职阶名单；每个目标最多展示 100 位并顶部提醒
    html = tokou_card.target_html(tokou.for_servant("2300500"))
    assert "混沌" in html and "剑士" in html and "cls_saber.png" in html
    assert '<div class="grid">' in html and "../assets/face_" in html
    assert html.count("../assets/face_") == 101  # 身份头像 + 前 100 位目标
    assert '<div class="warn">' in html and "仅展示前 100 位" in html
    filtered = tokou_card.target_html(tokou.for_servant("2300500"), "saber", "剑士")
    assert "已按职阶筛选：剑士" in filtered and "仅看 剑士" in filtered
    assert filtered.count("../assets/face_") <= 101

# -*- coding: utf-8 -*-
"""特攻索引 / 某类特攻从者 / 从者特攻对象 模型与卡片。"""
from __future__ import annotations

from core import db, tokou, tokou_card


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


def test_tokou_categories_index_and_universal_group():
    cats = tokou.categories()
    by_name = {c["name"]: c for c in cats}
    # 89 = 68 常规 + 万物 + 20 状态；未核实的内部 id:10062 不再展示；数量是拥有该特攻的从者数
    assert len(cats) == 89
    assert all("id:" not in e["name"] for e in cats)
    assert by_name["魔性"]["count"] == 24
    assert by_name["秩序"]["count"] == 20
    assert by_name["神性"]["count"] == 14
    assert by_name["万物"]["count"] == 32
    assert by_name["万物"]["kind"] == "universal"
    assert by_name["爱炎"]["kind"] == "state" and by_name["爱炎"]["group"] == "万物"
    assert by_name["魅惑"]["kind"] == "state" and by_name["魅惑"]["group"] == "万物"
    assert tokou.find_category("魔性")["key"] == "demonic"
    assert tokou.find_category("万物")["key"] == "universal"
    # 特性简称别名也可查：兽科 → 魔兽型从者
    assert tokou.find_category("兽科")["name"] == "魔兽型从者"
    assert tokou.find_category("兽科")["key"] == "demonicBeastServant"
    assert "兽科" in tokou.find_category("魔兽型从者")["aliases"]
    assert tokou.find_category("不存在") is None
    groups = tokou.index_groups(cats)
    assert [g[0] for g in groups] == ["0–9 / A–G", "H–N", "O–T", "U–Z", "万物"]
    assert sum(len(rows) for _, rows in groups) == 89
    # 文字版索引
    text = tokou.format_index(cats)
    assert ("【特攻索引】共 89 个特攻" in text
            and f"{len(tokou.list_servants())} 位特攻从者" in text)
    assert "魔性（24）" in text and "万物（32）" in text and "爱炎（1）" in text


def test_tokou_index_card():
    cats = tokou.categories()
    html = tokou_card.index_html(cats)
    assert "{{" not in html
    assert "特攻索引" in html and "共 89 个特攻" in html
    assert "id:10062" not in html
    assert 'class="tidx"' in html and "0–9 / A–G" in html and "万物" in html
    assert html.count('class="tgrp"') == 5
    assert "魔性" in html and "万物" in html and "爱炎" in html and "魅惑" in html
    # 特殊职阶/组合名显示中文；未核实 id 项不出现
    assert "他人格或月之癌" in html and "剑士职阶从者" in html
    assert "Alterego" not in html and "MoonCancer" not in html
    assert 'class="note"' not in html
    # 索引条目数量是拥有该特攻的从者数，不是被特攻目标数
    assert '<div class="in">魔性</div><div class="ic">24 人</div>' in html
    assert '<div class="in">万物</div><div class="ic">32 人</div>' in html
    assert "数据截至" not in html
    assert "fgo-wiki" in html and "TYPE-MOON" in html


def test_category_list_card_and_text():
    cat = tokou.find_category("魔性")
    html = tokou_card.list_html(cat["servants"], category_name=cat["name"])
    assert "{{" not in html and "特攻从者 · 魔性" in html
    assert "24 位拥有该特攻的从者" in html
    assert '<div class="cell">' in html and "cls_" in html
    # 多重标记：紫式部同时有魔性/混沌/善特攻
    assert "多重" in html
    assert 'class="note"' not in html
    text = tokou.format_category_list(cat)
    assert "【特攻从者】魔性 · 24 位" in text
    # 别名查询（兽科 → 魔兽型从者）
    alias_cat = tokou.find_category("兽科")
    alias_text = tokou.format_category_list(alias_cat)
    assert "【特攻从者】魔兽型从者" in alias_text
    # 类内职阶筛选
    filtered = tokou_card.list_html(cat["servants"], "caster", "魔术师",
                                    category_name=cat["name"])
    assert "仅看 魔术师" in filtered and "24 位" in filtered
    assert "cls_caster.png" in filtered and "cls_saber.png" not in filtered
    # 万物条目查的是 32 位万物特攻从者
    uni = tokou.find_category("万物")
    assert len(uni["servants"]) == 32
    utext = tokou.format_category_list(uni)
    assert "万物" in utext and "[万物]" in utext
    # 状态条目也能单独查从者（如魅惑 6 位攻击者）
    charm = tokou.find_category("魅惑")
    assert charm["kind"] == "state" and charm["count"] == 6


def test_artoria_caster_exact_combo_groups_and_cap():
    model = tokou.for_servant("704700")
    combos = tokou.combo_groups(model)
    groups = combos["groups"]
    # 3 个类别 → 7 个非空精确组合；三重排最前，且每个目标只出现一次
    assert len(groups) == 7
    assert groups[0]["label"] == "特攻从者--人类威胁，混沌，神性"
    assert groups[0]["total"] == 5
    assert len(groups[0]["shown"]) == 5
    shown_ids = [str(s["id"]) for g in groups for s in g["shown"]]
    assert len(shown_ids) == len(set(shown_ids))
    # 默认整卡合计只展示 100 个头像；只允许省略单重（单类别）组合，
    # 二重/三重组合必须完整展示（混沌+神性 50 位不能被省略）
    assert sum(len(g["shown"]) for g in groups) == 100
    assert (sum(g["omitted"] for g in groups)
            == sum(g["total"] for g in groups) - sum(len(g["shown"]) for g in groups))
    assert all(len(g["shown"]) >= 1 for g in groups)
    for g in groups:
        if len(g["keys"]) >= 2:
            assert g["omitted"] == 0 and len(g["shown"]) == g["total"]
    pair = next(g for g in groups if g["label"] == "特攻从者--混沌，神性")
    assert pair["total"] == len(pair["shown"]) == 50
    biggest_single = max((g for g in groups if len(g["keys"]) == 1),
                         key=lambda g: g["total"])
    assert biggest_single["omitted"] > 0
    # 指定类别：看该类别全部对象，不截断（混沌 190 位，含多 category 命中）
    chaos = tokou.find_category("混沌")
    one = tokou.combo_groups(model, chaos)
    assert len(one["groups"]) == 1
    g = one["groups"][0]
    assert g["label"] == "特攻从者--混沌"
    assert g["total"] == len(g["shown"]) and g["omitted"] == 0
    # 从者没有的类别
    assert tokou.combo_groups(model, tokou.find_category("秩序"))["error"] == "not_for_servant"
    # 用户常省略间隔号 + 星级/职阶前缀也能找到从者
    rows = db.find_servants("五星狂阿尔托莉雅卡斯特")
    assert [r["id"] for r in rows] == ["704700"]


def test_target_object_cards_and_text_fallback():
    model = tokou.for_servant("704700")
    html = tokou_card.target_html(model)
    assert "{{" not in html
    assert "从者特攻对象" in html and "多重特攻" in html
    assert "特攻从者--人类威胁，混沌，神性" in html
    assert "特攻从者--混沌，神性" in html and "50 位" in html
    assert "省略" in html
    # 头像数量：1 身份 + 100 目标（含 class 图标，不再截断二重组合）
    assert html.count("../assets/face_") == 1 + 100
    assert html.count('class="cic"') == 1 + 100
    assert 'class="more"' in html
    for g in tokou.combo_groups(model)["groups"]:
        if g.get("omitted"):
            assert f"等 {int(g['omitted'])} 位" in html
    assert "等 22 位" not in html
    assert '<div class="grid">' in html
    assert 'class="note"' not in html
    # 日服角标仍在头像上、职阶图标在左上角（模板样式约束）
    from pathlib import Path as _P
    tpl = (_P(__file__).resolve().parent.parent / "templates" / "tokou_card.html").read_text(
        encoding="utf-8")
    assert ".cell .cic{position:absolute;left:3px;top:3px" in tpl
    assert "bottom:20px" in tpl
    # 类别筛选卡显示全部，不省略
    chaos = tokou.find_category("混沌")
    html = tokou_card.target_html(model, category=chaos)
    assert "筛选类别：混沌" in html
    assert "特攻从者--混沌" in html
    g = tokou.combo_groups(model, chaos)["groups"][0]
    assert html.count("../assets/face_") == 1 + int(g["total"])
    assert html.count('class="cic"') == 1 + int(g["total"])
    assert "省略" not in html and 'class="more"' not in html
    assert "../assets/cls_saber.png" in html
    # 职阶图标按星级着色：3 星银、1/2 星铜
    assert "cls_" in html and ("_silver.png" in html) and ("_bronze.png" in html)
    # 文字版
    text = tokou.format_targets(model)
    assert "【从者特攻】阿尔托莉雅·卡斯特" in text
    assert "特攻从者--人类威胁，混沌，神性　5 位" in text
    assert "省略" in text
    text_chaos = tokou.format_targets(model, category=chaos)
    assert "筛选类别：混沌" in text_chaos


def test_universal_and_state_target_texts():
    kama = tokou.for_servant("1101100")
    assert tokou.format_targets(kama) == "迦摩是万物特攻从者"
    # 非万物状态目标：没有固定名单时给出说明而不是假头像
    chiyo = tokou.for_servant("602900")
    text = tokou.format_targets(chiyo)
    assert "诅咒" in text and "状态特攻" in text
    chiyo_html = tokou_card.target_html(chiyo)
    assert "状态特攻" in chiyo_html and "诅咒" in chiyo_html
    # 全形态/普通卡片通用：未知从者
    assert tokou.for_servant("999999") is None


def test_custom_servant_alias_resolution():
    from core import aliases, db

    assert aliases.add(aliases.SCOPE, "汇呆", "servant", "704700",
                       "阿尔托莉雅·卡斯特") == "ok"
    assert [r["id"] for r in db.find_servants("汇呆")] == ["704700"]
    # 带星级/职阶前缀也能走自定义别名
    assert [r["id"] for r in db.find_servants("五星狂汇呆")] == ["704700"]
    # 内置别名仍正常
    assert [r["id"] for r in db.find_servants("C呆")] == ["504500"]


def test_class_asset_rarity_colors():
    from core.trait_card import class_asset

    assert class_asset("saber", 5) == "cls_saber.png"
    assert class_asset("saber", 4) == "cls_saber.png"
    assert class_asset("saber", 3) == "cls_saber_silver.png"
    assert class_asset("saber", 2) == "cls_saber_bronze.png"
    assert class_asset("saber", 1) == "cls_saber_bronze.png"
    # 无对应彩色文件时回退原版
    assert class_asset("dummy-class", 3) == "cls_unknown.png"


def test_tokou_command_registration():
    from pathlib import Path

    src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((Path(__file__).resolve().parent.parent / "commands").glob("*.py")))
    assert '@sv.on_command("特攻", block=True)' in src
    assert '@sv.on_fullmatch("特攻", block=True)' not in src
    assert '@sv.on_fullmatch("特攻从者"' not in src
    # fgo从者特攻 / fgo从者特攻对象 都由既有「从者」指令承接
    assert '@sv.on_command("从者特攻对象"' not in src
    assert 'name.startswith("特攻对象")' in src
    assert 'name.startswith("特攻")' in src
    assert "_send_tokou_object_arg" in src and "_send_tokou_category_arg" in src
    assert "tokou.parse_target_query" not in src
    assert "split_class_filter" in src

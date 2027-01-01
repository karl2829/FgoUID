# -*- coding: utf-8 -*-
"""特性索引 / 特性成员模型与卡片。"""
from __future__ import annotations

from core import parsing, trait, trait_card


def test_trait_index_has_extra_combos():
    items = trait.index()
    assert len(items) == 73
    assert trait.hidden_count() == 16
    assert trait.total_traits() == 89
    names = {it["name"] for it in items}
    assert {"龙", "神性", "混沌", "中庸"} <= names
    # 不展示的常用项仍在契约里，只是索引卡隐藏
    assert not ({"持有灵衣之人", "火玛丽", "MoonCancer", "秩序的女性"} & names)
    full = {it["name"] for it in trait.index(include_hidden=True)}
    assert len(full) == 89
    assert {"持有灵衣之人", "MoonCancer", "秩序的女性"} <= full
    assert trait.total_servants() > 400


def test_trait_find_exact_alias_and_parentheses():
    dragon = trait.find("龙")
    assert dragon and dragon["count"] > 0
    assert dragon["servants"]
    assert trait.find("dragon")["name"] == "龙"
    zebra = trait.find("动物特性")
    assert zebra and zebra["name"] == "兽科从者"
    assert trait.find("兽科从者")["name"] == "兽科从者"
    # 玩家俗称「兽科」= 魔兽型从者；兽科从者仍可用全名/动物特性查
    beast = trait.find("兽科")
    assert beast and beast["name"] == "魔兽型从者"
    assert "兽科" in beast["aliases"]
    assert beast["count"] == 33
    assert trait.find("兽科从者")["count"] == 60
    # 隐藏项仍可查询
    assert trait.find("持有灵衣之人")["count"] > 0
    assert trait.find("性别不明(凯妮斯型)")["name"] == "性别不明（凯妮斯型）"
    assert trait.find("不存在的特性") is None


def test_trait_member_note_does_not_mark_base_as_partial():
    order = trait.find("秩序")
    assert order
    alice = next(s for s in order["servants"] if s["name"].startswith("阿尔托莉雅·潘德拉贡"))
    assert alice["note"] == ""
    # 只部分形态拥有的成员才带 note
    chaotic = trait.find("混沌")
    assert any("仅部分形态" in (s.get("note") or "") for s in chaotic["servants"])


def test_trait_member_groups_are_sorted_by_class_rank():
    serv = trait.find("龙")["servants"]
    ranks = [int(s["class_rank"]) if s.get("class_rank") is not None else 999 for s in serv]
    assert ranks == sorted(ranks)


def test_trait_text_fallback():
    items = trait.index()
    text = trait.format_index(items, trait.hidden_count(), trait.total_servants())
    assert "【特性索引】" in text and "龙（" in text
    assert "未展示 16 个" in text
    assert "魔兽型从者（兽科）" in text
    assert "持有灵衣之人" not in text
    members = trait.format_members(trait.find("龙"))
    assert "【特性：龙】" in members and "弓兵" in members and "仅日服" in members
    # 超过 100 位时标注未展示完全；按职阶筛选后标注筛选范围
    big = trait.format_members(trait.find("人型"))
    assert "仅显示前 100 位" in big and "未展示完全" in big
    filtered = trait.format_members(trait.find("人型"), "saber", "剑士")
    assert "已按职阶筛选：剑士" in filtered and "仅看 剑士" in filtered


def test_trait_query_parser_supports_new_suffix_and_filter():
    assert trait.parse_query("兽科特性从者") == ("兽科", None, None)
    assert trait.parse_query("龙特性从者") == ("龙", None, None)
    assert trait.parse_query("兽科特性从者 常规七骑") == ("兽科", "normal7", "常规七骑")
    assert trait.parse_query("龙特性从者 ex1") == ("龙", "ex1", "EX1")
    assert trait.parse_query("特性从者") is None
    assert trait.parse_query("龙从者") is None
    assert trait.parse_query("持有龙从者") is None


def test_class_filters_and_ex_groups():
    for token, key in [
        ("常规七骑", "normal7"), ("常规", "normal7"), ("七骑", "normal7"),
        ("剑", "saber"), ("剑士", "saber"), ("saber", "saber"),
        ("盾", "shielder"), ("仇", "avenger"), ("尺", "ruler"),
        ("月癌", "mooncancer"), ("丑", "alterego"), ("ae", "alterego"),
        ("伪", "pretender"), ("外", "foreigner"), ("兽", "beast"),
        ("ex", "ex"), ("ex1", "ex1"), ("ex2", "ex2"),
    ]:
        assert parsing.parse_class_filter(token) == key, token
    assert parsing.parse_class_filter("不存在的职阶") is None
    # EX1 = 盾/仇/尺/月癌；EX2 = 丑/伪/外/兽
    assert parsing.class_filter_matches("shielder", "ex1")
    assert parsing.class_filter_matches("moonCancer", "ex1")
    assert parsing.class_filter_matches("beastI", "ex2")
    assert parsing.class_filter_matches("alterEgo", "ex2")
    assert not parsing.class_filter_matches("saber", "ex1")
    assert parsing.class_filter_matches("saber", "normal7")
    assert not parsing.class_filter_matches("ruler", "normal7")
    assert parsing.split_class_filter("兽科从者 常规七骑") == (
        "兽科从者", "normal7", "常规七骑")

    item = trait.find("人型")
    human_total = len(item["servants"])
    sel = parsing.select_servants(item["servants"])
    assert sel["total"] == human_total and sel["matched"] == human_total
    assert (sel["shown"] == 100 and sel["truncated"]
            and sel["hidden"] == max(0, human_total - 100))
    sword = parsing.select_servants(item["servants"], "saber")
    assert sword["matched"] > 0 and sword["matched"] < 100
    assert all(s["class"] == "saber" for s in sword["servants"])
    ex1 = parsing.select_servants(item["servants"], "ex1")
    assert {s["class"] for s in ex1["servants"]} <= {
        "shielder", "ruler", "avenger", "moonCancer"}
    ex2 = parsing.select_servants(item["servants"], "ex2")
    assert all(str(s["class"]).lower() in {"alterego", "pretender", "foreigner"}
               or str(s["class"]).lower().startswith("beast")
               for s in ex2["servants"])


def test_trait_command_registration_and_known_subcommands():
    from pathlib import Path

    src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((Path(__file__).resolve().parent.parent / "commands").glob("*.py")))
    assert '@sv.on_fullmatch("特性", block=True)' in src
    assert '@sv.on_fullmatch("特性索引"' not in src
    assert '"特性", "特攻"' in src
    assert '@sv.on_command("从者特攻对象"' not in src
    assert 'name.startswith("特性")' in src
    assert 'name.startswith("特攻")' in src
    assert "trait.parse_query" in src


def test_heavy_cards_pre_use_std_to_avoid_double_render():
    assert trait_card.pre_quality("hd", 80) == "hd"
    assert trait_card.pre_quality("hd", 81) == "std"
    assert trait_card.pre_quality("hd", 100) == "std"
    assert trait_card.pre_quality("std", 500) == "std"
    assert trait_card.pre_quality("lite", 500) == "lite"


def test_trait_cards_have_no_placeholders_or_personal_time():
    items = trait.index()
    html = trait_card.index_html(items, trait.total_servants(), trait.hidden_count())
    assert "{{" not in html
    assert "特性索引" in html and "龙" in html
    assert (f"收录 {trait.total_servants()} 位从者" in html
            and f"{trait.hidden_count()} 个特性未展示" in html)
    assert "魔兽型从者（兽科）" in html
    assert "持有灵衣之人" not in html
    assert "数据截至" not in html
    assert "fgo-wiki" in html and "TYPE-MOON" in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html
    # 索引：四段粗分（0-9/A-G、H-N、O-T、U-Z），顶部索引条 + 分组标题
    assert 'class="tidx"' in html and "0–9 / A–G" in html
    assert html.count('class="tgrp"') == 4
    assert "<b>0–9 / A–G</b><em>15</em>" in html
    assert "<b>H–N</b><em>17</em>" in html
    assert "<b>O–T</b><em>20</em>" in html
    assert "<b>U–Z</b><em>21</em>" in html
    # 中文按拼音首字母归档（阿→A、龙→L、鬼→G），组内不是原始 Unicode 顺序
    a = html.index("阿尔戈号相关")
    g = html.index("鬼")
    assert a < g

    # 特殊职阶/特别特性名显示为中文（查询 key 不变）
    alt = trait.find("Alterego")
    assert alt and alt["name"] == "Alterego"
    assert trait.display_name(alt) == "他人格"
    alt_html = trait_card.members_html(alt)
    assert "他人格" in alt_html and "Alterego" not in alt_html
    assert trait.display_name(trait.find("月之癌")) == "月之癌"

    html = trait_card.members_html(trait.find("龙"))
    assert "{{" not in html
    assert "从者特性 · 龙" in html
    assert "弓兵" in html and "cls_archer.png" in html
    assert '<div class="grid">' in html and '<div class="cell">' in html
    assert "../assets/face_" in html
    assert 'class="note"' not in html
    assert "fgo持有" not in html
    assert "数据截至" not in html

    # 超过 100 位：只放前 100 个头像，顶部有未展示完全提醒
    human = trait.find("人型")
    big = trait_card.members_html(human)
    assert big.count("../assets/face_") == 100
    assert '<div class="warn">' in big and "未展示完全" in big
    assert "仅展示前 100 位" in big
    assert f"另有 {max(0, len(human['servants']) - 100)} 位未展示" in big
    # 按职阶筛选：顶部标明筛选范围
    sword = trait_card.members_html(trait.find("人型"), "saber", "剑士")
    assert sword.count("../assets/face_") == 58
    assert '<div class="warn">' in sword
    assert "已按职阶筛选：剑士" in sword and "仅看 剑士" in sword
    assert "常规七骑" in sword and "ex2" in sword


def test_trait_card_form_marker_and_legend_not_avatar_overlay():
    it = trait.find("兽科从者")
    s = next(x for x in it["servants"] if x["name"] == "斯卡哈")
    html = trait_card.avatar_grid([s])
    assert '<span class="fm">④</span>' in html
    assert 'class="legend"' in html
    assert "战斗形象「穿刺兔女郎」" in html
    assert "战斗形象「第1阶段」" not in html

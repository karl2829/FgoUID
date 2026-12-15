# -*- coding: utf-8 -*-
"""特性索引 / 特性成员模型与卡片。"""
from __future__ import annotations

from core import trait, trait_card


def test_trait_index_has_extra_combos():
    items = trait.index()
    assert len(items) >= 80
    names = {it["name"] for it in items}
    assert {"龙", "神性", "混沌", "中庸"} <= names
    assert trait.total_servants() > 400


def test_trait_find_exact_alias_and_parentheses():
    dragon = trait.find("龙")
    assert dragon and dragon["count"] > 0
    assert dragon["servants"]
    assert trait.find("dragon")["name"] == "龙"
    zebra = trait.find("动物特性")
    assert zebra and zebra["name"] == "兽科从者"
    assert trait.find("兽科从者")["name"] == "兽科从者"
    assert trait.find("兽科")["name"] == "兽科从者"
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
    text = trait.format_index(items)
    assert "【特性索引】" in text and "龙（" in text
    members = trait.format_members(trait.find("龙"))
    assert "【特性：龙】" in members and "弓兵" in members and "仅日服" in members


def test_trait_query_parser_supports_new_suffix():
    assert trait.parse_query("兽科特性从者") == "兽科"
    assert trait.parse_query("龙特性从者") == "龙"
    assert trait.parse_query("特性从者") is None
    assert trait.parse_query("龙从者") is None
    assert trait.parse_query("持有龙从者") is None


def test_trait_command_registration_and_known_subcommands():
    from pathlib import Path

    src = (Path(__file__).resolve().parent.parent / "__init__.py").read_text(encoding="utf-8")
    assert '@sv.on_fullmatch("特性", block=True)' in src
    assert '@sv.on_fullmatch("特性索引"' not in src
    assert '"特性", "特攻"' in src
    assert '@sv.on_command("从者特攻对象"' not in src
    assert 'name.startswith("特性")' in src
    assert 'name.startswith("特攻")' in src
    assert "trait.parse_query" in src


def test_heavy_cards_pre_use_std_to_avoid_double_render():
    assert trait_card.pre_quality("hd", 89) == "hd"
    assert trait_card.pre_quality("hd", 151) == "std"
    assert trait_card.pre_quality("std", 500) == "std"
    assert trait_card.pre_quality("lite", 500) == "lite"


def test_trait_cards_have_no_placeholders_or_personal_time():
    items = trait.index()
    html = trait_card.index_html(items, trait.total_servants())
    assert "{{" not in html
    assert "特性索引" in html and "龙" in html
    assert "数据截至" not in html
    assert "fgo-wiki" in html and "TYPE-MOON" in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html

    html = trait_card.members_html(trait.find("龙"))
    assert "{{" not in html
    assert "从者特性 · 龙" in html
    assert "弓兵" in html and "cls_archer.png" in html
    assert '<div class="grid">' in html and '<div class="cell">' in html
    assert "../assets/face_" in html
    assert "日服 = 仅日服实装" in html
    assert "fgo特性" in html and "fgo持有" not in html
    assert "数据截至" not in html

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


def test_trait_query_parser_supports_holding_and_从者_ending_names():
    def resolve(q):
        req = trait.parse_query(q)
        assert req is not None, q
        for cand in req[1]:
            item = trait.find(cand)
            if item:
                return item
        return None

    assert resolve("龙从者")["name"] == "龙"
    assert resolve("持有龙从者")["name"] == "龙"
    assert resolve("兽科从者")["name"] == "兽科从者"
    assert resolve("持有兽科从者")["name"] == "兽科从者"
    assert resolve("Saber职阶从者")["name"] == "Saber职阶从者"
    assert resolve("持有Saber职阶从者")["name"] == "Saber职阶从者"
    assert trait.parse_query("从者") is None
    assert trait.parse_query("特攻从者") is None


def test_trait_command_registration_and_known_subcommands():
    from pathlib import Path

    src = (Path(__file__).resolve().parent.parent / "__init__.py").read_text(encoding="utf-8")
    assert '@sv.on_fullmatch("特性索引", block=True)' in src
    assert '"特性索引"' in src and '"特攻从者"' in src
    assert '@sv.on_command("从者特攻对象"' not in src
    assert 'name.startswith("特攻对象")' in src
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
    assert "持有特性 · 龙" in html
    assert "弓兵" in html and "cls_archer.png" in html
    assert "日 = 仅日服实装" in html
    assert "数据截至" not in html

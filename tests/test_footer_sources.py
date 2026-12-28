# -*- coding: utf-8 -*-
"""页脚数据来源/版权门禁：每张卡的来源声明必须与 CARD-STYLE/DATA-SOURCES 口径一致。"""
from __future__ import annotations

import re
from pathlib import Path

from core import (calendar_card, ce_card, gacha_card, gacha_expectation_card,
                  help_card, journey_card, news_card, servant_art, servant_detail_card,
                  servant_material_card, tokou_card, trait_card)

ROOT = Path(__file__).resolve().parent.parent
TPL = ROOT / "templates"
COPY = "版权所有　TYPE-MOON / FGO PROJECT"

# 模板里写死的来源部分（「数据来源　X　｜　版权所有…」的 X）
LITERAL = {
    "templates/account_card.html": "游戏登录快照・fgo-wiki・Atlas Academy API",
    "templates/alias_card.html": "fgo-wiki",
    "templates/base_card.html": "fgo-wiki・Atlas Academy API",
    "templates/bond_card.html": "fgo-wiki・Atlas Academy API",
    "templates/bond_list_card.html": "游戏登录快照・fgo-wiki",
    "templates/bond_rank.html": "游戏登录快照・fgo-wiki",
    "templates/coins_card.html": "游戏登录快照・fgo-wiki",
    "templates/collection_card.html": "游戏登录快照・fgo-wiki・Atlas Academy API",
    "templates/daily_card.html": "游戏登录快照・fgo-wiki・Mooncell",
    "templates/draw_ledger_card.html": "游戏登录快照・fgo-wiki・Atlas Academy API",
    "templates/gacha_rank_card.html": "游戏登录快照",
    "templates/item_list_card.html": "游戏登录快照・fgo-wiki・Atlas Academy API",
    "templates/journey_card.html": "{{SOURCES}}",
    "templates/mystic_card.html": "fgo-wiki・Atlas Academy API",
    "templates/profile_card.html": "游戏登录快照・fgo-wiki・Atlas Academy API",
    "templates/quest_clear_card.html": "游戏登录快照・fgo-wiki",
    "templates/quest_config_card.html": "fgo-wiki・Atlas Academy API",
    "templates/material_drop_card.html": "fgo-wiki・Atlas Academy API",
    "templates/recent_record_card.html": "游戏登录快照・fgo-wiki・Atlas Academy API",
    "templates/servant_levels_card.html": "游戏登录快照・fgo-wiki",
    "templates/strengthen_card.html": "fgo-wiki・Atlas Academy API",
    "templates/summary_card.html": "游戏登录快照・fgo-wiki・Atlas Academy API",
    "templates/teams_action.html": "Chaldea・fgo-wiki・Atlas Academy API",
    "templates/teams_card2.html": "Chaldea",
    "templates/timeline_card.html": "游戏登录快照・fgo-wiki",
    "templates/waifu_card.html": "游戏登录快照・fgo-wiki・Atlas Academy API",
    "card/templates/servant_card_data.html": "Atlas Academy API・Mooncell",
}

# 通过占位符/模块常量输出的来源（常量值）
MODULE = {
    "calendar_card.FOOT": (calendar_card.FOOT, "fgo-wiki・游戏官网"),
    "ce_card.FOOTER[l1]": (ce_card.FOOTER["l1"], "fgo-wiki・Atlas Academy API"),
    "gacha_card.FOOTER[l1]": (gacha_card.FOOTER["l1"], "fgo-wiki・游戏官网"),
    "help_card.FOOTER[l1]": (help_card.FOOTER["l1"],
                              "fgo-wiki・Atlas Academy API・Mooncell・Chaldea・游戏登录快照・游戏官网"),
    "news_card.SOURCE": (news_card.SOURCE, "游戏官网"),
    "servant_art.FOOT": (servant_art.FOOT, "fgo-wiki・Atlas Academy API"),
    "servant_detail_card.FOOT": (servant_detail_card.FOOT, "fgo-wiki・Atlas Academy API"),
    "servant_material_card.PUBLIC_FOOT": (servant_material_card.PUBLIC_FOOT,
                                          "fgo-wiki・Atlas Academy API"),
    "servant_material_card.PERSONAL_FOOT": (servant_material_card.PERSONAL_FOOT,
                                            "游戏登录快照・fgo-wiki・Atlas Academy API"),
    "trait_card.FOOT": (trait_card.FOOT, "fgo-wiki"),
    "gacha_expectation_card.FOOT": (gacha_expectation_card.FOOT, "fgo-wiki"),
    "tokou_card.FOOT": (tokou_card.FOOT, "fgo-wiki"),
}


def _split(footer: str) -> str:
    assert "数据来源　" in footer, footer
    left, _, right = footer.partition("　｜　")
    assert left.startswith("数据来源　"), footer
    assert right == COPY, f"版权行不一致: {right!r}"
    return left[len("数据来源　"):]


def test_literal_footers_match_expected_sources():
    seen = set()
    for rel, source in LITERAL.items():
        text = (ROOT / rel).read_text(encoding="utf-8")
        m = re.search(r"数据来源　([^<\n]+?)(?=　｜)", text)
        assert m, f"{rel} 找不到数据来源页脚"
        assert m.group(1) == source, f"{rel}: {m.group(1)!r} != {source!r}"
        assert COPY in text, f"{rel} 缺版权行"
        seen.add(rel)
    # 写死来源的模板都必须登记（防止新卡漏来源/乱写）
    found = set()
    for p in list(TPL.glob("*.html")) + list((ROOT / "card/templates").glob("*.html")):
        text = p.read_text(encoding="utf-8")
        if "数据来源　" in text:
            found.add(str(p.relative_to(ROOT)))
    assert found == seen, f"未登记的页脚模板: {sorted(found - seen)}；登记但无页脚: {sorted(seen - found)}"


def test_module_footer_constants():
    for name, (text, source) in MODULE.items():
        if "｜" in text:
            assert _split(text) == source, f"{name}: {_split(text)!r} != {source!r}"
        else:
            assert text == f"数据来源　{source}", f"{name}: {text!r}"


def test_placeholder_templates_and_settings():
    # 走占位符的模板必须保留占位符，避免来源丢失/只留半边
    expect_ph = {
        "calendar_card.html": "{{FOOT_L}}",
        "ce_card.html": "{{FOOT_L1}}",
        "gacha_card.html": "{{FOOT_L}}",
        "help_card.html": "{{FOOT_L1}}",
        "news_card.html": "{{SOURCE}}",
        "servant_detail_card.html": "{{FOOT}}",
        "servant_material_card.html": "{{FOOT}}",
        "trait_card.html": "{{FOOT}}",
        "gacha_expectation_card.html": "{{FOOT}}",
        "tokou_card.html": "{{FOOT}}",
    }
    for tpl, ph in expect_ph.items():
        assert ph in (TPL / tpl).read_text(encoding="utf-8"), f"{tpl} 缺 {ph}"
    # 旅程来源顺序固定：游戏登录快照 → fgo-wiki → Atlas Academy API
    assert journey_card.JOURNEY_SOURCE_ORDER == ("游戏登录快照", "fgo-wiki", "Atlas Academy API")
    jt = (TPL / "journey_card.html").read_text(encoding="utf-8")
    assert "数据来源　{{SOURCES}}　｜　" + COPY in jt
    # 设置卡没有数据来源，只留版权
    st = (TPL / "settings_card.html").read_text(encoding="utf-8")
    assert "数据来源" not in st and COPY in st
    # 立绘卡：第四张底部叠加来源 + 版权（python 注入）
    at = (TPL / "servant_art_card.html").read_text(encoding="utf-8")
    assert "{{OVERLAY}}" in at and "数据来源" not in at

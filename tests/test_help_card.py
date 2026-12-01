# -*- coding: utf-8 -*-
"""帮助卡：模型结构 + HTML 投影 + 分区配色 + 顶部插画。"""
from core import help_card


def test_model_has_all_sections():
    m = help_card.help_model()
    titles = [s["title"] for s in m["sections"]]
    assert titles == ["WIKI 查询", "Chaldea 阵容", "个人数据", "趣味", "设置"]


def test_html_fills_everything():
    html = help_card.help_html(help_card.help_model())
    assert "{{" not in html
    assert "指令帮助" in html


def test_sections_have_distinct_colors():
    m = help_card.help_model()
    colors = [s.get("color") for s in m["sections"]]
    assert all(colors), colors
    assert len(set(colors)) == len(colors)      # 五区各不相同


def test_section_color_reaches_html():
    html = help_card.help_html(help_card.help_model())
    assert 'style="--ac:' in html


def test_hero_placeholder_present():
    html = help_card.help_html(help_card.help_model())
    assert "help_hero.png" in html


def test_still_lists_key_commands():
    html = help_card.help_html(help_card.help_model())
    for key in ("fgo导入", "fgo刷新", "fgo档案", "fgo抽卡记录", "fgo今日老婆"):
        assert key in html

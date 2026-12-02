# -*- coding: utf-8 -*-
"""帮助卡：模型结构 + HTML 投影 + 分区配色 + 顶部插画。"""
from core import help_card


def test_model_has_all_sections():
    m = help_card.help_model()
    titles = [s["title"] for s in m["sections"]]
    assert titles == ["WIKI 查询", "Chaldea 阵容", "账号数据", "抽卡分析", "其它"]


def test_html_fills_everything():
    html = help_card.help_html(help_card.help_model())
    assert "{{" not in html
    assert "指令帮助" in html


def test_sections_alternate_two_colors():
    """金 / 蓝交替，不是五个颜色各不同。"""
    m = help_card.help_model()
    colors = [s.get("color") for s in m["sections"]]
    assert colors == ["#E3C36B", "#7FB8E8", "#E3C36B", "#E3C36B", "#7FB8E8"]


def test_section_color_reaches_html():
    html = help_card.help_html(help_card.help_model())
    assert 'style="--ac:' in html


def test_banner_is_full_width_and_has_text_overlay():
    html = help_card.help_html(help_card.help_model())
    assert "help_banner.png" in html
    assert 'class="hero-bot"' in html          # 标题与统计压在图里
    assert 'class="hero-stats"' in html


def test_still_lists_key_commands():
    html = help_card.help_html(help_card.help_model())
    for key in ("fgo导入", "fgo刷新", "fgo档案", "fgo抽卡记录", "fgo今日老婆"):
        assert key in html


def test_tiles_are_four_per_row():
    """每个区块都是一排 4 个方形指令卡。"""
    html = help_card.help_html(help_card.help_model())
    for sec in help_card.help_model()["sections"]:
        assert len(sec["items"]) == 4, sec["title"]
    assert html.count('class="tiles"') == 5
    assert html.count('class="tile"') == 20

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


def test_sections_alternate_two_colors():
    """金 / 蓝交替，不是五个颜色各不同。"""
    m = help_card.help_model()
    colors = [s.get("color") for s in m["sections"]]
    assert colors == ["#E3C36B", "#7FB8E8", "#E3C36B", "#7FB8E8", "#E3C36B"]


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
    for key in ("fgo导入", "fgo刷新", "fgo档案", "fgo旅程记录", "fgo抽卡记录", "fgo今日老婆"):
        assert key in html


def test_wiki_and_teams_are_two_per_row():
    """WIKI 查询 / Chaldea 阵容 用两列卡片，其余仍是列表。"""
    secs = {s["title"]: s for s in help_card.help_model()["sections"]}
    for title in ("WIKI 查询", "Chaldea 阵容"):
        assert secs[title]["kind"] == "grid", title
        assert secs[title]["cols"] == 2, title


def test_account_layout_rows_of_three():
    """个人数据：3 个一行，共 19 条。"""
    sec = {s["title"]: s for s in help_card.help_model()["sections"]}["个人数据"]
    assert sec["cols"] == 3
    keys = [i["k"] for i in sec["items"]]
    assert keys[:3] == ["fgo导入", "fgo抽卡记录", "fgo抽卡明细"]
    assert keys[3:6] == ["fgo年抽卡记录", "fgo全部抽卡记录", "fgo抽卡时间轴"]
    assert keys[6:9] == ["fgo抽卡排行", "fgo档案", "fgo旅程记录"]
    assert keys[9:12] == ["fgo我的图鉴", "fgo我的羁绊 [职阶] [全部]", "fgo我的从者"]
    assert keys[12:15] == ["fgo我的百级从者", "fgo羁绊户口 [职阶/户口数]", "fgo我的硬币"]
    assert keys[15:] == ["fgo登录", "fgo刷新", "fgo登出", "fgo周常"]


def test_fun_has_yearend():
    sec = {s["title"]: s for s in help_card.help_model()["sections"]}["趣味"]
    items = {i["k"]: i for i in sec["items"]}
    assert "fgo今日老婆" in items
    assert items["fgo年终总结"]["on"] is True


def test_footer_lists_six_sources():
    """页尾只允许 6 个固定来源名（小写/固定写法，见 CARD-STYLE 第〇节）。"""
    ft = help_card.help_model()["footer"]
    for src in ("fgo-wiki", "Atlas Academy API", "Mooncell", "Chaldea",
                "游戏登录快照", "游戏官网"):
        assert src in ft["l1"]


def test_grid_cells_keep_column_width():
    """不满一行的最后几项保持 1/N 宽，不撑满整行。"""
    html = help_card.help_html(help_card.help_model())
    assert "width:320px" in html          # 三列
    assert "width:486px" in html or "width:485px" in html   # 两列


def test_stats_use_single_row_servant_table():
    """帮助卡计数不能再查已删除的 servants 视图（曾静默归零）。"""
    c = help_card._counts_by_region()
    assert c["CN"]["servants"] > 400
    assert c["JP"]["servants"] >= c["CN"]["servants"]
    assert c["CN"]["ce"] > 2000
    assert c["JP"]["ce"] >= c["CN"]["ce"]

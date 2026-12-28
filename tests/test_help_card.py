# -*- coding: utf-8 -*-
"""帮助卡：模型结构 + HTML 投影 + 按模块分组 + 顶部插画。"""
import re

from core import help_card

SECTION_TITLES = [
    "WIKI 查询", "卡池 / 活动", "Chaldea 阵容", "个人数据",
    "抽卡记录", "数据汇总 / 趣味", "登录 / 导入", "设置 / 运维",
]


def test_model_has_all_module_sections():
    m = help_card.help_model()
    titles = [s["title"] for s in m["sections"]]
    assert titles == SECTION_TITLES


def test_html_fills_everything():
    html = help_card.help_html(help_card.help_model())
    assert "{{" not in html
    assert "指令帮助" in html


def test_sections_alternate_two_colors():
    """金 / 蓝交替，按模块分段。"""
    m = help_card.help_model()
    colors = [s.get("color") for s in m["sections"]]
    assert colors == ["#E3C36B", "#7FB8E8"] * 4


def test_section_color_reaches_html():
    html = help_card.help_html(help_card.help_model())
    assert 'style="--ac:' in html


def test_banner_is_full_width_and_has_text_overlay():
    html = help_card.help_html(help_card.help_model())
    assert "help_banner.png" in html
    assert 'class="hero-bot"' in html          # 标题与统计压在图里
    assert 'class="hero-stats"' in html


def test_still_lists_key_commands_by_module():
    html = help_card.help_html(help_card.help_model())
    for key in (
        # wiki-data / alias / bond-bonus / gacha-event
        "fgo从者", "fgo礼装", "fgo御主衣服", "fgo从者技能", "fgo待强化", "fgo强化",
        "fgo立绘", "fgo特性", "fgo特攻", "fgo从者特攻对象", "fgo素材",
        "fgo从者素材", "fgo抽卡期望",
        "fgo羁绊加成", "fgo羁绊户口", "fgo别名", "fgo活动", "fgo日历", "fgo卡池",
        # Chaldea
        "fgo阵容", "fgo阵容配置", "fgo阵容敌方配置", "fgo阵容 狂冠/ex1冠", "fgo阵容 N操作",
        # profile
        "fgo档案", "fgo我的档案", "fgo周常", "fgo我的图鉴", "fgo我的羁绊",
        "fgo我的从者", "fgo我的百级从者", "fgo我的硬币", "fgo我的道具", "fgo我的通关",
        "fgo从者素材规划",
        # gacha-history
        "fgo抽卡记录", "fgo抽卡明细", "fgo全部抽卡记录", "fgo抽卡时间轴", "fgo抽卡排行",
        # summary / fun
        "fgo旅程记录", "fgo年终总结", "fgo今日老婆",
        # login-import
        "fgo登录", "fgo确认", "fgo导入", "fgo导入帮助", "fgo刷新", "fgo登出",
        # settings / ops
        "fgo设置", "fgo设置抽卡记录", "fgo下载资源", "fgo拉黑",
        "fgo解黑", "fgo黑名单", "fgo诊断", "fgo测试",
        "fgo公告测试",
    ):
        assert key in html, key


def test_descriptions_are_short():
    """指令说明保持一行短句，便于快速浏览。"""
    for sec in help_card.help_model()["sections"]:
        for item in sec["items"]:
            title = re.sub(r"&[a-z]+;", "x", item["t"])
            assert len(title) <= 18, (item["k"], title)
            assert item.get("i"), item["k"]


def test_grids_use_module_appropriate_columns():
    secs = {s["title"]: s for s in help_card.help_model()["sections"]}
    assert all(sec["cols"] == 3 for sec in secs.values())


def test_footer_lists_six_sources():
    """页尾只允许 6 个固定来源名（小写/固定写法，见 CARD-STYLE 第〇节）。"""
    ft = help_card.help_model()["footer"]
    for src in ("fgo-wiki", "Atlas Academy API", "Mooncell", "Chaldea",
                "游戏登录快照", "游戏官网"):
        assert src in ft["l1"]
    assert "・" in ft["l1"] and "·" not in ft["l1"]


def test_section_header_has_avatar_and_rule_without_subtitle():
    html = help_card.help_html(help_card.help_model())
    assert 'class="avatar"' in html
    assert 'class="sno"' not in html
    assert 'class="sub"' not in html
    assert 'class="hline"' in html
    assert "assets/help_avatars/100100.png" in html
    assert [sec["avatar"] for sec in help_card.help_model()["sections"]] == [
        "100100", "302000", "202600", "402700",
        "504500", "601800", "702400", "100200",
    ]
    for sec in help_card.help_model()["sections"]:
        assert "sub" not in sec


def test_subtitle_does_not_repeat_data_sources():
    sub = help_card.help_model()["header"]["sub"]
    assert "数据" not in sub and "fgo-wiki" not in sub


def test_grid_cells_keep_column_width():
    """不满一行的最后几项保持 1/N 宽，不撑满整行。"""
    html = help_card.help_html(help_card.help_model())
    assert "width:316px" in html
    assert "width:456px" not in html and "width:320px" not in html
    assert 'class="ico"' in html and "assets/help_icons/" in html


def test_stats_use_single_row_servant_table():
    """帮助卡计数不能再查已删除的 servants 视图（曾静默归零）。"""
    c = help_card._counts_by_region()
    assert c["CN"]["servants"] > 400
    assert c["JP"]["servants"] >= c["CN"]["servants"]
    assert c["CN"]["ce"] > 2000
    assert c["JP"]["ce"] >= c["CN"]["ce"]


def test_removed_low_value_commands_hidden():
    """帮助卡不再展示低优先级指令。"""
    html = help_card.help_html(help_card.help_model())
    for key in ("fgo羁绊礼装", "fgo年抽卡记录",
                "fgo今日老公", "fgo问题列表", "fgo问题"):
        assert key not in html, key


def test_help_icons_are_bundled_open_source_assets():
    icons = help_card.PKG / "assets" / "help_icons"
    avatars = help_card.PKG / "assets" / "help_avatars"
    for sec in help_card.help_model()["sections"]:
        assert sec.get("avatar") and (avatars / f"{sec['avatar']}.png").is_file(), sec["avatar"]
        for item in sec["items"]:
            assert (icons / f"{item['i']}.png").is_file(), item["i"]
    assert (icons / "README.md").is_file() and (icons / "LICENSE").is_file()
    assert (avatars / "README.md").is_file()


def test_copy_fix_and_import_before_login():
    """常驻戴冠战文案与登录/导入顺序按 2026-12-18 用户确认版式。"""
    secs = {s["title"]: s for s in help_card.help_model()["sections"]}
    crown = [it for it in secs["Chaldea 阵容"]["items"] if it["t"] == "常驻戴冠战"]
    assert len(crown) == 1 and crown[0]["k"] == "fgo阵容 狂冠/ex1冠"
    assert all(it["t"] != "额外职阶戴冠战" for it in secs["Chaldea 阵容"]["items"])
    login = [it["t"] for it in secs["登录 / 导入"]["items"]]
    assert login == ["抓包导入", "扫码登录", "增量刷新", "解绑登出"]

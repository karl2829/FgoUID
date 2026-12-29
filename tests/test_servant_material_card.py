# -*- coding: utf-8 -*-
"""从者素材卡面：公共四段、个人绿/红、回退提示、页脚与占位符。"""
from __future__ import annotations

import re

from core import servant_material, servant_material_card


def _public():
    return servant_material.build("106500")


def _personal(holdings=None):
    owner = {"name": "测试御主", "name_html": "测试御主", "uid": "123",
             "region_cn": "安卓", "face": "master_face_equip00001.png",
             "face_url": "", "push_name": "", "master_face": "master_face_equip00001.png"}
    return servant_material.build(
        "106500", holdings=holdings, owner=owner, saved_at=1797969600, personal=True)


def test_public_card_has_four_sections_and_no_personal_marks():
    model = _public()
    html = servant_material_card.build_html(model)
    assert "从者素材需求" in html and model["servant"]["name"] in html
    for text in ("灵基再临", "技能强化", "再临与技能总计", "追加技能强化"):
        assert text in html
    assert "剑阶银棋" in html and "剑之辉石" in html and "追加技能" in html
    assert "1.676亿" in html and "5440万" in html and "440万" in html
    if model["servant"].get("jp_only"):
        assert "日服先行" in html and "素材数据：日服" in html
    else:
        assert "日服先行" not in html and "素材数据：日服" not in html
    assert 'class="tile ok"' not in html and 'class="tile bad"' not in html
    assert "个人道具截至" not in html and "我的持有" not in html
    assert '<div class="owner-row">' not in html
    assert '<div class="hero-master">' not in html
    assert 'class="hero-servant"' in html
    assert "数据来源　fgo-wiki・Atlas Academy API" in html
    assert "游戏登录快照" not in html
    assert "{{" not in html and 'src=""' not in html
    assert html.count('class="stage total"') == 4
    assert 'src="../assets/cls_saber.png"' in html


def test_public_card_has_servant_face_and_two_column_stage_grid():
    m = _public()
    face = m["servant"]["face"]
    html = servant_material_card.build_html(m, {face})
    assert f'src="../assets/{face}"' in html
    assert '<img class="clsm" src="../assets/cls_saber.png">' in html
    assert 'clsbadge' not in html and 'clsn' not in html
    assert "剑士" not in html                     # 顶部职阶图标替代职阶文字
    assert html.count('class="stage-grid"') == 3
    assert html.count('class="stage total"') == 4
    assert "hero-name" in html and "hero-jp" in html
    # 未拿到头像时退化为职阶图标，不再顶部重复
    fallback = servant_material_card.build_html(m)
    assert 'class="fallback"' in fallback
    assert 'clsbadge' not in fallback and '<img class="clsm"' not in fallback


def test_class_icon_replaces_ruler_text_without_duplicate():
    m = servant_material.build("900100")
    html = servant_material_card.build_html(m)
    assert "裁定者" not in html
    assert 'class="fallback"' in html
    assert 'cls_ruler.png' in html


def test_qp_is_independent_slot_and_materials_stay_one_line():
    html = servant_material_card.build_html(_public())
    assert 'class="qpcell"' in html
    assert 'class="qpcell ok"' not in html and 'class="qpcell bad"' not in html
    rows = [r for sec in _public()["sections"] for r in sec["rows"]]
    row4 = next(r for r in rows if len([t for t in r["tiles"] if not t.get("is_qp")]) == 3)
    h4 = servant_material_card._row_html(row4, set())
    before_qp = h4.split('<div class="qpcell')[0]
    assert before_qp.count('<div class="tile"') == 3
    assert h4.count('<div class="tile"') == 4       # 3 素材 + 1 QP
    assert 'class="qpcell"' in h4
    ruler = servant_material.build("900100")
    rows5 = [r for sec in ruler["sections"] for r in sec["rows"]]
    row5 = next(r for r in rows5 if len([t for t in r["tiles"] if not t.get("is_qp")]) == 4)
    h5 = servant_material_card._row_html(row5, set())
    assert h5.split('<div class="qpcell')[0].count('<div class="tile"') == 4
    assert h5.count('<div class="tile"') == 5
    assert "骑阶银棋" in h5 and "QP" in h5
    tpl = servant_material_card.TEMPLATE.read_text(encoding="utf-8")
    assert ".stage.n2" not in tpl and ".stage.n4" not in tpl and ".stage.n5" not in tpl
    assert ".stage-grid .stage .tiles{flex-wrap:nowrap;gap:4px 4px}" in tpl
    assert ".stage-grid .stage .tiles .tile{flex:1 1 0;padding:3px 1px;gap:2px}" in tpl
    assert ".qpcell{flex:0 0 52px" in tpl
    assert ".qpcell .nm{display:none}" in tpl


def test_icon_height_matches_public_two_lines_and_personal_three_lines():
    tpl = servant_material_card.TEMPLATE.read_text(encoding="utf-8")
    # 公共版：30px 图标 = 名称+数量两行；个人版：42px = 名称+需求+持有三行
    assert ".ic{width:30px;height:30px;flex:0 0 30px" in tpl
    for sel in (
        ".stage-grid .stage .tiles .tile.ok .ic",
        ".stage-grid .stage .tiles .tile.bad .ic",
        ".stage.total .tiles .tile.ok .ic",
        ".stage.total .tiles .tile.bad .ic",
    ):
        assert sel in tpl
    assert "width:42px;height:42px;flex:0 0 42px" in tpl
    assert ".stage-grid .stage .tiles .tile.ok .ic img" in tpl
    assert "width:42px;height:42px" in tpl
    assert ".nm{font-size:10px" in tpl
    assert ".num{font-size:12.5px" in tpl
    assert ".own{display:block;font-size:9px" in tpl
    # 总计统一主题深蓝底 + 独立深色格
    assert ".stage.total .tile{flex:0 0 136px" in tpl
    assert "rgba(23,39,64,.94)" in tpl
    assert ".stage.total .tile.ok" in tpl and ".stage.total .tile.bad" in tpl


def test_public_card_material_icons_only_when_available():
    model = _public()
    tile = next(t for t in model["sections"][1]["rows"][0]["tiles"] if t["id"] == 6001)
    asset = servant_material_card._icon_asset(tile)
    html = servant_material_card.build_html(model, {asset})
    assert f'src="../assets/{asset}"' in html
    assert '<div class="no">?</div>' in html


def test_personal_card_colors_and_identity():
    holdings = {7001: 5, 7101: 15, 6524: 5, 6001: 10, 1: 167_600_000}
    html = servant_material_card.build_html(_personal(holdings))
    assert "从者素材规划" in html
    assert 'class="tile ok"' in html and 'class="tile bad"' in html
    assert '<span class="own ok">持 5 ✓</span>' in html
    assert '<span class="own bad">持 10 ✗</span>' in html
    assert "测试御主" in html and "UID 123" in html
    assert "个人持有按当前格需求比较" in html
    assert 'class="qpcell ok"' in html
    assert 'class="hero-servant"' in html and 'class="hero-master"' in html
    assert html.count('class="facewrap"') == 1 and html.count('class="owner-face"') == 1
    assert html.index('<div class="hero">') < html.index('<div class="hero-servant"') < html.index('<div class="hero-master"')
    assert 'class="master-kicker"' in html and "我的持有" in html and "逐格比较" in html
    tpl = servant_material_card.TEMPLATE.read_text(encoding="utf-8")
    assert ".owner-row" not in tpl
    assert ".hero-servant{display:flex;align-items:center;gap:22px;flex:1;min-width:0}" in tpl
    assert ".hero-master{display:flex;flex-direction:column;justify-content:center;gap:7px;flex:0 0 316px;" in tpl
    assert "个人道具截至" in html
    assert "数据来源　游戏登录快照・fgo-wiki・Atlas Academy API" in html
    assert "{{" not in html


def test_personal_qp_slot_uses_qp_holding_color():
    assert 'class="qpcell bad"' in servant_material_card.build_html(_personal({1: 0}))
    assert 'class="qpcell ok"' in servant_material_card.build_html(
        _personal({1: 167_600_000}))


def test_personal_fallback_public_with_warning():
    m = servant_material.build(
        "106500", holdings=None, personal=True,
        warning=servant_material.MSG_ITEMS_MISSING)
    html = servant_material_card.build_html(m)
    assert "从者素材规划" in html
    assert "道具数据未同步" in html and "fgo刷新" in html
    assert '<div class="hero-master">' not in html and "个人道具截至" not in html
    assert 'class="tile ok"' not in html and 'class="tile bad"' not in html
    assert "个人持有按当前格需求比较" not in html
    assert "数据来源　fgo-wiki・Atlas Academy API" in html
    assert "{{" not in html


def test_missing_section_renders_empty_message():
    m = servant_material.build("800100")
    html = servant_material_card.build_html(m)
    assert "暂无素材需求数据" in html
    assert "数据不完整" in html
    assert "{{" not in html


def test_personal_long_servant_name_shrinks_to_fit_left_of_master():
    owner = {"name": "测试御主", "name_html": "测试御主", "uid": "123",
             "region_cn": "安卓", "face": "", "face_url": ""}
    m_pub = servant_material.build("204200")
    m_me = servant_material.build(
        "204200", holdings={}, owner=owner, saved_at=1797969600, personal=True)
    pub = re.search(r'hero-name" style="font-size:(\d+)px', servant_material_card.build_html(m_pub))
    me = re.search(r'hero-name" style="font-size:(\d+)px', servant_material_card.build_html(m_me))
    assert pub and int(pub.group(1)) == 38
    assert me and 22 <= int(me.group(1)) < 38

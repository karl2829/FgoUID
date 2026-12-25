# -*- coding: utf-8 -*-
"""从者素材卡面：公共四段、个人绿/红、回退提示、页脚与占位符。"""
from __future__ import annotations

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
    html = servant_material_card.build_html(_public())
    assert "从者素材需求" in html and "罗德·罗格里斯" in html
    for text in ("灵基再临", "技能强化", "再临与技能总计", "追加技能强化"):
        assert text in html
    assert "剑阶银棋" in html and "剑之辉石" in html and "追加技能" in html
    assert "1.676亿" in html and "5440万" in html and "440万" in html
    assert "日服先行" in html and "素材数据：日服" in html
    assert 'class="tile ok"' not in html and 'class="tile bad"' not in html
    assert "个人道具截至" not in html and "我的持有" not in html
    assert '<div class="owner-row">' not in html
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


def test_four_and_five_item_stages_stay_one_line():
    assert 'class="stage n4"' in servant_material_card.build_html(_public())
    html = servant_material_card.build_html(servant_material.build("900100"))
    assert 'class="stage n5"' in html
    tpl = servant_material_card.TEMPLATE.read_text(encoding="utf-8")
    assert ".stage .tiles{flex-wrap:nowrap}" in tpl
    assert ".stage-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 16px}" in tpl
    for n, size in ((2, 40), (3, 36), (4, 24), (5, 22)):
        assert f".stage.n{n} .ic{{width:{size}px;height:{size}px;flex:0 0 {size}px}}" in tpl
    # 总计统一主题深蓝底 + 独立深色格；个人版绿/红覆盖仍在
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
    assert "个人道具截至" in html
    assert '<div class="owner-row">' in html and "测试御主" in html and "UID 123" in html
    assert "个人持有按当前格需求比较" in html
    assert "数据来源　游戏登录快照・fgo-wiki・Atlas Academy API" in html
    assert "{{" not in html


def test_personal_fallback_public_with_warning():
    m = servant_material.build(
        "106500", holdings=None, personal=True,
        warning=servant_material.MSG_ITEMS_MISSING)
    html = servant_material_card.build_html(m)
    assert "从者素材规划" in html
    assert "道具数据未同步" in html and "fgo刷新" in html
    assert '<div class="owner-row">' not in html and "个人道具截至" not in html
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

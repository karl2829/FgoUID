# -*- coding: utf-8 -*-
from core.grand_view import cards_html, icon_for


def _g(i, **kw):
    base = {"cls": "saber", "name": f"从者{i}", "lv": 120, "np": 5,
            "face": f"face_{i}.png", "icon": "cls_saber.png",
            "ces": [{"face": f"ce_{i}.png", "name": "礼装"}]}
    base.update(kw)
    return base


def test_seven_per_row_and_second_row_centered():
    html = cards_html([_g(i) for i in range(9)])
    assert html.count('class="grow"') == 2
    assert html.count('class="gcard"') == 9


def test_card_shows_icon_np_level_name_and_ce():
    html = cards_html([_g(1, name="阿尔托莉雅·潘德拉贡", np=5, lv=120)])
    assert "grandcls_10001.png" in html
    assert "宝具5" in html
    assert "Lv.120" in html
    assert '<div class="glv">Lv.120</div></div><div class="gnm">' in html
    assert "阿尔托莉雅·潘德…" in html
    assert "礼装" not in html          # 去掉“礼装”二字，只留图标
    assert "ce_1.png" in html


def test_grand_icon_maps_class_to_atlas_id():
    assert icon_for({"cls": "saber"}) == (
        "grandcls_10001.png",
        "https://static.atlasacademy.io/JP/ClassIcons/class1_10001.png")
    assert icon_for({"cls": "moonCancer"})[0] == "grandcls_10023.png"
    assert icon_for({"cls": "beast", "icon": "cls_beast.png"})[0] == "cls_beast.png"


def test_empty_grand_is_not_crash():
    assert "未设置冠位编队" in cards_html([])

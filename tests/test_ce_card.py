# -*- coding: utf-8 -*-
"""礼装卡模型：固定等级礼装的效果标签与数值展示。"""
from core import ce_card


def _ce(**kw):
    base = {"id": "1", "name": "纪念礼装", "name_jp": "記念礼装", "cn_released": 1,
            "rarity": 4, "cost": 9, "ce_type": "normal", "effect": ""}
    base.update(kw)
    return base


def _detail(**kw):
    base = {"lv_max": 80, "atk_base": 500, "atk_max": 500,
            "hp_base": 500, "hp_max": 500, "art_url": "https://x/art.png",
            "effects": [{"detail": "效果", "priority": 1}]}
    base.update(kw)
    return base


def test_fixed_level_ce_marks_effect_as_max():
    """ATK/HP 不成长 = 到手即满破，效果应标「满破效果」。"""
    m = ce_card.ce_model(_ce(), _detail())
    assert m["fixed_level"] is True
    html = ce_card.ce_html(m)
    assert "满破效果" in html
    assert "未破效果" not in html
    assert "500 → 500" not in html        # 固定数值不显示成长箭头


def test_growing_ce_keeps_unbroken_and_max_effects():
    m = ce_card.ce_model(
        _ce(id="2", name="万华镜", name_jp="万華鏡"),
        _detail(lv_max=100, atk_base=500, atk_max=2000, hp_base=0, hp_max=0,
                effects=[{"detail": "未破", "priority": 1},
                         {"detail": "满破", "priority": 2}]))
    assert m["fixed_level"] is False
    html = ce_card.ce_html(m)
    assert "未破效果" in html and "满破效果" in html
    assert "500 → 2000" in html


def test_ce_header_has_jp_name_and_no_duplicate_sub():
    m = ce_card.ce_model(_ce(), _detail())
    html = ce_card.ce_html(m)
    assert "記念礼装" in html
    assert 'class="name-jp"' in html
    assert 'class="sub"' not in html

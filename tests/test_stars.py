# -*- coding: utf-8 -*-
"""星级展示：全插件统一 ★N + 稀有度配色（从者卡样式）。"""
from core import stars


def test_text_format_is_star_then_number():
    assert stars.text(5) == "★5"
    assert stars.text(4) == "★4"
    assert stars.text(0) == ""
    assert stars.text(None) == ""


def test_tier_mapping():
    assert stars.tier(5) == "gold"
    assert stars.tier(4) == "gold"
    assert stars.tier(3) == "silver"
    assert stars.tier(2) == "bronze"
    assert stars.tier(1) == "bronze"


def test_colors_match_servant_card():
    assert stars.color(5) == "#FFE9A8"
    assert stars.color(3) == "#C6D1E1"
    assert stars.color(1) == "#D3A077"


def test_span_uses_one_official_row_per_rarity():
    """1★~5★ 各用一张官方解包星级图（整条），不是逐颗拼。"""
    for n in range(1, 6):
        html = stars.span(n)
        assert f"star{n}.png" in html
        assert html.count("<img") == 1
    assert "star6.png" not in stars.span(6)     # 超过 5 也截到 5
    assert "star5.png" in stars.span(6)
    assert stars.span(0) == "" and stars.span(None) == ""


def test_span_extra_style_sets_image_height():
    html = stars.span(4, "font-size:19px")
    assert "font-size:19px" in html and "height:19px" in html

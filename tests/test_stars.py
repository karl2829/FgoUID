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


def test_span_uses_image_per_rarity():
    """5/4★ 金、3★ 银、2★ 及以下 铜，每颗星一张图。"""
    five = stars.span(5)
    assert five.count("star_gold.png") == 5
    four = stars.span(4)
    assert four.count("star_gold.png") == 4
    three = stars.span(3)
    assert three.count("star_silver.png") == 3
    one = stars.span(1)
    assert one.count("star_bronze.png") == 1
    assert stars.span(0) == "" and stars.span(None) == ""


def test_span_extra_style_appended_and_sizes_images():
    html = stars.span(4, "font-size:19px")
    assert "font-size:19px" in html
    assert "width:19px" in html and "height:19px" in html

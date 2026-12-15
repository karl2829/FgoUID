# -*- coding: utf-8 -*-
"""从者立绘卡 HTML：4 格顺序、左下信息、占位与来源。"""
import sys
import types

if "pytakumi" not in sys.modules:
    sys.modules["pytakumi"] = types.SimpleNamespace(html_to_pic=lambda *a, **k: b"")

from core import servant_art, servant_art_card


def test_html_has_four_cells_and_info():
    b = servant_art.build("100100")
    html = servant_art_card.build_html(b)
    assert html.count('class="cell"') == 4
    assert html.count('data-art=') == 4
    assert html.index('data-art="1"') < html.index('data-art="2"') < html.index('data-art="3"') < html.index('data-art="4"')
    assert "阿尔托莉雅" in html
    assert "No.002" in html
    assert "star5.png" in html and "cls_saber.png" in html
    assert 'class="info-left"' in html and 'class="info-right"' in html
    assert "画师" in html and "声优" in html
    assert "数据来源" in html and "版权所有" in html
    assert "{{" not in html


def test_missing_art_placeholders():
    b = servant_art.build("1700100")
    html = servant_art_card.build_html(b)
    assert html.count('data-art=') == 4
    assert html.count("立绘暂缺") == 3


def test_failed_art_falls_back_to_placeholder():
    b = servant_art.build("100100")
    html = servant_art_card.build_html(b, failed={b["arts"][0]["name"]})
    assert html.count("立绘暂缺") == 1

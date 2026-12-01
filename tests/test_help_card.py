# -*- coding: utf-8 -*-
"""帮助卡：模型结构 + HTML 投影（无残留占位符、含上手三步）。"""
from core import help_card


def test_model_has_all_sections():
    m = help_card.help_model()
    titles = [s["title"] for s in m["sections"]]
    assert titles == ["WIKI 查询", "Chaldea 阵容", "个人数据", "趣味", "设置"]


def test_html_fills_everything():
    html = help_card.help_html(help_card.help_model())
    assert "{{" not in html
    assert "指令帮助" in html


def test_steps_rendered():
    html = help_card.help_html(help_card.help_model())
    for key in ("fgo导入", "fgo刷新", "fgo档案"):
        assert key in html


def test_sections_are_numbered():
    html = help_card.help_html(help_card.help_model())
    for n in ("01", "02", "03", "04", "05"):
        assert f'<span class="ix">{n}</span>' in html


def test_version_chip():
    m = help_card.help_model()
    assert m["version"].startswith("v")
    assert m["version"] in help_card.help_html(m)

# -*- coding: utf-8 -*-
"""共享主题层：注入位置/幂等/关闭开关/底纹相对路径与素材存在。"""
from __future__ import annotations

from pathlib import Path

from core import card_theme

ROOT = Path(__file__).resolve().parent.parent


def _html(head="") -> str:
    return f'<!DOCTYPE html><html><head><meta charset="utf-8">{head}</head><body>卡</body></html>'


def test_theme_injected_once_before_head_end(monkeypatch):
    monkeypatch.delenv("FGOUID_THEME", raising=False)
    html = _html("<style>.x{}</style>")
    out = card_theme.inject(html, ROOT / "templates")
    assert out.count(card_theme.MARK) == 1
    assert out.index(card_theme.MARK) < out.index("</head>")
    assert out.endswith("</body></html>")
    # 幂等：再次调用不重复注入
    assert card_theme.inject(out, ROOT / "templates") == out


def test_theme_disabled_or_no_head(monkeypatch):
    monkeypatch.setenv("FGOUID_THEME", "0")
    html = _html()
    assert card_theme.inject(html, ROOT / "templates") == html
    monkeypatch.setenv("FGOUID_THEME", "1")
    assert card_theme.inject("<html><body>无头</body></html>", ROOT / "templates") == "<html><body>无头</body></html>"


def test_theme_css_contains_font_texture_and_tokens(monkeypatch):
    monkeypatch.delenv("FGOUID_THEME", raising=False)
    css = (ROOT / "templates" / "_theme.css").read_text(encoding="utf-8")
    for key in ("--theme-display", "FZXiaoBiaoSong", "__THEME_STARS__", ".theme-title",
                ".inner{", "--theme-panel-1", ".sec-h .bar"):
        assert key in css
    out = card_theme.inject(_html(), ROOT / "templates")
    assert "__THEME_STARS__" not in out
    assert "../assets/theme/stars.png" in out


def test_stars_asset_exists_and_small():
    p = ROOT / "assets" / "theme" / "stars.png"
    assert p.is_file()
    assert p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert p.stat().st_size < 200_000


def test_relative_stars_path_for_card_templates(monkeypatch):
    monkeypatch.delenv("FGOUID_THEME", raising=False)
    out = card_theme.inject(_html(), ROOT / "card" / "templates")
    assert "../../assets/theme/stars.png" in out


def test_theme_covers_all_main_title_forms():
    css = (ROOT / "templates" / "_theme.css").read_text(encoding="utf-8")
    for sel in ("h1", ".title", ".head .name", ".head .t", ".hd-l .name",
                ".theme-title", ".htx .tt", ".sec-h .t", ".sec .t"):
        assert sel in css, sel
    # 裸 .name 主标题必须带 theme-title 标记（模板 / 生成器）
    for rel in ("templates/bond_card.html", "templates/ce_card.html",
                "templates/waifu_card.html", "card/templates/servant_card_data.html"):
        assert "theme-title" in (ROOT / rel).read_text(encoding="utf-8"), rel
    assert 'class="name theme-title"' in (ROOT / "core" / "servant_detail_card.py").read_text(encoding="utf-8")

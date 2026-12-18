# -*- coding: utf-8 -*-
"""卡片共享主题层（2026-12-18）。

把跨卡共用的展示规则（展示字体、星点底纹/顶部氛围光、分区金条、面板描边 token）
集中放在 ``templates/_theme.css``，由 :func:`inject` 在 ``render.render_png`` 渲染前
插入到 HTML 的 ``</head>`` 之前。未注入 / ``FGOUID_THEME=0`` 时模板保持原样，
便于整体回退。底纹 ``assets/theme/stars.png`` 由 ``tools/make_theme_assets.py`` 生成。

注意：各卡卡片图片缓存 key 是渲染前 HTML 的哈希，主题层不参与 hash；改主题后
需按常规清渲染缓存（``tools/deploy.sh`` 每次部署都会清 ``cards/*.img``）。
"""
from __future__ import annotations

import os
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
THEME_CSS = PKG / "templates" / "_theme.css"
STARS = PKG / "assets" / "theme" / "stars.png"
MARK = "/* FGOUID THEME v1 */"
_OFF = ("0", "off", "false", "no")


def enabled() -> bool:
    return os.environ.get("FGOUID_THEME", "1").strip().lower() not in _OFF


def _stars_rel(base: Path) -> str:
    try:
        return os.path.relpath(STARS, base.resolve()).replace(os.sep, "/")
    except (OSError, ValueError):
        return "../assets/theme/stars.png"


def inject(html: str, base: Path) -> str:
    """把主题层 CSS 注入到 ``</head>`` 之前；幂等，缺 ``</head>`` 时原样返回。"""
    if not enabled() or MARK in html or "</head>" not in html or not THEME_CSS.is_file():
        return html
    css = THEME_CSS.read_text(encoding="utf-8").replace("__THEME_STARS__", _stars_rel(Path(base)))
    tag = f'<style data-theme="fgouid">{MARK}\n{css}</style></head>'
    return html.replace("</head>", tag, 1)

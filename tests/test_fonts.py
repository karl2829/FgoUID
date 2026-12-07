# -*- coding: utf-8 -*-
"""随包衬线字体能被加载（没有 gsuid_core 时用 DejaVu + 两个子集）。"""
from core import render


def test_builtin_fonts_loaded():
    fonts = render.load_fonts()
    assert fonts, "没有加载到任何字体"
    assert len(fonts) >= 3, f"应至少 3 个字体，实际 {len(fonts)}"

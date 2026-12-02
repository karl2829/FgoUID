# -*- coding: utf-8 -*-
"""指令合并：统一入口的解析表，以及旧写法的兼容。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _src() -> str:
    return (ROOT / "__init__.py").read_text(encoding="utf-8")


def test_settings_dispatch_table_covers_all_items():
    src = _src()
    block = src[src.index("SETTING_ITEMS = {"):src.index("}", src.index("SETTING_ITEMS = {"))]
    for item in ("出图", "语言", "画质", "技能", "限频", "公告"):
        assert item in block, f"设置项缺 {item}"


def test_settings_dispatch_calls_each_handler():
    src = _src()
    for fn in ("fgo_set_image", "fgo_set_lang", "fgo_set_quality",
               "fgo_set_skill", "fgo_set_rate", "fgo_set_notice"):
        assert f'"{fn}"' in src or f"{fn}" in src


def test_only_unified_settings_entry_remains():
    """旧的单指令（fgo设置出图 之类）已下线，只保留 fgo设置 <项> <值>。"""
    src = _src()
    for cmd in ("fgo设置出图", "fgo设置语言", "fgo设置画质", "fgo设置技能",
                "fgo设置限频", "fgo设置公告"):
        assert f'@sv.on_command("{cmd}"' not in src, f"旧指令 {cmd} 还在注册"
        assert f'("{cmd}"' not in src or f'on_fullmatch' in src.split(f'"{cmd}"')[0][-40:]
    assert '@sv.on_command("fgo设置", block=True)' in src


def test_blacklist_actions_merged():
    src = _src()
    start = src.index('@sv.on_command(("fgo拉黑"')
    blk = src[start:]
    blk = blk[blk.index("\n", blk.index("async def fgo_block")):]   # 跳过装饰器本身
    blk = blk[:blk.index("@sv.on_command")]
    for act in ("解除", "解黑", "列表"):
        assert act in blk, f"拉黑缺动作 {act}"


def test_help_card_shows_unified_forms():
    from core import help_card

    html = help_card.help_html(help_card.help_model())
    assert "fgo设置 &lt;项&gt; &lt;值&gt;" in html
    assert "fgo拉黑" in html or "fgo问题" in html

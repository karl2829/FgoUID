# -*- coding: utf-8 -*-
"""指令模块拆分与直接 clone 目录名的回归守卫。"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMANDS = ROOT / "commands"


def test_root_init_is_only_a_facade_in_fixed_order():
    src = (ROOT / "__init__.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    mods = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "commands":
            mods.append(node.names[0].name)
    assert mods == [
        "runtime", "help", "admin", "wiki", "teams", "fun_settings",
        "personal", "ops", "login", "records", "misc",
    ]
    assert "@sv." not in src and "async def fgo_" not in src


def test_direct_clone_directory_name_is_used_as_plugin_name():
    src = (COMMANDS / "runtime.py").read_text(encoding="utf-8")
    assert 'PLUGIN_NAME = Path(__file__).resolve().parents[1].name' in src
    assert 'Plugins(name=PLUGIN_NAME, force_prefix=["fgo"], allow_empty_prefix=False)' in src
    assert 'Plugins(name="FGOUID"' not in src

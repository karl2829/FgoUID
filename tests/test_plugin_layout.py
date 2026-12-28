# -*- coding: utf-8 -*-
"""指令模块按 docs/modules 拆分、注册顺序与直接 clone 目录名回归守卫。"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMANDS = ROOT / "commands"

DOC_MODULES = {
    "wiki_data", "alias", "bond_bonus", "gacha_event", "material_drop",
    "chaldea", "login_import", "gacha_history", "profile", "fun",
    "summary", "settings", "ops", "search_routing",
}


def test_root_init_is_only_a_facade_and_flushes_registration():
    src = (ROOT / "__init__.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    mods = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "commands":
            mods.extend(a.name for a in node.names)
    assert mods == ["runtime", "wiki_data", "alias", "bond_bonus", "gacha_event",
                    "material_drop", "chaldea", "login_import", "gacha_history",
                    "profile", "fun", "summary", "settings", "ops", "search_routing"]
    assert "_runtime.flush_registrations()" in src
    assert "@sv." not in src and "async def fgo_" not in src


def test_command_modules_match_documented_modules():
    files = {p.stem for p in COMMANDS.glob("*.py")}
    assert files == DOC_MODULES | {"runtime", "__init__"}


def test_deferred_registration_preserves_original_handler_order():
    src = (COMMANDS / "runtime.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    order = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "_HANDLER_ORDER" for t in node.targets
        ):
            order = ast.literal_eval(node.value)
    assert isinstance(order, list) and len(order) == 64
    assert order[0] == "fgo_ping" and "fgo_any" in order and "fgo_space_dispatch" in order
    assert "class _DeferredSV" in src and "def flush_registrations()" in src



EXPECTED_MODULE_HANDLERS = {
    "wiki_data": {"fgo_servant", "fgo_art", "fgo_ce", "fgo_mystic", "fgo_trait_index",
                  "fgo_tokou_list", "fgo_strengthen_list", "fgo_strengthen_detail", "fgo_bond_ce",
                  "fgo_gacha_expectation"},
    "alias": {"fgo_alias"},
    "bond_bonus": {"fgo_bond_rank_cmd", "fgo_bond_bonus"},
    "gacha_event": {"fgo_event", "fgo_gacha", "fgo_calendar"},
    "material_drop": {"fgo_material_drop"},
    "chaldea": {"fgo_teams", "fgo_teams_next"},
    "login_import": {"fgo_refresh", "fgo_login", "fgo_login_confirm", "fgo_logout",
                     "fgo_password_login", "fgo_import_file", "fgo_import",
                     "fgo_allow_add", "fgo_allow_remove", "fgo_allow_list"},
    "gacha_history": {"fgo_summon_record", "fgo_draw_ledger", "fgo_recent_record",
                      "fgo_year_record", "fgo_timeline", "fgo_gacha_rank", "fgo_summon_record_all"},
    "profile": {"fgo_daily", "fgo_collection", "fgo_profile", "fgo_coins",
                "fgo_bond_level_list", "fgo_my_servants", "fgo_my_items", "fgo_my_quests"},
    "fun": {"fgo_husband", "fgo_waifu"},
    "summary": {"fgo_journey", "fgo_year_summary", "fgo_annual_servant"},
    "settings": {"fgo_settings", "fgo_set_hist", "fgo_notice_test"},
    "ops": {"fgo_ping", "fgo_bare", "fgo_help", "fgo_diag", "fgo_feedback",
            "fgo_feedback_list", "fgo_block", "fgo_unblock", "fgo_block_list", "fgo_prewarm"},
    "search_routing": {"fgo_any", "fgo_space_dispatch"},
}


def test_handlers_match_documented_module_ownership():
    seen = {}
    for p in sorted(COMMANDS.glob("*.py")):
        if p.stem in ("runtime", "__init__"):
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        hs = set()
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                "sv." in ast.unparse(d) for d in node.decorator_list
            ):
                hs.add(node.name)
        seen[p.stem] = hs
    assert seen == EXPECTED_MODULE_HANDLERS

def test_direct_clone_directory_name_is_used_as_plugin_name():
    src = (COMMANDS / "runtime.py").read_text(encoding="utf-8")
    assert 'PLUGIN_NAME = Path(__file__).resolve().parents[1].name' in src
    assert 'Plugins(name=PLUGIN_NAME, force_prefix=["fgo"], allow_empty_prefix=False)' in src
    assert 'Plugins(name="FGOUID"' not in src

# -*- coding: utf-8 -*-
"""从者素材规划：回退提示、入口边界与帮助入口。"""
from __future__ import annotations

from pathlib import Path

from core import help_card, servant_material

ROOT = Path(__file__).resolve().parent.parent


def _src(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_public_route_does_not_read_snapshot():
    src = _src("commands/wiki_data.py")
    start = src.index("async def _send_servant_material_public")
    end = src.index("@sv.on_command", start)
    body = src[start:end]
    assert "find_servants(arg, allow_cno=allow_cno)" in body
    assert "holdings=" not in body
    assert "profile_store" not in body and "userprofile" not in body
    assert "items_raw" not in body
    assert "personal=False" in body


def test_personal_route_uses_snapshot_and_fallback_messages():
    src = _src("commands/profile.py")
    start = src.index("async def _send_servant_material_plan")
    end = src.index('@sv.on_command(("我的通关"', start)
    body = src[start:end]
    assert "servant_material.holdings_from_snapshot(meta, prof)" in body
    assert "servant_material.MSG_UNBOUND" in body
    assert "servant_material.MSG_ITEMS_MISSING" in body
    assert "holdings=holdings" in body and "personal=True" in body
    assert "profile_store.uid_of(ev.user_id)" in body


def test_material_subroutes_order_plan_before_plain():
    src = _src("commands/wiki_data.py")
    start = src.index("if name.startswith(\"素材规划\")")
    end = src.index("if name.startswith(\"素材\")", start)
    assert "if name.startswith(\"素材规划\")" in src
    assert start < end
    assert "from .profile import _send_servant_material_plan" in src[start:end]

    route = _src("commands/search_routing.py")
    assert 'for suffix in ("素材规划", "素材")' in route
    assert "from .profile import _send_servant_material_plan" in route
    assert "from .wiki_data import _send_servant_material_public" in route
    assert "allow_cno=False, silent=True" in route


def test_old_material_drop_command_is_still_known():
    """fgo素材（掉落）不能被 fgo<从者>素材 的后缀路由吞掉。"""
    route = _src("commands/search_routing.py")
    assert "text.startswith(KNOWN_SUBCOMMANDS)" in route
    runtime = _src("commands/runtime.py")
    block = runtime[runtime.index("KNOWN_SUBCOMMANDS = ("):
                    runtime.index(")", runtime.index("KNOWN_SUBCOMMANDS = ("))]
    assert '"素材"' in block


def test_help_mentions_both_material_entries():
    html = help_card.help_html(help_card.help_model())
    assert "fgo从者素材" in html
    assert "fgo从者素材规划" in html
    assert "个人素材" not in html


def test_fallback_message_contract():
    assert "未绑定账号" in servant_material.MSG_UNBOUND
    assert "公共素材需求" in servant_material.MSG_UNBOUND
    assert "道具数据未同步" in servant_material.MSG_ITEMS_MISSING
    assert "fgo刷新" in servant_material.MSG_ITEMS_MISSING

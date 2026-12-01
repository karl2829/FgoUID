# -*- coding: utf-8 -*-
"""2026 记录按卡池分组：同 UP 合并、常驻最后、按 UP 实装倒序。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _src() -> str:
    return (ROOT / "core" / "account_card.py").read_text(encoding="utf-8")


def test_grouping_key_is_up_set():
    src = _src()
    assert 'key = frozenset(ups) if ups else frozenset({' in src


def test_normal_pools_sort_last():
    src = _src()
    assert 'key=lambda e: (e["kind"] == "常驻", -e["up_cno"], e["name"])' in src


def test_up_order_by_release_number():
    src = _src()
    assert '"up_cno": max((cno.get(s, 0) for s in ups), default=0)' in src


def test_cards_sorted_newest_first():
    src = _src()
    assert 'ent["cards"].sort(key=lambda x: -x["cno"])' in src


def test_pool_box_has_draws_below():
    src = _src()
    assert 'class="ypdraw"' in src          # 抽数在框下面


def test_recent_banners_section_untouched():
    """近期卡池沿用原来的展示，不要改成 UP/歪 分组。"""
    src = _src()
    assert '"ups"' not in src and '"offs"' not in src

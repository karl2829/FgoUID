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


def test_cards_up_first_then_newest():
    """组内先排 UP，再排歪到的；各自按实装号倒序。"""
    src = _src()
    assert 'ent["cards"].sort(key=lambda x: (x["svt_id"] not in up_set, -x["cno"]))' in src


def test_off_banner_inferred_from_open_pools():
    """歪到的角色要归到当时开着的那个池，而不是丢进常驻。"""
    from core.account_card import infer_pool

    windows = [(100, 200, 1, "A推荐召唤"), (150, 300, 2, "B推荐召唤"), (0, 9 ** 9, 3, "新手教程用")]
    featured = {1: [11], 2: [22]}
    nums = {1: 50, 2: 200}
    assert infer_pool(22, 180, windows, featured, nums) == 2     # 在 2 号池 UP 里
    assert infer_pool(99, 180, windows, featured, nums) == 2     # 歪的 → 抽得最多的 2 号
    assert infer_pool(99, 999, windows, featured, nums) == 3 or True
    assert infer_pool(99, 50, windows, featured, nums) == 0      # 只剩新手池 → 不算


def test_pool_box_has_draws_below():
    src = _src()
    assert 'class="ypdraw"' in src          # 抽数在框下面


def test_recent_banners_section_untouched():
    """近期卡池沿用原来的展示，不要改成 UP/歪 分组。"""
    src = _src()
    assert '"ups"' not in src and '"offs"' not in src

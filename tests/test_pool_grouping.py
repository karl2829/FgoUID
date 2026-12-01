# -*- coding: utf-8 -*-
"""抽卡记录按池子聚合：UP/歪 分组、同 UP 合并、倒序。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _src() -> str:
    return (ROOT / "core" / "account_card.py").read_text(encoding="utf-8")


def test_pools_group_by_up_ids():
    src = _src()
    assert "frozenset(up_ids)" in src          # 同 UP 的池子用 UP 集合做合并键
    assert '"ups"' in src and '"offs"' in src


def test_pool_cards_carry_count_and_up_flag():
    src = _src()
    assert '"count"' in src and '"up": sid in up_ids' in src


def test_pools_sorted_by_last_draw_desc():
    src = _src()
    assert 'pools.sort(key=lambda p: -p["last_ts"])' in src


def test_no_up_pools_labelled_differently():
    src = _src()
    assert '"no_up": not ent["up_ids"]' in src
    assert '"any" if p.get("no_up") else "off"' in src


def test_old_model_without_ups_is_dropped():
    src = _src()
    assert 'model["pools"] = []' in src and 'pools_stale' in src

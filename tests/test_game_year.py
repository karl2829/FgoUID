# -*- coding: utf-8 -*-
"""游戏年度边界：新年池开池时刻，2027 从 2026-12-29 起；缺记录回退 12-29。"""
from __future__ import annotations

import time

from core import game_year


def _ts(y, m, d, h=0, mi=0):
    return int(time.mktime((y, m, d, h, mi, 0, 0, 0, -1)))


def test_explicit_newyear_opening_time_controls_year_and_month():
    starts = {2026: _ts(2025, 12, 30, 23), 2027: _ts(2026, 12, 29, 18, 30)}
    assert game_year.year_of(_ts(2025, 12, 30, 22), starts) == 2025
    assert game_year.year_of(_ts(2025, 12, 30, 23, 30), starts) == 2026
    assert game_year.month_key(_ts(2025, 12, 30, 23, 30), starts) == "2026-01"
    # 2027 年 12-29 开池前仍属 2026，开池后归 2027-01
    assert game_year.year_of(_ts(2026, 12, 29, 17), starts) == 2026
    assert game_year.month_key(_ts(2026, 12, 29, 17), starts) == "2026-12"
    assert game_year.year_of(_ts(2026, 12, 29, 19), starts) == 2027
    assert game_year.month_key(_ts(2026, 12, 29, 19), starts) == "2027-01"
    assert game_year.year_bounds(2027, starts) == (starts[2027], game_year.year_start(2028, starts))


def test_missing_newyear_falls_back_to_dec29():
    assert game_year.year_start(2027, {}) == _ts(2026, 12, 29)
    assert game_year.year_of(_ts(2026, 12, 28), {}) == 2026
    assert game_year.month_key(_ts(2026, 12, 28), {}) == "2026-12"
    assert game_year.year_of(_ts(2026, 12, 29), {}) == 2027
    assert game_year.month_key(_ts(2026, 12, 29), {}) == "2027-01"
    assert game_year.current_year(_ts(2026, 12, 29), {}) == 2027

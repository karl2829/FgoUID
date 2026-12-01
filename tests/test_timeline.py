# -*- coding: utf-8 -*-
"""抽卡时间轴：按月聚合（逐抽精确 / 卡池近似）、12 个月窗口。"""
import time

from core import timeline


def _ts(y, m, d=15):
    return int(time.mktime((y, m, d, 12, 0, 0, 0, 0, -1)))


def test_exact_hist_buckets_by_day():
    meta = {"sync": {"hist": {"p1": [[1, 0, _ts(2026, 11, 3)], [1, 0, _ts(2026, 11, 20)]],
                             "p2": [[1, 0, _ts(2026, 10, 5)]]}}}
    m = timeline.build({"grid": [], "draws": 3}, meta)
    by = {r["month"]: r for r in m["rows"]}
    assert by["2026-11"]["draws"] == 2
    assert by["2026-10"]["draws"] == 1
    assert m["exact"] is True


def test_pool_fallback_is_rejected_as_inaccurate():
    """没有逐抽记录时不再拿卡池开卡时间凑数——数据不可信就不出图。"""
    model = {"pools": [{"draws": 10, "last_ts": _ts(2026, 9, 1)}],
             "grid": [], "draws": 10}
    m = timeline.build(model, {})
    assert m["insufficient"] is True


def test_monthly_five_preferred_over_grid():
    meta = {"sync": {"hist": {"p": [[1, 0, _ts(2026, 9)]] * 5}}}
    model = {"monthly_five": {"2026-09": 4}, "grid": [{"ts": _ts(2026, 9), "count": 1}],
             "draws": 5}
    m = timeline.build(model, meta)
    by = {r["month"]: r for r in m["rows"]}
    assert by["2026-09"]["five"] == 4        # 用同步时算好的全量，不用被截断的 grid


def test_rate_and_totals():
    meta = {"sync": {"hist": {"p": [[1, 0, _ts(2026, 10)]] * 10}}}
    model = {"monthly_five": {"2026-10": 2}, "draws": 10}
    m = timeline.build(model, meta)
    assert m["total_draws"] == 10 and m["total_five"] == 2
    assert abs(m["rate"] - 20.0) < 0.01


def test_window_is_twelve_months():
    meta = {"sync": {"hist": {"p": [[1, 0, _ts(2026, 12)]]}}}
    m = timeline.build({"draws": 1, "grid": []}, meta)
    assert len(m["rows"]) == 12


def test_empty_returns_nothing():
    assert timeline.build({"grid": [], "pools": []}, {})["insufficient"] is True


def test_partial_hist_is_rejected():
    """逐抽只覆盖了一部分（比如有些卡池拉失败）→ 也不出图。"""
    meta = {"sync": {"hist": {"p": [[1, 0, _ts(2026, 10)]] * 3}}}
    m = timeline.build({"draws": 100, "grid": []}, meta)
    assert m["insufficient"] is True

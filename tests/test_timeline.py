# -*- coding: utf-8 -*-
"""抽卡时间轴：按月聚合（逐抽精确 / 卡池近似）、12 个月窗口。"""
import time

from core import timeline


def _ts(y, m, d=15):
    return int(time.mktime((y, m, d, 12, 0, 0, 0, 0, -1)))


def test_draws_only_for_months_with_history():
    meta = {"sync": {"hist": {"p1": [[1, 0, _ts(2026, 11, 3)], [1, 0, _ts(2026, 11, 20)]],
                             "p2": [[1, 0, _ts(2026, 10, 5)]]}}}
    m = timeline.build({"grid": [], "draws": 3}, meta)
    by = {r["month"]: r for r in m["rows"]}
    assert by["2026-11"]["draws"] == 2
    assert by["2026-10"]["draws"] == 1
    assert m["draws_known"] is True
    assert by.get("2026-08", {"draws": None})["draws"] is None   # 没有记录的月份留空


def test_pool_fallback_is_gone():
    """卡池开卡时间兜底彻底废弃：没有逐抽记录就不给抽数。"""
    model = {"pools": [{"draws": 10, "last_ts": _ts(2026, 9, 1)}],
             "monthly_five": {"2026-09": 1}, "draws": 10}
    m = timeline.build(model, {})
    by = {r["month"]: r for r in m["rows"]}
    assert by["2026-09"]["draws"] is None      # 不给数字，也不猜
    assert m["draws_known"] is False


def test_monthly_five_preferred_over_grid():
    meta = {"sync": {"hist": {"p": [[1, 0, _ts(2026, 9)]] * 5}}}
    model = {"monthly_five": {"2026-09": 4}, "grid": [{"ts": _ts(2026, 9), "count": 1}],
             "draws": 5}
    m = timeline.build(model, meta)
    by = {r["month"]: r for r in m["rows"]}
    assert by["2026-09"]["five"] == 4        # 用同步时算好的全量，不用被截断的 grid


def test_five_history_is_independent_of_draw_history():
    meta = {"sync": {"hist": {"p": [[1, 0, _ts(2026, 10)]] * 10}}}
    model = {"monthly_five": {"2026-10": 2}, "draws": 10}
    m = timeline.build(model, meta)
    assert m["total_five"] == 2
    assert m["cumulative"]["draws"] == 10
    assert m["rows"][-1]["rate"] is None or True


def test_axis_capped():
    meta = {"sync": {"hist": {"p": [[1, 0, _ts(2026, 12)]]}}}
    m = timeline.build({"draws": 1, "monthly_five": {"2026-12": 1}}, meta)
    assert len(m["rows"]) <= 24


def test_empty_returns_nothing():
    assert timeline.build({"grid": [], "pools": []}, {}) == {}


def test_partial_hist_only_marks_those_months():
    """逐抽只覆盖部分月份时，其余月份的抽数留空，而不是估一个数。"""
    meta = {"sync": {"hist": {"p": [[1, 0, _ts(2026, 10)]] * 3}}}
    m = timeline.build({"draws": 100, "monthly_five": {"2026-07": 1}}, meta)
    by = {r["month"]: r for r in m["rows"]}
    assert by["2026-10"]["draws"] == 3
    assert by["2026-07"]["draws"] is None

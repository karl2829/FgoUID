# -*- coding: utf-8 -*-
"""抽卡时间轴：每月五星（最近一年），出货率与抽卡记录同口径。"""
import time

from core import timeline


def _ts(y, m, d=15):
    return int(time.mktime((y, m, d, 12, 0, 0, 0, 0, -1)))


def test_window_is_twelve_months():
    m = timeline.build({"monthly_five": {"2026-01": 2}})
    assert len(m["rows"]) == 12


def test_monthly_five_buckets():
    m = timeline.build({"monthly_five": {"2026-11": 3, "2026-10": 1}})
    by = {r["month"]: r["five"] for r in m["rows"]}
    assert by["2026-11"] == 3 and by["2026-10"] == 1


def test_falls_back_to_grid_when_no_monthly():
    m = timeline.build({"grid": [{"ts": _ts(2026, 9), "count": 2}]})
    by = {r["month"]: r["five"] for r in m["rows"]}
    assert by["2026-09"] == 2


def test_rate_uses_record_card_formula():
    """累计出货率必须和「抽卡记录」一致：(五星-福袋-非抽卡)/石抽。"""
    model = {"monthly_five": {"2026-10": 1}, "coll_five": 480, "bag_five": 25,
             "stone_draws": 39004, "draws": 39275}
    m = timeline.build(model)
    assert abs(m["cumulative"]["rate"] - 451 / 39004 * 100) < 1e-6


def test_rate_prefers_model_value():
    m = timeline.build({"monthly_five": {"2026-10": 1}, "rate": 1.1563})
    assert m["cumulative"]["rate"] == 1.1563


def test_best_month_and_counts():
    m = timeline.build({"monthly_five": {"2026-08": 5, "2026-07": 2}})
    assert m["best_five"] == 5 and m["best_month"] == "2026-08"
    assert m["window_total"] == 7
    assert m["active_months"] == 2


def test_empty_returns_nothing():
    assert timeline.build({"grid": []}) == {}


def test_html_renders_without_missing_keys():
    """模板占位符必须都能填上（之前 five_span → span 改名漏了，线上直接降级）。"""
    from core import timeline_card

    m = timeline.build({"monthly_five": {"2026-10": 2}, "coll_five": 480,
                        "draws": 39275, "rate": 1.1563})
    html = timeline_card.timeline_html(m)
    assert "每月获得五星" in html and "不是图鉴编号" in html
    assert "{{" not in html

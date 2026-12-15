# -*- coding: utf-8 -*-
"""年终总结：开放窗口、口径计算与模板填充。"""
from __future__ import annotations

from datetime import datetime

import pytest

from core import summary
from core.summary_card import summary_html


def _model(**over) -> dict:
    """最小年度记录模型（字段与 account_card.card_model 对齐）。"""
    m = {
        "year": 2026,
        "mode": "year",
        "grid_year": [
            {"svt_id": 100, "name": "阿尔托莉雅", "count": 2, "pool_id": 1,
             "ts": datetime(2026, 1, 5).timestamp()},
            {"svt_id": 200, "name": "摩根", "count": 1, "pool_id": 2,
             "ts": datetime(2026, 8, 8).timestamp()},
        ],
        "monthly_draws": {"2026-01": 400, "2026-08": 300, "2025-12": 99},
        "monthly_bag": {"2026-01": 1},
        "year_stat": {"total": 3, "up": 2, "off": 0, "bag": 1, "self": 0,
                      "unknown": 0, "bag_times": 1, "bag_unknown": 0,
                      "draws": 2, "rate": 100.0},
        "year_pool_draws": [
            {"gid": 1, "name": "新年2026", "kind": "福袋", "draws": 11, "ts": 0},
            {"gid": 2, "name": "正月卡池", "kind": "限定", "draws": 400, "ts": 0},
            {"gid": 3, "name": "夏日池", "kind": "限定", "draws": 300, "ts": 0},
        ],
        "year_mine": 1, "year_all": 10,
    }
    m.update(over)
    return m


def test_window_open_dec_27_to_jan_15():
    assert summary.window_year(datetime(2026, 12, 27)) == 2026
    assert summary.window_year(datetime(2026, 12, 31)) == 2026
    assert summary.window_year(datetime(2027, 1, 1)) == 2026
    assert summary.window_year(datetime(2027, 1, 15)) == 2026
    assert summary.window_year(datetime(2026, 12, 26)) == 0
    assert summary.window_year(datetime(2027, 1, 16)) == 0
    assert summary.window_year(datetime(2026, 6, 1)) == 0


def test_release_notice_mentions_final_chapter_delay():
    text = summary.release_notice(datetime(2026, 12, 14))
    assert "终章" in text and "12 月 27 日" in text
    assert "fgo年终总结 2025" in text
    assert "12 月 27 日" in summary.release_notice(datetime(2026, 6, 1))


def test_build_counts_only_this_year():
    m = summary.build(_model())
    assert m["draws"] == 700            # 2025-12 不计入
    assert m["five"] == 3
    assert m["unique"] == 2
    assert m["rows"][0]["month"] == "2026-01"
    assert m["rows"][0]["five"] == 2
    assert m["rows"][7]["five"] == 1


def test_rate_uses_chaldea_formula():
    m = summary.build(_model())
    # (3 - 1 福袋 - 0 自选) / (700 - 11 福袋抽 + 1 次) = 2 / 690
    assert m["rate"] == pytest.approx(2 / 690 * 100, rel=1e-6)
    assert m["tier"]
    html = summary_html(m)
    assert f'<div class="v" style="color:{m["tier_color"]}">{m["rate"]:.2f}<s>%</s></div>' in html
    assert "出 货 率" in html


def test_best_worst_pool_skips_bag_and_small_pools():
    m = summary.build(_model())
    # 福袋不参与；两个限定池都 >=30 抽
    assert m["best_pool"]["name"] == "正月卡池"       # 400 抽 2 个五星
    assert m["best_pool"]["rate"] > m["worst_pool"]["rate"]
    assert m["worst_pool"]["name"] == "夏日池"        # 300 抽 1 个五星
    assert m["bag_times"] == 1 and m["bag_five"] == 1


def test_small_pool_excluded_from_best_worst():
    model = _model()
    model["year_pool_draws"].append(
        {"gid": 4, "name": "单抽池", "kind": "限定", "draws": 1, "ts": 0})
    model["grid_year"].append(
        {"svt_id": 300, "name": "小池五星", "count": 1, "pool_id": 4, "ts": 0})
    m = summary.build(model)
    names = {p["name"] for p in (m["best_pool"], m["worst_pool"]) if p}
    assert "单抽池" not in names


def test_normal_pool_excluded_from_best_worst():
    model = _model()
    model["year_pool_draws"].append(
        {"gid": 9, "name": "剧情召唤", "kind": "常驻", "draws": 900, "ts": 0})
    m = summary.build(model)
    names = {p["name"] for p in (m["best_pool"], m["worst_pool"]) if p}
    assert "剧情召唤" not in names


def test_wall_sorted_by_count():
    m = summary.build(_model())
    assert [g["svt_id"] for g in m["wall"]] == [100, 200]


def test_build_empty_without_data():
    assert summary.build({}) == {}
    assert summary.build({"year": 2026, "grid_year": [], "monthly_draws": {}}) == {}


def test_text_fallback():
    txt = summary.text(summary.build(_model()))
    assert "2026" in txt and "700" in txt and "最欧" in txt


def test_template_placeholders_all_filled():
    html = summary_html(summary.build(_model()))
    assert "{{" not in html
    assert "2026 年度总结" in html
    assert "正月卡池" in html

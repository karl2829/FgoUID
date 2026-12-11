# -*- coding: utf-8 -*-
"""最近抽卡记录：精确口径 / 9+1 选取 / 花费抽数 / 完整性标记。"""
from __future__ import annotations

import time

from core import recent_record as rr


def _patch(monkeypatch, gacha, svt, ce):
    monkeypatch.setattr(rr, "_gacha_table", lambda: gacha)
    monkeypatch.setattr(rr, "_card_tables", lambda: (svt, ce))


def _meta(hist, nums=None, bases=None, gaps=None):
    return {"sync": {"hist": hist, "nums": nums or {}, "hist_base": bases or {},
                     "hist_gaps": gaps or [],
                     "hist_incomplete": bool(gaps)}}


SVT = {100: {"name": "五星从者A", "rarity": 5},
       101: {"name": "五星从者B", "rarity": 5},
       200: {"name": "四星从者C", "rarity": 4},
       300: {"name": "三星从者D", "rarity": 3}}
CE = {900: {"name": "五星礼装E", "rarity": 5},
      901: {"name": "四星礼装F", "rarity": 4}}


def test_cost_pulls_and_drop_counts(monkeypatch):
    now = int(time.time())
    gacha = {1: {"name": "限定池", "gtype": "stone", "started_at": now - 5000}}
    rows = [
        [1, 200, now - 40],      # 四星
        [2, 3, now - 39],        # 道具，不算抽
        [1, 100, now - 38],      # 第一只五星
        [1, 900, now - 37],      # 五星礼装
        [1, 300, now - 36],      # 三星
        [1, 101, now - 35],      # 第二只五星
        [1, 901, now - 34],      # 四星礼装
    ]
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta({"1": rows}, {"1": 6}), {})
    p = data["pools"][0]
    assert p["draws"] == 6                      # 道具行不计
    assert [(f["name"], f["cost"]) for f in p["five"]] == [
        ("五星从者A", 2), ("五星从者B", 3)]
    assert p["four"] == [{"name": "四星从者C", "count": 1}]
    assert p["ce5"] == [{"name": "五星礼装E", "count": 1}]
    assert p["ce4"] == [{"name": "四星礼装F", "count": 1}]


def test_partial_start_marks_first_cost_unknown(monkeypatch):
    now = int(time.time())
    gacha = {1: {"name": "限定池", "gtype": "stone", "started_at": now - 9000}}
    rows = [[1, 100, now - 100]]
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta({"1": rows}, {"1": 30},
                          {"1": {"num": 30, "cards": 1, "partial": True}}), {})
    f = data["pools"][0]["five"][0]
    assert f["unknown"] is True
    assert data["pools"][0]["partial"] is True


def test_nine_limited_plus_one_normal(monkeypatch):
    now = int(time.time())
    gacha, hist, nums = {}, {}, {}
    for i in range(1, 13):
        gid = str(i)
        gacha[i] = {"name": f"限定池{i}", "gtype": "stone",
                    "started_at": now - (20 - i) * 1000}
        hist[gid] = [[1, 100, now - (20 - i) * 1000 + 10]]
        nums[gid] = 1
    for i, gid in enumerate(("90", "91")):
        gacha[int(gid)] = {"name": f"剧情召唤{i}", "gtype": "stone",
                           "started_at": now - 100000 + i}
        hist[gid] = [[1, 101, now - 100000 + i + 5]]
        nums[gid] = 1
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta(hist, nums), {})
    limited = [p for p in data["pools"] if p["kind"] == "限定"]
    normal = [p for p in data["pools"] if p["kind"] == "常驻"]
    assert len(limited) == 9
    assert len(normal) == 1
    assert normal[0]["draws"] == 2
    assert normal[0]["name"] == "常驻 / 剧情召唤"
    # 最新的限定池必须入选，最老的 3 个被裁掉
    names = {p["name"] for p in limited}
    assert "限定池12" in names and "限定池1" not in names
    assert data["more_limited"] == 3


def test_gap_marks_incomplete(monkeypatch):
    now = int(time.time())
    gacha = {1: {"name": "限定池", "gtype": "stone", "started_at": now - 10}}
    _patch(monkeypatch, gacha, SVT, CE)
    meta = _meta({"1": [[1, 100, now - 5]]}, {"1": 1},
                 gaps=[{"from": now - 90 * 86400, "to": now, "days": 90}])
    data = rr.build(meta, {})
    assert data["incomplete"] is True
    assert rr.text(data).count("记录不完整") == 1


def test_summary_excludes_bag_from_rate(monkeypatch):
    now = int(time.time())
    gacha = {1: {"name": "限定池", "gtype": "stone", "started_at": now - 100},
             2: {"name": "福袋召唤", "gtype": "chargeStone", "started_at": now - 100}}
    hist = {"1": [[1, 100, now - 10], [1, 300, now - 9], [1, 300, now - 8]],
            "2": [[1, 101, now - 7]]}
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta(hist, {"1": 3, "2": 1}), {})
    s = data["summary"]
    assert s["draws"] == 4
    assert s["bag_draws"] == 1 and s["bag_five"] == 1
    assert s["stone_draws"] == 3 and s["stone_five"] == 1
    assert abs(s["rate"] - 100 / 3) < 1e-9


def test_no_hist_text():
    data = rr.build({"sync": {}}, {})
    assert data["has_hist"] is False
    assert "暂无逐抽记录" in rr.text(data)


def test_year_summary_filters_by_year_and_collects_up_costs(monkeypatch):
    gacha = {1: {"name": "限定池", "gtype": "stone",
                 "started_at": int(time.mktime((2025, 12, 31, 12, 0, 0, 0, 0, -1)))},
             2: {"name": "旧年池", "gtype": "stone", "started_at": 0}}
    in_year = int(time.mktime((2026, 3, 1, 12, 0, 0, 0, 0, -1)))
    prev_year = int(time.mktime((2025, 6, 1, 12, 0, 0, 0, 0, -1)))
    hist = {"1": [[1, 200, in_year], [1, 100, in_year + 1]],
            "2": [[1, 101, prev_year]]}
    _patch(monkeypatch, gacha, SVT, CE)
    meta = {"sync": {"hist": hist, "hist_gaps": [], "hist_base": {}}}
    data = rr.year_summary(meta, 2026)
    assert data["draws"] == 2
    assert data["five"] == 1
    # 只统计限定池的 UP 花费；跨年旧池不进 2026
    assert data["up_costs"] == {"五星从者A": 2}
    assert [p["name"] for p in data["pools"]] == ["限定池"]
    assert data["complete"] is True
    bad = {"sync": {"hist": hist, "hist_base": {},
                    "hist_gaps": [{"from": in_year - 86400, "to": in_year + 86400}]}}
    assert rr.year_summary(bad, 2026)["complete"] is False


def test_html_marks_incomplete_and_escapes(monkeypatch):
    from core.recent_record_card import html

    now = int(time.time())
    gacha = {1: {"name": "限定池", "gtype": "stone", "started_at": now - 100}}
    _patch(monkeypatch, gacha, SVT, CE)
    meta = _meta({"1": [[1, 100, now - 5]]}, {"1": 1},
                 gaps=[{"from": now - 90 * 86400, "to": now, "days": 90}])
    data = rr.build(meta, {"draws": 10, "rate": 1.0, "avg": 100})
    h = html(data, {}, 0)
    assert "抽卡记录不完整" in h and "仅供参考" in h
    assert "{{" not in h


def test_html_empty_state_has_no_sections(monkeypatch):
    from core.recent_record_card import html

    _patch(monkeypatch, {}, SVT, CE)
    h = html(rr.build({"sync": {}}, {}), {}, 0)
    assert "暂无逐抽记录" in h
    assert "抽卡数据汇总" not in h and "最近抽卡明细" not in h
    assert "{{" not in h

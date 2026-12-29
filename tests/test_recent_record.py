# -*- coding: utf-8 -*-
"""最近抽卡记录：精确口径 / 9+1 选取 / 花费抽数 / 完整性标记。"""
from __future__ import annotations

import json
import time

from core import recent_record as rr


def _patch(monkeypatch, gacha, svt, ce):
    monkeypatch.setattr(rr, "_gacha_table", lambda: gacha)
    monkeypatch.setattr(rr, "_card_tables", lambda: (svt, ce))


def _meta(hist, nums=None, bases=None, gaps=None):
    return {"sync": {"hist": hist, "nums": nums or {}, "hist_base": bases or {},
                     "hist_gaps": gaps or [], "hist_gap_ver": 2,
                     "hist_incomplete": bool(gaps)}}


SVT = {100: {"name": "五星从者A", "rarity": 5},
       101: {"name": "五星从者B", "rarity": 5},
       200: {"name": "四星从者C", "rarity": 4},
       300: {"name": "三星从者D", "rarity": 3}}
CE = {900: {"name": "五星礼装E", "rarity": 5},
      901: {"name": "四星礼装F", "rarity": 4}}


def test_cost_pulls_and_drop_counts(monkeypatch):
    now = int(time.time())
    # 锚点池：提供更早的记录起点，自身因未覆盖开池首日被排除
    gacha = {0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000},
             1: {"name": "限定池", "gtype": "stone", "started_at": now - 5000}}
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
    data = rr.build(_meta({"0": [[1, 300, now - 20000]], "1": rows},
                          {"0": 1, "1": 6}), {})
    p = [x for x in data["pools"] if x["name"] == "限定池"][0]
    assert p["draws"] == 6                      # 道具行不计
    assert [(f["name"], f["cost"]) for f in p["five"]] == [
        ("五星从者A", 2), ("五星从者B", 3)]
    assert p["four"] == [{"name": "四星从者C", "count": 1}]
    assert p["ce5"] == [{"name": "五星礼装E", "count": 1}]
    assert p["ce4"] == [{"name": "四星礼装F", "count": 1}]
    # 明细分面：去掉四星礼装，全部按获取倒序，gap=距上一个已展示获取
    assert [(f["name"], f["gap"]) for f in p["drops"]] == [
        ("五星从者B", 2), ("五星礼装E", 1), ("五星从者A", 1), ("四星从者C", 1)]
    # 对账：总抽 = 核实 + 未核实记录 + 断档
    s = data["summary"]
    assert s["total_draws"] == s["draws"] + s["unverified_draws"] + s["gap_draws"]
    assert data["rating"]["tier"] in ("冠位欧皇", "异闻带欧皇", "迦勒底欧皇",
                                      "人理守护者", "平稳保底", "迦勒底非酋", "终局非酋")
    grid = {g["name"]: g for g in data["five_grid"]}
    assert grid["五星从者A"]["count"] == 1 and grid["五星从者A"]["cost_text"] == "2"
    assert grid["五星从者B"]["cost_text"] == "3"
    # 起点之前的池整体不计入（不摊进总抽/断档）
    assert data["before"][0]["name"] == "旧池"
    assert s["total_draws"] == s["draws"]


def test_pool_not_covering_opening_day_is_excluded(monkeypatch):
    """池子开在记录起点之前 → 未覆盖开池首日，不纳入。"""
    now = int(time.time())
    gacha = {1: {"name": "限定池", "gtype": "stone", "started_at": now - 90000}}
    rows = [[1, 100, now - 100]]
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta({"1": rows}, {"1": 30}), {})
    assert data["pools"] == []
    assert data["before"][0]["reason"] == "暂无有效统计起点"
    assert data["summary"]["verified_pools"] == 0
    assert data["summary"]["total_draws"] == 0


def test_pool_with_missing_draws_is_excluded(monkeypatch):
    """卡行数和 num 对不上 → 记录有缺口，不纳入。"""
    from datetime import datetime

    # 固定在当天中午，避免 00:00 附近 now - 700 跨天被误判成未覆盖开池首日
    now = int(datetime.now().replace(hour=12, minute=0, second=0,
                                     microsecond=0).timestamp())
    gacha = {0: {"name": "起点池", "gtype": "stone", "started_at": now - 800},
             1: {"name": "缺记录池", "gtype": "stone", "started_at": now - 700}}
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta({"0": [[1, 300, now - 600]],
                           "1": [[1, 100, now - 500]]},
                          {"0": 1, "1": 5}), {})
    reasons = [x["reason"] for x in data["excluded"]]
    assert "记录有缺口" in reasons
    assert data["summary"]["draws"] == 1
    assert data["summary"]["gap_draws"] == 5   # 未核实 1 + 缺口 4
    assert data["summary"]["total_draws"] == 6


def test_top9_output_pools(monkeypatch):
    """最近明细 = 最近 9 个有有效输出（四星及以上）的卡池。"""
    now = int(time.time())
    gacha, hist, nums = {}, {}, {}
    gacha[0] = {"name": "旧池", "gtype": "stone", "started_at": now - 200000}
    hist["0"] = [[1, 300, now - 50000]]
    nums["0"] = 1
    for i in range(1, 13):
        gid = str(i)
        gacha[i] = {"name": f"限定池{i}", "gtype": "stone",
                    "started_at": now - (30 - i) * 1000}
        # 每池都出五星（有效输出）
        hist[gid] = [[1, 100, now - (30 - i) * 1000 + 10]]
        nums[gid] = 1
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta(hist, nums), {})
    assert len(data["pools"]) == 9
    names = {p["name"] for p in data["pools"]}
    assert "限定池12" in names and "限定池3" not in names
    assert data["more_limited"] == 3


def test_pool_with_only_three_star_output_is_hidden(monkeypatch):
    """只有三星/道具的池不算有效输出，不占明细名额。"""
    now = int(time.time())
    gacha = {0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000},
             1: {"name": "有三星池", "gtype": "stone", "started_at": now - 500},
             2: {"name": "有五星池", "gtype": "stone", "started_at": now - 400}}
    hist = {"0": [[1, 300, now - 50000]],
            "1": [[1, 300, now - 300]],
            "2": [[1, 100, now - 200]]}
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta(hist, {"0": 1, "1": 1, "2": 1}), {})
    assert [p["name"] for p in data["pools"]] == ["有五星池"]
    assert data["summary"]["verified_pools"] == 2
    assert data["quiet"] == {"pools": 1, "draws": 1}


def test_output_pool_with_normal_kind_is_not_merged(monkeypatch):
    """有输出的常驻池按卡池单独展示，不再强行合并成一条。"""
    now = int(time.time())
    gacha = {0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000},
             1: {"name": "剧情召唤", "gtype": "stone", "started_at": now - 500},
             2: {"name": "剧情召唤（复刻）", "gtype": "stone", "started_at": now - 400}}
    hist = {"0": [[1, 300, now - 50000]],
            "1": [[1, 100, now - 300]],
            "2": [[1, 101, now - 200]]}
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta(hist, {"0": 1, "1": 1, "2": 1}), {})
    assert len([p for p in data["pools"] if p["kind"] == "常驻"]) == 2


def test_gap_marks_incomplete(monkeypatch):
    now = int(time.time())
    gacha = {0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000},
             1: {"name": "限定池", "gtype": "stone", "started_at": now - 10}}
    _patch(monkeypatch, gacha, SVT, CE)
    meta = _meta({"0": [[1, 300, now - 400]], "1": [[1, 100, now - 5]]},
                 {"0": 1, "1": 1},
                 gaps=[{"from": now - 90 * 86400, "to": now, "days": 90}])
    data = rr.build(meta, {})
    assert data["incomplete"] is True
    assert rr.text(data).count("记录不完整") == 1


def test_summary_excludes_bag_from_rate(monkeypatch):
    now = int(time.time())
    gacha = {0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000},
             1: {"name": "限定池", "gtype": "stone", "started_at": now - 100},
             2: {"name": "福袋召唤", "gtype": "chargeStone", "started_at": now - 100}}
    hist = {"0": [[1, 300, now - 5000]],
            "1": [[1, 100, now - 10], [1, 300, now - 9], [1, 300, now - 8]],
            "2": [[1, 101, now - 7]]}
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta(hist, {"0": 1, "1": 3, "2": 1}), {})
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
    bad = {"sync": {"hist": hist, "hist_base": {}, "hist_gap_ver": 2,
                    "hist_gaps": [{"from": in_year - 86400, "to": in_year + 86400}]}}
    assert rr.year_summary(bad, 2026)["complete"] is False


def test_year_summary_uses_game_year_newyear_boundary(monkeypatch):
    from core import game_year

    def ts(y, m, d, h=12, mi=0):
        return int(time.mktime((y, m, d, h, mi, 0, 0, 0, -1)))

    monkeypatch.setattr(game_year, "newyear_starts",
                        lambda: {2027: ts(2026, 12, 29, 18), 2028: ts(2027, 12, 29, 18)})
    gacha = {1: {"name": "新年2027 限定", "gtype": "stone",
                 "started_at": ts(2026, 12, 29, 18, 0)}}
    hist = {"1": [[1, 100, ts(2026, 12, 29, 17)], [1, 101, ts(2026, 12, 29, 19)]]}
    meta = {"sync": {"hist": hist, "hist_gaps": [], "hist_base": {}}}
    _patch(monkeypatch, gacha, SVT, CE)
    y2026 = rr.year_summary(meta, 2026)
    y2027 = rr.year_summary(meta, 2027)
    assert y2026["draws"] == 1 and y2026["five"] == 1
    assert y2027["draws"] == 1 and y2027["five"] == 1


def test_html_marks_incomplete_and_escapes(monkeypatch):
    from core.recent_record_card import html

    now = int(time.time())
    gacha = {0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000},
             1: {"name": "限定池", "gtype": "stone", "started_at": now - 100}}
    _patch(monkeypatch, gacha, SVT, CE)
    meta = _meta({"0": [[1, 300, now - 400]], "1": [[1, 100, now - 5]]},
                 {"0": 1, "1": 1},
                 gaps=[{"from": now - 90 * 86400, "to": now, "days": 90}])
    data = rr.build(meta, {"draws": 10, "rate": 1.0, "avg": 100})
    h = html(data, 0)
    assert "抽卡记录不完整" in h and "仅供参考" in h
    style = data["rating"]["style"]
    assert f'<p class="verdict-line" style="{style}">' in h
    assert '<span class="tier-name">' in h and '<br>' in h
    assert '<span class="rate-num">' in h
    assert 'class="rate-num" style="' not in h
    assert "{{" not in h


def test_html_empty_state_has_no_sections(monkeypatch):
    from core.recent_record_card import html

    _patch(monkeypatch, {}, SVT, CE)
    h = html(rr.build({"sync": {}}, {}), 0)
    assert "暂无逐抽记录" in h
    assert "数据汇总" not in h and "最近抽卡明细" not in h
    assert "{{" not in h


def test_verified_bag_pool_is_shown_in_detail(monkeypatch):
    """福袋的五星计入合计，就必须能在明细里找到来源。"""
    now = int(time.time())
    gacha = {0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000},
             2: {"name": "福袋召唤", "gtype": "chargeStone", "started_at": now - 100}}
    hist = {"0": [[1, 300, now - 5000]], "2": [[1, 101, now - 7]]}
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta(hist, {"0": 1, "2": 1}), {})
    pool = [p for p in data["pools"] if p["kind"] == "福袋"]
    assert len(pool) == 1 and pool[0]["five"][0]["name"] == "五星从者B"
    assert data["summary"]["five"] == 1
    assert data["rating"]["tier"] == "人理待续"


def test_face_items_include_ces_and_are_newest_first(monkeypatch):
    """掉落头像包含礼装，按获得时间倒序（最新在前）。"""
    now = int(time.time())
    gacha = {0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000},
             1: {"name": "限定池", "gtype": "stone", "started_at": now - 5000}}
    rows = [
        [1, 200, now - 40], [2, 3, now - 39], [1, 100, now - 38],
        [1, 900, now - 37], [1, 300, now - 36], [1, 101, now - 35],
        [1, 901, now - 34],
    ]
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta({"0": [[1, 300, now - 200000]], "1": rows},
                          {"0": 1, "1": 6}), {})
    p = [x for x in data["pools"] if x["name"] == "限定池"][0]
    names = [f["name"] for f in p["face_items"]]
    # 五星必保留且排在最前（内部按获得时间倒序），其余掉落随后
    assert names[:2] == ["五星从者B", "五星从者A"]
    assert "四星礼装F" in names and "五星礼装E" in names
    assert names.index("五星从者A") < names.index("四星礼装F")


def test_detail_keeps_all_five_stars_even_beyond_twelve(monkeypatch):
    """池里掉落超过 12 个时，较早的五星也不能被截掉（果子龙 2 只只显示 1 只）。"""
    now = int(time.time())
    # started_at 与记录同一天，避免跨午夜时 _verify 判成「未覆盖开池首日」
    gacha = {1: {"name": "限定池", "gtype": "stone", "started_at": now - 1000}}
    rows = [[1, 100, now - 1000], [1, 101, now - 900]]
    rows += [[1, 200, now - 800 + i] for i in range(20)]
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta({"1": rows}, {"1": 22}), {})
    names = [f["name"] for f in data["pools"][0]["face_items"]]
    assert "五星从者A" in names and "五星从者B" in names


def test_summary_tags_up_off_bag_normal(monkeypatch):
    """抽卡总结的 UP/歪/福袋/常驻 标签按卡池与 featured 判定。"""
    now = int(time.time())
    gacha = {
        1: {"name": "限定A", "gtype": "stone", "started_at": now - 600,
            "featured": {100}},
        2: {"name": "限定B", "gtype": "stone", "started_at": now - 550,
            "featured": {999}},
        3: {"name": "福袋召唤", "gtype": "chargeStone", "started_at": now - 500,
            "featured": set()},
        4: {"name": "剧情召唤", "gtype": "stone", "started_at": now - 450,
            "featured": set()},
    }
    hist = {"1": [[1, 100, now - 400]], "2": [[1, 101, now - 350]],
            "3": [[1, 100, now - 300]], "4": [[1, 101, now - 250]]}
    nums = {"1": 1, "2": 1, "3": 1, "4": 1}
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta(hist, nums), {})
    st = data["sum_stat"]
    assert st == {"total": 4, "up": 1, "off": 1, "bag": 1, "normal": 1,
                  "unknown": 0, "up_rate": 50.0}
    assert len(data["sum_pools"]) == 4
    assert data["summary"]["bag_times"] == 1
    assert data["summary"]["bag_four"] == 0


def test_gacha_table_for_uses_user_gacha_time_for_unknown():
    """未收录 gachaId：用 userGacha.createdAt 作为开池时间兜底。"""
    from core.recent_record import gacha_table_for

    ts = int(time.time()) - 3600
    meta = {"sync": {"gacha_raw": [{"gachaId": "999999", "createdAt": ts}]}}
    info = gacha_table_for(meta)[999999]
    assert info["started_at"] == ts
    assert "未收录" in info["name"]


def test_detail_skips_ce4_only_pool(monkeypatch):
    """只有四星礼装的池不算「有有效输出」，不占最近明细名额。"""
    now = int(time.time())
    gacha = {0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000},
             1: {"name": "限定池", "gtype": "stone", "started_at": now - 5000},
             2: {"name": "只有四星礼装", "gtype": "stone", "started_at": now - 5000}}
    rows = [[1, 100, now - 40], [1, 901, now - 39]]
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta({"0": [[1, 300, now - 20000]],
                           "1": rows, "2": [[1, 901, now - 38]]},
                          {"0": 1, "1": 2, "2": 1}), {})
    assert "只有四星礼装" not in [p["name"] for p in data["pools"]]
    assert data["quiet"]["pools"] == 1


def test_override_keeps_db_featured():
    """补录表没写 featured 时，不能把 DB 的 UP 名单清空。"""
    from core.recent_record import _merge_gacha

    out = _merge_gacha({1: {"name": "旧", "featured": {100}}},
                       {1: {"name": "新", "featured": set()}})
    assert out[1]["name"] == "新" and out[1]["featured"] == {100}


def test_featured_override_applies_to_recent_record(monkeypatch, tmp_path):
    """最近抽卡记录和年度记录共用 gacha_featured.json 补录 UP 名单。"""
    ov = tmp_path / "gacha_featured.json"
    ov.write_text(json.dumps({"1": [100]}), encoding="utf-8")
    monkeypatch.setattr(rr, "GACHA_FEATURED_OVERRIDES", ov, raising=False)
    now = int(time.time())
    gacha = {1: {"name": "限定池", "gtype": "stone", "started_at": now - 500,
                 "featured": set()}}
    rows = [[1, 100, now - 100]]
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta({"1": rows}, {"1": 1}), {})
    assert data["sum_stat"]["up"] == 1
    assert data["sum_stat"]["unknown"] == 0
    assert data["sum_pools"][0]["cards"][0]["src"] == "up"


def test_featured_override_does_not_clear_db_featured(monkeypatch, tmp_path):
    """补录里空名单不生效，DB 已有的 UP 名单仍保留。"""
    ov = tmp_path / "gacha_featured.json"
    ov.write_text(json.dumps({"1": [], "2": [101]}), encoding="utf-8")
    monkeypatch.setattr(rr, "GACHA_FEATURED_OVERRIDES", ov, raising=False)
    now = int(time.time())
    gacha = {
        1: {"name": "限定池A", "gtype": "stone", "started_at": now - 500,
            "featured": {100}},
        2: {"name": "限定池B", "gtype": "stone", "started_at": now - 500,
            "featured": set()},
    }
    rows_a = [[1, 100, now - 100]]
    rows_b = [[1, 101, now - 90]]
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta({"1": rows_a, "2": rows_b}, {"1": 1, "2": 1}), {})
    assert data["sum_stat"]["up"] == 2
    assert data["sum_stat"]["unknown"] == 0


def test_special_pool_counts_available_as_up_and_other_as_off(monkeypatch):
    """特殊池：池内可获得从者算 UP，池外算歪，不再出现未定。"""
    now = int(time.time())
    gacha = {
        0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000,
            "featured": set(), "available": set()},
        1: {"name": "英灵极点推荐召唤", "gtype": "stone", "started_at": now - 500,
            "featured": set(), "available": {100}},
    }
    hist = {"0": [[1, 300, now - 50000]],
            "1": [[1, 100, now - 400], [1, 101, now - 350]]}
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta(hist, {"0": 1, "1": 2}), {})
    st = data["sum_stat"]
    assert st["up"] == 1 and st["off"] == 1 and st["unknown"] == 0
    pool = [p for p in data["pools"] if p["name"] == "英灵极点推荐召唤"][0]
    assert pool["kind"] == "特殊"
    cards = {c["svt_id"]: c["src"] for c in data["sum_pools"][0]["cards"]}
    assert cards == {100: "up", 101: "off"}


def test_recent_card_shows_pool_draws_source_counts_and_rate(monkeypatch):
    from core.recent_record_card import html

    now = int(time.time())
    gacha = {
        0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000,
            "featured": set()},
        1: {"name": "英灵极点推荐召唤", "gtype": "stone", "started_at": now - 500,
            "featured": set(), "available": {100}},
    }
    hist = {"0": [[1, 300, now - 50000]],
            "1": [[1, 100, now - 400], [1, 101, now - 350]]}
    _patch(monkeypatch, gacha, SVT, CE)
    data = rr.build(_meta(hist, {"0": 1, "1": 2}), {})
    h = html(data, 0)
    assert "五星来源" in h and "UP 命中率" in h
    assert '<span class="tg bag">福袋</span>' in h
    assert h.index("福袋") < h.index("UP 命中率")
    assert '<div class="ypdraw">2<s>抽</s></div>' in h


def test_legacy_gap_markers_are_not_shown(monkeypatch):
    """旧版 hist_gaps（未排除友情点）不应再让最近记录显示不完整。"""
    now = int(time.time())
    gacha = {0: {"name": "旧池", "gtype": "stone", "started_at": now - 200000},
             1: {"name": "限定池", "gtype": "stone", "started_at": now - 100}}
    hist = {"0": [[1, 300, now - 50000]], "1": [[1, 100, now - 5]]}
    _patch(monkeypatch, gacha, SVT, CE)
    meta = {"sync": {"hist": hist, "nums": {"0": 1, "1": 1},
                     "hist_base": {},
                     "hist_gaps": [{"from": now - 10, "to": now, "days": 1,
                                    "missing": 120, "pools": 6}],
                     "hist_incomplete": True}}
    data = rr.build(meta, {})
    assert data["incomplete"] is False


def test_unknown_gacha_still_shows_new_servant(monkeypatch):
    """卡池尚未进 gacha_names 时显示未收录卡池，但新从者仍要正常展示。"""
    import time
    now = int(time.time())
    gachas = {}
    svt = {1002200: {"name": "阿斯克拉波斯", "rarity": 5}}
    monkeypatch.setattr(rr, "_gacha_table", lambda: gachas)
    monkeypatch.setattr(rr, "_card_tables", lambda: (svt, {}))
    meta = {
        "sync": {
            "hist": {"5999999": [[1, 1002200, now - 100]]},
            "nums": {"5999999": 1},
            "hist_base": {"5999999": {"num": 1, "cards": 1, "partial": False}},
            "hist_gaps": [], "hist_gap_ver": 2, "hist_incomplete": False,
            "gacha_raw": [{"gachaId": "5999999", "num": "1",
                           "createdAt": str(now - 100),
                           "updatedAt": str(now - 100)}],
        },
    }
    data = rr.build(meta, {})
    p = data["pools"][0]
    assert p["gid"] == "5999999"
    assert p["name"] == "未收录卡池 #5999999"
    assert [f["name"] for f in p["five"]] == ["阿斯克拉波斯"]
    assert "阿斯克拉波斯" in rr.text(data)

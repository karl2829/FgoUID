# -*- coding: utf-8 -*-
"""官方单池上限：最近抽卡记录的部分记录展示 + 五星逆推。"""
from __future__ import annotations

import time

from core import hist_infer
from core import recent_record as rr
from core import recent_record_card as rrc


def _fake_year(monkeypatch):
    monkeypatch.setattr(hist_infer.game_year, "newyear_starts", lambda: {})
    monkeypatch.setattr(hist_infer.game_year, "year_of",
                        lambda ts, starts=None: 2027)
    monkeypatch.setattr(hist_infer.game_year, "year_bounds",
                        lambda year, starts=None: (0, 10 ** 12))


def test_annotate_infers_missing_five_from_snapshot(monkeypatch):
    _fake_year(monkeypatch)
    now = int(time.time())
    meta = {
        "sync": {
            "hist": {"1": [[1, 100, now - 1200], [1, 100, now - 1100],
                           [1, 100, now - 1000], [1, 100, now - 900]]},
            "nums": {"1": 606},
            "gacha_raw": [{"gachaId": "1", "createdAt": str(now - 2000)}],
        },
        "coll_raw": {"100": {"totalGetNum": "5"},
                     "101": {"totalGetNum": "7"},
                     "102": {"totalGetNum": "4"}},
        "snapshots": {"2026": {"101": 6}},
        "usv_raw": {"100": {"updatedAt": str(now - 1900)},
                    "101": {"updatedAt": str(now - 1800)},
                    "102": {"updatedAt": str(now - 2500)}},
    }
    stats = [{"gid": "1", "cap_hit": True, "cap_missing": 100,
              "num": 606, "draws": 506, "started_at": now - 2000,
              "first_ts": now - 500, "inferred_five": []}]
    svt = {100: {"name": "领主洛格雷斯", "rarity": 5},
           101: {"name": "诸葛孔明", "rarity": 5},
           102: {"name": "不该归属的五号", "rarity": 5}}
    hist_infer.annotate(meta, stats, svt)
    got = {int(x["id"]): x for x in stats[0]["inferred_five"]}
    assert set(got) == {100, 101}
    assert got[100]["count"] == 1 and got[100]["ts"] == now - 1900
    assert got[101]["count"] == 1 and got[101]["ts"] == now - 1800
    assert got[100]["confidence"] == "high"
    assert 102 not in got


def test_annotate_does_not_use_collection_encounter_time(monkeypatch):
    """图鉴 createdAt 是首次遭遇时间，即使落在缺失窗口也不能当获得时间。"""
    _fake_year(monkeypatch)
    now = int(time.time())
    meta = {
        "sync": {"hist": {"1": [[1, 100, now - 1200]]},
                 "nums": {"1": 606},
                 "gacha_raw": [{"gachaId": "1", "createdAt": str(now - 2000)}]},
        # 首次遭遇落在缺失窗口内，但 userSvt 的获得时间在窗口外。
        "coll_raw": {"100": {"totalGetNum": "5", "createdAt": str(now - 1900)}},
        "snapshots": {"2026": {}},
        "usv_raw": {"100": {"createdAt": str(now - 5000),
                            "updatedAt": str(now - 4000)}},
    }
    stats = [{"gid": "1", "cap_hit": True, "cap_missing": 100,
              "num": 606, "draws": 506, "started_at": now - 2000,
              "first_ts": now - 500, "inferred_five": []}]
    hist_infer.annotate(meta, stats, {100: {"name": "A", "rarity": 5}})
    assert stats[0]["inferred_five"] == []


def test_annotate_requires_prior_snapshot(monkeypatch):
    _fake_year(monkeypatch)
    now = int(time.time())
    meta = {
        "sync": {"hist": {"1": [[1, 100, now - 1200]]},
                 "nums": {"1": 606},
                 "gacha_raw": [{"gachaId": "1", "createdAt": str(now - 2000)}]},
        "coll_raw": {"100": {"totalGetNum": "5"}},
        "snapshots": {},
        "usv_raw": {"100": {"updatedAt": str(now - 1900)}},
    }
    stats = [{"gid": "1", "cap_hit": True, "cap_missing": 100,
              "num": 606, "draws": 506, "started_at": now - 2000,
              "first_ts": now - 500, "inferred_five": []}]
    hist_infer.annotate(meta, stats, {100: {"name": "A", "rarity": 5}})
    assert stats[0]["inferred_five"] == []


def test_recent_record_shows_partial_pool_and_inferred_five(monkeypatch):
    _fake_year(monkeypatch)
    now = int(time.time())
    gacha = {
        0: {"name": "起点池", "gtype": "stone", "started_at": now - 100000,
            "featured": set(), "available": set()},
        1: {"name": "官方上限池", "gtype": "stone", "started_at": now - 2000,
            "featured": {100}, "available": set()},
    }
    svt = {100: {"name": "领主洛格雷斯", "rarity": 5},
           101: {"name": "诸葛孔明", "rarity": 5},
           300: {"name": "三星从者", "rarity": 3}}
    monkeypatch.setattr(rr, "_gacha_table", lambda: gacha)
    monkeypatch.setattr(rr, "_card_tables", lambda: (svt, {}))
    monkeypatch.setattr(rrc, "_gacha_table", lambda: gacha, raising=False)
    # 506 张卡：4 个已知五星 + 502 个三星
    rows = [[1, 100, now - 1500 + i] for i in range(4)]
    rows += [[1, 300, now - 1400 + i] for i in range(502)]
    meta = {
        "sync": {
            "hist": {"0": [[1, 300, now - 100000]], "1": rows},
            "nums": {"0": 1, "1": 606},
            "hist_base": {"1": {"num": 606, "cards": 506, "partial": True}},
            "hist_gaps": [], "hist_gap_ver": 2, "hist_incomplete": False,
            "gacha_raw": [{"gachaId": "1", "createdAt": str(now - 2000)}],
        },
        "coll_raw": {"100": {"totalGetNum": "5"},
                     "101": {"totalGetNum": "7"}},
        "snapshots": {"2026": {"101": 6}},
        "usv_raw": {"100": {"updatedAt": str(now - 1900)},
                    "101": {"updatedAt": str(now - 1800)}},
    }
    data = rr.build(meta, {})
    assert data["summary"]["verified_pools"] == 1      # 只有起点池计入精确统计
    assert len(data["partial_pools"]) == 1
    p = data["partial_pools"][0]
    assert p["gid"] == "1" and p["draws"] == 506 and p["num"] == 606
    assert p["missing"] == 100
    names = {x["name"] for x in p["inferred_five"]}
    assert names == {"领主洛格雷斯", "诸葛孔明"}
    assert "官方已删除最早 100 抽" in data["cap_note"]
    # 部分记录放进「最近抽卡明细」，不再单独开一节
    shown = [x for x in data["pools"] if x.get("partial")]
    assert len(shown) == 1 and shown[0]["gid"] == "1"
    text = rr.text(data)
    assert "◐ " in text
    assert "606 抽" in text and "五星 6" in text
    assert "总记录606条，因超过官方记录上限被删除100条，当前记录506条。" in text
    assert "因记录缺失，此卡池不参与当前卡片出货率统计。" in text
    assert "记录缺失五星" in text
    h = rrc.html(data, 0)
    assert "pb partial" in h
    assert "606 抽" in h and "五星 6" in h
    assert "已记录五星" not in h
    assert ('总记录<span class="pnum">606</span>条，因超过官方记录上限被删除'
            '<span class="pnum">100</span>条，当前记录<span class="pnum">506</span>条。') in h
    assert "因记录缺失，此卡池不参与当前卡片出货率统计。" in h
    assert h.count('class="picon"') == 2
    # 御主信息下面不再重复提示官方删除
    assert "官方已删除最早" not in h
    # 抽卡总结：缺失五星也展示，但不显示抽数；首个已知五星抽数不可核实也不显示
    sp = [x for x in data["sum_pools"] if x.get("partial")]
    assert len(sp) == 1
    cards = sp[0]["cards"]
    assert len(cards) == 6
    inferred = [c for c in cards if c.get("inferred")]
    assert len(inferred) == 2
    assert all(not c.get("cost_verified") and int(c.get("cost") or 0) == 0
               for c in inferred)
    known = [c for c in cards if not c.get("inferred")]
    assert len(known) == 4
    assert any(not c.get("cost_verified") for c in known)
    assert any(c.get("cost_verified") for c in known)
    missing_cards = [c for c in cards if c.get("record_missing")]
    assert len(missing_cards) == 3          # 首个已知五星 + 2 个逆推缺失五星
    assert "<span class=\"finfer\">记录缺失</span>" in h
    assert h.count('<span class="finfer">记录缺失</span>') == 3
    assert "推定" not in h
    assert "0抽" not in h


def test_partial_baseline_without_cap_hit_uses_normal_style(monkeypatch):
    """首次抓取基线 partial 但记录完整（未到 500 上限）的池不能红框/报缺失。"""
    now = int(time.time())
    gacha = {1: {"name": "正常满记录池", "gtype": "stone",
                 "started_at": now - 500, "featured": {100}, "available": set()}}
    svt = {100: {"name": "五星从者", "rarity": 5}, 300: {"name": "三星从者", "rarity": 3}}
    monkeypatch.setattr(rr, "_gacha_table", lambda: gacha)
    monkeypatch.setattr(rr, "_card_tables", lambda: (svt, {}))
    rows = [[1, 100, now - 400]]
    rows += [[1, 300, now - 399 + i] for i in range(268)]
    meta = {
        "sync": {
            "hist": {"1": rows}, "nums": {"1": 269},
            "hist_base": {"1": {"num": 269, "cards": 269, "partial": True}},
            "hist_gaps": [], "hist_gap_ver": 2, "hist_incomplete": False,
        },
    }
    data = rr.build(meta, {})
    assert data["partial_pools"] == []
    p = data["pools"][0]
    assert p["cap_hit"] is False and p["partial"] is True
    h = rrc.html(data, 0)
    assert "pb partial" not in h
    assert "官方单池明细记录上限500条" not in h
    assert "269 抽" in h


def test_annotate_uses_first_acquired_time_when_updated_is_later(monkeypatch):
    """首次获得时间在缺失窗口内，但 updatedAt 被后续重复获得更新到窗口外。"""
    _fake_year(monkeypatch)
    now = int(time.time())
    meta = {
        "sync": {"hist": {"1": [[1, 100, now - 1200]]},
                 "nums": {"1": 606},
                 "gacha_raw": [{"gachaId": "1", "createdAt": str(now - 2000)}]},
        "coll_raw": {"100": {"totalGetNum": "5", "createdAt": str(now - 1900)}},
        "snapshots": {"2026": {}},
        "usv_raw": {"100": {"createdAt": str(now - 1900),
                            "updatedAt": str(now - 100)}},
    }
    stats = [{"gid": "1", "cap_hit": True, "cap_missing": 100,
              "num": 606, "draws": 506, "started_at": now - 2000,
              "first_ts": now - 500, "inferred_five": []}]
    svt = {100: {"name": "A", "rarity": 5}}
    hist_infer.annotate(meta, stats, svt)
    assert len(stats[0]["inferred_five"]) == 1
    assert stats[0]["inferred_five"][0]["ts"] == now - 1900


def test_annotate_falls_back_without_timestamps_when_single_cap_pool(monkeypatch):
    """旧五星无窗口内时间且同年度只有唯一截断卡池：按中等置信度归入缺失。"""
    _fake_year(monkeypatch)
    now = int(time.time())
    meta = {
        "sync": {"hist": {"1": [[1, 100, now - 1200]]},
                 "nums": {"1": 517},
                 "gacha_raw": [{"gachaId": "1", "createdAt": str(now - 2000)}]},
        "coll_raw": {"100": {"totalGetNum": "3", "createdAt": "2017-01-01"}},
        "snapshots": {"2026": {}},
        "usv_raw": {"100": {"createdAt": "2017-01-01",
                            "updatedAt": "2017-01-02"}},
    }
    stats = [{"gid": "1", "cap_hit": True, "cap_missing": 17,
              "num": 517, "draws": 500, "started_at": now - 2000,
              "first_ts": now - 500, "inferred_five": []}]
    svt = {100: {"name": "A", "rarity": 5}}
    model = {"grid_year": [{"svt_id": 100, "pool_id": 1, "count": 3}]}
    hist_infer.annotate(meta, stats, svt, model)
    assert len(stats[0]["inferred_five"]) == 1
    item = stats[0]["inferred_five"][0]
    assert item["count"] == 2 and item["confidence"] == "medium"
    assert item["ts"] == now - 500

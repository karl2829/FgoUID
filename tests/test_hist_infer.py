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
    text = rr.text(data)
    assert "部分记录" not in text or "◐" in text
    assert "已记录 506/606 抽" in text and "推定缺失五星" in text
    h = rrc.html(data, 0)
    assert "部分记录" in h and "推定" in h
    assert "已记录" in h and "官方单池履历约 500 条" in h
    assert "{{" not in h

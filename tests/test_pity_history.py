# -*- coding: utf-8 -*-
"""国服 330 抽保底三阶段与年度 UP 单池审计回归。"""
from __future__ import annotations

from core import pity_history
from core.account_card import year_up_investment

HISTORY = [
    {"id": "no_pity", "mode": "none", "effective_from": None,
     "effective_to": "2024-07-18T19:00:00+08:00", "threshold_summons": None,
     "max_guarantees": 0, "first_gacha_id": None},
    {"id": "once_per_pool", "mode": "once_per_pool",
     "effective_from": "2024-07-18T19:00:00+08:00",
     "effective_to": "2025-07-28T14:00:00+08:00",
     "threshold_summons": 330, "max_guarantees": 1,
     "first_gacha_id": 5002666},
    {"id": "repeat_every_330", "mode": "repeat_every_330",
     "effective_from": "2025-07-28T14:00:00+08:00",
     "effective_to": None, "threshold_summons": 330,
     "max_guarantees": None, "first_gacha_id": 5002906},
]


def _phases():
    return pity_history.phases_from_contract({"pity": {"history": HISTORY}})


def test_first_gacha_wins_over_maintenance_timestamp():
    phases = _phases()
    # 维护开始 14:00，官方生效 19:00；首个池必须靠 gachaId 归入 once_per_pool。
    p = pity_history.phase_for_pool(phases, 5002666, 1710000000)
    assert p and p["mode"] == "once_per_pool"


def test_phase_boundaries_and_minimum_outputs():
    phases = _phases()
    none = pity_history.phase_for_pool(phases, 1, 1700000000)
    assert none and none["mode"] == "none"
    once = pity_history.phase_for_pool(
        phases, 1, 1725000000)  # 2024-08-30
    assert once and once["mode"] == "once_per_pool"
    repeat = pity_history.phase_for_pool(
        phases, 1, 1760000000)  # 2025-10-09
    assert repeat and repeat["mode"] == "repeat_every_330"
    assert pity_history.min_guaranteed_outputs(none, 1000) == 0
    assert pity_history.min_guaranteed_outputs(once, 329) == 0
    assert pity_history.min_guaranteed_outputs(once, 330) == 1
    assert pity_history.min_guaranteed_outputs(once, 660) == 1
    assert pity_history.min_guaranteed_outputs(repeat, 329) == 0
    assert pity_history.min_guaranteed_outputs(repeat, 330) == 1
    assert pity_history.min_guaranteed_outputs(repeat, 660) == 2


def test_uncertain_target_is_unverified_not_mismatch():
    model = {
        "mode": "year",   # 没有 grid：不能断言未持有
        "year_pool_draws": [{"gid": 1, "draws": 330}],
        "year_pools": [],
    }
    gacha = {1: {"kind": "限定", "featured": {100},
                 "started_at": 1725000000, "ended_at": 1728000000}}
    svt = {100: {"rarity": 5, "name": "满宝不可见"}}
    row = year_up_investment(model, gacha, svt, _phases())[0]
    assert row["pity"]["unverified"] is True
    assert row["pity"]["mismatch"] is False
    assert row["pity"]["minimum"] == 1


def _model():
    return {
        "mode": "year", "grid": [],
        "year_pool_draws": [
            {"gid": 1, "draws": 330},   # once_per_pool
            {"gid": 2, "draws": 330},   # repeat_every_330
            {"gid": 3, "draws": 330},   # repeat_every_330，同一目标第二池
            {"gid": 4, "draws": 99},    # repeat_every_330，同目标跨池 99+275
            {"gid": 5, "draws": 275},
        ],
        "year_pools": [],
    }


def test_annual_up_audits_each_pool_not_total_draws():
    gacha = {
        1: {"kind": "限定", "featured": {100}, "started_at": 1725000000,
            "ended_at": 1728000000},
        2: {"kind": "限定", "featured": {200}, "started_at": 1760000000,
            "ended_at": 1763000000},
        3: {"kind": "限定", "featured": {200}, "started_at": 1761000000,
            "ended_at": 1764000000},
        4: {"kind": "限定", "featured": {300}, "started_at": 1760000000,
            "ended_at": 1761000000},
        5: {"kind": "限定", "featured": {300}, "started_at": 1762000000,
            "ended_at": 1763000000},
    }
    svt = {100: {"rarity": 5, "name": "单次"}, 200: {"rarity": 5, "name": "重复"},
           300: {"rarity": 5, "name": "跨池"}}
    rows = {r["svt_id"]: r for r in year_up_investment(
        _model(), gacha, svt, _phases())}

    once = rows[100]["pity"]
    assert once["minimum"] == 1 and once["mismatch"] is True
    assert once["pools"][0]["mode"] == "once_per_pool"

    repeat = rows[200]["pity"]
    assert repeat["minimum"] == 2
    assert repeat["mismatch"] is True
    assert [p["minimum"] for p in repeat["pools"]] == [1, 1]

    # 99 + 275 合起来 374 > 330，但两个池各自没到 330：不能合并触发。
    cross = rows[300]["pity"]
    assert cross["minimum"] == 0 and cross["mismatch"] is False
    assert [p["minimum"] for p in cross["pools"]] == [0, 0]

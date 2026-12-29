# -*- coding: utf-8 -*-
"""年度快照：累计次数、只留最近 3 年、跨年固化。"""
from __future__ import annotations

from core.snapshot import build, summary, update


def test_build_only_counts_obtained_five_stars():
    rep = {"userSvtCollection": [
        {"svtId": 1, "totalGetNum": 3, "getNum": 3},
        {"svtId": 2, "totalGetNum": 0, "getNum": 0},
    ]}
    assert build(rep) == {"1": 3}


def test_update_keeps_three_years_only():
    meta = {}
    for y in ("2020", "2021", "2022", "2023"):
        update(meta, {"1": int(y)}, year=y, now=1)
    assert sorted(meta["snapshots"]) == ["2021", "2022", "2023"]
    assert set(meta["snapshots_at"]) == {"2021", "2022", "2023"}


def test_previous_year_is_frozen_after_rollover():
    meta = {}
    update(meta, {"7": 2}, year="2026", now=100)
    update(meta, {"7": 5}, year="2027", now=200)
    assert meta["snapshots"]["2026"] == {"7": 2}
    assert meta["snapshots"]["2027"] == {"7": 5}


def test_summary_lists_years():
    meta = {}
    update(meta, {"1": 1}, year="2026", now=1)
    assert "2026" in summary(meta)
    assert summary({}) == "无"


def test_default_year_follows_game_year_boundary(monkeypatch):
    import time
    from core import game_year

    monkeypatch.setattr(game_year, "newyear_starts", lambda: {})
    meta = {}
    now = int(time.mktime((2026, 12, 29, 19, 0, 0, 0, 0, -1)))
    update(meta, {"1": 1}, now=now)
    assert "2027" in meta["snapshots"]


def test_carry_forward_keeps_old_year_snapshot_and_aggregate():
    from core.snapshot import carry_forward

    old = {
        "snapshots": {"2025": {"1": 1}, "2026": {"1": 2}},
        "snapshots_at": {"2025": 10, "2026": 20},
        "year_agg": {"2026": {"draws": 5}},
        "prev_saved_at": 111,
    }
    new = {"snapshots": {"2027": {"1": 9}}, "snapshots_at": {"2027": 30}}
    out = carry_forward(old, new)
    assert set(out["snapshots"]) == {"2025", "2026", "2027"}
    assert out["snapshots"]["2026"] == {"1": 2}
    assert out["snapshots"]["2027"] == {"1": 9}
    assert out["snapshots_at"]["2026"] == 20
    assert out["year_agg"] == {"2026": {"draws": 5}}
    assert out["prev_saved_at"] == 111

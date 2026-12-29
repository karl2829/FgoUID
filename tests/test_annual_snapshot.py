# -*- coding: utf-8 -*-
"""跨年快照工具：冻结上一游戏年度的 snapshots/year_agg/prev_model。"""
from __future__ import annotations

from core import recent_record, userprofile
from tools import annual_snapshot


def _model(year=2026):
    return {"year": year, "name": "测试", "_saved_at": 123}


def test_plan_snapshot_adds_missing_keys_without_overwrite(monkeypatch):
    meta = {
        "sync": {"hist": {"1": []}},
        "coll_raw": {"100": {"totalGetNum": 7, "getNum": 7}},
    }
    monkeypatch.setattr(recent_record, "year_summary",
                        lambda meta, year, now=None: {"year": year, "draws": 2})
    patch = annual_snapshot.plan_snapshot(_model(), meta, 2026, saved_at=999)
    assert patch["snapshots"]["2026"] == {"100": 7}
    assert patch["snapshots_at"]["2026"] == 999
    assert patch["year_agg"]["2026"]["draws"] == 2
    assert patch["prev_model"]["year"] == 2026
    assert "_saved_at" not in patch["prev_model"]
    assert patch["prev_saved_at"] == 999

    # 已有键不覆盖（防止开池后把下一年数据倒灌进旧年快照）
    meta2 = {
        "snapshots": {"2026": {"100": 3}},
        "snapshots_at": {"2026": 111},
        "year_agg": {"2026": {"draws": 9}},
        "prev_model": {"year": 2026, "name": "旧"},
        "prev_saved_at": 222,
        "sync": {"hist": {"1": []}},
        "coll_raw": {"100": {"totalGetNum": 7, "getNum": 7}},
    }
    assert annual_snapshot.plan_snapshot(_model(), meta2, 2026, saved_at=999) == {}    # 已有全部三类，无需补


def test_plan_snapshot_rebuilds_snapshot_from_coll_raw_and_keeps_three_years():
    meta = {
        "snapshots": {"2024": {"1": 1}, "2025": {"1": 2}},
        "coll_raw": {"100": {"totalGetNum": 4, "getNum": 4}},
    }
    patch = annual_snapshot.plan_snapshot(_model(), meta, 2026, saved_at=42)
    assert set(patch["snapshots"]) == {"2024", "2025", "2026"}
    assert patch["snapshots"]["2026"] == {"100": 4}


def test_preserve_saved_at_helper(tmp_path, monkeypatch):
    monkeypatch.setattr(userprofile, "_dir", lambda: tmp_path)
    userprofile.save("42", {"year": 2026, "name": "a"}, {"sync": {}})
    before = userprofile._read("42")
    assert userprofile.update_meta_preserve_saved_at("42", {"year_agg": {"2026": {"draws": 1}}})
    after = userprofile._read("42")
    assert after["saved_at"] == before["saved_at"]
    assert after["meta"]["year_agg"]["2026"]["draws"] == 1

# -*- coding: utf-8 -*-
"""固定事实层：只保留 pick/self/bag，不保留年度重建推断。"""
from core import gacha_facts


def test_extract_legacy_keeps_only_verified_fixed_events():
    legacy = {
        "known": {"2026": 3},
        "years": {"2026": {"confirmed": 3, "inferred": 1}},
        "servants": {"100": {"assigned_pool": {"kind": "up"}}},
        "supplement": [
            {"src": "up", "svt_id": 100, "year": 2026, "count": 2},
            {"src": "normal", "svt_id": 100, "year": 2025, "count": 1},
            {"src": "gift", "svt_id": 2801200, "year": 2026, "count": 4},
            {"src": "bag", "svt_id": 204800, "year": 2024, "count": 1, "ts": 1},
            {"src": "bag", "svt_id": 0, "year": 2025, "count": 2},
            {"src": "pick", "svt_id": 404300, "year": 2025, "count": 1},
        ],
    }
    out = gacha_facts.extract_legacy(legacy)
    assert [(x["src"], x["svt_id"]) for x in out["supplement"]] == [
        ("bag", 204800), ("pick", 404300)]
    assert "known" not in out and "years" not in out and "servants" not in out


def test_gacha_facts_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(gacha_facts.store, "data_dir", lambda: tmp_path)
    uid = "android:1"
    data = {"supplement": [{"src": "bag", "svt_id": 1, "year": 2024, "count": 1}]}
    gacha_facts.save(uid, data)
    assert gacha_facts.load(uid)["supplement"] == data["supplement"]

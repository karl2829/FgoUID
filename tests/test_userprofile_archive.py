# -*- coding: utf-8 -*-
"""汇总档跨年保留上一年的模型（年终总结 1 月中旬前要用）。"""
from __future__ import annotations

import pytest

from core import userprofile


@pytest.fixture()
def users_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(userprofile, "_dir", lambda: tmp_path)
    return tmp_path


def test_prev_model_kept_when_year_rolls(users_dir):
    userprofile.save("42", {"year": 2026, "name": "a"}, {"sync": {}})
    assert "prev_model" not in userprofile.load_meta("42")

    userprofile.save("42", {"year": 2027, "name": "a"}, {"sync": {}})
    prev = userprofile.load_meta("42").get("prev_model") or {}
    assert prev.get("year") == 2026
    assert "_saved_at" not in prev


def test_prev_model_survives_later_saves_same_year(users_dir):
    userprofile.save("42", {"year": 2026}, {})
    userprofile.save("42", {"year": 2027}, {})
    userprofile.save("42", {"year": 2027}, {})          # 同一年再同步一次
    prev = userprofile.load_meta("42").get("prev_model") or {}
    assert prev.get("year") == 2026


def test_prev_model_rolls_forward_again(users_dir):
    userprofile.save("42", {"year": 2026}, {})
    userprofile.save("42", {"year": 2027}, {})
    userprofile.save("42", {"year": 2028}, {})
    prev = userprofile.load_meta("42").get("prev_model") or {}
    assert prev.get("year") == 2027


def test_stale_prev_model_dropped(users_dir):
    userprofile.save("42", {"year": 2026}, {})
    userprofile.save("42", {"year": 2027}, {})
    userprofile.save("42", {"year": 2029}, {})          # 跨了两年，2026 没意义了
    assert (userprofile.load_meta("42").get("prev_model") or {}).get("year") == 2027


def test_load_returns_model_unchanged(users_dir):
    userprofile.save("42", {"year": 2026, "name": "a"}, {})
    m = userprofile.load("42")
    assert m["year"] == 2026 and m["name"] == "a"
    assert "_saved_at" in m


def test_load_prev_returns_archived_copy(users_dir):
    userprofile.save("42", {"year": 2026, "name": "old", "nested": {"x": 1}}, {})
    userprofile.save("42", {"year": 2027, "name": "new"}, {})
    prev = userprofile.load_prev("42", 2026)
    assert prev and prev["year"] == 2026 and prev["name"] == "old"
    assert userprofile.load_prev("42", 2027) is None
    assert userprofile.load_prev("42", 2025) is None
    prev["nested"]["x"] = 2
    assert (userprofile.load_meta("42").get("prev_model") or {})["nested"]["x"] == 1

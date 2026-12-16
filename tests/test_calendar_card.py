# -*- coding: utf-8 -*-
"""活动日历：维护过期过滤与时间轴分段。"""
from __future__ import annotations

import sqlite3
from datetime import date

from core import calendar_card, db


def test_past_maintenance_hidden_even_when_end_in_future():
    """12-17 时，start=12-12/end=12-20 的假维护不能留在时间轴。"""
    items = [
        {"id": "e1", "kind": "活动", "title": "活动", "start_at": "2026-12-15", "end_at": "2026-12-20"},
        {"id": "m1", "kind": "维护", "title": "维护", "start_at": "2026-12-12", "end_at": "2026-12-20"},
        {"id": "m2", "kind": "维护", "title": "旧维护", "start_at": "2026-12-10", "end_at": "2026-12-10"},
    ]
    m = calendar_card.build_model(items, today=date(2026, 12, 17))
    assert [r["kind"] for r in m["rows"]] == ["活动"]
    assert "停机维护" not in calendar_card._sections(m)
    assert "12-12 维护" not in calendar_card._axis(m)


def test_today_and_future_maintenance_kept():
    items = [
        {"id": "e1", "kind": "活动", "title": "活动", "start_at": "2026-12-15", "end_at": "2026-12-20"},
        {"id": "m1", "kind": "维护", "title": "今天维护", "start_at": "2026-12-17", "end_at": "2026-12-17"},
        {"id": "m2", "kind": "维护", "title": "未来维护", "start_at": "2026-12-20", "end_at": "2026-12-20"},
    ]
    m = calendar_card.build_model(items, today=date(2026, 12, 17))
    assert [r["kind"] for r in m["rows"]] == ["活动", "维护", "维护"]
    assert "停机维护" in calendar_card._sections(m)
    assert "12-17 维护" in calendar_card._axis(m)


def test_official_calendar_filters_past_maint_at_query(monkeypatch):
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE official_events(id TEXT, kind TEXT, title TEXT, raw_title TEXT,
        start_at TEXT, end_at TEXT, detail_url TEXT, banner_url TEXT, source TEXT, built_at TEXT);
    CREATE TABLE official_gacha(id TEXT, title TEXT, raw_title TEXT,
        start_at TEXT, end_at TEXT, banner_url TEXT, source TEXT, built_at TEXT);
    """)
    con.execute("INSERT INTO official_events VALUES ('m','maint','假维护','',"
                "'2020-01-01','2099-12-31','','','official','')")
    con.execute("INSERT INTO official_events VALUES ('e','event','进行中活动','',"
                "'2020-01-01','2099-12-31','','','official','')")
    con.execute("INSERT INTO official_events VALUES ('mf','maint','未来维护','',"
                "'2099-01-01','2099-01-01','','','official','')")
    monkeypatch.setattr(db, "_conn", lambda: con)
    items = db.official_calendar(60)
    ids = {x["id"] for x in items}
    assert "m" not in ids and "e" in ids and "mf" in ids

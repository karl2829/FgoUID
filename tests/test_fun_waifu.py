# -*- coding: utf-8 -*-
"""今日老婆/老公：池子按性别分流、同日幂等、最近 N 天不重复。"""
from core import fun


def _ids(pool):
    return {p["id"] for p in pool}


def test_pools_split_by_gender():
    wife, hus = _ids(fun._pool("wife")), _ids(fun._pool("husband"))
    assert wife and hus
    # 性别不明两边都收，所以会有交集；女性只在老婆池、男性只在老公池
    assert wife & hus                      # 不明的那批
    assert wife - hus                      # 女性
    assert hus - wife                      # 男性


def test_pools_exclude_unobtainable():
    from core.db import _unobtainable_ids

    bad = _unobtainable_ids()
    assert bad
    for kind in ("wife", "husband"):
        assert not (_ids(fun._pool(kind)) & bad)


def test_same_day_same_person():
    a = fun.today_waifu("u1", "2026-12-01", "wife")
    b = fun.today_waifu("u1", "2026-12-01", "wife")
    assert a["id"] == b["id"]


def test_wife_and_husband_differ():
    w = fun.today_waifu("u1", "2026-12-01", "wife")
    h = fun.today_waifu("u1", "2026-12-01", "husband")
    assert w["id"] != h["id"]


def test_no_repeat_within_keep_days():
    days = [f"2026-12-0{i}" for i in range(1, 5)]
    got = [fun.today_waifu("u2", d, "wife")["id"] for d in days]
    # 连续 4 天里，任意 3 天窗口内不重复
    assert len(set(got[:3])) == 3
    assert len(set(got[1:])) == 3


def test_state_file_keeps_only_recent():
    for i in range(1, 8):
        fun.today_waifu("u3", f"2026-12-{i:02d}", "wife")
    hist = fun._load_hist()
    assert len(hist["u3:wife"]) == fun.KEEP

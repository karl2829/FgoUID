# -*- coding: utf-8 -*-
"""首次同步的卡池窗口过滤：只拉窗口内还开过的池。"""
import time

from core.login import pools_in_window


def _ids(rows):
    from core.db import _conn

    con = _conn()
    try:
        return [int(r[0]) for r in con.execute(
            f"SELECT id FROM gacha_names WHERE id IN ({','.join('?' * len(rows))})",
            rows).fetchall()]
    finally:
        con.close()


def test_empty_inputs():
    assert pools_in_window([], 123) == set()
    assert pools_in_window([1, 2], 0) == {1, 2}


def test_recent_pool_kept_and_ancient_dropped():
    from core.db import _conn

    con = _conn()
    try:
        row = con.execute(
            "SELECT id, started_at, ended_at FROM gacha_names "
            "WHERE ended_at > 0 ORDER BY ended_at DESC LIMIT 1").fetchone()
        old = con.execute(
            "SELECT id, started_at, ended_at FROM gacha_names "
            "WHERE ended_at > 0 ORDER BY started_at ASC LIMIT 1").fetchone()
    finally:
        con.close()

    gid, _s, ended = int(row[0]), row[1], int(row[2])
    kept = pools_in_window([gid], ended - 3600)
    assert gid in kept

    gid_old, _s2, ended_old = int(old[0]), old[1], int(old[2])
    assert gid_old not in pools_in_window([gid_old], ended_old + 86400)


def test_ongoing_pool_always_kept():
    """ended_at=0 表示常驻未关，任何窗口都要拉。"""
    from core.db import _conn

    con = _conn()
    try:
        row = con.execute("SELECT id FROM gacha_names WHERE ended_at = 0 LIMIT 1").fetchone()
    finally:
        con.close()
    if row is None:
        return
    assert int(row[0]) in pools_in_window([int(row[0])], int(time.time()))


def test_unknown_ids_ignored():
    # 元数据缺失的池不能断言 60 天内没抽过：保守保留，请求一次官方记录
    assert pools_in_window([999999999], int(time.time())) == {999999999}


def test_friend_point_detected():
    from core.login import is_friend_point

    assert is_friend_point(1)          # 友情点召唤
    assert not is_friend_point(500139) # 剧情召唤不是友情池


def test_retention_cutoff_from_history():
    """边界 = 历史里最早一条记录 - 1 天。"""
    from core.login import retention_cutoff

    hist = {"1": [[1, 0, 1000000], [1, 0, 500000]], "2": [[1, 0, 900000]]}
    assert retention_cutoff(hist) == 500000 - 86400
    assert retention_cutoff({}) == 0


def test_stale_long_pool_rules():
    from core.login import is_stale_long_pool

    now = 1_800_000_000
    assert is_stale_long_pool(101, now)          # 新手教程用
    assert not is_stale_long_pool(500139, now)   # 剧情召唤（stone，不算福袋）


def test_manual_override_pool_enters_sync_window(monkeypatch):
    """卡池表没收录、但人工补过时间的池按补录时间进入同步窗口（固定时间，不依赖当前时刻）。"""
    from core import recent_record

    gid = 999999998
    monkeypatch.setattr(
        recent_record, "_gacha_overrides",
        lambda: {gid: {"name": "补录测试池", "gtype": "stone",
                       "started_at": 1000, "ended_at": 2000}},
    )
    assert gid in pools_in_window([gid], 1500)
    assert gid not in pools_in_window([gid], 2500)


def test_pools_in_window_uses_user_gacha_created_at():
    """卡池表时间缺失/滞后时，用 userGacha.createdAt 兜底。"""
    import time as _t

    now = int(_t.time())
    gid = 500139          # 剧情池：卡池表开池时间早于窗口
    assert gid in pools_in_window([gid], now - 60 * 86400, {gid: now - 86400})


def test_unknown_pool_uses_user_gacha_time():
    """未收录池：有 createdAt 时只请求窗口内的，避免老 5000xxxx 全量重拉。"""
    import time as _t

    now = int(_t.time())
    since = now - 60 * 86400
    assert pools_in_window([999999999], since, {}) == set()
    assert pools_in_window([999999999], since,
                           {999999999: now - 86400}) == {999999999}
    assert pools_in_window([999999999], since,
                           {999999999: now - 90 * 86400}) == set()

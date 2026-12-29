# -*- coding: utf-8 -*-
"""详细抽卡记录的累积/断档/整理规则。"""
from __future__ import annotations

import time

from core.hist_store import (GAP_DAYS, GAP_VER, apply_repairs, describe, draw_total,
                             draws_grew, is_incomplete, merge_hist, merge_rows,
                             missing_draws, pool_cards, pool_health,
                             pools_needing_repair, tidy, visible_gaps)


def _rows(*ts):
    return [[1, 100, t] for t in ts]


def test_merge_keeps_history_when_continuous():
    now = int(time.time())
    old = {"1": _rows(now - 30 * 86400), "2": _rows(now - 20 * 86400)}
    fresh = {"2": _rows(now - 20 * 86400, now - 86400)}
    merged, info = merge_hist(old, fresh)
    assert info["action"] == "append"
    assert set(merged) == {"1", "2"}
    assert len(merged["2"]) == 2
    assert info["start"] == now - 30 * 86400


def test_merge_never_drops_old_pools():
    """并集合并：无论隔多久，旧池（含旧行）都不能丢。"""
    now = int(time.time())
    old = {"1": _rows(now - 200 * 86400)}
    fresh = {"2": _rows(now - 86400)}
    merged, info = merge_hist(old, fresh)
    assert info["action"] == "append"
    assert set(merged) == {"1", "2"}
    assert merged["1"] == old["1"]


def test_missing_draws_detects_expired_draws_after_long_absence():
    """60 天没登录、期间抽过且记录已过期：增量对不上 → 记缺口。"""
    now = int(time.time())
    last = now - 90 * 86400
    # 上次 5 抽，这次 7 抽；本次一条卡行都拉不到（全过期）
    miss = missing_draws({"1": 5}, {"1": 7}, {}, last)
    assert miss == {"1": 2}


def test_missing_draws_is_empty_when_only_new_draws_are_captured():
    """隔了 60 天但期间没抽、今天才抽：拉到的行数正好等于增量 → 不算缺口。"""
    now = int(time.time())
    last = now - 90 * 86400
    fresh = {"1": [[1, 100, now - 3600]]}
    assert missing_draws({"1": 5}, {"1": 6}, fresh, last) == {}


def test_missing_draws_counts_only_cards_after_last_sync():
    """只数上次同步之后的卡行；更早的旧行不能拿来充数。"""
    now = int(time.time())
    last = now - 10 * 86400
    fresh = {"1": [[1, 100, last - 3600], [1, 101, now - 60]]}
    # 增量 3 抽，只有 1 条是同步之后的新行 → 缺 2
    assert missing_draws({"1": 2}, {"1": 5}, fresh, last) == {"1": 2}


def test_missing_draws_no_change_or_no_baseline():
    now = int(time.time())
    last = now - 90 * 86400
    assert missing_draws({"1": 5}, {"1": 5}, {}, last) == {}
    assert missing_draws({}, {"2": 3}, {}, last) == {}
    assert missing_draws({"1": 0}, {"1": 7}, {}, last) == {}


def test_merge_rows_keeps_max_duplicate_count():
    """同一键在旧/新里出现多次：取最大次数，不能重复累加。"""
    a, b, t = 1, 100, 1700000000
    old = [[a, b, t], [a, b, t], [1, 200, t + 1]]
    fresh = [[a, b, t], [1, 300, t + 2]]
    out = merge_rows(old, fresh)
    assert len(out) == 4           # 键 (a,b,t) 出现 2 次 + 另外两条
    assert len({(r[0], r[1], r[2]) for r in out}) == 3


def test_pool_cards_ignores_item_rows():
    """giftType=2 是道具（魔力棱镜等），不能算抽数。"""
    rows = [[1, 100, 1], [2, 3, 1], [1, 200, 2], [2, 3, 2]]
    assert pool_cards(rows) == 2


def test_pool_health_with_and_without_baseline():
    rows = [[1, 100, 1], [1, 200, 2]]
    # 没有基线：卡行 < num 只能说明池子早于记录起点（partial），不能断言丢了数据
    h = pool_health(rows, 10)
    assert h["complete"] is True and h["partial"] is True
    assert pool_health(rows, 2)["complete"] is True and pool_health(rows, 2)["partial"] is False
    # 有基线：增量对得上才算完整
    base = {"num": 10, "cards": 2}
    more = rows + [[1, 300, 3], [1, 400, 4]]
    assert pool_health(more, 12, base)["complete"] is True
    assert pool_health(more, 13, base)["complete"] is False


def test_merge_keeps_old_when_nothing_fetched():
    now = int(time.time())
    old = {"1": _rows(now - 86400)}
    merged, info = merge_hist(old, {})
    assert info["action"] == "keep"
    assert merged == old


def test_tidy_drops_expired_rows():
    now = int(time.time())
    hist = {"1": _rows(now - 900 * 86400, now - 86400)}
    out, info = tidy(hist, keep_days=730)
    assert len(out["1"]) == 1
    assert info["rows"] == 1


def test_tidy_keeps_same_second_identical_draws():
    """10 连里出现两张一模一样的卡是合法的，不能按行去重丢掉。"""
    now = int(time.time())
    hist = {"1": [[1, 100, now], [1, 100, now], [1, 200, now - 10]]}
    out, info = tidy(hist, keep_days=730)
    assert len(out["1"]) == 3 and info["rows"] == 3


def test_tidy_caps_row_count():
    now = int(time.time())
    hist = {"1": _rows(*[now - i * 3600 for i in range(10)])}
    out, info = tidy(hist, keep_days=730, max_rows=4)
    assert info["rows"] <= 4


def test_describe_reads_like_a_range():
    now = int(time.time())
    _, info = merge_hist({}, {"1": _rows(now - 86400, now)})
    text = describe(info)
    assert "~" in text and "1 个卡池" in text


def test_tidy_returns_range_metadata():
    now = int(time.time())
    out, info = tidy({"7": _rows(now - 3 * 86400, now - 86400)}, keep_days=730)
    assert info["pools"] == 1 and info["rows"] == 2
    assert info["start"] < info["end"] <= now


def test_merge_accepts_raw_dict_rows():
    """同步时传入的是接口原始字典，落盘是压缩列表，两种都要能算时间。"""
    now = int(time.time())
    fresh = {"9": [{"giftType": 1, "objectId": 100, "createdAt": now - 3600}]}
    merged, info = merge_hist({}, fresh)
    assert info["rows"] == 1
    assert info["start"] == now - 3600


def test_merge_never_shrinks_on_keep():
    """keep 分支（本次没拉到新记录）必须原样保留，不能变少。"""
    from core.hist_store import merge_hist

    old = {"1": [[1, 100, 1700000000]], "2": [[1, 200, 1700000100]]}
    merged, info = merge_hist(old, {})
    assert info["action"] == "keep"
    assert len(merged) == 2


def test_friend_point_only_growth_is_not_a_gap():
    """友情点池涨抽数不算缺口；非友情点总抽数没增长时 draws_grew=False。"""
    now = int(time.time())
    last = now - 90 * 86400
    known = {"1": 28347, "14": 2040}
    nums = {"1": 28397, "14": 2090}
    friend = {"1", "14"}
    assert missing_draws(known, nums, {}, last, ignore_ids=friend) == {}
    assert missing_draws(known, nums, {}, last) == {"1": 50, "14": 50}
    assert draws_grew(known, nums, friend) is False
    assert draw_total(nums, friend) == 0
    assert draws_grew({"1": 5, "2": 10}, {"1": 7, "2": 11}, {"1"}) is True
    assert draws_grew({"1": 5}, {"1": 5}, set()) is False


def test_gap_version_ignores_legacy_markers():
    """旧版 hist_gaps 未排除友情点，读取时整批作废。"""
    old = {"hist_gaps": [{"from": 1, "to": 2, "days": 1, "missing": 120, "pools": 6}],
           "hist_incomplete": True}
    assert visible_gaps(old) == []
    assert is_incomplete(old) is False
    new = {"hist_gap_ver": GAP_VER,
           "hist_gaps": [{"from": 1, "to": 2, "days": 1, "missing": 1, "pools": 1}],
           "hist_incomplete": True}
    assert visible_gaps(new) == new["hist_gaps"]
    assert is_incomplete(new) is True


def test_filter_hist_rows_only_keeps_requested_gacha():
    """gachadrawhistory 混入同从者其它日期池时，只保留下发 gachaId 的行。"""
    from core.login import filter_hist_rows

    rows = [
        {"gachaId": "5003920", "giftType": 1, "objectId": 100, "createdAt": 1},
        {"gachaId": "5004104", "giftType": 1, "objectId": 101, "createdAt": 2},
        {"gachaId": "5004288", "giftType": 1, "objectId": 102, "createdAt": 3},
        {"giftType": 1, "objectId": 103, "createdAt": 4},   # 旧格式无 gachaId：保留
    ]
    kept = filter_hist_rows(rows, "5004288")
    assert [r.get("gachaId") for r in kept] == ["5004288", None]
    assert [r["createdAt"] for r in kept] == [3, 4]


def test_filter_hist_rows_splits_rotation_series_by_open_window():
    """轮换系列整批下发且行内 gachaId 缺失时，按各池开放窗口拆回各自的记录。"""
    from core.login import filter_hist_rows

    raw = [
        {"giftType": 1, "objectId": 1, "createdAt": 50},   # 12-13 池
        {"giftType": 1, "objectId": 2, "createdAt": 100},  # 12-18 池
        {"giftType": 1, "objectId": 3, "createdAt": 150},
        {"giftType": 1, "objectId": 4, "createdAt": 200},  # 12-24 池
        {"giftType": 2, "objectId": 9, "createdAt": 100},  # 同窗口道具行
    ]
    a = filter_hist_rows(raw, "1", 1, 75)
    b = filter_hist_rows(raw, "2", 76, 175)
    c = filter_hist_rows(raw, "3", 176, 250)
    assert [r["objectId"] for r in a] == [1]
    assert [r["objectId"] for r in b] == [2, 3, 9]
    assert [r["objectId"] for r in c] == [4]
    # 行内 gachaId 存在且属于别的池时，即使在窗口内也不能留下
    wrong = [{"gachaId": "9", "giftType": 1, "objectId": 5, "createdAt": 100}]
    assert filter_hist_rows(wrong, "2", 76, 175) == []


def test_hist_windows_falls_back_to_user_gacha_times():
    from core import login

    windows = login._hist_windows({"userGacha": [
        {"gachaId": 999999991, "createdAt": 100, "updatedAt": 200},
        {"gachaId": 999999992, "createdAt": 300, "closedAt": 400},
        {"gachaId": 999999993, "createdAt": 500, "updatedAt": 500},
    ]})
    # updatedAt 不是结束时间：新池首次同步前未知窗口时不能拿它截断当天的记录
    assert windows[999999991] == (100, 0)
    assert windows[999999992] == (300, 400)
    assert windows[999999993] == (500, 0)


def test_fetch_histories_filters_series_rows_by_window(monkeypatch):
    """gachadrawhistory 整系列返回时，fetch_histories 按各池窗口拆行后再落盘。"""
    import asyncio
    from core import login

    monkeypatch.setattr(login, "_hist_windows",
                        lambda rep: {1: (100, 200), 2: (300, 400)})
    monkeypatch.setattr(login, "is_friend_point", lambda gid: False)

    def fake_ac(_st, _key, _usk, extra=None):
        rows = [
            {"giftType": 1, "objectId": 11, "createdAt": 150},
            {"giftType": 1, "objectId": 22, "createdAt": 350},
        ]
        return ({"cache": {"replaced": {"userGachaDrawHistory": rows}}}, _usk)

    monkeypatch.setattr(login, "ac_action", fake_ac)
    rep = {"userGacha": [{"gachaId": 1, "num": 1, "createdAt": 100},
                         {"gachaId": 2, "num": 1, "createdAt": 300}]}
    hist, _usk, handled = asyncio.run(
        login.fetch_histories({}, rep, "u", only={1, 2}, delay=0))
    assert handled == {1, 2}
    assert [r["objectId"] for r in hist["1"]] == [11]
    assert [r["objectId"] for r in hist["2"]] == [22]


def test_pools_needing_repair_detects_cards_over_num_and_bad_base():
    rows = [[1, 100, t] for t in range(28)]
    hist = {"5004288": rows, "5004311": [[1, 200, 1], [1, 201, 2]],
            "5004266": [[1, 300, 1]], "5004000": [[1, 400, 1]]}
    nums = {"5004288": 2, "5004311": 2, "5004266": 2, "5004000": 0}
    base = {
        "5004288": {"num": 2, "cards": 28},
        "5004311": {"num": 2, "cards": 2},
        "5004266": {"num": 2, "cards": 1},
        "5004000": {"num": 10, "cards": 12},  # 当前 num=0 不参与修复
    }
    # 5004288 卡行 28 > 抽数 2；5004266 修复前基线本身 cards 1<=2，不误报
    assert pools_needing_repair(hist, nums, base) == {"5004288"}
    # 基线 cards > num 也是污染信号（即使当前 hist 行数已被裁剪）
    base2 = {"5004266": {"num": 2, "cards": 7}}
    assert pools_needing_repair({"5004266": [[1, 300, 1]]}, nums, base2) == {"5004266"}


def test_pools_needing_repair_accepts_int_keyed_live_nums():
    """runtime 传的 live 是 int 键，不能因与 sync.nums 键类型不同而跳过脏池。"""
    rows = [[1, 100, t] for t in range(8)]
    assert pools_needing_repair({"5004288": rows}, {5004288: 3}, {}) == {"5004288"}
    # 基线也是 int 键时同样要能识别
    hist = {"5004266": [[1, 300, 1]]}
    base = {5004266: {"num": 2, "cards": 7}}
    assert pools_needing_repair(hist, {5004266: 2}, base) == {"5004266"}
    # 抽数正常、无越界基线时不误报
    assert pools_needing_repair(
        {"5004288": rows[:3]}, {5004288: 3},
        {5004288: {"num": 3, "cards": 3}}) == set()


def test_apply_repairs_replaces_only_repaired_pool():
    merged = {"1": [[1, 100, 1]], "2": [[1, 200, 2]]}
    fresh = {"1": [[1, 300, 3]], "2": [[1, 400, 4]]}
    replaced = apply_repairs(merged, fresh, {"1", "3"})
    assert replaced == {"1"}
    assert merged["1"] == [[1, 300, 3]]
    assert merged["2"] == [[1, 200, 2]]


def test_repair_then_ledger_counts_latest_draw(monkeypatch):
    """修复后 5004288（2 抽）不再因混入旧的 28 条记录而判「记录有缺口」。"""
    from core import draw_ledger

    now = int(time.time())
    # 固定同一天的卡池/记录，避免测试跨午夜时被「未覆盖开池首日」干扰
    monkeypatch.setattr(draw_ledger, "gacha_table_for", lambda meta: {
        5004288: {"name": "示意池", "gtype": "stone", "started_at": now - 10,
                  "ended_at": now + 86400, "featured": set(), "available": set()}})
    # 同一天的两抽 + 7 条道具行（只是示意结构）
    hist = {"5004288": [[1, 9405200, now - 5], [1, 9408510, now - 4]]
            + [[2, 3, now - 3 - i] for i in range(7)]}
    meta = {"sync": {
        "hist": hist, "nums": {"5004288": 2},
        "hist_base": {"5004288": {"num": 2, "cards": 2}},
        "hist_gaps": [],
    }}
    data = draw_ledger.build(meta, 50, "u1")
    row = next(p for p in data["pools"] if p["gid"] == "5004288")
    assert row["draws"] == 2 and row["recorded"] == 2
    assert row["counted"] is True and row["reason"] == ""


def test_pool_cap_state_detects_official_limit_and_near_cap():
    """官方单池约 500 条：606/506 判上限，450 抽未满判接近，716/716 完整不误报。"""
    from core.hist_store import CAP_WARN_AT, OFFICIAL_CAP, pool_cap_state

    rows = [[1, 100, i] for i in range(506)]
    st = pool_cap_state(rows, 606)
    assert st["cap_hit"] is True and st["missing"] == 100
    assert st["near_cap"] is False
    near = pool_cap_state([[1, 100, i] for i in range(CAP_WARN_AT)], CAP_WARN_AT)
    assert near["near_cap"] is True and near["cap_hit"] is False
    full = pool_cap_state([[1, 100, i] for i in range(716)], 716)
    assert full["cap_hit"] is False and full["near_cap"] is False
    assert full["missing"] == 0
    # 贵一般缺口（远低于约 500 条）不能被误判成官方上限
    gap = pool_cap_state([[1, 100, i] for i in range(100)], 300)
    assert gap["cap_hit"] is False and gap["missing"] == 200
    assert OFFICIAL_CAP == 500

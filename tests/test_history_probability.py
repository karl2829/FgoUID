# -*- coding: utf-8 -*-
"""概率重建原型：概率分布、首获约束、无年度配额。"""
from core.history_probability import infer_allocations


def _event(gid, draws, *, start=1, end=10**12, rate=0.002, sids=(1,)):
    return {"gid": gid, "draws": draws, "start": start, "end": end,
            "rates": {s: rate for s in sids}}


def test_single_copies_do_not_all_pile_into_largest_pool():
    # 9 个各 1 张的常驻从者；305 抽不是唯一可歪的池。
    copies = {s: {"count": 1, "first_ts": 1} for s in range(1, 10)}
    events = [
        _event(305, 305, rate=0.002, sids=tuple(range(1, 10))),
        _event(278, 278, rate=0.002, sids=tuple(range(1, 10))),
        _event(245, 245, rate=0.002, sids=tuple(range(1, 10))),
    ]
    result = infer_allocations(copies, events)
    per_pool = {}
    for (sid, gid), n in result["allocations"].items():
        per_pool[gid] = per_pool.get(gid, 0) + n
    assert sum(per_pool.values()) == 9
    assert max(per_pool.values()) <= 5
    assert len(per_pool) >= 3
    assert result["expected"][(1, 305)] < 0.5


def test_first_copy_must_come_from_a_pool_open_at_first_ts():
    copies = {1: {"count": 1, "first_ts": 150}}
    events = [
        {"gid": 10, "draws": 10, "start": 100, "end": 200,
         "rates": {1: 0.008}},
        # 20 在首次获得时还没开；即使是后来的大池也不能拿走首张。
        {"gid": 20, "draws": 1000, "start": 300, "end": 400,
         "rates": {1: 0.008}},
        {"gid": 30, "draws": 100000, "start": 300, "end": 400,
         "rates": {1: 0.008}},
    ]
    result = infer_allocations(copies, events)
    assert result["allocations"] == {(1, 10): 1}
    assert result["unresolved_first"] == []


def test_first_constraint_is_repaired_when_expectation_rounds_elsewhere():
    copies = {1: {"count": 2, "first_ts": 150}}
    events = [
        {"gid": 10, "draws": 1, "start": 100, "end": 200,
         "rates": {1: 0.008}},
        {"gid": 20, "draws": 100000, "start": 300, "end": 10**12,
         "rates": {1: 0.008}},
    ]
    result = infer_allocations(copies, events)
    assert result["allocations"].get((1, 10), 0) >= 1
    assert sum(v for (s, _), v in result["allocations"].items() if s == 1) == 2


def test_year_quota_is_not_an_input():
    # 两个年份的池只有抽数差异；总数只由抽数×概率决定，没有年度配额。
    copies = {1: {"count": 2, "first_ts": 1}}
    events = [
        {"gid": 1, "draws": 100, "start": 1, "end": 10**12,
         "rates": {1: 0.008}},
        {"gid": 2, "draws": 400, "start": 1, "end": 10**12,
         "rates": {1: 0.008}},
    ]
    result = infer_allocations(copies, events)
    assert sum(result["allocations"].values()) == 2
    p1 = result["expected"][(1, 1)]
    p2 = result["expected"][(1, 2)]
    assert p1 == 0.4 and p2 == 1.6


def test_unknown_first_time_marks_unresolved_but_still_allocates():
    copies = {1: {"count": 1, "first_ts": 10}}
    result = infer_allocations(copies, [_event(5, 100, start=100, end=200)])
    assert result["unresolved_first"] == [1]
    assert result["allocations"] == {(1, 5): 1}


def test_pool_draw_capacity_is_never_exceeded():
    # 两名单副本从者都偏向同一个只抽了 1 次的池；整数化不得在该池塞 2 张。
    copies = {1: {"count": 1, "first_ts": 0}, 2: {"count": 1, "first_ts": 0}}
    events = [
        {"gid": 1, "draws": 1, "start": 0, "end": 0,
         "rates": {1: 0.5, 2: 0.5}},
        {"gid": 2, "draws": 10, "start": 0, "end": 0,
         "rates": {1: 0.001, 2: 0.001}},
    ]
    result = infer_allocations(copies, events)
    per_pool = {}
    for (sid, gid), n in result["allocations"].items():
        per_pool[gid] = per_pool.get(gid, 0) + n
    assert per_pool.get(1, 0) <= 1
    assert sum(result["allocations"].values()) == 2


def test_required_minimum_moves_a_copy_without_breaking_totals():
    copies = {1: {"count": 2, "first_ts": 1}}
    events = [
        {"gid": 1, "draws": 100, "start": 1, "end": 100,
         "rates": {1: 0.008}},
        {"gid": 2, "draws": 11, "start": 1, "end": 100,
         "rates": {1: 0.09}},
    ]
    result = infer_allocations(
        copies, events,
        required=[{"gid": 2, "eligible": {1}, "count": 1}])
    assert sum(result["allocations"].values()) == 2
    assert sum(v for (sid, gid), v in result["allocations"].items()
               if gid == 2) >= 1
    assert result["required_unmet"] == []


def test_unplaceable_first_constraint_falls_back_to_later_pool():
    # 首次窗口内的唯一池只有 1 抽，但两名从者都声称首获在此；必须保住总量并显式记录回退。
    copies = {1: {"count": 1, "first_ts": 150}, 2: {"count": 1, "first_ts": 150}}
    events = [
        {"gid": 10, "draws": 1, "start": 100, "end": 200,
         "rates": {1: 0.008, 2: 0.008}},
        {"gid": 20, "draws": 10, "start": 300, "end": 400,
         "rates": {1: 0.008, 2: 0.008}},
    ]
    result = infer_allocations(copies, events)
    assert sum(result["allocations"].values()) == 2
    assert result["unallocated"] == {}
    assert result["first_fallback"]


def test_copies_beyond_five_use_separate_excess_prior():
    copies = {1: {"count": 6, "first_ts": 1}}
    events = [
        {"gid": 1, "draws": 478, "start": 1, "end": 100,
         "rates": {1: 0.008}},
        {"gid": 2, "draws": 11, "start": 2, "end": 100,
         "kind": "福袋", "max_cards": 1,
         "rates": {1: 0.25}},
    ]

    def extra(e, sid):
        return 1000.0 if e["gid"] == 2 else 0.001

    result = infer_allocations(copies, events, extra_weight=extra)
    per = {}
    for (sid, gid), n in result["allocations"].items():
        per[gid] = per.get(gid, 0) + n
    assert per.get(1, 0) == 5
    assert per.get(2, 0) == 1


def test_required_slots_swap_cards_to_keep_every_guarantee():
    # 两个福袋和第 330 抽硬保底抢同一名从者；必须把另一个可用从者补进福袋，
    # 再释放被抢的副本，不能留下一个空福袋或未满足的硬保底。
    copies = {
        1: {"count": 2, "first_ts": 50},
        2: {"count": 2, "first_ts": 150},
    }
    events = [
        {"gid": 20, "draws": 11, "max_cards": 1, "start": 10, "end": 100,
         "kind": "福袋", "rates": {1: 0.25, 2: 0.25}},
        {"gid": 30, "draws": 11, "max_cards": 1, "start": 200, "end": 300,
         "kind": "福袋", "rates": {1: 0.25, 2: 0.25}},
        {"gid": 60, "draws": 1000, "start": 100, "end": 1000,
         "rates": {2: 0.008}},
        {"gid": 50, "draws": 1, "max_cards": 1, "start": 400, "end": 500,
         "rates": {1: 0.001}},
    ]
    required = [
        {"gid": 20, "eligible": {1, 2}, "count": 1},
        {"gid": 30, "eligible": {1, 2}, "count": 1},
        {"gid": 50, "eligible": {1}, "count": 1},
    ]
    result = infer_allocations(copies, events, required=required)
    by_gid = {}
    for (sid, gid), n in result["allocations"].items():
        by_gid[gid] = by_gid.get(gid, 0) + n
        if gid == 30:
            assert sid == 2
    assert result["required_unmet"] == []
    assert by_gid.get(30, 0) >= 1
    assert by_gid.get(50, 0) >= 1
    assert sum(result["allocations"].values()) == 4


def test_weighted_rounding_prefers_larger_fractional_cells():
    # 两行两列，所有期望都 <1；高小数格是 A-g2(0.9) 和 B-g1(0.8)。
    # 不计权最大流可能按边顺序先取 A-g1/B-g2；加权整数化必须取 0.9/0.8。
    copies = {1: {"count": 1, "first_ts": 0}, 2: {"count": 1, "first_ts": 0}}
    events = [
        {"gid": 10, "draws": 1000, "start": 0, "end": 0,
         "rates": {1: 0.0001, 2: 0.0008}},
        {"gid": 20, "draws": 1000, "start": 0, "end": 0,
         "rates": {1: 0.0009, 2: 0.0002}},
    ]
    result = infer_allocations(copies, events)
    assert result["allocations"] == {(1, 20): 1, (2, 10): 1}
    assert result["expected"][(1, 20)] == 0.9
    assert result["expected"][(2, 10)] == 0.8

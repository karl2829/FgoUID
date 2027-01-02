# -*- coding: utf-8 -*-
"""概率重建输出适配层：闭合、非抽卡来源、池概率分框。"""
import time

from core.history_prob_model import build_history_output


def _ts(y, m, d, h=0):
    return int(time.mktime((y, m, d, h, 0, 0, 0, 0, -1)))


def test_probabilistic_output_closes_and_handles_reward():
    start = _ts(2025, 6, 1)
    first = _ts(2025, 6, 1, 12)
    pools = [{
        "id": 1, "name": "测试限定", "gacha_type": "stone",
        "featured": {10}, "available": set(),
        "started_at": start, "ended_at": start + 86400,
    }]
    copies = {
        10: {"count": 5, "first_ts": first},
        20: {"count": 1, "first_ts": first},
    }
    out = build_history_output(
        {}, {}, 2025, {}, five_names={10: "甲", 20: "乙"},
        all_pools=pools, starts={}, categories={10: "期间限定", 20: "通关报酬"},
        nums={1: 305}, copies=copies)
    assert out["_target_total"] == out["_allocated_total"] == 6
    assert out["_unallocated"] == {}
    assert out["year_stat"]["total"] == 6
    assert out["year_stat"]["up"] == 5
    assert out["year_stat"]["self"] == 1
    assert out["year_stat"]["draws"] == 5
    assert out["year_stat"]["rate"] == 100.0
    p = next(g for g in out["year_pools"] if g["gid"] == 1)
    assert [(c["name"], c["count"], c["src"]) for c in p["cards"]] == [
        ("甲", 5, "up")]
    assert any(g["name"] == "通关报酬" and g["kind"] == "赠送"
               for g in out["year_pools"])


def _self_select_sidecar(sid, years=(), unlocated=1):
    row = {
        "unlocated": unlocated,
        "unlocated_reason": "self_select_candidate",
        "unlocated_candidates": [{"year": int(y)} for y in years],
    }
    return {"supplement": [], "servants": {str(sid): row}}


def _pick_cards(out):
    return [c for g in out.get("year_pools") or []
            for c in g.get("cards") or [] if c.get("src") == "pick"]


def test_self_select_requires_first_acquisition_inside_exchange_window():
    from core.history_context import _pick_windows

    windows = _pick_windows()
    cases = [
        # 404300 太公望：2025 兑换期开始后获得
        (404300, windows[2025]["start"] + 60, (2025, 2026), 2025),
        # 201100 特斯拉：2026 1亿开始后获得；2022 永久也符合，但应选最近的 2026
        (201100, windows[2026]["start"] + 60, (2022, 2025, 2026), 2026),
        # 403700 尼莫：2026-01 获得，不在 2025/2026 任一兑换期
        (403700, _ts(2026, 1, 16, 8), (2025, 2026), None),
    ]
    for sid, first_ts, years, expect_year in cases:
        side = _self_select_sidecar(sid, years)
        seen = {}
        for want in (2022, 2025, 2026):
            out = build_history_output(
                {}, side, want, {}, five_names={sid: "X"},
                all_pools=[], starts={}, categories={sid: "常驻"},
                nums={}, copies={sid: {"count": 1, "first_ts": first_ts}},
                rb=side)
            cards = _pick_cards(out)
            if cards:
                seen[want] = cards[0]
        if expect_year is None:
            assert not seen, (sid, seen)
        else:
            assert list(seen) == [expect_year], (sid, seen)
            assert seen[expect_year]["ts"] == first_ts
            assert seen[expect_year]["count"] == 1


def test_self_select_ledger_caps_per_year_and_is_open_collection_only():
    from core.history_context import _pick_windows

    win = _pick_windows()[2025]
    # 两名都在 2025 兑换期内首次获得、都在资格名单；年度只有 1 次机会。
    copies = {
        404300: {"count": 1, "first_ts": win["start"] + 60},
        403700: {"count": 1, "first_ts": win["start"] + 120},
    }
    side = {
        "supplement": [],
        "servants": {
            "404300": {"unlocated": 1, "unlocated_reason": "self_select_candidate",
                       "unlocated_candidates": [{"year": 2025}]},
            "403700": {"unlocated": 1, "unlocated_reason": "self_select_candidate",
                       "unlocated_candidates": [{"year": 2025}]},
        },
    }
    out = build_history_output(
        {}, side, 2025, {}, five_names={404300: "太公望", 403700: "尼莫"},
        all_pools=[], starts={},
        categories={404300: "常驻", 403700: "常驻"},
        nums={}, copies=copies, rb=side)
    assert len(_pick_cards(out)) == 1
    # 同一从者即使未定位 2 张，也只在首次获得时推断 1 次自选。
    side_one = _self_select_sidecar(404300, (2025,), unlocated=2)
    out2 = build_history_output(
        {}, side_one, 2025, {}, five_names={404300: "太公望"},
        all_pools=[], starts={}, categories={404300: "常驻"},
        nums={}, copies={404300: {"count": 2, "first_ts": win["start"] + 60}},
        rb=side_one)
    assert len(_pick_cards(out2)) == 1


def test_bag_times_counts_purchases_and_bag_double_supplement_is_kept():
    from core.history_context import _pick_windows

    ts = _ts(2025, 6, 1, 12)
    bag = {
        "id": 9001, "name": "测试福袋", "gacha_type": "chargeStone",
        "featured": {100}, "available": set(),
        "started_at": ts, "ended_at": ts + 86400,
    }
    big = {
        "id": 9002, "name": "测试大池", "gacha_type": "stone",
        "featured": {100}, "available": set(),
        "started_at": ts, "ended_at": ts + 86400,
    }
    side = {"supplement": [{
        "src": "bag", "svt_id": 100, "year": 2025, "count": 1,
        "ts": ts, "name": "测试福袋",
    }], "servants": {}}
    out = build_history_output(
        {}, side, 2025, {}, five_names={100: "甲"},
        all_pools=[bag, big], starts={}, categories={100: "期间限定"},
        nums={9001: 11, 9002: 300},
        copies={100: {"count": 2, "first_ts": ts + 1}}, rb=side)
    bag_cards = [c for g in out["year_pools"] for c in g["cards"]
                 if c["src"] == "bag"]
    assert sum(int(c["count"]) for c in bag_cards) == 2
    assert out["year_stat"]["bag_times"] == 1

    out2 = build_history_output(
        {}, {}, 2025, {}, five_names={100: "甲"},
        all_pools=[{**bag}], starts={}, categories={100: "期间限定"},
        nums={9001: 22}, copies={100: {"count": 2, "first_ts": ts + 1}}, rb={})
    assert out2["year_stat"]["bag_times"] == 2


def test_self_select_not_inferred_when_featured_pool_was_drawn_in_window():
    from core.history_context import _pick_windows

    win = _pick_windows()[2025]
    sid = 404300
    pool = {
        "id": 9501, "name": "太公望推荐召唤", "gacha_type": "stone",
        "featured": {sid}, "available": set(),
        "started_at": win["start"], "ended_at": win["end"],
    }
    out = build_history_output(
        {}, {}, 2025, {}, five_names={sid: "太公望"},
        all_pools=[pool], starts={}, categories={sid: "常驻"},
        nums={9501: 300},
        copies={sid: {"count": 1, "first_ts": win["start"] + 60}}, rb={})
    assert _pick_cards(out) == []
    assert any(c.get("src") == "up" for g in out["year_pools"]
               for c in g.get("cards") or [])


def test_fixed_gift_base_copy_closes_gift_servant_without_fake_draw():
    # 所罗门 2026 固定赠送 NP5：sidecar 通常只给额外 4 份，基础 1 份由
    # year_pick.gift_servants 补；没有抽卡事件时也必须是赠送而不是未分配。
    ts = _ts(2026, 12, 5, 12)
    side = {"supplement": [{
        "src": "gift", "svt_id": 2801200, "year": 2026, "count": 4,
        "ts": ts, "name": "所罗门",
    }], "servants": {}}
    out = build_history_output(
        {}, side, 2026, {}, five_names={2801200: "所罗门"},
        all_pools=[], starts={}, categories={2801200: "期间限定"},
        nums={}, copies={2801200: {"count": 5, "first_ts": ts}}, rb=side)
    assert out["_target_total"] == out["_allocated_total"] == 5
    assert out["_unallocated"] == {}
    assert out["year_stat"]["self"] == 5


def test_self_select_falls_back_to_earlier_quota_when_latest_is_full():
    from core.history_context import _pick_windows

    wins = _pick_windows()
    # 201100 同时覆盖 2022 永久与 2025；先用另一个 2025 自选占满 2025。
    # 让另一个也在 2025 且首次更早，使 201100 无法再拿 2025 后回退到 2022。
    sid, other = 201100, 403700
    copies = {
        sid: {"count": 1, "first_ts": wins[2025]["start"] + 120},
        other: {"count": 1, "first_ts": wins[2025]["start"] + 60},
    }
    side = {"supplement": [
        {"src": "pick", "svt_id": other, "year": 2025, "count": 1,
         "ts": wins[2025]["start"] + 60, "name": "占满2025"}
    ], "servants": {}}
    out = build_history_output(
        {}, side, 2022, {}, five_names={sid: "特斯拉", other: "尼莫"},
        all_pools=[], starts={}, categories={sid: "常驻", other: "常驻"},
        nums={}, copies=copies, rb=side)
    cards = _pick_cards(out)
    # 2025 已被显式自选占用；201100 的首次获得也在 2022 永久窗内，可回退。
    assert [(c["svt_id"], c["count"]) for c in cards] == [(sid, 1)]


def test_probability_confidence_tracks_expected_share_and_marks_inference():
    start = _ts(2025, 6, 1)
    first = _ts(2025, 6, 1, 12)
    pools = [
        {"id": 1, "name": "小池", "gacha_type": "stone",
         "featured": {10}, "available": set(),
         "started_at": start, "ended_at": start + 86400},
        {"id": 2, "name": "大池", "gacha_type": "stone",
         "featured": {10}, "available": set(),
         "started_at": start, "ended_at": start + 86400},
    ]
    out = build_history_output(
        {}, {}, 2025, {}, five_names={10: "甲"},
        all_pools=pools, starts={}, categories={10: "期间限定"},
        nums={1: 100, 2: 300},
        copies={10: {"count": 5, "first_ts": first}})
    assert out["_probability_model_version"] == "v3"
    cards = [c for g in out["year_pools"] for c in g.get("cards") or []
             if c.get("est") is not None]
    assert cards and all(c["est"] for c in cards)
    assert min(float(c.get("conf") or 0) for c in cards) < 0.5
    assert max(float(c.get("conf") or 0) for c in cards) <= 0.95
    assert out["_accuracy"] < 0.72


def test_sidecar_known_annual_counts_are_not_hard_probability_inputs():
    """ADR 0021：年总数/年度副本是输出；历史 annual known 不参与硬约束。"""
    start1 = _ts(2025, 6, 1)
    start2 = _ts(2027, 1, 1)
    pools = [
        {"id": 1, "name": "2025 池", "gacha_type": "stone",
         "featured": {10}, "available": set(),
         "started_at": start1, "ended_at": _ts(2025, 7, 1)},
        {"id": 2, "name": "2027 池", "gacha_type": "stone",
         "featured": {10}, "available": set(),
         "started_at": start2, "ended_at": _ts(2027, 2, 1)},
    ]
    side = {"supplement": [],
            "servants": {"10": {"known": {"2025": 1, "2027": 1}}}}
    out25 = build_history_output(
        {}, side, 2025, {}, five_names={10: "甲"}, all_pools=pools,
        starts={}, categories={10: "期间限定"}, nums={1: 1000, 2: 10},
        copies={10: {"count": 2, "first_ts": start1 + 60}}, rb=side)
    out27 = build_history_output(
        {}, side, 2027, {}, five_names={10: "甲"}, all_pools=pools,
        starts={}, categories={10: "期间限定"}, nums={1: 1000, 2: 10},
        copies={10: {"count": 2, "first_ts": start1 + 60}}, rb=side)
    c25 = [c for g in out25["year_pools"] for c in g.get("cards") or []]
    c27 = [c for g in out27["year_pools"] for c in g.get("cards") or []]
    # 概率上两张都去 1000 抽池，不因侧车 known2027 被硬拆走。
    assert sum(int(c["count"]) for c in c25 if c.get("svt_id") == 10) == 2
    assert not c27
    assert "_probability_known_year_moves" not in out25
    assert "_probability_known_year_unmet" not in out25


def test_low_probability_unconfirmed_allocations_fall_back_to_unlocated():
    start = _ts(2025, 6, 1)
    pool = {"id": 1, "name": "17 抽池", "gacha_type": "stone",
            "featured": {10}, "available": set(),
            "started_at": start, "ended_at": _ts(2025, 7, 1)}
    copies = {10: {"count": 2, "first_ts": start + 60}}

    def _out(known):
        side = {"supplement": [],
                "servants": {"10": {"known": {"2025": known}}}}
        return build_history_output(
            {}, side, 2025, {}, five_names={10: "甲"}, all_pools=[pool],
            starts={}, categories={10: "期间限定"}, nums={1: 17},
            copies=copies, rb=side)

    # 17 抽出现 2 张 UP 的概率 <5%，超出的未确认归属落未定；侧车 known
    # 年度数量不再是概率硬约束，不能用来保护/拆分池归属。
    out = _out(1)
    cards = [c for g in out["year_pools"] for c in g.get("cards") or []]
    pool_cards = [c for g in out["year_pools"] if g.get("gid") == 1
                  for c in g.get("cards") or []]
    assert sum(int(c["count"]) for c in pool_cards) == 1
    assert sum(int(c["count"]) for c in cards if c.get("src") == "unknown") == 1
    assert out["_probability_plausibility_filtered"] == 1
    assert out["_target_total"] == out["_allocated_total"] == 2

    out_known = _out(2)
    pool_cards = [c for g in out_known["year_pools"] if g.get("gid") == 1
                  for c in g.get("cards") or []]
    assert sum(int(c["count"]) for c in pool_cards) == 1
    assert out_known["_probability_plausibility_filtered"] == 1
    assert out_known["year_stat"]["unknown"] == 1

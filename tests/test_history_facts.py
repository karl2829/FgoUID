# -*- coding: utf-8 -*-
"""固定事实适配层：库存/首次时间/抽数/卡池概率。"""
from core.history_facts import build_fact_events, event_source, fixed_copies


def test_fixed_copies_reads_current_inventory_and_earliest_time():
    meta = {
        "coll_raw": {"1": {"totalGetNum": 3}, "2": {"totalGetNum": 0}},
        "usv_raw": {"1": {"createdAt": 123}, "2": {"createdAt": 456}},
    }
    out = fixed_copies(meta, {1: "甲", 2: "乙", 3: "丙"})
    assert out == {1: {"count": 3, "first_ts": 123}}


def test_fact_events_exclude_friend_point_and_keep_bag_expected_counts():
    pools = [
        {"id": 1, "name": "友情点召唤", "gacha_type": "friendPoint",
         "featured": set(), "available": set(), "started_at": 1, "ended_at": 2},
        {"id": 2, "name": "福袋", "gacha_type": "chargeStone",
         "featured": {10, 20}, "available": set(), "started_at": 1, "ended_at": 2},
        {"id": 3, "name": "UP池", "gacha_type": "stone",
         "featured": {10}, "available": set(), "started_at": 1, "ended_at": 2},
    ]
    result = build_fact_events(
        pools, {1: 1000, 2: 11, 3: 305},
        {10: "A", 20: "B", 30: "C"}, {10: "期间限定", 20: "常驻", 30: "常驻"})
    audit = result["audit"]
    assert audit["friend_draws_excluded"] == 1000
    assert audit["events"] == 2
    events = {e["gid"]: e for e in result["events"]}
    # 一个 11 抽福袋 = 1 个保底五星，期望被摊在袋内两名 eligible 上。
    assert abs(sum(events[2]["rates"].values()) * events[2]["draws"] - 1.0) < 1e-9
    assert set(events[2]["rates"]) == {10, 20}
    # 限定池：UP 0.8%，常驻可歪 0.2% 分摊。
    assert events[3]["rates"][10] > events[3]["rates"][30]


def test_fact_events_bag_uses_contents_and_handles_missing_rates():
    pools = [
        {"id": 2, "name": "福袋", "gacha_type": "chargeStone",
         "featured": set(), "available": set(), "started_at": 1, "ended_at": 2},
    ]
    result = build_fact_events(pools, {2: 11}, {10: "A"}, {10: "期间限定"})
    assert result["events"] == []
    assert result["audit"]["pools_without_rates"] == 1


def test_audit_counts_non_normal_pools_without_up_list():
    pools = [
        {"id": 10, "name": "旧限定", "gacha_type": "stone",
         "featured": set(), "available": set(),
         "started_at": 1, "ended_at": 2},
        {"id": 11, "name": "剧情召唤", "gacha_type": "stone",
         "featured": set(), "available": set(),
         "started_at": 1, "ended_at": 2},
    ]
    result = build_fact_events(
        pools, {10: 100, 11: 20}, {10: "A"}, {10: "期间限定"})
    assert result["audit"]["pools_missing_up_lists"] == 1
    assert result["audit"]["draws_missing_up_lists"] == 100


def test_missing_up_lists_can_use_a_principled_prior_only_when_enabled():
    pools = [
        {"id": 10, "name": "旧限定", "gacha_type": "stone",
         "featured": set(), "available": set(),
         "opened_at": 1, "closed_at": 100},
    ]
    copies = {1: {"count": 1, "first_ts": 10},
              2: {"count": 1, "first_ts": 200}}
    base = build_fact_events(
        pools, {10: 100}, {1: "A", 2: "B"}, {1: "期间限定", 2: "期间限定"},
        copies=copies)
    assert base["audit"]["pools_missing_up_lists"] == 1
    assert not base["events"] or not base["events"][0]["rates"]
    prior = build_fact_events(
        pools, {10: 100}, {1: "A", 2: "B"}, {1: "期间限定", 2: "期间限定"},
        copies=copies, allow_unobserved_up=True)
    assert prior["audit"]["pools_unobserved_up_fallback"] == 1
    assert prior["events"][0]["rates"] == {1: 0.01}


def test_tutorial_pool_is_not_a_gacha_source():
    pools = [
        {"id": 101, "name": "新手教程用", "gacha_type": "stone",
         "featured": set(), "available": set(),
         "started_at": 1, "ended_at": 10**12},
        {"id": 500, "name": "正式池", "gacha_type": "stone",
         "featured": {10}, "available": set(),
         "started_at": 1, "ended_at": 100},
    ]
    result = build_fact_events(
        pools, {101: 1, 500: 10}, {10: "甲"}, {10: "期间限定"})
    assert result["audit"]["tutorial_draws_excluded"] == 1
    assert {e["gid"] for e in result["events"]} == {500}


def test_fixed_copies_falls_back_to_snapshot_when_current_inventory_missing():
    meta = {"snapshots": {"2026": {"1": {"totalGetNum": 4}}},
            "usv_raw": {"1": {"createdAt": 123}}}
    assert fixed_copies(meta, {1: "甲"}) == {1: {"count": 4, "first_ts": 123}}


def test_pool_name_does_not_inject_a_same_named_servant_into_featured():
    pools = [{
        "id": 77, "name": "阿尔托莉雅推荐召唤", "gacha_type": "stone",
        "featured": {20}, "available": set(),
        "started_at": 1, "ended_at": 2,
    }]
    result = build_fact_events(
        pools, {77: 100}, {10: "阿尔托莉雅", 20: "其他"},
        {10: "期间限定", 20: "期间限定"})
    event = result["events"][0]
    assert event["featured"] == {20}
    assert 10 not in event["rates"]


def test_fixed_copies_uses_np_level_when_total_get_num_underreports():
    meta = {
        "coll_raw": {"1": {"totalGetNum": 1}},
        "usv_raw": {"1": {"createdAt": 123, "treasureDeviceLv1": 5}},
    }
    assert fixed_copies(meta, {1: "甲"}) == {1: {"count": 5, "first_ts": 123}}


def test_4star_only_featured_pool_does_not_become_unobserved_up():
    """日替池只有 4★ UP 时，抽到的五星应算歪/未知，不能走缺名单先验标 UP。"""
    pools = [{
        "id": 30, "name": "只有四星UP的日替池", "gacha_type": "stone",
        "featured": {9999}, "available": set(),
        "started_at": 1, "ended_at": 2,
    }]
    result = build_fact_events(
        pools, {30: 100}, {10: "常驻五星"}, {10: "常驻"},
        copies={10: {"count": 1, "first_ts": 0}}, allow_unobserved_up=True)
    assert result["audit"].get("pools_missing_up_lists", 0) == 0
    event = result["events"][0]
    assert event["featured"] == set()
    assert event["unobserved_up"] is False
    assert event_source(event, 10, {10: "常驻"}) == "off"


def test_missing_up_prior_never_labels_nonfeatured_as_up():
    pools = [{
        "id": 31, "name": "缺名单旧限定池", "gacha_type": "stone",
        "featured": set(), "available": set(),
        "started_at": 1, "ended_at": 2,
    }]
    result = build_fact_events(
        pools, {31: 100}, {10: "限定五星", 20: "常驻五星"},
        {10: "期间限定", 20: "常驻"},
        copies={10: {"count": 1, "first_ts": 0},
                20: {"count": 1, "first_ts": 0}}, allow_unobserved_up=True)
    event = result["events"][0]
    assert event["unobserved_up"] is True
    assert event_source(event, 10, {10: "期间限定"}) == "unknown"
    assert event_source(event, 20, {20: "常驻"}) == "off"


def test_special_pool_uses_available_for_up_and_off():
    pools = [{
        "id": 32, "name": "特殊池", "gacha_type": "stone",
        "featured": set(), "available": {10, 11},
        "started_at": 1, "ended_at": 2,
    }]
    result = build_fact_events(
        pools, {32: 100}, {10: "甲", 11: "乙", 12: "丙"},
        {10: "常驻", 11: "常驻", 12: "常驻"})
    event = result["events"][0]
    assert event_source(event, 10, {10: "常驻"}) == "up"
    assert event_source(event, 12, {12: "常驻"}) == "off"


def test_daily_ce_only_pool_is_known_empty_not_missing_up():
    """每日替换礼装池的 featured=[] 是已知无 5★ UP，不进入缺名单先验。"""
    pools = [{
        "id": 33, "name": "英灵纪行推荐召唤(每日替换)", "gacha_type": "stone",
        "featured": set(), "available": set(),
        "started_at": 1, "ended_at": 2,
    }]
    result = build_fact_events(
        pools, {33: 100}, {10: "限定五星", 20: "常驻五星"},
        {10: "期间限定", 20: "常驻"},
        copies={10: {"count": 1, "first_ts": 0},
                20: {"count": 1, "first_ts": 0}}, allow_unobserved_up=True)
    event = result["events"][0]
    assert event["unobserved_up"] is False
    assert result["audit"].get("pools_missing_up_lists", 0) == 0
    assert event_source(event, 10, {10: "期间限定"}) == "unknown"
    assert event_source(event, 20, {20: "常驻"}) == "off"


def test_normal_and_limited_rates_sum_to_one_percent_with_dual_split():
    from core.history_facts import _normal_rates

    five = {10: "A", 11: "B", 20: "C", 21: "D", 30: "E"}
    cats = {10: "期间限定", 11: "期间限定", 20: "常驻", 21: "常驻",
            30: "剧情限定"}
    dual = {"id": 901, "name": "双 UP", "gacha_type": "stone",
            "featured": {10, 11}, "available": set()}
    rates = _normal_rates(dual, five, cats)
    assert abs(rates[10] - 0.004) < 1e-12
    assert abs(rates[11] - 0.004) < 1e-12
    assert abs(rates[20] - 0.001) < 1e-12
    assert abs(rates[21] - 0.001) < 1e-12
    assert 30 not in rates
    assert abs(sum(rates.values()) - 0.01) < 1e-12

    # 单 UP 是 0.8%，常驻总歪 0.2%（排除已作为 UP 的常驻），合计仍 1%。
    single = {"id": 902, "name": "单 UP", "gacha_type": "stone",
              "featured": {20}, "available": set()}
    rates = _normal_rates(single, five, cats)
    assert abs(rates[20] - 0.008) < 1e-12
    assert abs(rates[21] - 0.002) < 1e-12
    assert 20 not in [s for s, r in rates.items() if s != 20 and r]
    assert abs(sum(rates.values()) - 0.01) < 1e-12

    # 剧情/常驻池总五星 1%，标准+剧情限定都计入分母（旧版只有 1.2857%）。
    story = {"id": 903, "name": "剧情召唤", "gacha_type": "stone",
             "featured": set(), "available": set()}
    rates = _normal_rates(story, five, cats)
    assert set(rates) == {20, 21, 30}
    assert abs(sum(rates.values()) - 0.01) < 1e-12

    # 特殊池 available 是全部可获得五星，总五星仍 1%。
    special = {"id": 904, "name": "特殊池", "gacha_type": "stone",
               "featured": set(), "available": {10, 20}}
    rates = _normal_rates(special, five, cats)
    assert set(rates) == {10, 20}
    assert abs(sum(rates.values()) - 0.01) < 1e-12

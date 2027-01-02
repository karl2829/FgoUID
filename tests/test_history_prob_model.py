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
    by_sid = {e["svt_id"]: e for e in out["servant_probs"]}
    assert by_sid[10]["total"] == 5
    assert by_sid[10]["sources"][0]["source"] == "up"
    assert abs(by_sid[10]["sources"][0]["prob"] - 1.0) < 1e-9
    assert by_sid[20]["total"] == 1
    assert abs(sum(x["prob"] for x in by_sid[20]["sources"]) - 1.0) < 1e-9
    assert out["year_pools"] == []


def _self_select_sidecar(sid, years=(), unlocated=1):
    row = {
        "unlocated": unlocated,
        "unlocated_reason": "self_select_candidate",
        "unlocated_candidates": [{"year": int(y)} for y in years],
    }
    return {"supplement": [], "servants": {str(sid): row}}


def _pick_cards(out):
    out_cards = []
    for ent in out.get("servant_probs") or []:
        for src in ent.get("sources") or []:
            if (src.get("fixed") and src.get("source") in ("pick", "self")
                    and int(src.get("year") or 0) == int(out.get("year") or 0)):
                out_cards.append({
                    "svt_id": ent.get("svt_id"),
                    "name": ent.get("name"),
                    "count": int(round(float(src.get("expected") or 0))),
                    "ts": int(src.get("ts") or 0),
                    "src": src.get("source"),
                    "year": int(src.get("year") or 0),
                })
    return out_cards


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
    ent = out["servant_probs"][0]
    assert ent["total"] == 2
    assert any(x.get("source") == "bag" and x.get("fixed") for x in ent["sources"])
    assert abs(sum(x["prob"] for x in ent["sources"]) - 1.0) < 1e-9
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
    assert any(x.get("source") == "up" for x in out["servant_probs"][0]["sources"])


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
    assert out["_probability_model_version"] == "v4"
    ent = out["servant_probs"][0]
    assert ent["total"] == 5
    assert abs(ent["confidence"] - 0.75) < 1e-6
    assert abs(out["_accuracy"] - 0.75) < 1e-6
    assert all(0.0 <= x["prob"] <= 1.0 for x in ent["sources"])
    assert abs(sum(x["prob"] for x in ent["sources"]) - 1.0) < 1e-9
    assert out["year_pools"] == []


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
    y25 = {int(x["year"]): float(x["prob"]) for x in out25["servant_probs"][0]["years"]}
    y27 = {int(x["year"]): float(x["prob"]) for x in out27["servant_probs"][0]["years"]}
    # known 年度不参与硬约束：2027 池抽数很小，但仍保留一个正概率尾项。
    assert y25.get(2025, 0.0) > 0.95
    assert 0.0 < y27.get(2027, 0.0) < 0.05
    assert "_probability_known_year_moves" not in out25
    assert "_probability_known_year_unmet" not in out25


def test_probability_output_keeps_distribution_without_unknown_or_threshold():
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

    for known in (1, 2):
        out = _out(known)
        entry = out["servant_probs"][0]
        assert entry["total"] == 2
        assert abs(sum(x["prob"] for x in entry["sources"]) - 1.0) < 1e-9
        assert all(x["source"] != "unknown" and x["name"] != "未定"
                   for x in entry["sources"])
        assert out["year_servants"]
        assert abs(out["year_stat"]["total"] - 2.0) < 1e-9
        assert out["year_stat"].get("unknown", 0) == 0
        assert out["year_pools"] == []
        assert "_probability_plausibility_filtered" not in out


def test_year_servant_view_renders_probabilities_without_unknown():
    import html as _html

    from core.account_card import _year_servants_html

    start = _ts(2025, 6, 1)
    pool = {"id": 1, "name": "测试限定", "gacha_type": "stone",
            "featured": {10}, "available": set(),
            "started_at": start, "ended_at": start + 86400}
    out = build_history_output(
        {}, {}, 2025, {}, five_names={10: "甲"}, all_pools=[pool],
        starts={}, categories={10: "期间限定"}, nums={1: 100},
        copies={10: {"count": 3, "first_ts": start + 60}})
    html = _year_servants_html(out, _html.escape)
    assert 'class="ysgrid"' in html and 'class="yscard"' in html
    assert '甲' in html and '×3' in html
    assert '推定UP' in html and '未定' not in html


def test_year_servant_view_only_uses_target_year_sources():
    import html as _html

    from core.account_card import _year_servants_html

    def _ent(name, expected, src, year, fixed=False):
        return {"svt_id": 1, "name": name, "face": "face_1.png", "total": 2,
                "expected": expected, "prob": 0.5,
                "sources": [{"name": f"{year}池", "source": src, "year": year,
                             "gid": 1, "expected": expected, "prob": 0.5,
                             "fixed": fixed}]}

    model = {"_history_model": True, "year": 2026, "year_servants": [
        # 本年来源是常驻，另一个来源属于 2025；卡片只能出现 2026 的来源标签。
        _ent("甲", 1.0, "normal", 2026),
        _ent("乙", 1.0, "up", 2026),
        _ent("丙", 0.4, "up", 2025),
    ]}
    model["year_servants"][0]["sources"].append(
        {"name": "2025池", "source": "up", "year": 2025, "gid": 2,
         "expected": 0.5, "prob": 0.5, "fixed": False})
    html = _year_servants_html(model, _html.escape)
    assert 'class="ysgrid"' in html
    assert '甲' in html and '推定常驻' in html
    assert '乙' in html and '推定UP' in html
    assert '2025池' not in html and '2025' not in html
    assert '丙' not in html

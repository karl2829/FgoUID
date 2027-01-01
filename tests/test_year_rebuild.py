# -*- coding: utf-8 -*-
"""年度历史重建：锚点、确认/推定/未定位与侧车存储。"""
from __future__ import annotations

from datetime import datetime

from core import game_year, year_rebuild

STARTS = {y: int(datetime(y, 1, 1).timestamp()) for y in range(2019, 2029)}
NOW = int(datetime(2027, 6, 1).timestamp())
FIVE = {100: "从者A", 200: "从者B", 300: "从者C"}


def _ts(y, m=6, d=1):
    return int(datetime(y, m, d).timestamp())


def _pool(gid, name, featured=(), draws=10, year=2022, gtype="limited"):
    return {
        "id": gid, "name": name, "gacha_type": gtype,
        "started_at": _ts(year), "ended_at": _ts(year + 1),
        "featured": set(featured), "available": set(),
    }


def _run(meta, model, pools=(), five_names=None):
    return year_rebuild.build(
        meta, model, now=NOW, five_names=(five_names or FIVE), pools=list(pools),
        starts=STARTS, gacha_version="v1")


def _base_meta(**kw):
    meta = {"sync": {"nums": {}, "hist": {}, "gacha_raw": []}}
    meta.update(kw)
    return meta


def test_account_start_anchor_and_up_pool_inference():
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 3}},
        usv_raw={"100": {"createdAt": _ts(2022)}},
        sync={"nums": {"1": 100, "2": 200},
              "hist": {},
              "gacha_raw": []},
    )
    model = {"start": "2021-01-02", "year": 2027, "grid_year": []}
    pools = [
        _pool(1, "从者A推荐召唤", {100}, draws=100, year=2021),
        _pool(2, "从者B推荐召唤", {200}, draws=999, year=2022),
    ]
    data = _run(meta, model, pools)
    row = data["servants"]["100"]
    assert row["anchor_exact"] is True
    assert row["anchor_basis"] == "account_start>=2020"
    assert row["anchor_total"] == 3
    assert row["known"] == {"2022": 1}
    assert row["inferred"] == {"2021": 2}
    assert row["assigned_pool"]["gacha_id"] == 1
    assert sum(row["known"].values()) + sum(row["inferred"].values()) == 3
    assert data["totals"]["reconciles"] is True
    assert data["period"] == {"start": 2020, "end": 2027, "partial_end": True}


def test_first_obtained_after_2020_anchors_old_account_and_excludes_bag():
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 4}},
        usv_raw={"100": {"createdAt": _ts(2021)}},
        sync={"nums": {"1": 10, "2": 50, "3": 999},
              "hist": {}, "gacha_raw": []},
    )
    model = {"start": "2016-10-15", "year": 2027, "grid_year": []}
    pools = [
        _pool(1, "普通UP池", {100}, draws=10, year=2022),
        _pool(2, "较高抽数UP池", {100}, draws=50, year=2024),
        _pool(3, "福袋", {100}, draws=999, year=2023, gtype="chargeStone"),
    ]
    data = _run(meta, model, pools)
    row = data["servants"]["100"]
    assert row["anchor_basis"] == "first_obtained>=2020"
    assert row["known"] == {"2021": 1}
    assert row["inferred"] == {"2024": 3}
    assert row["assigned_pool"]["gacha_id"] == 2


def test_pre_2020_first_obtained_is_not_anchored():
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 5}},
        usv_raw={"100": {"createdAt": _ts(2019)}},
        sync={"nums": {"1": 100}, "hist": {}, "gacha_raw": []},
    )
    model = {"start": "2016-10-15", "year": 2027, "grid_year": []}
    data = _run(meta, model, [_pool(1, "UP池", {100}, year=2022)])
    row = data["servants"]["100"]
    assert row["anchor_exact"] is False
    assert row["anchor_total"] is None
    assert "inferred" not in row or row["inferred"] == {}
    assert data["totals"]["unanchored_servants"] == 1


def test_known_overcount_normalized_from_snapshots():
    """旧模型把次年副本算进首次获得年：按快照回正后不应再冲突。"""
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 2}},
        usv_raw={"100": {"createdAt": _ts(2026)}},
        snapshots={"2026": {"100": 1}, "2027": {"100": 2}},
        sync={"nums": {}, "hist": {}, "gacha_raw": []},
    )
    model = {
        "start": "2021-01-02", "year": 2027,
        "grid_year": [{"svt_id": 100, "count": 1, "ts": _ts(2027)}],
    }
    meta["prev_model"] = {
        "year": 2026,
        "grid_year": [{"svt_id": 100, "count": 2, "ts": _ts(2026)}],
    }
    data = _run(meta, model, [])
    row = data["servants"]["100"]
    assert row["known"] == {"2026": 1, "2027": 1}
    assert row["anchor_exact"] is True
    assert row["anchor_basis"] == "account_start>=2020"
    assert data["totals"]["conflicts"] == 0


def test_known_overcount_normalized_with_stale_zero_snapshot():
    """上年快照为 0 但首次获取更早：至少保留 1 只既有副本，再修正本年新增。"""
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 3}},
        usv_raw={"100": {"createdAt": _ts(2025)}},
        snapshots={"2026": {"100": 0}, "2027": {"100": 3}},
        sync={"nums": {}, "hist": {}, "gacha_raw": []},
    )
    model = {
        "start": "2021-01-02", "year": 2027,
        "grid_year": [{"svt_id": 100, "count": 3, "ts": _ts(2027)}],
    }
    data = _run(meta, model, [])
    row = data["servants"]["100"]
    assert row["known"] == {"2025": 1, "2027": 2}
    assert row["anchor_exact"] is True
    assert data["totals"]["conflicts"] == 0


def test_same_year_prev_model_not_double_counted():
    """未跨年的旧档 prev_model 与 model 同年度时只计一次。"""
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 2}},
        usv_raw={"100": {"createdAt": _ts(2026)}},
        sync={"nums": {}, "hist": {}, "gacha_raw": []},
    )
    model = {
        "start": "2021-01-02", "year": 2026,
        "grid_year": [{"svt_id": 100, "count": 2, "ts": _ts(2026)}],
    }
    meta["prev_model"] = {
        "year": 2026,
        "grid_year": [{"svt_id": 100, "count": 2, "ts": _ts(2026)}],
    }
    data = _run(meta, model, [])
    row = data["servants"]["100"]
    assert row["known"] == {"2026": 2}
    assert row["anchor_exact"] is True
    assert data["totals"]["conflicts"] == 0


def test_known_count_takes_max_of_grid_and_history():
    hist = [{"giftType": 1, "objectId": 100, "createdAt": _ts(2026)}
            for _ in range(2)]
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 5}},
        usv_raw={"100": {"createdAt": _ts(2026)}},
        sync={"nums": {"1": 100}, "hist": {"1": hist}, "gacha_raw": []},
    )
    model = {
        "start": "2021-01-02", "year": 2027,
        "grid_year": [{"svt_id": 100, "count": 3, "ts": _ts(2026)}],
    }
    data = _run(meta, model, [_pool(1, "UP池", {100}, year=2024)])
    row = data["servants"]["100"]
    assert row["known"] == {"2026": 3}
    assert row["inferred"] == {"2024": 2}
    assert sum(row["known"].values()) + sum(row["inferred"].values()) == 5


def test_known_greater_than_anchor_flags_conflict():
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 2}},
        usv_raw={"100": {"createdAt": _ts(2026)}},
        sync={"nums": {"1": 100}, "hist": {}, "gacha_raw": []},
    )
    model = {
        "start": "2021-01-02", "year": 2027,
        "grid_year": [{"svt_id": 100, "count": 5, "ts": _ts(2026)}],
    }
    data = _run(meta, model, [_pool(1, "UP池", {100}, year=2024)])
    row = data["servants"]["100"]
    assert row["anchor_exact"] is False
    assert row["anchor_basis"].startswith("conflict")
    assert row["inferred"] == {}
    assert data["totals"]["conflicts"] == 1
    assert data["totals"]["reconciles"] is False


def test_no_candidate_pool_goes_to_unlocated_and_reconciles():
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 3}},
        usv_raw={"100": {"createdAt": _ts(2022)}},
        sync={"nums": {"1": 100}, "hist": {}, "gacha_raw": []},
    )
    model = {"start": "2021-01-02", "year": 2027, "grid_year": []}
    data = _run(meta, model, [_pool(1, "别的UP池", {200}, year=2022)])
    row = data["servants"]["100"]
    assert row["inferred"] == {}
    assert row["unlocated"] == 2
    assert data["totals"]["unlocated"] == 2
    assert data["totals"]["confirmed"] == 1
    assert data["totals"]["years_sum"] == 1
    assert data["totals"]["reconciles"] is True


def test_gift_np_uses_max_count_like_annual_cards():
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 1, "treasureDeviceLv1": 5}},
        usv_raw={"100": {"createdAt": _ts(2026)}},
        sync={"nums": {}, "hist": {}, "gacha_raw": []},
    )
    model = {
        "start": "2021-01-02", "year": 2027,
        "grid_year": [{"svt_id": 100, "count": 5, "ts": _ts(2026)}],
    }
    data = _run(meta, model, [])
    row = data["servants"]["100"]
    assert row["anchor_total"] == 5
    assert row["known"] == {"2026": 5}
    assert row["inferred"] == {}


def test_gift_np5_residual_goes_to_gift_year():
    """赠送 NP5：模型只记 1 条但宝具为 5 时，差额归入同一年赠送而不是未定位。"""
    meta = _base_meta(coll_raw={"100": {"totalGetNum": 1, "getNum": 1,
                                        "treasureDeviceLv1": 5}},
                      usv_raw={"100": {"createdAt": _ts(2026)}})
    model = {
        "start": "2021-01-02", "year": 2026,
        "grid_year": [{"svt_id": 100, "count": 1, "ts": _ts(2026),
                       "src": "gift"}],
    }
    data = _run(meta, model, [])
    row = data["servants"]["100"]
    assert row["known"] == {"2026": 1}
    assert row["inferred"] == {"2026": 4}
    assert row["unlocated"] == 0
    assert row["assigned_pool"] == {"kind": "gift", "name": "赠送", "year": 2026}
    assert data["totals"]["unlocated"] == 0


def test_unlocated_self_select_candidate_classification():
    """未定位副本区分：自选候选 / 赠送 / 其他，不改未定位总数。"""
    names = {"100100": "阿尔托莉雅·潘德拉贡", "105900": "大和武尊", "2801200": "所罗门"}
    meta = _base_meta(
        coll_raw={"100100": {"totalGetNum": 2}, "105900": {"totalGetNum": 2},
                  "2801200": {"totalGetNum": 5}},
        usv_raw={"100100": {"createdAt": _ts(2024)},
                 "105900": {"createdAt": _ts(2025)},
                 "2801200": {"createdAt": _ts(2026)}},
        sync={"nums": {}, "hist": {}, "gacha_raw": []},
    )
    model = {
        "start": "2021-01-02", "year": 2027,
        "grid_year": [
            {"svt_id": 100100, "count": 1, "ts": _ts(2024)},
            {"svt_id": 105900, "count": 1, "ts": _ts(2025)},
            {"svt_id": 2801200, "count": 1, "ts": _ts(2026)},
        ],
    }
    data = _run(meta, model, [], five_names=names)
    a = data["servants"]["100100"]
    b = data["servants"]["105900"]
    c = data["servants"]["2801200"]
    assert a["unlocated"] == 1
    assert a["unlocated_reason"] == "self_select_candidate"
    assert {x["year"] for x in a["unlocated_candidates"]} >= {2024, 2025, 2026}
    assert b["unlocated_reason"] == "other"
    assert c["inferred"] == {"2026": 4} and c["unlocated"] == 0
    assert data["totals"]["unlocated"] == 2
    assert data["totals"]["unlocated_self_select"] == 1
    assert data["totals"]["unlocated_gift"] == 0
    assert data["totals"]["unlocated_other"] == 1


def test_repair_model_counts_from_snapshots():
    """存量年度模型：按年末快照缩减多记的首次年/本年计数。"""
    meta = {
        "snapshots": {"2026": {"704700": 1}, "2027": {"704700": 2}},
        "usv_raw": {"704700": {"createdAt": _ts(2026)}},
    }
    model = {
        "year": 2026, "mode": "year",
        "grid_year": [{"svt_id": 704700, "src": "up", "count": 2}],
        "year_pools": [{"cards": [{"svt_id": 704700, "src": "up", "count": 2}]}],
        "year_stat": {"total": 2, "up": 2, "off": 0, "bag": 0,
                      "self": 0, "unknown": 0, "draws": 2, "rate": 100.0},
    }
    before = dict(meta["snapshots"])
    assert year_rebuild.repair_model_counts(model, meta, starts=STARTS) is True
    assert model["grid_year"][0]["count"] == 1
    assert model["year_pools"][0]["cards"][0]["count"] == 1
    assert model["year_stat"]["total"] == 1 and model["year_stat"]["up"] == 1
    assert meta["snapshots"] == before

    meta2 = {
        "snapshots": {"2026": {"404300": 0}, "2027": {"404300": 3}},
        "usv_raw": {"404300": {"createdAt": _ts(2025)}},
    }
    model2 = {
        "year": 2027, "mode": "year",
        "grid_year": [{"svt_id": 404300, "src": "off", "count": 3}],
        "year_pools": [{"cards": [{"svt_id": 404300, "src": "off", "count": 3}]}],
        "year_stat": {"total": 3, "up": 0, "off": 3, "bag": 0,
                      "self": 0, "unknown": 0, "draws": 3, "rate": 0.0},
    }
    assert year_rebuild.repair_model_counts(model2, meta2, starts=STARTS) is True
    assert model2["grid_year"][0]["count"] == 2
    assert model2["year_stat"]["total"] == 2 and model2["year_stat"]["off"] == 2


def test_bag_double_yellow_resolves_only_with_same_second_evidence():
    """福袋双黄：首次/更新同秒且唯一命中已抽福袋时，剩余副本归入该福袋。"""
    ts = _ts(2025, 6, 1)
    meta = _base_meta(
        coll_raw={"604700": {"totalGetNum": 2}},
        usv_raw={"604700": {"createdAt": ts, "updatedAt": ts}},
        snapshots={"2025": {"604700": 2}},
        sync={"nums": {"9001": 11}, "hist": {},
              "gacha_raw": [{"gachaId": "9001", "createdAt": ts}]},
    )
    model = {"start": "2021-01-02", "year": 2027, "grid_year": []}
    pools = [_pool(9001, "福袋召唤2025（白·A全体宝具【贰】）",
                   gtype="chargeStone", year=2025)]
    data = _run(meta, model, pools,
                five_names={604700: "特斯卡特利波卡"})
    row = data["servants"]["604700"]
    assert row["known"] == {"2025": 1}
    assert row["inferred"] == {"2025": 1}
    assert row["unlocated"] == 0
    assert row["assigned_pool"]["kind"] == "bag_double"
    assert row["assigned_pool"]["gacha_id"] == 9001
    assert data["totals"]["unlocated"] == 0


def test_display_summary_exposes_unlocated_candidates():
    data = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "years": {"2027": {"confirmed": 1, "inferred": 0, "total": 1,
                           "partial": True}},
        "totals": {"confirmed": 1, "inferred": 0, "unlocated": 1,
                   "unlocated_self_select": 1, "unlocated_gift": 0,
                   "unlocated_other": 0, "anchored_servants": 1,
                   "unanchored_servants": 0},
        "servants": {
            "100100": {
                "name": "阿尔托莉雅·潘德拉贡", "unlocated": 1,
                "unlocated_reason": "self_select_candidate",
                "unlocated_candidates": [
                    {"year": 2026, "campaign": "1亿下载"},
                    {"year": 2024, "campaign": "FSN"},
                ],
            },
            "402900": {"name": "阿喀琉斯", "unlocated": 0},
        },
        "detail_available": True,
    }
    view = year_rebuild.display_summary(data)
    assert view["detail_available"] is True
    assert view["unlocated_items"] == [{
        "svt_id": 100100, "name": "阿尔托莉雅·潘德拉贡", "count": 1,
        "reason": "self_select_candidate",
        "candidates": [{"year": 2024, "campaign": "FSN"},
                       {"year": 2026, "campaign": "1亿下载"}],
    }]
    assert year_rebuild.display_summary(None) == {}


def test_year_card_shows_unlocated_candidates_and_detail_note():
    from core.account_card import card_html, card_model

    rep = {
        "userGame": [{"userId": 1, "name": "测试", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    m = card_model(rep, {}, "year")
    m["year"] = 2027
    m["mode"] = "year"
    rb = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "years": {}, "detail_available": True,
        "totals": {"confirmed": 1, "inferred": 0, "unlocated": 1,
                   "unlocated_self_select": 1, "unlocated_gift": 0,
                   "unlocated_other": 0, "anchored_servants": 1,
                   "unanchored_servants": 0},
        "servants": {"100100": {
            "name": "阿尔托莉雅·潘德拉贡", "unlocated": 1,
            "unlocated_reason": "self_select_candidate",
            "unlocated_candidates": [{"year": 2024, "campaign": "FSN"}],
        }},
    }
    m["_year_rebuild"] = rb
    html = card_html(m, up_rows=[])
    assert "年度重建" not in html
    assert "未定位" in html and "阿尔托莉雅·潘德拉贡" in html
    assert "2024 FSN" in html and "不进入年度/月度统计" in html


def test_year_card_without_detail_uses_rebuild_summary():
    from core.account_card import card_html, card_model

    rep = {
        "userGame": [{"userId": 1, "name": "测试", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    m = card_model(rep, {}, "year")
    m["year"] = 2027
    m["mode"] = "year"
    m["_year_rebuild"] = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "detail_available": False,
        "years": {"2027": {"confirmed": 1, "inferred": 1, "total": 2,
                           "partial": True}},
        "totals": {"confirmed": 2, "inferred": 1, "unlocated": 2,
                   "unlocated_self_select": 2, "unlocated_gift": 0,
                   "unlocated_other": 0, "anchored_servants": 3,
                   "unanchored_servants": 0},
        "servants": {
            "100100": {"name": "阿尔托莉雅·潘德拉贡", "known": {"2027": 1},
                       "inferred": {}, "unlocated": 0},
            "402900": {"name": "阿喀琉斯", "known": {},
                       "inferred": {"2027": 1},
                       "assigned_pool": {"name": "UP卡池", "year": 2027},
                       "unlocated": 0},
            "500300": {"name": "玉藻前", "known": {}, "inferred": {},
                       "unlocated": 2,
                       "unlocated_reason": "self_select_candidate",
                       "unlocated_candidates": [
                           {"year": 2025, "campaign": "3000万下载突破纪念"},
                           {"year": 2026, "campaign": "1亿下载"},
                       ]},
        },
    }
    html = card_html(m, up_rows=[])
    assert "年度重建" not in html
    assert "确定" in html and "推定" in html and "未定位" in html
    assert "阿尔托莉雅·潘德拉贡" in html and "阿喀琉斯" in html
    assert "UP卡池" in html and "玉藻前" in html
    assert "3000万下载突破纪念" in html
    assert "未定位 <b>2</b>" in html


def test_year_breakdown_restores_gift_as_confirmed_and_bag_unknown_as_inferred():
    data = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "years": {"2026": {"confirmed": 1, "inferred": 4, "total": 5,
                           "bag_unknown": 3, "partial": False}},
        "totals": {"confirmed": 1, "inferred": 4, "unlocated": 0,
                   "bag_unknown": 3},
        "servants": {
            "2801200": {
                "name": "所罗门", "known": {"2026": 1},
                "inferred": {"2026": 4}, "unlocated": 0,
                "assigned_pool": {"kind": "gift", "name": "赠送", "year": 2026},
            },
        },
    }
    br = year_rebuild.year_breakdown(data, 2026)
    assert br["display_confirmed"] == 5
    assert br["display_inferred"] == 3
    assert br["display_total"] == 8
    assert br["confirmed_items"] == [
        {"svt_id": 2801200, "name": "所罗门", "count": 5}]
    assert br["inferred_items"] == []
    assert br["bag_unknown"] == 3


def test_build_counts_historical_bag_unknown_cards():
    ts = _ts(2026)
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 1}},
        usv_raw={"100": {"createdAt": ts}},
        sync={"nums": {}, "hist": {}, "gacha_raw": []},
    )
    model = {
        "year": 2026, "grid_year": [],
        "year_pools": [{
            "gid": 59000003, "kind": "福袋", "ts": ts,
            "cards": [{"svt_id": 0, "unknown": True, "count": 1,
                       "ts": ts, "pool_id": 59000003}],
        }],
    }
    data = _run(meta, model, [])
    assert data["bag_unknown"]["2026"] == 1
    assert data["years"]["2026"]["bag_unknown"] == 1
    assert data["totals"]["bag_unknown"] == 1


def test_year_card_detail_status_includes_bag_unknown_and_gift():
    from core.account_card import card_html, card_model

    rep = {
        "userGame": [{"userId": 1, "name": "测试", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    m = card_model(rep, {}, "year")
    m["year"] = 2027
    m["mode"] = "year"
    m["_year_rebuild"] = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "detail_available": True,
        "years": {"2026": {"confirmed": 34, "inferred": 4, "total": 38,
                           "bag_unknown": 3, "partial": False}},
        "totals": {"confirmed": 34, "inferred": 4, "unlocated": 0,
                   "bag_unknown": 3},
        "servants": {
            "2801200": {
                "name": "所罗门", "known": {"2026": 1},
                "inferred": {"2026": 4}, "unlocated": 0,
                "assigned_pool": {"kind": "gift", "name": "赠送", "year": 2026},
            },
        },
    }
    m["year"] = 2026
    html = card_html(m, up_rows=[])
    assert "未定位 <b>0</b>" in html
    assert "推定 <b>3</b>" in html
    assert "确定 <b>38</b>" in html


def test_repair_invalid_off_only_converts_non_standard_off():
    from core.history_year import _repair_invalid_off

    alloc = [
        {"sid": 1, "year": 2025, "source": "off", "gid": 1, "name": "池",
         "kind": "限定", "count": 1},
        {"sid": 2, "year": 2025, "source": "off", "gid": 1, "name": "池",
         "kind": "限定", "count": 1},
    ]
    _repair_invalid_off(alloc, {1: "期间限定", 2: "圣晶石常驻"},
                        lambda sid, y: [])
    assert alloc[0]["source"] == "unknown" and alloc[0]["gid"] == 0
    assert alloc[1]["source"] == "off" and alloc[1]["gid"] == 1


def test_repair_invalid_off_moves_to_real_year_or_old_baseline():
    from core.history_year import _repair_invalid_off

    alloc = [
        {"sid": 1, "year": 2023, "source": "off", "gid": 1, "name": "旧池",
         "kind": "限定", "count": 1},
        {"sid": 2, "year": 2023, "source": "off", "gid": 1, "name": "旧池",
         "kind": "限定", "count": 1},
    ]
    base = {1: 4}
    totals = {1: 5, 2: 1}
    first_year = {1: 2019, 2: 2021}
    real = {"sid": 2, "year": 2021, "source": "up", "gid": 9,
            "name": "真池", "kind": "限定", "weight": 1.0, "cap": 10,
            "ts": 1, "fallback": False}

    def lookup(sid, year):
        return [real] if sid == 2 and year == 2021 else []

    _repair_invalid_off(alloc, {1: "期间限定", 2: "期间限定"}, lookup,
                        first_year=first_year, snapshot_year=2026,
                        base_by_sid=base, totals=totals)
    assert alloc[0]["count"] == 0 and base[1] == 5
    assert alloc[1]["year"] == 2021 and alloc[1]["gid"] == 9
    assert alloc[1]["source"] == "up"


def test_repair_invalid_off_uses_real_featured_pool_as_last_resort():
    from core.history_year import _repair_invalid_off

    alloc = [{"sid": 3, "year": 2025, "source": "unknown", "gid": 0,
              "name": "来源未确定", "kind": "未知", "count": 1},
             {"sid": 4, "year": 2025, "source": "unknown", "gid": 0,
              "name": "来源未确定", "kind": "未知", "count": 1}]
    pool = {"gid": 99, "name": "真实UP池", "kind": "限定", "year": 2025, "ts": 1}
    _repair_invalid_off(alloc, {3: "期间限定", 4: "期间限定"},
                        lambda sid, y: [], snapshot_year=2026,
                        featured_lookup=lambda sid: [pool] if sid == 3 else [])
    assert alloc[0]["source"] == "up" and alloc[0]["gid"] == 99
    assert alloc[0]["name"] == "真实UP池"
    # 没有任何真实可查的从者池时，仍保留兜底，不能硬编造。
    assert alloc[1]["source"] == "unknown"


def test_balance_off_pools_spreads_cards_by_pool_draws():
    from core.history_year import _balance_off_pools

    alloc = [
        {"sid": 1, "year": 2025, "source": "off", "gid": 1, "name": "大池",
         "kind": "限定", "count": 3, "evidence": "weighted"},
        {"sid": 1, "year": 2025, "source": "up", "gid": 1, "name": "大池",
         "kind": "限定", "count": 2, "evidence": "weighted"},
    ]
    pools = {
        2025: [
            {"gid": 1, "name": "大池", "draws": 30, "kind": "限定", "ts": 1},
            {"gid": 2, "name": "小池1", "draws": 20, "kind": "限定", "ts": 2},
            {"gid": 3, "name": "小池2", "draws": 50, "kind": "限定", "ts": 3},
        ]
    }
    _balance_off_pools(alloc, pools, {1: "常驻"}, lambda p, sid, cat: ("off", 0.002))
    off = [a for a in alloc if a.get("source") == "off" and int(a.get("count") or 0) > 0]
    assert sum(int(a["count"]) for a in off) == 3
    assert len({a["gid"] for a in off}) >= 2
    assert all(int(a["count"]) == 1 for a in off)


def test_history_model_title_year_follows_requested_year():
    """历史年度卡右上角必须显示请求年份，不能继承基础模型的当前年份。"""
    from core.history_year import history_model

    base = {"title_year": "2027", "year": 2027}
    rb = {"years": {"2023": {"confirmed": 0, "inferred": 0, "total": 0}},
          "servants": {}, "supplement": []}
    out = history_model(base, rb, 2023, meta={})
    assert out["year"] == 2023
    assert out["title_year"] == "2023"


def test_year_five_star_stats_group_by_source_and_missing_note():
    from core.account_card import card_html, card_model

    rep = {
        "userGame": [{"userId": 1, "name": "测试", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    m = card_model(rep, {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["year_pools"] = [
        {"kind": "限定", "gid": 1, "name": "老池", "draws": 1,
         "ts": _ts(2026, 1, 2), "cards": [
             {"svt_id": 100, "name": "旧从者", "count": 1, "face": "face_100.png",
              "ts": _ts(2026, 1, 2), "src": "up", "from": "coll"}]},
        {"kind": "限定", "gid": 2, "name": "新池", "draws": 1,
         "ts": _ts(2026, 12, 5), "cards": [
             {"svt_id": 200, "name": "新从者", "count": 1, "face": "face_200.png",
              "ts": _ts(2026, 12, 5), "src": "up", "from": "coll"}]},
        {"kind": "赠送", "gid": 4, "name": "赠送", "draws": 0,
         "ts": _ts(2026, 12, 5), "cards": [
             {"svt_id": 300, "name": "赠送从者", "count": 1, "face": "face_300.png",
              "ts": _ts(2026, 12, 5), "src": "gift", "from": "coll"}]},
        {"kind": "福袋", "gid": 3, "name": "10周年福袋", "draws": 1,
         "ts": _ts(2026, 7, 29), "cards": [
             {"svt_id": 0, "name": "福袋未定位", "count": 1,
              "face": "face_0.png", "unknown": True,
              "ts": _ts(2026, 7, 29), "src": "bag"}]},
    ]
    m["_year_rebuild"] = {
        "version": 13, "detail_available": True,
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "years": {"2026": {"confirmed": 3, "inferred": 0, "total": 3,
                           "bag_unknown": 1, "partial": False}},
        "totals": {"confirmed": 3, "inferred": 0, "unlocated": 0,
                   "bag_unknown": 1},
        "servants": {},
        "supplement": [
            {"year": 2026, "month": "2026-12", "count": 4, "src": "gift",
             "svt_id": 300, "name": "赠送从者", "ts": _ts(2026, 12, 5)},
            {"year": 2026, "month": "2026-07", "count": 1, "src": "bag",
             "svt_id": 0, "name": "福袋未定位", "ts": _ts(2026, 7, 29)},
        ],
    }
    html = card_html(m, up_rows=[
        {"svt_id": 100, "name": "旧从者", "draws": 699},
    ])
    assert "五星统计" in html
    assert "新池" not in html and "老池" not in html
    assert '<div class="yspooldraw">1抽</div>' in html
    assert html.index("face_200.png") < html.index("face_100.png")
    assert 'class="ysname"' not in html
    assert '<span class="yscount ysctop">×5</span>' in html  # 赠送数量也在右上角
    assert "？" not in html                 # 未识别不再用问号占位卡
    assert "未识别 1 张福袋五星" in html
    assert "10周年福袋" in html
    # 行顺序：UP / 常驻 → 福袋 → 赠送 / 自选
    assert html.index("<b>UP / 常驻</b>") < html.index("<b>福袋</b>")
    assert html.index("<b>福袋</b>") < html.index("<b>赠送 / 自选</b>")
    assert "+ <span class=\"est\">推定 1 骑</span>" in html
    assert "实验性功能，数据不一定准确" in html
    # v14: 五星统计并入所有已知来源：旧1 + 新1 + 赠送1+4 = 7，未知福袋不计入。
    stats = html[html.index('<div class="t">五星统计</div>'):
                 html.index('<div class="t">抽卡记录</div>')]
    assert stats.count('<div class="ysitem ystotal">') == 3
    assert stats.count('face_300.png') == 1
    assert '<span class="yscount ysctop">×5</span>' in stats
    assert "3 位 · 7 骑" in stats
    assert "未识别 1 张福袋五星" in stats


def test_year_card_strictly_separates_merged_stats_and_source_record():
    from core.account_card import card_html, card_model

    rep = {
        "userGame": [{"userId": 1, "name": "测试", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    m = card_model(rep, {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["year_pools"] = [
        {"kind": "限定", "gid": 1, "name": "UP池", "draws": 10,
         "ts": _ts(2026, 1, 2), "cards": [
             {"svt_id": 100, "name": "甲", "count": 2, "face": "face_100.png",
              "ts": _ts(2026, 1, 1), "src": "up", "from": "coll"},
             {"svt_id": 200, "name": "乙", "count": 1, "face": "face_200.png",
              "ts": _ts(2026, 2, 1), "src": "off", "from": "coll"}]},
        {"kind": "福袋", "gid": 2, "name": "10周年福袋", "draws": 11,
         "ts": _ts(2026, 7, 29), "cards": [
             {"svt_id": 100, "name": "甲", "count": 1, "face": "face_100.png",
              "ts": _ts(2026, 7, 29), "src": "bag", "from": "coll"},
             {"svt_id": 0, "name": "福袋未定位", "count": 1,
              "face": "face_0.png", "unknown": True,
              "ts": _ts(2026, 7, 29), "src": "bag"}]},
        {"kind": "赠送", "gid": 3, "name": "赠送", "draws": 0,
         "ts": _ts(2026, 12, 5), "cards": [
             {"svt_id": 300, "name": "丙", "count": 5, "face": "face_300.png",
              "ts": _ts(2026, 12, 5), "src": "gift", "from": "coll"}]},
    ]
    html = card_html(m, up_rows=[])
    stats_start = html.index('<div class="t">五星统计</div>')
    record_start = html.index('<div class="t">抽卡记录</div>')
    up_pos = html.find('<div class="t">年度 UP 投入</div>')
    assert stats_start < record_start
    assert up_pos == -1 or record_start < up_pos
    stats = html[stats_start:record_start]
    record = html[record_start:(up_pos if up_pos != -1 else len(html))]

    # 五星统计：每个从者只出现一次，跨来源合并，带总副本数；不出现来源/抽数。
    assert stats.count('<div class="ysitem ystotal">') == 3
    assert stats.count('face_100.png') == 1
    assert stats.count('face_200.png') == 1
    assert stats.count('face_300.png') == 1
    assert '<span class="yscount ysctop">×3</span>' in stats
    assert '<span class="yscount ysctop">×5</span>' in stats
    assert '<b>全部从者</b>' in stats and "3 位 · 9 骑" in stats
    assert 'class="yssrc' not in stats and 'class="yspooldraw"' not in stats
    assert "未识别 1 张福袋五星" in stats

    # 抽卡记录：来源/卡池视图，同池共框、来源角标和抽数只在这里。
    assert record.count('<div class="ysitem">') == 4
    assert record.count('<div class="ysitem ystotal">') == 0
    assert record.count('face_100.png') == 2
    assert '<div class="yspooldraw">10抽</div>' in record
    assert '<span class="yssrc up">UP</span>' in record
    assert '<span class="yssrc off">歪</span>' in record
    assert ("<b>UP / 常驻</b>" in record and "<b>福袋</b>" in record
            and "<b>赠送 / 自选</b>" in record)
    assert "未识别 1 张福袋五星" in record and "10周年福袋" in record


def test_supplement_year_model_adds_extra_cards_to_month_and_totals():
    model = {
        "year": 2026, "mode": "year",
        "year_stat": {"total": 1, "up": 1, "off": 0, "bag": 0,
                      "self": 0, "unknown": 0, "bag_times": 0},
        "grid_year": [{"svt_id": 1, "name": "A", "count": 1,
                       "ts": _ts(2026, 1), "src": "up"}],
    }
    data = {"supplement": [
        {"year": 2026, "month": "2026-01", "count": 1, "src": "bag",
         "svt_id": 0, "name": "福袋未定位"},
        {"year": 2026, "month": "2026-12", "count": 4, "src": "self",
         "svt_id": 2, "name": "Gift"},
        {"year": 2026, "month": "2026-10", "count": 1, "src": "normal",
         "svt_id": 3, "name": "Story"},
    ]}
    out = year_rebuild.supplement_year_model(model, data)
    st = out["year_stat"]
    assert st["total"] == 7
    assert st["bag"] == 1 and st["self"] == 4 and st["normal"] == 1
    assert sum(int(g.get("count") or 1) for g in out["grid_year"]) == 7
    assert len(out["grid_year"]) == 4


def test_year_card_data_summary_uses_rebuild_supplement():
    from core.account_card import card_html, card_model

    rep = {
        "userGame": [{"userId": 1, "name": "测试", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    m = card_model(rep, {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["year_stat"] = {"total": 33, "up": 25, "off": 0, "bag": 5,
                      "self": 3, "unknown": 0, "bag_times": 7}
    m["_year_rebuild"] = {
        "version": 12, "detail_available": True,
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "years": {"2026": {"confirmed": 34, "inferred": 4, "total": 38,
                           "bag_unknown": 3, "partial": False}},
        "totals": {"confirmed": 34, "inferred": 4, "unlocated": 0,
                   "bag_unknown": 3},
        "servants": {"2801200": {
            "name": "所罗门", "known": {"2026": 1},
            "inferred": {"2026": 4}, "unlocated": 0,
            "assigned_pool": {"kind": "gift", "name": "赠送", "year": 2026},
        }},
        "supplement": [
            {"year": 2026, "month": "2026-01", "count": 1, "src": "bag",
             "svt_id": 0, "name": "福袋未定位"},
            {"year": 2026, "month": "2026-12", "count": 4, "src": "self",
             "svt_id": 2801200, "name": "所罗门"},
            {"year": 2026, "month": "2026-10", "count": 1, "src": "normal",
             "svt_id": 2300300, "name": "吉娜可"},
        ],
    }
    html = card_html(m, up_rows=[])
    assert "五星从者" in html and "41" in html
    assert "合计 <b>41</b>" in html
    assert "常驻" in html


def test_sidecar_save_load_summary_and_snapshot_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(year_rebuild.store, "data_dir", lambda: tmp_path)
    data = _run(
        _base_meta(coll_raw={"100": {"totalGetNum": 1}},
                   usv_raw={"100": {"createdAt": _ts(2021)}}),
        {"start": "2021-01-02", "year": 2027, "grid_year": []},
        [],
    )
    year_rebuild.save("android:100", data)
    loaded = year_rebuild.load("android:100")
    assert loaded["totals"]["anchored_servants"] == 1
    assert "锚定 1" in year_rebuild.summary("android:100")
    assert year_rebuild.needs_rebuild("android:100", now=NOW, gacha_version="v1") is False
    assert year_rebuild.needs_rebuild("android:100", now=NOW, gacha_version="v2") is True
    assert year_rebuild.needs_rebuild("android:100", now=NOW,
                                      gacha_version="v1", pick_version="changed") is True
    future = dict(loaded)
    future["period"] = {"start": 2020, "end": 2028, "partial_end": True}
    assert year_rebuild.needs_rebuild("android:100", now=_ts(2028), gacha_version="v1") is True


def test_build_records_detail_availability():
    base = _base_meta(coll_raw={"100": {"totalGetNum": 1}},
                      usv_raw={"100": {"createdAt": _ts(2022)}},
                      sync={"nums": {}, "hist": {}, "gacha_raw": []})
    without = _run(base, {"start": "2021-01-02", "year": 2027, "grid_year": []}, [])
    assert without["detail_available"] is False
    with_hist = _base_meta(
        coll_raw={"100": {"totalGetNum": 1}},
        usv_raw={"100": {"createdAt": _ts(2022)}},
        sync={"nums": {}, "hist": {"1": [{"giftType": 1, "objectId": 100,
                                           "createdAt": _ts(2026)}]},
              "gacha_raw": []},
    )
    with_detail = _run(with_hist,
                       {"start": "2021-01-02", "year": 2027, "grid_year": []}, [])
    assert with_detail["detail_available"] is True


def test_build_does_not_modify_snapshots():
    meta = _base_meta(
        coll_raw={"100": {"totalGetNum": 2}},
        usv_raw={"100": {"createdAt": _ts(2021)}},
        snapshots={"2026": {"100": 2}},
    )
    before = dict(meta["snapshots"])
    _run(meta, {"start": "2021-01-02", "year": 2027, "grid_year": []}, [])
    assert meta["snapshots"] == before


def test_gacha_data_version_changes_with_featured(monkeypatch):
    from core import db

    rows = [(1, "池A", "stone", 1, 2, "[]", "[]")]

    class _Cur:
        def __iter__(self):
            return iter(rows)

    class _Con:
        def execute(self, _sql):
            return _Cur()

        def close(self):
            pass

    monkeypatch.setattr(db, "_conn", lambda: _Con())
    v1 = year_rebuild.gacha_data_version()
    assert v1
    rows = [(1, "池A", "stone", 1, 2, "[100]", "[]")]
    v2 = year_rebuild.gacha_data_version()
    assert v1 != v2
    # 与顺序无关的稳定结果
    rows = [(1, "池A", "stone", 1, 2, "[100]", "[]")]
    assert year_rebuild.gacha_data_version() == v2


def test_display_summary_exposes_confirmed_inferred_unlocated():
    data = _run(
        _base_meta(coll_raw={"100": {"totalGetNum": 3}},
                   usv_raw={"100": {"createdAt": _ts(2022)}},
                   sync={"nums": {"1": 100}, "hist": {}, "gacha_raw": []}),
        {"start": "2021-01-02", "year": 2027, "grid_year": []},
        [_pool(1, "UP池", {100}, year=2024)],
    )
    view = year_rebuild.display_summary(data, 2024)
    assert view["confirmed"] == 1 and view["inferred"] == 2 and view["unlocated"] == 0
    assert view["year"] == {"year": 2024, "confirmed": 0, "inferred": 2,
                            "total": 2, "bag_unknown": 0, "partial": False}
    assert year_rebuild.display_summary(None, 2027) == {}


def test_year_card_precise_data_has_no_rebuild_panel():
    from core.account_card import card_html, card_model

    rep = {
        "userGame": [{"userId": 1, "name": "测试", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    m = card_model(rep, {}, "year")
    m["year"] = 2027
    m["mode"] = "year"
    m["_year_rebuild"] = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "years": {"2026": {"confirmed": 38, "inferred": 3, "total": 41,
                           "partial": False},
                  "2027": {"confirmed": 9, "inferred": 0, "total": 9,
                           "partial": True}},
        "totals": {"confirmed": 47, "inferred": 3, "unlocated": 0,
                   "anchored_servants": 1, "unanchored_servants": 0},
        "detail_available": True,
    }
    html = card_html(m, up_rows=[])
    assert "年度重建" not in html
    assert "五星统计" in html
    assert "确定 <b>9</b>" in html and "推定 <b>0</b>" in html
    assert "未定位 <b>0</b>" in html


def test_historical_year_model_uses_rebuild_summary_without_fake_draws(monkeypatch):
    from core.account_card import card_html, card_model

    monkeypatch.setattr(year_rebuild, "_load_context", lambda: (
        {404300: "太公望", 402900: "阿喀琉斯"},
        [{"id": 5002329, "name": "池", "gacha_type": "limited",
          "started_at": _ts(2023, 1, 1), "ended_at": _ts(2024, 1, 1),
          "featured": {402900}, "available": set()}],
        STARTS,
    ))
    rep = {
        "userGame": [{"userId": 1, "name": "历史测试", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    base = card_model(rep, {}, "year")
    rb = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "detail_available": True,
        "years": {"2023": {"confirmed": 2, "inferred": 1, "total": 3,
                           "bag_unknown": 0, "partial": False}},
        "totals": {"confirmed": 2, "inferred": 1, "unlocated": 0,
                   "bag_unknown": 0},
        "supplement": [
            {"year": 2023, "month": "2023-02", "count": 2, "src": "normal",
             "svt_id": 404300, "name": "太公望", "ts": 1675922400},
            {"year": 2023, "month": "2023-05", "count": 1, "src": "up",
             "svt_id": 402900, "name": "阿喀琉斯", "ts": 1683968400},
        ],
        "servants": {
            "404300": {"name": "太公望", "known": {"2023": 2},
                       "inferred": {}, "unlocated": 0},
            "402900": {"name": "阿喀琉斯", "known": {},
                       "inferred": {"2023": 1},
                       "assigned_pool": {"gacha_id": 5002329, "kind": "up",
                                         "name": "池", "year": 2023,
                                         "draws": 44, "started_at": 1675922400},
                       "unlocated": 0},
        },
    }
    meta = {
        "snapshots": {"2026": {"404300": 2, "402900": 1}},
        "usv_raw": {"404300": {"createdAt": _ts(2023, 2, 1)},
                    "402900": {"createdAt": _ts(2023, 5, 1)}},
        "sync": {"nums": {"5002329": 44}},
    }
    hm = year_rebuild.history_model(base, rb, 2023, meta=meta)
    assert hm["year"] == 2023 and hm["_historical_rebuild"] is True
    assert hm["_year_rebuild"]["detail_available"] is False
    assert hm["_target_total"] == hm["_allocated_total"] == 3
    html = card_html(hm, up_rows=[])
    assert hm["year_pools"]
    assert sum(max(1, int(c.get("count") or 1))
               for g in hm["year_pools"] for c in g.get("cards") or []) == 3
    assert "历史重建" in html and "估算准确率" in html
    assert "五星统计" in html
    assert "太公望" not in html and "阿喀琉斯" not in html
    assert html.count('<div class="ysitem ystotal">') == 2
    assert "2 位 · 3 骑" in html
    assert "抽数/出货率不可用" not in html
    assert "最近出金" not in html
    assert "{{" not in html


def test_historical_model_baseline_bag_self_and_closure(monkeypatch):
    """2016-2019 老五星基线、福袋保证、自选覆盖和总量闭合。"""
    from core.account_card import card_model

    pools = [
        {"id": 6001, "name": "2016 老池", "gacha_type": "limited",
         "started_at": _ts(2016), "ended_at": _ts(2017),
         "featured": {100100}, "available": set()},
        {"id": 6002, "name": "2023 池", "gacha_type": "limited",
         "started_at": _ts(2023), "ended_at": _ts(2024),
         "featured": {402900}, "available": set()},
        {"id": 6003, "name": "2024 池", "gacha_type": "limited",
         "started_at": _ts(2024), "ended_at": _ts(2025),
         "featured": {1000300}, "available": set()},
        {"id": 6004, "name": "2025 福袋A", "gacha_type": "chargeStone",
         "started_at": _ts(2025), "ended_at": _ts(2026),
         "featured": {100100}, "available": set()},
        {"id": 6005, "name": "2025 福袋B", "gacha_type": "chargeStone",
         "started_at": _ts(2025), "ended_at": _ts(2026),
         "featured": {402900}, "available": set()},
    ]
    monkeypatch.setattr(year_rebuild, "_load_context", lambda: (
        {100100: "阿尔托莉雅", 402900: "阿喀琉斯",
         1000300: "瞑生院祈荒"}, pools, STARTS))
    rep = {
        "userGame": [{"userId": 1, "name": "基线测试", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    base = card_model(rep, {}, "year")
    rb = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "detail_available": True,
        "years": {"2025": {"confirmed": 2, "inferred": 0, "total": 2,
                           "bag_unknown": 0, "partial": False}},
        "totals": {"confirmed": 2, "inferred": 0, "unlocated": 2,
                   "unlocated_self_select": 2, "bag_unknown": 0},
        "supplement": [],
        "servants": {
            "100100": {"name": "阿尔托莉雅", "known": {},
                       "inferred": {}, "unlocated": 2,
                       "unlocated_reason": "self_select_candidate",
                       "unlocated_candidates": [{"year": 2024},
                                                {"year": 2025}]},
            "402900": {"name": "阿喀琉斯", "known": {"2023": 3},
                       "inferred": {}, "unlocated": 0},
            "1000300": {"name": "瞑生院祈荒", "known": {"2024": 2},
                        "inferred": {}, "unlocated": 0},
        },
    }
    meta = {
        "snapshots": {"2026": {"100100": 10, "402900": 3,
                               "1000300": 2}},
        "usv_raw": {"100100": {"createdAt": _ts(2016)},
                    "402900": {"createdAt": _ts(2023)},
                    "1000300": {"createdAt": _ts(2024)}},
        "sync": {"nums": {"6001": 3000, "6002": 300, "6003": 200,
                          "6004": 11, "6005": 11}},
    }
    h24 = year_rebuild.history_model(base, rb, 2024, meta=meta)
    h25 = year_rebuild.history_model(base, rb, 2025, meta=meta)
    for h in (h24, h25):
        assert h["_target_total"] == h["_allocated_total"] == 15
        assert h["_baseline_total"] >= 7
        assert not any(g.get("kind") == "未知" for g in h["year_pools"])
    bag25 = sum(int(c["count"]) for g in h25["year_pools"]
                for c in g["cards"] if c.get("src") == "bag")
    assert h25["year_stat"]["bag_times"] == 2
    # 2025 福袋A 的名单只有阿尔托莉雅；最终从她的 2016-2019 基线里释放
    # 1 张给福袋，所以两个福袋都能保证。
    assert bag25 >= 2
    picks = [int(c["count"])
             for h in (h24, h25)
             for g in h["year_pools"] for c in g["cards"]
             if c.get("src") == "pick"]
    # 阿尔托莉雅首次获得在 2016，远早于 2024/2025 自选窗口；按“开图鉴/未拥有”
    # 先验，这些已拥有从者的额外副本不应再推断为自选。
    assert sum(picks) == 0


def test_historical_model_2027_new_user_does_not_force_2026_exact(monkeypatch):
    """2027 新接入且无 2026 快照/模型时，2026 只按规则推断，不强制精确。"""
    from core.account_card import card_model

    pools = [
        {"id": 6101, "name": "2023 池", "gacha_type": "limited",
         "started_at": _ts(2023), "ended_at": _ts(2024),
         "featured": {402900}, "available": set()},
        {"id": 6102, "name": "2024 池", "gacha_type": "limited",
         "started_at": _ts(2024), "ended_at": _ts(2025),
         "featured": {1000300}, "available": set()},
    ]
    monkeypatch.setattr(year_rebuild, "_load_context", lambda: (
        {402900: "阿喀琉斯", 1000300: "瞑生院祈荒"}, pools, STARTS))
    rep = {
        "userGame": [{"userId": 1, "name": "2027新用户", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    base = card_model(rep, {}, "year")
    base["year"] = 2027
    base.pop("_saved_at", None)
    base.pop("year_pools", None)
    rb = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "detail_available": True,
        "years": {"2026": {"confirmed": 1, "inferred": 2, "total": 3,
                           "bag_unknown": 0, "partial": False}},
        "supplement": [], "servants": {},
        "totals": {"confirmed": 1, "inferred": 2, "unlocated": 0,
                   "unlocated_self_select": 0, "bag_unknown": 0},
    }
    meta = {
        "snapshots": {"2027": {"402900": 2, "1000300": 2}},
        "usv_raw": {"402900": {"createdAt": _ts(2023)},
                    "1000300": {"createdAt": _ts(2024)}},
        "sync": {"nums": {"6101": 300, "6102": 200}},
        "current_year": 2027,
    }
    hm = year_rebuild.history_model(base, rb, 2026, meta=meta)
    assert hm["_snapshot_from"] == "current"
    assert hm["_target_snapshot_year"] == 2027
    assert "2026" not in hm["_exact_years"]
    assert hm["_target_total"] == hm["_allocated_total"] == 4
    assert not any(g.get("kind") == "未知" for g in hm["year_pools"])
    # 2026 没有抽数可以没有卡；年度总量应在有抽数的 2023/2024 年闭合
    total_cards = 0
    for y in range(2020, 2027):
        hy = year_rebuild.history_model(base, rb, y, meta=meta)
        total_cards += sum(max(1, int(c.get("count") or 1))
                           for g in hy.get("year_pools") or []
                           for c in g.get("cards") or [])
    assert total_cards == 4


def test_2026_exact_bag_cards_must_come_from_bag_contents(monkeypatch):
    """2026 精确/历史卡里的福袋必须服从福袋内容，不能硬塞名单外从者。"""
    from core.account_card import card_model

    pools = [
        {"id": 7001, "name": "2026 福袋", "gacha_type": "chargeStone",
         "started_at": _ts(2026, 1), "ended_at": _ts(2026, 2),
         "featured": {100100}, "available": set()},
        {"id": 7002, "name": "2026 限定池", "gacha_type": "limited",
         "started_at": _ts(2026, 1), "ended_at": _ts(2027, 1),
         "featured": {402900}, "available": set()},
        {"id": 7003, "name": "2026 其他池", "gacha_type": "limited",
         "started_at": _ts(2026, 1), "ended_at": _ts(2027, 1),
         "featured": {1000300}, "available": set()},
        {"id": 7004, "name": "2025 池", "gacha_type": "limited",
         "started_at": _ts(2025, 1), "ended_at": _ts(2026, 1),
         "featured": {100100}, "available": set()},
    ]
    monkeypatch.setattr(year_rebuild, "_load_context", lambda: (
        {100100: "阿尔托莉雅", 402900: "阿喀琉斯",
         1000300: "瞑生院祈荒"}, pools, STARTS))
    rep = {
        "userGame": [{"userId": 1, "name": "福袋测试", "lv": 1}],
        "userItem": [], "userSvt": [], "userSvtCollection": [],
        "userGacha": [], "userQuest": [], "userDeck": [],
    }
    base = card_model(rep, {}, "year")
    base["year"] = 2026
    base["mode"] = "year"
    base["_saved_at"] = _ts(2026, 2)
    base["year_pools"] = [{
        "gid": 7001, "name": "2026 福袋", "kind": "福袋", "draws": 11,
        "cards": [{"svt_id": 402900, "name": "阿喀琉斯", "count": 1,
                   "src": "bag", "pool_id": 7001, "from": "coll"}],
    }]
    rb = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "detail_available": True, "years": {}, "supplement": [],
        "servants": {}, "totals": {},
    }
    meta = {
        "snapshots": {"2026": {"100100": 1, "402900": 1, "1000300": 1}},
        "usv_raw": {"100100": {"createdAt": _ts(2025, 6)},
                    "402900": {"createdAt": _ts(2026, 1)},
                    "1000300": {"createdAt": _ts(2026, 1)}},
        "sync": {"nums": {"7001": 11, "7002": 100, "7003": 100,
                          "7004": 100}},
    }
    hm = year_rebuild.history_model(base, rb, 2026, meta=meta)
    bags = [c for g in hm["year_pools"] if g.get("kind") == "福袋"
            for c in g.get("cards") or []]
    if hm.get("_probability_required_unmet") is not None:
        # 概率引擎把首次获得时间当硬约束：本样本只有一张阿尔托莉雅，
        # 若强行塞进 2026 福袋会与 2025 首次获得冲突，必须显式报告缺口。
        assert hm["_probability_required_unmet"]
        assert all(int(c["svt_id"]) == 100100 for c in bags)
    else:
        assert bags and all(int(c["svt_id"]) == 100100 for c in bags)
    assert hm["_target_total"] == hm["_allocated_total"] == 3
    assert not any(g.get("kind") == "未知" for g in hm["year_pools"])

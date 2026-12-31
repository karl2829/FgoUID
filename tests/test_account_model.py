# -*- coding: utf-8 -*-
"""账号模型冒烟：最小 rep 也要能算出来（抓 UnboundLocalError 这类崩）。"""
from core.account_card import card_model


def _rep(**kw):
    base = {"userGame": [{"userId": 1, "name": "测试", "lv": 1}], "userItem": [],
            "userSvt": [], "userSvtCollection": [], "userGacha": [], "userQuest": [],
            "userDeck": []}
    base.update(kw)
    return base


def test_minimal_rep_does_not_crash():
    m = card_model(_rep(), {}, "year")
    assert m["draws"] == 0
    assert m["five_owned"] == 0


def test_stale_grand_records_are_skipped_and_keep_nine_seats():
    """撤下冠位后游戏残留的 svtId=0/无效空壳不能变成第 10 张问号卡。"""
    from core.grand_view import GRAND_SLOTS

    rep = _rep(userSvtGrand=[
        {"svtId": 0, "lv": 0, "treasureDeviceLv": 0, "skillLvs": []},
        {"svtId": -1, "lv": 0, "treasureDeviceLv": 0},
    ])
    m = card_model(rep, {}, "year")
    assert len(m["grand"]) == 9
    assert [g["slot"] for g in m["grand"]] == list(GRAND_SLOTS)
    assert all(g.get("empty") for g in m["grand"])
    assert all("cls" not in g or not g.get("cls") for g in m["grand"])


def test_account_card_rate_uses_unified_tier_color():
    from core.account_card import card_html, card_model
    from core.rating import style as rating_style

    m = card_model(_rep(), {}, "year")
    html = card_html(m)
    # 年卡的数据汇总用当年口径；空档也为 0.00%，仍走统一评级样式。
    assert f'<p class="verdict-line" style="{rating_style(0)}">' in html
    assert '<span class="tier-name">' in html and '<br>' in html
    assert '<span class="rate-num">' in html
    assert 'class="rate-num" style="' not in html


def test_grail_drops_goes_into_base_and_note():
    items = [{"itemId": 7998, "num": 15}, {"itemId": 7999, "num": 3}]
    m = card_model(_rep(userItem=items), {}, "year")
    assert m["base"]["drops"] == 15
    assert m["res_pct"]["圣杯"]["note"] == "圣杯之滴 15 个（可合 2 杯）"


def test_grail_drops_below_seven_has_no_cup_hint():
    items = [{"itemId": 7998, "num": 6}]
    m = card_model(_rep(userItem=items), {}, "year")
    assert m["res_pct"]["圣杯"]["note"] == "圣杯之滴 6 个"


def _ts(y, m, d=15):
    import time

    return int(time.mktime((y, m, d, 12, 0, 0, 0, 0, -1)))


def test_monthly_five_ignores_non_five_star():
    """四星不参与五星统计。"""
    rep = _rep(userSvt=[{"svtId": 1000100, "createdAt": _ts(2026, 5)}])   # Passionlip 4★
    m = card_model(rep, {}, "year")
    assert m["monthly_five"] == {}


def test_last_five_survives_duplicate_timestamps():
    """同一秒有多条记录时不能崩（曾因 sorted((ts, dict)) 抛 TypeError）。"""
    from core.account_card import card_model

    rep = _rep()
    hist = {"1": [
        {"giftType": 2, "objectId": 900, "createdAt": 1700000000},
        {"giftType": 2, "objectId": 901, "createdAt": 1700000000},
    ]}
    m = card_model(rep, hist, "year")
    assert m.get("last_five") == {}          # 没有五星，但不应该报错


def test_no_empty_img_src_when_no_push_servant():
    """没有中意从者时不能出现 <img src="">，改用御主头像兜底（pytakumi 会直接报错）。"""
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m.pop("push", None)                      # 新号没有 push
    html = card_html(m)
    assert 'src=""' not in html
    assert "master_face_equip00001.png" in html
    assert '<div class="noimg"></div>' not in html


def test_first_obtain_uses_earliest_copy():
    """同一从者多行 userSvt（满宝后多出的副本）时，首次获取取最早那条。"""
    from core.account_card import card_model

    rep = _rep()
    sid = int(rep["userSvt"][0]["svtId"]) if rep.get("userSvt") else 0
    if not sid:
        return
    rep["userSvt"] = [
        {"svtId": sid, "createdAt": 1700000000, "treasureDeviceLv1": 5},
        {"svtId": sid, "createdAt": 1600000000, "treasureDeviceLv1": 1},   # 更早的一只
    ]
    m = card_model(rep, {}, "year")
    g = next(x for x in m["grid"] if int(x["svt_id"]) == sid)
    assert int(g["ts"]) == 1600000000


def test_year_card_shows_incomplete_warning():
    """断档标记要出现在年记录卡上，提醒统计不准确。"""
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["_incomplete"] = True
    m["_gap_days"] = 90
    html = card_html(m)
    assert "抽卡记录不完整" in html and "90 天" in html


def test_old_servant_extra_copy_without_prev_snapshot_counts_one(monkeypatch):
    """无上年快照时，满宝后的新副本不能按「当前累计 - 1」把历史副本算进本年。"""
    from core import game_year
    monkeypatch.setattr(game_year, "current_year", lambda *a, **k: 2026)
    sid = 104200  # 狄俄斯库里
    rep = _rep(
        userSvt=[
            {"svtId": sid, "createdAt": _ts(2021, 4, 9), "treasureDeviceLv1": 5},
            {"svtId": sid, "createdAt": _ts(2026, 7, 29), "treasureDeviceLv1": 1},
        ],
        userSvtCollection=[{"svtId": sid, "totalGetNum": 6, "getNum": 6,
                            "treasureDeviceLv1": 5}],
    )
    m = card_model(rep, {}, "year", year=2026)
    row = next((g for g in m["grid_year"] if int(g["svt_id"]) == sid), None)
    assert row is not None and int(row["count"]) == 1


def test_historical_first_acquire_uses_year_end_snapshot(monkeypatch):
    """复建历史年度：首次获得数量用年末快照，不能拿后来副本的当前累计。"""
    from core import game_year
    monkeypatch.setattr(game_year, "current_year", lambda *a, **k: 2027)
    sid = 704700  # 阿尔托莉雅·卡斯特，期间限定
    rep = _rep(
        userSvt=[
            {"svtId": sid, "createdAt": _ts(2026, 6, 19), "treasureDeviceLv1": 1},
            {"svtId": sid, "createdAt": _ts(2026, 12, 29), "treasureDeviceLv1": 1},
        ],
        userSvtCollection=[{"svtId": sid, "totalGetNum": 2, "getNum": 2,
                            "treasureDeviceLv1": 1}],
    )
    snaps = {"2026": {str(sid): 1}, "2027": {str(sid): 2}}
    m = card_model(rep, {}, "year", snapshots=snaps, year=2026)
    row = next((g for g in m["grid_year"] if int(g["svt_id"]) == sid), None)
    assert row is not None and int(row["count"]) == 1


def test_current_year_gain_uses_existing_copy_as_baseline(monkeypatch):
    """上年快照漏记已持有从者时，也要至少按 1 只既有副本作为本年新增基线。"""
    from core import game_year
    monkeypatch.setattr(game_year, "current_year", lambda *a, **k: 2027)
    sid = 404300  # 太公望，常驻
    rep = _rep(
        userSvt=[{"svtId": sid, "createdAt": _ts(2025, 10, 3), "treasureDeviceLv1": 3}],
        userSvtCollection=[{"svtId": sid, "totalGetNum": 3, "getNum": 2,
                            "treasureDeviceLv1": 3}],
    )
    hist = {"0": [{"giftType": 1, "objectId": sid, "createdAt": _ts(2027, 1, 15)}]}
    snaps = {"2026": {str(sid): 0}, "2027": {str(sid): 3}}
    m = card_model(rep, hist, "year", snapshots=snaps, year=2027)
    row = next((g for g in m["grid_year"] if int(g["svt_id"]) == sid), None)
    assert row is not None and int(row["count"]) == 2


def test_grid_uses_user_svt_time_not_collection_release_day():
    """全部记录的日期用玩家实际获得时间，不能用图鉴 createdAt（实装日）。"""
    from core.account_card import card_model

    sid = 605100                      # 河上彦斋
    release = _ts(2026, 9, 24)        # 图鉴登记/实装日
    got = _ts(2026, 10, 20)           # 玩家实际抽到
    rep = _rep(
        userSvt=[{"svtId": sid, "createdAt": got, "treasureDeviceLv1": 1}],
        userSvtCollection=[{"svtId": sid, "createdAt": release,
                            "totalGetNum": 1, "getNum": 1}],
    )
    m = card_model(rep, {}, "year")
    g = next(x for x in m["grid"] if int(x["svt_id"]) == sid)
    assert g["ts"] == got


def test_build_all_sorts_by_player_first_obtain_desc():
    """全部记录按玩家首次获得时间倒序，最新获得的排最前。"""
    from core.account_card import build_all, card_model

    old_sid, new_sid = 100100, 605100       # 阿尔托莉雅 / 河上彦斋
    old_ts, new_ts = _ts(2017, 1, 19), _ts(2026, 10, 20)
    rep = _rep(
        userSvt=[{"svtId": old_sid, "createdAt": old_ts, "treasureDeviceLv1": 1},
                 {"svtId": new_sid, "createdAt": new_ts, "treasureDeviceLv1": 1}],
        userSvtCollection=[
            {"svtId": old_sid, "createdAt": _ts(2016, 10, 15), "totalGetNum": 1},
            {"svtId": new_sid, "createdAt": _ts(2026, 9, 24), "totalGetNum": 1},
        ],
    )
    m = build_all(card_model(rep, {}, "year"), {}, {})
    ids = [int(g["svt_id"]) for g in m["grid_year"]]
    assert ids.index(new_sid) < ids.index(old_sid)
    assert int(m["grid_year"][0]["ts"]) == new_ts


def test_refresh_first_obtain_uses_usv_and_clears_missing():
    """老档案自愈：userSvt 覆盖旧时间；没记录的置 0，不再拿实装日冒充。"""
    from core.account_card import refresh_first_obtain

    model = {"grid": [{"svt_id": 605100, "ts": _ts(2026, 9, 24)},
                      {"svt_id": 100100, "ts": _ts(2016, 10, 15)}]}
    refresh_first_obtain(model, {"605100": {"createdAt": _ts(2026, 10, 20)}})
    assert int(model["grid"][0]["ts"]) == _ts(2026, 10, 20)
    assert int(model["grid"][1]["ts"]) == 0


def test_refresh_sources_special_pool_uses_available_list():
    """年度记录：特殊池 kind=特殊，池内可获得算 UP、其他算歪。"""
    from core.account_card import refresh_sources

    model = {
        "year_pools": [{
            "gid": 5003386, "kind": "限定",
            "cards": [
                {"svt_id": 202000, "src": "off", "count": 1, "pool_id": 5003386},
                {"svt_id": 100100, "src": "off", "count": 1, "pool_id": 5003386},
            ],
        }],
        "year_stat": {},
    }
    refresh_sources(model)
    pool = model["year_pools"][0]
    assert pool["kind"] == "特殊"
    assert {c["svt_id"]: c["src"] for c in pool["cards"]} == {
        202000: "up", 100100: "off"}
    assert model["year_stat"]["up"] == 1 and model["year_stat"]["off"] == 1
    assert model["year_stat"]["rate"] == 50.0


def test_card_model_no_longer_builds_quest_top():
    """通关一览已迁移到「我的通关」独立指令，档案模型不再计算 quest_top。"""
    m = card_model(_rep(userQuest=[{"questId": 93000001, "clearNum": 11}]),
                   {}, "year")
    assert "quest_top" not in m


def test_year_card_uses_year_summary_and_draw_summary_sections():
    """年卡：总记录→数据汇总（当年数据），2027记录→抽卡总结；本年小结并入汇总。"""
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2027
    m["monthly_draws"] = {"2027-01": 628}
    m["year_pool_draws"] = [
        {"kind": "限定", "draws": 606},
        {"kind": "福袋", "draws": 22},
    ]
    m["year_stat"] = {"total": 9, "up": 5, "off": 1, "bag": 3,
                      "self": 0, "bag_times": 2, "rate": 83.3}
    m["year_mine"] = 4
    m["year_all"] = 20
    m["grid_year"] = [{"svt_id": i, "from": "coll", "count": 1}
                      for i in range(1, 5)]
    m["last_five"] = {"days": 1, "after": 2}
    html = card_html(m)
    assert "数据汇总" in html and "SUMMARY" in html
    assert "五星统计" in html
    assert '<div class="t">总记录</div>' not in html
    assert '<div class="n">ALL TIME</div>' not in html
    assert "本年小结" not in html
    # 6 / (628 - 22 + 2) = 0.9868% → 0.99%；平均 608 / 6 = 101.3
    assert "0.99" in html and "101.3" in html
    assert "新增图鉴" in html and "自选 / 赠送" in html
    assert '新增图鉴</span><span class="dots"></span><span class="v">4<s>骑</s>' in html
    assert "福袋产出" not in html
    assert "实验性功能，数据不一定准确" in html
    assert "今年图鉴 4/20" in html
    assert "最近出金" not in html and "之后约" not in html
    assert "628" in html


def test_year_first_collection_includes_old_servants():
    from core.account_card import _year_first_collection

    m = {
        "grid_year": [
            {"svt_id": 1, "from": "coll"},
            {"svt_id": 2, "from": "svt"},
            {"svt_id": 3, "from": "coll"},
        ],
        "year_pools": [{"cards": [
            {"svt_id": 4, "from": "coll"},
            {"svt_id": 1, "from": "coll"},
            {"svt_id": 5, "from": "hist"},
        ]}],
    }
    # 首次获得不限当年新实装；同一从者只算一次。
    assert _year_first_collection(m) == 3


def test_all_record_card_keeps_total_record_section():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "all")
    html = card_html(m)
    assert '<div class="t">总记录</div>' in html
    assert '<div class="n">ALL TIME</div>' in html
    assert '<div class="t">数据汇总</div>' not in html
    assert '<div class="t">抽卡总结</div>' not in html

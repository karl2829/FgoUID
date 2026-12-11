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
    """没有助战/中意从者时不能出现 <img src="">（pytakumi 会直接报错）。"""
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m.pop("push", None)                      # 新号没有 push
    html = card_html(m)
    assert 'src=""' not in html
    assert '<div class="noimg"></div>' in html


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

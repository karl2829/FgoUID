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


def test_monthly_five_counts_old_servants_obtained_later():
    """2026 年抽到的老从者也要算进 2026（之前按首次获得算，全跑到旧年份去了）。"""
    rep = _rep(userSvt=[
        {"svtId": 100100, "createdAt": _ts(2026, 10)},   # 老从者，2026 才抽到
        {"svtId": 2800100, "createdAt": _ts(2026, 8)},   # 新从者
        {"svtId": 100100, "createdAt": _ts(2026, 10)},   # 同月重复
    ])
    m = card_model(rep, {}, "year")
    mf = m["monthly_five"]
    assert mf["2026-10"] == [1, 2]      # 1 个不重复 + 2 次获得
    assert mf["2026-08"] == [1, 1]


def test_monthly_five_ignores_non_five_star():
    """四星不参与五星统计。"""
    rep = _rep(userSvt=[{"svtId": 1000100, "createdAt": _ts(2026, 5)}])   # Passionlip 4★
    m = card_model(rep, {}, "year")
    assert m["monthly_five"] == {}

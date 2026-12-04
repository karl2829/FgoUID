# -*- coding: utf-8 -*-
"""福袋归属纠错：一个福袋（11 抽 = 一次购买）不可能在不同日期出两只五星。"""
from __future__ import annotations

from datetime import datetime

from core.account_card import fix_bag_attribution

FEB = int(datetime(2026, 2, 12, 14).timestamp())
JUL = int(datetime(2026, 7, 29, 14).timestamp())
FAR = 2145888000


def _gtype():
    return {
        59000003: {"name": "第2部通关应援福袋召唤", "gacha_type": "chargeStone",
                   "started_at": FEB, "ended_at": FAR},
        5003417: {"name": "10周年纪念福袋召唤额外职阶Ⅰ全体攻击宝具⑤",
                  "gacha_type": "chargeStone", "started_at": JUL, "ended_at": JUL + 86400 * 10},
        5003426: {"name": "Destiny Order召唤（七骑士）", "gacha_type": "chargeStone",
                  "started_at": JUL, "ended_at": JUL + 86400 * 10},
        5003427: {"name": "Destiny Order召唤（额外职阶）", "gacha_type": "chargeStone",
                  "started_at": JUL, "ended_at": JUL + 86400 * 10},
        5003387: {"name": "10周年纪念 Ｕ－奥尔加玛丽推荐召唤", "gacha_type": "stone",
                  "started_at": JUL, "ended_at": JUL + 86400 * 12},
    }


def _nums():
    return {59000003: 11, 5003417: 11, 5003426: 11, 5003427: 11, 5003387: 638}


def test_two_dates_in_one_bag_moves_the_extra():
    yg = [
        {"svt_id": 2500500, "name": "旅行者", "ts": FEB, "pool_id": 59000003, "src": "bag", "count": 1},
        {"svt_id": 2500400, "name": "琰女", "ts": JUL, "pool_id": 59000003, "src": "bag", "count": 1},
    ]
    svt = {2500400: {"servant_class": "alterEgo"}, 2500500: {"servant_class": "foreigner"}}
    out = fix_bag_attribution(yg, _gtype(), _nums(), {}, svt)
    by = {g["svt_id"]: g for g in out}
    assert by[2500500]["pool_id"] == 59000003          # 2 月那只留在原池
    assert by[2500400]["pool_id"] == 5003427           # 7 月那只挪到 Destiny Order（额外）
    assert by[2500400]["src"] == "bag"


def test_same_pull_double_ssr_is_kept():
    yg = [
        {"svt_id": 1, "ts": JUL, "pool_id": 5003426, "src": "bag", "count": 1},
        {"svt_id": 2, "ts": JUL, "pool_id": 5003426, "src": "bag", "count": 1},
    ]
    out = fix_bag_attribution(yg, _gtype(), _nums(), {}, {})
    assert all(g["pool_id"] == 5003426 for g in out)


def test_no_free_pool_marks_unknown():
    yg = [
        {"svt_id": 3, "ts": FEB, "pool_id": 59000003, "src": "bag", "count": 1},
        {"svt_id": 4, "ts": JUL, "pool_id": 59000003, "src": "bag", "count": 1},
    ]
    gtype = {59000003: _gtype()[59000003]}
    out = fix_bag_attribution(yg, gtype, {59000003: 11}, {}, {})
    moved = [g for g in out if g["svt_id"] == 4][0]
    assert moved["pool_id"] == 0 and moved["src"] == "unknown"


def test_full_pool_is_not_reused():
    yg = [
        {"svt_id": 10, "ts": JUL, "pool_id": 5003427, "src": "bag", "count": 1},
        {"svt_id": 11, "ts": FEB, "pool_id": 59000003, "src": "bag", "count": 1},
        {"svt_id": 12, "ts": JUL, "pool_id": 59000003, "src": "bag", "count": 1},
    ]
    svt = {12: {"servant_class": "alterEgo"}}
    out = fix_bag_attribution(yg, _gtype(), _nums(), {}, svt)
    moved = [g for g in out if g["svt_id"] == 12][0]
    assert moved["pool_id"] != 5003427                 # 5003427 已被占满

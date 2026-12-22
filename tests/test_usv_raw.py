# -*- coding: utf-8 -*-
"""``meta["usv_raw"]``：userSvt 多副本行合并的口径回归。

同一 ``svtId`` 在 ``userSvt`` 里可能有多行（满宝后的副本、另外培养的一只）。
合并后必须保留最早获取时间、累加宝具等级、并取最高等级，否则高等级副本
会被低等级副本覆盖（我的从者漏掉 120 级从者）。
"""
from __future__ import annotations

from core import servant_levels
from core.usv import merge_rows


def _rows(order):
    high = {"svtId": 100100, "lv": 120, "createdAt": 200, "treasureDeviceLv1": 1}
    low = {"svtId": 100100, "lv": 90, "createdAt": 100, "treasureDeviceLv1": 2}
    return [high, low] if order == "high-first" else [low, high]


def test_duplicate_rows_keep_highest_lv_both_orders():
    for order in ("high-first", "low-first"):
        merged = merge_rows(_rows(order))
        assert list(merged) == ["100100"]
        row = merged["100100"]
        assert row["lv"] == 120, order
        assert row["createdAt"] == 100, order
        assert row["treasureDeviceLv1"] == 3, order


def test_duplicate_120_is_not_lost_by_my_servants(monkeypatch):
    monkeypatch.setattr(
        servant_levels,
        "_servant_rows",
        lambda ids: {
            100100: {"svt_id": 100100, "name": "阿尔托莉雅", "cls": "saber",
                     "rarity": 5, "cno": 2},
        },
    )
    meta = {"usv_raw": merge_rows(_rows("high-first"))}
    model = servant_levels.build(meta)
    assert model["count_120"] == 1
    assert model["groups"][0]["label"] == "120 级"
    assert model["groups"][0]["items"][0]["lv"] == 120


def test_invalid_rows_are_skipped():
    merged = merge_rows([
        None,
        {"svtId": "bad", "lv": 120},
        {"svtId": 100100, "lv": 120, "createdAt": 1},
    ])
    assert list(merged) == ["100100"]
    assert merged["100100"]["lv"] == 120

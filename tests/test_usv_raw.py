# -*- coding: utf-8 -*-
"""``meta["usv_raw"]``：userSvt 多副本行合并的口径回归。

同一 ``svtId`` 在 ``userSvt`` 里可能有多行（满宝后的副本、另外培养的一只）。
合并后必须保留最早获取时间、累加宝具等级、并取最高等级，否则高等级副本
会被低等级副本覆盖（我的从者漏掉 120 级从者）；同时保留单只最高宝具等级
``np_max`` 与最高宝具副本的等级 ``np_lv``（年度从者展示用）。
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


def test_merge_keeps_highest_np_copy_and_its_lv():
    rows = [
        {"svtId": 2301100, "lv": 120, "createdAt": 100, "treasureDeviceLv1": 1},
        {"svtId": 2301100, "lv": 1, "createdAt": 200, "treasureDeviceLv1": 5},
    ]
    merged = merge_rows(rows)["2301100"]
    # 总持有/最高等级口径不变；年度从者取最高宝具副本的等级
    assert merged["treasureDeviceLv1"] == 6
    assert merged["lv"] == 120
    assert merged["np_max"] == 5
    assert merged["np_lv"] == 1
    # 同宝具等级时有多个副本，取其中等级最高的
    tie = merge_rows([
        {"svtId": 2301100, "lv": 1, "treasureDeviceLv1": 5},
        {"svtId": 2301100, "lv": 90, "treasureDeviceLv1": 5},
        {"svtId": 2301100, "lv": 120, "treasureDeviceLv1": 1},
    ])["2301100"]
    assert tie["np_max"] == 5 and tie["np_lv"] == 90 and tie["lv"] == 120


def test_invalid_rows_are_skipped():
    merged = merge_rows([
        None,
        {"svtId": "bad", "lv": 120},
        {"svtId": 100100, "lv": 120, "createdAt": 1},
    ])
    assert list(merged) == ["100100"]
    assert merged["100100"]["lv"] == 120

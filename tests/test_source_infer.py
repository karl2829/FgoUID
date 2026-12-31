# -*- coding: utf-8 -*-
"""缺失抽卡记录时的限定从者来源推断回归。"""
from __future__ import annotations

from core.account_card import refresh_inferred_sources


def _model():
    return {
        "year": 2026,
        "year_pools": [{
            "gid": 0, "kind": "未知", "name": "来源未确定", "draws": 0, "ts": 100,
            "cards": [{
                "svt_id": 100, "name": "限定A", "count": 1, "ts": 100,
                "src": "unknown", "pool_id": 0,
            }],
        }],
        "year_stat": {"total": 1, "up": 0, "off": 0, "bag": 0,
                      "self": 0, "unknown": 1, "draws": 0, "rate": 0.0},
    }


def _pool(gid, *, start=50, end=150, featured=(100,), kind="chargeStone"):
    return {"id": gid, "name": "10周年纪念福袋召唤", "gacha_type": kind,
            "started_at": start, "ended_at": end,
            "featured": "[" + ",".join(str(x) for x in featured) + "]",
            "available": "[]"}


def test_unique_active_bag_inferred_without_fake_draws():
    m = refresh_inferred_sources(_model(), [_pool(5003417)],
                                 {100: "期间限定"})
    card = m["year_pools"][0]["cards"][0]
    assert card["src"] == "bag" and card["pool_id"] == 5003417
    assert card["source_inferred"] is True
    assert m["year_pools"][0]["gid"] == 5003417
    assert m["year_pools"][0]["draws"] == 0     # 不伪造福袋抽数
    assert m["year_stat"]["bag"] == 1
    assert m["year_stat"]["unknown"] == 0
    assert m["year_stat"]["total"] == 1


def test_multiple_active_pools_are_not_guessed():
    m = refresh_inferred_sources(
        _model(), [_pool(1), _pool(2, kind="stone")], {100: "期间限定"})
    card = m["year_pools"][0]["cards"][0]
    assert card["src"] == "unknown" and card["pool_id"] == 0
    assert m["year_stat"]["unknown"] == 1 and m["year_stat"]["bag"] == 0


def test_multiple_active_pools_disambiguated_by_draw_record():
    m = refresh_inferred_sources(
        _model(), [_pool(5003416), _pool(5003417)], {100: "期间限定"},
        draws={5003417: 11})
    card = m["year_pools"][0]["cards"][0]
    assert card["src"] == "bag" and card["pool_id"] == 5003417
    assert card["source_evidence"].endswith("draw_record")


def test_multiple_drawn_pools_still_not_guessed():
    m = refresh_inferred_sources(
        _model(), [_pool(5003416), _pool(5003417)], {100: "期间限定"},
        draws={5003416: 11, 5003417: 11})
    assert m["year_pools"][0]["cards"][0]["src"] == "unknown"


def test_normal_servant_is_not_forced_to_bag():
    m = refresh_inferred_sources(_model(), [_pool(5003417)],
                                 {100: "圣晶石常驻"})
    assert m["year_pools"][0]["cards"][0]["src"] == "unknown"


def test_clearance_reward_is_gift_even_without_pool_rows():
    m = refresh_inferred_sources(_model(), [], {100: "通关报酬"})
    card = m["year_pools"][0]["cards"][0]
    assert card["src"] == "gift" and card["pool_id"] == 0
    assert card["source_evidence"] == "servant_category_gift"
    assert m["year_pools"][0]["kind"] == "赠送"
    assert m["year_stat"]["self"] == 1 and m["year_stat"]["unknown"] == 0


def test_destiny_order_uses_class_when_draw_record_exists():
    row = {"id": 5003427, "name": "Destiny Order召唤（额外职阶）",
           "gacha_type": "chargeStone", "started_at": 50, "ended_at": 150,
           "featured": "[]", "available": "[]"}
    m = refresh_inferred_sources(
        _model(), [row], {100: "期间限定"}, draws={5003427: 30},
        classes={100: "pretender"})
    card = m["year_pools"][0]["cards"][0]
    assert card["src"] == "bag" and card["pool_id"] == 5003427

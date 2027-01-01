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
    p = next(g for g in out["year_pools"] if g["gid"] == 1)
    assert [(c["name"], c["count"], c["src"]) for c in p["cards"]] == [
        ("甲", 5, "up")]
    assert any(g["name"] == "通关报酬" and g["kind"] == "赠送"
               for g in out["year_pools"])

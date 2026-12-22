# -*- coding: utf-8 -*-
"""卡池四类分类与特殊池来源判定。"""
from core.gacha_types import (KIND_BAG, KIND_LIMITED, KIND_NORMAL,
                              KIND_SPECIAL, classify_pool, is_story_pool,
                              source_for)


def test_pool_kinds_four_way():
    assert classify_pool("chargeStone", "福袋召唤", [], []) == KIND_BAG
    assert classify_pool("chargeStone", "Destiny Order召唤", [], []) == KIND_BAG
    assert classify_pool("stone", "剧情召唤", [], []) == KIND_NORMAL
    assert classify_pool("stone", "剧情召唤", [], []) == KIND_NORMAL
    assert classify_pool("stone", "简中版10周年专属PV纪念召唤", [], [100]) == KIND_SPECIAL
    assert classify_pool("stone", "推荐召唤", [100], []) == KIND_LIMITED
    # 限定看是否限时/有 UP，不看 UP 从者获取属性；常驻从者 UP 仍是限定
    assert classify_pool("stone", "下总国推荐召唤 2", [100], []) == KIND_LIMITED


def test_story_pool_chain_not_limited_by_short_segment():
    assert is_story_pool("剧情召唤")
    assert is_story_pool("亚种3up后剧情池（通关1章后）")
    assert not is_story_pool("下总国推荐召唤 2")
    assert not is_story_pool("剧情限定从者推荐召唤")


def test_special_pool_source_uses_available_not_featured():
    assert source_for(KIND_SPECIAL, set(), {100}, 100) == "up"
    assert source_for(KIND_SPECIAL, set(), {100}, 101) == "off"
    assert source_for(KIND_LIMITED, {100}, set(), 100) == "up"
    assert source_for(KIND_LIMITED, {100}, set(), 101) == "off"
    assert source_for(KIND_LIMITED, set(), set(), 101) == "unknown"
    assert source_for(KIND_NORMAL, set(), set(), 101) == "normal"
    assert source_for(KIND_BAG, set(), set(), 101) == "bag"

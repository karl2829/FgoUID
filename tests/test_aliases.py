# -*- coding: utf-8 -*-
"""自定义别名库：加/删/重名冲突/保留字。"""
from core import aliases


def test_add_then_find(tmp_data):
    assert aliases.add("u:1", "棉被王", "servant", "900900", "阿尔托莉雅") == "ok"
    hit = aliases.find("u:1", "棉被王")
    assert hit and hit["id"] == "900900"


def test_duplicate_same_target(tmp_data):
    aliases.add("u:1", "蛾子王", "servant", "2800100", "奥伯龙")
    assert aliases.add("u:1", "蛾子王", "servant", "2800100", "奥伯龙") == "exists"


def test_conflict_different_target(tmp_data):
    aliases.add("u:1", "老婆二号", "servant", "100100", "阿尔托莉雅")
    assert aliases.add("u:1", "老婆二号", "servant", "100200", "阿尔托莉雅Alter") == "conflict"


def test_reserved_word_rejected(tmp_data):
    assert aliases.add("u:1", "帮助", "servant", "100100", "阿尔托莉雅") == "reserved"


def test_too_long_rejected(tmp_data):
    assert aliases.add("u:1", "长" * 40, "servant", "100100", "阿尔托莉雅") == "bad"


def test_remove(tmp_data):
    aliases.add("u:1", "临时叫法", "servant", "100100", "阿尔托莉雅")
    removed = aliases.remove("u:1", "临时叫法")
    assert removed and removed["alias"] == "临时叫法"
    assert aliases.remove("u:1", "临时叫法") is None


def test_list_and_stats(tmp_data):
    aliases.add("u:1", "甲", "servant", "100100", "A")
    aliases.add("u:1", "乙", "ce", "9400340", "B")
    items = aliases.list_of("u:1")
    assert len(items) == 2
    total, covered = aliases.stats()      # (别名条数, 覆盖条目数)
    assert total == 2 and covered == 2

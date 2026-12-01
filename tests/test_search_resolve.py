# -*- coding: utf-8 -*-
"""统一检索：内置别名、自定义别名、图鉴编号。"""
from core import aliases, search


def test_resolve_builtin_alias_to_servant():
    hits = search.resolve("C呆", "u:1")
    assert hits and hits[0][0] == "servant"
    assert "卡斯特" in hits[0][1][0]["name"]


def test_resolve_ce_alias():
    hits = search.resolve("宝石翁", "u:1")
    assert hits and hits[0][0] == "ce"
    assert hits[0][1][0]["name"] == "万华镜"


def test_resolve_custom_alias(tmp_data):
    aliases.add("u:1", "我的叫法", "servant", "100100", "阿尔托莉雅")
    hits = search.resolve("我的叫法", "u:1")
    assert hits and str(hits[0][1][0]["id"]) == "100100"


def test_resolve_cno():
    hits = search.resolve("2", "u:1")
    assert hits and hits[0][1][0]["name"].startswith("阿尔托莉雅")


def test_resolve_miss():
    assert search.resolve("绝对不存在的词xyz", "u:1") == []

# -*- coding: utf-8 -*-
"""我的从者：百级分组、排序、上限与缺失。"""
from __future__ import annotations

from core import servant_levels as sl


def _fake_info(ids):
    data = {
        1: ("阿尔托莉雅", "saber", 5, 1),
        2: ("摩根", "berserker", 5, 2),
        3: ("吉尔伽美什", "archer", 5, 3),
        4: ("玛修", "shielder", 4, 4),
        5: ("低等级", "caster", 3, 5),
        6: ("零级", "lancer", 3, 6),
    }
    return {
        int(i): {"svt_id": int(i), "name": data[int(i)][0], "cls": data[int(i)][1],
                 "rarity": data[int(i)][2], "cno": data[int(i)][3]}
        for i in ids if int(i) in data
    }


def _meta(levels):
    return {"usv_raw": {str(k): {"lv": v} for k, v in levels.items()}}


def test_groups_and_order(monkeypatch):
    monkeypatch.setattr(sl, "_servant_rows", _fake_info)
    model = sl.build(_meta({1: 120, 2: 119, 3: 105, 4: 100, 5: 99, 6: 0}), saved_at=123)
    assert [g["label"] for g in model["groups"]] == ["120 级", "101–119 级", "100 级"]
    assert model["count_120"] == 1
    assert model["count_101_119"] == 2
    assert model["count_100"] == 1
    assert model["total"] == 4
    assert model["shown"] == 4
    assert model["max_level"] == 120
    assert model["saved_at"] == 123
    assert [x["name"] for x in model["groups"][1]["items"]] == ["摩根", "吉尔伽美什"]


def test_same_level_sorted_by_class(monkeypatch):
    def info(ids):
        return {
            1: {"svt_id": 1, "name": "弓", "cls": "archer", "rarity": 5, "cno": 1},
            2: {"svt_id": 2, "name": "剑", "cls": "saber", "rarity": 5, "cno": 2},
        }
    monkeypatch.setattr(sl, "_servant_rows", info)
    model = sl.build(_meta({1: 120, 2: 120}))
    assert [x["name"] for x in model["groups"][0]["items"]] == ["剑", "弓"]


def test_duplicate_and_clamp(monkeypatch):
    monkeypatch.setattr(sl, "_servant_rows", _fake_info)
    model = sl.build(_meta({"1": 110, "01": 120, "3": 999}))
    items = {x["svt_id"]: x for x in model["groups"][0]["items"]}
    assert items[1]["lv"] == 120
    assert items[3]["lv"] == 120
    assert model["unmatched"] == 0


def test_unknown_id_counted(monkeypatch):
    monkeypatch.setattr(sl, "_servant_rows", _fake_info)
    model = sl.build(_meta({999: 120, 1: 120}))
    assert model["total"] == 1
    assert model["unmatched"] == 1


def test_cap_100(monkeypatch):
    def info(ids):
        return {int(i): {"svt_id": int(i), "name": f"S{i}", "cls": "saber",
                         "rarity": 5, "cno": int(i)} for i in ids}
    monkeypatch.setattr(sl, "_servant_rows", info)
    model = sl.build(_meta({i: 100 for i in range(1, 106)}))
    assert model["total"] == 105
    assert model["shown"] == 100
    assert model["capped"] is True
    assert sum(len(g["items"]) for g in model["groups"]) == 100


def test_missing_and_empty(monkeypatch):
    assert sl.build({})["missing"] is True
    monkeypatch.setattr(sl, "_servant_rows", _fake_info)
    empty = sl.build({"usv_raw": {}})
    assert empty["missing"] is False
    assert empty["groups"] == []
    assert sl.text(empty) == "还没有 100 级及以上的从者。"

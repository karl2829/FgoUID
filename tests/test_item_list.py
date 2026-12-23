# -*- coding: utf-8 -*-
"""我的道具：快照提取、货币合并、分类与文字降级。"""
from __future__ import annotations

from core import item_list


def _table():
    return {
        1: {"name": "量子", "name_jp": "QP", "type": "qp",
            "icon": "https://static.atlasacademy.io/CN/Items/5.png"},
        2: {"name": "圣晶石", "name_jp": "聖晶石", "type": "stone",
            "icon": "https://static.atlasacademy.io/CN/Items/6.png"},
        6: {"name": "圣晶石", "name_jp": "聖晶石", "type": "chargeStone",
            "icon": "https://static.atlasacademy.io/CN/Items/6.png"},
        3: {"name": "魔力棱镜", "name_jp": "マナプリズム", "type": "mana",
            "icon": "https://static.atlasacademy.io/CN/Items/7.png"},
        18: {"name": "稀有魔力棱镜", "name_jp": "レアプリズム", "type": "rarePri",
             "icon": "https://static.atlasacademy.io/CN/Items/18.png"},
        46: {"name": "纯净棱镜", "name_jp": "ピュアプリズム", "type": "purePri",
             "icon": "https://static.atlasacademy.io/CN/Items/46.png"},
        100: {"name": "", "name_jp": "日文名", "type": "mysteryType", "icon": ""},
    }


def test_extract_items_raw_only_positive_and_max_duplicate():
    rep = {"userItem": [
        {"itemId": "3", "num": "10"},
        {"itemId": 3, "num": 4},
        {"itemId": 46, "num": 7},
        {"itemId": 2, "num": 0},
        {"itemId": 5, "num": -2},
        {"itemId": "bad", "num": 4},
        {"itemId": 18},
    ]}
    assert item_list.extract_items_raw(rep) == {"3": 10, "46": 7}


def test_extract_items_raw_handles_missing_rep():
    assert item_list.extract_items_raw({}) == {}
    assert item_list.extract_items_raw(None) == {}


def test_missing_items_raw_is_flagged():
    m = item_list.build({}, {})
    assert m["missing"] is True
    assert "道具数据还没同步" in item_list.text(m)


def test_merge_virtual_currencies_override_and_keep_unknown(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    meta = {"items_raw": {"2": 5, "46": 12, "9999": 3}}
    profile = {"base": {"qp": 1000, "free_stone": 7, "charge_stone": 0,
                        "mana": 200, "rare_pri": 4}}
    m = item_list.build(meta, profile, saved_at=123, owner={"name": "测试", "uid": "1"})
    assert m["missing"] is False
    flat = {it["id"]: it for g in m["groups"] for it in g["items"]}
    assert set(flat) == {1, 2, 3, 18, 46, 9999}
    assert flat[1]["num"] == 1000 and flat[1]["name"] == "量子"
    assert flat[2]["num"] == 7 and flat[2]["name"] == "圣晶石（免费）"
    assert flat[3]["num"] == 200
    assert flat[18]["num"] == 4
    assert flat[46]["num"] == 12
    assert flat[9999]["name"] == "未收录道具 #9999"
    labels = [g["label"] for g in m["groups"]]
    assert labels == ["货币与资源", "未收录"]
    assert flat[46]["icon"].startswith("item_46_")


def test_jp_name_fallback_unknown_type_and_unmapped_type_label(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    m = item_list.build({"items_raw": {"100": 2}}, {})
    item = m["groups"][0]["items"][0]
    assert item["name"] == "日文名"
    assert m["groups"][0]["label"] == "mysteryType"
    assert m["groups"][0]["key"] == "raw:mysteryType"


def test_empty_positive_items(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    m = item_list.build({"items_raw": {}}, {})
    assert m["missing"] is False
    assert m["groups"] == [] and m["count"] == 0 and m["categories"] == 0
    assert item_list.text(m) == "当前没有数量大于 0 的道具。"


def test_text_lists_all_items_by_group(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    profile = {"base": {"free_stone": 1122, "charge_stone": 32, "qp": 7309503192}}
    m = item_list.build({"items_raw": {"46": 1646, "100": 2}}, profile,
                        saved_at=1, owner={"name": "测试", "uid": "1"})
    txt = item_list.text(m)
    assert "我的道具" in txt and "2 类 · 5 种" in txt
    assert "【货币与资源】4 种" in txt
    assert "圣晶石（免费） ×1,122" in txt
    assert "圣晶石（付费） ×32" in txt
    assert "量子 ×7,309,503,192" in txt
    assert "纯净棱镜 ×1,646" in txt and "日文名 ×2" in txt

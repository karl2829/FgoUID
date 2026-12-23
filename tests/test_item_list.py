# -*- coding: utf-8 -*-
"""我的道具：快照提取、货币合并、分组/优先排序与文字降级。"""
from __future__ import annotations

from core import item_list


def _table():
    return {
        1: {"name": "量子", "name_jp": "QP", "type": "qp",
            "icon": "https://static.atlasacademy.io/CN/Items/5.png", "background": "zero"},
        2: {"name": "圣晶石", "name_jp": "聖晶石", "type": "stone",
            "icon": "https://static.atlasacademy.io/CN/Items/6.png", "background": "gold"},
        3: {"name": "魔力棱镜", "name_jp": "マナプリズム", "type": "mana",
            "icon": "https://static.atlasacademy.io/CN/Items/7.png", "background": "silver"},
        6: {"name": "圣晶石", "name_jp": "聖晶石", "type": "chargeStone",
            "icon": "https://static.atlasacademy.io/CN/Items/6.png", "background": "gold"},
        11: {"name": "圣晶片", "name_jp": "聖晶片", "type": "stoneFragments",
             "icon": "https://static.atlasacademy.io/CN/Items/11.png", "background": "silver"},
        16: {"name": "圣晶片", "name_jp": "聖晶片", "type": "stoneFragments",
             "icon": "https://static.atlasacademy.io/CN/Items/16.png", "background": "silver"},
        18: {"name": "稀有魔力棱镜", "name_jp": "レアプリズム", "type": "rarePri",
             "icon": "https://static.atlasacademy.io/CN/Items/18.png", "background": "gold"},
        46: {"name": "纯净棱镜", "name_jp": "ピュアプリズム", "type": "purePri",
             "icon": "https://static.atlasacademy.io/CN/Items/46.png", "background": "silver"},
        100: {"name": "黄金果实", "name_jp": "黄金果実", "type": "apRecover",
              "icon": "", "background": "gold"},
        88888: {"name": "", "name_jp": "日文名", "type": "mysteryType", "icon": "",
                "background": "zero"},
        101: {"name": "白银果实", "name_jp": "白銀果実", "type": "apRecover",
              "icon": "", "background": "silver"},
        102: {"name": "赤铜果实", "name_jp": "赤銅果実", "type": "apAdd",
              "icon": "", "background": "bronze"},
        104: {"name": "青铜果实", "name_jp": "青銅果実", "type": "apAdd",
              "icon": "", "background": "silver"},
        1000: {"name": "迦勒底梦火", "name_jp": "カルデアの夢火", "type": "skillLvUp",
               "icon": "", "background": "gold"},
        2000: {"name": "兽之足迹", "name_jp": "獣の足跡", "type": "commandCardPrmUp",
               "icon": "", "background": "gold"},
        2101: {"name": "兽之足迹〔剑士〕", "name_jp": "獣の足跡〔セイバー〕",
               "type": "commandCardPrmUp", "icon": "", "background": "gold"},
        4001: {"name": "呼符", "name_jp": "呼符", "type": "gachaTicket",
               "icon": "https://static.atlasacademy.io/CN/Items/4001.png", "background": "gold"},
        6501: {"name": "凤凰羽毛", "name_jp": "鳳凰の羽根", "type": "skillLvUp",
               "icon": "", "background": "silver"},
        6502: {"name": "世界树之种", "name_jp": "世界樹の種", "type": "skillLvUp",
               "icon": "", "background": "gold"},
        6505: {"name": "虚影之尘", "name_jp": "虚影の塵", "type": "skillLvUp",
               "icon": "", "background": "bronze"},
        6999: {"name": "传承结晶", "name_jp": "伝承結晶", "type": "skillLvUp",
               "icon": "", "background": "gold"},
        7998: {"name": "圣杯之滴", "name_jp": "聖杯の雫", "type": "tdLvUp",
               "icon": "", "background": "gold"},
        7999: {"name": "圣杯", "name_jp": "聖杯", "type": "tdLvUp",
               "icon": "", "background": "gold"},
        10000: {"name": "11月交换券(2018)", "name_jp": "11月交換券",
                "type": "itemSelect", "icon": "", "background": "gold"},
        10010001: {"name": "从者币", "name_jp": "サーヴァントコイン", "type": "svtCoin",
                   "icon": "", "background": "silver"},
        94004506: {"name": "迅犬豆", "name_jp": "迅犬豆", "type": "boostItem",
                   "icon": "", "background": "gold"},
        94054401: {"name": "灵脉石", "name_jp": "霊脈石", "type": "continueItem",
                   "icon": "", "background": "gold"},
        94065901: {"name": "占星茶壶", "name_jp": "占星茶壺", "type": "friendshipUpItem",
                   "icon": "", "background": "silver"},
        9305420: {"name": "完美的新年", "name_jp": "完璧なお正月", "type": "eventItem",
                  "icon": "", "background": "gold"},
        94137703: {"name": "纯净棱镜兑换库存重置券", "name_jp": "ピュアプリズム交換在庫リセット券",
                   "type": "purePriShopReset", "icon": "", "background": "gold"},
    }


def _flat(model):
    return {it["id"]: it for g in model["groups"] for it in g["items"]}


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


def test_merge_virtual_currencies_override_and_hide_uncollected(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    meta = {"items_raw": {"2": 5, "46": 12, "9999": 3}}
    profile = {"base": {"qp": 1000, "free_stone": 7, "charge_stone": 0,
                        "mana": 200, "rare_pri": 4}}
    m = item_list.build(meta, profile, saved_at=123, owner={"name": "测试", "uid": "1"})
    assert m["missing"] is False
    flat = _flat(m)
    assert set(flat) == {1, 2, 3, 18, 46}
    assert flat[1]["num"] == 1000 and flat[1]["name"] == "量子"
    assert flat[2]["num"] == 7 and flat[2]["name"] == "圣晶石（免费）"
    assert flat[3]["num"] == 200
    assert flat[18]["num"] == 4
    assert flat[46]["num"] == 12
    assert flat[46]["icon"].startswith("item_46_")
    assert [g["label"] for g in m["groups"]] == ["货币与资源"]


def test_hidden_groups_and_unknown_types_are_not_displayed(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    meta = {"items_raw": {"88888": 2, "10010001": 5, "9305420": 3, "9999": 4}}
    m = item_list.build(meta, {})
    assert m["missing"] is False
    assert m["groups"] == [] and m["count"] == 0 and m["categories"] == 0
    assert item_list.text(m) == "当前没有数量大于 0 的道具。"


def test_group_order_currency_consumable_exchange_material(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    profile = {"base": {"free_stone": 1}}
    meta = {"items_raw": {
        "7999": 1, "100": 1, "10000": 1, "46": 1, "10010001": 9, "9305420": 9, "9999": 9,
    }}
    m = item_list.build(meta, profile)
    assert [g["label"] for g in m["groups"]] == [
        "货币与资源", "消耗品", "兑换与选择券", "强化素材",
    ]
    assert "从者硬币" not in [g["label"] for g in m["groups"]]
    assert "活动与道具" not in [g["label"] for g in m["groups"]]
    assert "未收录" not in [g["label"] for g in m["groups"]]


def test_currency_priority(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    meta = {"items_raw": {
        "1": 1, "2": 1, "3": 1, "6": 1, "11": 1, "18": 1, "46": 1,
        "4001": 1, "94137703": 1,
    }}
    m = item_list.build(meta, {})
    currency = next(g for g in m["groups"] if g["label"] == "货币与资源")
    assert [it["id"] for it in currency["items"]] == [
        2, 6, 11, 4001, 18, 3, 46, 94137703, 1,
    ]
    assert [it["name"] for it in currency["items"][:2]] == [
        "圣晶石（免费）", "圣晶石（付费）",
    ]
    frag = next(it for it in currency["items"] if it["id"] == 11)
    assert frag["icon_url"] == "https://static.atlasacademy.io/CN/Items/16.png"
    assert "https://static.atlasacademy.io/CN/Items/11.png" not in frag["icon_url"]


def test_consumable_order_kept(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    meta = {"items_raw": {"100": 1, "101": 1, "102": 1, "104": 1, "94054401": 1}}
    m = item_list.build(meta, {})
    g = next(g for g in m["groups"] if g["label"] == "消耗品")
    assert [it["id"] for it in g["items"]] == [100, 101, 102, 104, 94054401]


def test_material_priority(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    meta = {"items_raw": {
        "7998": 1, "7999": 1, "6999": 1, "1000": 1, "2000": 1, "2101": 1,
        "94065901": 1, "94004506": 1, "6505": 1, "6501": 1, "6502": 1,
    }}
    m = item_list.build(meta, {})
    g = next(g for g in m["groups"] if g["label"] == "强化素材")
    assert [it["id"] for it in g["items"]] == [
        7999, 7998, 6999, 1000, 2000, 2101,
        94065901, 6502, 94004506, 6501, 6505,
    ]


def test_jp_name_fallback_only_for_displayed_types(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    m = item_list.build({"items_raw": {"88888": 2}}, {})
    assert m["groups"] == []


def test_empty_positive_items(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    m = item_list.build({"items_raw": {}}, {})
    assert m["missing"] is False
    assert m["groups"] == [] and m["count"] == 0 and m["categories"] == 0
    assert item_list.text(m) == "当前没有数量大于 0 的道具。"


def test_text_lists_visible_items_by_group(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    profile = {"base": {"free_stone": 1122, "charge_stone": 32, "qp": 7309503192}}
    m = item_list.build({"items_raw": {"46": 1646, "88888": 2}}, profile,
                        saved_at=1, owner={"name": "测试", "uid": "1"})
    txt = item_list.text(m)
    assert "我的道具" in txt and "1 类 · 4 种" in txt
    assert "【货币与资源】4 种" in txt
    assert "圣晶石（免费） ×1,122" in txt
    assert "圣晶石（付费） ×32" in txt
    assert "量子 ×7,309,503,192" in txt
    assert "纯净棱镜 ×1,646" in txt
    assert "日文名" not in txt

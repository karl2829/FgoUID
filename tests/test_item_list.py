# -*- coding: utf-8 -*-
"""我的道具：快照提取、货币合并、到期过滤/合并、展示分组与优先排序。"""
from __future__ import annotations

from core import item_icons, item_list


def _it(iid, name, typ, bg="gold", prio=0, icon="", started_at=0, ended_at=0):
    return {"name": name, "name_jp": name, "type": typ, "icon": icon or f"https://x/{iid}.png",
            "background": bg, "priority": prio, "started_at": started_at, "ended_at": ended_at}


def _table():
    return {
        1: _it(1, "量子", "qp", "zero", 1),
        2: _it(2, "圣晶石", "stone", "gold", 1),
        3: _it(3, "魔力棱镜", "mana", "silver", 3),
        6: _it(6, "圣晶石", "chargeStone", "gold", 1),
        11: _it(11, "圣晶片", "stoneFragments", "silver", 2),
        16: _it(16, "圣晶片", "stoneFragments", "silver", 2),
        18: _it(18, "稀有魔力棱镜", "rarePri", "gold", 5),
        46: _it(46, "纯净棱镜", "purePri", "silver", 4),
        4001: _it(4001, "呼符", "gachaTicket", "gold", 9001),
        94137703: _it(94137703, "纯净棱镜兑换库存重置券", "purePriShopReset", "gold", 94137703),
        100: _it(100, "黄金果实", "apRecover", "gold", 14),
        101: _it(101, "白银果实", "apRecover", "silver", 13),
        102: _it(102, "赤铜果实", "apAdd", "bronze", 11),
        104: _it(104, "青铜果实", "apAdd", "silver", 12),
        94054401: _it(94054401, "灵脉石", "continueItem", "gold", 9001),
        94065901: _it(94065901, "占星茶壶", "friendshipUpItem", "silver", 9001),
        94012301: _it(94012301, "黄金饭团", "rpAdd", "gold", 94012301),
        10000: _it(10000, "11月交换券(2018)", "itemSelect", "gold", 200),
        10010001: _it(10010001, "从者币", "svtCoin", "silver", 10010001),
        9305420: _it(9305420, "完美的新年", "eventItem", "gold", 9305420),
        88888: _it(88888, "", "mysteryType", "zero", 0),
        # 强化素材：特殊优先
        7999: _it(7999, "圣杯", "tdLvUp", "gold", 400),
        7998: _it(7998, "圣杯之滴", "tdLvUp", "gold", 399),
        6999: _it(6999, "传承结晶", "skillLvUp", "gold", 299),
        1000: _it(1000, "迦勒底梦火", "skillLvUp", "gold", 1004),
        1001: _it(1001, "カルデアの大夢火", "skillLvUp", "gold", 501),
        2000: _it(2000, "兽之足迹", "commandCardPrmUp", "gold", 1005),
        2101: _it(2101, "兽之足迹〔剑士〕", "commandCardPrmUp", "gold", 1006),
        2102: _it(2102, "兽之足迹〔弓兵〕", "commandCardPrmUp", "gold", 1007),
        2103: _it(2103, "兽之足迹〔枪兵〕", "commandCardPrmUp", "gold", 1008),
        2104: _it(2104, "兽之足迹〔骑兵〕", "commandCardPrmUp", "gold", 1009),
        2105: _it(2105, "兽之足迹〔魔术师〕", "commandCardPrmUp", "gold", 1010),
        2106: _it(2106, "兽之足迹〔暗匿者〕", "commandCardPrmUp", "gold", 1011),
        2107: _it(2107, "兽之足迹〔狂战士〕", "commandCardPrmUp", "gold", 1012),
        2108: _it(2108, "兽之足迹〔额外职阶Ⅰ〕", "commandCardPrmUp", "gold", 1013),
        2109: _it(2109, "兽之足迹〔额外职阶Ⅱ〕", "commandCardPrmUp", "gold", 1014),
        70: _it(70, "回溯罗盘", "skillLvUp", "gold", 1049),
        5000: _it(5000, "迅纹章开启器", "skillLvUp", "gold", 1000),
        5001: _it(5001, "技纹章开启器", "skillLvUp", "gold", 1001),
        5002: _it(5002, "力纹章开启器", "skillLvUp", "gold", 1002),
        5003: _it(5003, "纹章移除器", "skillLvUp", "gold", 1003),
        51: _it(51, "新星火炬", "skillLvUp", "gold", 1021),
        52: _it(52, "明星火炬", "skillLvUp", "gold", 1022),
        53: _it(53, "极星火炬", "skillLvUp", "gold", 1023),
        6517: _it(6517, "蛮神心脏", "skillLvUp", "gold", 271),
        6518: _it(6518, "精灵根", "skillLvUp", "gold", 273),
        6502: _it(6502, "世界树之种", "skillLvUp", "silver", 230),
        6501: _it(6501, "凤凰羽毛", "skillLvUp", "silver", 234),
        6503: _it(6503, "英雄之证", "skillLvUp", "bronze", 200),
        6505: _it(6505, "虚影之尘", "skillLvUp", "bronze", 203),
        50: _it(50, "星光之砂", "skillLvUp", "silver", 1020),
        55: _it(55, "星冠结晶〔剑士〕", "skillLvUp", "gold", 1040),
        6201: _it(6201, "剑之秘石", "skillLvUp", "gold", 114),
        6202: _it(6202, "弓之秘石", "skillLvUp", "gold", 115),
        6203: _it(6203, "枪之秘石", "skillLvUp", "gold", 116),
        6101: _it(6101, "剑之魔石", "skillLvUp", "silver", 107),
        6102: _it(6102, "弓之魔石", "skillLvUp", "silver", 108),
        6103: _it(6103, "枪之魔石", "skillLvUp", "silver", 109),
        6001: _it(6001, "剑之辉石", "skillLvUp", "bronze", 100),
        6002: _it(6002, "弓之辉石", "skillLvUp", "bronze", 101),
        6003: _it(6003, "枪之辉石", "skillLvUp", "bronze", 102),
        7101: _it(7101, "剑阶金像", "tdLvUp", "gold", 307),
        7102: _it(7102, "弓阶金像", "tdLvUp", "gold", 308),
        7103: _it(7103, "枪阶金像", "tdLvUp", "gold", 309),
        7001: _it(7001, "剑阶银棋", "tdLvUp", "silver", 300),
        7002: _it(7002, "弓阶银棋", "tdLvUp", "silver", 301),
        7003: _it(7003, "枪阶银棋", "tdLvUp", "silver", 302),
        71: _it(71, "回归沙漏〔剑士〕", "classBoardResetItem", "gold", 1030),
        72: _it(72, "回归沙漏〔弓兵〕", "classBoardResetItem", "gold", 1031),
        73: _it(73, "回归沙漏〔枪兵〕", "classBoardResetItem", "gold", 1032),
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
    assert flat[46]["icon"] == item_icons.cache_name(flat[46]["icon_url"])
    assert [g["label"] for g in m["groups"]] == ["货币与资源"]


def test_hidden_groups_unknown_types_and_rp_add_are_not_displayed(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    meta = {"items_raw": {"88888": 2, "10010001": 5, "9305420": 3, "9999": 4,
                          "94012301": 9}}
    m = item_list.build(meta, {}, now=1000)
    assert m["missing"] is False
    assert m["groups"] == [] and m["count"] == 0 and m["categories"] == 0
    assert item_list.text(m) == "当前没有数量大于 0 的道具。"


def test_expired_items_are_removed_by_official_end_time(monkeypatch):
    table = _table()
    table[94054401]["ended_at"] = 500          # 已过期
    table[100]["ended_at"] = 1500              # 仍有效
    table[94065901]["ended_at"] = 500          # 已过期的占星茶壶
    monkeypatch.setattr(item_list, "_load_item_table", lambda: table)
    m = item_list.build({"items_raw": {"94054401": 91, "100": 206, "94065901": 78}},
                        {}, now=1000)
    flat = _flat(m)
    assert set(flat) == {100}
    assert "灵脉石" not in item_list.text(m)
    assert "占星茶壶" not in item_list.text(m)


def test_same_name_active_versions_merge_by_latest_expiry(monkeypatch):
    table = _table()
    table[94065901]["ended_at"] = 1500
    table[94067006] = _it(94067006, "占星茶壶", "friendshipUpItem", "silver", 9006,
                          ended_at=2000)
    table[94073101] = _it(94073101, "占星茶壶", "friendshipUpItem", "silver", 9007,
                          ended_at=500)
    monkeypatch.setattr(item_list, "_load_item_table", lambda: table)
    m = item_list.build({"items_raw": {"94065901": 78, "94067006": 76, "94073101": 21}},
                        {}, now=1000)
    consumable = next(g for g in m["groups"] if g["label"] == "消耗品")
    assert len(consumable["items"]) == 1
    teapot = consumable["items"][0]
    assert teapot["name"] == "占星茶壶"
    assert teapot["num"] == 154
    assert teapot["id"] == 94067006
    assert m["count"] == 1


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
    assert frag["icon_url"] == "https://x/16.png"
    assert frag["icon_url"] != "https://x/11.png"


def test_consumable_order_and_teapot_moved_here(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    meta = {"items_raw": {"100": 1, "101": 1, "102": 1, "104": 1, "94054401": 1,
                          "94065901": 1}}
    m = item_list.build(meta, {})
    g = next(g for g in m["groups"] if g["label"] == "消耗品")
    assert [it["id"] for it in g["items"]] == [100, 101, 102, 104, 94054401, 94065901]


def test_material_priority_full_order(monkeypatch):
    monkeypatch.setattr(item_list, "_load_item_table", _table)
    ids = [
        7999, 7998, 6999, 1000, 1001,
        2000, 2101, 2102, 2103, 2104, 2105, 2106, 2107, 2108, 2109,
        70, 5000, 5001, 5002, 5003, 51, 52, 53,
        6517, 6518, 6501, 6502, 6503, 6505,
        6201, 6202, 6203, 6101, 6102, 6103, 6001, 6002, 6003,
        7101, 7102, 7103, 7001, 7002, 7003,
        71, 72, 73, 50, 55,
    ]
    meta = {"items_raw": {str(i): 1 for i in ids}}
    m = item_list.build(meta, {})
    g = next(g for g in m["groups"] if g["label"] == "强化素材")
    assert [it["id"] for it in g["items"]] == [
        7999, 7998, 6999, 1000, 1001,
        2000, 2101, 2103, 2102, 2104, 2105, 2106, 2107, 2108, 2109,
        70, 5000, 5001, 5002, 5003, 51, 52, 53,
        6517, 6518, 6502, 6501, 6503, 6505,
        6201, 6203, 6202, 6101, 6103, 6102, 6001, 6003, 6002,
        7101, 7103, 7102, 7001, 7003, 7002,
        71, 73, 72, 50, 55,
    ]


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


def test_magic_prism_uses_item_names_icon_url():
    m = item_list.build({"items_raw": {}}, {"base": {"mana": 5}})
    row = next(it for g in m["groups"] for it in g["items"] if it["id"] == 3)
    assert row["name"] == "魔力棱镜"
    assert row["icon_url"].endswith("/Items/7.png")
    assert row["icon"] == item_icons.cache_name(row["icon_url"])

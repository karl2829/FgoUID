# -*- coding: utf-8 -*-
"""Chaldea 关卡配置卡：JP 数据映射、掉落聚合、敌方/限制/奖励渲染。"""
from core import item_icons, quest_config_card as qc


def _quest():
    return {
        "name": "テスト追憶戦α",
        "originalName": "テスト追憶戦α",
        "type": "event",
        "consume": 40,
        "recommendLv": "120★★★",
        "bond": 1234,
        "exp": 56789,
        "warLongName": "終章",
        "spotName": "ロストベルト-No.1",
        "afterClear": "repeatLast",
        "phases": [1],
        "gifts": [{"type": "item", "objectId": 50, "num": 20}],
        "presents": [{"phase": 1, "gifts": [
            {"type": "servant", "objectId": 9570500, "num": 1}]}],
        "restrictions": [{
            "restriction": {"name": "グランドサーヴァント\n6騎まで編成可能",
                            "type": "activeGrandBoard"},
            "dialogMessage": "このクエストでは、\nグランドサーヴァントを\n6騎まで編成できます。",
            "frequencyType": "once", "priority": 0,
        }],
        "extraDetail": {"isUseGrandBoard": 1, "useEventDeckNo": 95,
                        "isUseGrandBoardInitPos": [1, 2, 3, 4, 5, 6],
                        "ignoreSyncEquipGrand": 1},
        "individuality": [{"id": 2878, "name": "fieldAir"}],
        "phaseIndividuality": [{"id": 94000180, "name": "unknown"}],
        "messages": [],
        "hints": [],
        "availableEnemyHashes": ["1_0105_664196c"],
        "drops": [
            {"type": "item", "objectId": 1, "num": 400000,
             "dropCount": 120, "runs": 100, "dropExpected": 1.2, "dropVariance": 0.2},
            {"type": "item", "objectId": 1, "num": 1000000,
             "dropCount": 30, "runs": 100, "dropExpected": 0.3, "dropVariance": 0.1},
            {"type": "item", "objectId": 102, "num": 1,
             "dropCount": 131, "runs": 100, "dropExpected": 1.31, "dropVariance": 0.21},
            {"type": "servant", "objectId": 9770500, "num": 8,
             "dropCount": 10, "runs": 100, "dropExpected": 0.1, "dropVariance": 0.0},
        ],
        "stages": [{"wave": 1, "fieldAis": [{"id": 404350}], "startEffectId": 101, "enemies": [{
            "name": "テスト敵",
            "lv": 100, "hp": 402194, "atk": 12345, "chargeTurn": 5,
            "npcId": 3003605,
            "svt": {"id": 9946990, "className": "berserker",
                    "face": "https://example/enemy.png"},
            "traits": [{"name": "superGiant"}, {"name": "threatToHumanity"}],
            "skills": {"skill1": {"name": "イン・ジ・エア", "icon": "https://example/skill_00600.png",
                                   "coolDown": [0]},
                       "skill2": {"name": "キャッスル", "icon": "", "coolDown": []}},
            "classPassive": {"classPassive": [{"name": "狂化"}], "addPassive": []},
            "noblePhantasm": {"noblePhantasm": {"name": "ハレーション", "rank": "なし", "card": "1"}},
        }]}],
    }


def test_parse_command_arg():
    assert qc.parse_command_arg("配置") == ("配置", "")
    assert qc.parse_command_arg("配置 终章击退战 狂") == ("配置", "终章击退战 狂")
    assert qc.parse_command_arg("敌方配置 4000806") == ("敌方配置", "4000806")
    assert qc.parse_command_arg("敌方配置") == ("敌方配置", "")
    assert qc.parse_command_arg("2操作") == ("", "")
    assert qc.parse_command_arg("") == ("", "")


def test_aggregate_drops_groups_and_expected():
    groups = qc.aggregate_drops(_quest()["drops"])
    by = {(g["type"], g["object_id"]): g for g in groups}
    qp = by[("item", 1)]
    assert sorted(qp["buckets"]) == [400000, 1000000]
    assert abs(qp["expected"] - (1.2 * 400000 + 0.3 * 1000000)) < 1e-6
    item = by[("item", 102)]
    assert abs(item["expected"] - 1.31) < 1e-6
    assert by[("servant", 9770500)]["expected"] == 0.8


def test_build_model_and_html_contains_all_sections(monkeypatch):
    def fake_item_names():
        return {1: "量子", 102: "赤铜果实", 50: "梦火"}
    monkeypatch.setattr(qc, "_item_names", fake_item_names)
    monkeypatch.setattr(qc, "_svt_name",
                        lambda oid: {9570500: "测试从者", 9770500: "测试素材"}.get(oid, ""))
    m = qc.build_model(123, 1, _quest())
    assert m["name"] == "テスト追憶戦α"
    assert m["restrictions"][0]["name"] == "グランドサーヴァント 6騎まで編成可能"
    assert len(m["drops"]) == 3
    assert "other_drops" not in m
    assert any(g["name"] == "梦火" for g in m["gifts"] if g["type"] == "item")
    assert m["restrictions"][0]["type_cn"] == "冠位编成限制"
    assert m["restrictions"][0]["frequency_cn"] == "仅一次"
    assert [[c["k"] for c in r["cells"]] for r in m["info_rows"]] == [
        ["开始时间", "关闭时间"],
        ["推荐Lv", "消费AP", "羁绊", "经验"],
        ["类型", "章节", "地点", "场地特性"],
        ["通关后", "Battle数", "阶段列表"],
    ]
    assert len(m["info_rows"][0]["cells"]) == 2
    assert len(m["info_rows"][3]["cells"]) == 3
    html = qc.build_html(m)
    assert "{{" not in html
    for s in ("关卡信息", "编队条件 / 限制", "敌方配置", "战利品 / 掉落统计",
              "通关奖励",
              "テスト追憶戦α", "グランドサーヴァント 6騎まで編成可能",
              "テスト敵", "狂战士", "HP 402,194", "イン・ジ・エア", "ハレーション",
              "赤铜果实", "量子",
              item_icons.cache_name("https://static.atlasacademy.io/JP/Items/102.png"),
              item_icons.cache_name("https://static.atlasacademy.io/JP/Items/1.png"),
              "enemy_1_0_", "skill_00600.png", "梦火", "测试从者",
              "drop_9570500.png", "测试素材", "drop_9770500.png",
              "冠位编成限制", "仅一次", "场地特性", "空中",
              "场地效果：获取失败", "开场效果：获取失败",
              "超巨大", "人类威胁", "技（蓝）", "无"):
        assert s in html, s
    assert "关卡 ID" not in html
    assert "接口附加信息" not in html
    assert "activeGrandBoard" not in html
    assert "isUseGrandBoard" not in html
    assert "superGiant" not in html
    assert "servant #" not in html
    assert "enemyHash" not in html
    assert "extraDetail" not in html
    assert "数量档位 400K / 1M" in html
    assert "期望 <b>780K</b>/局" in html
    assert "无编队限制" not in html
    text = qc.format_text(m)
    assert "テスト追憶戦α" in text and "赤铜果实" in text and "テスト敵" in text


def test_empty_restrictions_gifts_and_enemies():
    m = qc.build_model(1, 1, {
        "name": "空关卡", "type": "free", "consume": 10,
        "gifts": [], "drops": [], "stages": [], "restrictions": [],
    })
    html = qc.build_html(m)
    assert "无编队限制" in html
    assert "接口没有敌方 stages 数据" in html
    assert "接口没有 drops 掉落数据" in html
    assert "无</div>" in html


def test_command_wired_in_teams_handler():
    from pathlib import Path
    src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((Path(__file__).resolve().parent.parent / "commands").glob("*.py")))
    assert "parse_command_arg(arg)" in src
    assert "_teams_quest_config" in src


def test_drop_sort_game_order(monkeypatch):
    names = {
        1: "量子", 102: "赤铜果实", 2107: "兽之足迹〔狂战士〕",
        6518: "精灵根", 6528: "起源的胎毛",
        6535: "永远结冰", 6514: "人工生命体幼体",
        6534: "振荡火药", 6516: "祸骨",
        6207: "狂之秘石", 6107: "狂之魔石", 6007: "狂之辉石",
        7101: "剑阶金像", 7001: "剑阶银棋",
    }
    monkeypatch.setattr(qc, "_item_names", lambda: names)
    svt_names = {9770500: "睿智的业火", 9770400: "睿智的猛火", 9770300: "睿智的大火"}
    monkeypatch.setattr(qc, "_svt_name", lambda oid: svt_names.get(oid, ""))
    rarities = {9770500: 5, 9770400: 4, 9770300: 3}
    monkeypatch.setattr(qc, "_svt_rarity", lambda oid: rarities.get(oid, 0))
    meta = {
        1: {"type": "qp", "dropPriority": 517},
        102: {"type": "apAdd", "dropPriority": 9012},
        2107: {"type": "commandCardPrmUp", "dropPriority": 9012},
        6518: {"type": "skillLvUp", "background": "gold", "dropPriority": 8502},
        6528: {"type": "skillLvUp", "background": "gold", "dropPriority": 8405},
        6535: {"type": "skillLvUp", "background": "silver", "dropPriority": 8311},
        6514: {"type": "skillLvUp", "background": "silver", "dropPriority": 8304},
        6534: {"type": "skillLvUp", "background": "bronze", "dropPriority": 8105},
        6516: {"type": "skillLvUp", "background": "bronze", "dropPriority": 8101},
        6207: {"type": "skillLvUp", "background": "gold", "dropPriority": 6294},
        6107: {"type": "skillLvUp", "background": "silver", "dropPriority": 6194},
        6007: {"type": "skillLvUp", "background": "bronze", "dropPriority": 6094},
        7101: {"type": "tdLvUp", "background": "gold", "dropPriority": 5300},
        7001: {"type": "tdLvUp", "background": "silver", "dropPriority": 5200},
    }
    drops = [{"type": "item", "objectId": i, "num": 1, "runs": 1,
              "dropExpected": 1.0} for i in meta]
    drops += [{"type": "servant", "objectId": i, "num": 1, "runs": 1,
               "dropExpected": 1.0} for i in (9770500, 9770400, 9770300)]
    m = qc.build_model(1, 1, {"name": "排序", "type": "event", "drops": drops},
                       item_meta=meta)
    assert [d["name"] for d in m["drops"]] == [
        "赤铜果实", "兽之足迹〔狂战士〕",
        "精灵根", "起源的胎毛",
        "永远结冰", "人工生命体幼体",
        "振荡火药", "祸骨",
        "狂之秘石", "狂之魔石", "狂之辉石",
        "剑阶金像", "剑阶银棋",
        "睿智的业火", "睿智的猛火", "睿智的大火",
        "量子",
    ]


def test_item_icon_uses_atlas_icon_url(monkeypatch):
    monkeypatch.setattr(qc, "_item_names", lambda: {3: "魔力棱镜", 1: "量子"})
    quest = {
        "name": "图标", "type": "event",
        "gifts": [{"type": "item", "objectId": 3, "num": 200}],
        "drops": [{"type": "item", "objectId": 1, "num": 1, "runs": 1,
                   "dropExpected": 1}],
    }
    meta = {
        3: {"type": "mana", "icon": "https://static.atlasacademy.io/JP/Items/7.png"},
        1: {"type": "qp", "icon": "https://static.atlasacademy.io/JP/Items/5.png"},
    }
    m = qc.build_model(1, 1, quest, item_meta=meta)
    g = m["gifts"][0]
    assert g["icon"] == item_icons.cache_name("https://static.atlasacademy.io/JP/Items/7.png")
    assert m["assets"][g["icon"]].endswith("/Items/7.png")
    d = m["drops"][0]
    assert d["icon"] == item_icons.cache_name("https://static.atlasacademy.io/JP/Items/5.png")
    assert m["assets"][d["icon"]].endswith("/Items/5.png")
    html = qc.build_html(m)
    assert g["icon"] in html and d["icon"] in html


def test_enemy_columns_switch_to_three_when_any_wave_exceeds_three():
    def enemy(name):
        return {"name": name, "lv": 1, "hp": 1, "atk": 1}
    quest = {
        "name": "多敌", "type": "event",
        "stages": [
            {"wave": 1, "enemies": [enemy("A"), enemy("B")]},
            {"wave": 2, "enemies": [enemy(f"E{i}") for i in range(6)]},
        ],
    }
    m = qc.build_model(1, 1, quest)
    assert m["enemy_cols"] == 3
    html = qc.build_html(m)
    assert html.count('class="enemies cols3"') == 2
    # 未超过 3 敌时保持两列
    m3 = qc.build_model(1, 1, {
        "name": "三敌", "type": "event",
        "stages": [{"wave": 1, "enemies": [enemy("A"), enemy("B"), enemy("C")]}],
    })
    assert m3["enemy_cols"] == 3
    assert 'class="enemies cols3"' in qc.build_html(m3)
    m2 = qc.build_model(1, 1, {
        "name": "两敌", "type": "event",
        "stages": [{"wave": 1, "enemies": [enemy("A"), enemy("B")]}],
    })
    assert m2["enemy_cols"] == 2
    assert 'class="enemies cols3"' not in qc.build_html(m2)


def test_passive_nowrap_css_and_new_trait_translations():
    from pathlib import Path
    tpl = (Path(__file__).resolve().parent.parent / "templates" /
           "quest_config_card.html").read_text(encoding="utf-8")
    assert ".passive{" in tpl and "white-space:nowrap" in tpl.split(".passive{", 1)[1].split("}", 1)[0]
    assert qc._trait_label("undead") == "死灵"
    assert qc._trait_label("ghost") == "幽灵"
    assert qc._trait_label("oneStarServant") == "一星从者"


def test_enemy_face_asset_names_include_url_hash():
    def quest(face):
        return {
            "name": "头像", "type": "event",
            "stages": [{"wave": 1, "enemies": [{
                "name": "敌", "lv": 1, "hp": 1, "atk": 1,
                "svt": {"className": "archer", "face": face},
            }]}],
        }
    m1 = qc.build_model(1, 1, quest("https://static.atlasacademy.io/JP/Enemys/1.png"))
    m2 = qc.build_model(1, 1, quest("https://static.atlasacademy.io/JP/Enemys/2.png"))
    f1 = m1["waves"][0]["enemies"][0]["face"]
    f2 = m2["waves"][0]["enemies"][0]["face"]
    assert f1 != f2
    assert f1.startswith("enemy_1_0_") and f2.startswith("enemy_1_0_")
    assert m1["assets"][f1].endswith("/1.png")
    assert m2["assets"][f2].endswith("/2.png")

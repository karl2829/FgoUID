# -*- coding: utf-8 -*-
"""Chaldea 关卡配置卡：JP 数据映射、掉落聚合、敌方/限制/奖励渲染。"""
from core import quest_config_card as qc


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
    html = qc.build_html(m)
    assert "{{" not in html
    for s in ("关卡信息", "编队条件 / 限制", "敌方配置", "战利品 / 掉落统计",
              "通关奖励",
              "テスト追憶戦α", "グランドサーヴァント 6騎まで編成可能",
              "テスト敵", "狂战士", "HP 402,194", "イン・ジ・エア", "ハレーション",
              "赤铜果实", "量子", "item_102.png", "item_1.png",
              "enemy_1_0.png", "skill_00600.png", "梦火", "测试从者",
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
    src = (Path(__file__).resolve().parent.parent / "__init__.py").read_text(encoding="utf-8")
    assert "parse_command_arg(arg)" in src
    assert "_teams_quest_config" in src

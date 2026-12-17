# -*- coding: utf-8 -*-
"""Chaldea 阵容详细操作卡：回合/波次、目标、卡序与文字回退。"""
from core import teams_action as ta


def test_group_turns_splits_on_attack():
    acts = [
        {"type": "skill", "svt": 0, "skill": 0},
        {"type": "skill", "skill": 1},
        {"type": "attack", "attacks": [{"svt": 0, "isTD": True, "cardType": 2}]},
        {"type": "skill", "svt": 1, "skill": 2},
        {"type": "attack", "attacks": [{"svt": 1, "isTD": False, "cardType": 1}]},
    ]
    turns = ta.group_turns(acts)
    assert len(turns) == 2
    assert len(turns[0]["skills"]) == 2 and len(turns[0]["attacks"]) == 1
    assert len(turns[1]["skills"]) == 1 and len(turns[1]["attacks"]) == 1


def test_wave_assignment_three_wave_four_turn():
    assert [ta.wave_index_for_turn(i, 4, 3) for i in range(4)] == [0, 1, 2, 2]
    assert [ta.wave_index_for_turn(i, 2, 1) for i in range(2)] == [0, 0]
    assert [ta.wave_index_for_turn(i, 3, 3) for i in range(3)] == [0, 1, 2]


def test_target_kind_detection():
    assert ta.target_kind_from_text("付与己方单体无敌状态") == "ally"
    assert ta.target_kind_from_text("对敌方单体发动攻击") == "enemy"
    assert ta.target_kind_from_text("己方全体攻击力提升") == ""
    assert ta.target_kind_from_funcs([{"funcTargetType": "ptOne"}]) == "ally"


def test_cards_and_text_fallback(monkeypatch):
    monkeypatch.setattr(ta, "_servant_skill",
                        lambda sid, idx, skill_id=0: {
                            "name": "测试技能", "icon": "skill_00609.png",
                            "icon_url": "https://example/skill_00609.png",
                            "target_kind": "ally" if idx == 1 else ""})
    monkeypatch.setattr(ta, "_mc_skills",
                        lambda mid: [{"name": "御主技能", "icon": "", "icon_url": "",
                                      "target_kind": ""}])
    seats = [
        {"svt": 100100, "name": "从者A", "cls_key": "saber", "rarity": 5,
         "np": 3, "lv": 120, "skills": [10, 10, 10], "skill_ids": [1, 2, 3],
         "ces": [], "grand": False, "grand_cls": 0},
        {"svt": 100200, "name": "从者B", "cls_key": "caster", "rarity": 5,
         "np": 1, "lv": 90, "skills": [10, 10, 10], "skill_ids": [4, 5, 6],
         "ces": [], "grand": False, "grand_cls": 0},
    ]
    team = {"idx": 1, "user": "tester", "up": 2, "seats": seats,
            "mc": {"id": 110, "name": "测试礼装"},
            "mc_lv": 10, "actions": [
                {"type": "skill", "svt": 0, "skill": 0,
                 "options": {"playerTarget": 0, "enemyTarget": 0}},
                {"type": "skill", "svt": 1, "skill": 1,
                 "options": {"playerTarget": 0, "enemyTarget": 0}},
                {"type": "attack", "options": {"enemyTarget": 0}, "attacks": [
                    {"svt": 0, "isTD": True, "cardType": 2, "critical": False},
                    {"svt": 1, "isTD": False, "cardType": 1, "critical": True},
                ]},
            ]}
    quest = {"name": "测试关卡", "warLongName": "测试活动", "consume": 40,
             "recommendLv": "90++", "bond": 100, "exp": 200,
             "stages": [
                 {"enemies": [{"name": "敌人一", "lv": 10, "hp": 1000, "npcId": 1,
                               "svt": {"className": "saber"}}]},
                 {"enemies": [{"name": "敌人二", "lv": 20, "hp": 2000, "npcId": 2,
                               "svt": {"className": "archer"}}]},
             ]}
    am = ta.build_action_model({"qid": 123, "phase": 1, "ap": 40}, team, quest)
    assert [t["wave"] for t in am["turns"]] == [1]
    skill = am["turns"][0]["skills"][1]
    assert skill["actor_label"] == "二号位"
    assert skill["target"]["label"] == "一号位"
    cards = am["turns"][0]["attacks"][0]["cards"]
    assert cards[0]["np"] and cards[0]["card_code"] == "B"
    assert cards[0]["card_icon"] == "cards/np_buster.png"
    assert cards[1]["card_code"] == "A" and cards[1]["crit"]
    assert cards[1]["card_icon"] == "cards/crit_arts.png"
    assert am["turns"][0]["attacks"][0]["target"]["label"] == "敌人一"
    html = ta.build_html(am)
    assert "测试关卡" in html and "从者A" in html and "敌人二" in html
    # 队伍模块复用阵容卡面板与 CSS 作用域
    assert '<div class="lu"' in html and 'class="panel"' in html
    assert ".lu .panel{" in html
    # 操作流程：位置标签、目标同行右侧、出卡与合并卡图
    assert "1-从者A" not in html
    assert "一号位" in html and "二号位" in html
    assert "出卡" in html and "cbadge" not in html
    assert 'src="../assets/cards/np_buster.png"' in html
    assert 'src="../assets/cards/crit_arts.png"' in html
    assert '<div class="sname">技能2 · 测试技能 <span class="slv">Lv.10</span></div><span class="target">' in html
    assert "目标 →" in html
    # 出卡目标移到回合头 WAVE/回合 后，操作行不再带目标
    assert '<span class="rpill">回合 1</span><span class="target head">目标 →' in html
    assert html.count('class="target head"') == 1
    assert '</div><div class="cards">' in html  # 出卡行 cards 后不再渲染 target
    text = ta.format_text(am)
    assert "WAVE 1 · 回合 1" in text
    assert "二号位 技能2 测试技能 Lv.10 目标→一号位" in text
    assert "出卡：一号位[B 宝具] / 二号位[A 暴击]" in text
    assert "攻击：" not in text


def test_card_icon_color_and_kind_mapping(monkeypatch):
    monkeypatch.setattr(ta, "_servant_skill",
                        lambda sid, idx, skill_id=0: {"name": "x", "icon": "",
                                                      "icon_url": "", "target_kind": ""})
    seat = {"svt": 100100, "name": "从者A", "cls_key": "saber", "rarity": 5,
            "np": 3, "lv": 120, "skills": [10, 10, 10], "skill_ids": [1, 2, 3],
            "ces": [], "grand": False, "grand_cls": 0}
    combos = [
        (1, True, False, "cards/np_arts.png"),
        (2, True, False, "cards/np_buster.png"),
        (3, True, False, "cards/np_quick.png"),
        (1, False, True, "cards/crit_arts.png"),
        (2, False, True, "cards/crit_buster.png"),
        (3, False, True, "cards/crit_quick.png"),
        (1, False, False, "card_A.png"),
        (2, False, False, "card_B.png"),
        (3, False, False, "card_Q.png"),
    ]
    team = {"idx": 1, "user": "t", "up": 1, "seats": [seat],
            "mc": {}, "mc_lv": 0, "actions": [{
                "type": "attack",
                "attacks": [{"svt": 0, "cardType": ct, "isTD": td, "critical": cr}
                            for ct, td, cr, _ in combos],
            }]}
    am = ta.build_action_model({"qid": 1}, team, {"stages": []})
    cards = am["turns"][0]["attacks"][0]["cards"]
    assert [c["card_icon"] for c in cards] == [x[3] for x in combos]
    html = ta.build_html(am)
    for _, _, _, icon in combos:
        assert f'src="../assets/{icon}"' in html

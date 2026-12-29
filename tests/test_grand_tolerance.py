# -*- coding: utf-8 -*-
"""冠位竖卡容错：礼装空槽不能顶位、空冠位席要显示卡背。"""
from core import grand_view


def _ce(cid: int, slot: int, name: str = "测试礼装") -> dict:
    return {"name": name, "face": f"ce_{cid}.png", "slot": slot}


def test_ce_rows_keep_empty_slot():
    g = {"ces": [_ce(9408990, 1), _ce(9300010, 3)]}
    html = grand_view._ce_rows(g)
    assert html.count('class="gbce') == 3          # 三行都在
    assert "gbempty" in html                        # 第 2 行为空占位
    # 第 3 张不能被顶到第 2 行：空行在中间
    assert html.index("gbempty") < html.rindex("ceface_9300010")


def test_ce_rows_fill_blank_when_only_one():
    g = {"ces": [_ce(9408990, 1)]}
    html = grand_view._ce_rows(g)
    assert html.count("gbempty") == 2


def test_empty_seat_shows_class_card_back():
    html = grand_view._card_board({"slot": "ex1", "empty": True}, 0)
    assert html == ('<div class="gbs"><div class="gbc gbvac">'
                    '<img class="gbback" src="../assets/grand/grand_extra_class_select.png">'
                    '</div></div>')
    assert "emblems/" not in html          # 空席不显示职阶纹章（EX 席可能对应多个职阶）
    assert "grand_extra_class_select_b.png" not in html
    for bad in ("gic2", "gnp2", "gblv2", "gbces"):
        assert bad not in html             # 空席只有卡背，不显示图标/宝具/等级/礼装


def test_card_back_maps_regular_and_extra_slots():
    assert grand_view.card_back_for({"slot": "saber"}) == "grand_saber_select.png"
    assert grand_view.card_back_for({"slot": "lancer", "cls": "lancer"}) == "grand_lancer_select.png"
    assert grand_view.card_back_for({"slot": "ex1"}) == "grand_extra_class_select.png"
    assert grand_view.card_back_for({"slot": "ex2"}) == "grand_extra_class_select_b.png"
    assert grand_view.card_back_for({"cls": "pretender"}) == "grand_extra_class_select.png"


def test_missing_ce_slots_show_card_back_slices():
    g = {"slot": "saber", "cls": "saber", "ces": [_ce(9408990, 1)]}
    html = grand_view._ce_rows(g, grand_view.card_back_for(g))
    assert html.count('class="gbce gbempty"') == 2
    assert html.count('src="../assets/grand/grand_saber_select.png"') == 2
    assert 'style="top:-250px"' in html
    assert 'style="top:-294px"' in html


def test_non_empty_seat_has_card_back_behind_art():
    g = {"slot": "archer", "cls": "archer", "name": "A", "lv": 100, "np": 1,
         "face": "face_1.png", "ces": [{"slot": 1, "face": "ce_1.png"}]}
    html = grand_view._card_board(g, 1)
    assert html.index('class="gbback" src="../assets/grand/grand_archer_select.png"') < html.index("gbart")


def test_stale_empty_grand_row_and_missing_lancer_render_nine_slots():
    """撤下枪冠后：残留空壳记录被丢弃，缺的枪席只补一张完整卡背，单行 9 席。"""
    seats = [s for s in _seven_regular() if s["cls"] != "lancer"] + [
        {"cls": "shielder", "name": "玛修", "lv": 100, "np": 1, "ces": []},
        {"cls": "pretender", "name": "堤丰", "lv": 100, "np": 1, "ces": []},
        {"cls": "", "slot": "", "empty": None, "name": "", "lv": 0, "np": 0,
         "icon": "cls_unknown.png", "ces": []},       # 撤下后残留的空壳
    ]
    out = grand_view.normalize_slots(seats)
    assert len(out) == 9
    assert {d["slot"] for d in out} == set(grand_view.GRAND_SLOTS)
    by_slot = {d["slot"]: d for d in out}
    assert by_slot["lancer"].get("empty") is True
    assert all(not str(s).startswith("x") for s in by_slot)

    html = grand_view.cards_html_board(seats)
    assert html.count('class="grow board"') == 1
    assert html.count('class="gbs"') == 9
    assert html.count('class="gbc gbvac"') == 1
    assert "cls_unknown.png" not in html
    assert 'class="gblv2">0<' not in html


def test_profile_and_journey_share_grand_board_css_and_card_backs():
    from pathlib import Path
    from core import account_card, journey_card
    from core.journey_card import TEMPLATE as JOURNEY_TEMPLATE

    profile_tpl = Path(account_card.PROFILE_TEMPLATE).read_text(encoding="utf-8")
    journey_tpl = JOURNEY_TEMPLATE.read_text(encoding="utf-8")
    assert "{{GRAND_CSS}}" in profile_tpl and "{{GRAND_CSS}}" in journey_tpl
    assert ".grow.board{" not in profile_tpl and ".grow.board{" not in journey_tpl

    phtml = account_card.profile_html({
        "name": "测试", "grand": [{"slot": "saber", "cls": "saber", "name": "A"}],
    })
    jhtml = journey_card.journey_html({
        "grand": [{"slot": "saber", "cls": "saber", "name": "A"}],
    })
    for html in (phtml, jhtml):
        assert "{{GRAND_CSS}}" not in html
        assert ".gbc .gbback{" in html
        assert "grand_saber_select.png" in html
        assert 'src=""' not in html


def test_ce_is_mb_prefers_limit_count():
    assert grand_view.ce_is_mb({"meta": {"limitCount": "4"}}) is True
    assert grand_view.ce_is_mb({"meta": {"limitCount": "3"}}) is False
    assert grand_view.ce_is_mb({"mb": True}) is True          # 旧快照回退
    assert grand_view.ce_is_mb({"bond": True}) is True        # 羁绊礼装恒满破


def test_extra_classes_share_ex_pool():
    from core import grand_view

    assert grand_view.grand_slot_of("shielder") == "ex"
    assert grand_view.grand_slot_of("moonCancer") == "ex"
    assert grand_view.grand_slot_of("pretender") == "ex"
    assert grand_view.grand_slot_of("beastII") == "ex"
    assert grand_view.grand_slot_of("saber") == "saber"


def test_normalize_slots_dedupes_and_pads():
    from core import grand_view

    seats = [{"cls": "saber", "name": "A"},
             {"cls": "shielder", "name": "B"},        # EX1
             {"cls": "pretender", "name": "D"}]       # EX2
    out = grand_view.normalize_slots(seats)
    slots = [d["slot"] for d in out]
    assert len(slots) == len(set(slots))               # 无重复
    assert len(out) == 9                               # 固定 9 席
    assert {"ex1", "ex2"} <= set(slots)

    # EX1 撞车时顺延到 EX2，不会多出一席
    extra = grand_view.normalize_slots(
        [{"cls": "shielder", "name": "B"}, {"cls": "moonCancer", "name": "C"}])
    assert len(extra) == 9
    assert len({d["slot"] for d in extra}) == 9


def test_old_snapshot_without_slot_still_single_row():
    """老快照没有 slot 字段时按职阶推断，不能被拆成两行。"""
    from core import grand_view

    html = grand_view.cards_html_board([{"cls": c, "name": c} for c in
                                        ("saber", "archer", "lancer", "rider",
                                         "caster", "assassin", "berserker",
                                         "shielder", "pretender")])
    assert html.count('class="grow board"') == 1


def _seven_regular():
    return [{"cls": c, "name": f"常规-{c}", "lv": 100, "np": 1, "ces": []}
            for c in ("saber", "archer", "lancer", "rider", "caster",
                      "assassin", "berserker")]


def test_two_ex2_servants_with_old_empty_ex1_placeholder_stay_single_row():
    """玩家给 EX2 放了两骑（旧档案为 ex1 补了空占位）时，两骑都进 EX 两席，不再挤到第 10 席。"""
    from core import grand_view

    old_model = _seven_regular() + [
        {"cls": "", "slot": "ex1", "empty": True, "name": "", "np": 0, "ces": []},
        {"cls": "pretender", "slot": "ex2", "name": "堤丰·厄斐墨", "lv": 120, "np": 5, "ces": []},
        {"cls": "beast", "slot": "ex2", "name": "Ｕ－奥尔加玛丽", "lv": 120, "np": 5, "ces": []},
    ]
    out = grand_view.normalize_slots(old_model)
    assert len(out) == 9
    slots = [d["slot"] for d in out]
    assert len(set(slots)) == 9 and set(slots) == set(grand_view.GRAND_SLOTS)
    by_slot = {d["slot"]: d for d in out}
    assert by_slot["ex1"]["name"] == "堤丰·厄斐墨"
    assert by_slot["ex2"]["name"] == "Ｕ－奥尔加玛丽"
    assert sum(1 for d in out if d.get("empty")) == 0

    html = grand_view.cards_html_board(old_model)
    assert html.count('class="grow board"') == 1
    assert html.count('class="gbs"') == 9
    assert "gbvac" not in html
    assert "x8" not in html


def test_two_ex1_classes_share_the_two_ex_slots():
    from core import grand_view

    seats = _seven_regular() + [
        {"cls": "shielder", "name": "玛修·基列莱特", "lv": 120, "np": 5, "ces": []},
        {"cls": "moonCancer", "name": "谜之代行者C.I.E.L", "lv": 120, "np": 5, "ces": []},
    ]
    out = grand_view.normalize_slots(seats)
    assert len(out) == 9
    assert [d.get("name") for d in out if d["slot"] in ("ex1", "ex2")] == [
        "玛修·基列莱特", "谜之代行者C.I.E.L"]
    html = grand_view.cards_html_board(seats)
    assert html.count('class="grow board"') == 1 and html.count('class="gbs"') == 9


def test_one_ex_servant_plus_empty_placeholder_pads_only_one_empty_ex_seat():
    from core import grand_view

    seats = _seven_regular() + [
        {"cls": "", "slot": "ex1", "empty": True, "name": "", "np": 0, "ces": []},
        {"cls": "beast", "slot": "ex2", "name": "Ｕ－奥尔加玛丽", "lv": 120, "np": 5, "ces": []},
    ]
    out = grand_view.normalize_slots(seats)
    assert len(out) == 9
    assert sum(1 for d in out if d.get("empty")) == 1
    ex = {d["slot"]: d for d in out if d["slot"] in ("ex1", "ex2")}
    assert ex["ex1"]["name"] == "Ｕ－奥尔加玛丽" or ex["ex2"]["name"] == "Ｕ－奥尔加玛丽"
    assert ex["ex1"].get("empty") or ex["ex2"].get("empty")

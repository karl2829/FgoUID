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


def test_empty_seat_shows_plain_card_back():
    html = grand_view._card_board({"slot": "ex1", "empty": True}, 0)
    assert "gbvac" in html
    assert "emblems/" not in html          # 空席不显示职阶纹章（EX 席可能对应多个职阶）


def test_ce_is_mb_prefers_limit_count():
    assert grand_view.ce_is_mb({"meta": {"limitCount": "4"}}) is True
    assert grand_view.ce_is_mb({"meta": {"limitCount": "3"}}) is False
    assert grand_view.ce_is_mb({"mb": True}) is True          # 旧快照回退
    assert grand_view.ce_is_mb({"bond": True}) is True        # 羁绊礼装恒满破

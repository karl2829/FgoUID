# -*- coding: utf-8 -*-
"""宝具名过长时按长度缩小字号，避免占两行。"""
from card import build


def _np(name: str) -> dict:
    return {"name": name, "name_jp": "", "rank": "A", "chips": [("Arts", "")],
            "effects": [], "note": ""}


def test_short_np_name_keeps_full_size():
    html = build.build_np(_np("誓约胜利之剑"))
    assert "font-size:34px" in html


def test_long_np_name_shrinks():
    html = build.build_np(_np("誕生の時きたれり、其は全てを修めるもの"))
    assert "font-size:30px" in html
    assert "font-size:34px" not in html


def test_very_long_np_name_shrinks_most():
    html = build.build_np(_np("螺湮城は存在せず、故に世の狂気に果ては無し"))
    assert "font-size:26px" in html

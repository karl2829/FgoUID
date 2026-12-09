# -*- coding: utf-8 -*-
from core.nickname import plain, to_html


def test_single_letter_color_is_parsed_and_stripped():
    assert to_html("[g]karl") == '<span style="color:#7ED957">karl</span>'
    assert plain("[g]karl") == "karl"


def test_hex_color_is_parsed():
    assert to_html("[FFC0CB]露娜") == '<span style="color:#FFC0CB">露娜</span>'


def test_multiple_tags_switch_color_and_escape_text():
    html = to_html("[r]红[b]蓝<&>")
    assert '<span style="color:#FF6B6B">红</span>' in html
    assert '<span style="color:#6CB6FF">蓝&lt;&amp;&gt;</span>' in html
    assert plain("[r]红[b]蓝<&>") == "红蓝<&>"


def test_unknown_tag_is_removed_not_shown():
    assert to_html("[x]karl") == "karl"

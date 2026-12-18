# -*- coding: utf-8 -*-
"""阵容 / 关卡配置 / 阵容操作三张卡统一公共骨架：外框、四角、金线、结束标、居中页脚。"""
from __future__ import annotations

from pathlib import Path

from core import quest_config_card as qc
from core import teams_action as ta
from core import teams_ui as tu

ROOT = Path(__file__).resolve().parent.parent
COMMON = (
    'class="top-gloss"', 'class="corner tl"', 'class="corner tr"',
    'class="corner bl"', 'class="corner br"', 'class="sheen"',
    'class="rule"', '<div class="orn"><i></i><b></b><i></i></div>',
    '<footer class="foot"><div class="l1">',
    "数据来源", "TYPE-MOON / FGO PROJECT",
)
TEMPLATES = ("teams_card2.html", "quest_config_card.html", "teams_action.html")


def _assert_common(html: str):
    assert "{{" not in html
    for token in COMMON:
        assert token in html, token
    assert html.rindex('class="orn"') < html.index("<footer")
    assert html.index('class="rule"') < html.index('class="orn"')


def test_three_templates_use_common_frame_tokens():
    for name in TEMPLATES:
        text = (ROOT / "templates" / name).read_text(encoding="utf-8")
        for token in ("--metal-ring:", "border-radius:20.5px", ".rule{", ".orn{", ".foot .l1{",
                      "justify-content:center"):
            assert token in text, (name, token)


def test_three_builders_emit_common_skeleton():
    q = qc.build_html(qc.build_model(1, 1, {"name": "测试关卡", "type": "event"}))
    _assert_common(q)

    t = tu.build_html({"name": "测试关卡", "war": "测试活动", "ap": 40,
                       "auto": False, "preview": False, "total": 0, "teams": []})
    _assert_common(t)

    a = ta.build_html({"quest": {"name": "测试关卡", "ap": 40}, "waves": [],
                       "team": {"idx": 1, "user": "tester", "up": 0, "seats": [], "mc": {}},
                       "turns": []})
    _assert_common(a)
    assert "关卡 123" not in a


def test_chaldea_cards_footer_sources_strict():
    q = qc.build_html(qc.build_model(1, 1, {"name": "测试关卡", "type": "event"}))
    assert "数据来源　fgo-wiki・Atlas Academy API　｜　版权所有　TYPE-MOON / FGO PROJECT" in q

    t = tu.build_html({"name": "测试关卡", "war": "测试活动", "ap": 40,
                       "auto": False, "preview": False, "total": 0, "teams": []})
    assert "数据来源　Chaldea　｜　版权所有　TYPE-MOON / FGO PROJECT" in t

    a = ta.build_html({"quest": {"name": "测试关卡", "ap": 40}, "waves": [],
                       "team": {"idx": 1, "user": "tester", "up": 0, "seats": [], "mc": {}},
                       "turns": []})
    assert ("数据来源　Chaldea・fgo-wiki・Atlas Academy API　｜　"
            "版权所有　TYPE-MOON / FGO PROJECT") in a
    for html in (q, t, a):
        assert "Chaldea（" not in html
        assert "Atlas Academy（" not in html
        assert "＋ Atlas" not in html


def test_settings_card_uses_common_skeleton_and_copyright_only_footer():
    """设置卡按通用模板骨架走；无数据来源，页脚只留版权所有。"""
    text = (ROOT / "templates" / "settings_card.html").read_text(encoding="utf-8")
    for token in ('class="top-gloss"', 'class="corner tl"', 'class="corner tr"',
                  'class="corner bl"', 'class="corner br"', 'class="sheen"',
                  'class="rule"', '<div class="orn"><i></i><b></b><i></i></div>',
                  '<footer class="foot"><div class="l1">版权所有　TYPE-MOON / FGO PROJECT</div></footer>',
                  ".rule{", ".orn{", ".foot .l1{", "justify-content:center"):
        assert token in text, token
    assert "数据来源" not in text
    assert "FGOUID 设置" not in text
    assert text.index('class="rule"') < text.index('class="orn"') < text.index('<footer class="foot">')

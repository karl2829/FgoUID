# -*- coding: utf-8 -*-
"""抽卡期望表格卡 HTML 投影回归。"""
from __future__ import annotations

from core import gacha_expectation as ge
from core import gacha_expectation_card as gc

CONTRACT = {
    "schema_version": 1,
    "verified_at": "2026-12-28",
    "sources": [{"id": "test"}],
    "unverified": [],
    "pickup_rates": {
        "servant": {
            "5": {"1": 0.008},
            "4": {"1": 0.021},
        },
    },
    "summon": {
        "ten_pull": {"cost_quartz": 30, "base_draws": 10, "bonus_draws": 1, "total_draws": 11},
    },
    "pity": {
        "scope": "limited_pickup",
        "target": "featured_5star_servant",
        "threshold_summons": 330,
        "equivalent_cost_quartz_at_ten_pull": 900,
    },
}


def test_five_star_card_html():
    model = ge.build(5, contract=CONTRACT)
    html = gc.build_html(model)
    assert "{{" not in html
    assert "抽卡期望 · 五星" in html
    assert "目标 6 份 · 单抽 UP 0.80% · 330 抽保底（900 石）" in html
    assert "目标数量" in html and "10%" in html and "100%" in html
    assert "期望抽数" in html and "圣晶石数" in html
    assert html.count('class="gtr') == 7  # 表头 + 6 行
    assert "1980" in html and "697.04" in html and "1914.7" in html
    assert "满配硬币 900" in html and "6 份 540 + 14 绊 360 = 900" in html
    assert "fgo-wiki" in html and "TYPE-MOON" in html
    assert "{{" not in html
    assert "数据截至" not in html
    assert "登录快照" not in html


def test_four_star_card_html_has_no_guarantee():
    model = ge.build(4, contract=CONTRACT)
    html = gc.build_html(model)
    assert "{{" not in html
    assert "抽卡期望 · 四星" in html
    assert html.count('class="gtr') == 11  # 表头 + 10 行
    assert "无 330 抽保底" in html
    assert 'class="gc guard na">—</div>' in html
    assert "476.19" in html and "1312.3" in html
    assert "满配硬币 900" in html and "限定 4★" in html
    assert "数据截至" not in html


def test_card_footer_and_template_skeleton():
    assert gc.FOOT == "数据来源　fgo-wiki　｜　版权所有　TYPE-MOON / FGO PROJECT"
    tpl = gc.TEMPLATE.read_text(encoding="utf-8")
    assert '<div class="inner">' in tpl
    assert "--bg-top" in tpl and "--bg-base" in tpl and "--bg-bottom" in tpl
    for key in gc._FILL_KEYS:
        assert "{{%s}}" % key in tpl

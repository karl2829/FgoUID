# -*- coding: utf-8 -*-
"""素材掉落卡：HTML 投影、占位符、降级文字与来源页脚。"""
from __future__ import annotations

from core import material_drop_card as card


def _model(**kw):
    m = {
        "item": {"id": 6512, "name": "龙之牙", "name_jp": "竜の牙",
                 "name_region": "CN", "type": "skillLvUp",
                 "icon": "https://static.atlasacademy.io/CN/Items/6512.png"},
        "rows": [{
            "quest_id": 93000306, "phase": 3,
            "name": "龙们的乐园", "war": "封锁终局四海 俄刻阿诺斯",
            "consume": 14, "runs": 1528, "num": 1,
            "drop_expected": 0.6014, "expected_per_run": 0.6014,
            "ap_per_item": 23.275,
        }],
        "total_rows": 1, "qualified_rows": 1, "low_sample": False,
        "min_runs": 100, "top_n": 5, "drop_region": "JP",
    }
    m.update(kw)
    return m


def test_html_contains_cn_name_rows_and_footer():
    html = card.build_html(_model(icon_asset="matitem_6512_test.png"))
    assert "{{" not in html
    assert "龙之牙" in html and "龙们的乐园" in html
    assert "AP / 个" in html and "23.3" in html
    assert "样本 1,528 次" in html
    assert "以日服自由本掉落样本估算 · 非官方概率" in html
    assert "数据来源　fgo-wiki・Atlas Academy API　｜　版权所有　TYPE-MOON / FGO PROJECT" in html


def test_jp_only_item_badge():
    m = _model()
    m["item"]["name_region"] = "JP"
    m["item"]["name"] = "未来素材"
    html = card.build_html(m)
    assert "日服素材" in html and "国服名称待实装" in html


def test_empty_and_low_sample_states():
    html = card.build_html(_model(rows=[], low_sample=False))
    assert "当前没有可用的常驻自由本掉落样本" in html
    html = card.build_html(_model(low_sample=True))
    assert "样本不足 100 次" in html
    text = card.format_text(_model(low_sample=True))
    assert "龙之牙" in text and "样本不足 100 次" in text and "非官方概率" in text
    empty = card.format_text(_model(rows=[]))
    assert "当前没有可用的常驻自由本掉落样本" in empty


def test_text_fallback_keeps_cn_name_and_values():
    text = card.format_text(_model())
    assert "龙之牙" in text
    assert "龙们的乐园" in text
    assert "AP 14" in text and "23.3 AP/个" in text and "样本 1,528 次" in text

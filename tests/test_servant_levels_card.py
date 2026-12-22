# -*- coding: utf-8 -*-
"""我的从者等级卡：分节、等级徽章、9 个一行、页脚。"""
from __future__ import annotations

from core import servant_levels as sl
from core import servant_levels_card as sc


def _model(n=4):
    def info(ids):
        return {int(i): {"svt_id": int(i), "name": f"从者{i}", "cls": "saber",
                         "rarity": 5, "cno": int(i)} for i in ids}
    old = sl._servant_rows
    sl._servant_rows = info
    try:
        return sl.build({"usv_raw": {str(i): {"lv": 120 if i == 1 else 100}
                                     for i in range(1, n + 1)}}, saved_at=1)
    finally:
        sl._servant_rows = old


def test_card_html_sections_and_badge():
    html = sc.card_html(_model())
    assert "从者等级" in html
    assert "120 级" in html and "100 级" in html
    assert "Lv.120" in html and "Lv.100" in html
    assert "数据截至" in html
    assert "游戏登录快照・fgo-wiki" in html
    assert "{{" not in html


def test_cells_wrap_nine_per_row():
    html = sc.card_html(_model(10))
    assert html.count('class="cell"') == 10
    assert html.count('class="wrow"') == 2


def test_missing_model_does_not_crash():
    html = sc.card_html({"missing": True})
    assert "从者数据还没同步" in html
    assert "{{" not in html


def test_owner_block_on_level_card():
    def info(ids):
        return {int(i): {"svt_id": int(i), "name": f"从者{i}", "cls": "saber",
                         "rarity": 5, "cno": int(i)} for i in ids}
    old = sl._servant_rows
    sl._servant_rows = info
    try:
        model = sl.build({"usv_raw": {"1": {"lv": 120}}}, owner={
            "name": "卡尔", "uid": "100000000001",
            "face": "face_100100.png", "face_url": "https://example/face.png",
            "push_name": "阿尔托莉雅",
        })
    finally:
        sl._servant_rows = old
    html = sc.card_html(model)
    assert "卡尔" in html and "UID 100000000001" in html
    assert "中意从者" not in html
    assert "face_100100.png" in html
    assert html.find("从者等级") < html.find('class="owner-row"') < html.find('class="chips"') < html.find('class="scope"')


def test_common_template_decorations_and_orn():
    html = sc.card_html(_model())
    assert 'class="top-gloss"' in html
    assert 'class="corner tl"' in html and 'class="corner br"' in html
    assert 'class="sheen"' in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html
    assert html.rindex('class="orn"') < html.index("<footer")


def test_beast_eresh_uses_beast_icon_not_missing_file():
    def info(ids):
        return {3300200: {"svt_id": 3300200, "name": "埃列什基伽勒",
                          "cls": "beasteresh", "rarity": 5, "cno": 404}}
    old = sl._servant_rows
    sl._servant_rows = info
    try:
        model = sl.build({"usv_raw": {"3300200": {"lv": 120}}}, saved_at=1)
    finally:
        sl._servant_rows = old
    html = sc.card_html(model)
    assert "../assets/cls_beast.png" in html
    assert "cls_beasteresh" not in html

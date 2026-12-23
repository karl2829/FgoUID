# -*- coding: utf-8 -*-
"""我的道具卡面：分组网格、图标占位、身份条/日期/页脚与文字降级。"""
from __future__ import annotations

from core import item_list, item_list_card


def _model(monkeypatch, items=None, base=None):
    table = {
        2: {"name": "圣晶石", "name_jp": "聖晶石", "type": "stone",
            "icon": "https://static.atlasacademy.io/CN/Items/6.png"},
        46: {"name": "纯净棱镜", "name_jp": "ピュアプリズム", "type": "purePri",
             "icon": "https://static.atlasacademy.io/CN/Items/46.png"},
        3: {"name": "魔力棱镜", "name_jp": "マナプリズム", "type": "mana",
            "icon": ""},
    }
    monkeypatch.setattr(item_list, "_load_item_table", lambda: table)
    owner = {"name": "测试御主", "name_html": "测试御主", "uid": "1000000000",
             "region_cn": "安卓", "face": "", "face_url": "", "push_name": ""}
    meta = {"items_raw": items if items is not None else {"46": 1646, "9999": 7}}
    profile = {"base": base if base is not None else {"mana": 200706, "free_stone": 1122}}
    return item_list.build(meta, profile, saved_at=1797969600, owner=owner)


def test_card_html_has_sections_items_counts_and_sources(monkeypatch):
    m = _model(monkeypatch)
    html = item_list_card.card_html(m)
    assert "我 的 道 具" in html and "持有道具一览" in html
    assert "测试御主" in html and "UID 1000000000" in html
    assert "<b>1</b> 类" in html and "<b>3</b> 种道具" in html
    assert "货币与资源" in html
    assert "未收录" not in html and "从者硬币" not in html and "活动与道具" not in html
    assert "纯净棱镜" in html and "1,646" in html
    assert "圣晶石（免费）" in html and "1,122" in html
    assert "魔力棱镜" in html and "200,706" in html
    assert "未收录道具 #9999" not in html
    assert "全量展示数量大于 0 的道具" not in html
    assert "按道具类型分组" not in html
    assert "圣晶石" not in html or "圣晶石（免费）" in html
    assert "游戏登录快照・fgo-wiki・Atlas Academy API" in html
    assert "TYPE-MOON / FGO PROJECT" in html
    assert "{{" not in html
    assert 'src=""' not in html


def test_missing_icon_is_placeholder_and_no_img(monkeypatch):
    m = _model(monkeypatch)
    html = item_list_card.card_html(m, available_icons=set())
    assert '<div class="no">?</div>' in html
    assert "../assets/item_" not in html
    assert 'src=""' not in html


def test_icon_only_when_asset_available(monkeypatch):
    m = _model(monkeypatch)
    icon = next(it["icon"] for g in m["groups"] for it in g["items"] if it["id"] == 46)
    html = item_list_card.card_html(m, available_icons={icon})
    assert f'src="../assets/{icon}"' in html
    assert html.count('<div class="no">?</div>') == 2  # id2 未下载 + id3 无 icon_url


def test_card_handles_missing_and_empty(monkeypatch):
    empty = item_list.build({"items_raw": {}}, {})
    html = item_list_card.card_html(empty)
    assert "当前没有数量大于 0 的道具" in html
    assert "<b>0</b> 类" in html
    assert "游戏登录快照" in html
    html2 = item_list_card.card_html({"missing": True})
    assert "道具数据还没同步" in html2
    assert "{{" not in html2


def test_card_stale_time_mark(monkeypatch):
    m = _model(monkeypatch)
    m["saved_at"] = 0
    html = item_list_card.card_html(m)
    assert 'class="at warn"' in html
    assert "上次同步" in html

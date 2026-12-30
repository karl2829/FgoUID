# -*- coding: utf-8 -*-
"""年卡「年度 UP 投入」：单五星 UP 聚合、排除规则与前 15 展示。"""
from __future__ import annotations


def _rep(**kw):
    base = {"userGame": [{"userId": 1, "name": "测试", "lv": 1}], "userItem": [],
            "userSvt": [], "userSvtCollection": [], "userGacha": [], "userQuest": [],
            "userDeck": []}
    base.update(kw)
    return base


def test_year_up_investment_aggregates_reruns_excludes_non_up_pools():
    from core.account_card import year_up_investment

    model = {
        "mode": "year",
        "year_pool_draws": [
            {"gid": 1, "draws": 100},
            {"gid": 2, "draws": 60},
            {"gid": 3, "draws": 11},     # 福袋
            {"gid": 4, "draws": 40},     # 多五星 UP
            {"gid": 5, "draws": 30},     # 特殊：无 UP
            {"gid": 6, "draws": 20},     # 常驻
            {"gid": 7, "draws": 80},     # 另一名单五星 UP（带四星）
        ],
        "year_pools": [
            {"gid": 1, "cards": [
                {"svt_id": 100, "count": 2, "from": "coll", "pool_id": 1}]},
            {"gid": 2, "cards": [
                {"svt_id": 100, "count": 1, "from": "svt", "pool_id": 2}]},
            {"gid": 7, "cards": [
                {"svt_id": 200, "count": 1, "from": "coll", "pool_id": 7}]},
        ],
    }
    gacha = {
        1: {"kind": "限定", "featured": {100}},
        2: {"kind": "限定", "featured": {100, 201}},   # 201 是四星
        3: {"kind": "福袋", "featured": {100, 400}},
        4: {"kind": "限定", "featured": {100, 101}},   # 两个五星 UP
        5: {"kind": "特殊", "featured": set()},
        6: {"kind": "常驻", "featured": {100}},
        7: {"kind": "限定", "featured": {200}},
    }
    svt = {
        100: {"name": "目标A", "rarity": 5},
        101: {"name": "多UP另一名", "rarity": 5},
        200: {"name": "目标B", "rarity": 5},
        201: {"name": "四星UP", "rarity": 4},
    }
    rows = year_up_investment(model, gacha, svt)
    assert [r["svt_id"] for r in rows] == [100, 200]
    a = rows[0]
    assert a["draws"] == 160                       # 100 + 60；福袋/多UP/特殊/常驻不计
    assert a["output"] == {"count": None}          # 有一次数量不能确认
    b = rows[1]
    assert b["draws"] == 80 and b["output"] == {"count": 1}


def test_year_up_obtain_states_from_archive_grid():
    from core.account_card import year_up_investment

    model = {
        "mode": "year",
        "grid": [{"svt_id": 100, "np": 4}, {"svt_id": 200, "np": 5}],
        "year_pool_draws": [
            {"gid": 1, "draws": 10},
            {"gid": 2, "draws": 20},
            {"gid": 3, "draws": 5},
        ],
        "year_pools": [],
    }
    gacha = {
        1: {"kind": "限定", "featured": {100}},
        2: {"kind": "限定", "featured": {200}},
        3: {"kind": "限定", "featured": {300}},
    }
    svt = {i: {"name": f"目标{i}", "rarity": 5} for i in (100, 200, 300)}
    rows = {r["svt_id"]: r for r in year_up_investment(model, gacha, svt)}
    assert rows[100]["output"] is None and rows[100]["obtain"] == "no"
    assert rows[200]["output"] is None and rows[200]["obtain"] == "uncertain"
    assert rows[300]["output"] is None and rows[300]["obtain"] == "no"
    no_grid = dict(model)
    no_grid.pop("grid")
    rows = {r["svt_id"]: r for r in year_up_investment(no_grid, gacha, svt)}
    assert rows[100]["obtain"] == "uncertain"


def test_year_up_card_shows_top15_and_hides_recent_pool_section():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    rows = [
        {"svt_id": 100 + i, "name": f"UP{i + 1}", "draws": 1000 - i * 10,
         "face": f"face_{100 + i}.png", "face_url": f"https://example.invalid/{i}.png",
         "output": None}
        for i in range(16)
    ]
    html = card_html(m, up_rows=rows)
    assert '<div class="t">年度 UP 投入</div>' in html
    assert "TOP 15 / 共 16 位" in html
    assert "UP15" in html and "UP16" not in html
    assert '<div class="t">近期卡池</div>' not in html
    assert "upfill" in html and "upbar" not in html


def test_year_up_output_count_only_when_confirmed():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    rows = [
        {"svt_id": 101, "name": "确认数量", "draws": 30, "face": "face_101.png",
         "face_url": "https://example.invalid/a.png", "output": {"count": 2}},
        {"svt_id": 102, "name": "数量不明", "draws": 20, "face": "face_102.png",
         "face_url": "https://example.invalid/b.png", "output": {"count": None}},
        {"svt_id": 103, "name": "未抽到目标", "draws": 10, "face": "face_103.png",
         "face_url": "https://example.invalid/c.png", "output": None, "obtain": "no"},
        {"svt_id": 104, "name": "确认缺失", "draws": 5, "face": "face_104.png",
         "face_url": "https://example.invalid/d.png", "output": None, "obtain": "uncertain"},
    ]
    html = card_html(m, up_rows=rows)
    assert '<span class="ucnt">×2</span>' in html
    assert '<div class="uo"><img src="../assets/face_102.png"></div>' in html
    assert '<div class="uo miss"><img src="../assets/face_103.png"></div>' in html
    assert '<div class="upout"><div class="uo"' not in html.split("face_104.png", 1)[0][-40:]
    assert 'face_104.png' in html                      # 左侧目标头像仍显示
    assert '<div class="uo miss"><img src="../assets/face_104.png"></div>' not in html
    assert '<div class="uo"><img src="../assets/face_104.png"></div>' not in html


def test_all_record_card_does_not_render_up_investment():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "all")
    html = card_html(m)
    assert '<div class="t">年度 UP 投入</div>' not in html

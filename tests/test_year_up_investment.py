# -*- coding: utf-8 -*-
"""年卡 UP 投入聚合；五星统计按从者合并，年度 UP 投入保留独立区块。"""
from __future__ import annotations

import time


def _ts(y, m, d=15):
    return int(time.mktime((y, m, d, 12, 0, 0, 0, 0, -1)))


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
        1: {"kind": "限定", "featured": {100}, "name": "池一"},
        2: {"kind": "限定", "featured": {100, 201}, "name": "池二"},   # 201 是四星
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
    assert [(x["gid"], x["draws"], x["name"]) for x in a["pool_draws"]] == [
        (1, 100, "池一"), (2, 60, "池二")]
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


def test_year_card_shows_top10_up_investment():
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
    assert "TOP 10 / 共 16 位" in html
    assert "UP10" in html and "UP11" not in html
    assert '<div class="t">近期卡池</div>' not in html
    assert "upfill" in html and "upbar" not in html


def test_compact_up_group_shows_merged_draws():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["year_pools"] = [{
        "kind": "限定", "gid": 1, "name": "池", "draws": 30,
        "ts": 1, "cards": [{
            "svt_id": 101, "name": "确认数量", "count": 2,
            "face": "face_101.png", "ts": 1, "src": "up", "from": "coll",
        }],
    }]
    html = card_html(m, up_rows=[
        {"svt_id": 101, "name": "确认数量", "draws": 30,
         "face": "face_101.png", "output": {"count": 2},
         "pool_draws": [
             {"gid": 900001, "name": "池一", "draws": 20},
             {"gid": 900002, "name": "池二", "draws": 10},
         ]},
    ])
    assert '<div class="yspools">' in html
    assert '<div class="yspoolframe">' in html
    assert '<div class="ysitem">' in html
    assert '<span class="yscount ysctop">×2</span>' in html
    assert '<span class="yssrc up">UP</span>' in html
    assert '<div class="yspooldraw">30抽</div>' in html
    assert 'class="ysname"' not in html
    assert '<div class="uppools">' in html
    assert '池一</span><b>20</b><s>抽</s>' in html
    assert '池二</span><b>10</b><s>抽</s>' in html
    assert '<div class="t">年度 UP 投入</div>' in html


def test_year_up_card_shows_share_and_hides_explainer():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["monthly_draws"] = {"2026-01": 2000}
    html = card_html(m, up_rows=[
        {"svt_id": 101, "name": "目标A", "draws": 500,
         "face": "face_101.png", "output": None, "obtain": "uncertain"},
    ])
    assert '<span class="uppct">占总抽 25.0%</span>' in html
    assert '<div class="uprank">1</div>' in html
    assert '<span class="ucnt">未确认</span>' in html
    assert 'class="upout"' not in html
    assert "仅统计单一五星" not in html
    assert "数据汇总有" not in html


def test_unknown_source_card_does_not_claim_up_output():
    """来源未识别的从者不能把 UP 池投入硬套到这张卡上；年度 UP 仍未出。"""
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["year_pools"] = [{
        "kind": "未知", "gid": 0, "name": "来源未确定", "draws": 0,
        "ts": _ts(2026, 8, 4), "cards": [{
            "svt_id": 901900, "name": "梅塔特隆·贞德", "count": 1,
            "face": "face_901900.png", "ts": _ts(2026, 8, 4),
            "src": "unknown", "from": "coll",
        }],
    }]
    html = card_html(m, up_rows=[{
        "svt_id": 901900, "name": "梅塔特隆·贞德", "draws": 374,
        "face": "face_901900.png", "output": None, "obtain": "no",
    }])
    assert "UP 374抽" not in html
    assert '<span class="yssrc normal">常驻</span>' in html
    assert '<div class="ysdraw">—</div>' in html
    assert ">374<" in html                    # 年度 UP 投入仍显示 374 抽
    assert "未出" in html
    assert "梅塔特隆·贞德" in html


def test_off_banner_gets_wai_badge_without_fake_up_draws():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["year_pools"] = [{
        "kind": "限定", "gid": 2, "name": "别的池", "draws": 20,
        "ts": 1, "cards": [{
            "svt_id": 102, "name": "歪出来的", "count": 1,
            "face": "face_102.png", "ts": 1, "src": "off", "from": "coll",
        }],
    }]
    html = card_html(m, up_rows=[{
        "svt_id": 102, "name": "歪出来的", "draws": 100,
        "face": "face_102.png", "output": None, "obtain": "no",
    }])
    assert '<span class="yssrc off">歪</span>' in html
    assert '<div class="yspooldraw">20抽</div>' in html
    assert '<span class="ysoff">歪</span>' not in html
    assert "UP 100抽" not in html


def test_normal_source_gets_changzhu_badge():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["year_pools"] = [{
        "kind": "常驻", "gid": 3, "name": "剧情召唤", "draws": 10,
        "ts": 1, "cards": [{
            "svt_id": 104, "name": "大象神", "count": 1,
            "face": "face_104.png", "ts": 1, "src": "normal", "from": "coll",
        }],
    }]
    html = card_html(m, up_rows=[{
        "svt_id": 104, "name": "大象神", "draws": 100,
        "face": "face_104.png", "output": None, "obtain": "no",
    }])
    assert '<span class="yssrc normal">常驻</span>' in html
    assert '<div class="yspooldraw">10抽</div>' in html
    assert "UP 100抽" not in html


def test_mixed_up_and_off_copies_keep_both_markers():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["year_pools"] = [{
        "kind": "限定", "gid": 1, "name": "UP池", "draws": 30,
        "ts": 1, "cards": [
            {"svt_id": 103, "name": "混合", "count": 1,
             "face": "face_103.png", "ts": 1, "src": "up", "from": "coll"},
            {"svt_id": 103, "name": "混合", "count": 1,
             "face": "face_103.png", "ts": 2, "src": "off", "from": "coll"},
        ],
    }]
    html = card_html(m, up_rows=[{
        "svt_id": 103, "name": "混合", "draws": 30,
        "face": "face_103.png", "output": {"count": 1},
    }])
    assert '<span class="yssrc up">UP</span>' in html
    assert '<span class="yscount ysctop">×2</span>' in html
    assert '<div class="yspooldraw">30抽</div>' in html
    assert '<span class="ysoff">歪</span>' not in html


def test_up_output_matches_unassigned_card_by_pool_window():
    from core.account_card import year_up_investment

    model = {
        "mode": "year",
        "year_pool_draws": [{"gid": 1, "draws": 30}],
        "year_pools": [{
            "gid": 0, "cards": [{
                "svt_id": 100, "count": 1, "ts": _ts(2026, 4, 15),
                "from": "coll", "pool_id": 0,
            }],
        }],
    }
    gacha = {1: {"kind": "限定", "featured": {100},
                 "started_at": _ts(2026, 4, 1), "ended_at": _ts(2026, 4, 30)}}
    svt = {100: {"name": "目标", "rarity": 5}}
    rows = year_up_investment(model, gacha, svt)
    assert rows[0]["output"] == {"count": 1}


def test_load_year_up_meta_keeps_pool_windows():
    from core import account_card

    gmeta, _ = account_card._load_year_up_meta([5003266])
    info = gmeta.get(5003266)
    assert info is not None
    assert int(info.get("started_at") or 0) > 0
    assert int(info.get("ended_at") or 0) > 0


def test_all_record_card_does_not_render_up_investment():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "all")
    html = card_html(m)
    assert '<div class="t">年度 UP 投入</div>' not in html


def test_two_normal_chars_from_same_pool_share_source_draw_count():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["year_pools"] = [{
        "kind": "常驻", "gid": 3, "name": "剧情召唤", "draws": 100,
        "ts": 1, "cards": [
            {"svt_id": 104, "name": "常驻A", "count": 1,
             "face": "face_104.png", "ts": 1, "src": "normal", "from": "coll"},
            {"svt_id": 105, "name": "常驻B", "count": 1,
             "face": "face_105.png", "ts": 2, "src": "normal", "from": "coll"},
        ],
    }]
    html = card_html(m, up_rows=[])
    assert html.count('<div class="yspooldraw">100抽</div>') == 1
    assert html.count('<div class="ysitem">') == 2
    assert '<img src="../assets/face_104.png">' in html
    assert '<img src="../assets/face_105.png">' in html


def test_up_pool_chips_show_first_three_and_aggregate_rest():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    rows = [{
        "svt_id": 101, "name": "目标", "draws": 150,
        "face": "face_101.png", "output": {"count": 1},
        "pool_draws": [
            {"gid": 900001, "name": "池一", "draws": 10, "ts": _ts(2026, 2, 1)},
            {"gid": 900002, "name": "池二", "draws": 20, "ts": _ts(2026, 3, 1)},
            {"gid": 900003, "name": "池三", "draws": 30, "ts": _ts(2026, 4, 1)},
            {"gid": 900004, "name": "池四", "draws": 40, "ts": _ts(2026, 5, 1)},
            {"gid": 900005, "name": "池五", "draws": 50, "ts": _ts(2026, 6, 1)},
        ],
    }]
    html = card_html(m, up_rows=rows)
    assert '池一</span><b>10</b><s>抽</s>' in html
    assert '池二</span><b>20</b><s>抽</s>' in html
    assert '池三</span><b>30</b><s>抽</s>' in html
    assert '池四' not in html and '池五' not in html
    assert '…等2个卡池90抽' in html
    assert 10 + 20 + 30 + 90 == 150


def test_year_up_investment_includes_multi_and_special_pools_with_cards():
    """推断用到的多 UP / 特殊池也必须出现在年度 UP 投入，且只列实际出卡的角色。"""
    from core.account_card import year_up_investment

    model = {
        "mode": "year",
        "year_pool_draws": [
            {"gid": 11, "draws": 57},
            {"gid": 12, "draws": 30},
        ],
        "year_pools": [
            {"gid": 11, "cards": [
                {"svt_id": 100, "count": 1, "from": "coll", "pool_id": 11}]},
            {"gid": 12, "cards": [
                {"svt_id": 200, "count": 2, "from": "coll", "pool_id": 12}]},
        ],
    }
    gacha = {
        11: {"kind": "限定", "featured": {100, 101}, "name": "多UP池"},
        12: {"kind": "特殊", "featured": set(), "available": {200, 201},
             "name": "特殊池"},
    }
    svt = {
        100: {"name": "目标A", "rarity": 5},
        101: {"name": "多UP另一名", "rarity": 5},
        200: {"name": "目标B", "rarity": 5},
        201: {"name": "特殊池另一名", "rarity": 5},
    }
    rows = {r["svt_id"]: r for r in year_up_investment(model, gacha, svt)}
    assert set(rows) == {100, 200}
    assert rows[100]["draws"] == 57
    assert rows[200]["draws"] == 30
    assert rows[100]["output"] == {"count": 1}
    assert rows[200]["output"] == {"count": 2}
    assert [x["gid"] for x in rows[200]["pool_draws"]] == [12]


def test_closed_history_up_pool_without_card_is_no_not_uncertain():
    """闭合历史模型里，UP 池无卡就是 0 个，不能仍显示未确认。"""
    from core.account_card import year_up_investment

    model = {
        "mode": "year",
        "_history_model": True,
        "_historical_rebuild": True,
        "grid": [{"svt_id": 100, "np": 5}],
        "year_pool_draws": [{"gid": 1, "draws": 337}],
        "year_pools": [],
    }
    gacha = {1: {"kind": "限定", "featured": {100}, "name": "池"}}
    svt = {100: {"name": "目标", "rarity": 5}}
    rows = year_up_investment(model, gacha, svt)
    assert len(rows) == 1
    assert rows[0]["output"] is None
    assert rows[0]["obtain"] == "no"


def test_2025_missing_featured_overrides():
    """Atlas 缺名单的 2025 池/福袋要有手工补录，不能把限定角色归到别的池。"""
    from core.gacha_featured import load

    ov = load()
    assert 703600 in ov.get(5002783, set())   # 宫本武藏（狂战士）
    assert 1001500 in ov.get(5002776, set())  # 言峰绮礼（福袋 2025 白·A全体宝具②）
    assert len(ov.get(5002776, set())) >= 3   # 福袋完整 5★ 名单，不是只补一张
    assert 205000 in ov.get(5002931, set())   # Destiny Order 2025 全量
    assert ov.get(5001401) == {203200}          # 2020 Serva 每日替换：弓贞
    assert ov.get(5002647) == {1101500}         # 尼托克丽丝 Alter
    assert len(ov.get(5001261, set())) >= 100   # 2020 福袋完整名单
    assert ov.get(5002454) == {901400}          # 处暑纪念：斯卡哈·斯卡蒂（Ruler）
    # 2023 新年每日替换：每个池只保留当天 UP，不能用七日并集
    assert ov.get(5002293) == {2500900}
    assert ov.get(5002294) == {301300}
    assert ov.get(5002295) == {102900}
    assert ov.get(5002296) == {1101000}
    assert ov.get(5002297) == {400200}
    assert ov.get(5002298) == {500900}
    assert ov.get(5002299) == {602500}
    assert ov.get(5002546) == {1001500}         # 2024 新年：格里戈里·拉斯普京
    assert ov.get(5002744) == {105900}          # 2025 新年：大和武尊（原为空）
    assert ov.get(5002748) == {1001600}         # 2025 新年：幼体／提亚马特
    assert ov.get(5002795) == {405500}          # 2025 情人节：安德洛墨达单独
    assert ov.get(5002329) == {1001100}         # 2023 情人节：巴泽特单独
    assert ov.get(5002332) == {302000}          # 2023 情人节：阿尔托莉雅（Lancer）
    assert ov.get(5002346) == {100100}          # 2023 情人节：阿尔托莉雅（Saber）


def test_same_pool_up_and_off_cards_share_one_boxed_footer():
    """同一池不同来源按从者合并，不再显示卡池框。"""
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2024
    m["mode"] = "year"
    m["year_pools"] = [{
        "kind": "限定", "gid": 7001, "name": "德拉科推荐召唤", "draws": 299,
        "ts": 1, "cards": [
            {"svt_id": 1001900, "name": "德拉科", "count": 5,
             "face": "face_1001900.png", "ts": 2, "src": "up", "from": "coll"},
            {"svt_id": 403800, "name": "奥德修斯", "count": 1,
             "face": "face_403800.png", "ts": 1, "src": "off", "from": "coll"},
        ],
    }]
    html = card_html(m, up_rows=[
        {"svt_id": 1001900, "name": "德拉科", "draws": 299,
         "face": "face_1001900.png", "output": {"count": 5}},
    ])
    assert html.count('<div class="yspool">') == 1
    assert html.count('<div class="yspooldraw">299抽</div>') == 1
    assert '<span class="yssrc up">UP</span>' in html
    assert '<span class="yssrc off">歪</span>' in html
    assert '<span class="yscount ysctop">×5</span>' in html
    assert '<span class="yscount ysctop">×1</span>' in html
    assert '<div class="ysdraw">' not in html
    assert '池299抽' not in html


def test_estimated_cards_show_conditional_probability_and_split_stacks():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["_historical_rebuild"] = True
    m["_history_model"] = True
    m["year_pools"] = [{
        "kind": "限定", "gid": 1, "name": "池", "draws": 30,
        "ts": 1, "cards": [
            {"svt_id": 101, "name": "推定角色", "count": 2,
             "face": "face_101.png", "ts": 1, "src": "up", "from": "coll",
             "est": True, "conf": 0.61},
            {"svt_id": 102, "name": "固定角色", "count": 2,
             "face": "face_102.png", "ts": 1, "src": "up", "from": "coll",
             "est": False, "conf": 1.0},
        ],
    }]
    html = card_html(m, up_rows=[])
    # 推定副本拆成单张、每张显示「概率N%」；固定副本保留 ×2 且不显示概率。
    assert html.count('class="ysprob">概率61%</span>') == 2
    assert 'class="yssrc up">UP</span>' in html
    assert '推定UP' not in html
    assert '×2' in html
    assert '×1' in html
    assert '年度重建' not in html and '年度配额' not in html
    assert '右下角「概率N%」' in html


def test_bag_estimated_cards_show_probability_self_fixed_does_not():
    from core.account_card import card_html, card_model

    m = card_model(_rep(), {}, "year")
    m["year"] = 2026
    m["mode"] = "year"
    m["_historical_rebuild"] = True
    m["_history_model"] = True
    m["year_pools"] = [
        {"kind": "福袋", "gid": 9001, "name": "福袋召唤2026（红·四骑士·A宝具【贰】）", "draws": 22, "ts": 1,
         "cards": [{
             "svt_id": 201, "name": "袋A", "count": 2,
             "face": "face_201.png", "ts": 1, "src": "bag", "from": "coll",
             "est": True, "conf": 0.4,
         }]},
        {"kind": "自选", "gid": 0, "name": "自选", "draws": 0, "ts": 2,
         "cards": [{
             "svt_id": 202, "name": "自选B", "count": 1,
             "face": "face_202.png", "ts": 2, "src": "self", "from": "coll",
             "est": False, "conf": 0.85,
         }]},
        {"kind": "赠送", "gid": 0, "name": "赠送", "draws": 0, "ts": 0,
         "cards": [{
             "svt_id": 2801200, "name": "所罗门", "count": 1,
             "face": "face_2801200.png", "ts": 0, "src": "gift", "from": "coll",
             "est": False, "conf": 0.8,
         }]},
    ]
    html = card_html(m, up_rows=[])
    assert html.count('class="yssrc bag">福袋</span>') == 2
    assert html.count('class="ysprob">概率40%</span>') == 2
    assert '2026福袋·红四骑士A贰' in html
    assert '福袋召唤2026（红·四骑士·A宝具【贰】）' not in html
    assert '赠送 / 自选' in html
    # 2026 赠送所罗门与自选共用「全世界1亿下载突破纪念」活动名。
    assert '全世界1亿下载突破纪念' in html
    assert '推定福袋' not in html and '推定自选' not in html
    # 自选/赠送是模型硬推断，不伪造概率；只有福袋两处概率标签。
    assert html.count('class="ysprob"') == 2

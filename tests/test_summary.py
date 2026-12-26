# -*- coding: utf-8 -*-
"""年终总结 V5：开放窗口、抽卡口径回归、旅程全勤、战历、XP 归因与模板填充。"""
from __future__ import annotations

from datetime import datetime

import pytest

from core import summary
from core import summary_card
from core.summary_card import summary_html
from core.summary_battles import build_battles


def _model(**over) -> dict:
    """最小年度记录模型（字段与 account_card.card_model 对齐）。"""
    m = {
        "year": 2026,
        "mode": "year",
        "name": "测试御主",
        "lv": 186,
        "uid": "000000001",
        "seq_days": 100,
        "grid_year": [
            {"svt_id": 100, "name": "阿尔托莉雅", "count": 2, "pool_id": 1,
             "ts": datetime(2026, 1, 5).timestamp()},
            {"svt_id": 200, "name": "摩根", "count": 1, "pool_id": 2,
             "ts": datetime(2026, 8, 8).timestamp()},
        ],
        "monthly_draws": {"2026-01": 400, "2026-08": 300, "2025-12": 99},
        "monthly_bag": {"2026-01": 1},
        "year_stat": {"total": 3, "up": 2, "off": 0, "bag": 1, "self": 0,
                      "unknown": 0, "bag_times": 1, "bag_unknown": 0,
                      "draws": 2, "rate": 100.0},
        "year_pool_draws": [
            {"gid": 1, "name": "新年2026", "kind": "福袋", "draws": 11, "ts": 0},
            {"gid": 2, "name": "正月卡池", "kind": "限定", "draws": 400, "ts": 0},
            {"gid": 3, "name": "夏日池", "kind": "限定", "draws": 300, "ts": 0},
        ],
        "year_mine": 1, "year_all": 10,
        "base": {"act": 149},
    }
    m.update(over)
    return m


def _ts(y: int, mo: int, d: int, h: int = 12) -> int:
    return int(datetime(y, mo, d, h).timestamp())


def _battle_model() -> dict:
    """带真实 userQuest 合成数据的年度模型：战历走真实配置/DB，跑完整 V5。"""
    rep = {"userQuest": [
        {"questId": 94145407, "clearNum": 1},      # 剑士 冠位钻研战（限定）
        {"questId": 94145431, "clearNum": 1},      # 剑士 冠位钻研战（常驻）
        {"questId": 94145400, "clearNum": 9},      # 解放战：不计
        {"questId": 94145410, "clearNum": 9},      # 认定战：不计
        {"questId": 94148907, "clearNum": 3},      # 额外Ⅰ
        {"questId": 94149007, "clearNum": 4},      # 额外Ⅱ
        {"questId": 94148900, "clearNum": 9},      # 额外职阶单次解放：不计
        {"questId": 4000806, "clearNum": 5},       # 终章 狂
        {"questId": 4000848, "clearNum": 2},       # 终章 伪
    ]}
    return _model(battles=build_battles(rep, 2026))


# ---------------- 开放窗口 / 文字 ----------------

def test_window_open_dec_27_to_jan_15_with_2026_early_open():
    # 2026 实机验证提前到 12-24 开放
    assert summary.window_year(datetime(2026, 12, 24)) == 2026
    assert summary.window_year(datetime(2026, 12, 31)) == 2026
    assert summary.window_year(datetime(2027, 1, 1)) == 2026
    assert summary.window_year(datetime(2027, 1, 15)) == 2026
    assert summary.window_year(datetime(2026, 12, 23)) == 0
    assert summary.window_year(datetime(2027, 1, 16)) == 0
    assert summary.window_year(datetime(2026, 6, 1)) == 0
    # 其他年份维持 12-27
    assert summary.window_year(datetime(2027, 12, 26)) == 0
    assert summary.window_year(datetime(2027, 12, 27)) == 2027
    assert summary.window_year(datetime(2025, 12, 26)) == 0
    assert summary.window_year(datetime(2025, 12, 27)) == 2025


def test_release_notice_uses_open_day():
    text = summary.release_notice(datetime(2026, 12, 14))
    assert "12 月 24 日" in text and "终章" not in text
    assert "fgo年终总结 2025" in text
    assert "12 月 27 日" in summary.release_notice(datetime(2027, 6, 1))
    assert summary.open_day() in (24, 27)
    assert summary.open_day(2026) == 24 and summary.open_day(2027) == 27


# ---------------- 抽卡口径回归 ----------------

def test_build_counts_only_this_year():
    m = summary.build(_model())
    assert m["draws"] == 700            # 2025-12 不计入
    assert m["five"] == 3
    assert m["unique"] == 2
    assert m["rows"][0]["month"] == "2026-01"
    assert m["rows"][0]["five"] == 2
    assert m["rows"][7]["five"] == 1


def test_rate_uses_chaldea_formula():
    m = summary.build(_model())
    # (3 - 1 福袋 - 0 自选) / (700 - 11 福袋抽 + 1 次) = 2 / 690
    assert m["rate"] == pytest.approx(2 / 690 * 100, rel=1e-6)
    assert m["pure_draws"] == 690 and m["pure_five"] == 2
    assert m["tier"]
    html = summary_html(m)
    assert f'{m["rate"]:.2f}' in html
    assert "出货率" in html and "{{" not in html


def test_best_worst_pool_skips_bag_and_small_pools():
    model = _model()
    model["pool_five"] = {"1": 1, "2": 2, "3": 1}
    model["grid_year"].append(
        {"svt_id": 300, "name": "夏日从者", "count": 1, "pool_id": 3,
         "ts": _ts(2026, 8, 9)})
    m = summary.build(model)
    assert m["best_pool"]["name"] == "正月卡池"
    assert m["best_pool"]["rate"] > m["worst_pool"]["rate"]
    assert m["worst_pool"]["name"] == "夏日池"
    assert m["bag_times"] == 1 and m["bag_five"] == 1


def test_small_pool_excluded_from_best_worst():
    model = _model()
    model["year_pool_draws"].append(
        {"gid": 4, "name": "单抽池", "kind": "限定", "draws": 1, "ts": 0})
    model["grid_year"].append(
        {"svt_id": 300, "name": "小池五星", "count": 1, "pool_id": 4, "ts": 0})
    m = summary.build(model)
    names = {p["name"] for p in (m["best_pool"], m["worst_pool"]) if p}
    assert "单抽池" not in names


def test_normal_pool_excluded_from_best_worst():
    model = _model()
    model["year_pool_draws"].append(
        {"gid": 9, "name": "剧情召唤", "kind": "常驻", "draws": 900, "ts": 0})
    m = summary.build(model)
    names = {p["name"] for p in (m["best_pool"], m["worst_pool"]) if p}
    assert "剧情召唤" not in names


def test_wall_sorted_by_count():
    m = summary.build(_model())
    assert [g["svt_id"] for g in m["wall"]] == [100, 200]


def test_build_empty_without_data():
    assert summary.build({}) == {}
    assert summary.build({"year": 2026, "grid_year": [], "monthly_draws": {}}) == {}


def test_text_fallback():
    txt = summary.text(summary.build(_model()))
    assert "2026" in txt and "700" in txt and "最高出货池" in txt
    assert "第 11 年" in txt


# ---------------- V5 旅程 ----------------

def test_journey_year_number_from_2016():
    m = summary.build(_model())
    assert m["fgo_start_year"] == 2016
    assert m["year_no"] == 11
    assert summary.build(_model(year=2016))["year_no"] == 1
    assert summary.build(_model(year=2027))["year_no"] == 12


def test_full_attendance_shown_only_when_seq_covers_elapsed_days():
    # 2026-04-10 已过 31+28+31+10 = 100 天
    saved = _ts(2026, 4, 10)
    m = summary.build(_model(seq_days=100), saved_at=saved)
    assert m["attendance"] == {"full": True, "days": 100, "seq_days": 100}
    html = summary_html(m)
    assert "2026　全勤" in html and "100" in html
    assert "仅全勤显示" not in html

    # 少一天：整项隐藏（不显示登录天数）
    m2 = summary.build(_model(seq_days=99), saved_at=saved)
    assert m2["attendance"] == {}
    html2 = summary_html(m2)
    assert "2026　全勤" not in html2
    assert "仅全勤显示" not in html2


def test_attendance_for_previous_year_caps_at_year_end():
    # 数据在 2027-01-03 回顾 2026：全勤为 365 天
    m = summary.build(_model(year=2026, seq_days=365), saved_at=_ts(2027, 1, 3))
    assert m["attendance"]["days"] == 365
    m2 = summary.build(_model(year=2026, seq_days=364), saved_at=_ts(2027, 1, 3))
    assert m2["attendance"] == {}


def test_attendance_hidden_without_saved_at():
    m = summary.build(_model(seq_days=365))
    assert m["attendance"] == {}


# ---------------- V5 战历 ----------------

def test_battles_grouped_by_class_with_ap_and_energy():
    m = summary.build(_battle_model())
    b = m["battles"]
    assert b["available"] and b["total_clears"] == 16
    # 冠位：剑 2 + EX1 3 + EX2 4 = 9 战 ×40 = 360；终章：狂 5 + 伪 2 = 7 战 ×40 = 280
    assert b["crown_clears"] == 9 and b["crown_ap"] == 360
    assert b["raid_clears"] == 7 and b["raid_ap"] == 280
    assert b["total_ap"] == 640
    # base.act=149 → ceil(640/149) = 5 个等效黄金果实
    assert b["act_max"] == 149 and b["apple_equiv"] == 5
    crown = next(e for e in b["events"] if e["key"] == "crown")
    raid = next(e for e in b["events"] if e["key"] == "raid")
    sword = next(c for c in crown["classes"] if c["name"] == "剑士")
    assert sword["count"] == 2 and sword["ap"] == 80
    berserker = next(c for c in raid["classes"] if c["name"] == "狂战士")
    assert berserker["count"] == 5 and berserker["ap"] == 200
    html = summary_html(m)
    assert "冠位戴冠战" in html and "终章击退战" in html
    assert "≈5" in html


def test_crown_duplicate_quest_ids_take_max_per_quest_name():
    """同名副本多个内部 questId（不同版本）取最大次数，不重复累加。"""
    rep = {"userQuest": [
        {"questId": 94146507, "clearNum": 339},   # 狂战士Ⅶ 版本1
        {"questId": 94146537, "clearNum": 339},   # 狂战士Ⅶ 版本2
        {"questId": 94146501, "clearNum": 1},     # 狂战士Ⅰ 版本1
        {"questId": 94146531, "clearNum": 1},     # 狂战士Ⅰ 版本2
        {"questId": 94151207, "clearNum": 252},   # 魔术师Ⅶ 版本1
        {"questId": 94151217, "clearNum": 252},   # 魔术师Ⅶ 版本2
        {"questId": 94151247, "clearNum": 252},   # 魔术师Ⅶ 版本3
    ]}
    b = build_battles(rep, 2026)
    crown = next(e for e in b["events"] if e["key"] == "crown")
    by = {c["name"]: c for c in crown["classes"]}
    assert by["狂战士"]["count"] == 340 and by["狂战士"]["ap"] == 13600
    assert by["魔术师"]["count"] == 252 and by["魔术师"]["ap"] == 10080
    assert crown["clears"] == 592 and crown["ap"] == 23680


def test_battle_counts_exclude_one_time_liberation_and_validation_quests():
    rep = {"userQuest": [
        {"questId": 94145400, "clearNum": 9},      # 冠位解放战
        {"questId": 94145410, "clearNum": 9},      # 冠位认定战
        {"questId": 94148900, "clearNum": 9},      # 额外职阶单次解放
    ]}
    b = build_battles(rep, 2026)
    assert b["crown_clears"] == 0 and b["total_clears"] == 0


def test_legacy_battle_status_drops_estimate_suffix():
    m = _battle_model()
    for ev in m["battles"]["events"]:
        if ev["key"] == "raid":
            ev["status"] = "进行中 · 预计 12/27 结束"
    data = summary.build(m)
    raid = next(e for e in data["battles"]["events"] if e["key"] == "raid")
    assert raid["status"] == "进行中"
    html = summary_html(data)
    assert "进行中" in html and "预计 12/27 结束" not in html


def test_ap_apple_asset_rendered():
    m = summary.build(_battle_model())
    html = summary_html(m)
    assert 'src="../assets/item_100.png"' in html
    assert "金苹果" in html
    assert "黄金果实" not in html


def test_missing_battles_renders_refresh_hint():
    m = summary.build(_model())
    assert m["battles"] == {}
    html = summary_html(m)
    assert "尚未记录战历数据" in html and "fgo刷新" in html
    assert "{{" not in html


def test_battle_config_absent_year_returns_empty():
    assert build_battles({"userQuest": []}, 2025) == {}


# ---------------- V5 XP ----------------

XP_INFO = {
    100100: {"name": "阿尔托莉雅·潘德拉贡", "rarity": 5, "servant_class": "saber",
             "gender": "女性", "traits": "地、善、秩序、人型、龙、阿尔托莉雅脸、被EA特攻、王"},
    604200: {"name": "光之高扬斯卡娅", "rarity": 5, "servant_class": "assassin",
             "gender": "女性", "traits": "兽、恶、神性、人型、魔性、骑乘"},
    300800: {"name": "恩奇都", "rarity": 5, "servant_class": "lancer",
             "gender": "男性", "traits": "人型、神性、龙"},
    504500: {"name": "阿尔托莉雅·卡斯特", "rarity": 5, "servant_class": "caster",
             "gender": "女性", "traits": "星、善、阿尔托莉雅脸、亚瑟、圆桌骑士"},
    100200: {"name": "四星剑", "rarity": 4, "servant_class": "saber",
             "gender": "女性", "traits": "龙、王"},
    100300: {"name": "萝莉弓", "rarity": 5, "servant_class": "archer",
             "gender": "女性", "traits": "孩童从者、人型"},
}
XP_FEATURED = {1: [100100, 300800], 2: [604200, 100100], 3: [504500], 4: [100200]}


def _xp_model() -> dict:
    m = _model()
    m["year_pool_draws"] = [
        {"gid": 1, "name": "池1", "kind": "限定", "draws": 100, "ts": 0},
        {"gid": 2, "name": "池2", "kind": "限定", "draws": 200, "ts": 0},
        {"gid": 3, "name": "池3", "kind": "限定", "draws": 50, "ts": 0},
        {"gid": 4, "name": "四星池", "kind": "限定", "draws": 300, "ts": 0},
        {"gid": 5, "name": "福袋", "kind": "福袋", "draws": 999, "ts": 0},
    ]
    return m


def test_xp_attributes_up_investment_to_featured_five_stars():
    m = _xp_model()
    # 直接调 build_xp 注入测试名单/属性，避免依赖实时 wiki 卡池
    xp = summary.build_xp(m, featured_map=XP_FEATURED, svt_info=XP_INFO,
                          strong_ids={604200})
    assert xp["available"] is True
    top = xp["top"]
    assert [(x["svt_id"], x["draws"]) for x in top] == [
        (100100, 300), (604200, 200), (300800, 100), (504500, 50)]
    # 4★ 不进入 5★ UP 投入
    assert all(x["svt_id"] != 100200 for x in top)
    assert xp["tags"][0] == "熟女党"
    assert "强度党" in xp["tags"] and "兽控" in xp["tags"]
    assert xp["quote_tags"] == xp["tags"][:2]
    assert "成熟" in xp["verdict"] and "强度" in xp["verdict"]
    assert xp["personas"][0]["label"] == "熟女党"
    assert xp["personas"][0]["share"] > 50
    # 福袋不参与 XP 投入
    assert xp["draws_considered"] == 650


def test_xp_loli_archetype():
    m = _xp_model()
    m["year_pool_draws"] = [{"gid": 6, "name": "萝莉池", "kind": "限定", "draws": 300, "ts": 0}]
    xp = summary.build_xp(m, featured_map={6: [100300]}, svt_info=XP_INFO,
                          strong_ids=set())
    assert xp["available"] is True
    assert "萝莉控" in xp["tags"]
    assert xp["top"][0]["svt_id"] == 100300


def test_xp_unavailable_when_only_four_star_featured():
    m = _xp_model()
    xp = summary.build_xp(m, featured_map={4: [100200]}, svt_info=XP_INFO)
    assert xp["available"] is False and xp["top"] == []
    m["xp"] = xp
    html = summary_html(summary.build(m))
    assert "4★ UP 全年明细不足" not in html
    assert "抽卡 XP 画像" in html and "{{" not in html


def test_xp_uses_real_db_for_2026_model():
    """不注入时能读真实卡池 featured + 从者表；无匹配时优雅返回不可用。"""
    m = _xp_model()
    xp = summary.build_xp(m)
    assert isinstance(xp, dict) and "available" in xp


# ---------------- 多复刻池五星归属 ----------------

def test_attribute_pool_fives_splits_repeat_banners():
    gy = [{"svt_id": 2801100, "count": 5, "pool_id": 1, "ts": 100}]
    pools = [{"gid": 1, "name": "第一次 UP", "kind": "限定", "draws": 434, "ts": 100},
             {"gid": 2, "name": "第二次 UP", "kind": "限定", "draws": 265, "ts": 200}]
    feat = {1: [2801100], 2: [2801100]}
    assert summary.attribute_pool_fives(gy, pools, feat) == {1: 4, 2: 1}
    # 逐抽已观察到第二次 UP 也有 1 只时，剩余仍按首次池保底拆分
    obs = {2801100: {2: 1}}
    assert summary.attribute_pool_fives(gy, pools, feat, obs) == {1: 4, 2: 1}


def test_summary_pool_rows_use_pool_five_for_best_worst():
    model = _model(
        grid_year=[{"svt_id": 2801100, "name": "堤丰·厄斐墨洛斯", "count": 5,
                    "pool_id": 5003316, "ts": _ts(2026, 6, 3)}],
        year_pool_draws=[
            {"gid": 5003316, "name": "第一次 UP", "kind": "限定",
             "draws": 434, "ts": _ts(2026, 6, 3)},
            {"gid": 5003484, "name": "第二次 UP", "kind": "限定",
             "draws": 265, "ts": _ts(2026, 8, 26)},
        ],
        pool_five={"5003316": 4, "5003484": 1},
    )
    data = summary.build(model)
    assert data["worst_pool"]["name"] == "第二次 UP"
    assert data["worst_pool"]["draws"] == 265 and data["worst_pool"]["five"] == 1


def test_summary_master_name_parsed_and_avatar_figure_used():
    model = _model(name="[g]测试御主\u202f", gender="female")
    data = summary.build(model, uid="000000001")
    assert data["owner"]["name"] == "测试御主"
    assert "<span" in data["owner"]["name_html"] and "[g]" not in data["owner"]["name_html"]
    assert data["owner"]["master_face"] == "master_face_equip00002.png"
    assert data["owner"]["master_figure"] == "master_figure_equip00002.png"
    html = summary_html(data)
    assert "master_face_equip00002.png" in html
    assert "master_figure_equip00002.png" in html
    assert "oseal" not in html


# ---------------- 模板 ----------------

def test_template_placeholders_all_filled_and_v6_layout():
    m = _battle_model()
    m["seq_days"] = 100
    m["saved_at"] = _ts(2026, 4, 10)
    m["login_days"] = 100
    data = summary.build(m, saved_at=m["saved_at"], region="安卓", uid="000000001")
    html = summary_html(data)
    assert "{{" not in html
    assert "迦勒底年度档案" in html and "第 11 年" in html
    assert "2026　全勤" in html
    assert "SINCE 2016-10-13" in html and data["login_share"]["pct_text"] in html
    assert 'stroke-dasharray="' in html
    assert "年度从者" in html and "SERVANT OF THE YEAR" in html
    assert data["annual_servant"] is not None
    assert "战历" in html and "终章击退战" in html
    assert 'src=""' not in html
    for key in ("年度回望", "2027", "下一站", "TO BE CONTINUED", "DATA NOTES",
                "仅全勤显示", "THANK YOU", "金光", "预计 12/27 结束",
                "2026 缺口", "FINAL_EGGS"):
        assert key not in html
    assert "年度总结" in html and "YEAR IN KEYWORDS" in html
    for label in ("年度称号", "玩法标签", "欧非评级", "年度从者",
                  "年度 XP", "年度 UP", "最高出货", "最低出货"):
        assert label in html
    for key in ("master_figure_equip00001.png", "master_face_equip00001.png",
                "item_100.png", "battle-zone", "xpwrap", "annual", "kwgrid",
                "anstats", "anstat", "poolbody", "poolfig"):
        assert key in html
    assert ".annual{position:relative;display:flex;justify-content:space-between;align-items:stretch;margin-top:10px;min-height:392px" in html
    assert ".anstats{display:flex;gap:8px;margin-top:22px;max-width:600px}" in html
    assert ".poolbody{position:absolute;left:18px;right:158px;top:0;bottom:0" in html
    assert 'class="card"' in html and 'class="eclipse"' in html
    assert "通关副本" not in html
    assert "2026-04-10" in html

def test_xp_favorite_servant_is_weighted_into_personas():
    m = _xp_model()
    m["year_pool_draws"] = [
        {"gid": 3, "name": "池3", "kind": "限定", "draws": 50, "ts": 0}]
    m["push"] = {"svt_id": 100300, "name": "中意萝莉", "face": "face_100300.png",
                 "face_url": "https://example.invalid/100300.png"}
    xp = summary.build_xp(m, featured_map={3: [504500]}, svt_info=XP_INFO,
                          strong_ids=set())
    assert xp["available"] is True
    assert xp["draws_considered"] == 50
    assert "熟女党" in xp["tags"] and "萝莉控" in xp["tags"]
    fav = xp["favorite"]
    assert fav["svt_id"] == 100300 and fav["name"] == "中意萝莉"
    assert fav["class_cn"] == "弓兵"
    assert fav["bonus"] == 25 and fav["share"] == pytest.approx(25 / 75 * 100, abs=.1)
    # 中意从者只计入画像权重，不混进 UP 投入榜
    assert [(x["svt_id"], x["draws"]) for x in xp["top"]] == [(504500, 50)]


def test_tier_color_uses_shared_rating_entry():
    from core import rating as rating_mod

    m = _model()
    data = summary.build(m, saved_at=_ts(2026, 4, 10), region="安卓", uid="000000001")
    assert data["tier_style"] == rating_mod.style(data["rate"])
    html = summary_html(data)
    style_attr = f'style="{data["tier_style"]}"'
    assert style_attr in html
    assert html.count(style_attr) >= 2  # 欧非评级 + 出货率标题
    assert "TIER_STYLE" not in html


def test_xp_top_five_and_rendered_rows():
    m = _xp_model()
    featured = {1: [100100, 300800], 2: [604200, 504500],
                3: [100300], 4: [100200]}
    xp = summary.build_xp(m, featured_map=featured, svt_info=XP_INFO,
                          strong_ids=set())
    assert xp["available"] is True and len(xp["top"]) == 5
    assert {x["svt_id"] for x in xp["top"]} == {100100, 300800, 604200, 504500, 100300}
    assert all(x.get("half", "").endswith("_n.png") for x in xp["top"])
    bm = _battle_model()
    bm["seq_days"] = 100
    bm["saved_at"] = _ts(2026, 4, 10)
    data = summary.build(bm, saved_at=bm["saved_at"], region="安卓", uid="000000001")
    data["xp"] = xp
    html = summary_html(data)
    assert html.count('class="xpsvt') == 5
    assert 'class="xptop"' in html
    assert 'class="xprow"' not in html and 'class="xpbar"' not in html
    assert "art_100100_n.png" in html
    assert 'class="xpsub xplist"' in html
    assert ".ometa{font-size:12.5px" in html
    assert ".apcircle .apple{width:36px" in html
    assert ".xplist{font-size:9px;color:var(--txt3);margin-top:15px" in html

def test_favorite_weighted_but_not_duplicated_as_xp_portrait():
    m = _battle_model()
    m["seq_days"] = 100
    m["saved_at"] = _ts(2026, 4, 10)
    m["push"] = {"name": "中意萝莉", "svt_id": 100300,
                 "face": "face_100300.png", "face_url": "https://example.invalid/100300.png"}
    data = summary.build(m, saved_at=m["saved_at"], region="安卓", uid="000000001")
    assert data["owner"]["push_name"] == "中意萝莉"
    data["xp"] = {
        "available": True, "tags": ["熟女党", "强度党", "兽控"],
        "quote_tags": ["熟女党", "强度党"],
        "personas": [{"label": "熟女党", "share": 66.7},
                     {"label": "强度党", "share": 50.0},
                     {"label": "兽控", "share": 33.3}],
        "verdict": "测试诊断", "top": [],
        "favorite": {"svt_id": 100300, "name": "中意萝莉", "class_cn": "弓兵",
                     "tags": ["萝莉控"], "face": "face_100300.png",
                     "face_url": "https://example.invalid/100300.png"},
    }
    html = summary_html(data)
    assert "测试诊断" in html
    for gone in ("偏好成分", "<div class=\"push", "<div class=\"xpfav",
                 "xpbars", "xpfigframe", "xpfigwrap", "xpright"):
        assert gone not in html
    assert 'class="xpdiag"' in html
    assert "中意从者" not in html
    # 前 5 UP 为空时不渲染半身像卡片，也不凭空补一个中意从者
    assert 'class="xptop"' not in html

def test_xp_unavailable_renders_clean_right_column():
    m = _battle_model()
    m["saved_at"] = _ts(2026, 4, 10)
    data = summary.build(m, saved_at=m["saved_at"], region="安卓", uid="000000001")
    data["xp"] = {"available": False, "tags": [], "quote_tags": [], "personas": [],
                  "verdict": "", "top": [], "favorite": None}
    html = summary_html(data)
    assert "PREFERENCE DECODED" in html
    assert "中意从者" not in html and "偏好成分" not in html
    assert 'class="xpright"' not in html and 'class="xpdiag"' in html


def test_player_style_tags_and_five_categories():
    def st(clears=0, draws=0, login_days=100, battles=True):
        b = {"events": [{}], "total_clears": clears} if battles else {}
        return summary.build_style({"battles": b}, draws=draws, login_days=login_days)
    assert st(1500, 4000) == {"key": "grind", "tags": ["肝帝", "重氪"]}
    assert st(1500, 2000) == {"key": "grind", "tags": ["肝帝"]}
    assert st(1499, 2000) == {"key": "balanced", "tags": ["均衡党"]}
    assert st(50, 4000) == {"key": "whale", "tags": ["重氪"]}
    assert st(50, 3999, login_days=301)["key"] in {"signin", "balanced"}
    assert st(50, 100, login_days=301) == {"key": "signin", "tags": ["签到党"]}
    assert st(149, 999, login_days=301)["key"] == "signin"
    assert st(150, 999, login_days=301)["key"] == "balanced"
    assert st(50, 100, login_days=300)["key"] == "casual"
    assert st(50, 100, login_days=300, battles=False)["key"] == "balanced"
    assert st(50, 100, login_days=301, battles=False)["key"] == "signin"
    assert st(199, 499, login_days=100) == {"key": "casual", "tags": ["咸鱼"]}
    assert st(200, 499, login_days=100)["key"] == "balanced"
    assert st(100, 1000, login_days=301)["key"] == "balanced"
    m = _battle_model()
    m["saved_at"] = _ts(2026, 4, 10)
    data = summary.build(m, saved_at=m["saved_at"], region="安卓", uid="000000001")
    assert data["style"]["key"] == "balanced"
    html = summary_html(data)
    assert "玩法标签" in html and "均衡党" in html

def test_annual_title_thresholds_follow_deduped_totals():
    from core.summary_card import _annual_title
    def t(n):
        return _annual_title({"battles": {"events": [{}], "total_clears": n}})
    assert t(500) == "人理肝帝"
    assert t(499) == "迦勒底常驻"
    assert t(150) == "迦勒底常驻"
    assert t(149) == "星之开拓者"
    assert t(25) == "星之开拓者"
    assert t(24) == "迦勒底新星"
    assert _annual_title({"battles": {}}) == "迦勒底年度御主"


def test_keywords_replace_final_prose():
    m = _battle_model()
    m["seq_days"] = 100
    m["saved_at"] = _ts(2026, 4, 10)
    m["login_days"] = 358
    data = summary.build(m, saved_at=m["saved_at"], region="安卓",
                         uid="000000001", annual_svt_id=100)
    html = summary_html(data)
    assert "年度总结" in html and "YEAR IN KEYWORDS" in html
    for label in ("年度称号", "玩法标签", "欧非评级", "年度从者",
                  "年度 XP", "年度 UP", "最高出货", "最低出货"):
        assert label in html
    for bad in ("2027", "年度回望", "下一站", "TO BE CONTINUED",
                "FINAL_COPY_SETS", "final_copy_index", "YEAR_COPY", "NEXT_COPY"):
        assert bad not in html
    assert not hasattr(summary_card, "FINAL_COPY_SETS")
    assert not hasattr(summary_card, "final_copy_index")
    assert "{{" not in html


# ---------------- V6 新增 ----------------

def test_login_share_uses_region_open_date_and_snapshot_day():
    saved = _ts(2026, 12, 26)
    m = _model(login_days=3727)
    d = summary.build(m, saved_at=saved, region="安卓")
    sh = d["login_share"]
    assert sh["open_date"] == "2016-10-13"
    assert sh["open_days"] == 3727 and sh["login_days"] == 3727
    assert sh["pct"] == 100.0 and sh["pct_text"] == "100%"
    assert d["open_date"] == "2016-10-13"
    # iOS 首开 2016-09-29：同一累计登录天数占比 99.6%
    sh2 = summary.build(m, saved_at=saved, region="苹果")["login_share"]
    assert sh2["open_date"] == "2016-09-29" and sh2["open_days"] == 3741
    assert sh2["pct"] == 99.6 and sh2["pct_text"] == "99.6%"
    # 未知区服按 iOS 首开；不超 100%；无 saved_at / 无登录天数不猜
    assert summary.build(m, saved_at=saved, region="")["login_share"]["open_days"] == 3741
    high = _model(login_days=9999)
    assert summary.build(high, saved_at=saved, region="安卓")["login_share"]["pct"] == 100.0
    assert summary.build(_model(login_days=100))["login_share"] == {}
    assert summary.build(_model(login_days=0), saved_at=saved, region="安卓")["login_share"] == {}


def test_login_share_ring_rendered_from_percentage():
    m = _model(login_days=3727, saved_at=_ts(2026, 12, 26))
    data = summary.build(m, saved_at=m["saved_at"], region="安卓")
    html = summary_html(data)
    assert "SINCE 2016-10-13" in html and "100%" in html
    assert "累计 3,727 / 3,727 天" in html
    assert 'stroke-dasharray="703.72 703.72"' in html
    # 无 saved_at：进度环空、百分比「—」，不拿当前日期补
    data2 = summary.build(_model(login_days=123))
    html2 = summary_html(data2)
    assert "—" in html2 and "累计 123 天" in html2
    assert "SINCE 2016-09-29" in html2  # 未知区服按 iOS 首开


def test_annual_servant_auto_and_manual_override():
    base = _model(
        grid_year=[
            {"svt_id": 100, "name": "阿尔托莉雅", "count": 2,
             "pool_id": 1, "ts": _ts(2026, 1, 5)},
            {"svt_id": 200, "name": "摩根", "count": 5,
             "pool_id": 2, "ts": _ts(2026, 8, 8)},
        ],
        year_pool_draws=[
            {"gid": 1, "name": "福袋", "kind": "福袋", "draws": 11, "ts": 0},
            {"gid": 2, "name": "摩根池", "kind": "限定", "draws": 100, "ts": 0},
        ],
        pool_five={"1": 1, "2": 1},
    )
    meta = {"usv_raw": {
        "100": {"lv": "90", "treasureDeviceLv1": "2"},
        "200": {"lv": "120", "treasureDeviceLv1": "5"},
    }}
    xp = {"draws_by_svt": {100: 300, 200: 50}, "top": [], "personas": []}
    auto = summary.build_annual_servant(base, xp, meta=meta)
    # 100 的 UP 投入更高，但新规则按 出货率/等级/宝具/中意 综合评分：
    # 200 等级 120、宝具 5 -> 综合分更高
    assert auto["svt_id"] == 200 and auto["pinned"] is False
    assert auto["count"] == 5 and auto["draws"] == 50
    assert auto["lv"] == 120 and auto["np"] == 5
    assert auto["pool_rate"] == 1.0
    assert auto["first_date"] == "2026-08-08"
    assert auto["art"] == "art_200_3.png"
    assert auto["art_url"].endswith("/CharaGraph/200/200b@1.png")
    pinned = summary.build_annual_servant(base, xp, annual_svt_id=100, meta=meta)
    assert pinned["svt_id"] == 100 and pinned["pinned"] is True
    assert pinned["draws"] == 300 and pinned["art"] == "art_100_3.png"
    fallback = summary.build_annual_servant(base, xp, annual_svt_id=999, meta=meta)
    assert fallback["svt_id"] == 200 and fallback["pinned"] is False
    assert summary.build_annual_servant(_model(grid_year=[]), xp) is None
    html = summary_html(summary.build(_model(grid_year=[]),
                                      saved_at=_ts(2026, 4, 10), region="安卓"))
    assert "年度从者待定" in html

def test_annual_servant_renders_full_body_art_and_traits():
    m = _battle_model()
    m["saved_at"] = _ts(2026, 4, 10)
    data = summary.build(m, saved_at=m["saved_at"], region="安卓",
                         uid="000000001", annual_svt_id=200)
    a = data["annual_servant"]
    assert a["svt_id"] == 200 and a["name"] == "摩根"
    assert a["count"] == 1 and a["first_date"]
    html = summary_html(data)
    assert "YOUR 2026 SERVANT" in html
    assert "art_200_3.png" in html
    assert "今年获得" in html and "首次获得" in html
    # 非今年五星的手动指定被忽略（调用方也会拒绝）
    data2 = summary.build(m, saved_at=m["saved_at"], region="安卓",
                          annual_svt_id=2801100)
    assert data2["annual_servant"]["pinned"] is False


def test_xp_top_uses_half_body_and_draw_highlight():
    xp = {
        "tags": ["熟女党"], "personas": [{"label": "熟女党", "share": 96.5}],
        "top": [
            {"svt_id": 4000100, "name": "U-奥尔加玛丽", "class_cn": "兽",
             "draws": 375, "half": "art_4000100_n.png",
             "half_url": "https://example.invalid/4000100.png"},
            {"svt_id": 301300, "name": "斯卡哈", "class_cn": "枪兵",
             "draws": 50, "half": "art_301300_n.png",
             "half_url": "https://example.invalid/301300.png"},
        ],
        "verdict": "测试诊断",
    }
    html = summary_card._xp_zone({"xp": xp})
    assert html.count('class="xpsvt') == 2
    assert 'class="xpsvt top"' in html
    assert "art_4000100_n.png" in html and "art_301300_n.png" in html
    assert "xpfig" not in html and "xpbar" not in html
    styles = [chunk.split('style="', 1)[1].split('"', 1)[0]
              for chunk in html.split('class="xpsart"')[1:]]
    # 第一张（375 抽）高亮/更不透明；第二张（50 抽）更暗
    assert "opacity:1.00" in styles[0] and "opacity:0.58" in styles[1]
    assert "box-shadow:0 0 34px" in styles[0]

def test_wall_avatars_enlarged_and_limit_kept():
    assert summary_card.WALL_SHOW == 12
    html = summary_card.summary_html(summary.build(
        _battle_model(), saved_at=_ts(2026, 4, 10), region="安卓"))
    assert ".wring{width:78px;height:78px" in html
    assert ".wring img{display:block;width:74px;height:74px" in html
    assert "展示前" not in html or "前 12 位" in html
    # 超过 12 位时仍展示前 12 位
    from tests.test_summary import _model as _mk
    grid = [{"svt_id": 1000 + i, "name": f"从者{i}", "count": 1,
             "pool_id": 1, "ts": _ts(2026, 1, 1)} for i in range(15)]
    d = summary.build(_mk(grid_year=grid), saved_at=_ts(2026, 4, 10), region="安卓")
    wall_html, note = summary_card._wall(d)
    assert wall_html.count('class="wcell') == 12
    assert "展示前 12 位" in note


def test_annual_scoring_combines_rate_level_np_and_favorite():
    model = _model(
        grid_year=[
            {"svt_id": 100, "name": "从者A", "count": 1, "pool_id": 501,
             "ts": _ts(2026, 8, 8)},
            {"svt_id": 200, "name": "从者B", "count": 1, "pool_id": 502,
             "ts": _ts(2026, 7, 7)},
            {"svt_id": 300, "name": "从者C", "count": 1, "pool_id": 503,
             "ts": _ts(2026, 6, 6)},
        ],
        year_pool_draws=[
            {"gid": 501, "name": "池501", "kind": "限定", "draws": 100, "ts": 0},
            {"gid": 502, "name": "池502", "kind": "限定", "draws": 100, "ts": 0},
            {"gid": 503, "name": "池503", "kind": "限定", "draws": 100, "ts": 0},
        ],
        pool_five={"501": 3, "502": 1, "503": 1},
    )
    meta = {"usv_raw": {
        "100": {"lv": "90", "treasureDeviceLv1": "1"},
        "200": {"lv": "120", "treasureDeviceLv1": "5"},
        "300": {"lv": "100", "treasureDeviceLv1": "2"},
    }}
    data = summary.build(model, saved_at=_ts(2026, 12, 26), region="安卓",
                         meta=meta)
    a = data["annual_servant"]
    # A 出货率最高但等级 90/宝具 1；B 等级 120/宝具 5 -> B 综合分胜出
    assert a["svt_id"] == 200 and a["lv"] == 120 and a["np"] == 5
    assert a["pool_rate"] == 1.0 and a["score"] == pytest.approx(0.5)
    # 中意从者 10%：A 变中意后与 B 同为 0.5，按首次获得更晚（A）胜出
    model["push"] = {"svt_id": 100, "name": "从者A"}
    data2 = summary.build(model, saved_at=_ts(2026, 12, 26), region="安卓",
                          meta=meta)
    assert data2["annual_servant"]["svt_id"] == 100
    assert data2["annual_servant"]["score"] == pytest.approx(0.5)
    # 手动指定优先
    data3 = summary.build(model, saved_at=_ts(2026, 12, 26), region="安卓",
                          annual_svt_id=300, meta=meta)
    assert data3["annual_servant"]["svt_id"] == 300
    assert data3["annual_servant"]["pinned"] is True
    html = summary_html(data3)
    assert "<span>等级</span><b>Lv.100</b>" in html
    assert "<span>宝具</span><b>2</b>" in html
    assert "<span>首次池出货率</span><b>1.00%</b>" in html


def test_pool_comparison_only_uses_known_year_five_pools_and_shows_rating():
    bad = _model(
        grid_year=[],
        year_pool_draws=[
            {"gid": 600, "name": "330抽无记录池", "kind": "限定",
             "draws": 330, "ts": 0},
        ],
        pool_five={},
    )
    d_bad = summary.build(bad, saved_at=_ts(2026, 4, 10), region="安卓")
    # 没有今年新获五星归属的池不参与比较，不再显示 330 抽 0 五星的最低出货池
    assert d_bad["best_pool"] is None and d_bad["worst_pool"] is None
    html_bad = summary_html(d_bad)
    assert "出货率最高" in html_bad and "出货率最低" in html_bad
    assert "330抽无记录池" not in html_bad

    model = _model(
        grid_year=[
            {"svt_id": 100, "name": "从者A", "count": 1, "pool_id": 601,
             "ts": _ts(2026, 2, 2)},
            {"svt_id": 200, "name": "从者B", "count": 1, "pool_id": 602,
             "ts": _ts(2026, 3, 3)},
        ],
        year_pool_draws=[
            {"gid": 601, "name": "好池", "kind": "限定", "draws": 100, "ts": 0},
            {"gid": 602, "name": "非池", "kind": "限定", "draws": 200, "ts": 0},
            {"gid": 603, "name": "旧5星330池", "kind": "限定",
             "draws": 330, "ts": 0},
        ],
        pool_five={"601": 1, "602": 1},
    )
    d = summary.build(model, saved_at=_ts(2026, 4, 10), region="安卓")
    assert d["best_pool"]["name"] == "好池"
    assert d["worst_pool"]["name"] == "非池"
    assert d["best_pool"]["tier"] == "人理守护者"
    assert d["worst_pool"]["tier"] == "终局非酋"
    assert d["best_pool"]["portrait"]["art"] == "art_100_n.png"
    assert d["worst_pool"]["portrait"]["art"] == "art_200_n.png"
    html = summary_html(d)
    assert 'class="poolfig"' in html and "art_100_n.png" in html
    assert "art_200_n.png" in html and "旧5星330池" not in html
    assert "好池" not in html and "非池" not in html  # 卡片不再写池名
    assert "仅比较有今年新获五星归属" in html
    assert "人理守护者" in html and "终局非酋" in html


def test_pool_rating_uses_official_1_percent_baseline():
    model = _model(
        grid_year=[{"svt_id": 100, "name": "从者A", "count": 1,
                    "pool_id": 701, "ts": _ts(2026, 2, 2)}],
        year_pool_draws=[{"gid": 701, "name": "1.33池", "kind": "限定",
                          "draws": 375, "ts": 0}],
        pool_five={"701": 5},
    )
    d = summary.build(model, saved_at=_ts(2026, 4, 10), region="安卓")
    assert d["worst_pool"] is None
    p = d["best_pool"]
    assert p["rate"] == pytest.approx(5 / 375 * 100)
    # 1.33% 高于官方 1% 基准：应判为欧皇档，而不是「非」
    assert p["tier"] == "异闻带欧皇" and "非" not in p["tier"]
    html = summary_html(d)
    assert "异闻带欧皇" in html
    assert "最高出货" in html and "1.33%" in html
    assert "375" in html and "5" in html
    assert "1.33池" not in html  # 移除卡池长名

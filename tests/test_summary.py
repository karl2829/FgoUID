# -*- coding: utf-8 -*-
"""年终总结 V7：开放窗口、抽卡口径、旅程全勤、战历、XP 归因与模板填充。"""
from __future__ import annotations

from datetime import date, datetime

import pytest

from core import summary
from core import summary_card
from core.usv import merge_rows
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


def test_no_data_text_only_says_missing_year():
    assert summary.no_data_text(2026) == "没有 2026 年的抽卡数据"
    assert "明细" not in summary.no_data_text(2026)
    assert "可以看" not in summary.no_data_text(2026)


def test_restore_model_rebuilds_previous_year_for_new_user():
    """跨年后首次同步的新用户只有 2027 模型，窗口内仍可重建 2026 总结。"""
    from core import account_card, game_year
    from core.db import _conn

    start26, end26 = game_year.year_bounds(2026)
    con = _conn()
    try:
        row = con.execute(
            "SELECT id FROM gacha_names WHERE COALESCE(region,'CN')='CN'"
            " AND gacha_type='stone' AND started_at >= ? AND started_at < ?"
            " ORDER BY started_at LIMIT 1", (start26, end26)).fetchone()
        assert row is not None
        p26 = int(row[0])
    finally:
        con.close()

    sid26, sid27 = 605100, 100100        # 2026 新获得 / 2026 的年度之外获得
    got26 = _ts(2026, 10, 20)
    got27 = _ts(2027, 1, 5)
    profile = {
        "year": 2027, "name": "测试御主", "lv": 190, "uid": "100000001",
        "friend_code": "100000001", "start": "2016-10-13", "login_days": 3000,
        "seq_days": 100, "gender": "female", "base": {"act": 150}, "push": {},
        "_saved_at": _ts(2027, 1, 5),
    }
    meta = {
        "coll_raw": {
            str(sid26): {"createdAt": _ts(2026, 9, 24), "getNum": 1,
                         "totalGetNum": 1, "treasureDeviceLv1": 1},
            str(sid27): {"createdAt": _ts(2026, 10, 1), "getNum": 1,
                         "totalGetNum": 1, "treasureDeviceLv1": 1},
        },
        "usv_raw": {
            str(sid26): {"createdAt": got26, "np_max": 1},
            str(sid27): {"createdAt": got27, "np_max": 1},
        },
        "sync": {"nums": {str(p26): 100}, "hist": {}},
    }
    restored = summary.restore_model(profile, meta, 2026)
    assert restored["year"] == 2026
    assert restored["_saved_at"] == profile["_saved_at"]
    ids = {int(g["svt_id"]) for g in restored["grid_year"]}
    assert sid26 in ids and sid27 not in ids
    assert restored["year_mine"] == 1
    assert restored["year_all"] == account_card.year_five_total(2026)
    assert restored["battles"] == {}
    data = summary.build(restored, saved_at=restored["_saved_at"], region="安卓",
                         uid="x", meta=meta)
    assert data and data["year"] == 2026
    assert data["draws"] == 100 and data["five"] == 1


def test_release_notice_uses_open_day():
    text = summary.release_notice(datetime(2026, 12, 14))
    assert "12 月 24 日" in text and "终章" not in text
    assert "往年" not in text and "2025" not in text
    later = summary.release_notice(datetime(2027, 6, 1))
    assert "12 月 27 日" in later and "往年" not in later and "2025" not in later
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


def test_wall_sorted_by_count():
    m = summary.build(_model())
    assert [g["svt_id"] for g in m["wall"]] == [100, 200]


def test_build_empty_without_data():
    assert summary.build({}) == {}
    assert summary.build({"year": 2026, "grid_year": [], "monthly_draws": {}}) == {}


def test_text_fallback():
    txt = summary.text(summary.build(_model()))
    assert "2026" in txt and "700" in txt and "年度从者" in txt
    assert "最高出货池" not in txt and "最低出货池" not in txt
    assert "第 11 年" in txt


# ---------------- V5 旅程 ----------------

def test_journey_year_number_from_2016():
    m = summary.build(_model())
    assert m["fgo_start_year"] == 2016
    assert m["year_no"] == 11
    assert m["player_start_year"] == 2016 and m["player_year_no"] == 11
    assert summary.build(_model(year=2016))["year_no"] == 1
    assert summary.build(_model(year=2027))["year_no"] == 12


def test_player_start_year_drives_hero_and_circle_but_volume_stays_game_year():
    m = summary.build(_model(start="2017-04-01"))
    assert m["year_no"] == 11          # 左上古游戏第 11 卷
    assert m["player_start_year"] == 2017
    assert m["player_year_no"] == 10   # 2017 启程 -> 2026 第 10 年
    assert m["player_start_date"] == "2017-04-01"
    html = summary_html(m)
    assert "2017 启程" in html and "第 10 年" in html
    assert "SINCE 2017-04-01" in html
    assert '第 11 卷' in html and '2 0 1 6' in html
    assert 'END OF VOL. 11' in html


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


def test_battle_status_follows_current_config_and_drops_suffix():
    # 配置是展示真源：冠位常驻=进行中，终章已结束；旧快照里的旧状态/预计结束文案会被覆盖
    m = _battle_model()
    for ev in m["battles"]["events"]:
        if ev["key"] == "crown":
            ev["status"] = "已结束"
        elif ev["key"] == "raid":
            ev["status"] = "进行中 · 预计 12/27 结束"
    data = summary.build(m)
    crown = next(e for e in data["battles"]["events"] if e["key"] == "crown")
    raid = next(e for e in data["battles"]["events"] if e["key"] == "raid")
    assert crown["status"] == "进行中"
    assert raid["status"] == "已结束"
    assert crown["live"] is True and raid["live"] is False
    html = summary_html(data)
    assert "进行中" in html and "已结束" in html
    assert "预计 12/27 结束" not in html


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
    # 新增特性维度后会占满前 4 个标签；熟女/特性类都保留在展示中
    assert xp["tags"][0] == "人外控" and len(xp["tags"]) == 4
    assert "熟女党" in xp["tags"] and "龙控" in xp["tags"]
    assert xp["quote_tags"] == xp["tags"][:2]
    assert "成熟" in xp["verdict"] or "强度" in xp["verdict"]
    assert xp["personas"][0]["label"] == "人外控"
    assert xp["personas"][0]["share"] > 50
    assert xp["top"][0]["class_cn"] == "剑士"
    assert xp["top"][0]["class_en"] == "Saber"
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


def test_xp_extended_traits_and_gender_labels():
    info = {
        900001: {"name": "王与龙", "servant_class": "saber", "gender": "女性",
                 "traits": "王、龙、人型"},
        900002: {"name": "神性与妖精", "servant_class": "caster", "gender": "女性",
                 "traits": "神性、妖精、人型"},
        900003: {"name": "兽与魔性", "servant_class": "berserker", "gender": "男性",
                 "traits": "兽、魔性、人型"},
        900004: {"name": "人类", "servant_class": "archer", "gender": "男性",
                 "traits": "人型"},
    }
    # 权重：女性 60、男性 40；王/龙 30%，神性/妖精 30%，人外 85%
    scores, _ = summary._xp_personas({900001: 30, 900002: 30,
                                      900003: 25, 900004: 15}, info, set())
    labels = [x[0] for x in scores]
    for label in ("王厨", "龙控", "神性控", "妖精控", "人外控", "全都要"):
        assert label in labels
    # 每个新标签都有可用评语；不会落到泛化的均匀评语
    assert "喂龙" in summary._xp_verdict(["龙控"])
    assert "妖精" in summary._xp_verdict(["妖精控"])
    assert "王" in summary._xp_verdict(["王厨"])
    assert "异种族" in summary._xp_verdict(["人外控"])
    assert "通吃" in summary._xp_verdict(["全都要"])
    assert "男模" in summary._xp_verdict(["帅哥控"])
    assert "同一个方向" in summary._xp_verdict(["专一党"])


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


def test_annual_summary_omits_unreliable_pool_luck_ranking():
    model = _model(
        grid_year=[
            {"svt_id": 100, "name": "从者A", "count": 1, "pool_id": 601,
             "ts": _ts(2026, 2, 2)},
        ],
        year_pool_draws=[
            {"gid": 601, "name": "1.33池", "kind": "限定", "draws": 375,
             "ts": 0},
            {"gid": 602, "name": "330抽池", "kind": "限定", "draws": 330,
             "ts": 0},
        ],
        pool_five={"601": 5},
    )
    d = summary.build(model, saved_at=_ts(2026, 4, 10), region="安卓")
    # 旧五星/重复无法归属，330 保底池不代表 0 五星；直接不做最高/最低卡池结论
    assert "best_pool" not in d and "worst_pool" not in d
    html = summary_html(d)
    for gone in ('class="poolstrip"', 'class="poolfig"', 'class="poolbody"',
                 "最高出货", "最低出货", "欧非评级", "1.33池", "330抽池"):
        assert gone not in html
    txt = summary.text(d)
    assert "最高出货池" not in txt and "最低出货池" not in txt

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

def test_template_placeholders_all_filled_and_v7_layout():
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
    # 复读关键词区与不可靠卡池欧非区均已移除；只把两个新信息（年度称号/玩法标签）放进主视觉下方身份带
    for gone in ("年度总结", "YEAR IN KEYWORDS", "欧非评级", "最高出货",
                 "最低出货", "年度回望", "下一站", "TO BE CONTINUED",
                 "DATA NOTES", "仅全勤显示", "THANK YOU", "金光",
                 "预计 12/27 结束", "2026 缺口", "FINAL_EGGS"):
        assert gone not in html
    for label in ("年度称号", "玩法标签"):
        assert label in html
    for key in ("master_figure_equip00001.png", "master_face_equip00001.png",
                "item_100.png", "xpwrap", "annual", "ownerbar", "bondbar", "bgrid",
                "bevent", "an-art", "an-info", "xptopbar", "xptop",
                "anstats", "anstat", "closing", "fgseal",
                "cfin", "cghost"):
        assert key in html
    for gone in ('class="poolstrip"', 'class="final"', 'class="kwgrid"',
                 'class="poolbody"', 'class="poolfig"', 'class="kw"',
                 'class="xpfeat"', 'class="xpminis"', 'class="xpghostrank"'):
        assert gone not in html
    assert ".ownerbar{" in html and ".bgrid{" in html and ".xptop{" in html
    assert ".poolstrip{" not in html and ".kwgrid{" not in html and ".final{" not in html
    assert ".annual{position:relative;display:flex;align-items:stretch;margin-top:14px;min-height:396px" in html
    assert ".anstats{display:flex;gap:8px;margin-top:24px;max-width:none}" in html
    assert ".xpsvt{flex:1 1 0;min-width:0;padding:9px 8px 11px" in html
    assert ".xpsvt.top{flex:1.55 1 0" in html
    assert ".xpsvt.top .xpsart{width:204px}" in html
    assert ".xpsart{width:148px;height:220px" in html
    assert 'class="card"' in html and 'class="eclipse"' in html
    assert "迦勒底年度档案" in html and "数据截至" in html
    assert "DATA CUTOFF" not in html and "CHALDEA YEARBOOK" not in html
    assert '<div class="cap">' not in html
    assert html.count('<div class="cap2">') == 1
    # V8.4 封底卷尾 + 左下 CHALDEA 年份 + 右下 FGOUID 制作章；数据来源/版权是全卡最后一行
    assert '<div class="cfin"><span class="cln"></span><b>完</b><span class="cln"></span></div>' in html
    assert 'END OF VOL. 11' in html and '2027 再聚首' in html
    assert data["next_year"] == 2027
    assert "FGOUID" in html and "御 主 档 案" in html and "制作标识 · 2026" in html
    assert "CHALDEA" not in html and '<div class="endbrand"' not in html
    assert ".fgseal{" in html and "border-radius:50%" in html
    assert "width:93px;height:93px" in html
    assert ".fgseal{position:absolute;right:6px" in html
    # 卷尾文字与放大的圆章同处卷尾，页脚仍是最后一行
    closing_pos = html.index('<div class="closing">')
    assert html.index('<div class="fgseal">') > closing_pos
    assert html.index('<div class="foot">') > html.index('<div class="fgseal">')
    assert html.rindex('数据来源') > html.rindex('<div class="closing">')
    assert html.rindex('数据来源') > html.rindex('<div class="fgseal">')
    # 阅读顺序：封面/身份 → 年度从者 → 召唤 → XP → 战历 → 卷尾 → 左下品牌/右下章 → 页脚
    order = ['<div class="annual">', '<div class="sumhero">', '<div class="xpwrap">',
             '<div class="bgrid">', '<div class="closing">', '<div class="fgseal">',
             '<div class="foot">']
    poses = [html.index(x) for x in order]
    assert poses == sorted(poses)
    sum_pos = html.index('<div class="sumhero">')
    for later in ('<div class="sumstats">', '<div class="wallcap">',
                  '<div class="chartbox">', '<div class="chips">'):
        assert html.index(later) > sum_pos
    assert (html.index('<div class="wallcap">') < html.index('<div class="chartbox">')
            < html.index('<div class="chips">'))
    assert '<div class="ghost">03</div><div class="tt">召唤</div>' in html
    assert '<div class="ghost">04</div><div class="tt">抽卡 XP 画像</div>' in html
    assert '<div class="ghost">05</div><div class="tt">战历</div>' in html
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
    assert fav["class_cn"] == "弓兵" and fav["class_en"] == "Archer"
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
    assert html.count(style_attr) >= 1  # 出货率标题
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
    assert 'class="xptopbar"' in html and 'class="xpsvt top"' in html
    assert 'class="xpminis"' not in html and 'class="xpsvt top xpfeat"' not in html
    assert ".xptopbar{display:flex" in html
    assert ".xptopbar{display:flex;align-items:stretch;gap:28px" in html
    assert ".xptypes,.xpdiag{flex:1 1 0" in html
    assert ".apcircle .apple{width:28px;height:28px" in html
    assert ".xpsvt{flex:1 1 0;min-width:0;padding:9px 8px 11px" in html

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
    assert "XP 诊 断" in html and "按 5★ UP 投入估算" in html
    assert "中意从者" not in html and "偏好成分" not in html
    assert 'class="xpright"' not in html and 'class="xpdiag"' in html
    assert 'class="xpsmall"' not in html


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


def test_closing_text_uses_next_year_dynamically():
    m = _model(year=2027)
    data = summary.build(m, saved_at=_ts(2027, 4, 10), region="安卓",
                         uid="000000001")
    assert data["next_year"] == 2028
    html = summary_html(data)
    assert "2028 再聚首" in html and "2027 再聚首" not in html
    assert "END OF VOL. 12" in html


def test_owner_title_diverse_pool_behaviors_and_dedupes_style_tag():
    def title(**m):
        base = {"battles": {"events": [{}], "total_clears": 0},
                "style": {"tags": ["均衡党"]}}
        base.update(m)
        return summary_card._owner_title(base)

    assert title(pools=2) == "用情专一"
    assert title(pools=3) == "用情专一"
    assert title(pools=4) != "用情专一"
    assert title(pools=25, style={"tags": ["肝帝"]},
                 battles={"events": [{}], "total_clears": 1000}) == "博爱御主"
    assert title(pools=6, draw_months=12) == "月月有召"
    assert title(pools=4, draws=1000, top_pool_draws=600) == "专池深耕"
    # 福袋只按次数，不判断“命中”/想要哪位
    assert title(pools=5, bag_times=3, bag_five=3) == "迦勒底新星"
    assert title(pools=5, bag_times=5, bag_five=1) == "福袋常客"
    assert title(pools=5, attendance={"full": True}) == "全勤御主"
    # 战历称号“人理肝帝”与玩法标签“肝帝”撞名时，换成不重复的下一档
    assert title(pools=5, style={"tags": ["肝帝"]},
                 battles={"events": [{}], "total_clears": 1000}) == "迦勒底常驻"
    assert title(pools=5, battles={"events": [{}], "total_clears": 10}) == "迦勒底新星"


def test_legacy_summary_keywords_removed_and_badges_in_hero():
    m = _battle_model()
    m["seq_days"] = 100
    m["saved_at"] = _ts(2026, 4, 10)
    m["login_days"] = 358
    data = summary.build(m, saved_at=m["saved_at"], region="安卓",
                         uid="000000001", annual_svt_id=100)
    html = summary_html(data)
    # 8 项年度关键词里 6 项是正文数据的复读，整块删除；只保留未出现过的两项，挪到主视觉身份带
    assert "年度总结" not in html and "YEAR IN KEYWORDS" not in html
    assert 'class="kwgrid"' not in html and 'class="kw"' not in html
    assert "年度称号" in html and summary_card._owner_title(data) in html
    assert "玩法标签" in html and _esc_tag(data) in html
    assert 'class="ownerbar"' in html
    for gone in ("欧非评级", "最高出货", "最低出货", "年度回望",
                 "下一站", "TO BE CONTINUED", "FINAL_COPY_SETS",
                 "final_copy_index", "YEAR_COPY", "NEXT_COPY"):
        assert gone not in html
    assert not hasattr(summary_card, "FINAL_COPY_SETS")
    assert not hasattr(summary_card, "final_copy_index")
    assert "{{" not in html


def _esc_tag(data: dict) -> str:
    tags = (data.get("style") or {}).get("tags") or []
    return " / ".join(str(x) for x in tags) or "—"

def test_login_share_uses_player_start_and_current_day():
    saved = _ts(2026, 12, 26)
    # 缺 start：旧档回退区服开服日；满签天数以显式 today 为准
    m = _model(login_days=3727, saved_at=saved)
    d = summary.build(m, saved_at=saved, region="安卓", today=date(2026, 12, 26))
    sh = d["login_share"]
    assert sh["start_date"] == "2016-10-13" and sh["full_days"] == 3727
    assert sh["login_days"] == 3727
    assert sh["pct"] == 100.0 and sh["pct_text"] == "100%"
    assert d["player_start_date"] == "2016-10-13"

    # 玩家 2017 启程：SINCE/满签按该日期；分母到当前日期动态增长
    m2 = _model(start="2017-04-01", login_days=3000)
    day1 = date(2026, 12, 28)
    sh2 = summary.build(m2, saved_at=saved, region="安卓", today=day1)["login_share"]
    expected = (day1 - date(2017, 4, 1)).days + 1
    assert sh2["start_date"] == "2017-04-01"
    assert sh2["full_days"] == expected
    assert sh2["pct"] == round(min(100.0, 3000 / expected * 100), 1)
    sh3 = summary.build(m2, saved_at=saved, region="安卓", today=date(2026, 12, 29))["login_share"]
    assert sh3["full_days"] == expected + 1
    assert sh3["pct"] == round(min(100.0, 3000 / (expected + 1) * 100), 1)

    # 缺 start 时区服兜底；iOS 首开 2016-09-29 的满签天数不同
    sh4 = summary.build(_model(login_days=3727), saved_at=saved, region="苹果",
                        today=date(2026, 12, 26))["login_share"]
    assert sh4["start_date"] == "2016-09-29" and sh4["full_days"] == 3741
    assert sh4["pct"] == 99.6 and sh4["pct_text"] == "99.6%"
    # 未知区服按 iOS 首开；不超 100%；无 saved_at / 无登录天数不猜
    assert summary.build(m, saved_at=saved, region="",
                         today=date(2026, 12, 26))["login_share"]["full_days"] == 3741
    high = _model(login_days=9999)
    assert summary.build(high, saved_at=saved, region="安卓",
                         today=date(2026, 12, 26))["login_share"]["pct"] == 100.0
    assert summary.build(_model(login_days=100), today=date(2026, 12, 26))["login_share"] == {}
    assert summary.build(_model(login_days=0), saved_at=saved, region="安卓",
                         today=date(2026, 12, 26))["login_share"] == {}


def test_login_share_ring_rendered_from_percentage():
    m = _model(start="2017-04-01", login_days=3000, saved_at=_ts(2026, 12, 26))
    day = date(2026, 12, 28)
    data = summary.build(m, saved_at=m["saved_at"], region="安卓", today=day)
    full_days = (day - date(2017, 4, 1)).days + 1
    html = summary_html(data)
    assert "SINCE 2017-04-01" in html
    assert "签到 3,000 / 满签" in html and f"{full_days:,} 天" in html
    assert data["login_share"]["pct_text"] in html
    assert 'stroke-dasharray="' in html
    # 无 saved_at：进度环空、百分比「—」，不拿当前日期补；仍显示启程日/签到数
    data2 = summary.build(_model(start="2017-04-01", login_days=123), today=day)
    html2 = summary_html(data2)
    assert "—" in html2 and "签到 123 天" in html2
    assert "SINCE 2017-04-01" in html2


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
    }, "bonds": {"100": 9, "200": 11}}
    xp = {"draws_by_svt": {100: 300, 200: 50}, "top": [], "personas": []}
    auto = summary.build_annual_servant(base, xp, meta=meta)
    # 100 的 UP 投入更高，但新规则按 出货率/等级/今年获得/中意 综合评分：
    # 200 等级 120、今年获得 ×5 -> 综合分更高
    assert auto["svt_id"] == 200 and auto["pinned"] is False
    assert auto["count"] == 5 and auto["draws"] == 50
    assert auto["lv"] == 120 and auto["obtain"] == 5 and auto["bond"] == 11
    assert auto["pool_rate"] == 1.0
    assert auto["first_date"] == "2026-08-08"
    assert auto["art"] == "art_200.png"
    assert auto["art_url"].endswith("/CharaGraph/200/200b@1.png")
    pinned = summary.build_annual_servant(base, xp, annual_svt_id=100, meta=meta)
    assert pinned["svt_id"] == 100 and pinned["pinned"] is True
    assert pinned["draws"] == 300 and pinned["art"] == "art_100.png"
    fallback = summary.build_annual_servant(base, xp, annual_svt_id=999, meta=meta)
    assert fallback["svt_id"] == 200 and fallback["pinned"] is False
    assert summary.build_annual_servant(_model(grid_year=[]), xp) is None
    html = summary_html(summary.build(_model(grid_year=[]),
                                      saved_at=_ts(2026, 4, 10), region="安卓"))
    assert "年度从者待定" in html


def test_annual_servant_uses_highest_np_copy_level():
    model = _model(
        grid_year=[{"svt_id": 2301100, "name": "玉兔", "count": 6, "pool_id": 1,
                    "ts": _ts(2026, 8, 10)}],
        year_pool_draws=[
            {"gid": 1, "name": "玉兔池", "kind": "限定", "draws": 100, "ts": 0},
        ],
        pool_five={"1": 1},
    )
    # 一个满宝 1 级副本 + 一个 1 宝 120 级副本：
    # 年度从者展示最高宝具副本（等级取 1），不是全局最高等级（120）
    meta = {"usv_raw": merge_rows([
        {"svtId": 2301100, "lv": 1, "treasureDeviceLv1": 5},
        {"svtId": 2301100, "lv": 120, "treasureDeviceLv1": 1},
    ])}
    a = summary.build_annual_servant(model, xp={}, meta=meta)
    assert a["lv"] == 1 and a["np"] == 5
    data = summary.build(model, saved_at=_ts(2026, 12, 27), region="安卓",
                         meta=meta)
    html = summary_html(data)
    assert "<span>等级</span><b>Lv.1</b>" in html
    # 同宝具等级时取等级最高的副本；np 不再把多副本的宝具等级相加
    same_np = merge_rows([
        {"svtId": 2301100, "lv": 50, "treasureDeviceLv1": 5},
        {"svtId": 2301100, "lv": 90, "treasureDeviceLv1": 5},
        {"svtId": 2301100, "lv": 120, "treasureDeviceLv1": 1},
    ])
    b = summary.build_annual_servant(model, xp={},
                                     meta={"usv_raw": same_np})
    assert b["lv"] == 90 and b["np"] == 5


def test_annual_servant_pool_rate_aggregates_multiple_up_banners(monkeypatch):
    model = _model(
        grid_year=[{"svt_id": 100, "name": "新从者A", "count": 3, "pool_id": 801,
                    "ts": _ts(2026, 8, 8)}],
        year_pool_draws=[
            {"gid": 801, "name": "初回 UP", "kind": "限定", "draws": 100, "ts": 0},
            {"gid": 802, "name": "复刻 UP", "kind": "限定", "draws": 200, "ts": 0},
            {"gid": 803, "name": "福袋", "kind": "福袋", "draws": 11, "ts": 0},
            {"gid": 804, "name": "别的 UP", "kind": "限定", "draws": 50, "ts": 0},
        ],
        pool_five={"801": 1, "802": 3, "803": 5, "804": 2},
    )
    # 801/802 都是该从者的 UP 池；803 福袋、804 非该从者 UP 不计入
    monkeypatch.setattr(summary, "_load_pool_lists",
                        lambda gids: ({801: [100], 802: [100],
                                       803: [100], 804: [999]}, {}))
    xp = {"draws_by_svt": {100: 10}, "top": [], "personas": []}
    meta = {"usv_raw": {"100": {"lv": "100", "treasureDeviceLv1": "2"}}}
    a = summary.build_annual_servant(model, xp, meta=meta)
    # (1 + 3) / (100 + 200) = 1.333...%，不是只看首次池 1/100=1%
    assert a["pool_rate"] == 1.33
    assert a["pool_ids"] == [801, 802]
    html = summary_html(summary.build(model, saved_at=_ts(2026, 4, 10),
                                      region="安卓", meta=meta))
    assert "<span>卡池出货率</span><b>1.33%</b>" in html
    assert "首次池出货率" not in html


def test_annual_servant_pool_rate_excludes_bag_only_candidates(monkeypatch):
    model = _model(
        grid_year=[{"svt_id": 100, "name": "袋中从者", "count": 1, "pool_id": 901,
                    "ts": _ts(2026, 2, 2)}],
        year_pool_draws=[
            {"gid": 901, "name": "福袋", "kind": "福袋", "draws": 11, "ts": 0},
            {"gid": 902, "name": "另一UP", "kind": "限定", "draws": 20, "ts": 0},
        ],
        pool_five={"901": 2, "902": 1},
    )
    # 有 featured 数据且 100 只命中福袋 -> 不拿福袋的 2/11 当卡池出货率
    monkeypatch.setattr(summary, "_load_pool_lists",
                        lambda gids: ({901: [100], 902: [999]}, {}))
    xp = {"draws_by_svt": {100: 1}, "top": [], "personas": []}
    a = summary.build_annual_servant(model, xp)
    assert a["pool_rate"] is None and a["pool_ids"] == []
    assert a["pool_id"] == 901


def test_annual_art_random_pool_includes_costumes(monkeypatch):
    model = _model(grid_year=[{
        "svt_id": 100100, "name": "阿尔托莉雅·潘德拉贡", "count": 1,
        "pool_id": 1, "ts": _ts(2026, 8, 8)}])
    seen = []

    def pick(seq):
        seq = list(seq)
        seen.append(seq)
        return seq[-1] if len(seen) == 1 else seq[0]

    monkeypatch.setattr(summary.random, "choice", pick)
    a = summary.build_annual_servant(model, xp={}, annual_svt_id=100100)
    assert len(seen[0]) >= 5
    assert any("100130" in u for u in seen[0])     # 灵衣立绘也在随机池
    assert a["art_url"] == seen[0][-1]
    assert a["art"].startswith("art_100100") and a["art"].endswith(".png")
    # 再获取一次可以换到池内另一张（不再固定 b@1）
    b = summary.build_annual_servant(model, xp={}, annual_svt_id=100100)
    assert b["art_url"] == seen[1][0]
    assert b["art_url"] != a["art_url"] or len(set(seen[0])) == 1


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
    assert a["art"] in html and a["art_url"].endswith("/CharaGraph/200/200b@1.png")
    assert "今年获得" in html and "首次获得" in html
    # 非今年五星的手动指定被忽略（调用方也会拒绝）
    data2 = summary.build(m, saved_at=m["saved_at"], region="安卓",
                          annual_svt_id=2801100)
    assert data2["annual_servant"]["pinned"] is False


def test_xp_top_uses_half_body_and_draw_highlight():
    xp = {
        "tags": ["熟女党"], "personas": [{"label": "熟女党", "share": 96.5}],
        "top": [
            {"svt_id": 4000100, "name": "U-奥尔加玛丽",
             "class_cn": "兽", "class_en": "Beast",
             "draws": 375, "half": "art_4000100_n.png",
             "half_url": "https://example.invalid/4000100.png"},
            {"svt_id": 301300, "name": "斯卡哈",
             "class_cn": "枪兵", "class_en": "Lancer",
             "draws": 50, "half": "art_301300_n.png",
             "half_url": "https://example.invalid/301300.png"},
        ],
        "verdict": "测试诊断",
    }
    html = summary_card._xp_zone({"xp": xp})
    assert html.count('class="xpsvt') == 2
    assert 'class="xpsvt top"' in html
    assert '<em class="xcls">Beast</em>' in html and '<em class="xcls">Lancer</em>' in html
    assert "兽</div>" not in html and "枪兵" not in html
    assert "art_4000100_n.png" in html and "art_301300_n.png" in html
    assert "xpfig" not in html and "xpbar" not in html
    assert "xpfeat" not in html and "xpminis" not in html and "xpghostrank" not in html
    styles = [chunk.split('"', 1)[0]
              for chunk in html.split('class="xpart" style="')[1:]]
    # 第一张（375 抽）高亮/更不透明；第二张（50 抽）更暗
    assert "opacity:1.00" in styles[0] and "opacity:0.61" in styles[1]
    assert "box-shadow:0 0 36px" in styles[0]

def test_bond_overview_counts_and_strip():
    m = _model()
    meta = {"bonds": {"100": "15", "200": "10", "300": "5", "400": "0",
                      "bad": "x"}}
    data = summary.build(m, saved_at=_ts(2026, 4, 10), region="安卓",
                         uid="000000001", meta=meta)
    assert data["bond_overview"] == {
        "available": True, "total": 3, "max": 15,
        "ten_plus": 2, "fifteen": 1}
    html = summary_html(data)
    assert 'class="bondbar"' in html
    assert "BOND ARCHIVE" in html and "羁绊概览" in html
    assert "最高羁绊 <b>Lv.15</b>" in html
    assert "羁绊 10+ <b>2</b> 位" in html
    assert "羁绊 15 <b>1</b> 位" in html
    assert "已结缘 <b>3</b> 位" in html
    assert "暂无羁绊记录" not in html
    assert "羁绊概览：最高 Lv.15" in summary.text(data)
    # 缺 bonds / 旧数据无 bond_overview 时优雅降级
    data2 = summary.build(m, saved_at=_ts(2026, 4, 10), region="安卓")
    assert data2["bond_overview"]["available"] is False
    assert "暂无羁绊记录" in summary_html(data2)
    data3 = dict(data)
    data3.pop("bond_overview")
    assert "暂无羁绊记录" in summary_html(data3)
    # 空 bonds 同样视为暂无
    data4 = summary.build(m, saved_at=_ts(2026, 4, 10), region="安卓",
                          meta={"bonds": {}})
    assert data4["bond_overview"]["available"] is False


def test_chips_include_pool_engagement():
    html = summary_card._chips({"draws": 100, "pools": 4,
                                "year_all": 5, "year_mine": 2})
    assert "今年抽过 <b>4 个卡池</b> · 池均 <b>25 抽</b>" in html
    assert "福袋" not in html and "自选" not in html
    html2 = summary_card._chips({"draws": 100, "pools": 0})
    assert "个卡池" not in html2
    # 真实 build 集成：池数/抽数落到数据行
    data = summary.build(_xp_model(), saved_at=_ts(2026, 4, 10),
                         region="安卓")
    assert data["pools"] == 5 and data["draws"] > 0
    html3 = summary_html(data)
    assert f"今年抽过 <b>{data['pools']} 个卡池</b>" in html3


def test_class_names_use_english_gold_in_annual_battle_and_xp():
    annual = summary_card._annual_zone({"year": 2026, "annual_servant": {
        "name": "测试从者", "class_cn": "弓兵", "class_en": "Archer",
        "lv": 100, "bond": 5, "count": 2, "pool_rate": 1.0,
    }})
    assert '<span class="acls">Archer</span>' in annual
    assert "弓兵" not in annual
    cols = summary_card._class_cols([
        {"key": "archer", "name": "弓兵", "icon": "cls_archer.png", "count": 3},
        {"key": "pretender", "name": "伪装者", "icon": "cls_pretender.png", "count": 2},
        {"key": "extra1", "name": "额外Ⅰ", "icon": "missing.png", "count": 0},
    ], live=True)
    assert '<div class="cname">Archer</div>' in cols
    assert '<div class="cname">Pretender</div>' in cols
    assert '<div class="cname">Extra I</div>' in cols
    assert "弓兵" not in cols and "伪装者" not in cols and "额外Ⅰ" not in cols
    tpl = (summary_card.PKG / "templates" / "summary_card.html").read_text(encoding="utf-8")
    assert ".anmeta .acls{" in tpl and ".anmeta .afav{" in tpl
    assert ".bevent .cname{color:var(--gold-hi)" in tpl
    assert ".xpsmeta .xcls{" in tpl


def test_wall_avatars_staggered_and_limit_kept():
    assert summary_card.WALL_SHOW == 12
    html = summary_card.summary_html(summary.build(
        _battle_model(), saved_at=_ts(2026, 4, 10), region="安卓"))
    assert ".wring{width:70px;height:70px" in html
    assert ".wring img{display:block;width:66px;height:66px" in html
    assert ".wcell.up{transform:translateY(-10px)}" in html
    assert ".wcell.dn{transform:translateY(10px)}" in html
    assert "展示前" not in html or "前 12 位" in html
    # 超过 12 位时仍展示前 12 位
    from tests.test_summary import _model as _mk
    grid = [{"svt_id": 1000 + i, "name": f"从者{i}", "count": 1,
             "pool_id": 1, "ts": _ts(2026, 1, 1)} for i in range(15)]
    d = summary.build(_mk(grid_year=grid), saved_at=_ts(2026, 4, 10), region="安卓")
    wall_html, note = summary_card._wall(d)
    assert wall_html.count('class="wcell') == 12
    assert "展示前 12 位" in note


def test_annual_scoring_combines_rate_level_bond_and_favorite():
    model = _model(
        grid_year=[
            {"svt_id": 100, "name": "从者A", "count": 1, "pool_id": 501,
             "ts": _ts(2026, 8, 8)},
            {"svt_id": 200, "name": "从者B", "count": 5, "pool_id": 502,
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
    }, "bonds": {"100": 3, "200": 11, "300": 7}}
    data = summary.build(model, saved_at=_ts(2026, 12, 26), region="安卓",
                         meta=meta)
    a = data["annual_servant"]
    # B 的宝具 5 -> 出货率 20% / 等级 15%；A 的宝具 1 -> 5% / 30%。
    # B 同时拿到等级/获得/羁绊满归一，综合分 0.55；A 只有出货率最高，0.05。
    assert a["svt_id"] == 200 and a["lv"] == 120 and a["obtain"] == 5
    assert a["np"] == 5 and a["favorite"] is False and a["is_new"] is False
    assert a["bond"] == 11
    assert a["pool_rate"] == 1.0 and a["score"] == pytest.approx(0.55)
    assert a["weights"] == {
        "rate": 0.20, "lv": 0.15, "obtain": 0.20, "bond": 0.2,
        "favorite": 0.15, "new_year": 0.10}
    # A 只有出货率最高；中意 +15% 也不足以反超 B
    model["push"] = {"svt_id": 100, "name": "从者A"}
    data2 = summary.build(model, saved_at=_ts(2026, 12, 26), region="安卓",
                          meta=meta)
    assert data2["annual_servant"]["svt_id"] == 200
    assert data2["annual_servant"]["score"] == pytest.approx(0.55)
    # 手动指定优先
    data3 = summary.build(model, saved_at=_ts(2026, 12, 26), region="安卓",
                          annual_svt_id=300, meta=meta)
    assert data3["annual_servant"]["svt_id"] == 300
    assert data3["annual_servant"]["pinned"] is True
    html = summary_html(data3)
    assert "<span>等级</span><b>Lv.100</b>" in html
    assert "<span>羁绊等级</span><b>Lv.7</b>" in html
    assert "<span>今年获得</span><b>×1</b>" in html
    assert "<span>卡池出货率</span><b>1.00%</b>" in html
    assert "宝具" not in html


@pytest.mark.parametrize(("np_lv", "rate_w", "lv_w"), [
    ("1", 0.05, 0.30), ("2", 0.05, 0.30),
    ("3", 0.10, 0.25), ("4", 0.10, 0.25),
    ("5", 0.20, 0.15), ("6", 0.20, 0.15),
])
def test_annual_dynamic_weight_by_np(np_lv, rate_w, lv_w):
    model = _model(
        grid_year=[{"svt_id": 100, "name": "动态权重", "count": 1, "pool_id": 1,
                    "ts": _ts(2026, 8, 8)}],
        year_pool_draws=[{"gid": 1, "name": "池", "kind": "限定", "draws": 100, "ts": 0}],
        pool_five={"1": 1},
    )
    meta = {"usv_raw": {"100": {"lv": "100", "treasureDeviceLv1": np_lv}},
            "bonds": {"100": 5}}
    a = summary.build_annual_servant(model, xp={}, annual_svt_id=100, meta=meta)
    assert a["np"] == int(np_lv)
    assert a["weights"]["rate"] == pytest.approx(rate_w)
    assert a["weights"]["lv"] == pytest.approx(lv_w)
    assert a["weights"]["obtain"] == pytest.approx(0.20)
    assert a["weights"]["bond"] == pytest.approx(0.20)
    assert a["weights"]["favorite"] == pytest.approx(0.15)
    assert a["weights"]["new_year"] == pytest.approx(0.10)
    assert sum(a["weights"].values()) == pytest.approx(1.0)


def test_annual_new_release_bonus_is_direct_ten_percent(monkeypatch):
    model = _model(
        grid_year=[
            {"svt_id": 10, "name": "旧从者", "count": 1, "pool_id": 801,
             "cno": 300, "ts": _ts(2026, 8, 8)},
            {"svt_id": 20, "name": "新从者", "count": 1, "pool_id": 802,
             "cno": 400, "ts": _ts(2026, 7, 7)},
        ],
        year_pool_draws=[
            {"gid": 801, "name": "池801", "kind": "限定", "draws": 100, "ts": 0},
            {"gid": 802, "name": "池802", "kind": "限定", "draws": 100, "ts": 0},
        ],
        pool_five={"801": 1, "802": 1},
        year_new_cno=400,
    )
    monkeypatch.setattr(summary, "_load_pool_lists",
                        lambda gids: ({801: [10], 802: [20]}, {}))
    meta = {"usv_raw": {
        "10": {"lv": "100", "treasureDeviceLv1": "2"},
        "20": {"lv": "100", "treasureDeviceLv1": "2"},
    }, "bonds": {"10": 5, "20": 5}}
    a = summary.build_annual_servant(model, xp={}, meta=meta)
    # 其它指标全相同；旧从者首次获得更晚，但新从者靠实装项 +10% 胜出
    assert a["svt_id"] == 20 and a["is_new"] is True
    assert a["score"] == pytest.approx(0.10)
    assert a["weights"]["new_year"] == pytest.approx(0.10)
    # 全部候选都是本年度新实装时，仍各加满 10%（不是归一化后变 0）
    both_new = _model(
        grid_year=[
            {"svt_id": 10, "name": "新从者A", "count": 1, "pool_id": 801,
             "cno": 400, "ts": _ts(2026, 8, 8)},
            {"svt_id": 20, "name": "新从者B", "count": 1, "pool_id": 802,
             "cno": 401, "ts": _ts(2026, 7, 7)},
        ],
        year_pool_draws=model["year_pool_draws"],
        pool_five=model["pool_five"],
        year_new_cno=400,
    )
    b = summary.build_annual_servant(both_new, xp={}, meta=meta)
    assert b["is_new"] is True
    assert b["score"] == pytest.approx(0.10)


def test_annual_favorite_bonus_and_marker(monkeypatch):
    model = _model(
        grid_year=[
            {"svt_id": 10, "name": "从者A", "count": 1, "pool_id": 601,
             "ts": _ts(2026, 6, 1)},
            {"svt_id": 20, "name": "从者B", "count": 1, "pool_id": 602,
             "ts": _ts(2026, 7, 1)},
        ],
        year_pool_draws=[
            {"gid": 601, "name": "池601", "kind": "限定", "draws": 100, "ts": 0},
            {"gid": 602, "name": "池602", "kind": "限定", "draws": 100, "ts": 0},
        ],
        pool_five={"601": 1, "602": 1},
        push={"svt_id": 20, "name": "从者B"},
    )
    monkeypatch.setattr(summary, "_load_pool_lists",
                        lambda gids: ({601: [10], 602: [20]}, {}))
    meta = {"usv_raw": {
        "10": {"lv": "100", "treasureDeviceLv1": "2"},
        "20": {"lv": "100", "treasureDeviceLv1": "2"},
    }, "bonds": {"10": 5, "20": 5}}
    data = summary.build(model, saved_at=_ts(2026, 12, 26), region="安卓",
                         meta=meta)
    a = data["annual_servant"]
    assert a["svt_id"] == 20 and a["favorite"] is True
    assert a["score"] == pytest.approx(0.15)
    html = summary_html(data)
    assert '<span class="afav">中意</span>' in html
    assert "中意" in summary.text(data)


def test_annual_small_sample_pool_rate_shrink(monkeypatch):
    model = _model(
        grid_year=[
            {"svt_id": 100, "name": "小样本", "count": 1, "pool_id": 701,
             "ts": _ts(2026, 7, 28)},
            {"svt_id": 200, "name": "大样本", "count": 5, "pool_id": 702,
             "ts": _ts(2026, 6, 18)},
        ],
        year_pool_draws=[
            {"gid": 701, "name": "小池", "kind": "限定", "draws": 6, "ts": 0},
            {"gid": 702, "name": "大池", "kind": "限定", "draws": 600, "ts": 0},
        ],
        pool_five={"701": 1, "702": 5},
        push={"svt_id": 200, "name": "大样本"},
    )
    monkeypatch.setattr(summary, "_load_pool_lists",
                        lambda gids: ({701: [100], 702: [200]}, {}))
    meta = {"usv_raw": {
        "100": {"lv": "90", "treasureDeviceLv1": "1"},
        "200": {"lv": "120", "treasureDeviceLv1": "5"},
    }, "bonds": {"100": 9, "200": 15}}
    a = summary.build_annual_servant(model, xp={}, meta=meta)
    assert a["svt_id"] == 200
    assert a["pool_rate"] == pytest.approx(0.83, abs=0.01)
    small = summary.build_annual_servant(model, xp={}, annual_svt_id=100, meta=meta)
    assert small["pool_rate"] == 16.67   # 展示仍为原始出货率
    # 评分先验：小样本 1/6 向 1% 收缩到 3.61%，大样本 5/600 为 0.84%
    assert summary._annual_rate_for_score(1, 6) == pytest.approx(1.3 / 36 * 100)
    assert summary._annual_rate_for_score(5, 600) == pytest.approx(5.3 / 630 * 100)
    assert summary._annual_rate_for_score(0, 0) is None

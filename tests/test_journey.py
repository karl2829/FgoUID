# -*- coding: utf-8 -*-
"""旅程记录：box 口径、百级、十绊、主线与旧快照降级。"""
from core.journey import build, text
from core.journey_card import TEMPLATE, journey_html


def _rep(**kw):
    base = {
        "userGame": [{"userId": 1, "name": "测试", "lv": 160,
                      "pushUserSvtId": 100100, "friendCode": "100000000001"}],
        "userSvt": [], "userSvtStorage": [], "userSvtCollection": [],
        "userQuest": [], "userSvtGrand": [],
    }
    base.update(kw)
    return base


def _model(**kw):
    base = {
        "name": "测试", "lv": "160", "start": "2016-10-15",
        "login_days": 3600, "seq_days": 1200, "friend_code": "100000000001",
        "five_owned": 3,
        "push": {"svt_id": 100100, "name": "阿尔托莉雅·潘德拉贡", "lv": 120,
                 "face": "face_100100.png",
                 "face_url": "https://static.atlasacademy.io/JP/Faces/f_1001000.png"},
        "grand": [{"cls": "saber", "name": "阿尔托莉雅·潘德拉贡", "lv": 120, "np": 5,
                   "face": "face_100100.png", "icon": "cls_saber.png", "ces": []}],
    }
    base.update(kw)
    return base


def _meta(**kw):
    base = {"bonds": {"100100": 14, "102900": 10, "202000": 9, "301900": 10,
                      "800100": 5, "9300010": 10}}
    base.update(kw)
    return base


def test_journey_counts_box_only_and_skips_enemies():
    rep = _rep(
        userSvt=[
            {"svtId": 100100, "lv": 120, "treasureDeviceLv1": 5},
            {"svtId": 100100, "lv": 90, "treasureDeviceLv1": 1},   # 多副本：不能取 90
            {"svtId": 102900, "lv": 100, "treasureDeviceLv1": 1},
            {"svtId": 202000, "lv": 90, "treasureDeviceLv1": 2},
            {"svtId": 301900, "lv": 100, "treasureDeviceLv1": 1},
            {"svtId": 800100, "lv": 90, "treasureDeviceLv1": 1},
            {"svtId": 9300010, "lv": 100, "treasureDeviceLv1": 1},  # 敌方，不在 DB
        ],
        userSvtStorage=[
            {"svtId": 900900, "lv": 100, "treasureDeviceLv1": 1},
            {"svtId": 103000, "lv": 50, "treasureDeviceLv1": 1},
            {"svtId": 9400001, "lv": 1},                            # 礼装，不是从者
        ],
    )
    j = build(rep, _model(), _meta())
    assert j["owned"] == 5          # 只数 box；保管室不重复计，敌方/礼装不算
    assert j["five_owned"] == 3     # 100100 / 102900 / 202000（900900 在保管室，不计）
    assert j["lv100"] == 3          # 100100(120) / 102900 / 301900
    assert j["bond10"] == 3         # 100100 / 102900 / 301900；敌人 9300010 不算
    assert j["diag"]["box_real"] == 5
    assert j["diag"]["storage_real"] == 2
    assert j["diag"]["union_real"] == 7   # 诊断参考：并集
    assert j["diag"]["lv100_box"] == 3
    assert j["diag"]["five_box"] == 3


def test_push_uses_max_np_and_bond():
    rep = _rep(userSvt=[
        {"svtId": 100100, "lv": 120, "treasureDeviceLv1": 5},
        {"svtId": 100100, "lv": 1, "treasureDeviceLv1": 1},
    ])
    j = build(rep, _model(), _meta())
    assert j["push"]["np"] == 5
    assert j["push"]["bond"] == 14
    assert j["push"]["lv"] == 120


def test_main_story_picks_latest_real_chapter_and_skips_events():
    rep = _rep(userQuest=[
        {"questId": 4000500, "clearNum": 1},
        {"questId": 4000577, "clearNum": 1},
        {"questId": 94000501, "clearNum": 1},   # 活动 main，id >= 1000 万
        {"questId": 4000600, "clearNum": 0},    # 没通关
    ])
    j = build(rep, _model(), _meta())
    assert j["main"]["quest_id"] == 4000577
    assert "奏章Ⅳ" in j["main"]["war"]


def test_main_story_prefers_chapter_order_over_larger_quest_id():
    """4000600「终章_序」id 更大，但 war_id 还是 Ordeal Call，不能盖过奏章Ⅳ。"""
    rep = _rep(userQuest=[
        {"questId": 4000577, "clearNum": 1},
        {"questId": 4000600, "clearNum": 1},
    ])
    j = build(rep, _model(), _meta())
    assert j["main"]["quest_id"] == 4000577
    assert "奏章Ⅳ" in j["main"]["war"]


def test_push_resolves_user_svt_id_when_model_push_missing():
    rep = _rep(userGame=[{"userId": 1, "name": "测试", "lv": 160,
                          "pushUserSvtId": 1639626, "friendCode": "100000000001"}],
               userSvt=[{"id": 1639626, "svtId": 100100, "lv": 120,
                         "treasureDeviceLv1": 5}])
    m = _model(push={})
    j = build(rep, m, _meta())
    assert j["push"]["svt_id"] == 100100
    assert j["push"]["np"] == 5


def test_main_story_empty_when_only_event_main():
    rep = _rep(userQuest=[{"questId": 94000501, "clearNum": 1}])
    j = build(rep, _model(), _meta())
    assert j["main"] == {}


def test_journey_card_old_snapshot_has_refresh_hint_and_no_empty_src():
    m = _model()
    html = journey_html(m)
    assert "旅程数据是旧版快照" in html
    assert "fgo刷新" in html
    assert 'src=""' not in html
    assert "未设置冠位编队" not in html   # 有 grand


def test_journey_card_old_snapshot_bond10_fallback():
    m = _model()
    html = journey_html(m, {"bond10": 84})
    assert "84" in html
    assert "旅程数据是旧版快照" in html


def test_journey_card_no_push_no_grand_placeholders():
    m = _model(push={}, grand=[])
    html = journey_html(m)
    assert "未设置中意从者" in html
    assert "未设置冠位编队" in html
    assert 'src=""' not in html


def test_footer_sources_match_used_data():
    html = journey_html(_model())
    assert "游戏登录快照・fgo-wiki・Atlas Academy API" in html
    html2 = journey_html(_model(push={}, grand=[]))
    assert "数据来源　游戏登录快照　｜" in html2


def test_main_only_shows_chapter_not_task_name_or_id():
    rep = _rep(userQuest=[{"questId": 4000577, "clearNum": 1}])
    m = _model()
    m["journey"] = build(rep, m, _meta())
    html = journey_html(m)
    assert "奏章Ⅳ" in html
    assert "当前任务" not in html
    assert "欢迎来到地狱" not in html
    assert "#4000577" not in html


def test_journey_timeline_line_width_is_dynamic():
    """主线章节右栏按内容自适应，中间连线随章节名长短伸缩，不再固定 440px。"""
    tpl = TEMPLATE.read_text(encoding="utf-8")
    assert ".jnow{width:440px" not in tpl
    assert ".jnow{flex:0 1 auto;width:auto;max-width:440px" in tpl
    assert ".jline{flex:1;" in tpl


def test_text_fallback_works():
    rep = _rep(userSvt=[{"svtId": 100100, "lv": 120, "treasureDeviceLv1": 5}],
               userQuest=[{"questId": 4000577, "clearNum": 1}])
    m = _model()
    m["journey"] = build(rep, m, _meta())
    out = text(m)
    assert "旅程记录" in out
    assert "奏章Ⅳ" in out
    assert "Lv.120" in out

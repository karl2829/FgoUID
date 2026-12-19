# -*- coding: utf-8 -*-
"""官网公告清洗规则：活动/卡池只认官网，说明/福利公告排除，标题只去排版符号。"""
from core import official


def test_clean_title_removes_outer_tags_and_quotes():
    assert official.clean_title("【限时】『「第2部 终章」开幕前夕纪念活动』举办！") == \
        "「第2部 终章」开幕前夕纪念活动举办"
    assert official.clean_title("【限时】「最终物资补给作战」举办！") == \
        "「最终物资补给作战」举办"


def test_explainer_announcement_is_not_gacha():
    assert official.classify("召唤", "介绍Saber职阶的推荐召唤内容！") is None
    assert official.classify("召唤", "『「冠位戴冠战：Caster」推荐召唤』！") == "gacha"


def test_welfare_announcement_is_not_event():
    assert official.classify("活动", "【限时】赠送使用…的纪念概念礼装！") is None
    assert official.classify("活动", "使用特别兑换券交换获得「关西区域」的「英灵星行」！") is None
    assert official.classify("活动", "【限时】「最终物资补给作战」举办！") == "event"


def test_missing_dates_are_not_guessed():
    rec = official.to_record({"id": "1", "title": "「某活动」举办！", "kind": "活动",
                              "start_at": "", "end_at": ""})
    assert rec["start_at"] == "" and rec["end_at"] == ""


def test_maintenance_after_open_is_not_a_maintenance_event():
    assert official.classify("维护", "活动维护公告（2026年12月10日 14时）") == "maint"
    assert official.classify("维护", "【公告PV公开中！】「第2部 终章」12月20日（周日）维护后开幕！") is None


def test_official_announcement_opening_is_event_not_dropped():
    """官网列表把「第2部 终章」开幕归到 公告，但其是正式活动，不能丢。"""
    assert official.classify("公告", "「第2部 终章」开幕！") == "event"
    assert official.classify("公告", "「冠位戴冠战：Caster」开幕！") == "event"
    assert official.classify("公告", "「第2部 终章_序」开幕！") == "event"

    rec = official.to_record({
        "id": "18734", "kind": "公告", "title": "「第2部 终章」开幕",
        "ctime": "2026-12-18 14:23:22",
        "start_at": "2026-12-20", "end_at": "2026-12-31 23:59",
        "img_url": "https://example.invalid/banner.png",
    })
    assert rec is not None
    assert rec["kind"] == "event"
    assert rec["title"] == "「第2部 终章」开幕"
    assert rec["start_at"] == "2026-12-20"
    assert rec["end_at"] == "2026-12-31"


def test_pv_and_non_opening_announcements_are_not_events():
    assert official.classify(
        "公告",
        "【公告PV公开中！】「第2部 终章」12月20日（周日）维护后开幕！",
    ) is None
    rec = official.to_record({
        "id": "18705", "kind": "公告",
        "title": "【公告PV公开中！】「第2部 终章」12月20日（周日）维护后开幕！",
        "start_at": "", "end_at": "", "ctime": "2026-12-11 14:03:10",
    })
    assert rec is None
    assert official.classify("公告", "魔力棱镜交换追加限定概念礼装！") is None


def test_export_merge_drops_stale_reclassified_rows():
    """源库仍存在但已不再收录的旧公告，下次导出时要从合并结果中移除。"""
    from tools import export_official

    old = {
        "events": [{"id": "18705", "kind": "maint"},
                   {"id": "keep-old", "kind": "event"}],
        "gacha": [],
    }
    new = {"events": [{"id": "18734", "kind": "event"}], "gacha": []}
    merged = export_official.merge_records(old, new, {"18705", "18734"})
    ids = {r["id"] for r in merged["events"].values()}
    assert ids == {"18734", "keep-old"}

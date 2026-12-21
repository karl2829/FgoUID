# -*- coding: utf-8 -*-
"""周常卡：当前周集合推算、完成判定、缺失/过期提示与通用模板骨架。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from core import daily, daily_card

NOW = int(datetime(2026, 12, 21, 10, 0, tzinfo=timezone(timedelta(hours=8))).timestamp())


def _rep(entries):
    return {"userEventMission": entries}


def _model(weekly):
    return {
        "stats": {"lv": 150, "ap": 140, "ap_max": 142, "stone": 30, "ticket": 2,
                  "seq_login": 100, "total_login": 200, "friends": 20,
                  "cost_max": 115, "svt_keep": 300, "equip_keep": 300},
        "slots": {}, "grail": {"month_left": 1, "month_cap": 2, "month_used": 1,
                               "cost": 1000, "coins": 5000, "total_casts": 3},
        "monthly": {"ticket": {"got": 2, "cap": 5}, "dream": {"got": 1, "cap": 1}},
        "present": 3, "board": {"boards": [], "got": 0, "total": 0},
        "weekly": weekly,
    }


def test_current_week_set_is_resolved_past_missing_dates():
    """weekly_sets 100491+ 的 started_at/ended_at 是 2038 占位值，当前周仍应推算到 100492。"""
    wk = daily._weekly_progress(_rep([]), now=NOW)
    assert wk["set"] == 100492
    assert wk["total"] == 7
    assert wk["done"] == 0
    assert wk["week_start"] == "2026-12-21" and wk["week_end"] == "2026-12-27"
    assert all(t["done"] is False for t in wk["tasks"])
    assert daily.weekly_status(wk, NOW) == "ok"


def test_completion_needs_clear_flag_or_full_progress():
    rep = _rep([
        {"missionId": 2003423},  # 旧响应只给已完成条目：存在即完成
        {"missionId": 2003424, "clearFlag": 1},
        {"missionId": 2003425, "clearFlag": 0, "progress": 3, "maxProgress": 15},
        {"missionId": 2003426, "progress": 15, "maxProgress": 15},
        {"missionId": 2003427, "clearFlag": 0, "progress": 0, "maxProgress": 1},
    ])
    wk = daily._weekly_progress(rep, now=NOW)
    by_id = {t["id"]: t for t in wk["tasks"]}
    assert {i for i, t in by_id.items() if t["done"]} == {2003423, 2003424, 2003426}
    assert wk["done"] == 3
    assert by_id[2003425]["progress"] == "3/15"
    assert by_id[2003425]["done"] is False
    assert "击败15个持有「地」之力的敌人(战斗中被召唤出来的敌人除外)" not in wk["done_names"]
    assert "击败15个持有「地」之力的敌人(战斗中被召唤出来的敌人除外)" in wk["todo"]


def test_missing_and_stale_weekly_are_not_reported_as_done():
    assert daily.weekly_status({}, NOW) == "missing"
    assert daily.weekly_status({"set": 100490, "total": 7, "done": 7}, NOW) == "stale"
    lines = daily.weekly_summary_lines({}, NOW)
    assert any("未同步" in x for x in lines)
    assert not any("已完成" in x for x in lines)
    stale = daily.weekly_summary_lines({"set": 100490, "total": 7, "done": 7}, NOW)
    assert any("fgo刷新" in x for x in stale)
    assert not any("已完成" in x for x in stale)


def test_weekly_text_lists_each_task_with_status():
    wk = daily._weekly_progress(_rep([{"missionId": 2003424}]), now=NOW)
    lines = daily.weekly_summary_lines(wk, NOW)
    body = "\n".join(lines)
    assert "已完成 1/7" in body
    assert "未完成" in body
    assert "✓" in body and "○" in body
    assert "击败15个持有「天」之力的敌人" in body


def test_daily_card_uses_common_skeleton_and_marks_tasks():
    wk = daily._weekly_progress(_rep([{"missionId": 2003424}]), now=NOW)
    html = daily_card.daily_html(_model(wk), "测试御主", "100000000001", 0, now=NOW)
    for token in ('class="top-gloss"', 'class="corner tl"', 'class="corner tr"',
                  'class="corner bl"', 'class="corner br"', 'class="sheen"',
                  'class="rule"', '<div class="orn"><i></i><b></b><i></i></div>',
                  'class="head"', 'class="name"', 'class="foot"'):
        assert token in html, token
    assert 'class="task done"' in html and 'class="task todo"' in html
    assert "已完成" in html and "未完成" in html
    assert "本周任务已全部完成" not in html
    assert "完成本周所有的御主任务" in html
    assert "{{" not in html
    assert "数据来源　游戏登录快照・fgo-wiki・Mooncell" in html
    assert html.index('class="rule"') < html.index('<div class="orn"')


def test_daily_card_missing_or_stale_weekly_never_says_all_done():
    for wk in ({}, {"set": 100490, "total": 7, "done": 7, "done_names": ["x"], "todo": []}):
        html = daily_card.daily_html(_model(wk), "测试御主", "100000000001", 0, now=NOW)
        assert "本周任务已全部完成" not in html
        assert "fgo刷新" in html
        assert "已完成 7/7" not in html


def test_daily_card_dashboard_pips_and_monthly_progress():
    wk = daily._weekly_progress(_rep([{"missionId": 2003423}]), now=NOW)
    html = daily_card.daily_html(_model(wk), "测试御主", "100000000001", 0, now=NOW)
    assert html.count('class="pip done"') == 1
    assert html.count('class="pip todo"') == 6
    assert "hbig" in html and ">1<" in html
    assert "完成度 14%" in html and "未获得 18 片" in html
    assert html.count('class="mpip on"') == 4
    assert html.count('class="mpip"') == 4
    assert 'class="mtile done"' in html and 'class="mtile warn"' in html
    assert "未换满" in html and "已兑换" in html and "未铸满" in html


def test_daily_card_all_done_hero():
    entries = [{"missionId": mid} for mid in range(2003423, 2003430)]
    wk = daily._weekly_progress(_rep(entries), now=NOW)
    html = daily_card.daily_html(_model(wk), "测试御主", "100000000001", 0, now=NOW)
    assert html.count('class="pip done"') == 7
    assert 'class="pip todo"' not in html
    assert 'class="hpill ok">全部完成' in html
    assert "本周任务已全部清完" in html
    assert "已全部完成" in html

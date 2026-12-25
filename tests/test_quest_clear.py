# -*- coding: utf-8 -*-
"""我的通关：userQuest 提取排序截断、名称补齐、旧档/空数据与文字版。"""
from __future__ import annotations

from core import quest_clear


def test_extract_quest_clear_filters_sorts_dedupes_and_caps():
    rep = {"userQuest": [
        {"questId": 100, "clearNum": 5},
        {"questId": "200", "clearNum": "12"},
        {"questId": 100, "clearNum": 9},          # 同 id 取最大，不累加
        {"questId": 600, "clearNum": 9},
        {"questId": 300, "clearNum": 0},
        {"questId": 0, "clearNum": 10},
        {"questId": "bad", "clearNum": 3},
        {"questId": 400},
        {"questId": 500, "clearNum": -1},
    ]}
    got = quest_clear.extract_quest_clear(rep, limit=2)
    assert got["total"] == 3
    assert got["top"] == [{"quest_id": 200, "n": 12},
                          {"quest_id": 100, "n": 9}]


def test_extract_quest_clear_default_limit_20():
    rep = {"userQuest": [{"questId": i, "clearNum": i} for i in range(1, 26)]}
    got = quest_clear.extract_quest_clear(rep)
    assert got["total"] == 25
    assert len(got["top"]) == quest_clear.MAX_ROWS == 20
    assert got["top"][0] == {"quest_id": 25, "n": 25}
    assert got["top"][-1] == {"quest_id": 6, "n": 6}


def test_extract_quest_clear_handles_missing_and_bad_input():
    assert quest_clear.extract_quest_clear({}) == {"total": 0, "top": []}
    assert quest_clear.extract_quest_clear(None) == {"total": 0, "top": []}
    assert quest_clear.extract_quest_clear({"userQuest": ["x", None]}) == {
        "total": 0, "top": []}


def test_build_resolves_names_war_types_and_unknown_fallback(monkeypatch):
    def fake_rows(ids):
        assert ids == [10, 20, 30]
        return {
            10: {"name": "自由本A", "type": "free",
                 "war": "特异点F\n燃烧污染都市 冬木"},
            20: {"name": "主线B", "type": "main", "war": ""},
        }
    monkeypatch.setattr(quest_clear, "_load_quest_rows", fake_rows)
    meta = {"quest_clear": {"total": 30, "top": [
        {"quest_id": 10, "n": 12}, {"quest_id": 20, "n": 9},
        {"quest_id": 30, "n": 3}]}}
    owner = {"name": "测试御主", "uid": "100"}
    m = quest_clear.build(meta, saved_at=123, owner=owner)
    assert m["missing"] is False
    assert m["total"] == 30 and m["shown"] == 3 and m["max_n"] == 12
    rows = m["rows"]
    assert rows[0]["rank"] == 1 and rows[0]["name"] == "自由本A"
    assert rows[0]["type_label"] == "自由本"
    assert rows[0]["war"] == "特异点F · 燃烧污染都市 冬木"
    assert rows[1]["type_label"] == "主线" and rows[1]["war"] == ""
    assert rows[2]["rank"] == 3 and rows[2]["name"] == "未知副本 #30"
    assert rows[2]["type_label"] == "副本" and rows[2]["known"] is False
    txt = quest_clear.text(m)
    assert "【我的通关】测试御主" in txt and "UID 100" in txt
    assert "展示 3 / 共 30 个" in txt
    assert "1. [自由本] 自由本A" in txt and "12 次" in txt
    assert "3. [副本] 未知副本 #30" in txt


def test_build_missing_and_empty_states():
    missing = quest_clear.build({})
    assert missing["missing"] is True and missing["rows"] == []
    assert "通关数据还没同步" in quest_clear.text(missing)
    empty = quest_clear.build({"quest_clear": {"total": 0, "top": []}})
    assert empty["missing"] is False and empty["rows"] == []
    assert quest_clear.text(empty) == "还没有通关记录。"


def test_sync_extra_meta_writes_quest_clear():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    src = (root / "commands" / "runtime.py").read_text(encoding="utf-8")
    assert "from ..core.quest_clear import extract_quest_clear" in src
    assert 'meta["quest_clear"] = extract_quest_clear(rep)' in src


def test_build_labels_crown_and_raid_individual_quests(monkeypatch):
    monkeypatch.setattr(quest_clear, "_load_quest_rows", lambda ids: {
        10: {"name": "冠位钻研战〔剑士〕 Ⅶ", "type": "event",
             "war": "冠位戴冠战\n剑士"},
        20: {"name": "大蛇·冻土 追忆战α", "type": "event", "war": "终章"},
        30: {"name": "活动周回", "type": "event", "war": "某活动"},
    })
    meta = {"quest_clear": {"total": 3, "top": [
        {"quest_id": 10, "n": 20}, {"quest_id": 20, "n": 5},
        {"quest_id": 30, "n": 3}]}}
    m = quest_clear.build(meta)
    rows = m["rows"]
    assert [r["name"] for r in rows] == [
        "冠位钻研战〔剑士〕 Ⅶ", "大蛇·冻土 追忆战α", "活动周回"]
    assert [r["type_label"] for r in rows] == ["戴冠战", "团体战", "活动"]
    assert rows[0]["war"] == "冠位戴冠战 · 剑士"
    assert rows[1]["war"] == "终章"
    assert "events" not in m and len(rows) == 3       # 不聚合、不额外插入
    txt = quest_clear.text(m)
    assert "1. [戴冠战] 冠位钻研战〔剑士〕 Ⅶ　冠位戴冠战 · 剑士　20 次" in txt
    assert "2. [团体战] 大蛇·冻土 追忆战α　终章　5 次" in txt
    assert "3. [活动] 活动周回　某活动　3 次" in txt


def test_build_does_not_aggregate_or_guarantee_special_rows(monkeypatch):
    monkeypatch.setattr(quest_clear, "_load_quest_rows",
                        lambda ids: {10: {"name": "自由本A", "type": "free", "war": "冬木"}})
    m = quest_clear.build({"quest_clear": {"total": 1,
                                            "top": [{"quest_id": 10, "n": 3}]}})
    assert len(m["rows"]) == 1
    assert m["rows"][0]["type_label"] == "自由本"
    assert "events" not in m

def test_crown_and_raid_single_quest_counts_are_not_summed(monkeypatch):
    """戴冠战/团体战按单个 questId 的 clearNum 展示，不按职阶汇总。"""
    monkeypatch.setattr(quest_clear, "_load_quest_rows", lambda ids: {
        94146507: {"name": "冠位钻研战〔狂战士〕 Ⅶ", "type": "event",
                   "war": "冠位戴冠战\n狂战士"},
        94151247: {"name": "冠位钻研战〔魔术师〕 Ⅶ", "type": "event",
                   "war": "冠位戴冠战\n魔术师"},
        94146501: {"name": "冠位钻研战〔狂战士〕 Ⅰ", "type": "event",
                   "war": "冠位戴冠战\n狂战士"},
    })
    meta = {"quest_clear": {"total": 3, "top": [
        {"quest_id": 94146507, "n": 339},
        {"quest_id": 94151247, "n": 252},
        {"quest_id": 94146501, "n": 1},
    ]}}
    m = quest_clear.build(meta)
    assert [(r["name"], r["n"], r["type_label"]) for r in m["rows"]] == [
        ("冠位钻研战〔狂战士〕 Ⅶ", 339, "戴冠战"),
        ("冠位钻研战〔魔术师〕 Ⅶ", 252, "戴冠战"),
        ("冠位钻研战〔狂战士〕 Ⅰ", 1, "戴冠战"),
    ]
    assert m["shown"] == 3 and len(m["rows"]) == 3
    assert "339 次" in quest_clear.text(m) and "252 次" in quest_clear.text(m)
    assert "690" not in quest_clear.text(m) and "774" not in quest_clear.text(m)

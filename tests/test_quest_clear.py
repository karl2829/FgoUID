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


def test_build_merges_crown_and_raid_class_rows(monkeypatch):
    def fake_rows(ids):
        return {
            10: {"name": "自由本A", "type": "free", "war": "冬木"},
            11: {"name": "冠位钻研战〔魔术师〕 Ⅶ", "type": "event",
                 "war": "冠位戴冠战\n魔术师"},
        }
    monkeypatch.setattr(quest_clear, "_load_quest_rows", fake_rows)
    profile = {"battles": {"events": [
        {"key": "crown", "title": "冠位戴冠战", "clears": 25, "classes": [
            {"key": "caster", "name": "魔术师", "short": "术", "count": 25},
            {"key": "saber", "name": "剑士", "short": "剑", "count": 0},
        ]},
        {"key": "raid", "title": "终章击退战", "clears": 5, "classes": [
            {"key": "archer", "name": "弓兵", "short": "弓", "count": 5},
        ]},
    ]}}
    meta = {"quest_clear": {"total": 2, "top": [
        {"quest_id": 10, "n": 50}, {"quest_id": 11, "n": 60}]}}
    m = quest_clear.build(meta, profile=profile)
    rows = m["rows"]
    assert [(r["name"], r["n"], r["type_label"], r["war"]) for r in rows] == [
        ("自由本A", 50, "自由本", "冬木"),
        ("魔术师", 25, "戴冠战", "冠位戴冠战"),
        ("弓兵", 5, "团体战", "终章团体战"),
    ]
    assert rows[2]["special"] is True and "special" not in rows[0]
    assert len(rows) == 3                                   # 单关不重复 + 0 次跳过
    assert "events" not in m
    txt = quest_clear.text(m)
    assert "1. [自由本] 自由本A　冬木　50 次" in txt
    assert "2. [戴冠战] 魔术师　冠位戴冠战　25 次" in txt
    assert "3. [团体战] 弓兵　终章团体战　5 次" in txt


def test_all_special_class_rows_survive_normal_top20_limit(monkeypatch):
    monkeypatch.setattr(quest_clear, "_load_quest_rows",
                        lambda ids: {qid: {"name": f"副本{qid}", "type": "free", "war": ""}
                                     for qid in ids})
    top = [{"quest_id": qid, "n": 100 - i}
           for i, qid in enumerate(range(1, 21))]
    profile = {"battles": {"events": [
        {"key": "crown", "title": "冠位戴冠战", "clears": 10, "classes": [
            {"key": "caster", "name": "魔术师", "short": "术", "count": 10}]},
        {"key": "raid", "title": "终章击退战", "clears": 2, "classes": [
            {"key": "berserker", "name": "狂战士", "short": "狂", "count": 2}]},
    ]}}
    m = quest_clear.build({"quest_clear": {"total": 50, "top": top}},
                          profile=profile, limit=20)
    assert len(m["rows"]) == 22                            # 20 普通 + 2 职阶条目
    assert m["shown"] == 22
    assert [r["n"] for r in m["rows"][:3]] == [100, 99, 98]
    assert [(r["name"], r["type_label"], r["n"]) for r in m["rows"][-2:]] == [
        ("魔术师", "戴冠战", 10), ("狂战士", "团体战", 2)]


def test_build_falls_back_to_individual_labels_without_battles(monkeypatch):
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
    assert [r["type_label"] for r in rows] == ["戴冠战", "团体战", "活动"]
    assert rows[0]["name"] == "冠位钻研战〔剑士〕 Ⅶ"
    assert rows[1]["name"] == "大蛇·冻土 追忆战α"
    assert rows[0]["war"] == "冠位戴冠战 · 剑士"
    assert "events" not in m and len(rows) == 3

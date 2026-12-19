# -*- coding: utf-8 -*-
"""素材掉落查询：CN 名优先、名称解析、效率排序、样本门槛（临时 SQLite，不联网）。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from core import material_drop as md


def _make_db(path: Path) -> None:
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE item_names(
        id INTEGER PRIMARY KEY, name TEXT, name_jp TEXT, name_region TEXT,
        type TEXT, icon TEXT);
    CREATE TABLE material_drop_quests(
        item_id INTEGER, quest_id INTEGER, phase INTEGER, name_jp TEXT,
        war_jp TEXT, spot_jp TEXT, quest_type TEXT, flags TEXT,
        consume INTEGER, consume_type TEXT, runs INTEGER, num INTEGER,
        drop_count INTEGER, drop_expected REAL, drop_variance REAL,
        PRIMARY KEY(item_id, quest_id, phase, num));
    CREATE TABLE quest_names(
        id INTEGER PRIMARY KEY, name TEXT, type TEXT, war TEXT, war_id INTEGER);
    """)
    con.executemany("INSERT INTO item_names VALUES (?,?,?,?,?,?)", [
        (6512, "龙之牙", "竜の牙", "CN", "skillLvUp", "https://x/6512.png"),
        (6516, "凶骨", "凶骨", "CN", "skillLvUp", "https://x/6516.png"),
        (9001, "未来素材", "未来素材", "JP", "skillLvUp", "https://x/9001.png"),
        (9002, "未来素材改", "未来素材改", "JP", "skillLvUp", "https://x/9002.png"),
        (6501, "测试素材", "テスト素材", "CN", "skillLvUp", "https://x/6501.png"),
    ])
    # 6512：q2 AP/个 10（最优）、q1 15；q3 样本仅 50 次，必须被默认门槛排除
    rows = [
        (6512, 101, 3, "橋", "冬木", "橋", "free", "[]", 3, "ap", 500, 1, 100, 0.2, 0.1),
        (6512, 102, 3, "港", "冬木", "港", "free", "[]", 4, "ap", 200, 1, 80, 0.4, 0.2),
        (6512, 103, 3, "教会", "冬木", "教会", "free", "[]", 1, "ap", 50, 1, 50, 1.0, 0.5),
        # num=2 时每次期望 = drop_expected * num
        (6516, 201, 3, "森", "冬木", "森", "free", "[]", 5, "ap", 120, 2, 30, 0.25, 0.1),
        # 只有低样本
        (9001, 301, 3, "未来", "未来", "未来", "free", "[]", 10, "ap", 30, 1, 3, 0.1, 0.05),
        # 同一 quest 同一道具多个 num 档位：期望合并（0.4*1 + 0.3*2 = 1.0）
        (6501, 401, 3, "测试", "测试", "测试", "free", "[]", 5, "ap", 200, 1, 80, 0.4, 0.1),
        (6501, 401, 3, "测试", "测试", "测试", "free", "[]", 5, "ap", 200, 2, 60, 0.3, 0.1),
    ]
    con.executemany(
        "INSERT INTO material_drop_quests VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.executemany("INSERT INTO quest_names VALUES (?,?,?,?,?)", [
        (101, "大桥", "free", "冬木", 100),
        (102, "鲜红港口", "free", "冬木", 100),
        (201, "燃烧之森", "free", "冬木", 100),
    ])
    con.commit()
    con.close()


@pytest.fixture()
def db(tmp_path, monkeypatch):
    p = tmp_path / "fgo.db"
    _make_db(p)
    monkeypatch.setattr(md, "DB_PATH", p)
    return p


def test_cn_name_preferred_and_jp_name_searchable(db):
    hit = md.find_materials("龙之牙")
    assert len(hit) == 1
    assert hit[0]["name"] == "龙之牙" and hit[0]["name_region"] == "CN"
    # 支持日文名检索，但展示名仍是 CN 名
    hit_jp = md.find_materials("竜の牙")
    assert hit_jp[0]["id"] == 6512 and hit_jp[0]["name"] == "龙之牙"
    assert md.find_materials("不存在的素材") == []
    assert md.find_materials("") == []


def test_find_materials_contains_and_candidates(db):
    hit = md.find_materials("龙之")
    assert [x["id"] for x in hit] == [6512]
    # 多候选不猜，全部返回交给入口列候选
    multi = md.find_materials("未来")
    assert {x["id"] for x in multi} == {9001, 9002}


def test_load_model_efficiency_sort_and_run_threshold(db):
    model = md.load_model(6512)
    assert model["item"]["name"] == "龙之牙"
    assert model["item"]["name_region"] == "CN"
    assert model["low_sample"] is False
    assert model["total_rows"] == 3 and model["qualified_rows"] == 2
    assert [r["quest_id"] for r in model["rows"]] == [102, 101]
    top = model["rows"][0]
    assert top["name"] == "鲜红港口" and top["war"] == "冬木"
    assert top["expected_per_run"] == pytest.approx(0.4)
    assert top["ap_per_item"] == pytest.approx(10.0)
    assert model["rows"][1]["ap_per_item"] == pytest.approx(15.0)


def test_load_model_expected_uses_num(db):
    model = md.load_model(6516)
    row = model["rows"][0]
    assert row["num"] == 2
    assert row["expected_per_run"] == pytest.approx(0.5)
    assert row["ap_per_item"] == pytest.approx(10.0)


def test_same_quest_drop_buckets_are_summed(db):
    model = md.load_model(6501)
    row = model["rows"][0]
    assert row["expected_per_run"] == pytest.approx(1.0)
    assert row["ap_per_item"] == pytest.approx(5.0)


def test_low_sample_fallback_and_empty_item(db):
    model = md.load_model(9001)
    assert model["low_sample"] is True
    assert [r["quest_id"] for r in model["rows"]] == [301]
    empty = md.load_model(6512, limit=0)  # limit 至少为 1，不应崩
    assert empty["rows"]
    assert md.load_model(999999) is None


def test_command_is_registered_and_known():
    src = (Path(__file__).resolve().parent.parent / "__init__.py").read_text(encoding="utf-8")
    assert '@sv.on_command(("素材", "刷素材"), block=True)' in src
    block = src[src.index("KNOWN_SUBCOMMANDS = ("):src.index(")", src.index("KNOWN_SUBCOMMANDS = ("))]
    assert '"素材"' in block and '"刷素材"' in block

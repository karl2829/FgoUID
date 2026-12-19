# -*- coding: utf-8 -*-
"""素材掉落查询：CN 名优先、可刷取过滤、效率排序、样本门槛与副本简略信息（临时 SQLite）。"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from core import material_drop as md


def _make_db(path: Path) -> None:
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE item_names(
        id INTEGER PRIMARY KEY, name TEXT, name_jp TEXT, name_region TEXT,
        type TEXT, icon TEXT, background TEXT DEFAULT '',
        drop_priority INTEGER DEFAULT 0, priority INTEGER DEFAULT 0,
        farmable INTEGER);
    CREATE TABLE material_drop_quests(
        item_id INTEGER, quest_id INTEGER, phase INTEGER, category TEXT,
        name_jp TEXT, war_jp TEXT, spot_jp TEXT, spot_cn TEXT DEFAULT '',
        event_name_jp TEXT DEFAULT '', event_start_at INTEGER DEFAULT 0,
        event_end_at INTEGER DEFAULT 0, recommend_lv TEXT DEFAULT '',
        quest_type TEXT, flags TEXT,
        consume INTEGER, consume_type TEXT, consume_items TEXT, enemies TEXT,
        runs INTEGER, num INTEGER, drop_count INTEGER, drop_expected REAL,
        drop_variance REAL, PRIMARY KEY(item_id, quest_id, phase, num));
    CREATE TABLE quest_names(
        id INTEGER PRIMARY KEY, name TEXT, type TEXT, war TEXT, war_id INTEGER);
    """)
    con.executemany(
        "INSERT INTO item_names(id,name,name_jp,name_region,type,icon,farmable)"
        " VALUES (?,?,?,?,?,?,?)", [
        (6512, "龙之牙", "竜の牙", "CN", "skillLvUp", "https://x/6512.png", 1),
        (6516, "凶骨", "凶骨", "CN", "skillLvUp", "https://x/6516.png", 1),
        (6999, "传承结晶", "伝承結晶", "CN", "skillLvUp", "https://x/6999.png", 0),
        (7999, "圣杯", "聖杯", "CN", "tdLvUp", "https://x/7999.png", 0),
        (2, "圣晶石", "聖晶石", "CN", "stone", "https://x/2.png", 0),
        (9001, "未来素材", "未来素材", "JP", "skillLvUp", "https://x/9001.png", 1),
        (9002, "未来素材改", "未来素材改", "JP", "skillLvUp", "https://x/9002.png", 1),
        (6501, "测试素材", "テスト素材", "CN", "skillLvUp", "https://x/6501.png", 1),
        (6001, "剑之辉石", "剣の輝石", "CN", "skillLvUp", "https://x/6001.png", 1),
        (1, "量子", "QP", "CN", "qp", "https://x/1.png", 1),
        (49, "风暴罐", "ストーム・ポッド", "CN", "stormpod", "https://x/49.png", 0),
        (6535, "永远结冰", "永遠の氷", "CN", "skillLvUp", "https://x/6535.png", 1),
        (6548, "鬼炎鬼灯", "鬼炎鬼灯", "CN", "skillLvUp", "https://x/6548.png", 1),
        (6601, "测试金素材", "テスト金", "CN", "skillLvUp", "https://x/6601.png", 1),
        (6602, "测试银素材", "テスト銀", "CN", "skillLvUp", "https://x/6602.png", 1),
        (6603, "测试铜素材", "テスト銅", "CN", "skillLvUp", "https://x/6603.png", 1),
        (6604, "测试秘石", "テスト秘石", "CN", "skillLvUp", "https://x/6604.png", 1),
        (6605, "测试魔石", "テスト魔石", "CN", "skillLvUp", "https://x/6605.png", 1),
        (6606, "测试辉石", "テスト輝石", "CN", "skillLvUp", "https://x/6606.png", 1),
        (6607, "测试金像", "テスト金像", "CN", "tdLvUp", "https://x/6607.png", 1),
        (6608, "测试银棋", "テスト銀棋", "CN", "tdLvUp", "https://x/6608.png", 1),
    ])
    # 6512：q102 白纸化 AP/个 10（最优，消耗风暴罐）；q101 自由本 15；
    # q103 样本仅 50 次，必须被默认门槛排除
    rows = [
        (6512, 101, 3, "free", "橋", "冬木", "橋", "free", "[]", 3, "ap", "[]",
         json.dumps([[{"name": "骸骨兵", "hp": 808}]], ensure_ascii=False),
         500, 1, 100, 0.2, 0.1),
        (6512, 102, 1, "white_paper", "凍土の試練", "オーディール・コール",
         "ロシアエリア", "free", "[]", 4, "apAndItem",
         json.dumps([{"item_id": 49, "amount": 1}], ensure_ascii=False),
         json.dumps([[{"name": "ラズルシャーチ", "hp": 108774},
                      {"name": "クリチャーチ", "hp": 127143}]], ensure_ascii=False),
         200, 1, 80, 0.4, 0.2),
        (6512, 103, 3, "free", "教会", "冬木", "教会", "free", "[]", 1, "ap", "[]", "[]",
         50, 1, 50, 1.0, 0.5),
        # num=2 时每次期望 = drop_expected * num
        (6516, 201, 3, "free", "森", "冬木", "森", "free", "[]", 5, "ap", "[]", "[]",
         120, 2, 30, 0.25, 0.1),
        # 只有低样本
        (9001, 301, 3, "free", "未来", "未来", "未来", "free", "[]", 10, "ap", "[]", "[]",
         30, 1, 3, 0.1, 0.05),
        # 同一 quest 同一道具多个 num 档位：期望合并（0.4*1 + 0.3*2 = 1.0）
        (6501, 401, 3, "free", "测试", "测试", "测试", "free", "[]", 5, "ap", "[]", "[]",
         200, 1, 80, 0.4, 0.1),
        (6501, 401, 3, "free", "测试", "测试", "测试", "free", "[]", 5, "ap", "[]", "[]",
         200, 2, 60, 0.3, 0.1),
        # q102 的其他素材掉落 + QP（QP 不应出现在其他掉落）
        (6001, 102, 1, "white_paper", "凍土の試練", "オーディール・コール",
         "ロシアエリア", "free", "[]", 4, "apAndItem",
         json.dumps([{"item_id": 49, "amount": 1}], ensure_ascii=False), "[]",
         200, 1, 60, 0.3, 0.1),
        (1, 102, 1, "white_paper", "凍土の試練", "オーディール・コール",
         "ロシアエリア", "free", "[]", 4, "apAndItem",
         json.dumps([{"item_id": 49, "amount": 1}], ensure_ascii=False), "[]",
         200, 1, 100, 0.5, 0.2),
        # 当前/未来活动本：默认常驻查询看不到，活动/全部查询可见
        (6535, 501, 1, "event", "雪道の緊急往診", "清麗の夜は仄かな淡雪のようで",
         "雪道", "event", "[]", 30, "ap", "[]", "[]",
         200, 1, 50, 0.25, 0.1),
        # 其他掉落排序测试：金→银→铜→秘石→魔石→辉石→金棋子→银棋子
        (6548, 601, 1, "free", "排序测试", "冬木", "測試", "free", "[]", 5, "ap", "[]", "[]",
         200, 1, 50, 0.25, 0.1),
        (6601, 601, 1, "free", "排序测试", "冬木", "測試", "free", "[]", 5, "ap", "[]", "[]",
         200, 1, 50, 0.25, 0.1),
        (6602, 601, 1, "free", "排序测试", "冬木", "測試", "free", "[]", 5, "ap", "[]", "[]",
         200, 1, 50, 0.25, 0.1),
        (6603, 601, 1, "free", "排序测试", "冬木", "測試", "free", "[]", 5, "ap", "[]", "[]",
         200, 1, 50, 0.25, 0.1),
        (6604, 601, 1, "free", "排序测试", "冬木", "測試", "free", "[]", 5, "ap", "[]", "[]",
         200, 1, 50, 0.25, 0.1),
        (6605, 601, 1, "free", "排序测试", "冬木", "測試", "free", "[]", 5, "ap", "[]", "[]",
         200, 1, 50, 0.25, 0.1),
        (6606, 601, 1, "free", "排序测试", "冬木", "測試", "free", "[]", 5, "ap", "[]", "[]",
         200, 1, 50, 0.25, 0.1),
        (6607, 601, 1, "free", "排序测试", "冬木", "測試", "free", "[]", 5, "ap", "[]", "[]",
         200, 1, 50, 0.25, 0.1),
        (6608, 601, 1, "free", "排序测试", "冬木", "測試", "free", "[]", 5, "ap", "[]", "[]",
         200, 1, 50, 0.25, 0.1),
    ]
    con.executemany(
        "INSERT INTO material_drop_quests(item_id,quest_id,phase,category,name_jp,war_jp,"
        "spot_jp,quest_type,flags,consume,consume_type,consume_items,enemies,runs,num,"
        "drop_count,drop_expected,drop_variance) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        rows)
    con.execute("UPDATE material_drop_quests SET spot_cn=? WHERE quest_id=?", ("俄罗斯区域", 102))
    con.execute("UPDATE material_drop_quests SET spot_cn=? WHERE quest_id=?", ("雪道", 501))
    con.execute(
        "UPDATE material_drop_quests SET event_name_jp=?, event_start_at=?, event_end_at=?,"
        " recommend_lv=? WHERE quest_id=?", ("夏予習版:雀のお宿の活動日誌～閻魔亭繁盛記～",
                                             1781226000, 1782446399, "90++", 501))
    meta = {
        6601: ("gold", 8500, 280),
        6602: ("silver", 8300, 240),
        6603: ("bronze", 8100, 200),
        6604: ("gold", 6300, 114),
        6605: ("silver", 6200, 107),
        6606: ("bronze", 6100, 100),
        6607: ("gold", 5300, 307),
        6608: ("silver", 5200, 300),
    }
    for iid, (bg, dp, pr) in meta.items():
        con.execute(
            "UPDATE item_names SET background=?, drop_priority=?, priority=? WHERE id=?",
            (bg, dp, pr, iid))
    con.executemany("INSERT INTO quest_names VALUES (?,?,?,?,?)", [
        (101, "大桥", "free", "冬木", 100),
        (102, "隔离设施", "free", "Ordeal Call", 401),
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
    assert hit[0]["farmable"] is True
    # 支持日文名检索，但展示名仍是 CN 名
    hit_jp = md.find_materials("竜の牙")
    assert hit_jp[0]["id"] == 6512 and hit_jp[0]["name"] == "龙之牙"
    assert md.find_materials("不存在的素材") == []
    assert md.find_materials("") == []


def test_find_materials_only_returns_farmable_by_default(db):
    assert md.find_materials("圣晶石") == []
    assert md.find_materials("传承结晶") == []
    assert md.find_materials("圣杯") == []
    for q, iid in (("圣晶石", 2), ("传承结晶", 6999), ("圣杯", 7999)):
        broad = md.find_materials(q, include_unfarmable=True)
        assert [x["id"] for x in broad] == [iid]
        assert broad[0]["farmable"] is False
    assert md.find_materials("风暴罐", include_unfarmable=True)[0]["farmable"] is False


def test_find_materials_contains_and_candidates(db):
    hit = md.find_materials("龙之")
    assert [x["id"] for x in hit] == [6512]
    # 多候选不猜，全部返回交给入口列候选
    multi = md.find_materials("未来")
    assert {x["id"] for x in multi} == {9001, 9002}


def test_scope_permanent_event_all(db):
    ev = md.load_model(6535, scope="event")
    assert ev["scope"] == "event"
    assert ev["rows"] and ev["rows"][0]["category"] == "event"
    assert ev["rows"][0]["event_name_jp"] == "夏予習版:雀のお宿の活動日誌～閻魔亭繁盛記～"
    assert ev["rows"][0]["recommend_lv"] == "90++"
    assert ev["rows"][0]["name"] == "雪道の緊急往診"
    perm = md.load_model(6535, scope="permanent")
    assert perm["rows"] == [] and perm["scope"] == "permanent"
    allm = md.load_model(6535, scope="all")
    assert allm["scope"] == "all"
    assert [r["category"] for r in allm["rows"]] == ["event"]
    assert md.load_model(6512, scope="event")["rows"] == []
    with pytest.raises(ValueError):
        md.load_model(6512, scope="bogus")


def test_other_drops_sorted_like_quest_config(db):
    m = md.load_model(6548)
    assert m["rows"]
    row = m["rows"][0]
    ids = [d["id"] for d in row["other_drops"]]
    assert ids == [6601, 6602, 6603, 6604, 6605, 6606, 6607, 6608]


def test_load_model_efficiency_sort_and_run_threshold(db):
    model = md.load_model(6512)
    assert model["item"]["name"] == "龙之牙"
    assert model["item"]["name_region"] == "CN"
    assert model["item"]["farmable"] is True
    assert model["scope"] == "permanent"
    assert model["low_sample"] is False
    assert model["total_rows"] == 3 and model["qualified_rows"] == 2
    assert [r["quest_id"] for r in model["rows"]] == [102, 101]
    top = model["rows"][0]
    assert top["name"] == "隔离设施" and top["war"] == "Ordeal Call"
    assert top["spot"] == "俄罗斯区域" and top["spot_cn"] == "俄罗斯区域"
    assert top["category"] == "white_paper"
    assert top["expected_per_run"] == pytest.approx(0.4)
    assert top["ap_per_item"] == pytest.approx(10.0)
    assert top["cost_items"] == [{"id": 49, "name": "风暴罐", "amount": 1}]
    assert top["enemies"] == [[{"name": "ラズルシャーチ", "hp": 108774},
                               {"name": "クリチャーチ", "hp": 127143}]]
    # 其他掉落：只取素材类型，排除 QP（item 1）与查询素材自身
    assert top["other_drops"] == [{"id": 6001, "name": "剑之辉石", "type": "skillLvUp",
                                   "icon": "https://x/6001.png"}]
    row2 = model["rows"][1]
    assert row2["name"] == "大桥" and row2["category"] == "free"
    assert row2["spot"] == "橋"  # CN spot 为空时回落 spot_jp
    assert row2["ap_per_item"] == pytest.approx(15.0)
    assert row2["cost_items"] == []
    assert row2["enemies"] == [[{"name": "骸骨兵", "hp": 808}]]


def test_load_model_expected_uses_num(db):
    model = md.load_model(6516)
    row = model["rows"][0]
    assert row["num"] == 2
    assert row["expected_per_run"] == pytest.approx(0.5)
    assert row["ap_per_item"] == pytest.approx(10.0)
    assert row["other_drops"] == []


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
    src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((Path(__file__).resolve().parent.parent / "commands").glob("*.py")))
    assert '@sv.on_command(("素材", "刷素材"), block=True)' in src
    block = src[src.index("KNOWN_SUBCOMMANDS = ("):src.index(")", src.index("KNOWN_SUBCOMMANDS = ("))]
    assert '"素材"' in block and '"刷素材"' in block
    assert "不是可刷取素材" in src

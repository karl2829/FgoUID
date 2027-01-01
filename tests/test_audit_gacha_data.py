# -*- coding: utf-8 -*-
"""卡池/福袋数据审计工具回归。"""
from __future__ import annotations

import json
import sqlite3

from tools import audit_gacha_data as audit


def _make_db(tmp_path):
    db = tmp_path / "fgo.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE gacha_names(id INTEGER PRIMARY KEY, name TEXT, "
                "gacha_type TEXT, started_at INTEGER, ended_at INTEGER, "
                "featured TEXT, available TEXT)")
    con.execute("CREATE TABLE servant_entities(id INTEGER PRIMARY KEY, "
                "name_cn TEXT, rarity INTEGER)")
    rows = [
        # 福袋：DB 空，补录有内容
        (1, "福袋A", "chargeStone", 1600000000, 1600086400, "[]", "[]"),
        # 福袋：DB 空，补录也没有
        (2, "福袋B", "chargeStone", 1600000000, 1600086400, "[]", "[]"),
        # 片假名单+池名指向某从者，但名单里没有同名从者
        (3, "「Lostbelt No.7」\n光之高扬斯卡娅推荐召唤", "stone",
         1700000000, 1700086400, "[999]", "[]"),
        # 特殊池：无 featured，有 available
        (4, "特殊池", "stone", 1700000000, 1700086400, "[]", "[100]"),
        # Memories Ⅲ 概念礼装推荐召唤：无 UP，featured=[] 是设计口径
        (5, "「Fate/Grand Order Memories Ⅲ」\n贩卖纪念推荐召唤", "stone",
         1700000000, 1700086400, "[]", "[]"),
    ]
    con.executemany("INSERT INTO gacha_names VALUES(?,?,?,?,?,?,?)", rows)
    con.executemany("INSERT INTO servant_entities(id,name_cn,rarity) VALUES(?,?,?)", [
        (100, "测试从者", 5), (999, "奥伯龙", 5), (604200, "光之高扬斯卡娅", 5),
    ])
    con.commit()
    con.close()
    ov = tmp_path / "gacha_featured.json"
    ov.write_text(json.dumps({"1": [100], "9999": [100]}), encoding="utf-8")
    return db, ov


def test_audit_uses_overrides_and_flags_missing(tmp_path):
    db, ov = _make_db(tmp_path)
    out = audit.audit(db, ov, {1: 10, 2: 10, 3: 5, 4: 4})
    assert out["bags_missing_effective"][0]["gid"] == 2
    assert [x["gid"] for x in out["used_bags_missing_effective"]] == [2]
    assert out["used_special_no_featured"][0]["gid"] == 4
    assert out["override_fill_empty"][0]["gid"] == 1
    assert out["override_unknown_db"][0]["gid"] == 9999
    assert out["name_not_in_effective"][0]["gid"] == 3
    assert out["name_not_in_effective"][0]["svt_name"] == "光之高扬斯卡娅"
    assert out["ce_only"][0]["gid"] == 5
    assert all(x["gid"] != 5 for x in out["missing_featured"])

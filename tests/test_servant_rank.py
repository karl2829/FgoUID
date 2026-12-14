# -*- coding: utf-8 -*-
"""从者卡 HP/ATK 排名：JP 可获取集合、职阶/全从者、并列、不可获得。"""
import sqlite3

from core import db, servant_rank


def _shop(tmp_path, monkeypatch):
    p = tmp_path / "fgo.db"
    con = sqlite3.connect(p)
    con.execute(
        "CREATE TABLE servant_entities (id TEXT, atk_max INT, hp_max INT, "
        "servant_class TEXT, gacha TEXT, cn_released INT)")
    rows = [
        ("1", 100, 90, "saber", "", 1),
        ("2", 90, 80, "saber", "", 1),
        ("3", 90, 70, "saber", "", 1),
        ("4", 80, 60, "saber", "", 1),
        ("5", 120, 50, "caster", "", 1),
        ("6", 999, 999, "saber", "不可获得", 1),
        ("7", 50, 50, "saber", "", 0),       # CN 未实装，但 JP 可获取
    ]
    con.executemany("INSERT INTO servant_entities VALUES (?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    monkeypatch.setattr(db, "DB_PATH", p)
    return p


def test_jp_universe_and_competition_ranks(tmp_path, monkeypatch):
    _shop(tmp_path, monkeypatch)
    r = servant_rank.ranks_for("1")
    assert r["region"] == "JP"
    assert r["atk"] == {"class_rank": 1, "class_total": 5,
                        "all_rank": 2, "all_total": 6}
    assert r["hp"] == {"class_rank": 1, "class_total": 5,
                       "all_rank": 1, "all_total": 6}
    # 90 两位并列第 2，下一名直接第 4
    assert servant_rank.ranks_for("2")["atk"]["class_rank"] == 2
    assert servant_rank.ranks_for("3")["atk"]["class_rank"] == 2
    assert servant_rank.ranks_for("4")["atk"]["class_rank"] == 4


def test_jp_includes_cn_unreleased(tmp_path, monkeypatch):
    _shop(tmp_path, monkeypatch)
    assert servant_rank.ranks_for("7") is not None
    assert servant_rank.ranks_for("7", "CN") is None
    assert servant_rank.ranks_for("1", "CN")["atk"]["all_total"] == 5


def test_unobtainable_and_missing_return_none(tmp_path, monkeypatch):
    _shop(tmp_path, monkeypatch)
    assert servant_rank.ranks_for("6") is None
    assert servant_rank.ranks_for("999") is None

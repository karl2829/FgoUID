# -*- coding: utf-8 -*-
"""JP-only 从者中文试译投影（CN_TL）与标识。"""
from __future__ import annotations

import json
import sqlite3
import zlib

from card import build as card_build
from core import db, servant_detail, servant_detail_card


SID = "2501700"          # ダイナマイト利休（JP-only，有 CN_TL）


def test_cn_tl_model_default_and_jp_original():
    model = db.load_card_model(SID)
    assert model is not None
    assert model.get("translated") is True
    assert model["name"] == "炸药利休"
    assert model["name_jp"] == "ダイナマイト利休"
    # 技能/宝具/追加/职阶均走中文试译，数值由原 JP functions 计算
    assert model["skills"][0]["name"] == "性感＆美丽"
    assert model["skills"][0]["name_jp"] == "セクシー＆ビューティ"
    assert model["skills"][0]["effects"][0]["desc"].startswith("自身的力指令卡性能提升")
    assert model["skills"][0]["effects"][0]["values"][0] == "20%"
    assert model["np"]["name"] == "浑然一体"
    assert model["np"]["name_jp"] == "渾然一体"
    assert model["np"]["effects"][1]["values"][0] == "600%"
    assert model["append_skills"][0]["name"] == "追击技巧提升"
    assert "额外攻击" in model["append_skills"][0]["detail"]
    assert model["class_skills"][0]["name"].startswith("领域外的生命")

    # 「日服」查看保持 JP 原文，不出现 translated 标志
    jp = db.load_card_model(SID, "JP")
    assert jp is not None and not jp.get("translated")
    assert jp["name"] == "ダイナマイト利休"
    assert jp["skills"][0]["name"] == "セクシー＆ビューティ"

    # 已实装官方 CN 的从者不能误用试译投影
    official = db.load_card_model("704700")
    assert official is not None and not official.get("translated")
    assert official["name"] == "阿尔托莉雅·卡斯特"


def test_current_and_latest_storage_are_separated():
    con = sqlite3.connect("file:data/fgo.db?mode=ro", uri=True)
    try:
        cur_b, lat_b = con.execute(
            "SELECT current_data, latest_data FROM servant_card_entities WHERE id=?",
            (SID,)).fetchone()
        released = con.execute(
            "SELECT cn_released FROM servant_entities WHERE id=?", (SID,)).fetchone()[0]
    finally:
        con.close()
    cur = json.loads(zlib.decompress(cur_b))
    lat = json.loads(zlib.decompress(lat_b))
    assert cur.get("translated") is True and cur["name"] == "炸药利休"
    assert not lat.get("translated") and lat["name"] == "ダイナマイト利休"
    assert released == 0           # 试译不算国服实装


def test_chinese_name_search_and_aliases():
    rows = db.find_servants("炸药利休")
    assert [r["id"] for r in rows] == [SID]
    assert rows[0]["name"] == "炸药利休"
    assert rows[0]["name_jp"] == "ダイナマイト利休"
    # 试译正式名不再同时存在于 aliases
    assert db.find_servant_id("代达罗斯") == "705400"
    con = sqlite3.connect("file:data/fgo.db?mode=ro", uri=True)
    try:
        n = con.execute(
            "SELECT COUNT(*) FROM aliases WHERE alias='代达罗斯'").fetchone()[0]
    finally:
        con.close()
    assert n == 0


def test_badge_on_card_and_detail_only_for_translated_view():
    model = dict(db.load_card_model(SID))
    html = card_build.build_html(model, lang="zh")
    assert "日服试译 · 非官方" in html
    assert "炸药利休" in html and "ダイナマイト利休" in html

    jp = dict(db.load_card_model(SID, "JP"))
    jp_html = card_build.build_html(jp, lang="zh")
    assert "日服试译" not in jp_html
    assert "ダイナマイト利休" in jp_html

    detail = servant_detail.build(SID, "skills")
    assert detail["brief"].get("translated") is True
    text = servant_detail.format_text(detail)
    assert "日服试译 · 非官方" in text and "炸药利休" in text
    detail_html = servant_detail_card.build_html(detail)
    assert "日服试译 · 非官方" in detail_html

    detail_jp = servant_detail.build(SID, "skills", region="JP")
    assert not detail_jp["brief"].get("translated")
    assert "日服试译" not in servant_detail.format_text(detail_jp)

    official = servant_detail.build("704700", "skills")
    assert not official["brief"].get("translated")
    assert "日服试译" not in servant_detail.format_text(official)

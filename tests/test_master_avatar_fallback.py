# -*- coding: utf-8 -*-
"""御主头像保底：无中意从者时按玩家 genderType 取男主/女主头像。"""
from __future__ import annotations

import time

from core import player_identity
from core.journey_card import journey_html
from core.timeline import build as timeline_build


def _rep(user_game=None):
    ug = {"userId": 1, "name": "测试", "lv": 1, "friendCode": "100000000001"}
    if user_game is not None:
        ug.update(user_game)
    return {"userGame": [ug], "userItem": [], "userSvt": [], "userSvtCollection": [],
            "userGacha": [], "userQuest": [], "userDeck": []}


def test_gender_normalization_and_faces():
    assert player_identity.normalize_gender("1") == "male"
    assert player_identity.normalize_gender("2") == "female"
    assert player_identity.normalize_gender(2) == "female"
    assert player_identity.normalize_gender("female") == "female"
    assert player_identity.normalize_gender(None) == ""
    assert player_identity.master_face_for("2") == "master_face_equip00002.png"
    assert player_identity.master_face_for("1") == "master_face_equip00001.png"
    assert player_identity.master_face_for("") == "master_face_equip00001.png"
    assert player_identity.master_figure_for("2") == "master_figure_equip00002.png"
    assert player_identity.master_figure_for("1") == "master_figure_equip00001.png"
    assert player_identity.master_figure_for("") == "master_figure_equip00001.png"


def test_shared_master_name_entry_parses_color_and_trims():
    raw = "[g]karl\u202f"
    assert player_identity.name_plain(raw) == "karl"
    assert "#E3C36B" in player_identity.name_html(raw)
    assert "[g]" not in player_identity.name_html(raw)
    assert player_identity.name_html({"name": "[FFC0CB]露娜"}) .count("露娜") == 1
    assert player_identity.name_plain("") == "未知御主"
    b = player_identity.build({"name": raw, "gender": "2"}, "android:100")
    assert b["name"] == "karl" and "[g]" not in b["name_html"]
    assert b["master_face"] == "master_face_equip00002.png"
    assert b["master_figure"] == "master_figure_equip00002.png"


def test_identity_block_fallback_and_push_priority():
    o = player_identity.build({"name": "测试", "gender": "female"}, "android:100")
    assert o["face"] == "master_face_equip00002.png"
    assert o["face_url"] == "" and o["face_fallback"] is True
    html = player_identity.block(o, show_push=False)
    assert "master_face_equip00002.png" in html
    assert "中意从者" not in html

    # 有中意从者时仍优先中意从者
    o2 = player_identity.build({
        "name": "测试", "gender": "female",
        "push": {"face": "face_100100.png", "face_url": "https://example/f.png",
                 "name": "阿尔托莉雅"},
    }, "100")
    assert o2["face"] == "face_100100.png"
    assert o2["face_url"] == "https://example/f.png"
    assert o2["face_fallback"] is False

    # 完全没有账号信息时保留原来的 ? 占位
    assert player_identity.build(None)["face"] == ""
    assert "owner-no" in player_identity.block(None)


def test_card_model_records_gender_type():
    from core.account_card import card_model

    assert card_model(_rep({"genderType": "1"}), {}, "year")["gender"] == "male"
    assert card_model(_rep({"genderType": "2"}), {}, "year")["gender"] == "female"
    assert card_model(_rep(), {}, "year")["gender"] == ""


def test_account_profile_and_year_card_fallback():
    from core.account_card import card_html, card_model, profile_html

    m = card_model(_rep({"genderType": "2"}), {}, "year")
    assert "master_face_equip00002.png" in profile_html(m)
    assert "master_face_equip00002.png" in card_html(m)
    assert '<div class="noimg"></div>' not in card_html(m)
    assert "未设置" in card_html(m)

    # 有中意从者时仍用从者头像
    rep = _rep({"genderType": "2", "pushUserSvtId": 1})
    rep["userSvt"] = [{"id": 1, "svtId": 100100, "lv": 120, "treasureDeviceLv1": 1}]
    m2 = card_model(rep, {}, "year")
    assert "face_100100.png" in profile_html(m2)


def test_timeline_master_fallback():
    m = timeline_build({"monthly_five": {"2026-08": [1, 1]}, "gender": "female"})
    assert m["master"]["face"] == "master_face_equip00002.png"


def test_journey_fallback_keeps_unset_text():
    model = {"name": "测试", "lv": "160", "gender": "female", "push": {}, "grand": []}
    html = journey_html(model)
    assert "master_face_equip00002.png" in html
    assert "未设置中意从者" in html
    assert 'src=""' not in html


def test_item_list_owner_keeps_bundled_face():
    from core.item_list_card import _owner

    html = _owner({"owner": {"face": "master_face_equip00002.png", "face_url": ""}},
                  available_icons=set())
    assert "master_face_equip00002.png" in html
    assert "owner-no" not in html


def test_recent_record_master_fallback(monkeypatch):
    from core import recent_record as rr

    now = int(time.time())
    monkeypatch.setattr(rr, "_gacha_table", lambda: {
        1: {"name": "限定池", "gtype": "stone", "started_at": now - 5000}})
    monkeypatch.setattr(rr, "_card_tables", lambda: (
        {100: {"name": "五星从者A", "rarity": 5}}, {}))
    meta = {"sync": {"hist": {"1": [[1, 100, now - 100]]},
                     "nums": {"1": 1}, "hist_base": {}, "hist_gaps": [],
                     "hist_gap_ver": 2, "hist_incomplete": False}}
    data = rr.build(meta, {"name": "测试", "lv": 160, "gender": "female"}, "100")
    assert data["master"]["face"] == "master_face_equip00002.png"
    assert data["master"]["push_name"] == ""

# -*- coding: utf-8 -*-
"""从者素材需求：阶段/总计口径、QP、排序、个人持有、回退与真实示例。"""
from __future__ import annotations

import json
import sqlite3

from core import servant_material

ROW = {
    "id": "1", "name": "测试从者", "name_jp": "テスト", "servant_class": "saber",
    "rarity": 5, "cn_released": 1, "region": "CN",
}
ASC_QP = [100_000, 300_000, 1_000_000, 3_000_000]
SKILL_QP = [200_000, 400_000, 1_200_000, 1_600_000, 4_000_000,
            5_000_000, 10_000_000, 12_000_000, 20_000_000]


def _items(iid, amount=5, name="测试素材"):
    return [{"id": iid, "amount": amount, "name": name}]


def _contract(*, asc=True, skill=True, append=True, region="CN", append_count=5):
    data = {
        "ascension": {"region": region, "stages": [
            {"stage": i, "qp": ASC_QP[i],
             "items": _items(7001, 5 if i == 0 else 10) if i < 2 else _items(7101, 5 if i == 2 else 10)}
            for i in range(4)
        ] if asc else []},
        "skill": {"region": region, "stages": [
            {"stage": i, "qp": SKILL_QP[i - 1], "items": _items(6001, 1)}
            for i in range(1, 10)
        ] if skill else []},
        "append_skill": {"region": region, "stages": [
            {"stage": i, "qp": SKILL_QP[i - 1], "items": _items(6101, 2)}
            for i in range(1, 10)
        ] if append else []},
    }
    if asc:
        data["ascension"]["stages"][1]["items"].append({"id": 6524, "amount": 3, "name": "勋章"})
        data["ascension"]["stages"][3]["items"].append({"id": 6524, "amount": 7, "name": "勋章"})
    return data


def _make_db(path, *, data=None, rows=True):
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE servant_entities(
            id TEXT PRIMARY KEY, name_cn TEXT, name_jp TEXT, servant_class TEXT,
            rarity INTEGER, cn_released INTEGER);
        CREATE TABLE servant_cno(id INTEGER PRIMARY KEY, cno INTEGER);
        CREATE TABLE item_names(
            id INTEGER PRIMARY KEY, name TEXT, name_jp TEXT, icon TEXT, type TEXT,
            priority INTEGER);
        CREATE TABLE servant_materials(
            servant_id TEXT PRIMARY KEY, skill_count INTEGER, append_skill_count INTEGER,
            data TEXT, synced_at TEXT);
    """)
    if rows:
        con.execute("INSERT INTO servant_entities VALUES (?,?,?,?,?,?)",
                    ("1", "测试从者", "テスト", "saber", 5, 1))
        con.execute("INSERT INTO servant_cno VALUES (1, 1)")
    for iid, name, typ, prio in (
        (1, "量子", "qp", 16),
        (7001, "剑阶银棋", "tdLvUp", 300),
        (7101, "剑阶金像", "tdLvUp", 307),
        (6524, "大骑士勋章", "skillLvUp", 240),
        (6001, "剑之辉石", "skillLvUp", 100),
        (6101, "剑之魔石", "skillLvUp", 107),
    ):
        con.execute("INSERT INTO item_names VALUES (?,?,?,?,?,?)",
                    (iid, name, name, f"https://x/{iid}.png", typ, prio))
    payload = data if data is not None else _contract()
    con.execute("INSERT INTO servant_materials VALUES (?,?,?,?,?)",
                ("1", 3, 5, json.dumps(payload, ensure_ascii=False), "now"))
    con.commit()
    con.close()


def _all_tiles(model):
    for sec in model["sections"]:
        for row in sec["rows"]:
            yield from row["tiles"]
        if sec.get("total"):
            yield from sec["total"]["tiles"]


def test_public_sections_totals_and_order(tmp_path, monkeypatch):
    db = tmp_path / "fgo.db"
    _make_db(db)
    monkeypatch.setattr(servant_material, "DB_PATH", db)
    m = servant_material.build("1", row=ROW)
    assert m["missing"] is False and m["has_material"] is True
    assert m["personal"] is False and m["personal_ready"] is False
    assert [s["key"] for s in m["sections"]] == [
        "ascension", "skill", "combined", "append_skill"]
    asc, skill, comb, append = m["sections"]
    asc_tot = {t["id"]: t["amount"] for t in asc["total"]["tiles"]}
    assert asc_tot == {7001: 15, 7101: 15, 6524: 10, 1: 4_400_000}
    assert [t["id"] for t in asc["total"]["tiles"]] == [7001, 7101, 6524, 1]
    skill_tot = {t["id"]: t["amount"] for t in skill["total"]["tiles"]}
    assert skill_tot == {6001: 9, 1: 54_400_000}
    comb_tot = {t["id"]: t["amount"] for t in comb["total"]["tiles"]}
    # 单技能 9 个素材；combo = 灵基 + 3 个技能
    assert comb_tot[6001] == 27 and comb_tot[1] == 167_600_000
    assert [t["id"] for t in comb["total"]["tiles"]] == [7001, 7101, 6001, 6524, 1]
    append_tot = {t["id"]: t["amount"] for t in append["total"]["tiles"]}
    assert append_tot == {6101: 18, 1: 54_400_000}
    assert all(t["owned"] is None and t["enough"] is None for t in _all_tiles(m))
    assert [s["title"] for s in m["sections"]] == [
        "灵基再临", "技能强化", "再临与技能总计", "追加技能强化"]
    assert "共 3 个" in skill["sub"] and "当前 5 个" in append["sub"]
    txt = servant_material.format_text(m)
    assert "从者素材需求：测试从者" in txt
    assert "1.676亿" in txt and "5440万" in txt and "440万" in txt
    assert "持" not in txt and "✓" not in txt and "✗" not in txt


def test_personal_colors_compare_each_cell_and_total(tmp_path, monkeypatch):
    db = tmp_path / "fgo.db"
    _make_db(db)
    monkeypatch.setattr(servant_material, "DB_PATH", db)
    holdings = {7001: 5, 7101: 15, 6524: 5, 6001: 10, 6101: 0, 1: 167_600_000}
    m = servant_material.build("1", row=ROW, holdings=holdings, personal=True,
                               owner={"name": "测试", "uid": "1"}, saved_at=123)
    assert m["personal_ready"] is True
    asc = m["sections"][0]
    stage0 = asc["rows"][0]
    piece = next(t for t in stage0["tiles"] if t["id"] == 7001)
    assert piece["owned"] == 5 and piece["enough"] is True       # 0→1 只差 5
    qp0 = next(t for t in stage0["tiles"] if t["is_qp"])
    assert qp0["owned"] == 167_600_000 and qp0["enough"] is True
    total_piece = next(t for t in asc["total"]["tiles"] if t["id"] == 7001)
    assert total_piece["owned"] == 5 and total_piece["enough"] is False  # 总计 15
    total_medal = next(t for t in asc["total"]["tiles"] if t["id"] == 6524)
    assert total_medal["enough"] is False                         # 总计 10，持 5
    total_monument = next(t for t in asc["total"]["tiles"] if t["id"] == 7101)
    assert total_monument["enough"] is True                       # 总计 15，持 15
    comb = m["sections"][2]["total"]
    qp = next(t for t in comb["tiles"] if t["is_qp"])
    assert qp["owned"] == 167_600_000 and qp["enough"] is True
    gem = next(t for t in comb["tiles"] if t["id"] == 6001)
    assert gem["amount"] == 27 and gem["enough"] is False         # 持 10
    assert any(t["owned"] == 0 and t["enough"] is False for t in _all_tiles(m))
    txt = servant_material.format_text(m)
    assert "持5✓" in txt and "持10✗" in txt and "QP 1.676亿（持1.676亿✓）" in txt


def test_holdings_from_snapshot_and_fallback(tmp_path, monkeypatch):
    assert servant_material.holdings_from_snapshot({}, {}) is None
    assert servant_material.holdings_from_snapshot(None, None) is None
    got = servant_material.holdings_from_snapshot(
        {"items_raw": {"7001": "5", "1": 999, "bad": 1}},
        {"base": {"qp": 1000}})
    assert got == {7001: 5, 1: 1000}
    assert servant_material.holdings_from_snapshot({"items_raw": {}}, {}) == {1: 0}

    db = tmp_path / "fgo.db"
    _make_db(db)
    monkeypatch.setattr(servant_material, "DB_PATH", db)
    m = servant_material.build("1", row=ROW, holdings=None, personal=True,
                               warning=servant_material.MSG_UNBOUND)
    assert m["personal_ready"] is False and m["warning"] == servant_material.MSG_UNBOUND
    assert all(t["owned"] is None for t in _all_tiles(m))
    assert "仅公共素材" in servant_material.format_text(m)
    assert "未绑定账号" in servant_material.format_text(m)


def test_empty_and_incomplete_sections(tmp_path, monkeypatch):
    db = tmp_path / "fgo.db"
    _make_db(db, data=_contract(asc=False, skill=True, append=False))
    monkeypatch.setattr(servant_material, "DB_PATH", db)
    m = servant_material.build("1", row=ROW)
    asc, skill, comb, append = m["sections"]
    assert asc["rows"] == [] and asc["total"] is None
    assert skill["total"] is not None
    assert comb["total"] is None and "数据不完整" in comb["empty"]
    assert append["rows"] == [] and append["total"] is None
    assert m["has_material"] is True
    txt = servant_material.format_text(m)
    assert "暂无素材需求数据" in txt and "数据不完整" in txt


def test_region_note_and_item_name_fallback(tmp_path, monkeypatch):
    db = tmp_path / "fgo.db"
    data = _contract(region="JP")
    data["ascension"]["stages"][0]["items"].append(
        {"id": 6999, "amount": 1, "name": "日文原名素材"})
    _make_db(db, data=data)
    monkeypatch.setattr(servant_material, "DB_PATH", db)
    m = servant_material.build("1", row=ROW)
    assert "日服" in m["region_note"]
    assert any(t["id"] == 6999 and t["name"] == "日文原名素材"
               for t in m["sections"][0]["rows"][0]["tiles"])
    mixed = _contract(region="CN")
    mixed["skill"]["region"] = "JP"
    db2 = tmp_path / "mixed.db"
    _make_db(db2, data=mixed)
    monkeypatch.setattr(servant_material, "DB_PATH", db2)
    assert "国服优先" in servant_material.build("1", row=ROW)["region_note"]


def test_missing_materials_table_is_reported(tmp_path, monkeypatch):
    db = tmp_path / "no_table.db"
    sqlite3.connect(db).close()
    monkeypatch.setattr(servant_material, "DB_PATH", db)
    try:
        servant_material.build("1", row=ROW)
    except servant_material.ServantMaterialError as e:
        assert "暂未同步" in str(e)
    else:
        raise AssertionError("缺少 servant_materials 表时应报错")


def test_real_sample_106500():
    m = servant_material.build("106500")
    assert m["has_material"] and m["append_skill_count"] == 5
    asc, skill, comb, append = m["sections"]
    assert sum(t["amount"] for t in asc["total"]["tiles"] if t["is_qp"]) == 4_400_000
    assert sum(t["amount"] for t in skill["total"]["tiles"] if t["is_qp"]) == 54_400_000
    qp = next(t for t in comb["total"]["tiles"] if t["is_qp"])
    assert qp["amount"] == 167_600_000
    assert sum(t["amount"] for t in append["total"]["tiles"] if t["is_qp"]) == 54_400_000
    gem = next(t for t in comb["total"]["tiles"] if t["id"] == 6001)
    assert gem["amount"] == 51
    assert m["servant"]["cno"] == 461
    assert m["servant"]["face"] == "face_106500.png"
    assert m["servant"]["face_url"] == "https://static.atlasacademy.io/JP/Faces/f_1065000.png"
    # 106500 已从日服先行变为国服实装：旧库/新库都应自洽（新库 region_note 为空）
    if m["servant"].get("jp_only"):
        assert "日服" in m["region_note"]
    else:
        assert m["region_note"] == ""

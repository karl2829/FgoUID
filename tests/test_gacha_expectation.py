# -*- coding: utf-8 -*-
"""抽卡期望模型/数值/同步/入口回归（公共 wiki，不读登录快照）。"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

from core import gacha_expectation as ge

ROOT = Path(__file__).resolve().parent.parent
CONTRACT = {
    "schema_version": 2,
    "verified_at": "2027-01-01",
    "sources": [{"id": "test"}],
    "unverified": [],
    "pickup_rates": {
        "servant": {
            "5": {"1": 0.008},
            "4": {"1": 0.021},
        },
    },
    "summon": {
        "ten_pull": {"cost_quartz": 30, "base_draws": 10, "bonus_draws": 1, "total_draws": 11},
    },
    "pity": {
        "scope": "limited_pickup",
        "target": "featured_5star_servant",
        "threshold_summons": 330,
        "equivalent_cost_quartz_at_ten_pull": 900,
        "history": [
            {"id": "no_pity", "mode": "none", "max_guarantees": 0,
             "source_ids": ["test"]},
            {"id": "once_per_pool", "mode": "once_per_pool",
             "threshold_summons": 330, "max_guarantees": 1,
             "first_gacha_id": 5002666, "source_ids": ["test"]},
            {"id": "repeat_every_330", "mode": "repeat_every_330",
             "threshold_summons": 330, "max_guarantees": None,
             "effective_from": "2025-07-28T14:00:00+08:00",
             "first_gacha_id": 5002906, "source_ids": ["test"]},
        ],
    },
}


def _db(path: Path, contract: dict = CONTRACT) -> None:
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE gacha_probability(
        id INTEGER PRIMARY KEY CHECK(id=1),
        schema_version INTEGER NOT NULL,
        verified_at TEXT,
        data TEXT NOT NULL,
        synced_at INTEGER)""")
    con.execute("INSERT INTO gacha_probability VALUES (1,?,?,?,?)",
                (contract["schema_version"], contract["verified_at"],
                 json.dumps(contract), 0))
    con.commit()
    con.close()


def test_parse_rarity():
    for text in ("", "五星", "5星", "5★", "  "):
        assert ge.parse_rarity(text) == 5
    for text in ("四星", "4星", "4★", " 四星 "):
        assert ge.parse_rarity(text) == 4
    for text in ("三星", "6星", "up", "200"):
        assert ge.parse_rarity(text) is None


def test_five_star_quantiles_and_expectation():
    model = ge.build(5, contract=CONTRACT)
    assert model["title"] == "抽卡期望 · 五星"
    assert "0.80%" in model["subtitle"] and "330 抽保底" in model["subtitle"]
    assert model["max_copies"] == 6
    assert "6 份 540 + 14 绊 360 = 900" in model["notes"][0]
    assert [r["copies"] for r in model["rows"]] == [1, 2, 3, 4, 5, 6]
    q = [r["quantiles"] for r in model["rows"]]
    assert q[0] == [14, 36, 87, 173, 287, 330, 330]
    assert q[1] == [67, 121, 210, 334, 421, 484, 614]
    assert q[5] == [395, 523, 682, 854, 1017, 1117, 1307]
    assert [r["certain"] for r in model["rows"]] == [330, 660, 990, 1320, 1650, 1980]
    assert [round(r["expected_draws"], 2) for r in model["rows"]] == [
        116.17, 232.35, 348.52, 464.70, 580.87, 697.04]
    assert [round(r["expected_stones"], 1) for r in model["rows"]] == [
        329.7, 647.3, 964.1, 1281.0, 1597.8, 1914.7]


def test_four_star_quantiles_and_no_pity():
    model = ge.build(4, contract=CONTRACT)
    assert model["title"] == "抽卡期望 · 四星"
    assert "2.10%" in model["subtitle"] and "无 330 抽保底" in model["subtitle"]
    assert model["max_copies"] == 10
    assert len(model["rows"]) == 10
    assert model["rows"][0]["quantiles"] == [5, 14, 33, 66, 109, 142, 217]
    assert model["rows"][9]["quantiles"] == [298, 369, 461, 566, 674, 745, 890]
    assert all(r["certain"] is None for r in model["rows"])
    assert round(model["rows"][0]["expected_draws"], 2) == 47.62
    assert round(model["rows"][9]["expected_draws"], 2) == 476.19
    assert round(model["rows"][0]["expected_stones"], 1) == 144.1
    assert round(model["rows"][9]["expected_stones"], 1) == 1312.3
    assert model["notes"][0].startswith("满配硬币 900")
    assert "限定 4★" in model["notes"][0]


def test_legacy_schema1_contract_still_reads():
    legacy = json.loads(json.dumps(CONTRACT))
    legacy["schema_version"] = 1
    legacy["pity"].pop("history", None)
    model = ge.build(5, contract=legacy)
    assert model["rows"][0]["certain"] == 330


def test_reads_db_contract_and_missing_table(tmp_path, monkeypatch):
    path = tmp_path / "fgo.db"
    _db(path)
    monkeypatch.setattr(ge, "DB_PATH", path)
    model = ge.build(5)
    assert model["rows"][0]["quantiles"][0] == 14

    empty = tmp_path / "empty.db"
    sqlite3.connect(empty).close()
    monkeypatch.setattr(ge, "DB_PATH", empty)
    with pytest.raises(ge.GachaExpectationError, match="尚未同步"):
        ge.build(5)


def test_contract_rate_is_used(tmp_path, monkeypatch):
    """概率来自契约而不是写死：改契约里的 5★ 单 UP 概率，结果应随之变化。"""
    path = tmp_path / "fgo.db"
    changed = json.loads(json.dumps(CONTRACT))
    changed["pickup_rates"]["servant"]["5"]["1"] = 0.016
    _db(path, changed)
    monkeypatch.setattr(ge, "DB_PATH", path)
    model = ge.build(5)
    assert model["rows"][0]["expected_draws"] == pytest.approx(62.195, abs=0.01)
    assert model["rows"][0]["quantiles"][0] == 7


def test_text_fallback_contains_table_and_notes():
    text = ge.format_text(ge.build(4, contract=CONTRACT))
    assert "【抽卡期望 · 四星】" in text
    assert "目标数量 | 10% | 25% | 50% | 75% | 90% | 95% | 99% | 100%" in text
    assert "10 | 298 | 369 | 461 | 566 | 674 | 745 | 890 | — | 476.19 | 1312.3" in text
    assert "满配硬币 900" in text and "限定 4★" in text
    assert "四星无保底显示 —" in text


def test_sync_script_writes_row(tmp_path, monkeypatch):
    tools = ROOT / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import sync_gacha_probability as sync

    wiki = tmp_path / "wiki"
    (wiki / "data").mkdir(parents=True)
    (wiki / "data" / "gacha_probability.json").write_text(
        json.dumps(CONTRACT, ensure_ascii=False), encoding="utf-8")
    db = tmp_path / "fgo.db"
    monkeypatch.setattr(sync, "DB", db)
    monkeypatch.setattr(sys, "argv", ["sync_gacha_probability.py", "--wiki", str(wiki)])
    assert sync.main() == 0
    con = sqlite3.connect(db)
    try:
        row = con.execute(
            "SELECT schema_version, verified_at, data FROM gacha_probability WHERE id=1"
        ).fetchone()
    finally:
        con.close()
    assert row[0] == 2 and row[1] == "2027-01-01"
    assert json.loads(row[2])["pickup_rates"]["servant"]["5"]["1"] == 0.008


def test_command_registration_help_and_order():
    src = "\n".join(
        p.read_text(encoding="utf-8") for p in sorted((ROOT / "commands").glob("*.py")))
    assert '@sv.on_command("抽卡期望", block=True)' in src
    assert 'async def fgo_gacha_expectation' in src
    runtime = (ROOT / "commands" / "runtime.py").read_text(encoding="utf-8")
    assert '"抽卡期望"' in runtime
    assert "fgo抽卡期望 [四星]" in runtime
    order_start = runtime.index("_HANDLER_ORDER = [")
    order_end = runtime.index("]", order_start)
    order = runtime[order_start:order_end]
    assert "'fgo_gacha_expectation'" in order
    assert order.index("'fgo_gacha_expectation'") < order.index("'fgo_any'")

    from core import help_card

    html = help_card.help_html(help_card.help_model())
    assert "fgo抽卡期望" in html

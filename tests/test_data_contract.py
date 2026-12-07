# -*- coding: utf-8 -*-
"""数据契约门禁：FGOUID 的构建期脚本不允许再直连 Atlas/Mooncell（只读 wiki 产物）。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
FORBIDDEN = ("api.atlasacademy.io", "api.atlas.chaldea.center", "fgo.wiki/w/", "mooncell")


def test_no_direct_external_calls_in_tools():
    hits = []
    for p in sorted(TOOLS.glob("*.py")):
        src = p.read_text(encoding="utf-8", errors="ignore")
        for bad in FORBIDDEN:
            if bad in src:
                hits.append(f"{p.name}: {bad}")
    assert not hits, "构建期脚本仍在直连外网：" + "; ".join(hits)


def test_sync_tools_read_wiki_artifacts():
    """每个数据同步脚本都要显式读 wiki 的 data/ 产物并校验 schema。"""
    expected = {
        "sync_ascension.py": "ascension.json",
        "sync_servant_cno.py": "servant_cno.json",
        "sync_ce_names.py": "ce_names.json",
        "sync_bond_ce.py": "bond_ce.json",
        "sync_gacha_ids.py": "gacha_ids.json",
        "sync_quests.py": "quests.json",
        "sync_shops.py": "shops.json",
        "sync_bond_bonus_svt.py": "bond_bonus_svt.json",
        "verify_bond_bonus.py": "ce_regions.json",
        "sync_cards_all.py": "servant_cards.json",
        "sync_strengthenings.py": "strengthenings.json",
    }
    for name, artifact in expected.items():
        src = (TOOLS / name).read_text(encoding="utf-8")
        assert artifact in src, f"{name} 没有读 {artifact}"
        assert "schema_version" in src, f"{name} 没有校验 schema_version"


def test_retired_card_sync_scripts_are_wrappers():
    """旧 sync_cards*.py 只保留文件名转发，不能再直写 servant_cards 视图。"""
    for name in ("sync_cards.py", "sync_cards_jp.py"):
        src = (TOOLS / name).read_text(encoding="utf-8")
        assert "sync_cards_all.py" in src, f"{name} 没有转调 sync_cards_all.py"
        for bad in ("INSERT INTO servant_cards", "CREATE VIEW", "DELETE FROM servant_cards"):
            assert bad not in src, f"{name} 仍在直写 servant_cards：{bad}"


def test_no_region_compat_views():
    """无区服重构收尾：servants / servant_cards 兼容视图必须已删除。"""
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        views = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='view'")}
    finally:
        con.close()
    assert "servants" not in views, "servants 兼容视图还在"
    assert "servant_cards" not in views, "servant_cards 兼容视图还在"


def test_craft_essence_tables_are_single_row():
    """礼装/礼装详情同一 ID 只存一行，不再有 CN/JP 双行副本。"""
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        for table in ("craft_essences", "ce_details"):
            cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
            assert "region" not in cols, f"{table} 仍有 region 列"
            n, d = con.execute(
                f"SELECT COUNT(*), COUNT(DISTINCT id) FROM {table}").fetchone()
            assert n == d, f"{table} 有重复 id：{n} 行 / {d} 个 id"
        cols = {r[1] for r in con.execute("PRAGMA table_info(craft_essences)")}
        assert {"name", "name_jp", "cn_released"} <= cols
    finally:
        con.close()


def test_ce_effect_and_lore_are_parsed():
    """礼装效果/解说要真的解析出来（曾因 markdown 前缀与标题层级匹配导致全空）。"""
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        eff = con.execute(
            "SELECT COUNT(*) FROM craft_essences WHERE effect != ''").fetchone()[0]
        lore = con.execute(
            "SELECT COUNT(*) FROM ce_details WHERE lore != ''").fetchone()[0]
    finally:
        con.close()
    assert eff > 2500, f"礼装效果只有 {eff} 条"
    assert lore > 2500, f"礼装解说只有 {lore} 条"


def test_ce_jp_names_filled_from_jp_export():
    """礼装日文名来自 Atlas JP（CN 导出只有本地化名）。"""
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        jp = con.execute(
            "SELECT name_jp FROM craft_essences WHERE id = '9400340'").fetchone()[0]
        same = con.execute(
            "SELECT COUNT(*) FROM craft_essences WHERE name_jp = name").fetchone()[0]
        total = con.execute("SELECT COUNT(*) FROM craft_essences").fetchone()[0]
    finally:
        con.close()
    assert jp == "カレイドスコープ"
    assert same < total * 0.15, f"还有 {same}/{total} 张礼装没有日文名"

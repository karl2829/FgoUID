# -*- coding: utf-8 -*-
"""数据契约门禁：FGOUID 的构建期脚本不允许直连 Atlas/Mooncell/官网数据源（只读 wiki 产物）。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
FORBIDDEN = ("api.atlasacademy.io", "api.atlas.chaldea.center", "api.biligame.com",
             "fgo.wiki/w/", "mooncell")


def test_no_direct_external_calls_in_tools():
    hits = []
    for p in sorted([*TOOLS.glob("*.py"), *TOOLS.glob("*.sh")]):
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
        "sync_traits.py": "traits.json",
        "sync_tokou.py": "tokou.json",
        "sync_strengthenings.py": "strengthenings.json",
        "sync_material_drops.py": "material_drops.json",
        "sync_servant_materials.py": "servant_materials.json",
        "sync_official.py": "official_announcements.json",
        "sync_voice.py": "voices.json",
        "sync_bond_bonus.py": "bond_bonus.json",
        "sync_bondce.py": "bondce.json",
        "sync_from_wiki.py": "events_gacha.json",
        "sync_ce.py": "ce_details.json",
        "sync_mystic.py": "mystic_codes.json",
        "fix_default_aliases.py": "alias_exceptions.json",
        "sync_gacha_probability.py": "gacha_probability.json",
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


def test_traits_and_tokou_tables_loaded():
    import json
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)

    def col(name):
        return con.execute(f"PRAGMA table_info({name})").fetchall()

    try:
        assert col("trait_entities")
        assert col("trait_meta")
        assert col("tokou_entities")
        assert col("tokou_targets")
        n_traits = con.execute("SELECT COUNT(*) FROM trait_entities").fetchone()[0]
        n_tokou = con.execute("SELECT COUNT(*) FROM tokou_entities").fetchone()[0]
        assert n_traits == 89, f"trait_entities 应为 89 条，实际 {n_traits}"
        assert n_tokou >= 200, f"tokou_entities 条数异常：{n_tokou}"
        counts_raw = con.execute(
            "SELECT value FROM trait_meta WHERE key='counts'").fetchone()
        assert counts_raw is not None
        counts = json.loads(counts_raw[0])
        assert int(counts.get("servants") or 0) > 400
        truth = con.execute(
            "SELECT kind, count FROM tokou_targets WHERE key='burningLove'"
        ).fetchone()
        assert truth == ("state", 0)
        item_raw = con.execute(
            "SELECT data FROM tokou_entities WHERE id='1101100'").fetchone()
        assert item_raw is not None
        item = json.loads(item_raw[0])
        assert item.get("universal") is True
        assert "burningLove" in item.get("target_groups", [])
    finally:
        con.close()


def test_trait_tokou_data_is_readonly_and_not_region_copies():
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(trait_entities)")}
        assert {"key", "name", "aliases", "count", "data"} <= cols
        cols = {r[1] for r in con.execute("PRAGMA table_info(tokou_entities)")}
        assert {"id", "collection_no", "data"} <= cols
    finally:
        con.close()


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


def test_gacha_probability_table_loaded():
    """抽卡概率全局规则已同步进 bootstrap：单行 JSON、schema 与 payload 一致、关键值正确。"""
    import json
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT id, schema_version, verified_at, data FROM gacha_probability").fetchall()
    finally:
        con.close()
    assert len(rows) == 1 and rows[0][0] == 1
    payload = json.loads(rows[0][3])
    assert rows[0][1] in (1, 2)
    assert payload["schema_version"] == rows[0][1]
    assert rows[0][2] == payload["verified_at"]
    assert payload["pickup_rates"]["servant"]["5"]["1"] == 0.008
    assert payload["pickup_rates"]["servant"]["4"]["1"] == 0.021
    ten = payload["summon"]["ten_pull"]
    assert ten["base_draws"] == 10 and ten["bonus_draws"] == 1 and ten["total_draws"] == 11
    assert payload["pity"]["threshold_summons"] == 330
    assert payload["pity"]["equivalent_cost_quartz_at_ten_pull"] == 900


def test_material_drop_tables_loaded():
    """素材掉落契约已同步：CN 名称优先、可刷取标记、三类常驻副本与敌人配置。"""
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(material_drop_quests)")]
        for col in ("item_id", "quest_id", "phase", "category", "spot_cn",
                    "event_name_jp", "event_start_at", "event_end_at", "recommend_lv",
                    "enemies", "consume_type", "consume_items", "drop_expected", "runs"):
            assert col in cols, col
        assert con.execute("SELECT COUNT(*) FROM material_drop_quests").fetchone()[0] > 4000
        cats = {r[0] for r in con.execute(
            "SELECT DISTINCT category FROM material_drop_quests")}
        assert {"free", "white_paper", "crown"} <= cats <= {
            "free", "white_paper", "crown", "event"}
        if "event" in cats:
            ev = con.execute(
                "SELECT event_name_jp,event_start_at,event_end_at FROM material_drop_quests"
                " WHERE category='event' LIMIT 1").fetchone()
            assert ev and ev[0] and ev[1] > 0 and ev[2] > ev[1]
        lv = con.execute(
            "SELECT recommend_lv FROM material_drop_quests WHERE quest_id=93040101 LIMIT 1"
        ).fetchone()
        assert lv and lv[0] == "90++"
        item_cols = {r[1] for r in con.execute("PRAGMA table_info(item_names)")}
        assert {"background", "drop_priority", "priority"} <= item_cols
        it = con.execute(
            "SELECT background,drop_priority,priority FROM item_names WHERE id=6512"
        ).fetchone()
        assert it == ("bronze", 8200, 202)
        for cat in ("white_paper", "crown"):
            assert con.execute(
                "SELECT COUNT(DISTINCT quest_id) FROM material_drop_quests WHERE category=?",
                (cat,)).fetchone()[0] > 0
        row = con.execute(
            "SELECT name,name_region,type,farmable FROM item_names WHERE id=6512").fetchone()
        assert row and row[0] == "龙之牙" and row[1] == "CN" and row[2] == "skillLvUp"
        assert row[3] == 1
        for iid in (2, 6999, 7999):
            assert con.execute(
                "SELECT farmable FROM item_names WHERE id=?", (iid,)).fetchone()[0] == 0, iid
        wp = con.execute(
            "SELECT category,consume_type,enemies FROM material_drop_quests"
            " WHERE quest_id=93040101 LIMIT 1").fetchone()
        assert wp and wp[0] == "white_paper" and wp[1] == "apAndItem" and wp[2]
        crown = con.execute(
            "SELECT category,consume_type,enemies,spot_cn FROM material_drop_quests"
            " WHERE quest_id=94145431 LIMIT 1").fetchone()
        assert crown and crown[0] == "crown" and crown[1] == "apAndItem" and crown[2]
        assert crown[3] == "迦勒底之门"
        spot = con.execute(
            "SELECT spot_cn FROM material_drop_quests WHERE quest_id=94100501 LIMIT 1").fetchone()
        assert spot and spot[0] == "大洋洲南部区域"
    finally:
        con.close()


def test_servant_materials_table_loaded():
    """从者素材需求契约已同步；106500 阶段/QP/技能数与 wiki 一致。"""
    import json
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(servant_materials)")}
        assert {"servant_id", "skill_count", "append_skill_count", "data", "synced_at"} <= cols
        n = con.execute("SELECT COUNT(*) FROM servant_materials").fetchone()[0]
        assert n >= 480, f"servant_materials 条数异常：{n}"
        row = con.execute(
            "SELECT skill_count,append_skill_count,data FROM servant_materials"
            " WHERE servant_id='106500'").fetchone()
        assert row and row[0] == 3 and row[1] == 5
        data = json.loads(row[2])
        assert set(data) == {"ascension", "skill", "append_skill"}
        assert sum(s["qp"] for s in data["ascension"]["stages"]) == 4_400_000
        assert sum(s["qp"] for s in data["skill"]["stages"]) == 54_400_000
        assert sum(s["qp"] for s in data["append_skill"]["stages"]) == 54_400_000
        assert data["ascension"]["region"] in ("CN", "JP")
        item_cols = {r[1] for r in con.execute("PRAGMA table_info(item_names)")}
        assert {"name", "icon", "priority"} <= item_cols
    finally:
        con.close()

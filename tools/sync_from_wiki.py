#!/usr/bin/env python3
"""从 fgo-wiki data 契约（只读）生成 FGOUID 基础索引。

开发期使用：python tools/sync_from_wiki.py --wiki /path/to/fgo-wiki
发布期使用：加 --freeze，产物固化进 data/，插件运行时不再依赖 wiki。

基础表全部来自 wiki 契约（不再解析 entities/*.md 或 raw/*）：
- data/servants_base.json（schema_version=1；含从者国服/日服实装日期与最近更新时间）
- data/craft_essences.json（schema_version=1）
- data/events_gacha.json（schema_version=1）
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1


def git_commit(path: Path) -> str:
    try:
        r = subprocess.run(
            ["git", "-c", f"safe.directory={path}", "-C", str(path), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=15,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _load(wiki: Path, name: str) -> dict:
    p = wiki / "data" / name
    if not p.is_file():
        raise SystemExit(f"✗ 找不到 {p}；先在 fgo-wiki 运行 scripts/gen_db_contracts.py")
    try:
        payload = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"✗ 读取 {p} 失败：{e}") from e
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        raise SystemExit(f"✗ {name} schema_version 不是 {SCHEMA_VERSION}")
    return payload


def build(wiki: Path, out_db: Path) -> dict:
    sb = _load(wiki, "servants_base.json")
    ce = _load(wiki, "craft_essences.json")
    eg = _load(wiki, "events_gacha.json")

    out_db.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(out_db)
    for _name in ("servants", "servant_cards"):
        _t = db.execute("SELECT type FROM sqlite_master WHERE name=?", (_name,)).fetchone()
        if _t:
            db.execute(f"DROP {_t[0].upper()} {_name}")
    db.executescript("""
    DROP TABLE IF EXISTS servant_entities;
    DROP TABLE IF EXISTS servant_card_entities;
    DROP TABLE IF EXISTS craft_essences;
    DROP TABLE IF EXISTS events;
    DROP TABLE IF EXISTS gacha;
    DROP TABLE IF EXISTS ce_details;    -- 由 tools/sync_ce.py 重建
    DROP TABLE IF EXISTS mystic_codes;  -- 由 tools/sync_mystic.py 重建
    DROP TABLE IF EXISTS aliases;
    CREATE TABLE servant_entities(
        id TEXT PRIMARY KEY, name_cn TEXT, name_jp TEXT, aliases TEXT,
        servant_class TEXT, rarity INT, cost INT, alignment TEXT, camp TEXT,
        gender TEXT, gacha TEXT, traits TEXT, atk_base INT, atk_max INT,
        hp_base INT, hp_max INT, max_level INT, star_rate TEXT, death_rate TEXT,
        cn_released INT, cn_release_at TEXT, jp_release_at TEXT,
        jp_release_estimated INT, updated_at TEXT, file TEXT);
    CREATE TABLE craft_essences(
        id TEXT PRIMARY KEY, name TEXT, name_jp TEXT, rarity INT, cost INT,
        ce_type TEXT, effect TEXT, cn_released INT, file TEXT);
    CREATE TABLE events(
        id TEXT, region TEXT, name TEXT, event_type TEXT, start_time TEXT,
        end_time TEXT, status TEXT, banner TEXT, file TEXT, PRIMARY KEY (id, region));
    CREATE TABLE gacha(
        id TEXT, region TEXT, name TEXT, gacha_type TEXT, status TEXT,
        start_time TEXT, end_time TEXT, up_servants TEXT, up_ids TEXT, banner TEXT,
        file TEXT, PRIMARY KEY (id, region));
    CREATE TABLE aliases(alias TEXT, entity_type TEXT, entity_id TEXT, region TEXT);
    """)

    n = {"servants": 0, "ce": 0, "events": 0, "gacha": 0}
    for sid, s in (sb.get("items") or {}).items():
        aliases = [str(a) for a in (s.get("aliases") or []) if a]
        db.execute(
            "INSERT OR REPLACE INTO servant_entities VALUES "
            "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, s.get("name_cn", ""), s.get("name_jp", ""), "、".join(aliases),
             s.get("servant_class", ""), s.get("rarity") or 0, s.get("cost"),
             s.get("alignment", ""), s.get("camp", ""), s.get("gender", ""),
             s.get("gacha", ""), s.get("traits", ""), s.get("atk_base"),
             s.get("atk_max"), s.get("hp_base"), s.get("hp_max"),
             s.get("max_level") or 90, s.get("star_rate", ""),
             s.get("death_rate", ""), 1 if s.get("cn_released") else 0,
             s.get("cn_release_at", ""), s.get("jp_release_at", ""),
             1 if s.get("jp_release_estimated") else 0,
             s.get("updated_at", ""), s.get("file", "")))
        released = bool(s.get("cn_released"))
        for alias in aliases:
            if released:
                db.execute("INSERT INTO aliases VALUES (?,?,?,?)", (alias, "servant", sid, "CN"))
            db.execute("INSERT INTO aliases VALUES (?,?,?,?)", (alias, "servant", sid, "JP"))
        n["servants"] += 1

    for cid, c in (ce.get("items") or {}).items():
        db.execute(
            "INSERT OR REPLACE INTO craft_essences VALUES (?,?,?,?,?,?,?,?,?)",
            (str(cid), c.get("name", ""), c.get("name_jp", ""), c.get("rarity") or 0,
             c.get("cost"), c.get("ce_type", ""), c.get("effect", ""),
             1 if c.get("cn_released") else 0, c.get("file", "")))
        n["ce"] += 1

    for r in eg.get("events") or []:
        db.execute(
            "INSERT OR REPLACE INTO events (id, region, name, event_type, start_time,"
            " end_time, status, banner, file) VALUES (?,?,?,?,?,?,?,?,?)",
            (str(r.get("id")), r.get("region"), r.get("name"), r.get("event_type"),
             r.get("start_time"), r.get("end_time"), r.get("status"),
             r.get("banner") or "", r.get("file") or ""))
        n["events"] += 1
    for r in eg.get("gacha") or []:
        db.execute(
            "INSERT OR REPLACE INTO gacha (id, region, name, gacha_type, status,"
            " start_time, end_time, up_servants, up_ids, banner, file)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (str(r.get("id")), r.get("region"), r.get("name"), r.get("gacha_type"),
             r.get("status"), r.get("start_time"), r.get("end_time"),
             r.get("up_servants") or "", r.get("up_ids") or "",
             r.get("banner") or "", r.get("file") or ""))
        n["gacha"] += 1

    db.executescript("""
    CREATE INDEX idx_aliases ON aliases(alias);
    CREATE INDEX idx_servant_name ON servant_entities(name_cn);
    CREATE INDEX idx_servant_name_jp ON servant_entities(name_jp);
    CREATE INDEX idx_ce_name ON craft_essences(name);
    CREATE INDEX idx_event_name ON events(name);
    CREATE INDEX idx_gacha_name ON gacha(name);
    """)
    db.commit()
    db.close()

    meta = {
        "schema": 1,
        "built_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "source_wiki": "fgo-wiki",
        "source_commit": git_commit(wiki),
        "counts": n,
        "db_size": out_db.stat().st_size,
    }
    (out_db.parent / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", default=os.environ.get("FGO_WIKI", "~/fgo-wiki"), help="fgo-wiki 路径（只读）")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data" / "fgo.db"))
    ap.add_argument("--freeze", action="store_true", help="发布模式：仅标记产物为冻结快照")
    args = ap.parse_args()
    meta = build(Path(args.wiki), Path(args.out))
    meta["frozen"] = args.freeze
    (Path(args.out).parent / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()

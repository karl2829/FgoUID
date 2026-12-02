#!/usr/bin/env python3
"""从 fgo-wiki（只读）生成 FGOUID 自包含索引。

开发期使用：python tools/sync_from_wiki.py --wiki /path/to/fgo-wiki
发布期使用：加 --freeze，产物固化进 data/，插件运行时不再依赖 wiki。
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import subprocess
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
BOLD_RE = re.compile(r"\*\*([^*]*)\*\*")
STAR_RE = re.compile(r"[★☆]")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def clean(v: str) -> str:
    v = IMG_RE.sub("", v)
    v = BOLD_RE.sub(r"\1", v)
    return v.strip()


def parse_sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    cur = None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out.setdefault(cur, [])
        elif line.startswith("### "):
            cur = line[4:].strip()
            out.setdefault(cur, [])
        elif cur:
            out[cur].append(line)
    return out


def parse_table(lines: list[str]) -> dict[str, str]:
    kv: dict[str, str] = {}
    for line in lines:
        m = re.match(r"^\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*$", line)
        if not m:
            continue
        k, v = clean(m.group(1)), clean(m.group(2))
        if not k or not v or v == "值" or set(k) <= set("-: "):
            continue
        kv[k] = v
    return kv


def stars(v: str) -> int:
    return len(STAR_RE.findall(v))


def norm_date(v: str) -> str:
    m = DATE_RE.search(v or "")
    return m.group(0) if m else ""


def load_aliases(wiki: Path) -> dict[str, list[str]]:
    p = wiki / "data" / "alias_map.json"
    mapping: dict[str, list[str]] = {}
    if not p.exists():
        return mapping
    data = json.loads(p.read_text(encoding="utf-8"))
    for alias, v in data.items():
        for it in (v if isinstance(v, list) else [v]):
            if isinstance(it, dict) and it.get("id"):
                mapping.setdefault(str(it["id"]), []).append(alias)
    return mapping


def git_commit(path: Path) -> str:
    try:
        r = subprocess.run(
            ["git", "-c", f"safe.directory={path}", "-C", str(path), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=15,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def build(wiki: Path, out_db: Path) -> dict:
    aliases = load_aliases(wiki)
    out_db.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(out_db)
    db.executescript("""
    DROP TABLE IF EXISTS servants;
    DROP TABLE IF EXISTS craft_essences;
    DROP TABLE IF EXISTS events;
    DROP TABLE IF EXISTS gacha;
    DROP TABLE IF EXISTS ce_details;    -- 由 tools/sync_ce.py 重建
    DROP TABLE IF EXISTS mystic_codes;  -- 由 tools/sync_mystic.py 重建
    DROP TABLE IF EXISTS aliases;
    CREATE TABLE servants(
        id TEXT, region TEXT, name TEXT, name_jp TEXT, aliases TEXT,
        servant_class TEXT, rarity INT, cost INT, alignment TEXT, camp TEXT,
        gender TEXT, gacha TEXT, traits TEXT, atk_base INT, atk_max INT,
        hp_base INT, hp_max INT, max_level INT, star_rate TEXT, death_rate TEXT,
        file TEXT, PRIMARY KEY (id, region));
    CREATE TABLE craft_essences(
        id TEXT, region TEXT, name TEXT, rarity INT, cost INT, ce_type TEXT,
        effect TEXT, file TEXT, PRIMARY KEY (id, region));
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
    for region in ("CN", "JP"):
        for f in sorted((wiki / "entities" / "servants" / region).rglob("*.md")):
            text = f.read_text(encoding="utf-8", errors="ignore")
            sec = parse_sections(text)
            info = parse_table(sec.get("基础信息", []))
            num = parse_table(sec.get("数值", []))
            sid = info.get("内部 ID") or f.stem
            name = info.get("名称") or f.stem
            name_jp = info.get("原始名称（日文）", "")
            own = [a.strip() for a in re.split(r"[、,，/]", info.get("别名", "")) if a.strip() and a.strip() != "-"]
            al = sorted(set(own + aliases.get(sid, [])))

            def pick(prefix: str):
                for k, v in num.items():
                    if k.startswith(prefix):
                        try:
                            return int(v or 0) or None, k
                        except ValueError:
                            return None, k
                return None, ""

            atk_max, atk_key = pick("满级攻击力")
            hp_max, hp_key = pick("满级 HP")
            m = re.search(r"Lv\.(\d+)", atk_key or "")
            db.execute(
                "INSERT OR REPLACE INTO servants VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (sid, region, name, name_jp, "、".join(al), info.get("职阶", ""),
                 stars(info.get("星级", "")), int(info.get("编队消耗") or 0) or None,
                 info.get("属性", ""), info.get("阵营", ""), info.get("性别", ""),
                 info.get("卡池", ""), info.get("特性", ""),
                 int(num.get("基础攻击力") or 0) or None, atk_max,
                 int(num.get("基础 HP") or 0) or None, hp_max,
                 int(m.group(1)) if m else 90,
                 num.get("出星率", ""), num.get("被即死率", ""), str(f)),
            )
            for a in set([name, name_jp] + al):
                if a:
                    db.execute("INSERT INTO aliases VALUES (?,?,?,?)", (a, "servant", sid, region))
            n["servants"] += 1

        for f in sorted((wiki / "entities" / "craft-essences" / region).rglob("*.md")):
            text = f.read_text(encoding="utf-8", errors="ignore")
            sec = parse_sections(text)
            info = parse_table(sec.get("基础信息", []))
            cid = info.get("ID") or f.stem
            name = info.get("名称") or f.stem
            effect = " ".join(
                re.sub(r"^效果[:：]\s*", "", clean(x).lstrip("- ").strip())
                for k in ("未破效果", "满破效果")
                for x in sec.get(k, [])
                if x.strip().startswith("-")
            )[:300]
            db.execute(
                "INSERT OR REPLACE INTO craft_essences VALUES (?,?,?,?,?,?,?,?)",
                (cid, region, name, stars(info.get("星级", "")),
                 int(info.get("COST") or 0) or None, info.get("类型", ""), effect, str(f)),
            )
            db.execute("INSERT INTO aliases VALUES (?,?,?,?)", (name, "ce", cid, region))
            n["ce"] += 1

        for f in sorted((wiki / "entities" / "events" / region).rglob("*.md")):
            text = f.read_text(encoding="utf-8", errors="ignore")
            sec = parse_sections(text)
            info = parse_table(sec.get("基础信息", []))
            eid = info.get("ID") or f.stem
            db.execute(
                "INSERT OR REPLACE INTO events (id, region, name, event_type, start_time,"
                " end_time, status, file) VALUES (?,?,?,?,?,?,?,?)",
                (eid, region, info.get("名称", f.stem), info.get("类型", ""),
                 norm_date(info.get("开始时间", "")), norm_date(info.get("结束时间", "")),
                 info.get("状态", ""), str(f)),
            )
            db.execute("INSERT INTO aliases VALUES (?,?,?,?)", (info.get("名称", f.stem), "event", eid, region))
            n["events"] += 1

        for f in sorted((wiki / "entities" / "gacha" / region).rglob("*.md")):
            text = f.read_text(encoding="utf-8", errors="ignore")
            title = ""
            for line in text.splitlines():
                if line.startswith("# "):
                    title = clean(line[2:]).strip()
                    break
            sec = parse_sections(text)
            times = parse_table(sec.get("时间", []))
            meta = {}
            for line in text.splitlines():
                if line.startswith(">"):
                    for part in line.lstrip("> ").split("|"):
                        if ":" in part:
                            k, _, v = part.partition(":")
                            meta[clean(k).strip("* ")] = clean(v).strip()
                    break
            up = " / ".join(clean(x).lstrip("- ").strip() for x in sec.get("UP 从者", []) if x.strip().startswith("-"))[:400]
            gid = meta.get("ID") or f.stem
            db.execute(
                "INSERT OR REPLACE INTO gacha (id, region, name, gacha_type, status,"
                " start_time, end_time, up_servants, file) VALUES (?,?,?,?,?,?,?,?,?)",
                (gid, region, title or f.stem, meta.get("类型", ""), meta.get("状态", ""),
                 norm_date(times.get("开始", "")), norm_date(times.get("结束", "")), up, str(f)),
            )
            db.execute("INSERT INTO aliases VALUES (?,?,?,?)", (title or f.stem, "gacha", gid, region))
            n["gacha"] += 1

    db.executescript("""
    CREATE INDEX idx_aliases ON aliases(alias);
    CREATE INDEX idx_servant_name ON servants(name);
    CREATE INDEX idx_ce_name ON craft_essences(name);
    CREATE INDEX idx_event_name ON events(name);
    CREATE INDEX idx_gacha_name ON gacha(name);
    """)
    db.commit()
    db.close()

    meta = {
        "schema": 1,
        "built_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "source_wiki": str(wiki).replace(str(Path.home()), "~"),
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


# 注意：全量重跑本脚本后，alias_map.json 里同名从者的别名可能又挂到非本体上，
# 记得再跑一次 `python3 tools/fix_default_aliases.py` 校正。


if __name__ == "__main__":
    main()

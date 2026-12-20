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


def load_formal_names(wiki: Path) -> set[str]:
    """从 wiki canonical 实体标题收集正式名（中/日），别名不得与正式名重复。"""
    names: set[str] = set()
    for folder in ("servants", "craft-essences", "mystic-codes"):
        d = wiki / "entities" / folder
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.md")):
            if f.stem == "index":
                continue
            try:
                first = f.read_text(encoding="utf-8", errors="ignore").splitlines()[0]
            except (OSError, IndexError):
                continue
            title = first.lstrip("# ").strip()
            for part in title.split("｜"):
                part = part.strip().casefold()
                if part:
                    names.add(part)
    return names


def git_commit(path: Path) -> str:
    try:
        r = subprocess.run(
            ["git", "-c", f"safe.directory={path}", "-C", str(path), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=15,
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _rel_file(f: Path, wiki: Path) -> str:
    try:
        return str(f.relative_to(wiki))
    except ValueError:
        return f.name


def build(wiki: Path, out_db: Path) -> dict:
    aliases = load_aliases(wiki)
    formal_names = load_formal_names(wiki)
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
        cn_released INT, file TEXT);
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
    cards_path = wiki / "data" / "servant_cards.json"
    try:
        cards = json.loads(cards_path.read_text(encoding="utf-8")).get("items") or {}
    except Exception:
        cards = {}

    # 从者：canonical 单文件（entities/servants/{id}.md），region 只是投影
    for f in sorted((wiki / "entities" / "servants").glob("*.md")):
        if f.stem in ("index",):
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        sec = parse_sections(text)
        info = parse_table(sec.get("基础信息", []))
        num = parse_table(sec.get("数值", []))
        sid = f.stem
        title = text.splitlines()[0].lstrip("# ").strip() if text else sid
        cn_name, _, jp_name = title.partition("｜")
        cn_name, jp_name = cn_name.strip(), (jp_name or cn_name).strip()

        base = {}
        for line in text.splitlines():
            m = re.match(r"^-\s*(.+?)[：:]\s*(.*)$", line)
            if m:
                base[m.group(1).strip()] = m.group(2).strip()
        cls_m = re.search(r"职阶\*\*:\s*(?:!\[[^\]]*\]\([^)]*\)\s*)?([a-zA-Z_]+)", text)
        klass = cls_m.group(1) if cls_m else ""
        released = "国服实装**: ✅" in text
        rm = re.search(r"星级\*\*:\s*(★+)", text)
        rarity = len(rm.group(1)) if rm else 0
        regions = list((cards.get(sid, {}).get("regions") or {}).keys())
        if not regions and sid == "800100":
            regions = ["CN", "JP"]
        if not regions:
            continue
        align, camp, gender = "", "", ""
        parts = [x.strip() for x in base.get("属性 / 阵营 / 性别", "").split("/")]
        if len(parts) >= 3:
            align, camp, gender = parts[0], parts[1], parts[2]
        cost, gacha = None, ""
        p2 = [x.strip() for x in base.get("编队消耗 / 卡池", "").split("/")]
        if p2:
            try:
                cost = int(p2[0]) or None
            except ValueError:
                cost = None
            if len(p2) > 1:
                gacha = p2[1].replace("无法获得", "不可获得")
        own = [a.strip() for a in re.split(r"[、,，/]", base.get("别名", "")) if a.strip() and a.strip() != "-"]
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
            "INSERT OR REPLACE INTO servant_entities VALUES "
            "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (sid, cn_name, jp_name, "、".join(al), klass, rarity, cost, align, camp,
             gender, gacha, base.get("特性", ""),
             int(num.get("基础攻击力") or 0) or None, atk_max,
             int(num.get("基础 HP") or 0) or None, hp_max,
             int(m.group(1)) if m else 90,
             num.get("出星率", ""), num.get("被即死率", ""),
             1 if released else 0, _rel_file(f, wiki)),
        )
        cno_m = re.search(r"图鉴编号\*\*:\s*(\d+)", text)
        cno = int(cno_m.group(1)) if cno_m else None
        # 正式名不算别名：名称走 name_cn/name_jp 查询，别名表只放真正的叫法
        for alias in set(al):
            if not alias:
                continue
            # 正式名会随官网实装/译名更新：旧试译名转正后必须停止作为别名，
            # 否则 aliases 表会出现和 name_cn/name_jp 相同的重复项。
            if alias.strip().casefold() in formal_names:
                continue
            # 纯数字且等于自己的图鉴编号 = NO.id，不算别名：
            # 否则自由查询 fgo34 会把图鉴编号当别名命中（编号只允许 fgo从者/fgo礼装 查）
            if alias.isdigit() and cno is not None and int(alias) == cno:
                continue
            if released:
                db.execute("INSERT INTO aliases VALUES (?,?,?,?)", (alias, "servant", sid, "CN"))
            db.execute("INSERT INTO aliases VALUES (?,?,?,?)", (alias, "servant", sid, "JP"))
        n["servants"] += 1

    for region in ("CN", "JP"):
        if region == "CN":
            # 礼装 canonical：一份文件含 CN/JP 双语与进度（同一 ID 只存一行）
            for f in sorted((wiki / "entities" / "craft-essences").glob("*.md")):
                if f.stem == "index":
                    continue
                text = f.read_text(encoding="utf-8", errors="ignore")
                cid = f.stem
                base = {}
                for line in text.splitlines():
                    m = re.match(r"^-\s*(.+?)[：:]\s*(.*)$", line)
                    if m:
                        base[m.group(1).strip()] = m.group(2).strip()
                cm = re.search(r"ID\*\*:\s*(\d+)", text)
                cid = cm.group(1) if cm else cid
                stars_m = re.search(r"星级\*\*:\s*(★+)", text)
                rarity = len(stars_m.group(1)) if stars_m else 0
                cost_m = re.search(r"COST\*\*:\s*(\d+)", text)
                cost = int(cost_m.group(1)) if cost_m else None
                released = "国服实装**: ✅" in text

                def _name(v: str) -> str:
                    v = (v or "").strip()
                    return "" if not v or v.startswith("—") else v

                jp_name = _name(base.get("日文原名"))
                cn_name = _name(base.get("中文名")) or jp_name
                jp_name = jp_name or cn_name
                eff = ""
                m = re.search(r"## 技能效果(.+?)(?=^## |\Z)", text, re.S | re.M)
                if m:
                    body = m.group(1)
                    sub = "中文" if released else "日文"
                    hm = re.search(rf"^###\s*{sub}\s*$", body, re.M)
                    src = body
                    if hm:
                        rest = body[hm.end():]
                        nxt = re.search(r"^###\s*(?:中文|日文)\s*$", rest, re.M)
                        src = rest[:nxt.start()] if nxt else rest
                    eff = " ".join(
                        re.sub(r"^\*{0,2}效果\*{0,2}[:：]\s*", "", clean(x).lstrip("- ").strip())
                        for x in src.splitlines()
                        if re.match(r"^\s*-\s*\*{0,2}效果", x))[:300]
                db.execute(
                    "INSERT OR REPLACE INTO craft_essences VALUES (?,?,?,?,?,?,?,?,?)",
                    (cid, cn_name, jp_name, rarity, cost, base.get("类型", ""), eff,
                     1 if released else 0, _rel_file(f, wiki)))
                # 正式名不写别名表（名称走 craft_essences.name/name_jp）
                n["ce"] += 1

        if region == "CN":
            for f in sorted((wiki / "entities" / "events").glob("*.md")):
                if f.stem == "index":
                    continue
                text = f.read_text(encoding="utf-8", errors="ignore")
                eid = f.stem
                title = text.splitlines()[0].lstrip("# ").strip()
                cn_name, _, jp_name = title.partition("｜")
                cn_name, jp_name = cn_name.strip(), (jp_name or cn_name).strip()
                base = {}
                for line in text.splitlines():
                    m = re.match(r"^-\s*(.+?)[：:]\s*(.*)$", line)
                    if m:
                        base[m.group(1).strip()] = m.group(2).strip()
                times = {}
                m = re.search(r"## 档期\s*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
                if m:
                    for k in ("开始时间", "结束时间"):
                        mm = re.search(rf"\|\s*{k}\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|", m.group(1))
                        if mm:
                            times[k] = (mm.group(1).strip(), mm.group(2).strip())
                im = re.search(r"ID\*\*:\s*(\d+)", text)
                eid = im.group(1) if im else eid
                released = "国服实装**: ✅" in text
                jp = "日文数据 | ✅" in text
                for rg, nm in (("CN", cn_name), ("JP", jp_name)):
                    if rg == "CN" and not released:
                        continue
                    if rg == "JP" and not jp:
                        continue
                    st = times.get("开始时间", ("", ""))
                    et = times.get("结束时间", ("", ""))
                    db.execute(
                        "INSERT OR REPLACE INTO events (id, region, name, event_type, start_time,"
                        " end_time, status, file) VALUES (?,?,?,?,?,?,?,?)",
                        (eid, rg, nm, base.get("类型", ""),
                         norm_date(st[0] if rg == "CN" else st[1]),
                         norm_date(et[0] if rg == "CN" else et[1]),
                         "", _rel_file(f, wiki)))
                    # 活动正式名不写别名表
                    n["events"] += 1

        if region == "CN":
            for f in sorted((wiki / "entities" / "gacha").glob("*.md")):
                if f.stem == "index":
                    continue
                text = f.read_text(encoding="utf-8", errors="ignore")
                title = next((clean(x[2:]).strip() for x in text.splitlines() if x.startswith("# ")), f.stem)
                sec = parse_sections(text)
                times = parse_table(sec.get("时间", []))
                meta = {}
                for line in text.splitlines():
                    if line.startswith(">"):
                        for part in line.lstrip("> ").split("|"):
                            if ":" in part:
                                k, _, v = part.partition(":")
                                meta[clean(k).strip("* ")] = clean(v).strip()
                released = "国服实装**: ✅" in text
                jp = "日文数据**: ✅" in text
                for rg, flag in (("CN", released), ("JP", jp)):
                    if not flag:
                        continue
                    db.execute(
                        "INSERT OR REPLACE INTO gacha (id, region, name, gacha_type, status,"
                        " start_time, end_time, up_servants, file) VALUES (?,?,?,?,?,?,?,?,?)",
                        (meta.get("ID") or f.stem, rg, title, meta.get("类型", ""),
                         meta.get("状态", ""), norm_date(times.get("开始", "")),
                         norm_date(times.get("结束", "")), "", _rel_file(f, wiki)))
                    # 卡池正式名不写别名表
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


# 注意：全量重跑本脚本后，alias_map.json 里同名从者的别名可能又挂到非本体上，
# 记得再跑一次 `python3 tools/fix_default_aliases.py` 校正。
# 正式名过滤不依赖 alias_map 是否刚跑过 clean_aliases：旧试译名转正时会在此跳过。


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""礼装（概念礼装）补充数据：卡面图、未破/满破效果、ATK/HP、图鉴编号。

为什么单独一张表：`craft_essences` 是「人读的 MD」派生（只有一行 effect 文本），
卡面图、满破效果这些只在 raw JSON 里有。单独存 `ce_details` 不动主表，
`fgo礼装` 的卡片渲染按 id 关联；raw 里没有的礼装（日服独有/活动纪念）就保持文字降级。

无区服：同一个礼装 ID 只存一行，国服 raw 优先、日服 raw 补齐空字段。

用法：
    python tools/sync_ce.py --wiki ~/fgo-wiki
"""
from __future__ import annotations

import os

import argparse
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "fgo.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS ce_details(
    id TEXT PRIMARY KEY,
    collection_no INTEGER,
    name_jp TEXT,
    art_url TEXT,
    icon_url TEXT,
    atk_base INTEGER, atk_max INTEGER,
    hp_base INTEGER, hp_max INTEGER,
    lv_max INTEGER,
    effects TEXT,
    acquisition TEXT,
    lore TEXT
);
"""


def _art_url(assets: dict) -> str:
    chara = (assets or {}).get("charaGraph") or {}
    flat: dict[str, str] = {}
    for _kind, group in chara.items():
        if isinstance(group, dict):
            for _k, url in group.items():
                if isinstance(url, str) and url:
                    flat[url] = url
        elif isinstance(group, str) and group:
            flat[group] = group
    if not flat:
        return ""
    # 优先 a（满破前）→ 任意
    for url in sorted(flat):
        if re.search(r"\da\.png$", url):
            return url
    return sorted(flat)[0]


def _effects(raw: dict) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for sk in raw.get("skills") or []:
        detail = (sk.get("detail") or "").strip()
        if not detail:
            continue
        # 满破那版是 priority 2，其余（未破）当 priority 1
        prio = 2 if int(sk.get("priority") or 0) >= 2 else 1
        key = re.sub(r"\s+", "", detail)
        if key in seen:
            continue
        seen.add(key)
        out.append({"detail": detail, "priority": prio})
    out.sort(key=lambda e: e["priority"])
    return out


def _servant_name(con: sqlite3.Connection, cno: str) -> str:
    try:                     # 先按内部 ID（[servantName 704000] 用的是内部 ID），再按图鉴编号
        for sql in ("SELECT name_cn FROM servant_entities WHERE id = ? LIMIT 1",
                    "SELECT e.name_cn FROM servant_cno c"
                    " JOIN servant_entities e ON e.id = c.id WHERE c.cno = ? LIMIT 1"):
            row = con.execute(sql, (cno,)).fetchone()
            if row and row[0]:
                return row[0]
        return ""
    except Exception:
        return ""


def _clean_lore(text: str, con: sqlite3.Connection) -> str:
    """清理 wiki 模板残留：[servantName 503300] → 从者名；其它 markdown 链接去壳。"""
    def repl(m):
        name = _servant_name(con, m.group(1))
        return f"「{name}」" if name else ""

    text = re.sub(r"\[servantName\s+(\d+)\]", repl, text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def _lore_of(wiki: Path, region: str, ce_id: str) -> str:
    """礼装解说：canonical 单文件里的中文/日文段。"""
    p = wiki / "entities" / "craft-essences" / f"{ce_id}.md"
    if not p.is_file():
        p = wiki / "entities" / "craft-essences" / region / f"{ce_id}.md"
    if not p.is_file():
        return ""
    text = p.read_text(encoding="utf-8")
    m = re.search(r"^##\s*解说\s*$([\s\S]*?)(?=^##(?!#)\s|\Z)", text, re.M)
    if not m:
        return ""
    body = m.group(1)
    sub = "中文" if region == "CN" else "日文"
    mm = re.search(rf"^###\s*{sub}\s*$([\s\S]*?)(?=^###\s|\Z)", body, re.M)
    if mm:
        body = mm.group(1)
    else:
        other = "日文" if sub == "中文" else "中文"
        mo = re.search(rf"^###\s*{other}\s*$([\s\S]*?)(?=^###\s|\Z)", body, re.M)
        if mo:
            body = mo.group(1)
    body = body.split("\n---")[0]          # 去掉 MD 末尾的数据来源脚注
    lines = [ln.lstrip("> ").strip() for ln in body.splitlines()]
    lines = [x for x in lines if not x.startswith(("*数据来源", "*最后更新"))]
    return " ".join(x for x in lines if x)

def _acq_map(wiki: Path) -> dict:
    """Mooncell 礼装获取途径快照：图鉴编号 → type（期间限定/卡池常驻/牵绊…）。"""
    p = wiki / "raw" / "acquisition" / "ces.json"
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return {k: (v.get("type") or "").strip() for k, v in d.items()}
    except Exception:
        return {}


def sync(wiki: Path, con: sqlite3.Connection) -> dict:
    acq = _acq_map(wiki)
    rows: dict[str, dict] = {}
    total = 0
    # 国服 raw 先读（优先），日服 raw 只补空字段：同一 ID 最终只有一行
    for region in ("CN", "JP"):
        for f in sorted((wiki / "raw" / "craft-essences" / region).glob("*.json")):
            total += 1
            try:
                raw = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            effects = _effects(raw)
            art = _art_url(raw.get("extraAssets") or {})
            if art:
                art = art.replace("/CN/", "/JP/")      # 优先日服原版，下载失败由 fetch 回退 CN
            skills = raw.get("skills") or []
            icon = (skills[0].get("icon") or "") if skills else ""
            if icon:
                icon = icon.replace("/CN/", "/JP/")
            if not art and not effects:
                continue
            cid = str(raw.get("id") or f.stem)
            row = {
                "id": cid,
                "collection_no": raw.get("collectionNo"),
                "name_jp": raw.get("originalName") or "",
                "art_url": art,
                "icon_url": icon,
                "atk_base": int(raw.get("atkBase") or 0),
                "atk_max": int(raw.get("atkMax") or 0),
                "hp_base": int(raw.get("hpBase") or 0),
                "hp_max": int(raw.get("hpMax") or 0),
                "lv_max": int(raw.get("lvMax") or 0),
                "effects": json.dumps(effects, ensure_ascii=False),
                "acquisition": acq.get(str(raw.get("collectionNo") or ""), ""),
                "lore": _clean_lore(_lore_of(wiki, region, cid), con),
            }
            cur = rows.get(cid)
            if cur is None:
                rows[cid] = row
            elif region == "CN":          # 国服数据覆盖同名条目
                cur.update(row)
            else:                         # 日服只补空字段（卡面图/解说兜底）
                for k, v in row.items():
                    if not cur.get(k):
                        cur[k] = v

    con.execute("DROP TABLE IF EXISTS ce_details")
    con.executescript(SCHEMA)
    con.executemany(
        "INSERT OR REPLACE INTO ce_details (id, collection_no, name_jp, art_url, icon_url,"
        " atk_base, atk_max, hp_base, hp_max, lv_max, effects, acquisition, lore)"
        " VALUES (:id, :collection_no, :name_jp, :art_url, :icon_url, :atk_base, :atk_max,"
        " :hp_base, :hp_max, :lv_max, :effects, :acquisition, :lore)",
        list(rows.values()),
    )
    return {"raw_files": total, "stored": len(rows)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", default=os.environ.get("FGO_WIKI", "~/fgo-wiki"))
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    a = ap.parse_args()

    wiki = Path(a.wiki)
    if not wiki.is_dir():
        raise SystemExit(f"wiki 路径不存在：{wiki}")
    con = sqlite3.connect(a.db)
    try:
        stats = sync(wiki, con)
        con.commit()
        size = a.db.stat().st_size
    finally:
        con.close()
    print(f"礼装补充：raw {stats['raw_files']} → 入库 {stats['stored']}；DB {size / 1024 / 1024:.2f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

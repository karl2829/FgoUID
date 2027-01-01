#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""卡池/福袋基础数据审计（只读，不改 DB / 不改模型）。

检查运行时 ``gacha_names`` 与人工补录 ``overrides/gacha_featured.json``：

* 有效 featured = 补录非空则覆盖 DB，否则 DB；
* 限时/未知池 featured 为空；
* 福袋（chargeStone / 福袋 / 命运指定）有效内容为空；
* 补录与 DB 不一致、补录找不到卡池；
* 有效 featured 中出现“同名不同从者”（需人工复核是否误混职阶）；
* 池名里出现某个五星从者名字、但有效 featured 不含该从者（候选复核）。

可用 ``--used FILE`` 传入 ``{gachaId: 抽数}``，把有玩家抽数的池单独标出。
默认只审计 2020 年起的卡池；只读工具，不写数据库。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "fgo.db"
DEFAULT_OVERRIDES = ROOT / "overrides" / "gacha_featured.json"


def _ids(value) -> set[int]:
    if isinstance(value, str):
        try:
            value = json.loads(value or "[]")
        except (TypeError, ValueError):
            return set()
    if not isinstance(value, (list, tuple, set)):
        return set()
    out = set()
    for x in value:
        try:
            out.add(int(x))
        except (TypeError, ValueError):
            continue
    return out


def _load_overrides(path: Path) -> dict[int, set[int]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[int, set[int]] = {}
    for k, v in data.items():
        try:
            gid = int(k)
        except (TypeError, ValueError):
            continue
        ids = _ids(v)
        if ids:
            out[gid] = ids
    return out


def _load_used(path: str | None) -> dict[int, int]:
    if not path:
        return {}
    try:
        raw = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[int, int] = {}
    for k, v in data.items():
        try:
            gid = int(k)
            n = int(v or 0)
        except (TypeError, ValueError):
            continue
        if gid and n > 0:
            out[gid] = n
    return out


def _year(ts) -> int:
    try:
        return _dt.datetime.fromtimestamp(int(ts or 0)).year
    except (TypeError, ValueError, OSError):
        return 0


def _classify(row: dict, eff: set[int], available: set[int]) -> str:
    name = str(row.get("name") or "")
    gtype = str(row.get("gacha_type") or "")
    if gtype == "friendPoint":
        return "friend"
    if gtype == "chargeStone" or "福袋" in name or "命运指定" in name or "Destiny Order" in name:
        return "bag"
    if "剧情召唤" in name or "剧情池" in name:
        return "normal"
    if not eff and any(x in name for x in ("Fate/Grand Order Memories Ⅱ",
                                           "Fate/Grand Order Memories Ⅲ")):
        # Memories Ⅱ/Ⅲ 贩售纪念是有官方原文的“概念礼装推荐召唤”，
        # 没有从者 UP；featured=[] 是设计口径，不是缺数据。
        return "ce_only"
    if not eff and available:
        return "special"
    if not eff:
        return "missing_featured"
    return "limited"


def audit(db: str | Path, overrides_path: str | Path,
          used: dict[int, int], from_year: int = 2020,
          limit: int = 40) -> dict:
    db = Path(db)
    ov = _load_overrides(Path(overrides_path))
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "SELECT id,name,gacha_type,started_at,ended_at,featured,available "
        "FROM gacha_names")]
    names: dict[int, str] = {}
    try:
        for r in con.execute("SELECT id,name_cn,rarity FROM servant_entities"):
            if int(r["rarity"] or 0) >= 5:
                names[int(r["id"])] = str(r["name_cn"] or "")
    except sqlite3.Error:
        try:
            for r in con.execute("SELECT id,name_cn,rarity FROM servants"):
                if int(r["rarity"] or 0) >= 5:
                    names[int(r["id"])] = str(r["name_cn"] or "")
        except sqlite3.Error:
            pass
    con.close()

    known_gids = {int(r["id"]) for r in rows}
    by_name: dict[str, set[int]] = defaultdict(set)
    for sid, nm in names.items():
        if nm:
            by_name[nm].add(int(sid))
    out: dict = {
        "db": str(db),
        "scope_from_year": from_year,
        "rows": len(rows),
        "scope_rows": 0,
        "bags_in_scope": 0,
        "used_pools": len(used),
        "missing_featured": [],
        "ce_only": [],
        "bags_missing_effective": [],
        "used_bags_missing_effective": [],
        "used_missing_featured": [],
        "used_special_no_featured": [],
        "override_diff_nonempty": [],
        "override_fill_empty": [],
        "same_name_collisions": [],
        "name_not_in_effective": [],
        "override_diff": [],
        "override_unknown_db": [],
        "override_gids": len(ov),
        "override_applied": 0,
    }
    for r in rows:
        gid = int(r["id"])
        year = _year(r.get("started_at"))
        if year and year < from_year:
            continue
        out["scope_rows"] += 1
        db_feats = _ids(r.get("featured"))
        available = _ids(r.get("available"))
        eff = ov.get(gid, db_feats)
        if gid in ov:
            out["override_applied"] += 1
            if ov[gid] != db_feats:
                out["override_diff"].append({
                    "gid": gid, "name": r.get("name"),
                    "db_n": len(db_feats), "override_n": len(ov[gid]),
                })
            if not db_feats:
                out["override_fill_empty"].append({
                    "gid": gid, "name": r.get("name"),
                    "override_n": len(ov[gid]),
                })
            if db_feats:
                out["override_diff_nonempty"].append({
                    "gid": gid, "name": r.get("name"),
                    "db_n": len(db_feats), "override_n": len(ov[gid]),
                    "db_ids": sorted(db_feats), "override_ids": sorted(ov[gid]),
                })
        kind = _classify(r, eff, available)
        if kind == "bag":
            out["bags_in_scope"] += 1
            if not eff:
                out["bags_missing_effective"].append({
                    "gid": gid, "name": r.get("name"), "year": year,
                    "gtype": r.get("gacha_type"),
                    "used": int(used.get(gid, 0)),
                })
            if used.get(gid) and not eff:
                out["used_bags_missing_effective"].append({
                    "gid": gid, "name": r.get("name"), "year": year,
                    "draws": int(used.get(gid, 0)),
                })
        elif kind == "missing_featured":
            out["missing_featured"].append({
                "gid": gid, "name": r.get("name"), "year": year,
                "gtype": r.get("gacha_type"),
                "used": int(used.get(gid, 0)),
            })
        elif kind == "ce_only":
            out["ce_only"].append({
                "gid": gid, "name": r.get("name"), "year": year,
                "used": int(used.get(gid, 0)),
            })
        if used.get(gid) and kind == "missing_featured":
            out["used_missing_featured"].append({
                "gid": gid, "name": r.get("name"), "year": year,
                "draws": int(used.get(gid, 0)), "kind": kind,
            })
        if used.get(gid) and kind == "special" and not eff:
            out["used_special_no_featured"].append({
                "gid": gid, "name": r.get("name"), "year": year,
                "draws": int(used.get(gid, 0)), "available_n": len(available),
            })

        if eff:
            eff_by_name = defaultdict(set)
            for sid in eff:
                nm = names.get(int(sid), "")
                if nm:
                    eff_by_name[nm].add(int(sid))
            for nm, sids in eff_by_name.items():
                if len(sids) > 1:
                    out["same_name_collisions"].append({
                        "gid": gid, "name": r.get("name"), "svt_name": nm,
                        "sids": sorted(sids),
                    })
            pname = str(r.get("name") or "")
            eff_names = [names.get(int(sid), "") for sid in eff]
            # 池名出现某从者名，但有效名单里没有任何“同名/更长名”从者时才报；
            # 避免“阿周那〔Alter〕”被“阿周那”误报，或同一从者的复合名单被逐项误报。
            for nm, sids in by_name.items():
                if not nm or len(nm) < 2 or nm not in pname:
                    continue
                if any(nm in en or en in nm for en in eff_names if en):
                    continue
                out["name_not_in_effective"].append({
                    "gid": gid, "name": pname, "svt_name": nm,
                    "svt_ids": sorted(sids), "year": year,
                    "featured_n": len(eff),
                })
    for gid in sorted(set(ov) - known_gids):
        out["override_unknown_db"].append({"gid": gid, "n": len(ov[gid])})
    # 稳定排序，便于报告
    for key in ("missing_featured", "ce_only", "bags_missing_effective",
                "used_bags_missing_effective", "used_missing_featured",
                "used_special_no_featured", "same_name_collisions",
                "name_not_in_effective"):
        out[key].sort(key=lambda x: (x.get("year") or 0, x.get("gid") or 0))
    out["summary"] = {
        k: len(out[k]) for k in (
            "missing_featured", "ce_only", "bags_missing_effective",
            "used_bags_missing_effective", "used_missing_featured",
            "used_special_no_featured", "same_name_collisions",
            "name_not_in_effective", "override_diff",
            "override_diff_nonempty", "override_fill_empty",
            "override_unknown_db")
    }
    out["summary"]["override_gids"] = out["override_gids"]
    out["summary"]["override_applied"] = out["override_applied"]
    out["_limit"] = limit
    return out


def _print_section(title: str, items: list[dict], limit: int) -> None:
    print(f"\n## {title}（{len(items)}）")
    if not items:
        return
    for x in items[:limit]:
        print("  " + json.dumps(x, ensure_ascii=False, sort_keys=True))
    if len(items) > limit:
        print(f"  ... 其余 {len(items) - limit} 条见 JSON")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--overrides", default=str(DEFAULT_OVERRIDES))
    ap.add_argument("--used", default=None,
                    help="JSON {gachaId: 抽数}，或 - 从 stdin 读")
    ap.add_argument("--from-year", type=int, default=2020)
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    used = _load_used(args.used)
    out = audit(args.db, args.overrides, used, args.from_year, args.limit)
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    print(f"DB: {out['db']}  scope: {out['scope_from_year']}+  rows: {out['rows']} "
          f"scope_rows: {out['scope_rows']} bags: {out['bags_in_scope']} "
          f"used: {out['used_pools']} overrides: {out['override_gids']}")
    print("summary:", json.dumps(out["summary"], ensure_ascii=False, sort_keys=True))
    for title, key in (
        ("限时/未知池 featured 为空", "missing_featured"),
        ("概念礼装池（无 UP，featured=[] 属设计口径）", "ce_only"),
        ("福袋有效内容为空（本次范围）", "bags_missing_effective"),
        ("有抽数的福袋内容为空", "used_bags_missing_effective"),
        ("有抽数的非福袋池 featured 为空", "used_missing_featured"),
        ("有抽数的特殊池无 featured（有 available）", "used_special_no_featured"),
        ("补录与 DB featured 不一致（全部）", "override_diff"),
        ("补录填充 DB 空名单", "override_fill_empty"),
        ("补录改写 DB 非空名单", "override_diff_nonempty"),
        ("补录 gid 不在 DB", "override_unknown_db"),
        ("同名不同从者同时出现（复核）", "same_name_collisions"),
        ("池名含从者名但 featured 不含（复核）", "name_not_in_effective"),
    ):
        _print_section(title, out[key], args.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

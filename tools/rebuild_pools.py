#!/usr/bin/env python3
"""一次性迁移：用已存的 meta.sync.hist 重建「按池聚合」的卡池结构。

新版把 pools 改成 {ups, offs, cards{count,up}}，老档案没有这些字段会被隐藏。
重新登录当然能重建，但没必要——历史逐抽记录本来就存在 meta 里，
这里直接算一遍写回档案即可（不需要游戏会话）。

用法：python3 tools/rebuild_pools.py [uid ...]   # 不传则处理全部档案
"""
from __future__ import annotations

import gzip
import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "fgo.db"
FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
USERS = ROOT / "data" / "FGOUID" / "users"


def _gacha() -> dict[int, dict]:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return {int(r["id"]): dict(r) for r in con.execute(
            "SELECT id,name,gacha_type,featured FROM gacha_names")}
    finally:
        con.close()


def _servants() -> dict[int, dict]:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return {int(r["id"]): dict(r) for r in con.execute(
            "SELECT id,name,rarity FROM servants WHERE region='CN'")}
    finally:
        con.close()


def rebuild(model: dict, meta: dict, gtype: dict, svt: dict) -> list[dict]:
    sync = (meta or {}).get("sync") or {}
    hist, nums = sync.get("hist") or {}, sync.get("nums") or {}
    merged: dict[frozenset, dict] = {}
    for gid, rows in hist.items():
        g = gtype.get(int(gid), {})
        if g.get("gacha_type") == "friendPoint":
            continue
        up = set()
        try:
            up = {int(x) for x in json.loads(g.get("featured") or "[]")}
        except Exception:
            pass
        cards: dict[int, dict] = {}
        for r in rows:
            try:
                if int(r[0]) != 1:
                    continue
                sid = int(r[1])
            except (IndexError, TypeError, ValueError):
                continue
            meta_s = svt.get(sid) or {}
            rar = int(meta_s.get("rarity") or 0)
            if rar < 4:
                continue
            slot = cards.setdefault(sid, {
                "face": f"face_{sid}.png", "face_url": FACE.format(sid),
                "name": meta_s.get("name", str(sid)), "rarity": rar,
                "count": 0, "up": sid in up})
            slot["count"] += 1
        ts = [int(r[2]) for r in rows if len(r) > 2 and r[2]]
        name = (g.get("name") or f"早期卡池 #{gid}").replace("\n", " ")
        key = frozenset(up) if up else frozenset({f"#{gid}"})
        ent = merged.get(key)
        if ent is None:
            merged[key] = {"kind": "福袋" if g.get("gacha_type") == "chargeStone" else "限定",
                           "names": [name], "draws": int(nums.get(str(gid)) or 0),
                           "records": len(rows), "up_ids": sorted(up), "cards": cards,
                           "last_ts": max(ts) if ts else 0}
        else:
            ent["draws"] += int(nums.get(str(gid)) or 0)
            ent["records"] += len(rows)
            ent["last_ts"] = max(ent["last_ts"], max(ts) if ts else 0)
            if name not in ent["names"]:
                ent["names"].append(name)
            for sid, slot in cards.items():
                if sid in ent["cards"]:
                    ent["cards"][sid]["count"] += slot["count"]
                else:
                    ent["cards"][sid] = slot

    pools = []
    for ent in merged.values():
        cs = sorted(ent["cards"].values(), key=lambda x: (-x["up"], -x["rarity"], -x["count"]))
        pools.append({
            "kind": ent["kind"], "name": ent["names"][0], "extra_names": ent["names"][1:],
            "no_up": not ent["up_ids"],
            "draws": ent["draws"], "records": ent["records"],
            "five": sum(1 for c in cs if c["rarity"] == 5),
            "four": sum(1 for c in cs if c["rarity"] == 4),
            "ups": [c for c in cs if c["up"]], "offs": [c for c in cs if not c["up"]],
            "faces": cs[:12],
            "time": time.strftime("%m-%d", time.localtime(ent["last_ts"])) if ent["last_ts"] else "—",
            "last_ts": ent["last_ts"],
        })
    pools.sort(key=lambda p: -p["last_ts"])
    return pools[:12]


def main(argv: list[str]) -> int:
    if not USERS.is_dir():
        print(f"✗ 没有档案目录 {USERS}")
        return 1
    gtype, svt = _gacha(), _servants()
    want = set(argv[1:])
    done = 0
    for fp in sorted(USERS.glob("*.json.gz")):
        uid = fp.name.split(".")[0]
        if want and uid not in want:
            continue
        raw = json.loads(gzip.open(fp, "rt", encoding="utf-8").read())
        model, meta = raw.get("model") or {}, raw.get("meta") or {}
        pools = rebuild(model, meta, gtype, svt)
        model["pools"] = pools
        model.pop("pools_stale", None)
        raw["model"] = model
        tmp = fp.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False)
        tmp.replace(fp)
        print(f"  {uid}: {len(pools)} 个卡池")
        done += 1
    print(f"完成 {done} 份档案")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

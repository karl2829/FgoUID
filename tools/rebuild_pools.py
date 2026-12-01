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


def _cno() -> dict[int, int]:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return {int(r[0]): int(r[1]) for r in con.execute("SELECT id, cno FROM servant_cno")}
    finally:
        con.close()


def _pools_by_servant(gtype: dict) -> dict[int, list[tuple[int, int, int]]]:
    """从者 → [(开始, 结束, 卡池id)]，用于反推某次获得来自哪个池。"""
    out: dict[int, list[tuple[int, int, int]]] = {}
    for gid, g in gtype.items():
        try:
            feats = [int(x) for x in json.loads(g.get("featured") or "[]")]
        except Exception:
            continue
        st, ed = int(g.get("started_at") or 0), int(g.get("ended_at") or 0)
        for sid in feats:
            out.setdefault(sid, []).append((st, ed or 2 ** 31, gid))
    return out


def _guess_pool(sid: int, ts: int, by_svt: dict) -> int:
    """找出这次获得最可能来自哪个卡池：先看覆盖该时间的，再退到最近的先前池。"""
    cands = by_svt.get(sid) or []
    if not cands:
        return 0
    if ts:
        hit = [c for c in cands if c[0] <= ts <= c[1]]
        if hit:
            return max(hit, key=lambda c: c[0])[2]
        before = [c for c in cands if c[0] <= ts]
        if before:
            return max(before, key=lambda c: c[0])[2]
    return max(cands, key=lambda c: c[0])[2]


def rebuild_year_pools(model: dict, meta: dict, gtype: dict, cno: dict) -> list[dict]:
    """2026 记录：把当年获得的五星按「来源卡池」分组（同 UP 合并、常驻最后）。"""
    sync = (meta or {}).get("sync") or {}
    hist = sync.get("hist") or {}
    nums = sync.get("nums") or {}
    # 从者 → 卡池：取该从者最后一次出现在哪个池的出货记录里
    sid_pool: dict[int, int] = {}
    for gid, rows in hist.items():
        for r in rows or []:
            try:
                if int(r[0]) != 1:
                    continue
                sid = int(r[1])
                ts = int(r[2]) if len(r) > 2 else 0
            except (IndexError, TypeError, ValueError):
                continue
            if sid not in sid_pool or ts >= sid_pool[sid][0]:
                sid_pool[sid] = (ts, int(gid))

    by_svt = _pools_by_servant(gtype)
    groups: dict[frozenset, dict] = {}
    for g in model.get("grid_year") or []:
        sid = int(g.get("svt_id") or 0)
        ts = int(g.get("ts") or 0)
        gid = sid_pool.get(sid, (0, 0))[1] or _guess_pool(sid, ts, by_svt)
        ginfo = gtype.get(gid) or {}
        ups = set()
        try:
            ups = {int(x) for x in json.loads(ginfo.get("featured") or "[]")}
        except Exception:
            pass
        name = (ginfo.get("name") or "").replace("\n", " ").strip() or (
            f"早期卡池 #{gid}" if gid else "来源未知")
        kind = "福袋" if ginfo.get("gacha_type") == "chargeStone" else (
            "常驻" if ("剧情" in name or "常驻" in name) else "限定")
        key = frozenset(ups) if ups else frozenset({f"#{gid or 'x'}"})
        ent = groups.get(key)
        if ent is None:
            ent = groups[key] = {"name": name, "kind": kind, "draws": 0,
                                 "up_cno": max([cno.get(x, 0) for x in ups] or [0]), "cards": []}
        ent["draws"] += int(nums.get(str(gid)) or 0)
        ent["cards"].append(g)
    out = list(groups.values())
    for e in out:
        e["cards"].sort(key=lambda x: -int(x.get("cno") or 0))
    out.sort(key=lambda e: (e["kind"] == "常驻", -e["up_cno"], e["name"]))
    return out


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
    gtype, svt, cno = _gacha(), _servants(), _cno()
    want = set(argv[1:])
    done = 0
    for fp in sorted(USERS.glob("*.json.gz")):
        uid = fp.name.split(".")[0]
        if want and uid not in want:
            continue
        raw = json.loads(gzip.open(fp, "rt", encoding="utf-8").read())
        model, meta = raw.get("model") or {}, raw.get("meta") or {}
        pools = rebuild(model, meta, gtype, svt)
        model["pools"] = pools if "ups" in (pools[0] if pools else {}) else model.get("pools") or []
        model.pop("pools_stale", None)
        model["year_pools"] = rebuild_year_pools(model, meta, gtype, cno)
        raw["model"] = model
        tmp = fp.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False)
        tmp.replace(fp)
        print(f"  {uid}: {len(pools)} 个卡池，2026 记录 {len(model['year_pools'])} 组")
        done += 1
    print(f"完成 {done} 份档案")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

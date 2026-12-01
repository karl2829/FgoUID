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
sys.path.insert(0, str(ROOT))

try:                                    # 与线上同一套反推逻辑
    from core.account_card import infer_pool
except Exception:                        # 独立运行时兜底
    def infer_pool(sid, ts, windows, featured_map, gacha_num):
        return 0
FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
USERS = ROOT / "data" / "FGOUID" / "users"


def _gacha() -> dict[int, dict]:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return {int(r["id"]): dict(r) for r in con.execute(
            "SELECT id,name,gacha_type,started_at,ended_at,featured FROM gacha_names"
            " WHERE COALESCE(region, 'CN') = 'CN'")}
    finally:
        con.close()


def _cno() -> dict[int, int]:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return {int(r[0]): int(r[1]) for r in con.execute("SELECT id, cno FROM servant_cno")}
    finally:
        con.close()


def _windows(gtype: dict) -> list[tuple[int, int, int]]:
    return [(int(g.get("started_at") or 0), int(g.get("ended_at") or 2 ** 31), gid,
             (g.get("name") or "").replace("\n", " "))
            for gid, g in gtype.items()
            if g.get("started_at") and g.get("gacha_type") != "friendPoint"]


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
    """只有卡池窗口正好覆盖获得时间、且该从者在这个池 UP 里，才算这个池出的。

    找不到就返回 0（归到「常驻 / 其他」），不要瞎猜成某个老限定池。
    """
    cands = by_svt.get(sid) or []
    if not cands or not ts:
        return 0
    hit = [c for c in cands if c[0] <= ts <= c[1]]
    return max(hit, key=lambda c: c[0])[2] if hit else 0


def _feat(gtype: dict) -> dict[int, set[int]]:
    out = {}
    for gid, g in gtype.items():
        try:
            out[gid] = {int(x) for x in json.loads(g.get("featured") or "[]")}
        except Exception:
            out[gid] = set()
    return out


def year_collection(model: dict, gtype: dict, cno: dict, svt: dict) -> tuple[int, int]:
    """(玩家集齐的 2026 新增五星数, 全服 2026 新增五星数)。"""
    year = int(model.get("year") or time.localtime().tm_year)
    start = None
    for gid, g in gtype.items():
        nm = str(g.get("name") or "")
        if not nm.startswith(f"新年{year}"):
            continue
        try:
            ids = [int(x) for x in json.loads(g.get("featured") or "[]")]
        except Exception:
            ids = []
        cands = [cno[s] for s in ids if s in cno]
        if cands:
            start = min(cands)
            break
    if start is None:
        start = 0
    total = sum(1 for sid, m in svt.items()
                if int(m.get("rarity") or 0) == 5 and cno.get(sid, 0) >= start)
    mine = sum(1 for g in model.get("grid") or []
               if int(cno.get(int(g.get("svt_id") or 0), 0)) >= start)
    return mine, total


def rebuild_year_stat(model: dict, gtype: dict, year_mine: int, year_all: int) -> dict:
    pools = model.get("year_pools") or []
    cards = [c for e in pools for c in e.get("cards") or []]
    cnt = {"up": 0, "off": 0, "bag": 0, "self": 0, "unknown": 0}
    for c in cards:
        cnt[c.get("src", "unknown")] = cnt.get(c.get("src", "unknown"), 0) + int(c.get("count") or 1)
    draws = cnt["up"] + cnt["off"]        # 只统计石抽池，福袋另有机制
    return {"total": sum(cnt.values()), "up": cnt["up"], "off": cnt["off"],
            "bag": cnt["bag"], "self": cnt["self"], "unknown": cnt["unknown"],
            "draws": draws, "rate": (cnt["up"] / draws * 100) if draws else 0.0}


def rebuild_year_pools(model: dict, meta: dict, gtype: dict, cno: dict,
                       svt: dict | None = None) -> list[dict]:
    """2026 记录：把当年获得的五星按「来源卡池」分组（同 UP 合并、常驻最后）。"""
    sync = (meta or {}).get("sync") or {}
    hist = sync.get("hist") or {}
    nums = {int(k): int(v or 0) for k, v in (sync.get("nums") or {}).items()}
    # 从者 → [(获得时间, 卡池)]；只有时间对得上才算「这个池出的」
    recs: dict[int, list[tuple[int, int]]] = {}
    for gid, rows in hist.items():
        for r in rows or []:
            try:
                if int(r[0]) != 1:
                    continue
                sid = int(r[1])
                ts = int(r[2]) if len(r) > 2 else 0
            except (IndexError, TypeError, ValueError):
                continue
            if ts:
                recs.setdefault(sid, []).append((ts, int(gid)))

    def _destiny(name: str) -> str | None:
        if "Destiny" not in (name or ""):
            return None
        return "normal7" if "七" in name else ("extra" if "额外" in name else None)

    NORMAL7 = {"saber", "archer", "lancer", "rider", "caster", "assassin", "berserker"}

    release_ts: dict[int, int] = {}
    for _gid, _g in gtype.items():
        _st = int(_g.get("started_at") or 0)
        if not _st:
            continue
        try:
            _feats = [int(x) for x in json.loads(_g.get("featured") or "[]")]
        except Exception:
            continue
        for _s in _feats:
            if _s not in release_ts or _st < release_ts[_s]:
                release_ts[_s] = _st
    grid_first = {int(x.get("svt_id") or 0): int(x.get("ts") or 0)
                  for x in (model.get("grid") or [])}
    grid_total = {int(x.get("svt_id") or 0): int(x.get("count") or 1)
                  for x in (model.get("grid") or [])}

    def all_from_this_year(sid: int) -> bool:
        first = grid_first.get(sid, 0)
        rel = release_ts.get(sid, 0)
        return bool(first and rel and first < rel - 86400)

    _all_ts = sorted(t for lst in recs.values() for t, _g in lst)
    _lo = _all_ts[0] if _all_ts else 0
    _hist_lo = _lo
    _hi = _all_ts[-1] if _all_ts else 0

    def is_non_gacha(ts: int, radius: int = 300) -> bool:
        if not _all_ts or not (_lo <= ts <= _hi):
            return False
        import bisect

        i = bisect.bisect_left(_all_ts, ts - radius)
        return not (i < len(_all_ts) and _all_ts[i] <= ts + radius)

    def match(sid: int, ts: int) -> int:
        """先看逐抽记录（时间对得上），再看「当时开着 + 你抽过 + UP 里有它」。"""
        best, gap = 0, 5
        for rts, gid in recs.get(sid, []):
            d = abs(rts - ts)
            if d <= gap:
                best, gap = gid, d
        if best or not ts:
            return best
        cands = []
        for gid, g in gtype.items():
            st = int(g.get("started_at") or 0)
            if not (st <= ts <= int(g.get("ended_at") or 2 ** 31)):
                continue
            if st < ts - 180 * 86400:      # 长期挂着的池不参与（抽数可能是几年前攒的）
                continue
            if int(nums.get(gid) or 0) <= 0:
                continue
            try:
                feats = [int(x) for x in json.loads(g.get("featured") or "[]")]
            except Exception:
                feats = []
            grp = _destiny(str(g.get("name") or ""))
            if sid in feats:
                cands.append((gid, str(g.get("gacha_type") or ""), len(feats)))
            elif grp:
                cls = str((svt.get(sid) or {}).get("servant_class") or "").lower()
                if (grp == "normal7") == (cls in NORMAL7):
                    cands.append((gid, str(g.get("gacha_type") or ""), 999))
        if not cands:
            fb = []
            for gid, g in gtype.items():
                st = int(g.get("started_at") or 0)
                if not (st <= ts <= int(g.get("ended_at") or 2 ** 31)):
                    continue
                if st < ts - 180 * 86400:
                    continue
                n = int(nums.get(gid) or 0)
                if n > 0 and str(g.get("gacha_type")) != "friendPoint":
                    fb.append((gid, n))
            if not fb:
                return 0
            fb.sort(key=lambda x: -x[1])
            return fb[0][0]
        cands.sort(key=lambda x: (x[1] == "chargeStone", x[2], -int(nums.get(x[0]) or 0)))
        return cands[0][0]

    svt = svt or {}
    windows = _windows(gtype)
    groups: dict[frozenset, dict] = {}
    for g in model.get("grid_year") or []:
        sid = int(g.get("svt_id") or 0)
        ts = int(g.get("ts") or 0)
        if not ts:                       # 老档案只有「MM-DD」，用当年补成完整时间
            try:
                mo, dd = str(g.get("got") or "01-01").split("-")[:2]
                ts = int(time.mktime((int(model.get("year") or time.localtime().tm_year),
                                      int(mo), int(dd), 12, 0, 0, 0, 0, -1)))
            except Exception:
                ts = 0
        g["ts"] = ts                    # 写回，后续工具/渲染都用得上
        if is_non_gacha(ts):
            g["non_gacha"] = True
            gid = 0
        else:
            gid = match(sid, ts)
        try:
            _feats = {int(x) for x in json.loads((gtype.get(gid) or {}).get("featured") or "[]")}
        except Exception:
            _feats = set()
        if g.get("non_gacha"):
            g["src"] = "self"
        elif str((gtype.get(gid) or {}).get("gacha_type") or "") == "chargeStone":
            g["src"] = "bag"
        elif sid in _feats:
            g["src"] = "up"
        else:
            g["src"] = "off" if gid else "unknown"
        ginfo = gtype.get(gid) or {}
        ups = set()
        try:
            ups = {int(x) for x in json.loads(ginfo.get("featured") or "[]")}
        except Exception:
            pass
        if g.get("non_gacha"):
            name = "自选 / 赠送"
        else:
            name = (ginfo.get("name") or "").replace("\n", " ").strip() or (
                f"早期卡池 #{gid}" if gid else "来源未确定")
        kind = "福袋" if ginfo.get("gacha_type") == "chargeStone" else (
            "常驻" if (not gid or "剧情" in name or "常驻" in name) else "限定")
        key = frozenset(ups) if ups else frozenset({f"#{gid or 'x'}"})
        ent = groups.get(key)
        if ent is None:
            ent = groups[key] = {"name": name, "kind": kind, "draws": 0, "known": bool(gid),
                                 "non_gacha": bool(g.get("non_gacha")),
                                 "up_cno": max([cno.get(x, 0) for x in ups] or [0]),
                                 "up_ids": sorted(ups), "cards": []}
        if gid:
            ent["draws"] += int(nums.get(gid) or 0)
        slot = next((c for c in ent["cards"] if c["svt_id"] == sid), None)
        if slot is None:
            # 只有「首次获得就是这次」的条目才用图鉴累计次数；
            # 老档案没有 from 字段，就用时间戳一致性判断（差 2 天内算同一次）
            _src = str(g.get("from") or "")
            _g_row = next((x for x in (model.get("grid") or [])
                           if int(x.get("svt_id") or 0) == sid), None)
            _first_same = bool(_g_row) and abs(int(_g_row.get("ts") or 0) - ts) <= 2 * 86400
            if not _src:
                # 老档案没有来源标记：落在逐抽记录覆盖期内的算 hist（数量=记录条数），
                # 否则看是不是「首次获得就是这次」（gap 内算 coll，用累计次数）
                _src = "hist" if _hist_lo and ts >= _hist_lo else (
                    "coll" if _first_same else "svt")
                g["from"] = _src
            if _src in ("hist", "svt"):
                if all_from_this_year(sid):
                    g["count"] = int(grid_total.get(sid) or 1)
                elif _src == "hist":
                    g["count"] = max(len(recs.get(sid) or []), 1)
                else:
                    g["count"] = 1
            if _src == "coll":
                cnt = int((_g_row or {}).get("count") or g.get("count") or 1)
                g["count"] = cnt
            ent["cards"].append(g)
        else:
            slot["ts"] = max(int(slot.get("ts") or 0), ts)
    out = list(groups.values())
    rank = {"up": 0, "bag": 1, "off": 2, "unknown": 3, "self": 4}
    for e in out:
        e["cards"].sort(key=lambda c: (rank.get(c.get("src"), 9), -int(c.get("cno") or 0)))
    # 人工修正
    try:
        _fix = Path(__file__).resolve().parent.parent / "overrides" / "year_record.json"
        if _fix.is_file():
            _ov = json.loads(_fix.read_text(encoding="utf-8"))
            for _k, _v in _ov.items():
                if not str(_k).isdigit() or not isinstance(_v, dict):
                    continue
                _sid = int(_k)
                for _e in out:
                    _c = next((x for x in _e["cards"] if int(x["svt_id"]) == _sid), None)
                    if _c is None:
                        continue
                    for _f in ("count", "src"):
                        if _f in _v:
                            _c[_f] = _v[_f]
                    if _v.get("ts"):
                        try:
                            _c["ts"] = int(time.mktime(time.strptime(_v["ts"], "%Y-%m-%d %H:%M:%S")))
                            _c["got"] = time.strftime("%m-%d", time.localtime(_c["ts"]))
                        except ValueError:
                            pass
    except Exception:
        pass

    for e in out:
        e["ts"] = max((int(c.get("ts") or 0) for c in e["cards"]), default=0)
    out.sort(key=lambda e: -e["ts"])          # 按获得时间倒序
    return out


def _servants() -> dict[int, dict]:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return {int(r["id"]): dict(r) for r in con.execute(
            "SELECT id,name,rarity,servant_class FROM servants WHERE region='CN'")}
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
            ent["draws"] += int(nums.get(gid) or 0)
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


def recompute_draws(model: dict, meta: dict, gtype: dict) -> None:
    """用 meta 里存的每池抽数重算总抽/石抽/福袋/出货率（不重新登录也能修正历史档案）。"""
    nums = {int(k): int(v or 0) for k, v in
            (((meta or {}).get("sync") or {}).get("nums") or {}).items()}
    totals = {"stone": 0, "chargeStone": 0, "friendPoint": 0, "unknown": 0}
    for gid, n in nums.items():
        t = (gtype.get(gid) or {}).get("gacha_type") or "unknown"
        totals[t] = totals.get(t, 0) + n
    bag = totals["chargeStone"]
    stone = totals["stone"] + totals["unknown"]     # 早期池没名字，按石池计
    model["bag_draws"] = bag
    model["stone_draws"] = stone
    model["draws"] = bag + stone
    import math
    model["bag_times"] = math.ceil(bag / 11.0) if bag else 0
    model["bag_five"] = model["bag_times"]
    pure = max(int(model.get("coll_five") or 0) - model["bag_five"] - 4, 1)
    model["avg"] = stone / pure if pure else 0
    model["rate"] = (pure / stone * 100) if stone else 0.0
    model["ratio"] = model["rate"] / 1.0
    try:                                   # 评级也要跟着重算，否则显示的还是旧结论
        from core.account_card import _rating

        tier, desc, color = _rating(model["ratio"])
        model["tier"], model["tier_desc"], model["tier_color"] = tier, desc, color
    except Exception:
        pass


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
        recompute_draws(model, meta, gtype)
        model["pools"] = pools if "ups" in (pools[0] if pools else {}) else model.get("pools") or []
        model.pop("pools_stale", None)
        model["year_pools"] = rebuild_year_pools(model, meta, gtype, cno, svt)
        ym, ya = year_collection(model, gtype, cno, svt)
        if ya:
            model["year_mine"], model["year_all"] = ym, ya
        model["year_stat"] = rebuild_year_stat(model, gtype,
                                               model.get("year_mine") or 0,
                                               model.get("year_all") or 0)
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

# -*- coding: utf-8 -*-
"""我的最近抽卡记录：只统计有逐抽记录的卡池（精确数据）。

数据来自 ``meta.sync.hist``（每个卡池的逐抽行，见 ``hist_store``）：
- 抽数只数卡行（``giftType=1``），道具行（``giftType=2``，魔力棱镜等）不算；
- 五星从者的「花费抽数」= 距同池上一只五星从者的卡行数；
- 四星从者 / 五星礼装 / 四星礼装只统计、不计算花费；
- 最近明细 = 最近 9 个限定池 + 1 条合并的常驻/剧情池；
- 记录断档 / 池级缺口都显式标记，不把不完整数据当精确结果。
"""
from __future__ import annotations

import time
from collections import Counter

from . import db as _db
from . import hist_store

LIMITED_SLOTS = 9
NORMAL_SLOTS = 1
FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"

KIND_LIMITED = "限定"
KIND_BAG = "福袋"
KIND_NORMAL = "常驻"
KIND_UNKNOWN = "未分类"


def _gacha_table() -> dict[int, dict]:
    out: dict[int, dict] = {}
    try:
        con = _db._conn()
        try:
            for r in con.execute(
                    "SELECT id, name, gacha_type, started_at, ended_at FROM gacha_names"
                    " WHERE COALESCE(region, 'CN') = 'CN'"):
                out[int(r[0])] = {"name": str(r[1] or "").replace("\n", " ").strip(),
                                  "gtype": str(r[2] or ""),
                                  "started_at": int(r[3] or 0),
                                  "ended_at": int(r[4] or 0)}
        finally:
            con.close()
    except Exception:
        return {}
    return out


def _card_tables() -> tuple[dict[int, dict], dict[int, dict]]:
    svt: dict[int, dict] = {}
    ce: dict[int, dict] = {}
    try:
        con = _db._conn()
        try:
            for r in con.execute("SELECT id, name_cn, rarity FROM servant_entities"):
                svt[int(r[0])] = {"name": str(r[1] or ""), "rarity": int(r[2] or 0)}
            for r in con.execute("SELECT id, name, rarity FROM craft_essences"):
                ce[int(r[0])] = {"name": str(r[1] or ""), "rarity": int(r[2] or 0)}
        finally:
            con.close()
    except Exception:
        return {}, {}
    return svt, ce


def _kind(gtype: str, name: str) -> str:
    name = name or ""
    if gtype == "friendPoint":
        return "友情"
    if gtype == "chargeStone" or "福袋" in name:
        return KIND_BAG
    if "剧情" in name or "常驻" in name:
        return KIND_NORMAL
    return KIND_LIMITED


def _cards(rows: list) -> list[dict]:
    """按时间正序取卡行（giftType=1），保留同秒内的原始先后。"""
    out = []
    for idx, r in enumerate(rows or []):
        g, o, t = hist_store._row_key(r)
        if g != 1:
            continue
        out.append({"id": o, "ts": t, "idx": idx})
    out.sort(key=lambda x: (x["ts"], x["idx"]))
    return out


def _resolve(card: dict, svt: dict[int, dict], ce: dict[int, dict]) -> dict | None:
    oid = card["id"]
    if oid in svt:
        info = svt[oid]
        return {"kind": "servant", "id": oid, "name": info["name"],
                "rarity": info["rarity"]}
    if oid in ce:
        info = ce[oid]
        return {"kind": "ce", "id": oid, "name": info["name"],
                "rarity": info["rarity"]}
    return None


def _pool_stats(pid: str, rows: list, num: int, base: dict | None,
                ginfo: dict, svt: dict[int, dict], ce: dict[int, dict],
                coverage_start: int = 0) -> dict:
    """单个卡池的精确统计。"""
    cards = _cards(rows)
    health = hist_store.pool_health(rows, num, base)
    partial = bool(base.get("partial")) if base else bool(health.get("partial"))
    incomplete = not health["complete"]
    if not health["has_base"]:
        # 池子开在记录起点之后却拿不满卡行 → 真缺口；否则只是记录起点晚于开池
        started = int(ginfo.get("started_at") or 0)
        if started and coverage_start and started >= coverage_start - 86400 \
                and num and len(cards) < num:
            incomplete = True
        else:
            incomplete = False
    five: list[dict] = []
    four: list[dict] = []
    ce5: list[dict] = []
    ce4: list[dict] = []
    last_five = -1
    unresolved = 0
    for i, c in enumerate(cards):
        info = _resolve(c, svt, ce)
        if not info:
            unresolved += 1
            continue
        rarity = int(info.get("rarity") or 0)
        if info["kind"] == "servant" and rarity == 5:
            cost = i - last_five
            last_five = i
            five.append({"name": info["name"], "id": info["id"],
                         "face": f"face_{info['id']}.png",
                         "face_url": FACE.format(info["id"]),
                         "cost": cost,
                         "unknown": bool(partial and len(five) == 0)})
        elif info["kind"] == "servant" and rarity == 4:
            four.append({"name": info["name"]})
        elif info["kind"] == "ce" and rarity == 5:
            ce5.append({"name": info["name"]})
        elif info["kind"] == "ce" and rarity == 4:
            ce4.append({"name": info["name"]})

    kind = _kind(ginfo.get("gtype", ""), ginfo.get("name", ""))
    draws = len(cards)
    last_ts = max((c["ts"] for c in cards), default=0)
    return {
        "gid": pid,
        "name": ginfo.get("name") or f"卡池 {pid}",
        "kind": kind,
        "started_at": int(ginfo.get("started_at") or 0),
        "last_ts": last_ts,
        "draws": draws,
        "five": five,
        "four": _tally(four),
        "ce5": _tally(ce5),
        "ce4": _tally(ce4),
        "incomplete": incomplete,
        "missing": int(health["missing"]),
        "partial": partial,
        "unresolved": unresolved,
    }


def _tally(items: list[dict]) -> list[dict]:
    """按名称合并计数，出现多的排前面。"""
    cnt = Counter(x["name"] for x in items)
    order = {}
    for x in items:
        order.setdefault(x["name"], x["name"])
    return [{"name": n, "count": c} for n, c in
            sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))]


def _merge_normal(entries: list[dict]) -> dict | None:
    """把多个常驻/剧情池并成 1 条。"""
    entries = [e for e in entries if e]
    if not entries:
        return None
    five: list[dict] = []
    for e in entries:
        for f in e["five"]:
            f = dict(f)
            f["cost"] = 0
            f["unknown"] = False
            five.append(f)
    five.sort(key=lambda x: -int(x.get("id") or 0))
    return {
        "gid": "normal",
        "name": "常驻 / 剧情召唤",
        "kind": KIND_NORMAL,
        "started_at": min(e["started_at"] for e in entries) or 0,
        "last_ts": max(e["last_ts"] for e in entries),
        "draws": sum(e["draws"] for e in entries),
        "five": five,
        "four": _tally([{"name": x["name"]} for e in entries for x in e["four"]]),
        "ce5": _tally([{"name": x["name"]} for e in entries for x in e["ce5"]]),
        "ce4": _tally([{"name": x["name"]} for e in entries for x in e["ce4"]]),
        "incomplete": any(e["incomplete"] for e in entries),
        "missing": sum(e["missing"] for e in entries),
        "partial": True,
        "unresolved": sum(e["unresolved"] for e in entries),
    }


def build(meta: dict, model: dict | None = None, uid: int | str | None = None,
          now: int | None = None) -> dict:
    """构造最近抽卡记录数据。``meta`` 是 ``userprofile.load_meta`` 的结果。"""
    sync = (meta or {}).get("sync") or {}
    hist = sync.get("hist") or {}
    nums = sync.get("nums") or {}
    bases = sync.get("hist_base") or {}
    gaps = list(sync.get("hist_gaps") or [])
    incomplete = bool(sync.get("hist_incomplete") or gaps)
    gacha = _gacha_table()
    svt, ce = _card_tables()

    # 记录窗口（所有池）：先算，供池级完整性判断「记录起点」用
    starts, ends = [], []
    for rows in hist.values():
        cards = _cards(rows)
        if cards:
            starts.append(cards[0]["ts"])
            ends.append(cards[-1]["ts"])
    start = min(starts) if starts else 0
    end = max(ends) if ends else 0

    pools: list[dict] = []
    for pid, rows in hist.items():
        ginfo = gacha.get(int(pid)) or {}
        stats = _pool_stats(pid, rows, int(nums.get(pid) or 0),
                            bases.get(pid), ginfo, svt, ce, start)
        if stats["kind"] == "友情":
            continue
        pools.append(stats)

    draws = sum(p["draws"] for p in pools)
    five_n = sum(len(p["five"]) for p in pools)
    four_n = sum(x["count"] for p in pools for x in p["four"])
    ce5_n = sum(x["count"] for p in pools for x in p["ce5"])
    ce4_n = sum(x["count"] for p in pools for x in p["ce4"])
    bag_draws = sum(p["draws"] for p in pools if p["kind"] == KIND_BAG)
    bag_five = sum(len(p["five"]) for p in pools if p["kind"] == KIND_BAG)
    stone_draws = draws - bag_draws
    stone_five = five_n - bag_five
    rate = (stone_five / stone_draws * 100) if stone_draws else 0.0
    avg = (stone_draws / stone_five) if stone_five else 0.0

    # 最近明细：9 限定 + 1 常驻
    limited = [p for p in pools if p["kind"] in (KIND_LIMITED, KIND_UNKNOWN)]
    limited.sort(key=lambda p: -int(p["last_ts"] or 0))
    normal = _merge_normal([p for p in pools if p["kind"] == KIND_NORMAL])
    shown_limited = limited[:LIMITED_SLOTS]
    detail = shown_limited + ([normal] if normal else [])
    detail.sort(key=lambda p: -int(p["last_ts"] or 0))
    more = len(limited) - len(shown_limited)

    alltime = _alltime(model)
    return {
        "uid": str(uid or ""),
        "has_hist": bool(hist),
        "incomplete": incomplete,
        "gaps": gaps,
        "coverage": {"start": start, "end": end,
                     "days": max(0, (end - start) // 86400) if start and end else 0},
        "summary": {"pools": len(pools), "draws": draws, "five": five_n,
                    "four": four_n, "ce5": ce5_n, "ce4": ce4_n,
                    "bag_draws": bag_draws, "bag_five": bag_five,
                    "stone_draws": stone_draws, "stone_five": stone_five,
                    "rate": rate, "avg": avg},
        "pools": detail,
        "more_limited": max(0, more),
        "alltime": alltime,
    }


def _alltime(model: dict | None) -> dict:
    """账号累计口径（登录快照），与年记录卡的「总记录」一致。"""
    m = model or {}
    return {
        "draws": int(m.get("draws") or 0),
        "bag_times": int(m.get("bag_times") or 0),
        "five_owned": int(m.get("five_owned") or 0),
        "five_kind": int(m.get("five") or 0),
        "coll_five": int(m.get("coll_five") or 0),
        "rate": float(m.get("rate") or 0),
        "avg": float(m.get("avg") or 0),
        "tier": str(m.get("tier") or ""),
        "year": str(m.get("year") or time.strftime("%Y")),
    }


def text(data: dict) -> str:
    """无图时的文字版。"""
    if not data.get("has_hist"):
        return ("最近抽卡记录\n"
                "暂无逐抽记录：游戏端只保留约 60 天，登录后会开始累积。")
    s = data["summary"]
    cov = data["coverage"]
    head = (f"最近抽卡记录 · 记录内 {s['draws']:,} 抽\n"
            f"记录区间 {_day(cov['start'])} ~ {_day(cov['end'])}"
            f"（{s['pools']} 个卡池）\n"
            f"五星从者 {s['five']} · 四星从者 {s['four']} · "
            f"五星礼装 {s['ce5']} · 四星礼装 {s['ce4']}\n"
            f"记录内出货率 {s['rate']:.2f}% · 平均 {s['avg']:.1f} 抽/五星")
    if data.get("incomplete"):
        head += "\n⚠ 抽卡记录不完整，统计仅供参考"
    lines = [head]
    for p in data["pools"]:
        names = "、".join(
            f"{f['name']}" + (f"（花费 {f['cost']} 抽）"
                             if p["kind"] == KIND_LIMITED and not f.get("unknown")
                             else "")
            for f in p["five"][:3]) or "无五星"
        lines.append(f"· {p['name']}　{p['draws']} 抽　{names}")
    return "\n".join(lines)


def _day(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(int(ts))) if ts else "未知"


# ---------------------------------------------------------------- 年度聚合（落盘）
def year_of(ts: int) -> int:
    """12-30 及之后算下一年（国服新年池/福袋；与时间轴口径一致）。"""
    try:
        lt = time.localtime(int(ts))
    except (TypeError, ValueError, OSError):
        return 0
    return lt.tm_year + 1 if (lt.tm_mon == 12 and lt.tm_mday >= 30) else lt.tm_year


def year_summary(meta: dict, year: int, now: int | None = None) -> dict:
    """把某一年窗口内的逐抽数据聚合成快照（供年记录/来年展示用）。

    窗口 = 上一年 12-30 00:00 ~ 当年 12-30 00:00（本地时区）。
    """
    sync = (meta or {}).get("sync") or {}
    hist = sync.get("hist") or {}
    gaps = sync.get("hist_gaps") or []
    start = int(time.mktime((year - 1, 12, 30, 0, 0, 0, 0, 0, -1)))
    end = int(time.mktime((year, 12, 30, 0, 0, 0, 0, 0, -1)))
    gacha = _gacha_table()
    svt, ce = _card_tables()

    pools = []
    for pid, rows in hist.items():
        cards = [c for c in _cards(rows) if start <= c["ts"] < end]
        if not cards:
            continue
        yr_rows = [[1, c["id"], c["ts"]] for c in cards]
        ginfo = gacha.get(int(pid)) or {}
        stats = _pool_stats(pid, yr_rows, len(yr_rows), None, ginfo, svt, ce)
        if stats["kind"] == "友情":
            continue
        pools.append(stats)
    pools.sort(key=lambda p: -int(p["last_ts"] or 0))

    five_n = sum(len(p["five"]) for p in pools)
    four_n = sum(x["count"] for p in pools for x in p["four"])
    ce5_n = sum(x["count"] for p in pools for x in p["ce5"])
    ce4_n = sum(x["count"] for p in pools for x in p["ce4"])
    up_costs: dict[str, int] = {}
    for p in pools:
        if p["kind"] != KIND_LIMITED:
            continue
        for f in p["five"]:
            up_costs.setdefault(f["name"], int(f.get("cost") or 0))
    complete = not any(g.get("from", 0) < end and g.get("to", 0) > start for g in gaps)
    return {
        "year": int(year),
        "complete": complete,
        "start": start,
        "end": end,
        "draws": sum(p["draws"] for p in pools),
        "five": five_n,
        "four": four_n,
        "ce5": ce5_n,
        "ce4": ce4_n,
        "pools": pools,
        "up_costs": up_costs,
        "at": int(now or time.time()),
    }

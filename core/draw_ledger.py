# -*- coding: utf-8 -*-
"""抽卡明细：逐池列出「有逐抽记录」的抽卡，并标明是否计入统计。

和「最近抽卡记录」共用同一套核实口径：
  - 开池时间已知且覆盖开池首日
  - 该池卡行数 == userGacha.num
  - 池级基线完整
只有同时满足的池才算「已统计」，其余标出原因（早于有效统计起点 / 记录有缺口 …）。
"""
from __future__ import annotations

import time
from datetime import datetime

from . import hist_store
from .recent_record import (_cards, _day_key, _gacha_table, _card_tables,
                            _pool_stats, _verify, KIND_BAG, KIND_LIMITED,
                            KIND_NORMAL, KIND_UNKNOWN)

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


def _period(ginfo: dict) -> str:
    def _fmt(ts) -> str:
        try:
            return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d")
        except (TypeError, ValueError, OSError):
            return ""
    a, b = _fmt(ginfo.get("started_at")), _fmt(ginfo.get("ended_at"))
    if a and b:
        return f"{a} ~ {b}"
    return a or b or "开池时间未知"


def _kind(ginfo: dict) -> str:
    gtype = str(ginfo.get("gtype") or "")
    name = str(ginfo.get("name") or "")
    if gtype == "friendPoint":
        return "友情"
    if gtype == "chargeStone":
        return KIND_BAG
    if "剧情" in name or "常驻" in name:
        return KIND_NORMAL
    if ginfo:
        return KIND_LIMITED
    return KIND_UNKNOWN


def _pool_entries(meta: dict) -> list[dict]:
    sync = (meta or {}).get("sync") or {}
    hist = sync.get("hist") or {}
    nums = sync.get("nums") or {}
    bases = sync.get("hist_base") or {}
    gacha = _gacha_table()
    svt, ce = _card_tables()

    starts = []
    for rows in hist.values():
        cards = _cards(rows)
        if cards:
            starts.append(cards[0]["ts"])
    coverage_start = min(starts) if starts else 0

    entries: list[dict] = []
    for pid, rows in hist.items():
        ginfo = gacha.get(int(pid)) or {}
        # 卡池表没收录的旧 gachaId：出现「经验卡」掉落（giftType=11）基本可判定为友情点召唤
        if not ginfo and any(int(r[0] if isinstance(r, (list, tuple)) else r.get("giftType") or 0) == 11
                             for r in rows):
            ginfo = {"name": f"友情点召唤（未收录 ID {pid}）", "gtype": "friendPoint"}
        num = int(nums.get(pid) or 0)
        kind = _kind(ginfo)
        cards = _cards(rows)
        if not cards:
            continue
        last_ts = max(int(c["ts"] or 0) for c in cards)
        first_ts = min(int(c["ts"] or 0) for c in cards)
        if kind == "友情":
            stats = {"gid": pid, "name": ginfo.get("name") or f"卡池 {pid}",
                     "kind": kind, "draws": len(cards), "num": num,
                     "started_at": int(ginfo.get("started_at") or 0),
                     "incomplete": False, "five": [], "four": [], "ce5": [], "ce4": [],
                     "last_ts": last_ts, "first_ts": first_ts}
            ok, reason = False, "友情池不参与统计"
        else:
            stats = _pool_stats(pid, rows, num, bases.get(pid), ginfo, svt, ce,
                                coverage_start)
            stats["gid"] = pid
            stats["num"] = num
            stats["last_ts"] = last_ts
            stats["first_ts"] = first_ts
            ok, reason = _verify(stats, int(stats.get("draws") or 0), num, coverage_start)
        stats["verified"] = ok
        stats["reason"] = reason
        stats["period"] = _period(ginfo)
        entries.append(stats)

    # 有效统计起点 = 最早一个已核实（且非友情）的池的开池日
    ok_starts = [int(e["started_at"] or 0) for e in entries
                 if e["verified"] and e["kind"] != "友情" and e.get("started_at")]
    eff_start = min(ok_starts) if ok_starts else 0

    for e in entries:
        if e["verified"]:
            e["counted"] = True
            e["reason"] = ""
            continue
        e["counted"] = False
        started = int(e.get("started_at") or 0)
        if e["kind"] == "友情":
            e["reason"] = "友情池不参与统计"
        elif not eff_start:
            e["reason"] = "暂无有效统计起点"
        elif not started:
            e["reason"] = "开池时间未知"
        elif _day_key(started) < _day_key(eff_start):
            e["reason"] = "早于有效统计起点"
        else:
            e["reason"] = e["reason"] or "记录不完整"
    return entries


def build(meta: dict, limit: int = DEFAULT_LIMIT, uid: int | str | None = None) -> dict:
    limit = max(1, min(int(limit or DEFAULT_LIMIT), MAX_LIMIT))
    entries = _pool_entries(meta)
    entries.sort(key=lambda e: -int(e.get("last_ts") or 0))
    total = len(entries)
    pools = []
    for e in entries[:limit]:
        cards = int(e.get("draws") or 0)
        num = int(e.get("num") or 0)
        pools.append({
            "gid": e["gid"],
            "name": e.get("name") or f"卡池 {e['gid']}",
            "kind": e.get("kind") or KIND_UNKNOWN,
            "period": e.get("period") or "开池时间未知",
            "draws": num,
            "recorded": cards,
            "date": _fmt_md(e.get("last_ts")),
            "counted": bool(e.get("counted")),
            "reason": e.get("reason") or "",
        })
    ok_n = sum(1 for p in pools if p["counted"])
    return {
        "uid": str(uid or ""),
        "pools": pools,
        "total": total,
        "shown": len(pools),
        "limit": limit,
        "counted": ok_n,
        "uncounted": len(pools) - ok_n,
    }


def _fmt_md(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts)).strftime("%m-%d")
    except (TypeError, ValueError, OSError):
        return "未知"


def text(data: dict) -> str:
    if not data.get("total"):
        return "暂无逐抽记录（游戏端只保留最近约 60 天）。"
    lines = [f"抽卡明细（显示最近 {data['shown']} / 共 {data['total']} 个有明细的卡池）",
             f"已统计 {data['counted']} · 未统计 {data['uncounted']}"]
    for p in data.get("pools") or []:
        mark = "已统计" if p["counted"] else f"未统计·{p['reason']}"
        lines.append(f"{p['date']}  {p['name']}  {p['draws']}抽  [{mark}]")
    return "\n".join(lines)

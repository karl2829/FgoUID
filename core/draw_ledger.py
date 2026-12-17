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
from .recent_record import (_cards, _day_key, gacha_table_for, _card_tables,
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
    if b:
        try:
            if int(ginfo.get("ended_at") or 0) > time.time() + 5 * 365 * 86400:
                b = "长期"
        except (TypeError, ValueError):
            pass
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


def _approx_ts(gid: int, gacha: dict) -> int:
    """未知开池时间的 gachaId：用同号段（前 4 位）的相邻已知池近似排序。

    国服 id 是「号段 + 序号」（如 5003xxx 是 2026 年、5000xxxx 是早期），
    直接比数值会把 50000251 排到 5003761 后面；按号段/序号比较才符合时间顺序。
    忽略 2030 年这类占位/异常时间。
    """
    def _parts(x: int) -> tuple[int, int]:
        t = str(int(x))
        return (int(t[:4]), int(t[4:] or 0)) if len(t) > 4 else (int(t), 0)

    pref, seq = _parts(gid)
    best = 0
    limit = int(time.time()) + 30 * 86400
    for gid2, info in gacha.items():
        try:
            p2, s2 = _parts(int(gid2))
            ts = int(info.get("started_at") or 0)
            if p2 == pref and s2 <= seq and 0 < ts <= limit:
                best = max(best, ts)
        except (TypeError, ValueError):
            continue
    return best


def _pool_entries(meta: dict, model: dict | None = None) -> list[dict]:
    sync = (meta or {}).get("sync") or {}
    hist = sync.get("hist") or {}
    nums = sync.get("nums") or {}
    bases = sync.get("hist_base") or {}
    gacha = gacha_table_for(meta)
    svt, ce = _card_tables()

    # 先筛掉友情点池：不展示、不统计，也不让它影响付费池的记录起点
    picked: list[tuple] = []
    starts = []
    for pid, rows in hist.items():
        ginfo = gacha.get(int(pid)) or {}
        # 卡池表没收录的旧 gachaId：出现经验卡掉落（giftType=11）基本可判定为友情点召唤
        if not ginfo and any(int(r[0] if isinstance(r, (list, tuple)) else r.get("giftType") or 0) == 11
                             for r in rows):
            ginfo = {"name": f"友情点召唤（未收录 ID {pid}）", "gtype": "friendPoint"}
        if str(ginfo.get("gtype") or "") == "friendPoint":
            continue
        cards = _cards(rows)
        if not cards:
            continue
        starts.append(cards[0]["ts"])
        picked.append((pid, rows, ginfo, int(nums.get(pid) or 0), len(cards),
                       max(int(c["ts"] or 0) for c in cards),
                       min(int(c["ts"] or 0) for c in cards)))
    coverage_start = min(starts) if starts else 0

    entries: list[dict] = []
    for pid, rows, ginfo, num, ncards, last_ts, first_ts in picked:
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
        stats["has_hist"] = True
        stats["date_ts"] = last_ts
        entries.append(stats)

    # userGacha 里有抽数、但没留下逐抽记录的池：也展示，标「无逐抽记录」
    hist_ids = {str(pid) for pid in hist}
    for gid, n in (nums or {}).items():
        try:
            num = int(n or 0)
            pid = str(gid)
        except (TypeError, ValueError):
            continue
        if num <= 0 or pid in hist_ids:
            continue
        ginfo = gacha.get(int(gid)) or {}
        if str(ginfo.get("gtype") or "") == "friendPoint":
            continue
        kind = _kind(ginfo) if ginfo else KIND_UNKNOWN
        real_started = int(ginfo.get("started_at") or 0)
        started = real_started or _approx_ts(int(gid), gacha)
        entries.append({
            "gid": pid, "name": ginfo.get("name") or f"未收录卡池 #{pid}",
            "kind": kind, "draws": 0, "num": num, "started_at": started,
            "period": _period(ginfo), "last_ts": started, "date_ts": real_started,
            "first_ts": 0,
            "verified": False, "counted": False, "reason": "无逐抽记录",
            "incomplete": True, "has_hist": False,
        })

    # fgo导入 的旧汇总档可能没有 meta.sync（新导入会写入 nums，但仍无逐抽记录）。
    # 没有逐抽记录可核实：用导入时落盘的年度池抽数补出明细行，全部标未统计·无逐抽记录。
    # 这是 fgo抽卡明细 的兼容展示，不把导入数据当作已核实统计。
    if not entries and str((meta or {}).get("source") or "") == "import" and model:
        rows = (model or {}).get("year_pool_draws") or []
        if not rows:
            rows = [{"gid": p.get("gid"), "name": p.get("name"),
                     "kind": p.get("kind"), "draws": p.get("draws"),
                     "ts": p.get("ts")}
                    for p in (model or {}).get("year_pools") or []
                    if int(p.get("gid") or 0) > 0 and int(p.get("draws") or 0) > 0]
        seen: set[int] = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            try:
                pid = int(row.get("gid") or 0)
                num = int(row.get("draws") or 0)
                ts = int(row.get("ts") or 0)
            except (TypeError, ValueError):
                continue
            if pid <= 0 or num <= 0 or pid in seen:
                continue
            seen.add(pid)
            ginfo = gacha.get(pid) or {}
            if str(ginfo.get("gtype") or "") == "friendPoint":
                continue
            kind = str(row.get("kind") or "") or (_kind(ginfo) if ginfo else KIND_UNKNOWN)
            entries.append({
                "gid": str(pid),
                "name": str(row.get("name") or ginfo.get("name") or f"未收录卡池 #{pid}"),
                "kind": kind,
                "draws": 0, "num": num,
                "started_at": int(ginfo.get("started_at") or ts),
                "period": _period(ginfo),
                "last_ts": ts,
                "date_ts": int(ginfo.get("started_at") or ts),
                "first_ts": 0,
                "verified": False, "counted": False,
                "reason": "无逐抽记录",
                "incomplete": True, "has_hist": False,
            })

    # 有效统计起点 = 最早一个已核实池的开池日
    ok_starts = [int(e["started_at"] or 0) for e in entries
                 if e["verified"] and e.get("started_at")]
    eff_start = min(ok_starts) if ok_starts else 0

    for e in entries:
        if not e.get("has_hist", True):
            e["counted"] = False
            e["reason"] = e.get("reason") or "无逐抽记录"
            continue
        if e["verified"]:
            e["counted"] = True
            e["reason"] = ""
            continue
        e["counted"] = False
        started = int(e.get("started_at") or 0)
        if not eff_start:
            e["reason"] = "暂无有效统计起点"
        elif not started:
            e["reason"] = "开池时间未知"
        elif _day_key(started) < _day_key(eff_start):
            e["reason"] = "早于有效统计起点"
        else:
            e["reason"] = e["reason"] or "记录不完整"
    return entries


def build(meta: dict, limit: int = DEFAULT_LIMIT, uid: int | str | None = None,
          model: dict | None = None) -> dict:
    limit = max(1, min(int(limit or DEFAULT_LIMIT), MAX_LIMIT))
    entries = _pool_entries(meta, model)
    entries.sort(key=lambda e: (int(e.get("last_ts") or 0), int(e.get("gid") or 0)),
                 reverse=True)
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
            "has_hist": bool(e.get("has_hist", True)),
            "date": _fmt_md(e.get("date_ts")),
            "counted": bool(e.get("counted")),
            "reason": e.get("reason") or "",
        })
    ok_n = sum(1 for p in pools if p["counted"])
    master: dict = {}
    ver_draws = gap_draws = 0
    try:
        from .recent_record import build as _recent_build

        rec = _recent_build(meta, model or {}, uid)
        master = rec.get("master") or {}
        sm = rec.get("summary") or {}
        ver_draws = int(sm.get("draws") or 0)
        gap_draws = int(sm.get("gap_draws") or 0)
    except Exception:
        pass
    return {
        "uid": str(uid or ""),
        "pools": pools,
        "total": total,
        "shown": len(pools),
        "limit": limit,
        "counted": ok_n,
        "uncounted": len(pools) - ok_n,
        "master": master,
        "verified_draws": ver_draws,
        "gap_draws": gap_draws,
    }


def _fmt_md(ts) -> str:
    try:
        if not int(ts or 0):
            return "未知"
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

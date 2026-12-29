# -*- coding: utf-8 -*-
"""从图鉴累计 / 年度快照 / 获得时间反推缺失五星（只用于官方单池上限场景）。

官方 ``gachadrawhistory`` 超过约 500 条后只返回最近一段；已经丢失的逐抽
无法凭空补出。但五星有 ``userSvtCollection.totalGetNum`` 和上一年度快照，
可以算出本年度实际新增数量；再减去所有已保存逐抽里的数量，剩下的就是
「本年度获得、但逐抽里没有」的五星。只有其获得时间正好落在某个被官方
截断卡池的缺失时间段内，且候选池唯一时，才归属到该池并标记为「推定」。
"""
from __future__ import annotations

from collections import Counter

from . import game_year, hist_store


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _infer_ts(usv_row: dict | None, coll_row: dict | None) -> int:
    for row in (usv_row or {}, coll_row or {}):
        for key in ("updatedAt", "createdAt"):
            ts = _int(row.get(key))
            if ts:
                return ts
    return 0


def annotate(meta: dict, stats_list: list[dict],
             svt: dict[int, dict]) -> None:
    """给 ``stats_list`` 里被官方上限截断的卡池补上 ``inferred_five``（原地修改）。

    ``stats_list`` 的每一项需有 gid / num / draws / first_ts / started_at /
    cap_hit；结果只在有明确年度快照、候选池唯一、时间落在缺失窗口内时产生。
    不修改任何抽数 / 出货率 / 已知五星列表，也不补非五星。
    """
    if not meta or not stats_list:
        return
    sync = (meta or {}).get("sync") or {}
    hist = sync.get("hist") or {}
    coll = meta.get("coll_raw") or {}
    snaps = meta.get("snapshots") or {}
    usv = meta.get("usv_raw") or {}
    raw_by_gid: dict[str, dict] = {}
    for r in sync.get("gacha_raw") or []:
        if isinstance(r, dict):
            gid = str(r.get("gachaId") or "")
            if gid:
                raw_by_gid[gid] = r

    try:
        starts = game_year.newyear_starts()
    except Exception:
        starts = {}

    windows: list[dict] = []
    for st in stats_list:
        if not st.get("cap_hit"):
            continue
        gid = str(st.get("gid") or "")
        start = _int((raw_by_gid.get(gid) or {}).get("createdAt")) \
            or _int(st.get("started_at"))
        end = _int(st.get("first_ts"))
        if not start or not end or start > end:
            continue
        year = game_year.year_of(end, starts)
        if not year:
            continue
        windows.append({"st": st, "start": start, "end": end, "year": year,
                        "missing": _int(st.get("cap_missing"))})
    if not windows:
        return

    known_by_year: dict[int, Counter] = {}
    for w in windows:
        year = w["year"]
        prior = snaps.get(str(year - 1))
        if not isinstance(prior, dict):
            continue
        if year not in known_by_year:
            try:
                lo, hi = game_year.year_bounds(year, starts)
            except Exception:
                continue
            cnt: Counter = Counter()
            for rows in hist.values():
                for row in rows or []:
                    g, o, t = hist_store._row_key(row)
                    if g == 1 and lo <= t < hi:
                        cnt[o] += 1
            known_by_year[year] = cnt
        known = known_by_year.get(year)
        if known is None:
            continue
        same_year = [x for x in windows if x["year"] == year]
        for sid, info in (svt or {}).items():
            if _int((info or {}).get("rarity")) != 5:
                continue
            row = coll.get(str(sid)) or {}
            cur = max(_int(row.get("totalGetNum")), _int(row.get("getNum")))
            base = _int(prior.get(str(sid)))
            gained = cur - base - int(known.get(sid, 0))
            if gained <= 0:
                continue
            ts = _infer_ts(usv.get(str(sid)) or {}, row)
            if not ts:
                continue
            matches = [x for x in same_year
                       if x["start"] <= ts <= x["end"]
                       and gained <= max(x["missing"], 0)]
            if len(matches) != 1:
                continue
            match = matches[0]
            target = match["st"]
            out = target.setdefault("inferred_five", [])
            if any(int(x.get("id") or 0) == int(sid) for x in out):
                continue
            out.append({
                "id": int(sid),
                "name": str((info or {}).get("name") or f"从者 {sid}"),
                "count": int(gained),
                "ts": int(ts),
                "source": "snapshot_delta",
                "confidence": "high" if gained == 1 else "medium",
            })

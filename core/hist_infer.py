# -*- coding: utf-8 -*-
"""从图鉴累计 / 年度快照 / 获得时间反推缺失五星（只用于官方单池上限场景）。

官方 ``gachadrawhistory`` 超过约 500 条后只返回最近一段；已经丢失的逐抽
无法凭空补出。但五星有 ``userSvtCollection.totalGetNum`` 和上一年度快照，
可以算出本年度实际新增数量；再减去所有已保存逐抽里的数量，剩下的就是
「本年度获得、但逐抽里没有」的五星。获得时间落在某个被官方截断卡池的
缺失时间段内且候选池唯一时，归属到该池并标记为「记录缺失」。没有可用
时间时，仅在同一游戏年度只有唯一一个被截断卡池的画面下按中等置信度归属。
"""
from __future__ import annotations

from collections import Counter

from . import game_year, hist_store


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _infer_times(usv_row: dict | None, coll_row: dict | None) -> list[int]:
    """所有可能用于定位获得时间的字段（去重，保留顺序）。

    ``userSvt.updatedAt`` 可能是后来重复获得的时间，``createdAt`` /
    ``collection.createdAt`` 才是首次获得时间；不能用单个字段代表全部。
    """
    out: list[int] = []
    for row in (usv_row or {}, coll_row or {}):
        for key in ("updatedAt", "createdAt"):
            ts = _int(row.get(key))
            if ts and ts not in out:
                out.append(ts)
    return out


def annotate(meta: dict, stats_list: list[dict],
             svt: dict[int, dict], model: dict | None = None) -> None:
    """给 ``stats_list`` 里被官方上限截断的卡池补上 ``inferred_five``（原地修改）。

    ``stats_list`` 的每一项需有 gid / num / draws / first_ts / started_at /
    cap_hit；结果只在有明确年度快照、候选池唯一、时间落在缺失窗口内时产生。
    旧五星没有窗口内时间时，需 ``model.grid_year`` 明确把所有缺口记在该池且
    同年度只有一个截断池，才按中等置信度归入。不修改任何抽数 / 出货率 /
    已知五星列表，也不补非五星。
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
            times = _infer_times(usv.get(str(sid)) or {}, row)
            matches: list[dict] = []
            matched_ts = 0
            for x in same_year:
                if gained > max(x["missing"], 0):
                    continue
                inside = [t for t in times if x["start"] <= t <= x["end"]]
                if inside:
                    matches.append(x)
                    if not matched_ts:
                        matched_ts = inside[0]
            confidence = "high" if gained == 1 else "medium"
            if not matches and len(same_year) == 1:
                # 旧五星只有历史旧时间（重复抽到不会可靠更新），无法直接定位；
                # 仅在年度记录 grid_year 明确把这些缺口算在该池、且本年度只有
                # 这一个截断池时，按中等置信度归入缺失窗口。
                x = same_year[0]
                gid = str(x["st"].get("gid") or "")
                attributed = False
                for g in (model or {}).get("grid_year") or []:
                    if not isinstance(g, dict):
                        continue
                    try:
                        same_sid = int(g.get("svt_id") or 0) == int(sid)
                        same_pool = str(g.get("pool_id") or "") == gid
                        enough = int(g.get("count") or 0) >= gained + int(known.get(sid, 0))
                    except (TypeError, ValueError):
                        continue
                    if same_sid and same_pool and enough:
                        attributed = True
                        break
                if attributed and gained <= max(x["missing"], 0):
                    matches = [x]
                    matched_ts = x["end"]
                    confidence = "medium"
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
                "ts": int(matched_ts),
                "source": "snapshot_delta",
                "confidence": confidence,
            })

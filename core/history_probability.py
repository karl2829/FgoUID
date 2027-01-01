"""历史卡池归属的概率重建原型。

固定输入：
* 从者当前五星副本数和首次获得时间；
* 卡池非友情点抽数、开放窗口、每个从者的单抽概率。

输出：给定每个从者副本数时，各池的期望副本数与整数分配，不引入年度配额。
目标不是把副本「尽量塞进抽数最大的池」，而是让池内总数接近抽数 × 概率的
期望，并把首次副本限制在首次获得时开放的来源上。
"""
from __future__ import annotations

import math
from collections import defaultdict


def _weights_for(event: dict, sid: int) -> float:
    try:
        rate = float((event.get("rates") or {}).get(sid) or 0.0)
    except (TypeError, ValueError):
        rate = 0.0
    draws = int(event.get("draws") or 0)
    if draws <= 0 or rate <= 0.0:
        return 0.0
    return draws * rate


def _normalized(weights: dict[int, float], total: int) -> dict[int, float]:
    if total <= 0 or not weights:
        return {}
    wsum = sum(weights.values())
    if wsum <= 0:
        return {}
    return {gid: total * w / wsum for gid, w in weights.items()}


def infer_allocations(copies: dict[int, dict], events: list[dict]) -> dict:
    """按固定事实推断卡池副本数。

    ``copies``: ``{sid: {"count": n, "first_ts": ts}}``。
    ``events``: 每个元素至少包含 ``gid``、``draws``、``start``、``end``、
    ``rates``；``rates[sid]`` 是该池单抽出该从者的概率（UP/歪/常驻已折算）。

    返回 ``allocations``（``(sid, gid) -> int``）、``expected``（浮点期望）、
    ``unresolved_first``（首次获得日没有可验证开放池）和
    ``allocation_repairs``（整数化/首获约束修正次数）。
    """
    events = [e for e in (events or []) if int(e.get("draws") or 0) > 0]
    expected: dict[tuple[int, int], float] = {}
    first_candidates: dict[int, list[int]] = {}
    unresolved_first: list[int] = []

    for sid, row in sorted((copies or {}).items(), key=lambda kv: int(kv[0])):
        sid = int(sid)
        try:
            count = int((row or {}).get("count") or 0)
            first_ts = int((row or {}).get("first_ts") or 0)
        except (TypeError, ValueError):
            continue
        if count <= 0:
            continue
        eligible = []
        active = []
        for e in events:
            w = _weights_for(e, sid)
            if w <= 0:
                continue
            start = int(e.get("start") or 0)
            end = int(e.get("end") or 0)
            # 副本不能早于首次获得时间；未知结束时间视为持续开放。
            if first_ts and end and end < first_ts:
                continue
            gid = int(e["gid"])
            eligible.append((gid, w, e))
            if first_ts and start <= first_ts and (not end or first_ts <= end):
                active.append((gid, w, e))
        if not eligible:
            unresolved_first.append(sid)
            continue
        if first_ts:
            if active:
                first_candidates[sid] = [gid for gid, _, _ in active]
                fw = {gid: w for gid, w, _ in active}
                lw = {gid: w for gid, w, _ in eligible}
                for gid, value in _normalized(fw, 1).items():
                    expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value
                if count > 1:
                    for gid, value in _normalized(lw, count - 1).items():
                        expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value
            else:
                unresolved_first.append(sid)
                lw = {gid: w for gid, w, _ in eligible}
                for gid, value in _normalized(lw, count).items():
                    expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value
        else:
            lw = {gid: w for gid, w, _ in eligible}
            for gid, value in _normalized(lw, count).items():
                expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value

    # 整数化：先取 floor，再按期望列总量分配剩余 1。列上限是期望列总量的
    # 向上取整，避免多个单副本从者同时把同一个大池顶满。
    allocations: dict[tuple[int, int], int] = {}
    fractions: dict[tuple[int, int], float] = {}
    row_need: dict[int, int] = defaultdict(int)
    col_expected: dict[int, float] = defaultdict(float)
    col_floor: dict[int, int] = defaultdict(int)
    for (sid, gid), value in expected.items():
        base = int(math.floor(value + 1e-12))
        allocations[(sid, gid)] = base
        frac = max(0.0, value - base)
        if frac > 1e-12:
            fractions[(sid, gid)] = frac
        col_expected[gid] += value
        col_floor[gid] += base
    for sid, row in (copies or {}).items():
        try:
            n = int((row or {}).get("count") or 0)
        except (TypeError, ValueError):
            continue
        if n > 0:
            row_need[int(sid)] = n - sum(
                v for (s, _), v in allocations.items() if s == int(sid))
    col_cap = {gid: max(0, int(math.ceil(col_expected.get(gid, 0.0) - 1e-9))
                        - col_floor.get(gid, 0))
               for gid in col_expected}
    event_draws = {int(e["gid"]): int(e.get("draws") or 0) for e in events}
    repairs = 0
    for sid in sorted(row_need, key=lambda s: (-row_need[s], s)):
        for _ in range(max(0, row_need.get(sid, 0))):
            opts = [(frac, gid) for (s, gid), frac in fractions.items()
                    if s == sid and frac > 0 and col_cap.get(gid, 0) > 0]
            if not opts:
                # 极端情况下列上限不足，仍必须满足行和；选剩余分数最大的格。
                opts = [(frac, gid) for (s, gid), frac in fractions.items()
                        if s == sid and frac > 0]
                if not opts:
                    continue
                repairs += 1
            frac, gid = max(opts, key=lambda x: (x[0], -x[1]))
            used = sum(v for (s, g), v in allocations.items() if g == gid)
            if used >= event_draws.get(gid, 1 << 30):
                continue
            allocations[(sid, gid)] = allocations.get((sid, gid), 0) + 1
            col_cap[gid] = max(0, col_cap.get(gid, 0) - 1)
    # 首次获得约束：每个有开放池的从者必须至少有一张落在首次窗口内。
    for sid, active_ids in first_candidates.items():
        if any(allocations.get((sid, gid), 0) > 0 for gid in active_ids):
            continue
        donors = [(gid, allocations.get((sid, gid), 0))
                  for gid in {g for (s, g) in allocations if s == sid}
                  if allocations.get((sid, gid), 0) > 0]
        if not donors:
            continue
        # 从非首次窗口的副本里移一张到开启窗口，优先移出期望分数最低的池。
        donor_gid, _ = min(donors, key=lambda x: (
            expected.get((sid, x[0]), 0.0), x[0]))
        target_gid = max(active_ids, key=lambda g: (
            _weights_for(next(e for e in events if int(e["gid"]) == g), sid),
            -g))
        allocations[(sid, donor_gid)] -= 1
        allocations[(sid, target_gid)] = allocations.get((sid, target_gid), 0) + 1
        repairs += 1

    allocations = {k: v for k, v in allocations.items() if v > 0}
    return {
        "allocations": allocations,
        "expected": expected,
        "unresolved_first": sorted(set(unresolved_first)),
        "allocation_repairs": repairs,
    }

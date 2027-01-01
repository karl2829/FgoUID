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


class _Flow:
    """小型整数流，用于把期望矩阵按行/列容量做受控整数化。"""

    def __init__(self) -> None:
        self.g: list[list[list[int]]] = []

    def node(self) -> int:
        self.g.append([])
        return len(self.g) - 1

    def edge(self, u: int, v: int, cap: int) -> list[int]:
        a = [v, len(self.g[v]), int(cap), 0]
        b = [u, len(self.g[u]), 0, 0]
        self.g[u].append(a)
        self.g[v].append(b)
        return a

    def maxflow(self, s: int, t: int) -> int:
        flow = 0
        while True:
            level = [-1] * len(self.g)
            level[s] = 0
            q = [s]
            for u in q:
                for e in self.g[u]:
                    if e[2] > 0 and level[e[0]] < 0:
                        level[e[0]] = level[u] + 1
                        q.append(e[0])
            if level[t] < 0:
                return flow
            it = [0] * len(self.g)

            def dfs(u: int, f: int) -> int:
                if u == t:
                    return f
                while it[u] < len(self.g[u]):
                    e = self.g[u][it[u]]
                    if e[2] > 0 and level[e[0]] == level[u] + 1:
                        got = dfs(e[0], min(f, e[2]))
                        if got:
                            e[2] -= got
                            rev = self.g[e[0]][e[1]]
                            rev[2] += got
                            # 记录净流量；反向边被走时要冲减正向边的净流量。
                            e[3] += got
                            rev[3] -= got
                            return got
                    it[u] += 1
                return 0

            while True:
                got = dfs(s, 1 << 30)
                if not got:
                    break
                flow += got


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


def infer_allocations(copies: dict[int, dict], events: list[dict],
                      required: list[dict] | None = None,
                      extra_weight=None) -> dict:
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
        # 5 宝满宝；超过 5 张的副本是“超出满宝”的额外副本，可给不同先验。
        normal_count = min(count, 5)
        excess = max(0, count - 5)
        eligible = []
        active = []
        extra_eligible = []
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
            ew = w
            if extra_weight is not None:
                try:
                    ew = w * max(0.0, float(extra_weight(e, sid)))
                except Exception:
                    ew = w
            if ew > 0:
                extra_eligible.append((gid, ew, e))
            if first_ts and start <= first_ts and (not end or first_ts <= end):
                active.append((gid, w, e))
        if not eligible:
            unresolved_first.append(sid)
            continue
        lw = {gid: w for gid, w, _ in eligible}
        xw = {gid: w for gid, w, _ in extra_eligible}
        if first_ts:
            if active:
                first_candidates[sid] = [gid for gid, _, _ in active]
                fw = {gid: w for gid, w, _ in active}
                for gid, value in _normalized(fw, 1).items():
                    expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value
                if normal_count > 1:
                    for gid, value in _normalized(lw, normal_count - 1).items():
                        expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value
                if excess:
                    for gid, value in _normalized(xw, excess).items():
                        expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value
            else:
                unresolved_first.append(sid)
                for gid, value in _normalized(lw, normal_count).items():
                    expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value
                if excess:
                    for gid, value in _normalized(xw, excess).items():
                        expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value
        else:
            for gid, value in _normalized(lw, normal_count).items():
                expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value
            if excess:
                for gid, value in _normalized(xw, excess).items():
                    expected[(sid, gid)] = expected.get((sid, gid), 0.0) + value

    # 整数化：floor 后用最大流补齐行小数部分。列容量为期望列总量向上取整，
    # 同时不允许超过该池实际抽数（避免小池被塞入不可能数量的五星）。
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
    event_caps = {int(e["gid"]): int(e.get("max_cards") or e.get("draws") or 0)
                  for e in events}
    event_draws = {int(e["gid"]): int(e.get("draws") or 0)
                   for e in events}
    # floor 后若某池已经超过实际抽数，先移除期望最低的格；这些副本进入行缺口，
    # 随后由最大流/余量修正重新分配。
    used = defaultdict(int)
    for (sid, gid), n in allocations.items():
        used[gid] += n
    capacity_repairs = 0
    for gid in sorted(used):
        limit = event_caps.get(gid, 1 << 30)
        while used[gid] > limit:
            cells = [((sid, g), n) for (sid, g), n in allocations.items()
                     if g == gid and n > 0]
            if not cells:
                break
            # 保护首次窗口内从者的最后一张：优先从其他格裁掉。
            def _critical(kv) -> int:
                sid, g = kv[0]
                if sid not in first_candidates or g not in first_candidates[sid]:
                    return 0
                active_total = sum(allocations.get((sid, a), 0)
                                   for a in first_candidates[sid])
                return 1 if active_total <= 1 else 0

            key, _ = min(cells, key=lambda kv: (
                _critical(kv), expected.get(kv[0], 0.0) / max(1, kv[1]),
                kv[0][1], kv[0][0]))
            allocations[key] -= 1
            used[gid] -= 1
            capacity_repairs += 1
    for sid, row in (copies or {}).items():
        try:
            n = int((row or {}).get("count") or 0)
        except (TypeError, ValueError):
            continue
        if n > 0:
            row_need[int(sid)] = n - sum(
                v for (s, _), v in allocations.items() if s == int(sid))
    col_cap = {}
    for gid in col_expected:
        cap = min(int(math.ceil(col_expected.get(gid, 0.0) - 1e-9)),
                  event_caps.get(gid, 1 << 30))
        col_cap[gid] = max(0, cap - used.get(gid, 0))

    # 加权整数化：先按小数部分从大到小分配，避免按边顺序把低概率格取整。
    # 分数部分越接近 1，越应该向上取整；同一从者的多个候选池也按此优先级。
    rounded: set[tuple[int, int]] = set()
    weighted_cells = sorted(
        ((f, sid, gid) for (sid, gid), f in fractions.items()
         if f > 0 and row_need.get(sid, 0) > 0),
        key=lambda x: (-x[0], -expected.get((x[1], x[2]), 0.0),
                       x[1], x[2]))
    for frac, sid, gid in weighted_cells:
        if row_need.get(sid, 0) <= 0 or col_cap.get(gid, 0) <= 0:
            continue
        if used.get(gid, 0) >= event_caps.get(gid, 1 << 30):
            continue
        allocations[(sid, gid)] = allocations.get((sid, gid), 0) + 1
        row_need[sid] -= 1
        used[gid] += 1
        col_cap[gid] -= 1
        rounded.add((sid, gid))
    # 最大流补剩余：仍按分数量边，每格最多 +1，列不超过列容量。
    rows = [sid for sid in sorted(row_need) if row_need[sid] > 0]
    cols = sorted({gid for (s, gid), f in fractions.items()
                   if s in row_need and f > 0 and (s, gid) not in rounded})
    flow = _Flow()
    src = flow.node()
    row_node = {sid: flow.node() for sid in rows}
    col_node = {gid: flow.node() for gid in cols}
    sink = flow.node()
    for sid in rows:
        flow.edge(src, row_node[sid], row_need[sid])
    cell_edge: dict[tuple[int, int], list[int]] = {}
    for sid in rows:
        for gid in cols:
            if (fractions.get((sid, gid), 0.0) > 0
                    and (sid, gid) not in rounded):
                cell_edge[(sid, gid)] = flow.edge(
                    row_node[sid], col_node[gid], 1)
    for gid in cols:
        if col_cap.get(gid, 0) > 0:
            flow.edge(col_node[gid], sink, col_cap[gid])
    flow.maxflow(src, sink)
    delivered = {sid: 0 for sid in rows}
    for (sid, gid), e in cell_edge.items():
        if e[3] > 0:
            allocations[(sid, gid)] = allocations.get((sid, gid), 0) + int(e[3])
            delivered[sid] = delivered.get(sid, 0) + int(e[3])
            used[gid] += int(e[3])
            col_cap[gid] = max(0, col_cap.get(gid, 0) - int(e[3]))
            rounded.add((sid, gid))
    repairs = capacity_repairs
    # 列容量不足时，仍要保住行和；但绝不向抽数已满的池塞五星。
    for sid in rows:
        left = row_need[sid] - delivered.get(sid, 0)
        while left > 0:
            cand = [(f if f > 0 else expected.get((sid, gid), 0.0), gid)
                    for (s, gid), f in fractions.items()
                    if s == sid and (s, gid) not in rounded
                    and used[gid] < event_caps.get(gid, 1 << 30)]
            if not cand:
                cand = [(expected.get((sid, gid), 0.0), gid)
                        for gid in {g for (s, g) in expected if s == sid}
                        if used[gid] < event_caps.get(gid, 1 << 30)]
            if not cand:
                break
            frac, gid = max(cand, key=lambda x: (x[0], -x[1]))
            allocations[(sid, gid)] = allocations.get((sid, gid), 0) + 1
            used[gid] += 1
            delivered[sid] += 1
            repairs += 1
            left -= 1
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
        targets = [g for g in active_ids
                   if used.get(g, 0) < event_caps.get(g, 1 << 30)]
        if not targets:
            continue
        target_gid = max(targets, key=lambda g: (
            _weights_for(next(e for e in events if int(e["gid"]) == g), sid),
            -g))
        allocations[(sid, donor_gid)] -= 1
        allocations[(sid, target_gid)] = allocations.get((sid, target_gid), 0) + 1
        used[donor_gid] = max(0, used.get(donor_gid, 0) - 1)
        used[target_gid] = used.get(target_gid, 0) + 1
        repairs += 1

    # 池级硬保证（福袋至少出袋数张）：从该从者其他池移一张进来。
    required_repairs = 0
    required_unmet: list[dict] = []
    req_by_gid: dict[int, dict] = {}
    for req in required or []:
        gid = int(req.get("gid") or 0)
        even = {int(s) for s in (req.get("eligible") or ())}
        need = max(0, int(req.get("count") or 0))
        if not gid or not even or need <= 0:
            continue
        cur = req_by_gid.get(gid)
        if cur is None:
            req_by_gid[gid] = {"eligible": set(even), "need": need}
        else:
            cur["eligible"] |= even
            cur["need"] = max(int(cur["need"]), need)
    for req in required or []:
        gid = int(req.get("gid") or 0)
        eligible = {int(s) for s in (req.get("eligible") or ())}
        need = max(0, int(req.get("count") or 0))
        if not gid or not eligible or need <= 0:
            continue
        have = sum(v for (sid, g), v in allocations.items()
                   if g == gid and sid in eligible and v > 0)
        while have < need:
            donors = []
            for (sid, other), v in allocations.items():
                if other != gid and v > 0 and sid in eligible:
                    # 不把某从者首次窗口内的最后一张移出首次窗口
                    if (sid in first_candidates
                            and other in first_candidates[sid]
                            and sum(allocations.get((sid, a), 0)
                                    for a in first_candidates[sid]) <= 1
                            and gid not in first_candidates[sid]):
                        continue
                    other_req = req_by_gid.get(other)
                    if other_req and sid in other_req["eligible"]:
                        other_have = sum(
                            v for (ss, gg), v in allocations.items()
                            if gg == other and ss in other_req["eligible"]
                            and v > 0)
                        if other_have - 1 < int(other_req["need"]):
                            continue
                    if used.get(gid, 0) >= event_caps.get(gid, 1 << 30):
                        continue
                    donors.append((expected.get((sid, other), 0.0), other, sid))
            if not donors:
                break
            _, other, sid = min(donors)
            allocations[(sid, other)] -= 1
            allocations[(sid, gid)] = allocations.get((sid, gid), 0) + 1
            used[other] = max(0, used.get(other, 0) - 1)
            used[gid] = used.get(gid, 0) + 1
            have += 1
            required_repairs += 1
        if have < need:
            required_unmet.append({
                "gid": gid, "need": need, "have": have,
                "eligible": sorted(eligible),
            })
    repairs += required_repairs
    # 首获硬约束不可行时的显式回退：若首次窗口内没有容量，把缺口放到该从者
    # 其他合法池（通常晚于首获），并记录，不静默丢失副本。
    first_fallback: list[dict] = []
    for sid, row in sorted(copies.items()):
        try:
            n = int((row or {}).get("count") or 0)
            fts = int((row or {}).get("first_ts") or 0)
        except (TypeError, ValueError):
            continue
        got = sum(v for (s, _), v in allocations.items() if s == sid)
        left = n - got
        while left > 0:
            cand = []
            for e in events:
                w = _weights_for(e, int(sid))
                if w <= 0:
                    continue
                end = int(e.get("end") or 0)
                if fts and end and end < fts:
                    continue
                gid = int(e["gid"])
                # 首获副本在极少数数据冲突时允许超过袋内最小容量，
                # 仍不超过该池实际抽数，避免直接丢失库存副本。
                if used.get(gid, 0) >= event_draws.get(gid, 1 << 30):
                    continue
                cand.append((w, gid))
            if not cand:
                break
            _, gid = max(cand, key=lambda x: (x[0], -x[1]))
            allocations[(sid, gid)] = allocations.get((sid, gid), 0) + 1
            used[gid] = used.get(gid, 0) + 1
            first_fallback.append({"sid": sid, "gid": gid})
            repairs += 1
            left -= 1
    # 双向修复：若目标池需要的从者正被另一个硬约束（如福袋）占用，
    # 先递归给另一个硬约束补上其他可用从者，再把这张副本挪到目标池。
    if req_by_gid:
        def _req_have(g: int) -> int:
            req = req_by_gid[g]
            return sum(v for (ss, gg), v in allocations.items()
                       if gg == g and ss in req["eligible"] and v > 0)

        def _can_move(sid: int, other: int, target: int) -> bool:
            if used.get(target, 0) >= event_caps.get(target, 1 << 30):
                return False
            if (sid in first_candidates and other in first_candidates[sid]
                    and target not in first_candidates[sid]
                    and sum(allocations.get((sid, a), 0)
                            for a in first_candidates[sid]) <= 1):
                return False
            return True

        def _fill_req(target: int, stack: set[int]) -> bool:
            nonlocal required_repairs
            req = req_by_gid.get(target)
            if not req or _req_have(target) >= int(req["need"]):
                return True
            for sid in sorted(req["eligible"]):
                donors = [other for (ss, other), v in allocations.items()
                          if ss == sid and v > 0 and other != target
                          and other not in stack]
                for other in donors:
                    if not _can_move(sid, other, target):
                        continue
                    oreq = req_by_gid.get(other)
                    needs_refill = bool(
                        oreq and sid in oreq["eligible"]
                        and _req_have(other) - 1 < int(oreq["need"]))
                    if needs_refill and other in stack:
                        continue
                    # 先把副本挪到目标池，释放来源池的容量；来源若是另一个
                    # 硬约束，再从别处补它。补不上则回滚，不做半成品。
                    allocations[(sid, other)] -= 1
                    if allocations[(sid, other)] <= 0:
                        allocations.pop((sid, other), None)
                    allocations[(sid, target)] = allocations.get(
                        (sid, target), 0) + 1
                    used[other] = max(0, used.get(other, 0) - 1)
                    used[target] = used.get(target, 0) + 1
                    if not needs_refill:
                        required_repairs += 1
                        return True
                    ok = _fill_req(other, stack | {other})
                    if ok:
                        required_repairs += 1
                        return True
                    # 回滚
                    allocations[(sid, target)] -= 1
                    if allocations[(sid, target)] <= 0:
                        allocations.pop((sid, target), None)
                    allocations[(sid, other)] = allocations.get(
                        (sid, other), 0) + 1
                    used[target] = max(0, used.get(target, 0) - 1)
                    used[other] = used.get(other, 0) + 1
            return False

        changed = True
        while changed:
            changed = False
            for gid in sorted(req_by_gid):
                if _req_have(gid) < int(req_by_gid[gid]["need"]):
                    if _fill_req(gid, {gid}):
                        changed = True
    # 首次回退/保底之后重新核对，避免把后来才补上的副本误报成缺口。
    required_unmet = []
    for req in required or []:
        gid = int(req.get("gid") or 0)
        eligible = {int(s) for s in (req.get("eligible") or ())}
        need = max(0, int(req.get("count") or 0))
        if not gid or not eligible or need <= 0:
            continue
        have = sum(v for (sid, g), v in allocations.items()
                   if g == gid and sid in eligible and v > 0)
        if have < need:
            required_unmet.append({
                "gid": gid, "need": need, "have": have,
                "eligible": sorted(eligible),
            })
    allocations = {k: v for k, v in allocations.items() if v > 0}
    unallocated = {}
    for sid, row in (copies or {}).items():
        try:
            n = int((row or {}).get("count") or 0)
        except (TypeError, ValueError):
            continue
        got = sum(v for (s, _), v in allocations.items() if s == int(sid))
        if n > got:
            unallocated[int(sid)] = n - got
    return {
        "allocations": allocations,
        "expected": expected,
        "unresolved_first": sorted(set(unresolved_first)),
        "allocation_repairs": repairs,
        "capacity_repairs": capacity_repairs,
        "required_repairs": required_repairs,
        "required_unmet": required_unmet,
        "first_fallback": first_fallback,
        "unallocated": unallocated,
    }

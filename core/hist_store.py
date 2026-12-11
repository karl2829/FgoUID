# -*- coding: utf-8 -*-
"""详细抽卡记录的累积保留与整理。

游戏只保留约 60 天的逐抽记录，所以每次登录都把它拉下来**永久累积**。
合并规则（B 方案，2026-12-11 起）：

- 旧记录**永不整段作废**；新数据按池并集去重（同一行出现多次只算一次）后合并。
- 断档只做标记，不删数据：两次成功同步间隔 > ``GAP_DAYS`` 天 → 中间可能缺记录，
  由调用方记进 ``hist_gaps``，卡片显式标「记录不完整」。
- 是否精确由「池级完整性」决定（见 ``pool_health``），不再用全局时间极值判断。

后台定时任务负责整理：更新起止时间、去重、按时间裁剪过老的数据、控制总量。
"""
from __future__ import annotations

import time

# 游戏保留期约 60 天；两次成功同步间隔超过它就认为中间可能缺记录
GAP_DAYS = 60
# 整理时保留的最大天数 / 最大条数（一年 + 余量，避免年度窗口首日被裁掉）
KEEP_DAYS = 400
MAX_ROWS = 200_000


def _rows_range(hist: dict) -> tuple[int, int, int]:
    """(最早时间, 最晚时间, 总条数)"""
    ts = []
    rows = 0
    for lst in (hist or {}).values():
        for r in lst or []:
            t = _row_ts(r)
            if not t:
                continue
            ts.append(t)
            rows += 1
    if not ts:
        return 0, 0, rows
    return min(ts), max(ts), rows


def _row_key(row) -> tuple:
    """同一抽的唯一键：卡/道具、对象 ID、时间。"""
    if isinstance(row, dict):
        g, o, t = row.get("giftType"), row.get("objectId"), row.get("createdAt")
    else:
        try:
            g, o, t = row[0], row[1], row[2]
        except (IndexError, TypeError):
            g = o = t = 0
    try:
        return int(g or 0), int(o or 0), int(t or 0)
    except (TypeError, ValueError):
        return 0, 0, 0


def merge_rows(old: list, fresh: list) -> list:
    """按行去重合并：同一键取出现次数的最大值（10 连里可能有两张一模一样的卡）。

    保留接口原始顺序（通常新→旧）；``recent_record`` 需要顺序时会自己排。
    """
    old = old or []
    fresh = fresh or []
    old_counts: dict[tuple, int] = {}
    fresh_counts: dict[tuple, int] = {}
    for row in old:
        k = _row_key(row)
        old_counts[k] = old_counts.get(k, 0) + 1
    for row in fresh:
        k = _row_key(row)
        fresh_counts[k] = fresh_counts.get(k, 0) + 1
    keep = {k: max(old_counts.get(k, 0), fresh_counts.get(k, 0)) for k in set(old_counts) | set(fresh_counts)}
    seen: dict[tuple, int] = {}
    out: list = []
    for row in old + fresh:
        k = _row_key(row)
        if seen.get(k, 0) >= keep.get(k, 0):
            continue
        seen[k] = seen.get(k, 0) + 1
        out.append(row)
    return out


def merge_hist(old_hist: dict, fresh: dict, gap_days: int = GAP_DAYS,
               last_sync_at: int = 0, now: int | None = None) -> tuple[dict, dict]:
    """把本次拉到的记录并进历史，返回 (合并结果, 整理信息)。

    断档只看**登录间隔**：``now - last_sync_at > gap_days`` 且本次有新数据时
    ``action="gap"``；旧数据仍然保留，调用方据此写 ``hist_gaps`` / 不完整标记。

    整理信息：{"action": append|keep|gap, "start": , "end": , "pools": , "rows": ,
               "gap_days": 本次登录间隔天数}
    """
    old_hist = old_hist or {}
    fresh = fresh or {}
    now = int(now or time.time())

    merged: dict[str, list] = {}
    for pid, rows in old_hist.items():
        merged[pid] = list(rows or [])
    for pid, rows in fresh.items():
        merged[pid] = merge_rows(merged.get(pid), rows)

    gap = 0
    if last_sync_at:
        gap = max(0, (now - int(last_sync_at)) // 86400)
    if not fresh:
        action = "keep"
    elif gap > gap_days:
        action = "gap"
    else:
        action = "append"

    start, end, rows = _rows_range(merged)
    info = {"action": action, "start": start, "end": end,
            "pools": len(merged), "rows": rows,
            "gap_days": int(gap) if gap > 0 else 0}
    return merged, info


def tidy(hist: dict, keep_days: int = KEEP_DAYS, max_rows: int = MAX_ROWS) -> tuple[dict, dict]:
    """定时整理：裁掉过老的数据，并在总量超限时按时间从旧到新丢弃。

    返回 (整理后的记录, 统计信息)
    """
    hist = hist or {}
    cutoff = int(time.time()) - keep_days * 86400
    out: dict[str, list] = {}
    for pid, rows in hist.items():
        kept = [r for r in rows or [] if _row_ts(r) >= cutoff]
        if kept:
            out[pid] = merge_rows([], kept)
    start, end, rows_n = _rows_range(out)

    dropped = 0
    if rows_n > max_rows:                              # 超量：从最老的开始丢
        flat = sorted(((_row_ts(r), pid) for pid, lst in out.items() for r in lst))
        need = rows_n - max_rows
        for _ts, pid in flat[:need]:
            dropped += 1
            if pid in out:
                out[pid] = [r for r in out[pid] if _row_ts(r) != _ts]
                if not out[pid]:
                    out.pop(pid, None)
        start, end, rows_n = _rows_range(out)

    return out, {"start": start, "end": end, "pools": len(out), "rows": rows_n,
                 "dropped": dropped}


def _row_ts(row) -> int:
    """兼容两种格式：字典（接口原始返回）和 [giftType, objectId, createdAt]（落盘压缩）。"""
    if isinstance(row, dict):
        try:
            return int(row.get("createdAt") or 0)
        except (TypeError, ValueError):
            return 0
    try:
        return int(row[2])
    except (IndexError, TypeError, ValueError):
        return 0


def pool_cards(rows: list) -> int:
    """池内「抽数」= 卡行数（giftType=1）。道具行（giftType=2）不是抽。"""
    n = 0
    for r in rows or []:
        if _row_key(r)[0] == 1:
            n += 1
    return n


def pool_health(rows: list, num: int = 0,
                base: dict | None = None) -> dict:
    """判断一个池的记录是否完整。

    - 有基线（首次抓取时的 num/卡行）：之后新增的卡行 == 新增的 num 才算完整。
    - 没有基线：只有卡行恰好吃满 num 才算完整；卡行 < num 说明池子早于记录起点，
      此时只能标「记录起点晚于开池」，不能据此认为丢了数据。
    """
    cards = pool_cards(rows)
    num = int(num or 0)
    base = base or {}
    if base.get("num") is not None and base.get("cards") is not None:
        expect = (num - int(base["num"])) - (cards - int(base["cards"]))
        return {"cards": cards, "num": num, "complete": expect <= 0,
                "missing": max(0, expect), "partial": False, "has_base": True}
    # 没有基线：卡行 < num 只能说明池子早于记录起点，不能据此断言丢了数据；
    # 是否真缺口交给调用方结合「池子开池时间是否晚于记录起点」判断。
    return {"cards": cards, "num": num, "complete": True,
            "missing": max(0, num - cards), "partial": bool(num) and cards < num,
            "has_base": False}


def describe(info: dict) -> str:
    """给日志/诊断用的可读描述。"""
    if not info or not info.get("rows"):
        return "无记录"
    s = time.strftime("%Y-%m-%d", time.localtime(int(info.get("start") or 0)))
    e = time.strftime("%Y-%m-%d", time.localtime(int(info.get("end") or 0)))
    return f"{s} ~ {e}，{info.get('pools', 0)} 个卡池 / {info.get('rows', 0)} 条"

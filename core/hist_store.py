# -*- coding: utf-8 -*-
"""详细抽卡记录的累积保留与整理。

游戏只保留约 60 天的逐抽记录，所以每次登录都把它拉下来**永久累积**；
下一次登录时判断新数据能不能和旧数据接上：

- 接得上（新数据最早时间 - 旧数据最晚时间 <= 断档阈值）→ 合并，继续累积
- 接不上（中间隔了太长，说明期间有抽卡记录已经过期丢失）→ 丢弃旧数据，从新的重新开始

后台定时任务负责整理：更新起止时间、按时间裁剪过老的数据、控制总量。
"""
from __future__ import annotations

import time

# 游戏保留期约 60 天，留一点余量；超过这个间隔就认为中间的数据已经被游戏删掉了
GAP_DAYS = 75
# 整理时保留的最大天数 / 最大条数
KEEP_DAYS = 730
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


def merge_hist(old_hist: dict, fresh: dict, gap_days: int = GAP_DAYS) -> tuple[dict, dict]:
    """把本次拉到的记录并进历史，返回 (合并结果, 整理信息)。

    整理信息：{"action": append|reset|keep, "start": , "end": , "pools": , "rows": ,
               "gap_days": 距上次记录的天数}
    """
    old_hist = old_hist or {}
    fresh = fresh or {}
    old_start, old_end, _ = _rows_range(old_hist)
    new_start, new_end, _ = _rows_range(fresh)

    if not fresh:
        merged = dict(old_hist)
        action, gap = "keep", 0
    elif not old_hist:
        merged, action, gap = dict(fresh), "append", 0
    else:
        gap = (new_start - old_end) // 86400 if new_start and old_end else 0
        if gap > gap_days:
            merged, action = dict(fresh), "reset"      # 中间断档，旧数据作废
        else:
            merged, action = dict(old_hist), "append"  # 接得上，继续累积
            for pid, rows in fresh.items():
                merged[pid] = rows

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
            out[pid] = kept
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


def describe(info: dict) -> str:
    """给日志/诊断用的可读描述。"""
    if not info or not info.get("rows"):
        return "无记录"
    s = time.strftime("%Y-%m-%d", time.localtime(int(info.get("start") or 0)))
    e = time.strftime("%Y-%m-%d", time.localtime(int(info.get("end") or 0)))
    return f"{s} ~ {e}，{info.get('pools', 0)} 个卡池 / {info.get('rows', 0)} 条"

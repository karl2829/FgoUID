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
# 缺口标记格式版本：<2 的旧缺口未排除友情点池，不再显示/沿用
GAP_VER = 2
# 整理时保留的最大天数 / 最大条数（一年 + 余量，避免年度窗口首日被裁掉）
KEEP_DAYS = 400
MAX_ROWS = 200_000

# 官方单池召唤履历：弹窗明示「记录保持时间 60 日，超过 500 条后从最早记录开始删除」。
# 实际返回按抽卡批次截断，落点约 506/507 张卡；判定时留一点批次余量。
OFFICIAL_CAP = 500
CAP_WARN_AT = 450
CAP_RETAIN_MIN = 490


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


def _pool_index(mapping: dict | None) -> dict[str, object]:
    """卡池映射按数字池 ID 归一为字符串键。

    同步流程里的 ``live`` 用 int 键，落盘 ``sync.nums`` / ``hist_base`` 用 str 键；
    两种键都必须能查到，否则修复判定会静默跳过全部脏池。
    """
    out: dict[str, object] = {}
    for pid, value in (mapping or {}).items():
        try:
            out[str(int(pid))] = value
        except (TypeError, ValueError):
            continue
    return out


def pools_needing_repair(hist: dict | None, nums: dict | None,
                         base: dict | None = None) -> set[str]:
    """旧污染历史的池：卡行数 > userGacha.num，或首抓基线本身 cards > num。

    正常池不可能出现卡行比抽数还多；这种池是接口混池或旧同步写入的脏数据，
    下次同步应强制重拉并替换（见 ``apply_repairs``）。只读判断，不改输入。
    ``nums`` / ``base`` 的键兼容 int 与 str（统一按池 ID 字符串查）。
    """
    out: set[str] = set()
    limits = _pool_index(nums)
    bases = _pool_index(base)
    for pid, rows in (hist or {}).items():
        key = str(pid)
        try:
            limit = int(limits.get(key) or 0)
        except (TypeError, ValueError):
            limit = 0
        if limit <= 0:
            continue                       # 当前 userGacha 已无此池：无法重拉，不参与修复
        cards = pool_cards(rows or [])
        if cards > limit:
            out.add(key)
            continue
        b = bases.get(key) or {}
        try:
            if int(b.get("num") or 0) > 0 and int(b.get("cards") or 0) > int(b.get("num") or 0):
                out.add(key)
        except (TypeError, ValueError):
            continue
    return out


def apply_repairs(merged: dict, fresh: dict, repair_ids) -> set[str]:
    """用过滤后的新行替换修复池的旧历史，返回实际替换的池键集合。"""
    replaced: set[str] = set()
    for pid in repair_ids or ():
        key = str(pid)
        rows = (fresh or {}).get(key)
        if rows:
            merged[key] = list(rows)
            replaced.add(key)
    return replaced


def merge_hist(old_hist: dict, fresh: dict) -> tuple[dict, dict]:
    """把本次拉到的记录并进历史，返回 (合并结果, 整理信息)。

    断档/缺口不在这里判断：合并只看数据本身（旧记录保留、按池并集去重），
    是否缺记录由 ``missing_draws`` 用「卡行数 vs userGacha.num 增量」核对。
    """
    old_hist = old_hist or {}
    fresh = fresh or {}

    merged: dict[str, list] = {}
    for pid, rows in old_hist.items():
        merged[pid] = list(rows or [])
    for pid, rows in fresh.items():
        merged[pid] = merge_rows(merged.get(pid), rows)

    start, end, rows = _rows_range(merged)
    info = {"action": "keep" if not fresh else "append",
            "start": start, "end": end,
            "pools": len(merged), "rows": rows}
    return merged, info


def visible_gaps(sync: dict | None) -> list[dict]:
    """读取可信的缺口标记：旧版（hist_gap_ver < 2）未排除友情点，整批作废。"""
    sync = sync or {}
    if int(sync.get("hist_gap_ver") or 0) < GAP_VER:
        return []
    return list(sync.get("hist_gaps") or [])


def is_incomplete(sync: dict | None) -> bool:
    return bool(visible_gaps(sync))


def draw_total(nums: dict | None, ignore_ids=None) -> int:
    """非排除池的抽数合计（默认用于比较「非友情点抽卡总数」）。"""
    ignore = {str(x) for x in (ignore_ids or ())}
    total = 0
    for pid, n in (nums or {}).items():
        if str(pid) in ignore:
            continue
        try:
            total += max(int(n or 0), 0)
        except (TypeError, ValueError):
            continue
    return total


def draws_grew(known_nums: dict | None, nums: dict | None,
               ignore_ids=None) -> bool:
    """上次同步以来非排除池抽数合计是否增长（没增长 = 断档期间没抽卡）。"""
    if not known_nums:
        return True
    return draw_total(nums, ignore_ids) > draw_total(known_nums, ignore_ids)


def missing_draws(known_nums: dict, nums: dict, fresh: dict,
                  last_sync_at: int, ignore_ids=None) -> dict[str, int]:
    """核对本次新增抽数：返回 {池: 缺失抽数}。

    只看 ``last_sync_at`` 之后、且 ``giftType=1`` 的卡行：本次拉到的这些行
    至少应等于 ``userGacha.num`` 的增量；少了说明中间有抽卡记录已过期或没抓到。
    ``num`` 没变或没有上次基线的池无法核对，不计入；``ignore_ids`` 里的池
    （如友情点）不参与抽卡统计/缺口判定。
    """
    if not last_sync_at:
        return {}
    ignore = {str(x) for x in (ignore_ids or ())}
    got: dict[str, int] = {}
    for pid, rows in (fresh or {}).items():
        n = 0
        for r in rows or []:
            g, _o, t = _row_key(r)
            if g == 1 and t > last_sync_at:
                n += 1
        got[pid] = n
    missing: dict[str, int] = {}
    for pid, num in (nums or {}).items():
        if str(pid) in ignore:
            continue
        prev = (known_nums or {}).get(pid)
        if prev in (None, 0):
            continue          # 0 不是有效基线（旧逻辑误记），不拿它算缺口
        try:
            delta = int(num or 0) - int(prev or 0)
        except (TypeError, ValueError):
            continue
        if delta <= 0:
            continue
        lack = delta - got.get(pid, 0)
        if lack > 0:
            missing[pid] = lack
    return missing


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


def pool_cap_state(rows: list, num: int = 0,
                   base: dict | None = None) -> dict:
    """官方单池 500 条履历上限的风险状态。

    - ``cap_hit``：抽数已超过 500 且现存卡行数落在约 500 条（>= ``CAP_RETAIN_MIN``），
      说明更早记录已被官方滚动窗口删除；不用于普通断档。
    - ``near_cap``：卡行 == 抽数，且抽数进入提醒区间（450~500）。
    ``base`` 保留给调用方统一传参；官方删除与首次基线无误时 ``cards == num`` 的池
    （如先同步后累积到 716 抽）不会被判为 cap_hit。
    """
    cards = pool_cards(rows)
    num = int(num or 0)
    missing = max(0, num - cards)
    cap_hit = bool(num > OFFICIAL_CAP and cards < num
                   and cards >= CAP_RETAIN_MIN)
    near_cap = bool(cards == num and num > 0
                    and CAP_WARN_AT <= num <= OFFICIAL_CAP)
    return {"cards": cards, "num": num, "missing": missing,
            "cap_hit": cap_hit, "near_cap": near_cap,
            "official_cap": OFFICIAL_CAP, "warn_at": CAP_WARN_AT}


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

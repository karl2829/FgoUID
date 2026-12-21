"""日常状态：圣杯铸造、礼物箱、职阶星图、连续登录等。"""
from __future__ import annotations

import datetime as _dt
import json
import sqlite3

from .db import DB_PATH


def _now() -> _dt.datetime:
    return _dt.datetime.now()


def _shop(rep: dict, shop_id: int) -> dict | None:
    for r in rep.get("userShop") or []:
        try:
            if int(r.get("shopId") or 0) == shop_id:
                return r
        except (TypeError, ValueError):
            continue
    return None


def build_daily(rep: dict) -> dict:
    ug = (rep.get("userGame") or [{}])[0] or {}
    login_row = ((rep.get("__updated__") or {}).get("userLogin") or rep.get("userLogin") or [{}])[0]
    items = {int(r["itemId"]): int(r.get("num") or 0) for r in (rep.get("userItem") or [])
             if str(r.get("itemId", "")).isdigit()}

    # ===== 圣杯铸造（userCoinRoom：从者币 1000 / 次，每月上限 num 次）=====
    room = (rep.get("userCoinRoom") or [{}])[0] or {}
    coin_cost = 1000
    month_left = int(room.get("cnt") or 0)   # 剩余可铸造次数
    month_cap = int(room.get("num") or 0)    # 每月上限
    month_used = max(month_cap - month_left, 0)
    total_casts = int(room.get("totalNum") or 0)
    coins_total = sum(int(r.get("num") or 0) for r in (rep.get("userSvtCoin") or []))
    grail = {
        "month_used": month_used,
        "month_cap": month_cap,
        "month_left": month_left,
        "total_casts": total_casts,
        "cost": coin_cost,
        "coins": coins_total,
        "affordable": coins_total // coin_cost,
        "reset_at": int(room.get("updatedAt") or 0),
        "drops": items.get(7998, 0),
    }

    # ===== 栏位占用（只保留能确认的纹章）=====
    exp1 = int((_shop(rep, 11000000) or {}).get("num") or 0)   # 从者栏扩张次数（每次 +5）
    exp2 = int((_shop(rep, 11000001) or {}).get("num") or 0)   # 礼装栏扩张次数
    slots = {
        "code_used": len(rep.get("userCommandCode") or []),
        "code_cap": 1000,
    }

    # ===== 周常（御主任务 7 条/周）=====
    weekly = _weekly_progress(rep)

    # ===== 每月兑换（呼符=魔力棱镜、迦勒底梦火=稀有棱镜）=====
    # 每月会新建一批 shopId，按记录 createdAt 的月份归集即可判断本月换没换
    monthly = _monthly_exchange(rep)

    # ===== 礼物箱 =====
    present = len(rep.get("userPresentBox") or [])

    # ===== 职阶星图 =====
    boards = []
    for r in (rep.get("userClassBoardSquare") or []):
        try:
            total = len(r.get("classBoardSquareIds") or [])
            got = len(r.get("classBoardUnlockSquareIds") or [])
        except (TypeError, ValueError):
            continue
        if total:
            boards.append({"base": int(r.get("classBoardBaseId") or 0), "got": got, "total": total})
    board = {
        "boards": boards,
        "got": sum(b["got"] for b in boards),
        "total": sum(b["total"] for b in boards),
    }

    # ===== 连续登录 / 等级 / 经验 / 好友 / COST =====
    stats = {
        "ap": int(ug.get("act") if ug.get("act") is not None else -1),
        "stone": int(ug.get("stone") or 0),
        "ticket": int(items.get(4001, 0)),
        "ap_max": int(ug.get("actMax") or 0),
        "lv": int(ug.get("lv") or 0),
        "exp": int(ug.get("exp") or 0),
        "seq_login": int(login_row.get("seqLoginCount") or 0),
        "total_login": int(login_row.get("totalLoginCount") or 0),
        "friends": int(ug.get("friendKeep") or 0),
        "friend_base": int(ug.get("friendKeepBase") or 0),
        "cost_max": int(ug.get("costMax") or 0),
        "svt_keep": int(ug.get("svtKeep") or 0),
        "equip_keep": int(ug.get("svtEquipKeep") or 0),
        "last_login": int(login_row.get("lastLoginAt") or 0),
    }
    return {"grail": grail, "slots": slots, "weekly": weekly, "monthly": monthly, "present": present,
            "board": board, "stats": stats}


WEEK_SECONDS = 7 * 86400
_CST = _dt.timezone(_dt.timedelta(hours=8))
_SUMMARY_KEY = "完成本周所有的"


def _as_int(value) -> int | None:
    if value is None or isinstance(value, bool):
        return int(value) if isinstance(value, bool) else None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except (TypeError, ValueError):
        return None


def _parse_missions(raw) -> list[dict]:
    try:
        missions = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return []
    if not isinstance(missions, list):
        return []
    out = []
    for m in missions:
        if not isinstance(m, dict):
            continue
        mid = _as_int(m.get("id"))
        if mid:
            out.append({"id": mid, "name": str(m.get("name") or "")})
    return out


def _set_dict(row, window: tuple[int, int] | None = None) -> dict | None:
    missions = _parse_missions(row[3])
    if not missions:
        return None
    started, ended = window if window else (int(row[1] or 0), int(row[2] or 0))
    if started <= 0 or ended <= started:
        return None
    return {"id": int(row[0]), "started_at": started, "ended_at": ended,
            "missions": missions}


def current_weekly_set(now: int | None = None, rep: dict | None = None) -> dict | None:
    """当前周的周常任务集合。

    ``weekly_sets`` 是历史表：最后几周没有真实 started_at/ended_at（2038 占位）。
    先用真实时间窗口；没有再取最近一个已开始的真实周，按「每 7 天 id+1」推算；
    id 缺失时再按 userEventMission 的 missionId 交集兜底。
    """
    now = int(_now().timestamp() if now is None else now)
    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as con:
            row = con.execute(
                "SELECT id, started_at, ended_at, missions FROM weekly_sets"
                " WHERE started_at <= ? AND ended_at > ? AND ended_at > started_at"
                " ORDER BY started_at DESC LIMIT 1", (now, now)).fetchone()
            if row:
                cur = _set_dict(row)
                if cur:
                    return cur
            anchor = con.execute(
                "SELECT id, started_at, ended_at, missions FROM weekly_sets"
                " WHERE started_at <= ? AND ended_at > started_at"
                " ORDER BY started_at DESC LIMIT 1", (now,)).fetchone()
            if not anchor:
                return None
            anchor_start = int(anchor[1] or 0)
            weeks = max(0, (now - anchor_start) // WEEK_SECONDS)
            target_id = int(anchor[0]) + weeks
            row = con.execute(
                "SELECT id, started_at, ended_at, missions FROM weekly_sets WHERE id = ?",
                (target_id,)).fetchone()
            if row:
                return _set_dict(row, (anchor_start + weeks * WEEK_SECONDS,
                                       anchor_start + (weeks + 1) * WEEK_SECONDS - 1))
            # 周 id 有空档时，用快照里出现的任务 id 匹配后续周集合（只取交集最大且 >0）
            if rep:
                ids = {int(r.get("missionId") or 0) for r in (rep.get("userEventMission") or [])
                       if isinstance(r, dict) and _as_int(r.get("missionId"))}
                best = None
                best_hit = 0
                for cand in con.execute(
                    "SELECT id, started_at, ended_at, missions FROM weekly_sets"
                    " WHERE id >= ? ORDER BY id", (int(anchor[0]) + 1,)).fetchall():
                    missions = _parse_missions(cand[3])
                    hit = len(ids & {m["id"] for m in missions})
                    if hit > best_hit:
                        best, best_hit = cand, hit
                if best:
                    offset = max(0, int(best[0]) - int(anchor[0]))
                    start = anchor_start + offset * WEEK_SECONDS
                    return _set_dict(best, (start, start + WEEK_SECONDS - 1))
    except sqlite3.Error:
        return None
    return None


def _entry_state(entry) -> tuple[bool, str]:
    """解析 userEventMission 单条进度，返回 (是否完成, 进度文本)。

    旧响应/只回已完成条目的接口没有进度字段：条目存在即完成；
    新接口有 clearFlag / progress / maxProgress 时按完成标记或满进度判断。
    """
    if not isinstance(entry, dict):
        return True, ""
    clear = None
    for key in ("clearFlag", "clear_flag", "isClear", "is_clear", "cleared", "clear"):
        if key in entry:
            value = entry[key]
            if isinstance(value, bool):
                clear = int(value)
            elif isinstance(value, str) and value.strip().lower() in ("true", "yes"):
                clear = 1
            elif isinstance(value, str) and value.strip().lower() in ("false", "no"):
                clear = 0
            else:
                clear = _as_int(value)
            if clear is not None:
                break
    progress = None
    for key in ("progress", "progressValue", "missionProgress"):
        progress = _as_int(entry.get(key))
        if progress is not None:
            break
    maximum = None
    for key in ("maxProgress", "max_progress", "targetNum", "target", "limit"):
        maximum = _as_int(entry.get(key))
        if maximum is not None:
            break
    done = clear != 0 if clear is not None else False
    if progress is not None and maximum is not None and maximum > 0 and progress >= maximum:
        done = True
    # 老接口只把已完成的任务放进 userEventMission，没有任何进度/完成字段
    if clear is None and (progress is None or maximum is None):
        done = True
    prog_text = ""
    if progress is not None:
        prog_text = f"{progress}/{maximum}" if maximum is not None else str(progress)
    return done, prog_text


def _weekly_progress(rep: dict, now: int | None = None) -> dict:
    cur = current_weekly_set(now, rep)
    if not cur:
        return {}
    states: dict[int, tuple[bool, str]] = {}
    for r in rep.get("userEventMission") or []:
        if not isinstance(r, dict):
            continue
        mid = _as_int(r.get("missionId") or r.get("id"))
        if not mid:
            continue
        done, prog = _entry_state(r)
        old = states.get(mid)
        if old is None or (done and not old[0]):
            states[mid] = (done, prog)
    tasks = []
    for m in cur["missions"]:
        done, prog = states.get(m["id"], (False, ""))
        tasks.append({"id": m["id"], "name": m.get("name", ""),
                      "done": done, "progress": prog})
    tasks.sort(key=lambda t: _SUMMARY_KEY in str(t.get("name")))
    done_names = [t["name"] for t in tasks if t["done"]]
    todo = [t["name"] for t in tasks if not t["done"]]
    return {
        "set": cur["id"],
        "week_start": _dt.datetime.fromtimestamp(cur["started_at"], _CST).strftime("%Y-%m-%d"),
        "week_end": _dt.datetime.fromtimestamp(cur["ended_at"], _CST).strftime("%Y-%m-%d"),
        "total": len(tasks),
        "done": len(done_names),
        "todo": todo,
        "done_names": done_names,
        "tasks": tasks,
    }


def weekly_status(wk: dict | None, now: int | None = None) -> str:
    """周常数据状态：ok / missing / stale（同步于上周，不能当本周展示）。"""
    if not isinstance(wk, dict) or not wk:
        return "missing"
    cur = current_weekly_set(now)
    if cur and _as_int(wk.get("set")) != cur["id"]:
        return "stale"
    return "ok"


def weekly_tasks(wk: dict | None) -> list[dict]:
    """统一取出任务状态；兼容旧版只有 done_names/todo 的缓存。"""
    if not isinstance(wk, dict):
        return []
    raw = wk.get("tasks")
    out = []
    if isinstance(raw, list) and raw:
        for t in raw:
            if not isinstance(t, dict):
                continue
            name = str(t.get("name") or "").strip()
            if name:
                out.append({"id": t.get("id"), "name": name, "done": bool(t.get("done")),
                            "progress": str(t.get("progress") or "")})
    else:
        for name in wk.get("done_names") or []:
            if str(name).strip():
                out.append({"id": None, "name": str(name), "done": True, "progress": ""})
        for name in wk.get("todo") or []:
            if str(name).strip():
                out.append({"id": None, "name": str(name), "done": False, "progress": ""})
    out.sort(key=lambda t: _SUMMARY_KEY in str(t.get("name")))
    return out


def weekly_summary_lines(wk: dict | None, now: int | None = None) -> list[str]:
    """文字版周常：明确标注每周任务完成状态，数据缺失/过期绝不报「已完成」。"""
    state = weekly_status(wk, now)
    if state == "missing":
        return ["周常任务　⚠ 本周任务数据未同步，请发 fgo刷新 后查看"]
    if state == "stale":
        return ["周常任务　⚠ 当前显示的不是本周周常数据，请发 fgo刷新 后查看"]
    tasks = weekly_tasks(wk)
    if not tasks:
        return ["周常任务　⚠ 本周任务明细缺失，请发 fgo刷新 后查看"]
    done = sum(1 for t in tasks if t["done"])
    total = len(tasks)
    if done >= total:
        lines = [f"周常任务　✅ 已完成 {done}/{total}"]
    else:
        lines = [f"周常任务　⚠ 未完成 {total - done} 条（已完成 {done}/{total}）"]
    for t in tasks:
        mark = "✓" if t["done"] else "○"
        prog = f"（{t['progress']}）" if t.get("progress") else ""
        lines.append(f"　　　　　{mark} {str(t['name'])[:34]}{prog}")
    return lines


def _monthly_exchange(rep: dict) -> dict:
    """本月兑换进度：呼符 5 张、迦勒底梦火 1 个。"""
    names = {}
    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as con:
            for sid, nm, pay in con.execute("SELECT id, name, pay_type FROM shop_names"):
                names[int(sid)] = (nm, pay)
    except sqlite3.Error:
        pass
    now = _now()
    got = {"呼符": 0, "迦勒底梦火": 0}
    for r in rep.get("userShop") or []:
        try:
            sid = int(r.get("shopId") or 0)
        except (TypeError, ValueError):
            continue
        nm, _pay = names.get(sid, ("", ""))
        if nm not in got:
            continue
        ts = int(r.get("createdAt") or 0)
        if not ts:
            continue
        dt = _dt.datetime.fromtimestamp(ts)
        if (dt.year, dt.month) == (now.year, now.month):
            got[nm] += int(r.get("num") or 0)
    return {
        "ticket": {"got": got["呼符"], "cap": 5},
        "dream": {"got": got["迦勒底梦火"], "cap": 1},
    }


def bond_coins(rank: int) -> int:
    """羁绊等级累计给出的从者币（2024-08 之后的数值）。"""
    r = max(0, min(int(rank or 0), 15))
    if r <= 6:
        return r * 5
    if r <= 9:
        return 30 + (r - 6) * 20
    if r == 10:
        return 130
    if r == 11:
        return 180
    return 180 + (r - 11) * 60


def servant_coins(rep: dict, limit: int = 0) -> list[dict]:
    """从者币排行（需要名字时再查库）。"""
    rows = []
    for r in rep.get("userSvtCoin") or []:
        try:
            sid, num = int(r["svtId"]), int(r.get("num") or 0)
        except (TypeError, ValueError):
            continue
        if num > 0:
            rows.append({"svt_id": sid, "num": num})
    rows.sort(key=lambda x: -x["num"])
    if limit:
        rows = rows[:limit]
    names = {}
    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as con:
            for sid, name, cls, rar in con.execute(
                    "SELECT id, name_cn AS name, servant_class, rarity FROM servant_entities WHERE cn_released=1"):
                names[int(sid)] = (name, cls or "", int(rar or 0))
    except sqlite3.Error:
        pass
    # 累计获得 = 召唤每份 × 单价 + 羁绊等级奖励（不含玛修的少量任务奖励）
    coll = {int(x["svtId"]): x for x in (rep.get("userSvtCollection") or [])
            if str(x.get("svtId", "")).isdigit()}
    pool = {}
    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as con:
            for sid, g in con.execute("SELECT id, gacha FROM servant_entities WHERE cn_released=1"):
                pool[int(sid)] = g or ""
    except sqlite3.Error:
        pass
    for r in rows:
        sid = r["svt_id"]
        nm, cls, rar = names.get(sid, (f"#{sid}", "", 0))
        r["name"] = nm
        r["cls"] = cls
        r["rarity"] = rar
        c = coll.get(sid) or {}
        copies = int(c.get("totalGetNum") or 0) or 1
        if rar == 5:
            unit = 90                     # 圣晶石池 5★ 恒定 90，口径精确
        elif rar == 4:
            # 石池限定/剧情限定 50；常驻、活动赠送、友情池 30
            unit = 50 if pool.get(sid) in ("限定", "剧情限定") else 30
        elif rar == 3:
            unit = 30 if pool.get(sid) in ("限定", "剧情限定") else 15
        elif rar == 2:
            unit = 6
        else:
            unit = 2
        kind = pool.get(sid)
        if kind in ("活动", "未知", "不可获得"):
            # 活动赠送从者的币来自活动奖励，规则与卡池不同，无法推算
            r["total"] = 0
            r["no_total"] = True
        else:
            r["total"] = copies * unit + bond_coins(int(c.get("friendshipRank") or 0))
        r["total_est"] = rar == 3         # 3★ 及以下仍为估算
        r["spent"] = max(0, r["total"] - r["num"])
    return rows

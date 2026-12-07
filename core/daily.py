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


def _weekly_progress(rep: dict) -> dict:
    """本周御主任务完成情况（以任务 id 是否出现在 userEventMission 判断）。"""
    now = int(_now().timestamp())
    row = None
    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as con:
            row = con.execute(
                "SELECT id, missions FROM weekly_sets WHERE started_at <= ? AND ended_at > ?"
                " ORDER BY started_at DESC LIMIT 1", (now, now)).fetchone()
    except sqlite3.Error:
        row = None
    if not row:
        return {}
    try:
        missions = json.loads(row[1])
    except Exception:
        return {}
    done_ids = {int(r.get("missionId") or 0) for r in (rep.get("userEventMission") or [])}
    tasks = [m for m in missions if int(m["id"]) in done_ids]
    done_names = [m.get("name", "") for m in tasks]
    missing = [m for m in missions if int(m["id"]) not in done_ids]
    missing.sort(key=lambda m: "完成本周所有的" in str(m.get("name")))
    return {
        "set": int(row[0]),
        "total": len(missions),
        "done": len(tasks),
        "todo": [m.get("name", "") for m in missing],
        "done_names": done_names,
    }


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

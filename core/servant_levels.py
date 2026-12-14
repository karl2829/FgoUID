# -*- coding: utf-8 -*-
"""我的从者：从登录快照 ``meta["usv_raw"]`` 的等级字段出百级从者等级卡。

规则（V1）：
  * 只看 100–120 级；120 / 101–119 / 100 三节，空节不显示
  * 101–119 内等级降序；同等级按职阶顺序，职阶内稀有度降序、图鉴号/名字
  * 只读当前 box（userSvt），不读灵基保管室；同一从者多副本取最高等级
  * 最多展示 100 位；超出截断并提示
"""
from __future__ import annotations

from .bond_list import CLS_CN, CLS_ORDER
from .db import _conn

MIN_LEVEL = 100
MAX_LEVEL = 120
MAX_ROWS = 100
FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
GROUPS = (("120 级", 120, 120), ("101–119 级", 101, 119), ("100 级", 100, 100))


def _servant_rows(ids: list[int]) -> dict[int, dict]:
    if not ids:
        return {}
    out: dict[int, dict] = {}
    try:
        con = _conn()
        try:
            q = ",".join("?" * len(ids))
            for r in con.execute(
                    "SELECT e.id, e.name_cn, e.servant_class, e.rarity, c.cno"
                    " FROM servant_entities e"
                    " LEFT JOIN servant_cno c ON c.id = CAST(e.id AS INTEGER)"
                    f" WHERE e.cn_released=1 AND e.id IN ({q})",
                    [str(i) for i in ids]):
                try:
                    sid = int(r[0])
                except (TypeError, ValueError):
                    continue
                out[sid] = {
                    "svt_id": sid, "name": r[1] or "",
                    "cls": str(r[2] or "").lower(), "rarity": int(r[3] or 0),
                    "cno": int(r[4]) if r[4] is not None else 9999,
                }
        finally:
            con.close()
    except Exception:
        return {}
    return out


def _sort_key(row: dict) -> tuple:
    return (-int(row["lv"]), CLS_ORDER.get(row["cls"], 99),
            -int(row["rarity"]), int(row.get("cno") or 9999), row["name"])


def build(meta: dict | None, saved_at: int = 0, limit: int = MAX_ROWS,
          owner: dict | None = None) -> dict:
    """汇总档 → 百级从者等级模型；没有 ``usv_raw`` 时返回 ``{"missing": True}``。"""
    meta = meta or {}
    usv = meta.get("usv_raw")
    if usv is None:
        return {"missing": True}

    levels: dict[int, int] = {}
    for k, row in (usv or {}).items():
        try:
            sid = int(k)
            lv = int((row or {}).get("lv") or 0)
        except (TypeError, ValueError, AttributeError):
            continue
        if lv <= 0:
            continue
        lv = min(lv, MAX_LEVEL)
        if lv < MIN_LEVEL:
            continue
        levels[sid] = max(levels.get(sid, 0), lv)

    info = _servant_rows(list(levels))
    rows = []
    for sid, lv in levels.items():
        m = info.get(sid)
        if not m or not m.get("name"):
            continue
        rows.append({**m, "lv": lv})
    unmatched = len(levels) - len(rows)
    all_rows = rows
    rows = sorted(rows, key=_sort_key)
    total = len(rows)
    capped = total > limit
    rows = rows[:limit]

    groups = []
    for label, lo, hi in GROUPS:
        items = [r for r in rows if lo <= r["lv"] <= hi]
        if items:
            groups.append({
                "label": label,
                "items": [{
                    "svt_id": r["svt_id"], "name": r["name"], "lv": r["lv"],
                    "rarity": r["rarity"], "cls": r["cls"],
                    "cls_cn": CLS_CN.get(r["cls"], r["cls"] or "—"),
                    "face": f"face_{r['svt_id']}.png",
                    "face_url": FACE.format(r["svt_id"]),
                } for r in items],
            })

    count_120 = sum(1 for r in all_rows if r["lv"] == 120)
    count_101 = sum(1 for r in all_rows if 101 <= r["lv"] <= 119)
    count_100 = sum(1 for r in all_rows if r["lv"] == 100)
    max_level = max((r["lv"] for r in all_rows), default=0)
    return {
        "missing": False,
        "groups": groups,
        "total": total,
        "shown": len(rows),
        "capped": capped,
        "limit": limit,
        "count_120": count_120,
        "count_101_119": count_101,
        "count_100": count_100,
        "max_level": max_level,
        "unmatched": max(0, unmatched),
        "saved_at": int(saved_at or 0),
        "owner": owner or {},
    }


def text(model: dict) -> str:
    """不出图时的文字版。"""
    if not model or model.get("missing"):
        return "从者数据还没同步，发一次 fgo刷新 就有了。"
    if not model.get("groups"):
        return "还没有 100 级及以上的从者。"
    who = model.get("owner") or {}
    head = (f"{who.get('name') or '未知御主'}　UID {who.get('uid') or '未知'}"
            if who else "")
    lines = [head] if head else []
    lines.append(f"我的从者（百级及以上）{model['total']} 位")
    for g in model["groups"]:
        names = "、".join(
            f"{x['name']}（Lv.{x['lv']}）" for x in g["items"][:12])
        more = f" 等 {len(g['items'])} 位" if len(g["items"]) > 12 else ""
        lines.append(f"{g['label']}｜{names}{more}")
    if model.get("capped"):
        lines.append(f"（只展示前 {model['limit']} 位）")
    return "\n".join(lines)

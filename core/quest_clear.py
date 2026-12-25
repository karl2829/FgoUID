# -*- coding: utf-8 -*-
"""我的通关：登录快照 userQuest 的通关次数排行（前 20）。

同步/导入时把 ``userQuest`` 压成 ``meta["quest_clear"]``：只存去重后的总数和
前 20 条 ``{quest_id, n}``，不保存整份原始行。查询时用只读的 ``quest_names``
补副本名 / 类型 / 章节；含名称缺失时保留行并显示 ``未知副本 #ID``。
"""
from __future__ import annotations

import sqlite3

from .db import DB_PATH

MAX_ROWS = 20

QUEST_TYPE_CN = {
    "main": "主线",
    "free": "自由本",
    "event": "活动",
    "friendship": "羁绊",
    "warBoard": "战线",
    "autoExecute": "自动",
}


def extract_quest_clear(rep: dict | None, limit: int = MAX_ROWS) -> dict:
    """从 topLogin 快照提取通关排行：只留 clearNum > 0，同 questId 取最大。"""
    counts: dict[int, int] = {}
    for row in (rep or {}).get("userQuest") or []:
        if not isinstance(row, dict):
            continue
        try:
            qid = int(row.get("questId") or 0)
            n = int(row.get("clearNum") or 0)
        except (TypeError, ValueError):
            continue
        if qid <= 0 or n <= 0:
            continue
        if n > counts.get(qid, 0):
            counts[qid] = n
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    top = [{"quest_id": qid, "n": n} for qid, n in ordered[:max(0, int(limit))]]
    return {"total": len(ordered), "top": top}


def _load_quest_rows(ids: list[int]) -> dict[int, dict]:
    if not ids:
        return {}
    try:
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            marks = ",".join("?" * len(ids))
            rows = con.execute(
                f"SELECT id, name, type, war FROM quest_names WHERE id IN ({marks})",
                ids).fetchall()
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return {}
    out = {}
    for qid, name, typ, war in rows:
        try:
            qid_int = int(qid)
        except (TypeError, ValueError):
            continue
        out[qid_int] = {
            "name": str(name or "").strip(),
            "type": str(typ or "").strip(),
            "war": str(war or "").strip(),
        }
    return out


def _war_text(war: str) -> str:
    return " · ".join(part.strip() for part in
                      str(war or "").replace("\r\n", "\n").split("\n")
                      if part.strip())


def _type_label(typ: str, name: str, war: str) -> str:
    """普通副本按 type 映射；戴冠战/团体战只换类型标签，不聚合。"""
    flat = str(war or "").replace("\r\n", "\n").strip()
    nm = str(name or "")
    if flat.startswith("冠位戴冠战") or nm.startswith("冠位"):
        return "戴冠战"
    if flat.startswith("终章") and "追忆战" in nm:
        return "团体战"
    return QUEST_TYPE_CN.get(typ, typ or "副本")


def _battle_events(profile: dict | None) -> list[dict]:
    """从 model.battles 取冠位戴冠战/终章团体战（与年终总结同一份汇总）。"""
    battles = (profile or {}).get("battles")
    if not isinstance(battles, dict):
        return []
    out = []
    for ev in battles.get("events") or []:
        if not isinstance(ev, dict):
            continue
        classes = []
        for c in ev.get("classes") or []:
            if not isinstance(c, dict):
                continue
            try:
                count = int(c.get("count") or 0)
            except (TypeError, ValueError):
                count = 0
            classes.append({
                "key": str(c.get("key") or ""),
                "name": str(c.get("name") or ""),
                "short": str(c.get("short") or ""),
                "count": count,
            })
        out.append({
            "key": str(ev.get("key") or ""),
            "title": str(ev.get("title") or ""),
            "clears": int(ev.get("clears") or 0),
            "classes": classes,
        })
    return out


def build(meta: dict | None, saved_at: int = 0, owner: dict | None = None,
          limit: int = MAX_ROWS, profile: dict | None = None) -> dict:
    """构造我的通关模型；旧档没有 ``meta.quest_clear`` 返回 ``missing``。"""
    meta = meta or {}
    raw = meta.get("quest_clear")
    if not isinstance(raw, dict):
        return {"missing": True, "rows": [], "total": 0, "shown": 0,
                "max_n": 0, "saved_at": int(saved_at or 0), "owner": owner or {}}
    top = raw.get("top")
    top = top if isinstance(top, list) else []
    events = _battle_events(profile)
    event_keys = {ev.get("key") for ev in events}
    parsed = []
    for entry in top:
        if not isinstance(entry, dict):
            continue
        try:
            qid = int(entry.get("quest_id") or 0)
            n = int(entry.get("n") or 0)
        except (TypeError, ValueError):
            continue
        if qid > 0 and n > 0:
            parsed.append((qid, n))
    names = _load_quest_rows([qid for qid, _ in parsed])
    normal_candidates = []
    for qid, n in parsed:
        meta_row = names.get(qid) or {}
        typ = str(meta_row.get("type") or "")
        name = str(meta_row.get("name") or f"未知副本 #{qid}")
        raw_war = str(meta_row.get("war") or "")
        label = _type_label(typ, name, raw_war)
        # 戴冠战/团体战由下面逐职阶条目代表，避免同类单关重复上榜
        if (label == "戴冠战" and "crown" in event_keys) or (
                label == "团体战" and "raid" in event_keys):
            continue
        normal_candidates.append(({
            "rank": 0,
            "quest_id": qid,
            "n": n,
            "name": name,
            "type": typ,
            "type_label": label,
            "war": _war_text(raw_war),
            "known": bool(meta_row.get("name")),
        }, (0, qid)))
    normal_candidates.sort(key=lambda item: (-item[0]["n"], item[1]))
    normal_candidates = normal_candidates[:max(0, int(limit))]
    candidates = list(normal_candidates)
    labels_by_key = {"crown": ("戴冠战", "冠位戴冠战"), "raid": ("团体战", "终章团体战")}
    for eidx, ev in enumerate(events):
        key = ev.get("key") or ""
        type_label, war = labels_by_key.get(
            key, (ev.get("title") or key, ev.get("title") or key))
        for cidx, c in enumerate(ev.get("classes") or []):
            n = int(c.get("count") or 0)
            if n <= 0:
                continue
            name = (c.get("name") or c.get("short") or c.get("key")
                    or ev.get("title") or key)
            candidates.append(({
                "rank": 0,
                "quest_id": 0,
                "n": n,
                "name": str(name),
                "type": key,
                "type_label": type_label,
                "war": war,
                "known": True,
                "special": True,
            }, (1, eidx, cidx)))
    candidates.sort(key=lambda item: (-item[0]["n"], item[1]))
    rows = []
    for i, (row, _order) in enumerate(candidates, 1):
        row["rank"] = i
        rows.append(row)
    try:
        total = int(raw.get("total") or 0)
    except (TypeError, ValueError):
        total = 0
    total = max(total, len(rows))
    return {
        "missing": False,
        "rows": rows,
        "total": total,
        "shown": len(rows),
        "max_n": max((r["n"] for r in rows), default=0),
        "limit": limit,
        "saved_at": int(saved_at or 0),
        "owner": owner or {},
    }

def text(model: dict) -> str:
    if model.get("missing"):
        return ("通关数据还没同步（这是新加的字段）。\n"
                "发一次 fgo刷新 就有了（或重新 fgo登录 / fgo导入）。")
    rows = model.get("rows") or []
    if not rows:
        return "还没有通关记录。"
    owner = model.get("owner") or {}
    name = owner.get("name") or "未知御主"
    uid = owner.get("uid") or "未知"
    lines = [f"【我的通关】{name}　UID {uid}",
             f"按通关次数从高到低 · 展示 {model.get('shown', 0)} / 共 {model.get('total', 0)} 个"]
    for r in rows:
        sub = r.get("war") or ""
        tail = f"{r['name']}　{sub}" if sub else r["name"]
        lines.append(
            f"{r['rank']}. [{r.get('type_label') or '副本'}] {tail}　{r['n']:,} 次")
    return "\n".join(lines)

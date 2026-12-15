# -*- coding: utf-8 -*-
"""特攻从者 / 目标（只读 fgo.db 的 tokou_entities、tokou_targets）。"""
from __future__ import annotations

import json

from .db import _conn


def _loads(raw) -> dict:
    try:
        v = json.loads(raw or "{}")
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def list_servants() -> list[dict]:
    con = _conn()
    try:
        rows = con.execute(
            "SELECT data FROM tokou_entities ORDER BY collection_no, id").fetchall()
    finally:
        con.close()
    return [_loads(r["data"]) for r in rows if _loads(r["data"])]


def _targets_for(keys: list[str]) -> dict[str, dict]:
    if not keys:
        return {}
    con = _conn()
    try:
        marks = ",".join("?" for _ in keys)
        rows = con.execute(
            f"SELECT key, data FROM tokou_targets WHERE key IN ({marks})", tuple(keys)
        ).fetchall()
    finally:
        con.close()
    out = {}
    for r in rows:
        t = _loads(r["data"])
        if t:
            out[str(t.get("key") or r["key"])] = t
    return out


def for_servant(sid: str) -> dict | None:
    sid = str(sid or "")
    if not sid:
        return None
    con = _conn()
    try:
        row = con.execute(
            "SELECT data FROM tokou_entities WHERE id = ?", (sid,)).fetchone()
        if not row:
            return None
        item = _loads(row["data"])
        sv = con.execute(
            "SELECT id, name_cn, rarity, servant_class FROM servant_entities WHERE id = ?",
            (sid,)).fetchone()
    finally:
        con.close()
    if not item:
        return None
    keys = list(item.get("target_groups") or [])
    targets = _targets_for(keys)
    return {
        "item": item,
        "targets": targets,
        "servant": {
            "id": sid,
            "name": str((sv["name_cn"] if sv else "") or item.get("name") or ""),
            "rarity": int((sv["rarity"] if sv else 0) or 0),
            "class": str((sv["servant_class"] if sv else "") or item.get("class") or ""),
        },
    }


def parse_target_query(query: str) -> str | None:
    """简化式 fgo<从者名/别名>特攻对象 → 从者查询词；不是该写法返回 None。"""
    q = (query or "").strip(" 　·・,，。")
    if not q.endswith("特攻对象") or len(q) <= 4:
        return None
    base = q[:-4].strip(" 　·・,，。")
    return base or None


def group_sources(item: dict, group_key: str) -> list[tuple[str, str]]:
    out = []
    for a in item.get("attacks") or []:
        if group_key in (a.get("target_groups") or []):
            pair = (str(a.get("source") or ""), str(a.get("title") or ""))
            if pair not in out:
                out.append(pair)
    return out


def _group_servants(servants: list[dict]):
    groups = {}
    for s in servants:
        key = ((int(s.get("class_rank")) if s.get("class_rank") is not None else 999), str(s.get("class") or "unknown"))
        groups.setdefault(key, []).append(s)
    return [(k, groups[k]) for k in sorted(groups)]


def _tag_text(item: dict) -> str:
    tags = []
    if item.get("universal"):
        tags.append("万物")
    if item.get("multiple"):
        tags.append("多重")
    return "".join(f"[{t}]" for t in tags)


def format_list(items: list[dict]) -> str:
    if not items:
        return "尚未同步特攻数据。"
    u = sum(1 for x in items if x.get("universal"))
    m = sum(1 for x in items if x.get("multiple"))
    lines = [f"【特攻从者】{len(items)} 位（万物 {u} · 多重 {m}）"]
    for (_, cls), rows in _group_servants(items):
        cls_cn = rows[0].get("class_cn") or cls
        names = []
        for it in rows:
            extra = "*" if it.get("jp_only") else ""
            names.append(f"{it.get('name', '')}(#{it.get('collection_no')}){extra}{_tag_text(it)}")
        lines.append(f"{cls_cn}（{len(rows)}）：" + "、".join(names))
    if any(x.get("jp_only") for x in items):
        lines.append("（* = 仅日服实装；[万物] = 状态特攻特殊分类；[多重] = 2 个以上目标组）")
    lines.append("查对象：fgo从者特攻对象 <从者> 或 fgo<从者>特攻对象")
    return "\n".join(lines)


def format_targets(model: dict) -> str:
    if not model:
        return "未找到从者特攻信息。"
    item = model.get("item") or {}
    targets = model.get("targets") or {}
    sv = model.get("servant") or {}
    head = (f"【从者特攻对象】{item.get('name', sv.get('name', ''))}"
            f"（{item.get('class_cn', '')} · No.{item.get('collection_no', '')}）")
    lines = [head]
    tags = []
    if item.get("universal"):
        tags.append("万物特攻")
    if item.get("multiple"):
        tags.append("多重特攻")
    if tags:
        lines.append("标签：" + "、".join(tags))
    for g in item.get("target_groups") or []:
        t = targets.get(g) or {}
        if not t:
            continue
        srcs = group_sources(item, g)
        src_txt = "、".join(
            f"{'宝具' if s == 'np' else '技能'}「{title}」" for s, title in srcs)
        line = f"〔{t.get('name', g)}〕"
        if src_txt:
            line += f"（{src_txt}）"
        lines.append(line)
        kind = t.get("kind")
        if kind in ("trait", "condition") and t.get("servants"):
            for (_, cls), rows in _group_servants(t["servants"]):
                cls_cn = rows[0].get("class_cn") or cls
                names = []
                for s in rows:
                    note = str(s.get("note") or "")
                    mark = ""
                    if s.get("jp_only"):
                        mark += "*"
                    if "仅部分形态" in note:
                        mark += "[部分形态]"
                    if "Mooncell" in note:
                        mark += "[Mooncell补充]"
                    names.append(f"{s.get('name', '')}(#{s.get('collection_no')}){mark}")
                lines.append(f"  {cls_cn}（{len(rows)}）：" + "、".join(names))
        elif kind == "state":
            if item.get("universal") and g in (item.get("universal_states") or []):
                lines.append("  万物特攻：自身可对敌方附加该状态，任意敌人均可成为对象。")
                note = item.get("universal_note") or ""
                if note:
                    lines.append(f"  {note}")
            else:
                lines.append("  " + str(t.get("note") or "状态特攻；无固定从者列表"))
        elif t.get("note"):
            lines.append("  " + str(t["note"]))
        else:
            lines.append("  无匹配从者。")
    return "\n".join(lines)


def format_targets_plain(model: dict) -> str:
    """给卡片/测试使用的纯文本摘要（保持与 format_targets 同源）。"""
    return format_targets(model)

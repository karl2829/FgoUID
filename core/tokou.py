# -*- coding: utf-8 -*-
"""特攻从者 / 目标（只读 fgo.db 的 tokou_entities、tokou_targets）。"""
from __future__ import annotations

import json

from .db import _conn
from .parsing import (FILTER_HINT, MAX_SERVANTS, class_filter_label,
                      select_servants)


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


def format_list(items: list[dict], cls_key: str | None = None,
                cls_label: str | None = None) -> str:
    if not items:
        return "尚未同步特攻数据。"
    sel = select_servants(items, cls_key, MAX_SERVANTS)
    label = cls_label or sel.get("cls_label") or ""
    rows = sel["servants"]
    u = sum(1 for x in rows if x.get("universal"))
    m = sum(1 for x in rows if x.get("multiple"))
    if sel["truncated"]:
        head = (f"【特攻从者】共 {sel['matched']} 位 · 仅展示前 {sel['shown']} 位"
                f"（本页万物 {u} · 多重 {m}）")
    elif cls_key:
        head = f"【特攻从者】仅看 {label}：{sel['matched']} 位（万物 {u} · 多重 {m}）"
    else:
        head = f"【特攻从者】{sel['matched']} 位（万物 {u} · 多重 {m}）"
    lines = [head]
    if sel["truncated"]:
        lines.append(
            f"⚠ 未展示完全：另有 {sel['hidden']} 位未展示；可按职阶筛选：{FILTER_HINT}")
    elif cls_key:
        lines.append(
            f"已按职阶筛选：{label}（该清单共 {sel['total']} 位，"
            f"其余 {max(0, sel['total'] - sel['matched'])} 位未展示）；职阶筛选：{FILTER_HINT}")
    if not rows:
        lines.append("该职阶没有特攻从者。" if cls_key else "暂无特攻从者。")
    for (_, cls), group_rows in _group_servants(rows):
        cls_cn = group_rows[0].get("class_cn") or cls
        names = []
        for it in group_rows:
            extra = "*" if it.get("jp_only") else ""
            names.append(f"{it.get('name', '')}(#{it.get('collection_no')}){extra}{_tag_text(it)}")
        lines.append(f"{cls_cn}（{len(group_rows)}）：" + "、".join(names))
    if any(x.get("jp_only") for x in rows):
        lines.append("（* = 仅日服实装；[万物] = 状态特攻特殊分类；[多重] = 2 个以上目标组）")
    lines.append("查某从者的特攻对象：fgo从者特攻 <从者> [职阶]")
    return "\n".join(lines)


def filtered_target_groups(model: dict, cls_key: str | None = None,
                           limit: int = MAX_SERVANTS) -> dict:
    """按职阶筛选并截断目标的命中从者（每个目标组最多 limit 位）。"""
    item = model.get("item") or {}
    targets = model.get("targets") or {}
    groups = []
    truncated = []
    for g in item.get("target_groups") or []:
        t = targets.get(g) or {}
        if not t:
            continue
        kind = t.get("kind")
        sel = None
        if kind in ("trait", "condition"):
            sel = select_servants(t.get("servants") or [], cls_key, limit)
            if sel["truncated"]:
                truncated.append(str(t.get("name") or g))
        groups.append({
            "key": g, "target": t, "kind": kind, "sel": sel,
            "sources": group_sources(item, g),
        })
    return {
        "groups": groups, "truncated": truncated, "cls_key": cls_key or "",
        "cls_label": class_filter_label(cls_key) if cls_key else "",
    }


def format_targets(model: dict, cls_key: str | None = None,
                   cls_label: str | None = None) -> str:
    if not model:
        return "未找到从者特攻信息。"
    item = model.get("item") or {}
    sv = model.get("servant") or {}
    info = filtered_target_groups(model, cls_key)
    label = cls_label or info.get("cls_label") or ""
    head = (f"【从者特攻】{item.get('name', sv.get('name', ''))}"
            f"（{item.get('class_cn', '')} · No.{item.get('collection_no', '')}）")
    lines = [head]
    tags = []
    if item.get("universal"):
        tags.append("万物特攻")
    if item.get("multiple"):
        tags.append("多重特攻")
    if tags:
        lines.append("标签：" + "、".join(tags))
    if cls_key:
        lines.append(f"已按职阶筛选：{label}（其他职阶未展示）")
    if info["truncated"]:
        lines.append(
            f"⚠ 以下目标超过 {MAX_SERVANTS} 位，仅展示前 {MAX_SERVANTS} 位："
            + "、".join(info["truncated"])
            + f"；职阶筛选：{FILTER_HINT}")
    for ginfo in info["groups"]:
        t = ginfo["target"]
        g = ginfo["key"]
        kind = ginfo["kind"]
        srcs = ginfo["sources"]
        src_txt = "、".join(
            f"{'宝具' if s == 'np' else '技能'}「{title}」" for s, title in srcs)
        line = f"〔{t.get('name', g)}〕"
        if src_txt:
            line += f"（{src_txt}）"
        if ginfo["sel"] is not None:
            sel = ginfo["sel"]
            line += f"　{sel['matched']} 位"
            if sel["truncated"]:
                line += f"（仅展示前 {sel['shown']} 位）"
        lines.append(line)
        if kind in ("trait", "condition"):
            sel = ginfo["sel"]
            if not sel["servants"]:
                lines.append("  该职阶无匹配从者。" if cls_key else "  无匹配从者。")
            for (_, cls), group_rows in _group_servants(sel["servants"]):
                cls_cn = group_rows[0].get("class_cn") or cls
                names = []
                for s in group_rows:
                    note = str(s.get("note") or "")
                    mark = ""
                    if s.get("jp_only"):
                        mark += "*"
                    if "仅部分形态" in note:
                        try:
                            from .db import form_labels_from_note
                            flabel = form_labels_from_note(s.get("id"), note)
                        except Exception:
                            flabel = ""
                        mark += f"[{flabel}]" if flabel else "[部分形态]"
                    if "Mooncell" in note:
                        mark += "[Mooncell补充]"
                    names.append(f"{s.get('name', '')}(#{s.get('collection_no')}){mark}")
                lines.append(f"  {cls_cn}（{len(group_rows)}）：" + "、".join(names))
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


def format_targets_plain(model: dict, cls_key: str | None = None,
                         cls_label: str | None = None) -> str:
    """给卡片/测试使用的纯文本摘要（保持与 format_targets 同源）。"""
    return format_targets(model, cls_key, cls_label)

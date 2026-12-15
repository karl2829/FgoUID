# -*- coding: utf-8 -*-
"""特性索引 / 成员（只读 fgo.db 的 trait_entities）。"""
from __future__ import annotations

import json

from .db import _conn


def _rows():
    con = _conn()
    try:
        return con.execute(
            "SELECT key, ord, name, aliases, kind, count, jp_only, data"
            " FROM trait_entities ORDER BY ord, key").fetchall()
    finally:
        con.close()


def _meta_values():
    try:
        con = _conn()
        try:
            rows = con.execute("SELECT key, value FROM trait_meta").fetchall()
            return {str(r["key"]): str(r["value"] or "") for r in rows}
        finally:
            con.close()
    except Exception:
        return {}


def _aliases(raw) -> list[str]:
    try:
        v = json.loads(raw or "[]")
        return [str(x) for x in v] if isinstance(v, list) else []
    except Exception:
        return []


def _full(row) -> dict:
    try:
        it = json.loads(row["data"] or "{}")
    except Exception:
        it = {}
    if not isinstance(it, dict):
        it = {}
    if not it:
        it = {
            "key": row["key"], "name": row["name"], "aliases": _aliases(row["aliases"]),
            "kind": row["kind"], "count": int(row["count"] or 0),
            "jp_only": int(row["jp_only"] or 0), "servants": [],
        }
    return it


def index() -> list[dict]:
    """特性索引（按契约顺序）。"""
    out = []
    for row in _rows():
        out.append({
            "key": row["key"], "name": row["name"],
            "aliases": _aliases(row["aliases"]), "kind": row["kind"],
            "count": int(row["count"] or 0), "jp_only": int(row["jp_only"] or 0),
        })
    return out


def total_servants() -> int:
    raw = _meta_values().get("counts") or "{}"
    try:
        return int((json.loads(raw) or {}).get("servants") or 0)
    except Exception:
        return 0


def _norm(s: str) -> str:
    return (s or "").replace("（", "(").replace("）", ")").strip()


def parse_query(query: str) -> tuple[str, list[str]] | None:
    """解析「持有<特性>从者」「<特性>从者」；返回 (原 query, 候选名列表)。

    先试完整原文，兼容特性名本身以「从者」结尾（兽科从者 / Saber职阶从者）；
    再拆「持有」前缀 / 尾「从者」；最后试「持有…从者」中间的整串。
    """
    q = (query or "").strip(" 　·・,，。")
    if not q.endswith("从者") or len(q) <= 2:
        return None
    if not q.startswith("持有") and q in ("从者", "特攻从者"):
        return None
    out: list[str] = []

    def add(v: str) -> None:
        v = v.strip(" 　·・,，。")
        if v and v not in out:
            out.append(v)

    add(q)
    base = q[:-2]
    add(base)
    if base.startswith("持有"):
        add(base[2:])
    if q.startswith("持有"):
        add(q[2:])
    return (q, out) if out else None


def find(query: str) -> dict | None:
    """按特性名 / key / 别名精确查；不做模糊匹配。"""
    q = (query or "").strip()
    if not q:
        return None
    rows = _rows()
    for row in rows:
        if q == row["name"] or q == row["key"]:
            return _full(row)
    for row in rows:
        if q in _aliases(row["aliases"]):
            return _full(row)
    qn = _norm(q)
    for row in rows:
        if qn == _norm(row["name"]) or qn in {_norm(a) for a in _aliases(row["aliases"])}:
            return _full(row)
    return None


def _group_servants(servants: list[dict]) -> list[tuple[tuple, list[dict]]]:
    groups = {}
    for s in servants:
        key = ((int(s.get("class_rank")) if s.get("class_rank") is not None else 999), str(s.get("class") or "unknown"))
        groups.setdefault(key, []).append(s)
    return [(k, groups[k]) for k in sorted(groups)]


def format_index(items: list[dict]) -> str:
    if not items:
        return "尚未同步特性数据。"
    lines = [f"【特性索引】共 {len(items)} 个特性"]
    for i in range(0, len(items), 4):
        chunk = items[i:i + 4]
        lines.append("　".join(f"{it['name']}（{it['count']}）" for it in chunk))
    lines.append("查持有某特性的从者：fgo持有<特性>从者 或 fgo<特性>从者")
    return "\n".join(lines)


def format_members(item: dict) -> str:
    if not item:
        return "未找到特性。"
    jp = int(item.get("jp_only") or 0)
    head = f"【特性：{item.get('name', '')}】{int(item.get('count') or 0)} 位从者"
    if jp:
        head += f"（仅日服 {jp} 位）"
    lines = [head]
    servants = item.get("servants") or []
    if not servants:
        lines.append("暂无收录从者。")
    for (_, cls), rows in _group_servants(servants):
        cls_cn = rows[0].get("class_cn") or cls
        names = []
        for s in rows:
            extra = ""
            if s.get("jp_only"):
                extra += "*"
            note = str(s.get("note") or "")
            if "仅部分形态" in note:
                extra += "[部分形态]"
            if "Mooncell" in note:
                extra += "[Mooncell补充]"
            names.append(f"{s.get('name', '')}(#{s.get('collection_no')}){extra}")
        lines.append(f"{cls_cn}（{len(rows)}）：" + "、".join(names))
    if jp:
        lines.append("（* = 仅日服实装；[部分形态] = 仅特定灵基/灵衣拥有）")
    lines.append("查其他特性：fgo特性索引")
    return "\n".join(lines)


def format_as_index_item(item: dict) -> str:
    """调试/测试用：单个索引条目。"""
    return f"{item.get('name', '')}（{item.get('count', 0)}）"

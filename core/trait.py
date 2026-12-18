# -*- coding: utf-8 -*-
"""特性索引 / 成员（只读 fgo.db 的 trait_entities）。"""
from __future__ import annotations

import json

from .db import _conn
from .class_names import class_cn as _class_cn, trait_name as _trait_name
from .parsing import FILTER_HINT, MAX_SERVANTS, select_servants, split_class_filter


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


# 特性索引里不展示的特性（稳定 key；仍可正常按名查询）
HIDDEN_INDEX_KEYS = frozenset({
    "classBeastIV", "classBeastIIIL", "classBeastIIIR", "classBeastI",
    "classBeastII", "classMoonCancer", "saberClassServant",
    "classLoreGrandCaster", "classUOlgaMarieGrand",
    "combo:attributeStar|alignmentEvil", "hasCostume", "livingHuman",
    "combo:alignmentChaotic+standardClassServant", "classUOlgaMarieFlare",
    "combo:alignmentLawful+alignmentGood", "combo:alignmentLawful+genderFemale",
})


def index(include_hidden: bool = False) -> list[dict]:
    """特性索引（按契约顺序）；默认隐藏常用/可另查项。"""
    out = []
    for row in _rows():
        if not include_hidden and row["key"] in HIDDEN_INDEX_KEYS:
            continue
        out.append({
            "key": row["key"], "name": row["name"],
            "aliases": _aliases(row["aliases"]), "kind": row["kind"],
            "count": int(row["count"] or 0), "jp_only": int(row["jp_only"] or 0),
        })
    return out


def hidden_count() -> int:
    return sum(1 for row in _rows() if row["key"] in HIDDEN_INDEX_KEYS)


def total_traits() -> int:
    return len(_rows())


def display_name(it: dict) -> str:
    name = _trait_name(it.get("name") or "")
    aliases = [_trait_name(a) for a in (it.get("aliases") or [])]
    return f"{name}（{'／'.join(aliases)}）" if aliases else name


def total_servants() -> int:
    raw = _meta_values().get("counts") or "{}"
    try:
        return int((json.loads(raw) or {}).get("servants") or 0)
    except Exception:
        return 0


def _norm(s: str) -> str:
    return (s or "").replace("（", "(").replace("）", ")").strip()


def parse_query(query: str):
    """解析「fgo<特性>特性从者 [职阶]」→ (特性查询词, 筛选键, 筛选标签)。"""
    q = (query or "").strip(" 　·・,，。")
    rest, cls_key, cls_label = split_class_filter(q)
    if not rest.endswith("特性从者") or len(rest) <= 4:
        return None
    base = rest[:-4].strip(" 　·・,，。")
    return (base, cls_key, cls_label) if base else None


def find(query: str) -> dict | None:
    """按特性名 / key / 别名精确查；不做模糊匹配。"""
    q = (query or "").strip()
    if not q:
        return None
    rows = _rows()
    for row in rows:
        if q == row["name"] or q == row["key"] or q == _trait_name(row["name"]):
            return _full(row)
    for row in rows:
        if q in _aliases(row["aliases"]):
            return _full(row)
    qn = _norm(q)
    for row in rows:
        if (qn == _norm(row["name"]) or qn == _norm(_trait_name(row["name"]))
                or qn in {_norm(a) for a in _aliases(row["aliases"])}):
            return _full(row)
    # 别名未命中时，省略尾部「从者」再试一次
    if not q.endswith("从者"):
        return find(q + "从者")
    return None


def _group_servants(servants: list[dict]) -> list[tuple[tuple, list[dict]]]:
    groups = {}
    for s in servants:
        key = ((int(s.get("class_rank")) if s.get("class_rank") is not None else 999), str(s.get("class") or "unknown"))
        groups.setdefault(key, []).append(s)
    return [(k, groups[k]) for k in sorted(groups)]


def format_index(items: list[dict], hidden: int = 0,
                 total_servants: int = 0) -> str:
    if not items:
        return "尚未同步特性数据。"
    hidden = int(hidden or 0)
    total = len(items) + hidden
    head = f"【特性索引】共 {total} 个特性"
    if hidden:
        head += f"（未展示 {hidden} 个）"
    if total_servants:
        head += f" · 收录 {total_servants} 位从者"
    lines = [head]
    for i in range(0, len(items), 4):
        chunk = items[i:i + 4]
        lines.append("　".join(
            f"{display_name(it)}（{it['count']}）" for it in chunk))
    lines.append("查持有某特性的从者：fgo从者特性 <特性> [职阶] / fgo<特性>特性从者 [职阶]")
    if hidden:
        lines.append("未展示的特性仍可按名查询；职阶筛选：" + FILTER_HINT)
    return "\n".join(lines)


def format_members(item: dict, cls_key: str | None = None,
                   cls_label: str | None = None) -> str:
    if not item:
        return "未找到特性。"
    sel = select_servants(item.get("servants") or [], cls_key, MAX_SERVANTS)
    label = cls_label or sel.get("cls_label") or ""
    if cls_key:
        head = (f"【特性：{_trait_name(item.get('name', ''))}】仅看 {label}："
                f"{sel['matched']} 位（共 {sel['total']} 位）")
    else:
        head = f"【特性：{_trait_name(item.get('name', ''))}】{sel['matched']} 位从者"
    jp = int(item.get("jp_only") or 0)
    if jp and not cls_key:
        head += f"（仅日服 {jp} 位）"
    lines = [head]
    if sel["truncated"]:
        lines.append(
            f"⚠ 未展示完全：仅显示前 {sel['shown']} 位（符合条件 {sel['matched']} 位，"
            f"另有 {sel['hidden']} 位未展示）；职阶筛选：{FILTER_HINT}")
    elif cls_key:
        lines.append(
            f"已按职阶筛选：{label}（该特性共 {sel['total']} 位，"
            f"其余 {max(0, sel['total'] - sel['matched'])} 位未展示）；"
            f"可换用其他职阶筛选：{FILTER_HINT}")
    if not sel["servants"]:
        lines.append("该职阶没有持有此特性的从者。" if cls_key else "暂无收录从者。")
    for (_, cls), rows in _group_servants(sel["servants"]):
        cls_cn = _class_cn(cls, rows[0].get("class_cn"))
        names = []
        for s in rows:
            extra = ""
            if s.get("jp_only"):
                extra += "*"
            note = str(s.get("note") or "")
            if "仅部分形态" in note:
                try:
                    from .db import form_labels_from_note
                    flabel = form_labels_from_note(s.get("id"), note)
                except Exception:
                    flabel = ""
                extra += f"[{flabel}]" if flabel else "[部分形态]"
            if "Mooncell" in note:
                extra += "[Mooncell补充]"
            names.append(f"{s.get('name', '')}(#{s.get('collection_no')}){extra}")
        lines.append(f"{cls_cn}（{len(rows)}）：" + "、".join(names))
    if jp and not cls_key:
        lines.append("（* = 仅日服实装；[] 内为仅特定战斗形象拥有的形态）")
    lines.append("查其他特性：fgo特性")
    return "\n".join(lines)


def format_as_index_item(item: dict) -> str:
    """调试/测试用：单个索引条目。"""
    return f"{_trait_name(item.get('name', ''))}（{item.get('count', 0)}）"

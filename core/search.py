# -*- coding: utf-8 -*-
"""统一检索：一条查询词同时试「从者（含自定义别名）/ 礼装 / 御主衣服」三个维度。

给 ``fgo<任意词>`` 用：先查用户自定义别名（精确命中，优先级最高），
再按内置数据查三类；跨类型命中时由调用方用 ``pick_default`` 取默认项。
默认口径：从者 → 礼装 → 御主衣服；同类型内图鉴编号小的（本体）优先。

优先级别搞混：别名是「用户说了算」的，所以放在最前面；
内置数据内部保持 从者 → 礼装 → 御主衣服 的顺序。
"""
from __future__ import annotations

from . import aliases as alias_store
from .db import (
    CLASS_CN,
    alias_types,
    find_ces,
    find_mystic_codes,
    find_servants,
    load_entity,
    sort_default,
)

TYPE_CN = {"servant": "从者", "ce": "礼装", "mystic": "御主衣服"}
TYPE_ORDER = ("servant", "ce", "mystic")

_SEARCHERS = (
    ("servant", find_servants),
    ("ce", find_ces),
    ("mystic", find_mystic_codes),
)


def _search(etype: str, q: str, allow_cno: bool) -> list:
    if etype == "servant":
        return find_servants(q, allow_cno=allow_cno)
    if etype == "ce":
        return find_ces(q, allow_cno=allow_cno)
    return find_mystic_codes(q)


def resolve(query: str, scope: str, allow_cno: bool = True) -> list[tuple[str, list]]:
    """返回 [(类型, 命中行列表)]；空列表表示没命中。

    ``allow_cno=False`` 给自由查询 ``fgo<词>`` 用：数字只当名称/别名，不查图鉴编号。
    """
    q = (query or "").strip()
    if not q:
        return []

    hit = alias_store.find(scope, q)
    if hit:
        row = load_entity(hit.get("type", ""), hit.get("id", ""))
        if row:
            return [(hit["type"], [row])]

    # 内置别名精确命中（如「宝石翁」→礼装、「迦勒底」→御主衣服）优先，
    # 否则「摩根」会同时命中从者和礼装「摩根尼亚物语」，用户没法用
    hit_types = alias_types(q)
    if len(hit_types) == 1:
        etype = next(iter(hit_types))
        if etype in dict(_SEARCHERS):
            rows = _search(etype, q, allow_cno)
            if rows:
                return [(etype, rows)]

    out: list[tuple[str, list]] = []
    for etype, _searcher in _SEARCHERS:
        try:
            rows = _search(etype, q, allow_cno)
        except Exception:
            rows = []
        if rows:
            out.append((etype, rows))

    # 不在这里做跨类型 exact 过滤：类型优先级统一由 pick_default 决定
    # （从者 > 礼装 > 御主衣服；同类型内图鉴编号小的是本体）。
    return out


def pick_default_row(etype: str, rows):
    """同类型内取默认行：按图鉴编号/数字 ID 升序的第一个；空返回 None。"""
    ordered = sort_default(etype, rows)
    return ordered[0] if ordered else None


def pick_default(matches):
    """从 resolve() 的多类型结果里取默认项，返回 (etype, row) 或 None。

    类型优先：从者 → 礼装 → 御主衣服；同类型内按 sort_default（本体优先）。
    """
    groups: dict[str, list] = {}
    for etype, rows in matches or []:
        if rows:
            groups.setdefault(etype, []).extend(rows)
    for etype in TYPE_ORDER:
        rows = groups.get(etype)
        if rows:
            row = pick_default_row(etype, rows)
            if row is not None:
                return etype, row
    for etype, rows in matches or []:
        if rows:
            return etype, rows[0]
    return None


def resolve_default(query: str, scope: str, allow_cno: bool = False):
    """resolve + pick_default 的便捷入口；无命中返回 None。"""
    return pick_default(resolve(query, scope, allow_cno=allow_cno))


def _get(row, key, default=""):
    """sqlite3.Row 和 dict 都兼容。"""
    try:
        return row[key]
    except Exception:
        return default


def entity_name(etype: str, row) -> str:
    return _get(row, "name")


def describe_hit(etype: str, row) -> str:
    """候选行的一行描述（带类型标签）。"""
    tag = TYPE_CN.get(etype, etype)
    name = _get(row, "name")
    if etype == "servant":
        klass = str(_get(row, "servant_class") or "").lower()
        from .stars import text as _star_text

        stars = _star_text(_get(row, "rarity", 0))
        return f"{tag}｜{klass.capitalize()} {stars}｜{name}"
    if etype == "ce":
        from .stars import text as _star_text

        stars = _star_text(_get(row, "rarity", 0))
        return f"{tag}｜{stars} COST {_get(row, 'cost')}｜{name}"
    return f"{tag}｜{name}"


def hint_for(etype: str, row) -> str:
    """可直接复制的精确指令。"""
    name = _get(row, "name")
    if etype == "servant":
        klass = str(_get(row, "servant_class") or "").lower()
        cn = CLASS_CN.get(klass, klass)
        return f"fgo从者 {cn} {int(_get(row, 'rarity', 0) or 0)}星 {name}"
    if etype == "ce":
        return f"fgo礼装 {name}"
    return f"fgo御主衣服 {name}"

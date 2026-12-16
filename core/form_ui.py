# -*- coding: utf-8 -*-
"""战斗形象标签的紧凑展示：一个形态组合只占一个编号。

- 只命中单个阶段时，①/②/③ 固定对应「战斗形象第1/2/3阶段」，不需要看注释；
- 其余任何形态组合（多阶段、灵衣、特殊形态等）视为一种组合，从 ④ 起依次编号；
- 右上角只显示一个编号；图例里把该组合包含的全部形态说明写全。
- 全形态都满足条件时不显示任何编号（调用方不传标签即可）。
"""
from __future__ import annotations

import re

CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_STAGE_RE = re.compile(r"^战斗形象「第(\d+)阶段」$")


def marker(index: int) -> str:
    i = int(index)
    if 0 <= i < len(CIRCLED):
        return CIRCLED[i]
    return f"({i + 1})"


def _uniq(labels) -> list[str]:
    out: list[str] = []
    for raw in labels or ():
        lab = str(raw or "").strip()
        if lab and lab not in out:
            out.append(lab)
    return out


def pattern_key(labels) -> tuple:
    """形态组合键：单阶段为 ('stage', N)，其余为 ('forms', 完整标签有序元组)。"""
    labs = _uniq(labels)
    if not labs:
        return ()
    if len(labs) == 1:
        m = _STAGE_RE.match(labs[0])
        if m and int(m.group(1)) in (1, 2, 3):
            return ("stage", int(m.group(1)))
    return ("forms", tuple(labs))


def assign_pattern_markers(label_lists) -> dict[tuple, str]:
    """给本组/本区出现的形态组合分配编号；相同组合共用编号。"""
    out: dict[tuple, str] = {}
    nxt = 3
    for labels in label_lists or ():
        key = pattern_key(labels)
        if not key or key in out:
            continue
        if key[0] == "stage":
            out[key] = marker(key[1] - 1)          # ①/②/③
        else:
            out[key] = marker(nxt)                 # ④ 起
            nxt += 1
    return out


def pattern_badge(labels, mapping: dict[tuple, str]) -> str:
    return mapping.get(pattern_key(labels), "")


def pattern_legend_items(label_lists, mapping: dict[tuple, str]) -> list[tuple[str, str]]:
    """非单阶段的形态组合 → [(编号, 完整形态说明)]，按首次出现顺序。"""
    seen: list[tuple] = []
    for labels in label_lists or ():
        key = pattern_key(labels)
        if not key or key in seen:
            continue
        if key in mapping and key[0] == "forms":
            seen.append(key)
    return [(mapping[key], "、".join(key[1])) for key in seen]


def pattern_legend_html(label_lists, mapping: dict[tuple, str], esc) -> str:
    items = "".join(
        f'<div class="fl"><b>{esc(m)}</b>{esc(text)}</div>'
        for m, text in pattern_legend_items(label_lists, mapping))
    return f'<div class="legend">{items}</div>' if items else ""

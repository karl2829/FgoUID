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


class MarkerAllocator:
    """跨组/跨区块连续分配非阶段编号（同一组内相同组合共用编号）。"""

    def __init__(self) -> None:
        self._next_idx = 3                         # 0-based；3 = ④

    def assign(self, label_lists) -> dict[tuple, str]:
        out: dict[tuple, str] = {}
        for labels in label_lists or ():
            key = pattern_key(labels)
            if not key or key in out:
                continue
            if key[0] == "stage":
                out[key] = marker(key[1] - 1)      # ①/②/③ 固定
            else:
                out[key] = marker(self._next_idx)  # ④ 起连续、跨组不重复
                self._next_idx += 1
        return out


def assign_pattern_markers(label_lists) -> dict[tuple, str]:
    """单个区块内分配编号（跨区块请用 MarkerAllocator）。"""
    return MarkerAllocator().assign(label_lists)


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

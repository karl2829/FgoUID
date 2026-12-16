# -*- coding: utf-8 -*-
"""战斗形象标签的紧凑展示：头像只挂编号，非阶段形态再配图例。

- ①/②/③ 固定保留给「战斗形象第1/2/3阶段」，玩家不需要看注释；
- 灵衣/特殊形态从 ④ 起，按出现顺序编号，组内/职阶区底部列完整 `战斗形象「…」`。
- 全形态都满足条件时不显示任何编号。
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


def is_stage_label(label: str) -> bool:
    m = _STAGE_RE.match(str(label or "").strip())
    return bool(m and int(m.group(1)) in (1, 2, 3))


def assign_markers(labels) -> dict[str, str]:
    """按出现顺序给非空标签分配编号。

    - 第1/2/3阶段固定用 ①/②/③（与编号数字一一对应）
    - 灵衣/特殊形态从 ④ 起顺序分配
    - 相同标签共用编号
    """
    uniq: list[str] = []
    for raw in labels or ():
        lab = str(raw or "").strip()
        if lab and lab not in uniq:
            uniq.append(lab)
    out: dict[str, str] = {}
    for lab in uniq:
        m = _STAGE_RE.match(lab)
        if m and int(m.group(1)) in (1, 2, 3):
            out[lab] = marker(int(m.group(1)) - 1)
    nxt = 3
    for lab in uniq:
        if lab in out:
            continue
        out[lab] = marker(nxt)
        nxt += 1
    return out


def badge_markers(labels, mapping: dict[str, str]) -> str:
    """一组标签 → 头像角标字符串（去重、保持顺序）。"""
    seen: list[str] = []
    for raw in labels or ():
        lab = str(raw or "").strip()
        if lab and lab not in seen:
            seen.append(lab)
    return "".join(mapping.get(lab, "") for lab in seen if mapping.get(lab))


def legend_html(mapping: dict[str, str], esc) -> str:
    """mapping: {完整标签: 编号} → 非阶段形态图例（没有则返回空串）。"""
    items = "".join(
        f'<div class="fl"><b>{esc(m)}</b>{esc(lab)}</div>'
        for lab, m in mapping.items() if not is_stage_label(lab))
    return f'<div class="legend">{items}</div>' if items else ""

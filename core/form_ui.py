# -*- coding: utf-8 -*-
"""战斗形象标签的紧凑展示：头像只挂编号，完整标签放图例。

形态全称可能很长（例如三套简易灵衣），直接盖在 58px 头像上会遮住立绘。
这里统一用 ①/②/③ 占位，完整 `战斗形象「…」` 在组内/页面底部展开。
"""
from __future__ import annotations

CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"


def marker(index: int) -> str:
    i = int(index)
    if 0 <= i < len(CIRCLED):
        return CIRCLED[i]
    return f"({i + 1})"


def assign_markers(labels) -> dict[str, str]:
    """按出现顺序给非空标签分配编号；相同标签共用编号。"""
    out: dict[str, str] = {}
    for raw in labels or ():
        lab = str(raw or "").strip()
        if not lab or lab in out:
            continue
        out[lab] = marker(len(out))
    return out


def legend_html(mapping: dict[str, str], esc) -> str:
    """mapping: {完整标签: 编号} → 图例 HTML（没有标签返回空串）。"""
    if not mapping:
        return ""
    items = "".join(
        f'<div class="fl"><b>{esc(m)}</b>{esc(lab)}</div>'
        for lab, m in mapping.items())
    return f'<div class="legend">{items}</div>'

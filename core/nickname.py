# -*- coding: utf-8 -*-
"""FGO 御主昵称的颜色标记 → HTML。

官方客户端支持两种写法：
  * ``[FFC0CB]露娜`` —— 六位十六进制 RGB，之后文字用这个颜色；
  * ``[g]名字``      —— 单字母旧式颜色标记（r/g/b/y/p/w/k/o/c）。

颜色可以出现多次，按顺序切换；未知的单字母标记直接去掉，不把标记本身显示出来。
"""
from __future__ import annotations

import html as _html
import re

# 单字母旧式颜色 → 深色卡片上可读的颜色
COLORS = {
    "r": "#FF6B6B",   # 红
    "g": "#E3C36B",   # 金
    "b": "#6CB6FF",   # 蓝
    "y": "#FFD666",   # 黄
    "p": "#C79BFF",   # 紫
    "w": "#FFFFFF",   # 白
    "k": "#C9D1DE",   # 黑（深色底改用浅灰，避免看不见）
    "o": "#FFA45B",   # 橙
    "c": "#6FE3E1",   # 青
}

_TAG = re.compile(r"\[([0-9A-Fa-f]{6})\]|\[([A-Za-z])\]")


def plain(name: str) -> str:
    """去掉昵称颜色标记，返回纯文本（算字号/宽度用）。"""
    return _TAG.sub("", str(name or ""))


def to_html(name: str) -> str:
    """昵称 → 带颜色 span 的 HTML；内容会转义。"""
    raw = str(name or "")
    out: list[str] = []
    pos = 0
    color = ""
    for m in _TAG.finditer(raw):
        seg = raw[pos:m.start()]
        if seg:
            esc = _html.escape(seg)
            out.append(f'<span style="color:{color}">{esc}</span>' if color else esc)
        if m.group(1):
            color = "#" + m.group(1)
        else:
            color = COLORS.get(m.group(2).lower(), "")
        pos = m.end()
    tail = raw[pos:]
    if tail:
        esc = _html.escape(tail)
        out.append(f'<span style="color:{color}">{esc}</span>' if color else esc)
    return "".join(out)

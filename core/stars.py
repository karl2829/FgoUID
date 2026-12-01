# -*- coding: utf-8 -*-
"""星级展示：全插件统一成从者卡的样式 —— ``★N``，按稀有度配色。

从者卡（card/templates/servant_card_data.html）就是这套：
  5★/4★ 金 #FFE9A8 ／ 3★ 银 #C6D1E1 ／ 2★ 及以下 铜 #D3A077

其它卡（别名、礼装、从者币、今日老婆）都改成调用这里，
别再各写各的（出现过 ★5 / ★★★★★ / 贴图 三种写法）。
"""
from __future__ import annotations

GOLD = "#FFE9A8"
SILVER = "#C6D1E1"
BRONZE = "#D3A077"


def tier(rarity) -> str:
    n = int(rarity or 0)
    if n >= 4:
        return "gold"
    return "silver" if n == 3 else "bronze"


def color(rarity) -> str:
    return {"gold": GOLD, "silver": SILVER, "bronze": BRONZE}[tier(rarity)]


def text(rarity) -> str:
    """纯文字版：★5（给文字降级、纯文本场景用）。"""
    n = int(rarity or 0)
    return f"★{n}" if n > 0 else ""


def span(rarity, extra: str = "") -> str:
    """卡片用：带颜色的 ★5。``extra`` 追加到 style 里（比如字号）。"""
    n = int(rarity or 0)
    if n <= 0:
        return ""
    style = f"color:{color(n)};letter-spacing:1px"
    if extra:
        style += ";" + extra.strip(";")
    return f'<span style="{style}">★{n}</span>'

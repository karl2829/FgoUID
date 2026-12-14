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


def _px(extra: str, default: int = 14) -> int:
    """从 ``extra`` 里抠出字号，图片星级按同尺寸渲染。"""
    import re
    m = re.search(r"font-size\s*:\s*(\d+(?:\.\d+)?)px", extra or "")
    return max(8, int(float(m.group(1)))) if m else default


def span(rarity, extra: str = "") -> str:
    """卡片用：按稀有度出图片星级（5/4★ 金、3★ 银、2★ 及以下 铜）。

    素材 ``assets/star_{gold,silver,bronze}.png``（解包 ``icon_star_gold`` 染色生成），
    随包素材由渲染器直接从 ``../assets/`` 读盘，不联网。
    """
    n = int(rarity or 0)
    if n <= 0:
        return ""
    px = _px(extra)
    one = (f'<img src="../assets/star_{tier(n)}.png" '
           f'style="width:{px}px;height:{px}px;vertical-align:-{max(1, px // 6)}px;margin-right:1px">')
    style = "line-height:1;white-space:nowrap"
    if extra:
        style += ";" + extra.strip(";")
    return f'<span style="{style}">{one * n}</span>'

# -*- coding: utf-8 -*-
"""素材掉落卡：素材 → 日服常驻自由本 Top 5。

模型由 ``core/material_drop.py`` 从只读 fgo.db 构建；本模块只做 HTML/PNG 投影。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "material_drop_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8

ITEM_TYPE_CN = {
    "skillLvUp": "技能强化 / 灵基再临素材",
    "limit": "灵基再临素材",
    "tdLvUp": "宝具强化素材",
    "eventItem": "活动素材",
    "svtCoin": "从者硬币",
    "qp": "量子",
    "itemSelect": "自选素材",
    "boostItem": "强化道具",
}


def _esc(v) -> str:
    return _html.escape(str(v or ""), quote=True)


def _fmt_num(v) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return "—"
    if abs(x - round(x)) < 1e-9:
        return f"{int(round(x)):,}"
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def _type_label(item: dict) -> str:
    t = str(item.get("type") or "")
    return ITEM_TYPE_CN.get(t, t or "素材")


def _icon_name(item: dict) -> str:
    url = str(item.get("icon") or "")
    if not url:
        return ""
    return f"matitem_{int(item['id'])}_{hashlib.sha1(url.encode()).hexdigest()[:6]}.png"


def _row_html(row: dict, rank: int) -> str:
    # 只展示已本地化的章节名（quest_names.war）；不回退拼接 JP spot，避免中文卡面混入未翻译日文。
    meta = str(row.get("war") or row.get("war_jp") or row.get("spot") or "").replace("\n", " ")
    apv = f"{float(row.get('ap_per_item') or 0):.1f}"
    return (
        '<div class="mrow">'
        f'<div class="rk {"r" + str(rank) if rank <= 3 else ""}">{rank}</div>'
        '<div class="qbox">'
        f'<div class="qname">{_esc(row.get("name"))}</div>'
        f'<div class="qmeta">{_esc(meta)}</div>'
        f'<div class="qsub">AP {int(row.get("consume") or 0)} · 平均每次 <b>'
        f'{_esc(_fmt_num(row.get("expected_per_run")))}</b> 个 · 样本 '
        f'{_esc(_fmt_num(row.get("runs")))} 次</div>'
        '</div>'
        '<div class="apbox">'
        f'<div class="apv">{_esc(apv)}</div>'
        '<div class="apl">AP / 个</div>'
        '</div></div>'
    )


def build_html(model: dict) -> str:
    item = model.get("item") or {}
    rows = model.get("rows") or []
    tpl = TEMPLATE.read_text(encoding="utf-8")
    icon_asset = str(model.get("icon_asset") or "")
    icon = (f'<img class="mic" src="../assets/{_esc(icon_asset)}">'
            if icon_asset else '<div class="mic ph">?</div>')
    badges = []
    if item.get("name_region") == "JP":
        badges.append('<span class="jpmat">日服素材 · 国服名称待实装</span>')
    body = []
    if model.get("low_sample"):
        body.append('<div class="warn">样本不足 100 次，以下结果仅供参考</div>')
    if rows:
        body.extend(_row_html(r, i) for i, r in enumerate(rows, 1))
    else:
        body.append('<div class="empty">当前没有可用的常驻自由本掉落样本。</div>')
    note = "以日服自由本掉落样本估算 · 非官方概率 · 仅展示常驻自由本"
    repl = {
        "ICON": icon,
        "TITLE": _esc(item.get("name") or "未知素材"),
        "SUB": _esc(_type_label(item)) + ('　<span class="jpbadge">日服素材</span>'
                                          if item.get("name_region") == "JP" else ""),
        "KIND": "日服常驻自由本参考",
        "BADGES": "".join(badges),
        "BODY": "".join(body),
        "NOTE": _esc(note),
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl


def format_text(model: dict) -> str:
    item = model.get("item") or {}
    rows = model.get("rows") or []
    lines = [f"{item.get('name') or '未知素材'}（{_type_label(item)}）"]
    if item.get("name_region") == "JP":
        lines.append("日服素材 · 国服名称待实装")
    if rows:
        lines.append("日服常驻自由本 TOP 5：")
        if model.get("low_sample"):
            lines.append("提示：样本不足 100 次，以下结果仅供参考")
        for i, r in enumerate(rows, 1):
            lines.append(
                f"{i}. {r.get('name') or r.get('name_jp') or ''}｜"
                f"{(r.get('war') or r.get('war_jp') or '').replace(chr(10), ' ')}｜"
                f"AP {int(r.get('consume') or 0)}｜预计 {float(r.get('ap_per_item') or 0):.1f} AP/个"
                f"｜平均每次 {_fmt_num(r.get('expected_per_run'))} 个"
                f"｜样本 {_fmt_num(r.get('runs'))} 次")
    else:
        lines.append("当前没有可用的常驻自由本掉落样本。")
    lines.append("以日服自由本掉落样本估算 · 非官方概率 · 仅常驻自由本")
    return "\n".join(lines)


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    item = model.get("item") or {}
    icon_asset = _icon_name(item)
    model2 = dict(model)
    model2["icon_asset"] = icon_asset
    html = build_html(model2)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"material_drop_{key}.img"
    if path.is_file():
        return path.read_bytes()
    try:
        from ..card import fetch as card_fetch
    except ImportError:
        from card import fetch as card_fetch
    images = {}
    url = str(item.get("icon") or "")
    if icon_asset and url:
        try:
            images = await asyncio.to_thread(card_fetch.remote_images, {icon_asset: url}, 1)
        except Exception:
            images = {}
    if icon_asset and not images:
        model2["icon_asset"] = ""
        html = build_html(model2)
        key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
        path = d / f"material_drop_{key}.img"
        if path.is_file():
            return path.read_bytes()
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH, bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        store.keep_recent(d, "material_drop_*.img", 20)
    except Exception:
        pass
    return png

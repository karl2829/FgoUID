# -*- coding: utf-8 -*-
"""抽卡期望表格卡（公共 wiki，不读登录快照）。"""
from __future__ import annotations

import hashlib
import html as _html
from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "gacha_expectation_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8
FOOT = "数据来源　fgo-wiki　｜　版权所有　TYPE-MOON / FGO PROJECT"
EYEBROW = "抽 卡 期 望"

_FILL_KEYS = ("EYEBROW_RIGHT", "TITLE", "SUB", "PILL", "BODY", "NOTE", "FOOT")


def _esc(value) -> str:
    return _html.escape(str(value or ""), quote=True)


def _header_html(headers: list[str]) -> str:
    cells = []
    for i, text in enumerate(headers):
        cls = "gc"
        if i == 0:
            cls += " target"
        elif i == len(headers) - 2:
            cls += " exp"
        elif i == len(headers) - 1:
            cls += " stone"
        cells.append(f'<div class="{cls}">{_esc(text)}</div>')
    return '<div class="gtr head">' + "".join(cells) + "</div>"


def _row_html(row: dict, index: int) -> str:
    cells = [f'<div class="gc target">{int(row["copies"])}</div>']
    cells.extend(f'<div class="gc">{int(q)}</div>' for q in row["quantiles"])
    certain = row.get("certain")
    if certain is None:
        cells.append('<div class="gc guard na">—</div>')
    else:
        cells.append(f'<div class="gc guard">{int(certain)}</div>')
    cells.append(f'<div class="gc exp">{row["expected_draws"]:.2f}</div>')
    cells.append(f'<div class="gc stone">{row["expected_stones"]:.1f}</div>')
    alt = " alt" if index % 2 else ""
    return f'<div class="gtr{alt}">' + "".join(cells) + "</div>"


def build_html(model: dict) -> str:
    """把模型投影到完整 HTML；不残留占位符。"""
    body = ('<div class="gt">'
            + _header_html(model["headers"])
            + "".join(_row_html(row, i) for i, row in enumerate(model["rows"]))
            + "</div>")
    note = "<br>".join(_esc(n) for n in model.get("notes") or [])
    tpl = TEMPLATE.read_text(encoding="utf-8")
    values = {
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": _esc(model["title"]),
        "SUB": _esc(model["subtitle"]),
        "PILL": _esc(model["pill"]),
        "BODY": body,
        "NOTE": note,
        "FOOT": _esc(FOOT),
    }
    for key in _FILL_KEYS:
        tpl = tpl.replace("{{%s}}" % key, values.get(key, ""))
    return tpl


async def get_png(model: dict, quality: str = "hd") -> bytes | None:
    """渲染表格卡；HTML 哈希缓存；失败返回 None 由入口降级文字。"""
    if not render.available():
        return None
    html = build_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"gacha_expectation_{key}.img"
    if path.is_file():
        return path.read_bytes()
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  width=WIDTH, bleed=BLEED, margin=MARGIN)
    if quality == "hd" and (len(png) > 2 * 1024 * 1024):
        try:
            png = await render.render_png(html, TEMPLATE.parent, quality="std",
                                          width=WIDTH, bleed=BLEED, margin=MARGIN)
        except Exception:
            pass
    try:
        path.write_bytes(png)
        store.keep_recent(folder, "gacha_expectation_*.img", 20)
    except Exception:
        pass
    return png

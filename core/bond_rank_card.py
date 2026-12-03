# -*- coding: utf-8 -*-
"""从者羁绊户口卡：按「能吃几张羁绊加成礼装」排序展示。"""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "bond_rank.html"
FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
CE_FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"

ROW_H = 132
CHIP_W = 168


def _esc(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _row_html(e: dict, y: int) -> str:
    sid = int(e["svt_id"])
    stars = "".join("★" for _ in range(max(0, min(int(e["rarity"]), 5))))
    chips = "".join(
        f'<div class="chip" style="left:{24 + i * CHIP_W}px">'
        f'<img src="../assets/ceface_{c.get("ce_id") or c["ce_no"]}.png">'
        f'<div class="cn">{_esc(c["name"])}<span>{_esc(c["cond"])}</span></div></div>'
        for i, c in enumerate(e["ces"][:6]))
    return (f'<div class="panel" style="top:{y}px"></div>'
            f'<div class="num" style="top:{y + 34}px"><b>{e["count"]}</b>'
            f'<span>户口</span></div>'
            f'<div class="svt" style="top:{y + 18}px">'
            f'<img src="../assets/face_{sid}.png">'
            f'<div class="nm">{_esc(e["name"])}</div>'
            f'<div class="st">{stars}　{_esc(e["cls_cn"])}</div></div>'
            f'<div class="chips" style="top:{y + 30}px">{chips}</div>')


def build_html(model: dict) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    rows = model.get("entries") or []
    body = "".join(_row_html(e, i * (ROW_H + 10)) for i, e in enumerate(rows))
    height = max(len(rows) * (ROW_H + 10), 40)
    title = "从者羁绊户口"
    sub = (f"{model['cls_cn']} · 共 {model['total']} 位"
           if model.get("cls_cn") else
           f"户口最多的前 {len(rows)} 位（共 {model['total']} 位候选）")
    repl = {"BODY": body, "HEIGHT": str(height), "TITLE": title, "SUB": _esc(sub),
            "COUNT": str(len(rows))}
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl


def face_map(model: dict) -> dict[str, str]:
    out = {}
    for e in model.get("entries") or []:
        out[f"face_{int(e['svt_id'])}.png"] = FACE.format(int(e["svt_id"]))
        for c in e.get("ces") or []:
            cid = c.get("ce_id") or c["ce_no"]
            out[f"ceface_{cid}.png"] = CE_FACE.format(cid)
    return out


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available() or not model.get("entries"):
        return None
    html = build_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"bondrank_{key}.img"
    if path.is_file():
        return path.read_bytes()
    from ..card import fetch as card_fetch

    images = await asyncio.to_thread(card_fetch.remote_images, face_map(model), 6)
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, bleed=24, margin=8)
    try:
        path.write_bytes(png)
        for stale in d.glob("bondrank_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

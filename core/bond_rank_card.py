# -*- coding: utf-8 -*-
"""从者羁绊户口卡（按礼装组合分组版）。

每组 = 「户口数 + 能触发的羁绊礼装」一行，下面把所有共享这组礼装的从者头像铺开。
"""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "bond_rank.html"
FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
CE_FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"

AV_W = 76
AV_PER_ROW = 12
CHIP_W = 190


def _esc(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _group_html(g: dict, top: int) -> int:
    ces = g["ces"]
    svts = g["svts"]
    rows = max(1, (len(svts) + AV_PER_ROW - 1) // AV_PER_ROW)
    h = 64 + rows * 96 + 16
    chips = "".join(
        f'<div class="chip" style="left:{200 + i * CHIP_W}px">'
        f'<img src="../assets/ceface_{c.get("ce_id") or c["ce_no"]}.png">'
        f'<div class="cn">{_esc(c["name"])}<span>{_esc(c["cond"])}</span></div></div>'
        for i, c in enumerate(ces[:5]))
    avs = "".join(
        f'<div class="av" style="left:{(i % AV_PER_ROW) * AV_W}px;'
        f'top:{64 + (i // AV_PER_ROW) * 96}px">'
        f'<img src="../assets/face_{s["svt_id"]}.png">'
        f'<div class="nm">{_esc(s["name"])}</div></div>'
        for i, s in enumerate(svts))
    return (f'<div class="panel" style="top:{top}px;height:{h}px"></div>'
            f'<div class="num" style="top:{top + 16}px"><b>{g["count"]}</b>'
            f'<span>户口</span></div>'
            f'<div class="chips" style="top:{top + 14}px">{chips}</div>'
            f'<div class="cnt2" style="top:{top + 22}px">{len(svts)} 位</div>'
            f'<div class="avs" style="top:{top + 8}px">{avs}</div>'), h


def build_html(model: dict) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    parts, y = [], 0
    for g in model.get("groups") or []:
        html, h = _group_html(g, y)
        parts.append(html)
        y += h + 12
    sub = (f"{model['cls_cn']} · {model['total_svts']} 位从者 / {model['total_groups']} 种组合"
           if model.get("cls_cn") else
           f"户口最多的前 {len(model.get('groups') or [])} 组"
           f"（共 {model['total_groups']} 种组合 / {model['total_svts']} 位从者）")
    repl = {"BODY": "".join(parts), "HEIGHT": str(max(y, 40)),
            "SUB": _esc(sub),
            "TITLE": "从者羁绊户口",
            "COUNT": str(len(model.get("groups") or []))}
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl


def face_map(model: dict) -> dict[str, str]:
    out = {}
    for g in model.get("groups") or []:
        for c in g.get("ces") or []:
            cid = c.get("ce_id") or c["ce_no"]
            out[f"ceface_{cid}.png"] = CE_FACE.format(cid)
        for s in g.get("svts") or []:
            out[f"face_{s['svt_id']}.png"] = FACE.format(s["svt_id"])
    return out


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available() or not model.get("groups"):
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

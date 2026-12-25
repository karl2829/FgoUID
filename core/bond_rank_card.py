# -*- coding: utf-8 -*-
"""羁绊户口卡（按礼装组合分组版）。

每组 = 「户口数 + 能触发的羁绊礼装」一行，下面把所有共享这组礼装的从者头像铺开。
"""
from __future__ import annotations

import asyncio
import hashlib
import math
from pathlib import Path

from . import render, store
from .form_ui import (MarkerAllocator, pattern_badge,
                       pattern_legend_items)

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "bond_rank.html"
FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
FACE_JP = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
CE_FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
FACE_JP = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"

AV = 58            # 从者头像（比礼装小，能放下战斗形象角标）
AV_GAP = 6
AV_LEFT = 430      # 头像区起点（礼装区右侧）
CE_ICON = 58
CE_W = 78
ROW_CE_H = 86      # 礼装图标 + 名字两行
ROW_AV_H = AV + 12


def _esc(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _legend_lines(items: list[tuple[str, str]]) -> int:
    """粗略估算图例换行数（用于绝对布局的面板高度）。"""
    total = 0
    for m, text in items:
        units = sum(1.0 if ord(ch) > 0x2E80 else 0.55 for ch in f"{m} {text}")
        total += max(1, math.ceil(units / 100.0))
    return total


def _svt_labels(s: dict) -> list[str]:
    labs = s.get("form_labels")
    if labs:
        return [str(x) for x in labs if x]
    fl = str(s.get("form_label") or "").strip()
    return [x.strip() for x in fl.split("、") if x.strip()] if fl else []


def _group_html(g: dict, top: int, markers: dict[tuple, str] | None = None) -> tuple[str, int]:
    ces = g["ces"]
    svts = g["svts"]
    labels_by_svt = [_svt_labels(s_) for s_ in svts]
    if markers is None:
        markers = MarkerAllocator().assign(labels_by_svt)
    legend_items = pattern_legend_items(labels_by_svt, markers)
    # 礼装区宽度随户口数增长；5 户口起不能再让头像固定在 430px 压到第 5 张礼装
    av_left = max(AV_LEFT, 72 + len(ces) * CE_W + 12)
    per_row = max(1, (1000 - av_left - 8) // (AV + AV_GAP))
    rows = max(1, (len(svts) + per_row - 1) // per_row)
    base_h = max(ROW_CE_H + 10, rows * ROW_AV_H + 12)
    legend_h = (sum(13 for _ in range(_legend_lines(legend_items))) + 8) if legend_items else 0
    h = base_h + legend_h
    match = str(g.get("match") or "")
    panel_cls = "panel exact" if match == "exact" else "panel"
    badge = (f'<span class="mt {_esc(match)}">{_esc(g.get("match_label") or "")}</span>'
             if g.get("match_label") else "")

    chips = "".join(
        f'<div class="chip" style="left:{i * CE_W}px">'
        f'<img src="../assets/ce_{c.get("ce_id") or c["ce_no"]}.png">'
        + ('<span class="jpb">日</span>'
           if str(c.get("server") or "").startswith("日") else "")
        + f'<div class="cn">{_esc(c["name"])}'
        + f'<span>{_esc(c["cond"])}</span></div></div>'
        for i, c in enumerate(ces))
    avs = "".join(
        f'<div class="avw" style="left:{(i % per_row) * (AV + AV_GAP)}px;'
        f'top:{(i // per_row) * ROW_AV_H}px">'
        f'<img class="av" src="../assets/face_{s_["svt_id"]}.png">'
        + ('<span class="jpb">日</span>' if s_.get("jp") else "")
        + (f'<span class="fm">{_esc(pattern_badge(labels_by_svt[i], markers))}</span>'
           if labels_by_svt[i] else "")
        + '</div>'
        for i, s_ in enumerate(svts))
    legend = ""
    if legend_items:
        items = "".join(
            f'<div class="fl"><b>{_esc(m)}</b>{_esc(text)}</div>'
            for m, text in legend_items)
        legend = (f'<div class="legend" style="left:72px;right:18px;'
                  f'top:{top + base_h}px">{items}</div>')
    return (f'<div class="{panel_cls}" style="top:{top}px;height:{h}px"></div>'
            f'<div class="num" style="top:{top + 8}px"><b>{g["count"]}</b>'
            f'<span>户口</span><span class="ns">{len(svts)} 位从者</span>{badge}</div>'
            f'<div class="chips" style="left:72px;top:{top + 6}px">{chips}</div>'
            f'<div class="avs" style="left:{av_left}px;top:{top + 8}px">{avs}</div>'
            f'{legend}'), h


def _model_groups(model: dict) -> list[dict]:
    if model.get("mode") == "servant":
        return [g for sec in model.get("combos") or []
                for g in (sec.get("groups") or [])]
    return list(model.get("groups") or [])


def _cond_label(c: dict) -> str:
    return str(c.get("cond") or "").replace("〔", "").replace("〕", "").strip()


def _servant_html(tpl: str, model: dict) -> str:
    parts, y = [], 0
    alloc = MarkerAllocator()
    combos = model.get("combos") or []
    svt = model.get("svt") or {}
    name = str(svt.get("name") or "从者")
    for idx, sec in enumerate(combos):
        tgt = sec.get("target") or {}
        count = int(tgt.get("count") or 0)
        head = (f"组合 {idx + 1}/{len(combos)} · {count} 户口"
                if len(combos) > 1 else f"{name} · {count} 户口")
        stats = (f"完全匹配 {sec.get('full_groups', 0)} 组"
                 f" · 半匹配 {sec.get('half_groups', 0)} 组")
        conds = " ＋ ".join(_cond_label(c) for c in (tgt.get("ces") or [])
                           if _cond_label(c))
        parts.append(
            f'<div class="qhead" style="top:{y}px">'
            f'<span class="qt">{_esc(head)}</span>'
            f'<span class="qs">{_esc(stats)}</span>'
            f'<span class="qc">{_esc(conds)}</span></div>')
        y += 40
        for g in sec.get("groups") or []:
            label_lists = [_svt_labels(s_) for s_ in (g.get("svts") or [])]
            markers = alloc.assign(label_lists)
            html, h = _group_html(g, y, markers)
            parts.append(html)
            y += h + 8
        y += 8
    half_total = int(model.get("half_total") or 0)
    half = int(model.get("half_groups") or 0)
    jp_n = int(model.get("jp_total") or 0)
    jp_txt = f"，含日服 {jp_n} 位" if jp_n else ""
    if len(combos) > 1:
        sub = (f"{name} · {len(combos)} 种户口组合 · 完全匹配 "
               f"{model.get('full_groups', 0)} 组 / 半匹配 {half} 组")
    else:
        cnt = int((combos[0].get("target") or {}).get("count") or 0) if combos else 0
        sub = (f"{name} · {cnt} 户口 · 完全匹配 {model.get('full_groups', 0)} 组"
               f" / 半匹配 {half} 组")
    if half_total > half:
        sub += f"（半匹配仅列前 {half} / 共 {half_total} 组）"
    sub += jp_txt
    repl = {"BODY": "".join(parts), "HEIGHT": str(max(y, 40)),
            "SUB": _esc(sub), "TITLE": "羁绊户口",
            "COUNT": str(len(combos))}
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl


def build_html(model: dict) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    if model.get("mode") == "servant":
        return _servant_html(tpl, model)
    parts, y = [], 0
    alloc = MarkerAllocator()
    for g in model.get("groups") or []:
        label_lists = [_svt_labels(s_) for s_ in (g.get("svts") or [])]
        markers = alloc.assign(label_lists)
        html, h = _group_html(g, y, markers)
        parts.append(html)
        y += h + 8
    jp_n = int(model.get("jp_total") or 0)
    jp_txt = f"，含日服 {jp_n} 位" if jp_n else ""
    count = model.get("count")
    if count is not None:
        prefix = f"{model['cls_cn']} · " if model.get("cls_cn") else ""
        sub = (f"{prefix}{count} 户口 · {model['total_groups']} 种组合"
               f" / {model['total_svts']} 位从者{jp_txt}")
    elif model.get("cls_cn"):
        sub = (f"{model['cls_cn']} · {model['total_svts']} 位从者"
               f" / {model['total_groups']} 种组合{jp_txt}")
    else:
        sub = (f"户口最多的前 {len(model.get('groups') or [])} 组"
               f"（共 {model['total_groups']} 种组合 / {model['total_svts']} 位从者{jp_txt}）")
    repl = {"BODY": "".join(parts), "HEIGHT": str(max(y, 40)),
            "SUB": _esc(sub),
            "TITLE": "羁绊户口",
            "COUNT": str(len(model.get("groups") or []))}
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl

def face_map(model: dict) -> dict[str, str]:
    out = {}
    for g in _model_groups(model):
        for c in g.get("ces") or []:
            cid = c.get("ce_id") or c["ce_no"]
            out[f"ce_{cid}.png"] = CE_FACE.format(cid)
        for s in g.get("svts") or []:
            url = FACE_JP if s.get("jp") else FACE
            out[f"face_{s['svt_id']}.png"] = url.format(s["svt_id"])
    return out


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available() or not _model_groups(model):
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
                                  extra_images=images, bleed=40, margin=8)
    try:
        path.write_bytes(png)
        store.keep_recent(d, "bondrank_*.img", 20)
    except Exception:
        pass
    return png

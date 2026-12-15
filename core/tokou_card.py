# -*- coding: utf-8 -*-
"""特攻从者列表 / 某从者特攻对象卡（公共 wiki）。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import render, store
from . import stars
from .trait_card import class_asset, pre_quality

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "tokou_card.html"
WIDTH, BLEED, MARGIN = 1080, 30, 8
FOOT = "数据来源　fgo-wiki　｜　版权所有　TYPE-MOON / FGO PROJECT"
FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
EYEBROW = "特 攻"
_FILL_KEYS = ("EYEBROW_RIGHT", "TITLE", "SUB", "PILL", "BODY", "NOTE", "FOOT")


def _esc(v) -> str:
    return _html.escape(str(v or ""), quote=True)


def _png_height(png: bytes) -> int:
    if len(png) >= 24 and png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR":
        return int.from_bytes(png[20:24], "big")
    return 0


def _class_groups(servants: list[dict]):
    groups = {}
    for s in servants:
        key = ((int(s.get("class_rank")) if s.get("class_rank") is not None else 999), str(s.get("class") or "unknown"))
        groups.setdefault(key, []).append(s)
    return [(k, groups[k]) for k in sorted(groups)]


def _fill(values: dict) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    for key in _FILL_KEYS:
        tpl = tpl.replace("{{%s}}" % key, values.get(key, ""))
    return tpl


def _badges(s: dict) -> str:
    out = []
    if s.get("jp_only"):
        out.append('<span class="bd jp">日</span>')
    note = str(s.get("note") or "")
    if "仅部分形态" in note:
        out.append('<span class="bd part">部</span>')
    if "Mooncell" in note:
        out.append('<span class="bd moon">补</span>')
    return "".join(out)


def _cell(s: dict) -> str:
    return (
        f'<div class="it"><span class="nm">{_esc(s.get("name"))}</span>'
        f'<span class="no">#{_esc(s.get("collection_no"))}</span>{_badges(s)}</div>'
    )


def _rows(servants: list[dict], cols: int = 3) -> str:
    cells = [_cell(s) for s in servants]
    while len(cells) % cols:
        cells.append('<div class="it"></div>')
    out = []
    for i in range(0, len(cells), cols):
        out.append('<div class="row">' + "".join(cells[i:i + cols]) + "</div>")
    return '<div class="rows">' + "".join(out) + "</div>"


def _tag_badges(item: dict) -> str:
    out = []
    if item.get("jp_only"):
        out.append('<span class="bd jp">日</span>')
    if item.get("universal"):
        out.append('<span class="bd wan">万物</span>')
    if item.get("multiple"):
        out.append('<span class="bd multi">多重</span>')
    return "".join(out)


def _list_cell(item: dict) -> str:
    return (
        f'<div class="it"><span class="nm">{_esc(item.get("name"))}</span>'
        f'<span class="no">#{_esc(item.get("collection_no"))}</span>'
        f'{_tag_badges(item)}</div>'
    )


def _list_body(items: list[dict]) -> str:
    out = []
    for (_, cls), rows in _class_groups(items):
        cls_cn = rows[0].get("class_cn") or cls
        out.append(
            f'<div class="sec"><div class="bar"></div>'
            f'<img class="cic" src="../assets/{class_asset(cls)}">'
            f'<div class="t">{_esc(cls_cn)}</div><div class="line"></div>'
            f'<div class="n">{len(rows)} 位</div></div>'
            + _list_rows(rows)
        )
    return "".join(out)


def _list_rows(items: list[dict], cols: int = 3) -> str:
    cells = [_list_cell(it) for it in items]
    while len(cells) % cols:
        cells.append('<div class="it"></div>')
    out = []
    for i in range(0, len(cells), cols):
        out.append('<div class="row">' + "".join(cells[i:i + cols]) + "</div>")
    return '<div class="rows">' + "".join(out) + "</div>"


def list_html(items: list[dict]) -> str:
    if not items:
        body = '<div class="empty">尚未同步特攻数据。</div>'
        sub = "0 位从者"
        pill = "0 位"
    else:
        u = sum(1 for x in items if x.get("universal"))
        m = sum(1 for x in items if x.get("multiple"))
        body = _list_body(items)
        sub = f"{len(items)} 位从者 · 万物 {u} · 多重 {m}"
        pill = f"{len(items)} 位"
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": "特攻从者",
        "SUB": _esc(sub),
        "PILL": _esc(pill),
        "BODY": body,
        "NOTE": _esc(
            "日 = 仅日服实装 · 万物 = 状态特攻可对任意敌人附加 · 多重 = 2 个以上目标组 · "
            "查某从者对象：fgo从者特攻对象 <从者> / fgo<从者>特攻对象"),
        "FOOT": _esc(FOOT),
    })


def _sources_text(item: dict, group_key: str) -> str:
    from .tokou import group_sources

    srcs = group_sources(item, group_key)
    return "、".join(f"{'宝具' if s == 'np' else '技能'}「{title}」" for s, title in srcs)


def _target_body(model: dict) -> str:
    item = model.get("item") or {}
    targets = model.get("targets") or {}
    sv = model.get("servant") or {}
    rarity = int(sv.get("rarity") or 0)
    cls = str(item.get("class") or sv.get("class") or "")
    star_html = stars.span(rarity, "font-size:15px") if rarity else ""
    tags = []
    if item.get("universal"):
        tags.append('<span class="tag">万物特攻</span>')
    if item.get("multiple"):
        tags.append('<span class="tag multi">多重特攻</span>')
    if item.get("jp_only"):
        tags.append('<span class="tag multi">仅日服</span>')
    ident = (
        '<div class="ident">'
        f'<img class="face" src="../assets/face_{_esc(item.get("id"))}.png">'
        '<div class="info">'
        f'<div class="nm2">{_esc(item.get("name"))}</div>'
        '<div class="meta">'
        f'<img class="cic" src="../assets/{class_asset(cls)}">'
        f'<span>{_esc(item.get("class_cn") or cls)}</span>'
        f'{f"<span>{star_html}</span>" if star_html else ""}'
        f'<span>No.{_esc(item.get("collection_no"))}</span>'
        '</div>'
        f'<div class="tags">{"".join(tags)}</div>'
        '</div></div>'
    )
    out = [ident]
    any_target = False
    for g in item.get("target_groups") or []:
        t = targets.get(g) or {}
        if not t:
            continue
        any_target = True
        kind = str(t.get("kind") or "")
        count = int(t.get("count") or 0)
        cnt = f"{count} 位" if kind in ("trait", "condition") else "无固定名单"
        src = _sources_text(item, g)
        src_html = f'<div class="src">来源：{_esc(src)}</div>' if src else ""
        out.append(
            f'<div class="thead"><div class="bar"></div>'
            f'<div class="gn">{_esc(t.get("name") or g)}</div>'
            f'<div class="cnt">{_esc(cnt)}</div></div>'
            f'{src_html}'
        )
        if kind in ("trait", "condition") and t.get("servants"):
            for (_, cls2), rows in _class_groups(t.get("servants") or []):
                cls_cn = rows[0].get("class_cn") or cls2
                out.append(
                    f'<div class="csec"><img class="cic" src="../assets/{class_asset(cls2)}">'
                    f'<div class="ct">{_esc(cls_cn)}</div><div class="cl"></div>'
                    f'<div class="cn2">{len(rows)} 位</div></div>'
                    + _rows(rows)
                )
        elif kind == "state":
            if item.get("universal") and g in (item.get("universal_states") or []):
                note = item.get("universal_note") or "自身技能/宝具可对敌方附加该状态，任意敌人均可成为对象。"
                out.append(
                    '<div class="unibox"><div class="ut">万物特攻</div>'
                    f'<div class="unote">{_esc(note)}</div></div>'
                )
            else:
                out.append(
                    f'<div class="state-note">{_esc(t.get("note") or "状态特攻；无固定从者列表")}</div>'
                )
        else:
            out.append(
                f'<div class="state-note">{_esc(t.get("note") or "无匹配从者。")}</div>'
            )
    if not any_target:
        out.append('<div class="empty">没有找到该从者的技能/宝具特攻。</div>')
    return "".join(out)


def target_html(model: dict) -> str:
    if not model or not model.get("item"):
        return _fill({
            "EYEBROW_RIGHT": EYEBROW, "TITLE": "从者特攻对象", "SUB": "",
            "PILL": "", "BODY": '<div class="empty">没有找到该从者的技能/宝具特攻。</div>',
            "NOTE": "", "FOOT": _esc(FOOT),
        })
    item = model["item"]
    sub = f"{item.get('name', '')} · {item.get('class_cn', '')}"
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": "从者特攻对象",
        "SUB": _esc(sub),
        "PILL": f"No.{item.get('collection_no', '')}",
        "BODY": _target_body(model),
        "NOTE": _esc(
            "状态/条件目标没有固定从者名单时显示说明；目标从者名单来自 fgo-wiki 目标集合。"
            "查其他特攻从者：fgo特攻从者"),
        "FOOT": _esc(FOOT),
    })


async def _get_png(html: str, prefix: str, quality: str,
                   extra_images: dict | None = None) -> bytes | None:
    if not render.available():
        return None
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{prefix}_{key}.img"
    if path.is_file():
        return path.read_bytes()
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=extra_images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    if quality == "hd" and (_png_height(png) > 3600 or len(png) > 2 * 1024 * 1024):
        try:
            png = await render.render_png(html, TEMPLATE.parent, quality="std",
                                          extra_images=extra_images, width=WIDTH,
                                          bleed=BLEED, margin=MARGIN)
        except Exception:
            pass
    try:
        path.write_bytes(png)
        for stale in folder.glob(f"{prefix}_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png


async def get_list_png(items: list[dict], quality: str = "hd") -> bytes | None:
    if not items:
        return None
    return await _get_png(list_html(items), "tokou_list", pre_quality(quality, len(items)))


async def get_target_png(model: dict, quality: str = "hd") -> bytes | None:
    if not model or not model.get("item"):
        return None
    html = target_html(model)
    weight = sum(int(t.get("count") or 0)
                 for t in (model.get("targets") or {}).values())
    sid = str(model["item"].get("id") or "")
    extra = None
    if sid:
        try:
            from ..card import fetch

            extra = await asyncio.to_thread(
                fetch.remote_images, {f"face_{sid}.png": FACE.format(sid)}, 4)
        except Exception:
            extra = None
    return await _get_png(html, "tokou_target", pre_quality(quality, weight), extra)

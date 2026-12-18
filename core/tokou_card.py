# -*- coding: utf-8 -*-
"""特攻清单 / 从者特攻卡（公共 wiki）。"""
from __future__ import annotations

import hashlib
import html as _html
from pathlib import Path

from . import render, store
from . import stars
from .class_names import class_cn as _class_cn
from .tokou import combo_groups
from .parsing import FILTER_HINT, MAX_SERVANTS, select_servants
from .trait_card import (_form_labels_for, avatar_grid, class_asset, fetch_faces,
                         pre_quality, servant_notice)
from .form_ui import MarkerAllocator

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "tokou_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8
FOOT = "数据来源　fgo-wiki　｜　版权所有　TYPE-MOON / FGO PROJECT"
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
    if not values.get("NOTE"):
        tpl = tpl.replace('<div class="note">{{NOTE}}</div>\n', "")
    for key in _FILL_KEYS:
        tpl = tpl.replace("{{%s}}" % key, values.get(key, ""))
    return tpl


def _tag_badges(item: dict) -> str:
    out = []
    if item.get("jp_only"):
        out.append('<div class="jpb">日服</div>')
    tags = []
    if item.get("universal"):
        tags.append('<span class="ctag wan">万物</span>')
    if item.get("multiple"):
        tags.append('<span class="ctag multi">多重</span>')
    if tags:
        out.append(f'<div class="ctags">{"".join(tags)}</div>')
    return "".join(out)


def _list_cell(item: dict) -> str:
    return (
        f'<div class="cell"><img src="../assets/face_{_esc(item.get("id"))}.png">'
        f'{_tag_badges(item)}'
        f'<div class="nm">{_esc(item.get("name"))}</div></div>'
    )


def _list_grid(items: list[dict]) -> str:
    return '<div class="grid">' + "".join(_list_cell(it) for it in items) + "</div>"


def _list_body(sel: dict) -> str:
    out = [servant_notice(sel, total_label="该清单")]
    rows = sel["servants"]
    if not rows:
        out.append('<div class="empty">' + (
            "该职阶没有特攻从者。" if sel["cls_key"] else "尚未同步特攻数据。"
        ) + "</div>")
    for (_, cls), group_rows in _class_groups(rows):
        cls_cn = _class_cn(cls, group_rows[0].get("class_cn"))
        out.append(
            f'<div class="sec"><div class="bar"></div>'
            f'<img class="cic" src="../assets/{class_asset(cls)}">'
            f'<div class="t">{_esc(cls_cn)}</div><div class="line"></div>'
            f'<div class="n">{len(group_rows)} 位</div></div>'
            + _list_grid(group_rows)
        )
    return "".join(out)


def list_html(items: list[dict], cls_key: str | None = None,
              cls_label: str | None = None, sel: dict | None = None,
              category_name: str | None = None) -> str:
    if not items:
        body = '<div class="empty">该类别尚无可展示的特攻从者。</div>'
        sub = "0 位从者"
        pill = "0 位"
        title = f"特攻从者 · {category_name}" if category_name else "特攻从者"
    else:
        if sel is None:
            sel = select_servants(items, cls_key, MAX_SERVANTS)
        body = _list_body(sel)
        title = f"特攻从者 · {category_name}" if category_name else "特攻从者"
        if sel["truncated"]:
            sub = f"共 {sel['matched']} 位 · 仅展示前 {sel['shown']} 位"
            pill = f"前 {sel['shown']} 位"
        elif sel["cls_key"]:
            sub = f"仅看 {sel['cls_label']} · {sel['matched']} 位 / 共 {sel['total']} 位"
            pill = f"{sel['matched']} 位"
        else:
            sub = f"{sel['matched']} 位拥有该特攻的从者 · 按职阶"
            pill = f"{sel['matched']} 位"
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": _esc(title),
        "SUB": _esc(sub),
        "PILL": _esc(pill),
        "BODY": body,
        "NOTE": "",
        "FOOT": _esc(FOOT),
    })


def _index_grid(entries: list[dict]) -> str:
    rows = []
    for i in range(0, len(entries), 3):
        chunk = list(entries[i:i + 3])
        while len(chunk) < 3:
            chunk.append(None)
        cells = []
        for e in chunk:
            if not e:
                cells.append('<div class="ii"></div>')
                continue
            cells.append(
                f'<div class="ii"><div class="in">{_esc(e.get("name"))}</div>'
                f'<div class="ic">{int(e.get("count") or 0)} 人</div></div>'
            )
        rows.append('<div class="irow">' + "".join(cells) + "</div>")
    return "".join(rows)


def _index_body(entries: list[dict]) -> str:
    from . import tokou
    groups = tokou.index_groups(entries)
    chips = "".join(
        f'<span class="ti"><b>{_esc(label)}</b><em>{len(rows)}</em></span>'
        for label, rows in groups)
    parts = [f'<div class="tidx"><span class="tl">索引</span>{chips}</div>']
    for label, rows in groups:
        parts.append(
            f'<div class="tgrp"><span class="gb"></span>'
            f'<span class="gn">{_esc(label)}</span><span class="gl"></span>'
            f'<span class="gc">{len(rows)} 项</span></div>'
            f'<div class="igrid">{_index_grid(rows)}</div>'
        )
    return "".join(parts)


def index_html(entries: list[dict], total_servants: int = 0) -> str:
    ids = {str(it.get("id")) for e in entries for it in (e.get("servants") or [])}
    sub = f"共 {len(entries)} 个特攻 · 收录 {len(ids)} 位特攻从者"
    body = _index_body(entries) if entries else '<div class="empty">尚未同步特攻数据。</div>'
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": "特攻索引",
        "SUB": _esc(sub),
        "PILL": f"{len(entries)} 个特攻" if entries else "0 个特攻",
        "BODY": body,
        "NOTE": "",
        "FOOT": _esc(FOOT),
    })


def _target_body(model: dict, category: dict | None = None,
                 combos: dict | None = None) -> str:
    from .tokou import combo_groups
    if combos is None:
        combos = combo_groups(model, category=category)
    item = model.get("item") or {}
    sv = model.get("servant") or {}
    rarity = int(sv.get("rarity") or 0)
    cls = str(item.get("class") or sv.get("class") or "")
    star_html = stars.span(rarity) if rarity else ""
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
        f'<img class="cic" src="../assets/{class_asset(cls, rarity)}">'
        f'<span>{_esc(_class_cn(cls, item.get("class_cn") or ""))}</span>'
        f'{f"<span>{star_html}</span>" if star_html else ""}'
        f'<span>No.{_esc(item.get("collection_no"))}</span>'
        '</div>'
        f'<div class="tags">{"".join(tags)}</div>'
        '</div></div>'
    )
    out = [ident]
    srcs = []
    for a in item.get("attacks") or []:
        label = "宝具" if str(a.get("source") or "") == "np" else "技能"
        pair = f"{label}「{a.get('title') or ''}」"
        if pair not in srcs:
            srcs.append(pair)
    if srcs:
        out.append(f'<div class="src">来源：{_esc("、".join(srcs))}</div>')
    if combos.get("error") == "not_for_servant":
        cat = combos.get("category") or {}
        out.append(f'<div class="state-note">该从者没有「{_esc(cat.get("name"))}」特攻。</div>')
        return "".join(out)
    alloc = MarkerAllocator()
    for g in combos.get("groups") or []:
        cnt = f"{g['total']} 位"
        if g.get("omitted"):
            cnt += f"（省略 {g['omitted']} 位）"
        out.append(
            f'<div class="thead"><div class="bar"></div>'
            f'<div class="gn">{_esc(g["label"])}</div>'
            f'<div class="cnt">{_esc(cnt)}</div></div>'
        )
        if g.get("shown"):
            markers = alloc.assign([_form_labels_for(s) for s in g["shown"]])
            tail = ""
            if g.get("omitted"):
                tail = (f'<div class="more"><b>…</b>'
                        f'<span>等 {int(g["omitted"])} 位</span></div>')
            out.append(avatar_grid(g["shown"], markers, show_class=True, tail=tail))
        elif g.get("note"):
            out.append(f'<div class="state-note">{_esc(g["note"])}</div>')
        else:
            out.append('<div class="state-note">无匹配从者。</div>')
    for note in combos.get("notes") or []:
        if note:
            out.append(f'<div class="state-note">{_esc(note)}</div>')
    if not combos.get("groups") and not combos.get("notes"):
        out.append('<div class="empty">没有找到该从者的技能/宝具特攻对象。</div>')
    return "".join(out)


def target_html(model: dict, category: dict | None = None,
                combos: dict | None = None) -> str:
    if not model or not model.get("item"):
        return _fill({
            "EYEBROW_RIGHT": EYEBROW, "TITLE": "从者特攻对象", "SUB": "",
            "PILL": "", "BODY": '<div class="empty">没有找到该从者的技能/宝具特攻对象。</div>',
            "NOTE": "", "FOOT": _esc(FOOT),
        })
    item = model["item"]
    # 顶部不再重复身份方块里的「名字 · 职阶 / No.」；类别筛选时只保留筛选说明
    if category:
        sub = f"筛选类别：{category.get('name', '')}"
    else:
        sub = "技能与宝具的特攻目标"
    if combos is None:
        combos = combo_groups(model, category=category)
    total = sum(int(g.get("total") or 0) for g in (combos.get("groups") or []))
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": "从者特攻对象",
        "SUB": _esc(sub),
        "PILL": f"{total} 位" if total else "",
        "BODY": _target_body(model, category=category, combos=combos),
        "NOTE": "",
        "FOOT": _esc(FOOT),
    })


async def _get_png(html: str, prefix: str, quality: str,
                   images_fn=None) -> bytes | None:
    if not render.available():
        return None
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{prefix}_{key}.img"
    if path.is_file():
        return path.read_bytes()
    extra_images = None
    if images_fn is not None:
        try:
            extra_images = await images_fn()
        except Exception:
            extra_images = None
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
        store.keep_recent(folder, f"{prefix}_*.img", 20)
    except Exception:
        pass
    return png


async def get_index_png(entries: list[dict], quality: str = "hd") -> bytes | None:
    if not entries:
        return None
    html = index_html(entries)
    # 89 个条目约 30 行，HD 触顶后还得重渲染，直接预估 std
    return await _get_png(html, "tokou_index", pre_quality(quality, len(entries)))


async def get_list_png(items: list[dict], quality: str = "hd",
                        cls_key: str | None = None,
                        cls_label: str | None = None,
                        category_name: str | None = None) -> bytes | None:
    if not items:
        return None
    sel = select_servants(items, cls_key, MAX_SERVANTS)
    html = list_html(items, cls_key, cls_label, sel=sel,
                     category_name=category_name)
    return await _get_png(
        html, "tokou_list", pre_quality(quality, sel["shown"] * 2),
        images_fn=lambda: fetch_faces(sel["servants"]))


async def get_target_png(model: dict, quality: str = "hd",
                         category: dict | None = None) -> bytes | None:
    if not model or not model.get("item"):
        return None
    from .tokou import combo_groups
    combos = combo_groups(model, category=category)
    html = target_html(model, category=category, combos=combos)
    servants = [model["item"]]
    weight = 1
    for g in combos.get("groups") or []:
        servants.extend(g.get("shown") or [])
        weight += len(g.get("shown") or [])
    return await _get_png(
        html, "tokou_target", pre_quality(quality, weight * 2),
        images_fn=lambda: fetch_faces(servants))

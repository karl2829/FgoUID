# -*- coding: utf-8 -*-
"""特攻清单 / 从者特攻卡（公共 wiki）。"""
from __future__ import annotations

import hashlib
import html as _html
from pathlib import Path

from . import render, store
from . import stars
from .parsing import FILTER_HINT, MAX_SERVANTS, select_servants
from .trait_card import (_form_labels_for, avatar_grid, class_asset, fetch_faces,
                         pre_quality, servant_notice)
from .form_ui import MarkerAllocator

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "tokou_card.html"
WIDTH, BLEED, MARGIN = 1080, 30, 8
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
        cls_cn = group_rows[0].get("class_cn") or cls
        out.append(
            f'<div class="sec"><div class="bar"></div>'
            f'<img class="cic" src="../assets/{class_asset(cls)}">'
            f'<div class="t">{_esc(cls_cn)}</div><div class="line"></div>'
            f'<div class="n">{len(group_rows)} 位</div></div>'
            + _list_grid(group_rows)
        )
    return "".join(out)


def list_html(items: list[dict], cls_key: str | None = None,
              cls_label: str | None = None, sel: dict | None = None) -> str:
    if not items:
        body = '<div class="empty">尚未同步特攻数据。</div>'
        sub = "0 位从者"
        pill = "0 位"
    else:
        if sel is None:
            sel = select_servants(items, cls_key, MAX_SERVANTS)
        rows = sel["servants"]
        u = sum(1 for x in rows if x.get("universal"))
        m = sum(1 for x in rows if x.get("multiple"))
        body = _list_body(sel)
        if sel["truncated"]:
            sub = (f"共 {sel['matched']} 位 · 仅展示前 {sel['shown']} 位"
                   f"（本页万物 {u} · 多重 {m}）")
            pill = f"前 {sel['shown']} 位"
        elif sel["cls_key"]:
            sub = (f"仅看 {sel['cls_label']} · {sel['matched']} 位 / "
                   f"共 {sel['total']} 位（万物 {u} · 多重 {m}）")
            pill = f"{sel['matched']} 位"
        else:
            sub = f"{sel['matched']} 位从者 · 万物 {u} · 多重 {m}"
            pill = f"{sel['matched']} 位"
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": "特攻从者",
        "SUB": _esc(sub),
        "PILL": _esc(pill),
        "BODY": body,
        "NOTE": _esc(
            "日服 = 仅日服实装 · 万物 = 状态特攻可对任意敌人附加 · 多重 = 2 个以上目标组 · "
            "查某从者的特攻对象：fgo从者特攻 <从者> [职阶] · 职阶筛选：" + FILTER_HINT),
        "FOOT": _esc(FOOT),
    })


def _sources_text(item: dict, group_key: str) -> str:
    from .tokou import group_sources

    srcs = group_sources(item, group_key)
    return "、".join(f"{'宝具' if s == 'np' else '技能'}「{title}」" for s, title in srcs)


def _target_body(model: dict, cls_key: str | None = None,
                 cls_label: str | None = None, info: dict | None = None) -> str:
    from .tokou import filtered_target_groups
    if info is None:
        info = filtered_target_groups(model, cls_key)
    item = model.get("item") or {}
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
    if info["truncated"]:
        out.append(
            f'<div class="warn">⚠ 以下目标超过 {MAX_SERVANTS} 位，仅展示前 {MAX_SERVANTS} 位：'
            f'{_esc("、".join(info["truncated"]))}；可按职阶筛选：{_esc(FILTER_HINT)}</div>'
        )
    elif info["cls_key"]:
        out.append(
            f'<div class="warn">已按职阶筛选：{_esc(info["cls_label"])}'
            f'（其他职阶未展示）；可换用其他职阶筛选：{_esc(FILTER_HINT)}</div>'
        )
    any_target = False
    alloc = MarkerAllocator()
    for ginfo in info["groups"]:
        t = ginfo["target"]
        g = ginfo["key"]
        kind = str(ginfo["kind"] or "")
        sel = ginfo["sel"]
        any_target = True
        if sel is not None:
            cnt = f"{sel['matched']} 位"
            if sel["truncated"]:
                cnt += f"（仅展示前 {sel['shown']} 位）"
        else:
            cnt = "无固定名单"
        src = _sources_text(item, g)
        src_html = f'<div class="src">来源：{_esc(src)}</div>' if src else ""
        out.append(
            f'<div class="thead"><div class="bar"></div>'
            f'<div class="gn">{_esc(t.get("name") or g)}</div>'
            f'<div class="cnt">{_esc(cnt)}</div></div>'
            f'{src_html}'
        )
        if kind in ("trait", "condition"):
            if not sel["servants"]:
                out.append(
                    f'<div class="state-note">{_esc("该职阶无匹配从者。" if info["cls_key"] else "无匹配从者。")}</div>'
                )
            for (_, cls2), rows in _class_groups(sel["servants"]):
                cls_cn = rows[0].get("class_cn") or cls2
                markers = alloc.assign([_form_labels_for(s) for s in rows])
                out.append(
                    f'<div class="csec"><img class="cic" src="../assets/{class_asset(cls2)}">'
                    f'<div class="ct">{_esc(cls_cn)}</div><div class="cl"></div>'
                    f'<div class="cn2">{len(rows)} 位</div></div>'
                    + avatar_grid(rows, markers)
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


def target_html(model: dict, cls_key: str | None = None,
                cls_label: str | None = None, info: dict | None = None) -> str:
    if not model or not model.get("item"):
        return _fill({
            "EYEBROW_RIGHT": EYEBROW, "TITLE": "从者特攻", "SUB": "",
            "PILL": "", "BODY": '<div class="empty">没有找到该从者的技能/宝具特攻。</div>',
            "NOTE": "", "FOOT": _esc(FOOT),
        })
    item = model["item"]
    if info is None:
        from .tokou import filtered_target_groups
        info = filtered_target_groups(model, cls_key)
    sub = f"{item.get('name', '')} · {item.get('class_cn', '')}"
    if info.get("cls_key"):
        sub = f"仅看 {info['cls_label']} · " + sub
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": "从者特攻",
        "SUB": _esc(sub),
        "PILL": f"No.{item.get('collection_no', '')}",
        "BODY": _target_body(model, cls_key, cls_label, info=info),
        "NOTE": _esc(
            "目标从者头像来自 fgo-wiki 目标集合；查清单：fgo特攻 · "
            "查其他从者：fgo从者特攻 <从者> [职阶] · 职阶筛选：" + FILTER_HINT),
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
        for stale in folder.glob(f"{prefix}_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png


async def get_list_png(items: list[dict], quality: str = "hd",
                        cls_key: str | None = None,
                        cls_label: str | None = None) -> bytes | None:
    if not items:
        return None
    sel = select_servants(items, cls_key, MAX_SERVANTS)
    html = list_html(items, cls_key, cls_label, sel=sel)
    return await _get_png(
        html, "tokou_list", pre_quality(quality, sel["shown"]),
        images_fn=lambda: fetch_faces(sel["servants"]))


async def get_target_png(model: dict, quality: str = "hd",
                         cls_key: str | None = None,
                         cls_label: str | None = None) -> bytes | None:
    if not model or not model.get("item"):
        return None
    from .tokou import filtered_target_groups
    info = filtered_target_groups(model, cls_key)
    html = target_html(model, cls_key, cls_label, info=info)
    weight = sum(int((g["sel"] or {}).get("shown") or 0) for g in info["groups"])
    servants = [model["item"]]
    for g in info["groups"]:
        if g["sel"] is not None:
            servants.extend(g["sel"]["servants"])
    return await _get_png(
        html, "tokou_target", pre_quality(quality, weight),
        images_fn=lambda: fetch_faces(servants))

# -*- coding: utf-8 -*-
"""从者资料细分卡：模型 dict → HTML → pytakumi PNG。

三条指令共用 ``templates/servant_detail_card.html``：
身份头完全一样，详情由 ``servant_detail.build`` 按 mode 生成。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "servant_detail_card.html"
WIDTH, BLEED, MARGIN = 1080, 30, 8

FOOT = "数据来源　fgo-wiki · Atlas　｜　版权所有　TYPE-MOON / FGO PROJECT"


def _icon(name: str, cls: str = "") -> str:
    if name:
        return f'<div class="ico"><img src="../assets/{_html.escape(name)}"></div>'
    tag = _html.escape((cls or "")[:1] or "—")
    return f'<div class="ico"><div class="none">{tag}</div></div>'


def _vals(values) -> str:
    if not values:
        return ""
    cells = "".join(f'<div class="val">{_html.escape(str(v))}</div>' for v in values)
    return f'<div class="vals">{cells}</div>'


def _effects(effects) -> str:
    out = []
    for e in effects or []:
        desc = _html.escape(str(e.get("desc") or ""))
        hint = _html.escape(str(e.get("hint") or ""))
        if desc.strip() in ("", "-", "—", "---"):
            continue
        if not desc and not hint:
            continue
        out.append(
            '<div class="eff-row"><div class="eff-desc">' + desc +
            (f'<span class="eff-hint">{hint}</span>' if hint else "") +
            "</div>" + _vals(e.get("values")) +
            (f'<div class="fixed">{_html.escape(str(e.get("fixed")))}</div>'
             if e.get("fixed") else "") +
            "</div>"
        )
    return "".join(out)


def _brief_html(b: dict, command: str) -> str:
    face = (f'<img src="../assets/face.png">' if b.get("face_url")
            else f'<img src="../assets/cls_{_html.escape(b.get("class") or "beast")}.png">')
    set_html = ""
    if b.get("set_label"):
        set_html = (f'<div class="set"><div class="tag">{_html.escape(b["set_label"])}</div>'
                    f'<div class="cmd">{_html.escape(command)}</div></div>')
    else:
        set_html = f'<div class="set"><div class="cmd">{_html.escape(command)}</div></div>'
    stars = f'<span class="stars">★{b["rarity"]}</span>' if b.get("rarity") else ""
    return (
        '<div class="brief">'
        f'<div class="face">{face}</div>'
        '<div class="who">'
        '<div class="eyebrow">F G O U I D&nbsp;&nbsp;／&nbsp;&nbsp;从 者 资 料</div>'
        f'<div class="name">{_html.escape(b.get("name") or "")}</div>'
        + (f'<div class="jp">{_html.escape(b["name_jp"])}</div>' if b.get("name_jp") else "") +
        '<div class="meta">'
        f'<div class="chip">{_html.escape(b.get("class_cn") or b.get("class") or "")}</div>'
        f'{stars}'
        f'<div class="chip">No.{_html.escape(str(b.get("no") or "—"))}</div>'
        '</div></div>'
        f'{set_html}'
        '</div>'
    )


def _skills_html(d: dict) -> str:
    if d.get("missing"):
        return f'<div class="empty">{_html.escape(d["missing"])}</div>'
    out = []
    for sk in d.get("items") or []:
        rank = f'<span class="sk-rank">{_html.escape(str(sk.get("rank") or ""))}</span>' if sk.get("rank") else ""
        cd = f'<span class="sk-cd">CD {_html.escape(str(sk.get("cd") or ""))}</span>' if sk.get("cd") else ""
        jp = f'<div class="sk-jp">{_html.escape(str(sk.get("name_jp") or ""))}</div>' if sk.get("name_jp") else ""
        out.append(
            '<div class="item">' + _icon(str(sk.get("icon") or "")) +
            '<div class="body"><div class="sk-head">'
            f'<div class="sk-name">{_html.escape(str(sk.get("name") or ""))}</div>{rank}{cd}'
            f'</div>{jp}<div class="eff">{_effects(sk.get("effects"))}</div></div></div>'
        )
    return '<div class="list">' + "".join(out) + "</div>"


def _np_html(d: dict) -> str:
    if d.get("missing"):
        return f'<div class="empty">{_html.escape(d["missing"])}</div>'
    np = d.get("np") or {}
    chips = "".join(
        f'<div class="chip {"hot" if i == 0 else ""}">{_html.escape(str(c[0] if isinstance(c, (list, tuple)) else c))}</div>'
        for i, c in enumerate(np.get("chips") or [])
    )
    note = f'<div class="label">{_html.escape(str(np.get("note")))}</div>' if np.get("note") else ""
    return (
        '<div class="np">'
        f'<div class="np-name">{_html.escape(str(np.get("name") or ""))}</div>'
        + (f'<div class="np-sub">{_html.escape(str(np.get("sub") or ""))}</div>' if np.get("sub") else "") +
        f'<div class="np-chips">{chips}</div>'
        f'{note}<div class="eff">{_effects(np.get("effects"))}</div>'
        '</div>'
    )


def _append_html(d: dict) -> str:
    if d.get("missing"):
        return f'<div class="empty">{_html.escape(d["missing"])}</div>'
    out = []
    for sk in d.get("items") or []:
        label = f'<div class="label">{_html.escape(str(sk.get("values_label") or ""))}</div>' if sk.get("values_label") else ""
        out.append(
            '<div class="item">' + _icon(str(sk.get("icon") or "")) +
            '<div class="body">'
            f'<div class="sk-name">{_html.escape(str(sk.get("name") or ""))}</div>'
            f'<div class="plain">{_html.escape(str(sk.get("detail") or ""))}</div>'
            f'{label}{_vals(sk.get("values"))}'
            '</div></div>'
        )
    return '<div class="list">' + "".join(out) + "</div>"


def build_html(built: dict) -> str:
    if not built or built.get("missing"):
        raise ValueError("资料卡模型为空")
    d = built["detail"]
    detail = {"skills": _skills_html, "np": _np_html, "append": _append_html}[d["kind"]](d)
    count = {
        "skills": f'{len(d.get("items") or [])} 条',
        "np": "1 条" if (d.get("np") or {}).get("name") else "",
        "append": f'{len(d.get("items") or [])} 条',
    }[d["kind"]]
    values = {
        "BRIEF": _brief_html(built["brief"], built.get("command") or ""),
        "DETAIL_TITLE": _html.escape(built.get("title") or ""),
        "DETAIL_COUNT": _html.escape(count),
        "DETAIL": detail,
        "HINT": (f'<div class="hintline">{_html.escape(built["hint"])}</div>'
                 if built.get("hint") else ""),
        "FOOT": FOOT,
    }
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in values.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"资料卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_png(built: dict, quality: str = "hd") -> bytes | None:
    if not built or built.get("missing") or not render.available():
        return None
    html = build_html(built)
    key = hashlib.sha1((html + "|" + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"detail_{key}.img"
    if path.is_file():
        return path.read_bytes()

    from ..card import fetch

    names: list[str] = []
    mapping: dict[str, str] = {}
    face_url = (built.get("brief") or {}).get("face_url")
    if face_url:
        mapping["face.png"] = face_url
    d = built.get("detail") or {}
    items = d.get("items") or []
    if d.get("kind") == "np":
        items = []
    for it in items:
        icon = str(it.get("icon") or "")
        if icon:
            names.append(icon)
    images = await asyncio.to_thread(fetch.extra_images, {}, names, 4) if names else {}
    if mapping:
        images.update(await asyncio.to_thread(fetch.remote_images, mapping, 4))
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images or None, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("detail_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

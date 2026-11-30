# -*- coding: utf-8 -*-
"""别名卡：某个从者/礼装/御主衣服在机器人里有哪些叫法。

版式沿用「从者币卡」那套暗金外框（金属描边 + 深蓝渐变），中间是条目信息，
下面是别名胶囊。别名库是全机器人共用的，所以卡片脚注也写清楚这一点。
"""
from __future__ import annotations

import asyncio
import datetime as _dt
import hashlib
import html as _html

from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "alias_card.html"

FACE_URL = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
CE_FACE_URL = "https://static.atlasacademy.io/CN/EquipFaces/f_{}0.png"


def _stamp() -> str:
    now = _dt.datetime.now()
    return now.strftime("%Y-%m-%d") + "　周" + "一二三四五六日"[now.weekday()]


def model_for(etype: str, row, aliases: list[dict]) -> dict:
    """把命中行 + 别名列表转成卡片模型。"""
    from .db import CLASS_CN
    import sqlite3

    eid = str(row["id"])
    keys = set(row.keys()) if hasattr(row, "keys") else set()

    def g(key, default=""):
        return row[key] if key in keys and row[key] is not None else default

    if etype == "servant":
        cls = str(g("servant_class") or "").lower()
        name = str(g("name") or "")
        face, furl = f"face_{eid}.png", FACE_URL.format(eid)
        sub = f"{CLASS_CN.get(cls, cls) or '从者'}　·　{int(g('rarity', 0) or 0)}★"
        cno = f"ID {eid}"
        try:
            from .db import _conn

            con = _conn()
            try:
                r = con.execute("SELECT cno FROM servant_cno WHERE id=?", (eid,)).fetchone()
                if r and r["cno"]:
                    cno = f"图鉴 No.{int(r['cno'])}"
            finally:
                con.close()
        except (sqlite3.Error, TypeError, ValueError):
            pass
    elif etype == "ce":
        name = str(g("name") or "")
        face, furl = f"ce_{eid}.png", CE_FACE_URL.format(eid)
        sub = f"概念礼装　·　{int(g('rarity', 0) or 0)}★　·　COST {int(g('cost', 0) or 0)}"
        cno = f"ID {eid}"
    else:
        name = str(g("name") or "")
        face = f"mc_icon_{eid}.png"
        furl = str(g("icon_url") or "")
        sub = "御主衣服"
        cno = f"ID {eid}"
    builtin = _split_builtin(g("aliases")) if etype == "servant" else []
    return {"etype": etype, "id": eid, "name": name, "face": face, "face_url": furl,
            "sub": sub, "cno": cno, "aliases": aliases, "builtin": builtin}


def _split_builtin(raw) -> list[str]:
    """servants.aliases 是「284、C呆、aetly、…」这种，去掉纯数字（图鉴号）。"""
    out, seen = [], set()
    for part in str(raw or "").replace(",", "、").split("、"):
        p = part.strip()
        if not p or p.isdigit() or p in seen:
            continue
        seen.add(p)
        out.append(p)
    return out


def alias_html(model: dict) -> str:
    esc = _html.escape
    builtin = model.get("builtin") or []
    custom = model.get("aliases") or []

    def chips(items, with_author):
        return "".join(
            f'<div class="chip">{esc(a)}</div>' if not with_author else
            f'<div class="chip">{esc(a.get("alias") or "")}'
            + (f'<i>{esc(str(a.get("by") or "")[:12])}</i>' if a.get("by") else "")
            + '</div>'
            for a in items)

    body = (
        '<div class="sec"><div class="bar"></div><b>内置叫法</b>'
        f'<div class="n">{len(builtin)} 个</div></div>'
        + (f'<div class="chips">{chips(builtin, False)}</div>' if builtin
           else '<div class="empty">这个条目没有内置叫法</div>')
        + '<div class="sec"><div class="bar"></div><b>机器人里大家加的</b>'
        f'<div class="n">{len(custom)} 个</div></div>'
        + (f'<div class="chips">{chips(custom, True)}</div>' if custom
           else '<div class="empty">还没有人加过，发「fgo别名 添加 …」试试</div>')
    )
    html = TEMPLATE.read_text(encoding="utf-8")
    total = len(builtin) + len(custom)
    for key, val in {
        "TITLE": esc(model.get("name") or ""),
        "TODAY": _stamp(),
        "FACE": model["face"],
        "NAME": esc(model.get("name") or ""),
        "SUB": esc(model.get("sub") or ""),
        "CNO": esc(model.get("cno") or ""),
        "COUNT": str(total),
        "BODY": body,
        "HINT": "加叫法：fgo别名 添加 &lt;名称&gt; &lt;叫法&gt;　·　删：fgo别名 删除 &lt;叫法&gt;",
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"别名卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_alias_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    html = alias_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"alias_{key}.img"
    if path.is_file():
        return path.read_bytes()
    from ..card import fetch as card_fetch

    images = await asyncio.to_thread(
        card_fetch.remote_images, {model["face"]: model["face_url"]}, 4)
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, bleed=28, margin=8)
    try:
        path.write_bytes(png)
        for stale in folder.glob("alias_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

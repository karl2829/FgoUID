# -*- coding: utf-8 -*-
"""从者资料细分卡：模型 dict → HTML → pytakumi PNG。

三条指令共用 ``templates/servant_detail_card.html``：
身份头完全一样，详情由 ``servant_detail.build`` 按 mode 生成。
样式沿用从者卡的技能/宝具卡片语言（圆角面板、圆形图标、独立数值格）。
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


def _icon(name: str) -> str:
    if name:
        return f'<div class="sk-ico"><img src="../assets/{_html.escape(name)}"></div>'
    return '<div class="sk-ico"><div class="none">—</div></div>'


def _vals(values, fixed: str = "") -> str:
    """数值格；没有数值时也要占一个整宽占位（固定值或 ∅），不要留空行。"""
    if values:
        if len(values) == 1:
            return f'<div class="vals v1"><div class="vc">{_html.escape(str(values[0]))}</div></div>'
        cls = "v10" if len(values) > 5 else "v5"
        cells = [f'<div class="vc">{_html.escape(str(v))}</div>' for v in values]
        return f'<div class="vals {cls}">' + "".join(cells) + "</div>"
    if fixed:
        return (f'<div class="vals v1"><div class="vc fixcell">固定值 '
                f'{_html.escape(str(fixed))}</div></div>')
    return '<div class="vals v1"><div class="vc nonecell">∅</div></div>'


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
            '<div class="eb"><div class="eb-d"><div class="n">' + desc + "</div>" +
            (f'<div class="h">{hint}</div>' if hint else "") +
            "</div>" + _vals(e.get("values"), e.get("fixed")) +
            "</div>"
        )
    return "".join(out)


def _brief_html(b: dict, title: str) -> str:
    face_name = b.get("face_name") or f"face_CN_{b.get('servant_id') or '0'}.png"
    face = (f'<img src="../assets/{_html.escape(str(face_name))}">' if b.get("face_url")
            else f'<img src="../assets/cls_{_html.escape(b.get("class") or "beast")}.png">')
    cls_icon = str(b.get("class_icon") or "")
    if cls_icon:
        cls_chip = (f'<span class="mchip cls"><img class="cls-ico" '
                    f'src="../assets/{_html.escape(cls_icon)}"></span>')
    else:
        cls_chip = f'<span class="mchip">{_html.escape(b.get("class_cn") or b.get("class") or "")}</span>'
    stars = f'<span class="stars">★{b["rarity"]}</span>' if b.get("rarity") else ""
    camp = str(b.get("camp") or "")
    camp_chip = (f'<span class="mchip">阵营 {_html.escape(camp)}</span>' if camp else "")
    set_chip = (f'<span class="mchip set">{_html.escape(str(b["set_label"]))}</span>'
                if b.get("set_label") else "")
    traits = [str(t) for t in (b.get("traits") or []) if str(t).strip()]
    traits_html = ""
    if traits:
        try:
            from ..card import build as card_build
            traits_html = card_build.build_traits({
                "traits": traits,
                "gender": b.get("gender") or "",
                "collection_no": b.get("collection_no") or 0,
                "class": b.get("class") or "",
                "_bond_terms": b.get("_bond_terms") or [],
            }, budget=60.0)
        except Exception:
            traits_html = "<i>·</i>".join(_html.escape(t) for t in traits)
    info = ""
    if camp or traits_html:
        camp_line = (f'<div class="camp-line"><span class="lb">阵营</span>'
                     f'<b>{_html.escape(camp)}</b></div>' if camp else "")
        traits_line = (f'<div class="traits-inline"><span class="lb">特性</span>{traits_html}</div>'
                       if traits_html else "")
        info = f'<div class="info-panel">{camp_line}{traits_line}</div>'
    right = f'<div class="who-r">{info}</div>' if info else ""
    return (
        '<header class="hd"><div class="hd-l">'
        '<div class="eyebrow">F G O U I D&nbsp;&nbsp;／&nbsp;&nbsp;<b>从 者 资 料</b></div>'
        '<h1>从者资料</h1>'
        f'<div class="sub">{_html.escape(title)}</div>'
        '</div>'
        f'<div class="pill"><i></i>{_html.escape(str(b.get("acquisition") or "FGO"))}</div>'
        '</header>'
        '<div class="who"><div class="who-l">'
        f'<div class="face">{face}</div>'
        '<div class="who-tx">'
        f'<div class="name">{_html.escape(b.get("name") or "")}</div>'
        + (f'<div class="jp">{_html.escape(b["name_jp"])}</div>' if b.get("name_jp") else "") +
        '<div class="meta">'
        f'{cls_chip}{stars}'
        f'<span class="mchip">No.{_html.escape(str(b.get("no") or "—"))}</span>'
        f'{camp_chip}{set_chip}'
        '</div></div></div>'
        f'{right}</div>'
    )

def _skill_card(sk: dict) -> str:
    rank = f'<div class="rk">{_html.escape(str(sk.get("rank") or ""))}</div>' if sk.get("rank") else ""
    cd = f'<div class="cd">CD <b>{_html.escape(str(sk.get("cd") or ""))}</b></div>' if sk.get("cd") else ""
    jp = f'<div class="nm-jp">{_html.escape(str(sk.get("name_jp") or ""))}</div>' if sk.get("name_jp") else ""
    return (
        '<div class="sk"><div class="sk-h">' + _icon(str(sk.get("icon") or "")) +
        f'<div class="sk-nm"><div class="nm-row"><div class="nm">{_html.escape(str(sk.get("name") or ""))}</div>'
        f'{rank}</div>{jp}</div>'
        f'{cd}</div>'
        f'<div class="eff">{_effects(sk.get("effects"))}</div></div>'
    )


def _append_card(sk: dict) -> str:
    label = (f'<div class="ap-lb">{_html.escape(str(sk.get("values_label") or ""))}</div>'
             if sk.get("values_label") else "")
    return (
        '<div class="sk"><div class="sk-h">' + _icon(str(sk.get("icon") or "")) +
        f'<div class="sk-nm"><div class="nm">{_html.escape(str(sk.get("name") or ""))}</div></div>'
        '</div>'
        f'<div class="eff"><div class="ap-d">{_html.escape(str(sk.get("detail") or ""))}</div>'
        f'{label}{_vals(sk.get("values"))}</div></div>'
    )


def _chip_cls(text: str, idx: int) -> str:
    t = str(text or "")
    if idx == 0:
        for key, cls in (("Buster", "c-buster"), ("Arts", "c-arts"),
                         ("Quick", "c-quick"), ("Extra", "c-type")):
            if key.lower() in t.lower():
                return cls
        return "c-type"
    if "全体" in t:
        return "c-aoe"
    if "单体" in t:
        return "c-single"
    if "辅助" in t:
        return "c-support"
    return "c-type"


def _np_html(d: dict) -> str:
    if d.get("missing"):
        return f'<div class="empty">{_html.escape(d["missing"])}</div>'
    np = d.get("np") or {}
    chips = []
    for i, c in enumerate(np.get("chips") or []):
        text = str(c[0] if isinstance(c, (list, tuple)) else c)
        chips.append(f'<div class="chip {_chip_cls(text, i)}">{_html.escape(text)}</div>')
    rank = f'<div class="np-rank">{_html.escape(str(np.get("rank") or ""))}</div>' if np.get("rank") else ""
    note = f'<div class="np-sub">{_html.escape(str(np.get("note")))}</div>' if np.get("note") else ""
    return (
        '<div class="np"><div class="np-head"><div class="goldbar"></div>'
        '<div class="np-label">宝具</div><div class="spacer"></div>'
        f'{rank}</div>'
        f'<div class="np-name-row"><div class="np-name">{_html.escape(str(np.get("name") or ""))}</div>'
        + (f'<div class="np-sub">{_html.escape(str(np.get("sub") or ""))}</div>' if np.get("sub") else "") +
        f'{note}</div>'
        f'<div class="chips">{"".join(chips)}</div>'
        f'<div class="np-e">{_effects(np.get("effects"))}</div></div>'
    )


def build_html(built: dict) -> str:
    if not built or built.get("missing"):
        raise ValueError("资料卡模型为空")
    d = built["detail"]
    detail = {"skills": lambda x: '<div class="list">' + "".join(_skill_card(sk) for sk in x.get("items") or []) + "</div>",
              "append": lambda x: '<div class="list">' + "".join(_append_card(sk) for sk in x.get("items") or []) + "</div>",
              "np": _np_html}[d["kind"]](d)
    if d.get("missing"):
        detail = f'<div class="empty">{_html.escape(d["missing"])}</div>'
    count = {
        "skills": f'{len(d.get("items") or [])} 条',
        "np": "1 条" if (d.get("np") or {}).get("name") else "",
        "append": f'{len(d.get("items") or [])} 条',
    }[d["kind"]]
    values = {
        "BRIEF": _brief_html(built["brief"], built.get("title") or ""),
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
    face_name = (built.get("brief") or {}).get("face_name")
    if face_url and face_name:
        mapping[str(face_name)] = face_url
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

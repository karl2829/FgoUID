# -*- coding: utf-8 -*-
"""待强化卡：日服已开强化本、国服还没实装的从者头像墙（按职阶分组）。

展示规则（2026-12）：头像不标星级时，左上角标职阶图标，颜色按稀有度
—— 5/4★ 金、3★ 银、2/1★ 铜。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "strengthen_card.html"
FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
WIDTH, BLEED, MARGIN = 1080, 30, 8
COLS = 9

CLS_CN = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "avenger": "复仇者",
    "alterego": "他人格", "mooncancer": "月之癌", "foreigner": "降临者",
    "pretender": "伪装者", "beast": "兽",
}
CLS_ORDER = [k for k in CLS_CN]


def build() -> dict:
    """svt_strengthening → 按职阶分组的模型。"""
    from .db import _conn

    con = _conn()
    try:
        rows = con.execute(
            "SELECT svt_id, svt_name_cn, cls, rarity, kind, num,"
            " op.quest_name, op.opened_at, op.opened_date"
            " FROM svt_strengthening op ORDER BY svt_id, kind, num").fetchall()
    finally:
        con.close()
    by_svt: dict[str, dict] = {}
    for svt_id, name, cls, rarity, kind, num, qname, opened_at, opened_date in rows:
        it = by_svt.setdefault(str(svt_id), {
            "svt_id": str(svt_id), "name": str(name or ""),
            "cls": str(cls or ""), "rarity": int(rarity or 0), "tags": [],
            "quest_name": str(qname or ""), "opened_at": int(opened_at or 0),
            "opened_date": str(opened_date or ""),
        })
        label = ("技能" if str(kind) == "skill" else "宝具") + str(num or "")
        if label not in it["tags"]:
            it["tags"].append(label)
    groups = []
    for cls in CLS_ORDER:
        items = [v for v in by_svt.values() if v["cls"] == cls]
        if not items:
            continue
        # 特殊要求：按强化时间正序（最早在前），没有时间的排最后
        items.sort(key=lambda x: (x["opened_at"] or 10**12, x["name"]))
        for it in items:
            it["face"] = f"face_{it['svt_id']}.png"
            it["face_url"] = FACE.format(it["svt_id"])
            it["tag"] = "·".join(it["tags"][:2])
        groups.append({"cls": cls, "cls_cn": CLS_CN.get(cls, cls),
                       "items": items})
    skills = sum(1 for v in by_svt.values() for t in v["tags"] if t.startswith("技能"))
    nps = sum(1 for v in by_svt.values() for t in v["tags"] if t.startswith("宝具"))
    return {"groups": groups, "total": len(by_svt), "skills": skills, "nps": nps}


def _tier(rarity: int) -> str:
    r = int(rarity or 0)
    return "gold" if r >= 4 else ("silver" if r == 3 else "bronze")


def _cells(items: list) -> str:
    esc = _html.escape
    out = []
    for it in items:
        cls = str(it["cls"]).lower()
        tier = _tier(it["rarity"])
        suffix = "" if tier == "gold" else f"_{tier}"
        icon = (f'<div class="cic"><img src="../assets/cls_{cls}{suffix}.png">'
                f'</div>') if cls else ""
        date = it.get("opened_date") or ""
        out.append(
            f'<div class="cell"><img src="../assets/{it["face"]}">{icon}'
            f'<div class="tag">{esc(it["tag"])}</div>'
            f'<div class="nm"><div class="n">{esc(it["name"])}</div>'
            f'<div class="d">{esc(date)}</div></div></div>')
    rows = ["".join(out[i:i + COLS]) for i in range(0, len(out), COLS)]
    return "".join(f'<div class="wrow">{r}</div>' for r in rows)


def _body(model: dict) -> str:
    if not model or not model.get("groups"):
        return '<div class="grid"><div class="empty">目前没有待强化的从者</div></div>'
    out = []
    for g in model["groups"]:
        out.append(
            f'<div class="sec"><div class="bar"></div>'
            f'<div class="t">{_html.escape(g["cls_cn"])}</div><div class="line"></div>'
            f'<div class="n">{len(g["items"])} 位</div></div>'
            f'<div class="grid">{_cells(g["items"])}</div>')
    return "".join(out)


def _chips(model: dict) -> str:
    items = [("共 <b>%d</b> 位" % model["total"], "hot"),
             ("技能 <b>%d</b>" % model["skills"], ""),
             ("宝具 <b>%d</b>" % model["nps"], "")]
    dates = sorted(it["opened_date"] for g in model["groups"] for it in g["items"]
                   if it.get("opened_date"))
    if dates:
        items.append(("最早 <b>%s</b>" % dates[0], ""))
        items.append(("最近 <b>%s</b>" % dates[-1], ""))
    return "".join(f'<div class="chip {c}">{t}</div>' for t, c in items)


def strengthen_html(model: dict) -> str:
    esc = _html.escape
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "SCOPE": "",
        "SPAN": esc("日服已开强化本 · 国服尚未实装　·　按职阶分组"),
        "NOTE_TOP": esc(f"共 {model['total']} 位"),
        "CHIPS": _chips(model),
        "BODY": _body(model),
        "NOTE": esc("查细则：fgo强化 <从者名/别名>　·　数据来源 fgo-wiki（CN/JP 技能版本对比）"),
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"待强化卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_strengthen_png(model: dict, quality: str = "hd") -> bytes | None:
    if not model or not model.get("groups"):
        return None
    html = strengthen_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"strengthen_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None

    from ..card import fetch

    mapping = {}
    for g in model["groups"]:
        for it in g["items"]:
            mapping[it["face"]] = it["face_url"]
    images = await asyncio.to_thread(fetch.remote_images, mapping, 4) if mapping else None
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("strengthen_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

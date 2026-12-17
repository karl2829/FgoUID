# -*- coding: utf-8 -*-
"""从者立绘：公共 wiki 从者卡模型 → 四张原始立绘 + 左下信息。

口径：
  * 只取 ``art_urls`` 前 4 张（4 张再临）；灵衣/第 5 张起不展示。
  * 不按 URL 去重：赠送四星前 3 张相同也按 4 格展示。
  * 0 张（手工玛修）补 a@1/a@2/b@1/b@2 候选；1~3 张保留缺图占位，不重复凑数。
  * 只读 fgo.db + Atlas 立绘 CDN，不读登录快照；不写库。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from . import db
from .stars import span as _star_span, tier as _star_tier

ASSETS = Path(__file__).resolve().parent.parent / "assets"
FOOT = "数据来源　fgo-wiki・Atlas Academy API　｜　版权所有　TYPE-MOON / FGO PROJECT"


def _hash_url(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]


def _class_icon(klass: str, rarity) -> str:
    k = (klass or "").lower()
    t = _star_tier(rarity)
    suffix = "" if t == "gold" else f"_{t}"
    for name in (f"cls_{k}{suffix}.png", f"cls_{k}.png", "cls_13.png"):
        if k and (ASSETS / name).is_file():
            return name
    return "cls_13.png"


def _stars_html(rarity) -> str:
    html = _star_span(rarity, "font-size:12px")
    if not html and int(rarity or 0) > 0:
        return f'<span class="star0">★{int(rarity)}</span>'
    return html


def _no(model: dict) -> str:
    no = str(model.get("no") or "").strip()
    if no:
        return no
    try:
        cno = int(model.get("collection_no") or 0)
    except (TypeError, ValueError):
        cno = 0
    return f"{cno:03d}" if cno else "—"


def _fallback_urls(sid: str, region: str) -> list[str]:
    base = f"https://static.atlasacademy.io/{region}/CharaGraph/{sid}/"
    return [f"{base}{sid}a@1.png", f"{base}{sid}a@2.png",
            f"{base}{sid}b@1.png", f"{base}{sid}b@2.png"]


def build(servant_id: str, region: str | None = None) -> dict:
    model = db.load_card_model(str(servant_id), region)
    if not model:
        return {"missing": True, "servant_id": str(servant_id)}
    model = dict(model)
    sid = str(model.get("servant_id") or servant_id)
    rg = str(model.get("_region") or region or "CN").upper()
    raw = [str(u) for u in (model.get("art_urls") or []) if u]
    if not raw:
        raw = _fallback_urls(sid, rg)
    arts = []
    for i in range(4):
        url = raw[i] if i < len(raw) else ""
        arts.append({
            "index": i + 1,
            "url": url,
            "name": f"chara_{sid}_{i + 1}_{_hash_url(url)}.png" if url else "",
        })
    return {
        "missing": False,
        "servant_id": sid,
        "name": str(model.get("name") or ""),
        "name_jp": str(model.get("name_jp") or ""),
        "no": _no(model),
        "rarity": int(model.get("rarity") or 0),
        "class": str(model.get("class") or ""),
        "class_icon": _class_icon(str(model.get("class") or ""), model.get("rarity")),
        "artist": str(model.get("artist") or "—"),
        "cv": str(model.get("cv") or "—"),
        "stars_html": _stars_html(model.get("rarity")),
        "arts": arts,
        "region": rg,
    }


def format_text(built: dict) -> str:
    if not built or built.get("missing"):
        return "没有找到这个从者的立绘。"
    lines = [f"【{built.get('name') or '未知'}】No.{built.get('no') or '—'}"]
    for a in built.get("arts") or []:
        if a.get("url"):
            lines.append(f"{a.get('index')}. {a['url']}")
        else:
            lines.append(f"{a.get('index')}. 立绘暂缺")
    return "\n".join(lines)

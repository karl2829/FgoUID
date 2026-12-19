"""从者币卡片：五星/四星排行，或单个从者查询。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html

from . import card_time, player_identity, render, store
from . import stars as _stars
from .account_card import CLASS_CN, FACE, TEMPLATE

TEMPLATE_FILE = TEMPLATE.parent / "coins_card.html"


def _stamp(model_saved_at: int = 0) -> tuple[str, str, bool]:
    return card_time.labels(model_saved_at)


def coins_html(rows: list[dict], rarity: int, saved_at: int = 0,
               single: dict | None = None, all_rows: list[dict] | None = None,
               owner: dict | None = None) -> str:
    esc = _html.escape
    today, data_at, stale = _stamp(saved_at)
    full = all_rows if all_rows is not None else rows
    total = sum(int(r.get("num") or 0) for r in full)
    peak = int(full[0]["num"]) if full else 0

    grand = sum(int(r.get("total") or 0) for r in full)
    summary = "" if single else "".join([
        f'<div class="b"><div class="k">从者数</div><div class="v">{len(full)} 骑</div></div>',
        f'<div class="b"><div class="k">现存从者币</div><div class="v">{total:,}</div></div>',
        f'<div class="b"><div class="k">累计获得</div><div class="v">{grand:,}</div></div>',
        f'<div class="b"><div class="k">最高</div><div class="v">{peak:,}</div></div>',
    ])

    if single:
        sid = int(single["svt_id"])
        body = (f'<div class="single"><div class="face"><img src="../assets/face_{sid}.png"></div>'
                f'<div class="info"><div class="nm">{esc(single["name"])}</div>'
                f'<div class="cl">{esc(CLASS_CN.get(single.get("cls", ""), single.get("cls", "")))}'
                f'　·　{_stars.span(single.get("rarity", 0))}</div>'
                f'<div class="v">{int(single["num"]):,}<s>枚 现存</s></div>'
                + ('<div class="sub2">活动赠送从者，累计无法推算</div>'
                   if single.get("no_total") else
                   f'<div class="sub2">累计 '
                   f'<b>{"≈" if single.get("total_est") else ""}{int(single.get("total") or 0):,}</b>'
                   f'　·　已消耗 <b>{int(single.get("spent") or 0):,}</b></div>')
                + f'<div class="tag">{esc(single.get("rank_text", ""))}</div></div></div>')
        title = "从者币"
    else:
        top = max((int(r.get("num") or 0) for r in rows), default=1) or 1
        items = []
        for i, r in enumerate(rows, 1):
            sid = int(r["svt_id"])
            w = max(4, round(int(r.get("num") or 0) / top * 100))
            cls = "row top" if i <= 3 else "row"
            rk = (f'<div class="rk"><img src="../assets/rank_{i}.png"></div>'
                  if i <= 3 else f'<div class="rk">{i}</div>')
            items.append(
                f'<div class="{cls}">{rk}'
                f'<div class="face"><img src="../assets/face_{sid}.png"></div>'
                f'<div class="info"><div class="nm">{esc(r["name"])}</div>'
                f'<div class="bar"><div class="fill" style="width:{w}%"></div></div></div>'
                f'<div class="n"><b>{int(r.get("num") or 0):,}</b>'
                + ('<i>累计 —</i>' if r.get("no_total") else
                   f'<i>累计 {int(r.get("total") or 0):,}</i>') + '</div></div>')
        body = f'<div class="list">{"".join(items)}</div>'
        _rar_cn = {1: "一星", 2: "二星", 3: "三星", 4: "四星", 5: "五星"}
        title = f"从者币 · {_rar_cn.get(int(rarity), f'{rarity}星')}" if rarity else "从者币"

    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    for key, val in {"TITLE": title, "TODAY": today, "DATA_AT": data_at,
                     "DATA_CLS": "warn" if stale else "",
                     "OWNER": player_identity.block(owner, show_push=False),
                     "SUMMARY": summary, "BODY": body}.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"从者币卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_coins_png(rows: list[dict], rarity: int, quality: str = "std",
                        saved_at: int = 0, single: dict | None = None,
                        all_rows: list[dict] | None = None,
                        owner: dict | None = None) -> bytes | None:
    if not render.available() or not rows:
        return None
    html = coins_html(rows, rarity, saved_at, single, all_rows, owner)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"coins_{key}.img"
    if path.is_file():
        return path.read_bytes()
    from ..card import fetch as card_fetch

    mapping = {}
    if owner and owner.get("face") and owner.get("face_url"):
        mapping[owner["face"]] = owner["face_url"]
    for r in rows:
        sid = int(r["svt_id"])
        mapping[f"face_{sid}.png"] = FACE.format(sid)
    if single:
        sid = int(single["svt_id"])
        mapping[f"face_{sid}.png"] = FACE.format(sid)
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 12)
    png = await render.render_png(html, TEMPLATE_FILE.parent, quality=quality,
                                  extra_images=images, bleed=40, margin=8)
    try:
        path.write_bytes(png)
        for stale in folder.glob("coins_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

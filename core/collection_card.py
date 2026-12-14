# -*- coding: utf-8 -*-
"""从者图鉴卡：按实装顺序（图鉴编号倒序）铺头像，标持有数量与获得状态。

初版只做 5★ / 4★：
  fgo图鉴              → 五星
  fgo图鉴 4星          → 四星
  fgo图鉴 全部         → 五星 + 四星
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, player_identity, render, store
from .userprofile import split_account

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "collection_card.html"
FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
WIDTH, BLEED, MARGIN = 1080, 28, 8
PER_ROW = 10


# 职阶筛选词 → 内部职阶名（支持多个叫法）
CLS_WORDS = {
    "剑": "saber", "剑士": "saber", "saber": "saber",
    "弓": "archer", "弓兵": "archer", "archer": "archer",
    "枪": "lancer", "枪兵": "lancer", "lancer": "lancer",
    "骑": "rider", "骑兵": "rider", "rider": "rider",
    "术": "caster", "魔术师": "caster", "法师": "caster", "caster": "caster",
    "杀": "assassin", "暗匿者": "assassin", "assassin": "assassin",
    "狂": "berserker", "狂战士": "berserker", "berserker": "berserker",
    "裁": "ruler", "裁定者": "ruler", "ruler": "ruler",
    "仇": "avenger", "复仇者": "avenger", "avenger": "avenger",
    "月癌": "moonCancer", "月之癌": "moonCancer", "mooncancer": "moonCancer",
    "ae": "alterEgo", "他人格": "alterEgo", "alterego": "alterEgo",
    "降临": "foreigner", "降临者": "foreigner", "foreigner": "foreigner",
    "伪装": "pretender", "伪装者": "pretender", "pretender": "pretender",
    "盾": "shielder", "盾兵": "shielder", "shielder": "shielder",
    "兽": "beast", "beast": "beast",
}
CLS_CN = {"saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
          "caster": "魔术师", "assassin": "暗匿者", "berserker": "狂战士",
          "ruler": "裁定者", "avenger": "复仇者", "alterEgo": "他人格",
          "moonCancer": "月之癌", "foreigner": "降临者", "pretender": "伪装者",
          "shielder": "盾兵", "beast": "兽"}


def collect(user_id: str | None, mode: str = "5", cls: str = "") -> dict:
    """mode: 5 / 4；cls: 内部职阶名（空 = 不过滤）"""
    from . import db as _db
    from . import userprofile

    rarities = {"5": [5], "4": [4]}.get(mode) or [5]
    con = _db._conn()
    try:
        sql = ("SELECT id, name_cn AS name, name_jp, rarity, servant_class, gacha FROM servant_entities"
               f" WHERE cn_released=1 AND rarity IN ({','.join('?' * len(rarities))})"
               "   AND gacha != 'enemyCollectionDetail'")
        args: list = list(rarities)
        if cls:
            sql += " AND servant_class = ?"
            args.append(cls)
        sql += " ORDER BY CAST(id AS INTEGER) DESC"
        rows = list(con.execute(sql, args))
        cno = {int(r[0]): int(r[1]) for r in con.execute("SELECT id, cno FROM servant_cno")}
    finally:
        con.close()

    owned: dict[int, int] = {}
    uid = None
    saved_at = 0
    try:
        from . import profile_store

        uid = profile_store.uid_of(user_id) if user_id else None
        if uid:
            meta = userprofile.load_meta(uid) or {}
            saved_at = int((userprofile.info(uid) or {}).get("saved_at") or 0)
            # 玛修这类「主线赠送」不进 userSvtCollection，要从 userSvt 补进来
            for k, v in (meta.get("usv_raw") or {}).items():
                try:
                    n = max(int(v.get("treasureDeviceLv1") or 1), 1)
                except (TypeError, ValueError, AttributeError):
                    continue
                owned[int(k)] = max(owned.get(int(k), 0), n)
            for k, v in (meta.get("coll_raw") or {}).items():
                try:
                    n = max(int(v.get("totalGetNum") or 0), int(v.get("getNum") or 0))
                except (TypeError, ValueError, AttributeError):
                    continue
                if n > 0:
                    owned[int(k)] = n
    except Exception:
        pass

    items = []
    for sid, name, name_jp, rarity, scls, gacha in rows:
        sid = int(sid)
        n = owned.get(sid, 0)
        unobtainable = str(gacha or "") == "不可获得"
        # 玛修是主线赠送，人人都有；也不显示持有数量
        special = "玛修" in str(name or "") or sid == 800100
        if special:
            n = max(n, 1)
        items.append({
            "sid": sid, "name": name or "", "cno": cno.get(sid, 0),
            "rarity": int(rarity or 0), "cls": scls or "", "owned": n,
            "unobtainable": unobtainable, "special": special,
            "face": f"fig_{sid}.png", "face_url": FACE.format(sid),
        })
    items.sort(key=lambda x: -x["cno"])
    # 图鉴只有一张图，必须标清是谁的：身份条（御主名/游戏 UID/中意从者头像）
    owner = {}
    try:
        if uid:
            prof = userprofile.load(uid) or {}
            owner = player_identity.build(prof, uid)
    except Exception:
        owner = {}
    display_uid = split_account(uid)[1] if uid else ""
    return {
        "mode": mode, "items": items, "owner": owner,
        "rarities": rarities,
        "total": len(items),
        "got": sum(1 for x in items if x["owned"]),
        "got_all": sum(1 for x in items if x["owned"]),  # 兼容
        "uid": display_uid,
        "account": uid,
        "saved_at": saved_at,
        "title": ("五星" if rarities == [5] else "四星")
                 + (f" · {CLS_CN.get(cls, cls)}" if cls else ""),
        "cls": cls,
    }


def _grid(items: list[dict]) -> str:
    out = []
    for it in items:
        got = it["owned"] > 0
        un = it.get("unobtainable")
        special = it.get("special")
        if special:
            badge = ""                                  # 玛修：不显示数量
        elif un:
            badge = '<span class="cnt na">—</span>'
        else:
            badge = (f'<span class="cnt">×{it["owned"]}</span>' if got else
                     '<span class="cnt zero">×0</span>')
        # 不可获得 / 玛修都保持亮；只有「能获得但没拿到」的才压暗
        dim = (not got) and not un and not special
        cls = "cell off" if dim else "cell"
        if un:
            label, st_cls = "不可获得", "x"
        elif got or special:
            label, st_cls = "已获得", "y"
        else:
            label, st_cls = "未获得", "n"
        out.append(
            f'<div class="{cls}"><img src="../assets/{it["face"]}">{badge}'
            f'<div class="st {st_cls}">{label}</div></div>')
    return "".join(out)


def html(model: dict) -> str:
    esc = _html.escape
    tpl = TEMPLATE.read_text(encoding="utf-8")
    pct = (model["got"] / model["total"] * 100) if model["total"] else 0
    today, data_at, stale = card_time.labels(model.get("saved_at"))
    for key, val in {
        "TITLE": esc(model["title"]),
        "TODAY": today,
        "DATA_AT": data_at,
        "DATA_CLS": "warn" if stale else "",
        "OWNER": player_identity.block(model.get("owner"), show_push=False),
        "COUNT": f'{model["got"]} / {model["total"]}',
        "PCT": f"{pct:.1f}%",
        "GRID": _grid(model["items"]),
    }.items():
        tpl = tpl.replace("{{%s}}" % key, val)
    left = [m for m in tpl.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"图鉴模板还有未填充占位符：{left[:3]}")
    return tpl


async def get_png(model: dict, quality: str = "hd") -> bytes | None:
    # 图鉴是上百个头像的大图（hd PNG 能到 8MB+，base64 有截断风险），大图改同分辨率 WebP
    if quality == "hd" and len(model.get("items") or []) >= 100:
        quality = "std"
    h = html(model)
    key = hashlib.sha1((h + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"coll_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None
    from ..card import fetch as card_fetch

    mapping = {it["face"]: it["face_url"] for it in model["items"]}
    owner = model.get("owner") or {}
    if owner.get("face") and owner.get("face_url"):
        mapping[owner["face"]] = owner["face_url"]
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 8)
    png = await render.render_png(h, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("coll_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png


def text(model: dict) -> str:
    head = f"【{model['title']}图鉴】{model['got']}/{model['total']}"
    got = [x["name"] for x in model["items"] if x["owned"]][:20]
    miss = [x["name"] for x in model["items"] if not x["owned"]][:20]
    lines = [head,
             "已获得：" + ("、".join(got) if got else "无"),
             "未获得：" + ("、".join(miss) if miss else "无")]
    return "\n".join(lines)

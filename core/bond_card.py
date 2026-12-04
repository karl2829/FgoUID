# -*- coding: utf-8 -*-
"""羁绊加成礼装卡：一张礼装 → 达标从者（按职阶分组，5★/4★ 默认，``全部`` 看全）。

从者头像走 ``static.atlasacademy.io/CN/Faces``，和档案卡同一套缓存。
放不下就分页：每页最多 ``PER_PAGE`` 个头像，且尽量在「职阶」之间断开。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import render, store
from .db import bond_bonus_servants, bond_bonus_one

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "bond_card.html"
FACE_URL = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
# 官方小图：礼装的方脸图（128×128），比从 512×875 大图里硬裁靠谱得多
CE_FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
CE_FACE_JP = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"

FACE_URL_JP = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"   # 日服限定从者国服图库里没有

RENDER_VERSION = 10      # 改渲染/预缩逻辑时 +1，强制作废旧卡
PER_PAGE = 96          # 每页头像上限（8 个/行 × 12 行）
COLS = 9
WIDTH, BLEED, MARGIN = 1080, 32, 8

# 中文职阶 → 资源里的图标名
NORMAL7 = ("剑士", "弓兵", "枪兵", "骑兵", "魔术师", "暗杀者", "狂战士")
EX1 = ("盾兵", "裁定者", "复仇者", "MoonCancer")
EX2 = ("Alterego", "降临者", "Pretender", "Beast")

CLS_KEY = {
    "剑士": "saber", "弓兵": "archer", "枪兵": "lancer", "骑兵": "rider",
    "魔术师": "caster", "暗杀者": "assassin", "狂战士": "berserker",
    "裁定者": "ruler", "复仇者": "avenger", "Alterego": "alterego",
    "MoonCancer": "mooncancer", "降临者": "foreigner", "Pretender": "pretender",
    "盾兵": "shielder", "Beast": "beast",
}
# 游戏里的职阶顺序：常规七 → 盾 → 特殊
CLS_ORDER = ["剑士", "弓兵", "枪兵", "骑兵", "魔术师", "暗杀者", "狂战士", "盾兵",
             "裁定者", "复仇者", "MoonCancer", "Alterego", "降临者", "Pretender",
             "Beast"]


def _fit(blob: bytes, w: int, h: int, crop_top: bool = True) -> bytes:
    """把礼装卡面缩到显示尺寸。

    pytakumi 对「大图塞小框」的处理不统一（会按原尺寸裁切而不是缩放），
    所以这里先按 2 倍 dpr 预缩，画的时候就是 1:1，不会裁也不会拉伸。
    """
    try:
        import io

        from PIL import Image

        im = Image.open(io.BytesIO(blob)).convert("RGBA")
        if crop_top and im.width != im.height:
            # 只有拿到的不是方图时才兜底裁一下；官方 Faces 本来就是方的
            side = min(im.width, im.height)
            im = im.crop((0, 0, side, side))
        if im.size == (w, h):
            return blob
        need = im.width > w or im.height > h
        im = im.resize((w, h), Image.LANCZOS if need else Image.BICUBIC)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return blob


def _cls_set(only) -> set:
    if not only:
        return set()
    return {only} if isinstance(only, str) else set(only)


def pages_for(ce_no: str, show_all: bool = False,
              only_cls="") -> list[list[tuple[str, list]]]:
    """把达标从者按职阶分组后切成若干页；每页是 [(职阶, [从者行…])]。"""
    # sqlite3.Row 不能赋值，统一转成 dict 方便加「灵基标注」等派生字段
    rows = [dict(r) for r in bond_bonus_servants(ce_no)]
    # wiki 名单会漏人（如「秩序女」没列山鲁佐德）：按条件文本再算一遍补上
    try:
        from .db import bond_bonus_extra_servants

        have = {str(r["svt_id"]) for r in rows}
        for x in bond_bonus_extra_servants(ce_no):
            if x["svt_id"] in have:
                continue
            rows.append({"svt_id": x["svt_id"], "name": x["name"],
                         "cls": x["cls"], "rarity": x["rarity"], "count": 0})
    except Exception:
        pass
    # 按灵基区分的从者：标出「哪几档灵基能达标」（全档都达标就不标）
    try:
        from .db import _conn, asc_label
        from .db import cond_matches as _cm

        con = _conn()
        try:
            ce_row = con.execute("SELECT cond FROM bond_bonus WHERE ce_no = ?",
                                 (str(ce_no),)).fetchone()
            cond = str(ce_row["cond"] or "") if ce_row else ""
            asc_map: dict[str, dict[int, set[str]]] = {}
            for r in con.execute("SELECT svt_id, asc, traits FROM svt_ascension"):
                hit = asc_map.setdefault(str(r[0]), {})
                hit[int(r[1])] = {p.strip() for p in str(r[2] or "").split("、") if p.strip()}
        finally:
            con.close()
        if cond:
            for r in rows:
                hit = asc_map.get(str(r["svt_id"]))
                if not hit:
                    continue
                ok = {asc_label(a) for a, ts in hit.items() if _cm(cond, ts)}
                all_l = {asc_label(a) for a in hit}
                if ok and ok != all_l:
                    r["asc"] = "灵基" + "·".join(str(a) for a in sorted(ok))
    except Exception:
        pass

    # 用条件文本校验一遍 wiki 名单（wiki 名单会混入不满足条件的从者）
    try:
        from .db import cond_matches as _cm2, svt_trait_set

        con = _conn()
        try:
            ce2 = con.execute(
                "SELECT cond, COALESCE(verified, 0) AS verified FROM bond_bonus"
                " WHERE ce_no = ?", (str(ce_no),)).fetchone()
        finally:
            con.close()
        cond2 = str(ce2["cond"] or "") if ce2 else ""
        verified = int(ce2["verified"]) if ce2 else 0
        if cond2 and "〔" in cond2 and not verified:
            keep = []
            for r in rows:
                ts2 = svt_trait_set(r["svt_id"])
                if not ts2 or _cm2(cond2, ts2, str(r.get("name") or "")):
                    keep.append(r)
            rows = keep
    except Exception:
        pass

    want = _cls_set(only_cls)
    if want:
        rows = [r for r in rows if r["cls"] in want]
    if not show_all:
        rows = [r for r in rows if int(r["rarity"] or 0) >= 4]

    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r["cls"], []).append(r)

    pages: list[list[tuple[str, list]]] = []
    cur: list[tuple[str, list]] = []
    used = 0
    for cls in sorted(by, key=lambda c: CLS_ORDER.index(c) if c in CLS_ORDER else 99):
        items = by[cls]
        rest, first = items, True
        while rest:
            room = PER_PAGE - used
            if room <= 0:
                pages.append(cur)
                cur, used = [], 0
                room = PER_PAGE
            take = rest[:room]
            cur.append((cls if first else f"{cls}（续）", take))
            used += len(take)
            rest = rest[len(take):]
            first = False
            if rest:
                pages.append(cur)
                cur, used = [], 0
    if cur:
        pages.append(cur)
    return pages or [[]]


def model_for(ce_no: str, page: int = 0, show_all: bool = False,
              only_cls="") -> dict | None:
    ce = bond_bonus_one(ce_no)
    if not ce:
        return None
    pages = pages_for(ce_no, show_all, only_cls)
    page = max(0, min(page, len(pages) - 1))
    return {"ce": dict(ce), "pages": pages, "page": page,
            "show_all": show_all, "only_cls": only_cls, "total": len(pages)}


def _srv_tag(ce) -> str:
    """日服前瞻礼装加角标（国服已实装的不加）。"""
    try:
        server = ce["server"]
    except (KeyError, IndexError, TypeError):
        return ""
    if str(server or "").startswith("日"):
        return '<span class="sv">日服前瞻</span>'
    return ""


def _asc_tag(row) -> str:
    """灵基标注（只有「部分灵基达标」时才显示）。"""
    try:
        label = row["asc"]
    except (KeyError, IndexError, TypeError):
        return ""
    return f'<div class="asc">{_html.escape(str(label))}</div>' if label else ""


def _jp(row) -> bool:
    """sqlite.Row 有 jp 字段；运行时按条件补进来的 dict 没有 → 当国服处理。"""
    try:
        return bool(row["jp"])
    except (KeyError, IndexError, TypeError):
        return False


def _sec_html(title: str, rows: list, icon: str = "", sub: str = "") -> str:
    esc = _html.escape
    cells = "".join(
        f'<div class="cell"><img src="../assets/face_{r["svt_id"]}.png">'
        + ('<div class="jp">日服</div>' if _jp(r) else "")
        + _asc_tag(r)
        + f'<div class="nm">{esc(r["name"])}</div></div>'
        for r in rows)
    icon_html = f'<img src="../assets/{icon}">' if icon else ""
    sub_html = f'<span class="sub">{esc(sub)}</span>' if sub else ""
    return (f'<div class="sec"><div class="bar"></div>{icon_html}'
            f'<div class="t">{esc(title)}</div>{sub_html}<div class="line"></div>'
            f'<div class="n">{len(rows)} 名</div></div>'
            f'<div class="grid">{cells}</div>')


def class_pages(classes, page: int = 0) -> tuple[list[list[tuple[str, list]]], dict]:
    """按职阶反查：每张羁绊加成礼装一节，列出该职阶里吃得到的从者。"""
    from .db import bond_bonus_by_class

    from .db import bond_bonus_class_only

    cls_list = [classes] if isinstance(classes, str) else list(classes)
    rows = bond_bonus_by_class(classes)
    by: dict[str, dict] = {}
    # 职阶限定的放最前面（达标=整个职阶，卡片上用职阶图标代替头像墙）
    for r in bond_bonus_class_only(base_cls := cls_list):
        by[r["ce_no"]] = {"ce": r, "rows": [], "cls_only": r["cls_only"]}
    for r in rows:
        slot = by.setdefault(r["ce_no"], {"ce": r, "rows": []})
        slot["rows"].append({"svt_id": r["svt_id"], "name": r["svt_name"],
                             "rarity": r["rarity"], "jp": r["jp"]})

    pages: list[list[tuple[str, list]]] = []
    cur: list[tuple[str, list]] = []
    used = 0
    order = sorted(by, key=lambda c: (0 if by[c].get("cls_only") else 1,
                                      int(c) if c.isdigit() else 9999))
    for ce_no in order:
        slot = by[ce_no]
        ce = slot["ce"]
        if not slot["rows"]:            # 职阶限定礼装：没有具体从者，占一整节
            cur.append((ce["ce_name"], [], ce))
            continue
        rest, first = list(slot["rows"]), True
        while rest:
            room = PER_PAGE - used
            if room <= 0:
                pages.append(cur)
                cur, used = [], 0
                room = PER_PAGE
            take = rest[:room]
            title = f"{ce['ce_name']}" + ("（续）" if not first else "")
            cur.append((title, take, ce))
            used += len(take)
            rest = rest[len(take):]
            first = False
            if rest:
                pages.append(cur)
                cur, used = [], 0
    if cur:
        pages.append(cur)
    meta = {"ces": len(by), "servants": len({r["svt_id"] for r in rows})}
    return pages or [[]], meta


def _ce_row(ce: dict, rows: list) -> str:
    """左边礼装卡面，右边达标从者头像。"""
    esc = _html.escape
    cid = ce["ce_id"] if "ce_id" in ce.keys() else ""
    art = (f'<div class="art"><img src="../assets/ceface_{cid}.png"></div>'
           if cid else '<div class="art"></div>')
    cls_only = ce["cls_only"] if "cls_only" in ce.keys() else ""
    if not rows and cls_only:
        cells = ('<div class="cell big"><img src="../assets/all_gold.png">'
                 f'<div class="nm">{esc(cls_only)}</div></div>')
    else:
        cells = "".join(
            f'<div class="cell"><img src="../assets/face_{r["svt_id"]}.png">'
            + ('<div class="jp">日服</div>' if _jp(r) else "")
            + _asc_tag(r)
            + f'<div class="nm">{esc(r["name"])}</div></div>'
            for r in rows)
    cnt_label = "ALL" if cls_only else f"{len(rows)} 名"
    return (f'<div class="cerow">{art}'
            f'<div class="right"><div class="hd">'
            f'<span class="cn">{esc(ce["ce_name"])}</span>'
            + _srv_tag(ce)
            + f'<span class="cd">{esc(ce["cond"] or "")}</span>'
            f'<span class="mx">{esc(ce["base"] or "")} → {esc(ce["mx"] or "")}</span>'
            f'<span class="n">{cnt_label}</span></div>'
            f'<div class="grid">{cells}</div></div></div>')


def class_model(classes, page: int = 0) -> dict:
    pages, meta = class_pages(classes, page)
    page = max(0, min(page, len(pages) - 1))
    label = classes if isinstance(classes, str) else " / ".join(classes)
    return {"mode": "class", "pages": pages, "page": page, "only_cls": classes,
            "label": label, "total": len(pages), "meta": meta}


def bond_html(model: dict) -> str:
    esc = _html.escape
    page_secs = model["pages"][model["page"]] or []
    n_page = sum(len(x[1]) for x in page_secs)

    if model.get("mode") == "class":
        label = model["label"]
        chips = [f'职阶　<b>{esc(label)}</b>',
                 f'生效礼装　<b>{model["meta"]["ces"]}</b> 张',
                 f'相关从者　<b>{model["meta"]["servants"]}</b> 名',
                 "全部星级"]
        title, no = f"羁绊加成 · {label}", ""
    else:
        ce = model["ce"]
        total = int(ce.get("total") or 0)
        chips = [f'条件　<b>{esc(ce.get("cond") or "—")}</b>',
                 f'加成　{esc(ce.get("base") or "4%")} → <b>{esc(ce.get("mx") or "20%")}</b>',
                 f'达标　<b>{total}</b> 名']
        if ce.get("server") == "日服":
            chips.append('<span class="chip hot">日服限定</span>')
        if model.get("only_cls"):
            oc = model["only_cls"]
            if isinstance(oc, str):
                cl = oc
            elif set(oc) == set(NORMAL7):
                cl = "常规七骑"
            elif set(oc) == set(EX1 + EX2):
                cl = "EX（特殊职阶）"
            elif set(oc) == set(EX1):
                cl = "EX1"
            elif set(oc) == set(EX2):
                cl = "EX2"
            else:
                cl = " / ".join(oc)
            chips.append(f'只看 <b>{esc(cl)}</b>')
        chips.append("全部星级" if model["show_all"] else "只显示 5★ / 4★")
        title, no = ce["name"], f"No.{ce['ce_no']}"

    body = ""
    for item in page_secs:
        sec_title, rows = item[0], item[1]
        ce_info = item[2] if len(item) > 2 else None
        if ce_info:
            body += _ce_row(ce_info, rows)
        else:
            key = CLS_KEY.get(sec_title, "saber")
            body += _sec_html(sec_title, rows, f"cls_{key}.png")
    if not body:
        body = '<div class="grid"><div class="empty">这个星级段没有达标从者</div></div>'

    stat = f"第 {model['page'] + 1}/{model['total']} 页 · 本页 {n_page} 名"
    html = TEMPLATE.read_text(encoding="utf-8")
    art = ""
    if model.get("mode") != "class":
        ce_row = model["ce"]
        cid = ce_row["ce_id"] if "ce_id" in ce_row.keys() else ""
        if cid:
            art = f'<div class="art"><img src="../assets/ceface_{cid}.png"></div>'
    for key, val in {"NAME": esc(title), "NO": esc(no), "ART": art,
                     "PAGE": stat,
                     "META": "".join(f'<div class="chip">{c}</div>' for c in chips),
                     "BODY": body}.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"羁绊卡模板还有未填充占位符：{left[:3]}")
    return html


def _avatar_count(model: dict) -> int:
    try:
        return sum(len(item[1]) for item in model["pages"][model["page"]])
    except Exception:
        return 0


def _fit_quality(quality: str, n_avatars: int) -> str:
    """头像墙式排版：hd 的 PNG 能到 5MB+（base64 有截断风险），超过 50 张改同分辨率 WebP。"""
    return "std" if (quality == "hd" and n_avatars > 50) else quality


async def get_class_png(classes, page: int = 0, quality: str = "std"):
    """按职阶反查卡：每张礼装一节。"""
    from ..card import fetch

    model = class_model(classes, page)
    quality = _fit_quality(quality, _avatar_count(model))
    html = bond_html(model)
    oc = model["only_cls"]
    key_sig = oc if isinstance(oc, str) else ",".join(oc)
    sig = f"|v{RENDER_VERSION}|{WIDTH}x{BLEED}x{MARGIN}|{model['page']}|cls|{key_sig}"
    key = hashlib.sha1((html + quality + sig).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"bondc_{key}.img"
    if path.is_file():
        return path.read_bytes(), model
    if not render.available():
        return None
    mapping = {}
    for item in model["pages"][model["page"]]:
        for r in item[1]:
            sid = str(r["svt_id"])
            if sid:
                mapping[f"face_{sid}.png"] = (FACE_URL_JP if _jp(r) else FACE_URL).format(sid)
        if len(item) > 2:                       # 按职阶模式：这一节的礼装卡面
            ce_row = item[2]
            cid = ce_row["ce_id"] if "ce_id" in ce_row.keys() else ""
            if cid:
                jp = str(ce_row["server"]) == "日服"
                mapping[f"ceface_{cid}.png"] = (CE_FACE_JP if jp else CE_FACE).format(cid)
    images = await asyncio.to_thread(fetch.remote_images, mapping, 3)
    for k in list(images):
        if k.replace("../assets/", "").startswith("ceface_"):
            images[k] = _fit(images[k], 120, 120)      # 官方 128 方脸图，缩到 120
    try:
        import logging
        from PIL import Image as _I
        import io as _io
        logging.getLogger("gsuid_core").warning(
            "[BONDDBG] n=%s sizes=%s",
            len(images),
            {k: _I.open(_io.BytesIO(v)).size for k, v in list(images.items())[:3]})
    except Exception as e:
        pass
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("bondc_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png, model


async def get_bond_png(ce_no: str, page: int = 0, show_all: bool = False,
                       quality: str = "std", only_cls="") -> tuple[bytes, dict] | None:
    from ..card import fetch

    model = model_for(ce_no, page, show_all, only_cls)
    if not model:
        return None
    quality = _fit_quality(quality, _avatar_count(model))
    html = bond_html(model)
    oc = model.get("only_cls") or ""
    sig = (f"|v{RENDER_VERSION}|{WIDTH}x{BLEED}x{MARGIN}|{model['page']}|{int(show_all)}|"
           + (oc if isinstance(oc, str) else ",".join(oc)))
    key = hashlib.sha1((html + quality + sig).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"bond_{key}.img"

    if path.is_file():
        return path.read_bytes(), model
    if not render.available():
        return None

    mapping = {}
    for _, rows in model["pages"][model["page"]]:
        for r in rows:
            sid = str(r["svt_id"])
            if sid:
                url = FACE_URL_JP if _jp(r) else FACE_URL
                mapping[f"face_{sid}.png"] = url.format(sid)
    ce_row = model["ce"]
    cid = ce_row["ce_id"] if "ce_id" in ce_row.keys() else ""
    if cid:                                     # 单礼装模式：标题旁的卡面
        jp = str(ce_row["server"]) == "日服"
        mapping[f"ceface_{cid}.png"] = (CE_FACE_JP if jp else CE_FACE).format(cid)
    images = await asyncio.to_thread(fetch.remote_images, mapping, 3)
    for k in list(images):
        if k.replace("../assets/", "").startswith("ceface_"):
            images[k] = _fit(images[k], 124, 124)      # 标题旁卡面
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("bond_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png, model

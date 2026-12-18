# -*- coding: utf-8 -*-
"""特性索引 / 从者特性卡（公共 wiki，不读登录快照）。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import render, store
from .class_names import class_cn as _class_cn, trait_name as _trait_name
from .form_ui import (MarkerAllocator, pattern_badge,
                       pattern_legend_html)
from .parsing import FILTER_HINT, MAX_SERVANTS, select_servants

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "trait_card.html"
ASSETS = PKG / "assets"
WIDTH, BLEED, MARGIN = 1080, 40, 8
FOOT = "数据来源　fgo-wiki　｜　版权所有　TYPE-MOON / FGO PROJECT"
EYEBROW = "特 性"
FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"

# 模板占位符；测试会检查模板每个 {{KEY}} 在代码里出现
_FILL_KEYS = ("EYEBROW_RIGHT", "TITLE", "SUB", "PILL", "BODY", "NOTE", "FOOT")


def _esc(v) -> str:
    return _html.escape(str(v or ""), quote=True)


def _png_height(png: bytes) -> int:
    if len(png) >= 24 and png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR":
        return int.from_bytes(png[20:24], "big")
    return 0


def class_asset(cls: str, rarity: int | None = None) -> str:
    """职阶图标；头像可按星级换成金（4/5★）/银（3★）/铜（1/2★）版本。"""
    low = str(cls or "").lower()
    candidates = [low]
    if low.startswith("beast") or low.startswith("u") or low in (
            "unbeastolgamarie", "loregrandcaster"):
        candidates.append("beast")
    candidates.append("13")
    tier = ""
    try:
        r = int(rarity or 0)
    except Exception:
        r = 0
    if r:
        if r >= 4:
            tier = ""           # 原版即金色
        elif r == 3:
            tier = "_silver"
        else:
            tier = "_bronze"
    for c in candidates:
        if tier and (ASSETS / f"cls_{c}{tier}.png").is_file():
            return f"cls_{c}{tier}.png"
        if (ASSETS / f"cls_{c}.png").is_file():
            return f"cls_{c}.png"
    return "cls_13.png"


def pre_quality(quality: str, weight: int) -> str:
    """大卡预估：HD 直接改用 std，省掉「先渲染 HD 再超限重渲染」的一次耗时。"""
    if quality == "hd" and weight > 80:
        return "std"
    return quality


def _class_groups(servants: list[dict]):
    groups = {}
    for s in servants:
        rank = s.get("class_rank")
        key = (int(rank) if rank is not None else 999, str(s.get("class") or "unknown"))
        groups.setdefault(key, []).append(s)
    return [(k, groups[k]) for k in sorted(groups)]


def _face_mapping(servants) -> dict[str, str]:
    mapping = {}
    for s in servants or []:
        sid = str(s.get("id") or "")
        if sid and f"face_{sid}.png" not in mapping:
            mapping[f"face_{sid}.png"] = FACE.format(sid)
    return mapping


async def fetch_faces(servants) -> dict | None:
    """按从者头像取 remote_images；与羁绊加成卡同一套 Faces 缓存。"""
    mapping = _face_mapping(servants)
    if not mapping:
        return None
    try:
        from ..card import fetch

        return await asyncio.to_thread(fetch.remote_images, mapping, 6)
    except Exception:
        return None


def _form_labels_for(s: dict) -> list[str]:
    note = str(s.get("note") or "")
    if "仅部分形态" not in note:
        return []
    try:
        from .db import form_labels_list_from_note
        return form_labels_list_from_note(s.get("id"), note)
    except Exception:
        return []


def _cell_badges(s: dict, badge: str = "") -> str:
    jp = '<div class="jpb">日服</div>' if s.get("jp_only") else ""
    marks = []
    note = str(s.get("note") or "")
    if "仅部分形态" in note:
        marks.append(f'<span class="fm">{_esc(badge or "部")}</span>')
    if "Mooncell" in note:
        marks.append('<span class="asc">补</span>')
    ascs = f'<div class="ascs">{"".join(marks)}</div>' if marks else ""
    return jp + ascs


def avatar_cell(s: dict, badge: str = "", show_class: bool = False) -> str:
    cls = str(s.get("class") or "")
    cls_icon = (f'<img class="cic" src="../assets/{class_asset(cls, s.get("rarity"))}">'
                if show_class and cls else "")
    return (
        f'<div class="cell">{cls_icon}'
        f'<img src="../assets/face_{_esc(s.get("id"))}.png">'
        f'{_cell_badges(s, badge)}'
        f'<div class="nm">{_esc(s.get("name"))}</div></div>'
    )


def avatar_grid(servants: list[dict], markers: dict[tuple, str] | None = None,
                show_class: bool = False, tail: str = "") -> str:
    labels_by_svt = [_form_labels_for(s) for s in servants]
    if markers is None:
        markers = MarkerAllocator().assign(labels_by_svt)
    cells = "".join(
        avatar_cell(s, pattern_badge(labs, markers), show_class=show_class)
        for s, labs in zip(servants, labels_by_svt))
    return ('<div class="grid">' + cells + (tail or "") + "</div>"
            + pattern_legend_html(labels_by_svt, markers, _esc))


def _fill(values: dict) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    if not values.get("NOTE"):
        tpl = tpl.replace('<div class="note">{{NOTE}}</div>\n', "")
    for key in _FILL_KEYS:
        tpl = tpl.replace("{{%s}}" % key, values.get(key, ""))
    return tpl


def _display_name(it: dict) -> str:
    name = _trait_name(it.get("name") or "")
    aliases = [_trait_name(a) for a in (it.get("aliases") or [])]
    return f"{name}（{'／'.join(str(a) for a in aliases)}）" if aliases else name


# 中文特性名首字 → 拼音首字母。trait 索引卡按 A-G / H-N / O-T / U-Z 四段归档，
# 避免 A-Z 全细分把卡片拉太长；新增特性出现未收录首字时归入「其他」。
_INITIAL = {
    "中": "Z", "亚": "Y", "人": "R", "伊": "Y", "信": "X", "兔": "T",
    "他": "T", "伪": "W", "剑": "J", "冠": "G", "降": "J", "复": "F",
    "裁": "C", "盾": "D",
    "兽": "S", "善": "S", "圆": "Y", "夏": "X", "天": "T", "太": "T",
    "女": "N", "妖": "Y", "妨": "F", "孩": "H", "守": "S", "对": "D",
    "屠": "T", "巨": "J", "布": "B", "希": "X", "性": "X", "恶": "E",
    "拉": "L", "拥": "Y", "新": "X", "月": "Y", "机": "J", "梁": "L",
    "樱": "Y", "死": "S", "浮": "F", "混": "H", "源": "Y", "狂": "K",
    "猛": "M", "猪": "Z", "王": "W", "神": "S", "秩": "Z", "童": "T",
    "罗": "L", "群": "Q", "虞": "Y", "被": "B", "超": "C", "酒": "J",
    "阿": "A", "非": "F", "领": "L", "骑": "Q", "鬼": "G", "魔": "M",
    "龙": "L",
}
_INDEX_GROUPS = (
    ("0–9 / A–G", "A", "G"),
    ("H–N", "H", "N"),
    ("O–T", "O", "T"),
    ("U–Z", "U", "Z"),
)


def _initial_of(it: dict) -> str:
    name = _trait_name(it.get("name") or "").strip()
    first = name[:1]
    if not first:
        return "其他"
    if first.isdigit():
        return "0"
    if first.isascii() and first.isalpha():
        return first.upper()
    return _INITIAL.get(first, "其他")


def _bucket_of(initial: str) -> str:
    if initial == "其他":
        return "其他"
    if initial == "0" or ("A" <= initial <= "G"):
        return "0–9 / A–G"
    for label, lo, hi in _INDEX_GROUPS[1:]:
        if lo <= initial <= hi:
            return label
    return "其他"


def _index_grid(items: list[dict]) -> str:
    rows = []
    for i in range(0, len(items), 3):
        chunk = list(items[i:i + 3])
        while len(chunk) < 3:
            chunk.append(None)
        cells = []
        for it in chunk:
            if not it:
                cells.append('<div class="ii"></div>')
                continue
            cells.append(
                f'<div class="ii"><div class="in">{_esc(_display_name(it))}</div>'
                f'<div class="ic">{int(it.get("count") or 0)} 人</div></div>'
            )
        rows.append('<div class="irow">' + "".join(cells) + "</div>")
    return "".join(rows)


def _index_body(items: list[dict]) -> str:
    buckets: dict[str, list[tuple[str, int, dict]]] = {}
    for idx, it in enumerate(items):
        initial = _initial_of(it)
        buckets.setdefault(_bucket_of(initial), []).append((initial, idx, it))
    order = ["0–9 / A–G", "H–N", "O–T", "U–Z", "其他"]
    parts = []
    chips = []
    for label in order:
        group = buckets.get(label)
        if not group:
            continue
        group.sort(key=lambda x: (x[0], x[1]))
        rows = [it for _, _, it in group]
        chips.append(
            f'<span class="ti"><b>{_esc(label)}</b><em>{len(rows)}</em></span>')
        parts.append(
            f'<div class="tgrp"><span class="gb"></span>'
            f'<span class="gn">{_esc(label)}</span><span class="gl"></span>'
            f'<span class="gc">{len(rows)} 项</span></div>'
            f'<div class="igrid">{_index_grid(rows)}</div>')
    idx_bar = ('<div class="tidx"><span class="tl">索引</span>'
               + "".join(chips) + "</div>") if chips else ""
    return idx_bar + "".join(parts)


def index_html(items: list[dict], total_servants: int = 0,
               hidden_count: int = 0) -> str:
    if not items:
        body = '<div class="empty">尚未同步特性数据。</div>'
    else:
        body = _index_body(items)
    hidden = int(hidden_count or 0)
    total = len(items) + hidden
    sub = f"共 {total} 个特性 · 收录 {total_servants} 位从者"
    if hidden:
        sub += f" · {hidden} 个特性未展示"
    note = ""
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": "特性索引",
        "SUB": _esc(sub),
        "PILL": f"{total} 个特性" if hidden else f"{len(items)} 个特性",
        "BODY": body,
        "NOTE": _esc(note),
        "FOOT": _esc(FOOT),
    })


def servant_notice(sel: dict, *, total_label: str = "该特性") -> str:
    if sel["truncated"]:
        return (
            f'<div class="warn">⚠ 未展示完全：符合条件 {sel["matched"]} 位，'
            f'仅展示前 {sel["shown"]} 位（另有 {sel["hidden"]} 位未展示）。'
            f'可按职阶筛选：{_esc(FILTER_HINT)}</div>'
        )
    if sel["cls_key"]:
        return (
            f'<div class="warn">已按职阶筛选：{_esc(sel["cls_label"])}'
            f'（{total_label}共 {sel["total"]} 位，其余 '
            f'{max(0, sel["total"] - sel["matched"])} 位未展示）。'
            f'可换用其他职阶筛选：{_esc(FILTER_HINT)}</div>'
        )
    return ""


def _members_body(sel: dict) -> str:
    out = [servant_notice(sel, total_label="该特性")]
    if not sel["servants"]:
        out.append('<div class="empty">' + (
            "该职阶没有持有此特性的从者。" if sel["cls_key"] else "暂无收录从者。"
        ) + "</div>")
    alloc = MarkerAllocator()
    for (_, cls), rows in _class_groups(sel["servants"]):
        cls_cn = _class_cn(cls, rows[0].get("class_cn"))
        icon = (
            f'<img class="cic" src="../assets/{class_asset(cls)}">' if cls else ""
        )
        markers = alloc.assign([_form_labels_for(s) for s in rows])
        out.append(
            f'<div class="sec"><div class="bar"></div>{icon}'
            f'<div class="t">{_esc(cls_cn)}</div><div class="line"></div>'
            f'<div class="n">{len(rows)} 位</div></div>'
            + avatar_grid(rows, markers)
        )
    return "".join(out)


def members_html(item: dict, cls_key: str | None = None,
                 cls_label: str | None = None, sel: dict | None = None) -> str:
    if not item:
        return _fill({
            "EYEBROW_RIGHT": EYEBROW, "TITLE": "从者特性", "SUB": "",
            "PILL": "", "BODY": '<div class="empty">未找到特性。</div>',
            "NOTE": "", "FOOT": _esc(FOOT),
        })
    if sel is None:
        sel = select_servants(item.get("servants") or [], cls_key, MAX_SERVANTS)
    count = sel["matched"]
    total = sel["total"]
    jp = int(item.get("jp_only") or 0)
    if sel["cls_key"]:
        sub = f"仅看 {sel['cls_label']} · {count} 位 / 共 {total} 位"
    else:
        sub = f"{count} 位从者 · 按职阶"
        if jp:
            sub += f" · 仅日服 {jp} 位"
    if sel["truncated"]:
        sub += f" · 仅展示前 {sel['shown']} 位"
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": f"从者特性 · {_trait_name(item.get('name', ''))}",
        "SUB": _esc(sub),
        "PILL": f"前 {sel['shown']} 位" if sel["truncated"] else f"{count} 位",
        "BODY": _members_body(sel),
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


async def get_index_png(items: list[dict], total_servants: int = 0,
                        hidden_count: int = 0,
                        quality: str = "hd") -> bytes | None:
    if not items:
        return None
    html = index_html(items, total_servants, hidden_count)
    return await _get_png(html, "trait_index", pre_quality(quality, len(items)))


async def get_members_png(item: dict, quality: str = "hd",
                          cls_key: str | None = None,
                          cls_label: str | None = None) -> bytes | None:
    if not item:
        return None
    sel = select_servants(item.get("servants") or [], cls_key, MAX_SERVANTS)
    html = members_html(item, cls_key, cls_label, sel=sel)
    return await _get_png(
        html, "trait_members", pre_quality(quality, sel["shown"] * 2),
        images_fn=lambda: fetch_faces(sel["servants"]))

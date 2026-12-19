# -*- coding: utf-8 -*-
"""素材掉落卡：素材 → 日服常驻副本 Top 5（面板化：地点、效率、逐面敌人、其他掉落）。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "material_drop_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8

ITEM_TYPE_CN = {
    "skillLvUp": "技能强化 / 灵基再临素材",
    "limit": "灵基再临素材",
    "tdLvUp": "宝具强化素材",
    "eventItem": "活动素材",
    "svtCoin": "从者硬币",
    "qp": "量子",
    "itemSelect": "自选素材",
    "boostItem": "强化道具",
}
CATEGORY_LABEL = {"free": "自由本", "white_paper": "白纸化", "crown": "常驻戴冠战", "event": "活动"}
NOTE = "以日服常驻副本掉落样本估算 · 非官方概率 · AP/个仅按 AP 计 · 白纸化/戴冠战另耗风暴罐"
SCOPE_KIND = {
    "permanent": "日服常驻副本参考",
    "event": "日服近一年活动参考",
    "all": "日服常驻+近一年活动参考",
}
SCOPE_TITLE = {
    "permanent": "常驻刷取副本 TOP 5",
    "event": "活动副本 TOP 5",
    "all": "常驻 + 活动副本 TOP 5",
}
SCOPE_EMPTY = {
    "permanent": "当前没有可用的常驻副本掉落样本。",
    "event": "日服近一年活动本暂无该素材掉落样本。",
    "all": "当前没有可用的常驻或活动副本掉落样本。",
}
SCOPE_NOTE = {
    "permanent": NOTE,
    "event": "以日服近一年（含当前/未来）活动本玩家样本估算 · 国服未来一年参考 · 非国服当前活动 · 非官方概率",
    "all": "以日服常驻副本与近一年活动本样本估算 · 国服未来一年参考 · 非国服当前活动 · 非官方概率 · AP/个仅按 AP 计",
}
JP_TZ = timezone(timedelta(hours=9))


def _scope(model: dict) -> str:
    sc = str(model.get("scope") or "permanent")
    return sc if sc in SCOPE_KIND else "permanent"



def _esc(v) -> str:
    return _html.escape(str(v or ""), quote=True)


def _fmt_num(v) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return "—"
    if abs(x - round(x)) < 1e-9:
        return f"{int(round(x)):,}"
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def _type_label(item: dict) -> str:
    t = str(item.get("type") or "")
    return ITEM_TYPE_CN.get(t, t or "素材")


def _icon_name(item: dict) -> str:
    url = str(item.get("icon") or "")
    if not url:
        return ""
    try:
        iid = int(item.get("id") or 0)
    except (TypeError, ValueError):
        iid = 0
    return f"matitem_{iid}_{hashlib.sha1(url.encode()).hexdigest()[:6]}.png"


def _cost_text(row: dict) -> str:
    base = f"AP {int(row.get('consume') or 0)}"
    extras = []
    for c in row.get("cost_items") or []:
        if not isinstance(c, dict):
            continue
        nm = str(c.get("name") or "").strip()
        try:
            amount = int(c.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0
        if nm and amount > 0:
            extras.append(f"{nm}×{amount}")
    if extras:
        base += " + " + " + ".join(extras)
    return base


def _jp_date(ts) -> str:
    try:
        v = int(ts or 0)
        if v <= 0:
            return ""
        return datetime.fromtimestamp(v, JP_TZ).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError, OverflowError):
        return ""


def _event_line(row: dict) -> str:
    if str(row.get("category") or "") != "event":
        return ""
    name = " ".join(str(row.get("event_name_jp") or "").split())
    start = _jp_date(row.get("event_start_at"))
    end = _jp_date(row.get("event_end_at"))
    dates = f"{start} ~ {end}" if start and end else ""
    if name and dates:
        return f"{name}（{dates}）"
    return name or dates


def _location(row: dict) -> str:
    war = str(row.get("war") or row.get("war_jp") or "").replace("\n", " ").strip()
    spot = str(row.get("spot") or row.get("spot_cn") or row.get("spot_jp") or "").replace("\n", " ").strip()
    return " ｜ ".join(x for x in (war, spot) if x)


def _enemy_wave_data(row: dict) -> list[dict]:
    """按原 wave 顺序整理敌人；每个敌人单独保留（不合并 ×N）。"""
    out: list[dict] = []
    raw_waves = row.get("enemies") or []
    if not isinstance(raw_waves, list):
        return out
    for idx, wave in enumerate(raw_waves, 1):
        if not isinstance(wave, list):
            continue
        enemies = []
        for e in wave:
            if not isinstance(e, dict):
                continue
            name = str(e.get("name") or "未知敌人")
            try:
                hp = int(e.get("hp") or 0)
            except (TypeError, ValueError):
                hp = 0
            enemies.append({"name": name, "hp": hp})
        if enemies:
            out.append({"index": idx, "enemies": enemies})
    return out


def _unique_other_drops(row: dict) -> list[dict]:
    out = []
    seen = set()
    for d in row.get("other_drops") or []:
        if not isinstance(d, dict):
            continue
        nm = str(d.get("name") or "").strip()
        if nm and nm not in seen:
            seen.add(nm)
            out.append(d)
    return out


def _other_drops_text(row: dict) -> str:
    names = [str(d.get("name") or "").strip() for d in _unique_other_drops(row)]
    names = [n for n in names if n]
    if not names:
        return "—"
    shown = names[:6]
    text = "、".join(shown)
    if len(names) > len(shown):
        text += f" 等 {len(names)} 种"
    return text


def _other_drops_html(row: dict, icon_assets=None) -> str:
    drops = _unique_other_drops(row)
    if not drops:
        return "—"
    parts = []
    for d in drops[:6]:
        nm = str(d.get("name") or "").strip()
        asset = _icon_name(d)
        icon = ""
        if asset and (icon_assets is None or asset in icon_assets):
            icon = f'<img class="oicon" src="../assets/{_esc(asset)}">'
        parts.append(f'<span class="odrop">{icon}<b>{_esc(nm)}</b></span>')
    if len(drops) > 6:
        parts.append(f'<span class="omore">等 {len(drops)} 种</span>')
    return "".join(parts)


def _row_html(row: dict, rank: int, icon_assets=None) -> str:
    cat = str(row.get("category") or "free")
    catlabel = CATEGORY_LABEL.get(cat, cat or "自由本")
    apv = f"{float(row.get('ap_per_item') or 0):.1f}"
    loc = _location(row) or "—"
    lv = str(row.get("recommend_lv") or "").strip()
    lv_html = f'<span class="lv">推荐等级 <b>{_esc(lv)}</b></span>' if lv else ""
    evline = _event_line(row)
    event_html = (f'<div class="qevent"><span class="mlab">活动：</span>'
                  f'{_esc(evline)}</div>') if evline else ""
    waves = _enemy_wave_data(row)
    if waves:
        wave_parts = []
        for w in waves:
            chips = []
            for e in w["enemies"]:
                chips.append(
                    f'<span class="xchip"><b>{_esc(e["name"])}</b> '
                    f'<i>HP {_esc(_fmt_num(e["hp"]))}</i></span>')
            wave_parts.append(
                f'<div class="ewave"><div class="wno">第{w["index"]}面</div>'
                f'<div class="wx">{"".join(chips)}</div></div>')
        enemy_block = ('<div class="eblock"><div class="elab">敌人配置</div>'
                       f'<div class="ewaves">{"".join(wave_parts)}</div></div>')
    else:
        enemy_block = ('<div class="eblock"><div class="elab">敌人配置</div>'
                       '<div class="ewaves"><div class="emptyline">暂无</div></div></div>')
    rk = (f'<div class="rk"><img class="rkimg" src="../assets/rank_{rank}.png"></div>'
          if rank <= 3 else f'<div class="rk"><span class="rn">{rank}</span></div>')
    return (
        '<div class="mrow">'
        '<div class="rtop">'
        f'{rk}'
        '<div class="qbox">'
        f'<div class="qtitle"><span class="cat {_esc(cat)}">{_esc(catlabel)}</span>'
        f'<span class="qname">{_esc(row.get("name"))}</span>{lv_html}</div>'
        f'<div class="qloc"><span class="mlab">章节 / 地点：</span>{_esc(loc)}</div>'
        f'{event_html}'
        '<div class="stats">'
        f'<span class="chip">成本 <b>{_esc(_cost_text(row))}</b></span>'
        f'<span class="chip">平均每次 <b>{_esc(_fmt_num(row.get("expected_per_run")))}</b> 个</span>'
        f'<span class="chip">样本 <b>{_esc(_fmt_num(row.get("runs")))}</b> 次</span>'
        '</div></div>'
        '<div class="apbox">'
        f'<div class="apv">{_esc(apv)}</div>'
        '<div class="apl">AP / 个</div>'
        '</div></div>'
        f'{enemy_block}'
        '<div class="othrow"><div class="elab">其他掉落</div>'
        f'<div class="oval">{_other_drops_html(row, icon_assets)}</div></div>'
        '</div>'
    )


def build_html(model: dict) -> str:
    item = model.get("item") or {}
    rows = model.get("rows") or []
    tpl = TEMPLATE.read_text(encoding="utf-8")
    icon_asset = str(model.get("icon_asset") or "")
    icon = (f'<img class="mic" src="../assets/{_esc(icon_asset)}">'
            if icon_asset else '<div class="mic ph">?</div>')
    badges = []
    if item.get("name_region") == "JP":
        badges.append('<span class="jpmat">日服素材 · 国服名称待实装</span>')
    body = []
    if model.get("low_sample"):
        body.append('<div class="warn">样本不足 100 次，以下结果仅供参考</div>')
    scope = _scope(model)
    if rows:
        body.extend(_row_html(r, i, model.get("icon_assets"))
                    for i, r in enumerate(rows, 1))
    else:
        body.append(f'<div class="empty">{_esc(SCOPE_EMPTY[scope])}</div>')
    repl = {
        "ICON": icon,
        "TITLE": _esc(item.get("name") or "未知素材"),
        "SUB": _esc(_type_label(item)) + ('　<span class="jpbadge">日服素材</span>'
                                          if item.get("name_region") == "JP" else ""),
        "KIND": _esc(SCOPE_KIND[scope]),
        "SEC_TITLE": _esc(SCOPE_TITLE[scope]),
        "BADGES": "".join(badges),
        "BODY": "".join(body),
        "NOTE": _esc(SCOPE_NOTE[scope]),
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl


def format_text(model: dict) -> str:
    item = model.get("item") or {}
    rows = model.get("rows") or []
    lines = [f"{item.get('name') or '未知素材'}（{_type_label(item)}）"]
    if item.get("name_region") == "JP":
        lines.append("日服素材 · 国服名称待实装")
    scope = _scope(model)
    if rows:
        lines.append(f"日服{SCOPE_TITLE[scope]}：")
        if model.get("low_sample"):
            lines.append("提示：样本不足 100 次，以下结果仅供参考")
        for i, r in enumerate(rows, 1):
            cat = CATEGORY_LABEL.get(str(r.get("category") or "free"), "自由本")
            lines.append(f"{i}. [{cat}] {r.get('name') or r.get('name_jp') or ''}")
            lv = str(r.get("recommend_lv") or "").strip()
            if lv:
                lines.append(f"   推荐等级：{lv}")
            loc = _location(r)
            if loc:
                lines.append(f"   章节 / 地点：{loc}")
            evline = _event_line(r)
            if evline:
                lines.append(f"   活动：{evline}")
            lines.append(
                f"   效率：{_cost_text(r)} ｜ 预计 {float(r.get('ap_per_item') or 0):.1f} AP/个"
                f" ｜ 平均每次 {_fmt_num(r.get('expected_per_run'))} 个"
                f" ｜ 样本 {_fmt_num(r.get('runs'))} 次")
            waves = _enemy_wave_data(r)
            if waves:
                lines.append("   敌人配置：")
                for w in waves:
                    gs = [f"{e['name']} HP {_fmt_num(e['hp'])}" for e in w["enemies"]]
                    lines.append(f"     第{w['index']}面：" + " / ".join(gs))
            else:
                lines.append("   敌人配置：暂无")
            lines.append(f"   其他掉落：{_other_drops_text(r)}")
    else:
        lines.append(SCOPE_EMPTY[scope])
    lines.append(SCOPE_NOTE[scope])
    return "\n".join(lines)


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    rows = model.get("rows") or []
    item = model.get("item") or {}
    icon_asset = _icon_name(item)
    model2 = dict(model)
    model2["icon_asset"] = icon_asset
    model2.pop("icon_assets", None)
    html = build_html(model2)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"material_drop_{key}.img"
    if path.is_file():
        return path.read_bytes()
    try:
        from ..card import fetch as card_fetch
    except ImportError:
        from card import fetch as card_fetch
    mapping: dict[str, str] = {}
    url = str(item.get("icon") or "")
    if icon_asset and url:
        mapping[icon_asset] = url
    for row in rows:
        for drop in _unique_other_drops(row)[:6]:
            asset = _icon_name(drop)
            dur = str(drop.get("icon") or "")
            if asset and dur and asset not in mapping:
                mapping[asset] = dur
    images = {}
    if mapping:
        try:
            images = await asyncio.to_thread(card_fetch.remote_images, mapping, 4)
        except Exception:
            images = {}
    available = {name for name in mapping if f"../assets/{name}" in images}
    model3 = dict(model)
    model3["icon_asset"] = icon_asset if icon_asset in available else ""
    model3["icon_assets"] = available
    html = build_html(model3)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    path = d / f"material_drop_{key}.img"
    if path.is_file():
        return path.read_bytes()
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH, bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        store.keep_recent(d, "material_drop_*.img", 20)
    except Exception:
        pass
    return png

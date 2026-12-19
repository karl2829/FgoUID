# -*- coding: utf-8 -*-
"""素材掉落卡：素材 → 日服常驻副本 Top 5（面板化：地点、效率、逐面敌人、其他掉落）。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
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
CATEGORY_LABEL = {"free": "自由本", "white_paper": "白纸化", "crown": "常驻戴冠战"}
NOTE = "以日服常驻副本掉落样本估算 · 非官方概率 · AP/个仅按 AP 计 · 白纸化/戴冠战另耗风暴罐"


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
    return f"matitem_{int(item['id'])}_{hashlib.sha1(url.encode()).hexdigest()[:6]}.png"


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


def _location(row: dict) -> str:
    war = str(row.get("war") or row.get("war_jp") or "").replace("\n", " ").strip()
    spot = str(row.get("spot") or row.get("spot_cn") or row.get("spot_jp") or "").replace("\n", " ").strip()
    return " ｜ ".join(x for x in (war, spot) if x)


def _enemy_wave_data(row: dict) -> list[dict]:
    """按原 wave 顺序整理：{index, count, groups:[{name,hp,count}]}。"""
    out: list[dict] = []
    raw_waves = row.get("enemies") or []
    if not isinstance(raw_waves, list):
        return out
    for idx, wave in enumerate(raw_waves, 1):
        if not isinstance(wave, list):
            continue
        counts: dict[tuple[str, int], int] = {}
        order: list[tuple[str, int]] = []
        for e in wave:
            if not isinstance(e, dict):
                continue
            name = str(e.get("name") or "未知敌人")
            try:
                hp = int(e.get("hp") or 0)
            except (TypeError, ValueError):
                hp = 0
            key = (name, hp)
            if key not in counts:
                counts[key] = 0
                order.append(key)
            counts[key] += 1
        if not order:
            continue
        total = sum(counts.values())
        out.append({
            "index": idx,
            "count": total,
            "groups": [{"name": name, "hp": hp, "count": counts[(name, hp)]}
                       for name, hp in order],
        })
    return out


def _enemy_waves_text(row: dict) -> str:
    waves = _enemy_wave_data(row)
    if not waves:
        return "—"
    parts = []
    for w in waves:
        gs = []
        for g in w["groups"]:
            s = f"{g['name']} HP {_fmt_num(g['hp'])}"
            if g["count"] > 1:
                s = f"{g['name']}×{g['count']} HP {_fmt_num(g['hp'])}"
            gs.append(s)
        parts.append(f"第{w['index']}面（{w['count']}体）：" + " / ".join(gs))
    return " ｜ ".join(parts)


def _other_drops_text(row: dict) -> str:
    names = []
    for d in row.get("other_drops") or []:
        if not isinstance(d, dict):
            continue
        nm = str(d.get("name") or "").strip()
        if nm and nm not in names:
            names.append(nm)
    if not names:
        return "—"
    shown = names[:6]
    text = "、".join(shown)
    if len(names) > len(shown):
        text += f" 等 {len(names)} 种"
    return text


def _row_html(row: dict, rank: int) -> str:
    cat = str(row.get("category") or "free")
    catlabel = CATEGORY_LABEL.get(cat, cat or "自由本")
    apv = f"{float(row.get('ap_per_item') or 0):.1f}"
    loc = _location(row) or "—"
    waves = _enemy_wave_data(row)
    if waves:
        wave_parts = []
        for w in waves:
            chips = []
            for g in w["groups"]:
                count_txt = f"×{g['count']}" if g["count"] > 1 else ""
                chips.append(
                    f'<span class="xchip"><b>{_esc(g["name"])}</b>{count_txt} '
                    f'<i>HP {_esc(_fmt_num(g["hp"]))}</i></span>')
            wave_parts.append(
                f'<div class="ewave"><div class="wno">第{w["index"]}面 '
                f'<em>· {w["count"]}体</em></div><div class="wx">'
                f'{"".join(chips)}</div></div>')
        enemy_block = (
            f'<div class="eblock"><div class="ehead">敌人配置 '
            f'<span>共 {len(waves)} 面</span></div>{"".join(wave_parts)}</div>')
    else:
        enemy_block = ('<div class="eblock"><div class="ehead">敌人配置</div>'
                       '<div class="emptyline">暂无敌人配置</div></div>')
    return (
        '<div class="mrow">'
        '<div class="rtop">'
        f'<div class="rk {"r" + str(rank) if rank <= 3 else ""}">{rank}</div>'
        '<div class="qbox">'
        f'<div class="qtitle"><span class="cat {_esc(cat)}">{_esc(catlabel)}</span>'
        f'<span class="qname">{_esc(row.get("name"))}</span></div>'
        f'<div class="qloc"><span class="mlab">章节 / 地点：</span>{_esc(loc)}</div>'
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
        '<div class="othrow"><span class="mlab">其他掉落：</span>'
        f'<span class="oval">{_esc(_other_drops_text(row))}</span></div>'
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
    if rows:
        body.extend(_row_html(r, i) for i, r in enumerate(rows, 1))
    else:
        body.append('<div class="empty">当前没有可用的常驻副本掉落样本。</div>')
    repl = {
        "ICON": icon,
        "TITLE": _esc(item.get("name") or "未知素材"),
        "SUB": _esc(_type_label(item)) + ('　<span class="jpbadge">日服素材</span>'
                                          if item.get("name_region") == "JP" else ""),
        "KIND": "日服常驻副本参考",
        "BADGES": "".join(badges),
        "BODY": "".join(body),
        "NOTE": _esc(NOTE),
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
    if rows:
        lines.append("日服常驻刷取副本 TOP 5：")
        if model.get("low_sample"):
            lines.append("提示：样本不足 100 次，以下结果仅供参考")
        for i, r in enumerate(rows, 1):
            cat = CATEGORY_LABEL.get(str(r.get("category") or "free"), "自由本")
            lines.append(f"{i}. [{cat}] {r.get('name') or r.get('name_jp') or ''}")
            loc = _location(r)
            if loc:
                lines.append(f"   章节 / 地点：{loc}")
            lines.append(
                f"   效率：{_cost_text(r)} ｜ 预计 {float(r.get('ap_per_item') or 0):.1f} AP/个"
                f" ｜ 平均每次 {_fmt_num(r.get('expected_per_run'))} 个"
                f" ｜ 样本 {_fmt_num(r.get('runs'))} 次")
            waves = _enemy_wave_data(r)
            if waves:
                lines.append(f"   敌人配置（共 {len(waves)} 面）：")
                for w in waves:
                    gs = []
                    for g in w["groups"]:
                        s = f"{g['name']} HP {_fmt_num(g['hp'])}"
                        if g["count"] > 1:
                            s = f"{g['name']}×{g['count']} HP {_fmt_num(g['hp'])}"
                        gs.append(s)
                    lines.append(f"     第{w['index']}面（{w['count']}体）：" + " / ".join(gs))
            else:
                lines.append("   敌人配置：暂无")
            lines.append(f"   其他掉落：{_other_drops_text(r)}")
    else:
        lines.append("当前没有可用的常驻副本掉落样本。")
    lines.append(NOTE)
    return "\n".join(lines)


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    item = model.get("item") or {}
    icon_asset = _icon_name(item)
    model2 = dict(model)
    model2["icon_asset"] = icon_asset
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
    images = {}
    url = str(item.get("icon") or "")
    if icon_asset and url:
        try:
            images = await asyncio.to_thread(card_fetch.remote_images, {icon_asset: url}, 1)
        except Exception:
            images = {}
    if icon_asset and not images:
        model2["icon_asset"] = ""
        html = build_html(model2)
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

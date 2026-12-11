# -*- coding: utf-8 -*-
"""最近抽卡记录卡：御主信息 / 抽卡数据汇总 / 抽卡汇总 / 最近 9 限定 + 1 常驻。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, player_identity, render, store

TEMPLATE_FILE = Path(__file__).resolve().parent.parent / "templates" / "recent_record_card.html"
EMPTY = "暂无逐抽记录（游戏端只保留 60 天，登录后开始累积）"


def _chips(label: str, items: list[dict], cap: int = 4) -> str:
    if not items:
        return ""
    esc = _html.escape
    shown = items[:cap]
    body = "、".join(f"{esc(x['name'])}×{x['count']}" for x in shown)
    out = f'<span class="chip"><span class="lb">{label}</span>{body}</span>'
    if len(items) > cap:
        out += f'<span class="chip more">等 {len(items)} 种</span>'
    return out


def _pool_html(p: dict) -> str:
    esc = _html.escape
    tag_cls = {"福袋": "bag", "常驻": "normal", "未分类": "normal"}.get(p["kind"], "")
    tag = esc(p["kind"])
    flags = []
    if p.get("incomplete"):
        flags.append('<span class="flag">记录有缺口</span>')
    if p.get("partial") and p["kind"] not in ("常驻", "福袋"):
        flags.append('<span class="flag">记录起点晚于开池</span>')
    five = p.get("five") or []
    shown5 = five[:4]
    parts = []
    for f in shown5:
        cost = ""
        if p["kind"] == "限定":
            cost = ('<div class="cost">花费未知</div>' if f.get("unknown")
                    else f'<div class="cost">花费 <i>{int(f["cost"])}</i> 抽</div>')
        parts.append(
            f'<div class="drop5"><div class="face"><img src="../assets/{esc(f["face"])}"></div>'
            f'<div class="tx"><div class="nm">{esc(f["name"])}</div>{cost}</div></div>')
    if len(five) > len(shown5):
        parts.append(f'<span class="chip more">另有 {len(five) - len(shown5)} 只五星</span>')
    parts.append(_chips("四星从者", p.get("four") or []))
    parts.append(_chips("五星礼装", p.get("ce5") or []))
    parts.append(_chips("四星礼装", p.get("ce4") or []))
    drops = "".join(parts) or '<span class="chip more">记录内没有珍稀掉落</span>'
    return (
        '<div class="pool">'
        f'<div class="top"><div class="nm">{esc(p["name"])}</div>'
        f'<span class="tag {tag_cls}">{tag}</span>'
        f'<span class="draws">记录内 {int(p["draws"])} 抽</span>'
        f'{"".join(flags)}</div>'
        f'<div class="drops">{drops}</div>'
        '</div>'
    )


def html(data: dict, owner: dict | None = None, saved_at: int = 0) -> str:
    esc = _html.escape
    today, data_at, stale = card_time.labels(saved_at)
    tpl = TEMPLATE_FILE.read_text(encoding="utf-8")
    s = data.get("summary") or {}
    alltime = data.get("alltime") or {}
    cov = data.get("coverage") or {}
    if data.get("has_hist"):
        warn = ""
        if data.get("incomplete"):
            last = (data.get("gaps") or [{}])[-1]
            days = int(last.get("days") or 0)
            warn = ('<div class="warnbar">⚠ <b>抽卡记录不完整</b>'
                    + (f'（断档约 {days} 天）' if days else "")
                    + '，以下统计仅供参考。</div>')
        range_txt = (f"{_day(cov.get('start'))} ~ {_day(cov.get('end'))}"
                     if cov.get("start") else "无记录")
        flag = ('<span class="flag">记录不完整</span>'
                if data.get("incomplete") else "")
        pools = "".join(_pool_html(p) for p in data.get("pools") or [])
        pools = (f'<div class="pools">{pools}</div>' if pools
                 else f'<div class="empty">{EMPTY}</div>')
        more = (f'<div class="more">还有 {data["more_limited"]} 个限定池未展示</div>'
                if data.get("more_limited") else "")
        repl = {
            "WARN": warn,
            "ALL_TIER": esc(alltime.get("tier") or "—"),
            "ALL_RATE": f"{float(alltime.get('rate') or 0):.2f}",
            "ALL_AVG": f"{float(alltime.get('avg') or 0):.1f}",
            "ALL_DRAWS": f"{int(alltime.get('draws') or 0):,}",
            "ALL_BAG": str(int(alltime.get("bag_times") or 0)),
            "ALL_FIVE": str(int(alltime.get("five_owned") or 0)),
            "ALL_FIVE_TOTAL": str(int(alltime.get("five_kind") or 0)),
            "ALL_COLL_FIVE": str(int(alltime.get("coll_five") or 0)),
            "SUM_RANGE": esc(range_txt),
            "SUM_POOLS": str(int(s.get("pools") or 0)),
            "SUM_FLAG": flag,
            "SUM_DRAWS": f"{int(s.get('draws') or 0):,}",
            "SUM_FIVE": str(int(s.get("five") or 0)),
            "SUM_FOUR": str(int(s.get("four") or 0)),
            "SUM_CE5": str(int(s.get("ce5") or 0)),
            "SUM_CE4": str(int(s.get("ce4") or 0)),
            "SUM_RATE": f"{float(s.get('rate') or 0):.2f}",
            "POOLS": pools,
            "MORE": more,
        }
    else:
        # 没有逐抽记录：只出御主信息 + 提示，不画空框
        a = tpl.index('<div class="sec-h"><div class="bar"></div><div class="t">抽卡数据汇总</div>')
        b = tpl.index('<div class="orn end">')
        tpl = tpl[:a] + f'<div class="empty">{EMPTY}</div>\n\n' + tpl[b:]
        repl = {"WARN": "", "POOLS": "", "MORE": ""}

    repl.update({
        "TODAY": today,
        "DATA_AT": data_at,
        "DATA_CLS": "warn" if stale else "",
        "OWNER": player_identity.block(owner, show_push=False),
    })
    for key, val in repl.items():
        tpl = tpl.replace("{{%s}}" % key, val)
    left = [m for m in tpl.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"最近抽卡模板还有未填充占位符：{left[:3]}")
    return tpl


def _day(ts) -> str:
    try:
        import time
        return time.strftime("%Y-%m-%d", time.localtime(int(ts)))
    except (TypeError, ValueError, OSError):
        return "未知"


async def get_png(data: dict, owner: dict | None = None, saved_at: int = 0,
                  quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    h = html(data, owner, saved_at)
    if quality == "hd" and int((data.get("summary") or {}).get("draws") or 0) > 4000:
        quality = "std"      # 超长记录用同分辨率 WebP，避免 base64 截断
    key = hashlib.sha1((h + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"recent_{key}.img"
    if path.is_file():
        return path.read_bytes()
    from ..card import fetch as card_fetch

    mapping = {}
    for p in data.get("pools") or []:
        for f in (p.get("five") or [])[:4]:
            mapping[f["face"]] = f["face_url"]
    if owner and owner.get("face") and owner.get("face_url"):
        mapping[owner["face"]] = owner["face_url"]
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 12)
    png = await render.render_png(h, TEMPLATE_FILE.parent, quality=quality,
                                  extra_images=images, width=1080,
                                  bleed=28, margin=8)
    try:
        path.write_bytes(png)
        for stale in folder.glob("recent_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

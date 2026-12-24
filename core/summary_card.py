# -*- coding: utf-8 -*-
"""年终总结卡（V5）：把 :func:`core.summary.build` 渲染成 1080 宽单张长图。

视觉：暗金 / 冰蓝电影主视觉 + 章节幽灵编号 + 战报 HUD + XP 档案 + 2027 终章；
数据口径：精确可得 / 累计口径（活动内）/ 2026 缺口·近似，三层角标 + 页尾 DATA NOTES。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "summary_card.html"
ASSETS = PKG / "assets"
WIDTH, BLEED, MARGIN = 1080, 40, 8
BAR_H = 128
WALL_SHOW = 12


def _esc(v: object) -> str:
    return _html.escape(str(v or ""))


def _short(text: object, n: int = 14) -> str:
    s = str(text or "").replace("\n", " ").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def _exists_icon(rel: str) -> str:
    rel = str(rel or "")
    if rel and (ASSETS / rel).is_file():
        return rel
    return "cls_unknown.png"


# ---------------- 旅程 / 顶栏 ----------------

def _attendance(model: dict) -> str:
    att = model.get("attendance") or {}
    if not att.get("full"):
        return ""
    days = int(att.get("days") or 0)
    year = int(model.get("year") or 0)
    return (
        f'<div class="attend"><div class="ak">{year}　FULL ATTENDANCE</div>'
        f'<div class="av"><b>{days}</b>天</div>'
        f'<div class="an">今年登录 {days} 天 · 仅全勤显示</div></div>')


# ---------------- 战历 ----------------

def _class_cols(classes: list[dict], *, live: bool) -> str:
    out = []
    counts = [int(c.get("count") or 0) for c in classes]
    mx = max(counts or [0])
    for c in classes:
        n = int(c.get("count") or 0)
        ap = int(c.get("ap") or 0)
        h = max(4, round(80 * n / mx)) if mx > 0 else 4
        peak = " peak" if mx > 0 and n == mx else ""
        icon = _esc(_exists_icon(str(c.get("icon") or "")))
        out.append(
            f'<div class="ccol{peak}"><div class="cicon"><img src="../assets/{icon}"></div>'
            f'<div class="cname">{_esc(c.get("name") or c.get("short") or "")}</div>'
            f'<div class="cbar"><i style="height:{h}px"></i></div>'
            f'<div class="cnum">{n:,}<s>战</s></div>'
            f'<div class="cap">{ap:,}<s> AP</s></div></div>')
    return "".join(out)


def _event_block(ev: dict, *, raid: bool) -> str:
    status = str(ev.get("status") or "")
    if raid:
        # 配置文案示例「进行中 · 预计 12/27 结束」→ 主状态 + 脉冲 pill
        if " · " in status:
            head, tail = status.split(" · ", 1)
            status_html = f'{_esc(head)}<span class="live"><i></i>{_esc(tail)}</span>'
        else:
            status_html = _esc(status)
    else:
        status_html = _esc(status)
    label = "FINAL RAID" if raid else "GRAND CROWN"
    clears = int(ev.get("clears") or 0)
    ap = int(ev.get("ap") or 0)
    ap_each = int(ev.get("ap_each") or 0)
    cols = _class_cols(ev.get("classes") or [], live=raid)
    block = (
        f'<div class="bhead{ " raid" if raid else "" }">'
        f'<div><div class="k">{label}　·　{status_html}</div>'
        f'<div class="t">{_esc(ev.get("title") or "")}</div>'
        f'<div class="scope">{_esc(ev.get("scope") or "")}　·　逐职阶详细次数</div></div>'
        f'<div class="r"><div class="tot">{clears:,}<s>战</s></div>'
        f'<div class="ap">{ap:,} AP　·　{ap_each} AP / 次</div></div></div>'
        f'<div class="brule"></div><div class="crow">{cols}</div>')
    if raid:
        return f'<div class="raid-wrap raid">{block}</div>'
    return block


def _battle_zone(model: dict) -> str:
    tag = '<div class="tagg exact">精确可得 · 活动累计</div>'
    sec = ('<div class="sec"><div class="ghost">02</div><div class="tt">战历</div>'
           '<div class="en">BATTLE REPORT</div><div class="ln"></div><div class="dia"></div>'
           + tag + '</div>')
    battles = model.get("battles") or {}
    events = battles.get("events") or []
    if not events:
        return (sec + '<div class="battle-empty">此账号快照尚未记录战历数据。<br>'
                '发 <b>fgo刷新</b> 后重新生成（冠位戴冠战 / 终章击退战逐职阶次数）。</div>')
    blocks = []
    for ev in events:
        raid = ev.get("key") == "raid"
        blocks.append(_event_block(ev, raid=raid))
    total_clears = int(battles.get("total_clears") or 0)
    total_ap = int(battles.get("total_ap") or 0)
    crown_ap = int(battles.get("crown_ap") or 0)
    raid_ap = int(battles.get("raid_ap") or 0)
    act = int(battles.get("act_max") or 0)
    apples = int(battles.get("apple_equiv") or 0)
    crown_pct = (crown_ap / total_ap * 100) if total_ap else 0.0
    raid_pct = (raid_ap / total_ap * 100) if total_ap else 0.0
    apple_big = f"≈{apples:,}" if act > 0 and total_ap > 0 else "≈—"
    apple_label = f"按上限 {act} 折算" if act > 0 else "AP 上限未知"
    total = (
        f'<div class="aptotal">'
        f'<div class="aphead"><span class="apk">TOTAL AP BURNED</span>'
        f'<span class="apsub">冠位戴冠战 + 终章击退战 · {int(model.get("year") or 0)} 活动期间</span></div>'
        f'<div class="apmain"><div class="apbig">{total_ap:,}</div>'
        f'<div class="aplab">AP　/　{total_clears:,} 战</div>'
        f'<div class="apcircle"><div class="ak">GOLDEN APPLES</div>'
        f'<div class="av">{apple_big}</div><div class="al">{apple_label}</div></div></div>'
        f'<div class="apsplit"><div class="apbar">'
        f'<i class="gold" style="width:{crown_pct:.1f}%"></i>'
        f'<i class="blue" style="width:{raid_pct:.1f}%"></i></div>'
        f'<div class="aplabs"><span><b>冠位戴冠战</b>　{crown_ap:,} AP　·　{crown_pct:.1f}%</span>'
        f'<span><b>终章击退战</b>　{raid_ap:,} AP　·　{raid_pct:.1f}%</span></div></div>'
        f'<div class="apnote">不显示风暴罐。AP 按副本标称 40 AP × 通关次数合计；'
        f'黄金果实按 100% 当前 AP 上限折算，仅为等效参考，不含减半、失败与体力药。</div></div>')
    return sec + "".join(blocks) + total


# ---------------- 召唤 ----------------

def _chart(model: dict) -> tuple[str, str]:
    rows = model.get("rows") or []
    max_d = max(1, int(model.get("max_draws") or 1))
    max_f = max(1, int(model.get("max_five") or 1))
    peak = max(rows, key=lambda r: (int(r.get("draws") or 0), int(r.get("five") or 0))) if rows else None
    peak_month = peak.get("month") if peak else ""
    bars, axis = [], []
    for r in rows:
        d = int(r.get("draws") or 0)
        f = int(r.get("five") or 0)
        hd = max(3, round(BAR_H * d / max_d)) if d else 3
        hf = max(3, round(BAR_H * f / max_f)) if f else 3
        hot = " peak" if r.get("month") == peak_month and d > 0 else ""
        bars.append(
            f'<div class="mcol{hot}"><div class="mtrack"><div class="mpair">'
            f'<div class="mb"><div class="mn">{d if d else "—"}</div>'
            f'<div class="bar qz" style="height:{hd}px"></div></div>'
            f'<div class="mb"><div class="mn f">{f if f else "—"}</div>'
            f'<div class="bar fs" style="height:{hf}px"></div></div>'
            f'</div></div></div>')
        mo = str(r.get("month") or "")[-2:] or str(r.get("label") or "")
        axis.append(f'<div class="ax{" hot" if r.get("month") == peak_month and d > 0 else ""}">{_esc(mo)}</div>')
    return "".join(bars), "".join(axis)


def _pools(model: dict) -> str:
    def box(p: dict | None, hot: bool) -> str:
        cls = "pool hot" if hot else "pool cold"
        sym = "欧" if hot else "非"
        k = "LUCKIEST POOL" if hot else "HARDEST POOL"
        label = "最欧的池" if hot else "最非的池"
        if not p:
            return (f'<div class="{cls}"><div class="sym">{sym}</div><div>'
                    f'<div class="k">{k}</div><div class="pn">{label} · 暂无</div>'
                    f'<div class="pd">需至少 30 抽的限定池参与比较</div></div></div>')
        return (f'<div class="{cls}"><div class="sym">{sym}</div><div>'
                f'<div class="k">{k}</div><div class="pn">{_esc(p.get("name") or "")}</div>'
                f'<div class="pd"><b>{int(p.get("draws") or 0):,}</b> 抽 · '
                f'<b>{int(p.get("five") or 0)}</b> 个五星 · '
                f'<b>{float(p.get("rate") or 0):.2f}%</b></div></div></div>')
    return '<div class="poolstrip">' + box(model.get("best_pool"), True) + box(model.get("worst_pool"), False) + '</div>'


def _chips(model: dict) -> str:
    parts = []
    if model.get("year_all"):
        parts.append(f'今年新实装五星 <b>{int(model.get("year_mine") or 0)} / {int(model.get("year_all") or 0)}</b>')
    else:
        parts.append('今年新实装五星 <b>—</b>')
    row = next((r for r in (model.get("rows") or [])
                if r.get("label") == model.get("best_draw_month")), None)
    if row:
        parts.append(f'最活跃 <b>{int(row.get("draws") or 0):,} 抽 / {int(row.get("five") or 0)} 五星</b>'
                     f' · {str(model.get("best_draw_month") or "")}')
    parts.append(f'福袋 <b>{int(model.get("bag_times") or 0)}</b> 次 · 命中 <b>{int(model.get("bag_five") or 0)}</b>')
    parts.append(f'自选 / 赠送 <b>{int(model.get("self_n") or 0)}</b>')
    return "".join(f'<div class="chipx">{p}</div>' for p in parts)


def _wall(model: dict) -> tuple[str, str]:
    wall = list(model.get("wall") or [])[:WALL_SHOW]
    total = int(model.get("wall_total") or 0)
    uniq = int(model.get("unique") or 0)
    if not wall:
        return '<div class="wall-empty">今年还没有五星记录</div>', f'共 {total} 个五星 · 去重 {uniq} 位'
    cells = []
    for i, g in enumerate(wall):
        cls = "wcell up" if i % 2 == 0 else "wcell dn"
        cells.append(
            f'<div class="{cls}"><div class="wring"><img src="../assets/{_esc(g.get("face") or "face_0.png")}" '
            f'data-face="{int(g.get("svt_id") or 0)}"></div>'
            f'<div class="wcnt">×{int(g.get("count") or 1)}</div></div>')
    note = f'共 {total} 个五星 · 去重 {uniq} 位'
    if len(wall) < uniq:
        note += f' · 展示前 {len(wall)} 位'
    return "".join(cells), note


# ---------------- XP ----------------

def _xp_zone(model: dict) -> str:
    xp = model.get("xp") or {}
    tags = list(xp.get("tags") or [])
    top = list(xp.get("top") or [])
    year = int(model.get("year") or 0)
    if tags:
        spans = []
        for i, tg in enumerate(tags):
            cls = "t1" if i == 0 else ("t2" if i <= 2 else "t3")
            if i:
                spans.append('<span class="dot"></span>')
            spans.append(f'<span class="{cls}">{_esc(tg)}</span>')
        tag_html = "".join(spans)
    else:
        tag_html = '<span class="t3">暂无 UP 投入数据</span>'
    rows = []
    mx = max([int(x.get("draws") or 0) for x in top] or [1])
    for i, x in enumerate(top):
        w = max(5, round(int(x.get("draws") or 0) / mx * 100)) if mx else 5
        rows.append(
            f'<div class="xprow"><div class="xpr">{i + 1:02d}</div>'
            f'<div class="xpav"><img src="../assets/{_esc(x.get("face") or "face_0.png")}"></div>'
            f'<div class="xpmain"><div class="xpline"><div class="xpnm">{_esc(x.get("name") or "")}</div>'
            f'<div class="xpv">{int(x.get("draws") or 0):,}<s>抽</s></div></div>'
            f'<div class="xpsub">{_esc(x.get("tagline") or "")}</div>'
            f'<div class="xpbar"><i style="width:{w}%"></i></div></div></div>')
    rows_html = "".join(rows)
    if not rows_html:
        rows_html = '<div class="xpsub">今年没有可归属的 5★ UP 池投入记录。</div>'
    qtags = list(xp.get("quote_tags") or [])
    if qtags:
        quote = (f'你今年最愿意为之按下召唤键的，是<b>{_esc("、".join(qtags))}</b>。'
                 f'审美非常稳定，歪了也不改。')
    else:
        quote = '今年还没有可解码的 5★ UP 投入；等下一次金光，再做 XP 画像。'
    next_year = year + 1
    return (
        f'<div class="xpghost">XP</div><div class="xpcols">'
        f'<div class="xpleft"><div class="xphead"><span class="k">你 的 年 度 X P 关 键 词</span>'
        f'<span class="tagg gap">A · 投入型</span></div>'
        f'<div class="xptags">{tag_html}</div>'
        f'<div class="xpsub">今年最舍得交石头的 UP（按 5★ UP 投入）</div>{rows_html}</div>'
        f'<div class="xpright"><div class="k">PREFERENCE DECODED　·　X P 诊 断</div>'
        f'<div class="xpquote">{quote}</div><div class="xpqmark">“</div>'
        f'<div class="gapbox"><b>{year} 缺口：</b>4★ UP 全年明细不足（逐抽记录只保留约 60 天，'
        f'且 4★ UP 名单不全），本次 XP 只按 <b>5★ UP 投入</b> 画像；'
        f'{next_year} 起补 4★ 年度记录后可做完整的 5★ + 4★ XP。</div></div></div>')


# ---------------- 终章 / 彩蛋 ----------------

def _annual_title(model: dict) -> str:
    b = model.get("battles") or {}
    if not b.get("events"):
        return "迦勒底年度御主"
    n = int(b.get("total_clears") or 0)
    if n >= 1000:
        return "人理肝帝"
    if n >= 300:
        return "迦勒底常驻"
    if n >= 50:
        return "星之开拓者"
    return "迦勒底新星"


def _final_eggs(model: dict) -> str:
    eggs = [f'<div class="egg"><b>年度称号 · {_esc(_annual_title(model))}</b></div>',
            f'<div class="egg">欧非评级：<b>{_esc(model.get("tier") or "—")}</b></div>']
    worst = model.get("worst_pool")
    if worst:
        eggs.append(f'<div class="egg">最非池：<b>{_esc(_short(worst.get("name"), 14))}</b></div>')
    eggs.append(f'<div class="egg">福袋命中：<b>{int(model.get("bag_five") or 0)} / '
                f'{int(model.get("bag_times") or 0)}</b></div>')
    top = (model.get("xp") or {}).get("top") or []
    if top:
        eggs.append(f'<div class="egg">本命 XP：<b>{_esc(_short(top[0].get("name"), 12))}</b></div>')
    return "".join(eggs)


def summary_html(model: dict) -> str:
    if not model:
        raise ValueError("空模型不能渲染年终总结")
    esc = _esc
    year = int(model.get("year") or 0)
    saved = int(model.get("saved_at") or model.get("_saved_at") or 0)
    if saved:
        today, data_at, _stale = card_time.labels(saved)
    else:
        today, _, _ = card_time.labels(0)
        data_at = "历史存档"
    owner = model.get("owner") or {}
    battles = model.get("battles") or {}
    events = battles.get("events") or []
    xp = model.get("xp") or {}
    rate = float(model.get("rate") or 0)
    pure_draws = int(model.get("pure_draws") or max(int(model.get("draws") or 0)
                                                   - int(model.get("bag_draws") or 0)
                                                   + int(model.get("bag_times") or 0), 1))
    pure_five = int(model.get("pure_five") or max(int(model.get("five") or 0)
                                                 - int(model.get("bag_five") or 0)
                                                 - int(model.get("self_n") or 0), 1))
    chart_bars, chart_axis = _chart(model)
    wall, wall_note = _wall(model)
    if events:
        total_clears = f'{int(battles.get("total_clears") or 0):,}'
        total_ap = f'{int(battles.get("total_ap") or 0):,}'
        apples = (f'{int(battles.get("apple_equiv") or 0):,}'
                  if int(battles.get("act_max") or 0) > 0 and int(battles.get("total_ap") or 0) > 0 else "—")
    else:
        total_clears = "—"
        total_ap = "—"
        apples = "—"
    try:
        rate_mark = max(3.0, min(97.0, rate / 1.5 * 100))
    except Exception:
        rate_mark = 3.0
    values = {
        "TODAY": esc(today),
        "DATA_AT": esc(data_at),
        "YEAR": year,
        "NEXT_YEAR": year + 1,
        "YEAR_NO": int(model.get("year_no") or 0) or "—",
        "OWNER_NAME": esc(owner.get("name") or "御主"),
        "OWNER_UID": esc(owner.get("uid") or "—"),
        "OWNER_REGION": esc(owner.get("region") or "国服"),
        "OWNER_LV": int(owner.get("lv") or 0),
        "ATTENDANCE": _attendance(model),
        "BATTLE_ZONE": _battle_zone(model),
        "FIVE": f'{int(model.get("five") or 0):,}',
        "UNIQUE": int(model.get("unique") or 0),
        "RATE": f"{rate:.2f}",
        "RATE_MARK": f"{rate_mark:.2f}",
        "TIER": esc(model.get("tier") or ""),
        "DRAWS": f'{int(model.get("draws") or 0):,}',
        "AVG": f'{float(model.get("avg") or 0):.1f}',
        "PURE_DRAWS": f"{pure_draws:,}",
        "PURE_FIVE": f"{pure_five:,}",
        "BAG_TIMES": int(model.get("bag_times") or 0),
        "BAG_FIVE": int(model.get("bag_five") or 0),
        "SELF_N": int(model.get("self_n") or 0),
        "CHART_BARS": chart_bars,
        "CHART_AXIS": chart_axis,
        "POOLS": _pools(model),
        "CHIPS": _chips(model),
        "WALL_NOTE": esc(wall_note),
        "WALL": wall,
        "XP_ZONE": _xp_zone(model),
        "FINAL_EGGS": _final_eggs(model),
        "TOTAL_CLEARS": total_clears,
        "TOTAL_AP": total_ap,
        "APPLES": apples,
    }
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in values.items():
        html = html.replace("{{%s}}" % key, str(val))
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"年终总结模板还有未填充占位符：{left[:3]}")
    return html


async def get_summary_png(model: dict, quality: str = "std") -> bytes | None:
    """年度总结模型 → PNG/WebP bytes；没数据或渲染器不可用时返回 None。"""
    if not model:
        return None
    html = summary_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"summary_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None

    mapping: dict[str, str] = {}
    for g in (model.get("wall") or [])[:WALL_SHOW]:
        if g.get("face") and g.get("face_url"):
            mapping[g["face"]] = g["face_url"]
    for x in ((model.get("xp") or {}).get("top") or []):
        if x.get("face") and x.get("face_url"):
            mapping.setdefault(x["face"], x["face_url"])
    images = await asyncio.to_thread(_fetch, mapping) if mapping else None
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("summary_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png


def _fetch(mapping: dict) -> dict:
    from ..card import fetch

    return fetch.remote_images(mapping, 4)

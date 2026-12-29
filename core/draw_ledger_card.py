# -*- coding: utf-8 -*-
"""抽卡明细卡：逐池列出抽数与是否计入统计。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, player_identity, render, store

TEMPLATE_FILE = Path(__file__).resolve().parent.parent / "templates" / "draw_ledger_card.html"


def _num(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 10000:.0f}万"
    if n >= 10_000:
        return f"{n / 10000:.1f}万"
    return str(n)


def _rows(data: dict) -> str:
    esc = _html.escape
    out = []
    for p in data.get("pools") or []:
        kind = str(p.get("kind") or "")
        tag_cls = {"福袋": "f", "常驻": "c", "特殊": "s",
                   "友情": "g", "未分类": "g"}.get(kind, "")
        tag = f'<span class="tag {tag_cls}">{esc(kind)}</span>' if kind else ""
        draws = int(p.get("draws") or 0)
        recorded = int(p.get("recorded") or 0)
        if draws:
            num_html = f'{_num(draws)}<small>抽</small>'
        else:
            num_html = '—<small>抽</small>'
        rec_html = ""
        if recorded != draws:
            rec_html = f'<span class="rec">记录 {recorded}</span>'
        if p.get("counted"):
            status = '<span class="badge ok">已统计</span>'
            reason = ""
        else:
            status = '<span class="badge no">未统计</span>'
            reason = f'<span class="reason">{esc(p.get("reason") or "记录不完整")}</span>'
        inferred = p.get("inferred_five") or []
        pnote = ""
        if inferred:
            items = "、".join(
                f'{esc(str(x.get("name") or ""))}×{int(x.get("count") or 0)}'
                for x in inferred)
            pnote = f'<div class="pnote">推定缺失五星：{items}</div>'
        out.append(
            f'<div class="row {"ok" if p.get("counted") else "no"}">'
            f'<div class="date">{esc(str(p.get("date") or "未知"))}</div>'
            f'<div class="body"><div class="nm">{tag}{esc(str(p.get("name") or ""))}</div>'
            f'<div class="sub">ID {esc(str(p.get("gid") or ""))} · '
            f'{esc(str(p.get("period") or "开池时间未知"))}</div>{pnote}</div>'
            f'<div class="num">{num_html}{rec_html}</div>'
            f'<div class="st">{status}{reason}</div></div>')
    return "".join(out) or '<div class="empty">暂无逐抽记录（游戏端只保留最近约 60 天）。</div>'


def html(data: dict, saved_at: int = 0) -> str:
    today, data_at, _stale = card_time.labels(saved_at)
    tpl = TEMPLATE_FILE.read_text(encoding="utf-8")
    master = data.get("master") or {}
    m_face = str(master.get("face") or "")
    m_img = (f'<img src="../assets/{_html.escape(m_face)}">' if m_face
             else '<div class="noimg"></div>')
    cap_note = str(data.get("cap_note") or "").strip()
    warn_block = ""
    if cap_note:
        warn_block = ('<div class="warnbar">'
                      + "<br>".join(_html.escape(x) for x in cap_note.splitlines())
                      + '</div>')
    repl = {
        "TODAY": _html.escape(today),
        "DATA_AT": _html.escape(data_at),
        "TOTAL": str(int(data.get("total") or 0)),
        "SHOWN": str(int(data.get("shown") or 0)),
        "OK": str(int(data.get("counted") or 0)),
        "NO": str(int(data.get("uncounted") or 0)),
        "LIMIT": str(int(data.get("limit") or 0)),
        "ROWS": _rows(data),
        "WARN_BLOCK": warn_block,
        "MASTER_IMG": m_img,
        "MASTER_NAME": player_identity.name_html(master),
        "MASTER_LV": str(int(master.get("lv") or 0)),
        "MASTER_UID": _html.escape(str(master.get("uid") or "")),
        "MASTER_START": _html.escape(str(master.get("start") or "未知")),
        "MASTER_LOGIN": f"{int(master.get('login_days') or 0):,}",
        "MASTER_SEQ": f"{int(master.get('seq_days') or 0):,}",
        "MASTER_PUSH": _html.escape(str(master.get("push_name") or "未设置")),
        "VER_DRAWS": f"{int(data.get('verified_draws') or 0):,}",
        "GAP_DRAWS": f"{int(data.get('gap_draws') or 0):,}",
    }
    for key, val in repl.items():
        tpl = tpl.replace("{{%s}}" % key, val)
    left = [m for m in tpl.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"抽卡明细模板还有未填充占位符：{left[:3]}")
    return tpl


async def get_png(data: dict, saved_at: int = 0,
                  quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    h = html(data, saved_at)
    key = hashlib.sha1((h + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"ledger_{key}.img"
    if path.is_file():
        return path.read_bytes()
    from ..card import fetch as card_fetch

    mapping = {}
    m_face = str((data.get("master") or {}).get("face") or "")
    m_url = str((data.get("master") or {}).get("face_url") or "")
    if m_face and m_url:
        mapping[m_face] = m_url
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 2)
    png = await render.render_png(h, TEMPLATE_FILE.parent, quality=quality,
                                  width=1080, bleed=40, margin=8,
                                  extra_images=images)
    try:
        path.write_bytes(png)
        for stale in folder.glob("ledger_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

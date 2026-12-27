"""周常卡片：1080 通用主题骨架 + 本周进度仪表盘与逐条任务状态。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import re

from . import card_time, daily, item_icons, player_identity, render, store
from .account_card import TEMPLATE

ITEM_ICON = "https://static.atlasacademy.io/JP/Items/{}.png"
TEMPLATE_FILE = TEMPLATE.parent / "daily_card.html"


def _esc(value) -> str:
    return _html.escape(str(value if value is not None else ""))


def _status_pips(tasks: list[dict]) -> str:
    return "".join(
        f'<div class="pip {"done" if t.get("done") else "todo"}">{i:02d}</div>'
        for i, t in enumerate(tasks, 1)
    )


def _month_pips(got: int, cap: int) -> str:
    n = max(int(cap or 0), 0)
    got = max(0, min(int(got or 0), n))
    return '<div class="mpips">' + "".join(
        f'<i class="mpip{" on" if i < got else ""}"></i>' for i in range(n)
    ) + "</div>"


def _month_tile(label: str, icon_id: int, got: int, cap: int, unit: str,
                done: bool, tag_done: str, tag_warn: str, sub: str) -> str:
    cls = "done" if done else "warn"
    tag = tag_done if done else tag_warn
    pips = _month_pips(got, cap)
    icon_asset = item_icons.asset_for_id(icon_id)
    return (
        f'<div class="mtile {cls}">'
        f'<div class="mh"><img src="../assets/{icon_asset}">'
        f'<div class="ml">{label}</div><span class="mtag {cls}">{tag}</span></div>'
        f'<div class="mv"><b>{got}</b><s> / {cap}{unit}</s></div>'
        f'{pips}<div class="ms">{sub}</div></div>'
    )


def _month_html(d: dict) -> str:
    mo = d.get("monthly") or {}
    out = []
    tk, dm = mo.get("ticket") or {}, mo.get("dream") or {}
    if tk:
        cap, got = int(tk.get("cap", 5) or 0), int(tk.get("got", 0) or 0)
        left = max(cap - got, 0)
        out.append(_month_tile(
            "呼符兑换", 4001, got, cap, " 张", got >= cap, "已换满", "未换满",
            "魔力棱镜 20 / 张" if left == 0 else f"还差 {left} 张 · 魔力棱镜 20 / 张",
        ))
    if dm:
        cap, got = int(dm.get("cap", 1) or 0), int(dm.get("got", 0) or 0)
        out.append(_month_tile(
            "梦火兑换", 1000, got, cap, " 个", got >= cap, "已兑换", "未兑换",
            "稀有棱镜 3 / 个",
        ))
    gr = d.get("grail") or {}
    if gr:
        left = max(int(gr.get("month_left", 0) or 0), 0)
        cap = int(gr.get("month_cap", 0) or 0)
        used = int(gr.get("month_used", 0) or 0)
        sub = ("1000 从者币 / 次" if left == 0
               else f"还差 {left} 次 · 1000 从者币 / 次")
        out.append(_month_tile(
            "圣杯铸造", 7999, used, cap, " 次", left <= 0, "已铸满", "未铸满", sub,
        ))
    return "".join(out)


def _progress_html(progress: str) -> str:
    if not progress:
        return ""
    m = re.match(r"^\s*(\d+)\s*/\s*(\d+)\s*$", progress)
    if not m:
        return f'<span class="tprog">{_esc(progress)}</span>'
    cur, mx = int(m.group(1)), int(m.group(2))
    pct = max(0, min(100, round(cur * 100 / mx))) if mx > 0 else 0
    return (f'<span class="tprog"><span class="pbar">'
            f'<i style="width:{pct}%"></i></span>{cur}/{mx}</span>')


def _week_html(week: dict, now: int | None) -> str:
    state = daily.weekly_status(week, now)
    if state != "ok":
        title = "本周周常数据尚未同步" if state == "missing" else "当前显示的不是本周周常"
        return (
            '<div class="week-alert"><div class="wa-icon">!</div><div>'
            f'<div class="wa-t">{title}</div>'
            '<div class="wa-s">请发 fgo刷新 同步后再查看本周任务。周常会按游戏内记录'
            '逐条核对，未同步时不会把任务误报为已完成。</div></div></div>'
        )
    tasks = daily.weekly_tasks(week)
    if not tasks:
        return (
            '<div class="week-alert"><div class="wa-icon">!</div><div>'
            '<div class="wa-t">本周任务明细缺失</div>'
            '<div class="wa-s">请发 fgo刷新 后再查看本周任务完成情况。</div></div></div>'
        )
    total = len(tasks)
    done_n = sum(1 for t in tasks if t.get("done"))
    left = total - done_n
    all_done = left == 0
    frag_got = done_n * 3
    frag_max = total * 3
    frag_left = max(frag_max - frag_got, 0)
    frag_pct = round(frag_got * 100 / frag_max) if frag_max else 0
    pct = round(done_n * 100 / total) if total else 0
    range_txt = ""
    if week.get("week_start") and week.get("week_end"):
        range_txt = f'{_esc(week.get("week_start"))} — {_esc(week.get("week_end"))}'
    hero = (
        f'<div class="hero{" all" if all_done else " part"}">'
        f'<div class="hero-main">'
        f'<div class="h-top"><div class="hl">本周御主任务</div>'
        f'<div class="hr">{range_txt}</div></div>'
        f'<div class="h-count"><span class="hbig">{done_n}</span>'
        f'<span class="hslash">/ {total}</span>'
        f'<span class="hpill {"ok" if all_done else "warn"}">'
        f'{"全部完成" if all_done else "未完成"}</span>'
        f'<span class="hnote">{"本周任务已全部清完" if all_done else f"还差 {left} 项"}</span></div>'
        f'<div class="pipwrap"><div class="pline"></div>{_status_pips(tasks)}</div>'
        f'</div>'
        f'<div class="kpi"><div class="kh"><img src="../assets/{item_icons.asset_for_id(16)}"><span>圣晶片</span></div>'
        f'<div class="kv">{frag_got}<s> / {frag_max}</s></div>'
        f'<div class="kbar"><i style="width:{frag_pct}%"></i></div>'
        f'<div class="ks">未获得 {frag_left} 片</div></div>'
        f'<div class="kpi remain {"done" if all_done else "warn"}">'
        f'<div class="kh"><span class="kd"></span><span>剩余任务</span></div>'
        f'<div class="kv">{left}<s> 项</s></div>'
        f'<div class="ks">{"已全部完成" if all_done else f"完成度 {pct}%"}</div></div>'
        f'</div>'
    )
    rows = []
    for i, t in enumerate(tasks, 1):
        done = bool(t.get("done"))
        cls = "done" if done else "todo"
        mark = "✓" if done else "○"
        stat = "已完成" if done else "未完成"
        prog = _progress_html(str(t.get("progress") or ""))
        rows.append(
            f'<div class="task {cls}">'
            f'<div class="tm">{mark}</div>'
            f'<div class="tinfo"><div class="tname">{_esc(t.get("name"))}</div>'
            f'<div class="tmeta"><span class="tno">任务 {i:02d}</span>{prog}</div></div>'
            f'<span class="tag {cls}">{stat}</span></div>'
        )
    return hero + '<div class="tasks">' + "".join(rows) + "</div>"


def _identity_html(d: dict, name: str, uid: str) -> str:
    st = d.get("stats") or {}
    facts = [
        ("等级", f"Lv.{int(st.get('lv', 0) or 0)}"),
        ("队伍 COST", str(int(st.get("cost_max", 0) or 0))),
        ("连续登录", f"{int(st.get('seq_login', 0) or 0):,}<s> 天</s>"),
        ("好友上限", str(int(st.get("friends", 0) or 0))),
        ("礼物箱", f"{int(d.get('present', 0) or 0)}<s> 件</s>"),
    ]
    fact_html = "".join(
        f'<div class="fact"><div class="fk">{k}</div><div class="fv">{v}</div></div>'
        for k, v in facts
    )
    return (
        f'<div class="identity"><div class="who">'
        f'<div class="nick">{player_identity.name_html(name)}</div>'
        f'<div class="uid">UID {_esc(uid)}</div></div>'
        f'<div class="facts">{fact_html}</div></div>'
    )


def daily_html(d: dict, name: str = "", uid: str = "", data_at: int = 0,
               now: int | None = None) -> str:
    today_label, data_label, stale = card_time.labels(data_at)
    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    values = {
        "NAME": player_identity.name_html(name),
        "MASTER": _identity_html(d, name, uid),
        "DATE": today_label,
        "DATA_AT": data_label,
        "DATA_CLS": "warn" if stale else "",
        "WEEK_BODY": _week_html(d.get("weekly") or {}, now),
        "MONTH": _month_html(d),
    }
    for key, val in values.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"日常卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_daily_png(d: dict, name: str = "", quality: str = "std",
                        uid: str = "", data_at: int = 0) -> bytes | None:
    if not render.available() or not d:
        return None
    html = daily_html(d, name, uid, data_at)
    key = hashlib.sha1((html + quality + "d").encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"daily_{key}.img"
    if path.is_file():
        return path.read_bytes()
    from ..card import fetch as card_fetch

    mapping = {item_icons.asset_for_id(i): item_icons.url_for_id(i)
               for i in (4001, 1000, 7999, 16)}
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 8)
    png = await render.render_png(html, TEMPLATE_FILE.parent, quality=quality,
                                  extra_images=images, bleed=40, margin=8)
    try:
        path.write_bytes(png)
        for stale in folder.glob("daily_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

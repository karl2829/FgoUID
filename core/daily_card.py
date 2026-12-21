"""周常卡片：通用 1080 卡骨架（四角/金线/星点主题），逐条标注任务完成状态。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html

from . import card_time, daily, render, store
from .account_card import TEMPLATE, _nick_html

ITEM_ICON = "https://static.atlasacademy.io/JP/Items/{}.png"
TEMPLATE_FILE = TEMPLATE.parent / "daily_card.html"


def _tile(label: str, icon_id: int, got: int, cap: int, unit: str, warn_text: str) -> str:
    ok = got >= cap
    cls = "done" if ok else "warn"
    status = "已完成" if ok else warn_text
    return (
        f'<div class="mtile {cls}"><div class="hd">'
        f'<img src="../assets/item_{icon_id}.png"><div class="lb">{label}</div></div>'
        f'<div class="big">{got}<s> / {cap}{unit}</s></div>'
        f'<div class="st">{status}</div></div>'
    )


def _week_html(week: dict, now: int | None) -> str:
    esc = _html.escape
    state = daily.weekly_status(week, now)
    if state != "ok":
        title = "本周周常数据还没同步" if state == "missing" else "当前显示的不是本周周常数据"
        return (
            '<div class="week alert"><div class="alert-t">' + title + '</div>'
            '<div class="alert-s">请发 fgo刷新 后再查看本周任务完成情况；'
            '周常按游戏内御主任务逐条核对完成状态。</div></div>'
        )
    tasks = daily.weekly_tasks(week)
    if not tasks:
        return (
            '<div class="week alert"><div class="alert-t">本周任务明细缺失</div>'
            '<div class="alert-s">请发 fgo刷新 后再查看本周任务完成情况。</div></div>'
        )
    total = len(tasks)
    done_n = sum(1 for t in tasks if t.get("done"))
    all_done = done_n >= total
    week_cls = "ok" if all_done else "warn"
    pill_cls = "ok" if all_done else "warn"
    pill_txt = "全部完成" if all_done else "未完成"
    segs = "".join(
        f'<div class="seg{" on" if t.get("done") else ""}"></div>' for t in tasks
    )
    rows = []
    for i, t in enumerate(tasks, 1):
        done = bool(t.get("done"))
        cls = "done" if done else "todo"
        mark = "✓" if done else "○"
        stat = "已完成" if done else "未完成"
        prog = str(t.get("progress") or "")
        prog_html = f'<div class="tp">进度 {esc(prog)}</div>' if prog else ""
        rows.append(
            f'<div class="task {cls}">'
            f'<div class="tm">{mark}</div>'
            f'<div class="tno">{i:02d}</div>'
            f'<div class="tname">{esc(str(t.get("name") or ""))}</div>'
            f'{prog_html}'
            f'<div class="tstat">{stat}</div>'
            f'</div>'
        )
    frag_got = done_n * 3
    frag_max = total * 3
    frag_left = max(frag_max - frag_got, 0)
    range_html = ""
    if week.get("week_start") and week.get("week_end"):
        range_html = (f'<div class="wr">{esc(str(week.get("week_start")))} — '
                      f'{esc(str(week.get("week_end")))}</div>')
    return (
        f'<div class="week {week_cls}">'
        f'<div class="week-head"><div><div class="wt">御主任务</div>{range_html}</div>'
        f'<div class="wcount"><b>{done_n}</b><s>/ {total}</s>'
        f'<span class="pill {pill_cls}">{pill_txt}</span></div></div>'
        f'<div class="steps">{segs}</div>'
        f'<div class="frag"><img src="../assets/item_16.png">'
        f'<div class="fl">圣晶片</div><div class="fv">{frag_got}'
        f'<s> / {frag_max}</s></div><div class="fr">未获得 {frag_left}</div></div>'
        f'<div class="tasks">{"".join(rows)}</div>'
        f'</div>'
    )


def _month_html(d: dict) -> str:
    mo = d.get("monthly") or {}
    out = []
    tk, dm = mo.get("ticket") or {}, mo.get("dream") or {}
    if tk:
        cap = int(tk.get("cap", 5))
        got = int(tk.get("got", 0))
        out.append(_tile("呼符兑换", 4001, got, cap, " 张",
                         f"还有 {max(cap - got, 0)} 张没换"))
    if dm:
        cap = int(dm.get("cap", 1))
        got = int(dm.get("got", 0))
        out.append(_tile("梦火兑换", 1000, got, cap, " 个", "本月还没换"))
    gr = d.get("grail") or {}
    if gr:
        left = int(gr.get("month_left", 0))
        cap = int(gr.get("month_cap", 0))
        used = int(gr.get("month_used", 0))
        cls = "done" if left <= 0 else "warn"
        status = "本月已铸满" if left <= 0 else f"还剩 {left} 次没铸"
        out.append(
            f'<div class="mtile {cls}"><div class="hd">'
            f'<img src="../assets/item_7999.png"><div class="lb">圣杯铸造</div></div>'
            f'<div class="big">{used}<s> / {cap} 次</s></div>'
            f'<div class="st">{status}</div></div>'
        )
    return "".join(out)


def daily_html(d: dict, name: str = "", uid: str = "", data_at: int = 0,
               now: int | None = None) -> str:
    esc = _html.escape
    today_label, data_label, stale = card_time.labels(data_at)
    st = d.get("stats") or {}
    slots = d.get("slots") or {}
    master_it = [
        ("昵称", _nick_html(name), "nick"),
        ("UID", esc(str(uid or "")), "uid"),
        ("等级", f"Lv.{st.get('lv', 0)}", ""),
        ("队伍 COST", str(st.get("cost_max", 0)), ""),
        ("连续登录", f"{int(st.get('seq_login', 0) or 0):,}<s>天</s>", ""),
        ("好友上限", str(st.get("friends", 0)), ""),
        ("礼物箱", f"{d.get('present', 0)}<s>件</s>", ""),
    ]
    master_html = "".join(
        f'<div class="it{(" " + cls) if cls else ""}">'
        f'<div class="k">{k}</div><div class="v">{v}</div></div>'
        for k, v, cls in master_it
    )
    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    values = {
        "NAME": _nick_html(name),
        "MASTER": master_html,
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

    mapping = {f"item_{i}.png": ITEM_ICON.format(i) for i in (4001, 1000, 7999, 16)}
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

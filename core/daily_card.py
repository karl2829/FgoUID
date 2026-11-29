"""日常卡片：基础 / 本周 / 本月，越往下越醒目。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html

from . import render, store
from .account_card import PKG, TEMPLATE, _nick_html

ITEM_ICON = "https://static.atlasacademy.io/CN/Items/{}.png"
TEMPLATE_FILE = TEMPLATE.parent / "daily_card.html"


def _tile(label: str, icon_id: int, got: int, cap: int, unit: str, warn_text: str) -> str:
    ok = got >= cap
    cls = "mrow done" if ok else "mrow warn"
    status = "已完成" if ok else warn_text
    return (f'<div class="{cls}"><div class="hd">'
            f'<img src="../assets/item_{icon_id}.png"><div class="lb">{label}</div></div>'
            f'<div class="big">{got}<s>/ {cap}{unit}</s></div>'
            f'<div class="st">{status}</div></div>')


def _today_label() -> str:
    import datetime as _dt
    now = _dt.datetime.now()
    week = "一二三四五六日"[now.weekday()]
    return f"{now.year}-{now.month:02d}-{now.day:02d}　周{week}"


def daily_html(d: dict, name: str = "", uid: str = "", data_at: int = 0) -> str:
    esc = _html.escape
    today_label = _today_label()
    import datetime as _dt

    ts = int(data_at or 0) or int(__import__("time").time())
    dd = _dt.datetime.fromtimestamp(ts)
    same_day = dd.date() == _dt.datetime.now().date()
    data_label = dd.strftime("%H:%M") if same_day else dd.strftime("%m-%d %H:%M")
    model_uid = uid
    st = d.get("stats") or {}
    bd = d.get("board") or {}
    wk = d.get("weekly") or {}
    mo = d.get("monthly") or {}
    gr = d.get("grail") or {}

    slots = d.get("slots") or {}
    master_it = [
        ("昵称", _nick_html(name), " wide"),
        ("UID", str(model_uid or ""), ""),
        ("等级", f"Lv.{st.get('lv', 0)}", ""),
        ("队伍 COST", str(st.get("cost_max", 0)), ""),
        ("连续登录", f"{st.get('seq_login', 0):,}<s>天</s>", ""),
    ]
    master_html = "".join(
        f'<div class="it{cls}"><div class="k">{k}</div><div class="v">{v}</div></div>'
        for k, v, cls in master_it)

    def pair(used: int, cap: int) -> str:
        return f"{used:,}<s>/ {cap:,}</s>" if cap else f"{used:,}"

    ap = int(st.get("ap", -1))
    ap_max = int(st.get("ap_max", 0) or 0)
    base_it = []
    if ap >= 0 and ap_max:
        base_it.append(("体力 AP", f"{ap}<s>/ {ap_max}</s>"))
    if "stone" in st:
        base_it.append(("圣晶石", f"{int(st['stone']):,}<s>颗</s>"))
    if "ticket" in st:
        base_it.append(("呼符", f"{int(st['ticket'])}<s>张</s>"))
    base_it.append(("礼物箱", f"{d.get('present', 0)}<s>件</s>"))
    base_it.append(("累计登录", f"{st.get('total_login', 0):,}<s>天</s>"))
    base_it.append(("好友上限", str(st.get("friends", 0))))
    base_html = "".join(
        f'<div class="it"><span class="k">{k}</span><span class="v">{v}</span></div>'
        for k, v in base_it)

    total = int(wk.get("total") or 0)
    done = int(wk.get("done") or 0)
    segs = "".join('<div class="seg on"></div>' if i < done else '<div class="seg"></div>'
                   for i in range(total)) if total else ""
    done_names = wk.get("done_names") or []
    todo_items = wk.get("todo") or []
    total_n = int(wk.get("total") or 0)
    done_n = int(wk.get("done") or 0)
    steps = "".join(
        f'<div class="step{" ok" if i < done_n else ""}">{i + 1}</div>' for i in range(total_n))
    rows = [f'<div class="tk ok">✔ {esc(t[:30])}</div>' for t in done_names] if done_names else []
    rows += [f'<div class="tk no">· {esc(t[:30])}</div>' for t in todo_items]
    todo = "".join(rows) or '<div class="tk ok">本周任务已全部完成</div>'

    month_html = ""
    tk, dm = mo.get("ticket") or {}, mo.get("dream") or {}
    if tk:
        month_html += _tile("呼符兑换", 4001, int(tk.get("got", 0)), int(tk.get("cap", 5)), " 张",
                            f"还有 {tk.get('cap', 5) - tk.get('got', 0)} 张没换")
    if dm:
        month_html += _tile("梦火兑换", 1000, int(dm.get("got", 0)), int(dm.get("cap", 1)), " 个",
                            "本月还没换")
    if gr:
        left = int(gr.get("month_left", 0))
        month_html += (
            f'<div class="mrow {"done" if left <= 0 else "warn"}">'
            f'<div class="hd"><img src="../assets/item_7999.png"><div class="lb">圣杯铸造</div></div>'
            f'<div class="big">{int(gr.get("month_used", 0))}'
            f'<s>/ {int(gr.get("month_cap", 2))} 次</s></div>'
            f'<div class="st">{"本月已铸满" if left <= 0 else f"还剩 {left} 次没铸"}</div></div>')

    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    for key, val in {
        "NAME": _nick_html(name),
        "MASTER": master_html,
        "LV": str(st.get("lv", "")),
        "BASE": base_html,
        "W_DONE": str(done),
        "W_TOTAL": str(total),
        "DATE": today_label,
        "DATA_AT": data_label,
        "W_TODO": todo,
        "W_STEPS": steps,
        "MONTH": month_html,
    }.items():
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

    mapping = {f"item_{i}.png": ITEM_ICON.format(i) for i in (4001, 1000, 7999)}
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 8)
    png = await render.render_png(html, TEMPLATE_FILE.parent, quality=quality,
                                  extra_images=images, bleed=28, margin=8)
    try:
        path.write_bytes(png)
        for stale in folder.glob("daily_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

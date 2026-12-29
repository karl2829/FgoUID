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
    tag_cls = {"常驻": "c", "福袋": "f", "特殊": "s"}.get(p["kind"], "")
    five_n = len(p.get("five") or [])
    four_n = sum(int(x.get("count") or 0) for x in p.get("four") or [])
    faces = []
    drops = p.get("drops")
    if drops is None:
        drops = [f for f in (p.get("face_items") or [])
                 if f.get("type") == "servant" and int(f.get("rarity") or 0) == 5]
    for f in drops:
        label = f'{int(f.get("gap") or 0)}抽'
        cost = f'<span class="cst">{label}</span>'
        faces.append(f'<div class="fc" title="{esc(f["name"])}">'
                     f'<img src="../assets/{esc(f["face"])}">{cost}</div>')
    return (
        '<div class="pb">'
        '<div class="ph">'
        f'<span class="tag {tag_cls}">{esc(p["kind"])}</span>'
        f'<span class="pn">{esc(p["name"])}</span>'
        f'<span class="pd">{int(p["draws"])} 抽</span>'
        f'<span class="stars">五星 {five_n} · 四星 {four_n}</span>'
        f'<span class="pt">{esc(p.get("time") or "")}</span>'
        '</div>'
        + (f'<div class="pf">{"".join(faces)}</div>' if faces else "")
        + '</div>'
    )


_SRC_TAG = {"up": ("UP", "up"), "bag": ("福袋", "bag"), "off": ("歪", "off"),
            "normal": ("常驻", "normal"), "unknown": ("未定", "unknown")}


def _sum_grid(data: dict) -> str:
    esc = _html.escape
    pools = data.get("sum_pools") or []
    if not pools:
        return '<div class="empty">核实范围内没有五星从者</div>'
    total = int((data.get("sum_stat") or {}).get("total") or 0)
    size_cls = ("sz1" if total < 50 else "sz2" if total < 100
                else "sz3" if total < 200 else "sz4")
    cell = {"sz1": 108, "sz2": 86, "sz3": 74, "sz4": 64}[size_cls]
    avail, gap = 1000, 14

    def _pool_html(e: dict, width: int) -> str:
        cells = []
        for c in e.get("cards") or []:
            label, cls = _SRC_TAG.get(c.get("src"), _SRC_TAG["unknown"])
            date = _day(c.get("ts"))[5:] if c.get("ts") else ""
            if e.get("kind") == "福袋":
                cost = '<span class="fcost bag">福袋</span>'
            else:
                cost = f'<span class="fcost">{int(c.get("cost") or 0)}抽</span>'
            cells.append(
                f'<div class="ycell"><img src="../assets/{esc(c["face"])}">'
                f'<span class="tg {cls}">{label}</span>{cost}'
                f'<span class="cd">{esc(date)}</span></div>')
        return (f'<div class="yp" style="width:{width}px">'
                f'<div class="ypname">{esc(e.get("name") or "")}</div>'
                f'<div class="ypbox">{"".join(cells)}</div>'
                f'<div class="ypdraw">{int(e.get("draws") or 0):,}<s>抽</s></div></div>')

    placed: list[tuple[dict, int, int, int]] = []
    x = row = 0
    for e in pools:
        n = max(len(e.get("cards") or []), 1)
        w = 12 + n * cell + (n - 1) * 4
        if x and x + w > avail:
            row += 1
            x = 0
        placed.append((e, x, row, w))
        x += w + gap
    row_h = cell + 80
    single = len(placed) == 1
    rows = [
        f'<div class="yp" style="position:absolute;left:{px}px;top:{pr * row_h}px;'
        f'width:{w}px">{_pool_html(e, w).split(">", 1)[1].rsplit("</div>", 1)[0]}</div>'
        for e, px, pr, w in placed
    ]
    if single:
        height = cell + 60          # 名字 20 + 格高 + 池抽数行
    else:
        height = (max((pr for _e, _x, pr, _w in placed), default=0) + 1) * row_h

    st = data.get("sum_stat") or {}
    def _tag(k: str, label: str) -> str:
        return f'<span class="tg {k}">{label}</span>'
    total_html = (
        '<div class="ysum"><span class="tot">五星来源</span>'
        f'<span class="sep"></span>{_tag("up", "UP")} {int(st.get("up") or 0)}'
        f'<span class="sep"></span>{_tag("off", "歪")} {int(st.get("off") or 0)}'
        f'<span class="sep"></span>{_tag("bag", "福袋")} {int(st.get("bag") or 0)}'
        f'<span class="sep"></span>{_tag("normal", "常驻")} {int(st.get("normal") or 0)}'
        f'<span class="sep"></span><span class="rate">UP 命中率 '
        f'{float(st.get("up_rate") or 0):.1f}%</span></div>')
    yps = (f'<div class="yps {size_cls}" style="position:relative;height:{height}px">'
           f'{"".join(rows)}</div>')
    if single:
        inline = total_html.replace('class="ysum"', 'class="ysum inline"', 1)
        return f'<div class="ysingle">{yps}{inline}</div>'
    return yps + total_html


def _cap_time(ts) -> str:
    try:
        import time
        return time.strftime("%m-%d %H:%M", time.localtime(int(ts)))
    except (TypeError, ValueError, OSError):
        return "时间未知"


def _partial_section(data: dict) -> str:
    """官方上限导致记录不完整的卡池：保留已知部分，并列推定缺失五星。"""
    pools = data.get("partial_pools") or []
    if not pools:
        return ""
    esc = _html.escape
    rows = []
    for p in pools:
        five = {}
        for f in p.get("five") or []:
            five[f.get("name") or "未知"] = five.get(f.get("name") or "未知", 0) + 1
        known = "、".join(f"{esc(k)}×{v}" for k, v in five.items()) or "无"
        inferred = p.get("inferred_five") or []
        inf_html = ""
        if inferred:
            items = "、".join(
                f'{esc(str(x.get("name") or "未知"))}×{int(x.get("count") or 0)}'
                f'（{esc(_cap_time(x.get("ts")))}）'
                for x in inferred)
            inf_html = (f'<div class="pinfer"><span class="pbadge">推定</span>'
                        f'缺失五星：{items}</div>')
        rows.append(
            '<div class="pb partial">'
            '<div class="ph">'
            '<span class="tag p">部分记录</span>'
            f'<span class="pn">{esc(str(p.get("name") or ""))}</span>'
            f'<span class="pd">已记录 {int(p.get("draws") or 0)}/{int(p.get("num") or 0)} 抽</span>'
            '</div>'
            f'<div class="pnote">官方单池履历约 500 条，已删除最早 '
            f'{int(p.get("missing") or 0)} 抽；保留已保存部分，不计入精确出货率。</div>'
            f'<div class="pchips"><span class="chip"><span class="lb">已知五星</span>{known}</span></div>'
            f'{inf_html}'
            '</div>')
    return ('<div class="sec-h"><div class="bar"></div><div class="t">部分记录</div>'
            '<div class="line"></div><div class="n">PARTIAL</div></div>'
            f'<div class="pools">{"".join(rows)}</div>')


def _five_grid(data: dict) -> str:
    esc = _html.escape
    cells = []
    for g in data.get("five_grid") or []:
        cost = str(g.get("cost_text") or "")
        label = cost if cost == "福袋" else f"{cost} 抽"
        cells.append(
            f'<div class="fcell" title="{esc(g["name"])}">'
            f'<img src="../assets/{esc(g["face"])}">'
            f'<span class="fcnt">×{int(g["count"])}</span>'
            f'<span class="fget">{esc(label)}</span></div>')
    if not cells:
        return '<div class="empty">核实范围内没有五星从者</div>'
    return f'<div class="fgrid">{"".join(cells)}</div>'


def html(data: dict, saved_at: int = 0) -> str:
    esc = _html.escape
    today, data_at, stale = card_time.labels(saved_at)
    tpl = TEMPLATE_FILE.read_text(encoding="utf-8")
    s = data.get("summary") or {}
    cov = data.get("coverage") or {}
    master = data.get("master") or {}
    rating = data.get("rating") or {}
    if data.get("has_hist"):
        warn = ""
        if data.get("incomplete"):
            last = (data.get("gaps") or [{}])[-1]
            days = int(last.get("days") or 0)
            warn = ('<div class="warnbar">⚠ <b>抽卡记录不完整</b>'
                    + (f'（断档约 {days} 天）' if days else "")
                    + '，以下统计仅供参考。</div>')
        cap_note = str(data.get("cap_note") or "").strip()
        if cap_note:
            warn += ('<div class="warnbar">'
                     + "<br>".join(esc(x) for x in cap_note.splitlines())
                     + '</div>')
        range_txt = (f"{_day(cov.get('record_start') or cov.get('start'))} ~ "
                     f"{_day(cov.get('record_end') or cov.get('end'))}"
                     if (cov.get("record_start") or cov.get("start")) else "暂无")
        pools = "".join(_pool_html(p) for p in data.get("pools") or [])
        pools = (f'<div class="pools">{pools}</div>' if pools
                 else '<div class="empty">核实范围内没有可展示的有效输出'
                      '（需覆盖开池首日、每一抽可核实，且出过四星及以上）</div>')
        more = ""
        ex = data.get("excluded") or []
        if ex:
            shown = "".join(
                f'<span class="ex">{esc(x["name"])}（{esc(x["reason"])}·{int(x["draws"])} 抽）</span>'
                for x in ex[:6])
            if len(ex) > 6:
                shown += f'<span class="ex">等 {len(ex)} 个</span>'
            ex_list = f'<div class="exlist"><b>未纳入：</b>{shown}</div>'
        else:
            ex_list = ""
        before = data.get("before") or []
        if before:
            if int(s.get("verified_pools") or 0):
                before_note = (f'<div class="beforenote">有效统计起点前的 '
                               f'{len(before)} 个卡池未计入（不参与总抽/断档统计）</div>')
            else:
                before_note = (f'<div class="beforenote">暂无可核实的统计起点，'
                               f'{len(before)} 个卡池未计入</div>')
        else:
            before_note = ""
        total_d = int(s.get("total_draws") or 0)
        def _pct(v) -> str:
            return f'{int(v or 0) * 100 / total_d:.1f}' if total_d else "0"
        repl = {
            "WARN": warn,
            "TIER": esc(rating.get("tier") or "—"),
            "TIER_STYLE": (rating.get("style")
                           or f"color:{esc(rating.get('color') or '#E3C36B')}"),
            "TIER_DESC": esc(rating.get("desc") or ""),
            "PCT_OK": _pct(s.get("draws")),
            "PCT_UN": _pct(s.get("unverified_draws")),
            "PCT_GAP": _pct(s.get("gap_draws")),
            "RATE": f"{float(s.get('rate') or 0):.2f}",
            "AVG": (f"{float(s.get('avg') or 0):.1f}"
                    if float(s.get("avg") or 0) > 0 else "—"),
            "AVG_UNIT": " 抽 / 五星" if float(s.get("avg") or 0) > 0 else "",
            "PERIOD": esc(range_txt),
            "PERIOD_START": esc(_period_part(range_txt, 0)),
            "PERIOD_END": esc(_period_part(range_txt, 1)),
            "TOTAL_DRAWS": f"{int(s.get('total_draws') or 0):,}",
            "VER_DRAWS": f"{int(s.get('draws') or 0):,}",
            "GAP_DRAWS": f"{int(s.get('gap_draws') or 0):,}",
            "UNVER_DRAWS": f"{int(s.get('unverified_draws') or 0):,}",
            "BAG_DRAWS": str(int(s.get("bag_draws") or 0)),
            "BAG_FIVE": str(int(s.get("bag_five") or 0)),
            "BAG_TIMES": str(int(s.get("bag_times") or 0)),
            "BAG_TEXT": (f'{int(s.get("bag_draws") or 0)} 抽 / '
                         f'{int(s.get("bag_five") or 0)} 五星 / '
                         f'{int(s.get("bag_four") or 0)} 四星'),
            "SUM_FIVE": str(int(s.get("five") or 0)),
            "SUM_FOUR": str(int(s.get("four") or 0)),
            "VER_POOLS": str(int(s.get("verified_pools") or 0)),
            "EX_POOLS": str(int(s.get("excluded_pools") or 0)),
            "EX_DRAWS": f"{int(s.get('unverified_draws') or 0):,}",
            "EX_LIST": ex_list,
            "PARTIAL_SECTION": _partial_section(data),
            "BEFORE": before_note,
            "SUM_GRID": _sum_grid(data),
            "POOLS": pools,
            "MORE": more,
        }
    else:
        # 没有逐抽记录：只出御主信息 + 提示，不画空框
        a = tpl.index('<div class="sec-h"><div class="bar"></div><div class="t">统计周期</div>')
        b = tpl.index('<div class="orn end">')
        tpl = tpl[:a] + f'<div class="empty">{EMPTY}</div>\n\n' + tpl[b:]
        repl = {"WARN": "", "POOLS": "", "MORE": "", "PARTIAL_SECTION": ""}

    m_face = str(master.get("face") or "")
    m_img = (f'<img src="../assets/{esc(m_face)}">' if m_face
             else '<div class="noimg"></div>')
    repl.update({
        "TODAY": today,
        "DATA_AT": data_at,
        "DATA_CLS": "warn" if stale else "",
        "MASTER_IMG": m_img,
        "MASTER_NAME": player_identity.name_html(master),
        "MASTER_LV": str(int(master.get("lv") or 0)),
        "MASTER_UID": esc(str(master.get("uid") or "")),
        "MASTER_PUSH": esc(str(master.get("push_name") or "未设置")),
        "MASTER_START": esc(str(master.get("start") or "未知")),
        "MASTER_LOGIN": f"{int(master.get('login_days') or 0):,}",
        "MASTER_SEQ": f"{int(master.get('seq_days') or 0):,}",
    })
    for key, val in repl.items():
        tpl = tpl.replace("{{%s}}" % key, val)
    left = [m for m in tpl.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"最近抽卡模板还有未填充占位符：{left[:3]}")
    return tpl


def _period_part(text: str, idx: int) -> str:
    parts = [x.strip() for x in str(text).split("~")]
    return parts[idx] if len(parts) > idx else str(text)


def _day(ts) -> str:
    try:
        import time
        return time.strftime("%Y-%m-%d", time.localtime(int(ts)))
    except (TypeError, ValueError, OSError):
        return "未知"


async def get_png(data: dict, saved_at: int = 0,
                  quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    h = html(data, saved_at)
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
        # 明细实际展示的是 drops（face_items 已不再负责展示，且 ce5 的 face_url 缺失）
        for f in (p.get("drops") or p.get("face_items") or []):
            if f.get("face") and f.get("face_url"):
                mapping[f["face"]] = f["face_url"]
    for e in data.get("sum_pools") or []:
        for c in e.get("cards") or []:
            if c.get("face") and c.get("face_url"):
                mapping[c["face"]] = c["face_url"]
    for g in data.get("five_grid") or []:
        if g.get("face") and g.get("face_url"):
            mapping[g["face"]] = g["face_url"]
    master = data.get("master") or {}
    if master.get("face") and master.get("face_url"):
        mapping[master["face"]] = master["face_url"]
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 64)
    png = await render.render_png(h, TEMPLATE_FILE.parent, quality=quality,
                                  extra_images=images, width=1080,
                                  bleed=40, margin=8)
    try:
        path.write_bytes(png)
        for stale in folder.glob("recent_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

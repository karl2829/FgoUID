# -*- coding: utf-8 -*-
"""帮助卡：数据模型 → HTML 投影 →（将来可换）PIL 投影。

分三层，故意拆开：
  1. ``help_model()``  —— 纯数据（文案、数字、区块结构），不含任何渲染细节
  2. ``help_html(model)`` —— 把模型投影成 HTML 片段（当前后端：pytakumi/Skia）
  3. ``get_help_png()`` —— 渲染 + 磁盘缓存 + 降级

将来若要把渲染换成 PIL，只需要照着 ``help_model()`` 再写一个 ``help_pil(model)``，
模型层不用动——这也是当初把模板拆成「外框 + 区块占位符」的原因。
"""
from __future__ import annotations

import hashlib
import sqlite3
import tempfile
from pathlib import Path

from . import render
from .db import DB_PATH

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "help_card.html"
META = PKG / "data" / "meta.json"

EYEBROW_LEFT = "F G O U I D"
EYEBROW_RIGHT = "G S - C O R E&nbsp;&nbsp;·&nbsp;&nbsp;P L U G I N"
TITLE = "指令帮助"
SUB = "FGO 查询插件　·　指令即查　·　数据来自 fgo-wiki 离线快照"
PILL = "运行中"

# 四块结构（改命令就改这里，HTML 与将来的 PIL 共用）
SECTION_WIKI = {
    "title": "WIKI 查询",
    "en": "W I K I",
    "color": "#E3C36B",
    "kind": "grid",
    "cols": 2,
    "items": [
        {"k": "fgo&lt;名称&gt;", "d": "从者／礼装／御主衣服／别名，一个入口全查", "on": True},
        {"k": "fgo别名 &lt;名称&gt;", "d": "反查叫法；加「添加／删除」改自定义别名", "on": True},
        {"k": "fgo羁绊加成 &lt;名称&gt;", "d": "羁绊加成礼装 ↔ 达标从者速查", "on": True},
        {"k": "fgo卡池 ／ fgo活动", "d": "近期卡池一览、活动日历（含日服前瞻）", "on": True},
    ],
}

SECTION_TEAMS = {
    "title": "Chaldea 阵容",
    "en": "C H A L D E A",
    "color": "#7FB8E8",
    "kind": "grid",
    "cols": 2,
    "items": [
        {"k": "fgo阵容", "d": "当前活动最高难度周回阵容推荐", "on": True},
        {"k": "fgo阵容 &lt;活动／关卡&gt;", "d": "指定活动名或关卡名", "on": True},
        {"k": "fgo阵容 下一页", "d": "翻页看更多队伍（30 分钟内有效）", "on": True},
    ],
}

SECTION_ACCOUNT = {
    "title": "个人数据",
    "en": "A C C O U N T",
    "color": "#E3C36B",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"k": "fgo导入", "d": "上传抓包建档，不扫码", "on": True},
        {"k": "fgo抽卡记录", "d": "当年五星 / 卡池 / 出货率", "on": True},
        {"k": "fgo抽卡时间轴", "d": "近 12 月五星与抽数", "on": True},
        {"k": "fgo档案", "d": "资源 / 图鉴 / 助战 / 通关", "on": True},
        {"k": "fgo图鉴", "d": "按实装倒序，可筛职阶", "on": True},
        {"k": "fgo硬币", "d": "从者币排行与单查", "on": True},
        {"k": "fgo登录", "d": "扫码绑定", "on": True},
        {"k": "fgo刷新", "d": "免扫码增量更新", "on": True},
        {"k": "fgo登出", "d": "解绑并删除数据", "on": True},
        {"k": "fgo周常", "d": "御主任务 / 圣晶片", "on": True},
    ],
}

SECTION_FUN = {
    "title": "趣味",
    "en": "F U N",
    "color": "#7FB8E8",
    "kind": "grid",
    "cols": 2,
    "items": [
        {"k": "fgo今日老婆", "d": "每天一位，最近 3 天不重复", "on": True},
        {"k": "fgo年终总结", "d": "年度抽卡回顾", "on": False, "badge": "新年开放"},
    ],
}

SECTION_SETTINGS = {
    "title": "设置",
    "en": "S E T T I N G S",
    "color": "#E3C36B",
    "kind": "grid",
    "cols": 2,
    "items": [
        {"k": "fgo设置", "d": "出图／语言／画质／技能／限频／公告／抽卡记录", "on": True},
        {"k": "fgo设置 &lt;项&gt; &lt;值&gt;", "d": "例：fgo设置 画质 高清 ／ fgo设置 出图 关", "on": True},
        {"k": "fgo下载资源", "d": "后台预热立绘／图标", "on": True},
        {"k": "fgo问题 &lt;描述&gt;", "d": "反馈问题；管理员加「列表」看全部", "on": True},
        {"k": "fgo拉黑 &lt;QQ&gt;", "d": "管理员：拉黑／解除／列表", "on": True},
        {"k": "fgo诊断", "d": "数据／素材／渲染／账号状态自检", "on": True},
    ],
}

FOOTER = {
    "l1": "数据来源　fgo-wiki · API · Mooncell · Chaldea · 游戏登录快照 · 游戏官网",
    "l2": "版权所有　TYPE-MOON / FGO PROJECT",
    "r1": "DESIGN BY MILA",
    "r2": "DARK-CHALDEA FRAME ／ HELP v1",
}


REGIONS = ("CN", "JP")


def _counts_by_region() -> dict:
    """从者/礼装/活动/卡池 分国服、日服计数（两个服有重复 id，不能直接加总展示）。"""
    out = {r: {"servants": 0, "ce": 0, "events": 0, "gacha": 0} for r in REGIONS}
    try:
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            for r in REGIONS:
                for key, table in (("servants", "servants"), ("ce", "craft_essences"),
                                   ("events", "events"), ("gacha", "gacha")):
                    out[r][key] = con.execute(
                        f"SELECT COUNT(*) FROM {table} WHERE region=?", (r,)).fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        pass
    return out


def _stats_html(model: dict) -> str:
    """四张数字卡：国服/日服 的从者与礼装（两服 id 有重复，不能加总）。"""
    cnt = model["region_counts"]
    cards = "".join(
        f'<div class="st"><i>{lb}</i><b>{cnt[reg][key]:,}</b></div>'
        for lb, reg, key in model["stats"])
    return f'<div class="stats">{cards}</div>'


def _alias_count() -> int:
    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as con:
            return con.execute("select count(*) from aliases").fetchone()[0]
    except Exception:
        return 0


def help_model() -> dict:
    """卡片内容模型（唯一数据源，渲染后端无关）。"""
    aliases = _alias_count()
    region_counts = _counts_by_region()
    return {
        "header": {"eyebrow_left": EYEBROW_LEFT, "eyebrow_right": EYEBROW_RIGHT,
                   "title": TITLE, "sub": SUB, "pill": PILL},
        "stats": [("国服 从者", "CN", "servants"), ("日服 从者", "JP", "servants"),
                  ("国服 礼装", "CN", "ce"), ("日服 礼装", "JP", "ce")],
        "region_counts": region_counts,
        "sections": [
            SECTION_WIKI,
            SECTION_TEAMS,
            SECTION_ACCOUNT,
            SECTION_FUN,
            SECTION_SETTINGS,
        ],
        "footer": FOOTER,
    }


# ---------------------------------------------------------------- HTML 投影

def _sec_head(title: str, en: str, status: str = "", color: str = "") -> str:
    tag = f'<span class="wip">{status}</span>' if status else ""
    style = f' style="--ac:{color}"' if color else ""
    return (
        f'<div class="sec-h"{style}><div class="bar"></div>'
        f'<div class="t">{title}</div>{tag}<div class="line"></div><div class="n">{en}</div></div>'
    )


def _grid_html(items: list[dict], cols: int = 3) -> str:
    """网格卡片：可用的不标状态（都已上线），未开放才挂「施工中」。"""
    out = []
    for i in range(0, len(items), cols):
        cells = "".join(
            '<div class="gi%s"><div class="gk">%s</div><div class="gd">%s</div>%s</div>'
            % (" on" if it.get("on") else "", it["k"], it["d"],
               ""
               if it.get("on")
               else f'<div class="go">{it.get("badge") or "施 工 中"}</div>')
            for it in items[i:i + cols]
        )
        out.append(f'<div class="grid">{cells}</div>')
    return "".join(out)


def _section_html(sec: dict) -> str:
    kind = sec["kind"]
    head = _sec_head(sec["title"], sec["en"], sec.get("status", ""), sec.get("color", ""))
    if kind == "grid":
        return head + _grid_html(sec["items"], cols=sec.get("cols", 3))
    if kind == "rows":
        rows = "".join(
            f'<div class="row"><div class="k">{r["k"]}</div>'
            f'<div class="d">{r["d"]}</div>'
            + (f'<div class="e">例　<b>{r["e"]}</b></div>' if r.get("e") else "")
            + "</div>"
            for r in sec["rows"]
        )
        return head + f'<div class="cmds">{rows}</div>'
    if kind == "duo":
        rows = "".join(
            f'<div class="row"><div class="k">{r["k"]}</div><div class="d">{r["d"]}</div></div>'
            for r in sec["rows"]
        )
        return head + f'<div class="duo">{rows}</div>'
    if kind == "notes":
        items = "".join(
            f'<div class="nt{" hl" if n.get("hl") else ""}"><i>{n["mark"]}</i><div>{n["html"]}</div></div>'
            for n in sec["notes"]
        )
        return head + f'<div class="notes">{items}</div>'
    raise ValueError(f"未知区块类型：{kind}")


def help_html(model: dict) -> str:
    stats = _stats_html(model)
    body = "\n".join(_section_html(sec) for sec in model["sections"])
    hd, ft = model["header"], model["footer"]
    out = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "EYEBROW_LEFT": hd["eyebrow_left"],
        "EYEBROW_RIGHT": hd["eyebrow_right"],
        "TITLE": hd["title"],

        "PILL": hd["pill"],
        "STATS": stats,
        "BODY": body,
        "FOOT_L1": ft["l1"],
        "FOOT_L2": ft["l2"],
        "FOOT_R1": ft["r1"],
        "FOOT_R2": ft["r2"],
    }.items():
        out = out.replace("{{%s}}" % key, val)
    left = [m for m in out.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"模板还有未填充占位符：{left[:3]}")
    return out


# ---------------------------------------------------------------- 顶部插画

HERO_URL = "https://static.atlasacademy.io/CN/CharaGraph/9408990/9408990a.png"   # 概念礼装「迦勒底之人」
HERO_NAME = "help_hero.png"


HERO_W, HERO_H = 1080, 400        # 满宽横幅
HERO_TAG = hashlib.sha1(HERO_URL.encode()).hexdigest()[:8]
HERO_CACHE = f"help_banner_{HERO_TAG}.png"
HERO_ART = f"help_hero_{HERO_TAG}.png"


def _art_bytes() -> bytes | None:
    """原始立绘（512×724），只在第一次下载。"""
    path = cache_dir() / HERO_ART
    if path.is_file():
        return path.read_bytes()
    try:
        import urllib.request

        req = urllib.request.Request(HERO_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = r.read()
        if data:
            path.write_bytes(data)
            return data
    except Exception:
        return None
    return None


def hero_bytes() -> bytes | None:
    """满宽横幅：同一张图做「模糊铺底 + 右对齐完整立绘」，整幅有内容又不裁掉主体。"""
    cached = cache_dir() / HERO_CACHE
    if cached.is_file():
        return cached.read_bytes()
    art = _art_bytes()
    if not art:
        return None
    try:
        import io

        from PIL import Image, ImageEnhance, ImageFilter

        W, H = HERO_W, HERO_H
        src = Image.open(io.BytesIO(art)).convert("RGBA")

        # 1) 背景层：等比放大铺满整幅，重度虚化 + 压暗，只当氛围底
        scale = max(W / src.width, H / src.height)
        bg = src.resize((max(int(src.width * scale), W), max(int(src.height * scale), H)),
                        Image.LANCZOS)
        left = (bg.width - W) // 2
        top = (bg.height - H) // 2
        bg = bg.crop((left, top, left + W, top + H)).convert("RGB")
        bg = bg.filter(ImageFilter.GaussianBlur(16))
        bg = ImageEnhance.Brightness(bg).enhance(0.42)
        base = bg.convert("RGBA")

        # 2) 主体层：整张图等比缩到高度铺满，右对齐；左边缘羽化融进背景
        fh = H
        fw = int(src.width * fh / src.height)
        if fw > W * 0.60:                        # 太宽就缩一点，给左侧留文字区
            fw = int(W * 0.60)
            fh = int(src.height * fw / src.width)
        fg = src.resize((fw, fh), Image.LANCZOS)
        fg = ImageEnhance.Brightness(fg).enhance(0.92)

        # 左边缘 + 底部渐隐，避免出现硬边矩形
        fmask = Image.new("L", (fw, fh), 255)
        mp = fmask.load()
        band = max(int(fw * 0.45), 120)
        for x in range(min(band, fw)):
            a = int(255 * (x / band) ** 0.85)
            for y in range(fh):
                mp[x, y] = a
        for y in range(max(fh - 40, 0), fh):
            k = (fh - y) / 40
            for x in range(fw):
                mp[x, y] = int(mp[x, y] * k)
        fg.putalpha(Image.composite(fg.getchannel("A"), Image.new("L", (fw, fh), 0), fmask))
        base.alpha_composite(fg, (W - fw, H - fh))

        # 3) 左侧压暗：让标题和数字有对比（右侧保留画面）
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sp = shade.load()
        for y in range(H):
            ty = max(0.0, (y - H * 0.62) / (H * 0.38)) if y > H * 0.62 else 0.0
            for x in range(W):
                lx = max(0.0, 1.0 - x / (W * 0.58))
                a = int(210 * lx * lx + 120 * ty * 0.8)
                sp[x, y] = (5, 10, 18, min(a, 225))
        base.alpha_composite(shade)

        # 4) 整体再降一档亮度，避免亮图刺眼
        base = ImageEnhance.Brightness(base.convert("RGB")).enhance(0.86).convert("RGBA")

        # 5) 顶部圆角
        r = 21
        corner = Image.new("L", (W, H), 255)
        cpx = corner.load()
        for y in range(r):
            for x in range(W):
                dx = r - x if x < r else (x - (W - 1 - r) if x > W - 1 - r else None)
                if dx is None:
                    continue
                dy = r - y
                if dx * dx + dy * dy > r * r:
                    cpx[x, y] = 0
        base.putalpha(Image.composite(base.getchannel("A"), Image.new("L", (W, H), 0), corner))

        buf = io.BytesIO()
        base.save(buf, format="PNG")
        data = buf.getvalue()
        cached.write_bytes(data)
        return data
    except Exception:
        return None


# ---------------------------------------------------------------- 缓存 + 渲染

def cache_dir() -> Path:
    try:
        from gsuid_core.data_store import get_res_path

        return get_res_path("FGOUID")
    except Exception:
        p = Path(tempfile.gettempdir()) / "FGOUID"
        p.mkdir(parents=True, exist_ok=True)
        return p


async def get_help_png(quality: str = "hd") -> bytes | None:
    """返回帮助图 bytes；pytakumi 不可用或渲染失败时返回 None（调用方降级）。

    缓存 key 用**最终 HTML**，这样改版式（哪怕只是投影代码）也会自动失效。
    """
    model = help_model()
    html = help_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    path = cache_dir() / f"help_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None

    hero = hero_bytes()
    extra = None
    if hero:                     # 两种 key 都塞进去，渲染器按哪个匹配都能取到
        extra = {"help_banner.png": hero, "../assets/help_banner.png": hero}
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=extra)
    try:
        path.write_bytes(png)
        for stale in path.parent.glob("help_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

# -*- coding: utf-8 -*-
"""从者卡渲染（插件内版）：数据模型 → HTML → pytakumi/Skia 位图。

这份代码来自 fgo-wiki/card-render/make_card.py（「出图脚本先写在 wiki」），
搬进插件时只改了三处：模板/资产路径、渲染改为进程内调用、去掉开发期产物落盘。

输入是 ``servant_card_entities`` 表里的模型 JSON（tools/sync_cards_all.py 从
wiki 机器契约 ``data/servant_cards.json`` 写入），渲染逻辑与 wiki 完全一致。
"""
from __future__ import annotations

import html as _html
import json
import re
from pathlib import Path
from typing import Optional

try:                                    # 包内正常导入
    from ..core.class_icons import icon_name
    from ..core.stars import span as _star_span
except ImportError:                     # 测试把 card 当顶层包时
    from core.class_icons import icon_name
    from core.stars import span as _star_span

HERE = Path(__file__).resolve().parent          # FGOUID/card
TPL = HERE / "templates" / "servant_card_data.html"
ASSETS = HERE / "assets"

BREAK_LEVELS = {1, 6, 10}   # 技能本断点：Lv.1 / Lv.6 / Lv.10
HIGHLIGHT_LEVEL = 6         # 高亮常驻断点


def _clamp_text(text: str, budget: float = 72.0) -> str:
    """按字宽预算截断（Skia 不会给 -webkit-line-clamp 画省略号，只能自己补 …）。"""
    text = (text or "").strip()
    used, out = 0.0, []
    for ch in text:
        w = 1.0 if ord(ch) > 0x2E80 else 0.55
        if used + w > budget:
            return "".join(out).rstrip() + "…"
        out.append(ch)
        used += w
    return text


def _strip_rank(name_jp: str, rank: str = "") -> str:
    """日文技能名末尾一般带阶级（「カリスマ B」），卡面已有 RANK 栏，去掉避免重复。"""
    name_jp = (name_jp or "").strip()
    if not name_jp:
        return ""
    if rank and name_jp.endswith(" " + rank):
        return name_jp[: -len(rank) - 1].strip()
    m = re.match(r"^(.*?)\s+([A-ZＡ-Ｚ][A-ZＡ-Ｚ＋+\-]{0,3})$", name_jp)
    return m.group(1).strip() if m else name_jp


def _pick_names(cn: str, jp: str, rank: str = "", lang: str = "zh") -> tuple[str, str]:
    """按语言决定「主名称 + 副名称」：中文界面主中文、副日文；日文界面反过来。"""
    cn, jp = (cn or "").strip(), (jp or "").strip()
    if lang == "jp" and jp:
        return _strip_rank(jp, rank), (cn if cn and cn != jp else "")
    return cn, (jp if jp and jp != cn else "")

def _skill_effect(eff: dict, compact: bool = False) -> str:
    desc, values, fixed = eff.get("desc", ""), eff.get("values"), eff.get("fixed")
    head = f'<div class="sk-d"><span>{desc}</span></div>'

    if not values:                      # 恒定效果 / 无数值效果
        if compact:                     # 恒定效果：一个整宽格（虚线 ∅）
            body = fixed if fixed else '<span class="empty">∅</span>'
            cls = "vc vc-fix" if fixed else "vc vc-fix vc-none"
            return f'<div class="sk-e">{head}<div class="v3"><div class="{cls}">{body}</div></div></div>'

        body = fixed if fixed else '<span class="empty">∅</span>'
        cls = "vb1" if fixed else "vb1 vb-empty"
        return f'<div class="sk-e">{head}<div class="v1"><div class="{cls}">{body}</div></div></div>'

    if compact:
        # 精简版：5 个格子与宝具区对齐（Lv.1 / … / Lv.6 / … / Lv.10），中间两格用 … 表示省略
        levels = [i for i in sorted(BREAK_LEVELS) if i <= len(values)]
        cells = []
        for idx, lv in enumerate(levels):
            if idx:
                cells.append('<div class="vc vc-dots">…</div>')
            edge = " vc-edge" if lv == levels[-1] else ""
            cells.append(f'<div class="vc{edge}">{values[lv - 1]}</div>')
        return f'<div class="sk-e">{head}<div class="v5">{"".join(cells)}</div></div>'


    cells = []
    for i, v in enumerate(values, start=1):
        cls = "vb"
        mark = '<i class="brk"></i>' if i in BREAK_LEVELS else ""   # Lv.1/6/10 底部金线，不做高亮框
        cells.append(f'<div class="{cls}">{v}{mark}</div>')
    return f'<div class="sk-e">{head}<div class="v10">{"".join(cells)}</div></div>'


def _skill(sk: dict, lang: str = "zh", compact: bool = False) -> str:
    effects = "".join(_skill_effect(e, compact) for e in sk["effects"])
    cn = sk.get("name", "")
    jp = _strip_rank(sk.get("name_jp", ""), sk.get("rank", ""))
    rank = sk.get("rank", "")
    primary, secondary = (jp, cn) if lang == "jp" and jp else (cn, jp)
    second = ""
    if secondary and secondary != primary:
        # 中日两版都带等级：中文名 B ／ 日文名 B
        second = (f'<span class="sep"></span><span class="nm-jp">{secondary}</span>'
                  f'<span class="rk sm">{rank}</span>')
    icon = sk.get("icon") or ""
    ico = (f'<img src="../assets/{icon}">' if icon
           else '<span class="sk-ico-none">技</span>')
    cd = sk.get("cd") or ""
    cd_html = f'<span class="cd">充能 <b>{cd}</b></span>' if cd else ""
    return f'''  <div class="sk">
    <div class="sk-h">
      {ico}
      <span class="nm">{primary}</span><span class="rk">{rank}</span>{second}
      <span class="sp"></span>
      {cd_html}
    </div>
    {effects}
  </div>'''


def build_skills(skills: list[dict], lang: str = "zh", compact: bool = False) -> str:
    body = "\n".join(_skill(s, lang, compact) for s in skills)
    return f'''<div class="sec-h"><span class="bar"></span><span class="t">持有技能</span>
  <span class="line"></span><span class="n">S K I L L S{'　／　Lv.1 / 6 / 10' if compact else ''}</span></div>

<section class="skills">
{body}
</section>
'''


def _np_effect(eff: dict) -> str:
    values, fixed = eff.get("values"), eff.get("fixed")
    # 说明文字（如「（精神异常扱い）」）和正文一起算宽度：超宽时先缩说明，再缩正文，
    # 避免任何一边折成两行。
    desc, hint = eff["desc"], eff.get("hint", "")
    n_px, h_px = 19, 13
    wn, wh = _cw(desc), (_cw(hint) if hint else 0)
    avail, gap = 950.0, (10 if hint else 0)
    total = n_px * wn + h_px * wh + gap
    if total > avail and hint:
        h_px = max(10, int((avail - n_px * wn - gap) / max(wh, 1)))
        total = n_px * wn + h_px * wh + gap
    if total > avail:
        n_px = max(14, int((avail - h_px * wh - gap) / max(wn, 1)))
    if values:
        body = f'<div class="eb-v">{"".join(f"<div class=\"vb5\">{v}</div>" for v in values)}</div>'
    elif fixed:
        body = f'<div class="eb-v"><div class="vb5 vb5-fix">{fixed}</div></div>'
    else:                               # 无数值效果：通栏单格填 ∅
        body = '<div class="eb-v"><div class="vb5 vb5-fix vb-empty"><span class="empty">∅</span></div></div>' 
    return f'''  <div class="eb">
    <div class="eb-d"><span class="n" style="font-size:{n_px}px">{desc}</span><span class="h" style="font-size:{h_px}px">{hint}</span></div>
    {body}
  </div>'''


def _np_chip_cls(text: str, cls: str) -> str:
    """宝具标签配色：卡色 / 宝具类型 / 攻击范围 三套色，互不混淆。"""
    t = (text or "").strip()
    if t.startswith("对") and t.endswith("宝具"):
        return "c-type"          # 对城/对人/对军/对界…：金色
    if "单体" in t:
        return "c-single"        # 青色
    if "全体" in t:
        return "c-aoe"           # 紫色
    if "辅助" in t or "支援" in t:
        return "c-support"       # 粉色
    if cls in ("c-buster", "c-quick", "c-arts"):
        return cls
    return "c-type"


def build_np(np: dict, label: str = "", lang: str = "zh",
             sid: str = "", region: str = "CN") -> str:
    name, _ = _pick_names(np.get("name", ""), np.get("name_jp", ""), "", lang)
    sub = np.get("name", "") if lang == "jp" and np.get("name_jp") else np.get("sub", "")
    chips = "".join(f'<div class="chip {_np_chip_cls(t, c)}">{t}</div>'
                    for t, c in np["chips"])
    effects = "\n".join(_np_effect(e) for e in np["effects"])
    note = f'<span class="rk-note">{np["note"]}</span>' if np.get("note") else ""
    # 宝具名太长会占两行：按显示宽度分档缩小字号（34 → 22）
    _w = _cw(name)
    _size = 34 if _w <= 15 else 30 if _w <= 19 else 26 if _w <= 23 else 22
    _reg_cls = "cn" if str(region).upper() == "CN" else "jp"
    return f'''<section class="np">
  <div class="np-head">
    <div class="goldbar"></div>
    <div class="t">宝　具</div>
    <div class="dot"></div>
    {f'<div class="np-mod">{label}</div><div class="dot"></div>' if label else ''}
    <div class="stamp">N O B L E&nbsp;&nbsp;P H A N T A S M</div>
    <div class="spacer"></div>
    <div class="np-rule"></div>
    <div class="np-mark">N P</div>
  </div>
  <div class="name-row">
    <div>
      <div class="np-name {_reg_cls}" style="font-size:{_size}px">{name}</div>
      <div class="np-sub">{sub}</div>
    </div>
    <div class="rank"><span class="rk-lb">R A N K</span><span class="rk-v">{np["rank"]}</span>{note}</div>
  </div>
  <div class="chips">{chips}</div>
  <div class="div-weak"></div>
{effects}
</section>
'''



EXTRA_BOND_WORDS = ("兽科从者", "活在当下的人类", "持有灵衣之人", "七骑士职阶")


def _cw(t: str) -> float:
    """字宽估算：中日文字符 1，其余 0.55。"""
    return sum(1.0 if ord(c) > 0x2E80 else 0.55 for c in t)


def build_asc_specs(data: dict) -> str:
    """战斗形象属性差异：只列相对基础形态有变化的形态，紧凑一行展示。"""
    specs = [sp for sp in (data.get("ascension_specs") or []) if sp.get("alignment")]
    if not specs:
        return ""
    items = "".join(
        f'<span class="as-i"><b>{sp.get("label", "")}</b>'
        f'<span>{sp.get("alignment", "")}</span></span>'
        for sp in specs)
    return '<span class="as-lead">形态差异</span>' + items


def build_traits(data: dict, budget: float = 88.0) -> str:
    """特性行：能吃到羁绊加成礼装的条件词置顶金色（用 wiki 特性原词），其余灰白跟随。

    ``budget`` 按「两行」给（一行约 44 个 CJK 字宽，2 行 ≈ 88），排不下以 … 收尾。
    """
    from .cardkit import bondce
    traits = list(data.get("traits", []))
    if not traits:
        return ""
    no = int(data.get("collection_no", 0))
    pool = traits + [data["gender"]] if data.get("gender") else traits   # 性别也是礼装条件
    # 优先用插件侧传入的「能吃的羁绊礼装条件词」（来自 bond_bonus 权威名单，含灵衣追加特性）
    terms = data.get("_bond_terms")
    if terms:
        gold = [t for t in pool if t in terms]
        consumed = set(gold)
        # 条件词不在特性表里（如「兽科从者」只有灵衣状态才有）也要显示出来
        extra = [t for t in (terms or []) if t in EXTRA_BOND_WORDS and t not in gold]
        gold = extra + gold
    else:
        gold, consumed = bondce.fit(no, pool, data.get("class", "")) if no else ([], set())
    # 只保留会显示成特性的词；但「兽科从者」这类只在灵衣状态存在的条件词要保留
    gold = [w for w in gold if w in traits or w in EXTRA_BOND_WORDS]

    limit = budget - 2.5          # 给末尾的 … 留点位置，别让它单独折到第 3 行
    parts, used, truncated = [], 0.0, False
    for w in gold:
        parts.append(("g", w)); used += _cw(w) + 1.8
    for t in traits:
        if t in consumed:
            continue
        if used + _cw(t) + 1.8 > limit:
            truncated = True
            break
        parts.append(("", t)); used += _cw(t) + 1.8

    # 用 U+00B7（中点）而不是 U+30FB：后者在部分中文字体里缺字，服务器上会显示成空白
    html = "<i>·</i>".join(
        f'<span class="g">{w}</span>' if c == "g" else f"<span>{w}</span>" for c, w in parts)
    if truncated:
        html += '<span class="more">…</span>'
    return html


def assets_used(html: str) -> list[str]:
    """这张卡实际引用了 assets/ 下哪些文件（拷贝进插件时照单搬）。"""
    return sorted(set(re.findall(r'src="\.\./assets/([^"]+)"', html)))


def _rank_cell(rank: dict | None, key: str) -> str:
    """ATK/HP 单元格里的两行排名；不可排名显示 "-"。"""
    if not isinstance(rank, dict):
        return "-"
    r = rank.get(key) or {}
    if not isinstance(r, dict):
        return "-"
    try:
        cr, ct = int(r["class_rank"]), int(r["class_total"])
        ar, at = int(r["all_rank"]), int(r["all_total"])
    except (KeyError, TypeError, ValueError):
        return "-"
    return (f'<span>职阶 <b>{cr}</b>/{ct}</span>'
            f'<span class="sep">·</span>'
            f'<span>全从者 <b>{ar}</b>/{at}</span>')


def build_html(data: dict, hero_only: bool = False, lang: str = "zh", skill: str = "compact") -> str:
    """把从者数据模型填进模板，返回完整 HTML（不落盘、不渲染）。"""
    html = TPL.read_text(encoding="utf-8")
    tag = str(data.get("_hint_tag") or "")
    cmd = str(data.get("_hint_cmd") or "")
    act = str(data.get("_hint_act") or "")
    ctx = str(data.get("_hint_ctx") or "")
    hint_html = ""
    if tag and cmd:
        ctx_html = f'<span class="sb-ctx">{ctx}</span>' if ctx else ""
        hint_html = (f'<div class="setbar"><span class="sb-tag">{tag}</span>{ctx_html}'
                     f'<span class="sb-sp"></span><span class="sb-next">{act} →</span>'
                     f'<b class="sb-cmd">{cmd}</b></div>')
    html = html.replace("<!--SETHINT-->", hint_html)
    if hero_only:                       # 只出从者区模版：技能/宝具留空
        html = html.replace("<!--SKILLS-->", "").replace("<!--NP-->", "")
    else:
        html = html.replace("<!--SKILLS-->", build_skills(data["skills"], lang, skill == "compact"))
        nps = (data.get("np") or {}).get("modules") or ([data["np"]] if data.get("np") else [])
        multi = len(nps) > 1 or data.get("_module_total", 0) > 1   # 插件侧按模组拆图时会带 _module_*
        np_parts = []
        for i, n in enumerate(nps):
            if "_np_label" in data:      # 新模型：明确控制 NP 标题短标签（共用宝具为空）
                label = str(data.get("_np_label") or "")
            else:
                label = str(data.get("_form_label") or "")
                if not label and multi:
                    label = f"模组 {n.get('module', data.get('_module_no', i + 1))}"
            np_parts.append(build_np(n, lang=lang, label=label,
                                     sid=str(data.get("servant_id") or ""),
                                     region=str(data.get("_region") or "CN")))
        html = html.replace("<!--NP-->", "\n".join(np_parts))

    _name, _name_jp = _pick_names(data.get("name", ""), data.get("name_jp", ""), "", lang)
    # 名字过长会折成两行：按显示宽度分档缩小（44 → 27）
    _nw = _cw(_name)
    _nsize = next((z for z in (44, 40, 36, 32) if _nw * z <= 560), 27)
    if not _name_jp:                    # 没有副名称就整行去掉
        html = html.replace('    <div class="name-jp">{{NAME_JP}}</div>', "")
    if not build_asc_specs(data):
        html = re.sub(r"\s*<div class=\"asc-specs\">\{\{ASC_SPECS\}\}</div>", "", html)
    if not (data.get("bond") or {}).get("name"):     # 没有羁绊礼装（部分 NPC/活动从者）整块去掉
        html = re.sub(r"\s*<!--BOND_START-->.*?<!--BOND_END-->", "", html, flags=re.S)

    # ---- 头部字段全部来自 data（build_data.py 从 fgo-wiki MD 解析）----
    sid = str(data.get("servant_id") or data.get("id") or "")
    card_icon = {
        "Quick": "card_Q.png", "Arts": "card_A.png", "Buster": "card_B.png",
        "迅": "card_Q.png", "技": "card_A.png", "力": "card_B.png",
        "クイック": "card_Q.png", "アーツ": "card_A.png", "バスター": "card_B.png",
    }
    # 认不出来的类型宁可不出图，也不要默默退成 Arts（整排变蓝就是这么来的）
    cards_html = "".join(
        '<img src="../assets/%s">' % card_icon[c]
        for c in (data.get("cards") or []) if c in card_icon)
    hex_data = list(data.get("hex", []))
    if data.get("npgain"):
        hex_data.append(["NP获得", data["npgain"]])
    hex_html = "".join(f'<div class="hx"><i>{k}</i><b>{v}</b></div>' for k, v in hex_data)
    bond = data.get("bond") or {}
    bond_name = bond.get("name_jp") if (lang == "jp" and bond.get("name_jp")) else bond.get("name", "")
    klass = data.get("class", "")

    # 头部可配字段：星级图标按稀有度取金/银/铜，立绘裁切位置，限定标识
    rarity = int(data.get("rarity", 5))
    tier = "gold" if rarity >= 4 else ("silver" if rarity == 3 else "bronze")
    for k, v in {
        "STARS": _star_span(rarity),
        "STAR_TIER": tier,
        "ART_POS": data.get("art_pos", "50% 5%"),
        "LIMITED": data.get("limited", ""),
        "TRAITS": build_traits(data),
        "ASC_SPECS": build_asc_specs(data),
        "NPG": data.get("npgain", "—"),
        "RNUM": str(rarity),
        "NO": str(data.get("no", "")),
        "NAME": _name,
        "NAME_SIZE": str(_nsize),
        "NAME_JP": _name_jp,
        "TL_BADGE": ('<div class="tl-badge">日服试译 · 非官方</div>'
                     if data.get("translated") and lang != "jp" else ""),
        "CLASS_EN": klass.upper(),
        "CLASS_ICON": icon_name(klass, rarity) if klass else "cls_unknown.png",
        "ATK": f'{int(data["atk"]):,}' if isinstance(data.get("atk"), int) else data.get("atk", ""),
        "HP": f'{int(data["hp"]):,}' if isinstance(data.get("hp"), int) else data.get("hp", ""),
        "ATK_RANK": _rank_cell(data.get("stat_ranks"), "atk"),
        "HP_RANK": _rank_cell(data.get("stat_ranks"), "hp"),
        "LEVEL": str(data.get("level", "90")),
        "CARDS": cards_html,
        "HEX": hex_html,
        "CAMP": data.get("camp") or "—",
        "ALIGN": data.get("alignment") or "—",
        "GENDER": data.get("gender") or "—",
        "ARTIST": data.get("artist", ""),
        "CV": data.get("cv", ""),
        "ART": data.get("art_name") or f"art_{sid}.png",
        "BOND_IMG": f"bond_ce_{sid}.png",
        "BOND_NAME": bond_name,
        "BOND_EFFECT": _html.escape(str(bond.get("effect") or "")),
    }.items():
        html = html.replace("{{" + k + "}}", str(v))
    return html




def render_card(data: dict, out: Path, *, hero_only: bool = False,
                extra_images: Optional[dict[str, bytes]] = None, dpr: int = 2) -> dict:
    """渲染一张从者卡到 out。"""
    from .cardkit.render import render_html

    html = build_html(data, hero_only=hero_only)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    r = render_html(html, out, base=TPL.parent, dpr=dpr, extra_images=extra_images)
    log = f'{r["path"]}  {r["size"][0]}x{r["size"][1]}  {r["ms"]:.0f} ms  {r["bytes"] / 1024:.0f} KB'
    return {"out": str(out), "log": log, "assets": assets_used(html), "render": r}

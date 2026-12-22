# -*- coding: utf-8 -*-
"""从者资料细分卡：模型 dict → HTML → pytakumi PNG。

三条指令共用 ``templates/servant_detail_card.html``：
身份头完全一样，详情由 ``servant_detail.build`` 按 mode 生成。
样式沿用从者卡的技能/宝具卡片语言（圆角面板、圆形图标、独立数值格）。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import re
from pathlib import Path

from . import render, store
from .class_icons import icon_name

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "servant_detail_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8

FOOT = "数据来源　fgo-wiki・Atlas Academy API　｜　版权所有　TYPE-MOON / FGO PROJECT"

# 四张资料卡（技能/宝具/追加技能/职阶技能）统一展示 ATK/HP 排名。
STATS_MODES = {"skills", "np", "append", "class"}


def _cw(t: str) -> float:
    """字宽估算：中日文字符 1，其余 0.55。"""
    return sum(1.0 if ord(c) > 0x2E80 else 0.55 for c in t)


def _icon(name: str) -> str:
    if name:
        return f'<div class="sk-ico"><img src="../assets/{_html.escape(name)}"></div>'
    return '<div class="sk-ico"><div class="none">—</div></div>'


def _vals(values, fixed: str = "") -> str:
    """数值格；没有数值时也要占一个整宽占位（固定值或 ∅），不要留空行。"""
    if values:
        if len(values) == 1:
            return f'<div class="vals v1"><div class="vc">{_html.escape(str(values[0]))}</div></div>'
        cls = "v10" if len(values) > 5 else "v5"
        cells = [f'<div class="vc">{_html.escape(str(v))}</div>' for v in values]
        return f'<div class="vals {cls}">' + "".join(cells) + "</div>"
    if fixed:
        return (f'<div class="vals v1"><div class="vc fixcell">固定值 '
                f'{_html.escape(str(fixed))}</div></div>')
    return '<div class="vals v1"><div class="vc nonecell">∅</div></div>'


def _effects(effects) -> str:
    out = []
    for e in effects or []:
        desc = _html.escape(str(e.get("desc") or ""))
        hint = _html.escape(str(e.get("hint") or ""))
        if desc.strip() in ("", "-", "—", "---"):
            continue
        if not desc and not hint:
            continue
        out.append(
            '<div class="eb"><div class="eb-d"><div class="n">' + desc + "</div>" +
            (f'<div class="h">{hint}</div>' if hint else "") +
            "</div>" + _vals(e.get("values"), e.get("fixed")) +
            "</div>"
        )
    return "".join(out)


def _wrap_traits(values: list[str], max_units: float = 68.0,
                 max_lines: int = 2) -> list[str]:
    """特性值最多两行；超过一行时按总宽度对半分，第二行再超宽用 … 收尾。"""
    full = " · ".join(values)
    if not full:
        return []
    if len(values) <= 1 or _cw(full) <= max_units:
        return [full]
    target = _cw(full) / 2
    line1: list[str] = []
    w1 = 0.0
    for v in values:
        add = _cw(v) + (2.7 if line1 else 0)
        if line1 and w1 + add > target:
            break
        line1.append(v)
        w1 += add
    rest = values[len(line1):]
    if not line1:
        return [full]
    line2: list[str] = []
    w2 = 0.0
    truncated = False
    for v in rest:
        add = _cw(v) + (2.7 if line2 else 0)
        if line2 and w2 + add > max_units - 1:
            truncated = True
            break
        line2.append(v)
        w2 += add
    if not line2:
        line2 = [rest[0]] if rest else []
        rest = rest[1:]
        truncated = bool(rest)
    text2 = " · ".join(line2)
    if truncated or rest[len(line2):]:
        text2 += "…"
    return [" · ".join(line1), text2]


def _fit_name(name: str, max_width: float = 840.0, base: int = 44,
              min_size: int = 22) -> tuple[str, int]:
    """名字按宽度缩字号；缩到下限还放不下则截断加 …。"""
    if not name:
        return "", base
    size = base
    if _cw(name) * base > max_width:
        size = max(min_size, int(max_width / _cw(name)))
    max_units = max_width / size
    if _cw(name) > max_units:
        out = ""
        for ch in name:
            if _cw(out + ch + "…") > max_units:
                break
            out += ch
        name = out + "…"
    return name, size


def _png_height(png: bytes) -> int:
    """读 PNG IHDR 高度；非 PNG 返回 0。"""
    if len(png) >= 24 and png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR":
        return int.from_bytes(png[20:24], "big")
    return 0


def _stat_block(b: dict) -> str:
    """资料卡头右侧的 ATK/HP + 排名（简洁版，与大从者卡一致）。"""
    try:
        from .servant_rank import ranks_for

        ranks = ranks_for(str(b.get("servant_id") or "")) or {}
    except Exception:
        ranks = {}
    cells = []
    for key, label in (("atk", "A T K"), ("hp", "H P")):
        try:
            val = int(b.get(key) or 0)
        except (TypeError, ValueError):
            val = 0
        value = f"{val:,}" if val else "-"
        lvl = _html.escape(str(b.get("level") or "90"))
        r = ranks.get(key) or {}
        if r:
            try:
                rk = (f'职阶 <b>{int(r["class_rank"])}</b>/{int(r["class_total"])}'
                      f' · 全从者 <b>{int(r["all_rank"])}</b>/{int(r["all_total"])}')
            except (KeyError, TypeError, ValueError):
                rk = "-"
        else:
            rk = "-"
        cells.append(
            f'<div class="ist"><div class="lb">{label}</div>'
            f'<div class="v">{value}<small>Lv.{lvl}</small></div>'
            f'<div class="rk">{rk}</div></div>'
        )
    return '<div class="info-stats">' + "".join(cells) + "</div>"


def _brief_html(b: dict, card_title: str, stats_html: str = "") -> str:
    face_name = b.get("face_name") or f"face_CN_{b.get('servant_id') or '0'}.png"
    cls_icon = str(b.get("class_icon") or "")
    if cls_icon:
        cls_chip = (f'<span class="cls"><img class="cls-ico" '
                    f'src="../assets/{_html.escape(cls_icon)}"></span>')
    else:
        cls_chip = f'<span class="cls">{_html.escape(b.get("class_cn") or b.get("class") or "")}</span>'
    from . import stars as _stars
    stars = _stars.span(b.get("rarity")) if b.get("rarity") else ""
    values = []
    for v in [str(b.get("camp") or "")] + [str(t) for t in (b.get("traits") or [])]:
        v = v.strip()
        if v and v not in values:
            values.append(v)
    try:
        try:
            from ..card import build as card_build
        except ImportError:
            from card import build as card_build
        for v in b.get("_bond_terms") or []:
            if v in card_build.EXTRA_BOND_WORDS and v not in values:
                values.append(v)
    except Exception:
        pass
    name, name_size = _fit_name(str(b.get("name") or ""),
                                 max_width=520.0 if stats_html else 840.0)
    lines = _wrap_traits(values, max_units=64.0)
    traits_html = ('<div class="tlines">'
                   + "".join(f'<div class="tline">{_html.escape(line)}</div>' for line in lines)
                   + '</div>')
    face = (f'<img src="../assets/{_html.escape(str(face_name))}">' if b.get("face_url")
            else f'<img src="../assets/{_html.escape(icon_name(b.get("class"), b.get("rarity")))}">')
    return (
        '<div class="top">'
        f'<div class="topline">F G O U I D&nbsp;&nbsp;／&nbsp;&nbsp;<b>{_html.escape(card_title)}</b></div>'
        f'<div class="no">No.{_html.escape(str(b.get("no") or "—"))}</div>'
        '</div>'
        '<div class="info"><div class="info-left">'
        f'<div class="who"><div class="face">{face}</div>'
        '<div class="who-tx">'
        f'<div class="classline">{cls_chip}{stars}</div>'
        f'<div class="name theme-title" style="font-size:{name_size}px">{_html.escape(name)}</div>'
        + ('<div class="tl-badge">日服试译 · 非官方</div>' if b.get("translated") else '')
        + f'<div class="traits-text">{traits_html}</div>'
        '</div></div>'
        '</div>'
        + stats_html +
        '</div>'
    )

def _skill_card(sk: dict) -> str:
    rank = f'<div class="rk">{_html.escape(str(sk.get("rank") or ""))}</div>' if sk.get("rank") else ""
    cd = f'<div class="cd">CD <b>{_html.escape(str(sk.get("cd") or ""))}</b></div>' if sk.get("cd") else ""
    jp = f'<div class="nm-jp">{_html.escape(str(sk.get("name_jp") or ""))}</div>' if sk.get("name_jp") else ""
    return (
        '<div class="sk"><div class="sk-h">' + _icon(str(sk.get("icon") or "")) +
        f'<div class="sk-nm"><div class="nm-row"><div class="nm">{_html.escape(str(sk.get("name") or ""))}</div>'
        f'{rank}</div>{jp}</div>'
        f'{cd}</div>'
        f'<div class="eff">{_effects(sk.get("effects"))}</div></div>'
    )


def _append_card(sk: dict) -> str:
    values = sk.get("values") or []
    detail = str(sk.get("detail") or "")
    jp = (f'<div class="nm-jp">{_html.escape(str(sk.get("name_jp")))}</div>'
          if sk.get("name_jp") else "")
    return (
        '<div class="sk"><div class="sk-h">' + _icon(str(sk.get("icon") or "")) +
        f'<div class="sk-nm"><div class="nm">{_html.escape(str(sk.get("name") or ""))}</div>{jp}</div>'
        '</div>'
        f'<div class="eff"><div class="ap-d">{_html.escape(detail)}</div>'
        f'{_vals(values) if values else ""}</div></div>'
    )


def _class_visible(label: str, detail: str) -> bool:
    """只显示 detail 真正提到的效果，跳过 raw 里的隐藏/内部 function。

    raw classPassive 有时多带一条 detail 没写的 function（如诺克娜蕾的
    「暴击率提升」），也有把多个效果合并成一个内部 ID 的（如逆光）。
    """
    def _norm(x: str) -> str:
        for k in ("状态", "成功率", "发生率", "率", "获得", "获取"):
            x = x.replace(k, "")
        return x

    l = _norm(label)
    d = _norm(detail)
    if l and l in d:
        return True
    # 同义/简写（迅提升 vs 迅指令卡性能提升；攻击加成 vs 伤害附加）
    if label.endswith("提升") and len(label) >= 2:
        head = label[:-2]
        if head and head in d and "提升" in d:
            return True
    if label == "每回合获得暴击星" and "每回合" in d and "暴击星" in d:
        return True
    if label == "每回合获取宝具值" and "每回合" in d and "宝具值" in d:
        return True
    if label == "每回合回复生命值" and "每回合" in d and ("回复" in d or "回复" in l):
        return True
    if label == "攻击加成" and ("伤害附加" in d or "攻击" in d):
        return True
    if label == "毅力" and "毅力" in d:
        return True
    if label == "额外攻击全体攻击化" and "额外攻击全体攻击化" in d:
        return True
    if "宝具值" in label and ("增加" in label or "获取" in label) and             "宝具值" in d and ("增加" in d or "小幅增加" in d):
        return True
    if "最大生命值" in label and "最大生命值" in d:
        return True
    return False


def _class_fixed(f: dict) -> tuple[str, str] | None:
    """职阶技能固定效果：返回 (label, 显示值)；无等级，不生成 10 格。

    大多数 addState/addStateShort 的数值按 /10 转百分比；少数是固定值：
    攻击加成（固定伤害）、毅力/回合回血（HP）、每回合暴击星（个）、
    每回合宝具值/gainNp（/100）、充能（+N）。
    """
    label = str(f.get("label") or "").strip()
    v = f.get("value")
    typ = str(f.get("type") or "")
    if not label or not isinstance(v, (int, float)):
        return None
    if label in ("攻击加成",):
        return label, f"+{v:g}"
    if label in ("毅力", "每回合回复生命值"):
        return label, f"{v:g} HP"
    if "每回合获得暴击星" in label:
        return label, f"{v:g} 个"
    if "每回合获取宝具值" in label:
        return label, f"{v / 100:g}%"
    if typ in ("gainNp", "lossNp"):
        return label, f"{v / 100:g}%"
    if typ == "hastenNpturn":
        return label, f"+{v:g}"
    if label == "弱化耐性无视":
        return label, f"{v / 100:g}%"
    if label == "最大生命值降低":
        return label, f"{v:g}"
    if label in ("付与猛兽特性",) or "发动" in label:
        return None
    if v >= 100000:
        return None
    return label, f"{v / 10:g}%"


_CLASS_TARGETS = {
    "弱化状态耐性提升": "弱化耐性提升",
    "迅提升": "迅指令卡性能提升",
    "技提升": "技指令卡性能提升",
    "力提升": "力指令卡性能提升",
    "暴击星掉落率提升": "暴击星掉落率提升",
    "暴击发生率提升": "暴击发生率提升",
    "暴击率提升": "暴击率提升",
    "弱化状态付与提升": "弱化状态付与成功率提升",
    "宝具威力提升": "宝具威力提升",
    "暴击威力提升": "暴击威力提升",
    "攻击加成": "伤害附加状态",
    "每回合获得暴击星": "暴击星",
    "每回合获取宝具值": "每回合获得宝具值",
    "每回合回复生命值": "每回合回复",
    "毅力": "毅力状态",
    "宝具值增加": "宝具值小幅增加",
    "最大生命值降低": "最大生命值减少",
    "额外攻击全体攻击化": "额外攻击全体攻击化",
    "充能增加": "充能",
}


def _insert_value(detail: str, phrase: str, value: str) -> str:
    """把数值放到效果短语后；若紧跟 (3回合)/(1次…) 则放在括号后。"""
    i = detail.find(phrase)
    if i < 0:
        return detail
    end = i + len(phrase)
    while True:
        m = re.match(r"[（(][^（）()]*[）)]", detail[end:])
        if not m:
            break
        end += m.end()
    if value in detail[end:end + 24]:
        return detail
    return detail[:end] + f"({value})" + detail[end:]


def _inline_detail(sk: dict) -> str:
    """把固定效果值嵌回官方描述句，贴近 Mooncell 的展示。"""
    detail = str(sk.get("detail") or "")
    out = detail
    for f in sk.get("funcs") or []:
        got = _class_fixed(f)
        if not got or not _class_visible(got[0], detail):
            continue
        label, value = got
        if label == "每回合获得暴击星":
            m = re.search(r"(\d+)\s*个?\s*暴击星", detail)
            if m and str(int(m.group(1))) in value:
                continue
        target = _CLASS_TARGETS.get(label)
        if target:
            out = _insert_value(out, target, value)
        else:
            out = out.rstrip("。") + f"（{label}：{value}）"
    return out


def _class_card(sk: dict) -> str:
    """职阶技能：图标/名称/官方描述（数值已嵌回句内）；无 Lv.1–10。"""
    detail = _inline_detail(sk)
    jp = (f'<div class="nm-jp">{_html.escape(str(sk.get("name_jp")))}</div>'
          if sk.get("name_jp") else "")
    return (
        '<div class="sk"><div class="sk-h">' + _icon(str(sk.get("icon") or "")) +
        f'<div class="sk-nm"><div class="nm">{_html.escape(str(sk.get("name") or ""))}</div>{jp}</div>'
        '</div>'
        f'<div class="eff"><div class="ap-d">{_html.escape(detail)}</div></div></div>'
    )


def _chip_cls(text: str, idx: int) -> str:
    t = str(text or "")
    if idx == 0:
        for key, cls in (("Buster", "c-buster"), ("Arts", "c-arts"),
                         ("Quick", "c-quick"), ("Extra", "c-type")):
            if key.lower() in t.lower():
                return cls
        return "c-type"
    if "全体" in t:
        return "c-aoe"
    if "单体" in t:
        return "c-single"
    if "辅助" in t:
        return "c-support"
    return "c-type"


def _np_html(d: dict) -> str:
    if d.get("missing"):
        return f'<div class="empty">{_html.escape(d["missing"])}</div>'
    np = d.get("np") or {}
    chips = []
    for i, c in enumerate(np.get("chips") or []):
        text = str(c[0] if isinstance(c, (list, tuple)) else c)
        chips.append(f'<div class="chip {_chip_cls(text, i)}">{_html.escape(text)}</div>')
    rank = f'<div class="np-rank">{_html.escape(str(np.get("rank") or ""))}</div>' if np.get("rank") else ""
    note = f'<div class="np-sub">{_html.escape(str(np.get("note")))}</div>' if np.get("note") else ""
    return (
        '<div class="np"><div class="np-head"><div class="goldbar"></div>'
        '<div class="np-label">宝具</div><div class="spacer"></div>'
        f'{rank}</div>'
        f'<div class="np-name-row"><div class="np-name">{_html.escape(str(np.get("name") or ""))}</div>'
        + (f'<div class="np-sub">{_html.escape(str(np.get("sub") or ""))}</div>' if np.get("sub") else "") +
        f'{note}</div>'
        f'<div class="chips">{"".join(chips)}</div>'
        f'<div class="np-e">{_effects(np.get("effects"))}</div></div>'
    )


def build_html(built: dict) -> str:
    if not built or built.get("missing"):
        raise ValueError("资料卡模型为空")
    d = built["detail"]
    detail = {"skills": lambda x: '<div class="list">' + "".join(_skill_card(sk) for sk in x.get("items") or []) + "</div>",
              "append": lambda x: '<div class="list">' + "".join(_append_card(sk) for sk in x.get("items") or []) + "</div>",
              "class": lambda x: '<div class="list">' + "".join(_class_card(sk) for sk in x.get("items") or []) + "</div>",
              "np": _np_html}[d["kind"]](d)
    if d.get("missing"):
        detail = f'<div class="empty">{_html.escape(d["missing"])}</div>'
    stats_html = ""
    if built.get("mode") in STATS_MODES:
        stats_html = _stat_block(built["brief"])
    values = {
        "BRIEF": _brief_html(built["brief"], built.get("card_title") or "", stats_html),
        "SECTION_TITLE": _html.escape(built.get("title") or ""),
        "SET_LINE": _html.escape(built.get("set_line") or ""),
        "DETAIL": detail,
        "FOOT": FOOT,
    }
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in values.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"资料卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_png(built: dict, quality: str = "hd") -> bytes | None:
    if not built or built.get("missing") or not render.available():
        return None
    html = build_html(built)
    key = hashlib.sha1((html + "|" + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"detail_{key}.img"
    if path.is_file():
        return path.read_bytes()

    from ..card import fetch

    names: list[str] = []
    mapping: dict[str, str] = {}
    face_url = (built.get("brief") or {}).get("face_url")
    face_name = (built.get("brief") or {}).get("face_name")
    if face_url and face_name:
        mapping[str(face_name)] = face_url
    d = built.get("detail") or {}
    items = d.get("items") or []
    if d.get("kind") == "np":
        items = []
    for it in items:
        icon = str(it.get("icon") or "")
        if icon:
            names.append(icon)
    images = await asyncio.to_thread(fetch.extra_images, {}, names, 4) if names else {}
    if mapping:
        images.update(await asyncio.to_thread(fetch.remote_images, mapping, 4))
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images or None, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    if quality == "hd" and (_png_height(png) > 3600 or len(png) > 2 * 1024 * 1024):
        try:
            png = await render.render_png(html, TEMPLATE.parent, quality="std",
                                          extra_images=images or None, width=WIDTH,
                                          bleed=BLEED, margin=MARGIN)
        except Exception:
            pass
    try:
        path.write_bytes(png)
        for stale in folder.glob("detail_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

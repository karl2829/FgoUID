# -*- coding: utf-8 -*-
"""从者资料细分卡：只读公共 wiki 的从者卡模型，产出「身份头 + 单一维度详情」。

四条入口共用同一份模型：
- skills：当前套的 3 个持有技能
- np：当前套的 1 个宝具
- append：5 个追加技能
- class：全部职阶技能（数量不固定、无等级、无套数）

多套只出当前套，并给出「查第 N+1 套」的精确指令；不一次拼多张。
"""
from __future__ import annotations

import re
from pathlib import Path

from . import db
from .card import (apply_set, bond_terms, fgo_name_hint, np_variants,
                   skill_phase_blocks, skill_sets)

MODES = {
    "skills": "持有技能",
    "np": "宝具详情",
    "append": "追加技能",
    "class": "职阶技能",
}
ASSETS = Path(__file__).resolve().parent.parent / "assets"

CARD_TITLES = {
    "skills": "从者技能",
    "np": "从者宝具",
    "append": "从者追加技能",
    "class": "从者职阶技能",
}

MODE_CMD = {
    "skills": "fgo从者技能",
    "np": "fgo从者宝具",
    "append": "fgo从者追加技能",
    "class": "fgo从者职阶技能",
}

# 精确式前缀；「追加技能」必须排在「技能」前面
DETAIL_MODES = (("职阶技能", "class"), ("追加技能", "append"), ("宝具", "np"), ("技能", "skills"))
_DETAIL_NUM_RE = re.compile(
    r"^(?:\d{1,4}|(?:No\.?|#|图鉴)\s*\d{1,4})$", re.I)


def parse_query(text: str):
    """拆「从者技能/宝具/追加技能」的参数。

    返回 (mode, arg, set_no, ok)；不是资料指令返回 None。
    - `fgo从者技能2` / `fgo从者技能 2` / `fgo从者技能 No.2` → 编号
    - `fgo从者技能 蓝呆 2` → 名字 + 第 2 套
    - `fgo从者技能蓝呆` → 明确 invalid（无空格接名字不响应）
    """
    for token, mode in DETAIL_MODES:
        if not text.startswith(token):
            continue
        rest = text[len(token):]
        if not rest:
            return mode, "", 1, True
        if rest.startswith(" "):
            body = rest.strip()
            if not body:
                return mode, "", 1, True
            if _DETAIL_NUM_RE.match(body):
                return mode, body, 1, True
            m = re.search(r"\s(\d{1,2})$", body)
            if m:
                if mode == "class":
                    return mode, "", 1, False
                return mode, body[:m.start()].strip(), max(1, min(int(m.group(1)), 9)), True
            return mode, body, 1, True
        if _DETAIL_NUM_RE.match(rest):
            return mode, rest, 1, True
        return mode, "", 1, False
    return None


def _skill_total(model: dict) -> int:
    """只看技能维度的套数（不把多宝具算进来）。"""
    forms = model.get("forms") or []
    if len(forms) >= 2:
        return len(forms)
    blocks = skill_phase_blocks(model)
    sets = model.get("skill_modules") or skill_sets(model)
    return max(len(blocks), len(sets), 1)


def _np_total(model: dict) -> int:
    """只看宝具维度的套数（玛修等多形态按各形态宝具算）。"""
    forms = model.get("forms") or []
    if len(forms) >= 2 and any(f.get("np") for f in forms):
        return len(forms)
    return len(np_variants(model)) or 1


def _set_hint(model: dict, mode: str, idx: int, total: int) -> str:
    if total <= 1:
        return ""
    nxt = idx + 1 if idx < total else 1
    raw = fgo_name_hint(model)              # fgo从者 剑 5星 名字 / fgo名字
    cmd = MODE_CMD[mode]
    if raw.startswith("fgo从者 "):
        who = raw[len("fgo从者"):]
    else:
        who = " " + (raw[3:] if raw.startswith("fgo") else raw)
    return f"共 {total} 套　当前第 {idx} 套　查第 {nxt} 套：{cmd}{who} {nxt}"


def _brief(model: dict, sid: str, idx: int, total: int) -> dict:
    klass = str(model.get("class") or "").lower()
    no = str(model.get("no") or "").strip()
    if not no:
        try:
            no = f"{int(model.get('collection_no') or 0):03d}"
        except Exception:
            no = ""
    label = ""
    if total > 1:
        form = str(model.get("_form_label") or "").strip()
        if form.startswith("宝具") or form.startswith("第 "):
            form = ""
        label = f"{form}　{idx}/{total}".strip() if form else f"第 {idx}/{total} 套"
    return {
        "servant_id": str(sid),
        "name": str(model.get("name") or ""),
        "name_jp": str(model.get("name_jp") or ""),
        "class": klass,
        "class_cn": db.CLASS_CN.get(klass, klass),
        "class_icon": (f"cls_{klass}.png" if (ASSETS / f"cls_{klass}.png").is_file()
                       else "cls_13.png"),
        "camp": str(model.get("camp") or ""),
        "traits": [str(t) for t in (model.get("traits") or []) if str(t).strip()],
        "gender": str(model.get("gender") or ""),
        "collection_no": int(model.get("collection_no") or 0),
        "_bond_terms": sorted(bond_terms(str(sid))),
        "rarity": int(model.get("rarity") or 0),
        "atk": int(model.get("atk") or 0),
        "hp": int(model.get("hp") or 0),
        "level": str(model.get("level") or "90"),
        "no": no,
        "set_label": label,
        "region": str(model.get("_region") or "CN"),
        "face_name": f"face_{str(model.get('_region') or 'CN')}_{sid}.png",
        "face_url": f"https://static.atlasacademy.io/{str(model.get('_region') or 'CN')}/"
                    f"Faces/f_{sid}0.png",
        "translated": bool(model.get("translated")),
    }


def build(servant_id: str, mode: str, set_no: int = 1, region: str | None = None) -> dict:
    """构造资料卡模型；无卡片数据时返回 ``{"missing": True}``。"""
    if mode not in MODES:
        raise ValueError(f"未知资料模式：{mode}")
    model = db.load_card_model(str(servant_id), region)
    if not model:
        return {"missing": True, "mode": mode}

    model = dict(model)
    idx, total = 1, 1
    if mode == "skills":
        total = _skill_total(model)
        idx = max(1, min(int(set_no or 1), total))
        variant, _, _ = apply_set(model, idx)
    elif mode == "np":
        total = _np_total(model)
        idx = max(1, min(int(set_no or 1), total))
        variant, _, _ = apply_set(model, idx)
    elif mode == "class":
        variant = model
    else:
        variant = model

    brief = _brief(variant, servant_id, idx, total)
    if mode == "skills":
        items = list(variant.get("skills") or [])[:3]
        detail = {"kind": "skills", "items": items,
                  "missing": "" if items else "该从者暂无持有技能数据"}
    elif mode == "np":
        np = variant.get("np") or {}
        detail = {"kind": "np", "np": np,
                  "missing": "" if np.get("name") else "该从者暂无宝具数据"}
    elif mode == "class":
        items = list(model.get("class_skills") or [])
        msg = ""
        if not items:
            msg = "该从者没有职阶技能数据（NPC/未实装从者常见）"
        detail = {"kind": "class", "items": items, "missing": msg}
    else:
        items = list(model.get("append_skills") or [])
        msg = ""
        if not items:
            msg = "该从者没有追加技能数据（NPC/未实装从者常见）"
        elif len(items) < 5:
            msg = f"只找到 {len(items)} 个追加技能，缺的按「未知」处理"
        detail = {"kind": "append", "items": items, "missing": msg}

    brief["set_total"] = total
    brief["set_index"] = idx
    set_line = f"共 {total} 套技能"
    if total > 1:
        set_line += f"　·　当前第 {idx} 套"
    if mode == "append":
        set_line = ""
    elif mode == "class":
        set_line = f"共 {len(detail.get('items') or [])} 个" if not detail.get("missing") else ""

    return {
        "missing": False,
        "mode": mode,
        "title": MODES[mode],
        "card_title": CARD_TITLES[mode],
        "command": MODE_CMD[mode],
        "set_line": set_line,
        "brief": brief,
        "detail": detail,
        "index": idx,
        "total": total,
        "hint": _set_hint(model, mode, idx, total),
    }


def format_text(built: dict) -> str:
    """出图关闭/失败时的文字降级；内容与图片同源，不另编数字。"""
    if not built or built.get("missing"):
        return "没有找到这个从者的资料。"
    b = built["brief"]
    head = f"【{b['name']}】{b['class_cn']} {('★' + str(b['rarity'])) if b['rarity'] else ''} No.{b['no']}".rstrip()
    lines = [head]
    if b.get("translated"):
        lines.append("日服试译 · 非官方")
    if b.get("set_label"):
        lines.append(b["set_label"])
    d = built["detail"]
    if d.get("missing"):
        lines.append(d["missing"])
    if d["kind"] == "skills":
        for i, sk in enumerate(d.get("items") or [], 1):
            lines.append(f"{i}. {sk.get('name', '')}　{sk.get('rank', '')}　CD {sk.get('cd', '')}".rstrip())
            for e in sk.get("effects") or []:
                desc = str(e.get("desc") or "")
                if desc.strip() in ("", "-", "—", "---"):
                    continue
                lines.append("　· " + desc + ("：" + " / ".join(e.get("values") or []) if e.get("values") else ""))
    elif d["kind"] == "np":
        np = d.get("np") or {}
        lines.append(f"{np.get('name', '')}　{np.get('rank', '')}　{np.get('sub', '')}".rstrip())
        for e in np.get("effects") or []:
            desc = str(e.get("desc") or "")
            if desc.strip() in ("", "-", "—", "---"):
                continue
            lines.append("　· " + desc + ("：" + " / ".join(e.get("values") or []) if e.get("values") else ""))
    else:
        for i, sk in enumerate(d.get("items") or [], 1):
            lines.append(f"{i}. {sk.get('name', '')}")
            if sk.get("detail"):
                lines.append("　" + str(sk["detail"]))
            if sk.get("values"):
                lines.append("　Lv.1→10：" + " / ".join(sk["values"]))
    if built.get("hint"):
        lines.append(built["hint"])
    return "\n".join(lines)

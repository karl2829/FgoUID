# -*- coding: utf-8 -*-
"""从者羁绊户口：一个从者能吃多少张羁绊加成礼装。

「户口」= 命中的羁绊加成礼装数量。判定用礼装条件文本 + 从者特性集合：
特性字段 + 阵营（秩序/善…）+ 性别 + 职阶中文名。
例：梣（术阶·秩序·善·女性）→ 秩序女 + 秩序善 + 术阶 = 3 户口。
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent

CLASS_CN = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "avenger": "复仇者",
    "alterego": "他人格", "mooncancer": "月之癌", "foreigner": "降临者",
    "pretender": "伪装者", "beast": "兽", "beastii": "兽", "beastiiir": "兽",
    "beastiiil": "兽", "beastiv": "兽", "beasth": "兽", "grandcaster": "魔术师",
    "unknown": "未定",
}
# 用户习惯的叫法 → 内部职阶键
CLASS_ALIAS = {
    "剑": "saber", "弓": "archer", "枪": "lancer", "骑": "rider",
    "术": "caster", "杀": "assassin", "狂": "berserker",
    "剑阶": "saber", "弓阶": "archer", "枪阶": "lancer", "骑阶": "rider",
    "术阶": "caster", "杀阶": "assassin", "狂阶": "berserker",
    "剑士": "saber", "弓兵": "archer", "枪兵": "lancer", "骑兵": "rider",
    "魔术师": "caster", "暗杀者": "assassin", "狂战士": "berserker",
    "盾兵": "shielder", "裁定者": "ruler", "复仇者": "avenger",
    "他人格": "alterego", "月之癌": "mooncancer", "降临者": "foreigner",
    "伪装者": "pretender", "额外": "extra", "extra": "extra",
    "saber": "saber", "archer": "archer", "lancer": "lancer", "rider": "rider",
    "caster": "caster", "assassin": "assassin", "berserker": "berserker",
}
EXTRA_CLS = {"ruler", "avenger", "alterego", "mooncancer", "foreigner",
             "pretender", "beast", "shielder"}

ALIGN_WORDS = {"秩序", "混沌", "中立", "善", "恶", "中庸", "夏", "狂"}
_cache: dict = {"at": 0.0, "data": None}
TTL = 600


def _traits_set(row) -> set[str]:
    out: set[str] = set()
    for part in str(row["traits"] or "").split("、"):
        if part.strip():
            out.add(part.strip())
    for part in str(row["alignment"] or "").replace("・", "·").split("·"):
        if part.strip():
            out.add(part.strip())
    g = str(row["gender"] or "").strip()
    if g:
        out.add(g)
    camp = str(row["camp"] or "").strip()
    if camp:
        out.add(camp)
        out.add(f"{camp}属性")
    cn = CLASS_CN.get(str(row["servant_class"] or "").lower())
    if cn:
        out.add(cn)
    return out


def build(force: bool = False) -> list[dict]:
    """全量算一遍并缓存：每个从者命中的羁绊加成礼装。"""
    if not force and _cache["data"] is not None and time.time() - _cache["at"] < TTL:
        return _cache["data"]
    from .db import _conn

    con = _conn()
    try:
        ces = [dict(r) for r in con.execute(
            "SELECT ce_no, ce_id, name, cond, server FROM bond_bonus"
            " ORDER BY CAST(ce_no AS INTEGER)")]
        svts = [dict(r) for r in con.execute(
            "SELECT id, name, servant_class, rarity, traits, alignment, gender, gacha, camp"
            " FROM servants WHERE region='CN'"
            "   AND gacha NOT IN ('enemyCollectionDetail', '不可获得')")]
        asc: dict[int, dict[int, str]] = {}
        try:
            for a in con.execute("SELECT svt_id, asc, traits FROM svt_ascension"):
                asc.setdefault(int(a[0]), {})[int(a[1])] = str(a[2] or "")
        except Exception:
            asc = {}
        # wiki 人工名单：兽科/灵衣这类条件光看 traits 判不出来，名单是权威来源
        listed_by_svt: dict[int, set[str]] = {}
        try:
            for r in con.execute("SELECT svt_id, ce_no FROM bond_bonus_svt"):
                listed_by_svt.setdefault(int(r[0]), set()).add(str(r[1]))
        except Exception:
            listed_by_svt = {}
    finally:
        con.close()

    from .db import asc_label, cond_matches

    parsed = [ce for ce in ces if re.search(r"〔[^〕]+〕", str(ce.get("cond") or ""))]

    out = []
    for s in svts:
        listed = listed_by_svt.get(int(s["id"]), set())
        base_ts = _traits_set(s)          # 基础灵基特性（不含各档灵基）
        ts = set(base_ts)
        # 每档灵基 = 基础 + 该档追加（按官方 3 档归并：0→1，1/2→2，3/4→3）
        stage_ts: dict[int, set[str]] = {}
        for a_i, blob in (asc.get(int(s["id"])) or {}).items():
            st = {p.strip() for p in blob.split("、") if p.strip()}
            ts |= st
            # 基础灵基的阵营词（善/恶/中庸…）不能带进其它灵基，否则每档都会命中
            core_no_align = base_ts - ALIGN_WORDS
            stage_ts.setdefault(asc_label(a_i), set()).update(core_no_align | st)
        if not ts:
            continue
        # 逐档灵基分别算「这一档能吃到哪几张礼装」，取吃得最多的一档作为该从者的户口
        # （一个从者同一时间只能处于一种灵基，善与恶不能叠加）
        if stage_ts:
            per_stage: dict[int, list[dict]] = {}
            for lab, st in sorted(stage_ts.items()):
                got = []
                for ce in parsed:
                    cond = str(ce.get("cond") or "")
                    if (str(ce["ce_no"]) in listed
                            or cond_matches(cond, st, str(s["name"] or ""))):
                        got.append({"ce_no": str(ce["ce_no"]),
                                    "ce_id": str(ce.get("ce_id") or ""),
                                    "name": ce["name"], "cond": cond,
                                    "server": ce.get("server") or ""})
                per_stage[lab] = got
            best_lab = max(per_stage, key=lambda k: (len(per_stage[k]), -k))
            hit = per_stage[best_lab]
            best_set = {c["ce_no"] for c in hit}
            same = [lab for lab, got in per_stage.items()
                    if {c["ce_no"] for c in got} == best_set]
            need_asc = set() if len(same) == len(per_stage) else {best_lab}
        else:
            hit = []
            for ce in parsed:
                if (str(ce["ce_no"]) in listed
                        or cond_matches(str(ce.get("cond") or ""), ts,
                                        str(s["name"] or ""))):
                    hit.append({"ce_no": str(ce["ce_no"]),
                                "ce_id": str(ce.get("ce_id") or ""),
                                "name": ce["name"], "cond": str(ce.get("cond") or ""),
                                "server": ce.get("server") or ""})
            need_asc = set()
        out.append({
            "svt_id": int(s["id"]), "name": s["name"], "cls": str(s["servant_class"] or "").lower(),
            "cls_cn": CLASS_CN.get(str(s["servant_class"] or "").lower(), ""),
            "rarity": int(s["rarity"] or 0),
            "count": len(hit), "ces": hit,
            "asc": ("灵基" + "·".join(str(a) for a in sorted(need_asc))) if need_asc else "",
        })
    out.sort(key=lambda x: (-x["count"], -x["rarity"], x["name"]))
    _cache.update({"at": time.time(), "data": out})
    return out


def parse_class(arg: str) -> str:
    """把「术阶 / 魔术师 / caster」统一成内部职阶键；认不出返回空。"""
    t = (arg or "").strip()
    if not t:
        return ""
    return CLASS_ALIAS.get(t, CLASS_ALIAS.get(t.replace("阶", ""), ""))


def rank_grouped(cls_key: str = "", top: int = 0) -> dict:
    """按「命中的礼装组合」分组：同一组从者共用一组羁绊礼装。"""
    rows = build()
    if cls_key == "extra":
        rows = [r for r in rows if r["cls"] in EXTRA_CLS]
    elif cls_key:
        rows = [r for r in rows if r["cls"] == cls_key]

    groups: dict[tuple, dict] = {}
    for r in rows:
        key = tuple(sorted(str(c.get("ce_id") or c["ce_no"]) for c in r["ces"]))
        g = groups.get(key)
        if g is None:
            g = groups[key] = {"count": r["count"], "ces": r["ces"], "svts": []}
        g["svts"].append({"svt_id": r["svt_id"], "name": r["name"],
                          "rarity": r["rarity"], "cls_cn": r["cls_cn"],
                          "asc": r.get("asc", "")})
    out = sorted(groups.values(), key=lambda g: (-g["count"], -len(g["svts"])))
    for g in out:
        g["svts"].sort(key=lambda x: (-x["rarity"], x["name"]))
    total_groups = len(out)
    total_svts = len(rows)
    if top:
        out = out[:top]
    return {"groups": out, "total_groups": total_groups, "total_svts": total_svts,
            "top": top, "cls": cls_key,
            "cls_cn": CLASS_CN.get(cls_key, "") if cls_key else ""}


def rank(cls_key: str = "", top: int = 0) -> dict:
    rows = build()
    if cls_key == "extra":
        rows = [r for r in rows if r["cls"] in EXTRA_CLS]
    elif cls_key:
        rows = [r for r in rows if r["cls"] == cls_key]
    total = len(rows)
    if top:
        rows = rows[:top]
    return {"entries": rows, "total": total, "top": top,
            "cls": cls_key, "cls_cn": CLASS_CN.get(cls_key, "") if cls_key else ""}

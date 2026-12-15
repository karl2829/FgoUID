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
    "unknown": "未定", "ex1": "额外Ⅰ", "ex2": "额外Ⅱ",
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
    "尺": "ruler", "尺阶": "ruler",
    "盾": "shielder", "盾阶": "shielder",
    "月癌": "mooncancer", "月癌阶": "mooncancer",
    "复仇": "avenger", "复仇阶": "avenger",
    "丑": "alterego", "丑阶": "alterego",
    "外星人": "foreigner", "外星人阶": "foreigner",
    "伪": "pretender", "伪阶": "pretender",
    "兽": "beast", "兽阶": "beast",
    "ex1": "ex1", "EX1": "ex1",
    "ex2": "ex2", "EX2": "ex2",
    "saber": "saber", "archer": "archer", "lancer": "lancer", "rider": "rider",
    "caster": "caster", "assassin": "assassin", "berserker": "berserker",
}
BEAST_CLS = {"beast", "beasteresh", "beastii", "beastiiir", "beastiiil",
             "beastiv", "beasth", "beastvii", "beastviis"}
EX1_CLS = {"shielder", "ruler", "avenger", "mooncancer"}
EX2_CLS = {"alterego", "foreigner", "pretender"} | BEAST_CLS
GROUP_CLS = {"beast": BEAST_CLS, "ex1": EX1_CLS, "ex2": EX2_CLS}
DEFAULT_TOP = 15
_REMOVED = {"额外", "extra", "ex", "EX"}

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
    """全量算一遍并缓存：每个从者能吃到的羁绊加成礼装。

    多灵基从者按「每档灵基各算一遍，再取并集」：
      * count = 所有灵基命中过的礼装并集（灵基1 是秩序·善、灵基3 是秩序·夏时，两边都算）
      * combos = 不同的礼装组合；灵基之间组合不一样时都列出来（灵基1 一套、灵基2·3 另一套）
    日服已实装、国服还没上的从者一起算（jp 标记，卡片上挂「日」）。
    """
    if not force and _cache["data"] is not None and time.time() - _cache["at"] < TTL:
        return _cache["data"]
    from .db import _conn

    con = _conn()
    try:
        ces = [dict(r) for r in con.execute(
            "SELECT ce_no, ce_id, name, cond, server FROM bond_bonus"
            " ORDER BY CAST(ce_no AS INTEGER)")]
        svts = [dict(r) for r in con.execute(
            "SELECT id, name_cn AS name, servant_class, rarity, traits, alignment, gender, gacha,"
            "       camp, 'CN' AS region"
            " FROM servant_entities WHERE cn_released=1"
            "   AND gacha NOT IN ('enemyCollectionDetail', '不可获得')"
            " UNION ALL "
            " SELECT id, name_jp AS name, servant_class, rarity, traits, alignment, gender, gacha,"
            "        camp, 'JP' AS region"
            " FROM servant_entities WHERE cn_released=0"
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

    def _ent(ce: dict) -> dict:
        return {"ce_no": str(ce["ce_no"]), "ce_id": str(ce.get("ce_id") or ""),
                "name": ce["name"], "cond": str(ce.get("cond") or ""),
                "server": ce.get("server") or ""}

    out = []
    for s in svts:
        listed = listed_by_svt.get(int(s["id"]), set())
        name = str(s["name"] or "")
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
        # 逐档灵基各算一遍
        if stage_ts:
            stage_hits = {lab: [_ent(ce) for ce in parsed
                                if cond_matches(str(ce.get("cond") or ""), st, name)]
                          for lab, st in sorted(stage_ts.items())}
        else:
            stage_hits = {0: [_ent(ce) for ce in parsed
                              if cond_matches(str(ce.get("cond") or ""), ts, name)]}
        matched_any = {c["ce_no"] for got in stage_hits.values() for c in got}
        # 名单兜底：所有灵基都判不出来的礼装（兽科从者 / 拥有灵衣 / 点名）
        fallback = [_ent(ce) for ce in parsed
                    if str(ce["ce_no"]) in listed and str(ce["ce_no"]) not in matched_any]
        if fallback:
            for lab in stage_hits:
                stage_hits[lab].extend(fallback)

        # 并集（户口数）与不同的组合（每个灵基一套）
        union: dict[str, dict] = {}
        for got in stage_hits.values():
            for c in got:
                union[c["ce_no"]] = c
        all_labs = sorted(stage_hits)
        combos: dict[frozenset, dict] = {}
        for lab, got in stage_hits.items():
            key = frozenset(c["ce_no"] for c in got)
            cb = combos.setdefault(key, {"ces": got, "stages": []})
            cb["stages"].append(lab)
        combo_list = []
        for cb in combos.values():
            stages = sorted(cb["stages"])
            label = "" if stages == all_labs else "灵基" + "·".join(str(x) for x in stages)
            combo_list.append({"ces": cb["ces"], "stages": stages,
                               "stage_label": label, "count": len(cb["ces"])})
        combo_list.sort(key=lambda c: (-c["count"], c["stages"]))

        out.append({
            "svt_id": int(s["id"]), "name": s["name"],
            "cls": str(s["servant_class"] or "").lower(),
            "cls_cn": CLASS_CN.get(str(s["servant_class"] or "").lower(), ""),
            "rarity": int(s["rarity"] or 0),
            "jp": str(s.get("region") or "CN") == "JP",
            "count": len(union), "ces": list(union.values()),
            "combos": combo_list,
        })
    out.sort(key=lambda x: (-x["count"], -x["rarity"], x["name"]))
    _cache.update({"at": time.time(), "data": out})
    return out


def parse_class(arg: str) -> str:
    """把职阶/分组别名统一成内部键；认不出返回空。"""
    t = (arg or "").strip()
    if not t:
        return ""
    t = t.replace("（", "(").replace("）", ")")
    if t in ("外星人(降临者)", "降临者(外星人)"):
        return "foreigner"
    return CLASS_ALIAS.get(t, CLASS_ALIAS.get(t.replace("阶", ""), ""))


def parse_query(arg: str) -> tuple[str, int | None, int, str]:
    """解析户口查询参数，返回 (职阶/分组, 户口数, top, 错误)。

    - 空 → 默认展示前 DEFAULT_TOP 组；
    - `5` → 筛 5 户口；
    - `术 5` → 术阶 + 5 户口；
    - `尺/盾/月癌/复仇/丑/外星人/伪/兽`、`ex1/ex2` → 对应职阶/分组；
    - `额外` / `extra` / `ex` 已移除，返回错误。
    """
    text = (arg or "").strip()
    if not text:
        return "", None, DEFAULT_TOP, ""
    cls_key = ""
    count: int | None = None
    for token in text.split():
        low = token.lower()
        if token in _REMOVED or low == "extra":
            return "", None, 0, ("`额外` / `extra` / `ex` 已移除；"
                                 "请用 ex1（盾/尺/复仇/月癌）或 ex2（丑/外星人/伪/兽）")
        if token.isdigit():
            if count is not None:
                return "", None, 0, "户口数量只能写一个，例如：fgo羁绊户口 术 5"
            count = int(token)
            continue
        c = parse_class(token) or parse_class(low)
        if not c:
            return "", None, 0, (
                f"认不出「{token}」。支持：剑/弓/枪/骑/术/杀/狂；"
                "尺/盾/月癌/复仇/丑/外星人(降临者)/伪/兽；ex1/ex2；或户口数量（如 5）")
        if cls_key:
            return "", None, 0, "职阶/分组只能写一个，例如：fgo羁绊户口 术 5"
        cls_key = c
    top = DEFAULT_TOP if not cls_key and count is None else 0
    return cls_key, count, top, ""


def rank_grouped(cls_key: str = "", top: int = 0,
                 count: int | None = None) -> dict:
    """按「命中的礼装组合」分组：同一组从者共用一组羁绊礼装。"""
    rows = build()
    classes = GROUP_CLS.get(cls_key)
    if classes:
        rows = [r for r in rows if r["cls"] in classes]
    elif cls_key:
        rows = [r for r in rows if r["cls"] == cls_key]

    groups: dict[tuple, dict] = {}
    for r in rows:
        # 一个从者可能有几套「灵基组合」，每套都单独成组展示
        combos = r.get("combos") or [{"ces": r["ces"], "stage_label": ""}]
        for cb in combos:
            key = tuple(sorted(str(c.get("ce_id") or c["ce_no"]) for c in cb["ces"]))
            g = groups.get(key)
            if g is None:
                g = groups[key] = {"count": cb.get("count", r["count"]),
                                   "ces": cb["ces"], "svts": []}
            g["svts"].append({"svt_id": r["svt_id"], "name": r["name"],
                              "rarity": r["rarity"], "cls_cn": r["cls_cn"],
                              "jp": r.get("jp", False),
                              "asc": cb.get("stage_label", "")})
    out = sorted(groups.values(), key=lambda g: (-g["count"], -len(g["svts"])))
    for g in out:
        g["svts"].sort(key=lambda x: (-x["rarity"], x["name"]))
    if count is not None:
        out = [g for g in out if g["count"] == count]
        total_svts = len({s["svt_id"] for g in out for s in g["svts"]})
        jp_total = len({s["svt_id"] for g in out for s in g["svts"] if s.get("jp")})
    else:
        total_svts = len(rows)
        jp_total = len([r for r in rows if r.get("jp")])
    total_groups = len(out)
    if top:
        out = out[:top]
    return {"groups": out, "total_groups": total_groups, "total_svts": total_svts,
            "jp_total": jp_total, "top": top, "cls": cls_key, "count": count,
            "cls_cn": CLASS_CN.get(cls_key, "") if cls_key else ""}


def rank(cls_key: str = "", top: int = 0) -> dict:
    rows = build()
    classes = GROUP_CLS.get(cls_key)
    if classes:
        rows = [r for r in rows if r["cls"] in classes]
    elif cls_key:
        rows = [r for r in rows if r["cls"] == cls_key]
    total = len(rows)
    if top:
        rows = rows[:top]
    return {"entries": rows, "total": total, "top": top,
            "cls": cls_key, "cls_cn": CLASS_CN.get(cls_key, "") if cls_key else ""}

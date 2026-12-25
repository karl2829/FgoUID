# -*- coding: utf-8 -*-
"""从者羁绊户口：一个从者能吃多少张羁绊加成礼装。

「户口」= 命中的羁绊加成礼装数量。按战斗形象逐形态判定：
每个形态使用自己的特性/属性/阵营（含灵衣追加和属性覆盖）。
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
SERVANT_DOWN_LIMIT = 5
MATCH_LABELS = {"exact": "完全一致", "full": "完全匹配", "half": "半匹配"}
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
    """全量算一遍并缓存：每个从者按「战斗形象」逐形态匹配羁绊加成礼装。

    - 形态 = 第1/2/3阶段 + 各灵衣 + Mooncell 特殊形态（如 Jekyll/Hyde）
    - 每个形态独立匹配条件，不跨形态合并 traits
    - count = 所有形态命中礼装的并集（只用于排序/筛选视图）
    - combos = 相同礼装组合的形态合并；只在部分形态命中该组合时带 form_label
      （全形态同一组合不显示角标）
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
        form_rows: dict[int, list[dict]] = {}
        for a in con.execute(
                "SELECT svt_id, label, traits FROM svt_forms ORDER BY svt_id, ord"):
            form_rows.setdefault(int(a[0]), []).append({
                "label": str(a[1] or ""),
                "traits_set": {p.strip() for p in str(a[2] or "").split("、")
                               if p.strip()}})
    finally:
        con.close()

    from .db import cond_matches

    parsed = [ce for ce in ces if re.search(r"〔[^〕]+〕", str(ce.get("cond") or ""))]

    def _ent(ce: dict) -> dict:
        return {"ce_no": str(ce["ce_no"]), "ce_id": str(ce.get("ce_id") or ""),
                "name": ce["name"], "cond": str(ce.get("cond") or ""),
                "server": ce.get("server") or ""}

    out = []
    for s in svts:
        forms = form_rows.get(int(s["id"])) or []
        if not forms:
            continue
        name = str(s["name"] or "")
        form_hits: list[tuple[dict, list[dict]]] = []
        for f in forms:
            got = [_ent(ce) for ce in parsed
                   if cond_matches(str(ce.get("cond") or ""), f["traits_set"], name)]
            form_hits.append((f, got))

        union: dict[str, dict] = {}
        for _, got in form_hits:
            for c in got:
                union[c["ce_no"]] = c

        combos: dict[frozenset, dict] = {}
        for f, got in form_hits:
            key = frozenset(c["ce_no"] for c in got)
            cb = combos.setdefault(key, {"ces": got, "forms": []})
            cb["forms"].append(f)
        combo_list = []
        partial = len(combos) > 1
        for cb in combos.values():
            labels = [str(f.get("label") or "") for f in cb["forms"]]
            form_label = "、".join(labels) if partial else ""
            combo_list.append({"ces": cb["ces"], "forms": cb["forms"],
                               "form_label": form_label, "count": len(cb["ces"])})
        combo_list.sort(key=lambda c: (-c["count"], [f.get("label") for f in c["forms"]]))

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


def _combo_key(ces) -> tuple[str, ...]:
    return tuple(sorted(str(c.get("ce_id") or c["ce_no"]) for c in (ces or [])))


def _svt_entry(r: dict, cb: dict) -> dict:
    return {"svt_id": r["svt_id"], "name": r["name"],
            "rarity": r["rarity"], "cls_cn": r["cls_cn"],
            "jp": r.get("jp", False),
            "form_label": cb.get("form_label", ""),
            "form_labels": [str(f.get("label") or "")
                            for f in cb.get("forms") or []]
            if cb.get("form_label") else []}


def _collect_groups(rows: list[dict]) -> dict[tuple, dict]:
    """全库按礼装集合聚合：key = 排序后的 ce_id/ce_no。"""
    groups: dict[tuple, dict] = {}
    for r in rows:
        # 一个从者可能有几套「灵基组合」，每套都单独成组展示
        combos = r.get("combos") or [{"ces": r["ces"], "form_label": ""}]
        for cb in combos:
            key = _combo_key(cb.get("ces") or [])
            g = groups.get(key)
            if g is None:
                g = groups[key] = {"count": cb.get("count", r["count"]),
                                   "ces": cb.get("ces") or [], "svts": []}
            g["svts"].append(_svt_entry(r, cb))
    return groups


def _sort_groups(groups) -> list[dict]:
    out = sorted(groups, key=lambda g: (-g["count"], -len(g["svts"])))
    for g in out:
        g["svts"].sort(key=lambda x: (-x["rarity"], x["name"]))
    return out


def rank_grouped(cls_key: str = "", top: int = 0,
                 count: int | None = None) -> dict:
    """按「命中的礼装组合」分组：同一组从者共用一组羁绊礼装。"""
    rows = build()
    classes = GROUP_CLS.get(cls_key)
    if classes:
        rows = [r for r in rows if r["cls"] in classes]
    elif cls_key:
        rows = [r for r in rows if r["cls"] == cls_key]

    out = _sort_groups(_collect_groups(rows).values())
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


def _match_group(g: dict, match: str) -> dict:
    return {"count": g["count"], "ces": g["ces"], "svts": g["svts"],
            "match": match, "match_label": MATCH_LABELS.get(match, "")}


def resolve_servant(arg: str) -> list[dict]:
    """从者名/别名 → 候选（不走图鉴编号，避免和户口数字冲突）。"""
    from .db import find_servants

    return find_servants(arg, allow_cno=False)


def servant_model(svt_id: int, down_limit: int = SERVANT_DOWN_LIMIT) -> dict:
    """按从者反查户口：目标每个户口组合各出一段，拓展更高/更低户口组合。

    - 完全一致：礼装集合与目标相同；
    - 完全匹配：严格包含目标组合的所有更高户口组合；
    - 半匹配：目标组合的非空真子集，合计最多 ``down_limit`` 行（优先多户口）。
    """
    rows = build()
    target = next((r for r in rows if int(r["svt_id"]) == int(svt_id)), None)
    if target is None:
        return {"mode": "servant", "svt": {}, "combos": [],
                "full_groups": 0, "half_groups": 0, "half_total": 0,
                "jp_total": 0, "down_limit": down_limit}
    by_key = _collect_groups(rows)
    all_groups = list(by_key.items())
    target_combos = []
    seen = set()
    for cb in target.get("combos") or []:
        key = _combo_key(cb.get("ces") or [])
        if not key or key in seen:
            continue
        seen.add(key)
        target_combos.append((key, cb))

    out = []
    jp_ids = set()
    for key, cb in target_combos:
        tset = frozenset(key)
        exact_base = by_key.get(key) or {
            "count": len(key), "ces": cb.get("ces") or [], "svts": []}
        exact = _match_group(exact_base, "exact")
        supers = [g for k, g in all_groups
                  if k and frozenset(k) > tset]
        subs = [g for k, g in all_groups
                if k and frozenset(k) < tset]
        supers.sort(key=lambda g: (-g["count"], -len(g["svts"]), _combo_key(g["ces"])))
        subs.sort(key=lambda g: (-g["count"], -len(g["svts"]), _combo_key(g["ces"])))
        half_total = len(subs)
        if down_limit > 0:
            subs = subs[:down_limit]
        full = [exact] + [_match_group(g, "full") for g in supers]
        half = [_match_group(g, "half") for g in subs]
        match_groups = full + half
        match_groups.sort(key=lambda g: (-g["count"], -len(g["svts"]),
                                         _combo_key(g["ces"])))
        for g in match_groups:
            for s in g["svts"]:
                if s.get("jp"):
                    jp_ids.add(s["svt_id"])
        target_ces = exact_base.get("ces") or []
        out.append({
            "target": {"count": len(key), "ces": target_ces,
                       "form_label": cb.get("form_label") or ""},
            "groups": match_groups,
            "exact": exact,
            "full_groups": len(full),
            "half_groups": len(half),
            "half_total": half_total,
        })

    return {
        "mode": "servant",
        "svt": {"svt_id": target["svt_id"], "name": target["name"],
                "cls": target["cls"], "cls_cn": target["cls_cn"],
                "rarity": target["rarity"], "jp": target.get("jp", False)},
        "combos": out,
        "full_groups": sum(c["full_groups"] for c in out),
        "half_groups": sum(c["half_groups"] for c in out),
        "half_total": sum(c["half_total"] for c in out),
        "jp_total": len(jp_ids),
        "down_limit": down_limit,
    }


def servant_text(model: dict) -> str:
    svt = model.get("svt") or {}
    name = svt.get("name") or "从者"
    combos = model.get("combos") or []
    if not combos:
        return f"「{name}」没有命中任何羁绊加成礼装（0 户口）。"
    lines = [f"【羁绊户口】{name}（{len(combos)} 种户口组合）"]
    for i, sec in enumerate(combos):
        tgt = sec.get("target") or {}
        ces = "、".join(c["name"] for c in tgt.get("ces") or [])
        if len(combos) > 1:
            lines.append(
                f"── 组合 {i + 1}/{len(combos)}：{tgt.get('count', 0)} 户口（{ces}）")
        else:
            lines.append(f"{tgt.get('count', 0)} 户口：{ces}")
        extra = ""
        if sec.get("half_total", sec.get("half_groups", 0)) > sec.get("half_groups", 0):
            extra = f"（仅列前 {sec.get('half_groups', 0)} / 共 {sec.get('half_total')} 组）"
        lines.append(
            f"完全匹配 {sec.get('full_groups', 0)} 组 / 半匹配 {sec.get('half_groups', 0)} 组{extra}")
        for g in sec.get("groups") or []:
            ce_txt = "、".join(c["name"] for c in g.get("ces") or [])
            who = "、".join(
                s["name"] + (f"（{s['form_label']}）" if s.get("form_label") else "")
                + ("（日服）" if s.get("jp") else "")
                for s in (g.get("svts") or [])[:8])
            mark = f"【{g.get('match_label')}】" if g.get("match_label") else ""
            lines.append(
                f"{mark}{g['count']} 户口　{ce_txt}\n　　{len(g.get('svts') or [])} 位：{who}")
    return "\n".join(lines)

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

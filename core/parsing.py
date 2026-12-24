# -*- coding: utf-8 -*-
"""指令参数解析（纯函数，不依赖 gsuid_core，方便单元测试）。

从 ``__init__.py`` 抽出来的：那里一 import 就要 gsuid_core，测试没法直接调。
"""
from __future__ import annotations

import re

from .db import CLASS_TOKENS, bond_bonus_list, bond_bonus_one
from . import search as searcher

BOND_CLS = {
    "剑": "剑士", "剑士": "剑士", "saber": "剑士",
    "弓": "弓兵", "弓兵": "弓兵", "archer": "弓兵",
    "枪": "枪兵", "槍": "枪兵", "枪兵": "枪兵", "lancer": "枪兵",
    "骑": "骑兵", "騎": "骑兵", "骑兵": "骑兵", "rider": "骑兵",
    "术": "魔术师", "術": "魔术师", "魔术师": "魔术师", "caster": "魔术师",
    "杀": "暗杀者", "殺": "暗杀者", "暗杀者": "暗杀者", "assassin": "暗杀者",
    "狂": "狂战士", "狂战士": "狂战士", "berserker": "狂战士",
    # 职阶标签与 bond_bonus_svt.cls / servant_entities 的数据库口径一致
    "裁": "裁定者", "尺": "裁定者", "裁定者": "裁定者", "ruler": "裁定者",
    "仇": "复仇者", "复仇": "复仇者", "复仇者": "复仇者", "avenger": "复仇者",
    "月": "月之癌", "月癌": "月之癌", "月之癌": "月之癌", "mooncancer": "月之癌",
    "降": "降临者", "外星人": "降临者", "降临者": "降临者", "foreigner": "降临者",
    "伪": "伪装者", "偽": "伪装者", "伪装": "伪装者", "伪装者": "伪装者", "pretender": "伪装者",
    "盾": "盾兵", "盾兵": "盾兵", "shielder": "盾兵",
    "ae": "他人格", "丑": "他人格", "他人格": "他人格", "alterego": "他人格",
    "兽": "兽", "beast": "兽",
}


# 与 bond_bonus_svt.cls 的中文职阶标签一致（不能写英文 canonical：
# 否则筛选条件拼出来的英文值在 DB 里匹配不到任何行）
NORMAL7 = ("剑士", "弓兵", "枪兵", "骑兵", "魔术师", "暗杀者", "狂战士")
EX1 = ("盾兵", "裁定者", "复仇者", "月之癌")
EX2 = ("他人格", "降临者", "伪装者", "兽")
BOND_GROUPS = {
    "ex": EX1 + EX2,        # 全部特殊职阶
    "ex1": EX1,
    "ex2": EX2,
    "常规": NORMAL7, "七骑": NORMAL7, "7骑": NORMAL7,
}

# ---- 特性/特攻列表的职阶筛选（与冠位 EX1/EX2 规则一致）----
# EX1 = 盾兵+裁定者+复仇者+MoonCancer；EX2 = Alterego+Pretender+Foreigner+Beast*
MAX_SERVANTS = 100
FILTER_HINT = (
    "常规七骑 / 剑 / 弓 / 枪 / 骑 / 术 / 杀 / 狂 / "
    "ex / ex1 / ex2 / 盾 / 仇 / 尺 / 月癌 / 丑 / 伪 / 外 / 兽"
)
_FILTER_NORMAL7 = {"saber", "archer", "lancer", "rider", "caster", "assassin", "berserker"}
_FILTER_EX1 = {"shielder", "ruler", "avenger", "mooncancer"}
_FILTER_EX2_BASE = {"alterego", "pretender", "foreigner"}
_CLASS_FILTER_ALIASES: dict[str, str] = {
    tok.lower(): cid.lower() for tok, cid in CLASS_TOKENS
}
_CLASS_FILTER_ALIASES.update({
    "ae": "alterego", "月癌": "mooncancer", "月癌阶": "mooncancer",
    "丑阶": "alterego", "伪阶": "pretender", "外星人": "foreigner",
    "外星人阶": "foreigner", "复仇": "avenger", "复仇阶": "avenger",
    "尺阶": "ruler", "盾阶": "shielder", "兽阶": "beast",
    "常规七骑": "normal7", "常规": "normal7", "七骑": "normal7",
    "7骑": "normal7", "ex": "ex", "ex1": "ex1", "ex2": "ex2",
    "extra": "ex", "额外": "ex",
})
_CLASS_FILTER_LABELS = {
    "normal7": "常规七骑", "ex": "EX", "ex1": "EX1", "ex2": "EX2",
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "avenger": "复仇者",
    "mooncancer": "MoonCancer", "alterego": "Alterego", "foreigner": "降临者",
    "pretender": "Pretender", "beast": "兽",
}


def parse_class_filter(token: str) -> str | None:
    """把职阶/分组别名统一成内部筛选键；认不出返回 None。

    认：常规七骑/七骑/常规；剑/弓/枪/骑/术/杀/狂及全称、英文、日文；
    盾/仇/尺/月癌/丑/伪/外/兽；ex / ex1 / ex2（EX1=盾仇尺月癌，EX2=丑伪外兽）。
    """
    t = (token or "").strip()
    if not t:
        return None
    return _CLASS_FILTER_ALIASES.get(t.lower())


def class_filter_label(key: str) -> str:
    return _CLASS_FILTER_LABELS.get(key or "", key or "")


def class_filter_matches(cls: str, key: str | None) -> bool:
    """从者的合同 class 键是否命中筛选键。"""
    if not key:
        return True
    low = str(cls or "").lower()
    if key == "normal7":
        return low in _FILTER_NORMAL7
    if key == "ex1":
        return low in _FILTER_EX1
    if key == "ex2":
        return low in _FILTER_EX2_BASE or low.startswith("beast")
    if key == "ex":
        return (low in _FILTER_EX1 or low in _FILTER_EX2_BASE
                or low.startswith("beast"))
    if key == "beast":
        return low.startswith("beast")
    return low == key


def split_class_filter(text: str) -> tuple[str, str | None, str | None]:
    """拆末尾的职阶筛选词：'兽科从者 常规七骑' → ('兽科从者','normal7','常规七骑')。"""
    t = (text or "").strip()
    if not t:
        return "", None, None
    parts = t.rsplit(None, 1)
    if len(parts) == 2:
        key = parse_class_filter(parts[1])
        if key:
            return parts[0].strip(), key, class_filter_label(key)
    return t, None, None


def select_servants(servants, cls_key: str | None = None,
                    limit: int = MAX_SERVANTS) -> dict:
    """筛选 + 排序 + 截断；返回模型（servants 为展示行）。"""
    rows = [s for s in (servants or []) if isinstance(s, dict)]
    total = len(rows)
    if cls_key:
        rows = [s for s in rows if class_filter_matches(s.get("class"), cls_key)]

    def _key(s):
        rank = s.get("class_rank")
        cno = s.get("collection_no")
        try:
            r = int(rank) if rank is not None else 999
        except Exception:
            r = 999
        try:
            c = int(cno) if cno is not None else 999999
        except Exception:
            c = 999999
        return (r, c, str(s.get("name") or ""))

    rows.sort(key=_key)
    matched = len(rows)
    if limit and limit > 0:
        shown = rows[:limit]
    else:
        shown = rows
    return {
        "servants": shown, "total": total, "matched": matched,
        "shown": len(shown), "truncated": matched > len(shown),
        "hidden": max(0, matched - len(shown)),
        "cls_key": cls_key or "",
        "cls_label": class_filter_label(cls_key) if cls_key else "",
    }


def bond_ce_lookup(word: str, scope: str = ""):
    """礼装名 → 羁绊加成礼装；直接查不到就用别名库解析（灵衣加成礼装 这种）。"""

    q = (word or "").strip()
    if not q:
        return None
    row = bond_bonus_one(q)
    if row:
        return row
    try:
        for etype, rows in searcher.resolve(q, scope or "u:0"):
            if etype != "ce":
                continue
            for r in rows[:3]:
                hit = bond_bonus_one(str(r["name"])) or _bond_by_ce_id(str(r["id"]))
                if hit:
                    return hit
    except Exception:
        pass
    return None


def _bond_by_ce_id(ce_id: str):

    for r in bond_bonus_list():
        if str(r["ce_id"] or "") == str(ce_id):
            return r
    return None


def bond_parse(arg: str):
    """拆「礼装名 + 职阶 + 全部」。容忍前面粘着「查询/查/看/找」。"""
    t = (arg or "").strip()
    for w in ("查询", "查看", "查", "看", "找"):
        if t.startswith(w):
            t = t[len(w):].strip()
            break
    show_all = False
    cls = ""
    tokens = t.split()
    while tokens:
        last = tokens[-1]
        if last in ("全部", "所有", "全", "all"):
            show_all = True
            tokens.pop()
            continue
        if last.lower() in BOND_GROUPS:          # ex1 / ex2
            cls = BOND_GROUPS[last.lower()]
            tokens.pop()
            continue
        if last.lower() in BOND_CLS:
            cls = BOND_CLS[last.lower()]
            tokens.pop()
            continue
        break
    name = " ".join(tokens).strip()
    if name:                                  # 粘着写（无空格）：Xxxex / Xxx剑

        for suf in ("ex1", "ex2", "ex", "全部", "所有"):
            if name.lower().endswith(suf) and len(name) > len(suf):
                cand = name[: -len(suf)].strip()
                if cand and bond_ce_lookup(cand):
                    name = cand
                    if suf.startswith("ex"):
                        cls = BOND_GROUPS[suf]
                    else:
                        show_all = True
                    break
        else:
            for tok, real in BOND_CLS.items():
                if name.endswith(tok) and len(name) > len(tok):
                    cand = name[: -len(tok)].strip()
                    if cand and bond_ce_lookup(cand):
                        name, cls = cand, real
                        break
    return name, cls, show_all



ALIAS_ACTIONS = (("添加", "add"), ("增加", "add"), ("加", "add"), ("新增", "add"),
                 ("删除", "del"), ("移除", "del"), ("删", "del"),
                 ("查询", "query"), ("查看", "query"), ("查", "query"))


def alias_parse(arg: str) -> tuple[str, str]:
    """拆「动作 + 内容」，尽量容错：

    fgo别名 添加 蓝呆 棉被王     fgo别名添加蓝呆 棉被王
    fgo别名 添加别名 蓝呆 棉被王  fgo别名 别名添加 蓝呆 棉被王
    fgo别名 奥伯龙               fgo别名 删除 棉被王
    """
    t = (arg or "").strip()
    if not t or t in ("列表", "list", "ls"):
        return "list", ""
    t = re.sub(r"^别名\s*", "", t)          # 「别名 添加 …」
    for word, act in ALIAS_ACTIONS:
        if t.startswith(word):
            rest = t[len(word):].strip()
            rest = re.sub(r"^别名\s*", "", rest)   # 「添加别名 …」
            return act, rest
    return "query", t



def parse_region(text: str) -> str:
    """从「fgo确认 苹果」里解析区服：ios / android / uo；没写返回空串（自动探测）。"""
    t = (text or "").strip().lower()
    if not t:
        return ""
    if any(k in t for k in ("苹果", "ios", "iphone")):
        return "ios"
    if any(k in t for k in ("渠道", "uo", "应用宝")):
        return "uo"
    if any(k in t for k in ("安卓", "android")):
        return "android"
    return ""

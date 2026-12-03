# -*- coding: utf-8 -*-
"""指令参数解析（纯函数，不依赖 gsuid_core，方便单元测试）。

从 ``__init__.py`` 抽出来的：那里一 import 就要 gsuid_core，测试没法直接调。
"""
from __future__ import annotations

import re

from .db import bond_bonus_list, bond_bonus_one
from . import search as searcher

BOND_CLS = {
    "剑": "剑士", "剑士": "剑士", "saber": "剑士",
    "弓": "弓兵", "弓兵": "弓兵", "archer": "弓兵",
    "枪": "枪兵", "槍": "枪兵", "枪兵": "枪兵", "lancer": "枪兵",
    "骑": "骑兵", "騎": "骑兵", "骑兵": "骑兵", "rider": "骑兵",
    "术": "魔术师", "術": "魔术师", "魔术师": "魔术师", "caster": "魔术师",
    "杀": "暗杀者", "殺": "暗杀者", "暗杀者": "暗杀者", "assassin": "暗杀者",
    "狂": "狂战士", "狂战士": "狂战士", "berserker": "狂战士",
    "裁": "裁定者", "裁定者": "裁定者", "ruler": "裁定者",
    "仇": "复仇者", "复仇者": "复仇者", "avenger": "复仇者",
    "月": "MoonCancer", "mooncancer": "MoonCancer",
    "降": "降临者", "降临者": "降临者", "foreigner": "降临者",
    "伪": "Pretender", "偽": "Pretender", "pretender": "Pretender",
    "盾": "盾兵", "盾兵": "盾兵", "shielder": "盾兵",
    "ae": "Alterego", "alterego": "Alterego",
}


# ex1 = 盾兵 + 尺子(裁定者) + 复仇者 + 月癌；ex2 = 丑阶 + 外星人(降临者) + 伪装者 + 兽
NORMAL7 = ("剑士", "弓兵", "枪兵", "骑兵", "魔术师", "暗杀者", "狂战士")
EX1 = ("盾兵", "裁定者", "复仇者", "MoonCancer")
EX2 = ("Alterego", "降临者", "Pretender", "Beast")
BOND_GROUPS = {
    "ex": EX1 + EX2,        # 全部特殊职阶
    "ex1": EX1,
    "ex2": EX2,
    "常规": NORMAL7, "七骑": NORMAL7, "7骑": NORMAL7,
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

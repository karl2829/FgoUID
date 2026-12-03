# -*- coding: utf-8 -*-
"""问题反馈：``fgo问题 <模块> <问题描述>``。

上手测试期间群友在群里发一条就记一条，落盘成 JSONL（append-only，不会互相覆盖），
管理员用 ``fgo问题列表`` 倒序看最近的。

为什么不进 sqlite：反馈量小、只想追加、崩了也不该影响查询库。
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .store import file

FILE = "feedback.jsonl"
_lock = threading.Lock()

# 提示里列出来的模块（也用来做模糊匹配：写「阵容」就行，不用写全）
MODULES = (
    "从者卡", "礼装卡", "御主衣服", "别名", "档案", "抽卡记录", "周常", "从者币",
    "阵容", "羁绊加成", "活动", "卡池", "日历", "图鉴", "设置", "其他",
)

ALIASES = {
    "从者": "从者卡", "礼装": "礼装卡", "衣服": "御主衣服", "御主礼装": "御主衣服",
    "召唤记录": "抽卡记录", "抽卡": "抽卡记录", "记录": "抽卡记录",
    "硬币": "从者币", "币": "从者币", "组队": "阵容", "配队": "阵容", "队伍": "阵容",
    "羁绊": "羁绊加成", "加成": "羁绊加成", "公告": "日历", "新手": "其他",
    "收集": "图鉴", "今日老婆": "其他", "老婆": "其他", "抽": "抽卡记录",
    "个人数据": "档案", "我的": "档案", "御主档案": "档案",
    "全部抽卡记录": "抽卡记录", "全部记录": "抽卡记录", "时间轴": "抽卡记录",
    "下载资源": "其他", "资源": "其他",
}


def is_admin(qq) -> bool:
    from .blacklist import is_admin as _is_admin

    return _is_admin(qq)


def parse(arg: str) -> tuple[str, str]:
    """拆成 (模块, 描述)。

    模块不必写在第一个词：``fgo问题反馈 个人数据 xxx`` 这种写法（把「反馈」也打进来）
    也能认出「个人数据」，否则会被整段当成描述、模块记成「其他」。
    """
    t = (arg or "").strip()
    if not t:
        return "", ""
    # 去掉用户顺手带上的「反馈 / 问题 / bug」前缀
    changed = True
    while changed:
        changed = False
        for lead in ("反馈", "问题", "BUG", "bug", "Bug"):
            if t.startswith(lead):
                t = t[len(lead):].strip(" 　，,：:、")
                changed = True
    for sep in ("：", ":", "，", ","):
        if t.startswith(sep):
            t = t[len(sep):].strip()
    tokens = t.split()
    # 在前几个词里找模块（描述里出现模块名不算，所以只看前 3 个）
    for i, tok in enumerate(tokens[:3]):
        key = tok.strip("　，,：:、[]【】()（）")
        mod = ALIASES.get(key, key if key in MODULES else "")
        if mod:
            rest = " ".join(tokens[:i] + tokens[i + 1:]).strip()
            return mod, rest
    return "其他", t


def _path() -> Path:
    return file(FILE)


def add(ev, module: str, text: str) -> int:
    """追加一条反馈，返回编号（从 1 开始，等于当前总条数）。"""
    p = _path()
    with _lock:
        n = 0
        if p.is_file():
            try:
                with p.open("rb") as f:
                    n = sum(1 for _ in f)
            except OSError:
                n = 0
        rec = {
            "no": n + 1,
            "ts": int(time.time()),
            "uid": str(getattr(ev, "user_id", "") or ""),
            "gid": str(getattr(ev, "group_id", "") or ""),
            "module": module,
            "text": text[:500],
        }
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec["no"]


def recent(n: int = 20) -> list[dict]:
    p = _path()
    if not p.is_file():
        return []
    rows = []
    try:
        for line in p.read_text(encoding="utf-8").splitlines()[-n:]:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    except Exception:
        return []
    return rows


def count() -> int:
    p = _path()
    if not p.is_file():
        return 0
    try:
        return sum(1 for _ in p.open("rb"))
    except OSError:
        return 0


def format_prompt(modules: int = 6) -> str:
    picked = "、".join(MODULES[:modules])
    more = "、".join(MODULES[modules:])
    return (
        "【问题反馈】\n"
        "格式：fgo问题 <模块> <问题描述>\n"
        f"模块可写：{picked}\n"
        f"　　　　　{more}\n"
        "\n"
        "例：\n"
        "· fgo问题 阵容 弓冠点下一页卡住不动\n"
        "· fgo问题 从者卡 摩根的三技能数值显示成 0\n"
        "· fgo问题 档案 图鉴数量和游戏里对不上\n"
        "\n"
        "写清「哪个功能 + 你发的是什么指令 + 期望看到什么」，"
        "能带上截图最好。我会按提交顺序处理。"
    )

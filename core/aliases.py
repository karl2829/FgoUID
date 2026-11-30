# -*- coding: utf-8 -*-
"""自定义别名：**整个机器人共用一份**，支持从者、礼装、御主衣服三类目标。

存 ``<data>/FGOUID/user_aliases.json``，统一放在 ``"bot"`` 这个桶里——
谁加的大家都能用，也能反向查「某个从者有哪些叫法」。

早期是按群/人分桶（``g:<群号>`` / ``u:<QQ号>``），加载时会自动并到 bot 桶里。
"""
from __future__ import annotations

import json
import threading
from datetime import datetime

from .store import file

FILE = "user_aliases.json"
SCOPE = "bot"          # 全局共用（不再按群/人分）
MAX_ALIAS = 20
_lock = threading.Lock()

# 不能当别名的词：会和内置指令打架
RESERVED = {
    "从者", "礼装", "活动", "卡池", "测试", "帮助", "今日老婆", "老婆", "每日一抽",
    "一抽", "抽卡", "图鉴", "下载资源", "设置", "设置画质", "设置语言", "设置出图",
    "别名", "fgo",
}


def _load() -> dict:
    p = file(FILE)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return _migrate(data) if isinstance(data, dict) else {}


def _migrate(data: dict) -> dict:
    """老的 g:/u: 分桶并进 bot 桶（同名保留最早那条）。"""
    legacy = [k for k in data if not k.startswith("bot")]
    if not legacy:
        return data
    bucket = data.setdefault(SCOPE, [])
    seen = {_norm(i.get("alias")) for i in bucket if isinstance(i, dict)}
    for key in legacy:
        for it in data.get(key) or []:
            if not isinstance(it, dict):
                continue
            a = _norm(it.get("alias"))
            if not a or a in seen:
                continue
            bucket.append(it)
            seen.add(a)
        data.pop(key, None)
    return data


def _save(data: dict) -> None:
    p = file(FILE)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _norm(text: str) -> str:
    return (text or "").strip().lower()


def add(scope: str, alias: str, etype: str, eid: str, ename: str, by: str = "") -> str:
    scope = SCOPE
    """返回 ok / reserved / exists（同名同目标）/ conflict（同名不同目标）/ bad。"""
    alias = (alias or "").strip()
    if not alias or len(alias) > MAX_ALIAS:
        return "bad"
    if alias in RESERVED:
        return "reserved"
    with _lock:
        data = _load()
        items = data.setdefault(scope, [])
        for it in items:
            if _norm(it.get("alias")) == _norm(alias):
                if it.get("type") == etype and str(it.get("id")) == str(eid):
                    return "exists"
                return "conflict"
        items.append({
            "alias": alias, "type": etype, "id": str(eid), "name": ename,
            "by": str(by or ""), "at": datetime.now().isoformat(timespec="seconds"),
        })
        _save(data)
    return "ok"


def remove(scope: str, alias: str) -> dict | None:
    scope = SCOPE
    with _lock:
        data = _load()
        items = data.get(scope, [])
        for i, it in enumerate(items):
            if _norm(it.get("alias")) == _norm(alias):
                removed = items.pop(i)
                _save(data)
                return removed
    return None


def list_of(scope: str = "") -> list[dict]:
    with _lock:
        data = _load()
    return list(data.get(SCOPE, []))


def for_target(etype: str, eid: str | int) -> list[dict]:
    """某个条目上的全部别名（新的在前）。"""
    eid = str(eid)
    items = [i for i in list_of() if i.get("type") == etype and str(i.get("id")) == eid]
    items.sort(key=lambda i: str(i.get("at") or ""), reverse=True)
    return items


def stats() -> tuple[int, int]:
    """(别名总数, 覆盖条目数)。"""
    items = list_of()
    return len(items), len({(i.get("type"), str(i.get("id"))) for i in items})


def find(scope: str, text: str) -> dict | None:
    """按别名精确查找（大小写不敏感）。"""
    key = _norm(text)
    if not key:
        return None
    for it in list_of(scope):
        if _norm(it.get("alias")) == key:
            return it
    return None


def describe(items: list[dict], limit: int = 20) -> str:
    if not items:
        return "还没有自定义别名。用「fgo别名 添加 摩根 老婆」这种格式添加"
    type_cn = {"servant": "从者", "ce": "礼装", "mystic": "御主衣服"}
    lines = [f"自定义别名（{len(items)} 条）："]
    for it in items[:limit]:
        lines.append(f"· {it['alias']} → {type_cn.get(it['type'], it['type'])}「{it.get('name', '')}」")
    if len(items) > limit:
        lines.append(f"……还有 {len(items) - limit} 条")
    return "\n".join(lines)

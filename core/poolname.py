# -*- coding: utf-8 -*-
"""卡池短名：卡片上只放一行，需要「一眼能认出是哪个池」。

维护方式：
1. 自动生成 —— ``python tools/make_pool_short.py`` 会把所有卡池算一遍写进
   ``overrides/gacha_short.json``（{pool_id: 短名}）；
2. 手工修正 —— 直接改那个 JSON 里对应条目即可，运行时会优先用它。

短名规则（够用且在卡片宽度内）：
- 「冠位戴冠战：Extra」堤丰… → 「Extra｜堤丰…」（类型前缀 + UP 从者）
- 【每周替换】Kazuradrop推荐召唤 → 「每周替换｜Kazuradrop」
- 其余 → 去掉「推荐召唤/纪念」等套话后截断
"""
from __future__ import annotations

import json
import re
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
OVERRIDE = PKG / "overrides" / "gacha_short.json"

MAX_LEN = 16
_cache: dict[str, str] | None = None


def overrides() -> dict[str, str]:
    """手工/工具维护的短名表（键是 gacha id 字符串）。"""
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(OVERRIDE.read_text(encoding="utf-8")) if OVERRIDE.is_file() else {}
        except Exception:
            _cache = {}
    return _cache


def short(name: str, up: str = "", gid: int | str | None = None) -> str:
    """返回短名：优先维护表，其次按规则推导。"""
    if gid is not None:
        hit = overrides().get(str(gid))
        if hit:
            return str(hit)[:MAX_LEN]
    t = (name or "").strip()
    if not t:
        return "未确定来源"
    m = re.match(r"^「冠位戴冠战[:：]\s*([^」]+)」", t)
    if m:
        cls = m.group(1).strip()
        return f"{cls}｜{up or cls}"[:MAX_LEN]
    m = re.match(r"^(【.+?】)\s*(.+)$", t)
    if m:
        head = m.group(1).strip("【】")
        tail = up or m.group(2).replace("推荐召唤", "").strip()
        return f"{head}｜{tail}"[:MAX_LEN]
    m = re.match(r"^(\d+周年)[^ ]*\s*(.*)$", t)
    if m:
        return f"{m.group(1)}｜{up or m.group(2).replace('推荐召唤', '').strip()}"[:MAX_LEN]
    if up:
        return up[:MAX_LEN]
    t = t.replace("推荐召唤", "").replace("纪念", "")
    t = re.sub(r"[「」【】]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:MAX_LEN] or "未确定来源"

# -*- coding: utf-8 -*-
"""抓包导入（topLogin）时补齐的个人档案元数据。

导入没有扫码会话，无法额外拉逐抽历史；但 topLogin 里的 userGacha 计数与
卡池行要按登录同步的同一口径落到 meta.sync，供旅程/全部记录/诊断等读取。
逐抽 ``hist`` 留空，等后续扫码登录/刷新再补。
"""
from __future__ import annotations

import time

from .hist_store import GAP_VER

GACHA_RAW_FIELDS = (
    "gachaId", "num", "tenNum", "freeDrawAt", "updatedAt", "createdAt",
    "status", "openedAt", "closedAt", "gachaType", "type", "isDaily",
)


def sync_meta(rep: dict, now: int | None = None) -> dict:
    """由 topLogin 的 userGacha 生成最小 sync 骨架（无逐抽记录）。"""
    ts = int(time.time()) if now is None else int(now)
    nums: dict[str, int] = {}
    gacha_raw: list[dict] = []
    for r in (rep or {}).get("userGacha") or []:
        if not isinstance(r, dict):
            continue
        try:
            gid = int(r.get("gachaId") or 0)
        except (TypeError, ValueError):
            continue
        if not gid:
            continue
        try:
            num = int(r.get("num") or 0)
        except (TypeError, ValueError):
            num = 0
        nums[str(gid)] = num
        gacha_raw.append({k: v for k, v in r.items() if k in GACHA_RAW_FIELDS})
    return {
        "at": ts,
        "nums": nums,
        "hist": {},
        "gacha_raw": gacha_raw,
        "hist_seen": {},
        "hist_seen_ver": 4,
        "hist_base": {},
        "hist_gaps": [],
        "hist_gap_ver": GAP_VER,
        "hist_incomplete": False,
        "hist_range": {
            "start": 0, "end": 0, "pools": 0, "rows": 0,
            "action": "", "gap_days": 0, "incomplete": False, "at": ts,
        },
    }

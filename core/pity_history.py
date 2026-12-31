# -*- coding: utf-8 -*-
"""国服 330 抽确定召唤的三阶段规则（历史契约 → 单池校验）。

规则来自 ``fgo-wiki/data/gacha_probability.json`` 的 ``pity.history``（schema v2），
运行时从 ``fgo.db.gacha_probability`` 读取。阶段判定优先使用 ``first_gacha_id``，
因为维护日卡池的 ``gacha_names.started_at`` 可能记录的是维护开始时刻而不是开服时刻。
"""
from __future__ import annotations

from datetime import datetime

MODES = ("none", "once_per_pool", "repeat_every_330")


def _epoch(value) -> int | None:
    if value in (None, ""):
        return None
    try:
        ts = datetime.fromisoformat(str(value)).timestamp()
    except (TypeError, ValueError):
        return None
    return int(ts)


def phases_from_contract(contract: dict | None) -> list[dict]:
    """把契约里的 pity.history 解析成可供单池查找的列表。"""
    history = ((contract or {}).get("pity") or {}).get("history") or []
    out: list[dict] = []
    for row in history:
        if not isinstance(row, dict):
            continue
        mode = str(row.get("mode") or "")
        if mode not in MODES:
            continue
        try:
            first_gid = int(row.get("first_gacha_id") or 0)
        except (TypeError, ValueError):
            first_gid = 0
        try:
            threshold = int(row.get("threshold_summons") or 0)
        except (TypeError, ValueError):
            threshold = 0
        max_g = row.get("max_guarantees")
        try:
            max_g = int(max_g) if max_g is not None else None
        except (TypeError, ValueError):
            max_g = None
        out.append({
            "id": str(row.get("id") or mode),
            "mode": mode,
            "from_ts": _epoch(row.get("effective_from")),
            "to_ts": _epoch(row.get("effective_to")),
            "threshold": threshold,
            "max_guarantees": max_g,
            "first_gacha_id": first_gid,
        })
    return out


def load_phases(contract: dict | None = None) -> list[dict]:
    """读取当前 DB 的规则契约并解析阶段；旧 schema/缺数据时返回空列表。"""
    if contract is None:
        try:
            from . import gacha_expectation

            contract = gacha_expectation.load_contract()
        except Exception:
            return []
    return phases_from_contract(contract)


def phase_for_pool(phases: list[dict], gid: int, started_at: int = 0) -> dict | None:
    """按 gachaId 优先、起始时间兜底，返回该池所属阶段。"""
    if not phases:
        return None
    gid = int(gid or 0)
    for phase in phases:
        if gid and int(phase.get("first_gacha_id") or 0) == gid:
            return phase
    if not started_at:
        return None
    ts = int(started_at)
    for phase in phases:
        lo = phase.get("from_ts")
        hi = phase.get("to_ts")
        if lo is not None and ts < lo:
            continue
        if hi is not None and ts >= hi:
            continue
        if lo is None and ts >= (hi if hi is not None else ts + 1):
            continue
        return phase
    return None


def min_guaranteed_outputs(phase: dict | None, draws: int) -> int:
    """单池在给定抽数下的保底下界。

    none=0；once_per_pool 达到阈值后只有 1 个；repeat_every_330 每个完整
    330 抽窗口至少 1 个，故下界为 draws // threshold。上限/多池不能合并。
    """
    if not phase:
        return 0
    draws = max(0, int(draws or 0))
    mode = phase.get("mode")
    if mode == "none":
        return 0
    threshold = int(phase.get("threshold") or phase.get("threshold_summons") or 0)
    if mode == "once_per_pool":
        return 1 if threshold > 0 and draws >= threshold else 0
    if mode == "repeat_every_330":
        return (draws // threshold) if threshold > 0 else 0
    return 0

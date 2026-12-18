# -*- coding: utf-8 -*-
"""素材预热（按热点优先级下载）。

热点清单见 ``core/hot_assets.py`` 与 ``docs/ASSETS-HOT.md``：
头像（全部）→ 五星全部立绘 + 四星单张 → 技能图标（含五星）→ 羁绊礼装 → 礼装头像。

下载在后台任务里连续跑（不再让用户反复发指令），进度按**文件**记在
``data/FGOUID/prewarm.json``，每 8 个文件落一次盘，重启不丢已完成的。
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime

from . import hot_assets
from .store import file

STATE = "prewarm.json"
DEFAULT_BPS = 130 * 1024          # 服务器到 Atlas CDN 的实测回源速度
FAIL_SKIP_HOURS = 12              # 失败的文件 12 小时内不再重试（避免卡队头）
CHUNK = 8

_PLAN_CACHE: dict[tuple, list[dict]] = {}
logger = logging.getLogger(__name__)


def _load() -> dict:
    p = file(STATE)
    if not p.is_file():
        return {"done": {}, "failed": {}, "bytes": 0, "bps": 0, "updated": None}
    try:
        state = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"done": {}, "failed": {}, "bytes": 0, "bps": 0, "updated": None}
    state.setdefault("done", {})
    state.setdefault("failed", {})
    state.setdefault("bytes", 0)
    state.setdefault("bps", 0)
    return state


def _save(state: dict) -> None:
    state["updated"] = datetime.now().isoformat(timespec="seconds")
    p = file(STATE)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def get_plan(tiers: tuple[int, ...] | None = None) -> list[dict]:
    from .db import DB_PATH

    key = (tiers, DB_PATH.stat().st_mtime if DB_PATH.exists() else 0)
    if key not in _PLAN_CACHE:
        _PLAN_CACHE.clear()
        _PLAN_CACHE[key] = hot_assets.build_plan(tiers)
    return _PLAN_CACHE[key]


def status(tiers: tuple[int, ...] | None = None) -> dict:
    plan = get_plan(tiers)
    state = _load()
    done = state["done"]
    groups = hot_assets.groups(plan)
    done_names = {it["name"] for it in plan if it["name"] in done}
    remain = [it for it in plan if it["name"] not in done]
    total_svt = len([g for g in groups if g])
    done_svt = len([g for g, names in groups.items() if names and names <= done_names])
    failed_recent = _recent_failed(state)
    return {
        "files_total": len(plan),
        "files_done": len(done_names),
        "files_pending": len(remain),
        "bytes_total": hot_assets.plan_bytes(plan),
        "bytes_remaining": hot_assets.plan_bytes(remain),
        "failed": len(failed_recent),
        "servants_total": total_svt,
        "servants_done": done_svt,
        "bps": state.get("bps") or 0,
        "updated": state.get("updated"),
        "tiers": hot_assets.tier_summary(plan),
    }


def _recent_failed(state: dict) -> dict:
    out = {}
    now = datetime.now()
    for name, ts in (state.get("failed") or {}).items():
        try:
            if (now - datetime.fromisoformat(ts)).total_seconds() < FAIL_SKIP_HOURS * 3600:
                out[name] = ts
        except Exception:
            out[name] = ts
    return out


def estimate_minutes(bytes_remaining: int, bps: int = 0) -> int:
    speed = bps or _load().get("bps") or DEFAULT_BPS
    return max(1, int((bytes_remaining / max(1, speed)) / 60 + 0.999))


def cached_mb() -> int:
    from ..card import fetch

    total = 0
    try:
        for fp in fetch.cache_dir().glob("*"):
            if fp.is_file():
                total += fp.stat().st_size
    except Exception:
        pass
    return int(total / 1024 / 1024)


def is_done(servant_id: str) -> bool:
    """这骑的热点素材是否都已缓存（用来判断「首图慢」是否正常）。"""
    plan = get_plan()
    names = hot_assets.groups(plan).get(str(servant_id)) or set()
    if not names:
        return False
    done = _load()["done"]
    return names <= set(done)


def missing(servant_id: str) -> list[str]:
    """这张从者卡还缺哪些素材（文件不存在才算缺）。"""
    from ..card import build, fetch

    from .db import load_card_model

    model = load_card_model(servant_id)
    if not model:
        return []
    names = build.assets_used(build.build_html(model))
    return [n for n in names
            if not (fetch.BUNDLED / n).is_file() and not (fetch.cache_dir() / n).is_file()]


async def run_all(tiers: tuple[int, ...] = (0, 1, 2), time_budget: int = 90 * 60,
                  workers: int = 4) -> dict:
    """按热点顺序连续下载，直到时间预算用完或没有待下文件。"""
    from ..card import fetch

    plan = get_plan(tiers)
    state = _load()
    # 清掉旧版本/其它档位留下的键，避免状态文件越来越脏
    all_names = {it["name"] for it in get_plan()}
    state["done"] = {k: v for k, v in state["done"].items() if k in all_names}
    state["failed"] = {k: v for k, v in state["failed"].items() if k in all_names}
    done = state["done"]
    failed_recent = _recent_failed(state)
    todo = [it for it in plan
            if it["name"] not in done and it["name"] not in failed_recent]

    ok = fail = 0
    bytes_ok = 0
    downgraded = False
    t0 = asyncio.get_event_loop().time()
    cur_workers = max(1, min(workers, 4))
    sem = asyncio.Semaphore(cur_workers)

    async def one(it: dict) -> tuple[dict, bool, bool]:
        async with sem:
            cached = (fetch.cache_dir() / it["name"]).is_file()
            try:
                blob = await asyncio.to_thread(
                    fetch.ensure_remote, it["name"], it["url"])
                return it, bool(blob), not cached
            except Exception:
                return it, False, False

    for i in range(0, len(todo), CHUNK):
        if asyncio.get_event_loop().time() - t0 > time_budget:
            break
        # CDN 限流（429/403）→ 等待退避，并把并发减半，别再硬碰
        left = fetch.backoff_left()
        if left > 0:
            wait = min(left, 120)
            logger.warning("[FGOUID] 素材 CDN 限流，暂停 %.0fs 并降低并发", wait)
            await asyncio.sleep(wait)
            if cur_workers > 1:
                cur_workers = max(1, cur_workers // 2)
                sem = asyncio.Semaphore(cur_workers)
                downgraded = True
        chunk = todo[i:i + CHUNK]
        results = await asyncio.gather(*(one(it) for it in chunk))
        for it, good, fresh in results:
            if good:
                done[it["name"]] = datetime.now().isoformat(timespec="seconds")
                ok += 1
                if fresh:                       # 只按「真正新下载的」算速度，缓存命中不算
                    bytes_ok += hot_assets.BYTES_HINT.get(it["tier"], 400 * 1024)
                state["failed"].pop(it["name"], None)
            else:
                state["failed"][it["name"]] = datetime.now().isoformat(timespec="seconds")
                fail += 1
        # 速度：本批实际字节 / 耗时，做 EMA
        elapsed = max(0.5, asyncio.get_event_loop().time() - t0)
        if bytes_ok:
            bps_now = bytes_ok / elapsed
            old = state.get("bps") or 0
            state["bps"] = int(bps_now if not old else old * 0.6 + bps_now * 0.4)
        state["bytes"] = int(state.get("bytes") or 0) + bytes_ok
        _save(state)
        if fetch.backoff_left() > 0 and cur_workers > 1:
            cur_workers = max(1, cur_workers // 2)
            sem = asyncio.Semaphore(cur_workers)
            downgraded = True

    st = status(tiers)
    return {"ok": ok, "failed": fail, "downgraded": downgraded,
            "elapsed": asyncio.get_event_loop().time() - t0,
            "status": st}

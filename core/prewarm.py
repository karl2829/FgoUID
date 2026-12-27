# -*- coding: utf-8 -*-
"""素材预热与按需预取。

分档见 ``core/hot_assets.py`` 与 ``docs/ASSETS-HOT.md``：
  T0 基础小图（头像 + 道具图标）→ T1 默认热点（技能图标 + 五星单张立绘）
  → T2/T3/T4 按需或 ``全部``。

进度以**磁盘文件是否存在**为准；``prewarm.json`` 只存失败冷却、速度估算等辅助信息，
不再把旧的 ``done`` 当作「文件一定在」。失败项默认冷却 12 小时，可手动重试。
T0+T1 的 pin 文件不参与 LRU 淘汰；其它文件由 ``card/fetch.py`` 按 mtime 淘汰。
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from datetime import datetime

from . import hot_assets
from .store import file

STATE = "prewarm.json"
DEFAULT_TIERS = (0, 1)
FULL_TIERS = (0, 1, 2, 3, 4)
DEFAULT_BUDGET = 45 * 60
DEFAULT_BPS = 130 * 1024          # 服务器到 Atlas CDN 的实测回源速度
FAIL_SKIP_HOURS = 12              # 失败的文件 12 小时内不再重试（避免卡队头）
CHUNK = 8
PREFETCH_COOLDOWN = 10 * 60        # 同一从者后台预取防抖

_PLAN_CACHE: dict[tuple, list[dict]] = {}
_PREFETCH_QUEUE: asyncio.Queue | None = None
_PREFETCH_WORKER: asyncio.Task | None = None
_PREFETCH_LAST: dict[str, float] = {}
logger = logging.getLogger(__name__)


def _fetch():
    """延迟取 card.fetch；既支持包内相对导入，也支持测试从顶层 core 导入。"""
    try:
        from ..card import fetch
    except ImportError:
        from card import fetch
    return fetch


def _load() -> dict:
    p = file(STATE)
    if not p.is_file():
        return {"failed": {}, "bytes": 0, "bps": 0, "updated": None}
    try:
        state = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"failed": {}, "bytes": 0, "bps": 0, "updated": None}
    state.setdefault("failed", {})
    state.setdefault("bytes", 0)
    state.setdefault("bps", 0)
    # 旧版 done 由状态文件推断进度，现已改为以磁盘文件为准；迁移时丢弃。
    state.pop("done", None)
    return state


def _save(state: dict) -> None:
    state["updated"] = datetime.now().isoformat(timespec="seconds")
    state.pop("done", None)
    p = file(STATE)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def get_plan(tiers: tuple[int, ...] | None = None) -> list[dict]:
    from .db import DB_PATH

    key_tiers = None if tiers is None else tuple(sorted(int(t) for t in tiers))
    key = (key_tiers, DB_PATH.stat().st_mtime_ns if DB_PATH.exists() else 0)
    if key not in _PLAN_CACHE:
        _PLAN_CACHE.clear()
        _PLAN_CACHE[key] = hot_assets.build_plan(key_tiers)
    return _PLAN_CACHE[key]


def install_pins() -> None:
    """把默认热点（T0+T1）标成 pinned，缓存淘汰时优先保留。"""
    try:
        fetch = _fetch()
        fetch.set_pinned({it["name"] for it in get_plan(DEFAULT_TIERS)})
    except Exception:
        pass


def _cached(name: str) -> bool:
    return (_fetch().cache_dir() / name).is_file()


def status(tiers: tuple[int, ...] | None = None) -> dict:
    tiers = DEFAULT_TIERS if tiers is None else tuple(tiers)
    plan = get_plan(tiers)
    install_pins()
    state = _load()
    done_names = {it["name"] for it in plan if _cached(it["name"])}
    remain = [it for it in plan if it["name"] not in done_names]
    groups = hot_assets.groups(plan)
    svt_groups = {g: names for g, names in groups.items() if g != "item_icons"}
    total_svt = len([g for g in svt_groups if g])
    done_svt = len([g for g, names in svt_groups.items() if names and names <= done_names])
    plan_names = {it["name"] for it in plan}
    failed_recent = {k: v for k, v in _recent_failed(state).items()
                     if k in plan_names}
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


def clear_failed(tiers: tuple[int, ...] | None = None) -> int:
    """清除失败冷却；返回清除条数。"""
    state = _load()
    failed = state.get("failed") or {}
    if tiers is None:
        names = set(failed)
    else:
        names = {it["name"] for it in get_plan(tiers)}
    cleared = [k for k in failed if k in names]
    for k in cleared:
        failed.pop(k, None)
    state["failed"] = failed
    _save(state)
    return len(cleared)


def estimate_minutes(bytes_remaining: int, bps: int = 0) -> int:
    speed = bps or _load().get("bps") or DEFAULT_BPS
    return max(1, int((bytes_remaining / max(1, speed)) / 60 + 0.999))


def cached_mb() -> int:
    fetch = _fetch()
    total = 0
    try:
        for fp in fetch.cache_dir().glob("*"):
            if fp.is_file():
                total += fp.stat().st_size
    except Exception:
        pass
    return int(total / 1024 / 1024)


def is_done(servant_id: str) -> bool:
    """这骑的计划素材是否都已落盘（按真实文件，不按旧 done 状态）。"""
    plan = get_plan()
    names = hot_assets.groups(plan).get(str(servant_id)) or set()
    if not names:
        return False
    return all(_cached(name) for name in names)


def missing(servant_id: str) -> list[str]:
    """这张从者卡还缺哪些素材（文件不存在才算缺）。"""
    from .db import load_card_model

    fetch = _fetch()
    try:
        from ..card import build
    except ImportError:
        from card import build
    model = load_card_model(servant_id)
    if not model:
        return []
    names = build.assets_used(build.build_html(model))
    return [n for n in names
            if not (fetch.BUNDLED / n).is_file() and not (fetch.cache_dir() / n).is_file()]


async def run_all(tiers: tuple[int, ...] = DEFAULT_TIERS,
                  time_budget: int = DEFAULT_BUDGET,
                  workers: int = 4) -> dict:
    """按档位顺序连续下载，直到时间预算用完或没有待下文件。"""
    fetch = _fetch()
    plan = get_plan(tiers)
    install_pins()
    state = _load()
    # 清掉旧版本/其它档位留下的键，避免状态文件越来越脏
    all_names = {it["name"] for it in get_plan()}
    state["failed"] = {k: v for k, v in (state.get("failed") or {}).items()
                       if k in all_names}
    failed_recent = _recent_failed(state)
    todo = [it for it in plan
            if not _cached(it["name"]) and it["name"] not in failed_recent]

    ok = fail = 0
    bytes_ok = 0
    downgraded = False
    t0 = asyncio.get_running_loop().time()
    cur_workers = max(1, min(workers, 4))
    sem = asyncio.Semaphore(cur_workers)

    async def one(it: dict) -> tuple[dict, bool, bool]:
        async with sem:
            cached = _cached(it["name"])
            try:
                blob = await asyncio.to_thread(
                    fetch.ensure_remote, it["name"], it["url"])
                return it, bool(blob), not cached
            except Exception:
                return it, False, False

    for i in range(0, len(todo), CHUNK):
        if asyncio.get_running_loop().time() - t0 > time_budget:
            break
        # 限流：等完整退避到期再发下一批；等待期间不要再把文件记成失败。
        while fetch.backoff_left() > 0:
            if asyncio.get_running_loop().time() - t0 > time_budget:
                break
            wait = min(fetch.backoff_left(), 120)
            logger.warning("[FGOUID] 素材 CDN 限流，暂停 %.0fs", wait)
            await asyncio.sleep(wait)
            if cur_workers > 1:
                cur_workers = max(1, cur_workers // 2)
                sem = asyncio.Semaphore(cur_workers)
                downgraded = True
        if asyncio.get_running_loop().time() - t0 > time_budget:
            break
        chunk = todo[i:i + CHUNK]
        results = await asyncio.gather(*(one(it) for it in chunk))
        rate_limited = fetch.backoff_left() > 0
        for it, good, fresh in results:
            if good:
                state["failed"].pop(it["name"], None)
                ok += 1
                if fresh:                       # 只按「真正新下载的」算速度，缓存命中不算
                    bytes_ok += hot_assets._entry_bytes(it)
            elif rate_limited:
                # 被全局限流挡下、并没有真正请求：留给下一轮，不进入失败冷却
                continue
            else:
                state["failed"][it["name"]] = datetime.now().isoformat(timespec="seconds")
                fail += 1
        # 速度：本批实际字节 / 耗时，做 EMA
        elapsed = max(0.5, asyncio.get_running_loop().time() - t0)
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
            "elapsed": asyncio.get_running_loop().time() - t0,
            "status": st}


# ---------------------------------------------------------------------------
# 查询路径的局部性预取：发完卡后，后台再取同从者的一张其它立绘
# ---------------------------------------------------------------------------

def _next_uncached_art(servant_id: str, region: str | None = None) -> tuple[str, str] | None:
    """从该从者全部立绘里挑一张还没落盘的（优先其它再临/灵衣）。"""
    from .art_names import art_cache_name
    from .db import load_card_model

    model = load_card_model(str(servant_id), region)
    if not model:
        return None
    urls = [str(u) for u in (model.get("art_urls") or []) if u]
    if not urls:
        return None
    canonical = str(model.get("art_url") or "")
    skipped = _recent_failed(_load())
    candidates = []
    for url in urls:
        name = art_cache_name(str(servant_id), url, canonical)
        if name in skipped or _cached(name):
            continue
        candidates.append((name, url))
    if not candidates:
        return None
    return random.choice(candidates)


async def _prefetch_loop() -> None:
    global _PREFETCH_QUEUE
    while True:
        sid, region = await _PREFETCH_QUEUE.get()
        try:
            fetch = _fetch()
            if fetch.backoff_left() > 0:
                continue
            pick = await asyncio.to_thread(_next_uncached_art, sid, region)
            if not pick:
                continue
            name, url = pick
            await asyncio.to_thread(fetch.ensure_remote, name, url)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"[FGOUID] 立绘后台预取跳过 {sid}: {e}")
        finally:
            _PREFETCH_QUEUE.task_done()


def schedule_art_prefetch(servant_id: str, region: str | None = None) -> None:
    """查询成功后调用：不阻塞出图，后台最多补该从者一张其它立绘。"""
    global _PREFETCH_QUEUE, _PREFETCH_WORKER
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    sid = str(servant_id)
    now = time.monotonic()
    if now - _PREFETCH_LAST.get(sid, 0) < PREFETCH_COOLDOWN:
        return
    _PREFETCH_LAST[sid] = now
    if len(_PREFETCH_LAST) > 400:
        _PREFETCH_LAST.clear()
        _PREFETCH_LAST[sid] = now
    if _PREFETCH_QUEUE is None:
        _PREFETCH_QUEUE = asyncio.Queue()
    if _PREFETCH_WORKER is None or _PREFETCH_WORKER.done():
        _PREFETCH_WORKER = loop.create_task(_prefetch_loop())
    _PREFETCH_QUEUE.put_nowait((sid, region))

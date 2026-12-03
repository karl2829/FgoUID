# -*- coding: utf-8 -*-
"""素材预热：提前把立绘/羁绊礼装/技能图标拉到 ``data/FGOUID/art``。

为什么要预热：服务器到 static.atlasacademy.io 只有 ~130KB/s，一张从者卡要下
3~5 个文件（约 1.1MB），冷查询要等 10s 以上；预热把这段等待挪到后台。

分批而不是一次全下：素材缓存默认 300MB（``FGOUID_ART_CACHE_MB`` 可调），
448 个从者全量约 500MB，一次全下会把刚下好的图又 LRU 淘汰掉。所以
``fgo下载资源`` 一次只推一批（默认 60 张），优先级 5★ → 4★ → 其余。
进度记在 ``data/FGOUID/prewarm.json``，重启不丢。
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
from datetime import datetime

from .db import DB_PATH, load_card_model
from .store import file

STATE = "prewarm.json"
DEFAULT_BATCH = 30
MAX_BATCH = 200


def _load() -> dict:
    p = file(STATE)
    if not p.is_file():
        return {"done": {}, "updated": None}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"done": {}, "updated": None}


def _save(state: dict) -> None:
    state["updated"] = datetime.now().isoformat(timespec="seconds")
    p = file(STATE)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def plan() -> list[str]:
    """预热顺序：星级高的先来，同星级按图鉴编号。"""
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        rows = con.execute(
            """SELECT s.id FROM servants s
                 JOIN servant_cards c ON c.id = s.id AND c.region = s.region
                WHERE s.region = 'CN'
             ORDER BY s.rarity DESC, CAST(s.id AS INTEGER)"""
        ).fetchall()
        return [r[0] for r in rows]
    finally:
        con.close()


def status() -> dict:
    state = _load()
    ids = plan()
    done = sum(1 for i in ids if i in state["done"])
    return {"total": len(ids), "done": done, "pending": len(ids) - done,
            "updated": state.get("updated")}


def next_batch(limit: int = DEFAULT_BATCH) -> list[str]:
    state = _load()
    out: list[str] = []
    for sid in plan():
        if sid in state["done"]:
            continue
        out.append(sid)
        if len(out) >= limit:
            break
    return out


def _warm_one(servant_id: str) -> bool:
    """同步预热一张卡的全部素材（在线程里跑）。"""
    from ..card import build, fetch

    model = load_card_model(servant_id)
    if not model:
        return False
    names = build.assets_used(build.build_html(model))
    missing = [
        n for n in names
        if not (fetch.BUNDLED / n).is_file() and not (fetch.cache_dir() / n).is_file()
    ]
    if missing:
        fetch.warm(missing, model)
    return all(
        (fetch.BUNDLED / n).is_file() or (fetch.cache_dir() / n).is_file() for n in names
    )


def is_done(servant_id: str) -> bool:
    """这骑的素材是否已经预热过（用来判断「首图慢」是不是正常的）。"""
    return str(servant_id) in _load()["done"]


def missing(servant_id: str) -> list[str]:
    """这张卡还缺哪些素材（没下过就算缺）。"""
    from ..card import build, fetch

    model = load_card_model(servant_id)
    if not model:
        return []
    names = build.assets_used(build.build_html(model))
    return [n for n in names
            if not (fetch.BUNDLED / n).is_file() and not (fetch.cache_dir() / n).is_file()]


WORKERS = int(os.environ.get("FGOUID_PREWARM_WORKERS") or 2)   # 保守：默认 2 路


async def run(limit: int = DEFAULT_BATCH, workers: int = 0) -> dict:
    """预热一批，返回 {asked, ok, failed, status}。

    默认 2 路并发（``FGOUID_PREWARM_WORKERS`` 可调，上限 4）。

    Atlas / Chaldea 的文档里**没有写限流或封禁政策**，只说「优先用 static export」。
    我们拉的都是 ``static.atlasacademy.io`` 的图，走 CDN；但社区镜像毕竟是别人的服务，
    所以刻意保守：2 路足够把 130KB/s 的回源带宽用满，也不至于像扫库。
    """
    batch = next_batch(max(1, min(limit, MAX_BATCH)))
    if not batch:
        return {"asked": 0, "ok": 0, "failed": 0, "status": status()}
    state = _load()
    sem = asyncio.Semaphore(max(1, min(workers or WORKERS, 4)))

    async def one(sid: str) -> bool:
        async with sem:
            try:
                return await asyncio.to_thread(_warm_one, sid)
            except Exception:
                return False

    results = await asyncio.gather(*(one(sid) for sid in batch))
    ok = failed = 0
    for sid, good in zip(batch, results):
        if good:
            state["done"][sid] = datetime.now().isoformat(timespec="seconds")
            ok += 1
        else:
            failed += 1
    _save(state)
    return {"asked": len(batch), "ok": ok, "failed": failed, "status": status()}


def format_status(st: dict) -> str:
    total, done = st["total"], st["done"]
    pct = (done / total * 100) if total else 0
    return f"素材预热：{done}/{total}（{pct:.0f}%）"

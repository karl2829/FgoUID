# -*- coding: utf-8 -*-
"""与年度重建无关的固定事实（目前只保留下确证的自选/赠送/福袋双黄等事件）。"""
from __future__ import annotations

import gzip
import json

from . import atomic, store, userprofile


def _root():
    return store.data_dir() / "gacha_facts"


def path_for(uid):
    region, num = userprofile.split_account(uid)
    num = userprofile._safe_name(num)
    if region:
        return _root() / userprofile._safe_name(region) / f"{num}.json.gz"
    return _root() / f"{num}.json.gz"


def load(uid) -> dict:
    try:
        raw = path_for(uid).read_bytes()
        data = json.loads(gzip.decompress(raw))
        if not isinstance(data, dict):
            return {"version": 1, "supplement": []}
        items = data.get("supplement")
        return {"version": int(data.get("version") or 1),
                "supplement": list(items) if isinstance(items, list) else []}
    except Exception:
        return {"version": 1, "supplement": []}


def save(uid, data: dict) -> None:
    path = path_for(uid)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "supplement": list((data or {}).get("supplement") or [])}
    blob = gzip.compress(json.dumps(payload, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8"), 6)
    atomic.write_bytes(path, blob)


def extract_legacy(legacy: dict | None) -> dict:
    """从旧年度重建侧车只提取固定事件，丢掉年度归属/known/inferred/assigned 等推断。"""
    items = []
    for x in (legacy or {}).get("supplement") or []:
        if not isinstance(x, dict):
            continue
        src = str(x.get("src") or "")
        if src not in ("pick", "self", "bag"):
            continue
        try:
            sid = int(x.get("svt_id") or 0)
            year = int(x.get("year") or 0)
            count = int(x.get("count") or 0)
        except (TypeError, ValueError):
            continue
        if not sid or not year or count <= 0:
            continue
        items.append({
            "src": src, "svt_id": sid, "year": year, "count": count,
            "ts": int(x.get("ts") or 0), "name": str(x.get("name") or ""),
        })
    return {"version": 1, "supplement": items}

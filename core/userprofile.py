# -*- coding: utf-8 -*-
"""个人数据「汇总档」：只保存分析后的结果，不保存原始召唤记录。

一次同步流程：
    扫码 → 拉全量 + 各池召唤记录（内存里）→ 计算汇总 → 写 profile.json.gz → 丢弃原始数据

体积参考：一个账号约 15~40KB（gzip 后），不含任何逐抽记录。
"""
from __future__ import annotations

import gzip
import json
import time
from pathlib import Path

def _dir() -> Path:
    """用户汇总档目录：放在 GsCore 资源目录下，重装/更新插件都不会丢。"""
    from . import store

    return store.data_dir() / "users"


def path_for(uid: int | str) -> Path:
    return _dir() / f"{uid}.json.gz"


def save(uid: int | str, model: dict, raw_meta: dict | None = None) -> Path:
    raw_meta = raw_meta if raw_meta is not None else {}
    # 跨年后把上一年的年度模型留一份：次年 1 月 15 日前「fgo年终总结」要回顾上一年，
    # 而汇总档只会保留当前年度的模型。只留最近一年，体积 ≈ 翻倍（还是几十 KB）。
    try:
        ny = int((model or {}).get("year") or 0)
        old_model = load(uid) or {}
        oy = int(old_model.get("year") or 0)
        if ny and oy and oy < ny:
            old_model.pop("_saved_at", None)
            raw_meta["prev_saved_at"] = int((info(uid) or {}).get("saved_at") or 0)
            raw_meta["prev_model"] = old_model
        elif "prev_model" not in raw_meta:
            prev = (load_meta(uid) or {}).get("prev_model")
            if isinstance(prev, dict) and int(prev.get("year") or 0) >= ny - 1:
                raw_meta["prev_model"] = prev
    except Exception:
        pass
    _dir().mkdir(parents=True, exist_ok=True)
    doc = {
        "version": 1,
        "uid": str(uid),
        "saved_at": int(time.time()),
        "model": model,
        "meta": raw_meta,
    }
    blob = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    path = path_for(uid)
    path.write_bytes(gzip.compress(blob, 6))
    path.chmod(0o600)
    return path


def load(uid: int | str) -> dict | None:
    path = path_for(uid)
    if not path.is_file():
        return None
    try:
        doc = json.loads(gzip.decompress(path.read_bytes()))
    except Exception:
        return None
    model = doc.get("model") or None
    if isinstance(model, dict):
        model["_saved_at"] = doc.get("saved_at") or 0
    return model


def load_meta(uid: int | str) -> dict:
    """读取 meta（日常数据等）。"""
    path = path_for(uid)
    if not path.is_file():
        return {}
    try:
        doc = json.loads(gzip.decompress(path.read_bytes()))
    except Exception:
        return {}
    return doc.get("meta") or {}


def info(uid: int | str) -> dict:
    path = path_for(uid)
    if not path.is_file():
        return {}
    try:
        doc = json.loads(gzip.decompress(path.read_bytes()))
    except Exception:
        return {}
    return {"saved_at": doc.get("saved_at", 0), "size": path.stat().st_size,
            "name": (doc.get("model") or {}).get("name", "")}


def list_all() -> list[dict]:
    out = []
    d = _dir()
    if not d.is_dir():
        return out
    for p in sorted(d.glob("*.json.gz")):
        uid = p.name.split(".")[0]
        out.append({"uid": uid, **info(uid)})
    return out


def total_size() -> int:
    d = _dir()
    if not d.is_dir():
        return 0
    return sum(p.stat().st_size for p in d.glob("*.json.gz"))


def update_meta(uid: int | str, patch: dict) -> bool:
    """只改 meta（不动 model），用于后台整理抽卡记录。"""
    model = load(uid)                  # load() 返回的就是 model 本体
    if not model:
        return False
    meta = load_meta(uid) or {}
    meta.update(patch or {})
    save(uid, model, meta)
    return True

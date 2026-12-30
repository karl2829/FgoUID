# -*- coding: utf-8 -*-
"""个人数据「汇总档」：只保存分析后的结果，不保存原始召唤记录。

账号唯一键是 **区服 + UID**（``android:100`` / ``ios:100`` / ``uo:100``）：
安卓官服和苹果官服的 UID 可能相同，不能只用 UID 存档。旧版裸 UID 文件仍可读，
首次用区服键保存/读取时会把旧文件复制到 ``users/<region>/<uid>.json.gz``。

一次同步流程：
    扫码 → 拉全量 + 各池召唤记录（内存里）→ 计算汇总 → 写 profile.json.gz → 丢弃原始数据

体积参考：一个账号约 15~40KB（gzip 后），不含任何逐抽记录。
"""
from __future__ import annotations

import gzip
import json
import re
import time
from pathlib import Path

REGION_CN = {"android": "安卓", "ios": "苹果", "uo": "渠道"}


def _dir() -> Path:
    """用户汇总档目录：放在 GsCore 资源目录下，重装/更新插件都不会丢。"""
    from . import store

    return store.data_dir() / "users"


def account_key(region: str | None, uid: int | str) -> str:
    """(区服, UID) → 存档键；region 为空时退回旧版裸 UID。"""
    reg = re.sub(r"[^a-zA-Z0-9_-]", "", str(region or "").strip().lower())
    num = str(uid or "").strip()
    return f"{reg}:{num}" if reg and num else num


def split_account(key: int | str | None) -> tuple[str, str]:
    """存档键 → (region, uid)；旧版裸 UID 的 region 为空串。"""
    text = str(key or "").strip()
    if ":" in text:
        region, uid = text.split(":", 1)
        return region, uid
    return "", text


def _safe_name(value: str) -> str:
    """单级文件名安全化：禁止分隔符、控制字符和纯点号。"""
    text = re.sub(r"[^0-9A-Za-z._-]", "_", str(value or "")).strip(".")
    return text or "_"


def path_for(uid: int | str) -> Path:
    region, num = split_account(uid)
    num = _safe_name(num)
    if region:
        return _dir() / _safe_name(region) / f"{num}.json.gz"
    return _dir() / f"{num}.json.gz"


def _legacy_path(num: str) -> Path:
    return _dir() / f"{_safe_name(num)}.json.gz"


def _adopt_legacy(path: Path, region: str, num: str) -> None:
    """把旧版裸 UID 文件复制到区服路径（不删旧文件，避免误伤另一个区服）。"""
    if not region or path.is_file():
        return
    # 已经有一个区服接过这个旧文件时，别的区服不要再继承同一份数据
    for other in _dir().glob(f"*/{num}.json.gz"):
        if other != path:
            return
    legacy = _legacy_path(num)
    if not legacy.is_file():
        return
    try:
        doc = json.loads(gzip.decompress(legacy.read_bytes()))
        doc["region"] = region
        doc["uid"] = str(num)
        doc["account"] = account_key(region, num)
        from . import atomic

        atomic.write_bytes(
            path,
            gzip.compress(json.dumps(doc, ensure_ascii=False).encode("utf-8"), 6),
        )
    except Exception:
        pass


def save(uid: int | str, model: dict, raw_meta: dict | None = None) -> Path:
    raw_meta = dict(raw_meta or {})
    region, num = split_account(uid)
    path = path_for(uid)
    _adopt_legacy(path, region, num)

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
    path.parent.mkdir(parents=True, exist_ok=True)
    if region:
        raw_meta["region"] = region
        raw_meta["region_cn"] = REGION_CN.get(region, region)
        raw_meta["uid"] = str(num)
        raw_meta["account"] = account_key(region, num)
    doc = {
        "version": 1,
        "uid": str(num),
        "account": account_key(region, num),
        "region": region,
        "saved_at": int(time.time()),
        "model": model,
        "meta": raw_meta,
    }
    blob = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    from . import atomic

    atomic.write_bytes(path, gzip.compress(blob, 6))
    return path


def _read(uid: int | str) -> dict | None:
    region, num = split_account(uid)
    path = path_for(uid)
    if not path.is_file() and region:
        _adopt_legacy(path, region, num)
    if not path.is_file():
        return None
    try:
        return json.loads(gzip.decompress(path.read_bytes()))
    except Exception:
        return None


def load(uid: int | str) -> dict | None:
    doc = _read(uid)
    if not doc:
        return None
    model = doc.get("model") or None
    if isinstance(model, dict):
        model["_saved_at"] = doc.get("saved_at") or 0
    return model


def load_prev(uid: int | str, year: int | str) -> dict | None:
    """读取跨年保留的上一年度详细年卡模型（返回副本，避免污染归档）。"""
    try:
        want = int(year)
    except (TypeError, ValueError):
        return None
    if not want:
        return None
    meta = load_meta(uid) or {}
    prev = meta.get("prev_model")
    if not isinstance(prev, dict):
        return None
    try:
        if int(prev.get("year") or 0) != want:
            return None
    except (TypeError, ValueError):
        return None
    out = json.loads(json.dumps(prev))
    if not out.get("_saved_at") and meta.get("prev_saved_at"):
        try:
            out["_saved_at"] = int(meta["prev_saved_at"])
        except (TypeError, ValueError):
            pass
    return out


def load_meta(uid: int | str) -> dict:
    """读取 meta（日常数据等）。"""
    doc = _read(uid) or {}
    return doc.get("meta") or {}


def info(uid: int | str) -> dict:
    doc = _read(uid) or {}
    if not doc:
        return {}
    region, num = split_account(uid)
    return {"saved_at": doc.get("saved_at", 0),
            "size": path_for(uid).stat().st_size,
            "name": (doc.get("model") or {}).get("name", ""),
            "region": region or str(doc.get("region") or ""),
            "uid": str(num)}


def list_all() -> list[dict]:
    out = []
    d = _dir()
    if not d.is_dir():
        return out
    for p in sorted(d.rglob("*.json.gz")):
        rel = p.relative_to(d)
        if len(rel.parts) >= 2:
            region = rel.parts[0]
            num = p.name[:-8]
        else:
            region = ""
            num = p.name[:-8]
        account = account_key(region, num)
        out.append({"account": account, "region": region, "uid": num, **info(account)})
    return out


def total_size() -> int:
    d = _dir()
    if not d.is_dir():
        return 0
    return sum(p.stat().st_size for p in d.rglob("*.json.gz"))


def update_meta(uid: int | str, patch: dict) -> bool:
    """只改 meta（不动 model），用于后台整理抽卡记录。"""
    model = load(uid)                  # load() 返回的就是 model 本体
    if not model:
        return False
    meta = load_meta(uid) or {}
    meta.update(patch or {})
    save(uid, model, meta)
    return True


def update_meta_preserve_saved_at(uid: int | str, patch: dict) -> bool:
    """只改 meta，保持原文档 saved_at（年度快照批处理用，不伪造数据时间）。"""
    doc = _read(uid)
    if not doc:
        return False
    meta = doc.get("meta") or {}
    meta.update(patch or {})
    doc["meta"] = meta
    try:
        path = path_for(uid)
        path.parent.mkdir(parents=True, exist_ok=True)
        blob = json.dumps(doc, ensure_ascii=False).encode("utf-8")
        from . import atomic

        atomic.write_bytes(path, gzip.compress(blob, 6))
        return True
    except Exception:
        return False

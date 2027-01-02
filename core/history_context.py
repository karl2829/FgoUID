# -*- coding: utf-8 -*-
"""概率历史模型使用的固定上下文读取（DB 卡池/从者、抽数、自选配置）。"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import game_year
from .db import _conn
from .gacha_featured import load as load_featured


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _ids(value) -> set[int]:
    if isinstance(value, (set, list, tuple)):
        raw = value
    else:
        try:
            raw = json.loads(value or "[]")
        except (TypeError, ValueError):
            return set()
    if not isinstance(raw, (list, tuple, set)):
        return set()
    out = set()
    for x in raw:
        try:
            out.add(int(x))
        except (TypeError, ValueError):
            continue
    return out


def _normal_cat(value: object) -> str:
    text = str(value or "")
    return "常驻" if text in ("圣晶石常驻", "常驻") else text


def _parse_local(value: object) -> int:
    text = str(value or "").strip()
    if not text:
        return 0
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return int(time.mktime(time.strptime(text, fmt)))
        except Exception:
            pass
    return 0


def _load_context() -> tuple[dict[int, str], list[dict], dict[int, int]]:
    """读取五星名称、CN 卡池元数据和游戏年度起点。"""
    five: dict[int, str] = {}
    pools: list[dict] = []
    con = _conn()
    try:
        for r in con.execute(
                "SELECT id, name_cn FROM servant_entities WHERE rarity=5"):
            try:
                five[int(r["id"])] = str(r["name_cn"] or "")
            except (TypeError, ValueError, KeyError):
                continue
        rows = con.execute(
            "SELECT id, name, gacha_type, started_at, ended_at, featured, available"
            " FROM gacha_names WHERE COALESCE(region,'CN')='CN'").fetchall()
        for r in rows:
            try:
                gid = int(r["id"])
            except (TypeError, ValueError):
                continue
            pools.append({
                "id": gid,
                "name": str(r["name"] or ""),
                "gacha_type": str(r["gacha_type"] or ""),
                "started_at": _int(r["started_at"]),
                "ended_at": _int(r["ended_at"]),
                "featured": _ids(r["featured"]),
                "available": _ids(r["available"]),
            })
    finally:
        con.close()
    try:
        for gid, sids in load_featured().items():
            for p in pools:
                if int(p["id"]) == int(gid):
                    p["featured"] = {int(x) for x in sids}
                    break
    except Exception:
        pass
    return five, pools, game_year.newyear_starts()


def _gacha_nums(meta: dict) -> dict[int, int]:
    sync = (meta or {}).get("sync") or {}
    out: dict[int, int] = {}
    for k, v in (sync.get("nums") or {}).items():
        try:
            gid, n = int(k), int(v or 0)
        except (TypeError, ValueError):
            continue
        if gid and n > 0:
            out[gid] = n
    for row in sync.get("gacha_raw") or []:
        if not isinstance(row, dict):
            continue
        try:
            gid = int(row.get("gachaId") or 0)
            n = int(row.get("num") or 0)
        except (TypeError, ValueError):
            continue
        if gid and n > 0:
            out.setdefault(gid, n)
    return out


def _raw_pool_times(meta: dict) -> dict[int, int]:
    out: dict[int, int] = {}
    for row in ((meta or {}).get("sync") or {}).get("gacha_raw") or []:
        if not isinstance(row, dict):
            continue
        try:
            gid = int(row.get("gachaId") or 0)
            ts = int(row.get("createdAt") or row.get("openedAt") or 0)
        except (TypeError, ValueError):
            continue
        if gid and ts > 0:
            out.setdefault(gid, ts)
    return out


def _load_categories(sids: set[int]) -> dict[int, str]:
    out: dict[int, str] = {}
    try:
        con = _conn()
        try:
            rows = con.execute(
                "SELECT id, gacha FROM servant_entities WHERE rarity=5").fetchall()
            for r in rows:
                try:
                    sid = int(r["id"])
                except (TypeError, ValueError):
                    continue
                if sid in sids:
                    out[sid] = _normal_cat(r["gacha"])
        finally:
            con.close()
    except Exception:
        pass
    return out


def _pick_windows() -> dict[int, dict]:
    """年度自选配置（含窗口 / eligible / 赠送名单）。"""
    path = Path(__file__).resolve().parent.parent / "overrides" / "year_pick.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out: dict[int, dict] = {}
    for key, val in (raw or {}).items():
        if not str(key).isdigit() or not isinstance(val, dict):
            continue
        y = int(key)
        try:
            cnt = int(val.get("count") or 0)
        except (TypeError, ValueError):
            cnt = 0
        out[y] = {
            "count": cnt,
            "start": _parse_local(val.get("start")),
            "end": _parse_local(val.get("end")),
            "permanent": bool(val.get("permanent")),
            "eligible": {int(x) for x in (val.get("eligible") or [])
                         if str(x).isdigit()},
            "gift_servants": {int(x) for x in (val.get("gift_servants") or [])
                              if str(x).isdigit()},
        }
    return out

# -*- coding: utf-8 -*-
"""UP 名单人工补录：``overrides/gacha_featured.json`` 的统一读取。

年度记录与最近抽卡记录共用同一份补录表；空数组不生效（不能清空 DB 名单）。
"""
from __future__ import annotations

import json
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
OVERRIDE_PATH = PKG / "overrides" / "gacha_featured.json"


def load(path: Path | str | None = None) -> dict[int, set[int]]:
    """读取补录表 → ``{gachaId: {svtId}}``；文件缺失/格式错误时返回空表。"""
    out: dict[int, set[int]] = {}
    target = Path(path) if path else OVERRIDE_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return out
    if not isinstance(data, dict):
        return out
    for key, ids in data.items():
        try:
            gid = int(key)
        except (TypeError, ValueError):
            continue
        if not isinstance(ids, list) or not ids:
            continue
        feats = set()
        for x in ids:
            try:
                feats.add(int(x))
            except (TypeError, ValueError):
                continue
        if feats:
            out[gid] = feats
    return out

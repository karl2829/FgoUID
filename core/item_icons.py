# -*- coding: utf-8 -*-
"""道具图标的统一缓存名。

同一张道具图标可能被「我的道具 / 从者素材 / 素材掉落 / 关卡配置 / 档案 / 周常」
等多张卡引用。此前各卡用 ``item_<id>.png``、``item_<id>_<hash>.png``、
``matitem_<id>_<hash>.png`` 等多套名字，同一 URL 会重复占用缓存。

统一规则：**只按图标 URL 的 sha1 前 12 位命名**，与道具 ID、卡种无关::

    item_<sha1(url)[:12]>.png

这样同一 URL 在任意卡里都是同一个缓存文件，也方便 manifest / 预热去重。
"""
from __future__ import annotations

import hashlib
import sqlite3
from functools import lru_cache

from .db import DB_PATH

DEFAULT_URL = "https://static.atlasacademy.io/JP/Items/{}.png"


def cache_name(url: str, fallback_url: str = "") -> str:
    """道具图标 URL → 统一缓存名；无 URL 返回空串。"""
    u = str(url or fallback_url or "").strip()
    if not u:
        return ""
    return f"item_{hashlib.sha1(u.encode('utf-8')).hexdigest()[:12]}.png"


@lru_cache(maxsize=8)
def _table_for(mtime_ns: int) -> dict[int, str]:
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        return {int(iid): str(icon or "")
                for iid, icon in con.execute("SELECT id, icon FROM item_names")}
    except sqlite3.Error:
        return {}
    finally:
        con.close()


def _table() -> dict[int, str]:
    try:
        mtime = DB_PATH.stat().st_mtime_ns if DB_PATH.exists() else 0
    except OSError:
        mtime = 0
    return _table_for(mtime)


def url_for_id(item_id: int, *, fallback: bool = True) -> str:
    """取 item_names 记录的图标 URL；缺省时退回 Atlas 的 JP Items/{id}.png。"""
    try:
        iid = int(item_id)
    except (TypeError, ValueError):
        return ""
    url = _table().get(iid) or ""
    if not url and fallback:
        url = DEFAULT_URL.format(iid)
    return url


def asset_for_id(item_id: int) -> str:
    return cache_name(url_for_id(item_id))

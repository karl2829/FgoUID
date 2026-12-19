# -*- coding: utf-8 -*-
"""QQ ↔ FGO 账号（区服:UID）绑定与汇总档读取。

FGO 的 UID 只在同一区服内唯一：安卓官服和苹果官服可能出现相同 UID，
所以绑定值统一存 ``android:100`` / ``ios:100`` / ``uo:100``。
旧版裸 UID 绑定仍能读，重新登录/刷新后会自动升级为区服键。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from . import userprofile
from .userprofile import account_key, split_account


_INDEX_LOCK = threading.Lock()


def _index() -> Path:
    return userprofile._dir() / "index.json"


def _load_index() -> dict:
    idx = _index()
    if not idx.is_file():
        return {}
    try:
        return json.loads(idx.read_text(encoding="utf-8"))
    except Exception:
        return {}


def bind(qq: str, uid: int | str, region: str = "") -> None:
    """绑定 QQ → 账号键；传了 region 就存区服键，否则保留旧版裸 UID。"""
    from . import atomic

    text = str(uid or "").strip()
    if ":" in text:
        reg, num = text.split(":", 1)
        key = account_key(reg, num)
    else:
        key = account_key(region, text) if region else text
    with _INDEX_LOCK:
        idx = _load_index()
        idx[str(qq)] = key
        atomic.write_text(_index(), json.dumps(idx, ensure_ascii=False, indent=2))


def unbind(qq: str) -> bool:
    from . import atomic

    with _INDEX_LOCK:
        idx = _load_index()
        if str(qq) not in idx:
            return False
        idx.pop(str(qq))
        atomic.write_text(_index(), json.dumps(idx, ensure_ascii=False, indent=2))
        return True


def uid_of(qq: str) -> str | None:
    """QQ → 账号键（``region:uid``，旧版可能是裸 UID）。

    .. note:: 名字保留 ``uid_of`` 兼容旧调用；它返回的是**账号键**，
       展示 UID 请用 ``display_uid_of``，区服用 ``region_of``。
    """
    return _load_index().get(str(qq))


def account_of(qq: str) -> str | None:
    return uid_of(qq)


def region_of(qq: str) -> str:
    return split_account(uid_of(qq))[0]


def display_uid_of(qq: str) -> str:
    return split_account(uid_of(qq))[1]


def model_of(qq: str) -> dict | None:
    uid = uid_of(qq)
    if not uid:
        return None
    return userprofile.load(uid)

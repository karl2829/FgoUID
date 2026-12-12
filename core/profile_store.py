# -*- coding: utf-8 -*-
"""QQ ↔ FGO UID 绑定与汇总档读取。

另存一份「群登记」：已绑定 QQ 在哪个群用过 fgo 指令（抽卡排行用）。
只记 QQ / 群号 / 最近活跃时间，不记指令内容。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import userprofile

GROUP_TOUCH_SEC = 6 * 3600      # 同一个 QQ/群 6 小时内不重复写盘
GROUP_TTL_DAYS = 180            # 群登记 180 天不活跃就过期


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


def bind(qq: str, uid: int) -> None:
    idx = _load_index()
    idx[str(qq)] = str(uid)
    p = _index()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")


def unbind(qq: str) -> bool:
    idx = _load_index()
    if str(qq) not in idx:
        return False
    idx.pop(str(qq))
    p = _index()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def uid_of(qq: str) -> str | None:
    return _load_index().get(str(qq))


def model_of(qq: str) -> dict | None:
    uid = uid_of(qq)
    if not uid:
        return None
    return userprofile.load(uid)


# ---------------------------------------------------------------- 群登记

def _groups_path() -> Path:
    return userprofile._dir() / "groups.json"


def _load_groups() -> dict:
    p = _groups_path()
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_groups(data: dict) -> None:
    p = _groups_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    try:
        p.chmod(0o600)
    except OSError:
        pass


def touch_group(qq: str, gid: str, ts: int | None = None) -> bool:
    """登记「已绑定 QQ 在本群用过 fgo 指令」；6 小时内不重复写盘。

    只登记绑定过的 QQ（排行也只认这些），未绑定的 QQ 直接忽略。
    返回是否真的写了盘。
    """
    qq, gid = str(qq or ""), str(gid or "")
    if not qq.isdigit() or not gid or gid in ("0", "None"):
        return False
    if not uid_of(qq):
        return False
    now = int(ts or time.time())
    data = _load_groups()
    members = data.setdefault(gid, {})
    if now - int(members.get(qq) or 0) < GROUP_TOUCH_SEC:
        return False
    members[qq] = now
    cutoff = now - GROUP_TTL_DAYS * 86400
    data[gid] = {k: v for k, v in members.items() if int(v or 0) >= cutoff}
    _save_groups(data)
    return True


def group_members(gid: str) -> dict[str, int]:
    """本群 180 天内活跃的已绑定 QQ → 最近活跃时间。"""
    members = _load_groups().get(str(gid or "")) or {}
    cutoff = int(time.time()) - GROUP_TTL_DAYS * 86400
    return {str(qq): int(ts or 0) for qq, ts in members.items()
            if str(qq).isdigit() and int(ts or 0) >= cutoff}

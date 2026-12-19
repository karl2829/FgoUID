# -*- coding: utf-8 -*-
"""管理员判定：只认 GsCore 的 masters（core 配置）里的 QQ 号。

注意：``FGOUID_WHITELIST_UIDS``（旧名 ``FGOUID_REMEMBER_UIDS``）是「记住登录」白名单，不是管理员白名单。
"""
from __future__ import annotations

from functools import wraps


def is_admin_uid(uid: str | int | None) -> bool:
    """按 QQ/UID 判断管理员：只认 GsCore config 的 masters。"""
    uid = str(uid or "").strip()
    if not uid:
        return False
    try:
        from gsuid_core.config import core_config

        masters = [str(m) for m in (core_config.get_config("masters") or [])]
        return uid in masters
    except Exception:
        return False


def is_admin(ev) -> bool:
    return is_admin_uid(getattr(ev, "user_id", ""))


def admin_only(func):
    """只响应管理员；非管理员回一句提示。"""
    @wraps(func)
    async def wrapper(bot, ev, *args, **kwargs):
        if not is_admin(ev):
            return await bot.send("仅管理员可用（在 GsCore 配置的 masters 里添加你的 QQ）。")
        return await func(bot, ev, *args, **kwargs)

    return wrapper

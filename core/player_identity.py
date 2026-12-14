# -*- coding: utf-8 -*-
"""玩家身份块：御主名 + 游戏 UID + 中意从者头像。

「我的羁绊」「我的从者」共用；数据来自汇总档 model（``name`` / ``push``），
UID 用登录快照的 ``userId``，不是好友码。
"""
from __future__ import annotations

import html as _html

from . import nickname
from .userprofile import REGION_CN, split_account


def build(profile: dict | None, uid: int | str = "") -> dict:
    profile = profile or {}
    push = profile.get("push") or {}
    raw_name = str(profile.get("name") or "未知御主")
    region, num = split_account(uid)
    return {
        "name": nickname.plain(raw_name),
        "name_html": nickname.to_html(raw_name),
        "uid": num or "未知",
        "region": region,
        "region_cn": REGION_CN.get(region, ""),
        "face": str(push.get("face") or ""),
        "face_url": str(push.get("face_url") or ""),
        "push_name": str(push.get("name") or ""),
    }


def block(owner: dict | None, show_push: bool = True) -> str:
    o = owner or {}
    name = o.get("name_html") or _html.escape(str(o.get("name") or "未知御主"))
    uid = _html.escape(str(o.get("uid") or "未知"))
    region_cn = _html.escape(str(o.get("region_cn") or ""))
    face = str(o.get("face") or "")
    img = (f'<img src="../assets/{_html.escape(face)}">' if face
           else '<div class="owner-no">?</div>')
    push = (_html.escape(str(o.get("push_name"))) if o.get("push_name")
            else "未设置")
    tail = f'<div class="owner-push">中意从者 · {push}</div>' if show_push else ""
    uid_line = f"UID {uid}" + (f" · {region_cn}" if region_cn else "")
    return (
        '<div class="owner">'
        f'<div class="owner-face">{img}</div>'
        '<div class="owner-tx">'
        f'<div class="owner-name">{name}</div>'
        f'<div class="owner-uid">{uid_line}</div>'
        '</div>'
        f'{tail}'
        '</div>'
    )

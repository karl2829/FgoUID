# -*- coding: utf-8 -*-
"""玩家身份块：御主名 + 游戏 UID + 中意从者头像（无则御主头像兜底）。

「我的羁绊」「我的从者」等个人卡共用；数据来自汇总档 model（``name`` / ``push`` /
``gender``），UID 用登录快照的 ``userId``，不是好友码。
没设置中意从者时，按 ``userGame.genderType``（1 男 / 2 女）取本地主角头像
``assets/master_face_equip0000{1,2}.png``；性别缺失时默认男主头像，避免空头像。
"""
from __future__ import annotations

import html as _html

from . import nickname
from .userprofile import REGION_CN, split_account

MASTER_FACE_MALE = "master_face_equip00001.png"
MASTER_FACE_FEMALE = "master_face_equip00002.png"


def normalize_gender(value: object) -> str:
    """玩家性别：兼容 userGame.genderType（1 男 / 2 女）与中英文写法。"""
    s = str(value if value is not None else "").strip().lower()
    if s in ("2", "female", "f", "女", "女性"):
        return "female"
    if s in ("1", "male", "m", "男", "男性"):
        return "male"
    return ""


def master_face_for(gender: object = None) -> str:
    """无中意从者时的主角头像文件名；性别缺失默认男主头像。"""
    return MASTER_FACE_FEMALE if normalize_gender(gender) == "female" else MASTER_FACE_MALE


def push_face(profile: dict | None) -> tuple[str, str]:
    """返回 (头像文件名, 远程 URL)；无中意从者时回退御主头像（URL 为空，读本地随包图）。"""
    if profile is None:
        return "", ""
    profile = profile or {}
    push = profile.get("push") or {}
    face = str(push.get("face") or "")
    if face:
        return face, str(push.get("face_url") or "")
    return master_face_for(profile.get("gender")), ""


def build(profile: dict | None, uid: int | str = "") -> dict:
    raw_profile = profile
    profile = profile or {}
    push = profile.get("push") or {}
    raw_name = str(profile.get("name") or "未知御主")
    region, num = split_account(uid)
    face, face_url = push_face(raw_profile)
    return {
        "name": nickname.plain(raw_name),
        "name_html": nickname.to_html(raw_name),
        "uid": num or "未知",
        "region": region,
        "region_cn": REGION_CN.get(region, ""),
        "gender": normalize_gender(profile.get("gender")),
        "face": face,
        "face_url": face_url,
        "face_fallback": not bool(str(push.get("face") or "")),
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

# -*- coding: utf-8 -*-
"""自用登录：存 access_key（不是密码），会话失效时免扫码续期。

设计边界（重要）：
- **只服务部署者本人**：没有任何指令入口，插件也不会要求用户输入任何凭据；
- 密码只在 `tools/self_login.py` 里用一次，本模块从不接触密码；
- 存的只有 `access_key`（约 30 天）、区服、UID，文件在仓库外、权限 600；
- 单账号绑定：凭据里的游戏 UID 必须和当前绑定的档案一致，否则拒绝续期；
- 续期失败一律返回 `None`，由调用方退回「需要重新登录」的老流程。

环境变量：
- `FGOUID_SELF_LOGIN=off`：总开关，关掉后完全按老逻辑走；
- `FGOUID_SELF_LOGIN_CRED`：凭据文件路径（默认 `~/.config/fgouid/credentials.json`）。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import login

CRED_ENV = "FGOUID_SELF_LOGIN_CRED"
DISABLE_ENV = "FGOUID_SELF_LOGIN"
DEFAULT_NAME = "credentials.json"


def path() -> Path:
    custom = os.environ.get(CRED_ENV, "").strip()
    if custom:
        return Path(custom).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME", "").strip() or str(Path.home() / ".config")
    return Path(base) / "fgouid" / DEFAULT_NAME


def disabled() -> bool:
    return os.environ.get(DISABLE_ENV, "").strip().lower() in {"0", "off", "false", "no"}


def _mask(value: str) -> str:
    value = (value or "").strip()
    if len(value) <= 4:
        return "*" * len(value)
    return value[:2] + "*" * (len(value) - 4) + value[-2:]


def load() -> dict | None:
    """读凭据记录；任何异常都当作「没有配置」。"""
    file = path()
    if not file.is_file():
        return None
    try:
        rec = json.loads(file.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(rec, dict):
        return None
    if not str(rec.get("qq") or "").strip():
        return None
    if not str(rec.get("access_key") or "").strip():
        return None
    return rec


def save(rec: dict) -> Path:
    """原子写入 0600 文件；只允许写本模块认识的字段。"""
    file = path()
    file.parent.mkdir(parents=True, exist_ok=True)
    keep = ("qq", "bili_uid", "username", "uname", "nickname", "access_key",
            "region", "game_uid", "saved_at")
    data = {k: rec[k] for k in keep if k in rec}
    data["saved_at"] = int(data.get("saved_at") or time.time())
    tmp = file.with_name(file.name + ".tmp")
    tmp.write_bytes(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
    try:
        os.chmod(tmp, 0o600)
        os.replace(tmp, file)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return file


def clear() -> bool:
    try:
        path().unlink(missing_ok=True)
        return True
    except OSError:
        return False


def available(qq: str | None = None) -> bool:
    """有没有可用配置（可按 QQ 过滤）。"""
    if disabled():
        return False
    rec = load()
    if not rec:
        return False
    return qq is None or str(rec.get("qq")) == str(qq)


def renew(qq: str, expected_uid: int | str | None = None,
          expected_region: str | None = None) -> dict | None:
    """用保存的 access_key 换一份新会话；失败返回 None，不抛异常。

    续期会顶掉手机上的游戏会话，所以「凭据和当前档案不是同一个号 / 同一个区服」时
    在发请求前就返回 None，避免白踢一次。
    """
    if disabled():
        return None
    rec = load()
    if not rec or str(rec.get("qq")) != str(qq):
        return None
    try:
        game_uid = int(rec.get("game_uid") or 0)
        if expected_uid and game_uid and int(expected_uid) != game_uid:
            return None          # 单账号绑定：凭据和当前档案必须同一个号
        region = str(rec.get("region") or "android")
        if expected_region and expected_region != region:
            return None          # 区服不一致：别用安卓会话去顶苹果账号
        sess = login.login_game(
            str(rec["access_key"]),
            str(rec.get("bili_uid") or ""),
            str(rec.get("nickname") or rec.get("uname") or ""),
            region,
        )
    except Exception:
        return None
    return sess or None


def status() -> dict:
    """给 CLI 用；不返回 access_key 本身。"""
    rec = load()
    if not rec:
        return {"configured": False, "path": str(path())}
    saved_at = int(rec.get("saved_at") or 0)
    return {
        "configured": True,
        "path": str(path()),
        "qq": _mask(str(rec.get("qq") or "")),
        "account": _mask(str(rec.get("username") or rec.get("uname") or "")),
        "region": rec.get("region") or "android",
        "game_uid": int(rec.get("game_uid") or 0),
        "saved_at": saved_at,
        "age_days": max(0, int((time.time() - saved_at) / 86400)) if saved_at else 0,
    }

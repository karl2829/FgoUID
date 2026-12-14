# -*- coding: utf-8 -*-
"""自用：B站账号密码登录，只在进程内换 access_key。

只被 `tools/self_login.py` 调用；插件运行路径（`__init__.py` / 其它 core 模块）
**不导入**本模块，也没有任何指令入口。

安全约定：
- 账号密码只在内存里用一次，不写文件、不写日志、不进异常信息；
- 换到的 `access_key` 由调用方决定怎么存（见 `core/self_login.py`）；
- 遇到官方安全验证（滑块 / 短信 / 风控）直接抛 `VerificationRequired`，**不重试、不绕过**。
"""
from __future__ import annotations

import base64
import time
import urllib.parse

from . import login

SDK_BASE = login.SDK_BASE
# 这些 code 表示「需要人机验证 / 风控」，不是密码错，脚本不能自动处理
_VERIFY_CODES = {"200000", "200001", "200005", "200006", "200007", "86154"}
_CIPHER_PATH = "/api/external/issue/cipher/v3"
_LOGIN_PATH = "/api/external/login/v3"


class VerificationRequired(RuntimeError):
    """官方要求人机验证（滑块 / 短信等），脚本不能也不应该自动完成。"""


class PasswordLoginFailed(RuntimeError):
    """账号密码登录没成功（网络、参数或账号问题）。"""


def _sdk_post(path: str, extra: dict) -> dict:
    """给 SDK 的账号类接口发一次签名请求。"""
    profile = login.profile()
    params = {k: str(v) for k, v in profile["sdk_base"].items()}
    params["timestamp"] = str(int(time.time() * 1000))
    params["domain"] = urllib.parse.urlsplit(SDK_BASE).hostname
    params.update({k: str(v) for k, v in extra.items()})
    params["sign"] = login._md5(
        "".join(params[k] for k in sorted(params)) + profile["sdk_key"])
    try:
        root = login._decode(login._post(f"{SDK_BASE}{path}", params))
    except Exception:
        raise PasswordLoginFailed("连不上 B站 账号服务，稍后再试") from None
    finally:
        params.clear()
    if not isinstance(root, dict):
        raise PasswordLoginFailed("账号服务响应格式异常")
    return root


def _encrypt(password: str, salt: str, pem: str) -> str:
    """RSA/PKCS#1 v1.5 加密 (salt + password)，返回 base64。"""
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import padding
    except ImportError:  # pragma: no cover - 只在缺依赖时触发
        raise PasswordLoginFailed("缺少 cryptography，请先 pip install cryptography") from None
    try:
        key = serialization.load_pem_public_key(pem.encode("utf-8"))
        size = getattr(key, "key_size", 0)
        if size < 1024 or size > 4096:
            raise ValueError("key size")
        blob = key.encrypt((salt + password).encode("utf-8"), padding.PKCS1v15())
        return base64.b64encode(blob).decode("ascii")
    except PasswordLoginFailed:
        raise
    except Exception:
        raise PasswordLoginFailed("账号加密参数异常") from None


def _cipher(password: str) -> str:
    root = _sdk_post(_CIPHER_PATH, {"cipher_type": "bili_login_rsa"})
    if str(root.get("code")) != "0":
        raise PasswordLoginFailed("取加密参数失败")
    pem, salt = root.get("cipher_key"), root.get("hash")
    if not isinstance(pem, str) or not isinstance(salt, str) or not pem or not salt:
        raise PasswordLoginFailed("加密参数缺失")
    return _encrypt(password, salt, pem)


def _authorized(root: dict) -> dict:
    uid, key = root.get("uid"), root.get("access_key")
    if not str(uid or "").isdigit() or not isinstance(key, str) or not 0 < len(key) <= 4096:
        raise PasswordLoginFailed("响应里没有 uid/access_key")
    out = {"uid": str(uid), "access_key": key}
    for field in ("uname", "username"):
        name = root.get(field)
        if isinstance(name, str) and name:
            out["uname"] = name
            break
    return out


def login_with_password(account: str, password: str) -> dict:
    """账号密码换 access_key。返回 {uid, access_key, uname?}。

    密码只在本函数内使用；调用方不应把它写进任何持久化结构。
    """
    account = (account or "").strip()
    if not account or not password or len(password) > 256 or len(account) > 256:
        raise PasswordLoginFailed("账号或密码格式不对")
    cipher = _cipher(password)
    for _ in range(3):
        root = _sdk_post(_LOGIN_PATH, {"user_id": account, "pwd": cipher})
        code = str(root.get("code"))
        if code == "0":
            return _authorized(root)
        if code in _VERIFY_CODES:
            raise VerificationRequired("官方要求安全验证（滑块 / 短信），需要在手机上完成后重试")
        if code == "-662":
            # 服务器换了公钥 / 盐：优先用响应里的参数重算，没有就重新申请
            pem, salt = root.get("cipher_key"), root.get("hash")
            if isinstance(pem, str) and isinstance(salt, str) and pem and salt:
                cipher = _encrypt(password, salt, pem)
            else:
                cipher = _cipher(password)
            continue
        if code == "60010":
            cipher = _cipher(password)
            continue
        raise PasswordLoginFailed(f"登录失败（code={code}）")
    raise PasswordLoginFailed("登录失败（重试次数用尽）")

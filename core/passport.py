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
# 这些 code 表示「需要人机验证 / 风控」，不是密码错
_CAPTCHA_CODES = {"200000", "200001", "200005", "200006", "200007"}
_VERIFY_CODES = _CAPTCHA_CODES | {"86154"}
_CIPHER_PATH = "/api/external/issue/cipher/v3"
_LOGIN_PATH = "/api/external/login/v3"


class VerificationRequired(RuntimeError):
    """官方要求人机验证（滑块 / 短信等），脚本不能也不应该自动完成。"""


class CaptchaRequired(VerificationRequired):
    """游戏 SDK 要求完成一次在线 geetest 验证码；`code` 决定挑战接口。"""

    def __init__(self, code: str):
        self.code = str(code)
        super().__init__(f"官方要求安全验证（code={self.code}），需要完成页面验证码")


class PasswordLoginFailed(RuntimeError):
    """账号密码登录没成功（网络、参数或账号问题）。"""


def _captcha_text(value: object, limit: int = 1024) -> bool:
    return isinstance(value, str) and 1 <= len(value) <= limit and value.isascii()


def start_captcha(code: str) -> dict:
    """按 login/v3 的验证码 code 取一次 geetest 挑战参数（不需要账号密码）。

    code=200006 → /api/external/start_captcha/v3（captcha_type=geetest，带 ctoken）
    其余验证码 code → /api/client/start_captcha（captcha_type="1"，带 gt_user_id）
    返回 {"type","gt","challenge","token"}，token 对应 ctoken / gt_user_id。
    """
    code = str(code or "")
    if code == "200006":
        root = _sdk_post("/api/external/start_captcha/v3",
                         {"captcha_category": "acctAntiFraud"})
        ctype = "geetest"
    elif code in _CAPTCHA_CODES:
        root = _sdk_post("/api/client/start_captcha", {"version": "1"})
        ctype = "1"
    else:
        raise VerificationRequired("官方要求的安全验证类型暂不支持在页面完成")
    if str(root.get("code")) != "0" or str(root.get("captcha_type")) != ctype:
        raise VerificationRequired("获取安全验证参数失败")
    if ctype == "1" and str(root.get("gs")) != "1":
        raise VerificationRequired("安全验证类型不支持在页面完成")
    token_key = "gt_user_id" if ctype == "1" else "ctoken"
    gt, challenge, token = (root.get(k) for k in ("gt", "challenge", token_key))
    if not all(_captcha_text(v) for v in (gt, challenge, token)):
        raise VerificationRequired("安全验证参数异常")
    return {"type": ctype, "gt": gt, "challenge": challenge, "token": token}


def build_verification(captcha_type: str, token: str, challenge: str,
                       validate: str, seccode: str) -> dict:
    """把页面 geetest 结果组装成 login/v3 的验证字段（不完整直接拒绝）。"""
    captcha_type = str(captcha_type or "")
    if captcha_type not in {"geetest", "1"}:
        raise PasswordLoginFailed("验证类型不支持")
    vals = {"token": token, "challenge": challenge, "validate": validate, "seccode": seccode}
    if not all(_captcha_text(v) for v in vals.values()):
        raise PasswordLoginFailed("验证参数不完整")
    out = {"captcha_type": captcha_type, "ctoken": vals["token"],
           "challenge": vals["challenge"], "validate": vals["validate"],
           "seccode": vals["seccode"]}
    if captcha_type == "1":
        out["gt_user_id"] = vals["token"]
    return out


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


def login_with_password(account: str, password: str,
                        verification: dict | None = None) -> dict:
    """账号密码换 access_key。返回 {uid, access_key, uname?}。

    ``verification`` 是页面 geetest 结果（由 ``build_verification`` 生成）：
    为 None 时遇到验证码抛 ``CaptchaRequired(code)``；已带验证字段仍失败时只抛
    ``VerificationRequired``，不再要求第二次验证码（不循环）。
    密码只在本函数内使用；调用方不应把它写进任何持久化结构。
    """
    account = (account or "").strip()
    if not account or not password or len(password) > 256 or len(account) > 256:
        raise PasswordLoginFailed("账号或密码格式不对")
    fields: dict[str, str] = {}
    if verification is not None:
        if not isinstance(verification, dict):
            raise PasswordLoginFailed("验证参数格式不对")
        allowed = ("captcha_type", "ctoken", "gt_user_id", "challenge", "validate", "seccode")
        for key in allowed:
            val = verification.get(key)
            if val in (None, ""):
                continue
            if not _captcha_text(val):
                raise PasswordLoginFailed("验证参数格式不对")
            fields[key] = val
        need = ("captcha_type", "ctoken", "challenge", "validate", "seccode")
        if not all(fields.get(k) for k in need):
            raise PasswordLoginFailed("验证参数不完整")
    cipher = _cipher(password)
    for _ in range(3):
        extra = {"user_id": account, "pwd": cipher}
        extra.update(fields)
        root = _sdk_post(_LOGIN_PATH, extra)
        code = str(root.get("code"))
        if code == "0":
            return _authorized(root)
        if code in _CAPTCHA_CODES:
            if fields:
                raise VerificationRequired("安全验证未通过，请重新发起登录")
            raise CaptchaRequired(code)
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

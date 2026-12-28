# -*- coding: utf-8 -*-
"""账号密码网页登录（白名单）：一次性 token、验证码流程、页面渲染。

- 指令在 `commands/login_import.py::fgo_password_login` 生成 token 并发链接；
- 页面与接口挂在 GsCore 的 FastAPI app 上（同上一个插件的 `/waves/i/{token}` 做法）；
- 本模块不导入 GsCore，方便单测；`base_url()` 只在未配置环境变量时尝试读 GsCore 配置；
- 密码只在 `submit()` 的调用栈内存里用一次：不落盘、不进日志、不回显。
"""
from __future__ import annotations

import os
import secrets
import threading
import time
from pathlib import Path

from . import passport, self_login

LOGIN_URL_ENV = "FGOUID_LOGIN_URL"
REDIRECT_ENV = "FGOUID_LOGIN_REDIRECT"
DEFAULT_REDIRECT = "https://github.com/karl2829/FgoUID"
TOKEN_TTL = 600
MAX_TOKENS = 20
MAX_SUBMITS = 5
REGIONS = ("android", "ios", "uo")
REGION_CN = {"android": "安卓", "ios": "苹果", "uo": "渠道"}

_WEB_DIR = Path(__file__).resolve().parent.parent / "web"
_SESSIONS: dict[str, dict] = {}
_LOCK = threading.Lock()


def base_url() -> str:
    """页面基址：优先 `FGOUID_LOGIN_URL`，否则回退 GsCore 的 HOST/PORT。"""
    value = (os.environ.get(LOGIN_URL_ENV) or "").strip()
    if not value:
        try:
            from gsuid_core.config import core_config

            host = str(core_config.get_config("HOST") or "localhost")
            port = str(core_config.get_config("PORT") or "8765")
        except Exception:
            host, port = "localhost", "8765"
        value = f"http://{host}:{port}"
    if not value.startswith(("http://", "https://")):
        value = "http://" + value
    return value.rstrip("/")


def redirect_url() -> str:
    return (os.environ.get(REDIRECT_ENV) or "").strip() or DEFAULT_REDIRECT


def link_for(token: str) -> str:
    return f"{base_url()}/fgo/i/{token}"


def _purge_locked(now: float) -> None:
    for tok, state in list(_SESSIONS.items()):
        if now > state["expires"] and not state["lock"].locked():
            _SESSIONS.pop(tok, None)


def _drop(token: str) -> None:
    with _LOCK:
        _SESSIONS.pop(token, None)


def create_token(qq: str, bot=None, quality: str = "") -> str:
    """生成一次性 token：清掉同 QQ 旧链接，超上限时淘汰最旧的。"""
    now = time.time()
    q = str(qq)
    with _LOCK:
        _purge_locked(now)
        for tok in [k for k, v in _SESSIONS.items() if v["qq"] == q]:
            _SESSIONS.pop(tok, None)
        if len(_SESSIONS) >= MAX_TOKENS:
            oldest = min(_SESSIONS, key=lambda k: _SESSIONS[k]["created"])
            _SESSIONS.pop(oldest, None)
        token = secrets.token_urlsafe(24)
        _SESSIONS[token] = {
            "qq": q, "created": now, "expires": now + TOKEN_TTL,
            "submits": 0, "captcha": None, "lock": threading.Lock(),
            "bot": bot, "quality": str(quality or ""),
        }
        return token


def get_state(token: str) -> dict | None:
    now = time.time()
    with _LOCK:
        _purge_locked(now)
        return _SESSIONS.get(str(token or ""))


def drop_token(token: str) -> None:
    _drop(token)


def _error(message: str, code: str = "error") -> dict:
    return {"status": "error", "code": code, "message": message}


def submit(token: str, account: object, password: object, region: object,
           remember: object, captcha: object = None) -> dict:
    """处理一次页面提交（同步，应放在线程里跑）。

    返回：
    - `{"status": "captcha", "captcha": {type, gt, challenge, token}}`：需要过滑块；
    - `{"status": "ok", "auth": {...}, "qq", "remember", "region", "bot", "quality"}`：
      登录成功（`auth` 含 access_key，**只能留在服务端**，路由层不能把它回给页面）；
    - `{"status": "error", "message": ...}`：失败原因（不含密码）。
    """
    state = get_state(token)
    if not state:
        return _error("链接已失效，请重新私聊机器人发送 fgo账号密码登录", "expired")
    lock = state["lock"]
    if not lock.acquire(blocking=False):
        return _error("上一次提交还在处理，请稍候")
    try:
        if state.get("used") or time.time() > state["expires"]:
            _drop(token)
            return _error("链接已失效，请重新私聊机器人发送 fgo账号密码登录", "expired")
        if not self_login.remember_allowed(state["qq"]):
            _drop(token)
            return _error("该 QQ 不在白名单里，无法使用这个登录方式", "not_allowed")
        if state["submits"] >= MAX_SUBMITS:
            _drop(token)
            return _error("尝试次数过多，请重新私聊机器人获取链接", "too_many")
        account = account.strip() if isinstance(account, str) else ""
        if not (1 <= len(account) <= 256):
            return _error("账号格式不对")
        if not isinstance(password, str) or not (1 <= len(password) <= 256):
            return _error("密码格式不对")
        region = str(region or "android")
        if region not in REGIONS:
            region = "android"
        state["submits"] += 1

        if captcha is not None:
            pending = state.get("captcha")
            data = captcha if isinstance(captcha, dict) else {}
            ctype = str(data.get("type") or "")
            ctoken = str(data.get("token") or "")
            if not pending or ctype != pending["type"] or ctoken != pending["token"]:
                state["captcha"] = None
                return _error("安全验证已失效，请重新点击登录")
            try:
                verification = passport.build_verification(
                    ctype, ctoken, str(data.get("challenge") or ""),
                    str(data.get("validate") or ""), str(data.get("seccode") or ""))
                auth = passport.login_with_password(account, password, verification)
            except passport.VerificationRequired:
                state["captcha"] = None
                return _error("安全验证未通过，请重新点击登录再试")
            except passport.PasswordLoginFailed as err:
                state["captcha"] = None
                return _error(str(err))
            except Exception:
                state["captcha"] = None
                return _error("登录请求异常，请稍后重试")
        else:
            state["captcha"] = None
            try:
                auth = passport.login_with_password(account, password)
            except passport.CaptchaRequired as err:
                try:
                    info = passport.start_captcha(err.code)
                except passport.VerificationRequired:
                    return _error("需要短信或其他安全验证，暂时无法在网页完成")
                except Exception:
                    return _error("获取安全验证失败，请稍后重试")
                state["captcha"] = info
                return {"status": "captcha",
                        "captcha": {"type": info["type"], "gt": info["gt"],
                                    "challenge": info["challenge"],
                                    "token": info["token"]}}
            except passport.VerificationRequired:
                return _error("需要短信或其他安全验证，暂时无法在网页完成")
            except passport.PasswordLoginFailed as err:
                return _error(str(err))
            except Exception:
                return _error("登录请求异常，请稍后重试")

        state["used"] = True
        _drop(token)
        return {"status": "ok", "auth": auth, "qq": state["qq"],
                "remember": bool(remember), "region": region,
                "bot": state.get("bot"), "quality": state.get("quality") or ""}
    finally:
        lock.release()


def _read_web(name: str) -> str:
    return (_WEB_DIR / name).read_text(encoding="utf-8")


def render_page(token: str) -> str:
    return _read_web("login.html").replace("__TOKEN__", str(token))


def render_expired_page() -> str:
    return _read_web("expired.html")


def render_captcha_frame() -> str:
    return _read_web("captcha.html")

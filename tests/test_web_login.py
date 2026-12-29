# -*- coding: utf-8 -*-
"""账号密码网页登录：token、白名单、验证码流转、页面渲染、密码不外泄。"""
from __future__ import annotations

import logging

import pytest

from core import passport, web_login

QQ = "10001"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv(web_login.LOGIN_URL_ENV, raising=False)
    monkeypatch.delenv(web_login.REDIRECT_ENV, raising=False)
    monkeypatch.delenv("FGOUID_WHITELIST_UIDS", raising=False)
    monkeypatch.delenv("FGOUID_REMEMBER_UIDS", raising=False)
    web_login._SESSIONS.clear()
    yield
    web_login._SESSIONS.clear()


def _allow(monkeypatch, qq=QQ):
    monkeypatch.setenv("FGOUID_WHITELIST_UIDS", qq)


def _auth():
    return {"uid": "999", "access_key": "AK-TEST", "uname": "御主"}


def test_config_base_url_and_link(monkeypatch):
    monkeypatch.setenv("FGOUID_LOGIN_URL", "https://example.org/")
    assert web_login.base_url() == "https://example.org"
    token = web_login.create_token(QQ)
    assert web_login.link_for(token) == f"https://example.org/fgo/i/{token}"
    assert web_login.redirect_url() == web_login.DEFAULT_REDIRECT
    monkeypatch.setenv("FGOUID_LOGIN_REDIRECT", "https://example.net/repo")
    assert web_login.redirect_url() == "https://example.net/repo"


def test_token_lifecycle(monkeypatch):
    t1 = web_login.create_token(QQ)
    assert web_login.get_state(t1) is not None
    t2 = web_login.create_token(QQ)
    assert web_login.get_state(t1) is None      # 同 QQ 旧链接作废
    state = web_login.get_state(t2)
    state["expires"] = 0
    assert web_login.get_state(t2) is None      # 过期会被清理


def test_token_cap(monkeypatch):
    tokens = [web_login.create_token(f"100{i:02d}") for i in range(web_login.MAX_TOKENS)]
    assert all(web_login.get_state(t) is not None for t in tokens)
    new = web_login.create_token("20000")
    assert web_login.get_state(new) is not None
    assert web_login.get_state(tokens[0]) is None
    assert len(web_login._SESSIONS) == web_login.MAX_TOKENS


def test_submit_without_token(monkeypatch):
    r = web_login.submit("nope", "acct", "pw", "android", False)
    assert r["status"] == "error" and r["code"] == "expired"


def test_submit_password_success_and_single_use(monkeypatch, caplog):
    _allow(monkeypatch)
    seen = {}

    def fake_login(account, password, verification=None):
        seen.update(account=account, password=password, verification=verification)
        return _auth()

    monkeypatch.setattr(web_login.passport, "login_with_password", fake_login)
    token = web_login.create_token(QQ)
    with caplog.at_level(logging.DEBUG):
        r = web_login.submit(token, "acct", "S3cretPass!", "android", True)
    assert r["status"] == "ok"
    assert r["auth"]["access_key"] == "AK-TEST"
    assert r["qq"] == QQ and r["remember"] is True
    assert seen == {"account": "acct", "password": "S3cretPass!", "verification": None}
    assert web_login.get_state(token) is None          # 一次性
    r2 = web_login.submit(token, "acct", "S3cretPass!", "android", True)
    assert r2["status"] == "error" and r2["code"] == "expired"
    assert "S3cretPass!" not in caplog.text
    assert "S3cretPass!" not in str(r)


def test_submit_requires_whitelist(monkeypatch):
    token = web_login.create_token(QQ)
    r = web_login.submit(token, "acct", "pw", "android", False)
    assert r["status"] == "error" and r["code"] == "not_allowed"


def test_submit_captcha_flow(monkeypatch):
    _allow(monkeypatch)
    calls = []

    def fake_login(account, password, verification=None):
        calls.append(verification)
        if verification is None:
            raise passport.CaptchaRequired("200006")
        assert verification == {
            "captcha_type": "geetest", "ctoken": "TOK", "challenge": "CH",
            "validate": "VAL", "seccode": "SEC",
        }
        return _auth()

    monkeypatch.setattr(web_login.passport, "login_with_password", fake_login)
    monkeypatch.setattr(
        web_login.passport, "start_captcha",
        lambda code: {"type": "geetest", "gt": "GT", "challenge": "CH", "token": "TOK"})
    token = web_login.create_token(QQ)
    r = web_login.submit(token, "acct", "pw", "ios", True)
    assert r["status"] == "captcha"
    assert r["captcha"] == {"type": "geetest", "gt": "GT", "challenge": "CH", "token": "TOK"}
    r2 = web_login.submit(
        token, "acct", "pw", "ios", True,
        captcha={"type": "geetest", "token": "TOK", "challenge": "CH",
                 "validate": "VAL", "seccode": "SEC"})
    assert r2["status"] == "ok"
    assert r2["region"] == "ios"
    assert len(calls) == 2 and calls[0] is None


def test_captcha_challenge_mismatch_rejected(monkeypatch):
    _allow(monkeypatch)

    def fake_login(account, password, verification=None):
        raise passport.CaptchaRequired("200007")

    monkeypatch.setattr(web_login.passport, "login_with_password", fake_login)
    monkeypatch.setattr(
        web_login.passport, "start_captcha",
        lambda code: {"type": "1", "gt": "GT", "challenge": "CH", "token": "TOK"})
    token = web_login.create_token(QQ)
    web_login.submit(token, "acct", "pw", "android", False)
    r = web_login.submit(
        token, "acct", "pw", "android", False,
        captcha={"type": "1", "token": "OTHER", "challenge": "CH",
                 "validate": "V", "seccode": "S"})
    assert r["status"] == "error"
    assert web_login.get_state(token)["captcha"] is None


def test_submit_too_many_attempts(monkeypatch):
    _allow(monkeypatch)

    def fail_login(account, password, verification=None):
        raise passport.PasswordLoginFailed("登录失败（code=86038）")

    monkeypatch.setattr(web_login.passport, "login_with_password", fail_login)
    token = web_login.create_token(QQ)
    for _ in range(web_login.MAX_SUBMITS):
        r = web_login.submit(token, "acct", "pw", "android", False)
        assert r["status"] == "error"
    r = web_login.submit(token, "acct", "pw", "android", False)
    assert r["code"] == "too_many"


def test_invalid_region_falls_back_to_android(monkeypatch):
    _allow(monkeypatch)
    monkeypatch.setattr(web_login.passport, "login_with_password",
                        lambda *a, **k: _auth())
    token = web_login.create_token(QQ)
    r = web_login.submit(token, "acct", "pw", "jp", False)
    assert r["status"] == "ok" and r["region"] == "android"


def test_pages_render():
    token = web_login.create_token(QQ)
    page = web_login.render_page(token)
    assert token in page
    assert 'sandbox="allow-scripts"' in page
    assert "access_key" not in page
    assert "账号登录" in page
    assert "height: 450px" in page        # geetest 点击验证码 320x410，不能被 iframe 裁掉
    assert "__TOKEN__" not in page
    assert "链接已失效" in web_login.render_expired_page()
    frame = web_login.render_captcha_frame()
    assert "gt.0.5.0.js" in frame and "initGeetest" in frame


def test_web_routes_and_command_wired():
    import pathlib

    root = pathlib.Path(__file__).resolve().parent.parent
    src = (root / "commands" / "login_import.py").read_text(encoding="utf-8")
    assert "async def fgo_password_login" in src
    for route in ('"/fgo/i/{token}"', '"/fgo/captcha-frame"', '"/fgo/api/login"'):
        assert route in src
    assert "from gsuid_core.web_app import app as _fgo_web_app" in src
    assert '"redirect": web_login.redirect_url()' in src
    assert "数据绑定QQ，仅限本人使用" in src
    assert "10分钟内有效" in src
    assert "更推荐fgo导入<链接>" in src
    runtime_src = (root / "commands" / "runtime.py").read_text(encoding="utf-8")
    assert "fgo_password_login" in runtime_src

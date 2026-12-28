# -*- coding: utf-8 -*-
"""账号密码登录：加密、错误码分支、密码不进日志。"""
from __future__ import annotations

import base64
import logging

import pytest

from core import passport

pytest.importorskip("cryptography")

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding, rsa  # noqa: E402

PASSWORD = "S3cretPass!x"


@pytest.fixture(scope="module")
def rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture()
def pem(rsa_key) -> str:
    return rsa_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode("ascii")


def _decrypt(rsa_key, ciphertext: str) -> bytes:
    return rsa_key.decrypt(base64.b64decode(ciphertext), padding.PKCS1v15())


def test_encrypt_roundtrip(rsa_key, pem):
    blob = passport._encrypt(PASSWORD, "salt123", pem)
    assert _decrypt(rsa_key, blob) == b"salt123" + PASSWORD.encode()
    assert base64.b64encode(base64.b64decode(blob)).decode() == blob


def test_login_success(rsa_key, pem, monkeypatch):
    calls = []

    def fake_sdk_post(path, extra):
        calls.append((path, dict(extra)))
        if path == passport._CIPHER_PATH:
            return {"code": "0", "cipher_key": pem, "hash": "salt123"}
        return {"code": "0", "uid": 123456, "access_key": "AK-1", "uname": "御主"}

    monkeypatch.setattr(passport, "_sdk_post", fake_sdk_post)
    auth = passport.login_with_password("someone@example.com", PASSWORD)
    assert auth == {"uid": "123456", "access_key": "AK-1", "uname": "御主"}
    assert calls[0][0] == passport._CIPHER_PATH
    assert calls[0][1]["cipher_type"] == "bili_login_rsa"
    # 上送的是密文，不是明文
    sent = calls[-1][1]
    assert sent["user_id"] == "someone@example.com"
    assert sent["pwd"] != PASSWORD
    assert _decrypt(rsa_key, sent["pwd"]) == b"salt123" + PASSWORD.encode()


def test_captcha_raises_and_does_not_retry(pem, monkeypatch):
    hits = []

    def fake_sdk_post(path, extra):
        hits.append(path)
        if path == passport._CIPHER_PATH:
            return {"code": "0", "cipher_key": pem, "hash": "s"}
        return {"code": "200006"}

    monkeypatch.setattr(passport, "_sdk_post", fake_sdk_post)
    with pytest.raises(passport.VerificationRequired):
        passport.login_with_password("a@b.c", PASSWORD)
    assert hits.count(passport._LOGIN_PATH) == 1


def test_cipher_refresh_code_retries_once(rsa_key, pem, monkeypatch):
    state = {"login": 0}

    def fake_sdk_post(path, extra):
        if path == passport._CIPHER_PATH:
            return {"code": "0", "cipher_key": pem, "hash": "s1"}
        state["login"] += 1
        if state["login"] == 1:
            # -662：服务器换了盐/公钥，要求用响应里的参数重算
            return {"code": "-662", "cipher_key": pem, "hash": "s2"}
        return {"code": "0", "uid": "42", "access_key": "AK-2"}

    monkeypatch.setattr(passport, "_sdk_post", fake_sdk_post)
    auth = passport.login_with_password("a@b.c", PASSWORD)
    assert auth["uid"] == "42"
    assert state["login"] == 2


def test_failed_code_raises_without_password(pem, monkeypatch):
    def fake_sdk_post(path, extra):
        if path == passport._CIPHER_PATH:
            return {"code": "0", "cipher_key": pem, "hash": "s"}
        return {"code": "86038"}

    monkeypatch.setattr(passport, "_sdk_post", fake_sdk_post)
    with pytest.raises(passport.PasswordLoginFailed) as err:
        passport.login_with_password("a@b.c", PASSWORD)
    assert PASSWORD not in str(err.value)


def test_password_never_logged(pem, monkeypatch, caplog):
    def fake_sdk_post(path, extra):
        if path == passport._CIPHER_PATH:
            return {"code": "0", "cipher_key": pem, "hash": "s"}
        return {"code": "0", "uid": "7", "access_key": "AK-3"}

    monkeypatch.setattr(passport, "_sdk_post", fake_sdk_post)
    with caplog.at_level(logging.DEBUG):
        passport.login_with_password("a@b.c", PASSWORD)
    assert PASSWORD not in caplog.text


def test_rejects_empty_or_oversized_password(monkeypatch):
    with pytest.raises(passport.PasswordLoginFailed):
        passport.login_with_password("a@b.c", "")
    with pytest.raises(passport.PasswordLoginFailed):
        passport.login_with_password("a@b.c", "x" * 257)


def test_start_captcha_type1(monkeypatch):
    """200007 等 code：/api/client/start_captcha（captcha_type=1，gt_user_id 作 token）。"""
    calls = []

    def fake_sdk_post(path, extra):
        calls.append((path, dict(extra)))
        return {"code": "0", "captcha_type": "1", "gs": "1",
                "gt": "GT-1", "challenge": "CH-1", "gt_user_id": "TOK-1"}

    monkeypatch.setattr(passport, "_sdk_post", fake_sdk_post)
    info = passport.start_captcha("200007")
    assert calls == [("/api/client/start_captcha", {"version": "1"})]
    assert info == {"type": "1", "gt": "GT-1", "challenge": "CH-1", "token": "TOK-1"}


def test_start_captcha_geetest(monkeypatch):
    """200006：/api/external/start_captcha/v3（captcha_type=geetest，ctoken 作 token）。"""
    calls = []

    def fake_sdk_post(path, extra):
        calls.append((path, dict(extra)))
        return {"code": "0", "captcha_type": "geetest",
                "gt": "GT-2", "challenge": "CH-2", "ctoken": "TOK-2"}

    monkeypatch.setattr(passport, "_sdk_post", fake_sdk_post)
    info = passport.start_captcha("200006")
    assert calls == [("/api/external/start_captcha/v3", {"captcha_category": "acctAntiFraud"})]
    assert info == {"type": "geetest", "gt": "GT-2", "challenge": "CH-2", "token": "TOK-2"}


def test_start_captcha_rejects_unsupported(monkeypatch):
    monkeypatch.setattr(passport, "_sdk_post", lambda *a, **k: {"code": "0", "captcha_type": "other"})
    with pytest.raises(passport.VerificationRequired):
        passport.start_captcha("86154")

    monkeypatch.setattr(passport, "_sdk_post", lambda *a, **k: {"code": "0", "captcha_type": "other"})
    with pytest.raises(passport.VerificationRequired):
        passport.start_captcha("200006")


def test_captcha_required_then_verification_retry(rsa_key, pem, monkeypatch):
    seen = []

    def fake_sdk_post(path, extra):
        seen.append((path, dict(extra)))
        if path == passport._CIPHER_PATH:
            return {"code": "0", "cipher_key": pem, "hash": "salt"}
        if "captcha_type" not in extra:
            return {"code": "200007"}
        return {"code": "0", "uid": "42", "access_key": "AK-C"}

    monkeypatch.setattr(passport, "_sdk_post", fake_sdk_post)
    with pytest.raises(passport.CaptchaRequired) as err:
        passport.login_with_password("a@b.c", PASSWORD)
    assert err.value.code == "200007"

    verification = passport.build_verification("1", "TOK", "CH", "VAL", "SEC")
    assert verification == {"captcha_type": "1", "ctoken": "TOK", "gt_user_id": "TOK",
                            "challenge": "CH", "validate": "VAL", "seccode": "SEC"}
    auth = passport.login_with_password("a@b.c", PASSWORD, verification)
    assert auth["access_key"] == "AK-C"
    last = seen[-1][1]
    assert last["captcha_type"] == "1" and last["ctoken"] == "TOK"
    assert last["gt_user_id"] == "TOK" and last["challenge"] == "CH"
    assert last["validate"] == "VAL" and last["seccode"] == "SEC"
    assert last["pwd"] != PASSWORD


def test_captcha_failure_after_verification_does_not_loop(rsa_key, pem, monkeypatch):
    logins = []

    def fake_sdk_post(path, extra):
        if path == passport._CIPHER_PATH:
            return {"code": "0", "cipher_key": pem, "hash": "salt"}
        logins.append(dict(extra))
        return {"code": "200006"}

    monkeypatch.setattr(passport, "_sdk_post", fake_sdk_post)
    verification = passport.build_verification("geetest", "TOK", "CH", "VAL", "SEC")
    with pytest.raises(passport.VerificationRequired) as err:
        passport.login_with_password("a@b.c", PASSWORD, verification)
    assert not isinstance(err.value, passport.CaptchaRequired)
    assert len(logins) == 1


def test_build_verification_validates_inputs():
    with pytest.raises(passport.PasswordLoginFailed):
        passport.build_verification("unknown", "TOK", "CH", "VAL", "SEC")
    with pytest.raises(passport.PasswordLoginFailed):
        passport.build_verification("geetest", "TOK", "CH", "VAL", "")
    with pytest.raises(passport.PasswordLoginFailed):
        passport.build_verification("geetest", "TOK", "CH", "VAL", "中文")

# -*- coding: utf-8 -*-
"""管理员判定：只认 GsCore masters；记住登录环境变量不授予管理员权限。"""
import os

from core.admin import is_admin


class _Ev:
    def __init__(self, uid):
        self.user_id = uid


def test_env_admin_is_ignored(monkeypatch):
    monkeypatch.setenv("FGOUID_ADMIN_UIDS", "10001, 10002")
    monkeypatch.setenv("FGOUID_WHITELIST_UIDS", "10001")
    monkeypatch.setenv("FGOUID_REMEMBER_UIDS", "10001")
    assert not is_admin(_Ev("10001"))
    assert not is_admin(_Ev("10003"))

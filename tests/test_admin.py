# -*- coding: utf-8 -*-
"""管理员判定：env 兜底（本地没有 gsuid_core）。"""
import os

from core.admin import is_admin


class _Ev:
    def __init__(self, uid):
        self.user_id = uid


def test_env_admin(monkeypatch):
    monkeypatch.setenv("FGOUID_ADMIN_UIDS", "10001, 10002")
    assert is_admin(_Ev("10001"))
    assert is_admin(_Ev(10002))
    assert not is_admin(_Ev("10003"))

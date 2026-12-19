# -*- coding: utf-8 -*-
"""原子落盘与路径安全回归。"""
from __future__ import annotations

import os

import pytest

from core import atomic, blacklist, userprofile


def test_atomic_write_replaces_and_cleans(tmp_path):
    target = tmp_path / "nested" / "profile.json"
    atomic.write_text(target, "old")
    atomic.write_text(target, "new")
    assert target.read_text(encoding="utf-8") == "new"
    assert (target.stat().st_mode & 0o777) == 0o600
    assert list(target.parent.glob("*.tmp")) == []


def test_atomic_write_failure_keeps_old_file(tmp_path, monkeypatch):
    target = tmp_path / "data.bin"
    atomic.write_bytes(target, b"old")

    def boom(src, dst):
        raise OSError("replace failed")

    monkeypatch.setattr(atomic.os, "replace", boom)
    with pytest.raises(OSError):
        atomic.write_bytes(target, b"new")
    assert target.read_bytes() == b"old"
    assert list(target.parent.glob("*.tmp")) == []


def test_profile_path_rejects_parent_components(tmp_path, monkeypatch):
    monkeypatch.setattr(userprofile, "_dir", lambda: tmp_path / "users")
    p = userprofile.path_for("../../escape:../../uid")
    assert p.resolve().is_relative_to((tmp_path / "users").resolve())
    assert ".." not in p.parts


def test_remember_env_does_not_grant_admin(monkeypatch):
    monkeypatch.setenv("FGOUID_ADMIN_UIDS", "10001")
    monkeypatch.setenv("FGOUID_WHITELIST_UIDS", "10001")
    monkeypatch.setenv("FGOUID_REMEMBER_UIDS", "10001")
    assert not blacklist.is_admin("10001")

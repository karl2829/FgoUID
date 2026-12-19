# -*- coding: utf-8 -*-
"""自用登录：凭据存取、单账号绑定、密码不落盘/不进日志。"""
from __future__ import annotations

import json
import os
import stat

import pytest

from core import self_login


@pytest.fixture(autouse=True)
def isolated_cred(tmp_path, monkeypatch):
    """每个用例一个独立凭据目录，别碰真实 ~/.config。"""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.delenv("FGOUID_SELF_LOGIN_CRED", raising=False)
    monkeypatch.delenv("FGOUID_SELF_LOGIN", raising=False)


def _rec(**over) -> dict:
    rec = {
        "qq": "12345",
        "bili_uid": "999",
        "username": "someone@example.com",
        "uname": "御主",
        "nickname": "御主",
        "access_key": "AK-abcdef",
        "region": "android",
        "game_uid": 100100,
    }
    rec.update(over)
    return rec


def test_save_load_roundtrip_and_perms(tmp_path):
    file = self_login.save(_rec())
    assert file.is_file()
    assert stat.S_IMODE(os.stat(file).st_mode) == 0o600
    rec = self_login.load()
    assert rec["access_key"] == "AK-abcdef"
    assert rec["game_uid"] == 100100


def test_save_drops_unknown_fields():
    """万一调用方多塞了密码，也不能被写进文件。"""
    self_login.save(_rec(password="S3cretPass!", something="x"))
    raw = self_login.path().read_text(encoding="utf-8")
    assert "S3cretPass!" not in raw
    assert "something" not in raw


def test_available_filters_by_qq():
    assert not self_login.available("12345")
    self_login.save(_rec())
    assert self_login.available()
    assert self_login.available("12345")
    assert not self_login.available("54321")


def test_disabled_switch(monkeypatch):
    self_login.save(_rec())
    monkeypatch.setenv("FGOUID_SELF_LOGIN", "off")
    assert self_login.disabled()
    assert not self_login.available("12345")
    assert self_login.renew("12345") is None


def test_renew_without_credentials():
    assert self_login.renew("12345") is None


def test_renew_rejects_other_qq(monkeypatch):
    self_login.save(_rec())

    def boom(*_a, **_k):
        raise AssertionError("不该用别人的凭据登录")

    monkeypatch.setattr(self_login.login, "login_game", boom)
    assert self_login.renew("54321") is None


def test_renew_rejects_uid_mismatch(monkeypatch):
    """单账号绑定：凭据是 A 号，当前档案是 B 号 → 拒绝，且不发请求。"""
    self_login.save(_rec(game_uid=100100))

    def boom(*_a, **_k):
        raise AssertionError("UID 不一致时不该发登录请求")

    monkeypatch.setattr(self_login.login, "login_game", boom)
    assert self_login.renew("12345", expected_uid=200200) is None


def test_renew_rejects_region_mismatch(monkeypatch):
    """区服不一致时先返回，别白踢一次手机。"""
    self_login.save(_rec(region="ios"))

    def boom(*_a, **_k):
        raise AssertionError("区服不一致时不该发登录请求")

    monkeypatch.setattr(self_login.login, "login_game", boom)
    assert self_login.renew("12345", expected_region="android") is None


def test_renew_uses_saved_access_key(monkeypatch):
    self_login.save(_rec())
    seen = {}

    def fake(access_key, uid, nickname="", region="android", with_member=False):
        seen.update(access_key=access_key, uid=uid, nickname=nickname, region=region)
        sess = {"sguid": "sg", "sgusk": "sk", "region": region}
        if with_member:
            return sess, {"rguid": "R", "rgusk": "K"}
        return sess

    monkeypatch.setattr(self_login.login, "login_game", fake)
    sess = self_login.renew("12345", expected_uid=100100)
    assert sess and sess["sguid"] == "sg"
    assert seen == {"access_key": "AK-abcdef", "uid": "999",
                    "nickname": "御主", "region": "android"}


def test_renew_uses_access_key_even_with_rg(monkeypatch):
    """rgusk 是一次性的，续期只用 access_key（不会被存着的 rguid/rgusk 干扰）。"""
    rec = _rec()
    rec.update({"rguid": "R1", "rgusk": "K1"})
    self_login.save(rec)
    calls = []

    def boom_rg(*_a, **_k):
        raise AssertionError("续期不该用 rgusk")

    def fake_game(access_key, uid, nickname="", region="android", **kw):
        calls.append(access_key)
        return {"sguid": "sg", "sgusk": "sk", "region": region}

    monkeypatch.setattr(self_login.login, "session_from_rg", boom_rg)
    monkeypatch.setattr(self_login.login, "login_game", fake_game)
    sess = self_login.renew("12345", expected_uid=100100)
    assert sess and sess["sguid"] == "sg"
    assert calls == ["AK-abcdef"]
    assert self_login.status().get("last_renew_by") == "access"


def test_renew_swallows_login_errors(monkeypatch):
    self_login.save(_rec())

    def boom(*_a, **_k):
        raise RuntimeError("resCode 88")

    monkeypatch.setattr(self_login.login, "login_game", boom)
    assert self_login.renew("12345") is None


def test_remember_and_set_game_uid():
    """管理员扫码：先存 access_key（UID 未知），首次同步后补 UID。"""
    file = self_login.remember("12345", "999", "AK-1", "御主", "android")
    rec = self_login.load()
    assert rec["access_key"] == "AK-1" and rec["game_uid"] == 0
    self_login.set_game_uid("12345", 100100)
    assert self_login.load()["game_uid"] == 100100
    assert file == self_login.current_file()


def test_set_game_uid_ignores_other_qq():
    self_login.remember("12345", "999", "AK-1")
    self_login.set_game_uid("54321", 100100)
    assert self_login.load()["game_uid"] == 0


def test_adopt_saves_and_resolves_game_uid(monkeypatch):
    monkeypatch.setattr(self_login.login, "login_game", lambda *a, **k: {"sguid": "sg"})

    async def fake_top_login(sess, usk=None):
        return {"userGame": [{"userId": 100100}]}, "usk"

    monkeypatch.setattr(self_login.login, "top_login", fake_top_login)
    rec = self_login.adopt("12345", {"uid": "999", "access_key": "AK", "uname": "御主"})
    assert rec["game_uid"] == 100100
    assert self_login.load()["game_uid"] == 100100


def test_adopt_rejects_incomplete_auth():
    with pytest.raises(ValueError):
        self_login.adopt("12345", {"uid": "999"})


def test_load_finds_data_dir_fallback(tmp_path, monkeypatch):
    """容器里 ~ 不持久：数据目录里的 self_credentials.json 也要能读到。"""
    fallback = tmp_path / "self_credentials.json"
    fallback.write_text(json.dumps(_rec()), encoding="utf-8")
    monkeypatch.setattr(self_login, "_data_file", lambda: fallback)
    assert self_login.available("12345")
    assert self_login.load()["qq"] == "12345"
    assert self_login.status()["path"] == str(fallback)


def test_clear_removes_fallback_too(tmp_path, monkeypatch):
    fallback = tmp_path / "self_credentials.json"
    fallback.write_text(json.dumps(_rec()), encoding="utf-8")
    monkeypatch.setattr(self_login, "_data_file", lambda: fallback)
    assert self_login.clear() is True
    assert not fallback.exists()


def test_member_only_does_not_create_session(monkeypatch):
    calls = []

    def fake(conf, path, fields):
        calls.append((path, dict(fields)))
        return {"rguid": "R1", "rgusk": "K1", "dateVer": "1", "dataVer": "2"}

    monkeypatch.setattr(self_login.login, "_game_post", fake)
    info = self_login.login.login_game("AK", "999", member_only=True)
    assert info["rguid"] == "R1"
    assert info["__deviceid"]
    assert len(calls) == 1
    assert calls[0][0] == self_login.login.MEMBER_PATH


def test_session_from_rg_uses_stored_pair(monkeypatch):
    seen = {}

    def fake(conf, path, fields):
        seen["path"] = path
        seen["fields"] = dict(fields)
        return {"sguid": "SG", "sgusk": "SK"}

    monkeypatch.setattr(self_login.login, "_game_post", fake)
    sess = self_login.login.session_from_rg("R1", "K1", device_id="dev-1", date_ver="11",
                                            data_ver="22")
    assert sess["sguid"] == "SG"
    assert seen["path"] == self_login.login.LOGIN_PATH
    assert seen["fields"]["rguid"] == "R1"
    assert seen["fields"]["rgusk"] == "K1"
    assert seen["fields"]["deviceid"] == "dev-1"
    assert seen["fields"]["dateVer"] == "11" and seen["fields"]["dataVer"] == "22"


def test_store_rg_roundtrip():
    self_login.remember("12345", "999", "AK-1")
    rec = self_login.load()
    self_login.store_rg(rec, {"rguid": "R1", "rgusk": "K1", "dateVer": "1",
                              "dataVer": "2", "__deviceid": "dev-1"})
    got = self_login.load()
    assert got["rguid"] == "R1" and got["rgusk"] == "K1"
    assert got["deviceid"] == "dev-1"
    assert self_login.status()["has_rg"] is True


def test_store_rg_rejects_empty():
    self_login.remember("12345", "999", "AK-1")
    rec = self_login.load()
    with pytest.raises(ValueError):
        self_login.store_rg(rec, {"rguid": "", "rgusk": ""})


def test_status_masks_and_hides_secret():
    self_login.save(_rec())
    info = self_login.status()
    assert info["configured"] is True
    assert "access_key" not in info
    assert info["account"] == "so" + "*" * (len("someone@example.com") - 4) + "om"
    assert info["game_uid"] == 100100


def test_clear_removes_file():
    self_login.save(_rec())
    assert self_login.clear() is True
    assert self_login.load() is None


def test_remember_allowed_reads_env(monkeypatch):
    monkeypatch.delenv("FGOUID_WHITELIST_UIDS", raising=False)
    monkeypatch.delenv("FGOUID_REMEMBER_UIDS", raising=False)
    assert not self_login.remember_allowed("12345")
    monkeypatch.setenv("FGOUID_WHITELIST_UIDS", "12345, 54321 ")
    assert self_login.remember_allowed("12345")
    assert self_login.remember_allowed("54321")
    assert not self_login.remember_allowed("99999")
    # 旧变量仍兼容，且与新变量取并集
    monkeypatch.setenv("FGOUID_REMEMBER_UIDS", "99999")
    assert self_login.remember_allowed("99999")


def test_allowlist_file_ops(monkeypatch):
    """白名单文件：加/删/去重/校验，立即影响 remember_allowed。"""
    monkeypatch.delenv("FGOUID_WHITELIST_UIDS", raising=False)
    monkeypatch.delenv("FGOUID_REMEMBER_UIDS", raising=False)
    assert not self_login.remember_allowed("11111")
    assert self_login.allow_add("11111") == "ok"
    assert self_login.allow_add("11111") == "exists"
    assert self_login.remember_allowed("11111")
    assert self_login.allow_add("abc") == "bad"
    assert self_login.allow_add("1234567890123") == "bad"
    assert self_login.allow_remove("22222") == "missing"
    assert self_login.allow_remove("11111") == "ok"
    assert not self_login.remember_allowed("11111")
    assert "11111" not in self_login.allowed_uids()


def test_allowlist_merges_env_and_commands(monkeypatch):
    monkeypatch.setenv("FGOUID_WHITELIST_UIDS", "22222")
    assert self_login.allow_add("22222") == "env"
    assert self_login.allow_add("11111") == "ok"
    assert self_login.allowed_uids() == ["22222", "11111"]
    assert self_login.remember_allowed("22222") and self_login.remember_allowed("11111")
    assert self_login.allow_remove("22222") == "env"
    assert self_login.remember_allowed("22222")
    assert self_login.allow_remove("11111") == "ok"
    text = self_login.describe_allow()
    assert "22222" in text and "环境变量" in text


def test_multi_user_remember_and_isolation(monkeypatch):
    """多人记住后互不干扰：各自存取、各自续期、登出只删自己。"""
    a = _rec(qq="111", access_key="AK-111")
    b = _rec(qq="222", access_key="AK-222", bili_uid="888", game_uid=200200)
    self_login.save(a)
    self_login.save(b)
    users = self_login.load_all()
    assert set(users) == {"111", "222"}
    assert self_login.load("111")["access_key"] == "AK-111"
    assert self_login.load("222")["access_key"] == "AK-222"
    assert self_login.load() is None          # 多个用户时不猜
    assert self_login.available("111") and self_login.available("222")
    assert self_login.current_file("111") == self_login.current_file("222")

    seen = {}

    def fake(access_key, uid, nickname="", region="android", **kw):
        seen[access_key] = uid
        return {"sguid": "sg", "sgusk": "sk", "region": region}

    monkeypatch.setattr(self_login.login, "login_game", fake)
    assert self_login.renew("111")["sguid"] == "sg"
    assert seen == {"AK-111": "999"}

    assert self_login.clear("111") is True
    assert set(self_login.load_all()) == {"222"}
    assert self_login.load("111") is None


def test_clear_all_removes_every_user(monkeypatch):
    self_login.save(_rec(qq="111"))
    self_login.save(_rec(qq="222"))
    file = self_login.current_file("111")
    assert self_login.clear() is True
    assert not file.exists()
    assert self_login.load_all() == {}


def test_legacy_single_record_file_still_reads(tmp_path, monkeypatch):
    """旧版凭据文件是单条记录，升级后不用手动迁移也能读。"""
    legacy = tmp_path / "self_credentials.json"
    legacy.write_text(json.dumps(_rec(qq="12345")), encoding="utf-8")
    monkeypatch.setattr(self_login, "_data_file", lambda: legacy)
    users = self_login.load_all()
    assert "12345" in users
    assert self_login.load("12345")["access_key"] == "AK-abcdef"


def test_save_keeps_other_users_in_same_file(tmp_path, monkeypatch):
    file = tmp_path / "creds.json"
    monkeypatch.setenv("FGOUID_SELF_LOGIN_CRED", str(file))
    self_login.save(_rec(qq="111"))
    self_login.save(_rec(qq="222"))
    raw = json.loads(file.read_text(encoding="utf-8"))
    assert raw["version"] == 2
    assert set(raw["users"]) == {"111", "222"}


def test_no_command_registration():
    """这个模块只能被 CLI/插件内部调用，不能注册任何指令。"""
    import inspect

    src = inspect.getsource(self_login)
    assert "on_command" not in src
    assert "on_fullmatch" not in src

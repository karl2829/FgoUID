# -*- coding: utf-8 -*-
"""区服 + UID 才是账号唯一键：安卓/苹果同 UID 不能互相覆盖。"""
from core import profile_store, userprofile


def test_same_uid_different_region_are_separate():
    userprofile.save("android:100", {"year": 2026, "name": "安卓号"}, {"sync": {}})
    userprofile.save("ios:100", {"year": 2026, "name": "苹果号"}, {"sync": {}})

    assert userprofile.path_for("android:100") != userprofile.path_for("ios:100")
    assert userprofile.load("android:100")["name"] == "安卓号"
    assert userprofile.load("ios:100")["name"] == "苹果号"
    assert userprofile.load_meta("android:100")["region"] == "android"
    assert userprofile.load_meta("ios:100")["region"] == "ios"

    accounts = {x["account"] for x in userprofile.list_all()}
    assert {"android:100", "ios:100"} <= accounts


def test_legacy_uid_is_adopted_by_region(tmp_data):
    userprofile.save("42", {"year": 2026, "name": "旧号"}, {"sync": {}})
    assert not userprofile.path_for("android:42").is_file()

    assert userprofile.load("android:42")["name"] == "旧号"
    assert userprofile.path_for("android:42").is_file()
    # 旧文件保留，不误删另一个区服可能引用的数据
    assert userprofile.path_for("42").is_file()
    assert userprofile.load("ios:42") is None


def test_bind_stores_region_key(tmp_data):
    profile_store.bind("q1", 100, "ios")
    assert profile_store.uid_of("q1") == "ios:100"
    assert profile_store.display_uid_of("q1") == "100"
    assert profile_store.region_of("q1") == "ios"

    # 旧版裸 UID 绑定仍可读；升级时写区服键
    profile_store.bind("q2", "200")
    assert profile_store.uid_of("q2") == "200"
    assert profile_store.region_of("q2") == ""
    profile_store.bind("q2", "200", "android")
    assert profile_store.uid_of("q2") == "android:200"


def test_player_identity_shows_region():
    from core import player_identity

    owner = player_identity.build({"name": "测试"}, "ios:100")
    assert owner["uid"] == "100"
    assert owner["region_cn"] == "苹果"
    html = player_identity.block(owner)
    assert "UID 100" in html and "苹果" in html

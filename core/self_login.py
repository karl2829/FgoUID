# -*- coding: utf-8 -*-
"""自用登录：存 access_key（不是密码），会话失效时免扫码续期。

设计边界（重要）：
- **只服务部署者本人**：没有任何指令入口，插件也不会要求用户输入任何凭据；
- 密码只在 `tools/self_login.py` 里用一次，本模块从不接触密码；
- 存的只有 `access_key`（约 30 天）、区服、UID，文件在仓库外、权限 600；
- 单账号绑定：凭据里的游戏 UID 必须和当前绑定的档案一致，否则拒绝续期；
- 续期失败一律返回 `None`，由调用方退回「需要重新登录」的老流程。

环境变量：
- `FGOUID_SELF_LOGIN=off`：总开关，关掉后完全按老逻辑走；
- `FGOUID_SELF_LOGIN_CRED`：凭据文件路径（默认 `~/.config/fgouid/credentials.json`）。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from pathlib import Path

from . import login

logger = logging.getLogger("FGOUID")

CRED_ENV = "FGOUID_SELF_LOGIN_CRED"
DISABLE_ENV = "FGOUID_SELF_LOGIN"
DEFAULT_NAME = "credentials.json"
# 容器/裸机共用：GsCore 数据目录里放这个名字也能读到（部署者自己放进去）
DATA_NAME = "self_credentials.json"


def path() -> Path:
    custom = os.environ.get(CRED_ENV, "").strip()
    if custom:
        return Path(custom).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME", "").strip() or str(Path.home() / ".config")
    return Path(base) / "fgouid" / DEFAULT_NAME


def _data_file() -> Path | None:
    """GsCore 数据目录里的备选位置；不在 GsCore 里运行时返回 None。"""
    try:
        import importlib.util

        if importlib.util.find_spec("gsuid_core") is None:
            return None
        from . import store

        return store.data_dir() / DATA_NAME
    except Exception:
        return None


def read_paths() -> list[Path]:
    """按优先级列出可能存放凭据的位置（环境变量路径 → ~/.config → 数据目录）。"""
    out = [path()]
    alt = _data_file()
    if alt and alt not in out:
        out.append(alt)
    return out


def disabled() -> bool:
    return os.environ.get(DISABLE_ENV, "").strip().lower() in {"0", "off", "false", "no"}


def _mask(value: str) -> str:
    value = (value or "").strip()
    if len(value) <= 4:
        return "*" * len(value)
    return value[:2] + "*" * (len(value) - 4) + value[-2:]


def load() -> dict | None:
    """读凭据记录；任何异常都当作「没有配置」。"""
    for file in read_paths():
        if not file.is_file():
            continue
        try:
            rec = json.loads(file.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(rec, dict):
            continue
        if not str(rec.get("qq") or "").strip():
            continue
        if not str(rec.get("access_key") or "").strip():
            continue
        return rec
    return None


def _locate() -> Path | None:
    """返回真正存着凭据的那个文件（用于原地更新，避免写出两份）。"""
    for file in read_paths():
        if not file.is_file():
            continue
        try:
            rec = json.loads(file.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(rec, dict) and str(rec.get("access_key") or "").strip():
            return file
    return None


def current_file() -> Path:
    return _locate() or path()


def save(rec: dict, file: Path | None = None) -> Path:
    """原子写入 0600 文件；只允许写本模块认识的字段。"""
    file = file or _locate() or _data_file() or path()
    file.parent.mkdir(parents=True, exist_ok=True)
    keep = ("qq", "bili_uid", "username", "uname", "nickname", "access_key",
            "region", "game_uid", "saved_at", "last_ok_at",
            "rguid", "rgusk", "rg_saved_at", "deviceid", "dateVer", "dataVer",
            "last_renew_by", "last_renew_at")
    data = {k: rec[k] for k in keep if k in rec}
    data["saved_at"] = int(data.get("saved_at") or time.time())
    tmp = file.with_name(file.name + ".tmp")
    tmp.write_bytes(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
    try:
        os.chmod(tmp, 0o600)
        os.replace(tmp, file)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return file


def clear() -> bool:
    ok = False
    for file in read_paths():
        try:
            file.unlink(missing_ok=True)
            ok = True
        except OSError:
            pass
    return ok


def available(qq: str | None = None) -> bool:
    """有没有可用配置（可按 QQ 过滤）。"""
    if disabled():
        return False
    rec = load()
    if not rec:
        return False
    return qq is None or str(rec.get("qq")) == str(qq)


def renew(qq: str, expected_uid: int | str | None = None,
          expected_region: str | None = None) -> dict | None:
    """换一份新会话；失败返回 None，不抛异常。

    顺序：**先 `rguid/rgusk`**（不调 member、不会轮换它）→ 失败再回退 `access_key`
    （会调 member 并顺手更新 rgusk）。每一步的成功/失败都会打日志（失败带原因）。
    续期会顶掉手机上的游戏会话，所以「凭据和当前档案不是同一个号 / 同一个区服」时
    在发请求前就返回 None，避免白踢一次。
    """
    if disabled():
        return None
    rec = load()
    if not rec or str(rec.get("qq")) != str(qq):
        logger.info("[FGOUID] 续期跳过：没有管理员凭据或 QQ 不匹配")
        return None
    sess, by = None, ""
    try:
        game_uid = int(rec.get("game_uid") or 0)
        if expected_uid and game_uid and int(expected_uid) != game_uid:
            logger.warning(f"[FGOUID] 续期跳过：凭据 UID {game_uid} 与当前档案 {expected_uid} 不一致")
            return None          # 单账号绑定：凭据和当前档案必须同一个号
        region = str(rec.get("region") or "android")
        if expected_region and expected_region != region:
            logger.warning(f"[FGOUID] 续期跳过：凭据区服 {region} 与当前 {expected_region} 不一致")
            return None          # 区服不一致：别用安卓会话去顶苹果账号
        if rec.get("rguid") and rec.get("rgusk"):
            try:
                sess = login.session_from_rg(
                    str(rec["rguid"]), str(rec["rgusk"]), region,
                    str(rec.get("dateVer") or "0"), str(rec.get("dataVer") or "0"),
                    str(rec.get("deviceid") or ""))
                by = "rg"
                logger.info("[FGOUID] 续期：用 rguid/rgusk 申请会话成功")
            except Exception as err:
                logger.warning(f"[FGOUID] 续期：用 rguid/rgusk 申请会话失败："
                               f"{type(err).__name__}: {err}；回退 access_key")
                sess = None
        if not sess:
            try:
                sess, member = login.login_game(
                    str(rec["access_key"]),
                    str(rec.get("bili_uid") or ""),
                    str(rec.get("nickname") or rec.get("uname") or ""),
                    region, with_member=True,
                )
                by = "access"
                logger.info("[FGOUID] 续期：用 access_key 申请会话成功")
                try:
                    store_rg(rec, member)
                except Exception:
                    pass
            except Exception as err:
                logger.warning(f"[FGOUID] 续期：用 access_key 申请会话失败："
                               f"{type(err).__name__}: {err}")
                return None
    except Exception as err:
        logger.warning(f"[FGOUID] 续期异常：{type(err).__name__}: {err}")
        return None
    if not sess:
        logger.warning("[FGOUID] 续期失败：没有拿到会话")
        return None
    logger.info("[FGOUID] 自用登录：续期方式="
                + ("rgusk" if by == "rg" else "access_key"))
    _mark_ok(rec, by)
    return sess


def remember_rg(qq: str, bili_uid: str, access_key: str,
                uname: str = "", region: str = "android") -> bool:
    """管理员扫码后补一次 member，把 rguid/rgusk 存下来（供 rgusk 续期测试）。"""
    try:
        info = login.login_game(str(access_key), str(bili_uid), uname or "",
                                region or "android", member_only=True)
    except Exception:
        return False
    rec = load()
    if not rec or str(rec.get("qq")) != str(qq):
        return False
    try:
        store_rg(rec, info)
    except Exception:
        return False
    return True


def _mark_ok(rec: dict, by: str = "") -> None:
    """记「最近一次续期成功」的时间和方式（rl/access_key），用来推算凭据寿命。"""
    now = int(time.time())
    need = False
    if by and str(rec.get("last_renew_by") or "") != by:
        rec["last_renew_by"] = by
        need = True
    if now - int(rec.get("last_ok_at") or 0) >= 3600:
        rec["last_ok_at"] = now
        need = True
    if now - int(rec.get("last_renew_at") or 0) >= 60:
        rec["last_renew_at"] = now
        need = True
    if need:
        try:
            save(rec)
        except Exception:
            pass


def adopt(qq: str, auth: dict, region: str = "android") -> dict:
    """把一次登录结果（密码或扫码换到的 access_key）存成凭据。

    需要真的连一次游戏，顺带把游戏 UID 记住（单账号绑定用）。
    """
    bili_uid = str(auth.get("uid") or "").strip()
    access_key = str(auth.get("access_key") or "").strip()
    if not bili_uid or not access_key:
        raise ValueError("缺少 uid/access_key")
    nickname = str(auth.get("uname") or auth.get("username") or "")
    sess = login.login_game(access_key, bili_uid, nickname, region)
    rep, _usk = asyncio.run(login.top_login(sess))
    game_uid = int((rep.get("userGame") or [{}])[0].get("userId") or 0)
    rec = {
        "qq": str(qq),
        "bili_uid": bili_uid,
        "uname": nickname,
        "nickname": nickname,
        "access_key": access_key,
        "region": region,
        "game_uid": game_uid,
    }
    save(rec)
    return rec


def remember(qq: str, bili_uid: str, access_key: str,
             uname: str = "", region: str = "android") -> Path:
    """管理员扫码登录后，把本次拿到的 access_key 记下来（不改密码，不额外发请求）。"""
    rec = {
        "qq": str(qq),
        "bili_uid": str(bili_uid),
        "uname": uname,
        "nickname": uname,
        "access_key": str(access_key),
        "region": region,
        "game_uid": 0,
    }
    return save(rec)


def set_game_uid(qq: str, game_uid: int | str) -> None:
    """首次同步拿到游戏 UID 后补写，保证单账号绑定生效。"""
    rec = load()
    if not rec or str(rec.get("qq")) != str(qq):
        return
    uid = int(game_uid or 0)
    if not uid or int(rec.get("game_uid") or 0) == uid:
        return
    rec["game_uid"] = uid
    try:
        save(rec, _locate())
    except Exception:
        pass


def store_rg(rec: dict, info: dict) -> None:
    """诊断用：把 member 返回的 rguid/rgusk 也存进凭据（供「rgusk 能活多久」实测）。"""
    rguid = str(info.get("rguid") or "")
    rgusk = str(info.get("rgusk") or "")
    if not rguid or not rgusk:
        raise ValueError("member 响应里没有 rguid/rgusk")
    rec["rguid"] = rguid
    rec["rgusk"] = rgusk
    rec["rg_saved_at"] = int(time.time())
    rec["dateVer"] = str(info.get("dateVer") or "0")
    rec["dataVer"] = str(info.get("dataVer") or "0")
    rec["deviceid"] = str(info.get("__deviceid") or "")
    save(rec, _locate())


def status() -> dict:
    """给 CLI 用；不返回 access_key 本身。"""
    rec = load()
    if not rec:
        return {"configured": False, "path": str(path())}
    used = next((f for f in read_paths() if f.is_file()), path())
    saved_at = int(rec.get("saved_at") or 0)
    return {
        "configured": True,
        "path": str(used),
        "qq": _mask(str(rec.get("qq") or "")),
        "account": _mask(str(rec.get("username") or rec.get("uname") or "")),
        "region": rec.get("region") or "android",
        "game_uid": int(rec.get("game_uid") or 0),
        "saved_at": saved_at,
        "age_days": max(0, int((time.time() - saved_at) / 86400)) if saved_at else 0,
        "has_rg": bool(rec.get("rguid") and rec.get("rgusk")),
        "rg_days": max(0, int((time.time() - int(rec.get("rg_saved_at") or 0)) / 86400))
        if rec.get("rg_saved_at") else 0,
        "last_ok_at": int(rec.get("last_ok_at") or 0),
        "ok_days": max(0, int((time.time() - int(rec.get("last_ok_at") or 0)) / 86400))
        if rec.get("last_ok_at") else 0,
        "last_renew_by": str(rec.get("last_renew_by") or ""),
        "last_renew_at": int(rec.get("last_renew_at") or 0),
    }

# -*- coding: utf-8 -*-
"""记住登录：存 access_key（不是密码），会话失效时免扫码续期。

设计边界（重要）：
- **白名单熟人 + 显式开关**：只有 `FGOUID_WHITELIST_UIDS` 里的 QQ，在 `fgo确认`
  后带「记住我」才会记住 access_key；其他人一律不落盘（管理员也走白名单）；
- 密码只在 `tools/self_login.py` 里用一次，本模块从不接触密码；
- 存的只有 `access_key`（约 30 天）、区服、UID，文件在仓库外、权限 600；
- 凭据按 QQ 分开存（多人互不影响）；单账号绑定：凭据里的游戏 UID 必须和当前
  绑定的档案一致，否则拒绝续期；
- 续期失败一律返回 `None`，由调用方退回「需要重新登录」的老流程；
- `rguid/rgusk` 实测是一次性的（被 login.php 用一次就失效），续期只用 access_key。

环境变量：
- `FGOUID_SELF_LOGIN=off`：总开关，关掉后完全按老逻辑走；
- `FGOUID_SELF_LOGIN_CRED`：凭据文件路径（默认 `~/.config/fgouid/credentials.json`）；
- `FGOUID_WHITELIST_UIDS`：允许「记住我」的 QQ 白名单（逗号分隔）；
  旧名 `FGOUID_REMEMBER_UIDS` 继续兼容（两者同时配置时取并集）。

文件格式（v2，兼容旧版单条记录）：
    {"version": 2, "users": {"<qq>": {"access_key": ..., "region": ...}}}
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
WHITELIST_ENV = "FGOUID_WHITELIST_UIDS"
REMEMBER_ENV = "FGOUID_REMEMBER_UIDS"  # 旧名兼容
ALLOW_NAME = "remember_uids.json"
CRED_VERSION = 2
DEFAULT_NAME = "credentials.json"
# 容器/裸机共用：GsCore 数据目录里放这个名字也能读到（部署者自己放进去）
DATA_NAME = "self_credentials.json"

KEEP = ("qq", "bili_uid", "username", "uname", "nickname", "access_key",
        "region", "game_uid", "saved_at", "last_ok_at",
        "rguid", "rgusk", "rg_saved_at", "deviceid", "dateVer", "dataVer",
        "last_renew_by", "last_renew_at")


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


def _allow_file() -> Path:
    """指令维护的白名单文件（与环境变量合并使用）。"""
    from . import store

    return store.data_dir() / ALLOW_NAME


def _env_uids() -> list[str]:
    out: list[str] = []
    for name in (WHITELIST_ENV, REMEMBER_ENV):
        env = os.environ.get(name) or ""
        for x in env.split(","):
            q = x.strip()
            if q and q not in out:
                out.append(q)
    return out


def _file_uids() -> list[str]:
    try:
        file = _allow_file()
        if not file.is_file():
            return []
        raw = json.loads(file.read_text(encoding="utf-8"))
    except Exception:
        return []
    if isinstance(raw, dict):
        raw = raw.get("uids") or []
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for x in raw:
        q = str(x or "").strip()
        if q and q not in out:
            out.append(q)
    return out


def _save_file_uids(uids: list[str]) -> bool:
    try:
        file = _allow_file()
        file.parent.mkdir(parents=True, exist_ok=True)
        tmp = file.with_name(file.name + ".tmp")
        tmp.write_text(json.dumps({"uids": list(uids)}, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, file)
        return True
    except Exception:
        return False


def allowed_uids() -> list[str]:
    """白名单 = 环境变量 + 指令维护的文件（合并去重，保持顺序）。"""
    out: list[str] = []
    for q in _env_uids() + _file_uids():
        if q not in out:
            out.append(q)
    return out


def remember_allowed(qq: str | None) -> bool:
    """这个 QQ 是否在白名单里（允许使用「记住我」）。"""
    q = str(qq or "").strip()
    return bool(q) and q in allowed_uids()


def allow_add(qq: str | None) -> str:
    """把 QQ 加进白名单文件；返回 ok / exists / env / bad / fail。"""
    q = str(qq or "").strip()
    if not (q.isdigit() and 5 <= len(q) <= 12):
        return "bad"
    if q in _env_uids():
        return "env"
    uids = _file_uids()
    if q in uids:
        return "exists"
    if not _save_file_uids(uids + [q]):
        return "fail"
    return "ok"


def allow_remove(qq: str | None) -> str:
    """把 QQ 从白名单文件移除；返回 ok / env / missing / bad / fail。"""
    q = str(qq or "").strip()
    if not (q.isdigit() and 5 <= len(q) <= 12):
        return "bad"
    uids = _file_uids()
    if q in uids:
        return "ok" if _save_file_uids([x for x in uids if x != q]) else "fail"
    if q in _env_uids():
        return "env"          # 环境变量里的只能在部署配置里改
    return "missing"


def describe_allow() -> str:
    """白名单列表（给指令用）。"""
    items = allowed_uids()
    env = set(_env_uids())
    if not items:
        return ("记住登录白名单是空的。\n"
                "添加：fgo添加白名单 <QQ>　删除：fgo删除白名单 <QQ>")
    lines = [f"记住登录白名单（{len(items)} 个），这些 QQ 可在 fgo确认 后带「记住我」："]
    for i, q in enumerate(items[:50], 1):
        lines.append(f"{i}. {q}" + ("（环境变量）" if q in env else ""))
    if len(items) > 50:
        lines.append(f"… 共 {len(items)} 个")
    lines.append("添加：fgo添加白名单 <QQ>　删除：fgo删除白名单 <QQ>")
    return "\n".join(lines)


def _mask(value: str) -> str:
    value = (value or "").strip()
    if len(value) <= 4:
        return "*" * len(value)
    return value[:2] + "*" * (len(value) - 4) + value[-2:]


def _read_file(file: Path) -> dict[str, dict]:
    """读一个凭据文件 → {qq: rec}；兼容旧的单条记录格式。坏文件当空。"""
    try:
        raw = json.loads(file.read_text(encoding="utf-8"))
    except Exception:
        return {}
    users: dict[str, dict] = {}
    if not isinstance(raw, dict):
        return users
    if isinstance(raw.get("users"), dict):
        for key, rec in raw["users"].items():
            if not isinstance(rec, dict):
                continue
            if not str(rec.get("access_key") or "").strip():
                continue
            qq = str(rec.get("qq") or key).strip()
            if not qq:
                continue
            users[qq] = dict(rec, qq=qq)
        return users
    # 旧格式：整个文件就是一条记录
    qq = str(raw.get("qq") or "").strip()
    if qq and str(raw.get("access_key") or "").strip():
        users[qq] = raw
    return users


def _write_file(file: Path, users: dict[str, dict]) -> None:
    """原子写入 0600 文件。"""
    file.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps({"version": CRED_VERSION, "users": users},
                      ensure_ascii=False, indent=2)
    tmp = file.with_name(file.name + ".tmp")
    tmp.write_bytes(body.encode("utf-8"))
    try:
        os.chmod(tmp, 0o600)
        os.replace(tmp, file)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def load_all() -> dict[str, dict]:
    """读出所有已记住的 QQ 凭据（多路径按优先级合并，第一条生效）。"""
    users: dict[str, dict] = {}
    for file in read_paths():
        if not file.is_file():
            continue
        for qq, rec in _read_file(file).items():
            users.setdefault(qq, rec)
    return users


def load(qq: str | None = None) -> dict | None:
    """按 QQ 读一条凭据；不传 QQ 时只有「恰好一个用户」才返回它。"""
    users = load_all()
    if qq is not None:
        return users.get(str(qq))
    if len(users) == 1:
        return next(iter(users.values()))
    return None


def _file_of(qq: str) -> Path | None:
    """返回存着这个 QQ 的文件（用于原地更新，避免写出两份）。"""
    q = str(qq)
    for file in read_paths():
        if file.is_file() and q in _read_file(file):
            return file
    return None


def current_file(qq: str | None = None) -> Path:
    if qq is None:
        users = load_all()
        if len(users) == 1:
            qq = next(iter(users))
    found = _file_of(str(qq)) if qq is not None else None
    return found or _data_file() or path()


def save(rec: dict, file: Path | None = None) -> Path:
    """原子写入 0600 文件（按 QQ 合并，不动其他人的记录）；只写认识的字段。"""
    qq = str(rec.get("qq") or "").strip()
    if not qq:
        raise ValueError("凭据缺少 qq")
    file = file or _file_of(qq) or _data_file() or path()
    data = {k: rec[k] for k in KEEP if k in rec}
    data["qq"] = qq
    data["saved_at"] = int(data.get("saved_at") or time.time())
    users = _read_file(file) if file.is_file() else {}
    users[qq] = data
    _write_file(file, users)
    return file


def clear(qq: str | None = None) -> bool:
    """删除凭据：传 QQ 只删这个人；不传 QQ 清空所有文件（维护用）。"""
    ok = False
    for file in read_paths():
        if not file.is_file():
            continue
        if qq is None:
            try:
                file.unlink(missing_ok=True)
                ok = True
            except OSError:
                pass
            continue
        users = _read_file(file)
        if str(qq) not in users:
            continue
        users.pop(str(qq), None)
        try:
            if users:
                _write_file(file, users)
            else:
                file.unlink(missing_ok=True)
            ok = True
        except OSError:
            pass
    return ok


def available(qq: str | None = None) -> bool:
    """有没有可用配置（可按 QQ 过滤）。"""
    if disabled():
        return False
    users = load_all()
    if qq is None:
        return bool(users)
    return str(qq) in users


def renew(qq: str, expected_uid: int | str | None = None,
          expected_region: str | None = None) -> dict | None:
    """用保存的 access_key 换一份新会话；失败返回 None，不抛异常。

    `rguid/rgusk` 实测是**一次性**的（被 login.php 用一次就失效），所以续期只用
    access_key。每一步成功/失败都打日志（失败带原因）。
    续期会顶掉手机上的游戏会话，所以「凭据和当前档案不是同一个号 / 同一个区服」时
    在发请求前就返回 None，避免白踢一次。
    """
    if disabled():
        return None
    rec = load(qq)
    if not rec:
        logger.info("[FGOUID] 续期跳过：没有该 QQ 的已记住凭据")
        return None
    try:
        game_uid = int(rec.get("game_uid") or 0)
        if expected_uid and game_uid and int(expected_uid) != game_uid:
            logger.warning(f"[FGOUID] 续期跳过：凭据 UID {game_uid} 与当前档案 {expected_uid} 不一致")
            return None          # 单账号绑定：凭据和当前档案必须同一个号
        region = str(rec.get("region") or "android")
        if expected_region and expected_region != region:
            logger.warning(f"[FGOUID] 续期跳过：凭据区服 {region} 与当前 {expected_region} 不一致")
            return None          # 区服不一致：别用安卓会话去顶苹果账号
        logger.info("[FGOUID] 续期：用 access_key 申请会话中…")
        sess = login.login_game(
            str(rec["access_key"]),
            str(rec.get("bili_uid") or ""),
            str(rec.get("nickname") or rec.get("uname") or ""),
            region,
        )
    except Exception as err:
        logger.warning(f"[FGOUID] 续期：用 access_key 申请会话失败："
                       f"{type(err).__name__}: {err}")
        return None
    if not sess:
        logger.warning("[FGOUID] 续期失败：没有拿到会话")
        return None
    logger.info("[FGOUID] 续期：用 access_key 申请会话成功")
    _mark_ok(rec, "access")
    return sess


def _mark_ok(rec: dict, by: str = "") -> None:
    """记「最近一次续期成功」的时间和方式。"""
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
    """把这次扫码拿到的 access_key 记下来（不改密码，不额外发请求）。"""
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
    rec = load(qq)
    if not rec:
        return
    uid = int(game_uid or 0)
    if not uid or int(rec.get("game_uid") or 0) == uid:
        return
    rec["game_uid"] = uid
    try:
        save(rec)
    except Exception:
        pass


def store_rg(rec: dict, info: dict) -> None:
    """诊断用：把 member 返回的 rguid/rgusk 也存进凭据（只用一次，见 README）。"""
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
    save(rec)


def _status_one(qq: str, rec: dict) -> dict:
    used = _file_of(qq) or path()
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


def status(qq: str | None = None) -> dict:
    """给 CLI 用；不返回 access_key 本身。"""
    users = load_all()
    if qq is None:
        if len(users) == 1:
            qq = next(iter(users))
        else:
            return {"configured": False, "path": str(_data_file() or path()),
                    "users": sorted(users)}
    rec = users.get(str(qq))
    if not rec:
        return {"configured": False, "path": str(_data_file() or path()),
                "users": sorted(users)}
    return _status_one(str(qq), rec)

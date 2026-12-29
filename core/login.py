# -*- coding: utf-8 -*-
"""FGO 国服扫码登录 + 数据同步（插件内实现）。

流程：二维码 → 轮询授权 → B站 SDK 换 access_key → 游戏登录 → topLogin 全量
      → 遍历卡池取召唤记录 → 计算汇总 → 存 data/FGOUID/users/<uid>.json.gz

安全约定：
- 凭据只存在内存里，不落盘、不进日志
- 超时 5 分钟自动放弃；同一用户 10 分钟内只能发起一次
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

logger = logging.getLogger("FGOUID")

PKG = Path(__file__).resolve().parent.parent
PROTO_PATH = PKG / "data" / "fgo_protocol.json"
SDK_BASE = "https://line3-sdk-center-login-sh.biligame.net"

# 国服按「账号区服」分多个入口：安卓 / 苹果 / 渠道服。
# 用错入口通常也能登录（账号互通），但拿到的数据可能不全（例如 userGacha 为空），
# 所以登录时按 android → ios → uo 依次探测，谁的数据完整用谁。
REGIONS = {
    "android": {
        "name": "安卓",
        "base": "https://line3-s2-bili-fate.bilibiligame.net",
        "os": "Android OS 9 / API-28 (SP1A.210812.016/G998BXXU4BULF)",
        "ptype": "samsung SM-G998B",
        "ua": "Dalvik/2.1.0 (Linux; U; Android 9)",
    },
    "ios": {
        "name": "苹果",
        "base": "https://line3-s2-ios-fate.bilibiligame.net",
        "os": "iOS 17.2.1",
        "ptype": "iPhone15,2",
        "ua": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2_1 like Mac OS X) AppleWebKit/605.1.15",
    },
    "uo": {
        "name": "渠道",
        "base": "https://line3-s1-uo-fate.bilibiligame.net",
        "os": "Android OS 9 / API-28 (SP1A.210812.016/G998BXXU4BULF)",
        "ptype": "samsung SM-G998B",
        "ua": "Dalvik/2.1.0 (Linux; U; Android 9)",
    },
}
GAME_BASE = REGIONS["android"]["base"]
OS_STR = REGIONS["android"]["os"]
PTYPE = REGIONS["android"]["ptype"]
UA_SDK = "Mozilla/5.0 BSGameSDK"
UA_GAME = REGIONS["android"]["ua"]

# 直连，绕过系统代理
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def profile() -> dict:
    return json.loads(PROTO_PATH.read_text(encoding="utf-8"))


def _post(url: str, fields: dict, timeout: int = 20) -> bytes:
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data, headers={
        "User-Agent": UA_SDK, "Content-Type": "application/x-www-form-urlencoded"})
    with _OPENER.open(req, timeout=timeout) as r:
        return r.read()


def _decode(raw: bytes) -> dict:
    """响应可能被 base64 / gzip / zlib / urlencode 包过，逐层剥。"""
    import base64
    import gzip
    import io
    import zlib

    for _ in range(5):
        raw = raw.strip()
        if raw.startswith(b"{"):
            return json.loads(raw.decode("utf-8"))
        if raw.startswith(b"\x1f\x8b"):
            raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
        elif raw[:1] == b"x":
            raw = zlib.decompress(raw)
        elif b"%" in raw:
            raw = urllib.parse.unquote_to_bytes(raw)
        else:
            raw = base64.b64decode(raw, validate=True)
    raise ValueError("响应无法解析")


def _md5(s: str) -> str:
    return hashlib.md5(s.encode()).hexdigest()


def _sign(params: dict, key: str) -> dict:
    items = sorted((k, str(v)) for k, v in params.items() if v != "")
    params["sign"] = _md5("".join(v for _, v in items) + key)
    return params


def _sdk(action: str, extra: dict | None = None) -> dict:
    p = profile()
    params = {k: str(v) for k, v in p["sdk_base"].items()}
    params["timestamp"] = str(int(time.time() * 1000))
    params.update({k: str(v) for k, v in (extra or {}).items()})
    params["sign"] = _md5("".join(params[k] for k in sorted(params)) + p["sdk_key"])
    return _decode(_post(f"{SDK_BASE}/api/external/qrcode.login/{action}/v3", params))


def issue_qr() -> tuple[str, str]:
    """返回 (ticket, 二维码内容)。"""
    root = _sdk("generate")
    if str(root.get("code")) != "0":
        raise ValueError(f"创建二维码失败：{str(root)[:120]}")
    data = root.get("data") or {}
    ticket = str(data.get("ticket") or "")
    if not ticket:
        raise ValueError("创建二维码失败：没有 ticket")
    redirect = data.get("redirect_url")
    if redirect:
        value = redirect + "?" + urllib.parse.urlencode({
            "ticket": ticket,
            "fromNative": "biligame://portal/auth/login/qrcode",
            "id": str(data.get("game_base_id", "")),
            "st": "0",
        })
    else:
        value = "biligame://portal/auth/login/qrcode?" + ticket
    return ticket, value


def poll_ticket(ticket: str) -> dict:
    return _sdk("status", {"ticket": ticket})


MEMBER_PATH = "/rongame_beta/rgfate/60_member/logintomembercenter.php"
LOGIN_PATH = "/rongame_beta/rgfate/60_1001/login.php"


def _common(region: str) -> tuple[dict, dict]:
    """member / login.php 共用的设备与版本参数。"""
    p = profile()
    conf = REGIONS.get(region) or REGIONS["android"]
    common = {"deviceid": uuid.uuid4().hex, "os": conf["os"], "ptype": conf["ptype"],
              "appVer": p["version"], "dateVer": "0",
              "lastAccessTime": str(int(time.time())), "try": "", "dataVer": "0",
              "developmentAuthCode": p["development_code"]}
    return common, conf


def _game_post(conf: dict, path: str, fields: dict) -> dict:
    """发一次游戏接口，返回 response[0].success。"""
    url = conf["base"] + path
    req = urllib.request.Request(url, urllib.parse.urlencode(fields).encode(),
                                 headers={"User-Agent": conf["ua"],
                                          "X-Unity-Version": "2019.4.40f1",
                                          "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with _OPENER.open(req, timeout=30) as r:
            root = _decode(r.read())
    except urllib.error.HTTPError as err:
        detail = ""
        try:
            detail = err.read()[:160].decode("utf-8", "replace")
        except Exception:
            pass
        raise ValueError(f"HTTP {err.code}: {detail or '无响应体'}") from None
    rows = root.get("response") or []
    if not rows:
        raise ValueError(f"空响应：{str(root)[:120]}")
    row = rows[0]
    if str(row.get("resCode")) not in ("0", "00"):
        raise ValueError(f"resCode={row.get('resCode')} {str(row)[:120]}")
    return row.get("success") or {}


def login_game(access_key: str, uid: str, nickname: str = "", region: str = "android",
               member_only: bool = False, with_member: bool = False):
    """用 access_key 换游戏会话，返回 session（含区服）。

    ``member_only=True`` 只走 member 一步，返回它的 success 字典
    （诊断 rguid/rgusk 用；会建 rg 账号但不建会话，不顶号）。
    ``with_member=True`` 返回 ``(session, member_success)``，供续期时顺手更新 rgusk。
    """
    common, conf = _common(region)
    info = _game_post(conf, MEMBER_PATH, dict(
        common, t="22360", v="1.0.1", s="1", mac="0", imei="", bundleid="com.bilibili.fatego",
        username=nickname, type="token", rkuid=str(uid), access_token=access_key,
        rksdkid="1", rkchannel="24", version="0"))
    if not info.get("rguid"):
        raise ValueError(f"SDK 换游戏账号失败：{str(info)[:120]}")
    if member_only:
        # 带出本次的设备号：login.php 可能要求与 member 同一台设备
        return {**info, "__deviceid": common["deviceid"]}
    for k in ("dateVer", "dataVer"):
        common[k] = str(info.get(k, "0"))
    sess = _game_post(conf, LOGIN_PATH, dict(
        common, rgsid="1001", rguid=info["rguid"], rgusk=info["rgusk"], idfa="", v="1.0.1",
        mac="0", imei="", type="login", nickname=str(info["rgusk"])[:10], rkchannel="24",
        assetbundleFolder="", userAgent="1", t="20399", s="1", rksdkid="1"))
    if not sess.get("sguid"):
        raise ValueError(f"游戏登录失败：{str(sess)[:120]}")
    st = {"sguid": str(sess["sguid"]), "sgusk": str(sess["sgusk"]),
          "sgtype": str(sess.get("sgtype", "")), "sgtag": str(sess.get("sgtag", "")),
          "dateVer": common["dateVer"], "dataVer": common["dataVer"],
          "deviceid": common["deviceid"], "region": region}
    if with_member:
        return st, {**info, "__deviceid": common["deviceid"]}
    return st


def session_from_rg(rguid: str, rgusk: str, region: str = "android",
                    date_ver: str = "0", data_ver: str = "0",
                    device_id: str = "", return_raw: bool = False) -> dict:
    """诊断用：跳过 member，直接用 rguid/rgusk 换会话（会顶掉手机上的游戏）。

    尽量传入当初 member 用的 device_id / dateVer / dataVer，否则服务端可能拒绝。
    ``return_raw=True`` 时额外返回 login.php 的 success 原始字典（看字段用）。
    """
    common, conf = _common(region)
    if device_id:
        common["deviceid"] = str(device_id)
    common["dateVer"], common["dataVer"] = str(date_ver), str(data_ver)
    sess = _game_post(conf, LOGIN_PATH, dict(
        common, rgsid="1001", rguid=str(rguid), rgusk=str(rgusk), idfa="", v="1.0.1",
        mac="0", imei="", type="login", nickname=str(rgusk)[:10], rkchannel="24",
        assetbundleFolder="", userAgent="1", t="20399", s="1", rksdkid="1"))
    if not sess.get("sguid"):
        raise ValueError(f"游戏登录失败：{str(sess)[:120]}")
    st = {"sguid": str(sess["sguid"]), "sgusk": str(sess["sgusk"]),
          "sgtype": str(sess.get("sgtype", "")), "sgtag": str(sess.get("sgtag", "")),
          "dateVer": common["dateVer"], "dataVer": common["dataVer"],
          "deviceid": common["deviceid"], "region": region}
    if return_raw:
        return st, sess
    return st


def probe_region(access_key: str, uid: str, nickname: str = "",
                 order: tuple[str, ...] = ("android", "ios", "uo")) -> tuple[dict, str, int]:
    """依次试各区服入口，返回 (session, region, userGacha 池数)。

    用错入口通常也能登录，但拿到的 userGacha 可能是空的（iOS 账号尤其常见），
    所以以「能拿到抽卡卡池」为准挑入口；全都拿不到就用第一个能登录的。
    """
    first: dict | None = None
    first_region = ""
    for region in order:
        try:
            st = login_game(access_key, uid, nickname, region=region)
        except Exception as e:
            logger.debug(f"[FGOUID] 区服 {region} 登录失败：{e}")
            continue
        if first is None:
            first, first_region = st, region
        try:
            root, _ = ac_action(st, "toplogin", initial_usk(st))
            row = (root.get("response") or [{}])[0]
            rep = (root.get("cache") or {}).get("replaced") or {}
            pools = len(rep.get("userGacha") or [])
            logger.info(f"[FGOUID] 区服探测 {region}：userGacha {pools} 个池")
            if pools > 0:
                return st, region, pools
        except Exception as e:
            logger.debug(f"[FGOUID] 区服 {region} 探测失败：{e}")
    if first is None:
        raise ValueError("安卓／苹果／渠道三个入口都登录失败")
    return first, first_region, 0


def ac_action(st: dict, key: str, usk: str, extra: dict | None = None) -> tuple[dict, str]:
    p = profile()
    conf = REGIONS.get(str(st.get("region") or "android")) or REGIONS["android"]
    params = {"ac": "action", "key": key, "deviceid": st["deviceid"],
              "os": conf["os"], "ptype": conf["ptype"],
              "usk": usk, "umk": "", "rgsid": 1001, "rkchannel": 24, "cPlat": 3, "uPlat": 3,
              "userId": st["sguid"], "appVer": p["version"], "dateVer": st["dateVer"],
              "lastAccessTime": str(int(time.time())), "idempotencyKey": str(uuid.uuid4()),
              "developmentAuthCode": p["development_code"], "userAgent": 1,
              "dataVer": st["dataVer"], **(extra or {})}
    q = urllib.parse.urlencode({"_userId": st["sguid"], "_key": key,
                                "_clientLocalTime": f"{time.time() % 1000:.4f}"})
    url = f"{conf['base']}/rongame_beta/rgfate/60_1001/ac.php?{q}"
    req = urllib.request.Request(url, urllib.parse.urlencode(params).encode(), headers={
        "User-Agent": conf["ua"], "X-Unity-Version": "2019.4.40f1",
        "Content-Type": "application/x-www-form-urlencoded"})
    with _OPENER.open(req, timeout=40) as r:
        root = _decode(r.read())
    row = next((x for x in (root.get("response") or []) if x.get("nid") == key),
               (root.get("response") or [{}])[0])
    nu = row.get("usk")
    return root, (_md5(p["session_prefix"] + nu) if nu else usk)


def initial_usk(st: dict) -> str:
    return _md5(profile()["session_prefix"] + st["sgusk"])


class SessionExpired(RuntimeError):
    """会话失效，需要重新扫码登录。"""


async def top_login(st: dict, usk: str | None = None) -> tuple[dict, str]:
    """只取一次 topLogin（全量快照），返回 (rep, usk)。会话失效抛 SessionExpired。"""
    root, usk = await asyncio.to_thread(
        ac_action, st, "toplogin", usk or initial_usk(st))
    row = (root.get("response") or [{}])[0]
    code = str(row.get("resCode") or "0")
    if code not in ("0", "00"):      # 国服成功码是 "00"
        detail = ((row.get("fail") or {}).get("detail") or "")
        raise SessionExpired(f"resCode {code}: {detail[:60]}")
    cache = root.get("cache") or {}
    rep = cache.get("replaced") or {}
    if not rep.get("userGame"):
        raise SessionExpired("响应里没有 userGame")
    rep["__updated__"] = cache.get("updated") or {}
    return rep, usk


def is_friend_point(gacha_id: int) -> bool:
    """友情点池：记录里最多三星，对五星统计没用，不同步也不展示。"""
    try:
        from .db import _conn

        con = _conn()
        try:
            row = con.execute("SELECT gacha_type FROM gacha_names WHERE id = ?",
                              (int(gacha_id),)).fetchone()
        finally:
            con.close()
        if row and str(row[0]) == "friendPoint":
            return True
        from .recent_record import _gacha_overrides

        info = _gacha_overrides().get(int(gacha_id))
        return bool(info) and str(info.get("gtype") or "") == "friendPoint"
    except Exception:
        return False


def friend_point_ids() -> set[str]:
    """所有友情点池 ID（字符串键）：不参与抽卡统计/缺口判定。"""
    out: set[str] = set()
    try:
        from .db import _conn

        con = _conn()
        try:
            out = {str(r[0]) for r in con.execute(
                "SELECT id FROM gacha_names WHERE gacha_type = 'friendPoint'")}
        finally:
            con.close()
    except Exception:
        pass
    try:
        from .recent_record import _gacha_overrides

        for gid, info in _gacha_overrides().items():
            if str((info or {}).get("gtype") or "") == "friendPoint":
                out.add(str(gid))
    except Exception:
        pass
    return out


def is_stale_long_pool(gacha_id: int, since: int) -> bool:
    """长期挂着但「早就不可能有新记录」的池：新手池、以及开在保留期很久之前的福袋。

    这类池在游戏里 ended_at 是 2038 年（永不过期），但抽数是当年攒的，
    拉它们只会拿到空记录，白费请求。
    """
    try:
        from .db import _conn

        con = _conn()
        try:
            row = con.execute(
                "SELECT name, gacha_type, started_at FROM gacha_names WHERE id = ?",
                (int(gacha_id),)).fetchone()
        finally:
            con.close()
        if not row:
            from .recent_record import _gacha_overrides
            ov = _gacha_overrides().get(int(gacha_id))
            if not ov:
                return False
            row = (ov.get("name"), ov.get("gtype"), ov.get("started_at"))
        name, gtype, started = str(row[0] or ""), str(row[1] or ""), int(row[2] or 0)
        if "新手教程" in name:
            return True
        # 福袋是短期活动，开始时间早于保留边界半年以上就不可能是最近抽的
        return gtype == "chargeStone" and started < since - 180 * 86400
    except Exception:
        return False


def open_gacha_ids(now: int | None = None) -> set[int]:
    """当前仍在开放中的卡池 ID（按 gacha_names 的 started_at / ended_at）。

    刷新时只补这些池：关掉的池不可能再有新抽，没必要每次扫几百个。
    卡池表不可用时返回空集合，调用方退回按基线差分。
    """
    now = int(now or time.time())
    try:
        from .db import _conn

        con = _conn()
        try:
            rows = con.execute(
                "SELECT id FROM gacha_names WHERE ended_at > ? AND started_at <= ?",
                (now, now)).fetchall()
        finally:
            con.close()
        return {int(r[0]) for r in rows}
    except Exception:
        return set()


def _user_times(rep: dict) -> dict[int, int]:
    out: dict[int, int] = {}
    for r in (rep or {}).get("userGacha") or []:
        try:
            gid = int(r.get("gachaId") or 0)
            ts = int(r.get("createdAt") or r.get("updatedAt") or 0)
        except (TypeError, ValueError):
            continue
        if gid and ts:
            out[gid] = ts
    return out


def pools_in_window(gacha_ids: list[int], since: int,
                    user_times: dict[int, int] | None = None) -> set[int]:
    """挑出「since 之后还可能查到逐抽」的卡池。

    已知卡池按卡池表的 started_at / ended_at 判断；卡池表没收录的 ID 用
    ``userGacha.createdAt``（≈开池日）判断：只有落在窗口内才请求。不能对未收录 ID
    一律保留——老账号有大量 5000xxxx 未收录池，会把候选撑到几百个、登录同步极慢。
    没有传入 user_times 的旧调用仍保守保留。
    """
    if not since or not gacha_ids:
        return set(gacha_ids)
    from .db import _conn

    out: set[int] = set()
    known: set[int] = set()
    con = _conn()
    try:
        for i in range(0, len(gacha_ids), 400):
            chunk = gacha_ids[i:i + 400]
            marks = ",".join("?" * len(chunk))
            rows = con.execute(
                f"""SELECT id, ended_at, started_at FROM gacha_names
                     WHERE id IN ({marks})""", chunk).fetchall()
            for gid, ended, started in rows:
                gid = int(gid)
                known.add(gid)
                ended, started = int(ended or 0), int(started or 0)
                if (ended >= since or (ended == 0 and started >= since)
                        or (ended == 0 and started == 0)):   # 常驻/占位日期：保守拉一次
                    out.add(gid)
                elif user_times and int(user_times.get(gid) or 0) >= since:
                    # 卡池表时间可能滞后/缺失；userGacha.createdAt 是官方给的池时间
                    out.add(gid)
    except Exception:
        return set(gacha_ids)
    finally:
        con.close()
    # 人工补录的池按补录时间判断；完全没元数据的池保守保留
    try:
        from .recent_record import _gacha_overrides

        ov = _gacha_overrides()
    except Exception:
        ov = {}
    for gid in gacha_ids:
        if gid in known:
            continue
        info = ov.get(gid)
        if info:
            ended = int(info.get("ended_at") or 0)
            started = int(info.get("started_at") or 0)
            if ended >= since or (ended == 0 and started >= since):
                out.add(gid)
            continue
        if user_times is None:
            out.add(gid)          # 旧调用：元数据缺失，保守保留
        elif int(user_times.get(gid) or 0) >= since:
            out.add(gid)          # 未收录但有官方池时间，且在窗口内
    return out


def retention_cutoff(known_hist: dict | None, fallback_days: int = 70) -> int:
    """从**已存的逐抽记录**里推算游戏的保留边界（最早一条记录的时间）。

    游戏保留期是滚动窗口，具体多长会随版本变，所以不写死天数：
    先看历史里最早的那条记录，再往前留 1 天余量。
    没有任何历史时返回 0，表示「还没法判断」，由调用方先探一个池。
    """
    ts = []
    for rows in (known_hist or {}).values():
        for r in rows or []:
            try:
                ts.append(int(r[2]))
            except (IndexError, TypeError, ValueError):
                continue
    if not ts:
        return 0
    return min(ts) - 86400


def _hist_windows(rep: dict) -> dict[int, tuple[int, int]]:
    """卡池开放窗口（started_at, ended_at），用于过滤轮换系列混回的行。

    优先读卡池表 ``gacha_names``；缺失时只用 ``userGacha`` 的显式开/关池字段
    （createdAt/openedAt、closedAt/endedAt）兜底。**不能用 updatedAt 当结束时间**：
    新卡池在入库前首次同步时，updatedAt 往往等于 createdAt（首抽/记录创建时间），
    拿它当右边界会把当天稍晚的抽卡记录全部过滤掉，造成假缺口。
    只返回至少有一个有效边界的池。
    """
    out: dict[int, tuple[int, int]] = {}
    ids: list[int] = []
    rows_ug = []
    for r in (rep or {}).get("userGacha") or []:
        try:
            gid = int(r.get("gachaId") or 0)
        except (TypeError, ValueError):
            continue
        if gid > 0:
            rows_ug.append((gid, r))
            if gid not in ids:
                ids.append(gid)
    if ids:
        try:
            from .db import _conn

            con = _conn()
            try:
                for i in range(0, len(ids), 400):
                    chunk = ids[i:i + 400]
                    marks = ",".join("?" * len(chunk))
                    for gid, started, ended in con.execute(
                            f"SELECT id, started_at, ended_at FROM gacha_names "
                            f"WHERE id IN ({marks})", tuple(chunk)).fetchall():
                        s, e = int(started or 0), int(ended or 0)
                        if s > 0 and (e == 0 or e >= s):
                            out[int(gid)] = (s, e)
            finally:
                con.close()
        except Exception:
            pass
    for gid, r in rows_ug:
        try:
            start = int(r.get("createdAt") or r.get("openedAt") or 0)
            end = int(r.get("closedAt") or r.get("endedAt") or 0)
        except (TypeError, ValueError):
            continue
        cur = out.get(gid)
        if cur:
            s, e = cur
            if not s:
                s = start
            if not e:
                e = end
            if s > 0 and (e == 0 or e >= s):
                out[gid] = (s, e)
        elif start > 0 and (end == 0 or end >= start):
            out[gid] = (start, end)
    return out


def filter_hist_rows(rows: list[dict], gid: int | str,
                     started_at: int = 0, ended_at: int = 0) -> list[dict]:
    """只保留属于请求卡池的逐抽行。

    ``gachadrawhistory`` 对「每日轮换全骑推荐召唤」等池，会返回同系列
    多天/多个 gachaId 的历史行；部分行不带 gachaId（或同一批行被各轮换池
    重复返回）。先按行内 gachaId（存在时）过滤，再按该池开放窗口
    ``started_at..ended_at``（闭区间）过滤；无 createdAt 的行保留兼容。
    不这样过滤会把多个池的记录并进一个池，造成卡行数 ≠ userGacha.num 的假缺口。
    """
    want = str(gid)
    try:
        start = int(started_at or 0)
        end = int(ended_at or 0)
    except (TypeError, ValueError):
        start = end = 0
    if start and end and end < start:
        start = end = 0
    out: list[dict] = []
    for row in rows or []:
        if isinstance(row, dict):
            rid = row.get("gachaId")
            if rid is not None and str(rid) != want:
                continue
            try:
                ts = int(row.get("createdAt") or 0)
            except (TypeError, ValueError):
                ts = 0
            if ts:
                if start and ts < start:
                    continue
                if end and ts > end:
                    continue
        out.append(row)
    return out


async def fetch_histories(st: dict, rep: dict, usk: str,
                          only: set[int] | None = None,
                          delay: float = 0.45, limit: int = 0,
                          since: int = 0,
                          progress=None) -> tuple[dict[str, list[dict]], str, set[int]]:
    """按需拉卡池召唤记录。返回 (histories, usk, handled)。

    ``handled`` = 本次已经「问过游戏」的卡池：成功拿到（含空结果）或按保留期
    明确跳过的池。调用方只对 handled 里的池推进 ``hist_seen``；请求失败的池
    不推进，下次登录会重试（旧实现失败也推进，导致该池永久缺口）。
    """
    pools = [(int(r["gachaId"]), int(r.get("num") or 0))
             for r in (rep.get("userGacha") or []) if int(r.get("num") or 0) > 0]
    pools = [p for p in pools if not is_friend_point(p[0])]
    pools.sort(key=lambda x: -x[1])
    windows = _hist_windows(rep)
    probe: dict[str, list[dict]] = {}
    handled: set[int] = set()
    if not since and pools and only is None:
        # 没有历史记录可用：先探一个池（抽数最多的），用它的最早记录当保留边界
        pgid = pools[0][0]
        try:
            r, usk = await asyncio.to_thread(ac_action, st, "gachadrawhistory", usk,
                                             {"gachaId": str(pgid)})
            raw_rows = (((r.get("cache") or {}).get("replaced") or {}).get("userGachadrawHistory")
                        or ((r.get("cache") or {}).get("replaced") or {}).get("userGachaDrawHistory")
                        or [])
            # 探针边界用「按 gachaId 过滤后（不裁窗口）」的最早行，避免轮换池窗口
            # 把保留边界算窄；真正落盘的探针行仍按该池开放窗口过滤。
            probe_rows = filter_hist_rows(raw_rows, pgid)
            rows = filter_hist_rows(raw_rows, pgid, *windows.get(pgid, (0, 0)))
            handled.add(pgid)
            if rows:
                probe[str(pgid)] = rows
            if probe_rows:
                earliest = min(int(x["createdAt"]) for x in probe_rows if x.get("createdAt"))
                # 常驻/剧情池的历史可能横跨好几年，直接拿来当边界会导致「几百个池全拉一遍」
                floor = int(time.time()) - 100 * 86400
                since = max(earliest - 86400, floor)
                logger.info(f"[FGOUID] 探针池 {pgid} 最早记录 {int(time.time()) - earliest} 秒前，"
                            f"遍历边界收紧到 {int((time.time() - since) / 86400)} 天前")
        except Exception as e:
            logger.debug(f"[FGOUID] 探针失败：{e}")
        if not since:
            # 探针失败：按固定窗口遍历，绝不退回「全部卡池」
            since = int(time.time()) - 75 * 86400
            logger.info("[FGOUID] 探针失败，按 75 天窗口遍历卡池")
        await asyncio.sleep(delay)
    all_ids = {gid for gid, _n in pools}
    if since:
        keep = pools_in_window([gid for gid, _n in pools], since,
                               _user_times(rep) or None)
        pools = [p for p in pools if p[0] in keep and not is_stale_long_pool(p[0], since)]
    if limit:
        pools = pools[:limit]
    if only is not None:
        pools = [p for p in pools if p[0] in only]
    # 被保留期/窗口排除的池：明确「问过了」，不再反复重试
    handled |= all_ids - {gid for gid, _n in pools}
    histories: dict[str, list[dict]] = dict(probe)
    if progress and pools:
        # 先报一次总数：调用方可以据此告诉用户「本次要补几个池、大概多久」
        await progress(0, len(pools), len(histories))
    fail: set[int] = set()
    for i, (gid, _n) in enumerate(pools, 1):
        try:
            r, usk = await asyncio.to_thread(ac_action, st, "gachadrawhistory", usk,
                                             {"gachaId": str(gid)})
            rows = ((r.get("cache") or {}).get("replaced") or {}).get("userGachaDrawHistory") or []
            rows = filter_hist_rows(rows, gid, *windows.get(gid, (0, 0)))
            handled.add(gid)
            if rows:
                histories[str(gid)] = rows
        except Exception as e:
            fail.add(gid)
            logger.warning(f"[FGOUID] 抽卡记录拉取失败 gacha={gid}：{e}")
        if progress and (i % 25 == 0 or i == len(pools)):
            await progress(i, len(pools), len(histories))
        await asyncio.sleep(delay)
    if fail:
        logger.warning(f"[FGOUID] 抽卡记录本次失败 {len(fail)} 个池，下次登录重试")
    return histories, usk, handled


async def fetch_all(st: dict, delay: float = 0.45, limit: int = 0,
                    progress=None) -> tuple[dict, dict]:
    """全量：topLogin + 所有卡池记录。"""
    rep, usk = await top_login(st)
    histories, _usk, _handled = await fetch_histories(st, rep, usk, delay=delay, limit=limit,
                                                    progress=progress)
    return rep, histories


async def fetch_home(st: dict, usk: str) -> dict:
    """取一次 home，拿到当前体力等 topLogin 里没有的字段。失败返回 {}。"""
    try:
        r, _usk = await asyncio.to_thread(ac_action, st, "home", usk)
        rep = ((r.get("cache") or {}).get("replaced") or {})
        rows = rep.get("userGame") or []
        return rows[0] if rows else {}
    except Exception:
        return {}


def compact(rows: list[dict]) -> list[list]:
    """只保留计算需要的字段：[giftType, objectId, createdAt]。"""
    out = []
    for r in rows:
        try:
            out.append([int(r.get("giftType") or 0), int(r.get("objectId") or 0),
                        int(r.get("createdAt") or 0)])
        except (TypeError, ValueError):
            continue
    return out


def expand(rows: list[list]) -> list[dict]:
    return [{"giftType": g, "objectId": o, "createdAt": t} for g, o, t in rows]


def changed_pools(rep: dict, known_nums: dict, known_hist: dict,
                  eligible: set[int] | None = None) -> set[int]:
    """算出需要重新拉取的卡池：抽数变了、或上次没同步过。

    known_nums 记录上次成功问过游戏的池子（``hist_seen``，失败不推进）；
    ``eligible`` 传「记录窗口内还可能查到数据」的池子，避免为几年前的池
    白跑几百次请求（未同步过的老池本来也拉不到逐抽）。
    """
    todo = set()
    for r in rep.get("userGacha") or []:
        try:
            gid = int(r["gachaId"])
            num = int(r.get("num") or 0)
        except (TypeError, ValueError):
            continue
        if num <= 0 or is_friend_point(gid):
            continue
        prev = known_nums.get(str(gid))
        if prev is None:
            if eligible is not None and gid not in eligible:
                continue          # 太老的池：游戏端已经没有逐抽，不用拉
            todo.add(gid)
        elif int(prev) != num:
            todo.add(gid)
    return todo

# -*- coding: utf-8 -*-
"""Chaldea 阵容查询（只读）：关卡 → 玩家共享阵容 → 结构化模型。

三条外部接口，**都不需要账号**：

  Atlas API   https://api.atlas.chaldea.center          关卡 / 活动 / war 结构
  Chaldea     https://api.chaldea.center/api/v1/teams/  玩家上传的阵容（按关卡）

从者 / 礼装 / 御主礼装的**名称走本地 data/fgo.db**，查不到才回落 Atlas——
这样热路径零网络、也不依赖仓库外的东西。

照搬 wiki 版 ``~/chaldea/chaldea_query.py`` 实测出来的坑（别重踩）：

  * 阵容 ``data`` = ``'G' + base64url(gzip(json))``，**首字符必须去掉**
  * 阵容参数必须 camelCase（``questId``），写成 ``quest_id`` 会被静默忽略、
    返回全库数据（``total`` 会飙到上万，所以下面加了 total 上限断言）
  * 阵容按 ``questId + phase + enemyHash`` 三者对齐，缺一个就会混进别的关卡
  * ``backupSvts`` 定长 6 槽，空位是 ``null``
  * 国服 quest 经常没有 ``enemyHash``，要回落日服拿
  * 社区接口没有限流承诺：默认 0.5s 一个请求，并且全部落盘缓存
"""
from __future__ import annotations

import gzip
import base64
import hashlib
import json
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional

from . import store
from .db import DB_PATH

ATLAS = "https://api.atlas.chaldea.center"
API = "https://api.chaldea.center"
UA = "FGOUID/0.2 (GsCore plugin, read-only)"

TTL = {
    "events": 24 * 3600,     # basic_event 索引
    "wars": 24 * 3600,       # basic_war 索引
    "war": 7 * 86400,        # 单个 war 的关卡表
    "quest": 7 * 86400,      # 单个关卡
    "teams": 1800,           # 玩家阵容（点赞数会变，别缓存太久）
    "current": 1800,         # 「当前活动最高难度」的解析结果
}

MAX_TOTAL = 5000       # 阵容接口没按关卡过滤时的兜底阈值
FILTER_SCAN = 200      # 按从者筛时一次最多看多少队（接口 limit 上限）
_FILTER_CACHE: dict = {}
THROTTLE = 0.5         # 两次请求最小间隔（秒），社区服务器别打太狠

_lock = threading.Lock()
_last_req = [0.0]
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# ---------------------------------------------------------------- 缓存 + HTTP

def cache_dir() -> Path:
    p = store.file("chaldea")
    p.mkdir(parents=True, exist_ok=True)
    return p


def _throttle() -> None:
    with _lock:
        gap = time.time() - _last_req[0]
        if gap < THROTTLE:
            time.sleep(THROTTLE - gap)
        _last_req[0] = time.time()


def _cache_file(url: str) -> Path:
    return cache_dir() / (hashlib.sha1(url.encode("utf-8")).hexdigest() + ".json")


def _get(url: str, ttl: Optional[int] = None, retries: int = 3) -> Any:
    """带磁盘缓存的 GET。ttl=None 表示不缓存。"""
    cf = _cache_file(url)
    if ttl:
        try:
            blob = json.loads(cf.read_text(encoding="utf-8"))
            if time.time() - blob["t"] < ttl:
                return blob["d"]
        except Exception:
            pass
    last: Optional[Exception] = None
    for i in range(retries):
        try:
            _throttle()
            req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                       "Accept": "application/json"})
            with _opener.open(req, timeout=30) as r:
                data = json.loads(r.read())
            if ttl:
                try:
                    cf.write_text(json.dumps({"t": time.time(), "d": data},
                                             ensure_ascii=False), encoding="utf-8")
                except Exception:
                    pass
            return data
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 401, 403, 404, 422):
                break
            time.sleep(0.8 * (i + 1))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.8 * (i + 1))
    raise RuntimeError(f"请求失败 {url}: {last}")


# ---------------------------------------------------------------- 本地名称库

_names: dict[str, dict] = {"svt": {}, "ce": {}, "mc": {}}


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def svt_info(svt_id: int | str) -> dict:
    """{name, cls, rarity}；先本地库（CN 优先），miss 再问 Atlas。"""
    sid = str(svt_id)
    hit = _names["svt"].get(sid)
    if hit is not None:
        return hit
    info = {"name": sid, "cls": "", "rarity": 0}
    try:
        with _db() as con:
            rows = con.execute(
                "SELECT COALESCE(name_cn, name_jp) AS name, servant_class, rarity FROM servant_entities WHERE id=?", (sid,)
            ).fetchall()
        if rows:
            cn = next((r for r in rows if (r["name"] or "").strip()), rows[0])
            info = {"name": cn["name"] or sid, "cls": cn["servant_class"] or "",
                    "rarity": int(cn["rarity"] or 0)}
    except Exception:
        pass
    if info["rarity"] == 0:
        try:
            d = _get(f"{ATLAS}/nice/CN/svt/{sid}", TTL["quest"])
            info = {"name": d.get("name") or sid, "cls": d.get("className") or "",
                    "rarity": int(d.get("rarity") or 0)}
        except Exception:
            pass
    _names["svt"][sid] = info
    return info


def svt_name(svt_id: int | str) -> str:
    return svt_info(svt_id)["name"]


def svt_class_key(svt_id: int | str) -> str:
    """Atlas className → card/assets 里的职阶图标键。"""
    cls = (svt_info(svt_id).get("cls") or "").lower()
    if cls in CLASS_KEYS:
        return cls
    if cls.startswith("beast"):
        return "beast"
    return ""


# 冠位职阶 id = 10000 + 普通职阶 id（Atlas ClassIcons/class1_{id}.png）
GRAND_CLASS_ID = {"saber": 10001, "archer": 10002, "lancer": 10003, "rider": 10004,
                  "caster": 10005, "assassin": 10006, "berserker": 10007,
                  "shielder": 10008, "ruler": 10009, "alterego": 10010,
                  "avenger": 10011, "mooncancer": 10023, "foreigner": 10025,
                  "pretender": 10028}

CLASS_KEYS = {"saber", "archer", "lancer", "rider", "caster", "assassin", "berserker",
              "shielder", "ruler", "avenger", "alterego", "mooncancer", "foreigner",
              "pretender", "beast"}


def ce_name(ce_id: int | str) -> str:
    cid = str(ce_id)
    if cid in _names["ce"]:
        return _names["ce"][cid]
    name = ""
    try:
        with _db() as con:
            row = con.execute("SELECT name FROM ce_names WHERE id=?", (cid,)).fetchone()
        name = (row["name"] if row else "") or ""
    except Exception:
        pass
    if not name:
        for region in ("CN", "JP"):
            try:
                name = _get(f"{ATLAS}/nice/{region}/equip/{cid}", TTL["quest"]).get("name") or ""
                if name:
                    break
            except Exception:
                continue
    _names["ce"][cid] = name or f"礼装 {cid}"
    return _names["ce"][cid]


def mc_info(mc_id: int | str) -> dict:
    """御主礼装 {id, name, icon_url}。"""
    mid = str(mc_id)
    hit = _names["mc"].get(mid)
    if hit is not None:
        return hit
    info = {"id": int(mid) if mid.isdigit() else 0, "name": f"御主礼装 {mid}",
            "icon_url": ""}
    try:
        with _db() as con:
            row = con.execute("SELECT name, icon_url FROM mystic_codes WHERE id=?",
                              (mid,)).fetchone()
        if row:
            info = {"id": info["id"], "name": row["name"] or info["name"],
                    "icon_url": row["icon_url"] or ""}
    except Exception:
        pass
    if info["name"].startswith("御主礼装 "):
        for region in ("CN", "JP"):
            try:
                d = _get(f"{ATLAS}/nice/{region}/MC/{mid}", TTL["quest"])
                if d.get("name"):
                    info["name"] = d["name"]
                    break
            except Exception:
                continue
    _names["mc"][mid] = info
    return info


def mc_name(mc_id: int | str) -> str:
    return mc_info(mc_id)["name"]


# ---------------------------------------------------------------- 关卡 / 活动

URL_RE = re.compile(r"quest/(\d+)(?:/(\d+))?")
SPEC_RE = re.compile(r"^(\d{4,})(?:/(\d+))?$")


def parse_quest_spec(spec: str) -> Optional[tuple[int, Optional[int]]]:
    """94150109 / 94150109/1 / chaldea、atlas 的 quest URL。"""
    s = (spec or "").strip()
    m = URL_RE.search(s) or SPEC_RE.match(s)
    if not m:
        return None
    return int(m.group(1)), (int(m.group(2)) if m.group(2) else None)


def fetch_quest(qid: int, phase: Optional[int] = None, region: str = "CN") -> dict:
    """按 region 优先取；缺数据自动回落另一个区服。"""
    errors = []
    for r in [region] + [x for x in ("CN", "JP") if x != region]:
        path = f"/nice/{r}/quest/{qid}" + (f"/{phase}" if phase else "")
        try:
            return _get(ATLAS + path, TTL["quest"])
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
    raise RuntimeError(f"关卡 {qid}/{phase or ''} 查不到：{errors[-1] if errors else '-'}")


def fetch_war(wid: int, region: str = "CN") -> dict:
    return _get(f"{ATLAS}/nice/{region}/war/{wid}", TTL["war"])


def _war_quests(war: dict) -> list[dict]:
    out: list[dict] = []
    out.extend(war.get("quests") or [])
    for spot in war.get("spots") or []:
        out.extend(spot.get("quests") or [])
    return out


def flat(text: str) -> str:
    """Atlas 的 longName 里带换行，展示前压成一行。"""
    return re.sub(r"\s+", " ", text or "").strip()


def _canon(text: str) -> str:
    return re.sub(r"[\s：:·・/／\n\-—－！!？?【】\[\]]", "", text or "").lower()


PKG = Path(__file__).resolve().parent.parent
SCHEDULE = PKG / "overrides" / "event_schedule.json"


def _schedule_dt(value: str, end: bool = False) -> Optional[float]:
    """排期时间：支持 `YYYY-MM-DD`（整天）和 `YYYY-MM-DD HH:MM`（宽窗口够用）。"""
    import datetime as _dt

    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = _dt.datetime.strptime(text[:len(fmt) + 2] if fmt == "%Y-%m-%d" else text, fmt)
        except ValueError:
            continue
        if fmt == "%Y-%m-%d" and end:
            dt = dt.replace(hour=23, minute=59, second=59)
        return dt.timestamp()
    return None


def schedule_rows() -> list[dict]:
    try:
        rows = json.loads(SCHEDULE.read_text(encoding="utf-8"))
    except Exception:
        return []
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def scheduled_event(now: float | None = None) -> Optional[dict]:
    """我们自己的活动时间表里，此刻正在进行的那个活动（后开的优先）。"""
    now = now or time.time()
    live = []
    for r in schedule_rows():
        if not r.get("start"):
            continue
        st = _schedule_dt(r.get("start"))
        if st is None:
            continue
        en = _schedule_dt(r.get("end"), end=True)
        if en is None:
            en = now + 86400
        if st <= now < en:
            live.append((st, r))
    if not live:
        return None
    live.sort(key=lambda x: -x[0])
    return live[0][1]


def _variant_for(entry: dict, key: str) -> Optional[dict]:
    variants = entry.get("variants") or {}
    if not isinstance(variants, dict):
        return None
    for k, v in variants.items():
        if _class_group(str(k)) == _class_group(key):
            return v if isinstance(v, dict) else {}
    return None


def _class_group(text: str) -> str:
    """职阶叫法归一：剑/剑士/Saber → 剑；ex1/额外Ⅰ 保持区分。"""
    c = _canon(str(text or ""))
    if not c:
        return ""
    words_map = globals().get("VARIANT_CLASS_WORDS") or GRAND_WORDS
    for k, words in words_map.items():
        ck = _canon(k)
        if c == ck or any(c == _canon(w) for w in words):
            return ck
    return c


def match_schedule(query: str) -> Optional[dict]:
    """显式活动名查询：`终章柱子战 剑` / `终章击退战 剑士` / `柱子战`。

    排期条目即使还没到 start（活动未开）也认名字，方便提前支持指令；
    start/end 只决定「裸 fgo阵容」的当前活动窗口。
    """
    q = (query or "").strip()
    if not q:
        return None
    names = []
    for row in schedule_rows():
        nm = str(row.get("name") or "").strip()
        if nm:
            names.append((len(nm), row, nm, "name"))
        for a in row.get("aliases") or []:
            a = str(a or "").strip()
            if a:
                names.append((len(a), row, a, "alias"))
    if not names:
        return None
    names.sort(key=lambda x: -x[0])
    for _, row, nm, _src in names:
        if not q.startswith(nm):
            continue
        rest = q[len(nm):].strip(" \t:：/-_，,。")
        variants = row.get("variants") or {}
        if rest and isinstance(variants, dict):
            vk = None
            tier = ""
            if _variant_for(row, rest) is not None:
                vk = next((k for k in variants
                           if _class_group(str(k)) == _class_group(rest)), None)
            else:
                toks = rest.replace("　", " ").split()
                if toks and _variant_for(row, toks[0]) is not None:
                    vk = next((k for k in variants
                               if _class_group(str(k)) == _class_group(toks[0])), None)
                    tier = "".join(toks[1:])
                else:
                    mm = re.match(r"^(.*?)([αβγδεζΑΒΓΔΕΖ]+)$", rest)
                    if mm and _variant_for(row, mm.group(1)) is not None:
                        vk = next((k for k in variants
                                   if _class_group(str(k)) == _class_group(mm.group(1))), None)
                        tier = mm.group(2)
            if vk is not None:
                v = variants[vk] if isinstance(variants.get(vk), dict) else {}
                qid = v.get("qid") or row.get("qid")
                tiers = v.get("tiers")
                if isinstance(tiers, dict) and tiers:
                    t = (tier or v.get("default_tier") or row.get("default_tier") or "ζ").strip()
                    # 允许输入小写希腊字母/首字母
                    t = {"ζ": "ζ", "ε": "ε", "δ": "δ", "γ": "γ", "β": "β", "α": "α"}.get(t, t)
                    t = {"z": "ζ", "e": "ε", "d": "δ", "g": "γ", "b": "β", "a": "α"}.get(t.lower(), t)
                    qid = tiers.get(t, qid)
                return {"entry": row, "variant": str(vk), "name": str(row.get("name") or nm),
                        "qid": qid,
                        "query": v.get("query") or row.get("query") or q}
        if not rest:
            key = row.get("default")
            v = _variant_for(row, str(key)) if key and isinstance(variants, dict) else None
            if v:
                return {"entry": row, "variant": str(key), "name": str(row.get("name") or nm),
                        "qid": v.get("qid") or row.get("qid"),
                        "query": v.get("query") or row.get("query") or q}
            return {"entry": row, "variant": None, "name": str(row.get("name") or nm),
                    "qid": row.get("qid"), "query": row.get("query") or q}
        # 排期里有该活动名，但这个后缀不是已登记职阶：仍标记为已排期，按原串试查
        return {"entry": row, "variant": None, "name": str(row.get("name") or nm),
                "qid": None, "query": q}
    return None


PERMANENT_EVENT_HORIZON = 400 * 86400


def event_is_current(e: dict, now: float) -> bool:
    """Atlas eventQuest 是否是当前限时活动（排除 endedAt=2029/2038 的常驻占位）。"""
    try:
        st = float(e.get("startedAt") or 0)
        en = float(e.get("endedAt") or 9e18)
    except (TypeError, ValueError):
        return False
    if not (st < now < en):
        return False
    if en - now > PERMANENT_EVENT_HORIZON:
        return False
    return True


def current_quest(region: str = "CN") -> Optional[dict]:
    """当前活动 → 最高难度周回本。

    顺序：进行中的活动按开始时间倒序 → war（优先 warIds，缺失时按名字匹配，
    冠位戴冠战这类活动就是 warIds 为空的）→ 该 war 里 ``type in (event, free)``
    且 AP≥20 的关卡 → AP 最大、并列取 quest id 最新（= 最后一站）。
    结果缓存 30 分钟。
    """
    # ① 先看我们自己的活动时间表：活动一开就立刻生效，不等 Atlas 事件同步
    try:
        ev = scheduled_event()
    except Exception:
        ev = None
    if ev:
        qid = ev.get("qid")
        qtext = ev.get("query")
        if not qid and not qtext and ev.get("default"):
            v = _variant_for(ev, str(ev.get("default")))
            if v:
                qid, qtext = v.get("qid"), v.get("query")
        if not qid and qtext:
            rows = search_quests(str(qtext), 30)
            if rows:
                qid = max(int(r["id"]) for r in rows)
        if qid:
            try:
                meta = resolve_quest(int(qid), None, region)
                return {"qid": int(qid), "ap": meta.get("ap") or 0,
                        "event": str(ev.get("name") or ""), "preview": False,
                        "scheduled": True}
            except Exception:
                pass
        else:
            variants = ev.get("variants") if isinstance(ev.get("variants"), dict) else {}
            if variants:
                msg = (f"当前排期活动「{ev.get('name') or '未命名活动'}」分职阶，"
                       f"请用 fgo阵容 {ev.get('name') or ''} <职阶> 查询"
                       f"（{'/'.join(str(k) for k in variants)}）")
            else:
                msg = (f"当前排期活动「{ev.get('name') or '未命名活动'}」已登记，"
                       f"但还没有可用的关卡数据/ID；请稍后再试")
            return {"pending": True, "qid": None,
                    "event": str(ev.get("name") or ""), "message": msg}

    cf = cache_dir() / f"__current_v2_{region}.json"
    try:
        blob = json.loads(cf.read_text(encoding="utf-8"))
        if time.time() - blob["t"] < TTL["current"]:
            return blob["d"]
    except Exception:
        pass

    try:
        events = _get(f"{ATLAS}/export/{region}/basic_event.json", TTL["events"])
        wars = _get(f"{ATLAS}/export/{region}/basic_war.json", TTL["wars"])
    except Exception:
        return None

    now = time.time()
    live = [e for e in events if event_is_current(e, now)]
    live.sort(key=lambda e: -(e.get("startedAt") or 0))

    war_index = [(w.get("id"), _canon(w.get("longName") or w.get("name") or "")) for w in wars]
    found: Optional[dict] = None
    tries = 0
    for ev in live:
        if ev.get("type") != "eventQuest":
            continue
        wids = [int(w) for w in (ev.get("warIds") or [])]
        if not wids:
            ce = _canon(ev.get("name") or "")
            if len(ce) < 3:
                continue
            wids = [wid for wid, cw in war_index if cw and cw in ce]
        for wid in wids[:4]:
            tries += 1
            if tries > 6:          # 最多探 6 个 war，别让首屏等太久
                break
            try:
                war = fetch_war(wid, region)
            except Exception:
                continue
            pool = [q for q in _war_quests(war)
                    if q.get("type") in ("event", "free") and (q.get("consume") or 0) >= 20]
            if not pool:
                continue
            best = max(pool, key=lambda q: ((q.get("consume") or 0), int(q.get("id") or 0)))
            found = {
                "qid": int(best["id"]),
                "war_id": int(wid),
                "name": best.get("name") or f"关卡 {best['id']}",
                "ap": int(best.get("consume") or 0),
                "war": war.get("longName") or war.get("name") or "",
                "event": ev.get("name") or "",
                "event_id": ev.get("id"),
            }
            break
        if found:
            break

    if found:
        try:
            cf.write_text(json.dumps({"t": time.time(), "d": found}, ensure_ascii=False),
                          encoding="utf-8")
        except Exception:
            pass
    return found


JP_CLASS_CN = {"セイバー": "剑士", "アーチャー": "弓兵", "ランサー": "枪兵", "ライダー": "骑兵",
               "キャスター": "术士", "アサシン": "暗匿者", "バーサーカー": "狂战士",
               "エクストラ": "额外职阶", "剣士": "剑士"}


JP_TERM_CN = {"冠位戴冠戦": "冠位戴冠战", "冠位名代戦": "冠位名代战",
              "冠位研鑽戦": "冠位钻研战", "迎撃戦": "迎击战", "研鑽戦": "钻研战",
              "冠位解放戦": "冠位解放战", "冠位認定戦": "冠位认定战",
              "研鑽戦": "钻研战", "解放戦": "解放战", "認定戦": "认定战",
              "戴冠戦": "戴冠战", "終章": "终章", "撃退戦": "击退战",
              "撃退": "击退", "柱戦": "柱战"}


def _jp_name(text: str) -> str:
    out = flat(text)
    for jp, cn in JP_TERM_CN.items():
        out = out.replace(jp, cn)
    for jp, cn in JP_CLASS_CN.items():
        out = out.replace(jp, cn)
    return out


def next_quest(region: str = "CN") -> Optional[dict]:
    """下一个还没在国服开放的内容（用日服进度前瞻）的最高难度关卡。

    做法：国服 war 索引里没有、但日服有，且 id 紧挨着当前活动 war 的那个，
    就是「下一个」。国服开服后它自然进了索引，这里会自动跳到再下一个。
    """
    cf = cache_dir() / f"__next_v2_{region}.json"
    try:
        blob = json.loads(cf.read_text(encoding="utf-8"))
        if time.time() - blob["t"] < TTL["current"]:
            return blob["d"]
    except Exception:
        pass

    cur = current_quest(region)
    if not cur or not cur.get("war_id"):
        return None
    base = int(cur["war_id"])
    try:
        cn_ids = {int(w["id"]) for w in _get(f"{ATLAS}/export/{region}/basic_war.json", TTL["wars"])}
        jp_wars = _get(f"{ATLAS}/export/JP/basic_war.json", TTL["wars"])
    except Exception:
        return None

    cands = sorted((w for w in jp_wars
                    if int(w["id"]) not in cn_ids and base < int(w["id"]) <= base + 60),
                   key=lambda w: int(w["id"]))
    found = None
    for w in cands[:4]:
        wid = int(w["id"])
        try:
            war = fetch_war(wid, "JP")
        except Exception:
            continue
        pool = [q for q in _war_quests(war)
                if q.get("type") in ("event", "free") and (q.get("consume") or 0) >= 20]
        if not pool:
            continue
        best = max(pool, key=lambda q: ((q.get("consume") or 0), int(q.get("id") or 0)))
        found = {
            "qid": int(best["id"]),
            "war_id": wid,
            "name": _jp_name(best.get("name") or f"关卡 {best['id']}"),
            "ap": int(best.get("consume") or 0),
            "war": _jp_name(war.get("longName") or war.get("name") or ""),
            "event": _jp_name(w.get("longName") or w.get("name") or ""),
            "preview": True,
        }
        break
    if found:
        try:
            cf.write_text(json.dumps({"t": time.time(), "d": found}, ensure_ascii=False),
                          encoding="utf-8")
        except Exception:
            pass
    return found


# 冠位副本是常驻的：这些词都能直指对应职阶的戴冠战（中文/日文/英文都认）
GRAND_WORDS = {
    "剑": ("剑士", "セイバー", "saber"), "剑士": ("剑士", "セイバー", "saber"),
    "弓": ("弓兵", "アーチャー", "archer"), "弓兵": ("弓兵", "アーチャー", "archer"),
    "枪": ("枪兵", "ランサー", "lancer"), "槍": ("枪兵", "ランサー", "lancer"),
    "骑": ("骑兵", "ライダー", "rider"), "騎": ("骑兵", "ライダー", "rider"),
    "术": ("术士", "キャスター", "caster"), "術": ("术士", "キャスター", "caster"),
    "杀": ("暗匿者", "アサシン", "assassin"), "殺": ("暗匿者", "アサシン", "assassin"),
    "狂": ("狂战士", "バーサーカー", "berserker"),
    "额外": ("额外职阶", "エクストラ", "extra"), "丑": ("额外职阶", "エクストラ", "extra"),
    "ex": ("额外职阶", "エクストラ", "extra"),
    # EX1/EX2 要精确到「额外职阶Ⅰ/Ⅱ」，不能再落到「最新额外」
    "ex1": ("额外职阶Ⅰ",), "exi": ("额外职阶Ⅰ",), "extra1": ("额外职阶Ⅰ",),
    "额外1": ("额外职阶Ⅰ",), "额外i": ("额外职阶Ⅰ",), "额外Ⅰ": ("额外职阶Ⅰ",),
    "ex2": ("额外职阶Ⅱ",), "exii": ("额外职阶Ⅱ",), "extra2": ("额外职阶Ⅱ",),
    "额外2": ("额外职阶Ⅱ",), "额外ii": ("额外职阶Ⅱ",), "额外Ⅱ": ("额外职阶Ⅱ",),
}


VARIANT_CLASS_WORDS = {**GRAND_WORDS,
                       "伪": ("伪阶", "pretender", "プリテンダー")}


def grand_quest(query: str, region: str = "CN") -> Optional[dict]:
    """「术冠 / 杀冠 / 剑冠」这类词 → 对应职阶戴冠战的最高难度关卡。

    冠位副本一直开放，所以不看活动时间；国服有就用国服，没有就日服（preview）。
    """
    q = (query or "").strip().lower()
    for suffix in ("冠位戴冠战", "冠位戴冠戦", "戴冠战", "戴冠戦", "戴冠",
                   "冠位副本", "冠位本", "副本", "冠", "战", "戦"):
        if q.endswith(suffix):
            q = q[: -len(suffix)]
    q = q.strip()
    words = GRAND_WORDS.get(q)
    if not words:
        return None
    try:
        cn_ids = {int(w["id"]) for w in
                  _get(f"{ATLAS}/export/{region}/basic_war.json", TTL["wars"])}
        jp_wars = _get(f"{ATLAS}/export/JP/basic_war.json", TTL["wars"])
    except Exception:
        return None

    cands = []
    for w in jp_wars:
        nm = _jp_name(w.get("longName") or w.get("name") or "")
        if "冠位" not in nm:
            continue
        if not any(x in nm for x in words):
            continue
        cands.append((int(w["id"]), nm))
    # 国服已开的优先（本地有名字、不标前瞻），同类里取最新
    cands.sort(key=lambda x: (x[0] not in cn_ids, -x[0]))
    for wid, nm in cands[:4]:
        r = region if wid in cn_ids else "JP"
        try:
            war = fetch_war(wid, r)
        except Exception:
            continue
        pool = [x for x in _war_quests(war)
                if x.get("type") in ("event", "free") and (x.get("consume") or 0) >= 20]
        if not pool:
            continue
        best = max(pool, key=lambda x: ((x.get("consume") or 0), int(x.get("id") or 0)))
        return {"qid": int(best["id"]), "war_id": wid,
                "name": _jp_name(best.get("name") or ""),
                "ap": int(best.get("consume") or 0), "war": nm, "event": nm,
                "preview": r != region}
    return None


def search_next_quests(query: str, region: str = "CN") -> Optional[dict]:
    """关键词命中国服还没开、日服已有的活动（如未来活动/柱子战）。

    先按日服 war 名匹配，再按非国服 JP war 的关卡名匹配（支持击退战这类
    多关卡活动）；返回和 next_quest 一样的结构（preview=True）。
    显式按活动名查询时，即使国服未开也可走日服前瞻。
    """
    q = _jp_name((query or "").strip())
    chars = [c for c in q if not c.isspace()]
    if len(chars) < 2:
        return None
    try:
        cn_ids = {int(w["id"]) for w in
                  _get(f"{ATLAS}/export/{region}/basic_war.json", TTL["wars"])}
        jp_wars = _get(f"{ATLAS}/export/JP/basic_war.json", TTL["wars"])
    except Exception:
        return None

    def _pick(wid: int, nm: str, quest_filter=None):
        try:
            war = fetch_war(wid, "JP")
        except Exception:
            return None
        pool = [x for x in _war_quests(war)
                if x.get("type") in ("event", "free") and (x.get("consume") or 0) >= 20]
        if quest_filter:
            pool = [x for x in pool if quest_filter(_jp_name(x.get("name") or ""))]
        if not pool:
            return None
        best = max(pool, key=lambda x: ((x.get("consume") or 0), int(x.get("id") or 0)))
        return {"qid": int(best["id"]), "war_id": wid,
                "name": _jp_name(best.get("name") or ""),
                "ap": int(best.get("consume") or 0), "war": nm, "event": nm,
                "preview": True}

    cands = []
    for w in jp_wars:
        wid = int(w["id"])
        if wid in cn_ids:
            continue
        nm = _jp_name(w.get("longName") or w.get("name") or "")
        if nm and all(ch in nm for ch in chars):
            cands.append((wid, nm))
    for wid, nm in sorted(cands)[:4]:
        got = _pick(wid, nm)
        if got:
            return got

    # 关卡名兜底：只扫日服比国服超前的 war（通常约 20 个），带磁盘缓存
    extra = sorted((w for w in jp_wars
                    if int(w["id"]) not in cn_ids and int(w["id"]) >= 4800),
                   key=lambda w: -int(w["id"]))[:24]
    for w in extra:
        wid = int(w["id"])
        nm = _jp_name(w.get("longName") or w.get("name") or "")
        if not nm:
            continue
        got = _pick(wid, nm, lambda qn: all(ch in (qn + nm) for ch in chars))
        if got:
            return got
    return None


def search_quests(query: str, limit: int = 8) -> list[sqlite3.Row]:
    """本地库按关卡名 / 活动名搜关卡（不带 AP，AP 由 fetch_quest 补）。

    先做整串匹配；整串没命中再按「所有字都出现」兜底 —— 这样「弓冠」这种
    缩略叫法（冠位戴冠战 + 弓兵）也能落到对应关卡。
    """
    q = (query or "").strip()
    if not q:
        return []
    cols = "id, name, type, war, war_id"
    try:
        with _db() as con:
            rows = con.execute(
                f"SELECT {cols} FROM quest_names "
                "WHERE name LIKE ? OR war LIKE ? ORDER BY (name LIKE ?) DESC, id DESC LIMIT ?",
                (f"%{q}%", f"%{q}%", f"{q}%", limit),
            ).fetchall()
            if rows:
                return rows
            chars = [c for c in q if not c.isspace()]
            if len(chars) < 2:
                return []
            cond = " AND ".join("(name LIKE ? OR war LIKE ?)" for _ in chars)
            params: list = []
            for c in chars:
                params.extend([f"%{c}%", f"%{c}%"])
            params.append(limit)
            return con.execute(
                f"SELECT {cols} FROM quest_names WHERE {cond} ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
    except Exception:
        return []


# ---------------------------------------------------------------- 阵容接口

def decode_team(payload: str) -> dict:
    """'G' + base64url(gzip(json))。首字符是格式标记，去掉才能解压。"""
    body = payload[1:]
    raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    return json.loads(gzip.decompress(raw))


def _teams_raw(qid: int, phase: int, enemy_hash: Optional[str],
               limit: int = 3, offset: int = 0, sort: str = "upvotes") -> dict:
    params = {"questId": qid, "phase": phase, "sort": sort, "limit": limit}
    if offset:
        params["offset"] = offset
    if enemy_hash:
        params["enemyHash"] = enemy_hash
    url = f"{API}/api/v1/teams/?{urllib.parse.urlencode(params)}"
    d = _get(url, TTL["teams"]) or {}
    total = int(d.get("total") or 0)
    if total > MAX_TOTAL:
        raise RuntimeError(f"接口没按关卡过滤（total={total}）")
    rows = []
    for row in d.get("data") or []:
        try:
            rows.append({"row": row, "payload": decode_team(row["data"])})
        except Exception:
            continue
    return {"total": total, "rows": rows}


def fetch_teams(qid: int, phase: int, enemy_hash: Optional[str],
                n: int = 3, sort: str = "upvotes", offset: int = 0,
                svt_ids: tuple = ()) -> dict:
    """按关卡取玩家阵容 → {total, rows:[{row, payload}]}。

    svt_ids 非空时按从者筛选：接口没有这个参数，只能拉一大页（上限 200）
    在本地解码后过滤，结果缓存 10 分钟，翻页不重复拉。
    """
    if not svt_ids:
        return _teams_raw(qid, phase, enemy_hash, n, offset, sort)

    want = set(int(x) for x in svt_ids)
    key = (qid, phase, tuple(sorted(want)))
    hit = _FILTER_CACHE.get(key)
    if hit and time.time() - hit[0] < 600:
        hits = hit[1]
    else:
        raw = _teams_raw(qid, phase, enemy_hash, FILTER_SCAN, 0, sort)
        hits = []
        for item in raw["rows"]:
            team = item["payload"].get("team") or {}
            ids = {int(x["svtId"]) for x in
                   (team.get("onFieldSvts") or []) + (team.get("backupSvts") or [])
                   if x and x.get("svtId")}
            if ids & want:
                hits.append(item)
        _FILTER_CACHE[key] = (time.time(), hits)
    return {"total": len(hits), "rows": hits[offset:offset + n],
            "filtered": True, "scanned": FILTER_SCAN}


def resolve_quest(qid: int, phase: Optional[int] = None,
                  region: str = "CN") -> dict:
    """补齐 phase / enemyHash（国服经常缺 enemyHash，回落日服）。"""
    q = fetch_quest(qid, phase, region)
    phase = phase or q.get("phase") or (q.get("phases") or [1])[-1]
    if not q.get("enemyHash"):
        q = fetch_quest(qid, phase, region)
    hash_ = q.get("enemyHash") or (q.get("availableEnemyHashes") or [None])[0]
    if not hash_ and region != "JP":
        try:
            jq = fetch_quest(qid, phase, "JP")
            hash_ = jq.get("enemyHash") or (jq.get("availableEnemyHashes") or [None])[0]
        except Exception:
            pass
    return {"qid": qid, "phase": int(phase), "enemy_hash": hash_,
            "name": q.get("name") or f"关卡 {qid}",
            "ap": int(q.get("consume") or 0),
            "war": flat(q.get("warLongName") or "")}


# ---------------------------------------------------------------- 阵容 → 座位

def _equips(svt: dict) -> list[dict]:
    """礼装槽：普通从者只有 equip1；冠位从者（戴冠战）能带 equip1~3。"""
    out: list[dict] = []
    for slot, key in enumerate(("equip1", "equip2", "equip3"), 1):
        e = svt.get(key)
        if not isinstance(e, dict):
            continue
        cid = int(e.get("id") or 0)
        if not cid:
            continue
        out.append({"id": cid, "lv": int(e.get("lv") or 0),
                    "mb": bool(e.get("limitBreak")), "name": ce_name(cid),
                    "bond": str(cid).startswith("93"), "slot": slot})
    if not out and svt.get("ceId"):          # 老格式兜底：只有 ceId
        cid = int(svt["ceId"])
        out.append({"id": cid, "lv": int(svt.get("ceLv") or 0),
                    "mb": bool(svt.get("ceLimitBreak")), "name": ce_name(cid),
                    "bond": str(cid).startswith("93"), "slot": 1})
    return out


def _slot(svt: dict) -> dict:
    sid = int(svt["svtId"])
    info = svt_info(sid)
    equips = _equips(svt)
    first = equips[0] if equips else {}
    cbd = svt.get("classBoardData")
    bond_skill_change = bool(cbd.get("grandBondEquipSkillChange")) if isinstance(cbd, dict) else False
    return {
        "svt": sid,
        "name": info["name"],
        "cls_key": svt_class_key(sid),
        "rarity": int(info.get("rarity") or 0),
        "np": int(svt.get("tdLv") or 0),
        "lv": int(svt.get("lv") or 0),
        "skills": [int(x) for x in (svt.get("skillLvs") or []) if x is not None],
        "skill_ids": [int(x) for x in (svt.get("skillIds") or []) if x is not None],
        "td_id": int(svt.get("tdId") or 0),
        "append": [int(x or 0) for x in (svt.get("appendLvs") or [])][:5],
        "ces": equips,                        # 全部礼装（1~3 个）
        "ce": int(first.get("id") or 0),
        "ce_name": first.get("name") or "",
        "ce_lv": int(first.get("lv") or 0),
        "ce_mb": bool(first.get("mb")),
        "grand": bool(svt.get("grandSvt")),
        "grand_cls": GRAND_CLASS_ID.get(svt_class_key(sid), 0),
        # 冠位羁绊礼装效果：True=选择 50NP 出战（显示 NP），False=通常礼装效果（显示羁绊礼装图标）
        "grand_bond_skill_change": bond_skill_change,
        "support": (svt.get("supportType") or "none") != "none",
        "backup": False,
    }


def team_seats(payload: dict) -> list[dict]:
    team = payload.get("team") or {}
    seats = [_slot(s) for s in (team.get("onFieldSvts") or []) if s and s.get("svtId")]
    for s in (team.get("backupSvts") or []):
        if s and s.get("svtId"):
            d = _slot(s)
            d["backup"] = True
            seats.append(d)
    return seats


def _labels(names: list[str]) -> list[str]:
    """同名从者用 ①② 区分（双拐阵容里很常见）。"""
    out, seen = [], {}
    for nm in names:
        if names.count(nm) > 1:
            k = seen.get(nm, 0) + 1
            seen[nm] = k
            out.append(f"{nm}{'①②③④⑤⑥'[k - 1] if k <= 6 else k}")
        else:
            out.append(nm)
    return out


CARD_CN = {"buster": "B", "arts": "A", "quick": "Q"}


def action_tokens(payload: dict) -> list[str]:
    """行动脚本 → 可读 token：『C呆①1 → 宝具』「[宝具A]」之类。"""
    team = payload.get("team") or {}
    labels = _labels([svt_name(s["svtId"]) for s in (team.get("onFieldSvts") or [])
                      if s and s.get("svtId")])
    out: list[str] = []
    for a in payload.get("actions") or []:
        t = a.get("type")
        if t == "skill":
            i = int(a.get("svt") or 0)
            who = labels[i] if 0 <= i < len(labels) else f"#{i}"
            out.append(f"{who}{int(a.get('skill') or 0) + 1}")
        elif t == "attack":
            cards = []
            for at in a.get("attacks") or []:
                if at.get("isTD"):
                    cards.append("宝具")
                else:
                    cards.append(CARD_CN.get(at.get("cardType") or "", "追"))
            out.append("[" + "".join(cards) + "]")
        elif t in ("svtChange", "servantChange"):
            out.append("换人")
    return out


def wrap_tokens(tokens: list[str], width: int = 22) -> list[str]:
    """token 流折行（按 → 连接）。"""
    lines, cur = [], ""
    for tk in tokens:
        piece = ("→ " if cur else "") + tk
        if len(cur) + len(piece) > width:
            lines.append(cur + " →")
            cur = tk
        else:
            cur += piece
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- 一步到位

def quest_battle(qid: int, phase: Optional[int] = None, region: str = "CN") -> dict:
    """关卡战斗详情：优先带敌方配置的那一版（国服常缺，自动回落日服）。"""
    first = None
    for r in [region] + [x for x in ("JP",) if x != region]:
        try:
            q = fetch_quest(qid, phase, r)
        except Exception:
            continue
        if first is None:
            first = q
        if any((st.get("enemies") or []) for st in (q.get("stages") or [])):
            return q
    if first is not None:
        return first
    return fetch_quest(qid, phase, region)


def skill_info(skill_id: int, region: str = "JP") -> dict:
    """单个技能详情（图标/目标类型等），走 7 天缓存。"""
    return _get(f"{ATLAS}/nice/{region}/skill/{int(skill_id)}?lore=true", TTL["quest"])


def mc_detail(mc_id: int, region: str = "JP") -> dict:
    """御主礼装详情（含技能图标/目标类型），走 7 天缓存。"""
    return _get(f"{ATLAS}/nice/{region}/MC/{int(mc_id)}?lore=true", TTL["quest"])


def build(qid: Optional[int] = None, phase: Optional[int] = None,
          n: int = 3, region: str = "CN", offset: int = 0,
          svt_ids: tuple = (), next_event: bool = False,
          preview: bool = False) -> dict:
    """qid 为空时自动取「当前活动最高难度」。返回可直接渲染的模型。

    offset 用于翻页（每页 n 队）；svt_id 用于「只看用过某从者的阵容」。
    """
    auto = qid is None
    ap = 0
    event_name = ""
    if qid is None:
        cur = next_quest(region) if next_event else current_quest(region)
        if not cur:
            return {"empty": "没找到下一个活动关卡（日服也没有更新的进度）"}
        if not cur.get("qid"):
            return {"empty": cur.get("message") or "当前活动已排期，但还没有可用关卡数据/ID"}
        qid, ap, event_name = int(cur["qid"]), int(cur.get("ap") or 0), cur.get("event") or ""
        preview = bool(cur.get("preview")) or preview
    meta = resolve_quest(int(qid), phase, region)
    if preview:
        meta["name"] = _jp_name(meta.get("name") or "")
        meta["war"] = _jp_name(meta.get("war") or "")
    res = fetch_teams(meta["qid"], meta["phase"], meta["enemy_hash"], n=n,
                      offset=offset, svt_ids=svt_ids)
    teams = []
    for i, item in enumerate(res["rows"], 1):
        payload = item["payload"]
        team = payload.get("team") or {}
        mc = team.get("mysticCode") or {}
        mid = mc.get("mysticCodeId")
        teams.append({
            "idx": offset + i,
            "up": int(item["row"].get("up") or 0),
            "down": int(item["row"].get("down") or 0),
            "user": item["row"].get("username") or "",
            "seats": team_seats(payload),
            "mc": mc_info(mid) if mid else {"name": "", "icon_url": ""},
            "mc_lv": int(mc.get("level") or 0),
            "ops": wrap_tokens(action_tokens(payload)),
            "actions": list(payload.get("actions") or []),
        })
    return {
        "auto": auto and not preview,
        "preview": preview,
        "qid": meta["qid"],
        "phase": meta["phase"],
        "name": meta["name"],
        "ap": ap or meta.get("ap") or 0,
        "war": meta.get("war") or "",
        "event": event_name,
        "total": res["total"],
        "offset": offset,
        "enemy_hash": meta["enemy_hash"] or "",
        "page": offset // max(n, 1) + 1,
        "filtered": bool(res.get("filtered")),
        "scanned": res.get("scanned") or 0,
        "svt_ids": list(svt_ids),
        "svt_name": svt_name(svt_ids[0]) if svt_ids else "",
        "teams": teams,
        "at": int(time.time()),
        "empty": "" if teams else "这个关卡还没有人上传阵容",
    }

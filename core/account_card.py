# -*- coding: utf-8 -*-
"""账号卡片：抽卡记录（五星网格 + 出金历史 + 欧非评级）。

数据来自扫码登录的 topLogin 响应（兄弟模块负责取数），这里只做
「payload → 模型 → HTML → 图」，和从者卡/礼装卡同一套路子。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import json
import math
import time
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from .class_icons import icon_name
from . import item_icons
from . import card_time, game_year, player_identity, render, store
from .db import DB_PATH
from . import grand_view
from .gacha_types import (KIND_SPECIAL, classify_pool, is_story_pool,
                          source_for)
from .nickname import plain as _nick_plain

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "account_card.html"
FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
ART_SVT = "https://static.atlasacademy.io/JP/CharaGraph/{0}/{0}a@1.png"
# 礼装行用横向小图标（150×68），与 94×44 行同比；卡面竖图裁 2:1 会放大变形
ART_CE = "https://static.atlasacademy.io/JP/EquipFaces/f_{0}0.png"

CLASS_CN = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗匿者", "berserker": "狂战士",
    "ruler": "裁定者", "avenger": "复仇者", "alterEgo": "他人格",
    "moonCancer": "月之癌", "foreigner": "降临者", "pretender": "伪装者",
    "shielder": "盾兵", "beast": "兽", "grandCaster": "冠位魔术师",
}
CE_FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"

_BOND_CE_IDS: set[str] | None = None


def _ids_set(value) -> set[int]:
    """解析 featured/available 字段（JSON 字符串 / 集合 / 列表）→ 整数集合。"""
    if not value:
        return set()
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return set()
    out: set[int] = set()
    try:
        for x in value:
            try:
                out.add(int(x))
            except (TypeError, ValueError):
                continue
    except TypeError:
        return set()
    return out


def _bond_ce_ids() -> set[str]:
    """羁绊礼装 id 集合（data/fgo.db 的 bond_ce 表，448 条）。"""
    global _BOND_CE_IDS
    if _BOND_CE_IDS is None:
        try:
            with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as con:
                _BOND_CE_IDS = {str(r[0]) for r in con.execute("SELECT ce_id FROM bond_ce")}
        except Exception:
            _BOND_CE_IDS = set()
    return _BOND_CE_IDS
ART_SVT = "https://static.atlasacademy.io/JP/CharaGraph/{0}/{0}a@1.png"
# 礼装行用横向小图标（150×68），与 94×44 行同比；卡面竖图裁 2:1 会放大变形
ART_CE = "https://static.atlasacademy.io/JP/EquipFaces/f_{0}0.png"
ITEM_ICON = "https://static.atlasacademy.io/JP/Items/{}.png"
RES_ICON = {"圣杯": 7999, "传承结晶": 6999, "迦勒底梦火": 1000, "无记名灵基": 17}
_PROFILE_ICON_IDS = (3, 5, 6, 16, 17, 18, 46, 100, 101, 102, 104, 1000, 4001, 6999, 7999)

# 席位规则统一在 grand_view（GRAND_SLOTS / grand_slot_of），这里只引用
GRAND_SLOTS = grand_view.GRAND_SLOTS
grand_slot_of = grand_view.grand_slot_of
CLASS_ORDER = {"saber": 1, "archer": 2, "lancer": 3, "rider": 4, "caster": 5,
               "assassin": 6, "berserker": 7, "ruler": 8, "avenger": 9,
               "alterEgo": 10, "moonCancer": 11, "foreigner": 12, "pretender": 13}

# 欧非评级（FGO 化）：统一入口 core/rating.py
from .rating import rating as _rating_of, style as _rating_style  # noqa: E402


def _class_rows(cnt, totals: dict) -> list[dict]:
    """职阶持有/分母行（御主档案卡的图鉴柱状图）。"""
    rows = []
    for k, v in sorted(cnt.items(), key=lambda kv: -kv[1]):
        tot = int(totals.get(k) or v)
        rows.append({
            "cls": k, "name": CLASS_CN.get(k, k), "n": int(v),
            "icon": icon_name(k, tier="gold"),
            "icon_url": "",
            "total": tot, "pct": round(int(v) / max(tot, 1) * 100),
        })
    return rows


# 国服可获得五星的口径：剔除「不可获得」的 NPC 兽 / 所罗门，以及日服口的 enemyCollectionDetail
FIVE_WHERE = ("cn_released=1 AND rarity=5"
              " AND (gacha IS NULL OR gacha NOT IN ('不可获得', 'enemyCollectionDetail'))")


def five_totals() -> tuple[int, dict]:
    """国服可获得五星总数 + 各职阶分母（图鉴卡的固定口径）。"""
    out: dict[str, int] = {}
    total = 0
    try:
        con = _con()
        try:
            total = int(con.execute(
                f"SELECT COUNT(*) FROM servant_entities WHERE {FIVE_WHERE}").fetchone()[0] or 0)
            for r in con.execute(
                    f"SELECT servant_class, COUNT(*) FROM servant_entities WHERE {FIVE_WHERE}"
                    " GROUP BY servant_class"):
                cls = str(r[0] or "other")
                if cls.lower().startswith("beast"):
                    cls = "beast"
                out[cls] = out.get(cls, 0) + int(r[1] or 0)
        finally:
            con.close()
    except sqlite3.Error:
        pass
    return total, out


def _con():
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def apply_owned_counts(model: dict, coll: dict | None) -> dict:
    """用图鉴累计 / 宝具等级刷新「当前拥有总数」（老档案免重新同步）。

    游戏对赠送的 5 宝（所罗门）只记 1 次获得（totalGetNum=1），但
    treasureDeviceLv1=5；右上角数量要显示 5，所以取三者最大。
    """
    if not coll:
        return model
    for key in ("grid", "grid_year"):
        for g in model.get(key) or []:
            v = coll.get(str(g.get("svt_id")))
            if not isinstance(v, dict):
                continue
            try:
                n = max(int(v.get("totalGetNum") or 0), int(v.get("getNum") or 0),
                        int(v.get("treasureDeviceLv1") or 1), 1)
            except (TypeError, ValueError):
                continue
            if n > int(g.get("count") or 1):
                g["count"] = n
    return model


def build_all(model: dict, nums: dict, gtype: dict) -> dict:
    """用已存档案构造「全部抽卡记录」：五星时间线 + 历史卡池 TOP10。

    rep 没留档时也能出这张卡——档案里的 grid 已经包含全部五星（名称/图鉴号/
    获得时间/累计次数）。
    """
    out = dict(model)
    out["mode"] = "all"
    out["title_year"] = "全部"
    # 全部模式：按「首次获取时间」倒序，第一个是最近获得的
    grid = sorted(model.get("grid") or [], key=lambda g: -int(g.get("ts") or 0))
    out["grid_year"] = [{
        "svt_id": g["svt_id"], "name": g.get("name", ""), "cno": g.get("cno", 0),
        "ts": int(g.get("ts") or 0),
        "got": datetime.fromtimestamp(int(g.get("ts") or 0)).strftime("%Y-%m-%d")
        if g.get("ts") else "",
        "count": int(g.get("count") or 1), "np": int(g.get("np") or 1),
        "face": g.get("face", f'face_{g["svt_id"]}.png'),
        "face_url": g.get("face_url", ""), "owned": True,
    } for g in grid]
    out["year_pools"] = []                      # 全部模式按时间平铺，不按卡池分框
    out["grid_total"] = len(grid)
    out["year_stat"] = {}                       # 全部模式不做来源统计
    out["year_all"] = model.get("year_all", 0)
    out["year_mine"] = model.get("year_mine", 0)

    top = []
    for gid, draws_n in (nums or {}).items():
        g = gtype.get(int(gid)) or {}
        if str(g.get("gacha_type") or "") == "friendPoint" or int(draws_n or 0) <= 0:
            continue
        nm = (g.get("name") or "").replace("\n", " ").strip()
        if not nm:
            continue
        top.append({
            "name": nm,
            "kind": classify_pool(str(g.get("gacha_type") or ""), nm,
                                  _ids_set(g.get("featured")),
                                  _ids_set(g.get("available"))),
            "draws": int(draws_n), "five": 0, "four": 0, "faces": [], "records": 0,
            "time": datetime.fromtimestamp(int(g.get("started_at") or 0)).strftime("%Y-%m")
            if g.get("started_at") else "",
            "last_ts": 0,
        })
    top.sort(key=lambda x: -x["draws"])
    out["pools"] = top[:10]
    return out


def load_payload(path: str | Path) -> dict:
    d = json.load(open(path, encoding="utf-8"))
    cache = d.get("cache") or {}
    rep = cache.get("replaced") or {}
    rep["__updated__"] = cache.get("updated") or {}
    return rep


# 七骑士 / 额外职阶：Destiny Order 这种「按职阶自选」的福袋没有固定名单，
# 但可以按职阶判断这只五星属不属于它
ATTRIBUTE_WINDOW = 180 * 86400      # 只用「获得前 180 天内开的池」做归属推断

NORMAL7_CLS = {"saber", "archer", "lancer", "rider", "caster", "assassin", "berserker"}


def _destiny_group(text: str) -> str | None:
    """Destiny Order 召唤（七骑士）/（额外职阶）→ 'normal7' / 'extra'。"""
    if "Destiny" not in (text or ""):
        return None
    return "normal7" if "七" in text else ("extra" if "额外" in text else None)


# 常驻性质、不能用来解释「歪出来」的池（新手池抽数巨大，会抢走所有判定）
NORMAL_POOL_KEYS = ("常驻", "新手教程", "友情")


def infer_pool(sid: int, ts: int, windows: list[tuple[int, int, int, str]],
               featured_map: dict, gacha_num: dict) -> int:
    """这次获得来自哪个卡池：先看当时开着的**限时**池里有没有 UP 它，
    再退到「这个时间段你抽得最多的那个限时池」。

    逐抽记录只覆盖最近 60 天，更早的五星靠这个反推；
    抽着 UP 池歪出来的角色，会被归到当时开着的那个池，而不是丢进「常驻」。
    """
    if not ts or not windows:
        return 0
    opens = [(st, ed, gid, nm) for st, ed, gid, nm in windows if st <= ts <= ed]
    if not opens:
        return 0
    # ① 当时开着、且 UP 里有它 → 就是这个池（常驻池不可能 UP 它，所以不会误判）
    on_up = [(gid, nm) for _st, _ed, gid, nm in opens if sid in (featured_map.get(gid) or ())]
    if on_up:
        return max(on_up, key=lambda x: int(gacha_num.get(x[0], 0) or 0))[0]
    # ② 歪出来的：优先这个时间段你抽得最多的**限时**池（新手/剧情/友情池抽数会大得离谱）
    limited = [(gid, nm) for _st, _ed, gid, nm in opens
               if not is_story_pool(nm)
               and not any(k in nm for k in NORMAL_POOL_KEYS)]
    pool = limited or [(gid, nm) for _st, _ed, gid, nm in opens]
    return max(pool, key=lambda x: int(gacha_num.get(x[0], 0) or 0))[0]


def fix_bag_attribution(yg: list[dict], gtype: dict, gacha_num: dict,
                        featured_map: dict, svt: dict) -> list[dict]:
    """福袋归属纠错：11 抽 = 一次购买，只可能在同一时刻出五星。

    没逐抽记录时按「当时开着的池」推断归属，长期挂着的福袋（第2部通关应援、
    冲刺福袋）会被错误地套到后面几个月抽到的五星上，于是一个福袋显示好几只、
    日期还不同。这里按「每个福袋池的购买次数」限容：超出部分挪到当时开着、
    还有空位的福袋池；挪不动就标「来源未知」，宁缺毋滥。
    """
    def _bag(gid: int) -> bool:
        return str((gtype.get(gid) or {}).get("gacha_type") or "") == "chargeStone"

    used: dict[int, set[int]] = {}
    for g in yg:
        gid = int(g.get("pool_id") or 0)
        if gid and _bag(gid):
            used.setdefault(gid, set()).add(int(g.get("ts") or 0) // 600)

    for gid in list(used):
        cap = max(1, int(gacha_num.get(gid, 0) or 0) // 11)      # 11 抽 = 1 次
        times = used[gid]
        if len(times) <= cap:
            continue
        st = int((gtype.get(gid) or {}).get("started_at") or 0)
        keep = set(sorted(times, key=lambda t: abs(t * 600 - st))[:cap])
        for g in [x for x in yg if int(x.get("pool_id") or 0) == gid]:
            key = int(g.get("ts") or 0) // 600
            if key in keep:
                continue
            sid, ts = int(g["svt_id"]), int(g.get("ts") or 0)
            best, best_score = 0, 0
            for gid2, g2 in gtype.items():
                if gid2 == gid or not _bag(gid2):
                    continue
                st2 = int(g2.get("started_at") or 0)
                if not (st2 <= ts <= int(g2.get("ended_at") or 2 ** 31)):
                    continue
                if st2 < ts - ATTRIBUTE_WINDOW:
                    continue
                n2 = int(gacha_num.get(gid2, 0) or 0)
                if n2 <= 0:
                    continue
                if len(used.get(gid2, set())) >= max(1, n2 // 11):
                    continue                                     # 那个池也满了
                feats = featured_map.get(gid2) or ()
                grp = _destiny_group(str(g2.get("name") or ""))
                cls = str((svt.get(sid) or {}).get("servant_class") or "").lower()
                score = 0
                if sid in feats:
                    score += 2
                if grp and ((grp == "normal7") == (cls in NORMAL7_CLS)):
                    score += 1                                   # Destiny Order 按职阶分组
                if score > best_score:
                    best, best_score = gid2, score
            if best:
                used.setdefault(best, set()).add(key)
                g["pool_id"] = best
                g["src"] = "bag"
            else:
                g["pool_id"] = 0
                g["src"] = "unknown"
    return yg


def _normal_servant_category(cat: object) -> str:
    """把数据库里的从者获取分类归一成来源判定使用的短名。

    CN 库的常驻五星 gacha 是「圣晶石常驻」，而歪池/自选逻辑统一按「常驻」比较；
    原样比较会让常驻从者无法判成限定池歪，还会被当成赠送/自选候选漏掉。
    """
    text = str(cat or "")
    return "常驻" if text == "圣晶石常驻" else text


def card_model(rep: dict, histories: dict[str, list[dict]], mode: str = "year",
               snapshots: dict | None = None, year: int | None = None) -> dict:
    """年度模型。``year`` 缺省取当前年；年终总结要回顾「上一年」时传入。"""
    con = _con()
    try:
        def by_id(sql: str) -> dict:
            return {int(r["id"]): dict(r) for r in con.execute(sql)}

        # 只取国服行（同 id 有 CN/JP 两份）
        svt = by_id("SELECT id, name_cn AS name, rarity, servant_class, cost, gacha, max_level"
                    " FROM servant_entities WHERE cn_released=1")
        cno = {}
        try:
            import zlib
            for r in con.execute("SELECT id, current_data AS data FROM servant_card_entities"
                                 " WHERE current_data IS NOT NULL"):
                try:
                    d2 = json.loads(zlib.decompress(r[1]))
                    if d2.get("collection_no"):
                        cno[int(r[0])] = int(d2["collection_no"])
                except Exception:
                    continue
        except Exception:
            cno = {}
        ce = by_id("SELECT id, name, rarity FROM craft_essences")
        try:
            gtype = by_id("SELECT id, name, gacha_type, started_at, ended_at,"
                          " featured, available FROM gacha_names"
                          " WHERE COALESCE(region, 'CN') = 'CN'")
        except sqlite3.Error:
            gtype = by_id("SELECT id, name, gacha_type, started_at, ended_at,"
                          " featured, '[]' AS available FROM gacha_names"
                          " WHERE COALESCE(region, 'CN') = 'CN'")
        for _g in gtype.values():
            _g["featured"] = _ids_set(_g.get("featured"))
            _g["available"] = _ids_set(_g.get("available"))
        try:
            ce_names = {int(r[0]): str(r[1] or "") for r in con.execute("SELECT id, name FROM ce_names")}
        except sqlite3.Error:
            ce_names = {}
        try:
            newyear_pools = [(r[0] or "", r[1] or "[]", int(r[2] or 0)) for r in con.execute(
                "SELECT name, featured, started_at FROM gacha_names"
                " WHERE name LIKE '新年%' ORDER BY started_at ASC")]
        except sqlite3.Error:
            newyear_pools = []
        total_five = con.execute(
            f"SELECT COUNT(*) FROM servant_entities WHERE {FIVE_WHERE}").fetchone()[0]
        try:
            featured_map = {int(r[0]): json.loads(r[1] or "[]") for r in con.execute(
                "SELECT id, featured FROM gacha_names WHERE featured IS NOT NULL AND featured NOT IN ('[]','')")}
        except sqlite3.Error:
            featured_map = {}
        # 手工补录（官方/Atlas 都没名单的卡池）：与最近抽卡记录共用同一读取
        try:
            from .gacha_featured import load as _load_gacha_featured
            for _gid, _feats in _load_gacha_featured().items():
                featured_map[_gid] = _feats
        except Exception:
            pass
    finally:
        con.close()

    def _pool_kind(gid: int, ginfo: dict | None = None) -> str:
        g = ginfo if ginfo else (gtype.get(int(gid)) or {})
        return classify_pool(str(g.get("gacha_type") or ""),
                             str(g.get("name") or ""),
                             featured_map.get(int(gid)) or g.get("featured") or (),
                             g.get("available") or ())

    def _pool_source(gid: int, sid: int) -> str:
        g = gtype.get(int(gid)) or {}
        return source_for(_pool_kind(gid, g),
                          featured_map.get(int(gid)) or g.get("featured") or (),
                          g.get("available") or (), sid)

    ug = rep["userGame"][0]
    upd = (rep.get("__updated__") or {}).get("userLogin") or rep.get("userLogin") or [{}]
    login_row = upd[0] if upd else {}
    coll = rep.get("userSvtCollection") or []
    login = ((rep.get("userLogin") or [{}])[0] or {})
    totals = Counter()
    for r in rep.get("userGacha") or []:
        t = gtype.get(int(r["gachaId"]), {}).get("gacha_type", "unknown")
        totals[t] += int(r["num"])
    draws = totals["stone"] + totals["chargeStone"]

    BEAST = ("beast", "loregrand")

    def playable(r) -> bool:
        cls = str(svt.get(int(r["svtId"]), {}).get("servant_class") or "").lower()
        return cls and not any(k in cls for k in BEAST)

    def obtainable(r) -> bool:
        """能抽到的从者：排除 enemyCollectionDetail（所罗门/提亚马特/盖提亚等 NPC 兽）。"""
        try:
            meta = svt.get(int(r["svtId"])) or {}
        except (TypeError, ValueError):
            return False
        return bool(meta) and meta.get("gacha") != "enemyCollectionDetail"

    def rarity_of(r) -> int:
        try:
            return int(svt.get(int(r["svtId"]), {}).get("rarity") or 0)
        except (TypeError, ValueError):
            return 0

    five = [r for r in coll if rarity_of(r) == 5 and obtainable(r)]
    four = [r for r in coll if rarity_of(r) == 4 and obtainable(r)]
    bag_draws = totals["chargeStone"]           # 福袋抽数
    stone_draws = totals["stone"]               # 圣晶石池抽数
    # 早期卡池（2016~2019）本地表没有名字，id 与石池同段、抽数与石池同构，
    # 且不是友情池，按圣晶石池计入分母
    fp_ids = {g for g, v in gtype.items() if (v or {}).get("gacha_type") == "friendPoint"}
    unknown_draws = sum(n for gid, n in
                        ((int(r["gachaId"]), int(r.get("num") or 0)) for r in (rep.get("userGacha") or []))
                        if gid not in gtype and gid not in fp_ids)
    stone_draws += unknown_draws
    total_draws = bag_draws + stone_draws
    # 福袋一次 10 连（必出 1 五星）；2020-08 后国服改 11 连，按 11 计
    # 只能保证下限：2017~2018 的部分福袋池没有 ID→名称映射，会被算成普通池
    bag_times = math.ceil(bag_draws / 11.0) if bag_draws else 0
    # 没有 ID→名称映射的池里，只有「一次 10/11 连」的才可能是福袋；
    # 之前把所有未映射池都算进去（十年老号能有上百个），才出现「福袋 ≥111 次」这种离谱数
    bag_open = sum(1 for gid, n in ((int(r["gachaId"]), int(r.get("num") or 0))
                                    for r in (rep.get("userGacha") or []))
                   if n in (10, 11) and gid not in gtype)
    bag_times_min = bag_times + bag_open if bag_open else bag_times
    bag_five = bag_times                       # 每个福袋 ≈ 1 个五星
    coll_five = sum(max(int(r.get("totalGetNum") or 0), int(r.get("getNum") or 0))
                    for r in five)             # 累计获得的五星（含重复，不含未获得的）
    # 自选/赠送/无记名兑换等非抽卡获得的五星：全服统一按 4 个扣除
    NON_GACHA_FIVE = 4
    # Chaldea 的口径：分母也剔掉福袋（每次福袋记 1 抽而不是 11 抽），
    # 这样两边算出来才是同一个数（我们扣掉自选，他们扣福袋，差 1 只以内）
    pure_draws = max(total_draws - bag_draws + bag_times_min, 1)
    pure_five = max(coll_five - bag_five - NON_GACHA_FIVE, 1)
    avg = pure_draws / pure_five               # 平均每五星（纯抽卡口径）
    rate = (pure_five / pure_draws * 100) if pure_draws else 0.0
    ratio = rate / 1.0                         # 相对官方 1%
    tier, desc, tier_color = _rating_of(rate)
    tier_style = _rating_style(rate)

    # 五星网格：限定/常驻简单用是否在常驻卡池近似不了，先按职阶+宝具等级排
    owned_ids = {int(r["svtId"]) for r in (rep.get("userSvt") or [])}
    # 同一个 svtId 可能有多条 userSvt 行：满宝之后多出来的副本会单独占一行。
    # 所以「首次获取」要取 min(createdAt)，不能后写覆盖（否则会显示最后一只的时间）。
    usv_first: dict[int, int] = {}
    usv_np: dict[int, int] = {}
    for r in rep.get("userSvt") or []:
        try:
            sid = int(r["svtId"])
            ts = int(r.get("createdAt") or 0)
        except (TypeError, ValueError, KeyError):
            continue
        if not ts:
            continue
        prev = usv_first.get(sid)
        usv_first[sid] = ts if prev is None else min(prev, ts)
        try:
            usv_np[sid] = usv_np.get(sid, 0) + int(r.get("treasureDeviceLv1") or 1)
        except (TypeError, ValueError):
            pass

    # 注意：userSvtCollection.createdAt 是「首次遭遇 / 图鉴点亮时间」，
    # 不是玩家首次获得时间，也不是全服实装日。首次获得只能用 userSvt 当前副本的 min(createdAt)；
    # 副本全卖掉时无法还原真实首次时间，这里也不拿遭遇日期去冒充。

    coll_by_id = {}
    for r in coll:
        try:
            coll_by_id[int(r["svtId"])] = r
        except (TypeError, ValueError):
            continue



    grid = []
    for r in five:
        sid = int(r["svtId"])
        if sid not in owned_ids:          # 只展示当前持有的
            continue
        meta = svt.get(sid, {})
        grid.append({
            "svt_id": sid,
            "cno": cno.get(sid, 0),
            "name": meta.get("name", ""),
            "class": meta.get("servant_class", ""),
            # 右上角数量 = 当前拥有的总数量：赠送的 5 宝（所罗门）游戏只记 1 次获得，
            # 但宝具等级是 5，所以要拿 treasureDeviceLv1 兜底
            "count": max(int(r.get("totalGetNum") or 0), int(r.get("getNum") or 0),
                         int(r.get("treasureDeviceLv1") or 1), 1),
            "ts": usv_first.get(sid) or 0,
            "np": int(r.get("treasureDeviceLv1") or 1),
            "face": f"face_{sid}.png",
            "face_url": FACE.format(sid),
        })
    grid.sort(key=lambda x: -x["cno"] or -x["svt_id"])   # 按实装顺序倒排（图鉴编号）

    # 按月五星已由 grid_year 取代（timeline 仍兼容老档案里的 monthly_five 字段）

    gacha_num = {int(r["gachaId"]): int(r["num"]) for r in (rep.get("userGacha") or [])}

    # 按月抽数 / 福袋数：卡池开卡时间归月（卡池级，跨月卡池会略有偏差）
    monthly_draws: dict[str, int] = {}
    monthly_bag: dict[str, int] = {}
    for gid, draws_n in gacha_num.items():
        if draws_n <= 0:
            continue
        g = gtype.get(gid) or {}
        # 友情点池不算石抽：名字里没有「友情」二字（如「限时 岸波白野推荐召唤」），
        # 只能靠类型判断，否则会把几千次友情点召唤算进当月抽数
        if str(g.get("gacha_type") or "") == "friendPoint":
            continue
        started = int(g.get("started_at") or 0)
        if not started:
            continue
        # 12 月底开的福袋/新年池按游戏年度归到下一年 1 月
        mo = game_year.month_key(started)
        monthly_draws[mo] = monthly_draws.get(mo, 0) + draws_n
        if g.get("gacha_type") == "chargeStone":
            monthly_bag[mo] = monthly_bag.get(mo, 0) + 1
    # 最近一次出五星：逐抽记录里最后一条五星，再数它之后的记录条数（近似抽数）
    last_five = {}
    try:
        # 只按时间排序：同一秒可能有多条记录，直接排 (ts, dict) 会报 dict 不可比较
        flat = sorted(((int(r.get("createdAt") or 0), r) for rows in histories.values()
                       for r in rows if int(r.get("createdAt") or 0)), key=lambda x: x[0])
        idx = -1
        for i, (_ts, r) in enumerate(flat):
            if (r.get("giftType") == 1
                    and int((svt.get(int(r.get("objectId") or 0)) or {}).get("rarity") or 0) == 5):
                idx = i
        if idx >= 0:
            ts = int(flat[idx][0])
            last_five = {
                "ts": ts,
                "date": datetime.fromtimestamp(ts).strftime("%Y-%m-%d"),
                "days": max(int((time.time() - ts) // 86400), 0),
                "after": len(flat) - idx - 1,
                "name": (svt.get(int(flat[idx][1].get("objectId") or 0)) or {}).get("name", ""),
            }
    except Exception:
        last_five = {}

    # 逐抽记录：从者 → [(获得时间, 卡池id)]，用于「精确匹配某一只来自哪个池」
    draw_records: dict[int, list[tuple[int, int]]] = {}
    for gid, rows in histories.items():
        for r in rows:
            if r.get("giftType") != 1:
                continue
            try:
                sid = int(r["objectId"])
                ts = int(r["createdAt"] or 0)
            except (TypeError, ValueError):
                continue
            if ts:
                draw_records.setdefault(sid, []).append((ts, int(gid)))

    _draw_ts = sorted(r for lst in draw_records.values() for r, _g in lst)
    _hist_lo = _draw_ts[0] if _draw_ts else 0
    _hist_hi = _draw_ts[-1] if _draw_ts else 0

    def is_non_gacha(ts: int, radius: int = 300) -> bool:
        """这只五星不是抽出来的（自选/赠送）。

        判据：获得时间落在逐抽记录的覆盖区间内，但前后半小时一笔都没抽。
        区间外（60 天前）没有记录，判断不了，交给卡池推断。
        """
        if not _draw_ts or not (_hist_lo <= ts <= _hist_hi):
            return False
        import bisect

        i = bisect.bisect_left(_draw_ts, ts - radius)
        return not (i < len(_draw_ts) and _draw_ts[i] <= ts + radius)

    def attribute_pool(sid: int, ts: int) -> int:
        """这个五星来自哪个池：只看「当时开着 + 你抽过 + UP 名单里有它」。

        优先石抽池（比福袋池具体：福袋的 UP 名单动辄 20 骑），
        多个候选时取 UP 名单最小的那个（最具体）。
        """
        if not ts:
            return 0
        cands = []
        for gid, g in gtype.items():
            st = int(g.get("started_at") or 0)
            if not (st <= ts <= int(g.get("ended_at") or 2 ** 31)):
                continue
            # 池子必须是「最近才开的」：长期挂着的池（新人福袋、剧情池）抽数可能是几年前的，
            # 不能用来解释今年的获得
            if st < ts - ATTRIBUTE_WINDOW:
                continue
            if int(gacha_num.get(gid, 0) or 0) <= 0:
                continue
            feats = featured_map.get(gid) or ()
            avail = g.get("available") or set()
            grp = _destiny_group(str(g.get("name") or ""))
            if sid in feats or (_pool_kind(gid, g) == KIND_SPECIAL and sid in avail):
                cands.append((gid, str(g.get("gacha_type") or ""), len(feats) or len(avail)))
            elif grp:
                # Destiny Order：按职阶分组判断（没有固定 UP 名单）
                cls = str((svt.get(sid) or {}).get("servant_class") or "").lower()
                if (grp == "normal7") == (cls in NORMAL7_CLS):
                    cands.append((gid, str(g.get("gacha_type") or ""), 999))
        if not cands:
            # 歪出来的：归到这段时间你抽得最多的池（用户认可的近似），标记 off
            fallback = []
            for gid, g in gtype.items():
                st = int(g.get("started_at") or 0)
                if not (st <= ts <= int(g.get("ended_at") or 2 ** 31)):
                    continue
                if st < ts - ATTRIBUTE_WINDOW:
                    continue
                n = int(gacha_num.get(gid, 0) or 0)
                if n > 0 and str(g.get("gacha_type")) != "friendPoint" and _spook_ok(gid, sid):
                    fallback.append((gid, n))
            if not fallback:
                return 0
            fallback.sort(key=lambda x: -x[1])
            return fallback[0][0]
        cands.sort(key=lambda x: (x[1] == "chargeStone", x[2],
                                  -int(gacha_num.get(x[0], 0) or 0)))
        return cands[0][0]

    def _category(sid: int) -> str:
        return _normal_servant_category((svt.get(sid) or {}).get("gacha"))

    # 手工指定某些卡池的歪池范围：overrides/pool_spook.json {gid: "常驻+剧情限定"}
    _SPOOK_OVERRIDE: dict[int, str] = {}
    try:
        _ovp = PKG / "overrides" / "pool_spook.json"
        if _ovp.is_file():
            for _k, _v in json.loads(_ovp.read_text(encoding="utf-8")).items():
                if str(_k).isdigit():
                    _SPOOK_OVERRIDE[int(_k)] = str(_v)
    except Exception:
        _SPOOK_OVERRIDE = {}

    def _spook_ok(gid: int, sid: int) -> bool:
        """这个池子的「歪」范围能不能出这只从者。

        * 常驻：任何圣晶石池都能歪到
        * 剧情限定：只有剧情池 / 常驻池能歪到（限定 UP 池的歪池只有常驻）
        * 限定：歪不出来（只在 UP 池里）
        * 福袋：没有歪池，只有固定名单
        """
        g = gtype.get(gid) or {}
        nm = str(g.get("name") or "")
        typ = str(g.get("gacha_type") or "")
        cat = _category(sid)
        if typ == "chargeStone":
            return False
        if _pool_kind(gid, g) == KIND_SPECIAL:
            return int(sid) in (g.get("available") or set())
        ov = _SPOOK_OVERRIDE.get(gid)
        if ov:
            return cat in ov
        if is_story_pool(nm) or "常驻" in nm:
            return True
        return cat == "常驻"

    def match_pool(sid: int, ts: int) -> int:
        """只有当逐抽记录里的时间与这只从者的获得时间对得上，才敢说它来自那个池。"""
        if not ts:
            return 0
        best, best_gap = 0, 5            # 抽卡记录与获得时间精确到秒，差 5 秒内算同一次
        for rec_ts, gid in draw_records.get(sid, []):
            gap = abs(rec_ts - ts)
            if gap <= best_gap:
                best, best_gap = gid, gap
        return best

    # 角色 → 抽过的 UP 卡池（Atlas featuredSvtIds + userGacha.num）
    feat_pools = defaultdict(list)
    for gid, feats in featured_map.items():
        draws_n = gacha_num.get(gid, 0)
        if not draws_n:
            continue
        for sid in feats:
            try:
                feat_pools[int(sid)].append((gid, draws_n))
            except (ValueError, TypeError):
                continue

    if mode == "all":
        year_start, year_end = 0, 10 ** 12
    year = int(year or game_year.current_year())
    current_game_year = int(game_year.current_year())
    # 年度分界看「新年卡池」最早开池时间；无记录回退 12-29 00:00
    def _year_start(y: int) -> float:
        return float(game_year.year_start(y))

    if mode != "all":
        year_start = _year_start(year)
        year_end = _year_start(year + 1)
        if year_end <= year_start:
            year_end = datetime(year, 12, 31).timestamp()
    # 图鉴里的累计次数：首次获得在今年时，「今年获得几只」就等于这个总数
    # （userSvt 只留当前那一只，重复的都并进宝具等级了，不能用来数数量）
    coll_total: dict[int, int] = {}
    for r in coll:
        try:
            _sid = int(r["svtId"])
        except (TypeError, ValueError):
            continue
        coll_total[_sid] = max(int(r.get("totalGetNum") or 0), int(r.get("getNum") or 0))

    # 上年末/当年度末快照：{从者ID: 累计获得次数}，有它才能算出年度新增。
    def _snap_map(raw) -> dict[int, int]:
        if not isinstance(raw, dict):
            return {}
        return {int(k): int(v) for k, v in raw.items() if str(k).isdigit()}

    snap_prev = _snap_map((snapshots or {}).get(str(int(year) - 1)))
    snap_this = _snap_map((snapshots or {}).get(str(year)))
    is_historical = year < current_game_year
    # 往年已持有的从者在本年新增的副本。满宝后的额外副本会在 userSvt 里单独
    # 占一行，createdAt 才是本次获得时间；没有上年快照时不能用「当前累计 - 1」
    # 倒推，否则会把历史副本全部算进本年（如 2026 福袋的狄俄斯库里被算成 5 只）。
    usv_year_rows: dict[int, int] = {}
    for r in rep.get("userSvt") or []:
        try:
            _sid = int(r.get("svtId") or 0)
            _ts = int(r.get("createdAt") or 0)
        except (TypeError, ValueError, KeyError):
            continue
        if _sid and _ts and year_start <= _ts < year_end:
            usv_year_rows[_sid] = usv_year_rows.get(_sid, 0) + 1

    def gained_this_year(sid: int) -> int:
        """今年获得几只。

        历史年度以当年度末快照为准（否则复建上一年模型时会把后来的副本算进
        上一年），再用上年末快照算增量。快照缺失时，若这只从者的首次获取早于
        本年，至少按 1 只既有副本兜底，避免把老副本整批算成本年新增。
        """
        prev = snap_prev.get(sid)
        base = int(prev) if prev is not None else 0
        first = int(usv_first.get(sid) or 0)
        if first and first < year_start:
            base = max(base, 1)
        cur = int(coll_total.get(sid) or 0)
        if is_historical and sid in snap_this:
            cur = int(snap_this.get(sid) or 0)
        return max(cur - base, 0)

    def is_normal_pool(gid: int) -> bool:
        nm = str((gtype.get(gid) or {}).get("name") or "")
        return is_story_pool(nm)

    yg = []
    seen_sid: set[int] = set()
    # ① 首次获得在今年的五星：数量用 totalGetNum（含重复，5 宝就是 5）
    for r in five:
        try:
            sid0 = int(r["svtId"])
        except (TypeError, ValueError):
            continue
        ts = usv_first.get(sid0) or 0
        if not ts or not (year_start <= ts < year_end):
            continue
        sid = int(r["svtId"])
        if max(int(r.get("totalGetNum") or 0), int(r.get("getNum") or 0)) <= 0:
            continue                      # 图鉴里有这个从者但从没获得过
        seen_sid.add(sid)
        s_meta = svt.get(sid, {})
        # 赠送的 5 宝（所罗门这种）游戏只记 1 次获得、但宝具等级是 5；
        # 数量标识取 max(累计获得, 宝具等级)
        got_n = max(int(r.get("totalGetNum") or 0), int(r.get("getNum") or 0),
                    int(r.get("treasureDeviceLv1") or 1), 1)
        # 历史年度：年末快照才是当时真实累计；当前 coll 可能含下一年度的副本。
        if is_historical and sid in snap_this:
            got_n = max(1, int(snap_this.get(sid) or 0))
        gid, src = 0, "self"
        # 先按卡池归属找：逐抽记录精确匹配 → 当时的开放卡池推断。
        # 只有「两个都找不到、且那段时间确实没有抽卡记录」才算自选/赠送。
        # （之前先判 is_non_gacha，逐抽记录不全时会把抽出来的判成自选）
        gid = match_pool(sid, ts) or attribute_pool(sid, ts)
        if gid and is_normal_pool(gid):
            # 常驻 / 剧情池不单独成框：先记「来源未确定」，年度自选判定会认领其中一只
            gid, src = 0, "unknown"
        if gid:
            src = _pool_source(gid, sid)
        elif is_non_gacha(ts):
            src = "gift"                  # 那两个都找不到 + 期间没抽卡 → 赠送
        yg.append({
            "svt_id": sid, "name": s_meta.get("name", ""), "cno": cno.get(sid, 0),
            "got": datetime.fromtimestamp(ts).strftime("%m-%d"), "ts": ts,
            "pool_id": gid, "src": src, "count": got_n, "from": "coll",
            "owned": sid in owned_ids,
            "face": f"face_{sid}.png", "face_url": FACE.format(sid),
        })

    # ② 往年已获得、今年又抽到的老从者：coll.createdAt 是往年，只能从 userSvt 的
    # 时间戳发现「今年多了一只」。数量只能记 1（游戏不提供这类重复的累计次数）。
    for r in rep.get("userSvt") or []:
        try:
            sid = int(r.get("svtId") or 0)
            ts = int(r.get("createdAt") or 0)
        except (TypeError, ValueError):
            continue
        if not ts or not (year_start <= ts < year_end) or sid in seen_sid:
            continue
        s_meta = svt.get(sid, {})
        if int(s_meta.get("rarity") or 0) != 5:
            continue
        seen_sid.add(sid)
        gid, src = 0, "self"
        gid = match_pool(sid, ts) or attribute_pool(sid, ts)
        if gid and is_normal_pool(gid):
            gid, src = 0, "unknown"        # 同上：交给年度自选判定
        if gid:
            src = _pool_source(gid, sid)
        elif is_non_gacha(ts):
            src = "gift"
        else:
            src = "unknown"
        yg.append({
            "svt_id": sid, "name": s_meta.get("name", ""), "cno": cno.get(sid, 0),
            "got": datetime.fromtimestamp(ts).strftime("%m-%d"), "ts": ts,
            "pool_id": gid, "src": src,
            "count": ((gained_this_year(sid)
                       if sid in snap_prev else usv_year_rows.get(sid, 1)) or 1),
            "from": "svt",
            "owned": sid in owned_ids,
            "face": f"face_{sid}.png", "face_url": FACE.format(sid),
        })

    # ③ 逐抽记录里今年出的五星：上面两个源都覆盖不到的「早就 5 宝、今年又抽到」
    by_sid: dict[int, list[tuple[int, int]]] = {}
    for gid, rows in histories.items():
        for r in rows:
            if r.get("giftType") != 1:
                continue
            try:
                sid = int(r["objectId"])
                ts = int(r["createdAt"] or 0)
            except (TypeError, ValueError):
                continue
            if not ts or not (year_start <= ts < year_end):
                continue
            if int(svt.get(sid, {}).get("rarity") or 0) != 5:
                continue
            by_sid.setdefault(sid, []).append((ts, int(gid)))
    for sid, recs in by_sid.items():
        if sid in seen_sid:
            continue
        seen_sid.add(sid)
        recs.sort()
        ts, gid = recs[-1]
        if gid and is_normal_pool(gid):
            continue
        # 逐抽记录只能证明「这个池抽到了他」，来源按池类型/UP/可获得名单判定
        src = _pool_source(gid, sid)
        s_meta = svt.get(sid, {})
        yg.append({
            "svt_id": sid, "name": s_meta.get("name", ""), "cno": cno.get(sid, 0),
            "got": datetime.fromtimestamp(ts).strftime("%m-%d"), "ts": ts,
            "pool_id": gid, "src": src,
            "count": ((gained_this_year(sid)
                       if sid in snap_prev else len(recs)) or len(recs) or 1),
            "from": "hist",
            "owned": sid in owned_ids,
            "face": f"face_{sid}.png", "face_url": FACE.format(sid),
        })

    # 人工修正（overrides/year_record.json）
    try:
        _fix = PKG / "overrides" / "year_record.json"
        if _fix.is_file():
            for _k, _v in json.loads(_fix.read_text(encoding="utf-8")).items():
                if not str(_k).isdigit() or not isinstance(_v, dict):
                    continue
                _sid = int(_k)
                _hit = next((x for x in yg if x["svt_id"] == _sid), None)
                if _hit is None:
                    _hit = {"svt_id": _sid, "name": (svt.get(_sid) or {}).get("name", ""),
                            "cno": cno.get(_sid, 0), "ts": 0, "pool_id": 0, "count": 1,
                            "owned": _sid in owned_ids,
                            "face": f"face_{_sid}.png", "face_url": FACE.format(_sid)}
                    yg.append(_hit)
                for _f2 in ("count", "src", "gid", "pool_id"):
                    if _f2 in _v:
                        _hit["pool_id" if _f2 == "gid" else _f2] = _v[_f2]
                if _v.get("ts"):
                    try:
                        _hit["ts"] = int(datetime.strptime(_v["ts"], "%Y-%m-%d %H:%M:%S").timestamp())
                    except ValueError:
                        pass
                if _hit.get("ts"):
                    _hit["got"] = datetime.fromtimestamp(_hit["ts"]).strftime("%m-%d")
    except Exception:
        pass

    # 当年新增五星（全服口径）：以「新年{year}」卡池的从者为起点，图鉴号 >= 它的都算
    year_all = 0
    year_mine = 0
    year_new_cno = 0
    try:
        start_cno = None
        row = next((r for r in newyear_pools if r[0].startswith(f"新年{year}")), None)
        if row and row[1]:
            ids = [int(x) for x in json.loads(row[1])]
            cands = [cno[s] for s in ids if s in cno]
            if cands:
                start_cno = min(cands)
        if start_cno is None:
            start_cno = max(cno.values()) + 1 if cno else 0
        year_new_cno = int(start_cno or 0)
        end_cno = None
        row_next = next((r for r in newyear_pools
                         if r[0].startswith(f"新年{year + 1}")), None)
        if row_next and row_next[1]:
            ids_next = [int(x) for x in json.loads(row_next[1])]
            cands_next = [cno[s] for s in ids_next if s in cno]
            if cands_next:
                end_cno = min(cands_next)
        new_ids = {sid for sid, meta in svt.items()
                   if int(meta.get("rarity") or 0) == 5
                   and meta.get("gacha") != "enemyCollectionDetail"
                   and cno.get(sid, 0) >= start_cno
                   and (end_cno is None or cno.get(sid, 0) < end_cno)}
        year_all = len(new_ids)
        if end_cno is not None:
            # 查看已结束的年度：必须按目标年度实际获得，不能拿当前图鉴直接算
            obtained = {int(g.get("svt_id") or 0) for g in yg}
            year_mine = len(new_ids & obtained)
        else:
            have = {int(r["svtId"]) for r in coll
                    if int(svt.get(int(r["svtId"]), {}).get("rarity") or 0) == 5
                    and max(int(r.get("totalGetNum") or 0), int(r.get("getNum") or 0)) > 0}
            year_mine = len(new_ids & have)
    except (sqlite3.Error, ValueError, TypeError):
        year_all = year_mine = 0
        year_new_cno = 0

    # ④ 图鉴首次获得是很久以前、但今年又拿到一只：
    #    自选券 / 重复抽到但逐抽记录已过期时，只有 userSvt.createdAt 能证明「今年拿到过」。
    #    （山鲁佐德：图鉴 2018 年首次获得，2026-11-07 用自选券又开了一只）
    try:
        usv_year: dict[int, int] = {}
        for _r in rep.get("userSvt") or []:
            _sid = int(_r["svtId"])
            _ts = int(_r.get("createdAt") or 0)
            if _sid in seen_sid or not _ts or not (year_start <= _ts < year_end):
                continue
            if int((svt.get(_sid) or {}).get("rarity") or 0) != 5:
                continue
            prev = usv_year.get(_sid)
            if prev is None or _ts < prev:
                usv_year[_sid] = _ts
        for _sid, _ts in usv_year.items():
            seen_sid.add(_sid)
            _gid = match_pool(_sid, _ts) or attribute_pool(_sid, _ts)
            if _gid and is_normal_pool(_gid):
                continue
            if _gid:
                _src = _pool_source(_gid, _sid)
            else:
                _src = "gift"          # 没有卡池线索 = 赠送
            _meta_s = svt.get(_sid, {})
            yg.append({
                "svt_id": _sid, "name": _meta_s.get("name", ""), "cno": cno.get(_sid, 0),
                "got": datetime.fromtimestamp(_ts).strftime("%m-%d"), "ts": _ts,
                "pool_id": _gid, "src": _src, "count": 1, "from": "usv",
                "owned": True, "face": f"face_{_sid}.png", "face_url": FACE.format(_sid),
            })
    except (TypeError, ValueError, KeyError):
        pass

    # 福袋归属纠错：一个福袋只可能在一次购买里出五星，别把不同时间的五星硬塞进去
    if mode != "all":
        try:
            fix_bag_attribution(yg, gtype, gacha_num, featured_map, svt)
        except Exception:
            pass

    # 年度「自选★5」：每年固定次数 + **送五星的活动时间窗**（overrides/year_pick.json）。
    # 只有「活动窗内获得、且没被 UP 池解释掉」的常驻/剧情限定五星，才可能算自选；
    # 自选范围＝常驻/剧情限定，多出来的按当时开着的、能歪出它的池记歪。
    def _parse_win(v) -> int:
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return int(datetime.strptime(str(v).strip(), fmt).timestamp())
            except Exception:
                continue
        return 0

    def _pick_conf(y: int) -> tuple[int, int, int, set[int], set[int]]:
        """返回 (次数, 窗开始, 窗结束, 活动固定赠送, 可选范围)；范围/窗为空表示不限。"""
        p = PKG / "overrides" / "year_pick.json"
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return 0, 0, 0, set(), set()
        v = d.get(str(y), d.get("default", 0))
        if isinstance(v, dict):
            n = max(int(v.get("count") or 0), 0)
            lo, hi = _parse_win(v.get("start")), _parse_win(v.get("end"))
            if not (lo and hi) and v.get("campaign"):
                try:
                    con2 = _con()
                    try:
                        row = con2.execute(
                            "SELECT start_time, end_time FROM events"
                            " WHERE name LIKE ? ORDER BY start_time ASC",
                            (f"%{v['campaign']}%",)).fetchone()
                    finally:
                        con2.close()
                    if row:
                        lo, hi = _parse_win(row[0]), _parse_win(row[1])
                except Exception:
                    pass
            gifts = {int(x) for x in (v.get("gift_servants") or []) if str(x).isdigit()}
            eligible = {int(x) for x in (v.get("eligible") or []) if str(x).isdigit()}
            return n, lo, hi, gifts, eligible
        try:
            return max(int(v or 0), 0), 0, 0, set(), set()
        except Exception:
            return 0, 0, 0, set()

    def _apply_year_pick(rows: list[dict], y: int) -> None:
        quota, lo, hi, gift_servants, eligible = _pick_conf(y)
        if quota <= 0:
            return
        cand = [g for g in rows
                if g.get("src") in ("gift", "off", "unknown")
                and int(g["svt_id"]) not in gift_servants
                and (not eligible or int(g["svt_id"]) in eligible)
                and _category(int(g["svt_id"])) in ("常驻", "剧情限定")
                and (not lo or int(g.get("ts") or 0) >= lo)
                and (not hi or int(g.get("ts") or 0) <= hi)]
        if not cand:
            return
        # 先挑最解释不清的（unknown 优先），其次按获得时间从早到晚
        # （自选券一般活动一开就用；今年的固定赠送已在 gift_servants 里排除）
        cand.sort(key=lambda g: (0 if g.get("src") == "unknown" else 1,
                                 int(g.get("ts") or 0)))
        for g in cand[:quota]:
            g["src"], g["pool_id"] = "pick", 0
        for g in cand[quota:]:
            sid, ts = int(g["svt_id"]), int(g.get("ts") or 0)
            gid = attribute_pool(sid, ts)
            if gid and not _spook_ok(gid, sid):
                gid = 0
            if gid:
                g["pool_id"], g["src"] = gid, "off"
            else:
                g["pool_id"], g["src"] = 0, "unknown"

    if mode != "all":
        _apply_year_pick(yg, year)

    # ===== 2026 记录：按卡池分组，同池同角色合并计数 =====
    groups: dict[int, dict] = {}
    for g in yg:
        gid = int(g.get("pool_id") or 0)
        ginfo = gtype.get(gid) or {}
        name = (ginfo.get("name") or "").replace("\n", " ").strip()
        if g["src"] in ("self", "gift", "pick"):
            kind = "自选" if g["src"] == "pick" else "赠送"
            name = kind
            # 赠送/自选不是卡池，按「日期」各自成框（时间轴上各占一格），
            # 不能把不同时间拿到的赠送和自选塞进同一个框
            gkey = f"s:{kind}:{g.get('got')}"
        elif not gid:
            name, kind = "来源未确定", "未知"
            gkey = -1
        else:
            kind = _pool_kind(gid, ginfo)
            # 同一个卡池「复刻 / 隔几天再开」会有多个 gachaId，按池名合并成一个框：
            # 否则同一个 UP 池的歪卡会被拆到不同框里，看不出「这是同一个池抽的」
            gkey = f"n:{name}"
        ent = groups.get(gkey)
        if ent is None:
            ent = groups[gkey] = {
                "gid": gid, "name": name, "kind": kind, "draws": 0,
                "cards": {}, "ts": 0, "_gids": set(),
            }
        if gid and gid not in ent["_gids"]:
            ent["_gids"].add(gid)
            ent["draws"] += int(gacha_num.get(gid, 0) or 0)
        slot = ent["cards"].get(g["svt_id"])
        if slot is None:
            ent["cards"][g["svt_id"]] = dict(g)
        else:
            slot["count"] += 1
            slot["ts"] = max(slot["ts"], g["ts"])
        ent["ts"] = max(ent["ts"], g["ts"])

    year_pools = []
    rank = {"up": 0, "bag": 1, "off": 2, "unknown": 3, "self": 4, "pick": 4, "gift": 5}
    for ent in groups.values():
        ent.pop("_gids", None)
        cards = list(ent["cards"].values())
        cards.sort(key=lambda c: (rank.get(c["src"], 9), -c["cno"]))
        ent["cards"] = cards
        year_pools.append(ent)
    year_pools.sort(key=lambda e: -e["ts"])

    # 2026 汇总：总数 / 各类来源 / UP 命中率
    ycount = Counter()
    for c in yg:
        ycount[c["src"]] += int(c.get("count") or 1)
    # 命中率只统计石抽池：福袋是独立出率机制（必定出五星、池内角色多），混进来会失真
    draws_n = ycount["up"] + ycount["off"]
    # 福袋次数以「卡池表 + 抽数」为准：只要窗口内抽过的福袋池都算，
    # 不管它的五星有没有被识别出来（之前按已归属卡片数，会漏掉定位不到的那些）
    bag_pools_win = []
    try:
        for _gid, _g in gtype.items():
            if str(_g.get("gacha_type") or "") != "chargeStone":
                continue
            _n = int(gacha_num.get(_gid, 0) or 0)
            _st = int(_g.get("started_at") or 0)
            if _n > 0 and _st and year_start <= _st < year_end:
                bag_pools_win.append(int(_gid))
    except Exception:
        bag_pools_win = []
    bag_groups = [e for e in year_pools if e.get("kind") == "福袋"]

    def _bag_times_of(events: list[dict]) -> int:
        return sum(max(0, math.ceil(int(e.get("draws") or 0) / 11.0))
                   for e in events)

    year_stat = {
        # 福袋次数按 11 抽一次购买累计，不是按卡池个数。
        "bag_times": _bag_times_of([{"draws": gacha_num.get(g, 0)}
                                    for g in bag_pools_win]) or _bag_times_of(bag_groups),
        "bag_unknown": len([e for e in bag_groups if e.get("unknown")]),
        "total": sum(int(c.get("count") or 1) for c in yg),
        "up": ycount["up"], "off": ycount["off"], "bag": ycount["bag"],
        "self": ycount["self"] + ycount["gift"] + ycount["pick"],
        "unknown": ycount["unknown"],
        "rate": (ycount["up"] / draws_n * 100) if draws_n else 0.0,
        "draws": draws_n,
    }

    # 窗口内每个福袋池都要在网格里出现：五星定位不到（或判给了别的池）就挂「?」
    try:
        matched = {int(e.get("gid") or 0) for e in year_pools if e.get("kind") == "福袋"}
        for gid in bag_pools_win:
            g = gtype.get(gid) or {}
            n = int(gacha_num.get(gid, 0) or 0)
            st = int(g.get("started_at") or 0)
            if n <= 0 or gid in matched or not st:
                continue
            year_pools.append({
                "gid": gid, "kind": "福袋", "draws": n, "ts": st,
                "name": (g.get("name") or "").replace("\n", " ").strip(),
                "cards": [{"svt_id": 0, "name": "未定位", "cno": 0, "ts": st,
                           "got": datetime.fromtimestamp(st).strftime("%m-%d"),
                           "pool_id": gid, "src": "bag", "count": 1,
                           "owned": True, "unknown": True}],
                "unknown": True,
            })
        year_pools.sort(key=lambda e: -int(e.get("ts") or 0))
        # 占位组是在统计之后才加的，这里补算福袋次数和未定位数
        _bags = [e for e in year_pools if e.get("kind") == "福袋"]
        year_stat["bag_times"] = _bag_times_of(_bags)
        year_stat["bag_unknown"] = len([e for e in _bags if e.get("unknown")])
    except Exception:
        pass

    # 年内开过的所有卡池的抽数（含一个五星都没出的池）：年终总结算「最欧 / 最非」
    year_pool_draws: list[dict] = []
    if mode != "all":
        try:
            for _gid, _g in gtype.items():
                _n = int(gacha_num.get(_gid, 0) or 0)
                _st = int(_g.get("started_at") or 0)
                if _n <= 0 or not _st or not (year_start <= _st < year_end):
                    continue
                _t = str(_g.get("gacha_type") or "")
                if _t == "friendPoint":
                    continue
                _nm = (_g.get("name") or "").replace("\n", " ").strip()
                year_pool_draws.append({
                    "gid": int(_gid), "name": _nm or f"#{_gid}",
                    "kind": classify_pool(_t, _nm,
                                          featured_map.get(int(_gid)) or _g.get("featured"),
                                          _g.get("available")),
                    "draws": _n, "ts": _st,
                })
        except Exception:
            year_pool_draws = []

    recent = yg or grid

    # 年度卡池五星归属：逐抽证据 + 复刻池保底拆分；只影响年度卡池展示
    pool_five: dict[int, int] = {}
    if mode != "all" and year_pool_draws:
        try:
            from .summary import attribute_pool_fives

            obs: dict[int, dict[int, int]] = {}
            for _gid_s, _rows in (histories or {}).items():
                try:
                    _gid = int(_gid_s)
                except (TypeError, ValueError):
                    continue
                for _r in _rows or []:
                    if isinstance(_r, dict):
                        _g, _sid, _ts = (_r.get("giftType"), _r.get("objectId"),
                                         _r.get("createdAt"))
                    else:
                        try:
                            _g, _sid, _ts = _r[0], _r[1], _r[2]
                        except (TypeError, IndexError):
                            continue
                    try:
                        _g, _sid, _ts = int(_g or 0), int(_sid or 0), int(_ts or 0)
                    except (TypeError, ValueError):
                        continue
                    if _g != 1 or not _sid or not (year_start <= _ts < year_end):
                        continue
                    _meta = svt.get(_sid) or {}
                    if int(_meta.get("rarity") or 0) != 5:
                        continue
                    if str(_meta.get("gacha") or "") == "enemyCollectionDetail":
                        continue
                    per = obs.setdefault(_sid, {})
                    per[_gid] = per.get(_gid, 0) + 1
            avail_map = {int(gid): (g.get("available") or set())
                         for gid, g in gtype.items()}
            pool_five = attribute_pool_fives(yg, year_pool_draws, featured_map,
                                             obs, avail_map)
        except Exception:
            pool_five = {}

    # ===== 御主档案卡用的数据 =====
    items = {}
    try:
        items = {int(r["itemId"]): int(r.get("num") or 0) for r in (rep.get("userItem") or [])}
    except (TypeError, ValueError):
        items = {}
    res = {
        "圣杯": items.get(7999, 0),
        "梦火": items.get(1000, 0),
        "传承结晶": items.get(6999, 0),
        "无记名灵基": items.get(17, 0),
    }
    # 圣杯之滴：7 滴 = 1 杯（base.drops 给 reconcile 补脚注用）
    grail_drops = int(items.get(7998, 0))
    base = {
        # 圣晶片：国服 id 11，日服/历史 id 16
        "frag": int(items.get(11, 0) or items.get(16, 0)),
        # 圣杯之滴（7 滴 = 1 杯），老档案没有这个键
        "drops": grail_drops,
        "stone": int(ug.get("stone") or 0),
        "free_stone": int(ug.get("freeStone") or 0),
        "charge_stone": int(ug.get("chargeStone") or 0),
        "qp": int(ug.get("qp") or 0),
        "act": int(ug.get("actMax") or 0),
        "friend_head": int(ug.get("friendKeepBase") or 0),
        "mana": int(ug.get("mana") or 0),            # 魔力棱镜
        "rare_pri": int(ug.get("rarePri") or 0),     # 稀有魔力棱镜
        "svt_head": int(ug.get("svtKeepBase") or 0),
    }
    # ===== 限定资源：现存 / 总量（总量 = 现存 + 已消耗，能推的才推）=====
    grail_used = 0
    crystal_used = 0
    dream_used = 0
    for r in coll:
        try:
            sid = int(r["svtId"])
        except (TypeError, ValueError):
            continue
        meta = svt.get(sid) or {}
        try:
            base_lv = int(meta.get("max_level") or 0)
            cur_lv = int(r.get("maxLv") or 0)
            if base_lv and cur_lv > base_lv:
                grail_used += (cur_lv - base_lv) // 5
        except (TypeError, ValueError):
            pass
        dream_used += int(r.get("friendshipExceedCount") or 0)
    for r in (rep.get("userSvt") or []):
        for k in ("skillLv1", "skillLv2", "skillLv3"):
            try:
                if int(r.get(k) or 0) >= 10:
                    crystal_used += 1
            except (TypeError, ValueError):
                pass

    def _stock(iid: int, used: int) -> dict:
        now = items.get(iid, 0)
        return {"now": now, "total": now + max(used, 0)}

    extra = {
        "呼符": items.get(4001, 0),
        "稀有魔力棱镜": int(ug.get("rarePri") or 0),
        "魔力棱镜": int(ug.get("mana") or 0),
        "纯净棱镜": items.get(46, 0),
    }
    # 无记名灵基：同一五星第 6 个起每个 +1
    us_from_dup = 0
    for r in coll:
        try:
            sid = int(r["svtId"])
        except (TypeError, ValueError):
            continue
        meta = svt.get(sid) or {}
        if int(meta.get("rarity") or 0) != 5 or meta.get("gacha") == "enemyCollectionDetail":
            continue
        try:
            n = int(r.get("totalGetNum") or 0)
        except (TypeError, ValueError):
            continue
        if n > 5:
            us_from_dup += n - 5
    us_now = items.get(17, 0)
    us_servants = 0
    for r in coll:
        try:
            sid = int(r["svtId"])
            meta = svt.get(sid) or {}
            if int(meta.get("rarity") or 0) == 5 and meta.get("gacha") != "enemyCollectionDetail" \
                    and int(r.get("totalGetNum") or 0) > 5:
                us_servants += 1
        except (TypeError, ValueError):
            continue
    # 无记名灵基只能「10 个换 1 骑五星」，所以（累计 - 现存）必是 10 的倍数。
    # totalGetNum 会把「自选拿到的那一骑」也算成重复，导致累计虚高几位数；
    # 用个位数把虚高的零头抹掉，反推真实累计 + 自选次数。
    us_diff = max(us_from_dup - us_now, 0)
    us_exchanges = us_diff // 10
    us_spent = us_exchanges * 10
    us_total = us_now + us_spent
    if not us_from_dup:
        us_note = "没有重复五星，无法推算自选次数"
    elif us_diff < 10:
        us_note = f"第6骑起 {us_servants} 骑 · 未兑换过"
    else:
        us_note = f"第6骑起 {us_servants} 骑 · 兑换 {us_exchanges} 次（{us_spent} 个）"
    grail_can = grail_drops // 7
    grail_note = f"圣杯之滴 {grail_drops} 个"
    if grail_can:
        grail_note += f"（可合 {grail_can} 杯）"
    res_pct = {
        "圣杯": {**_stock(7999, grail_used), "note": grail_note},
        "传承结晶": _stock(6999, crystal_used),
        "迦勒底梦火": _stock(1000, dream_used),
        "无记名灵基": {"now": us_now, "total": us_total, "spent": us_spent,
                     "exchanges": us_exchanges, "note": us_note},
    }
    apples = {
        "金": items.get(100, 0), "银": items.get(101, 0),
        "赤铜": items.get(102, 0), "青铜": items.get(104, 0),
    }

    # ===== 图鉴：各职阶 持有 / 各职阶可获得五星总数 =====
    class_total = Counter()
    for sid, meta in svt.items():
        if int(meta.get("rarity") or 0) == 5 and str(meta.get("gacha") or "") not in (
                "不可获得", "enemyCollectionDetail"):
            cls = str(meta.get("servant_class") or "other")
            if cls.lower().startswith("beast") or cls.startswith("Beast"):
                cls = "beast"
            class_total[cls] += 1

    # ===== 冠位助战 =====
    try:
        rep_keys = sorted(str(k) for k in (rep or {}).keys())
    except Exception:
        rep_keys = []
    # 羁绊礼装实例（userEquip）：用来确认「通常效果/NP效果」的开关字段
    bond_equip = {}
    equip_sample = []
    equip_keys = set()
    try:
        ue = rep.get("userEquip") or []
        if isinstance(ue, dict):
            ue = list(ue.values())
        for e in ue:
            if not isinstance(e, dict):
                continue
            equip_keys.update(str(k) for k in e.keys())
            sid = str(e.get("svtId") or e.get("id") or "")
            if sid.startswith("93"):
                bond_equip[sid] = {k: v for k, v in e.items()
                                   if isinstance(v, (int, str, bool))}
            if len(equip_sample) < 3:
                equip_sample.append({str(k): (v if isinstance(v, (int, str, bool)) else str(v)[:40])
                                     for k, v in e.items()})
    except Exception:
        bond_equip = {}
    grand = []
    for r in (rep.get("userSvtGrand") or []):
        try:
            sid = int(r.get("svtId") or 0)
        except (TypeError, ValueError):
            continue
        # 撤下冠位后游戏可能残留 svtId=0 / 查不到从者数据的空壳记录：不生成卡片，
        # 缺的席位交给 normalize_slots 补一张纯卡背（避免问号职阶 + Lv.0 + 第 10 席）。
        if sid <= 0:
            continue
        meta = svt.get(sid) or {}
        if not meta:
            continue
        ces = []
        for slot_no, k in enumerate(("equipTarget1", "equipTarget2", "equipTarget3"), start=1):
            e = r.get(k)
            if isinstance(e, dict):
                cid = int(e.get("svtId") or 0)
                if not cid:
                    continue
                nm = str((ce.get(cid) or {}).get("name") or ce_names.get(cid) or "")
                ces.append({"name": nm, "face": f"ce_{cid}.png", "face_url": CE_FACE.format(cid),
                            "art": f"ceface_{cid}.png", "art_url": ART_CE.format(cid),
                            "slot": slot_no,
                            "mb": int(e.get("limitCount") or 0) >= 4,
                            "bond": str(cid) in _bond_ce_ids(),
                            # 礼装原始字段（羁绊礼装的「通常/宝具效果」切换标记在里面）
                            "meta": {k: v for k, v in e.items()
                                     if isinstance(v, (int, str, bool))}})
        gcls = str(meta.get("servant_class") or "")
        if gcls.lower().startswith("beast") or gcls.startswith("Beast"):
            gcls = "beast"
        grand.append({
            "cls": gcls,
            "slot": grand_slot_of(gcls),
            "np": int(r.get("treasureDeviceLv") or 0),
            "icon": icon_name(gcls, rarity=5),
            "icon_url": "",
            "name": meta.get("name", ""),
            "lv": int(r.get("lv") or 0),
            "face": f"face_{sid}.png", "face_url": FACE.format(sid),
            "art": f"art_{sid}.png", "art_url": ART_SVT.format(sid),
            "skills": [int(x) for x in (r.get("skillLvs") or []) if x],
            "ces": ces,
        })
    # 固定 9 席归一：常规七骑各 1 席 + 所有 EX 职阶共享 2 席（不再固定 EX1/EX2 各一）；
    # 空席占位由 normalize_slots 最后补卡背，避免旧「ex1 空占位」把第二骑 EX2 挤成第 10 席。
    grand = grand_view.normalize_slots(grand)
    grand.sort(key=lambda d: GRAND_SLOTS.index(d["slot"]) if d.get("slot") in GRAND_SLOTS else 99)


    # 持有五星的职阶分布：跟 grid 同源，保证各职阶之和 == ALL
    class_cnt = Counter()
    for g in grid:
        cls = str(g.get("class") or "other")
        if cls.lower().startswith("beast"):
            cls = "beast"
        class_cnt[cls] += 1
    # 主助战编成（supportDeckId = 1）
    deck = []
    for r in (rep.get("userSvtLeader") or []):
        if str(r.get("supportDeckId")) != "1":
            continue
        try:
            sid = int(r["svtId"])
        except (TypeError, ValueError):
            continue
        meta = svt.get(sid) or {}
        eq = r.get("equipTarget1")
        ce_name = ""
        if isinstance(eq, dict):
            ce_name = str((ce.get(int(eq.get("svtId") or 0)) or {}).get("name") or "")
        deck.append({
            "cls": str(meta.get("servant_class") or ""),
            "name": meta.get("name", ""),
            "lv": int(r.get("lv") or 0),
            "face": f"face_{sid}.png", "face_url": FACE.format(sid),
            "ce": ce_name,
        })
    deck.sort(key=lambda d: CLASS_ORDER.get(d["cls"], 99))

    # 单推从者（头部头像）
    push = {}
    try:
        uid = str(ug.get("pushUserSvtId") or ug.get("favoriteUserSvtId") or "")
        owned = {str(r["id"]): r for r in (rep.get("userSvt") or [])}
        row = owned.get(uid)
        if row:
            sid = int(row["svtId"])
            meta = svt.get(sid, {})
            push = {"svt_id": sid, "name": meta.get("name", ""), "lv": int(row.get("lv") or 0),
                    "face": f"face_{sid}.png", "face_url": FACE.format(sid)}
    except Exception:
        push = {}

    # 出金历史
    events = []
    for gid, rows in histories.items():
        g = gtype.get(int(gid), {})
        for r in rows:
            if r.get("giftType") != 1:
                continue
            oid = int(r["objectId"])
            meta = svt.get(oid) or {}
            name = meta.get("name")
            rarity = meta.get("rarity")
            kind = "从者"
            if not name:
                cmeta = ce.get(oid) or {}
                name = cmeta.get("name")
                rarity = cmeta.get("rarity")
                kind = "礼装"
            if not name:
                continue
            events.append({
                "ts": int(r["createdAt"]),
                "pool": g.get("name") or f"早期卡池 #{gid}",
                "name": name,
                "kind": kind,
                "rarity": rarity,
            })
    pools = []
    for gid, rows in histories.items():
        g = gtype.get(int(gid), {})
        if g.get("gacha_type") == "friendPoint":      # 友情池不展示
            continue
        cards = [r for r in rows if r.get("giftType") == 1]
        five_n = 0
        for r in cards:
            if int(svt.get(int(r["objectId"]), {}).get("rarity") or 0) == 5:
                five_n += 1
        ts = [int(r["createdAt"]) for r in rows]
        faces = []
        for r in cards:
            sid = int(r["objectId"])
            meta = svt.get(sid) or {}
            if not meta:
                continue
            rar = int(meta.get("rarity") or 0)
            if rar < 4:
                continue
            faces.append({"face": f"face_{sid}.png", "face_url": FACE.format(sid),
                          "name": meta.get("name", ""), "rarity": rar})
        four_n = 0
        for r in cards:
            sid = int(r["objectId"])
            if int((svt.get(sid) or {}).get("rarity") or 0) == 4:
                four_n += 1
        kind = _pool_kind(int(gid), g)
        pools.append({
            "kind": kind,
            "faces": faces[:12],
            "name": (g.get("name") or f"早期卡池 #{gid}").replace("\n", " "),
            "draws": gacha_num.get(int(gid), 0),
            "records": len(cards),
            "five": five_n,
            "four": four_n,
            "time": (datetime.fromtimestamp(max(ts)).strftime("%m-%d") if ts else ""),
            "last_ts": max(ts) if ts else 0,
        })
    if mode == "all":
        # 全部模式：历史抽数 TOP 10（不含友情池）
        top = []
        for gid, draws_n in gacha_num.items():
            g = gtype.get(gid, {})
            if g.get("gacha_type") == "friendPoint" or draws_n <= 0:
                continue
            nm = (g.get("name") or "").replace("\n", " ").strip()
            started = int(g.get("started_at") or 0)
            if not nm or not started:      # 缺名称或时间的池不展示
                continue
            top.append({
                "name": nm,
                "kind": _pool_kind(int(gid), g),
                "draws": draws_n, "five": 0, "four": 0, "faces": [], "records": 0,
                "time": datetime.fromtimestamp(started).strftime("%Y-%m"),
                "last_ts": 0,
            })
        top.sort(key=lambda x: -x["draws"])
        pools = top[:10]
    else:
        cutoff = time.time() - 60 * 86400
        pools = [p for p in pools if p["last_ts"] >= cutoff]
        pools.sort(key=lambda p: (p["kind"] == "常驻", -p["last_ts"]))
        normal = [p for p in pools if p["kind"] == "常驻"]
        limited = [p for p in pools if p["kind"] != "常驻"]
        pools = limited[:9] + normal[:1]
    events.sort(key=lambda e: -e["ts"])
    for e in events:
        e["time"] = datetime.fromtimestamp(e["ts"]).strftime("%m-%d %H:%M")

    result = {
        "name": ug.get("name", ""),
        "gender": player_identity.normalize_gender(ug.get("genderType")),
        "lv": ug.get("lv"),
        "uid": str(ug.get("userId") or ""),
        "start": datetime.fromtimestamp(int(ug.get("createdAt") or 0)).strftime("%Y-%m-%d"),
        "login_days": int(login_row.get("totalLoginCount") or 0),
        "seq_days": int(login_row.get("seqLoginCount") or 0),
        "friend_code": ug.get("friendCode", ""),
        "draws": total_draws,
        "stone_draws": stone_draws,
        "bag_draws": bag_draws,
        "unknown_draws": unknown_draws,
        "bag_times": bag_times,
        "bag_five": bag_five,
        "coll_five": coll_five,
        "rate": rate,
        "ratio": ratio,
        "bag_times": bag_times,
        "bag_times_min": bag_times_min,
        "five": int(total_five or len(five)),   # 图鉴分母：国服可获得五星总数
        "five_collection": len(five),           # 该玩家图鉴里出现过的
        "five_owned": len(grid),
        "four": len(four),
        "avg": avg,
        "tier": tier,
        "tier_desc": desc,
        "tier_color": tier_color,
        "tier_style": tier_style,
        "res": res,
        "res_pct": res_pct,
        "apples": apples,
        "extra": extra,
        "us_from_dup": us_from_dup,
        "us_servants": us_servants,
        "class_total": dict(class_total),
        "grand": grand,
        "rep_keys": rep_keys,
        "bond_equip": bond_equip,
        "equip_sample": equip_sample,
        "equip_keys": sorted(equip_keys),
        "base": base,
        "class_cnt": _class_rows(class_cnt, class_total),
        "deck": deck,
        "grid": grid,
        "monthly_five": {},          # 已废弃，保留字段兼容老档案
        "monthly_draws": monthly_draws,
        "monthly_bag": monthly_bag,
        "grid_year": recent,
        "pool_five": pool_five,
        "last_five": last_five,
        "year_mine": year_mine,
        "year_stat": year_stat,
        "year_pools": year_pools,
        "year_pool_draws": year_pool_draws,
        "mode": mode,
        "title_year": "全部" if mode == "all" else str(year),
        "year": year,
        "grid_total": len(grid),
        "year_all": year_all,
        "year_new_cno": year_new_cno,
        "pool_draws": sum(p["draws"] for p in pools),

        "battles": {},
        "push": push,
        "pools": pools[:10],
        "events": events[:40],
    }
    # 年度战历：冠位戴冠战 + 终章击退战（2026 配置见 overrides/summary_battles.json）
    if mode != "all":
        try:
            from .summary_battles import build_battles

            result["battles"] = build_battles(rep, year)
        except Exception:
            result["battles"] = {}
    return result


def _stamp(model: dict) -> tuple[str, str, bool]:
    """返回 (日期, 数据截至, 是否超过 24 小时)。"""
    return card_time.labels(model.get("_saved_at"))


def _name_size(name: str) -> int:
    """昵称越长字号越小，保证单行不换行。"""
    n = len(_nick_plain(name))
    if n <= 8:
        return 42
    if n <= 11:
        return 34
    if n <= 14:
        return 28
    return 24


def year_five_total(year: int) -> int:
    """国服「year」年度新增的可获得五星总数（全服口径，与玩家无关）。

    起点取「新年{year}」卡池的从者图鉴编号，编号 >= 它的五星都算本年度新增。
    """
    try:
        con = _con()
    except sqlite3.Error:
        return 0
    try:
        cno = {}
        try:
            import zlib

            for sid, data in con.execute("SELECT id, current_data FROM servant_card_entities"
                                         " WHERE current_data IS NOT NULL"):
                try:
                    d = json.loads(zlib.decompress(data))
                    if d.get("collection_no"):
                        cno[int(sid)] = int(d["collection_no"])
                except Exception:
                    continue
        except Exception:
            pass
        row = con.execute(
            "SELECT featured FROM gacha_names WHERE name LIKE ? ORDER BY started_at ASC LIMIT 1",
            (f"新年{year}%",)).fetchone()
        if not row or not row[0]:
            return 0
        try:
            cands = [cno[int(x)] for x in json.loads(row[0]) if int(x) in cno]
        except (ValueError, TypeError):
            cands = []
        if not cands:
            return 0
        start_cno = min(cands)
        end_cno = None
        row_next = con.execute(
            "SELECT featured FROM gacha_names WHERE name LIKE ? ORDER BY started_at ASC LIMIT 1",
            (f"新年{int(year) + 1}%",)).fetchone()
        if row_next and row_next[0]:
            try:
                cands_next = [cno[int(x)] for x in json.loads(row_next[0]) if int(x) in cno]
            except (ValueError, TypeError):
                cands_next = []
            if cands_next:
                end_cno = min(cands_next)
        meta = {int(r[0]): (int(r[1] or 0), r[2]) for r in con.execute(
            "SELECT id, rarity, gacha FROM servant_entities WHERE cn_released=1")}
        return sum(1 for sid, c in cno.items()
                   if c >= start_cno and (end_cno is None or c < end_cno)
                   and meta.get(sid, (0, None))[0] == 5
                   and meta.get(sid, (0, None))[1] != "enemyCollectionDetail")
    except sqlite3.Error:
        return 0
    finally:
        con.close()


def attribute_open_pool(nums: dict, sid: int, ts: int) -> tuple[int, str]:
    """没有逐抽记录时，按「获得时开着的池里你抽得最多的那个」归属。

    返回 (pool_id, src)：src = up / off / bag；找不到返回 (0, "")。
    """
    if not ts or not nums:
        return 0, ""
    try:
        from .db import _conn

        con = _conn()
        try:
            rows = con.execute(
                "SELECT id, name, gacha_type, started_at, ended_at, featured, available"
                " FROM gacha_names WHERE COALESCE(region,'CN')='CN'").fetchall()
        finally:
            con.close()
    except Exception:
        return 0, ""
    cands = []
    for r in rows:
        try:
            gid = int(r["id"])
            st, ed = int(r["started_at"] or 0), int(r["ended_at"] or 0) or 2 ** 31
            n = int(nums.get(str(gid), 0) or 0)
        except (TypeError, ValueError):
            continue
        if not n or not st or not (st <= ts <= ed):
            continue
        if str(r["gacha_type"] or "") == "friendPoint":
            continue
        # 剧情/常驻池一直开着，不能拿它解释「这次是哪抽来的」
        nm = str(r["name"] or "")
        if is_story_pool(nm) or any(k in nm for k in ("常驻", "新手教程")):
            continue
        cands.append((n, gid, str(r["gacha_type"] or ""), nm,
                      _ids_set(r["featured"]), _ids_set(r["available"])))
    if not cands:
        return 0, ""
    cands.sort(key=lambda x: (x[0], x[1]), reverse=True)
    _n, gid, typ, nm, feats, avail = cands[0]
    if typ == "chargeStone":
        return gid, "bag"
    kind = classify_pool(typ, nm, feats, avail)
    return gid, source_for(kind, feats, avail, int(sid))


def refresh_usv_year(model: dict, meta: dict | None = None) -> dict:
    """补上「老号今年又拿到一只」的五星（自选券 / 重复获得），老档案免重新同步。

    这类从者图鉴 createdAt 是很多年前，年度记录按图鉴判定就会漏掉；
    只有 userSvt.createdAt 能证明今年拿到过。
    """
    if not model or not isinstance(meta, dict):
        return model
    usv = meta.get("usv_raw") or {}
    if not usv:
        return model
    year = str(model.get("year") or "")
    if not year.isdigit():
        return model
    try:
        from .db import _conn

        con = _conn()
        try:
            row = con.execute(
                "SELECT started_at FROM gacha_names WHERE name LIKE ?"
                " AND COALESCE(region,'CN')='CN' AND started_at > 0"
                " ORDER BY started_at ASC LIMIT 1", (f"新年{year}%",)).fetchone()
            row2 = con.execute(
                "SELECT started_at FROM gacha_names WHERE name LIKE ?"
                " AND COALESCE(region,'CN')='CN' AND started_at > 0"
                " ORDER BY started_at ASC LIMIT 1", (f"新年{int(year) + 1}%",)).fetchone()
            lo, hi = game_year.year_bounds(int(year))
            rarity = {int(r[0]): int(r[1] or 0) for r in con.execute(
                "SELECT id, rarity FROM servant_entities WHERE cn_released=1")}
            names = {int(r[0]): str(r[1] or "") for r in con.execute(
                "SELECT id, name_cn AS name FROM servant_entities WHERE cn_released=1")}
        finally:
            con.close()
    except Exception:
        return model

    pools = model.get("year_pools") or []
    shown = {int(c.get("svt_id") or 0) for e in pools for c in (e.get("cards") or [])}
    added = 0
    self_group = next((e for e in pools if e.get("kind") == "自选"), None)
    self_used = any(c.get("src") == "self" for e in pools for c in (e.get("cards") or []))

    # 候选按获得时间从新到旧：图鉴首次获得很久以前的，只有 userSvt 能证明今年拿到过。
    # 其中「最新的一只」按自选券处理（一年只有一次），其余按当时开着的卡池判歪。
    cands = []
    for k, v in usv.items():
        try:
            sid, ts = int(k), int((v or {}).get("createdAt") or 0)
        except (TypeError, ValueError):
            continue
        if not ts or not (lo <= ts < hi) or sid in shown:
            continue
        if rarity.get(sid) != 5:
            continue
        cands.append((ts, sid))
    cands.sort(reverse=True)

    for ts, sid in cands:
        gid, src = attribute_open_pool((meta.get("sync") or {}).get("nums") or {}, sid, ts)
        if not self_used:
            gid, src = 0, "self"          # 最新的一只当自选券
            self_used = True
        elif not gid:
            src = "unknown"
        card = {"svt_id": sid, "name": names.get(sid, ""), "cno": 0, "ts": ts,
                "got": datetime.fromtimestamp(ts).strftime("%m-%d"), "pool_id": gid,
                "src": src, "count": 1, "owned": True,
                "face": f"face_{sid}.png", "face_url": FACE.format(sid)}
        if src == "self":
            target = self_group
            if target is None:
                target = {"gid": 0, "name": "自选 / 赠送", "kind": "自选",
                          "draws": 0, "cards": [], "ts": ts}
                pools.append(target)
                self_group = target
        elif src == "unknown":
            target = next((e for e in pools if e.get("kind") == "未知"), None)
            if target is None:
                target = {"gid": 0, "name": "来源未确定", "kind": "未知",
                          "draws": 0, "cards": [], "ts": ts}
                pools.append(target)
        else:
            target = next((e for e in pools if int(e.get("gid") or 0) == gid), None)
            if target is None:
                ginfo = {}
                try:
                    from .db import _conn
                    con = _conn()
                    try:
                        r = con.execute(
                            "SELECT name, gacha_type, featured, available"
                            " FROM gacha_names WHERE id=?", (gid,)).fetchone()
                        ginfo = dict(r) if r else {}
                        ginfo["featured"] = _ids_set(ginfo.get("featured"))
                        ginfo["available"] = _ids_set(ginfo.get("available"))
                    finally:
                        con.close()
                except Exception:
                    ginfo = {}
                target = {"gid": gid, "name": str(ginfo.get("name") or "来源未确定"),
                          "kind": classify_pool(str(ginfo.get("gacha_type") or ""),
                                                str(ginfo.get("name") or ""),
                                                ginfo.get("featured"),
                                                ginfo.get("available")),
                          "draws": 0, "cards": [], "ts": ts}
                pools.append(target)
        target["cards"].append(card)
        target["ts"] = max(int(target.get("ts") or 0), ts)
        shown.add(sid)
        added += 1

    if added:
        st = model.get("year_stat") or {}
        st["total"] = int(st.get("total") or 0) + added
        st["self"] = int(st.get("self") or 0) + added
        model["year_stat"] = st
        model["year_pools"] = pools
    return model


def refresh_bag_stats(model: dict, nums: dict | None = None) -> dict:
    """用已存的 userGacha 抽数重算「福袋次数 / 下限」，让老档案读出来时自愈。

    旧版本把「所有未映射池」都算成可能的福袋，十年老号会算出「≥111 次」；
    新口径只把「10/11 连的未映射池」当候选。
    """
    if not model or not isinstance(nums, dict):
        return model
    try:
        import math

        from .db import _conn

        con = _conn()
        try:
            rows = con.execute(
                "SELECT id, gacha_type FROM gacha_names GROUP BY id").fetchall()
        finally:
            con.close()
        gtype = {int(r[0]): str(r[1] or "") for r in rows}

        bag_draws = 0
        open_pools = 0
        for k, n in nums.items():
            try:
                gid, cnt = int(k), int(n or 0)
            except (TypeError, ValueError):
                continue
            if cnt <= 0:
                continue
            if gtype.get(gid) == "chargeStone":
                bag_draws += cnt
            elif gid not in gtype and cnt in (10, 11):
                open_pools += 1
        bag_times = math.ceil(bag_draws / 11.0) if bag_draws else 0
        model["bag_times"] = bag_times
        model["bag_times_min"] = bag_times + open_pools if open_pools else bag_times
    except Exception:
        pass
    return model


def refresh_new_cno(model: dict) -> dict:
    """给老档案补上「今年新实装」的图鉴号门槛（用于 NEW 角标）。"""
    if not model or model.get("year_new_cno"):
        return model
    year = str(model.get("year") or "")
    if not year.isdigit():
        return model
    try:
        from .db import _conn

        con = _conn()
        try:
            row = con.execute(
                "SELECT featured FROM gacha_names WHERE name LIKE ?"
                " AND COALESCE(region,'CN')='CN' AND featured IS NOT NULL"
                " ORDER BY started_at ASC LIMIT 1", (f"新年{year}%",)).fetchone()
            if not row:
                return model
            ids = [int(x) for x in json.loads(row[0] or "[]")]
            if not ids:
                return model
            marks = ",".join("?" * len(ids))
            cnos = [int(r[0]) for r in con.execute(
                f"SELECT cno FROM servant_cno WHERE id IN ({marks})", ids) if r[0] is not None]
        finally:
            con.close()
        if cnos:
            model["year_new_cno"] = min(cnos)
    except Exception:
        pass
    return model


def refresh_monthly(model: dict, nums: dict | None = None) -> dict:
    """用已存抽数重算按月分布（老档案里可能把友情点池算进了当月抽数）。"""
    if not model or not isinstance(nums, dict) or not nums:
        return model
    try:
        from .db import _conn

        con = _conn()
        try:
            gtype = {int(r[0]): dict(zip(("started_at", "gacha_type"), r[1:]))
                     for r in con.execute(
                         "SELECT id, started_at, gacha_type FROM gacha_names"
                         " WHERE COALESCE(region,'CN')='CN'")}
        finally:
            con.close()
    except Exception:
        return model
    monthly: dict[str, int] = {}
    bags: dict[str, int] = {}
    for k, v in nums.items():
        try:
            gid, n = int(k), int(v or 0)
        except (TypeError, ValueError):
            continue
        if n <= 0:
            continue
        g = gtype.get(gid) or {}
        if str(g.get("gacha_type") or "") == "friendPoint":
            continue
        started = int(g.get("started_at") or 0)
        if not started:
            continue
        mo = game_year.month_key(started)
        monthly[mo] = monthly.get(mo, 0) + n
        if g.get("gacha_type") == "chargeStone":
            bags[mo] = bags.get(mo, 0) + 1
    model["monthly_draws"] = monthly
    model["monthly_bag"] = bags
    return model


def refresh_year_pool_draws(model: dict, nums: dict | None = None) -> dict:
    """用已存抽数重算「年内开过的卡池抽数」——老汇总档没有这个字段，
    年终总结的最欧 / 最非要靠它（要包括一个五星都没出的池）。
    """
    if not model or not isinstance(nums, dict) or not nums:
        return model
    year = int(model.get("year") or 0)
    if not year:
        return model
    try:
        from .db import _conn

        con = _conn()
        try:
            rows = con.execute(
                "SELECT id, name, gacha_type, started_at, featured, available"
                " FROM gacha_names WHERE COALESCE(region,'CN')='CN'").fetchall()
        finally:
            con.close()
    except Exception:
        return model

    ys, ye = game_year.year_bounds(year)
    out = []
    for r in rows:
        try:
            gid = int(r[0])
            nm = (r[1] or "").replace("\n", " ").strip()
            t = str(r[2] or "")
            st = int(r[3] or 0)
            n = int(nums.get(str(gid)) or nums.get(gid) or 0)
        except (TypeError, ValueError):
            continue
        if n <= 0 or not st or not (ys <= st < ye) or t == "friendPoint":
            continue
        out.append({
            "gid": gid, "name": nm or f"#{gid}",
            "kind": classify_pool(t, nm, _ids_set(r[4]), _ids_set(r[5])),
            "draws": n, "ts": st,
        })
    model["year_pool_draws"] = out
    return model


def refresh_sources(model: dict) -> dict:
    """按卡池 UP 名单重算每张五星的 up/off 标记，并同步修正年度汇总。

    老版本的「逐抽记录」路径把非福袋记录一律当成 UP，导致歪出来的常驻也标成 UP。
    这里用已存的 pool_id 重新判定，用户不用重新同步。
    """
    if not model:
        return model
    pools = model.get("year_pools") or []
    if not pools:
        return model
    try:
        from .db import _conn

        con = _conn()
        try:
            gtype = {}
            for r in con.execute(
                    "SELECT id, name, gacha_type, featured, available, started_at, ended_at"
                " FROM gacha_names"
                    " WHERE COALESCE(region,'CN')='CN'"):
                gtype[int(r[0])] = {
                    "name": str(r[1] or ""),
                    "gacha_type": str(r[2] or ""),
                    "featured": _ids_set(r[3]),
                    "available": _ids_set(r[4]),
                }
        finally:
            con.close()
    except Exception:
        return model

    changed = False
    for e in pools:
        egid = int(e.get("gid") or 0)
        if egid and egid in gtype and e.get("kind") not in ("自选", "赠送", "未知"):
            g = gtype[egid]
            nk = classify_pool(g["gacha_type"], g["name"],
                               g["featured"], g["available"])
            if e.get("kind") != nk:
                e["kind"] = nk
                changed = True
        for c in e.get("cards") or []:
            if c.get("src") in ("self", "gift", "pick"):
                continue
            gid = int(c.get("pool_id") or 0)
            if not gid or gid not in gtype:
                continue
            g = gtype[gid]
            kind = classify_pool(g["gacha_type"], g["name"],
                                 g["featured"], g["available"])
            new = source_for(kind, g["featured"], g["available"],
                             int(c.get("svt_id") or 0))
            if new != c.get("src"):
                c["src"] = new
                changed = True
    if changed:
        from collections import Counter

        cnt = Counter()
        for e in pools:
            for c in e["cards"]:
                cnt[c.get("src", "unknown")] += int(c.get("count") or 1)
        st = model.get("year_stat") or {}
        st["up"], st["off"] = cnt["up"], cnt["off"]
        st["bag"], st["self"] = cnt["bag"], cnt["self"] + cnt["gift"] + cnt["pick"]
        st["unknown"] = cnt["unknown"]
        draws_n = st["up"] + st["off"]
        st["rate"] = (st["up"] / draws_n * 100) if draws_n else 0.0
        st["draws"] = draws_n
        model["year_stat"] = st
    return model


def refresh_year_pool_attribution(model: dict, meta: dict | None = None,
                                  pool_rows: list[dict] | None = None,
                                  categories: dict[int, str] | None = None) -> dict:
    """老年度档案读档自愈：把被误标为赠送/未知的常驻五星归回可歪的抽卡池。

    旧版把 CN 常驻分类「圣晶石常驻」当成不可歪，限定池复抽时 attribute_pool
    返回 0，恰好附近又没有逐抽记录时就会被判成赠送。这个迁移只在读档时自愈：
    仅处理 year_pools 里「赠送/未知」组的 gift/unknown 五星，且仅当获得时确实
    有抽过、可歪出它的石抽池（排除福袋/常驻/剧情池）；按抽数最多的池归属。
    """
    if not model or not isinstance(meta, dict):
        return model
    pools = model.get("year_pools") or []
    if not pools:
        return model
    nums = (meta.get("sync") or {}).get("nums") or {}
    if not nums:
        return model
    pending: list[tuple[dict, dict]] = []
    for e in pools:
        if e.get("kind") not in ("赠送", "未知"):
            continue
        for c in e.get("cards") or []:
            if c.get("src") in ("gift", "unknown"):
                pending.append((e, c))
    if not pending:
        return model

    if pool_rows is None or categories is None:
        try:
            from .db import _conn

            con = _conn()
            try:
                if pool_rows is None:
                    pool_rows = [dict(r) for r in con.execute(
                        "SELECT id, name, gacha_type, started_at, ended_at, featured, available"
                        " FROM gacha_names WHERE COALESCE(region,'CN')='CN'")]
                if categories is None:
                    categories = {int(r[0]): str(r[1] or "") for r in con.execute(
                        "SELECT id, gacha FROM servant_entities")}
            finally:
                con.close()
        except Exception:
            return model
    if not pool_rows:
        return model
    cats = {int(k): str(v or "") for k, v in (categories or {}).items()}
    prepared: list[tuple[int, int, int, int, str, str, set[int], set[int], str]] = []
    for raw in pool_rows:
        try:
            gid = int(raw.get("id") if isinstance(raw, dict) else raw["id"])
            typ = str(raw.get("gacha_type") if isinstance(raw, dict) else raw["gacha_type"] or "")
            st = int((raw.get("started_at") if isinstance(raw, dict) else raw["started_at"]) or 0)
            ed = int((raw.get("ended_at") if isinstance(raw, dict) else raw["ended_at"]) or 0) or 2 ** 31
            nm = str((raw.get("name") if isinstance(raw, dict) else raw["name"]) or "")
            feats = _ids_set(raw.get("featured") if isinstance(raw, dict) else raw["featured"])
            avail = _ids_set(raw.get("available") if isinstance(raw, dict) else raw["available"])
        except Exception:
            continue
        n = int(nums.get(str(gid)) or nums.get(gid) or 0)
        if not n or not st:
            continue
        kind = classify_pool(typ, nm, feats, avail)
        prepared.append((n, gid, st, ed, typ, nm, feats, avail, kind))

    moved: list[tuple[dict, dict, tuple[int, int, str, str, str]]] = []
    for old_group, card in pending:
        try:
            sid = int(card.get("svt_id") or 0)
            ts = int(card.get("ts") or 0)
        except (TypeError, ValueError):
            continue
        if not sid or not ts:
            continue
        if _normal_servant_category(cats.get(sid)) != "常驻":
            continue
        best = None
        for n, gid, st, ed, typ, nm, feats, avail, kind in prepared:
            if typ in ("friendPoint", "chargeStone"):
                continue
            if kind == "福袋" or not (st <= ts <= ed):
                continue
            if st < ts - ATTRIBUTE_WINDOW:
                continue
            if is_story_pool(nm) or any(k in nm for k in ("常驻", "新手教程")):
                continue
            if sid in feats:
                src = "up"
            elif kind == KIND_SPECIAL:
                if sid not in avail:
                    continue
                src = source_for(kind, feats, avail, sid)
            else:
                src = source_for(kind, feats, avail, sid)
                if src not in ("up", "off"):
                    continue
            if best is None or n > best[0]:
                best = (n, gid, src, kind, nm)
        if best is not None:
            moved.append((old_group, card, best))
    if not moved:
        return model

    for old_group, card, (n, gid, src, kind, nm) in moved:
        if card in (old_group.get("cards") or []):
            old_group["cards"].remove(card)
        card["pool_id"] = gid
        card["src"] = src
        target = next((e for e in pools if int(e.get("gid") or 0) == gid), None)
        if target is None:
            target = next((e for e in pools
                           if e.get("kind") == kind and e.get("name") == nm), None)
        if target is None:
            target = {"gid": gid, "name": nm, "kind": kind, "draws": n,
                      "cards": [], "ts": int(card.get("ts") or 0)}
            pools.append(target)
        elif not int(target.get("draws") or 0):
            target["draws"] = n
        target["cards"].append(card)
        target["ts"] = max(int(target.get("ts") or 0), int(card.get("ts") or 0))
    for e in list(pools):
        if not e.get("cards"):
            pools.remove(e)
    pools.sort(key=lambda e: -int(e.get("ts") or 0))
    counts = Counter()
    for e in pools:
        for c in e.get("cards") or []:
            counts[c.get("src", "unknown")] += int(c.get("count") or 1)
    st = model.get("year_stat") or {}
    st["total"] = sum(counts.values())
    st["up"], st["off"], st["bag"] = counts["up"], counts["off"], counts["bag"]
    st["self"] = counts["self"] + counts["gift"] + counts["pick"]
    st["unknown"] = counts["unknown"]
    st["draws"] = st["up"] + st["off"]
    st["rate"] = (st["up"] / st["draws"] * 100) if st["draws"] else 0.0
    model["year_stat"] = st
    model["year_pools"] = pools
    return model


def refresh_inferred_sources(model: dict, pool_rows: list[dict] | None = None,
                             categories: dict[int, str] | None = None,
                             draws: dict | None = None,
                             classes: dict[int, str] | None = None) -> dict:
    """数据层自愈：用获得时间 + 当时开放池反推缺失记录的限定从者来源。

    仅处理 ``src=unknown`` 且无 pool_id 的卡；要求从者类别不是常驻，且获得时间
    只落在一个「当时开放、UP/可用名单包含该从者」的卡池中。唯一候选才归属；
    多候选/常驻/找不到候选都保持 unknown，不猜。归属写回 year_pools 的卡与
    year_stat 来源计数，但**不伪造抽数或福袋次数**（新条目 draws=0）。
    """
    if not model:
        return model
    pools = model.get("year_pools") or []
    if not pools:
        return model
    if pool_rows is None or categories is None or classes is None:
        try:
            from .db import _conn

            con = _conn()
            try:
                if pool_rows is None:
                    pool_rows = [dict(r) for r in con.execute(
                        "SELECT id, name, gacha_type, started_at, ended_at, featured, available"
                        " FROM gacha_names WHERE COALESCE(region,'CN')='CN'")]
                if categories is None or classes is None:
                    rows = con.execute(
                        "SELECT id, gacha, servant_class FROM servant_entities").fetchall()
                    if categories is None:
                        categories = {int(r[0]): str(r[1] or "") for r in rows}
                    if classes is None:
                        classes = {int(r[0]): str(r[2] or "") for r in rows}
            finally:
                con.close()
        except Exception:
            return model
    if not categories:
        return model
    cats = {int(k): str(v or "") for k, v in (categories or {}).items()}
    clsmap = {int(k): str(v or "").lower() for k, v in (classes or {}).items()}
    prepared = []
    for raw in pool_rows:
        try:
            gid = int(raw.get("id") if isinstance(raw, dict) else raw["id"])
            typ = str(raw.get("gacha_type") if isinstance(raw, dict) else raw["gacha_type"] or "")
            nm = str((raw.get("name") if isinstance(raw, dict) else raw["name"]) or "")
            st = int((raw.get("started_at") if isinstance(raw, dict) else raw["started_at"]) or 0)
            ed = int((raw.get("ended_at") if isinstance(raw, dict) else raw["ended_at"]) or 0) or 2 ** 31
            feats = _ids_set(raw.get("featured") if isinstance(raw, dict) else raw["featured"])
            avail = _ids_set(raw.get("available") if isinstance(raw, dict) else raw["available"])
        except Exception:
            continue
        if not gid or not st or typ == "friendPoint":
            continue
        kind = classify_pool(typ, nm, feats, avail)
        if is_story_pool(nm):
            continue
        prepared.append({"gid": gid, "name": nm, "kind": kind, "st": st, "ed": ed,
                         "feats": feats, "avail": avail,
                         "destiny": _destiny_group(nm)})
    draw_counts: dict[int, int] = {}
    for k, v in (draws or {}).items():
        try:
            draw_counts[int(k)] = int(v or 0)
        except (TypeError, ValueError):
            continue
    stat = model.get("year_stat") or {}
    moved = 0
    for old_group in list(pools):
        for card in list(old_group.get("cards") or []):
            if card.get("src") != "unknown" or int(card.get("pool_id") or 0):
                continue
            try:
                sid = int(card.get("svt_id") or 0)
                ts = int(card.get("ts") or 0)
            except (TypeError, ValueError):
                continue
            if not sid or not ts:
                continue
            cat = _normal_servant_category(cats.get(sid))
            if not cat or cat == "常驻":
                continue
            if cat == "通关报酬":
                # 通关报酬类五星没有对应抽卡池，按赠送处理，不拿抽数硬凑。
                if card in (old_group.get("cards") or []):
                    old_group["cards"].remove(card)
                card["src"] = "gift"
                card["source_inferred"] = True
                card["source_evidence"] = "servant_category_gift"
                target = next((e for e in pools if e.get("kind") == "赠送"
                               and e.get("name") == "赠送"), None)
                if target is None:
                    target = {"gid": 0, "kind": "赠送", "name": "赠送",
                              "draws": 0, "cards": [], "ts": ts,
                              "source_inferred": True}
                    pools.append(target)
                target.setdefault("cards", []).append(card)
                target["ts"] = max(int(target.get("ts") or 0), ts)
                if "unknown" in stat:
                    stat["unknown"] = max(0, int(stat.get("unknown") or 0)
                                          - max(1, int(card.get("count") or 1)))
                stat["self"] = int(stat.get("self") or 0) + max(
                    1, int(card.get("count") or 1))
                moved += 1
                continue
            cands = {}
            for p in prepared:
                if not (p["st"] <= ts <= p["ed"]):
                    continue
                if p["destiny"]:
                    cls = clsmap.get(sid, "")
                    if draw_counts.get(p["gid"], 0) <= 0:
                        continue
                    if (p["destiny"] == "normal7") != (cls in NORMAL7_CLS):
                        continue
                    src = "bag"
                elif sid in p["feats"]:
                    src = source_for(p["kind"], p["feats"], p["avail"], sid)
                elif p["kind"] == KIND_SPECIAL and sid in p["avail"]:
                    src = source_for(p["kind"], p["feats"], p["avail"], sid)
                else:
                    continue
                if src in ("unknown", "normal"):
                    continue
                cands[p["gid"]] = (p, src)
            multi = len(cands) > 1
            if multi and draw_counts:
                drawn = {gid: item for gid, item in cands.items()
                         if draw_counts.get(gid, 0) > 0}
                if len(drawn) == 1:
                    cands = drawn
            if len(cands) != 1:
                continue
            p, src = next(iter(cands.values()))
            gid = p["gid"]
            if card in (old_group.get("cards") or []):
                old_group["cards"].remove(card)
            card["pool_id"] = gid
            card["src"] = src
            card["source_inferred"] = True
            card["source_evidence"] = ("active_pool_window+draw_record"
                                       if multi else "active_pool_window")
            target = next((e for e in pools if int(e.get("gid") or 0) == gid), None)
            if target is None:
                target = {"gid": gid, "name": p["name"], "kind": p["kind"],
                          "draws": 0, "cards": [], "ts": ts, "source_inferred": True}
                pools.append(target)
            target.setdefault("cards", []).append(card)
            target["ts"] = max(int(target.get("ts") or 0), ts)
            old_bucket = "unknown"
            new_bucket = ("self" if src in ("self", "gift", "pick") else src)
            if old_bucket in stat:
                stat[old_bucket] = max(0, int(stat.get(old_bucket) or 0)
                                       - max(1, int(card.get("count") or 1)))
            if new_bucket in stat:
                stat[new_bucket] = int(stat.get(new_bucket) or 0) + max(1, int(card.get("count") or 1))
            if src in ("up", "off"):
                stat["draws"] = int(stat.get("up") or 0) + int(stat.get("off") or 0)
                stat["rate"] = (int(stat.get("up") or 0) / stat["draws"] * 100
                                if stat.get("draws") else 0.0)
            moved += 1
    if not moved:
        return model
    pools[:] = [e for e in pools if e.get("cards")]
    pools.sort(key=lambda e: -int(e.get("ts") or 0))
    model["year_pools"] = pools
    model["year_stat"] = stat
    return model


def refresh_first_obtain(model: dict, usv: dict | None = None) -> dict:
    """用 userSvt 修正 grid 里的「首次获取时间」。

    老档案曾把图鉴的 createdAt（首次遭遇/图鉴点亮时间）当成首次获得，显示成遭遇日期；
    userSvt 的 createdAt 才是玩家实际获得时间，老档案读档时用这里覆盖。
    没有 userSvt 记录的（已卖掉）置 0，宁可显示未知也不拿遭遇日期冒充。
    """
    if not model or not isinstance(usv, dict):
        return model
    grid = model.get("grid") or []
    for g in grid:
        try:
            sid = int(g.get("svt_id") or 0)
            row = usv.get(str(sid)) or {}
            ts = int(row.get("createdAt") or 0)
        except (TypeError, ValueError):
            continue
        g["ts"] = ts
    return model


def reconcile(model: dict) -> dict:
    """给旧汇总档重算「固定口径」字段，避免必须重新同步。

    口径改过两次（图鉴分母剔除不可获得、无记名灵基按 10 个/次折算），
    老档案不重算就会一直显示旧数字，所以读的时候统一修一遍。
    """
    if not model:
        return model

    # 1) 图鉴分母 + 各职阶分母
    total, totals = five_totals()
    if total:
        model["five"] = int(total)
        grid = model.get("grid") or []
        if grid:
            cnt = Counter()
            for g in grid:
                cls = str(g.get("class") or "other")
                if cls.lower().startswith("beast"):
                    cls = "beast"
                cnt[cls] += 1
            model["class_cnt"] = _class_rows(cnt, totals)
            model["five_owned"] = len(grid)

    # 1.5) 圣杯之滴脚注（老档案没有 base.drops 就跳过）
    drops = (model.get("base") or {}).get("drops")
    if isinstance(drops, int):
        cup = model.get("res_pct") or {}
        if "圣杯" in cup:
            txt = f"圣杯之滴 {drops} 个" + (f"（可合 {drops // 7} 杯）" if drops // 7 else "")
            cup["圣杯"]["note"] = txt
            model["res_pct"] = cup

    # 2) 无记名灵基：10 个换 1 骑，用（累计-现存）折算出兑换次数
    rp = model.get("res_pct") or {}
    us = rp.get("无记名灵基")
    if isinstance(us, dict):
        now = int(us.get("now") or 0)
        dup = int(model.get("us_from_dup") or 0)
        diff = max(dup - now, 0)
        k = diff // 10
        us["total"] = now + k * 10
        us["spent"] = k * 10
        us["exchanges"] = k
        n6 = model.get("us_servants")
        if n6 is None:
            m = re.search(r"第6骑起\s*(\d+)\s*骑", str(us.get("note") or ""))
            n6 = int(m.group(1)) if m else 0
        if not dup:
            us["note"] = "没有重复五星，无法推算自选次数"
        elif diff < 10:
            us["note"] = f"第6骑起 {n6} 骑 · 未兑换过"
        else:
            us["note"] = f"第6骑起 {n6} 骑 · 兑换 {k} 次（{k * 10} 个）"
        model["us_servants"] = n6

    try:
        year = int(model.get("year") or 0)
        if year:
            n = year_five_total(year)
            if n:
                model["year_all"] = n
    except Exception:
        pass
    return model


def model_for(uid: int | str) -> dict:
    """读汇总档出模型（不再请求游戏接口）。"""
    from . import userprofile

    return userprofile.load(uid) or {}


PROFILE_TEMPLATE = TEMPLATE.parent / "profile_card.html"


def profile_html(model: dict) -> str:
    """御主档案卡：御主 / 资源 / 图鉴 / 冠位助战（通关一览已迁到独立指令）。"""
    esc = _html.escape
    base = model.get("base") or {}
    res_pct = model.get("res_pct") or {}
    apples = model.get("apples") or {}
    extra = model.get("extra") or {}

    def res_box(name: str, d: dict) -> str:
        """资源看「已用」：大号百分比 + 双色条（金=已用，暗=剩余）。"""
        now, total = int(d.get("now", 0)), int(d.get("total", 0))
        used = max(total - now, 0)
        pct = (used / total * 100) if total else 0
        icon_id = RES_ICON.get(name)
        icon_html = (f'<img src="../assets/{item_icons.asset_for_id(icon_id)}">'
                     if icon_id else '')
        note = str(d.get("note") or "")
        note_html = f'<div class="sub2">{esc(note)}</div>' if note else ""
        return (f'<div class="box"><div class="top">'
                f'<div class="lb">{icon_html}{name}</div>'
                f'<div class="pct">{pct:.0f}%<s>共 {total}</s></div></div>'
                f'<div class="duo">'
                f'<div class="u"><b>{used}</b><i>已用</i></div>'
                f'<div class="r"><b>{now}</b><i>剩余</i></div>'
                f'</div>{note_html}</div>')

    res_html = "".join(res_box(k, v) for k, v in res_pct.items())

    NORMAL = ("saber", "archer", "lancer", "rider", "caster", "assassin", "berserker")

    def cls_col(c: dict) -> str:
        pct = int(c.get("pct") or 0)
        h = max(3, round(56 * min(100, pct) / 100))
        return (f'<div class="vcol"><div class="pct">{pct}%</div>'
                f'<div class="bar"><div class="fill" style="height:{h}px"></div></div>'
                f'<img src="../assets/{c["icon"]}">'
                f'<div class="n">{c["n"]}/{c["total"]}</div></div>')

    cnt = {c["cls"]: c for c in (model.get("class_cnt") or [])}
    normals = [cnt[k] for k in NORMAL if k in cnt]
    pad_n = "".join('<div class="vcol"></div>' for _ in range(7 - len(normals)))
    specials = [c for c in (model.get("class_cnt") or []) if c["cls"] not in NORMAL][:7]
    pad_s = "".join('<div class="vcol"></div>' for _ in range(max(0, 7 - len(specials))))
    owned_all = int(model.get("five_owned") or 0)
    total_all = int(model.get("five") or 1)
    pct_all = (owned_all / total_all * 100) if total_all else 0
    all_h = max(5, round(172 * min(100, pct_all) / 100))
    all_html = (f'<div class="vall"><div class="pct">{pct_all:.0f}%</div>'
                f'<div class="bar"><div class="fill" style="height:{all_h}px"></div></div>'
                f'<img src="../assets/all_gold.png">'
                f'<div class="tag">ALL</div>'
                f'<div class="n">{owned_all}/{total_all}</div></div>')
    class_rows = (f'{all_html}<div class="vrows">'
                  f'<div class="vrow7">{"".join(cls_col(c) for c in normals)}{pad_n}</div>'
                  + (f'<div class="vrow7">{"".join(cls_col(c) for c in specials)}{pad_s}</div>'
                     if specials else '')
                  + '</div>')

    grand = grand_view.cards_html_board(model.get("grand"))

    push_face, _push_url = player_identity.push_face(model)
    html = PROFILE_TEMPLATE.read_text(encoding="utf-8")
    html = re.sub(r"\.\./assets/item_(\d+)\.png",
                  lambda m: f"../assets/{item_icons.asset_for_id(int(m.group(1)))}",
                  html)
    for key, val in {
        "NAME": player_identity.name_html(model.get("name", "")),
        "NAME_SIZE": str(_name_size(model.get("name", ""))),
        "LV": str(model.get("lv", "")),
        "FRIEND": esc(str(model.get("friend_code", ""))),
        "START": esc(model.get("start", "")),
        "LOGIN": f"{model.get('login_days', 0):,}",
        "SEQ_LOGIN": f"{model.get('seq_days', 0):,}",
        "PUSH_IMG": (f'<img src="../assets/{_html.escape(push_face)}">'
                     if push_face else '<div class="noimg"></div>'),
        "PUSH_NAME": esc((model.get("push") or {}).get("name") or "未设置"),
        "STONE": f"{base.get('stone', 0):,}",
        "FRAG": (f"{base['frag']:,}" if 'frag' in base else "—"),
        "FREE_STONE": str(base.get("free_stone", 0)),
        "CHARGE_STONE": str(base.get("charge_stone", 0)),
        "QP": f"{base.get('qp', 0) / 100000000:.2f}<s>亿</s>",
        "FRIEND_HEAD": str(base.get("friend_head", 0)),
        "TICKET": str(extra.get("呼符", 0)),
        "PRISM": str(extra.get("稀有魔力棱镜", 0)),
        "PRISM_MANA": f"{extra.get('魔力棱镜', 0):,}",
        "PRISM_PURE": f"{extra.get('纯净棱镜', 0):,}",
        "APPLE_GOLD": str(apples.get("金", 0)),
        "APPLE_SILVER": str(apples.get("银", 0)),
        "APPLE_RED": str(apples.get("赤铜", 0)),
        "APPLE_BRONZE": str(apples.get("青铜", 0)),
        "RES_PCT": res_html or '<div class="box"><div class="lb">暂无</div></div>',
        "TODAY": _stamp(model)[0],
        "DATA_AT": _stamp(model)[1],
        "DATA_CLS": "warn" if _stamp(model)[2] else "",
        "FIVE": str(model.get("five_owned", 0)),
        "FIVE_ALL": str(model.get("five", 0)),
        "CLASS_ROWS": class_rows or '<div class="hint">暂无职阶数据</div>',
        "GRAND": grand,
        "GRAND_CSS": grand_view.BOARD_CSS,
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"档案卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_profile_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available() or not model:
        return None
    html = profile_html(model)
    key = hashlib.sha1((html + quality + "p").encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"prof_{key}.img"
    if path.is_file():
        return path.read_bytes()
    from ..card import fetch as card_fetch

    mapping = {}
    if model.get("push"):
        mapping[model["push"]["face"]] = model["push"]["face_url"]
    for d2 in (model.get("deck") or []):
        mapping[d2["face"]] = d2["face_url"]
        if d2.get("icon"):
            mapping[d2["icon"]] = d2.get("icon_url") or ""
    for d2 in (model.get("grand") or []):
        gname, gurl = grand_view.icon_for(d2)
        if gname and gurl:
            mapping[gname] = gurl
        gname, gurl = grand_view.art_for(d2)
        if gname and gurl:
            mapping[gname] = gurl
        for c in (d2.get("ces") or []):
            if not isinstance(c, dict):
                continue
            cname, curl = grand_view.ce_art_for(c)
            if cname and curl:
                mapping[cname] = curl
    for c in (model.get("class_cnt") or []):
        mapping[c["icon"]] = c.get("icon_url") or ""
    # 固定资源图标：统一走 URL 哈希缓存名（圣晶片取 id=16 的图标）
    for iid in _PROFILE_ICON_IDS:
        mapping[item_icons.asset_for_id(iid)] = item_icons.url_for_id(iid)
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 4)
    # 窄立绘缺失 → 该席回退全身立绘，重渲染一次（与旅程卡同逻辑）
    missing = {}
    for i, d2 in enumerate(model.get("grand") or []):
        gname = grand_view.art_for(d2)[0]
        if gname and f"../assets/{gname}" not in images:
            fname, furl = grand_view.art_fallback(d2)
            if fname and furl:
                missing[i] = fname
                mapping[fname] = furl
    if missing:
        images = await asyncio.to_thread(card_fetch.remote_images, mapping, 4)
        old_block = grand_view.cards_html_board(model.get("grand"))
        new_block = grand_view.cards_html_board(model.get("grand"), missing)
        html = html.replace(old_block, new_block, 1)
    local_all = PKG / "assets" / "all_gold.png"
    if local_all.is_file():
        images["../assets/all_gold.png"] = local_all.read_bytes()
    png = await render.render_png(html, PROFILE_TEMPLATE.parent, quality=quality,
                                  extra_images=images, bleed=40, margin=8)
    try:
        path.write_bytes(png)
        for stale in d.glob("prof_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png


def _year_note(model: dict) -> str:
    """2026 记录右上角：这一年抽到多少只五星 / 其中多少位不重复。"""
    rows = model.get("grid_year") or []
    total = sum(int(g.get("count") or 1) for g in rows)
    uniq = len({g.get("svt_id") for g in rows})
    return f"获得 {total} 只 / {uniq} 位"


def _year_first_collection(model: dict) -> int:
    """今年第一次获得的五星从者数（图鉴新增，不限今年新实装）。"""
    if model.get("_first_collection") is not None:
        try:
            return max(0, int(model.get("_first_collection") or 0))
        except (TypeError, ValueError):
            pass
    seen: set[int] = set()
    for g in model.get("grid_year") or []:
        if str(g.get("from") or "") == "coll":
            try:
                sid = int(g.get("svt_id") or 0)
            except (TypeError, ValueError):
                sid = 0
            if sid:
                seen.add(sid)
    for e in model.get("year_pools") or []:
        for c in e.get("cards") or []:
            if str(c.get("from") or "") != "coll":
                continue
            try:
                sid = int(c.get("svt_id") or 0)
            except (TypeError, ValueError):
                sid = 0
            if sid:
                seen.add(sid)
    return len(seen)


def _year_card_summary(model: dict) -> dict:
    """年抽卡记录的「数据汇总」：只统计 card_model 的当年数据。

    率/均抽沿用年终总结的年度口径：分母扣福袋抽数、按福袋次数补回；
    分子扣实际福袋五星和自选/赠送。年份模式没有数据时显示 0/0.00%。
    """
    st = model.get("year_stat") or {}
    year = str(model.get("year") or "")
    draws = sum(int(v or 0) for k, v in (model.get("monthly_draws") or {}).items()
                if str(k).startswith(year + "-"))
    if not draws:
        draws = sum(int(p.get("draws") or 0)
                    for p in (model.get("year_pool_draws") or []))
    bag_times = int(st.get("bag_times") or 0)
    bag_draws = sum(int(p.get("draws") or 0)
                    for p in (model.get("year_pool_draws") or [])
                    if p.get("kind") == "福袋")
    if not bag_draws and bag_times:
        bag_draws = bag_times * 11
    five = float(st.get("total") or 0)
    bag_five = float(st.get("bag") or 0)
    self_n = float(st.get("self") or 0)
    pure_draws = max(draws - bag_draws + bag_times, 1)
    pure_five = max(five - bag_five - self_n, 0)
    if pure_five:
        rate = pure_five / pure_draws * 100
        avg = pure_draws / pure_five
    else:
        rate = 0.0
        avg = 0.0
    tier, _desc, _color = _rating_of(rate)
    return {
        "draws": draws, "five": five, "bag_times": bag_times,
        "bag_five": bag_five, "self": self_n,
        "new_collection": _year_first_collection(model),
        "rate": rate, "avg": avg, "tier": tier,
        "tier_style": _rating_style(rate),
    }


def _load_year_up_meta(gids: list[int]) -> tuple[dict[int, dict], dict[int, dict]]:
    """读取年度 UP 投入所需的卡池 UP 名单和五星元数据（带人工补录）。"""
    wanted = sorted({int(g) for g in gids if str(g).isdigit() and int(g) > 0})
    if not wanted:
        return {}, {}
    try:
        from .db import _conn

        con = _conn()
        try:
            marks = ",".join("?" * len(wanted))
            rows = con.execute(
                "SELECT id, name, gacha_type, featured, available, started_at, ended_at FROM gacha_names"
                " WHERE COALESCE(region,'CN')='CN' AND id IN (%s)" % marks,
                tuple(wanted)).fetchall()
        finally:
            con.close()
    except Exception:
        return {}, {}
    if not rows:
        return {}, {}
    gmeta: dict[int, dict] = {}
    for r in rows:
        try:
            gid = int(r[0])
            name = str(r[1] or "").replace("\n", " ").strip()
            typ = str(r[2] or "")
            feats = _ids_set(r[3])
            avail = _ids_set(r[4])
            started_at = int(r[5] or 0)
            ended_at = int(r[6] or 0)
        except (TypeError, ValueError, IndexError):
            continue
        gmeta[gid] = {
            "name": name,
            "kind": classify_pool(typ, name, feats, avail),
            "featured": feats,
            "available": avail,
            "started_at": started_at,
            "ended_at": ended_at,
        }
    try:
        from .gacha_featured import load as _load_featured_override

        for gid, sids in _load_featured_override().items():
            if int(gid) in gmeta:
                gmeta[int(gid)]["featured"] = set(int(x) for x in sids)
    except Exception:
        pass
    ids = sorted({int(sid) for info in gmeta.values() for sid in info["featured"]})
    if not ids:
        return gmeta, {}
    try:
        from .db import _conn

        con = _conn()
        try:
            marks = ",".join("?" * len(ids))
            rows = con.execute(
                "SELECT id, name_cn AS name, rarity FROM servant_entities"
                " WHERE id IN (%s)" % marks, tuple(ids)).fetchall()
        finally:
            con.close()
    except Exception:
        return gmeta, {}
    smeta: dict[int, dict] = {}
    for r in rows:
        try:
            smeta[int(r[0])] = {"name": str(r[1] or ""), "rarity": int(r[2] or 0)}
        except (TypeError, ValueError, IndexError):
            continue
    return gmeta, smeta


def year_up_investment(model: dict, gacha_meta: dict | None = None,
                       svt_meta: dict | None = None,
                       pity_phases: list[dict] | None = None) -> list[dict]:
    """年度卡「年度 UP 投入」：按五星角色合并 UP 池抽数。

    普通限定池：
    * 5★ featured 恰好一名 → 正常参与；
    * 多五星 UP → 只给在该池实际推断出五星的角色补行（按该池总抽数，
      不把没出过目标卡的其它 featured 5★ 全列出来）。
    特殊池同样只给实际出过卡的角色补行；福袋/常驻不参与。
    产出只取该角色在关联池中明确归属的五星；数量仅在能确认时给出。
    每行附带按单池、按国服 330 抽阶段计算的 ``pity`` 校验（见 core/pity_history.py）。
    """
    if not model or str(model.get("mode") or "year") == "all":
        return []
    pools = [p for p in (model.get("year_pool_draws") or []) if isinstance(p, dict)]
    if not pools:
        return []
    if gacha_meta is None or svt_meta is None:
        gids = []
        for p in pools:
            try:
                gids.append(int(p.get("gid") or 0))
            except (TypeError, ValueError):
                continue
        gacha_meta, svt_meta = _load_year_up_meta(gids)
    if not gacha_meta or not svt_meta:
        return []

    groups: dict[int, dict] = {}
    extra_pools: dict[int, dict] = {}
    for p in pools:
        try:
            gid = int(p.get("gid") or 0)
            draws = int(p.get("draws") or 0)
        except (TypeError, ValueError):
            continue
        if not gid or draws <= 0:
            continue
        info = gacha_meta.get(gid) or {}
        kind = str(info.get("kind") or p.get("kind") or "")
        if kind in ("福袋", "常驻"):
            continue
        raw_ids = info.get("available") if kind == "特殊" else info.get("featured")
        five = []
        for sid in raw_ids or []:
            try:
                sid = int(sid)
            except (TypeError, ValueError):
                continue
            if int((svt_meta.get(sid) or {}).get("rarity") or 0) == 5:
                five.append(sid)
        five = sorted(set(five))
        if not five:
            continue
        if kind != "特殊" and len(five) == 1:
            sid = five[0]
            ent = groups.setdefault(sid, {"draws": 0, "gids": set(), "pool_draws": {}})
            ent["draws"] += draws
            ent["gids"].add(gid)
            ent["pool_draws"][gid] = int(ent["pool_draws"].get(gid, 0)) + draws
        else:
            extra_pools[gid] = {"draws": draws, "five": set(five)}

    # 多五星 UP / 特殊池：只有模型里实际推断出该角色卡时才补投入行，
    # 否则会把 20 多个 featured 全列出来，也无法与五星统计对应。
    if extra_pools:
        hits: dict[int, set[int]] = {}
        for e in model.get("year_pools") or []:
            try:
                egid = int(e.get("gid") or 0)
            except (TypeError, ValueError):
                egid = 0
            for c in e.get("cards") or []:
                try:
                    sid = int(c.get("svt_id") or 0)
                    cgid = int(c.get("pool_id") or egid) or egid
                except (TypeError, ValueError):
                    continue
                if cgid in extra_pools and sid in extra_pools[cgid]["five"]:
                    hits.setdefault(cgid, set()).add(sid)
        for gid, sids in hits.items():
            meta = extra_pools[gid]
            for sid in sids:
                ent = groups.setdefault(sid, {"draws": 0, "gids": set(), "pool_draws": {}})
                ent["draws"] += meta["draws"]
                ent["gids"].add(gid)
                ent["pool_draws"][gid] = int(ent["pool_draws"].get(gid, 0)) + meta["draws"]

    if not groups:
        return []

    def _window_gid(sid: int, ts: int) -> int:
        if not ts:
            return 0
        for gid in sorted(groups[sid]["gids"]):
            info = gacha_meta.get(gid) or {}
            st = int(info.get("started_at") or 0)
            en = int(info.get("ended_at") or 0)
            if st and st <= ts <= (en or 2 ** 31):
                return gid
        return 0

    target_cards: dict[int, list[dict]] = {sid: [] for sid in groups}
    target_by_gid: dict[int, dict[int, list[dict]]] = {sid: {} for sid in groups}
    for e in model.get("year_pools") or []:
        try:
            egid = int(e.get("gid") or 0)
        except (TypeError, ValueError):
            egid = 0
        for c in e.get("cards") or []:
            try:
                sid = int(c.get("svt_id") or 0)
            except (TypeError, ValueError):
                continue
            if sid not in groups:
                continue
            try:
                cgid = int(c.get("pool_id") or 0)
            except (TypeError, ValueError):
                cgid = 0
            ts = int(c.get("ts") or 0)
            matched_gid = 0
            if cgid in groups[sid]["gids"]:
                matched_gid = cgid
            elif not cgid and egid in groups[sid]["gids"]:
                matched_gid = egid
            elif not cgid:
                matched_gid = _window_gid(sid, ts)
            if matched_gid:
                target_cards[sid].append(c)
                target_by_gid[sid].setdefault(matched_gid, []).append(c)

    if pity_phases is None:
        try:
            from .pity_history import load_phases

            pity_phases = load_phases()
        except Exception:
            pity_phases = []

    # 档案里的当前持有五星（含宝具等级）：用于区分「确实没获得」和「满宝后无法确认」。
    grid = model.get("grid")
    grid_ok = isinstance(grid, list)
    grid_np: dict[int, int] = {}
    if grid_ok:
        for g in grid:
            try:
                sid = int(g.get("svt_id") or 0)
            except (TypeError, ValueError):
                continue
            if not sid:
                continue
            try:
                grid_np[sid] = int(g.get("np") or 0)
            except (TypeError, ValueError):
                grid_np[sid] = 0

    closed_model = bool(model.get("_history_model") or model.get("_historical_rebuild"))
    rows = []
    for sid, ent in groups.items():
        info = svt_meta.get(sid) or {}
        cards = target_cards.get(sid) or []
        output = None
        if cards:
            known = all(str(c.get("from") or "") == "coll" for c in cards)
            total = sum(max(1, int(c.get("count") or 1)) for c in cards)
            output = {"count": total if known else None}
            obtain = "known"
        elif closed_model:
            # 闭合历史模型已经把快照里的累计副本全部分配到具体卡池；
            # 这个 UP 池没有卡就是本年该池 0 个，不再显示“未确认”。
            obtain = "no"
        elif not grid_ok:
            obtain = "uncertain"          # 档案缺少持有信息，不能断言没获得
        elif sid in grid_np and grid_np[sid] >= 5:
            obtain = "uncertain"          # 已满宝，之后再出不会改变 NP/累计次数
        elif sid in grid_np and grid_np[sid] <= 0:
            obtain = "uncertain"          # 有记录但 NP 数据异常
        else:
            obtain = "no"                 # 未持有，或持有但未满宝且本年无新增
        pool_rows = []
        for gid, n in sorted(ent["pool_draws"].items(),
                             key=lambda kv: (int((gacha_meta.get(kv[0]) or {}).get("started_at") or 0), kv[0])):
            ginfo = gacha_meta.get(gid) or {}
            pool_rows.append({
                "gid": gid,
                "name": str(ginfo.get("name") or gid),
                "draws": int(n),
                "ts": int(ginfo.get("started_at") or 0),
            })
        row = {
            "svt_id": sid,
            "name": str(info.get("name") or ""),
            "draws": ent["draws"],
            "pool_draws": pool_rows,
            "face": f"face_{sid}.png",
            "face_url": FACE.format(sid),
            "output": output,
            "obtain": obtain,
        }
        if pity_phases:
            from .pity_history import min_guaranteed_outputs, phase_for_pool

            audits = []
            for gid in sorted(ent["gids"]):
                gmeta = gacha_meta.get(gid) or {}
                phase = phase_for_pool(pity_phases, gid,
                                        int(gmeta.get("started_at") or 0))
                if not phase:
                    continue
                pool_cards = target_by_gid[sid].get(gid) or []
                # 只有“确实没获得”或“输出数量已知”时才能判 mismatch；
                # 目标已满宝/缺持有信息时，空池可能只是副本不可见，只能 unverified。
                row_certain = (output is not None) or (obtain == "no")
                known = row_certain and all(str(c.get("from") or "") == "coll"
                                            for c in pool_cards)
                actual = sum(max(1, int(c.get("count") or 1))
                             for c in pool_cards)
                minimum = min_guaranteed_outputs(
                    phase, ent["pool_draws"].get(gid, 0))
                audits.append({
                    "gid": gid,
                    "phase": phase.get("id") or phase.get("mode"),
                    "mode": phase.get("mode"),
                    "draws": int(ent["pool_draws"].get(gid, 0)),
                    "minimum": minimum,
                    "output": actual if known else None,
                    "mismatch": bool(known and actual < minimum),
                    "unverified": bool(not known and actual < minimum),
                })
            if audits:
                row["pity"] = {
                    "minimum": sum(a["minimum"] for a in audits),
                    "mismatch": any(a["mismatch"] for a in audits),
                    "unverified": any(a["unverified"] for a in audits),
                    "pools": audits,
                }
        rows.append(row)
    rows.sort(key=lambda r: (-int(r.get("draws") or 0), int(r.get("svt_id") or 0)))
    return rows


def _rebuild_event_text(cands, esc) -> str:
    vals = []
    for c in cands or []:
        if not isinstance(c, dict):
            continue
        year = str(c.get("year") or "").strip()
        camp = str(c.get("campaign") or "").strip()
        vals.append(esc((year + " " + camp).strip()))
    return " / ".join(v for v in vals if v)


def _rebuild_item_html(name: str, count: int, extra: str, esc) -> str:
    out = f'<div class="ybi"><span class="nm">{esc(name)}</span>'
    out += f'<span class="ct">×{int(count):,}</span>'
    if extra:
        out += f'<span class="ex">{esc(extra)}</span>'
    return out + '</div>'



def _ys_pct(p) -> str:
    try:
        x = float(p or 0.0) * 100.0
    except (TypeError, ValueError):
        x = 0.0
    if x <= 0:
        return "0%"
    if x < 0.1:
        return "<0.1%"
    if abs(x - round(x)) < 0.05:
        return f"{int(round(x))}%"
    return f"{x:.1f}%"


def _ys_expected(v) -> str:
    try:
        x = float(v or 0.0)
    except (TypeError, ValueError):
        x = 0.0
    if abs(x - round(x)) < 1e-6:
        return str(int(round(x)))
    return f"{x:.2f}".rstrip("0").rstrip(".")


def _ys_name(name: str, n: int = 24) -> str:
    text = str(name or "").strip()
    return text if len(text) <= n else text[:n - 1] + "…"


def _ys_cls(src: str) -> str:
    return {"up": "up", "off": "off", "normal": "normal",
            "bag": "bag", "gift": "self", "pick": "self",
            "self": "self"}.get(str(src or ""), "unknown")


def _year_servants_html(model: dict, esc) -> str:
    """年度五星统计：按从者展示。概率模型显示来源概率；精确模型显示实际来源。"""
    history = bool(model.get("_history_model"))
    entries = model.get("year_servants") if history else None
    if history and not isinstance(entries, list):
        entries = []
    if not history or not isinstance(entries, list):
        # 精确年度模型：从 year_pools 聚合到从者
        agg: dict[int, dict] = {}
        for g in model.get("year_pools") or []:
            if not isinstance(g, dict):
                continue
            gname = str(g.get("name") or "")
            gkind = str(g.get("kind") or "")
            for c in g.get("cards") or []:
                if not isinstance(c, dict):
                    continue
                try:
                    sid = int(c.get("svt_id") or 0)
                except (TypeError, ValueError):
                    continue
                if sid <= 0:
                    continue
                row = agg.get(sid)
                if row is None:
                    row = agg[sid] = {
                        "svt_id": sid,
                        "name": str(c.get("name") or ""),
                        "face": str(c.get("face") or f"face_{sid}.png"),
                        "total": 0, "sources": [],
                    }
                cnt = int(c.get("count") or 1)
                row["total"] += cnt
                row["sources"].append({
                    "name": gname,
                    "source": str(c.get("src") or gkind),
                    "count": cnt,
                })
        entries = sorted(agg.values(), key=lambda x: (-x["total"], x["name"]))
        if not entries:
            return ""
        all_entries = entries
        entries = all_entries[:50]
        rest_rows = all_entries[50:]
        parts = []
        for row in entries:
            by_src: dict[tuple[str, str], int] = {}
            for x in row.get("sources") or []:
                key = (str(x.get("name") or ""), str(x.get("source") or ""))
                by_src[key] = by_src.get(key, 0) + int(x.get("count") or 0)
            items = sorted(by_src.items(), key=lambda kv: (-kv[1], kv[0][0]))
            pills = []
            for (nm, src), cnt in items[:4]:
                cls = _ys_cls(src)
                pills.append(f'<span class="yspill {cls}">'
                             f'{esc(_ys_name(nm, 20))} ×{cnt}</span>')
            rest = sum(c for _kv, c in items[4:])
            if rest:
                pills.append(f'<span class="yspill other">其他 ×{rest}</span>')
            parts.append(
                '<div class="ysrow">'
                f'<div class="ysface"><img src="../assets/{esc(row["face"])}"></div>'
                '<div class="ysbody"><div class="yshead">'
                f'<span class="ysname">{esc(row["name"])}</span>'
                f'<span class="yscnt">本年 ×{row["total"]}</span></div>'
                f'<div class="ysprobs">{"".join(pills)}</div></div></div>')
        if rest_rows:
            rest_n = len(rest_rows)
            rest_total = sum(int(x.get("total") or 0) for x in rest_rows)
            parts.append(
                f'<div class="ysrest">其余 {rest_n} 名从者 · 本年持有 {rest_total} 骑</div>')
        return '<div class="yservants">' + "".join(parts) + '</div>'

    if not entries:
        return ""
    all_entries = entries
    entries = all_entries[:50]
    rest_rows = all_entries[50:]
    parts = []
    for row in entries:
        total = int(row.get("total") or 0)
        exp = _ys_expected(row.get("expected"))
        p = _ys_pct(row.get("prob"))
        sources = [x for x in (row.get("sources") or [])
                   if isinstance(x, dict) and float(x.get("prob") or 0) > 1e-9]
        sources.sort(key=lambda x: -float(x.get("prob") or 0))
        pills = []
        for x in sources[:4]:
            src = str(x.get("source") or "")
            cls = _ys_cls(src)
            nm = _ys_name(str(x.get("name") or "来源"), 20)
            if x.get("fixed"):
                label = f"{nm} ×{_ys_expected(x.get('expected'))}"
            else:
                label = f"{nm} {_ys_pct(x.get('prob'))}"
            yr = int(x.get("year") or 0)
            if yr:
                label = f"{yr} · {label}"
            pills.append(f'<span class="yspill {cls}">{esc(label)}</span>')
        rest = sum(float(x.get("prob") or 0) for x in sources[4:])
        if rest > 1e-9:
            pills.append(f'<span class="yspill other">其他来源 {esc(_ys_pct(rest))}</span>')
        parts.append(
            '<div class="ysrow">'
            f'<div class="ysface"><img src="../assets/{esc(str(row.get("face") or ("face_%s.png" % row.get("svt_id"))))}"></div>'
            '<div class="ysbody"><div class="yshead">'
            f'<span class="ysname">{esc(str(row.get("name") or ""))}</span>'
            f'<span class="yscnt">持有 ×{total}</span>'
            f'<span class="ysexp">本年期望 {exp} · {p}</span></div>'
            f'<div class="ysprobs">{"".join(pills)}</div></div></div>')
    if rest_rows:
        rest_n = len(rest_rows)
        rest_exp = sum(float(x.get("expected") or 0.0) for x in rest_rows)
        parts.append(
            f'<div class="ysrest">其余 {rest_n} 名从者 · 本年期望合计 {rest_exp:.1f} 骑</div>')
    return '<div class="yservants">' + "".join(parts) + '</div>'


def card_html(model: dict, up_rows: list[dict] | None = None) -> str:
    esc = _html.escape
    is_year = str(model.get("mode") or "year") != "all"
    historical = bool(model.get("_historical_rebuild")) if is_year else False
    history_model = bool(model.get("_history_model")) if is_year else False
    legacy_historical = False
    if is_year and up_rows is None:
        up_rows = [] if history_model else year_up_investment(model)
    up_rows = up_rows or []
    rb = None
    year_summary = _year_card_summary(model) if is_year else None
    rate_suffix = "<s>%</s>"
    avg_line = ""
    if year_summary is not None:
        summary_title = "数据汇总"
        summary_sub = "RECONSTRUCTION" if history_model else "SUMMARY"
        summary_tier = esc(year_summary["tier"])
        summary_rate = f'{year_summary["rate"]:.2f}'
        summary_avg = f'{year_summary["avg"]:.1f}'
        summary_style = year_summary["tier_style"]
        avg_line = f"平均 {summary_avg} 抽 / 五星"
        if history_model:
            five_text = f'{float(year_summary["five"]):,.1f}'
            self_text = f'{float(year_summary["self"]):,.1f}'
            five_label = "五星期望"
        else:
            five_text = f'{int(round(float(year_summary["five"]))):,}'
            self_text = f'{int(round(float(year_summary["self"]))):,}'
            five_label = "五星从者"
        summary_kv = (
            f'<div class="kv"><span class="k">总抽数</span><span class="dots"></span>'
            f'<span class="v">{year_summary["draws"]:,}<s>抽</s></span></div>'
            f'<div class="kv"><span class="k">{five_label}</span><span class="dots"></span>'
            f'<span class="v">{five_text}<s>骑</s></span></div>'
            f'<div class="kv"><span class="k">新增图鉴</span><span class="dots"></span>'
            f'<span class="v">{year_summary["new_collection"]:,}<s>骑</s></span></div>'
            f'<div class="kv"><span class="k">福袋次数</span><span class="dots"></span>'
            f'<span class="v">{year_summary["bag_times"]:,}<s>次</s></span></div>'
            f'<div class="kv"><span class="k">自选 / 赠送</span><span class="dots"></span>'
            f'<span class="v">{self_text}<s>骑</s></span></div>')
        grid_title = "五星统计"
    else:
        summary_title = "总记录"
        summary_sub = "ALL TIME"
        summary_tier = esc(model["tier"])
        summary_rate = f'{model["rate"]:.2f}'
        summary_avg = f'{model["avg"]:.1f}'
        summary_style = model.get("tier_style") or f'color:{model["tier_color"]}'
        avg_line = f"平均 {summary_avg} 抽 / 五星"
        bag_times_text = (f"≥{int(model['bag_times_min'])}"
                          if int(model.get("bag_times_min") or 0) > int(model["bag_times"])
                          else str(int(model["bag_times"])))
        summary_kv = (
            f'<div class="kv"><span class="k">总抽数</span><span class="dots"></span>'
            f'<span class="v">{model["draws"]:,}<s>抽</s></span></div>'
            f'<div class="kv"><span class="k">福袋</span><span class="dots"></span>'
            f'<span class="v">{bag_times_text}<s>次</s></span></div>'
            f'<div class="kv"><span class="k">五星 / 图鉴</span><span class="dots"></span>'
            f'<span class="v">{model["five_owned"]}<s>/ {model["five"]}</s></span></div>'
            f'<div class="kv"><span class="k">五星总数</span><span class="dots"></span>'
            f'<span class="v">{model["coll_five"]}<s>个</s></span></div>')
        grid_title = f'{model.get("title_year", str(model["year"]))} 记录'

    def _cell(g: dict) -> str:
        label = f'{g["pool_draws"]}抽' if g.get("pool_draws") else "未知"
        gone = '' if g.get("owned", True) else '<span class="gone">已变还</span>'
        return (f'<div class="cell"><img src="../assets/{g["face"]}">'
                f'<span class="cnt">×{g["count"]}</span>{gone}'
                f'<span class="got">{label}</span></div>')

    def _acell(g: dict) -> str:
        """全部记录：与年度记录同款 8 列格子（名字 + 头像 + 数量 + 获得日期）。"""
        got = g.get("got") or ""
        date = got if len(got) == 10 else ""
        gone = '' if g.get("owned", True) else '<span class="gone">已变还</span>'
        return (f'<div class="aw"><div class="ypname">{esc(g.get("name") or "")}</div>'
                f'<div class="ycell"><img src="../assets/{g["face"]}">'
                f'<span class="cnt">×{g["count"]}</span>'
                + (f'<span class="cd">{date}</span>' if date else "")
                + f'{gone}</div></div>')

    TAG = {"up": ("UP", "up"), "bag": ("福袋", "bag"), "off": ("歪", "off"),
           "self": ("自选", "self"), "pick": ("自选", "self"), "gift": ("赠送", "self"),
           "normal": ("常驻", "normal"), "unknown": ("未定", "unknown"),
           "known": ("确定", "normal")}
    _new_from = int(model.get("year_new_cno") or 0)     # 图鉴号 >= 它 = 今年新实装

    def _ycell(g: dict, show_date: bool = False) -> str:
        _tag, _cls = TAG.get(g.get("src", ""), TAG["unknown"])
        badge = f'<span class="tg {_cls}">{_tag}</span>'
        if g.get("unknown"):
            return (f'<div class="ycell unk">{badge}'
                    '<img src="../assets/cls_unknown.png"></div>')
        gone = '<span class="gone">已变还</span>' if not g.get("owned", True) else ""
        _yr = str(model.get("year") or "")
        new = (f'<span class="newtag">{_yr}</span>'
               if _new_from and int(g.get("cno") or 0) >= _new_from and _yr else "")
        cnt = f'<span class="cnt">×{g["count"]}</span>'          # 每只都标数量，×1 也显示
        date = (f'<span class="cd">{g.get("got", "")}</span>'
                if show_date and g.get("got") else "")
        return (f'<div class="ycell"><img src="../assets/{g["face"]}">'
                f'{badge}{cnt}{date}{new}{gone}</div>')

    def _short_name(name: str, cards: list | None = None, gid: int = 0,
                    kind: str = "") -> str:
        """优先用维护表（overrides/gacha_short.json）里的短名，其次按规则推导。"""
        from .poolname import short as _short

        up = ""
        if kind != KIND_SPECIAL:
            up = next((c.get("name") for c in (cards or [])
                       if c.get("src") == "up"), "")
            up = up or next((c.get("name") for c in (cards or [])
                             if not c.get("unknown")), "")
        return _short(name, up, gid or None)

    def _year_servant_stats_html(include_supplement: bool = True) -> str:
        """五星统计：按 UP / 常驻、福袋、赠送 / 自选分组，按来源池合框。

        单一的来源/卡池视图；保留每张卡的来源角标、UP 池抽数和未识别福袋注释。
        不再另渲染按从者合并的重复统计块。
        """
        year = str(model.get("year") or "")
        supp = []
        if isinstance(rb, dict):
            supp = [x for x in (rb.get("supplement") or [])
                    if isinstance(x, dict) and str(x.get("year") or "") == year]

        def _month_ts(month: str) -> int:
            try:
                return int(time.mktime((int(month[:4]), int(month[5:7]),
                                        1, 12, 0, 0, 0, 0, -1)))
            except (TypeError, ValueError, OverflowError):
                return 0

        def _cat(src: str) -> str:
            if src == "bag":
                return "bag"
            if src in ("gift", "pick", "self"):
                return "gift"
            return "up"

        groups: dict[str, dict[int, dict]] = {
            "up": {}, "bag": {}, "gift": {},
        }
        up_pools: dict[int, dict] = {}
        low_conf_limit = 0.5

        def add_known(sid: int, name: str, count: int, ts: int, src: str,
                      gid: int = 0, pool_draws: int = 0,
                      pool_name: str = "", pool_ts: int = 0,
                      conf: float = 1.0, est: bool = False) -> None:
            if not sid or count <= 0:
                return
            bucket = groups[_cat(src)]
            row = bucket.get(sid)
            if row is None:
                row = bucket[sid] = {
                    "svt_id": sid, "name": name or str(sid), "count": 0,
                    "first_ts": 0, "has_up": False, "has_off": False,
                    "has_normal": False, "has_unknown": False,
                    "low_est": bool(est) and float(conf) < low_conf_limit,
                    "source_pool_draws": {},
                }
            row["count"] += int(count)
            if ts and (not row["first_ts"] or ts < row["first_ts"]):
                row["first_ts"] = int(ts)
            if name and (not row["name"] or row["name"] == str(sid)):
                row["name"] = name
            if src in ("up", "off", "normal", "unknown", "known"):
                row["has_" + src] = True
            if gid and pool_draws > 0:
                row["source_pool_draws"][gid] = max(
                    int(row["source_pool_draws"].get(gid) or 0), int(pool_draws))
            if gid and _cat(src) == "up":
                pg = up_pools.get(gid)
                if pg is None:
                    pg = up_pools[gid] = {
                        "gid": gid, "name": pool_name or "",
                        "draws": int(pool_draws or 0), "ts": int(pool_ts or 0),
                        "cards": {},
                    }
                else:
                    if pool_draws:
                        pg["draws"] = max(int(pg.get("draws") or 0), int(pool_draws))
                    if pool_ts and (not pg.get("ts") or pool_ts < int(pg["ts"])):
                        pg["ts"] = int(pool_ts)
                    if pool_name and not pg.get("name"):
                        pg["name"] = pool_name
                card = pg["cards"].get(sid)
                if card is None:
                    card = pg["cards"][sid] = {
                        "svt_id": sid, "name": name or str(sid), "count": 0,
                        "first_ts": 0, "has_up": False, "has_off": False,
                        "has_normal": False, "has_unknown": False,
                        "has_known": False,
                        "low_est": bool(est) and float(conf) < low_conf_limit,
                    }
                card["count"] += int(count)
                if bool(est) and float(conf) < low_conf_limit:
                    card["low_est"] = True
                if ts and (not card["first_ts"] or ts < card["first_ts"]):
                    card["first_ts"] = int(ts)
                if name and (not card["name"] or card["name"] == str(sid)):
                    card["name"] = name
                if src in ("up", "off", "normal", "unknown", "known"):
                    card["has_" + src] = True

        unknown_pools: dict[tuple[str, int], dict] = {}

        def add_unknown_pool(name: str, count: int, gid: int = 0) -> None:
            if count <= 0:
                return
            key = (str(name or "福袋未识别"), int(gid or 0))
            row = unknown_pools.setdefault(key, {"name": str(name or "福袋未识别"),
                                                 "count": 0, "gid": int(gid or 0)})
            row["count"] += int(count)

        for e in model.get("year_pools") or []:
            for c in e.get("cards") or []:
                try:
                    sid = int(c.get("svt_id") or 0)
                except (TypeError, ValueError):
                    sid = 0
                count = max(1, int(c.get("count") or 1))
                ts = int(c.get("ts") or 0)
                src = str(c.get("src") or e.get("kind") or "unknown")
                if not sid:
                    if src == "bag" or str(e.get("kind") or "") == "福袋":
                        add_unknown_pool(str(e.get("name") or "福袋未识别"),
                                         count, int(e.get("gid") or 0))
                    continue
                add_known(sid, str(c.get("name") or ""), count, ts, src,
                          int(e.get("gid") or 0), int(e.get("draws") or 0),
                          str(e.get("name") or ""), int(e.get("ts") or 0),
                          conf=float(c.get("conf") if c.get("conf") is not None else 1.0),
                          est=bool(c.get("est")))
        for x in (supp if include_supplement else []):
            try:
                sid = int(x.get("svt_id") or 0)
            except (TypeError, ValueError):
                sid = 0
            count = max(1, int(x.get("count") or 1))
            ts = int(x.get("ts") or 0) or _month_ts(str(x.get("month") or ""))
            src = str(x.get("src") or "unknown")
            if not sid:
                # year_pools 有卡池信息时已在上面记录；仅侧车额外未具名时兜底。
                continue
            add_known(sid, str(x.get("name") or ""), count, ts, src)

        if not unknown_pools:
            for x in (supp if include_supplement else []):
                try:
                    sid = int(x.get("svt_id") or 0)
                except (TypeError, ValueError):
                    sid = 0
                if not sid:
                    add_unknown_pool(str(x.get("name") or "福袋未识别"),
                                     max(1, int(x.get("count") or 1)))

        inv: dict[int, int] = {}
        for r in up_rows or []:
            try:
                sid = int(r.get("svt_id") or 0)
                draws = int(r.get("draws") or 0)
            except (TypeError, ValueError):
                continue
            if sid and draws > 0:
                inv[sid] = max(inv.get(sid, 0), draws)

        def _src_rank(row: dict) -> int:
            """UP 优先、常驻最后；歪/未定/确定夹在中间（0 最高优先）。"""
            if row.get("has_up"):
                return 0
            if row.get("has_off"):
                return 1
            if row.get("has_unknown"):
                return 2
            if row.get("has_normal"):
                return 3
            if row.get("has_known"):
                return 4
            return 5

        def _est_prefix(row: dict) -> str:
            return "推定" if row.get("low_est") else ""

        def _card(row: dict, show_draws: bool, up_layout: bool = False) -> str:
            sid = int(row.get("svt_id") or 0)
            if up_layout:
                is_up = bool(row.get("has_up"))
                if is_up:
                    pdraws = inv.get(sid, 0)
                    if pdraws:
                        draw_text = f"{pdraws:,}抽"
                    else:
                        # 多 UP / 特殊 / 福袋等没有单 UP 投入行时，仍展示
                        # 该从者实际来源池的抽数，不能显示成“没有数据”。
                        pdraws = sum(int(v or 0) for v in
                                     (row.get("source_pool_draws") or {}).values())
                        draw_text = f"池{pdraws:,}抽" if pdraws else "—"
                else:
                    pdraws = sum(int(v or 0) for v in
                                 (row.get("source_pool_draws") or {}).values())
                    draw_text = f"池{pdraws:,}抽" if pdraws else "—"
                if is_up:
                    label, cls = "UP", "up"
                elif row.get("has_off"):
                    label, cls = "歪", "off"
                elif row.get("has_normal"):
                    label, cls = "常驻", "normal"
                elif history_model and row.get("has_unknown"):
                    label, cls = "未定", "normal"
                elif row.get("has_known"):
                    label, cls = "确定", "normal"
                else:
                    label, cls = "常驻", "normal"
                label = _est_prefix(row) + label if label in ("UP", "歪", "常驻", "未定", "确定") else label
                if row.get("low_est"):
                    cls += " low"
                return ('<div class="ysitem">'
                        f'<div class="ysimg"><img src="../assets/face_{sid}.png">'
                        f'<span class="yssrc {cls}">{label}</span>'
                        f'<span class="yscount ysctop">×{int(row.get("count") or 1)}</span>'
                        '</div>'
                        f'<div class="ysdraw">{draw_text}</div>'
                        '</div>')
            out = ('<div class="ysitem">'
                   f'<div class="ysimg"><img src="../assets/face_{sid}.png">'
                   f'<span class="yscount ysctop">×{int(row.get("count") or 1)}</span>')
            if show_draws:
                label = ""
                cls = ""
                if row.get("has_up"):
                    label = f"UP {draws:,}抽" if draws else "UP"
                    cls = "up"
                elif row.get("has_off"):
                    label, cls = "歪", "off"
                elif row.get("has_normal"):
                    label, cls = "常驻", "normal"
                elif row.get("has_unknown"):
                    label, cls = "未定", "unknown"
                if label:
                    label = _est_prefix(row) + label
                    if row.get("low_est"):
                        cls += " low"
                    out += f'<span class="yssrc {cls}">{label}</span>'
                if row.get("has_off") and row.get("has_up"):
                    out += '<span class="ysoff">歪</span>'
            return out + '</div></div>'

        def _pool_card(card: dict) -> str:
            sid = int(card.get("svt_id") or 0)
            if card.get("has_up"):
                label, cls = "UP", "up"
            elif card.get("has_off"):
                label, cls = "歪", "off"
            elif card.get("has_normal"):
                label, cls = "常驻", "normal"
            elif history_model and card.get("has_unknown"):
                label, cls = "未定", "normal"
            elif card.get("has_known"):
                label, cls = "确定", "normal"
            else:
                label, cls = "常驻", "normal"
            label = _est_prefix(card) + label
            if card.get("low_est"):
                cls += " low"
            return ('<div class="ysitem">'
                    f'<div class="ysimg"><img src="../assets/face_{sid}.png">'
                    f'<span class="yssrc {cls}">{label}</span>'
                    f'<span class="yscount ysctop">×{int(card.get("count") or 1)}</span>'
                    '</div></div>')

        def _up_pool_units() -> tuple[str, str]:
            units = []
            for pg in up_pools.values():
                cards = sorted(pg.get("cards", {}).values(),
                               key=lambda r: (_src_rank(r),
                                              -int(r.get("first_ts") or 0),
                                              str(r.get("name") or "")))
                if not cards:
                    continue
                units.append((_src_rank(cards[0]),
                              max(int(c.get("first_ts") or 0) for c in cards),
                              pg, cards))
            units.sort(key=lambda x: (x[0], -x[1], str(x[2].get("name") or "")))
            pool_html = []
            for _, _, pg, cards in units:
                draws = int(pg.get("draws") or 0)
                pname = _short_name(str(pg.get("name") or ""), None,
                                    int(pg.get("gid") or 0), "")
                pool_html.append(
                    '<div class="yspool">'
                    f'<div class="ypname">{esc(pname)}</div>'
                    '<div class="yspoolframe">'
                    + "".join(_pool_card(c) for c in cards) + '</div>'
                    f'<div class="yspooldraw">'
                    + (f'{draws:,}抽' if draws else '—')
                    + '</div></div>')
            pooled: dict[int, int] = {}
            for pg in up_pools.values():
                for sid, c in (pg.get("cards") or {}).items():
                    pooled[int(sid)] = pooled.get(int(sid), 0) + int(c.get("count") or 0)
            orphans = []
            for r in groups["up"].values():
                left = int(r.get("count") or 0) - pooled.get(int(r.get("svt_id") or 0), 0)
                if left <= 0:
                    continue
                rr = dict(r)
                rr["count"] = left
                orphans.append(rr)
            orphans.sort(key=lambda r: (_src_rank(r),
                                        -int(r.get("first_ts") or 0),
                                        str(r.get("name") or "")))
            orphan_html = "".join(
                _card(r, show_draws=True, up_layout=True) for r in orphans)
            return ("".join(pool_html), orphan_html)

        note_parts = []
        missing_total = 0
        if unknown_pools:
            miss_rows = []
            for row in sorted(unknown_pools.values(),
                              key=lambda r: (-int(r.get("count") or 1),
                                             str(r.get("name") or ""))):
                missing_total += int(row.get("count") or 0)
                miss_rows.append(
                    f'<div class="ysmiss">· {esc(str(row.get("name") or ""))}'
                    f' ×{int(row.get("count") or 1)}</div>')
            note_parts.append(
                f'<div class="ysnote"><b>未识别 {missing_total} 张福袋五星'
                '（无法确认从者）：</b>' + "".join(miss_rows) + '</div>')

        labels = [("up", "UP / 常驻"), ("bag", "福袋"), ("gift", "赠送 / 自选")]
        parts = []
        for cat, label in labels:
            rows = list(groups[cat].values())
            rows.sort(key=lambda r: (_src_rank(r),
                                     -int(r.get("first_ts") or 0),
                                     str(r.get("name") or "")))
            note = ""
            if cat == "bag" and note_parts:
                note = "".join(note_parts)
            if not rows and not note:
                continue
            total = sum(int(r.get("count") or 0) for r in rows)
            est = missing_total if cat == "bag" else 0
            count_html = f'{total:,} 骑'
            if est:
                count_html += f' + <span class="est">推定 {est:,} 骑</span>'
            if cat == "up":
                pool_html, orphan_html = _up_pool_units()
                body = (f'<div class="yspools">{pool_html}</div>' if pool_html else "")
                if orphan_html:
                    body += f'<div class="ysgrid">{orphan_html}</div>'
            else:
                cards = "".join(_card(r, show_draws=False,
                                     up_layout=False) for r in rows)
                body = f'<div class="ysgrid">{cards}</div>' if rows else ""
            parts.append(
                '<div class="ysgroup">'
                f'<div class="ysgh"><b>{label}</b><span>{count_html}</span></div>'
                + body + note
                + '</div>')
        return "".join(parts)

    def _ypool_inner(e: dict) -> str:
        """一个卡池 = 一个带标题的框：池名 + 每张卡（带 UP/歪 标记）+ 底部抽数。"""
        if e["kind"] in ("自选", "赠送") or any(
                c.get("src") in ("self", "gift", "pick") for c in e["cards"]):
            tail = e["kind"] if e["kind"] in ("自选", "赠送") else "赠送 / 自选"
        else:
            # 「福袋」已经标在每张卡左上角，框下只留抽数
            tail = f'{e["draws"]:,}<s>抽</s>'
        name = _short_name(e.get("name") or "", e.get("cards"),
                           e.get("gid") or 0, e.get("kind") or "")
        when = ""
        try:
            if e.get("ts"):
                when = datetime.fromtimestamp(int(e["ts"])).strftime("%m-%d")
        except (TypeError, ValueError, OSError):
            when = ""
        multi = len(e.get("cards") or []) > 1
        return (f'<div class="ypname">{name}</div>'
                f'<div class="ypbox">'
                + "".join(_ycell(g, show_date=multi) for g in e["cards"]) + '</div>'
                f'<div class="ypdraw">{tail}'
                + (f'<span class="ypwhen">{when}</span>' if when and not multi else "")
                + '</div>')

    _TAG_SPAN = {k: f'<span class="tg {c}">{t}</span>' for k, (t, c) in
                 {"up": ("UP", "up"), "bag": ("福袋", "bag"), "off": ("歪", "off"),
                  "self": ("自选", "self"), "pick": ("自选", "self"), "gift": ("赠送", "self"),
                  "normal": ("常驻", "normal"), "unknown": ("未定", "unknown")}.items()}
    # 一行最多 8 个「格子」（多黄组按人数占位），显式分行而不是依赖 flex-wrap：
    # pytakumi 对 flex-wrap 的处理是「把条目平均分配」，11 项会被排成 6+5、每格被拉宽
    def _rows_html(pools: list[dict], content_w: int = 984, gap: int = 8,
                   cell: int = 108, row_h: int = 188) -> str:
        """绝对定位排版：pytakumi 的 flex 会把同排条目均分铺满，宽度不受控。

        自己算坐标后每行高度固定，行数、格子大小都不受引擎影响。
        """
        # 先按 8 格一行做「带回填」的装箱：某个多黄组放不下时，
        # 从后面找一个能填进剩余格子的池补上，避免行尾出现大片空白
        rows: list[list[dict]] = []
        cur: list[dict] = []
        used = 0
        queue = list(pools)
        guard = 0
        while queue and guard < 10000:
            guard += 1
            e = queue.pop(0)
            span = max(len(e.get("cards") or []), 1)
            if used + span <= 8:
                cur.append(e)
                used += span
            else:
                filler = next(
                    (j for j, f in enumerate(queue)
                     if used + max(len(f.get("cards") or []), 1) <= 8), None)
                if filler is not None:
                    f = queue.pop(filler)
                    cur.append(f)
                    used += max(len(f.get("cards") or []), 1)
                    queue.insert(0, e)
                else:
                    rows.append(cur)
                    cur, used = [e], span
            if used >= 8:
                rows.append(cur)
                cur, used = [], 0
        if cur:
            rows.append(cur)

        items = []
        for row, row_items in enumerate(rows):
            x = 0
            for e in row_items:
                n = max(len(e.get("cards") or []), 1)
                w = n * cell + (n - 1) * 4 + 8
                items.append((e, x, row, w))
                x += w + gap
        row = len(rows) - 1
        total_h = (row + 1) * row_h
        parts = []
        for e, px, pr, w in items:
            parts.append(
                f'<div class="yp" style="position:absolute;left:{px}px;'
                f'top:{pr * row_h}px;width:{w}px">' + _ypool_inner(e) + '</div>')
        return (f'<div class="yps" style="position:relative;height:{total_h}px">'
                + "".join(parts) + '</div>')

    _pools_sorted = sorted(model.get("year_pools") or [],
                           key=lambda e: -int(e.get("ts") or 0))
    year_pools = _rows_html(_pools_sorted)
    st = model.get("year_stat") or {}
    year_sum = ""
    if st.get("total") and not history_model:
        def _b(keys: str, n: int) -> str:
            return f'{_TAG_SPAN.get(keys, "")} {n}'

        # 历史模型早期输出未写 rate；显示层从 up/off 同口径兜底，不能落到 0%。
        rate_val = st.get("rate")
        if rate_val is None:
            denom = int(st.get("up") or 0) + int(st.get("off") or 0)
            rate_val = (int(st.get("up") or 0) / denom * 100.0) if denom else 0.0
        else:
            rate_val = float(rate_val)
        year_sum = (
            '<div class="ysum"><span class="tot">总计</span>'
            f'<b>{st["total"]}</b> 骑'
            f'<span class="sep"></span>{_b("up", st.get("up", 0))}'
            f'<span class="sep"></span>{_b("off", st.get("off", 0))}'
            + (f'<span class="sep"></span>{_b("normal", st.get("normal", 0))}'
               if st.get("normal") else "")
            + (f'<span class="sep"></span>{_b("unknown", st.get("unknown", 0))}'
               if st.get("unknown") else "")
            + f'<span class="sep"></span>{_b("bag", st.get("bag_times", st.get("bag", 0)))}<s>次</s>'
            f'<span class="sep"></span>{_b("self", st.get("self", 0))}'
            f'<span class="sep"></span><span class="rate">'
            + ("UP 推定命中率 " if history_model else "UP 命中率 ")
            + f'{rate_val:.1f}%</span>'
            + '</div>')
    rebuild_unlocated_html = ""
    detail_status_html = ""
    source_html = _year_servants_html(model, esc)
    if is_year:
        # 五星统计：按从者展示（概率模型显示来源概率与期望）。
        cells = source_html
    elif model.get("year_pools"):
        cells = year_pools
    elif model.get("mode") == "all":
        cells = ('<div class="agrid">'
                 + "".join(_acell(g) for g in model["grid_year"]) + '</div>')
    else:
        cells = ('<div class="grid">'
                 + "".join(_cell(g) for g in model["grid_year"]) + '</div>')
    up_section = ""
    if is_year and up_rows:
        total = len(up_rows)
        shown = up_rows[:10]
        max_draws = max((int(r.get("draws") or 0) for r in shown), default=1) or 1
        sub = f"TOP 10 / 共 {total} 位" if total > 10 else f"共 {total} 位"
        total_draws = (int(year_summary.get("draws") or 0)
                       if isinstance(year_summary, dict) else 0)
        bits = []
        for rank, r in enumerate(shown, 1):
            draws = int(r.get("draws") or 0)
            pct = max(3, min(62, round(draws / max_draws * 62))) if max_draws else 0
            share = (draws / total_draws * 100) if total_draws else 0
            face = esc(str(r.get("face") or ""))
            output = r.get("output")
            count = output.get("count") if isinstance(output, dict) else None
            state = "known" if output is not None else str(r.get("obtain") or "uncertain")
            av_cls = "upav"
            badge = ""
            if state == "known":
                badge = (f'×{int(count)}' if count is not None else "已出")
            elif state == "no":
                av_cls += " miss"
                badge = "未出"
            else:
                badge = "未确认"
            pool_items = []
            for pool in r.get("pool_draws") or []:
                try:
                    pgid = int(pool.get("gid") or 0)
                    pdraws = int(pool.get("draws") or 0)
                except (TypeError, ValueError):
                    continue
                if pdraws <= 0:
                    continue
                pool_items.append((pgid, pdraws, pool))
            pool_bits = []
            for pgid, pdraws, pool in pool_items[:3]:
                pname = _short_name(str(pool.get("name") or ""), None, pgid, "")
                try:
                    pts = int(pool.get("ts") or 0)
                except (TypeError, ValueError):
                    pts = 0
                when = (datetime.fromtimestamp(pts).strftime("%m-%d")
                        if pts else "")
                pool_bits.append(
                    '<span class="uppool">'
                    + (f'<span class="up_date">{when}</span>' if when else "")
                    + f'<span class="up_pn">{esc(pname)}</span>'
                    f'<b>{pdraws:,}</b><s>抽</s></span>')
            rest = pool_items[3:]
            if rest:
                rest_draws = sum(x[1] for x in rest)
                pool_bits.append(
                    f'<span class="uppool more">…等{len(rest)}个卡池'
                    f'{rest_draws:,}抽</span>')
            pools_html = f'<div class="uppools">{"".join(pool_bits)}</div>' if pool_bits else ""
            bits.append(
                f'<div class="upr">'
                f'<div class="uprank">{rank}</div>'
                f'<div class="{av_cls}"><img src="../assets/{face}">'
                f'<span class="ucnt">{badge}</span></div>'
                f'<div class="upmain">'
                f'<div class="uphead"><div class="upname">{esc(str(r.get("name") or ""))}</div>'
                f'<div class="updraw"><b>{draws:,}</b><s>抽</s></div></div>'
                f'<div class="upline"><span class="upfill" style="width:{pct}%"></span>'
                f'<span class="uppct">占总抽 {share:.1f}%</span></div>'
                f'{pools_html}'
                f'</div></div>')
        up_section = (
            '<div class="sec-h"><div class="bar"></div><div class="t">年度 UP 投入</div>'
            f'<div class="line"></div><div class="n">{sub}</div></div>'
            f'<div class="ups">{"".join(bits)}</div>')
    pool_title = "历史卡池 TOP 10" if model.get("mode") == "all" else "近期卡池"
    pool_sub = "BY DRAWS" if model.get("mode") == "all" else "RECENT BANNERS"
    pool_rows = "".join(
        f'<div class="pb"><div class="ph">'
        f'<span class="tag {"c" if p["kind"] == "常驻" else ("f" if p["kind"] == "福袋" else "")}">{p["kind"]}</span>'
        f'<span class="pn">{esc(p["name"][:26])}</span>'
        f'<span class="pd">{p["draws"]:,} 抽</span>'
        + (f'<span class="stars">五星 {p["five"]} · 四星 {p["four"]}</span>' if p.get("records") else '')
        + f'<span class="pt">{p["time"]}</span></div>'
        + ('<div class="pf">' + "".join(
            f'<div class="fc"><img src="../assets/{f["face"]}"></div>' for f in p["faces"]) + '</div>'
           if p["faces"] else '')
        + '</div>'
        for p in model["pools"])
    rows = "".join(
        f'<div class="ev"><span class="t">{e["time"]}</span>'
        f'<span class="nm">{esc(e["name"])}</span>'
        f'<span class="pool">{esc(e["pool"][:18])}</span></div>'
        for e in model["events"])
    card_push_face, _card_push_url = player_identity.push_face(model)
    year_accuracy = None
    if is_year:
        try:
            if model.get("_accuracy") is not None:
                year_accuracy = float(model.get("_accuracy"))
        except Exception:
            year_accuracy = None
    grid_footer = ""
    if detail_status_html or year_sum:
        grid_footer = '<div class="yfoot">' + detail_status_html + year_sum + '</div>'
    prob_model_version = str(model.get("_probability_model_version") or "").strip()
    model_version_text = ""
    model_note_html = ""
    if historical:
        if prob_model_version:
            suffix = "（第一版）" if prob_model_version.lower() in ("v1", "1", "1.0") else ""
            model_version_text = f"概率模型 {esc(prob_model_version)}{suffix}"
        else:
            model_version_text = "概率模型"
        acc_clause = (f'右上「模型置信度 {year_accuracy * 100:.0f}%」为各从者最高来源概率按本年期望加权；'
                      if year_accuracy is not None else '')
        model_note_html = (
            '<div class="modelnote"><b>模型说明</b>：本卡使用'
            f'{model_version_text}，固定输入为当前五星库存、首次获得时间、卡池抽数与'
            '开放窗口；普通/限定池按 1% 五星基础率（UP 合计 0.8%、歪 0.2%；多 UP '
            '平分 UP 部分；福袋按当期名单）计算每名从者的候选来源/年度分布。'
            '持有数量是观测整数；按本年期望列出从者，来源显示各池/年度概率，'
            '低概率仍按低概率显示，不做阈值截断；从者行最多展示 50 名，其余以期望合计列在底部。年度总数是输出，不是输入；'
            '不使用年度重建/年度配额数据。顶部汇总为期望值；'
            + acc_clause
            + '不是单池中奖率，结果仅供参考。</div>')
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "NAME": player_identity.name_html(model["name"]),
        "NAME_SIZE": str(_name_size(model.get("name", ""))),
        "LV": str(model["lv"]),
        "START": esc(model.get("start", "")),
        "LOGIN": f"{model.get('login_days', 0):,}",
        "SEQ_LOGIN": f"{model.get('seq_days', 0):,}",
        "FRIEND": esc(str(model["friend_code"])),
        "DRAWS": f"{model['draws']:,}",
        "BAG": f"{model['bag_draws']:,}",
        "FIVE": str(model["five_owned"]),
        "FIVE_COLL": str(model["five"]),
        "FOUR": str(model["four"]),
        "AVG": summary_avg,
        "AVG_LINE": avg_line,
        "RATE_W": f"{min(100, max(4, model['ratio'] / 1.6 * 100)):.0f}",
        "RATE": summary_rate,
        "RATE_SUFFIX": rate_suffix,
        "HINT": ("概率重建：总抽数来自历史卡池累计，五星数量与来源为推定"
                 if history_model else
                 ("" if historical else
                  ("角色对应抽数为估算数据，不一定准确（取该角色 UP 卡池累计抽数）"
                   if model.get("mode") == "year"
                   else "全部五星按实装顺序倒序 · 抽数为该角色 UP 卡池累计抽数（估算）"))),
        "RATIO": f"{model['ratio']:.2f}",
        "STONE_DRAWS": f"{model['stone_draws']:,}",
        "BAG_TIMES": (f"≥{int(model['bag_times_min'])}"
                      if int(model.get("bag_times_min") or 0) > int(model["bag_times"])
                      else str(int(model["bag_times"]))),
        "BAG_FIVE": f"{model['bag_five']:.1f}",
        "COLL_FIVE": str(model['coll_five']),
        "FIVE_KIND": str(model["five"]),
        "TIER": summary_tier,
        "TIER_DESC": esc(model["tier_desc"]),
        "TIER_COLOR": model["tier_color"],
        "TIER_STYLE": summary_style,
        "SUMMARY_TITLE": summary_title,
        "SUMMARY_SUB": summary_sub,
        "SUMMARY_KV": summary_kv,
        "GRID_TITLE": grid_title,
        "GRID": ((cells + grid_footer + rebuild_unlocated_html)
                 if (cells or rebuild_unlocated_html or grid_footer)
                 else '<div class="empty">今年还没有五星记录</div>'),
        "GRID_N": str(len(model["grid_year"])),
        "GRID_ALL": str(model.get("year_all", 0)),
        "GRID_NOTE": (
            (("概率重建 · 模型置信度 "
              f'{year_accuracy * 100:.0f}%')
             if year_accuracy is not None else "概率重建")
            + (" · 按本年期望排序" if model.get("year_servants") is not None else "")
            if historical else
            (f'{len(model["grid_year"])} 骑（仅当前持有）'
             if model.get("mode") == "all"
             else (f'今年图鉴 {model.get("year_mine", 0)}/{model.get("year_all", 0)}'
                   + (f' · 估算准确率 {year_accuracy * 100:.0f}%'
                      if year_accuracy is not None else "")))),
        "MODEL_NOTE": model_note_html,
        "GRID_TOTAL": str(model["grid_total"]),
        "POOL_DRAWS": f"{model['pool_draws']:,}",
        "YEAR": str(model["year"]),
        "TITLE_YEAR": model.get("title_year", str(model["year"])),
        "EXP_NOTE": (
            (("概率重建结果"
              + (f" · {model_version_text}" if model_version_text else "")
              + " · 推断项仅供参考")
             + (f' · 2020前基线 {int(model.get("_baseline_total") or 0)} 骑'
                if int(model.get("_baseline_total") or 0) > 0 else ""))
            if historical else
            ("实验性功能，数据不一定准确"
             + (f' · 2020前基线 {int(model.get("_baseline_total") or 0)} 骑'
                if int(model.get("_baseline_total") or 0) > 0 else ""))
            if is_year else ""),
        "TODAY": _stamp(model)[0],
        "DATA_AT": _stamp(model)[1],
        "DATA_CLS": "warn" if _stamp(model)[2] else "",
        "GRID_CLASS": "compact" if model.get("mode") == "all" else "",
        "POOL_TITLE": pool_title,
        "POOL_SUB": pool_sub,
        "EVENTS": rows or '<div class="empty">还没有出金记录</div>',
        "PUSH_IMG": (f'<img src="../assets/{_html.escape(card_push_face)}">'
                     if card_push_face else '<div class="noimg"></div>'),
        "PUSH_NAME": esc((model.get("push") or {}).get("name") or "未设置"),
        "PUSH_LV": str(model["push"].get("lv", "")) if model.get("push") else "",
        "WARN": (f'⚠ 抽卡记录不完整（断档约 {int(model.get("_gap_days") or 0)} 天），'
                 "以下统计仅供参考。"
                 if model.get("_incomplete") else ""),
        "POOLS": pool_rows,
        "POOL_SECTION": (
            up_section if is_year else
            (f'<div class="sec-h"><div class="bar"></div><div class="t">{pool_title}</div>'
             f'<div class="line"></div><div class="n">{pool_sub}</div></div>{pool_rows}'
             if pool_rows else '')),
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"模板还有未填充占位符：{left[:3]}")
    return html


async def get_card_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available() or not model.get("grid"):
        return None
    # 全部记录卡（上百骑五星平铺）hd PNG 到 4~5MB，base64 有截断风险 → 同分辨率 WebP
    if quality == "hd" and model.get("mode") == "all" and len(model.get("grid_year") or []) >= 80:
        quality = "std"
    up_rows = ([] if model.get("_history_model")
               else (year_up_investment(model)
                     if str(model.get("mode") or "year") != "all" else []))
    html = card_html(model, up_rows=up_rows)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"acct_{key}.img"
    if path.is_file():
        return path.read_bytes()

    from ..card import fetch as card_fetch

    need = list(model["grid_year"]) + list(model["grid"]) + list(model["pools"])
    mapping = {g["face"]: g["face_url"] for g in model["grid_year"]}
    # 年记录里的卡（含读档自愈补进来的）可能不在 grid_year 里，漏了就会渲染成黑块
    for _e in model.get("year_pools") or []:
        for _c in _e.get("cards") or []:
            if _c.get("face") and _c.get("face_url"):
                mapping[_c["face"]] = _c["face_url"]
    for _c in model.get("year_servants") or []:
        try:
            _sid = int(_c.get("svt_id") or 0)
        except (TypeError, ValueError):
            _sid = 0
        _f = _c.get("face") or (f"face_{_sid}.png" if _sid else "")
        if _f and _sid:
            mapping.setdefault(_f,
                               f"https://static.atlasacademy.io/JP/Faces/f_{_sid}0.png")
    for p in model["pools"]:
        for f in p["faces"]:
            mapping[f["face"]] = f["face_url"]
    for r in up_rows:
        if r.get("face"):
            mapping[r["face"]] = r.get("face_url", "")
    if model.get("push"):
        mapping[model["push"]["face"]] = model["push"]["face_url"]
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 4)
    # 「未定位」占位用的未知职阶图标是本地素材，要显式喂给渲染器
    local_q = PKG / "assets" / "cls_unknown.png"
    if local_q.is_file():
        images["../assets/cls_unknown.png"] = local_q.read_bytes()
    try:
        png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                      extra_images=images, bleed=40, margin=8)
    except Exception:
        # 超长图片等渲染失败时退回文字，不能让命令完全无响应。
        return None
    try:
        path.write_bytes(png)
        for stale in d.glob("acct_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

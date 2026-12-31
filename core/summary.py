# -*- coding: utf-8 -*-
"""年终总结：把年度模型压成「2026 年度档案」V6 单张长图所需的数据。

保留与「fgo抽卡记录」「fgo抽卡时间轴」一致的抽卡口径：
  * 五星 = ``grid_year``（本年度获得的五星，含重复；常驻/剧情池不计）
  * 抽数 = ``monthly_draws`` 里属于本年度 12 个月的合计
  * 出货率 = (五星 − 福袋五星 − 自选/赠送) ÷ (抽数 − 福袋抽数 + 福袋次数)
    （Chaldea 口径：福袋按 1 次召唤计，不按 11 抽）

2026 V6 展示改版（详见 docs/modules/summary.md §5.5、docs/DATA-RULES.md §2.7）：
  * 旅程年份：2016 开服为第 1 年；全勤登录天数只在本年度全勤时显示，非全勤隐藏
  * 开服至今登录占比：累计登录 ÷ 区服开服至快照日的天数（含首尾日）
  * 年度从者：从今年获得的五星里选（可手动指定）；带全身立绘与投入统计
  * 战历：model["battles"] 里同步落盘的冠位戴冠战 9 职阶 + 终章击退战 8 职阶
  * AP ↔ 金苹果：ceil(合计 AP ÷ 当前 AP 上限)，仅为等效参考
  * XP 画像：按年度非福袋/非常驻池的 5★ UP 投入归因到玩家类型；带半身像
  * 多复刻池 5★ 归属：model["pool_five"] / 兜底拆分，避免把复刻池五星全算到首次池
"""
from __future__ import annotations

import json
import math
import random
from collections import Counter
from datetime import date, datetime

from .art_names import art_cache_name
from .rating import rating as _rating, style as _rating_style
from . import game_year, player_identity

# 年度从者综合评分（各项在候选间 min-max 归一化后加权，合计 1.0）：
# 今年获得 20% + 羁绊 20% + 中意 15% + 是否本年度新实装 10% = 固定 65%；
# 卡池出货率不被动，按该从者宝具等级取 5宝 20% / 3-4宝 10% / 1-2宝 5%；
# 等级 + 出货率共享 35%（即原等级 20% / 30% / 35% 各拿出 5% 给实装项）：
# 等级 = 35% − 出货率（5宝 15% / 3-4宝 25% / 1-2宝 30%）。
# 实装项是直接 1/0 指示（是就加满 10%，不做候选间归一化）。
ANNUAL_WEIGHTS = {"obtain": 0.20, "bond": 0.20, "favorite": 0.15, "new_year": 0.10}
ANNUAL_LV_RATE_SHARE = 0.35
ANNUAL_RATE_WEIGHTS = ((5, 0.20), (3, 0.10), (1, 0.05))
# 卡池出货率评分先向 1% 基准收缩（30 抽先验），避免小样本运气主导。
ANNUAL_RATE_PRIOR_DRAWS = 30
ANNUAL_RATE_PRIOR_PCT = 1.0

# 年终总结开放日：默认 12-27 ~ 次年 1-15。
# 2026 年按维护者安排提前到 12-24 开放用于实机验证（仅该年，其他年份仍 12-27）。
OPEN_MONTH = 12
OPEN_DAY = 27
EARLY_OPEN_DAY = {2026: 24}
CLOSE_MONTH = 1
CLOSE_DAY = 15

FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"

# 国服开服年份；「陪伴第几年」按开服为第 1 年（2026 = 第 11 年）
FGO_START_YEAR = 2016
# 区服开服日（用于日食环的「开服至今登录占比」分母）：iOS 首开 2016-09-29，
# Android / 渠道 2016-10-13；区服未知按 iOS 首开保守计算。
FGO_OPEN_DATES = {
    "ios": date(2016, 9, 29),
    "android": date(2016, 10, 13),
}
FGO_OPEN_DEFAULT = FGO_OPEN_DATES["ios"]
# 年度从者全身立绘无模型时兜底（b@1）与半身像（NarrowFigure）；与 grand_view 共用缓存名
FULL_ART_URL = "https://static.atlasacademy.io/JP/CharaGraph/{0}/{0}b@1.png"
NARROW_ART_URL = "https://static.atlasacademy.io/JP/NarrowFigure/{0}/{0}@0.png"

# 玩家类型 XP 画像的职阶中文
XP_CLASS_CN = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗匿者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "alterego": "他人格",
    "avenger": "复仇者", "mooncancer": "月之癌", "foreigner": "降临者",
    "pretender": "伪装者", "beast": "兽",
}
# 卡片/文字展示用的职阶英文名（英文金字）；`class_cn` 仍保留给旧口径/兼容
XP_CLASS_EN = {
    "saber": "Saber", "archer": "Archer", "lancer": "Lancer", "rider": "Rider",
    "caster": "Caster", "assassin": "Assassin", "berserker": "Berserker",
    "shielder": "Shielder", "ruler": "Ruler", "avenger": "Avenger",
    "alterego": "Alter Ego", "mooncancer": "MoonCancer",
    "foreigner": "Foreigner", "pretender": "Pretender", "beast": "Beast",
    "extra1": "Extra I", "extra2": "Extra II",
}

# 强度/人权参考名单（仅作趣味 XP 画像，不代表官方强度榜；可按版本人工维护）
XP_STRONG_IDS = frozenset({
    504500, 704700, 604200, 2800100, 500800, 503900, 901400,
    2501100, 704000, 2801100, 205400, 1001600, 4000100, 605100,
    705100, 2801000, 2501400, 305700, 2301100, 105600,
})


def open_day(year: int | None = None) -> int:
    """某年的开放日：2026 实机验证提前到 24 日，其他年份默认 27 日。"""
    try:
        y = int(year if year is not None else datetime.now().year)
    except (TypeError, ValueError):
        y = 0
    return int(EARLY_OPEN_DAY.get(y, OPEN_DAY))


def window_year(now: datetime | None = None) -> int:
    """年终总结开放窗口：默认 12-27 ~ 次年 1-15（2026 为 12-24 起）；未开放返回 0。"""
    now = now or datetime.now()
    if now.month == OPEN_MONTH and now.day >= open_day(now.year):
        return now.year
    if now.month == CLOSE_MONTH and now.day <= CLOSE_DAY:
        return now.year - 1
    return 0


def release_notice(now: datetime | None = None) -> str:
    """开放前 / 窗口外的统一提示；按当年开放日说明。"""
    now = now or datetime.now()
    day = open_day(now.year)
    if now.month == OPEN_MONTH and now.day < day:
        return (f"年终总结预计 12 月 {day} 日开放。\n"
                "开放后发 fgo年终总结 即可查看今年。\n"
                "期间可以先看：fgo抽卡记录 / fgo时间轴。")
    return f"年终总结在 12 月 {OPEN_DAY} 日 ~ 次年 {CLOSE_MONTH} 月 {CLOSE_DAY} 日开放。"


def no_data_text(year: int) -> str:
    """年终总结无可用数据时的提示；只说明年份，不带额外说明或引导。"""
    return f"没有 {int(year)} 年的抽卡数据"


def restore_model(model: dict, meta: dict, year: int) -> dict:
    """用当前快照 + 已存 meta 重建上一游戏年度模型（新用户跨年后兜底）。

    只用于窗口内且缺少 ``prev_model`` 的情况。当前快照能提供身份、收藏与
    抽数，``meta`` 能提供已合并的持有/图鉴原始字段和最近逐抽；但
    ``meta.quest_clear`` 只保留前 20 条，无法还原完整战历，因此重建结果
    不伪造战历（留空，由下次 ``fgo刷新`` 补全）。缺原始快照时返回空 dict。
    """
    profile = model or {}
    meta = meta or {}
    try:
        target = int(year)
    except (TypeError, ValueError):
        return {}
    if not profile or target <= 0:
        return {}
    sync = meta.get("sync") or {}
    coll_raw = meta.get("coll_raw") or {}
    usv_raw = meta.get("usv_raw") or {}
    if not isinstance(coll_raw, dict) or not isinstance(usv_raw, dict):
        return {}
    if not coll_raw and not usv_raw:
        return {}

    coll = []
    for key, row in coll_raw.items():
        if not isinstance(row, dict):
            continue
        try:
            sid = int(key)
        except (TypeError, ValueError):
            continue
        coll.append({"svtId": sid, **row})
    usv = []
    for key, row in usv_raw.items():
        if not isinstance(row, dict):
            continue
        try:
            sid = int(key)
        except (TypeError, ValueError):
            continue
        usv.append({
            "svtId": sid,
            "createdAt": int(row.get("createdAt") or 0),
            "treasureDeviceLv1": int(row.get("np_max") or row.get("treasureDeviceLv1") or 1),
        })
    gacha = []
    for key, n in (sync.get("nums") or {}).items():
        try:
            gacha.append({"gachaId": int(key), "num": int(n or 0)})
        except (TypeError, ValueError):
            continue

    hist: dict[str, list[dict]] = {}
    for key, rows in (sync.get("hist") or {}).items():
        converted = []
        for row in rows or []:
            if isinstance(row, dict):
                g = row.get("giftType")
                o = row.get("objectId")
                t = row.get("createdAt")
            elif isinstance(row, (list, tuple)) and len(row) >= 3:
                g, o, t = row[0], row[1], row[2]
            else:
                continue
            try:
                converted.append({"giftType": int(g or 0), "objectId": int(o or 0),
                                  "createdAt": int(t or 0)})
            except (TypeError, ValueError):
                continue
        if converted:
            hist[str(key)] = converted

    base = profile.get("base") or {}
    push = profile.get("push") or {}
    start = str(profile.get("start") or "")
    try:
        start_ts = int(datetime.strptime(start[:10], "%Y-%m-%d").timestamp()) if start else 0
    except (TypeError, ValueError, OverflowError, OSError):
        start_ts = 0
    uid = str(profile.get("friend_code") or profile.get("uid") or "")
    ug = {
        "name": profile.get("name") or "",
        "lv": profile.get("lv") or 0,
        "userId": uid,
        "friendCode": uid,
        "createdAt": start_ts,
        "genderType": profile.get("gender") or "",
        "actMax": int(base.get("act") or 0),
        "pushUserSvtId": int(push.get("svt_id") or 0),
        "favoriteUserSvtId": int(push.get("svt_id") or 0),
        "stone": int(base.get("stone") or 0),
        "freeStone": int(base.get("free_stone") or 0),
        "chargeStone": int(base.get("charge_stone") or 0),
        "qp": int(base.get("qp") or 0),
        "friendKeepBase": int(base.get("friend_head") or 0),
        "svtKeepBase": int(base.get("svt_head") or 0),
        "mana": int(base.get("mana") or 0),
        "rarePri": int(base.get("rare_pri") or 0),
    }
    rep = {
        "userGame": [ug],
        "userLogin": [{"totalLoginCount": int(profile.get("login_days") or 0),
                       "seqLoginCount": int(profile.get("seq_days") or 0)}],
        "userSvtCollection": coll,
        "userSvt": usv,
        "userGacha": gacha,
        "userQuest": [],                 # 战历不留半截数据，见 docstring
    }
    from .account_card import card_model, reconcile

    restored = card_model(rep, hist, "year",
                          snapshots=(meta.get("snapshots") or {}), year=target)
    if not restored or int(restored.get("year") or 0) != target:
        return {}
    restored = reconcile(restored)
    restored["battles"] = {}
    saved = int(profile.get("_saved_at") or 0)
    if saved:
        restored["_saved_at"] = saved
    return restored


def _month_key(ts: int) -> str:
    """时间戳 → 统计月份键；按游戏年度归月（新年池开池后归次年 01 月）。"""
    return game_year.month_key(ts)


def attribute_pool_fives(grid_year: list[dict], year_pool_draws: list[dict],
                        featured_map: dict[int, list[int]],
                        observed: dict[int, dict[int, int]] | None = None,
                        available_map: dict[int, list[int]] | None = None) -> dict[int, int]:
    """把年度五星拆到实际抽过的卡池，返回 {gid: five_count}。

    精确证据：``observed`` = {svt_id: {gid: 本次年度逐抽里数到的五星数}}。
    60 天外的重复副本快照不保留逐只时间：先扣掉 observed，剩余副本按
    「首次获得池保底 1、其它本年有抽数的 UP 池各保底 1、剩余归首次池」拆分。
    只用于年度卡的卡池展示，不改 ``grid_year`` 的总数和首次获得时间。
    """
    pools = {}
    for p in year_pool_draws or []:
        try:
            gid = int(p.get("gid") or 0)
            draws = int(p.get("draws") or 0)
        except (TypeError, ValueError):
            continue
        if gid and draws > 0:
            pools[gid] = p
    if not pools:
        return {}
    out: Counter = Counter()
    obs: dict[int, dict[int, int]] = {}
    for sid, per in (observed or {}).items():
        try:
            sid_i = int(sid)
        except (TypeError, ValueError):
            continue
        for gid, n in (per or {}).items():
            try:
                gid_i, n_i = int(gid), int(n)
            except (TypeError, ValueError):
                continue
            if gid_i in pools and n_i > 0:
                obs.setdefault(sid_i, {})[gid_i] = n_i
                out[gid_i] += n_i

    by_sid: dict[int, list[dict]] = {}
    for g in grid_year or []:
        try:
            sid = int(g.get("svt_id") or 0)
            count = int(g.get("count") or 1)
        except (TypeError, ValueError):
            continue
        if sid and count > 0:
            by_sid.setdefault(sid, []).append({"count": count, "pool_id": int(g.get("pool_id") or 0),
                                               "ts": int(g.get("ts") or 0)})

    for sid, gs in by_sid.items():
        total = sum(x["count"] for x in gs)
        first = min(gs, key=lambda x: (x["ts"] or 10 ** 18, x["pool_id"]))
        first_pool = int(first["pool_id"])
        observed_total = sum(obs.get(sid, {}).values())
        remaining = max(total - observed_total, 0)
        if remaining <= 0:
            continue
        cands: list[int] = []
        for gid, p in pools.items():
            feats = {int(x) for x in (featured_map or {}).get(gid) or ()}
            avail = {int(x) for x in (available_map or {}).get(gid) or ()}
            kind = str(p.get("kind") or "")
            if kind == "福袋":
                continue
            if sid in feats or sid in avail:
                cands.append(gid)
        if first_pool in pools and first_pool not in cands:
            cands.insert(0, first_pool)
        if not cands:
            if first_pool in pools:
                out[first_pool] += remaining
            continue
        cands.sort(key=lambda gid: (int(pools[gid].get("ts") or 0), gid))
        if first_pool in cands:
            cands.remove(first_pool)
            cands.insert(0, first_pool)
        # 没有逐抽证据的候选池：先给首次池，再给其它 UP 池，各 1 只
        need = [gid for gid in cands if obs.get(sid, {}).get(gid, 0) == 0]
        need.sort(key=lambda gid: (0 if gid == first_pool else 1,
                                   int(pools[gid].get("ts") or 0), gid))
        for gid in need:
            if remaining <= 0:
                break
            out[gid] += 1
            remaining -= 1
        if remaining > 0:
            target = first_pool if first_pool in pools else cands[0]
            out[target] += remaining
    return {gid: int(n) for gid, n in out.items() if n > 0}


def _pool_five_map(model: dict, pool_ids: list[int]) -> dict[int, int]:
    """卡池展示用五星数：优先 model.pool_five，旧模型按同一规则现场兜底。"""
    raw = model.get("pool_five")
    if isinstance(raw, dict) and raw:
        out = {}
        for k, v in raw.items():
            try:
                out[int(k)] = int(v or 0)
            except (TypeError, ValueError):
                continue
        if out:
            return out
    gids = [int(g) for g in pool_ids if int(g or 0)]
    feat, avail = _load_pool_lists(gids)
    return attribute_pool_fives(model.get("grid_year") or [],
                                model.get("year_pool_draws") or [],
                                feat, None, avail)


def _pool_rows(model: dict) -> list[dict]:
    """合并同名卡池（复刻会拆成多个 gachaId），算出每个池的抽数与五星数。"""
    pool_ids = [int(p.get("gid") or 0) for p in (model.get("year_pool_draws") or [])
                if isinstance(p, dict)]
    five_by_gid = _pool_five_map(model, pool_ids)

    merged: dict[str, dict] = {}
    for p in model.get("year_pool_draws") or []:
        name = str(p.get("name") or "")
        ent = merged.get(name)
        if ent is None:
            ent = merged[name] = {
                "name": name, "kind": p.get("kind") or "限定",
                "draws": 0, "five": 0, "gids": set(),
            }
        ent["draws"] += int(p.get("draws") or 0)
        ent["five"] += five_by_gid.get(int(p.get("gid") or 0), 0)
        ent["gids"].add(int(p.get("gid") or 0))
    out = []
    for ent in merged.values():
        ent["gids"] = sorted(int(g) for g in ent.get("gids", set()) if int(g or 0))
        if ent["draws"] <= 0:
            continue
        ent["rate"] = ent["five"] / ent["draws"] * 100
        out.append(ent)
    out.sort(key=lambda e: -e["draws"])
    return out


# ---------------- 旅程：年份 + 全勤 ----------------

def _calendar_days(year: int) -> int:
    return (datetime(year + 1, 1, 1) - datetime(year, 1, 1)).days


def build_attendance(model: dict, year: int, saved_at: int | None = None) -> dict:
    """全勤登录天数；只在全勤时返回 ``{"full": True, "days": N}``，否则 ``{}``。

    全勤 = ``seqLoginCount >= 当年 1 月 1 日 ~ 数据日期（超过年末按 12-31 截断）的日历天数``。
    无快照时间（旧档）不显示，不拿当前日期猜。
    """
    try:
        ts = int(saved_at if saved_at is not None else model.get("_saved_at") or 0)
        seq = int(model.get("seq_days") or 0)
        yr = int(year)
    except (TypeError, ValueError):
        return {}
    if ts <= 0 or seq <= 0 or yr < FGO_START_YEAR:
        return {}
    try:
        start = datetime(yr, 1, 1)
        end = datetime(yr + 1, 1, 1)
        saved = datetime.fromtimestamp(ts)
    except (OverflowError, OSError, ValueError):
        return {}
    if saved < start:
        return {}
    if saved >= end:
        elapsed = _calendar_days(yr)
    else:
        elapsed = (saved.date() - start.date()).days + 1
    if elapsed <= 0 or seq < elapsed:
        return {}
    return {"full": True, "days": elapsed, "seq_days": seq}


def open_date_for(region: str = "") -> date:
    """账号所在区服的开服日：iOS 2016-09-29；Android/渠道 2016-10-13；未知按 iOS。"""
    text = str(region or "").strip().lower()
    if text in ("苹果", "ios", "apple", "iphone"):
        return FGO_OPEN_DATES["ios"]
    if text in ("安卓", "android", "渠道", "uo"):
        return FGO_OPEN_DATES["android"]
    return FGO_OPEN_DEFAULT


def _start_date(model: dict) -> date | None:
    """快照里的玩家启程日（model["start"]，YYYY-MM-DD）；解析失败返回 None。"""
    raw = str(model.get("start") or "").strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _today_date(today: date | None = None) -> date:
    if isinstance(today, datetime):
        return today.date()
    if isinstance(today, date):
        return today
    return date.today()


def build_login_share(model: dict, saved_at: int | None = None,
                      region: str = "", today: date | None = None) -> dict:
    """玩家启程至今的签到占比：累计登录 ÷ 启程日到当前日期（含首尾日）。

    分母按渲染时当前日期动态计算；无 saved_at / 无登录天数时返回 {}，不猜。
    """
    try:
        ts = int(saved_at if saved_at is not None else model.get("_saved_at") or 0)
        login = int(model.get("login_days") or 0)
    except (TypeError, ValueError):
        return {}
    if ts <= 0 or login <= 0:
        return {}
    start = _start_date(model) or open_date_for(region)
    current = _today_date(today)
    full_days = (current - start).days + 1
    if full_days <= 0:
        return {}
    pct = round(max(0.0, min(100.0, login / full_days * 100)), 1)
    text = f"{pct:.1f}%"
    if text.endswith(".0%"):
        text = text[:-3] + "%"
    return {
        "start_date": start.isoformat(),
        "full_days": full_days,
        "login_days": login,
        "pct": pct,
        "pct_text": text,
    }


# ---------------- XP 画像（仅 5★ UP 投入；4★ 缺口明确标注） ----------------

def _split_traits(raw: object) -> set[str]:
    text = str(raw or "")
    return {x.strip() for x in text.replace("，", "、").replace("/", "、").split("、") if x.strip()}


def _load_featured(gids: list[int]) -> dict[int, list[int]]:
    if not gids:
        return {}
    try:
        from .db import _conn

        con = _conn()
        try:
            marks = ",".join("?" * len(gids))
            rows = con.execute(
                "SELECT id, featured FROM gacha_names WHERE id IN (%s)" % marks,
                tuple(gids)).fetchall()
        finally:
            con.close()
    except Exception:
        return {}
    out: dict[int, list[int]] = {}
    for r in rows:
        try:
            gid = int(r[0])
            raw = json.loads(r[1] or "[]")
            out[gid] = [int(x) for x in raw if str(x).lstrip("-").isdigit()]
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
    return out


def _load_pool_lists(gids: list[int]) -> tuple[dict[int, list[int]], dict[int, list[int]]]:
    """gachaId → (featured, available) 的整数列表；读 DB + 人工 UP 补录。"""
    if not gids:
        return {}, {}
    try:
        from .db import _conn

        con = _conn()
        try:
            marks = ",".join("?" * len(gids))
            rows = con.execute(
                "SELECT id, featured, available FROM gacha_names WHERE id IN (%s)" % marks,
                tuple(gids)).fetchall()
        finally:
            con.close()
    except Exception:
        return {}, {}
    feat: dict[int, list[int]] = {}
    avail: dict[int, list[int]] = {}
    for r in rows:
        try:
            gid = int(r[0])
            feat[gid] = [int(x) for x in json.loads(r[1] or "[]") if str(x).lstrip("-").isdigit()]
            avail[gid] = [int(x) for x in json.loads(r[2] or "[]") if str(x).lstrip("-").isdigit()]
        except (TypeError, ValueError, json.JSONDecodeError, IndexError):
            continue
    try:
        from .gacha_featured import load as _load_featured_overrides

        for gid, sids in _load_featured_overrides().items():
            if int(gid) in (set(feat) | set(avail)):
                feat[int(gid)] = [int(x) for x in sids]
    except Exception:
        pass
    return feat, avail


def _load_svt_info(sids: list[int]) -> dict[int, dict]:
    if not sids:
        return {}
    try:
        from .db import _conn

        con = _conn()
        try:
            marks = ",".join("?" * len(sids))
            rows = con.execute(
                "SELECT id, name_cn AS name, rarity, servant_class, traits, gacha, cn_released, gender"
                " FROM servant_entities WHERE id IN (%s)" % marks, tuple(sids)).fetchall()
        finally:
            con.close()
    except Exception:
        return {}
    out = {}
    for r in rows:
        try:
            sid = int(r[0])
        except (TypeError, ValueError):
            continue
        out[sid] = {
            "name": str(r[1] or ""), "rarity": int(r[2] or 0),
            "servant_class": str(r[3] or ""), "traits": str(r[4] or ""),
            "gacha": str(r[5] or ""), "cn_released": int(r[6] or 0),
            "gender": str(r[7] or ""),
        }
    return out


def _xp_pool_list(model: dict) -> list[tuple[int, int]]:
    """年度非福袋/非常驻池的 (gid, draws)；老档缺 gid 时跳过。"""
    out: list[tuple[int, int]] = []
    seen: set[int] = set()
    src = model.get("year_pool_draws") or []
    if not src:
        src = model.get("year_pools") or []
    for p in src:
        if not isinstance(p, dict):
            continue
        if str(p.get("kind") or "") in ("福袋", "常驻"):
            continue
        try:
            gid = int(p.get("gid") or 0)
            draws = int(p.get("draws") or 0)
        except (TypeError, ValueError):
            continue
        if not gid or draws <= 0 or gid in seen:
            continue
        seen.add(gid)
        out.append((gid, draws))
    return out


XP_NONHUMAN_TRAITS = {"神性", "魔性", "龙", "妖精", "魔兽型从者", "猛兽"}


def _xp_personas(invest: dict[int, int], svt_info: dict[int, dict],
                 strong_ids: set[int]) -> tuple[list[tuple[str, float]], dict[int, list[str]]]:
    """按 5★ UP 抽数权重判断玩家类型（强度/性别/特性/兽/专一 等）。"""
    total = sum(invest.values()) or 1
    female = adult_female = child_female = male = beast = strong = 0
    royal = divine = dragon = fairy = nonhuman = 0
    for sid, w in invest.items():
        info = svt_info.get(sid) or {}
        gender = str(info.get("gender") or "").strip()
        traits = _split_traits(info.get("traits"))
        cls = str(info.get("servant_class") or "").strip().lower()
        is_female = gender in ("女性", "女", "female", "f")
        is_male = gender in ("男性", "男", "male", "m")
        child = "孩童从者" in traits
        if is_female:
            female += w
            if child:
                child_female += w
            else:
                adult_female += w
        elif is_male:
            male += w
        is_beast = cls.startswith("beast") or bool(traits & {"兽", "兽科从者", "魔兽型从者", "猛兽"})
        if is_beast:
            beast += w
        if "王" in traits:
            royal += w
        if "神性" in traits:
            divine += w
        if "龙" in traits:
            dragon += w
        if "妖精" in traits:
            fairy += w
        if is_beast or bool(traits & XP_NONHUMAN_TRAITS):
            nonhuman += w
        if sid in strong_ids:
            strong += w
    scores: list[tuple[str, float]] = []
    def add(label: str, value: int, threshold: float) -> None:
        share = value / total
        if share >= threshold:
            scores.append((label, share))
    add("强度党", strong, 0.30)
    add("熟女党", adult_female, 0.40)
    add("萝莉控", child_female, 0.25)
    add("帅哥控", male, 0.40)
    if female / total >= 0.50 and adult_female / total < 0.40 and child_female / total < 0.25:
        scores.append(("美少女党", female / total))
    add("兽控", beast, 0.30)
    add("王厨", royal, 0.30)
    add("神性控", divine, 0.30)
    add("龙控", dragon, 0.30)
    add("妖精控", fairy, 0.30)
    add("人外控", nonhuman, 0.40)
    if male / total >= 0.30 and female / total >= 0.30:
        scores.append(("全都要", min(male, female) / total))
    if invest:
        top_share = max(invest.values()) / total
        if top_share >= 0.50:
            scores.append(("专一党", top_share))
    scores.sort(key=lambda x: (-x[1], x[0]))
    if not scores:
        scores.append(("随缘党", 1.0))
    # 每个 TOP 从者自己的小标签：只作投入列表里的味道，不是主画像
    per: dict[int, list[str]] = {}
    for sid in invest:
        info = svt_info.get(sid) or {}
        gender = str(info.get("gender") or "").strip()
        traits = _split_traits(info.get("traits"))
        cls = str(info.get("servant_class") or "").strip().lower()
        tags: list[str] = []
        if sid in strong_ids:
            tags.append("强度向")
        if gender in ("女性", "女", "female", "f"):
            tags.append("萝莉" if "孩童从者" in traits else "熟女")
        elif gender in ("男性", "男", "male", "m"):
            tags.append("帅哥")
        if cls.startswith("beast") or (traits & {"兽", "兽科从者", "魔兽型从者", "猛兽"}):
            tags.append("兽系")
        per[sid] = tags
    return scores, per


def _xp_verdict(labels: list[str]) -> str:
    has = set(labels)
    if "强度党" in has and "熟女党" in has:
        return "又要强度，又要成熟大姐姐。石头交得很果断，钱包走得很安详。"
    if "强度党" in has and "萝莉控" in has:
        return "又要强度，又要萝莉。石头在两种心跳之间被按光了。"
    if "强度党" in has and "帅哥控" in has:
        return "强度与男模双修，抽卡像在给队伍和审美同时交作业。"
    if "强度党" in has and "专一党" in has:
        return "既看强度又只认一个，石头流向异常集中。"
    if "熟女党" in has and "专一党" in has:
        return "成熟大姐姐加专一，钱包只对一个人打开。"
    if "萝莉控" in has:
        return "萝莉一出手，石头就不归你管了。"
    if "熟女党" in has:
        return "今年你的石头，基本都交给了成熟大姐姐。审美稳定，目标明确。"
    if "强度党" in has:
        return "抽卡先看强度，感情可以之后慢慢培养。"
    if "帅哥控" in has:
        return "今年你的迦勒底，男模含量明显偏高。"
    if "王厨" in has and "神性控" in has:
        return "王与神都在你的卡池里，石头只能依次献上。"
    if "王厨" in has:
        return "王旗一面，石头千军。你的迦勒底很讲血统。"
    if "龙控" in has:
        return "今年你的石头，有一大半拿去喂龙了。"
    if "妖精控" in has:
        return "被妖精拐走的石头，不叫损失，叫自愿。"
    if "神性控" in has:
        return "今年你的收卡方向很有神性，抽卡像在办祭祀。"
    if "兽控" in has:
        return "人类的 XP 已经跟不上你了。"
    if "人外控" in has:
        return "人类的 XP 已经不够用了，今年是异种族交流年。"
    if "全都要" in has:
        return "男女通吃，XP 没有边界，石头也没有。"
    if "专一党" in has:
        return "今年你的石头几乎都往同一个方向流，专一得可怕。"
    if "美少女党" in has:
        return "今年你的卡池几乎被美少女包围，审美非常稳定。"
    return "今年你的石头散得比较均匀，口味很难被一句话概括。"


def build_xp(model: dict, *, featured_map: dict | None = None,
             svt_info: dict | None = None,
             strong_ids: set[int] | None = None) -> dict:
    """按年度 5★ UP 投入 + 中意从者权重做玩家类型 XP 画像；可注入地图供测试。"""
    model = model or {}
    pools = _xp_pool_list(model)
    push = model.get("push") or {}
    try:
        fav_sid = int(push.get("svt_id") or 0)
    except (TypeError, ValueError):
        fav_sid = 0
    if not pools and not fav_sid:
        return {"available": False, "top": [], "tags": [], "quote_tags": [],
                "personas": [], "verdict": "", "favorite": None,
                "draws_by_svt": {}}
    if featured_map is None:
        featured_map = _load_featured([gid for gid, _ in pools])
    all_ids: set[int] = set()
    for gid, _ in pools:
        for sid in (featured_map or {}).get(gid) or []:
            try:
                all_ids.add(int(sid))
            except (TypeError, ValueError):
                continue
    if fav_sid:
        all_ids.add(fav_sid)
    if svt_info is None:
        svt_info = _load_svt_info(sorted(all_ids))
    invest: dict[int, int] = {}
    for gid, draws in pools:
        for sid in (featured_map or {}).get(gid) or []:
            try:
                si = int(sid)
            except (TypeError, ValueError):
                continue
            info = (svt_info or {}).get(si)
            if not info or int(info.get("rarity") or 0) != 5:
                continue
            if str(info.get("gacha") or "") == "enemyCollectionDetail":
                continue
            invest[si] = invest.get(si, 0) + draws
    fav_info = (svt_info or {}).get(fav_sid) if fav_sid else None
    if not invest and not fav_info:
        return {"available": False, "top": [], "tags": [], "quote_tags": [],
                "personas": [], "verdict": "", "favorite": None,
                "draws_by_svt": {}}

    up_total = sum(invest.values())
    persona_weights = dict(invest)
    fav_bonus = 0
    if fav_info:
        # 中意从者按年度 5★ UP 投入合计约 50% 计入画像（不改 UP 榜/抽数）
        fav_bonus = max(1, round(up_total * 0.5))
        persona_weights[fav_sid] = persona_weights.get(fav_sid, 0) + fav_bonus
    strong = set(XP_STRONG_IDS if strong_ids is None else strong_ids)
    scores, per = _xp_personas(persona_weights, svt_info, strong)
    labels = [x[0] for x in scores[:4]]
    total_invest = sum(persona_weights.values()) or 1
    ranked = sorted(invest.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    base_total = up_total or 1
    top = []
    for sid, draws in ranked:
        info = (svt_info or {}).get(sid) or {}
        cls = str(info.get("servant_class") or "").strip().lower()
        if cls.startswith("beast"):
            cls = "beast"
        cls_cn = XP_CLASS_CN.get(cls, cls)
        tags = per.get(sid) or []
        tagline = cls_cn + ((" · " + " / ".join(tags[:2])) if tags else "")
        top.append({
            "svt_id": sid,
            "name": str(info.get("name") or ""),
            "draws": draws,
            "share": draws / base_total * 100,
            "class_key": cls,
            "class_cn": cls_cn,
            "class_en": XP_CLASS_EN.get(cls, ""),
            "tagline": tagline,
            "face": f"face_{sid}.png",
            "face_url": FACE.format(sid),
            "half": f"art_{sid}_n.png",
            "half_url": NARROW_ART_URL.format(sid),
        })
    favorite = None
    if fav_info:
        cls = str(fav_info.get("servant_class") or "").strip().lower()
        if cls.startswith("beast"):
            cls = "beast"
        cls_cn = XP_CLASS_CN.get(cls, cls)
        favorite = {
            "svt_id": fav_sid,
            "name": str(push.get("name") or fav_info.get("name") or ""),
            "class_cn": cls_cn,
            "class_en": XP_CLASS_EN.get(cls, ""),
            "tags": per.get(fav_sid) or [],
            "face": str(push.get("face") or f"face_{fav_sid}.png"),
            "face_url": str(push.get("face_url") or FACE.format(fav_sid)),
            "bonus": fav_bonus,
            "share": round(fav_bonus / total_invest * 100, 1),
        }
    return {
        "available": True,
        "top": top,
        "tags": labels,
        "quote_tags": labels[:2],
        "personas": [{"label": lab, "share": round(score * 100, 1)} for lab, score in scores[:4]],
        "verdict": _xp_verdict(labels),
        "favorite": favorite,
        "pools_count": len(pools),
        "draws_considered": sum(d for _, d in pools),
        "investment_total": total_invest,
        "draws_by_svt": {sid: int(draws) for sid, draws in invest.items() if draws > 0},
    }


def _year_five_map(grid_year: list[dict]) -> dict[int, dict]:
    """年度五星按 svt_id 聚合：获得次数、最早获得时间、名称、首次获得池、图鉴号。"""
    out: dict[int, dict] = {}
    for g in grid_year or []:
        if not isinstance(g, dict):
            continue
        try:
            sid = int(g.get("svt_id") or 0)
            count = int(g.get("count") or 1)
            ts = int(g.get("ts") or 0)
            pool_id = int(g.get("pool_id") or 0)
            cno = int(g.get("cno") or 0)
        except (TypeError, ValueError):
            continue
        if not sid or count <= 0:
            continue
        ent = out.setdefault(sid, {"svt_id": sid, "name": "", "count": 0,
                                   "first_ts": 0, "pool_id": 0, "cno": 0})
        if not ent["name"] and str(g.get("name") or ""):
            ent["name"] = str(g.get("name") or "")
        if not ent["cno"] and cno:
            ent["cno"] = cno
        ent["count"] += count
        if ts > 0 and (ent["first_ts"] <= 0 or ts < ent["first_ts"]):
            ent["first_ts"] = ts
            ent["pool_id"] = pool_id
        elif not ent["pool_id"] and pool_id:
            ent["pool_id"] = pool_id
    return out


def _gid_pool_map(model: dict) -> dict[int, dict]:
    """单个 gid 的抽数/五星/出货率（不合并同名池；年度从者按 featured 汇总 UP 池用）。"""
    out: dict[int, dict] = {}
    for p in model.get("year_pool_draws") or []:
        if not isinstance(p, dict):
            continue
        try:
            gid = int(p.get("gid") or 0)
            draws = int(p.get("draws") or 0)
        except (TypeError, ValueError):
            continue
        if not gid:
            continue
        ent = out.setdefault(gid, {"gid": gid, "name": "", "kind": "",
                                   "draws": 0, "five": 0, "rate": 0.0})
        ent["draws"] += max(0, draws)
        if str(p.get("name") or ""):
            ent["name"] = str(p.get("name") or "")
        if str(p.get("kind") or ""):
            ent["kind"] = str(p.get("kind") or "")
    five = _pool_five_map(model, list(out))
    for gid, ent in out.items():
        ent["five"] = int(five.get(gid, 0) or 0)
        ent["rate"] = (ent["five"] / ent["draws"] * 100) if ent["draws"] > 0 else 0.0
    return out


def _minmax(values: list[float]) -> list[float]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    if hi <= lo:
        return [0.0] * len(values)
    return [(v - lo) / (hi - lo) for v in values]


def _annual_rate_weight(np_lv: int) -> float:
    """卡池出货率权重：宝具 5宝 20%、3-4宝 10%、1-2宝 5%（不受实装项挤压）。"""
    lv = max(1, int(np_lv or 0))
    for threshold, weight in ANNUAL_RATE_WEIGHTS:
        if lv >= threshold:
            return weight
    return ANNUAL_RATE_WEIGHTS[-1][1]


def _annual_lv_weight(np_lv: int) -> float:
    """等级权重：与出货率共享 35%，动态补足（5宝15%/3-4宝25%/1-2宝30%）。"""
    return ANNUAL_LV_RATE_SHARE - _annual_rate_weight(np_lv)


def _annual_rate_for_score(five: int, draws: int) -> float | None:
    """评分用卡池出货率：向 1% 基准做 30 抽先验收缩；无抽数返回 None。"""
    if draws <= 0:
        return None
    prior = ANNUAL_RATE_PRIOR_PCT / 100.0 * ANNUAL_RATE_PRIOR_DRAWS
    return (max(0, int(five)) + prior) / (int(draws) + ANNUAL_RATE_PRIOR_DRAWS) * 100


def _annual_new_cno(model: dict) -> int:
    """本年度新实装的图鉴号门槛；优先模型字段，老档按新年卡池补查。"""
    try:
        raw = int(model.get("year_new_cno") or 0)
    except (TypeError, ValueError):
        raw = 0
    if raw:
        return raw
    year = str(model.get("year") or "")
    if not year.isdigit():
        return 0
    try:
        from .db import _conn

        con = _conn()
        try:
            row = con.execute(
                "SELECT featured FROM gacha_names WHERE name LIKE ?"
                " AND COALESCE(region,'CN')='CN' AND featured IS NOT NULL"
                " ORDER BY started_at ASC LIMIT 1", (f"新年{year}%",)).fetchone()
            if not row:
                return 0
            ids = [int(x) for x in json.loads(row[0] or "[]")]
            if not ids:
                return 0
            marks = ",".join("?" * len(ids))
            cnos = [int(r[0]) for r in con.execute(
                f"SELECT cno FROM servant_cno WHERE id IN ({marks})", ids)
                if r[0] is not None]
            return min(cnos) if cnos else 0
        finally:
            con.close()
    except Exception:
        return 0


def _annual_pool_rate(gid_map: dict[int, dict], feat_map: dict[int, list[int]],
                      sid: int, first_gid: int) -> tuple[float | None, list[int]]:
    """该从者 2026 年所有非福袋 UP 池（featured 命中）合计出货率。

    同一从者多次 UP 时汇总所有 UP gid 的抽数与归属五星数；福袋不计入 UP 池。
    featured 数据整体可用但没有命中任何 UP 池时返回 None（不拿福袋/首次池补数）；
    只有旧档/DB 完全缺 featured 数据时才回退非福袋的首次获得池。
    """
    up: list[int] = []
    for gid, p in gid_map.items():
        if str(p.get("kind") or "") == "福袋":
            continue
        if sid in set(feat_map.get(gid) or ()):
            if int(p.get("draws") or 0) > 0:
                up.append(gid)
    if not up:
        has_feat_data = any(feat_map.get(g) for g in gid_map)
        first = gid_map.get(first_gid) or {}
        if (not has_feat_data and first_gid in gid_map
                and str(first.get("kind") or "") != "福袋"
                and int(first.get("draws") or 0) > 0):
            up = [first_gid]
    if not up:
        return None, []
    draws = sum(int(gid_map[g].get("draws") or 0) for g in up)
    five = sum(int(gid_map[g].get("five") or 0) for g in up)
    return (five / draws * 100 if draws > 0 else None), sorted(up)


def _pick_annual_art(sid: int) -> tuple[str, str]:
    """年度从者立绘：每次随机从全部立绘（四张再临 + 全部灵衣）抽一张。

    优先用 `db.load_card_model` 的日服 `art_urls`/`art_url`；旧模型无池时回退
    `b@1`。缓存名统一走 `art_cache_name`，与从者卡随机立绘/热点预热共用。
    """
    canonical = FULL_ART_URL.format(sid)
    try:
        from .db import load_card_model

        card = load_card_model(str(sid)) or {}
    except Exception:
        card = {}
    canonical = str(card.get("art_url") or canonical)
    pool = [str(u) for u in (card.get("art_urls") or []) if u]
    url = random.choice(pool or [canonical])
    return art_cache_name(str(sid), url, canonical), url


def build_annual_servant(model: dict, xp: dict | None = None,
                         annual_svt_id: int | None = None,
                         meta: dict | None = None) -> dict | None:
    """年度从者：今年已获得的五星；手动指定优先，否则按综合评分选。

    综合评分（候选间 min-max 归一化后加权，合计 1.0）：
    今年获得 20%、羁绊 20%、中意 15%、本年度新实装 10% 固定（实装项直接 0/10%）；
    卡池出货率按宝具等级 5宝 20% / 3-4宝 10% / 1-2宝 5%，等级为 35%−出货率；
    出货率评分向 1% 基准做 30 抽先验收缩。
    """
    model = model or {}
    by = _year_five_map(model.get("grid_year") or [])
    if not by:
        return None
    xp = xp or {}
    meta = meta or {}
    usv = meta.get("usv_raw") if isinstance(meta.get("usv_raw"), dict) else {}
    bonds = meta.get("bonds") if isinstance(meta.get("bonds"), dict) else {}
    push = model.get("push") or {}
    try:
        favorite_id = int(push.get("svt_id") or 0)
    except (TypeError, ValueError):
        favorite_id = 0
    gid_map = _gid_pool_map(model)
    feat_map, _avail_map = _load_pool_lists(list(gid_map))
    new_cno = _annual_new_cno(model)
    entries = sorted(by.values(), key=lambda e: int(e["svt_id"]))
    rows = []
    for ent in entries:
        sid = int(ent["svt_id"])
        u = usv.get(str(sid)) or usv.get(sid) or {}
        try:
            # 多副本时展示最高宝具那只的等级；旧档没有 np_lv 时回退最高等级
            lv = int(u.get("np_lv") if u.get("np_lv") is not None
                     else u.get("lv") or 0)
        except (TypeError, ValueError):
            lv = 0
        try:
            # 宝具等级取单只最高（满宝=5），不是多副本累加；旧档回退累加值
            np_lv = max(1, int(u.get("np_max") if u.get("np_max") is not None
                                else u.get("treasureDeviceLv1") or 1))
        except (TypeError, ValueError):
            np_lv = 1
        obtain = int(ent.get("count") or 0)
        try:
            bond = int(bonds.get(str(sid)) or bonds.get(sid) or 0)
        except (TypeError, ValueError):
            bond = 0
        gid = int(ent.get("pool_id") or 0)
        rate, pool_ids = _annual_pool_rate(gid_map, feat_map, sid, gid)
        pool_draws = sum(int(gid_map.get(g, {}).get("draws") or 0) for g in pool_ids)
        pool_five = sum(int(gid_map.get(g, {}).get("five") or 0) for g in pool_ids)
        score_rate = _annual_rate_for_score(pool_five, pool_draws)
        cno = int(ent.get("cno") or 0)
        is_new = bool(new_cno and cno >= new_cno)
        rows.append({
            "ent": ent, "svt_id": sid, "lv": lv, "np": np_lv,
            "obtain": obtain, "bond": bond, "cno": cno, "is_new": is_new,
            "pool_id": gid, "pool_ids": pool_ids, "rate": rate,
            "score_rate": score_rate,
            "favorite": 1.0 if favorite_id and sid == favorite_id else 0.0,
        })
    rate_n = _minmax([float(r["score_rate"] or 0.0) for r in rows])
    lv_n = _minmax([float(r["lv"] or 0.0) for r in rows])
    ob_n = _minmax([float(r["obtain"] or 0.0) for r in rows])
    bond_n = _minmax([float(r["bond"] or 0.0) for r in rows])
    w = ANNUAL_WEIGHTS
    for i, r in enumerate(rows):
        rate_w = _annual_rate_weight(r["np"])
        lv_w = _annual_lv_weight(r["np"])
        r["weights"] = {
            "rate": rate_w, "lv": lv_w,
            "obtain": w["obtain"], "bond": w["bond"],
            "favorite": w["favorite"], "new_year": w["new_year"],
        }
        r["score"] = (
            rate_w * rate_n[i] + lv_w * lv_n[i]
            + w["obtain"] * ob_n[i] + w["bond"] * bond_n[i]
            + w["favorite"] * r["favorite"]
            + w["new_year"] * (1.0 if r["is_new"] else 0.0)
        )
    chosen = None
    pinned = False
    if annual_svt_id is not None:
        try:
            sid = int(annual_svt_id)
        except (TypeError, ValueError):
            sid = 0
        if sid:
            chosen = next((r for r in rows if r["svt_id"] == sid), None)
            pinned = chosen is not None
    if chosen is None:
        chosen = max(rows, key=lambda r: (
            r["score"], int(r["ent"].get("first_ts") or 0),
            int(r["ent"].get("count") or 0), int(r["svt_id"])))
    ent = chosen["ent"]
    sid = int(chosen["svt_id"])
    info = _load_svt_info([sid]).get(sid) or {}
    cls = str(info.get("servant_class") or "").strip().lower()
    if cls.startswith("beast"):
        cls = "beast"
    class_cn = XP_CLASS_CN.get(cls, "")
    first_ts = int(ent.get("first_ts") or 0)
    rate = chosen.get("rate")
    art_name, art_url = _pick_annual_art(sid)
    return {
        "svt_id": sid,
        "name": str(ent.get("name") or info.get("name") or ""),
        "count": int(ent.get("count") or 0),
        "draws": int((xp.get("draws_by_svt") or {}).get(sid, 0) or 0),
        "class_cn": class_cn,
        "class_en": XP_CLASS_EN.get(cls, ""),
        "lv": int(chosen.get("lv") or 0),
        "np": int(chosen.get("np") or 0),
        "bond": int(chosen.get("bond") or 0),
        "obtain": int(chosen.get("obtain") or 0),
        "favorite": bool(chosen.get("favorite")),
        "is_new": bool(chosen.get("is_new")),
        "weights": {k: round(float(v), 4)
                    for k, v in (chosen.get("weights") or {}).items()},
        "pool_id": int(chosen.get("pool_id") or 0),
        "pool_ids": list(chosen.get("pool_ids") or []),
        "pool_rate": (round(float(rate), 2) if rate is not None else None),
        "score": round(float(chosen.get("score") or 0.0), 4),
        "first_ts": first_ts,
        "first_date": (datetime.fromtimestamp(first_ts).strftime("%Y-%m-%d")
                       if first_ts > 0 else ""),
        "art": art_name,
        "art_url": art_url,
        "pinned": pinned,
    }


# ---------------- 玩法标签（主视觉身份带） ----------------

STYLE_GRIND_CLEARS = 1500           # 去重后战历口径（2026-12-25 校准）
STYLE_WHALE_DRAWS = 4000
STYLE_SIGNIN_LOGIN_DAYS = 300        # strictly >
STYLE_SIGNIN_CLEARS = 150            # unchanged <
STYLE_SIGNIN_DRAWS = 1000            # <
STYLE_CASUAL_CLEARS = 200            # <
STYLE_CASUAL_DRAWS = 500             # <


def build_style(model: dict, *, draws: int | None = None,
                login_days: int | None = None,
                battles: dict | None = None) -> dict:
    """按年度行为打玩法标签，返回 {"key": ..., "tags": [...]}。

    可多标签（如肝帝 + 重氪）；结尾文案按 key 选对应风格的 2 套之一。
    规则见 docs/DATA-RULES.md §2.7。
    """
    model = model or {}
    d = int(draws if draws is not None else model.get("draws") or 0)
    login_n = int(login_days if login_days is not None
                  else model.get("login_days") or 0)
    b = battles if isinstance(battles, dict) else (model.get("battles") or {})
    has_battles = bool(b.get("events"))
    try:
        clears = int(b.get("total_clears") or 0)
    except (TypeError, ValueError):
        clears = 0
    tags: list[str] = []
    if has_battles and clears >= STYLE_GRIND_CLEARS:
        tags.append("肝帝")
    if d >= STYLE_WHALE_DRAWS:
        tags.append("重氪")
    if (not tags and login_n > STYLE_SIGNIN_LOGIN_DAYS
            and (not has_battles or clears < STYLE_SIGNIN_CLEARS)
            and d < STYLE_SIGNIN_DRAWS):
        tags.append("签到党")
    if (not tags and has_battles and clears < STYLE_CASUAL_CLEARS
            and d < STYLE_CASUAL_DRAWS):
        tags.append("咸鱼")
    if not tags:
        tags.append("均衡党")
    if "签到党" in tags:
        key = "signin"
    elif "咸鱼" in tags:
        key = "casual"
    elif "肝帝" in tags:
        key = "grind"
    elif "重氪" in tags:
        key = "whale"
    else:
        key = "balanced"
    return {"key": key, "tags": tags}


# ---------------- 年度模型 ----------------

def build_bond_overview(meta: dict | None) -> dict:
    """从汇总档 meta["bonds"] 统计羁绊概览（快照累计，不限当年）。"""
    meta = meta or {}
    raw = meta.get("bonds")
    if not isinstance(raw, dict):
        return {"available": False, "total": 0, "max": 0,
                "ten_plus": 0, "fifteen": 0}
    ranks: list[int] = []
    for k, v in raw.items():
        try:
            sid = int(k)
            rank = int(v or 0)
        except (TypeError, ValueError):
            continue
        if sid > 0 and rank > 0:
            ranks.append(rank)
    if not ranks:
        return {"available": False, "total": 0, "max": 0,
                "ten_plus": 0, "fifteen": 0}
    return {
        "available": True,
        "total": len(ranks),
        "max": max(ranks),
        "ten_plus": sum(1 for r in ranks if r >= 10),
        "fifteen": sum(1 for r in ranks if r >= 15),
    }


def build(model: dict, saved_at: int | None = None,
          region: str = "", uid: str = "",
          annual_svt_id: int | None = None,
          meta: dict | None = None,
          today: date | None = None) -> dict:
    """年度记录模型 → 年终总结模型；数据不够时返回空 dict。"""
    model = model or {}
    year = int(model.get("year") or 0)
    if not year:
        return {}

    gy = model.get("grid_year") or []
    five_total = sum(int(g.get("count") or 1) for g in gy)
    five_unique = len({g.get("svt_id") for g in gy})

    # 月度：抽数按卡池开池时间归月（12-30+ 归到次年 1 月）
    md = model.get("monthly_draws") or {}
    monthly_five: dict[str, int] = {}
    for g in gy:
        key = _month_key(int(g.get("ts") or 0))
        if key.startswith(f"{year}-"):
            monthly_five[key] = monthly_five.get(key, 0) + int(g.get("count") or 1)
    rows = []
    for mo in range(1, 13):
        key = f"{year}-{mo:02d}"
        rows.append({
            "month": key,
            "label": f"{mo}月",
            "draws": int(md.get(key) or 0),
            "five": int(monthly_five.get(key, 0)),
        })
    if not any(r["draws"] for r in rows) and not five_total:
        return {}

    pool_rows = _pool_rows(model)
    if not pool_rows:
        # 老的汇总档没有 year_pool_draws：退化成记录卡里的 year_pools（只有出过五星的池）
        pool_rows = [{"name": p.get("name") or "", "kind": p.get("kind") or "限定",
                      "draws": int(p.get("draws") or 0),
                      "five": sum(int(c.get("count") or 1) for c in (p.get("cards") or [])),
                      "rate": 0.0} for p in (model.get("year_pools") or [])
                     if int(p.get("draws") or 0) > 0]
        for p in pool_rows:
            p["rate"] = p["five"] / p["draws"] * 100
    draws = sum(r["draws"] for r in rows)
    bag_draws = sum(p["draws"] for p in pool_rows if p["kind"] == "福袋")
    st = model.get("year_stat") or {}
    bag_times = int(st.get("bag_times") or 0)
    bag_five = int(st.get("bag") or 0)
    self_n = int(st.get("self") or 0)
    unknown_n = int(st.get("unknown") or 0)

    # Chaldea 口径：分子分母各扣掉福袋次数；自选/赠送不算抽出来的
    pure_draws = max(draws - bag_draws + bag_times, 1)
    pure_five = max(five_total - bag_five - self_n, 1)
    rate = pure_five / pure_draws * 100
    tier, tier_desc, tier_color = _rating(rate)
    tier_style = _rating_style(rate)

    # 全年逐抽明细不完整（旧从者/重复 5★ 无法归属），不再输出最高/最低出货池比较。

    # 五星墙：重复多的、早获得的排前面；头像名/地址在这里定死，不依赖记录卡的字段
    wall = []
    for g in sorted(gy, key=lambda g: (-int(g.get("count") or 1),
                                       int(g.get("ts") or 0))):
        if len(wall) >= 30:
            break
        sid = int(g.get("svt_id") or 0)
        if sid <= 0:
            continue
        wall.append({
            "svt_id": sid, "name": g.get("name") or "",
            "count": int(g.get("count") or 1),
            "face": f"face_{sid}.png", "face_url": FACE.format(sid),
        })

    draw_rows = [r for r in rows if r["draws"]]
    best_draw = max(draw_rows, key=lambda r: r["draws"]) if draw_rows else None
    best_five = max(rows, key=lambda r: r["five"])
    now = datetime.now()
    if year == now.year:
        span = f"{year}-01-01 ~ {now.month} 月 {now.day} 日（至今）"
    elif year == now.year - 1:
        span = f"{year}-01-01 ~ {now.year - 1}-12-31（按新年卡池跨年）"
    else:
        span = f"{year}-01-01 ~ {year}-12-31（按新年卡池跨年）"

    # 数据截至：显式参数 > 模型 _saved_at；用于卡片时间与全勤判断
    try:
        saved = int(saved_at if saved_at is not None else model.get("_saved_at") or 0)
    except (TypeError, ValueError):
        saved = 0
    attendance = build_attendance(model, year, saved) if saved else {}
    login_share = build_login_share(model, saved, region, today=today)
    bond_overview = build_bond_overview(meta)

    # 战历：同步时已写进 model["battles"]；旧模型没有时不猜，卡片显示需刷新
    battles: dict = {}
    raw_b = model.get("battles")
    if isinstance(raw_b, dict) and raw_b.get("available") and raw_b.get("events"):
        battles = dict(raw_b)
        events = [dict(e) for e in (raw_b.get("events") or []) if isinstance(e, dict)]
        # 事件层 totals 一律由逐职阶明细重算，避免旧模型字段不全/不一致
        try:
            from .summary_battles import load_config as _load_battle_config
            _battle_cfg = _load_battle_config(year)
        except Exception:
            _battle_cfg = {}
        for ev in events:
            cls = [c for c in (ev.get("classes") or []) if isinstance(c, dict)]
            ev["classes"] = cls
            ev["clears"] = sum(int(c.get("count") or 0) for c in cls)
            ev["ap"] = sum(int(c.get("ap") or 0) for c in cls)
            # 旧快照里可能存了「进行中 · 预计 12/27 结束」；只保留主状态
            status = str(ev.get("status") or "")
            if " · " in status:
                status = status.split(" · ", 1)[0]
            # 展示状态以当前配置为准，旧快照不需要刷新也能改字
            cfg_ev = (_battle_cfg.get(str(ev.get("key") or ""))
                      if isinstance(_battle_cfg, dict) else None)
            if isinstance(cfg_ev, dict) and cfg_ev.get("status"):
                status = str(cfg_ev.get("status") or "")
            ev["status"] = status
            ev["live"] = "进行中" in status
        battles["events"] = events
        battles["total_clears"] = sum(int(e.get("clears") or 0) for e in events)
        battles["total_ap"] = sum(int(e.get("ap") or 0) for e in events)
        battles["crown_clears"] = next((int(e.get("clears") or 0) for e in events
                                        if e.get("key") == "crown"), 0)
        battles["crown_ap"] = next((int(e.get("ap") or 0) for e in events
                                    if e.get("key") == "crown"), 0)
        battles["raid_clears"] = next((int(e.get("clears") or 0) for e in events
                                       if e.get("key") == "raid"), 0)
        battles["raid_ap"] = next((int(e.get("ap") or 0) for e in events
                                   if e.get("key") == "raid"), 0)
        act_max = int((model.get("base") or {}).get("act") or 0)
        battles["act_max"] = act_max
        battles["apple_equiv"] = (math.ceil(battles["total_ap"] / act_max)
                                  if act_max > 0 and battles["total_ap"] > 0 else 0)

    style = build_style(model, draws=draws, battles=battles)
    xp = build_xp(model)
    annual_servant = build_annual_servant(model, xp, annual_svt_id, meta=meta)
    ident = player_identity.build(model, "")
    push = model.get("push") or {}
    owner = {
        "name": ident["name"],
        "name_html": ident["name_html"],
        "lv": int(model.get("lv") or 0),
        "uid": str(uid or model.get("uid") or model.get("friend_code") or ""),
        "region": str(region or ident.get("region_cn") or ""),
        "master_face": ident["master_face"],
        "master_figure": ident["master_figure"],
        "push_name": str(push.get("name") or ""),
        "push_svt_id": int(push.get("svt_id") or 0),
        "push_face": ident["face"] if str(push.get("name") or "") else "",
        "push_face_url": ident["face_url"] if str(push.get("name") or "") else "",
        "face": ident["face"],
        "face_url": ident["face_url"],
    }

    year_no = year - FGO_START_YEAR + 1 if year >= FGO_START_YEAR else 0
    start_d = _start_date(model)
    player_start_date = start_d or open_date_for(region)
    player_start_year = player_start_date.year
    if start_d is not None:
        player_year_no = (year - start_d.year + 1) if year >= start_d.year else 0
    else:
        player_year_no = year_no
    data = {
        "year": year,
        "year_no": year_no,
        "player_start_date": player_start_date.isoformat(),
        "player_start_year": player_start_year,
        "player_year_no": player_year_no,
        "next_year": year + 1,
        "fgo_start_year": FGO_START_YEAR,
        "title": f"{year} 年度档案",
        "span": span,
        "saved_at": saved,
        "owner": owner,
        "attendance": attendance,
        "bond_overview": bond_overview,
        "style": style,
        "login_share": login_share,
        "annual_servant": annual_servant,
        "login_days": int(model.get("login_days") or 0),
        "draws": draws,
        "bag_draws": bag_draws,
        "five": five_total,
        "unique": five_unique,
        "rate": rate,
        "pure_draws": pure_draws,
        "pure_five": pure_five,
        "avg": (pure_draws / pure_five) if pure_five else 0.0,
        "tier": tier,
        "tier_desc": tier_desc,
        "tier_color": tier_color,
        "tier_style": tier_style,
        "bag_times": bag_times,
        "bag_five": bag_five,
        "self_n": self_n,
        "unknown_n": unknown_n,
        "rows": rows,
        "max_draws": max([r["draws"] for r in rows] + [1]),
        "max_five": max([r["five"] for r in rows] + [1]),
        "draw_months": len(draw_rows),
        "avg_monthly": round(draws / len(draw_rows)) if draw_rows else 0,
        "best_draw_month": best_draw["label"] if best_draw else "",
        "best_draws": best_draw["draws"] if best_draw else 0,
        "top_pool_draws": max([int(p.get("draws") or 0) for p in pool_rows] or [0]),
        "best_five_month": best_five["label"] if best_five["five"] else "",
        "best_five_n": best_five["five"],
        "pools": len(pool_rows),
        "wall": wall,
        "year_mine": int(model.get("year_mine") or 0),
        "year_all": int(model.get("year_all") or 0),
        "wall_total": five_total,
        "wall_shown": len(wall),
        "battles": battles,
        "xp": xp,
    }
    data["text"] = text(data)
    return data


def text(model: dict) -> str:
    """不出图时的文字版。"""
    if not model:
        return ""
    year = model["year"]
    lines = [f"{year} 迦勒底年度档案（{model['tier']}）"]
    year_no = model.get("player_year_no") or model.get("year_no")
    if year_no:
        lines.append(f"这是你陪伴 FGO 的第 {year_no} 年")
    att = model.get("attendance") or {}
    if att.get("full"):
        lines.append(f"{year} 全勤：登录 {att['days']} 天")
    share = model.get("login_share") or {}
    if share:
        lines.append(f'签到占比：{share.get("pct_text")}'
                     f'（{int(share.get("login_days") or 0):,} / '
                     f'{int(share.get("full_days") or 0):,} 天）')
    bo = model.get("bond_overview") or {}
    if bo.get("available"):
        lines.append(f'羁绊概览：最高 Lv.{int(bo.get("max") or 0)} · '
                     f'羁绊 10+ {int(bo.get("ten_plus") or 0)} 位 · '
                     f'羁绊 15 {int(bo.get("fifteen") or 0)} 位 · '
                     f'已结缘 {int(bo.get("total") or 0)} 位')
    annual = model.get("annual_servant") or {}
    if annual:
        extra = []
        if annual.get("class_en") or annual.get("class_cn"):
            extra.append(str(annual.get("class_en") or annual.get("class_cn")))
        if annual.get("favorite"):
            extra.append("中意")
        if int(annual.get("lv") or 0):
            extra.append(f'Lv.{int(annual["lv"])}')
        if int(annual.get("bond") or 0):
            extra.append(f'羁绊 Lv.{int(annual["bond"])}')
        extra.append(f'今年获得 ×{int(annual.get("count") or 0)}')
        if annual.get("pool_rate") is not None:
            extra.append(f'卡池出货率 {float(annual["pool_rate"]):.2f}%')
        if annual.get("first_date"):
            extra.append(f'首次获得 {annual["first_date"]}')
        lines.append(f'年度从者：{annual.get("name") or "—"}（{" · ".join(extra)}）')
    b = model.get("battles") or {}
    if b.get("events"):
        for ev in b["events"]:
            lines.append(f"{ev.get('title')}：{ev.get('clears', 0):,} 战 / {ev.get('ap', 0):,} AP")
        lines.append(f"合计 {b.get('total_clears', 0):,} 战 · {b.get('total_ap', 0):,} AP"
                     + (f" ≈ {b.get('apple_equiv', 0)} 个金苹果" if b.get("apple_equiv") else ""))
    else:
        lines.append("战历数据尚未记录：发 fgo刷新 后更新")
    st = model.get("style") or {}
    if st.get("tags"):
        lines.append("玩法标签：" + " / ".join(str(x) for x in st["tags"]))
    lines.append(f"今年抽卡 {model['draws']:,} 抽，五星 {model['five']} 个"
                 f"（不重复 {model['unique']} 位），出货率 {model['rate']:.2f}%")
    tail = f'福袋 {model["bag_times"]} 次（记录五星 {model["bag_five"]} 个'
    if model.get("unknown_n"):
        tail += f'，{model["unknown_n"]} 个未定位'
    tail += "）"
    if model.get("self_n"):
        tail += f'　自选 {model["self_n"]} 个'
    lines.append(tail)
    if model.get("year_all"):
        lines.append(f'今年新实装五星 {model["year_mine"]}/{model["year_all"]}')
    if model.get("best_draw_month"):
        lines.append(f'最活跃 {model["best_draw_month"]}（{model["best_draws"]:,} 抽）')
    xp = model.get("xp") or {}
    if xp.get("available"):
        lines.append("XP 画像：" + " / ".join(xp.get("tags") or []))
        if xp.get("verdict"):
            lines.append(xp["verdict"])
        for x in xp.get("top") or []:
            lines.append(f'· {x["name"]}（{x["draws"]:,} 抽）')
    else:
        lines.append("说明：战历需刷新快照；XP 画像只按 5★ UP 投入估算。")
    return "\n".join(lines)

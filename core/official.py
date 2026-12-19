# -*- coding: utf-8 -*-
"""官网公告 → 活动/卡池数据的清洗规则。

原则（2026-12-09 定）：
- 活动/卡池只认官网公告，不用 Atlas/Mooncell 的预估/日服数据。
- 官网没写日期就留空，展示「未知」，不推算。
- 标题只做排版清洗（去【限时】、外层引号、结尾感叹号），不改文字。
- 「介绍…推荐召唤内容」「赠送…礼装」「兑换券」等说明/福利公告不算活动/卡池。
"""
from __future__ import annotations

import re
from datetime import date, timedelta

KEEP_DAYS = 365

_TAG_RE = re.compile(r"^\s*(?:【[^】]{1,12}】\s*)+")
_QUOTE_PAIRS = (("『", "』"), ("「", "」"), ("“", "”"), ("《", "》"))
_TRAIL_RE = re.compile(r"[\s！!。．.、，,；;：:]+$")
_OPENING_RE = re.compile(r"(?:开幕|开启|开放|登场)")
_PREVIEW_RE = re.compile(r"(?:PV|预告|公开中|维护后|维护前)", re.I)


def clean_title(raw: str) -> str:
    """只去排版符号，不改文字。"""
    t = (raw or "").strip()
    t = _TAG_RE.sub("", t)
    t = _TRAIL_RE.sub("", t)
    # 外层双引号包裹整句（常见：『…』举办）→ 去外层，保留内部引号
    m = re.match(r"^『(.+)』(举办|开放|开启|登场)?$", t)
    if m:
        t = m.group(1).strip() + (m.group(2) or "")
    for left, right in _QUOTE_PAIRS:
        if t.startswith(left) and t.endswith(right) and len(t) > 2:
            t = t[1:-1].strip()
            break
    t = _TRAIL_RE.sub("", t)
    return re.sub(r"\s+", " ", t).strip()


def is_explainer(title: str) -> bool:
    """「介绍Saber职阶的推荐召唤内容！」这类说明公告，不是卡池。"""
    t = title or ""
    return ("介绍" in t) and ("召唤" in t) and ("内容" in t or "详情" in t)


def is_opening_announcement(title: str) -> bool:
    """正式的开章节/活动开幕公告（不是 PV/预告，也不是维护时刻）。"""
    t = title or ""
    if _PREVIEW_RE.search(t):
        return False
    return bool(_OPENING_RE.search(t))


def is_non_event(title: str) -> bool:
    """福利/兑换/补偿类公告，不是活动。"""
    t = title or ""
    if "赠送" in t and "礼装" in t:
        return True
    if any(k in t for k in ("兑换券", "交换获得", "礼包", "补偿")):
        return True
    return False


def classify(raw_kind: str, title: str) -> str | None:
    """返回 event / gacha / maint / None（不收录）。"""
    if is_explainer(title):
        return None
    # 官网列表有时把正式开幕公告标成「公告」（如「第2部 终章」开幕）：
    # 只要标题不是 PV/预告/维护后，且带开幕/开启语义，就按活动收录。
    if raw_kind in ("公告", "维护", "maint") and is_opening_announcement(title):
        return None if is_non_event(title) else "event"
    if raw_kind == "维护":
        # 数据源分类粗糙时兜底：「维护后开幕/开启」是 PV/预告，不是停机维护时刻
        if ("维护后" in title or "维护前" in title) and "维护公告" not in title and "停机" not in title:
            return None
        return "maint"
    if raw_kind == "maint":
        return "maint"
    if raw_kind == "公告":
        return None
    if raw_kind == "召唤":
        return "gacha"
    if raw_kind == "活动":
        return None if is_non_event(title) else "event"
    return None


def to_record(row: dict) -> dict | None:
    """news 行 → 统一公告记录；不收录返回 None。"""
    raw_title = (row.get("title") or "").strip()
    kind = classify((row.get("kind") or "").strip(), raw_title)
    if not kind:
        return None
    return {
        "id": str(row.get("id") or ""),
        "kind": kind,
        "title": clean_title(raw_title),
        "raw_title": raw_title,
        "start_at": (row.get("start_at") or "")[:10],
        "end_at": (row.get("end_at") or "")[:10],
        "detail_url": "",
        "banner_url": (row.get("img_url") or "").strip(),
        "source": "official",
    }


def within_year(row: dict, today: date | None = None) -> bool:
    """只保留最近一年：优先看结束时间，其次开始时间，再其次公告时间。"""
    today = today or date.today()
    cutoff = today - timedelta(days=KEEP_DAYS)
    for key in ("end_at", "start_at"):
        v = (row.get(key) or "")[:10]
        if v:
            try:
                return date.fromisoformat(v) >= cutoff
            except ValueError:
                continue
    v = (row.get("ctime") or "")[:10]
    try:
        return date.fromisoformat(v) >= cutoff
    except ValueError:
        return False


def split_records(rows: list[dict], today: date | None = None) -> dict[str, list[dict]]:
    """把 news 行拆成 events / gacha，按 id 去重。"""
    out = {"events": [], "gacha": []}
    seen: set[tuple[str, str]] = set()
    for row in rows:
        if not within_year(row, today):
            continue
        rec = to_record(row)
        if not rec or not rec["id"]:
            continue
        key = (rec["kind"], rec["id"])
        if key in seen:
            continue
        seen.add(key)
        if rec["kind"] == "gacha":
            out["gacha"].append(rec)
        else:
            out["events"].append(rec)
    for v in out.values():
        v.sort(key=lambda r: (r["start_at"] or "9999-12-31", r["id"]))
    return out

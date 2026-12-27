# -*- coding: utf-8 -*-
"""年度档案「战历」：从登录快照的 userQuest 汇总冠位戴冠战 / 终章击退战。

数据在同步时算好写进年度模型 ``model["battles"]``（随 ``prev_model`` 跨年保留），
渲染时只读模型，不再碰原始 rep。

口径（见 docs/DATA-RULES.md §2.7、docs/modules/summary.md §5.5）：
  * 冠位戴冠战：``overrides/summary_battles.json`` 登记 9 组（七骑 + 额外Ⅰ/Ⅱ），
    只计该 war 下的「冠位钻研战」；一次性冠位解放战/认定战（5 AP）与额外职阶单次解放不计。
    同 war 同名副本存在多个内部 questId（不同版本记录）时取最大 clearNum，不重复累加。
  * 终章击退战：8 组职阶关卡 ID 复用 ``overrides/event_schedule.json`` 的 variants。
  * AP = 通关次数 × 事件配置的标称 AP（40）；不显示/不计风暴罐，不含减半、失败与体力药。
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
CONFIG_PATH = PKG / "overrides" / "summary_battles.json"
SCHEDULE_PATH = PKG / "overrides" / "event_schedule.json"


def _read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_config(year: int | None = None) -> dict:
    """读战历年度配置；不传 year 返回整份配置（含 years）。"""
    doc = _read_json(CONFIG_PATH)
    if not isinstance(doc, dict):
        return {}
    if year is None:
        return doc
    years = doc.get("years") or {}
    ent = years.get(str(int(year))) if isinstance(years, dict) else None
    return ent if isinstance(ent, dict) else {}


def _schedule_entries() -> list:
    doc = _read_json(SCHEDULE_PATH)
    return doc if isinstance(doc, list) else []


def _clear_map(rep: dict) -> dict[int, int]:
    out: dict[int, int] = {}
    for r in (rep or {}).get("userQuest") or []:
        try:
            qid = int(r.get("questId") or 0)
            n = int(r.get("clearNum") or 0)
        except (AttributeError, TypeError, ValueError):
            continue
        if qid and n > 0:
            out[qid] = n
    return out


def _crown_counts(classes: list[dict], keyword: str, clears: dict[int, int]) -> dict[str, int]:
    """按 war/name 汇总冠位钻研战；同 war 同名副本的多个内部 questId 取最大，不累加。"""
    wars = [str(c.get("war") or "") for c in classes if c.get("war")]
    if not wars:
        return {}
    try:
        from .db import _conn

        con = _conn()
        try:
            marks = ",".join("?" * len(wars))
            rows = con.execute(
                "SELECT id, war, name FROM quest_names WHERE war IN (%s) AND name LIKE ?" % marks,
                (*wars, f"%{keyword}%")).fetchall()
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return {}
    per_quest: dict[tuple[str, str], int] = {}
    for r in rows:
        try:
            qid = int(r[0])
            war = str(r[1] or "")
            name = str(r[2] or "") or f"#{qid}"
        except (TypeError, ValueError, IndexError):
            continue
        if qid not in clears:
            continue
        key = (war, name)
        n = int(clears[qid])
        if n > per_quest.get(key, 0):
            per_quest[key] = n
    out: dict[str, int] = {}
    for (war, _name), n in per_quest.items():
        out[war] = out.get(war, 0) + n
    return out


def _event(key: str, cfg: dict, classes: list[dict], *, live: bool) -> dict:
    ap_each = max(0, int(cfg.get("ap") or 0))
    total_n = sum(int(c.get("count") or 0) for c in classes)
    return {
        "key": key,
        "title": str(cfg.get("title") or ""),
        "status": str(cfg.get("status") or ""),
        "scope": str(cfg.get("scope") or ""),
        "live": bool(live),
        "ap_each": ap_each,
        "clears": total_n,
        "ap": sum(int(c.get("ap") or 0) for c in classes),
        "classes": classes,
    }


def build_battles(rep: dict, year: int, *, config: dict | None = None,
                  schedule: list | None = None) -> dict:
    """返回写入年度模型的战历汇总；该年无配置返回 {}。

    ``config``/``schedule`` 可注入（测试用）；config 传该年的 dict（含 crown/raid）。
    """
    cfg_year = config if config is not None else load_config(year)
    if not isinstance(cfg_year, dict) or not cfg_year:
        return {}
    clears = _clear_map(rep or {})
    events = []

    crown = cfg_year.get("crown") or {}
    if isinstance(crown, dict) and crown:
        classes = []
        kw = str(crown.get("name_keyword") or "冠位钻研战")
        ccfg = [c for c in (crown.get("classes") or []) if isinstance(c, dict)]
        by_war = _crown_counts(ccfg, kw, clears)
        ap_each = max(0, int(crown.get("ap") or 0))
        for c in ccfg:
            war = str(c.get("war") or "")
            n = int(by_war.get(war, 0))
            classes.append({
                "key": str(c.get("key") or ""),
                "short": str(c.get("short") or c.get("name") or ""),
                "name": str(c.get("name") or ""),
                "icon": str(c.get("icon") or ""),
                "count": n,
                "ap": n * ap_each,
            })
        events.append(_event("crown", crown, classes,
                             live="进行中" in str(crown.get("status") or "")))

    raid = cfg_year.get("raid") or {}
    if isinstance(raid, dict) and raid:
        entries = schedule if isinstance(schedule, list) else _schedule_entries()
        event_name = str(raid.get("schedule_event") or "")
        # 从给定 schedule 取 variants；不传时用文件内容，逻辑保持一致
        variants: dict[str, int] = {}
        for ent in entries:
            if not isinstance(ent, dict):
                continue
            names = {str(ent.get("name") or "")}
            for a in ent.get("aliases") or []:
                names.add(str(a))
            if event_name not in names:
                continue
            vv = ent.get("variants") or {}
            if isinstance(vv, dict):
                for key, val in vv.items():
                    if isinstance(val, dict):
                        try:
                            qid = int(val.get("qid") or 0)
                        except (TypeError, ValueError):
                            qid = 0
                        if qid:
                            variants[str(key)] = qid
            if variants:
                break
        classes = []
        ap_each = max(0, int(raid.get("ap") or 0))
        for c in (raid.get("classes") or []):
            if not isinstance(c, dict):
                continue
            qid = int(variants.get(str(c.get("variant") or ""), 0) or 0)
            n = int(clears.get(qid, 0)) if qid else 0
            classes.append({
                "key": str(c.get("key") or ""),
                "short": str(c.get("short") or c.get("name") or ""),
                "name": str(c.get("name") or ""),
                "icon": str(c.get("icon") or ""),
                "qid": qid,
                "count": n,
                "ap": n * ap_each,
            })
        events.append(_event("raid", raid, classes,
                             live="进行中" in str(raid.get("status") or "")))

    if not events:
        return {}
    out = {
        "year": int(year),
        "available": True,
        "events": events,
        "crown_clears": int(events[0].get("clears") or 0) if events and events[0]["key"] == "crown" else 0,
        "crown_ap": int(events[0].get("ap") or 0) if events and events[0]["key"] == "crown" else 0,
        "raid_clears": int(events[-1].get("clears") or 0) if events and events[-1]["key"] == "raid" else 0,
        "raid_ap": int(events[-1].get("ap") or 0) if events and events[-1]["key"] == "raid" else 0,
    }
    out["total_clears"] = sum(int(e.get("clears") or 0) for e in events)
    out["total_ap"] = sum(int(e.get("ap") or 0) for e in events)
    return out

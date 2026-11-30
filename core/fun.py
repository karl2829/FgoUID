# -*- coding: utf-8 -*-
"""趣味互动：今日老婆等不需要账号数据的小玩法。

选人规则刻意做成**确定性**的：同一用户同一天永远同一个人（方便复读、截图、对账），
换天自动换人。种子 = sha1(user_id + 日期 + 固定盐)，对候选池取模。
"""
from __future__ import annotations

import hashlib
import json
from datetime import date

from .store import file

from .db import _conn  # 复用只读连接

SALT = "fgouid-waifu-v1"
HIST = "waifu.json"
KEEP = 3          # 最近 N 天不重复


def _pool() -> list[dict]:
    """候选池：有卡片数据的国服从者（能出图的那批）。"""
    con = _conn()
    try:
        rows = con.execute(
            """SELECT s.id, s.name, s.servant_class, s.rarity
                 FROM servants s JOIN servant_cards c ON c.id = s.id AND c.region = s.region
                WHERE s.region = 'CN' AND COALESCE(s.gacha, '') <> '不可获得'
             ORDER BY CAST(s.id AS INTEGER)"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def _load_hist() -> dict:
    p = file(HIST)
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_hist(data: dict) -> None:
    p = file(HIST)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def today_waifu(user_id: str, day: str | None = None) -> dict | None:
    """同一用户同一天固定同一个人；最近 KEEP 天不重复。

    先按 (uid, 日期) 算一个确定性下标；如果正好撞上最近几天抽过的，
    就顺着池子往后挪（仍然是确定性的，同一天多次查询结果一致）。
    """
    day = day or date.today().isoformat()
    pool = _pool()
    if not pool:
        return None

    hist = _load_hist()
    mine = hist.get(str(user_id)) or []
    recent = {r.get("id") for r in mine[-KEEP:] if r.get("id")}

    seed = f"{user_id}:{day}:{SALT}".encode("utf-8")
    base = int(hashlib.sha1(seed).hexdigest(), 16) % len(pool)
    pick = pool[base]
    for off in range(1, min(len(pool), 50)):
        if pick["id"] not in recent or len(recent) >= len(pool):
            break
        pick = pool[(base + off) % len(pool)]

    # 记录（同一天重复查询不重复追加）
    mine = [r for r in mine if r.get("day") != day]
    mine.append({"day": day, "id": pick["id"], "name": pick["name"]})
    hist[str(user_id)] = mine[-KEEP:]
    try:
        _save_hist(hist)
    except Exception:
        pass

    pick["date"] = day
    pick["pool"] = len(pool)
    return pick


def format_waifu(pick: dict) -> str:
    stars = "★" * int(pick.get("rarity") or 0)
    return (
        f"【今日老婆】{pick['date']}\n"
        f"{pick['name']} {stars} {pick['servant_class']}\n"
        f"（从 {pick['pool']} 位从者里抽的，最近 {KEEP} 天不重复）"
    )

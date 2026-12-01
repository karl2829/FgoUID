# -*- coding: utf-8 -*-
"""从者图鉴统计（本地记账，不需要账号数据）。

每日一抽已下线，这里只剩历史统计；老数据留在 play.db 里不删。

规则刻意做成**确定性**的：同一用户同一天永远是同一张卡，
重发命令不会「刷新运气」，换天自动换一抽。

概率按稀有度先抽档、再在档内均匀取人（FGO 圣晶石召唤的粗略近似）：
5★ 1% / 4★ 3% / 3★ 40% / 2★ 25% / 1★ 30% / 0★ 1%。
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import date

from .db import DB_PATH
from .store import file

SALT = "fgouid-draw-v1"
DB_FILE = "play.db"
# (星级, 权重)，权重是百分比的整数倍：1 → 1%
RATES: tuple[tuple[int, int], ...] = ((5, 1), (4, 3), (3, 40), (2, 25), (1, 30), (0, 1))

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pulls (
    user_id    TEXT NOT NULL,
    day        TEXT NOT NULL,
    servant_id TEXT NOT NULL,
    name       TEXT NOT NULL,
    rarity     INTEGER NOT NULL,
    at         TEXT NOT NULL,
    PRIMARY KEY (user_id, day)
);
CREATE TABLE IF NOT EXISTS owned (
    user_id    TEXT NOT NULL,
    servant_id TEXT NOT NULL,
    first_day  TEXT NOT NULL,
    PRIMARY KEY (user_id, servant_id)
);
"""


def _conn() -> sqlite3.Connection:
    con = sqlite3.connect(file(DB_FILE), timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript(_SCHEMA)
    return con


def _class_of(servant_id: str) -> str | None:
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        row = con.execute(
            "SELECT servant_class FROM servants WHERE id = ? LIMIT 1", (servant_id,)
        ).fetchone()
        return row[0] if row else None
    finally:
        con.close()


def _pool() -> list[dict]:
    """候选池：有卡片数据的国服从者，去掉 NPC/敌方形态（id 99 开头那批）。"""
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            """SELECT s.id, s.name, s.servant_class, s.rarity
                 FROM servants s JOIN servant_cards c ON c.id = s.id AND c.region = s.region
                WHERE s.region = 'CN' AND s.id NOT LIKE '99%'
             ORDER BY CAST(s.id AS INTEGER)"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


_POOL_SIZE: int | None = None


def _pool_size() -> int:
    global _POOL_SIZE
    if _POOL_SIZE is None:
        _POOL_SIZE = len(_pool())
    return _POOL_SIZE


def stats(user_id: str, recent: int = 5) -> dict:
    uid = str(user_id or "0")
    con = _conn()
    try:
        by_star = {
            int(r["rarity"]): int(r["n"])
            for r in con.execute(
                """SELECT p.rarity AS rarity, COUNT(*) AS n
                     FROM owned o JOIN pulls p ON p.user_id = o.user_id AND p.servant_id = o.servant_id
                    WHERE o.user_id = ?
                 GROUP BY p.rarity""",
                (uid,),
            )
        }
        rows = con.execute(
            "SELECT day, name, rarity FROM pulls WHERE user_id = ? ORDER BY day DESC LIMIT ?",
            (uid, recent),
        ).fetchall()
        return {
            "owned": con.execute(
                "SELECT COUNT(*) FROM owned WHERE user_id = ?", (uid,)
            ).fetchone()[0],
            "pulls": con.execute(
                "SELECT COUNT(*) FROM pulls WHERE user_id = ?", (uid,)
            ).fetchone()[0],
            "by_star": by_star,
            "recent": [dict(r) for r in rows],
            "pool": _pool_size(),
        }
    finally:
        con.close()


def _stars(rarity: int) -> str:
    return "★" * int(rarity or 0)


def format_stats(st: dict) -> str:
    total = st["pool"]
    pct = (st["owned"] / total * 100) if total else 0
    lines = [f"【从者图鉴】{st['owned']}/{total}（{pct:.1f}%）"]
    star_line = "　".join(
        f"★{s} {st['by_star'].get(s, 0)}" for s in (5, 4, 3, 2, 1, 0)
    )
    lines.append(star_line)
    if st["recent"]:
        lines.append("最近：" + "　/　".join(
            f"{r['day'][5:]} {r['name']}" for r in st["recent"]
        ))
    else:
        lines.append("还没有抽卡记录（每日一抽已下线，这里只保留历史统计）")
    lines.append(f"累计 {st['pulls']} 抽")
    return "\n".join(lines)

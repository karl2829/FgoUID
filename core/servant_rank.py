# -*- coding: utf-8 -*-
"""从者卡 HP / ATK 排名：按日服可获取从者统计职阶内与全从者名次。

口径（用户 2026-12-15 确认）：
  * 全从者 = 日服「可获取」从者：排除 gacha 含「不可获得」的 NPC/兽；
    当前 DB 475 位。CN 卡也按这一套 JP 集合，不按 CN 已实装人数切。
  * 职阶 = servant_entities.servant_class 相同的上述集合。
  * 数值 = atk_max / hp_max（卡面满级值），不叠圣杯/芙芙。
  * 排名 = 1 + 严格大于当前值的人数（竞赛排名，并列同名次、后续跳号）。
  * 当前从者不可获得 / 不在表 / 数值缺失 → None，由卡面显示 "-"。
"""
from __future__ import annotations

from .db import _conn

DEFAULT_REGION = "JP"
UNOBTAINABLE = "不可获得"


def ranks_for(servant_id: str, region: str = DEFAULT_REGION) -> dict | None:
    """返回从者 ATK/HP 的职阶/全从者排名；不可排名返回 None。"""
    con = _conn()
    try:
        row = con.execute(
            "SELECT atk_max, hp_max, servant_class, gacha, cn_released "
            "FROM servant_entities WHERE id = ?", (str(servant_id),)).fetchone()
        if row is None:
            return None
        if UNOBTAINABLE in str(row["gacha"] or ""):
            return None
        if str(region or DEFAULT_REGION).upper() == "CN" and not int(row["cn_released"] or 0):
            return None
        try:
            atk = int(row["atk_max"] or 0)
            hp = int(row["hp_max"] or 0)
        except (TypeError, ValueError):
            return None
        if atk <= 0 or hp <= 0:
            return None
        cls = str(row["servant_class"] or "")

        where = "COALESCE(gacha, '') NOT LIKE '%不可获得%'"
        if str(region or DEFAULT_REGION).upper() == "CN":
            where += " AND cn_released = 1"
        all_total = int(con.execute(
            f"SELECT COUNT(*) FROM servant_entities WHERE {where}").fetchone()[0])
        class_total = int(con.execute(
            f"SELECT COUNT(*) FROM servant_entities WHERE {where} AND servant_class = ?",
            (cls,)).fetchone()[0])

        def rank(col: str, value: int) -> int:
            return 1 + int(con.execute(
                f"SELECT COUNT(*) FROM servant_entities WHERE {where} AND {col} > ?",
                (value,)).fetchone()[0])

        def class_rank(col: str, value: int) -> int:
            return 1 + int(con.execute(
                f"SELECT COUNT(*) FROM servant_entities WHERE {where} "
                f"AND servant_class = ? AND {col} > ?",
                (cls, value)).fetchone()[0])

        return {
            "region": str(region or DEFAULT_REGION).upper(),
            "atk": {
                "class_rank": class_rank("atk_max", atk), "class_total": class_total,
                "all_rank": rank("atk_max", atk), "all_total": all_total,
            },
            "hp": {
                "class_rank": class_rank("hp_max", hp), "class_total": class_total,
                "all_rank": rank("hp_max", hp), "all_total": all_total,
            },
        }
    finally:
        con.close()

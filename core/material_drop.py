# -*- coding: utf-8 -*-
"""素材掉落 / 刷本推荐模型（公共 wiki，不读登录快照）。

数据来自 `data/fgo.db`：
  * ``item_names``：Atlas CN 物品名优先（CN 没有的 JP-only 素材回退日文名，标 name_region=JP）
  * ``material_drop_quests``：日服常驻自由本最新 phase 的掉落样本
  * ``quest_names``：优先展示 CN 关卡名/章节（没有则回落契约中的 JP 名）

运行期只读，不联网查掉落；效率口径为 AP / 每次期望获得数量。
"""
from __future__ import annotations

import sqlite3
import re
from dataclasses import dataclass

from .db import DB_PATH

MIN_RUNS = 100
TOP_N = 5


class MaterialDropError(RuntimeError):
    """数据库不可用/未同步时抛出，入口层转成用户可读提示。"""


def _conn() -> sqlite3.Connection:
    try:
        return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    except sqlite3.Error as e:
        raise MaterialDropError(f"数据库不可用：{e}") from e


def _norm(text: str) -> str:
    s = str(text or "").strip().lower()
    return re.sub(r"[\s　·・,，。/／:：\-—_]+", "", s)


@dataclass(frozen=True)
class MaterialItem:
    id: int
    name: str
    name_jp: str
    name_region: str
    type: str
    icon: str

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "name_jp": self.name_jp,
            "name_region": self.name_region,
            "type": self.type,
            "icon": self.icon,
        }


def find_materials(query: str) -> list[dict]:
    """按素材名查找道具：归一化精确匹配 > 包含匹配 > 按字符顺序近似。

    返回 list[dict]；多个候选交由入口层让用户收窄，不替用户猜。
    """
    q = _norm(query)
    if not q:
        return []
    try:
        con = _conn()
        try:
            rows = list(con.execute(
                "SELECT id,name,name_jp,name_region,type,icon FROM item_names ORDER BY id"))
        finally:
            con.close()
    except sqlite3.Error as e:
        raise MaterialDropError(f"素材表未同步：{e}") from e
    items = [MaterialItem(int(r[0]), str(r[1] or ""), str(r[2] or ""),
                          str(r[3] or ""), str(r[4] or ""), str(r[5] or ""))
             for r in rows]

    def exact(item):
        return _norm(item.name) == q or _norm(item.name_jp) == q

    def contains(item):
        n, nj = _norm(item.name), _norm(item.name_jp)
        return q in n or q in nj

    def ordered(item):
        for name in (_norm(item.name), _norm(item.name_jp)):
            it = iter(name)
            if all(ch in it for ch in q):
                return True
        return False

    hit = [it for it in items if exact(it)]
    if not hit:
        hit = [it for it in items if contains(it)]
    if not hit:
        hit = [it for it in items if ordered(it)]
    return [it.as_dict() for it in hit]


def _quest_rows(item_id: int) -> list[dict]:
    try:
        con = _conn()
        try:
            rows = list(con.execute(
                "SELECT m.quest_id, m.phase, m.name_jp, m.war_jp, m.spot_jp,"
                " m.consume, m.consume_type, m.runs, m.num, m.drop_count,"
                " m.drop_expected, m.drop_variance,"
                " COALESCE(NULLIF(q.name,''), m.name_jp),"
                " COALESCE(NULLIF(q.war,''), m.war_jp)"
                " FROM material_drop_quests m"
                " LEFT JOIN quest_names q ON q.id = m.quest_id"
                " WHERE m.item_id=? AND m.consume_type='ap' AND m.consume>0"
                " AND m.drop_expected>0", (int(item_id),)))
        finally:
            con.close()
    except sqlite3.Error as e:
        raise MaterialDropError(f"素材掉落表未同步：{e}") from e
    out = []
    for r in rows:
        try:
            expected = float(r[10] or 0) * int(r[8] or 0)
            consume = int(r[5] or 0)
            runs = int(r[7] or 0)
            if expected <= 0 or consume <= 0 or runs <= 0:
                continue
            out.append({
                "quest_id": int(r[0]),
                "phase": int(r[1]),
                "name_jp": str(r[2] or ""),
                "war_jp": str(r[3] or ""),
                "spot_jp": str(r[4] or ""),
                "consume": consume,
                "consume_type": str(r[6] or ""),
                "runs": runs,
                "num": int(r[8] or 0),
                "drop_count": int(r[9] or 0),
                "drop_expected": float(r[10] or 0),
                "drop_variance": float(r[11] or 0),
                "expected_per_run": expected,
                "ap_per_item": consume / expected,
                "name": str(r[12] or r[2] or ""),
                "war": str(r[13] or r[3] or ""),
            })
        except (TypeError, ValueError, ZeroDivisionError):
            continue
    return out


def load_model(item_id: int, limit: int = TOP_N, min_runs: int = MIN_RUNS) -> dict | None:
    """读某素材的常驻自由本 Top N 模型；找不到道具返回 None。"""
    try:
        con = _conn()
        try:
            row = con.execute(
                "SELECT id,name,name_jp,name_region,type,icon FROM item_names WHERE id=?",
                (int(item_id),)).fetchone()
        finally:
            con.close()
    except sqlite3.Error as e:
        raise MaterialDropError(f"素材表未同步：{e}") from e
    if not row:
        return None
    item = MaterialItem(int(row[0]), str(row[1] or ""), str(row[2] or ""),
                        str(row[3] or ""), str(row[4] or ""), str(row[5] or ""))
    all_rows = _quest_rows(item.id)
    # 同一 quest/phase 同一道具可能有多个数量档位（典型：QP 的 10000/20000 桶）；
    # 按 quest 合并期望，避免只取其中一个桶而低估效率。
    by_quest: dict[int, dict] = {}
    for r in all_rows:
        cur = by_quest.get(r["quest_id"])
        if cur is None:
            by_quest[r["quest_id"]] = r
            continue
        cur["expected_per_run"] += r["expected_per_run"]
        cur["drop_count"] += r["drop_count"]
        cur["runs"] = max(cur["runs"], r["runs"])
        cur["ap_per_item"] = cur["consume"] / cur["expected_per_run"] if cur["expected_per_run"] > 0 else 0
    all_rows = list(by_quest.values())
    qualified = [r for r in all_rows if r["runs"] >= int(min_runs)]
    low_sample = not qualified and bool(all_rows)
    rows = qualified or all_rows
    rows.sort(key=lambda r: (r["ap_per_item"], -r["runs"], r["quest_id"]))
    rows = rows[:max(1, int(limit))]
    return {
        "item": item.as_dict(),
        "rows": rows,
        "total_rows": len(all_rows),
        "qualified_rows": len(qualified),
        "low_sample": low_sample,
        "min_runs": int(min_runs),
        "top_n": max(1, int(limit)),
        "drop_region": "JP",
    }

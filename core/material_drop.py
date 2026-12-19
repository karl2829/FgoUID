# -*- coding: utf-8 -*-
"""素材掉落 / 刷本推荐模型（公共 wiki，不读登录快照）。

数据来自 `data/fgo.db`：
  * ``item_names``：Atlas CN 物品名优先（CN 没有的 JP-only 素材回退日文名，标 name_region=JP）；farmable 限制只查询可刷取素材
  * ``material_drop_quests``：日服普通常驻自由本 / 白纸化地球常驻自由本 / 常驻冠位戴冠战（冠位研鑽戦）掉落样本（含 category/enemies）
  * ``quest_names``：优先展示 CN 关卡名/章节（没有则回落契约中的 JP 名）

运行期只读，不联网查掉落；效率口径为 AP / 每次期望获得数量（白纸化/戴冠战另耗风暴罐，见 cost_items）。
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass

from .db import DB_PATH

MIN_RUNS = 100
TOP_N = 5
MATERIAL_DROP_TYPES = ("skillLvUp", "tdLvUp")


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
    farmable: bool = True

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "name_jp": self.name_jp,
            "name_region": self.name_region,
            "type": self.type,
            "icon": self.icon,
            "farmable": bool(self.farmable),
        }


def find_materials(query: str, include_unfarmable: bool = False) -> list[dict]:
    """按素材名查找道具：归一化精确匹配 > 包含匹配 > 按字符顺序近似。

    默认只返回 farmable=1 的可刷取素材；入口层在无结果时可用
    ``include_unfarmable=True`` 复核是否命中了不可刷取道具（圣晶石/圣杯/传承结晶等）。
    """
    q = _norm(query)
    if not q:
        return []
    try:
        con = _conn()
        try:
            rows = list(con.execute(
                "SELECT id,name,name_jp,name_region,type,icon,farmable"
                " FROM item_names ORDER BY id"))
        finally:
            con.close()
    except sqlite3.Error as e:
        raise MaterialDropError(f"素材表未同步：{e}") from e
    items = [MaterialItem(int(r[0]), str(r[1] or ""), str(r[2] or ""),
                          str(r[3] or ""), str(r[4] or ""), str(r[5] or ""),
                          bool(r[6]))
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
    if not include_unfarmable:
        hit = [it for it in hit if it.farmable]
    return [it.as_dict() for it in hit]


SCOPES = ("permanent", "event", "all")
PERMANENT_CATEGORIES = ("free", "white_paper", "crown")


def _quest_rows(item_id: int, scope: str = "permanent") -> list[dict]:
    try:
        con = _conn()
        try:
            rows = list(con.execute(
                "SELECT m.quest_id, m.phase, m.name_jp, m.war_jp, m.spot_jp,"
                " m.consume, m.consume_type, m.runs, m.num, m.drop_count,"
                " m.drop_expected, m.drop_variance,"
                " COALESCE(NULLIF(q.name,''), m.name_jp),"
                " COALESCE(NULLIF(q.war,''), m.war_jp),"
                " m.category, m.enemies, m.consume_items, m.spot_cn,"
                " m.event_name_jp, m.event_start_at, m.event_end_at, m.recommend_lv"
                " FROM material_drop_quests m"
                " LEFT JOIN quest_names q ON q.id = m.quest_id"
                " WHERE m.item_id=? AND m.consume_type IN ('ap','apAndItem')"
                " AND m.consume>0 AND m.drop_expected>0", (int(item_id),)))
        finally:
            con.close()
    except sqlite3.Error as e:
        raise MaterialDropError(f"素材掉落表未同步：{e}") from e
    out = []
    for r in rows:
        try:
            category = str(r[14] or "free")
            if scope == "permanent" and category not in PERMANENT_CATEGORIES:
                continue
            if scope == "event" and category != "event":
                continue
            expected = float(r[10] or 0) * int(r[8] or 0)
            consume = int(r[5] or 0)
            runs = int(r[7] or 0)
            if expected <= 0 or consume <= 0 or runs <= 0:
                continue
            try:
                enemies = json.loads(r[15] or "[]")
            except (TypeError, ValueError):
                enemies = []
            if not isinstance(enemies, list):
                enemies = []
            try:
                consume_items = json.loads(r[16] or "[]")
            except (TypeError, ValueError):
                consume_items = []
            if not isinstance(consume_items, list):
                consume_items = []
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
                "spot_cn": str(r[17] or ""),
                "spot": str(r[17] or r[4] or ""),
                "event_name_jp": str(r[18] or ""),
                "event_start_at": int(r[19] or 0),
                "event_end_at": int(r[20] or 0),
                "recommend_lv": str(r[21] or ""),
                "category": category,
                "enemies": enemies,
                "consume_items": consume_items,
            })
        except (TypeError, ValueError, ZeroDivisionError):
            continue
    return out


# 与 core/quest_config_card.py 的 DROP_CATEGORY_ORDER / _drop_category 保持一致：
# 特殊道具 → 金/银/铜材料 → 秘石/魔石/辉石 → 金/银棋子 → 狗粮 → 其他 → 量子
DROP_CATEGORY_ORDER = {
    "apple": 0, "beast_foot": 1,
    "gold_mat": 2, "silver_mat": 3, "bronze_mat": 4,
    "secret_gem": 5, "magic_gem": 6, "skill_gem": 7,
    "gold_monument": 8, "silver_monument": 9,
    "exp5": 10, "exp4": 11, "exp3": 12,
    "other": 13, "qp": 14,
}


def _drop_category(itype: str, name: str, background: str = "") -> str:
    itype = str(itype or "")
    name = str(name or "")
    bg = str(background or "").lower()
    if itype == "qp":
        return "qp"
    if itype in ("apAdd", "apRecover"):
        return "apple"
    if itype == "commandCardPrmUp" or name.startswith("兽之足迹"):
        return "beast_foot"
    if name.endswith("秘石"):
        return "secret_gem"
    if name.endswith("魔石"):
        return "magic_gem"
    if name.endswith("辉石"):
        return "skill_gem"
    if itype == "tdLvUp" or "金像" in name or "银棋" in name:
        if "金像" in name or "金棋" in name:
            return "gold_monument"
        if "银棋" in name or "银像" in name:
            return "silver_monument"
    if bg == "gold":
        return "gold_mat"
    if bg == "silver":
        return "silver_mat"
    if bg == "bronze":
        return "bronze_mat"
    return "other"


def _other_drops(quest_id: int, phase: int, exclude_item_id: int) -> list[dict]:
    """同一 quest/phase 的其他素材掉落（排除查询素材与 QP；按期望降序去重）。"""
    try:
        con = _conn()
        try:
            rows = list(con.execute(
                "SELECT m.item_id,"
                " COALESCE(NULLIF(i.name,''), i.name_jp, '') AS nm,"
                " i.type, i.icon, i.background, i.drop_priority, i.priority,"
                " MAX(m.drop_expected * m.num) AS exp"
                " FROM material_drop_quests m JOIN item_names i ON i.id=m.item_id"
                " WHERE m.quest_id=? AND m.phase=? AND m.item_id<>?"
                " AND m.consume_type IN ('ap','apAndItem') AND m.drop_expected>0"
                " AND i.type IN ('skillLvUp','tdLvUp')"
                " GROUP BY m.item_id, nm, i.type, i.icon, i.background,"
                " i.drop_priority, i.priority"
                " ORDER BY exp DESC, m.item_id", (int(quest_id), int(phase), int(exclude_item_id))))
        finally:
            con.close()
    except sqlite3.Error as e:
        raise MaterialDropError(f"素材掉落表未同步：{e}") from e
    out = []
    for idx, r in enumerate(rows):
        iid = int(r[0])
        nm = str(r[1] or "")
        if not nm:
            continue
        itype = str(r[2] or "")
        icon = str(r[3] or "")
        background = str(r[4] or "")
        try:
            drop_priority = int(r[5] or 0)
        except (TypeError, ValueError):
            drop_priority = 0
        try:
            priority = int(r[6] or 0)
        except (TypeError, ValueError):
            priority = 0
        try:
            expected = float(r[7] or 0)
        except (TypeError, ValueError):
            expected = 0.0
        cat = _drop_category(itype, nm, background)
        out.append(((
            DROP_CATEGORY_ORDER.get(cat, DROP_CATEGORY_ORDER["other"]),
            -drop_priority, -priority, -expected, idx,
        ), {
            "id": iid, "name": nm, "type": itype, "icon": icon,
        }))
    out.sort(key=lambda pair: pair[0])
    return [item for _, item in out]


def _cost_items(raw: list) -> list[dict]:
    """把契约 consume_items 的 item_id 补成可展示的 CN/JP 道具名。"""
    parsed = []
    for x in raw or []:
        if not isinstance(x, dict):
            continue
        try:
            iid = int(x.get("item_id") or 0)
            amount = int(x.get("amount") or 0)
        except (TypeError, ValueError):
            continue
        if iid > 0 and amount > 0:
            parsed.append((iid, amount))
    if not parsed:
        return []
    try:
        con = _conn()
        try:
            ids = sorted({iid for iid, _ in parsed})
            qs = ",".join("?" for _ in ids)
            rows = con.execute(
                f"SELECT id, COALESCE(NULLIF(name,''), name_jp, '') FROM item_names"
                f" WHERE id IN ({qs})", ids).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        rows = []
    names = {int(r[0]): str(r[1] or "") for r in rows}
    return [{"id": iid, "name": names.get(iid, f"#{iid}"), "amount": amount}
            for iid, amount in parsed]


def load_model(item_id: int, limit: int = TOP_N, min_runs: int = MIN_RUNS,
               scope: str = "permanent") -> dict | None:
    """读某素材的副本 Top N 模型；找不到道具返回 None。

    scope: permanent（默认，常驻自由本/白纸化/常驻戴冠战）、event（当前/未来日服活动）、all（两者合并）。
    """
    if scope not in SCOPES:
        raise ValueError(f"未知范围：{scope}")
    try:
        con = _conn()
        try:
            row = con.execute(
                "SELECT id,name,name_jp,name_region,type,icon,farmable"
                " FROM item_names WHERE id=?", (int(item_id),)).fetchone()
        finally:
            con.close()
    except sqlite3.Error as e:
        raise MaterialDropError(f"素材表未同步：{e}") from e
    if not row:
        return None
    item = MaterialItem(int(row[0]), str(row[1] or ""), str(row[2] or ""),
                        str(row[3] or ""), str(row[4] or ""), str(row[5] or ""),
                        bool(row[6]))
    all_rows = _quest_rows(item.id, scope)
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
    for r in rows:
        r["cost_items"] = _cost_items(r.get("consume_items") or [])
        r["other_drops"] = _other_drops(r["quest_id"], r["phase"], item.id)
    return {
        "item": item.as_dict(),
        "rows": rows,
        "total_rows": len(all_rows),
        "qualified_rows": len(qualified),
        "low_sample": low_sample,
        "min_runs": int(min_runs),
        "top_n": max(1, int(limit)),
        "drop_region": "JP",
        "scope": scope,
    }

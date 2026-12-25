# -*- coding: utf-8 -*-
"""从者素材需求模型（公共 wiki 数据；可选叠加个人持有）。

数据源：
  * ``fgo.db.servant_materials``：fgo-wiki ``data/servant_materials.json`` 的三段素材
    （灵基再临 / 技能强化 / 追加技能强化），每段含 raw ``qp`` 与 ``items``；
  * ``item_names``：道具 CN 名优先/JP 兜底、图标、类型、优先级；
  * ``servant_entities`` / ``servant_cno``：从者名、职阶、星级、图鉴编号。

公共版不读登录快照；个人版由调用方传入 ``holdings``（``itemId -> num``，QP id=1）。
模型只做展示口径：技能/追加小表是单个技能，合计口径见文档 5.3/5.10。
"""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict

from . import class_icons, class_names
from .db import DB_PATH

QP_ID = 1
QP_NAME = "QP"
FACE_URL = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
MSG_UNBOUND = "未绑定账号：以下仅展示公共素材需求。绑定并同步后可按你的持有道具标绿/红。"
MSG_ITEMS_MISSING = ("道具数据未同步：以下仅展示公共素材需求。"
                     "发一次 fgo刷新 后可按你的持有道具标绿/红。")


class ServantMaterialError(RuntimeError):
    """素材需求表/道具表不可用。"""


def _connect() -> sqlite3.Connection:
    try:
        return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    except sqlite3.Error as e:
        raise ServantMaterialError(f"数据库不可用：{e}") from e


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _servant_row(servant_id: str) -> dict | None:
    try:
        con = _connect()
        try:
            row = con.execute(
                "SELECT id,name_cn,name_jp,servant_class,rarity,cn_released"
                " FROM servant_entities WHERE id=?", (str(servant_id),)).fetchone()
            cno_row = con.execute(
                "SELECT cno FROM servant_cno WHERE id=?", (_int(servant_id),)).fetchone()
        finally:
            con.close()
    except sqlite3.Error as e:
        raise ServantMaterialError(f"从者/道具主数据不可用：{e}") from e
    if not row:
        return None
    out = {
        "id": str(row[0]),
        "name": str(row[1] or row[2] or ""),
        "name_jp": str(row[2] or ""),
        "servant_class": str(row[3] or ""),
        "rarity": _int(row[4]),
        "cn_released": _int(row[5]),
        "region": "CN" if _int(row[5]) else "JP",
    }
    if cno_row:
        out["cno"] = _int(cno_row[0])
    return out


def _cno_of(servant_id: str) -> int | None:
    try:
        con = _connect()
        try:
            row = con.execute(
                "SELECT cno FROM servant_cno WHERE id=?", (_int(servant_id),)).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return None
    return _int(row[0]) if row else None


def _contract(servant_id: str) -> dict | None:
    try:
        con = _connect()
        try:
            row = con.execute(
                "SELECT skill_count,append_skill_count,data FROM servant_materials"
                " WHERE servant_id=?", (str(servant_id),)).fetchone()
        finally:
            con.close()
    except sqlite3.Error as e:
        raise ServantMaterialError(f"从者素材需求数据暂未同步：{e}") from e
    if not row:
        return None
    try:
        data = json.loads(row[2] or "{}")
    except (TypeError, ValueError) as e:
        raise ServantMaterialError(f"从者素材需求数据损坏：{servant_id}") from e
    if not isinstance(data, dict):
        data = {}
    return {
        "skill_count": _int(row[0]),
        "append_skill_count": _int(row[1]),
        "ascension": data.get("ascension") or {},
        "skill": data.get("skill") or {},
        "append_skill": data.get("append_skill") or {},
    }


def _item_meta(ids: set[int]) -> dict[int, dict]:
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    try:
        con = _connect()
        try:
            rows = con.execute(
                f"SELECT id,name,name_jp,icon,type,priority FROM item_names"
                f" WHERE id IN ({marks})", tuple(sorted(ids))).fetchall()
        finally:
            con.close()
    except sqlite3.Error as e:
        raise ServantMaterialError(f"道具主数据不可用：{e}") from e
    out: dict[int, dict] = {}
    for rid, name, name_jp, icon, typ, priority in rows:
        out[_int(rid)] = {
            "name": str(name or ""),
            "name_jp": str(name_jp or ""),
            "icon": str(icon or ""),
            "type": str(typ or ""),
            "priority": _int(priority),
        }
    return out


def _tile(iid: int, amount: int, meta: dict[int, dict], holdings: dict[int, int] | None,
          *, is_qp: bool = False, fallback_name: str = "") -> dict:
    info = meta.get(iid) or {}
    if is_qp:
        name = QP_NAME
    else:
        name = str(info.get("name") or info.get("name_jp") or fallback_name or
                   f"未收录道具 #{iid}")
    owned = None
    enough = None
    if holdings is not None:
        owned = _int(holdings.get(iid, 0))
        enough = owned >= amount
    return {
        "id": iid,
        "name": name,
        "amount": int(amount),
        "icon": str(info.get("icon") or ""),
        "type": "qp" if is_qp else str(info.get("type") or ""),
        "priority": _int(info.get("priority")),
        "is_qp": bool(is_qp),
        "owned": owned,
        "enough": enough,
    }


def fmt_qp(value) -> str:
    """QP 简写（与 Mooncell 参考图一致）：1.676亿 / 5440万 / 440万。"""
    n = _int(value)
    if n >= 100_000_000:
        s = f"{n / 100_000_000:.3f}".rstrip("0").rstrip(".")
        return f"{s}亿"
    if n >= 10_000:
        s = f"{n / 10_000:.1f}".rstrip("0").rstrip(".")
        return f"{s}万"
    return f"{n:,}"


def _stage_rows(stages: list, meta: dict[int, dict],
                holdings: dict[int, int] | None) -> tuple[list[dict], dict[str, str]]:
    rows = []
    fallback: dict[str, str] = {}
    for row in stages:
        if not isinstance(row, dict):
            continue
        items = row.get("items") or []
        tiles = []
        for it in items:
            if not isinstance(it, dict):
                continue
            iid = _int(it.get("id"))
            amount = _int(it.get("amount"))
            if iid <= 0 or amount <= 0:
                continue
            fallback[str(iid)] = str(it.get("name") or "")
            tiles.append(_tile(iid, amount, meta, holdings,
                               fallback_name=str(it.get("name") or "")))
        qp = _int(row.get("qp"))
        if qp > 0:
            tiles.append(_tile(QP_ID, qp, meta, holdings, is_qp=True))
        stage = _int(row.get("stage"))
        rows.append({"label": f"{stage}→{stage + 1}", "tiles": tiles})
    return rows, fallback


def _aggregate(sections: list[dict], copies: int = 1,
               fallback: dict[str, str] | None = None) -> tuple[dict[int, int], int, dict[str, str]]:
    totals: dict[int, int] = defaultdict(int)
    names: dict[str, str] = dict(fallback or {})
    total_qp = 0
    for section in sections:
        for row in (section or {}).get("stages") or []:
            if not isinstance(row, dict):
                continue
            for it in row.get("items") or []:
                if not isinstance(it, dict):
                    continue
                iid = _int(it.get("id"))
                amount = _int(it.get("amount"))
                if iid > 0 and amount > 0:
                    totals[iid] += amount * copies
                    names.setdefault(str(iid), str(it.get("name") or ""))
            total_qp += _int(row.get("qp")) * copies
    return dict(totals), total_qp, names


def _sort_key(iid: int, meta: dict[int, dict]) -> tuple:
    info = meta.get(iid) or {}
    typ = str(info.get("type") or "")
    rank = {"tdLvUp": 0, "skillLvUp": 1}.get(typ, 2)
    return rank, _int(info.get("priority"), 9999), iid


def _total_row(totals: dict[int, int], qp: int, meta: dict[int, dict],
               holdings: dict[int, int] | None,
               fallback: dict[str, str] | None = None) -> dict | None:
    if not totals and qp <= 0:
        return None
    tiles = []
    for iid in sorted(totals, key=lambda x: _sort_key(x, meta)):
        tiles.append(_tile(iid, totals[iid], meta, holdings,
                           fallback_name=(fallback or {}).get(str(iid), "")))
    if qp > 0:
        tiles.append(_tile(QP_ID, qp, meta, holdings, is_qp=True))
    return {"label": "总计", "tiles": tiles}


def _has_stages(section: dict | None) -> bool:
    return bool((section or {}).get("stages"))


def _count_text(n: int, unit: str) -> str:
    return f"{n} 个{unit}" if n else f"未知{unit}数"


def _region_note(regions: list[str]) -> str:
    vals = [r for r in regions if r in ("CN", "JP")]
    if not vals:
        return ""
    if all(r == "JP" for r in vals):
        return "素材数据：日服（国服未收录或缺少国服素材字段）"
    if "JP" in vals:
        return "素材数据：国服优先，缺项回退日服"
    return ""


def holdings_from_snapshot(meta: dict | None, profile: dict | None) -> dict[int, int] | None:
    """从个人快照提取素材规划持有：``items_raw`` + QP（base.qp 覆盖 id=1）。

    ``meta.items_raw`` 缺失（旧档）返回 None，由调用方回退公共版；``{}`` 表示已同步且
    没有正数持有道具，返回持有量 0 的映射。
    """
    if not isinstance(meta, dict) or not isinstance(meta.get("items_raw"), dict):
        return None
    out: dict[int, int] = {}
    for key, value in meta["items_raw"].items():
        iid, num = _int(key), _int(value)
        if iid > 0 and num > 0:
            out[iid] = num
    base = (profile or {}).get("base") or {}
    out[QP_ID] = max(0, _int(base.get("qp")))
    return out


def _personal_holdings(holdings: dict | None) -> dict[int, int] | None:
    if holdings is None:
        return None
    out: dict[int, int] = {}
    for key, value in holdings.items():
        iid = _int(key)
        num = _int(value)
        if iid > 0:
            out[iid] = max(0, num)
    return out


def _owner(owner: dict | None) -> dict:
    return dict(owner or {})


def build(servant_id: str, *, row: dict | None = None, holdings: dict | None = None,
          owner: dict | None = None, saved_at: int = 0, personal: bool = False,
          warning: str = "") -> dict:
    """构造素材需求模型；holdings 为 None 时是公共版（不比较持有）。"""
    row = row or _servant_row(str(servant_id))
    if not row:
        return {"missing": True}
    contract = _contract(str(servant_id))
    held = _personal_holdings(holdings)
    skill_count = _int((contract or {}).get("skill_count"))
    append_count = _int((contract or {}).get("append_skill_count"))
    sections_raw = {
        "ascension": (contract or {}).get("ascension") or {},
        "skill": (contract or {}).get("skill") or {},
        "append_skill": (contract or {}).get("append_skill") or {},
    }
    all_ids: set[int] = set()
    for sec in sections_raw.values():
        for stage in (sec.get("stages") or []):
            for it in (stage or {}).get("items") or []:
                iid = _int((it or {}).get("id"))
                if iid > 0:
                    all_ids.add(iid)
    if any((sec.get("stages") or []) for sec in sections_raw.values()):
        all_ids.add(QP_ID)
    meta = _item_meta(all_ids) if all_ids else {}
    sections = []
    regions = []

    asc_rows, asc_names = _stage_rows(sections_raw["ascension"].get("stages") or [],
                                      meta, held)
    asc_total = _aggregate([sections_raw["ascension"]], fallback=asc_names)
    asc_total_row = _total_row(asc_total[0], asc_total[1], meta, held, asc_total[2])
    sections.append({
        "key": "ascension",
        "title": "灵基再临",
        "sub": "从者进化",
        "rows": asc_rows,
        "total": asc_total_row,
        "region": sections_raw["ascension"].get("region") or "",
    })
    regions.append(sections_raw["ascension"].get("region") or "")

    skill_rows, skill_names = _stage_rows(sections_raw["skill"].get("stages") or [],
                                          meta, held)
    skill_total = _aggregate([sections_raw["skill"]], fallback=skill_names)
    skill_total_row = _total_row(skill_total[0], skill_total[1], meta, held, skill_total[2])
    sections.append({
        "key": "skill",
        "title": "技能强化",
        "sub": f"单个技能 · 共 {skill_count} 个" if skill_count else "单个技能",
        "rows": skill_rows,
        "total": skill_total_row,
        "region": sections_raw["skill"].get("region") or "",
    })
    regions.append(sections_raw["skill"].get("region") or "")

    combined = None
    if _has_stages(sections_raw["ascension"]) and _has_stages(sections_raw["skill"]):
        comb_items: dict[int, int] = defaultdict(int)
        for iid, amount in asc_total[0].items():
            comb_items[iid] += amount
        for iid, amount in skill_total[0].items():
            comb_items[iid] += amount * max(0, skill_count)
        comb_qp = asc_total[1] + skill_total[1] * max(0, skill_count)
        combined = _total_row(dict(comb_items), comb_qp, meta, held,
                             {**asc_total[2], **skill_total[2]})
    sections.append({
        "key": "combined",
        "title": "再临与技能总计",
        "sub": (f"灵基再临 + {skill_count} 个技能" if skill_count
                else "灵基再临 + 技能"),
        "rows": [],
        "total": combined,
        "region": "",
        "empty": "" if combined else "素材数据不完整，无法合算",
    })

    append_rows, append_names = _stage_rows(sections_raw["append_skill"].get("stages") or [],
                                            meta, held)
    append_total = _aggregate([sections_raw["append_skill"]], fallback=append_names)
    append_total_row = _total_row(append_total[0], append_total[1], meta, held,
                                  append_total[2])
    sections.append({
        "key": "append_skill",
        "title": "追加技能强化",
        "sub": (f"单个追加技能 · 当前 {append_count} 个" if append_count
                else "单个追加技能"),
        "rows": append_rows,
        "total": append_total_row,
        "region": sections_raw["append_skill"].get("region") or "",
    })
    regions.append(sections_raw["append_skill"].get("region") or "")

    cno = row.get("cno")
    if cno is None:
        cno = _cno_of(str(servant_id))
    servant = {
        "id": str(row.get("id") or servant_id),
        "name": str(row.get("name") or ""),
        "name_jp": str(row.get("name_jp") or ""),
        "servant_class": str(row.get("servant_class") or ""),
        "rarity": _int(row.get("rarity")),
        "cno": cno,
        "class_name": class_names.class_cn(row.get("servant_class") or ""),
        "class_icon": class_icons.icon_name(row.get("servant_class"),
                                             row.get("rarity")),
        "face": f"face_{servant_id}.png",
        "face_url": FACE_URL.format(servant_id),
        "jp_only": bool(row.get("region") == "JP" and not row.get("cn_released")),
    }
    has_material = any(sec["rows"] or sec["total"] for sec in sections[:2] + sections[3:])
    return {
        "missing": False,
        "has_material": has_material,
        "personal": bool(personal),
        "personal_ready": held is not None,
        "warning": str(warning or ""),
        "owner": _owner(owner),
        "saved_at": _int(saved_at),
        "servant": servant,
        "skill_count": skill_count,
        "append_skill_count": append_count,
        "sections": sections,
        "region_note": _region_note(regions),
        "personal_note": ("绿=持有足够 · 红=持有不足（按当前格需求）"
                          if held is not None else ""),
    }


def _tile_text(tile: dict, personal: bool) -> str:
    if tile.get("is_qp"):
        base = f"QP {fmt_qp(tile.get('amount'))}"
    else:
        base = f"{tile.get('name')} ×{_int(tile.get('amount')):,}"
    if personal:
        owned = _int(tile.get("owned"))
        mark = "✓" if tile.get("enough") else "✗"
        shown = fmt_qp(owned) if tile.get("is_qp") else f"{owned:,}"
        base += f"（持{shown}{mark}）"
    return base


def _row_text(row: dict, personal: bool) -> str:
    tiles = [t for t in row.get("tiles") or [] if isinstance(t, dict)]
    return " ｜ ".join(_tile_text(t, personal) for t in tiles) or "—"


def format_text(model: dict) -> str:
    """文字降级；与卡片同源。"""
    if not model or model.get("missing"):
        return "未找到从者素材数据。"
    sv = model.get("servant") or {}
    title = "从者素材规划" if model.get("personal") else "从者素材需求"
    tail = []
    if sv.get("jp_only"):
        tail.append("日服先行")
    if model.get("personal") and not model.get("personal_ready"):
        tail.append("仅公共素材")
    head = f"{title}：{sv.get('name') or '未知从者'}"
    meta = []
    if sv.get("cno") is not None:
        meta.append(f"No.{sv['cno']}")
    if sv.get("rarity"):
        meta.append(f"{sv['rarity']}★")
    if sv.get("class_name"):
        meta.append(str(sv["class_name"]))
    if meta:
        head += "（" + " · ".join(meta) + "）"
    if tail:
        head += " · " + " / ".join(tail)
    lines = [head]
    if model.get("region_note"):
        lines.append(str(model["region_note"]))
    if model.get("warning"):
        lines.append(str(model["warning"]))
    if not model.get("has_material"):
        lines.append("该从者暂无素材需求数据。")
        return "\n".join(lines)
    personal = bool(model.get("personal_ready"))
    for sec in model.get("sections") or []:
        sub = sec.get("sub") or ""
        lines.append(f"【{sec.get('title')}】" + (f"（{sub}）" if sub else ""))
        if sec.get("rows"):
            for row in sec["rows"]:
                lines.append(f"{row.get('label')}：{_row_text(row, personal)}")
        if sec.get("total"):
            lines.append(f"总计：{_row_text(sec['total'], personal)}")
        elif sec.get("empty"):
            lines.append(str(sec["empty"]))
        else:
            lines.append("暂无素材需求数据")
    if personal:
        lines.append("说明：每格按该格需求量比较；总计行按该表合计比较；不扣减其他格消耗。")
    return "\n".join(lines)

# -*- coding: utf-8 -*-
"""我的羁绊：从汇总档 ``meta["bonds"]``（每次同步时从登录快照存下的羁绊等级）
出一张排行卡。

规则：
  * 头像右上角显示当前羁绊/上限（如 ``11/12``；普通从者上限 = 10 + 梦火次数，最高 16；
    玛修（800100）上限按 ``5 + friendshipExceedCount`` 计算，最高 16）
  * 默认只看羁绊 10 及以上（从者羁绊礼装的门槛）
  * ``全部`` 看所有有羁绊记录的从者，按羁绊降序只展示前 ``MAX_ROWS`` 位
  * 按职阶筛选：剑 / 弓 / 枪 / 骑 / 术 / 杀 / 狂 / 盾 / 额外 都认
  * 行内按羁绊等级分段：羁绊 15 → 1，同档内稀有度高、名字靠前的在前
"""
from __future__ import annotations

from .db import _conn

MIN_RANK = 10          # 默认展示门槛（羁绊礼装）
MAX_ROWS = 200         # 全部模式最多展示多少位；超出提示省略
FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"

EXTRA_CLS = {"ruler", "avenger", "alterego", "mooncancer", "foreigner",
             "pretender", "beast", "shielder"}
CLS_CN = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "avenger": "复仇者",
    "alterego": "他人格", "mooncancer": "月之癌", "foreigner": "降临者",
    "pretender": "伪装者", "beast": "兽",
}
CLS_ORDER = {k: i for i, k in enumerate(
    ("saber", "archer", "lancer", "rider", "caster", "assassin", "berserker",
     "shielder", "ruler", "avenger", "mooncancer", "alterego", "foreigner",
     "pretender", "beast"))}


def parse_args(text: str) -> tuple[str, bool]:
    """「术 全部」→ ("caster", True)；「全部」→ ("", True)。"""
    from .bond_rank import parse_class

    t = (text or "").strip()
    show_all = "全部" in t or t.strip() in ("全", "所有")
    t = t.replace("全部", " ").strip()
    if not t:
        return "", show_all
    return parse_class(t), show_all


def _servant_rows(ids: list[int]) -> dict[int, dict]:
    if not ids:
        return {}
    out: dict[int, dict] = {}
    try:
        con = _conn()
        try:
            q = ",".join("?" * len(ids))
            for r in con.execute(
                    f"SELECT id, name_cn AS name, servant_class, rarity FROM servant_entities"
                    f" WHERE cn_released=1 AND id IN ({q})", [str(i) for i in ids]):
                out[int(r[0])] = {
                    "svt_id": int(r[0]), "name": r[1] or "",
                    "cls": str(r[2] or "").lower(), "rarity": int(r[3] or 0),
                }
        finally:
            con.close()
    except Exception:
        return {}
    return out


def build(meta: dict | None, cls_key: str = "", show_all: bool = False,
          limit: int = MAX_ROWS, saved_at: int = 0,
          owner: dict | None = None) -> dict:
    """汇总档 → 羁绊一览模型；``meta`` 里没有 bonds 时返回 {"missing": True}。"""
    meta = meta or {}
    bonds = meta.get("bonds")
    if bonds is None:
        return {"missing": True}
    exceed_map = meta.get("bonds_exceed")
    if not isinstance(exceed_map, dict):
        exceed_map = {}
    ids = []
    ranks: dict[int, int] = {}
    for k, v in bonds.items():
        try:
            sid, rank = int(k), int(v or 0)
        except (TypeError, ValueError):
            continue
        if rank > 0:
            ids.append(sid)
            ranks[sid] = rank
    info = _servant_rows(ids)
    rows = []
    for sid, rank in ranks.items():
        meta_row = info.get(sid)
        if not meta_row or not meta_row.get("name"):
            continue                      # 库里没有的从者（新从者未同步）跳过
        # friendshipExceedCount：普通从者上限 = 10 + 次数；玛修的主线/突破上限
        # 在官方响应里以 5 为基数计数（实测 count=8 时游戏为 13/13），
        # 直接用 10+次数会多出 4 级（13/13 被显示成 13/15）。
        # 当前最高羁绊上限为 16（11 周年开放 Lv.16，梦火 + 大梦火）。
        # 旧档没存该字段时不猜，只显示当前等级（需要 fgo刷新 补数据）。
        rank_max = None
        raw_ex = exceed_map.get(str(sid))
        if raw_ex is not None:
            try:
                ex = max(0, int(raw_ex))
                base = 5 if sid == 800100 else 10
                rank_max = min(16, base + ex)
                if rank_max < rank:
                    rank_max = rank
            except (TypeError, ValueError):
                rank_max = None
        rows.append({**meta_row, "rank": rank, "rank_max": rank_max})
    if cls_key == "extra":
        rows = [r for r in rows if r["cls"] in EXTRA_CLS]
    elif cls_key:
        rows = [r for r in rows if r["cls"] == cls_key]
    all_rows = rows
    if not show_all:
        rows = [r for r in rows if r["rank"] >= MIN_RANK]
    rows.sort(key=lambda r: (-r["rank"], -r["rarity"], r["name"]))
    total = len(rows)
    capped = total > limit
    rows = rows[:limit]

    groups: list[dict] = []
    for r in rows:
        if not groups or groups[-1]["rank"] != r["rank"]:
            groups.append({"rank": r["rank"], "items": []})
        groups[-1]["items"].append({
            "svt_id": r["svt_id"], "name": r["name"], "rarity": r["rarity"],
            "cls": r["cls"] or "", "cls_cn": CLS_CN.get(r["cls"], r["cls"] or "—"),
            "face": f"face_{r['svt_id']}.png", "face_url": FACE.format(r["svt_id"]),
            "rank": r["rank"], "rank_max": r["rank_max"],
            # 羁绊 10 解锁羁绊礼装；10 以上是「羁绊上限突破」
            "bond_ce": r["rank"] >= 10,
        })

    max_rank = max((r["rank"] for r in rows), default=0)
    ten_plus_rows = [r for r in all_rows if r["rank"] >= MIN_RANK]
    # 未满统计跟随当前展示列表：默认只有 10+，全部模式含低羁绊的所有列出从者
    ten_plus_unfull = sum(
        1 for r in rows
        if r.get("rank_max") is not None and r["rank"] < int(r["rank_max"]))
    return {
        "missing": False,
        "groups": groups,
        "total": total,
        "shown": len(rows),
        "capped": capped,
        "limit": limit,
        "owned": len(all_rows),
        "ten_plus": len(ten_plus_rows),
        "ten_plus_unfull": ten_plus_unfull,
        "max_rank": max_rank,
        "cls_key": cls_key,
        "cls_cn": ("额外职阶" if cls_key == "extra"
                   else CLS_CN.get(cls_key, cls_key or "")),
        "show_all": show_all,
        "saved_at": int(saved_at or 0),
        "owner": owner or {},
    }


def text(model: dict) -> str:
    """不出图时的文字版。"""
    if not model or model.get("missing"):
        return "还没有羁绊数据，先发一次 fgo刷新。"
    if not model["groups"]:
        return ("还没有羁绊 10 及以上的从者。\n"
                "发 fgo我的羁绊 全部 看所有有羁绊记录的从者。")
    who = model.get("owner") or {}
    head = (f"{who.get('name') or '未知御主'}　UID {who.get('uid') or '未知'}"
            if who else "")
    lines = [head] if head else []
    lines.append(f"从者羁绊（{'全部' if model['show_all'] else '羁绊 10+'}）"
                 f"{model['cls_cn'] + '　' if model['cls_cn'] else ''}"
                 f"{model['shown']}/{model['total']} 位"
                 f"　·　羁绊未满 {int(model.get('ten_plus_unfull') or 0)} 位")
    for g in model["groups"]:
        names = "、".join(x["name"] for x in g["items"][:10])
        more = f" 等 {len(g['items'])} 位" if len(g["items"]) > 10 else ""
        lines.append(f"羁绊 {g['rank']}｜{names}{more}")
    if model["capped"]:
        lines.append(f"（只展示前 {model['limit']} 位，可按职阶缩小范围）")
    return "\n".join(lines)

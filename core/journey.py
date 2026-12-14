# -*- coding: utf-8 -*-
"""旅程记录：把登录快照压成一张「个人旅程」卡所需的数据。

官方小程序「旅程记录」页的数据都来自 ``topLogin``，但有两类字段不能直接搬：
  * 持有/百级只数 `userSvt`（box）里的真实从者，灵基保管室不重复计；
  * 主线要拿 `userQuest` 的 clearNum 去 `quest_names` 里找最新章节。

所以本模块在同步时算一次，结果写进 ``model["journey"]``；渲染只读模型，不再碰原始 rep。
"""
from __future__ import annotations

from .db import _conn
from .nickname import plain as _nick_plain

FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
MAIN_MAX_ID = 10_000_000          # 主线任务 id < 1000 万；94xxxxxx 是活动 main


def _int(v, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _real_servants() -> dict[int, tuple[int, str]]:
    """fgo.db 里的真实从者：id → (稀有度, 中文名)。"""
    con = _conn()
    try:
        return {
            int(r["id"]): (int(r["rarity"] or 0), str(r["name_cn"] or ""))
            for r in con.execute("SELECT id, rarity, name_cn FROM servant_entities")
        }
    finally:
        con.close()


def _merge(rows, real: dict[int, tuple[int, str]]) -> tuple[dict[int, int], dict[int, int]]:
    """同一 svtId 多副本行 → 最高等级 / 最高宝具等级；敌方/NPC（不在 DB）直接丢掉。"""
    lv: dict[int, int] = {}
    np: dict[int, int] = {}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        sid = _int(r.get("svtId"))
        if not sid or sid not in real:
            continue
        lv[sid] = max(lv.get(sid, 0), _int(r.get("lv")))
        np[sid] = max(np.get(sid, 0), _int(r.get("treasureDeviceLv1")))
    return lv, np


def _quest_rows(ids: list[int]) -> dict[int, dict]:
    out: dict[int, dict] = {}
    if not ids:
        return out
    con = _conn()
    try:
        for i in range(0, len(ids), 400):
            chunk = ids[i:i + 400]
            marks = ",".join("?" * len(chunk))
            for r in con.execute(
                    f"SELECT id, name, type, war, war_id FROM quest_names "
                    f"WHERE id IN ({marks})", chunk):
                out[int(r["id"])] = {
                    "name": r["name"] or "",
                    "type": r["type"] or "",
                    "war": (r["war"] or "").replace("\n", " ").strip(),
                    "war_id": _int(r["war_id"]),
                }
    finally:
        con.close()
    return out


def _main_story(rep: dict) -> tuple[dict, list[dict]]:
    """已通关主线里 questId 最大的一条 + 前三候选（诊断/核对用）。"""
    cleared: list[int] = []
    for r in rep.get("userQuest") or []:
        if not isinstance(r, dict):
            continue
        qid = _int(r.get("questId"))
        if qid and qid < MAIN_MAX_ID and _int(r.get("clearNum")) > 0:
            cleared.append(qid)
    cleared = sorted(set(cleared), reverse=True)
    rows = _quest_rows(cleared)
    cands = [(rows[qid]["war_id"], qid, rows[qid]) for qid in cleared
             if qid in rows and rows[qid]["type"] == "main"]
    # 按章节顺序（war_id）排，而不是 questId：4000600「终章_序」的 id 更大，
    # 但它的 war_id 还是 Ordeal Call（401），官方页仍显示奏章Ⅳ（405）。
    cands.sort(key=lambda x: (x[0], x[1]), reverse=True)
    top = [{"quest_id": qid, "name": ent["name"], "war": ent["war"]}
           for _, qid, ent in cands[:3]]
    main = top[0] if top else {}
    return main, top


def _push(rep: dict, model: dict, meta: dict, real: dict[int, tuple[int, str]],
          all_np: dict[int, int], all_lv: dict[int, int]) -> dict:
    ug = (rep.get("userGame") or [{}])[0] or {}
    old = model.get("push") or {}
    # card_model 已经把 pushUserSvtId（userSvt.id）解析成 svtId；优先用它。
    sid = _int(old.get("svt_id"))
    if not sid:
        raw_id = str(ug.get("pushUserSvtId") or ug.get("favoriteUserSvtId") or "")
        for r in (rep.get("userSvt") or []):
            if str(r.get("id") or "") == raw_id:
                sid = _int(r.get("svtId"))
                break
    if not sid:
        sid = _int(ug.get("pushUserSvtId") or ug.get("favoriteUserSvtId"))
    if not sid:
        return {}
    rows = [r for r in (rep.get("userSvt") or []) if _int(r.get("svtId")) == sid]
    lv = max([_int(r.get("lv")) for r in rows] + [_int(old.get("lv")), all_lv.get(sid, 0)])
    np = max([_int(r.get("treasureDeviceLv1")) for r in rows] + [all_np.get(sid, 0)])
    bond = _int((meta.get("bonds") or {}).get(str(sid)))
    name = str(old.get("name") or (real.get(sid, (0, ""))[1] or ""))
    return {
        "svt_id": sid,
        "name": name,
        "lv": lv,
        "bond": bond,
        "np": np,
        "face": f"face_{sid}.png",
        "face_url": str(old.get("face_url") or FACE.format(sid)),
    }


def build(rep: dict, model: dict | None = None, meta: dict | None = None) -> dict:
    """登录快照 → ``model["journey"]``；DB 读不到时计数给 None（卡片显示「—」）。"""
    rep = rep or {}
    model = model or {}
    meta = meta or {}

    try:
        real = _real_servants()
    except Exception:
        real = {}

    box, box_np = _merge(rep.get("userSvt"), real)
    storage, storage_np = _merge(rep.get("userSvtStorage"), real)
    union = dict(box)
    for sid, lv in storage.items():
        union[sid] = max(union.get(sid, 0), lv)
    all_np = dict(box_np)
    for sid, n in storage_np.items():
        all_np[sid] = max(all_np.get(sid, 0), n)

    if real:
        five_box = sum(1 for sid in box if real[sid][0] == 5)
        five_union = sum(1 for sid in union if real[sid][0] == 5)
        lv100_box = sum(1 for lv in box.values() if lv >= 100)
        lv100_union = sum(1 for lv in union.values() if lv >= 100)
        owned = len(box)
        bond10 = sum(1 for k, v in (meta.get("bonds") or {}).items()
                     if _int(k) in real and _int(v) >= 10)
    else:
        five_box = five_union = lv100_box = lv100_union = owned = bond10 = None

    main, main_top = _main_story(rep)
    push = _push(rep, model, meta, real, all_np, union)

    box_uniq = {_int(r.get("svtId")) for r in (rep.get("userSvt") or []) if isinstance(r, dict)}
    storage_uniq = {_int(r.get("svtId")) for r in (rep.get("userSvtStorage") or []) if isinstance(r, dict)}
    box_uniq.discard(0)
    storage_uniq.discard(0)

    return {
        "v": 1,
        "owned": owned,
        "lv100": lv100_box,
        "bond10": bond10,
        "five_owned": five_box,
        "main": main,
        "push": push,
        "grand_n": len(model.get("grand") or []),
        "diag": {
            "box_rows": len(rep.get("userSvt") or []),
            "box_uniq": len(box_uniq),
            "box_real": len(box),
            "storage_rows": len(rep.get("userSvtStorage") or []),
            "storage_uniq": len(storage_uniq),
            "storage_real": len(storage),
            "union_real": len(union),
            "five_box": five_box,
            "five_union": five_union,
            "lv100_box": lv100_box,
            "lv100_union": lv100_union,
            "bond10": bond10,
            "main_top": main_top,
            "push_bond": push.get("bond"),
            "push_np": push.get("np"),
        },
    }


def text(model: dict, meta: dict | None = None) -> str:
    """渲染器不可用时的文字降级。"""
    model = model or {}
    j = model.get("journey") or {}
    meta = meta or {}
    name = _nick_plain(model.get("name") or "未知御主")
    lines = ["【FGO 旅程记录】", f"{name}　Lv.{model.get('lv', '?')}　"
             f"ID {model.get('friend_code') or '未知'}"]
    login = _int(model.get("login_days"))
    seq = _int(model.get("seq_days"))
    lines.append(f"启程　{model.get('start') or '未知'}　"
                 f"累计登录 {login:,} 天　连续登录 {seq:,} 天")
    if not j:
        lines.append("旅程数据是旧版快照：发 fgo刷新 后可查看持有/百级/主线。")
        return "\n".join(lines)
    owned = j.get("owned")
    lv100 = j.get("lv100")
    five = j.get("five_owned", model.get("five_owned"))
    bond10 = j.get("bond10")
    if bond10 is None:
        try:
            bond10 = sum(1 for v in (meta.get("bonds") or {}).values() if _int(v) >= 10)
        except Exception:
            bond10 = None
    lines.append(f"从者　五星 {five if five is not None else '—'}　"
                 f"百级 {lv100 if lv100 is not None else '—'}　"
                 f"持有 {owned if owned is not None else '—'}　"
                 f"十绊 {bond10 if bond10 is not None else '—'}")
    p = j.get("push") or {}
    if p:
        lines.append(f"推荐从者　{p.get('name') or '未知'}　Lv.{p.get('lv') or '?'}　"
                     f"羁绊 {p.get('bond', 0)}　宝具 {p.get('np') or '—'}")
    main = j.get("main") or {}
    war = str(main.get("war") or "")
    parts = war.split()
    if len(parts) >= 3:
        war = " ".join(parts[:2])
    lines.append("主线　当前通关至 " + (war or "未知"))
    lines.append(f"冠位编队　{j.get('grand_n', 0)} 席")
    lines.append("数据截至上次同步；发 fgo刷新 可更新。")
    return "\n".join(lines)

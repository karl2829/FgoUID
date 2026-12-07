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


# 性别 → 两个池子各收哪些（性别不明两边都算）
POOL_GENDER = {
    "wife": ("女性", "不明"),
    "husband": ("男性", "不明"),
}


def _pool(kind: str = "wife") -> list[dict]:
    """候选池：有卡片数据的国服从者。

    老婆池 = 女性 + 不明；老公池 = 男性 + 不明（都排除不可获得的剧情从者）。
    """
    want = POOL_GENDER.get(kind) or POOL_GENDER["wife"]
    marks = ",".join("?" * len(want))
    con = _conn()
    try:
        rows = con.execute(
            """SELECT s.id, s.name_cn AS name, s.servant_class, s.rarity
                 FROM servant_entities s JOIN servant_card_entities c ON c.id = s.id
                WHERE s.cn_released = 1 AND c.current_data IS NOT NULL
                  AND COALESCE(s.gacha, '') <> '不可获得'
                  AND COALESCE(s.gender, '不明') IN (%s)
             ORDER BY CAST(s.id AS INTEGER)""" % marks,
            want,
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


def today_waifu(user_id: str, day: str | None = None,
                kind: str = "wife") -> dict | None:
    """同一用户同一天固定同一个人；最近 KEEP 天不重复。

    先按 (uid, 日期) 算一个确定性下标；如果正好撞上最近几天抽过的，
    就顺着池子往后挪（仍然是确定性的，同一天多次查询结果一致）。
    """
    day = day or date.today().isoformat()
    pool = _pool(kind)
    if not pool:
        return None

    key = f"{user_id}:{kind}"
    hist = _load_hist()
    mine = hist.get(key) or []
    # 排除「最近 KEEP 天」时要把今天自己那条剔掉，否则同一天第二次查询会换人
    recent = {r.get("id") for r in mine[-KEEP:]
              if r.get("id") and r.get("day") != day}

    seed = f"{user_id}:{day}:{kind}:{SALT}".encode("utf-8")
    base = int(hashlib.sha1(seed).hexdigest(), 16) % len(pool)
    pick = pool[base]
    for off in range(1, min(len(pool), 50)):
        if pick["id"] not in recent or len(recent) >= len(pool):
            break
        pick = pool[(base + off) % len(pool)]

    # 记录（同一天重复查询不重复追加）
    mine = [r for r in mine if r.get("day") != day]
    mine.append({"day": day, "id": pick["id"], "name": pick["name"]})
    hist[key] = mine[-KEEP:]
    try:
        _save_hist(hist)
    except Exception:
        pass

    pick["date"] = day
    pick["pool"] = len(pool)
    pick["kind"] = kind
    return pick


def format_waifu(pick: dict) -> str:
    from .stars import text as _star_text

    stars = _star_text(pick.get("rarity"))
    title = "今日老公" if pick.get("kind") == "husband" else "今日老婆"
    return (
        f"【{title}】{pick['date']}\n"
        f"{pick['name']} {stars} {pick['servant_class']}\n"
        f"（从 {pick['pool']} 位里抽的，最近 {KEEP} 天不重复）"
    )

# -*- coding: utf-8 -*-
"""抽卡排行：本群玩家 → 累计出货率榜（欧/非）。

只读已落盘的汇总档（``userprofile.load``）：不读逐抽明细、不重新同步。
本群成员来自 GsCore ``coreuser`` 表（在该群发过言的 QQ），由 ``__init__.py``
读取后传入；插件不另存群成员关系，也拿不到从没和机器人互动过的潜水成员。
"""
from __future__ import annotations

import time

from . import nickname, profile_store, rating, userprofile

MIN_DRAWS = 3000      # 入榜门槛：总抽数严格大于 3000（含福袋）
TOP_N = 10            # 榜单展示前 10；自己不在前 10 时额外补一行


def _row(qq: str, uid: str, model: dict) -> dict:
    rate = float(model.get("rate") or 0)
    tier, _, _ = rating.rating(rate)
    color = rating.progressive(rate)
    stroke_color, stroke_w = rating.stroke(rate)
    shine = rating.shine(rate)
    raw_name = str(model.get("name") or "未知御主")
    return {
        "qq": str(qq),
        "uid": str(uid),                       # 身份键：与 profile_store 绑定一致
        "code": str(model.get("friend_code") or uid),   # 展示用游戏 UID
        "name": raw_name,
        "name_text": nickname.plain(raw_name),
        "draws": int(model.get("draws") or 0),
        "rate": rate,
        "avg": float(model.get("avg") or 0),
        "five": int(model.get("coll_five") or 0),
        "tier": tier,
        "color": color,
        "stroke": stroke_color,
        "stroke_w": stroke_w,
        "shine": shine,
        "rank": 0,
        "me": False,
        "gap_before": False,
    }


def build(gid: str, mode: str = "欧", me_uid: str | None = None,
          member_qqs: set[str] | None = None) -> dict:
    """本群排行榜模型。

    member_qqs = 本群出现过的 QQ（GsCore coreuser），只保留有 FGOUID 绑定的；
    mode = 欧（出货率高→低）/ 非（低→高）。
    """
    gid = str(gid or "")
    desc = str(mode or "") == "非"
    members = {str(qq) for qq in (member_qqs or set())}

    rows: list[dict] = []
    below: list[int] = []
    no_model = 0
    bound = 0
    for qq in members:
        uid = profile_store.uid_of(qq)
        if not uid:
            continue
        bound += 1
        model = userprofile.load(uid)
        if not model:
            no_model += 1
            continue
        draws = int(model.get("draws") or 0)
        rate = float(model.get("rate") or 0)
        if draws <= MIN_DRAWS or not (0 < rate < 100):
            below.append(draws)
            continue
        rows.append(_row(qq, uid, model))

    if desc:
        rows.sort(key=lambda r: (r["rate"], -r["draws"], r["uid"]))
    else:
        rows.sort(key=lambda r: (-r["rate"], -r["draws"], r["uid"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
        r["me"] = bool(me_uid) and r["uid"] == str(me_uid)

    shown = rows[:TOP_N]
    me_row = next((r for r in rows if r["me"]), None)
    if me_row and me_row["rank"] > TOP_N:
        me_row = dict(me_row)
        me_row["gap_before"] = True
        shown = shown + [me_row]

    return {
        "gid": gid,
        "mode": "非" if desc else "欧",
        "members": bound,
        "eligible": len(rows),
        "below": len(below),
        "below_max": max(below) if below else 0,
        "no_model": no_model,
        "rows": shown,
        "me_rank": int(me_row["rank"]) if me_row else 0,
        "truncated": max(0, len(rows) - len(shown)),
        "generated_at": int(time.time()),
    }


def text(data: dict) -> str:
    """文字降级：出图关闭/渲染失败时用。"""
    members = int(data.get("members") or 0)
    if not data.get("rows"):
        if not members:
            return ("本群还没有排行数据。\n"
                    "群友在本群发送任意 fgo 指令（如 fgo刷新 / fgo抽卡记录）即可加入排行。")
        bits = []
        if int(data.get("below_max") or 0):
            bits.append(f"当前最高 {int(data['below_max']):,} 抽")
        if int(data.get("no_model") or 0):
            bits.append(f"{int(data['no_model'])} 位数据待刷新")
        return (f"本群识别到 {members} 位已绑定玩家，但还没有总抽数 > {MIN_DRAWS} 的可统计玩家。\n"
                + "；".join(bits) + ("。" if bits else ""))

    lines = [f"抽卡群排行 · {data.get('mode') or '欧'}"
             f"（本群 {members} 位已绑定，总抽数 > {MIN_DRAWS}）", "──────"]
    for r in data.get("rows") or []:
        me = " ←你" if r.get("me") else ""
        lines.append(
            f"{int(r.get('rank') or 0):>2}. {r.get('name_text') or r.get('name')}"
            f"　UID {r.get('code')}　出货率 {float(r.get('rate') or 0):.2f}%"
            f"　平均 {float(r.get('avg') or 0):.1f} 抽/五星"
            f"　总抽数 {int(r.get('draws') or 0):,}{me}")
    if data.get("truncated"):
        lines.append(f"……还有 {int(data['truncated'])} 位达标，未展示")
    if data.get("below"):
        lines.append(f"另有 {int(data['below'])} 位未满 {MIN_DRAWS} 抽")
    return "\n".join(lines)

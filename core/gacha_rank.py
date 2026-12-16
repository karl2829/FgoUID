# -*- coding: utf-8 -*-
"""抽卡排行：本群玩家 → 累计出货率榜（欧/非）。

只读已落盘的汇总档（``userprofile.load``）：不读逐抽明细、不重新同步。
本群成员来自 GsCore ``coreuser`` 表（在该群发过言的 QQ），由 ``__init__.py``
读取后传入；插件不另存群成员关系，也拿不到从没和机器人互动过的潜水成员。
显示名一律用 QQ 昵称（不用游戏内昵称），避免游戏昵称颜色干扰等级色。
"""
from __future__ import annotations

import time

from . import profile_store, rating, userprofile

MIN_DRAWS = 3000      # 入榜门槛：总抽数严格大于 3000（含福袋）
TOP_N = 10            # 榜单展示前 10；自己不在前 10 时在底部单独补一行


def _row(qq: str, uid: str, model: dict, qq_name: str) -> dict:
    rate = float(model.get("rate") or 0)
    tier, _, color = rating.rating(rate)
    tier_style = rating.style(rate)
    name = str(qq_name or "").strip() or f"群友{str(qq)[-4:]}"
    return {
        "qq": str(qq),
        "uid": str(uid),                       # 身份键：与 profile_store 绑定一致
        "code": str(model.get("friend_code") or str(uid).split(":")[-1]),  # 展示用游戏 UID
        "name": name,
        "name_text": name,
        "draws": int(model.get("draws") or 0),
        "rate": rate,
        "avg": float(model.get("avg") or 0),
        "five": int(model.get("coll_five") or 0),
        "tier": tier,
        "color": color,
        "style": tier_style,
        "rank": 0,
        "me": False,
    }


def build(gid: str, mode: str = "欧", me_uid: str | None = None,
          members: dict[str, str] | None = None,
          me_qq: str | None = None) -> dict:
    """本群排行榜模型。

    members = 本群出现过的 QQ → QQ 昵称（GsCore coreuser）；
    me_uid  = 发指令人绑定的 UID（没绑定时 None），用于「你的排名」；
    mode    = 欧（出货率高→低）/ 非（低→高）。
    """
    gid = str(gid or "")
    desc = str(mode or "") == "非"
    members = {str(qq): str(name or "") for qq, name in (members or {}).items()}
    me_uid = str(me_uid) if me_uid else ""
    me_qq = str(me_qq or "")

    rows: list[dict] = []
    below: list[int] = []
    no_model = 0
    bound = 0
    me_found = False
    me_name = ""
    me_draws = 0
    me_has_model = False
    for qq, qname in members.items():
        uid = profile_store.uid_of(qq)
        if not uid:
            continue
        bound += 1
        is_me = bool(me_uid) and str(uid) == me_uid
        if is_me:
            me_found = True
            me_name = qname
            me_qq = qq
        model = userprofile.load(uid)
        if not model:
            no_model += 1
            continue
        draws = int(model.get("draws") or 0)
        rate = float(model.get("rate") or 0)
        if is_me:
            me_has_model = True
            me_draws = draws
        if draws <= MIN_DRAWS or not (0 < rate < 100):
            below.append(draws)
            continue
        row = _row(qq, uid, model, qname)
        row["me"] = is_me
        rows.append(row)

    if desc:
        rows.sort(key=lambda r: (r["rate"], -r["draws"], r["uid"]))
    else:
        rows.sort(key=lambda r: (-r["rate"], -r["draws"], r["uid"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i

    shown = rows[:TOP_N]
    me_row = next((r for r in rows if r["me"]), None)

    self_info: dict | None = None
    if not me_uid:
        self_info = {"kind": "unbound", "qq": me_qq}
    elif me_row and me_row["rank"] > TOP_N:
        self_info = dict(me_row)
        self_info["kind"] = "rank"
    elif me_row:
        self_info = None            # 在前 10，行内已高亮
    elif not me_found:
        self_info = {"kind": "not_in_group", "qq": me_qq, "name": me_name}
    elif not me_has_model:
        self_info = {"kind": "no_data", "qq": me_qq, "name": me_name}
    else:
        self_info = {"kind": "unqualified", "qq": me_qq,
                     "name": me_name, "draws": me_draws}

    hidden = len(rows) - len(shown)
    if self_info and self_info.get("kind") == "rank":
        hidden -= 1                 # 自己已在底部单独一行
    return {
        "gid": gid,
        "mode": "非" if desc else "欧",
        "members": bound,
        "eligible": len(rows),
        "below": len(below),
        "below_max": max(below) if below else 0,
        "no_model": no_model,
        "rows": shown,
        "self": self_info,
        "me_rank": int(me_row["rank"]) if me_row else 0,
        "truncated": max(0, hidden),
        "generated_at": int(time.time()),
    }


def _self_text(data: dict) -> str:
    s = data.get("self") or {}
    kind = s.get("kind")
    if kind == "rank":
        return (f"你的排名：第 {int(s.get('rank') or 0)} 名 · "
                f"出货率 {float(s.get('rate') or 0):.2f}% · "
                f"平均 {float(s.get('avg') or 0):.1f} 抽/五星 · "
                f"总抽数 {int(s.get('draws') or 0):,}")
    if kind == "unqualified":
        return (f"你：未上榜（总抽数 {int(s.get('draws') or 0):,}，"
                f"未满 {MIN_DRAWS}）")
    if kind == "unbound":
        return "你：未绑定 FGOUID 账号（fgo登录 / fgo导入）"
    if kind == "no_data":
        return "你：暂无抽卡汇总（先 fgo刷新）"
    return "你：未进入本群排行"


def text(data: dict) -> str:
    """文字降级：出图关闭/渲染失败时用。"""
    members = int(data.get("members") or 0)
    if not data.get("rows"):
        if not members:
            base = ("本群还没有排行数据。\n"
                    "群友在本群发送任意 fgo 指令（如 fgo刷新 / fgo抽卡记录）即可加入排行。")
        else:
            bits = []
            if int(data.get("below_max") or 0):
                bits.append(f"当前最高 {int(data['below_max']):,} 抽")
            if int(data.get("no_model") or 0):
                bits.append(f"{int(data['no_model'])} 位数据待刷新")
            base = (f"本群识别到 {members} 位已绑定玩家，但还没有总抽数 > "
                    f"{MIN_DRAWS} 的可统计玩家。\n" + "；".join(bits)
                    + ("。" if bits else ""))
        self_line = _self_text(data) if data.get("self") else ""
        return base + (("\n" + self_line) if self_line else "")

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
    self_line = _self_text(data) if data.get("self") else ""
    if self_line:
        lines.append(self_line)
    return "\n".join(lines)

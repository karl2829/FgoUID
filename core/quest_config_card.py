# -*- coding: utf-8 -*-
"""Chaldea 关卡配置卡（日服 Atlas 数据）。

独立于阵容图 / 操作图：展示关卡基础信息、编队限制、敌方配置、掉落统计与通关奖励。
共享阵容命令 `fgo阵容配置` / `fgo阵容敌方配置` 触发；默认沿用上一次 `fgo阵容`
查询的关卡，也可显式指定关卡名/活动名/关卡 ID。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from . import chaldea, render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "quest_config_card.html"
CARD_ASSETS = PKG / "card" / "assets"
ITEM_ICON = "https://static.atlasacademy.io/JP/Items/{}.png"

CLASS_LABEL = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "avenger": "复仇者",
    "mooncancer": "月之癌", "alterego": "他人格", "foreigner": "降临者",
    "pretender": "伪阶", "beast": "兽", "beasti": "兽Ⅰ", "beastii": "兽Ⅱ",
    "beastiii_r": "兽ⅢR", "beastiii_l": "兽ⅢL", "beastiv": "兽Ⅳ",
    "beastunknown": "兽?", "unknown": "未知", "grandcaster": "冠位魔术师",
}

_ITEM_NAMES: dict[int, str] | None = None


def parse_command_arg(arg: str) -> tuple[str, str]:
    """解析 `阵容` 指令后的子命令：`配置` / `敌方配置`。"""
    s = (arg or "").strip()
    for prefix in ("敌方配置", "配置"):
        if s.startswith(prefix):
            return prefix, s[len(prefix):].strip()
    return "", ""


def _esc(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _clean(s) -> str:
    return " ".join(str(s or "").split())


def _item_names() -> dict[int, str]:
    global _ITEM_NAMES
    if _ITEM_NAMES is None:
        out: dict[int, str] = {}
        try:
            con = sqlite3.connect(f"file:{chaldea.DB_PATH}?mode=ro", uri=True)
            try:
                for iid, name in con.execute("SELECT id, name FROM item_names"):
                    out[int(iid)] = str(name or "")
            finally:
                con.close()
        except Exception:
            out = {}
        _ITEM_NAMES = out
    return _ITEM_NAMES


def _item_name(iid: int) -> str:
    return _item_names().get(int(iid)) or f"item #{int(iid)}"


def _item_asset(model: dict, iid: int) -> str:
    if not iid:
        return ""
    name = f"item_{int(iid)}.png"
    if name not in model["assets"]:
        model["assets"][name] = ITEM_ICON.format(int(iid))
    return name


def _fmt_num(v: float) -> str:
    v = float(v or 0)
    if v >= 1_000_000:
        return f"{v / 1_000_000:.2f}M".replace(".00M", "M")
    if v >= 10_000:
        return f"{v / 1_000:.1f}K".replace(".0K", "K")
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _class_label(cn: str) -> str:
    key = str(cn or "").lower()
    return CLASS_LABEL.get(key, str(cn or "未知"))


def _norm_cls(cn: str) -> str:
    c = str(cn or "").lower()
    if c in chaldea.CLASS_KEYS:
        return c
    if c.startswith("beast"):
        return "beast"
    if c.startswith("alterego"):
        return "alterego"
    if c.startswith("mooncancer"):
        return "mooncancer"
    if c.startswith("grandcaster"):
        return "grandcaster"
    return c or "unknown"


def aggregate_drops(drops) -> list[dict]:
    """把 Atlas drops 按 (type, objectId) 聚合；期望按 dropExpected × num 累加。"""
    groups: dict[tuple[str, int], dict] = {}
    order: list[tuple[str, int]] = []
    for d in drops or []:
        if not isinstance(d, dict):
            continue
        typ = str(d.get("type") or "")
        oid = int(d.get("objectId") or 0)
        key = (typ, oid)
        if key not in groups:
            groups[key] = {"type": typ, "object_id": oid, "entries": [],
                           "expected": 0.0, "runs": 0}
            order.append(key)
        g = groups[key]
        num = int(d.get("num") or 0)
        runs = int(d.get("runs") or 0)
        exp = float(d.get("dropExpected") or 0)
        if not exp and runs:
            exp = float(d.get("dropCount") or 0) / runs
        g["entries"].append({
            "num": num,
            "drop_count": int(d.get("dropCount") or 0),
            "runs": runs, "expected_events": exp,
            "variance": float(d.get("dropVariance") or 0),
        })
        g["expected"] += exp * num
        if runs > g["runs"]:
            g["runs"] = runs
    out = []
    for key in order:
        g = groups[key]
        buckets = sorted({e["num"] for e in g["entries"] if e["num"]})
        out.append({
            "type": g["type"], "object_id": g["object_id"],
            "entries": g["entries"], "expected": g["expected"],
            "runs": g["runs"], "buckets": buckets,
        })
    return out


def _restrictions(quest: dict) -> list[dict]:
    out = []
    for r in quest.get("restrictions") or []:
        if not isinstance(r, dict):
            continue
        restr = r.get("restriction") if isinstance(r.get("restriction"), dict) else {}
        name = _clean(restr.get("name"))
        dialog = _clean(r.get("dialogMessage"))
        notice = _clean(r.get("noticeMessage"))
        if not name and not dialog and not notice:
            continue
        out.append({
            "name": name, "dialog": dialog, "notice": notice,
            "type": str(restr.get("type") or ""),
            "priority": r.get("priority"),
            "frequency": str(r.get("frequencyType") or ""),
        })
    return out


def _gift_rows(quest: dict, model: dict) -> list[dict]:
    out: list[dict] = []

    def add(g, where: str = ""):
        if not isinstance(g, dict):
            return
        typ = str(g.get("type") or "")
        oid = int(g.get("objectId") or 0)
        num = int(g.get("num") or 0)
        if typ == "item":
            name = _item_name(oid)
            icon = _item_asset(model, oid)
        else:
            name = f"{typ} #{oid}"
            icon = ""
        out.append({"type": typ, "object_id": oid, "num": num,
                    "name": name, "icon": icon, "where": where})

    for g in quest.get("gifts") or []:
        add(g)
    for p in quest.get("presents") or []:
        if not isinstance(p, dict):
            continue
        where = f"phase {p.get('phase')}" if p.get("phase") else ""
        for g in p.get("gifts") or []:
            add(g, where)
    for g in quest.get("phaseGifts") or []:
        if isinstance(g, dict):
            add(g, "phase gift")
    return out


def _extra_rows(quest: dict) -> list[dict]:
    rows: list[dict] = []

    def put(k: str, v):
        if v is None or v == "" or v == [] or v == {}:
            return
        if isinstance(v, (dict, list)):
            text = json.dumps(v, ensure_ascii=False)
        else:
            text = str(v)
        rows.append({"k": k, "v": text})

    for k in ("phase", "afterClear", "consumeType", "consumeItem", "enemyHash",
              "availableEnemyHashes", "groups", "extraDetail"):
        put(k, quest.get(k))
    for k in ("individuality", "phaseIndividuality"):
        v = quest.get(k) or []
        if isinstance(v, list) and v:
            bits = []
            for x in v:
                if isinstance(x, dict):
                    bits.append(f"{x.get('name') or 'unknown'}({x.get('id')})")
                else:
                    bits.append(str(x))
            put(k, "、".join(bits))
    for k in ("messages", "hints"):
        v = quest.get(k) or []
        if isinstance(v, list) and v:
            parts = []
            for x in v:
                if isinstance(x, dict):
                    parts.append(str(x.get("message") or x.get("text") or
                                     json.dumps(x, ensure_ascii=False)))
                else:
                    parts.append(str(x))
            put(k, "；".join(parts))
    for k in ("scripts", "phaseScripts"):
        v = quest.get(k) or []
        put(k, v)
    return rows


def _enemy_model(e: dict, wi: int, ei: int, model: dict) -> dict:
    svt = e.get("svt") if isinstance(e.get("svt"), dict) else {}
    cls_raw = str(svt.get("className") or "")
    cls_key = _norm_cls(cls_raw)
    cls_icon = f"{cls_key}_silver.png"
    if (CARD_ASSETS / cls_icon).is_file():
        model["local_assets"].add(cls_icon)
    face_url = str(svt.get("face") or "")
    face = ""
    if face_url:
        face = f"enemy_{wi}_{ei}.png"
        model["assets"][face] = face_url
    skills = []
    raw_skills = e.get("skills") if isinstance(e.get("skills"), dict) else {}
    for key in sorted(raw_skills):
        if not str(key).startswith("skill"):
            continue
        sk = raw_skills.get(key)
        if not isinstance(sk, dict) or not sk.get("name"):
            continue
        icon_url = str(sk.get("icon") or "")
        icon = ""
        if icon_url:
            icon = icon_url.rsplit("/", 1)[-1]
            if not icon.endswith(".png"):
                icon += ".png"
            model["assets"][icon] = icon_url
        cd = sk.get("coolDown") or []
        skills.append({"name": str(sk.get("name") or ""), "icon": icon,
                       "cooldown": cd[0] if isinstance(cd, list) and cd else None})
    passives = []
    cp = e.get("classPassive")
    if isinstance(cp, dict):
        for key in ("classPassive", "addPassive"):
            for p in cp.get(key) or []:
                if isinstance(p, dict) and p.get("name"):
                    passives.append(str(p.get("name")))
    elif isinstance(cp, list):
        for p in cp:
            if isinstance(p, dict) and p.get("name"):
                passives.append(str(p.get("name")))
    np_raw = e.get("noblePhantasm") if isinstance(e.get("noblePhantasm"), dict) else {}
    np = np_raw.get("noblePhantasm") if isinstance(np_raw.get("noblePhantasm"), dict) else {}
    traits = []
    for t in e.get("traits") or []:
        if isinstance(t, dict) and t.get("name"):
            traits.append(str(t.get("name")))
    return {
        "name": str(e.get("name") or svt.get("name") or "未知敌人"),
        "class_name": cls_raw,
        "class_label": _class_label(cls_raw),
        "class_icon": cls_icon if (CARD_ASSETS / cls_icon).is_file() else "",
        "lv": int(e.get("lv") or 0),
        "hp": int(e.get("hp") or 0),
        "atk": int(e.get("atk") or 0),
        "charge_turn": e.get("chargeTurn"),
        "npc_id": int(e.get("npcId") or 0),
        "svt_id": int(svt.get("id") or 0),
        "face": face,
        "traits": traits,
        "skills": skills,
        "passives": passives,
        "np_name": str(np.get("name") or ""),
        "np_rank": str(np.get("rank") or ""),
        "np_card": str(np.get("card") or ""),
    }


def build_model(qid: int, phase: int, quest: dict) -> dict:
    """把 Atlas JP quest/phase 载荷整理成可渲染模型（纯函数，不联网）。"""
    model = {
        "qid": int(qid), "phase": int(phase or 0),
        "name": str(quest.get("name") or f"关卡 {qid}"),
        "original_name": str(quest.get("originalName") or ""),
        "war": chaldea.flat(str(quest.get("warLongName") or "")),
        "spot": str(quest.get("spotName") or ""),
        "chapter": str(quest.get("chapterSubStr") or ""),
        "assets": {}, "local_assets": set(),
        "drops": [], "other_drops": [], "gifts": [],
        "waves": [], "restrictions": [], "extra": [], "info": [],
    }
    info = model["info"]

    def add_info(k, v, raw=None):
        if v is None or v == "":
            return
        info.append({"k": k, "v": str(v)})

    add_info("关卡 ID", f"{int(qid)} / phase {int(phase or 0)}")
    add_info("类型", quest.get("type"))
    add_info("消费 AP", quest.get("consume"))
    add_info("推荐 Lv", quest.get("recommendLv"))
    add_info("羁绊", quest.get("bond"))
    add_info("经验", quest.get("exp"))
    add_info("地点", quest.get("spotName"))
    add_info("章节", quest.get("warLongName"))
    add_info("Battle 数", len(quest.get("stages") or []))
    add_info("phase 列表", "/".join(str(x) for x in quest.get("phases") or []))
    add_info("afterClear", quest.get("afterClear"))
    for fld, label in (("openedAt", "开放时间"), ("closedAt", "关闭时间"),
                       ("noticeAt", "公告时间")):
        ts = quest.get(fld)
        if ts:
            try:
                add_info(label, datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M"))
            except Exception:
                add_info(label, ts)

    model["restrictions"] = _restrictions(quest)

    for wi, st in enumerate(quest.get("stages") or [], 1):
        if not isinstance(st, dict):
            continue
        enemies = []
        for ei, e in enumerate(st.get("enemies") or []):
            if isinstance(e, dict):
                enemies.append(_enemy_model(e, wi, ei, model))
        model["waves"].append({
            "idx": int(st.get("wave") or wi),
            "enemies": enemies,
            "field_ais": st.get("fieldAis") or [],
            "start_effect": st.get("startEffectId"),
            "call": st.get("call") or [],
        })

    drops = aggregate_drops(quest.get("drops") or [])
    for g in drops:
        if g["type"] == "item":
            oid = g["object_id"]
            g["name"] = _item_name(oid)
            g["icon"] = _item_asset(model, oid)
            g["is_qp"] = oid == 1
            g["expected_text"] = _fmt_num(g["expected"])
            g["buckets_text"] = " / ".join(_fmt_num(x) for x in g["buckets"]) or "—"
            model["drops"].append(g)
        else:
            g["name"] = f"{g['type']} #{g['object_id']}"
            g["expected_text"] = _fmt_num(g["expected"])
            g["buckets_text"] = " / ".join(_fmt_num(x) for x in g["buckets"]) or "—"
            model["other_drops"].append(g)
    model["runs"] = max([g["runs"] for g in drops] + [0])

    model["gifts"] = _gift_rows(quest, model)
    model["extra"] = _extra_rows(quest)
    return model


def load_model(qid: int, phase: int | None = None) -> dict:
    """取 JP 关卡数据并建立模型；JP 缺失才回落 CN。"""
    qid = int(qid)
    base = None
    err = None
    for region in ("JP", "CN"):
        try:
            base = chaldea.fetch_quest(qid, None, region)
            break
        except Exception as e:  # noqa: BLE001
            err = e
    if base is None:
        raise RuntimeError(f"关卡 {qid} 查不到：{err}")
    phases = [int(x) for x in (base.get("phases") or []) if x]
    phase_no = int(phase) if phase else (phases[-1] if phases else 1)
    quest = base
    for region in ("JP", "CN"):
        try:
            quest = chaldea.fetch_quest(qid, phase_no, region)
            break
        except Exception:
            continue
    return build_model(qid, phase_no, quest)


def _img(asset: str, cls: str = "") -> str:
    if not asset:
        return ""
    return f'<img class="{cls}" src="../assets/{_esc(asset)}">'


def _info_html(model: dict) -> str:
    if not model["info"]:
        return '<div class="muted">无</div>'
    return '<div class="info-grid">' + "".join(
        f'<div class="ikv"><span>{_esc(x["k"])}</span><b>{_esc(x["v"])}</b></div>'
        for x in model["info"]) + "</div>"


def _restrictions_html(model: dict) -> str:
    if not model["restrictions"]:
        return '<div class="muted">无编队限制</div>'
    parts = []
    for r in model["restrictions"]:
        bits = []
        if r.get("name"):
            bits.append(f'<div class="rname">{_esc(r["name"])}</div>')
        if r.get("dialog") and r["dialog"] != r.get("name"):
            bits.append(f'<div class="rdlg">{_esc(r["dialog"])}</div>')
        if r.get("notice") and r["notice"] not in (r.get("name"), r.get("dialog")):
            bits.append(f'<div class="rnotice">{_esc(r["notice"])}</div>')
        meta = []
        if r.get("type"):
            meta.append(str(r["type"]))
        if r.get("frequency"):
            meta.append(str(r["frequency"]))
        if meta:
            bits.append(f'<div class="rmeta">{_esc(" / ".join(meta))}</div>')
        parts.append('<div class="restriction">' + "".join(bits) + "</div>")
    return "".join(parts)


def _enemy_html(e: dict) -> str:
    face = _img(e["face"], "eface") if e.get("face") else \
        f'<div class="eface ph">{_esc(e["class_label"][:1])}</div>'
    cls_icon = _img(e.get("class_icon") or "", "ecls") if e.get("class_icon") else ""
    stats = [f'Lv.{e["lv"]}', f'HP {e["hp"]:,}', f'ATK {e["atk"]:,}']
    if e.get("charge_turn") not in (None, ""):
        stats.append(f'充能 {e["charge_turn"]}')
    if e.get("npc_id"):
        stats.append(f'npc {e["npc_id"]}')
    skills = []
    for sk in e.get("skills") or []:
        icon = _img(sk.get("icon") or "", "eskill-ic") if sk.get("icon") else ""
        cd = f' <span class="cd">CD {sk["cooldown"]}</span>' if sk.get("cooldown") is not None else ""
        skills.append(f'<span class="eskill">{icon}{_esc(sk.get("name"))}{cd}</span>')
    passives = "".join(f'<span class="passive">{_esc(x)}</span>' for x in e.get("passives") or [])
    np_name = e.get("np_name") or ""
    traits = " · ".join(e.get("traits") or [])
    return (
        f'<div class="enemy"><div class="ehead">{face}<div class="einfo">'
        f'<div class="ename">{_esc(e["name"])} <span class="ecls-label">{cls_icon}{_esc(e["class_label"])}</span></div>'
        f'<div class="estats">{"　".join(_esc(x) for x in stats)}</div></div></div>'
        + (f'<div class="eline"><span class="elabel">技能</span><span class="eval">{"".join(skills)}</span></div>' if skills else "")
        + (f'<div class="eline"><span class="elabel">职阶被动</span><span class="eval">{passives}</span></div>' if passives else "")
        + (f'<div class="eline"><span class="elabel">宝具</span><span class="eval">{_esc(np_name)}'
           f'<span class="muted-inline">（{_esc(e.get("np_rank") or "—")} / card {_esc(e.get("np_card") or "—")}）</span></span></div>'
           if np_name else "")
        + (f'<div class="eline traits"><span class="elabel">特性</span><span class="eval">{_esc(traits)}</span></div>' if traits else "")
        + '</div>'
    )


def _waves_html(model: dict) -> str:
    if not model["waves"]:
        return '<div class="muted">接口没有敌方 stages 数据</div>'
    parts = []
    for w in model["waves"]:
        enemies = "".join(_enemy_html(e) for e in w.get("enemies") or [])
        extra = []
        if w.get("field_ais"):
            extra.append("场地效果 " + " / ".join(str(x) for x in w["field_ais"]))
        if w.get("start_effect"):
            extra.append(f"开场效果 {w['start_effect']}")
        if w.get("call"):
            extra.append("call " + json.dumps(w["call"], ensure_ascii=False)[:120])
        parts.append(
            f'<div class="wave"><div class="whead"><span class="wtag">WAVE {int(w["idx"])}</span>'
            f'<span class="wcount">{len(w.get("enemies") or [])} 名敌方</span></div>'
            f'<div class="enemies">{enemies}</div>'
            + (f'<div class="wmeta">{_esc("　".join(extra))}</div>' if extra else "")
            + '</div>')
    return "".join(parts)


def _drops_html(model: dict) -> str:
    if not model["drops"] and not model["other_drops"]:
        return '<div class="muted">接口没有 drops 掉落数据</div>'
    parts = []
    for g in model["drops"]:
        icon = _img(g["icon"], "dicon") if g.get("icon") else '<div class="dicon ph">?</div>'
        buckets = ""
        if len(g["buckets"]) > 1 or (g["buckets"] and g["buckets"][0] != 1):
            buckets = f'<span class="dsub">数量档位 {_esc(g["buckets_text"])}</span>'
        parts.append(
            f'<div class="drop">{icon}<div class="dinfo"><div class="dname">{_esc(g["name"])}</div>'
            f'<div class="dexp">期望 <b>{_esc(g["expected_text"])}</b>/局</div>'
            f'{buckets}</div></div>')
    html = f'<div class="drops">{"".join(parts)}</div>'
    if model["runs"]:
        html += f'<div class="note">样本局数 {model["runs"]:,}；期望 = dropExpected × 数量档位（Atlas 掉落统计，非必掉）</div>'
    if model["other_drops"]:
        rows = "、".join(f'{x["name"]}（期望 {x["expected_text"]}/局）'
                         for x in model["other_drops"])
        html += f'<div class="other-drops">其他掉落类型：{_esc(rows)}</div>'
    return html


def _gifts_html(model: dict) -> str:
    if not model["gifts"]:
        return '<div class="muted">无</div>'
    parts = []
    for g in model["gifts"]:
        icon = _img(g["icon"], "gicon") if g.get("icon") else ''
        where = f'<span class="gwhere">{_esc(g["where"])}</span>' if g.get("where") else ""
        parts.append(
            f'<div class="gift">{icon}<span>{_esc(g["name"])} ×{int(g.get("num") or 0)}</span>{where}</div>')
    return f'<div class="gifts">{"".join(parts)}</div>'


def _extra_html(model: dict) -> str:
    if not model["extra"]:
        return ""
    rows = []
    for x in model["extra"]:
        val = str(x["v"])
        if len(val) > 1200:
            val = val[:1200] + "…"
        rows.append(f'<div class="xrow"><span>{_esc(x["k"])}</span><code>{_esc(val)}</code></div>')
    return '<div class="sec"><div class="sec-t">接口附加信息（JP phase）</div>' + "".join(rows) + '</div>'


def build_html(model: dict) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    sub_bits = [x for x in (model.get("war"), model.get("spot"), model.get("chapter")) if x]
    chips = [
        f'AP <b>{_esc(_chip_find(model, "消费 AP"))}</b>',
        f'推荐 Lv <b>{_esc(_chip_find(model, "推荐 Lv"))}</b>',
        f'羁绊 <b>{_esc(_chip_find(model, "羁绊"))}</b>',
        f'经验 <b>{_esc(_chip_find(model, "经验"))}</b>',
        f'phase <b>{_esc(model.get("phase") or "")}</b>',
    ]
    repl = {
        "NOW": _esc(now),
        "TITLE": _esc(model.get("name") or ""),
        "SUB": _esc(" · ".join(sub_bits)),
        "CHIPS": "　".join(chips),
        "INFO": _info_html(model),
        "RESTRICTIONS": _restrictions_html(model),
        "WAVES": _waves_html(model),
        "DROPS": _drops_html(model),
        "GIFTS": _gifts_html(model),
        "EXTRA": _extra_html(model),
        "QID": str(model.get("qid") or ""),
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl


def _chip_find(model: dict, label: str) -> str:
    for x in model.get("info") or []:
        if x["k"] == label:
            return x["v"]
    return "—"


def format_text(model: dict) -> str:
    lines = [f"{model.get('name')}　phase {model.get('phase')}　{qid_text(model)}"]
    for x in model.get("info") or []:
        if x["k"] not in ("关卡 ID",):
            lines.append(f"{x['k']}：{x['v']}")
    if model.get("restrictions"):
        lines.append("编队条件：")
        for r in model["restrictions"]:
            lines.append("  " + " / ".join(v for v in (r.get("name"), r.get("dialog"), r.get("notice")) if v))
    for w in model.get("waves") or []:
        lines.append(f"WAVE {w['idx']}：")
        for e in w.get("enemies") or []:
            lines.append(f"  {e['name']} {e['class_label']} Lv{e['lv']} HP{e['hp']}")
            if e.get("skills"):
                lines.append("    技能：" + " / ".join(s["name"] for s in e["skills"]))
            if e.get("np_name"):
                lines.append(f"    宝具：{e['np_name']}")
    if model.get("drops"):
        lines.append("掉落：")
        for d in model["drops"]:
            lines.append(f"  {d['name']} 期望 {d['expected_text']}/局")
    if model.get("other_drops"):
        lines.append("其他掉落：" + "、".join(f"{d['name']} {d['expected_text']}" for d in model["other_drops"]))
    if model.get("gifts"):
        lines.append("通关奖励：" + "、".join(f"{g['name']}×{g['num']}" for g in model["gifts"]))
    return "\n".join(lines)


def qid_text(model: dict) -> str:
    return f"关卡 {model.get('qid')}"


async def get_png(qid: int, phase: int | None = None,
                  quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    model = await asyncio.to_thread(load_model, int(qid), phase)
    html = build_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"questcfg_{key}.img"
    if path.is_file():
        return path.read_bytes()
    try:
        from ..card import fetch as card_fetch
    except ImportError:
        from card import fetch as card_fetch
    assets = model.get("assets") or {}
    images = await asyncio.to_thread(card_fetch.remote_images, assets, 8) if assets else {}
    for name in model.get("local_assets") or []:
        p = CARD_ASSETS / name
        if p.is_file():
            try:
                images[f"../assets/{name}"] = p.read_bytes()
            except OSError:
                pass
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, bleed=26, margin=8)
    try:
        path.write_bytes(png)
        for stale in d.glob("questcfg_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

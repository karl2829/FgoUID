# -*- coding: utf-8 -*-
"""Chaldea 阵容的详细操作卡（本地适配）。

数据来自 Chaldea 玩家上传的 team/actions 载荷 + 本地 fgo.db / Atlas（关卡敌方、
技能名/图标、职阶/头像/礼装），按 FGOUID 暗金 UI 输出图片；无图时同一模型出文字。

actions 载荷是扁平列表，没有显式 wave 标记：
- 每次 attack 视为一回合；
- 按关卡 stages 的 wave 数估算归属（常见 3 wave=3 回合、1 wave=1 回合）；
  多出来的回合归到最后一 wave。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from . import chaldea, render, store, teams_ui

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "teams_action.html"
CARD_ASSETS = PKG / "card" / "assets"

FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
CE_FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
MC_ICON = "https://static.atlasacademy.io/JP/MysticCode/{}.png"
CLASS_ICON = "https://static.atlasacademy.io/JP/ClassIcons/class1_{}.png"
SKILL_ICON = "https://static.atlasacademy.io/JP/SkillIcons/{}"
CARD_META = {1: ("A", "card_A.png"), 2: ("B", "card_B.png"), 3: ("Q", "card_Q.png")}
CARD_COLOR = {1: "arts", 2: "buster", 3: "quick"}
POS_LABEL = {0: "一号位", 1: "二号位", 2: "三号位", 3: "四号位", 4: "五号位", 5: "六号位"}
_LINEUP_CSS: str | None = None

_SKILL_CACHE: dict[tuple[int, int], dict] = {}
_MC_CACHE: dict[int, list[dict]] = {}
_MODEL_CACHE: dict[str, dict | None] = {}


def _esc(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _tier(rarity: int) -> str:
    if rarity >= 4:
        return "gold"
    return "silver" if rarity == 3 else "bronze"


def _enemy_cls(className: str) -> str:
    c = (className or "").lower()
    if c in chaldea.CLASS_KEYS:
        return c
    if c.startswith("beast"):
        return "beast"
    if c.startswith("alterego"):
        return "alterego"
    if c.startswith("mooncancer"):
        return "mooncancer"
    return "beast" if not c else "saber"


def target_kind_from_text(text: str) -> str:
    """从技能效果文字判断是否单体指向（align Chaldea 的「目标:」提示）。"""
    t = str(text or "")
    if any(k in t for k in ("己方单体", "我方单体", "己方一名", "己方一人", "队友单体")):
        return "ally"
    if any(k in t for k in ("敌方单体", "对敌方单体", "单体敌人")):
        return "enemy"
    return ""


def target_kind_from_funcs(funcs) -> str:
    """兜底：Atlas functions 的 funcTargetType。"""
    for f in funcs or []:
        tt = str(f.get("funcTargetType") or "")
        if tt in ("ptOne", "ptOther"):
            return "ally"
        if tt in ("enemyOne",):
            return "enemy"
    return ""


def group_turns(actions) -> list[dict]:
    """扁平 actions → 每回合 {skills, attacks, other}（由 attack 切回合）。"""
    turns: list[dict] = []
    cur = {"skills": [], "attacks": [], "other": []}
    for a in actions or []:
        if not isinstance(a, dict):
            continue
        t = a.get("type")
        if t == "attack":
            cur["attacks"].append(a)
            turns.append(cur)
            cur = {"skills": [], "attacks": [], "other": []}
        elif t == "skill":
            cur["skills"].append(a)
        else:
            cur["other"].append(a)
    if cur["skills"] or cur["attacks"] or cur["other"]:
        turns.append(cur)
    return turns


def wave_index_for_turn(i: int, n_turns: int, n_waves: int) -> int:
    """0-based wave；3 wave/4 回合 → 1,2,3,3；1 wave 全部归 0。"""
    if n_waves <= 1:
        return 0
    return min(i, n_waves - 1)


def _skill_from_local(sk: dict) -> dict:
    effects = []
    for e in sk.get("effects") or []:
        if isinstance(e, dict):
            effects.append(str(e.get("desc") or e.get("text") or ""))
    text = " ".join(effects) or str(sk.get("effect") or "")
    name = str(sk.get("name") or "")
    rank = str(sk.get("rank") or "")
    if rank and rank not in name:
        name = (name + " " + rank).strip()
    icon = str(sk.get("icon") or "")
    return {"name": name, "icon": icon, "icon_url": SKILL_ICON.format(icon) if icon else "",
            "target_kind": target_kind_from_text(text)}


def _atlas_skill(skill_id: int) -> dict:
    try:
        d = chaldea.skill_info(int(skill_id), "JP")
    except Exception:
        return {}
    icon = str(d.get("icon") or "")
    name = str(d.get("name") or "")
    icon_name = icon.rsplit("/", 1)[-1] if icon else ""
    return {"name": name, "icon": icon_name, "icon_url": icon,
            "target_kind": target_kind_from_funcs(d.get("functions"))}


def _servant_model(sid: int):
    key = str(sid)
    if key not in _MODEL_CACHE:
        try:
            from .db import load_card_model
            _MODEL_CACHE[key] = load_card_model(key)
        except Exception:
            _MODEL_CACHE[key] = None
    return _MODEL_CACHE.get(key)


def _servant_skill(sid: int, idx: int, skill_id: int = 0) -> dict:
    ck = (int(sid), int(idx))
    if ck in _SKILL_CACHE:
        return _SKILL_CACHE[ck]
    meta: dict = {}
    model = _servant_model(sid) or {}
    skills = model.get("skills") or []
    if 0 <= idx < len(skills) and isinstance(skills[idx], dict):
        meta = _skill_from_local(skills[idx])
    if (not meta.get("icon_url") or not meta.get("name")) and skill_id:
        at = _atlas_skill(skill_id)
        for k, v in at.items():
            if v and not meta.get(k):
                meta[k] = v
        if not meta.get("target_kind"):
            meta["target_kind"] = at.get("target_kind") or ""
    meta.setdefault("name", f"技能{idx + 1}")
    meta.setdefault("icon", "")
    meta.setdefault("icon_url", "")
    meta.setdefault("target_kind", "")
    _SKILL_CACHE[ck] = meta
    return meta


def _mc_skills(mc_id: int) -> list[dict]:
    mid = int(mc_id or 0)
    if mid in _MC_CACHE:
        return _MC_CACHE[mid]
    local: list[dict] = []
    try:
        con = sqlite3.connect(f"file:{chaldea.DB_PATH}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT skills FROM mystic_codes WHERE id=?", (str(mid),)).fetchone()
        finally:
            con.close()
        if row and row[0]:
            local = json.loads(row[0]) or []
    except Exception:
        local = []
    atlas: list[dict] = []
    try:
        d = chaldea.mc_detail(mid, "JP")
        atlas = d.get("skills") or []
    except Exception:
        atlas = []
    out: list[dict] = []
    for i in range(max(len(local), len(atlas))):
        l = local[i] if i < len(local) and isinstance(local[i], dict) else {}
        a = atlas[i] if i < len(atlas) and isinstance(atlas[i], dict) else {}
        effect = str(l.get("effect") or "")
        for e in l.get("effects") or []:
            if isinstance(e, dict):
                effect += " " + str(e.get("text") or e.get("desc") or "")
        icon_url = str(a.get("icon") or "")
        icon = icon_url.rsplit("/", 1)[-1] if icon_url else ""
        kind = target_kind_from_text(effect) or target_kind_from_funcs(a.get("functions"))
        out.append({"name": str(l.get("name") or a.get("name") or f"技能{i + 1}"),
                    "rank": "", "icon": icon, "icon_url": icon_url,
                    "target_kind": kind})
    _MC_CACHE[mid] = out
    return out


def _build_waves(quest: dict) -> list[dict]:
    waves: list[dict] = []
    for wi, st in enumerate(quest.get("stages") or []):
        enemies = []
        for ei, e in enumerate(st.get("enemies") or []):
            if not isinstance(e, dict):
                continue
            sv = e.get("svt") or {}
            cls = _enemy_cls(sv.get("className") or "")
            face = str(sv.get("face") or "")
            asset = ""
            if face:
                asset = f"enemy_{e.get('npcId') or wi}_{ei}.png"
            enemies.append({
                "name": str(e.get("name") or sv.get("name") or "未知敌人"),
                "cls_key": cls,
                "cls_icon": f"{cls}_silver.png",
                "lv": int(e.get("lv") or 0),
                "hp": int(e.get("hp") or 0),
                "face_asset": asset,
                "face_url": face,
                "npc_id": int(e.get("npcId") or 0),
            })
        waves.append({"idx": wi + 1, "enemies": enemies})
    return waves or [{"idx": 1, "enemies": []}]


def _pos_label(idx: int) -> str:
    return POS_LABEL.get(int(idx), f"#{int(idx) + 1}号位")


def _ally_target(idx, field: list[dict]) -> dict | None:
    try:
        i = int(idx)
    except (TypeError, ValueError):
        return None
    if not (0 <= i < len(field)):
        return None
    s = field[i]
    sid = int(s.get("svt") or 0)
    return {"label": _pos_label(i),
            "name": str(s.get("name") or sid),
            "asset": f"face_{sid}.png", "cid": sid}


def _enemy_target(idx, enemies: list[dict]) -> dict | None:
    try:
        i = int(idx)
    except (TypeError, ValueError):
        return None
    if not (0 <= i < len(enemies)):
        return None
    e = enemies[i]
    return {"label": e.get("name") or "敌人", "name": e.get("name") or "敌人",
            "asset": e.get("face_asset") or "", "cls_icon": e.get("cls_icon") or ""}


def build_action_model(model: dict, team: dict, quest: dict | None = None) -> dict:
    """把一队的结构化操作整理成可渲染模型（含素材 URL 清单）。"""
    quest = quest or {}
    stages = _build_waves(quest)
    field = [s for s in (team.get("seats") or []) if not s.get("backup")]
    all_seats = list(team.get("seats") or [])
    mc = team.get("mc") or {}
    mc_id = int(mc.get("id") or 0)
    mc_lv = int(team.get("mc_lv") or 0)
    mc_skills = _mc_skills(mc_id) if mc_id else []

    assets: dict[str, str] = {}
    local_assets: set[str] = set()

    for s in all_seats:
        sid = int(s.get("svt") or 0)
        if sid:
            assets[f"face_{sid}.png"] = FACE.format(sid)
        cls_key = str(s.get("cls_key") or "saber")
        cls_icon = f"{cls_key}_{_tier(int(s.get('rarity') or 0))}.png"
        s["_cls_icon"] = cls_icon
        local_assets.add(cls_icon)
        if int(s.get("grand_cls") or 0) and s.get("grand"):
            g = int(s.get("grand_cls"))
            assets[f"grandcls_{g}.png"] = CLASS_ICON.format(g)
        for c in (s.get("ces") or [])[:3]:
            cid = int((c or {}).get("id") or 0)
            if cid:
                assets[f"ce_{cid}.png"] = CE_FACE.format(cid)
    if mc_id:
        assets[f"mc_{mc_id}.png"] = str(mc.get("icon_url") or MC_ICON.format(mc_id))
    for w in stages:
        for e in w.get("enemies") or []:
            if e.get("face_url"):
                assets[str(e["face_asset"])] = str(e["face_url"])
            local_assets.add(str(e.get("cls_icon") or ""))

    raw_turns = group_turns(team.get("actions") or [])
    n_waves = len(stages)
    turns: list[dict] = []
    for ti, t in enumerate(raw_turns):
        wi = wave_index_for_turn(ti, len(raw_turns), n_waves)
        enemies = stages[wi].get("enemies") or [] if wi < len(stages) else []
        skills: list[dict] = []
        for a in t["skills"]:
            opts = a.get("options") or {}
            if "svt" in a and a.get("svt") is not None:
                ai = int(a.get("svt") or 0)
                seat = field[ai] if 0 <= ai < len(field) else {}
                sid = int(seat.get("svt") or 0)
                si = int(a.get("skill") or 0)
                skill_id = 0
                sids = seat.get("skill_ids") or []
                if 0 <= si < len(sids):
                    skill_id = int(sids[si] or 0)
                meta = _servant_skill(sid, si, skill_id)
                slv = 0
                slvs = seat.get("skills") or []
                if 0 <= si < len(slvs):
                    slv = int(slvs[si] or 0)
                actor_label = _pos_label(ai) if seat else f"#{ai}"
                actor_asset = f"face_{sid}.png" if sid else ""
                is_mc = False
            else:
                si = int(a.get("skill") or 0)
                meta = mc_skills[si] if 0 <= si < len(mc_skills) else {
                    "name": f"技能{si + 1}", "icon": "", "icon_url": "", "target_kind": ""}
                slv = 0
                actor_label = "御主礼装"
                actor_asset = f"mc_{mc_id}.png" if mc_id else ""
                is_mc = True
            kind = meta.get("target_kind") or ""
            tgt = None
            if kind == "ally":
                tgt = _ally_target(opts.get("playerTarget"), field)
            elif kind == "enemy":
                tgt = _enemy_target(opts.get("enemyTarget"), enemies)
            icon_name = meta.get("icon") or ""
            icon_url = meta.get("icon_url") or ""
            if icon_name and icon_url:
                assets[icon_name] = icon_url
            skills.append({
                "actor_label": actor_label, "actor_asset": actor_asset,
                "is_mc": is_mc, "skill_no": si + 1,
                "name": meta.get("name") or f"技能{si + 1}",
                "skill_lv": slv, "icon": icon_name, "icon_url": icon_url,
                "target": tgt,
            })

        attacks: list[dict] = []
        for a in t["attacks"]:
            opts = a.get("options") or {}
            cards = []
            for at in a.get("attacks") or []:
                si = int(at.get("svt") or 0)
                seat = field[si] if 0 <= si < len(field) else {}
                sid = int(seat.get("svt") or 0)
                is_td = bool(at.get("isTD"))
                ct = int(at.get("cardType") or 0)
                code, icon = CARD_META.get(ct, ("?", "card_A.png"))
                is_crit = bool(at.get("critical"))
                color = CARD_COLOR.get(ct, "arts")
                if is_td:
                    icon = f"cards/np_{color}.png"
                elif is_crit:
                    icon = f"cards/crit_{color}.png"
                if icon and not icon.startswith("cards/"):
                    local_assets.add(icon)
                cards.append({
                    "actor_label": _pos_label(si) if seat else f"#{si}",
                    "name": str(seat.get("name") or sid),
                    "asset": f"face_{sid}.png" if sid else "",
                    "np": is_td, "card_code": code, "card_icon": icon,
                    "crit": is_crit,
                })
            attacks.append({"cards": cards,
                            "target": _enemy_target(opts.get("enemyTarget"), enemies)})
        others = []
        for a in t["other"]:
            typ = str(a.get("type") or "操作")
            others.append({"label": "换人" if typ in ("svtChange", "servantChange") else typ})
        turns.append({"idx": ti + 1, "wave": wi + 1, "skills": skills,
                      "attacks": attacks, "other": others})

    qinfo = {
        "id": int(model.get("qid") or 0),
        "name": str(quest.get("name") or model.get("name") or ""),
        "war": chaldea.flat(str(quest.get("warLongName") or model.get("war") or "")),
        "spot": str(quest.get("spotName") or ""),
        "ap": int(quest.get("consume") or model.get("ap") or 0),
        "lv": str(quest.get("recommendLv") or ""),
        "bond": int(quest.get("bond") or 0),
        "exp": int(quest.get("exp") or 0),
        "enemy_hash": str(quest.get("enemyHash") or model.get("enemy_hash") or ""),
    }
    return {
        "quest": qinfo, "waves": stages, "turns": turns,
        "team": {"idx": team.get("idx"), "user": str(team.get("user") or "匿名"),
                 "up": int(team.get("up") or 0), "seats": all_seats,
                 "mc": mc, "mc_lv": mc_lv},
        "assets": assets, "local_assets": sorted(local_assets),
    }


def _img(asset: str, cls: str = "") -> str:
    if not asset:
        return ""
    return f'<img class="{cls}" src="../assets/{_esc(asset)}">'


def _enemy_html(waves: list[dict]) -> str:
    if not waves or not any(w.get("enemies") for w in waves):
        return '<div class="muted">敌方配置暂无数据</div>'
    parts = []
    for w in waves:
        enemy_parts = []
        for e in w.get("enemies") or []:
            face = _img(str(e.get("face_asset") or ""), "eimg")
            cls = _img(str(e.get("cls_icon") or ""), "ecls-img")
            if not face:
                face = cls
                cls = ""
            enemy_parts.append(
                f'<div class="enemy"><div class="eav">{face}{cls}</div>'
                f'<div class="einfo"><div class="ename">{_esc(e.get("name"))}</div>'
                f'<div class="esub"><span>Lv.{int(e.get("lv") or 0)}</span>'
                f'<span>HP {int(e.get("hp") or 0):,}</span></div></div></div>')
        parts.append(f'<div class="wave"><div class="wtag">WAVE {int(w.get("idx") or 0)}</div>'
                     f'<div class="enemies">{"".join(enemy_parts)}</div></div>')
    return "".join(parts)


def _lineup_css() -> str:
    """从阵容卡模板提取队伍面板 CSS，并限定在 .lu 作用域内复用。"""
    global _LINEUP_CSS
    if _LINEUP_CSS is None:
        tpl = (PKG / "templates" / "teams_card2.html").read_text(encoding="utf-8")
        css = tpl[tpl.index("<style>") + len("<style>"):tpl.index("</style>")]
        start = css.index(".panel{")
        end = css.find(".foot{", start)
        section = css[start:end if end >= 0 else len(css)]
        rules = []
        for chunk in section.split("}"):
            if "{" not in chunk:
                continue
            sel, decl = chunk.split("{", 1)
            sels = ",".join(".lu " + x.strip() for x in sel.split(","))
            rules.append(f"{sels}{{{decl}}}")
        _LINEUP_CSS = ".lu{position:relative;width:1000px;--slot:#0F1729}\n" + "\n".join(rules)
    return _LINEUP_CSS


def _team_html(team: dict, ce_src: dict | None = None,
               art_src: dict | None = None,
               grand_mode: bool | None = None) -> str:
    """直接复用阵容卡（teams_card2.html）的队伍面板 HTML。"""
    if grand_mode is None:
        grand_mode = teams_ui.is_grand_mode({"teams": [team]})
    frag, h = teams_ui._team_html(team, 0, ce_src,
                                  grand_mode=grand_mode, art_src=art_src)
    return f'<div class="lu" style="height:{h}px">{frag}</div>'


def _target_html(tgt: dict | None, head: bool = False) -> str:
    if not tgt:
        return ""
    av = _img(str(tgt.get("asset") or ""), "tavmini") or _img(str(tgt.get("cls_icon") or ""), "tavmini")
    cls = "target head" if head else "target"
    return f'<span class="{cls}">目标 → {av}{_esc(tgt.get("label"))}</span>'


def _turn_html(t: dict) -> str:
    attack_tgt = None
    for at in t.get("attacks") or []:
        if at.get("target"):
            attack_tgt = at.get("target")
            break
    parts = [f'<div class="turn"><div class="turn-head"><span class="wpill">WAVE {int(t.get("wave") or 1)}</span>'
             f'<span class="rpill">回合 {int(t.get("idx") or 1)}</span>'
             f'{_target_html(attack_tgt, head=True)}</div><div class="steps">']
    for sk in t.get("skills") or []:
        icon = _img(str(sk.get("icon") or ""), "sicon-img") or '<div class="sicoph">技</div>'
        actor_av = _img(str(sk.get("actor_asset") or ""), "actorav")
        lv = f'<span class="slv">Lv.{int(sk.get("skill_lv") or 0)}</span>' if int(sk.get("skill_lv") or 0) else ""
        parts.append(
            f'<div class="step skill"><div class="actor">{actor_av}'
            f'<span class="alabel">{_esc(sk.get("actor_label"))}</span></div>'
            f'<div class="sicon">{icon}</div>'
            f'<div class="sbody"><div class="sname">技能{int(sk.get("skill_no") or 0)} · '
            f'{_esc(sk.get("name"))} {lv}</div>{_target_html(sk.get("target"))}</div></div>')
    for at in t.get("attacks") or []:
        cards = []
        for c in at.get("cards") or []:
            card = _img(str(c.get("card_icon") or ""), "cardimg")
            cards.append(
                f'<div class="acard">{card}<div class="cinfo">'
                f'<span class="cactor">{_img(str(c.get("asset") or ""), "cav")}'
                f'{_esc(c.get("actor_label"))}</span>'
                f'</div></div>')
        parts.append(
            f'<div class="step attack"><div class="alabel attack-lbl">出卡</div>'
            f'<div class="cards">{"".join(cards)}</div></div>')
    for o in t.get("other") or []:
        parts.append(f'<div class="step other"><span class="otherbadge">{_esc(o.get("label"))}</span></div>')
    parts.append("</div></div>")
    return "".join(parts)


def build_html(model: dict, team_ce_src: dict | None = None,
               team_art_src: dict | None = None,
               team_grand_mode: bool | None = None) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    q = model.get("quest") or {}
    chips = []
    if q.get("ap"):
        chips.append(f'AP <b>{int(q["ap"])}</b>')
    if q.get("lv"):
        chips.append(f'推荐 Lv <b>{_esc(q["lv"])}</b>')
    if q.get("bond"):
        chips.append(f'羁绊 <b>{int(q["bond"])}</b>')
    if q.get("exp"):
        chips.append(f'EXP <b>{int(q["exp"])}</b>')
    sub_bits = [x for x in (q.get("war"), q.get("spot")) if x]
    repl = {
        "TITLE": _esc(q.get("name") or ""),
        "SUB": _esc(" · ".join(sub_bits)),
        "CHIPS": "　".join(chips),
        "ENEMIES": _enemy_html(model.get("waves") or []),
        "TEAM": _team_html(model.get("team") or {}, ce_src=team_ce_src,
                           art_src=team_art_src, grand_mode=team_grand_mode),
        "LINEUP_CSS": _lineup_css(),
        "TURNS": "".join(_turn_html(t) for t in model.get("turns") or []),
        "NOW": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl


def format_text(model: dict) -> str:
    q = model.get("quest") or {}
    lines = [f"{q.get('name') or '关卡'}　{q.get('ap') or 0}AP"
             + (f"　Lv.{q.get('lv')}" if q.get("lv") else "")]
    waves = model.get("waves") or []
    if any(w.get("enemies") for w in waves):
        for w in waves:
            es = " / ".join(f"{e.get('name')} Lv{e.get('lv')} HP{e.get('hp')}"
                            for e in (w.get("enemies") or []))
            if es:
                lines.append(f"WAVE {w.get('idx')}：{es}")
    team = model.get("team") or {}
    seats = [s for s in (team.get("seats") or []) if not s.get("backup")]
    if seats:
        lines.append("队伍：" + " / ".join(
            f"{i + 1}-{s.get('name')} 宝{int(s.get('np') or 0)} Lv{int(s.get('lv') or 0)}"
            for i, s in enumerate(seats)))
    if (team.get("mc") or {}).get("name"):
        lines.append(f"御主礼装：{team['mc'].get('name')}　作者：{team.get('user')}　👍{team.get('up')}")
    for t in model.get("turns") or []:
        lines.append(f"WAVE {t.get('wave')} · 回合 {t.get('idx')}")
        for sk in t.get("skills") or []:
            lv = f" Lv.{sk.get('skill_lv')}" if sk.get("skill_lv") else ""
            tgt = f" 目标→{sk['target']['label']}" if sk.get("target") else ""
            lines.append(f"  {sk.get('actor_label')} 技能{sk.get('skill_no')} {sk.get('name')}{lv}{tgt}")
        for at in t.get("attacks") or []:
            cards = " / ".join(
                f"{c.get('actor_label')}[{c.get('card_code')}{' 宝具' if c.get('np') else ''}"
                f"{' 暴击' if c.get('crit') else ''}]" for c in (at.get("cards") or []))
            tgt = f" 目标→{at['target']['label']}" if at.get("target") else ""
            lines.append(f"  出卡：{cards}{tgt}")
        for o in t.get("other") or []:
            lines.append(f"  {o.get('label')}")
    return "\n".join(lines)


async def _lineup_assets(team: dict, card_fetch) -> tuple[bool, dict, dict | None, dict | None]:
    """为复用阵容卡队伍面板准备素材（含冠位/普通模式兜底）。"""
    pseudo = {"teams": [team]}
    grand = teams_ui.is_grand_mode(pseudo)
    if grand:
        images, art_src, ce_src = await teams_ui._grand_assets(pseudo, card_fetch)
        return grand, images, art_src, ce_src
    images = await asyncio.to_thread(card_fetch.remote_images,
                                     teams_ui.face_map(pseudo), 6)
    ce_src: dict[int, str] = {}
    fb: dict[str, str] = {}
    for s in team.get("seats") or []:
        for c in teams_ui.display_ces(s, False):
            cid = int(c.get("id") or 0)
            if not cid:
                continue
            if f"../assets/ceface_{cid}.png" in images:
                ce_src[cid] = f"ceface_{cid}.png"
            else:
                ce_src[cid] = f"ce_{cid}.png"
                fb[f"ce_{cid}.png"] = teams_ui.CE_FACE.format(cid)
    if fb:
        images.update(await asyncio.to_thread(card_fetch.remote_images, fb, 6))
    return grand, images, None, ce_src


async def get_png(model: dict, team: dict, quality: str = "hd") -> bytes | None:
    """渲染某队详细操作图；失败返回 None（调用方回退 format_text）。"""
    if not render.available():
        return None
    qid = int(model.get("qid") or 0)
    quest = {}
    if qid:
        try:
            quest = await asyncio.to_thread(chaldea.quest_battle, qid,
                                            model.get("phase"), "CN")
        except Exception:
            quest = {}
    am = await asyncio.to_thread(build_action_model, model, team, quest)
    try:
        from ..card import fetch as card_fetch
    except ImportError:
        from card import fetch as card_fetch
    team_obj = am.get("team") or {}
    team_grand, team_images, team_art_src, team_ce_src = await _lineup_assets(
        team_obj, card_fetch)
    html = build_html(am, team_ce_src=team_ce_src, team_art_src=team_art_src,
                      team_grand_mode=team_grand)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"ops_{key}.img"
    if path.is_file():
        return path.read_bytes()
    images = dict(team_images)
    assets = am.get("assets") or {}
    if assets:
        images.update(await asyncio.to_thread(card_fetch.remote_images, assets, 8))
    for name in am.get("local_assets") or []:
        p = CARD_ASSETS / name
        if p.is_file():
            try:
                images[f"../assets/{name}"] = p.read_bytes()
            except OSError:
                pass
    for name in ("thumb_up.png",):
        blob = teams_ui._local(name)
        if blob:
            images[f"../assets/{name}"] = blob
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, bleed=40, margin=8)
    try:
        path.write_bytes(png)
        for stale in d.glob("ops_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

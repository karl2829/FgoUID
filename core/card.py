# -*- coding: utf-8 -*-
"""从者卡：数据库模型 → 素材按需拉取 → pytakumi 渲染 → 磁盘缓存。

和帮助卡共用 ``core/render.py``（同一套并发送流与字体策略），
版式与素材来自 ``card/``（从 fgo-wiki/card-render 搬来的那一份）。
"""
from __future__ import annotations

import asyncio
import hashlib
import random
import re
import json
import tempfile
from pathlib import Path

from . import render
from .art_names import art_cache_name
from .db import load_card_model

HERE = Path(__file__).resolve().parent.parent
CARD = HERE / "card"


def cache_dir() -> Path:
    try:
        from gsuid_core.data_store import get_res_path

        return get_res_path("FGOUID/cards")
    except Exception:
        p = Path(tempfile.gettempdir()) / "FGOUID" / "cards"
        p.mkdir(parents=True, exist_ok=True)
        return p


_TPL_SIG: str | None = None


def _template_sig() -> str:
    """版式指纹：模板 + 渲染代码（build.py）任何一处变了都要让旧缓存失效。

    只哈希模板不够——像「∅ / Ø 占位符」「技能标题排版」这种改动在 build.py 里，
    不失效的话用户会一直看到老图。
    """
    global _TPL_SIG
    if _TPL_SIG is None:
        h = hashlib.sha1()
        for f in (CARD / "templates" / "servant_card_data.html", CARD / "build.py"):
            if f.is_file():
                h.update(f.read_bytes())
        # 字体变了也要让旧卡失效（只哈希文件名+大小，避免每次算 3MB 内容）
        for d in (CARD.parent / "assets" / "fonts", CARD.parent / "assets" / "fonts_local"):
            if not d.is_dir():
                continue
            for f in sorted(list(d.glob("*.ttf")) + list(d.glob("*.otf"))):
                h.update(f.name.encode())
                h.update(str(f.stat().st_size).encode())
        _TPL_SIG = h.hexdigest()[:8]
    return _TPL_SIG


BOND_TERM_ALIAS = {
    "拥有灵衣之人": "持有灵衣之人",
    "星属性": "星", "天属性": "天", "地属性": "地", "人属性": "人", "兽属性": "兽",
}


def bond_terms(svt_id: str) -> set[str]:
    """该从者能吃的羁绊加成礼装条件词：逐战斗形象匹配，不跨形态合并。"""
    try:
        from .db import _conn, cond_matches, svt_forms

        forms = svt_forms(svt_id)
        con = _conn()
        try:
            rows = list(con.execute("SELECT ce_no, cond FROM bond_bonus"))
            r = con.execute("SELECT name_cn FROM servant_entities WHERE id = ?",
                            (str(svt_id),)).fetchone()
        finally:
            con.close()
        name = str(r[0] or "") if r else ""
    except Exception:
        return set()
    if not forms:
        return set()
    from .db import CLASS_GROUP_TERMS

    terms: set[str] = set()
    for bonus in rows:
        cond = str(bonus["cond"] or "")
        for form in forms:
            ts = set(form.get("traits_set") or ())
            if not cond_matches(cond, ts, name):
                continue
            for clause in re.split(r"或", cond):
                found = re.findall(r"〔([^〕]+)〕", clause)
                if not found:
                    continue
                hit, ok = [], True
                for t in found:
                    group = CLASS_GROUP_TERMS.get(str(t).strip())
                    if group is not None:
                        if not (ts & group):
                            ok = False
                            break
                        continue
                    if BOND_TERM_ALIAS.get(t, t) in ts or t in ts:
                        hit.append(BOND_TERM_ALIAS.get(t, t))
                    else:
                        ok = False
                        break
                if ok:
                    terms.update(hit)
    return terms

def _card_cache_key(model: dict, lang: str = "zh", quality: str = "hd", skill: str = "compact") -> str:
    blob = (json.dumps(model, ensure_ascii=False, sort_keys=True) + "|" + lang
            + "|" + quality + "|" + skill + "|" + _template_sig())
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]


def split_modules(model: dict) -> list[dict]:
    """多宝具/多模组从者：拆成多张卡（每个模组一张），否则返回单张。

    玛修、玉兔、卫宫这种从者有 2~4 套宝具，硬塞进一张图会拉到上万像素，
    不如按模组各出一张，用户自己翻。
    """
    # 多形态（玛修）：每种形态一张卡，用该形态自己的技能组与宝具
    forms = model.get("forms") or []
    if len(forms) >= 2:
        return [dict(model, skills=f.get("skills") or [],
                     np=f.get("np") or (model.get("np") or {}),
                     _module_no=i + 1, _module_total=len(forms),
                     _form_label=f.get("form", f"形态 {i + 1}"))
                for i, f in enumerate(forms)]

    modules = (model.get("np") or {}).get("modules") or []
    if len(modules) < 2:
        return [model]

    # Atlas 里有些「多模组」其实是同一条数据挂两个 num（玉兔就是这样），去掉完全相同的
    seen, uniq = set(), []
    for mod in modules:
        sig = json.dumps({k: mod.get(k) for k in ("name", "rank", "sub", "chips", "effects")},
                         ensure_ascii=False, sort_keys=True)
        if sig in seen:
            continue
        seen.add(sig)
        uniq.append(mod)
    if len(uniq) < 2:
        variant = dict(model)
        variant["np"] = uniq[0]
        return [variant]
    out = []
    for i, mod in enumerate(uniq):
        variant = dict(model)
        variant["np"] = mod
        variant["_module_no"] = mod.get("module", i + 1)
        variant["_module_total"] = len(uniq)
        out.append(variant)
    return out


def np_variants(model: dict) -> list[dict]:
    """宝具套数（去重后）；单宝具返回 [np]。"""
    np0 = model.get("np") or {}
    mods = np0.get("modules") or []
    seen, uniq = set(), []
    for mod in mods:
        # 按完整内容判重：同名但数值/效果不同 = 不同模组（玉兔 1/2 就是这种）
        sig = json.dumps({k: mod.get(k) for k in ("name", "rank", "sub", "chips", "effects")},
                         ensure_ascii=False, sort_keys=True)
        if sig in seen:
            continue
        seen.add(sig)
        uniq.append(mod)
    return uniq or ([np0] if np0 else [])


# 「> 【第1、第2阶段形象时】」「> 【第三再临形象时】」「> 【第1・第2段階の姿の時】」都是形态分段
PHASE_RE = re.compile(
    r"^\s*>?\s*【([^】]*(?:再临形象时|阶段形象时|段階の姿の時|段階の姿|形態時)[^】]*)】")
_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
           "1": 1, "2": 2, "3": 3, "4": 4, "5": 5}


def _phase_stages(label: str) -> list[int]:
    return sorted({_CN_NUM[c] for c in re.findall(r"[一二三四五1-5]", label)})


def skill_phase_blocks(model: dict) -> list[tuple[str, list[int]]]:
    """技能里的「【第X再临形象时】」分段，按出现顺序返回 [(标签, 阶段列表)]。"""
    blocks: list[tuple[str, list[int]]] = []

    def add(label: str) -> None:
        if not any(b[0] == label for b in blocks):
            blocks.append((label, _phase_stages(label)))

    for sk in model.get("skills") or []:
        for e in sk.get("effects") or []:
            m = PHASE_RE.match(str(e.get("desc") or ""))
            if m:
                add(m.group(1))
    for k in list((model.get("np") or {}).keys()):
        pass
    return blocks


def filter_skill_phase(skill: dict, block_idx: int, blocks: list[tuple[str, list[int]]]) -> dict:
    """只保留指定战斗形象阶段那一块效果（去掉分段标题行）。"""
    if not blocks:
        return skill
    label = blocks[min(block_idx, len(blocks) - 1)][0]
    out, cur = [], None
    for e in skill.get("effects") or []:
        m = PHASE_RE.match(str(e.get("desc") or ""))
        if m:
            cur = m.group(1)
            continue
        if cur is None or cur == label:
            out.append(e)
    return dict(skill, effects=out)


def skill_sets(model: dict) -> list[list[dict]]:
    """技能按每套 3 个切分；不足 3 的按 1 套处理。"""
    sk = list(model.get("skills") or [])
    if len(sk) <= 3:
        return [sk]
    return [sk[i:i + 3] for i in range(0, len(sk), 3)]


def _stage_label(stages) -> str:
    """战斗形象阶段短标签：第1/2阶段（与双技能组/套装提示共用）。"""
    ss = sorted({int(x) for x in stages if x})
    return "第" + "/".join(str(x) for x in ss) + "阶段" if ss else ""


def apply_set(model: dict, set_no: int = 1) -> tuple[dict, int, int]:
    """按第几套抽出要展示的技能/宝具，返回 (variant, 当前套号, 总套数)。"""
    forms = model.get("forms") or []
    blocks = skill_phase_blocks(model)
    # 优先用 wiki servant_cards.json 契约给出的模组（gen_servant_cards.py），
    # 没有才回落到本地启发式
    sets_sk = model.get("skill_modules") or skill_sets(model)
    npv = model.get("np_variants") or np_variants(model)
    # 形态（玛修）> 战斗形象阶段（所长）> 多套技能 > 多宝具
    total = max(len(forms), len(blocks), len(sets_sk) if not forms else 1, len(npv), 1)
    idx = max(1, min(int(set_no or 1), total))
    v = dict(model)
    if len(forms) >= 2:
        f = forms[min(idx, len(forms)) - 1]
        v["skills"] = f.get("skills") or []
        v["np"] = f.get("np") or {}
        v["_form_label"] = f.get("form", f"形态 {idx}")
    if blocks and len(forms) < 2:
        # 阶段标签只保留短文本（第1/2阶段），完整 Mooncell 标签留给资料/特性卡
        stages = blocks[min(idx - 1, len(blocks) - 1)][1]
        v["_form_label"] = _stage_label(stages)
    if len(sets_sk) > 1:
        # 多套技能（所长 6 条 = 3 条 × 2 套）：先选套
        v["skills"] = sets_sk[min(idx, len(sets_sk)) - 1]
    if blocks:
        # 再按战斗形象阶段过滤每条的形态分段
        v["skills"] = [filter_skill_phase(sk, idx - 1, blocks) for sk in v["skills"]]
    if len(npv) > 1:
        chosen = dict(npv[min(idx, len(npv)) - 1])
        if not v.get("_form_label"):
            v["_form_label"] = f"宝具 {idx}"
        v["np"] = chosen
    # NP 标题只放短标签：形态名（玛修）/ 宝具 N（多宝具）；共用宝具不挂阶段标签
    if len(forms) >= 2:
        v["_np_label"] = str(v.get("_form_label") or "")
    elif len(npv) > 1:
        v["_np_label"] = f"宝具 {min(idx, len(npv))}"
    else:
        v["_np_label"] = ""
    v["_module_no"] = idx
    v["_module_total"] = total
    if total > 1:
        v["_form_label"] = v.get("_form_label") or f"第 {idx} 套"
        nxt = idx + 1 if idx < total else 1
        hint_name = fgo_name_hint(v)
        ctx = ""
        if len(forms) >= 2:
            ctx = str(v.get("_form_label") or f"形态 {idx}")
            head = (f"共 {len(forms)} 种形态　当前：{v.get('_form_label') or f'第 {idx} 种'}"
                    f"　查下一种：{hint_name} {nxt}")
            v["_hint_tag"] = f"形态 {idx} / {len(forms)}"
            v["_hint_act"] = "下一形态"
        else:
            n_sk = max(len(sets_sk), len(blocks))
            n_np = len(npv)
            bits = []
            if n_sk > 1:
                bits.append(f"技能 {n_sk} 套")
            if n_np > 1:
                bits.append(f"宝具 {n_np} 套")
            counts = " · ".join(bits) if bits else f"共 {total} 套"
            if blocks:
                ctx = str(v.get("_form_label") or "")
            cur = f"当前第 {idx} 套" + (f"（{ctx}）" if ctx else "")
            head = f"{counts}　{cur}　查第 {nxt} 套：{hint_name} {nxt}"
            v["_hint_tag"] = f"套装 {idx} / {total}"
            v["_hint_act"] = "下一套"
        v["_hint_ctx"] = ctx
        v["_hint_cmd"] = f"{hint_name} {nxt}"
        v["_set_hint"] = head
    return v, idx, total


def fgo_name_hint(model: dict) -> str:
    """「查第 N 套」提示里用的指令名。

    同名从者（伊丽莎白 5 位、卫宫 3 位）直接写名字会被要求再选职阶，
    所以先查一下库里同名数量，多于一个就带上「职阶 + 星级」。
    """
    nm = str(model.get("name") or model.get("name_jp") or "")
    if not nm:
        return "fgo从者 名称"
    try:
        from .db import CLASS_CN, _conn

        con = _conn()
        try:
            # 检索是「完全一致或前缀匹配」，所以这里也按前缀数，别只数完全同名
            n = con.execute(
                "SELECT COUNT(*) FROM servant_entities WHERE cn_released=1"
                " AND (name_cn = ? OR name_cn LIKE ?)", (nm, nm + "%")).fetchone()[0]
        finally:
            con.close()
        cls = CLASS_CN.get(str(model.get("class") or "").lower(), "")
        rar = int(model.get("rarity") or 0)
        if n > 1 and cls and rar:
            return f"fgo从者 {cls} {rar}星 {nm}"
        if n <= 1:
            # 人工短别名（如 所长→Ｕ－奥尔加玛丽）优先用于提示命令，避免全角长名撑爆切换条
            try:
                from .db import override_aliases

                cands = sorted((a for a in override_aliases(nm) if a and a != nm),
                               key=lambda a: (len(a), a))
                if cands:
                    return f"fgo{cands[0]}"
            except Exception:
                pass
    except Exception:
        pass
    return f"fgo{nm}"


async def render_cards(servant_id: str, lang: str = "zh", quality: str = "hd",
                       skill: str = "compact", set_no: int = 1,
                       region: str | None = None) -> list[bytes]:
    """渲染某从者的卡图（多模组时返回多张）。

    lang=jp 时名称用日文名主显；region=JP 时用日服数据（技能/宝具为日文原文）。
    """
    if not render.available():
        return []
    model = load_card_model(servant_id, region)
    if model is None:
        return []

    model = dict(model)
    model["_bond_terms"] = sorted(bond_terms(servant_id))
    _attach_bond(model, servant_id)
    _attach_ascension(model, servant_id)
    _attach_stat_ranks(model, servant_id)
    variant, _idx, _total = apply_set(model, set_no)
    suffix = f"_s{_idx}" if _total > 1 else ""
    urls = [str(u) for u in (variant.get("art_urls") or []) if u]
    if urls:
        # 立绘池随机：优先复用已渲染卡缓存 → 再优先素材已缓存的立绘 → 全未命中才随机下一张。
        order = list(urls)
        random.shuffle(order)
        for url in order:
            cand = _with_art(variant, servant_id, url)
            key = _card_cache_key(cand, lang, quality, skill)
            path = cache_dir() / f"{servant_id}{suffix}_{key}.img"
            if path.is_file():
                return [path.read_bytes()]
        canonical = str(variant.get("art_url") or "")
        cached = []
        try:
            try:
                from ..card import fetch
            except ImportError:
                from card import fetch

            cached = [u for u in order
                      if (fetch.cache_dir()
                          / art_cache_name(servant_id, u, canonical)).is_file()]
        except Exception:
            cached = []
        variant = _with_art(variant, servant_id, cached[0] if cached else order[0])
    else:
        _pick_art(variant, servant_id)
    one = await render_card_from_model(servant_id, variant, suffix=suffix,
                                       lang=lang, quality=quality, skill=skill)
    return [one] if one else []


def _pick_art(model: dict, servant_id: str) -> None:
    """从四张再临 + 全部灵衣里随机抽一张；文件名带 URL 哈希，避免旧缓存串图。"""
    urls = [u for u in (model.get("art_urls") or []) if u]
    if not urls:
        return
    canonical = str(model.get("art_url") or "")
    url = random.choice(urls)
    model["art_url"] = url
    model["art_name"] = art_cache_name(servant_id, url, canonical)


def _with_art(model: dict, servant_id: str, url: str) -> dict:
    """复制模型并指定立绘 URL（不改原模型，供缓存键/渲染使用）。"""
    out = dict(model)
    canonical = str(model.get("art_url") or "")
    out["art_url"] = url
    out["art_name"] = art_cache_name(servant_id, url, canonical)
    return out


def _compact_form_labels(labels) -> str:
    """从者卡形态说明用短标签：阶段合并「第1/2阶段」+ 灵衣/特殊形态名。"""
    stages: list[int] = []
    others: list[str] = []
    for raw in labels or ():
        lab = str(raw or "").strip()
        if not lab:
            continue
        m = re.match(r"^战斗形象「第(\d+)阶段」$", lab)
        if m:
            n = int(m.group(1))
            if n not in stages:
                stages.append(n)
            continue
        m = re.match(r"^战斗形象「(.+)」$", lab)
        others.append((m.group(1) if m else lab).replace("简易灵衣：", "简易灵衣·"))
    parts = []
    if stages:
        parts.append("第" + "/".join(str(n) for n in sorted(stages)) + "阶段")
    parts.extend(others)
    return "、".join(parts)


def _attach_ascension(model: dict, servant_id: str) -> None:
    """多战斗形象属性/副属性变化：只把相对基础形态的差异补在从者卡上。"""
    if model.get("ascension_specs"):
        return
    try:
        from .db import svt_forms

        forms = svt_forms(servant_id)
    except Exception:
        return
    base_al = str(model.get("alignment") or "").strip()
    base_at = str(model.get("camp") or "").strip()
    groups: dict[tuple[str, str], dict] = {}
    for f in forms:
        al = str(f.get("alignment") or "").strip()
        at = str(f.get("attribute") or "").strip()
        if not al and not at:
            continue
        label = str(f.get("label") or "").strip()
        g = groups.setdefault((al, at), {"alignment": al, "attribute": at, "labels": []})
        if label and label not in g["labels"]:
            g["labels"].append(label)
    # 顶部已有基础属性/副属性，只列与基础值不同的形态组；不再重复长「战斗形象「…」」
    specs = []
    for (al, at), g in groups.items():
        if al == base_al and at == base_at:
            continue
        text = al
        if at and at != base_at:
            text += f"（{at}）"
        specs.append({"label": _compact_form_labels(g["labels"]), "alignment": text})
    if specs:
        model["ascension_specs"] = specs


def _attach_stat_ranks(model: dict, servant_id: str) -> None:
    """补 ATK/HP 职阶/全从者排名；失败或不可排名时置 None，卡面显示 "-"。"""
    if "stat_ranks" in model:
        return
    try:
        from .servant_rank import ranks_for

        model["stat_ranks"] = ranks_for(servant_id)
    except Exception:
        model["stat_ranks"] = None


def _attach_bond(model: dict, servant_id: str) -> None:
    """从者卡底部的羁绊礼装模块（wiki 契约里没有，运行时从本地索引补）。"""
    if model.get("bond"):
        return
    try:
        from .db import servant_bond

        bond = servant_bond(servant_id)
        if bond:
            model["bond"] = bond
    except Exception:
        pass


async def render_card_from_model(servant_id: str, model: dict, suffix: str = "",
                                 lang: str = "zh", quality: str = "hd",
                                 skill: str = "compact") -> bytes | None:
    if not render.available():
        return None
    _attach_stat_ranks(model, servant_id)
    key = _card_cache_key(model, lang, quality, skill)
    path = cache_dir() / f"{servant_id}{suffix}_{key}.img"
    if path.is_file():
        return path.read_bytes()

    try:
        from ..card import build, fetch
    except ImportError:
        from card import build, fetch

    html = build.build_html(model, lang=lang, skill=skill)
    names = build.assets_used(html)
    extra = await asyncio.to_thread(fetch.extra_images, model, names)
    png = await render.render_png(html, CARD / "templates", extra_images=extra, quality=quality)
    try:
        path.write_bytes(png)
        # 保留同一从者/配置的多张立绘变体，别让随机立绘每次都删旧缓存
        files = sorted(path.parent.glob(f"{servant_id}{suffix}_*.img"),
                       key=lambda p: p.stat().st_mtime, reverse=True)
        for stale in files[16:]:
            stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png


async def render_card(servant_id: str, lang: str = "zh", quality: str = "hd",
                      skill: str = "compact") -> bytes | None:
    """渲染某从者的卡图；无卡片数据或渲染器不可用时返回 None（调用方降级成文字）。"""
    if not render.available():
        return None
    model = load_card_model(servant_id)
    if model is None:
        return None
    model = dict(model)
    _attach_bond(model, servant_id)
    _attach_ascension(model, servant_id)
    _attach_stat_ranks(model, servant_id)

    key = _card_cache_key(model, lang, quality, skill)
    path = cache_dir() / f"{servant_id}_{key}.img"
    if path.is_file():
        return path.read_bytes()

    try:
        from ..card import build, fetch  # 延迟导入 + 相对导入（插件包名不固定）
    except ImportError:
        from card import build, fetch

    html = build.build_html(model, lang=lang, skill=skill)
    names = build.assets_used(html)
    extra = await asyncio.to_thread(fetch.extra_images, model, names)

    png = await render.render_png(html, CARD / "templates", extra_images=extra, quality=quality)
    try:
        path.write_bytes(png)
        files = sorted(path.parent.glob(f"{servant_id}_*.img"),
                       key=lambda p: p.stat().st_mtime, reverse=True)
        for stale in files[16:]:
            stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png

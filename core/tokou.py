# -*- coding: utf-8 -*-
"""特攻索引 / 特攻从者 / 从者特攻对象（只读 fgo.db 的 tokou_entities、tokou_targets）。

口径：
- 索引条目是「特攻类别」（魔性/秩序/万物/爱炎…），数字是拥有该特攻的从者数；
- ``万物`` 单独归组，状态类目标（爱炎/魅惑/毒/灼伤…）放在万物组下；
- 多重特攻从者的对象按「能同时触发几重」精确分桶：三重、二重、一重，
  每个目标只出现在命中的最高重组合里，不重复画头像。
"""
from __future__ import annotations

import collections
import json

from .db import _conn
from .class_names import (class_cn as _class_cn, is_unresolved_id as _is_unresolved,
                          trait_name as _trait_name)
from .parsing import (MAX_SERVANTS, class_filter_label, select_servants)

# 索引卡分组（和特性索引相同的四段粗分 + 万物组）
INDEX_ORDER = ("0–9 / A–G", "H–N", "O–T", "U–Z", "万物", "其他")

# 目标类别名首字拼音首字母（新目标出现未收录首字时落「其他」）
_TARGET_INITIAL = {
    "七": "Q", "中": "Z", "亚": "Y", "人": "R", "从": "C", "兽": "S",
    "剑": "J", "即": "J", "善": "S", "回": "H", "圆": "Y", "地": "D",
    "复": "F", "天": "T", "女": "N", "巨": "J", "布": "B", "希": "X",
    "弓": "G", "弱": "R", "影": "Y", "恐": "K", "恶": "E", "技": "J",
    "拥": "Y", "无": "W", "星": "X", "暗": "A", "机": "J", "束": "S",
    "枪": "Q", "樱": "Y", "死": "S", "毒": "D", "活": "H", "混": "H",
    "源": "Y", "灼": "Z", "爱": "A", "狂": "K", "猛": "M", "王": "W",
    "男": "N", "目": "M", "神": "S", "秩": "Z", "精": "J", "罗": "L",
    "蛇": "S", "被": "B", "裁": "C", "诅": "Z", "超": "C", "过": "G",
    "防": "F", "阿": "A", "降": "J", "非": "F", "额": "E", "骑": "Q",
    "鬼": "G", "魅": "M", "魔": "M", "龙": "L", "万": "W",
    "他": "T", "伪": "W", "月": "Y", "冠": "G", "使": "S",
}


def _loads(raw) -> dict:
    try:
        v = json.loads(raw or "{}")
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def list_servants() -> list[dict]:
    con = _conn()
    try:
        rows = con.execute(
            "SELECT data FROM tokou_entities ORDER BY collection_no, id").fetchall()
    finally:
        con.close()
    return [_loads(r["data"]) for r in rows if _loads(r["data"])]


def all_targets() -> dict[str, dict]:
    con = _conn()
    try:
        rows = con.execute("SELECT key, data FROM tokou_targets").fetchall()
    finally:
        con.close()
    out = {}
    for r in rows:
        t = _loads(r["data"])
        if t:
            out[str(t.get("key") or r["key"])] = t
    return out


def _trait_aliases() -> dict[str, list[str]]:
    """特性索引里的简称/别名（如 兽科→魔兽型从者、动物特性→兽科从者）。"""
    try:
        con = _conn()
        try:
            rows = con.execute("SELECT key, data FROM trait_entities").fetchall()
        finally:
            con.close()
    except Exception:
        return {}
    out: dict[str, list[str]] = {}
    for r in rows:
        d = _loads(r["data"])
        aliases = [str(a) for a in (d.get("aliases") or []) if a]
        if aliases:
            out[str(d.get("key") or r["key"])] = aliases
    return out


def _targets_for(keys: list[str]) -> dict[str, dict]:
    if not keys:
        return {}
    con = _conn()
    try:
        marks = ",".join("?" for _ in keys)
        rows = con.execute(
            f"SELECT key, data FROM tokou_targets WHERE key IN ({marks})", tuple(keys)
        ).fetchall()
    finally:
        con.close()
    out = {}
    for r in rows:
        t = _loads(r["data"])
        if t:
            out[str(t.get("key") or r["key"])] = t
    return out


def for_servant(sid: str) -> dict | None:
    sid = str(sid or "")
    if not sid:
        return None
    con = _conn()
    try:
        row = con.execute(
            "SELECT data FROM tokou_entities WHERE id = ?", (sid,)).fetchone()
        if not row:
            return None
        item = _loads(row["data"])
        sv = con.execute(
            "SELECT id, name_cn, rarity, servant_class FROM servant_entities WHERE id = ?",
            (sid,)).fetchone()
    finally:
        con.close()
    if not item:
        return None
    keys = list(item.get("target_groups") or [])
    targets = _targets_for(keys)
    return {
        "item": item,
        "targets": targets,
        "servant": {
            "id": sid,
            "name": str((sv["name_cn"] if sv else "") or item.get("name") or ""),
            "rarity": int((sv["rarity"] if sv else 0) or 0),
            "class": str((sv["servant_class"] if sv else "") or item.get("class") or ""),
        },
    }


def group_sources(item: dict, group_key: str) -> list[tuple[str, str]]:
    out = []
    for a in item.get("attacks") or []:
        if group_key in (a.get("target_groups") or []):
            pair = (str(a.get("source") or ""), str(a.get("title") or ""))
            if pair not in out:
                out.append(pair)
    return out


def _initial_of(name: str) -> str:
    first = str(name or "").strip()[:1]
    if not first:
        return "其他"
    if first.isdigit():
        return "0"
    if first.isascii() and first.isalpha():
        return first.upper()
    return _TARGET_INITIAL.get(first, "其他")


def _bucket_of(name: str) -> str:
    ini = _initial_of(name)
    if ini == "其他":
        return "其他"
    if ini == "0" or "A" <= ini <= "G":
        return "0–9 / A–G"
    if "H" <= ini <= "N":
        return "H–N"
    if "O" <= ini <= "T":
        return "O–T"
    if "U" <= ini <= "Z":
        return "U–Z"
    return "其他"


def categories(items: list[dict] | None = None,
               targets: dict[str, dict] | None = None) -> list[dict]:
    """全部特攻类别（攻击者为条目）；索引/类别查询都用这一份。"""
    items = items if items is not None else list_servants()
    targets = targets if targets is not None else all_targets()
    trait_alias = _trait_aliases()
    attackers: dict[str, list[dict]] = collections.defaultdict(list)
    for it in items:
        for k in it.get("target_groups") or []:
            attackers[str(k)].append(it)

    out: list[dict] = []
    # 常规目标：特性/条件/组合条件/未知目标，按唯一实体类别列出
    for key, t in targets.items():
        if t.get("kind") == "state":
            continue
        if _is_unresolved(t.get("name") or key):
            continue
        rows = attackers.get(key) or []
        if not rows:
            continue
        raw_name = str(t.get("name") or key)
        out.append({
            "key": key, "name": _trait_name(raw_name), "raw_name": raw_name,
            "aliases": trait_alias.get(key, []),
            "kind": str(t.get("kind") or "unknown"), "group": "",
            "count": len(rows), "servants": list(rows),
            "target_count": int(t.get("count") or 0),
        })
    # 万物：独立条目，数量=万物特攻从者数
    universal = [it for it in items if it.get("universal")]
    out.append({
        "key": "universal", "name": "万物", "aliases": [],
        "kind": "universal", "group": "万物",
        "count": len(universal), "servants": universal, "target_count": 0,
    })
    # 状态目标归入万物组，但每个状态仍是可查询条目（爱炎/魅惑/毒/灼伤…）
    states = []
    for key, t in targets.items():
        if t.get("kind") != "state":
            continue
        if _is_unresolved(t.get("name") or key):
            continue
        rows = attackers.get(key) or []
        if not rows:
            continue
        raw_name = str(t.get("name") or key)
        states.append({
            "key": key, "name": _trait_name(raw_name), "raw_name": raw_name,
            "aliases": [],
            "kind": "state", "group": "万物",
            "count": len(rows), "servants": list(rows),
            "target_count": int(t.get("count") or 0),
        })
    states.sort(key=lambda e: (_initial_of(e["name"]), e["name"]))
    out.extend(states)
    return out


def _norm_query(s: str) -> str:
    t = str(s or "").strip().replace("（", "(").replace("）", ")")
    return "".join(t.split()).casefold()


def find_category(query: str, entries: list[dict] | None = None) -> dict | None:
    q = _norm_query(query)
    if not q:
        return None
    entries = entries if entries is not None else categories()
    for e in entries:
        names = [e.get("name"), e.get("raw_name"), e.get("key")] + list(e.get("aliases") or [])
        if any(q == _norm_query(n) or q == _norm_query(_trait_name(n)) for n in names):
            return e
    return None


def index_groups(entries: list[dict]) -> list[tuple[str, list[dict]]]:
    """索引分组：四段拼音区间 + 万物组；组内按首字母/名称排序。"""
    buckets: dict[str, list[dict]] = {k: [] for k in INDEX_ORDER}
    for e in entries:
        if e.get("group") == "万物":
            buckets["万物"].append(e)
        else:
            buckets[_bucket_of(e["name"])].append(e)
    out = []
    for label in INDEX_ORDER:
        rows = buckets.get(label) or []
        if not rows:
            continue
        if label == "万物":
            rows.sort(key=lambda e: (0 if e.get("kind") == "universal" else 1,
                                     _initial_of(e["name"]), e["name"]))
        else:
            rows.sort(key=lambda e: (_initial_of(e["name"]), e["name"]))
        out.append((label, rows))
    return out


def category_servants(category: dict, cls_key: str | None = None,
                      limit: int = MAX_SERVANTS) -> dict:
    return select_servants(category.get("servants") or [], cls_key, limit)


def _row_sort_key(row: dict):
    rank = row.get("class_rank")
    try:
        r = int(rank) if rank is not None else 999
    except Exception:
        r = 999
    cno = row.get("collection_no")
    try:
        c = int(cno) if cno is not None else 999999
    except Exception:
        c = 999999
    return (r, c, str(row.get("name") or ""))


def _servant_rarities() -> dict[str, int]:
    con = _conn()
    try:
        rows = con.execute("SELECT id, rarity FROM servant_entities").fetchall()
    finally:
        con.close()
    out = {}
    for r in rows:
        try:
            out[str(r["id"])] = int(r["rarity"] or 0)
        except Exception:
            out[str(r["id"])] = 0
    return out


def _with_rarity(rows, rarities: dict[str, int]) -> list[dict]:
    out = []
    for r in rows:
        d = dict(r)
        if "rarity" not in d:
            d["rarity"] = int(rarities.get(str(d.get("id") or ""), 0) or 0)
        out.append(d)
    return out


def _sorted_unique(rows) -> list[dict]:
    seen, out = set(), []
    for row in sorted((r for r in rows or [] if isinstance(r, dict)),
                      key=_row_sort_key):
        sid = str(row.get("id") or "")
        if sid and sid in seen:
            continue
        if sid:
            seen.add(sid)
        out.append(row)
    return out


def combo_groups(model: dict, category: dict | None = None,
                 limit: int = 100) -> dict:
    """从者特攻对象：按命中的全部类别组合精确分桶。

    - 默认：每个目标只落在它能触发的最高重组合（如三重/二重/一重），不重复；
    - 传 category：只看该类别的全部对象，不截断；
    - 默认总计超过 limit 时，优先从当前头像最多的组合里省略，并保留每组至少 1 位。
    """
    item = model.get("item") or {}
    targets = model.get("targets") or {}
    name = str(item.get("name") or (model.get("servant") or {}).get("name") or "")
    if item.get("universal"):
        return {"universal": True, "name": name, "groups": [], "notes": []}
    keys = [k for k in (item.get("target_groups") or [])
            if k in targets and not _is_unresolved((targets.get(k) or {}).get("name") or k)]
    rarities = _servant_rarities() if not item.get("universal") else {}

    if category is not None:
        key = str(category.get("key") or "")
        if key not in keys:
            return {"error": "not_for_servant", "name": name,
                    "category": category, "groups": [], "notes": []}
        t = targets.get(key) or {}
        rows = _with_rarity(_sorted_unique(t.get("servants") or []), rarities)
        note = ""
        if not rows:
            note = str(t.get("note") or (
                "状态特攻；无固定从者列表" if t.get("kind") == "state" else "无固定从者名单"))
        label = f"特攻从者--{_trait_name(t.get('name') or key)}"
        group = {"keys": [key], "names": [_trait_name(t.get("name") or key)],
                 "label": label, "rows": rows, "shown": list(rows),
                 "total": len(rows), "omitted": 0, "note": note}
        return {"universal": False, "name": name, "groups": [group],
                "notes": [note] if note else []}

    usable = [k for k in keys
              if (targets.get(k) or {}).get("kind") in ("trait", "condition", "unknown")
              and (targets.get(k) or {}).get("servants")]
    notes = []
    for k in keys:
        if k in usable:
            continue
        t = targets.get(k) or {}
        if _is_unresolved(t.get("name") or k):
            continue
        note_name = _trait_name(t.get("name") or k)
        if t.get("kind") == "state":
            notes.append(f"{note_name}：{t.get('note') or '状态特攻；无固定从者列表'}")
        else:
            notes.append(f"{note_name}：{t.get('note') or '无固定从者名单'}")

    member_keys: dict[str, list[str]] = collections.defaultdict(list)
    row_by_sid: dict[str, dict] = {}
    for k in usable:
        for row in (targets.get(k) or {}).get("servants") or []:
            sid = str(row.get("id") or "")
            if not sid:
                continue
            row_by_sid.setdefault(sid, row)
            member_keys[sid].append(k)
    buckets: dict[tuple, list[dict]] = collections.defaultdict(list)
    for sid, matched in member_keys.items():
        sub = tuple(k for k in usable if k in matched)
        buckets[sub].append(row_by_sid[sid])

    groups = []
    for sub in sorted(buckets, key=lambda s: (-len(s), tuple(usable.index(k) for k in s))):
        rows = _with_rarity(_sorted_unique(buckets[sub]), rarities)
        names = [_trait_name((targets.get(k) or {}).get("name") or k) for k in sub]
        groups.append({
            "keys": list(sub), "names": names,
            "label": "特攻从者--" + "，".join(names),
            "rows": rows, "shown": list(rows),
            "total": len(rows), "omitted": 0,
        })

    if limit and limit > 0:
        total = sum(len(g["shown"]) for g in groups)
        if total > limit:
            # 只能省略「单重」（只命中一个类别）的从者头像；二重/三重组合必须完整保留。
            while total > limit:
                multi_left = [i for i, g in enumerate(groups)
                              if len(g.get("keys") or []) == 1 and len(g["shown"]) > 1]
                if multi_left:
                    idx = max(multi_left, key=lambda i: (len(groups[i]["shown"]), -i))
                else:
                    # 单重都只剩 1 位仍超限时，才允许把单重组降到 0；绝不动多重组合
                    only_one = [i for i, g in enumerate(groups)
                                if len(g.get("keys") or []) == 1 and len(g["shown"]) > 0]
                    if not only_one:
                        break
                    idx = max(only_one, key=lambda i: (len(groups[i]["shown"]), -i))
                groups[idx]["shown"].pop()
                total -= 1
            for g in groups:
                g["omitted"] = g["total"] - len(g["shown"])
    return {"universal": False, "name": name, "groups": groups, "notes": notes}


def _tag_text(item: dict) -> str:
    tags = []
    if item.get("universal"):
        tags.append("万物")
    if item.get("multiple"):
        tags.append("多重")
    return "".join(f"[{t}]" for t in tags)


def _group_by_class(servants: list[dict]):
    groups = {}
    for s in servants:
        key = ((int(s.get("class_rank")) if s.get("class_rank") is not None else 999),
               str(s.get("class") or "unknown"))
        groups.setdefault(key, []).append(s)
    return [(k, groups[k]) for k in sorted(groups)]


def format_index(entries: list[dict] | None = None) -> str:
    entries = entries if entries is not None else categories()
    ids = {str(it.get("id")) for e in entries for it in (e.get("servants") or [])}
    lines = [f"【特攻索引】共 {len(entries)} 个特攻 · 收录 {len(ids)} 位特攻从者"]
    for label, rows in index_groups(entries):
        lines.append(f"[{label}] " + "、".join(
            f"{e['name']}（{int(e.get('count') or 0)}）" for e in rows))
    lines.append("查某类特攻从者：fgo从者特攻 <类别> [职阶]")
    lines.append("查某从者特攻对象：fgo从者特攻对象 <从者> [类别]")
    return "\n".join(lines)


def format_category_list(category: dict, cls_key: str | None = None,
                         cls_label: str | None = None) -> str:
    items = category.get("servants") or []
    sel = select_servants(items, cls_key, MAX_SERVANTS)
    label = cls_label or sel.get("cls_label") or ""
    title = _trait_name(category.get("name") or "")
    head = f"【特攻从者】{title} · {sel['matched']} 位"
    if sel["truncated"]:
        head += f"（仅展示前 {sel['shown']} 位）"
    lines = [head]
    if sel["truncated"]:
        lines.append(
            f"⚠ 未展示完全：另有 {sel['hidden']} 位未展示；可按职阶筛选：职阶词加在末尾")
    elif cls_key:
        lines.append(f"已按职阶筛选：{label}（该类别共 {sel['total']} 位）")
    if not sel["servants"]:
        lines.append("该职阶没有对应特攻从者。" if cls_key else "暂无特攻从者。")
    for (_, cls), group_rows in _group_by_class(sel["servants"]):
        cls_cn = _class_cn(cls, group_rows[0].get("class_cn"))
        names = []
        for it in group_rows:
            extra = "*" if it.get("jp_only") else ""
            names.append(f"{it.get('name', '')}(#{it.get('collection_no')}){extra}{_tag_text(it)}")
        lines.append(f"{cls_cn}（{len(group_rows)}）：" + "、".join(names))
    return "\n".join(lines)


def format_list(items: list[dict], cls_key: str | None = None,
                cls_label: str | None = None) -> str:
    """兼容旧调用：列出拥有特攻的从者（新卡片入口走 format_category_list）。"""
    if not items:
        return "尚未同步特攻数据。"
    sel = select_servants(items, cls_key, MAX_SERVANTS)
    label = cls_label or sel.get("cls_label") or ""
    if sel["truncated"]:
        head = f"【特攻从者】共 {sel['matched']} 位 · 仅展示前 {sel['shown']} 位"
    elif cls_key:
        head = f"【特攻从者】仅看 {label}：{sel['matched']} 位"
    else:
        head = f"【特攻从者】{sel['matched']} 位"
    lines = [head]
    if sel["truncated"]:
        lines.append(f"⚠ 未展示完全：另有 {sel['hidden']} 位未展示")
    elif cls_key:
        lines.append(f"已按职阶筛选：{label}（该清单共 {sel['total']} 位）")
    for (_, cls), group_rows in _group_by_class(sel["servants"]):
        cls_cn = _class_cn(cls, group_rows[0].get("class_cn"))
        names = []
        for it in group_rows:
            extra = "*" if it.get("jp_only") else ""
            names.append(f"{it.get('name', '')}(#{it.get('collection_no')}){extra}{_tag_text(it)}")
        lines.append(f"{cls_cn}（{len(group_rows)}）：" + "、".join(names))
    return "\n".join(lines)


def _servant_marks(s: dict) -> str:
    note = str(s.get("note") or "")
    mark = "*" if s.get("jp_only") else ""
    if "仅部分形态" in note:
        try:
            from .db import form_labels_from_note
            flabel = form_labels_from_note(s.get("id"), note)
        except Exception:
            flabel = ""
        mark += f"[{flabel}]" if flabel else "[部分形态]"
    if "Mooncell" in note:
        mark += "[Mooncell补充]"
    return mark


def format_targets(model: dict, category: dict | None = None) -> str:
    if not model:
        return "未找到从者特攻信息。"
    item = model.get("item") or {}
    sv = model.get("servant") or {}
    name = item.get("name") or sv.get("name") or ""
    if item.get("universal"):
        return f"{name}是万物特攻从者"
    combos = combo_groups(model, category=category)
    if combos.get("error") == "not_for_servant":
        return f"{name}没有「{(combos.get('category') or {}).get('name', '')}」特攻。"
    lines = [f"【从者特攻】{name}（{_class_cn(item.get('class') or '', item.get('class_cn') or '')} · No.{item.get('collection_no', '')}）"]
    tags = []
    if item.get("multiple"):
        tags.append("多重特攻")
    if category:
        tags.append(f"筛选类别：{category.get('name')}")
    if tags:
        lines.append("标签：" + "、".join(tags))
    for g in combos.get("groups") or []:
        suffix = f"　{g['total']} 位"
        if g.get("omitted"):
            suffix += f"（省略 {g['omitted']} 位头像）"
        lines.append(f"{g['label']}{suffix}")
        if not g.get("shown"):
            if g.get("note"):
                lines.append("  " + str(g["note"]))
            else:
                lines.append("  无匹配从者。")
        else:
            for (_, cls), group_rows in _group_by_class(g["shown"]):
                cls_cn = _class_cn(cls, group_rows[0].get("class_cn"))
                names = [f"{s.get('name', '')}(#{s.get('collection_no')}){_servant_marks(s)}"
                         for s in group_rows]
                lines.append(f"  {cls_cn}（{len(group_rows)}）：" + "、".join(names))
        if g.get("omitted"):
            lines.append(f"  …… 等 {g['omitted']} 位（头像省略）")
    for note in combos.get("notes") or []:
        if note:
            lines.append("说明：" + note)
    if not combos.get("groups") and not combos.get("notes"):
        lines.append("没有找到该从者的技能/宝具特攻对象。")
    return "\n".join(lines)


def format_targets_plain(model: dict, cls_key: str | None = None,
                         cls_label: str | None = None) -> str:
    """兼容旧测试/调用的纯文本摘要。"""
    return format_targets(model)

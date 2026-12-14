"""FGOUID 本地索引查询（SQLite，只读，运行时零 wiki 依赖）。"""
from __future__ import annotations

from .stars import text as _star_text

import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
OVERRIDES_PATH = Path(__file__).resolve().parent.parent / "overrides" / "aliases.json"
_OVERRIDES: dict[str, str] | None = None


def _overrides() -> dict[str, str]:
    global _OVERRIDES
    if _OVERRIDES is None:
        try:
            import json
            _OVERRIDES = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
        except Exception:
            _OVERRIDES = {}
    return _OVERRIDES


def _resolve(query: str) -> str:
    q = (query or "").strip()
    return _overrides().get(q, q)


def _conn() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con



# 职阶 → 中文短名（展示用）
CLASS_CN = {
    "saber": "剑", "archer": "弓", "lancer": "枪", "rider": "骑", "caster": "术",
    "assassin": "杀", "berserker": "狂", "ruler": "裁", "avenger": "仇",
    "alterego": "丑", "mooncancer": "月", "foreigner": "外", "pretender": "伪",
    "shielder": "盾", "beast": "兽",
}

# 职阶别名：中文 / 英文 / 日文都认，长的优先匹配（「アルターエゴ」不能被「エゴ」抢）
CLASS_TOKENS: list[tuple[str, str]] = sorted({
    ("saber", "saber"), ("剑", "saber"), ("剑士", "saber"), ("剑阶", "saber"),
    ("セイバー", "saber"), ("剣", "saber"), ("剣士", "saber"),
    ("archer", "archer"), ("弓", "archer"), ("弓兵", "archer"), ("弓阶", "archer"),
    ("アーチャー", "archer"),
    ("lancer", "lancer"), ("枪", "lancer"), ("枪兵", "lancer"), ("枪阶", "lancer"),
    ("ランサー", "lancer"), ("槍", "lancer"),
    ("rider", "rider"), ("骑", "rider"), ("骑兵", "rider"), ("骑阶", "rider"),
    ("ライダー", "rider"), ("騎", "rider"),
    ("caster", "caster"), ("术", "caster"), ("术阶", "caster"), ("魔术师", "caster"),
    ("キャスター", "caster"), ("術", "caster"),
    ("assassin", "assassin"), ("杀", "assassin"), ("杀阶", "assassin"),
    ("暗杀者", "assassin"), ("アサシン", "assassin"), ("殺", "assassin"),
    ("berserker", "berserker"), ("狂", "berserker"), ("狂阶", "berserker"),
    ("バーサーカー", "berserker"), ("狂战士", "berserker"),
    ("ruler", "ruler"), ("裁", "ruler"), ("尺", "ruler"), ("裁定者", "ruler"),
    ("ルーラー", "ruler"),
    ("avenger", "avenger"), ("仇", "avenger"), ("复仇者", "avenger"),
    ("アヴェンジャー", "avenger"),
    ("alterego", "alterego"), ("丑", "alterego"), ("他我", "alterego"),
    ("他人格", "alterego"),
    ("アルターエゴ", "alterego"),
    ("mooncancer", "mooncancer"), ("mc", "mooncancer"), ("月", "mooncancer"),
    ("月之癌", "mooncancer"),
    ("ムーンキャンサー", "mooncancer"),
    ("foreigner", "foreigner"), ("外", "foreigner"), ("降", "foreigner"),
    ("降临者", "foreigner"),
    ("フォーリナー", "foreigner"), ("フォーリナ", "foreigner"),
    ("pretender", "pretender"), ("伪", "pretender"), ("詐", "pretender"),
    ("伪装者", "pretender"), ("伪装", "pretender"),
    ("プリテンダー", "pretender"),
    ("shielder", "shielder"), ("盾", "shielder"), ("盾兵", "shielder"), ("シールダー", "shielder"),
    ("beast", "beast"), ("兽", "beast"), ("ビースト", "beast"),
}, key=lambda kv: -len(kv[0]))

STAR_RE = re.compile(r"\s*(?:★\s*(\d)|([1-5一二三四五])\s*星)\s*")


def _parse_servant_query(query: str) -> tuple[str, str | None, int | None]:
    """把「剑 伊吹童子」「伊吹童子 5星」「berserker5★伊吹童子」拆成 (名字, 职阶, 星级)。"""
    q = (query or "").strip()
    cls = None
    star = None
    m = STAR_RE.search(q)
    if m:
        raw = m.group(1) or m.group(2)
        star = int(raw) if str(raw).isdigit() else "一二三四五".index(raw) + 1
        q = (q[: m.start()] + " " + q[m.end():]).strip()
    for token, cid in CLASS_TOKENS:
        if q.lower().startswith(token) and len(q) > len(token):
            rest = q[len(token):].strip(" ·・-／/")
            if rest:
                cls = cid
                q = rest
                break
    return q, cls, star


def parse_servant_query(query: str) -> tuple[str, str | None, int | None]:
    """对外暴露的查询解析（名字 / 职阶 / 星级）。"""
    return _parse_servant_query(_resolve(query))


# 图鉴编号查询：002 / #002 / No.2 / 图鉴2
_CNO_PATTERNS = (
    re.compile(r"^#?(\d{1,6})$"),
    re.compile(r"^no\.?\s*(\d{1,6})$", re.I),
    re.compile(r"^图鉴\s*#?(\d{1,6})$"),
)


def parse_cno(query: str) -> int | None:
    """从查询里解析图鉴编号（002 / #2 / No.2 / 图鉴2）。"""
    q = (query or "").strip()
    for pat in _CNO_PATTERNS:
        m = pat.match(q)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                return None
    return None


def _entity_rows(con, sql, params):
    """单行表查询 → 兼容旧 row 的 dict（name/region 由进度投影）。"""
    out = []
    for r in con.execute(sql, params):
        d = dict(r)
        d["name"] = d.get("name_cn") or d.get("name_jp") or ""
        d["region"] = "CN" if d.get("cn_released") else "JP"
        out.append(d)
    return out


def _search_rows(con, query: str, limit: int = 12, allow_cno: bool = True):
    """查询顺序：图鉴编号 → 名称完全一致 → 别名 → 前缀/包含。

    ``allow_cno=False`` 用于自由查询 ``fgo215``：只认名称/别名，不把数字当编号。
    """
    q = (query or "").strip()
    if not q:
        return []
    if allow_cno:
        cno = parse_cno(q)
        if cno is not None:
            rows = _entity_rows(
                con,
                "SELECT s.* FROM servant_cno c JOIN servant_entities s ON s.id = c.id"
                " WHERE c.cno = ? ORDER BY s.cn_released DESC", (cno,))
            if not rows:
                rows = _entity_rows(
                    con, "SELECT * FROM servant_entities WHERE id = ?", (cno,))
            if rows:
                return rows
    rows = _entity_rows(
        con,
        "SELECT * FROM servant_entities WHERE name_cn = ? OR name_jp = ?"
        " ORDER BY cn_released DESC LIMIT ?",
        (q, q, limit))
    if rows:
        return rows
    rows = _entity_rows(
        con,
        "SELECT * FROM servant_entities WHERE id IN"
        " (SELECT entity_id FROM aliases WHERE alias = ? AND entity_type = 'servant')",
        (q,))
    if rows:
        return rows
    for pattern in (f"{q}%", f"%{q}%"):
        rows = _entity_rows(
            con,
            "SELECT * FROM servant_entities WHERE name_cn LIKE ? OR name_jp LIKE ?"
            " ORDER BY cn_released DESC LIMIT ?",
            (pattern, pattern, limit))
        if rows:
            return rows
    return []


def _dedupe(rows) -> list:
    """同一个 id 的国服/日服两条记录只留国服那条。"""
    seen, out = set(), []
    for r in rows:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        out.append(r)
    return out


def find_servants(query: str, allow_cno: bool = True) -> list:
    """从者查询：支持「职阶 + 名称」「名称 + 星级」，返回全部候选（重名不吃掉）。"""
    q = _resolve(query)
    con = _conn()
    try:
        rows = _dedupe(_search_rows(con, q, allow_cno=allow_cno))
        if rows:
            return rows
        name, cls, star = _parse_servant_query(q)
        if not name or (cls is None and star is None):
            return []
        rows = _dedupe(_search_rows(con, name, allow_cno=allow_cno))
        if cls:
            rows = [r for r in rows if (r["servant_class"] or "").lower() == cls]
        if star:
            rows = [r for r in rows if int(r["rarity"] or 0) == star]
        return rows
    finally:
        con.close()

def _lookup(con, table: str, entity_type: str, query: str, name_col: str = "name"):
    q = (query or "").strip()
    if not q:
        return None
    if table == "servants":
        row = con.execute(
            "SELECT * FROM servant_entities WHERE id IN"
            " (SELECT entity_id FROM aliases WHERE alias = ? AND entity_type = 'servant') LIMIT 1",
            (q,)).fetchone()
        if row is None:
            for pattern in (q, f"{q}%", f"%{q}%"):
                row = con.execute(
                    "SELECT * FROM servant_entities WHERE name_cn LIKE ? OR name_jp LIKE ? LIMIT 1",
                    (pattern, pattern)).fetchone()
                if row:
                    break
        if row is None:
            return None
        d = dict(row)
        d["name"] = d.get("name_cn") or d.get("name_jp") or ""
        d["region"] = "CN" if d.get("cn_released") else "JP"
        return d
    if table == "craft_essences":        # 礼装单行表：按进度排序，中日名都查
        row = con.execute(
            """SELECT * FROM craft_essences
                WHERE id IN (SELECT entity_id FROM aliases
                              WHERE alias = ? AND entity_type = 'ce') LIMIT 1""",
            (q,)).fetchone()
        if row:
            return row
        for pattern in (q, f"{q}%", f"%{q}%"):
            row = con.execute(
                """SELECT * FROM craft_essences WHERE name LIKE ? OR name_jp LIKE ?
                    ORDER BY cn_released DESC, name LIMIT 1""",
                (pattern, pattern)).fetchone()
            if row:
                return row
        return None
    row = con.execute(
        f"""SELECT t.* FROM {table} t
            WHERE t.id IN (SELECT entity_id FROM aliases WHERE alias = ? AND entity_type = ?)
            ORDER BY CASE t.region WHEN 'CN' THEN 0 ELSE 1 END LIMIT 1""",
        (q, entity_type),
    ).fetchone()
    if row:
        return row
    for pattern in (q, f"{q}%", f"%{q}%"):
        row = con.execute(
            f"""SELECT * FROM {table} WHERE {name_col} LIKE ?
                ORDER BY CASE region WHEN 'CN' THEN 0 ELSE 1 END LIMIT 1""",
            (pattern,),
        ).fetchone()
        if row:
            return row
    return None


def find_servant_id(query: str) -> str | None:
    row = find_servant(query)
    return row["id"] if row else None


_SVT_REF_RE = re.compile(r"\[servantName\s+(\d+)\]\(([^)]*)\)")


def clean_ce_effect(text: str) -> str:
    """清洗礼装效果里的 Atlas 模板残留：[servantName 205300](弓兵) → 阿尔托莉雅(Archer)。

    Atlas 的礼装技能 detail 会直接带这个占位符；旧 wiki 解析器会替换掉，
    这里在插件侧做同样处理，礼装卡/从者卡羁绊模块才不会露出原始标记。
    """
    text = (text or "").strip()
    if not text:
        return ""
    lead = False

    def _repl(m):
        nonlocal lead
        if m.start() == 0:
            lead = True
        try:
            con = _conn()
            try:
                row = con.execute(
                    "SELECT name_cn, name_jp, servant_class FROM servant_entities WHERE id = ?",
                    (m.group(1),)).fetchone()
            finally:
                con.close()
        except sqlite3.Error:
            row = None
        if row is None:
            return f"({m.group(2)})" if m.group(2) else ""
        name = row["name_cn"] or row["name_jp"] or ""
        klass = str(row["servant_class"] or "").capitalize()
        return f"{name}({klass})" if klass else name

    text = _SVT_REF_RE.sub(_repl, text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)   # 其它 markdown 链接去壳
    if lead and not text.startswith(("只有", "只有当")):
        text = "只有" + text
    return re.sub(r"\s+", " ", text).strip()


CE_TYPE_CN = {
    "servantEquip": "从者牵绊礼装", "normal": "普通礼装", "heroine": "剧情礼装",
    "eventReward": "活动奖励", "limited": "限定礼装", "storyLimited": "剧情限定",
    "valentine": "情人节礼物",
}


def servant_bond(svt_id) -> dict:
    """羁绊礼装模块的数据：bond_ce（wiki 映射）+ 礼装表 + 卡面/效果。

    wiki 的从者 canonical 不再带羁绊礼装链接，运行时从本地索引补，避免卡片缺模块。
    """
    import json

    try:
        con = _conn()
        try:
            row = con.execute(
                "SELECT ce_id FROM bond_ce WHERE svt_id = ? LIMIT 1",
                (str(svt_id),)).fetchone()
            if not row or not row["ce_id"]:
                return {}
            cid = str(row["ce_id"])
            ce = con.execute(
                "SELECT name, name_jp, rarity, cost, ce_type, effect"
                " FROM craft_essences WHERE id = ?", (cid,)).fetchone()
            det = con.execute(
                "SELECT art_url, effects FROM ce_details WHERE id = ?", (cid,)).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return {}
    if ce is None:
        return {}
    effect = ""
    if det is not None and det["effects"]:
        try:
            effs = json.loads(det["effects"])
            if effs:
                effect = str(effs[0].get("detail") or "")
        except Exception:
            effect = ""
    if not effect:
        effect = str(ce["effect"] or "")
    effect = clean_ce_effect(effect.replace("[最大解放]", ""))
    return {
        "ce_id": cid,
        "name": ce["name"] or "",
        "name_jp": ce["name_jp"] or "",
        "type": CE_TYPE_CN.get(str(ce["ce_type"] or ""), str(ce["ce_type"] or "")),
        "rarity": "★" * int(ce["rarity"] or 0),
        "cost": ce["cost"] or "",
        "effect": effect,
        "img_url": (det["art_url"] if det is not None else "") or "",
    }


def load_card_model(servant_id: str, region: str | None = None) -> dict | None:
    """按进度取卡模型：region=JP/最新 → latest_data；否则 current_data。

    存储是单行 servant_card_entities(current_data, latest_data)；
    国服未实装时 current_data 为空，自动回退到 latest_data（反之亦然）。
    """
    import json
    import zlib

    want_latest = str(region or "CN").upper() in ("JP", "LATEST", "最新")
    con = _conn()
    try:
        row = con.execute(
            "SELECT current_data, latest_data FROM servant_card_entities WHERE id=?",
            (servant_id,)).fetchone()
        if row is None:
            return None
        def _load(blob):
            return json.loads(zlib.decompress(blob)) if blob is not None else None

        cn, jp = _load(row[0]), _load(row[1])
        model = (jp if want_latest else cn) or cn or jp
        if model is None:
            return None
        used = "JP" if (want_latest and jp is not None) else "CN"
        if (want_latest and jp is None) or (not want_latest and cn is None):
            used = "CN" if used == "JP" else "JP"
        # 立绘/灵衣：国服和谐过，展示优先用日服原版（数据技能仍按进度走）
        art_src = jp if (jp and jp.get("art_urls")) else (cn if (cn and cn.get("art_urls")) else None)
        if art_src:
            if art_src.get("art_urls"):
                model["art_urls"] = art_src["art_urls"]
            if art_src.get("art_url"):
                model["art_url"] = art_src["art_url"]
        if model.get("art_url"):
            # 没有 art_urls 的老模型/手工卡也优先日服原版；404 时 fetch 回退 CN
            model["art_url"] = model["art_url"].replace("/CN/", "/JP/")
        model["_region"] = used
        return model
    except Exception:
        return None
    finally:
        con.close()

def find_servant(query: str):
    con = _conn()
    try:
        return _lookup(con, "servants", "servant", query)
    finally:
        con.close()


def find_ce(query: str):
    con = _conn()
    try:
        return _lookup(con, "craft_essences", "ce", _resolve(query))
    finally:
        con.close()


def format_servant(row: sqlite3.Row) -> str:
    
    lines = [f"【{row['name']}】{_star_text(row['rarity'])} {row['servant_class']}"]
    if row["name_jp"] and row["name_jp"] != row["name"]:
        lines.append(f"日文名：{row['name_jp']}")
    meta = [f"{label} {row[key]}" for label, key in (("属性", "alignment"), ("阵营", "camp"), ("性别", "gender")) if row[key]]
    if meta:
        lines.append("｜".join(meta))
    if row["atk_base"] and row["atk_max"]:
        lines.append(f"攻击 {row['atk_base']} → {row['atk_max']}（Lv.{row['max_level'] or 90}）")
    if row["hp_base"] and row["hp_max"]:
        lines.append(f"HP {row['hp_base']} → {row['hp_max']}（Lv.{row['max_level'] or 90}）")
    if row["traits"]:
        lines.append(f"特性：{row['traits'][:120]}")
        # 按灵基变化的属性（fgo-wiki 只记基础灵基，这里补上每档）
        try:
            con = _conn()
            try:
                asc = list(con.execute(
                    "SELECT asc, alignment, attribute, traits FROM svt_ascension"
                    " WHERE svt_id = ? ORDER BY asc", (str(row["id"]),)))
            finally:
                con.close()
        except sqlite3.Error:
            asc = []
        if asc:
            # 归并成官方 3 档灵基：连续相同的合并成「灵基1-2」
            seq = []
            for a in asc:
                stage = asc_label(int(a["asc"]))
                text = (f"{a['alignment']}（{a['attribute']}）" if a["alignment"]
                        else str(a["attribute"] or ""))
                if seq and seq[-1][0] == text and seq[-1][2] == stage:
                    seq[-1] = (text, seq[-1][1], stage)          # 同一档重复索引
                elif seq and seq[-1][0] == text and seq[-1][2] + 1 == stage:
                    seq[-1] = (text, seq[-1][1], stage)          # 连续两档相同 → 合并
                else:
                    seq.append((text, stage, stage))
            if len(seq) > 1:
                lines.append("灵基属性：" + "　".join(
                    f"{t} 灵基{a if a == b else f'{a}-{b}'}" for t, a, b in seq))
        else:
            lines.append("　（部分从者特性随灵基变化，这里按基础灵基展示）")
    if row["gacha"]:
        lines.append(f"卡池：{row['gacha']}")
    lines.append(f"（{row['region']} 数据｜ID {row['id']}）")
    return "\n".join(lines)


def format_ce(row: sqlite3.Row) -> str:
    lines = [f"【{row['name']}】{_star_text(row['rarity'])} COST {row['cost']}｜{row['ce_type']}"]
    if row["effect"]:
        lines.append(f"效果：{row['effect'][:200]}")
    lines.append(f"（{row['region']} 数据｜ID {row['id']}）")
    return "\n".join(lines)


def search_events(query: str = "", limit: int = 5):
    con = _conn()
    today = date.today().isoformat()
    try:
        if query.strip():
            return con.execute(
                "SELECT * FROM events WHERE name LIKE ? ORDER BY start_time DESC LIMIT ?",
                (f"%{query.strip()}%", limit),
            ).fetchall()
        end_window = (date.today() + timedelta(days=730)).isoformat()
        rows = con.execute(
            "SELECT * FROM events WHERE start_time >= ? AND start_time <= ? ORDER BY start_time ASC LIMIT ?",
            (today, end_window, limit),
        ).fetchall()
        if rows:
            return rows
        return con.execute(
            "SELECT * FROM events WHERE start_time < ? ORDER BY start_time DESC LIMIT ?",
            (today, limit),
        ).fetchall()
    finally:
        con.close()


def _official_event_dict(r) -> dict:
    return {
        "id": str(r["id"]),
        "name": r["title"] or "",
        "region": "CN",
        "event_type": "维护" if (r["kind"] or "") == "maint" else "活动",
        "start_time": (r["start_at"] or "")[:10],
        "end_time": (r["end_at"] or "")[:10],
        "status": "",
        "banner": r["banner_url"] or "",
        "file": "",
        "title": r["title"] or "",
        "kind": "维护" if (r["kind"] or "") == "maint" else "活动",
        "start_at": (r["start_at"] or "")[:10],
        "end_at": (r["end_at"] or "")[:10],
        "end_guess": 0,
    }


def search_official_events(query: str = "", limit: int = 5, include_maint: bool = False):
    """官网活动（official_events，只读）。默认只取活动，日历再单独带维护。"""
    con = _conn()
    today = date.today().isoformat()
    try:
        sql = "SELECT * FROM official_events WHERE 1=1"
        params: list = []
        if not include_maint:
            sql += " AND kind = 'event'"
        if (query or "").strip():
            sql += " AND title LIKE ?"
            params.append(f"%{query.strip()}%")
            sql += " ORDER BY start_at DESC LIMIT ?"
        else:
            sql += (" AND start_at != '' AND (end_at = '' OR end_at >= ?)"
                    " ORDER BY start_at ASC LIMIT ?")
            params.append(today)
        params.append(limit)
        return [_official_event_dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()


def _official_gacha_dict(r) -> dict:
    return {
        "id": str(r["id"]),
        "name": r["title"] or "",
        "region": "CN",
        "gacha_type": "卡池",
        "status": "",
        "start_time": (r["start_at"] or "")[:10],
        "end_time": (r["end_at"] or "")[:10],
        "up_servants": "",
        "banner": r["banner_url"] or "",
        "file": "",
    }


def search_official_gacha(query: str = "", limit: int = 5):
    con = _conn()
    today = date.today().isoformat()
    try:
        sql = "SELECT * FROM official_gacha WHERE 1=1"
        params: list = []
        if (query or "").strip():
            sql += " AND title LIKE ?"
            params.append(f"%{query.strip()}%")
            sql += " ORDER BY start_at DESC LIMIT ?"
        else:
            sql += (" AND start_at != '' AND (end_at = '' OR end_at >= ?)"
                    " ORDER BY start_at ASC LIMIT ?")
            params.append(today)
        params.append(limit)
        return [_official_gacha_dict(r) for r in con.execute(sql, params).fetchall()]
    finally:
        con.close()


def official_calendar(limit: int = 60) -> list[dict]:
    """日历数据：活动 + 维护（official_events）+ 卡池（official_gacha）。"""
    con = _conn()
    today = date.today().isoformat()
    try:
        ev = [_official_event_dict(r) for r in con.execute(
            "SELECT * FROM official_events WHERE end_at = '' OR end_at >= ?"
            " ORDER BY start_at ASC LIMIT ?", (today, limit)).fetchall()]
        ga = [_official_gacha_dict(r) for r in con.execute(
            "SELECT * FROM official_gacha WHERE end_at = '' OR end_at >= ?"
            " ORDER BY start_at ASC LIMIT ?", (today, limit)).fetchall()]
    finally:
        con.close()
    items = []
    for r in ev:
        items.append({"id": r["id"], "title": r["title"], "kind": r["kind"],
                      "start_at": r["start_at"], "end_at": r["end_at"], "end_guess": 0})
    for r in ga:
        items.append({"id": r["id"], "title": r["name"], "kind": "召唤",
                      "start_at": r["start_time"], "end_at": r["end_time"], "end_guess": 0})
    return items


def list_gacha(query: str = "", limit: int = 5):
    con = _conn()
    today = date.today().isoformat()
    try:
        if query.strip():
            return con.execute(
                "SELECT * FROM gacha WHERE name LIKE ? ORDER BY start_time ASC LIMIT ?",
                (f"%{query.strip()}%", limit),
            ).fetchall()
        return con.execute(
            "SELECT * FROM gacha WHERE start_time >= ? ORDER BY start_time ASC LIMIT ?",
            (today, limit),
        ).fetchall()
    finally:
        con.close()


def format_gacha(rows) -> str:
    if not rows:
        return "没有找到卡池"
    out = []
    for r in rows:
        span = f"{r['start_time']} ~ {r['end_time']}" if r["start_time"] else "时间未知"
        out.append(f"· {r['name']}（{r['region']}）\n  {span}｜{r['status']}")
        if r["up_servants"]:
            out.append(f"  UP：{r['up_servants'][:120]}")
    return "\n".join(out)


# ---------------------------------------------------------------- 礼装 / 御主衣服
def find_ces(query: str, limit: int = 12, allow_cno: bool = True) -> list:
    """礼装查询：图鉴编号 → 名称完全一致 → 前缀/包含 → 别名（同名不合并）。"""
    q = _resolve(query).strip()
    if not q:
        return []
    con = _conn()
    try:
        if allow_cno:
            cno = parse_cno(q)
            if cno is not None:
                rows = con.execute(
                    """SELECT c.* FROM ce_details d JOIN craft_essences c ON c.id = d.id
                        WHERE d.collection_no = ?
                     ORDER BY c.cn_released DESC, c.name LIMIT ?""",
                    (cno, limit)).fetchall()
                if rows:
                    return _dedupe(rows)
        rows = con.execute(
            """SELECT * FROM craft_essences WHERE name = ? OR name_jp = ?
             ORDER BY cn_released DESC, name LIMIT ?""",
            (q, q, limit)).fetchall()
        if rows:
            return _dedupe(rows)
        seen, out = set(), []
        for pattern in (f"{q}%", f"%{q}%"):
            rows = con.execute(
                """SELECT * FROM craft_essences WHERE name LIKE ? OR name_jp LIKE ?
                 ORDER BY cn_released DESC, name LIMIT ?""",
                (pattern, pattern, limit),
            ).fetchall()
            for r in _dedupe(rows):
                if r["id"] in seen:
                    continue
                seen.add(r["id"])
                out.append(r)
            if len(out) >= limit:
                break
        if out:
            return out[:limit]
        rows = con.execute(
            """SELECT DISTINCT t.* FROM craft_essences t
                WHERE t.id IN (SELECT entity_id FROM aliases
                                WHERE alias = ? AND entity_type = 'ce')
             ORDER BY t.cn_released DESC, t.name LIMIT ?""",
            (q, limit)).fetchall()
        return _dedupe(rows)[:limit]
    finally:
        con.close()


def find_mystic_codes(query: str, limit: int = 12) -> list:
    """御主衣服（魔术礼装）查询：别名 → 名称/日文名包含。"""
    q = _resolve(query).strip()
    if not q:
        return []
    con = _conn()
    try:
        rows = con.execute(
            """SELECT DISTINCT t.* FROM mystic_codes t
                WHERE t.id IN (SELECT entity_id FROM aliases
                                WHERE alias = ? AND entity_type = 'mystic')
             ORDER BY CAST(t.id AS INTEGER)""",
            (q,),
        ).fetchall()
        if rows:
            return list(rows)
        # 名称大多以「魔术礼装·」开头，只按前缀会漏掉一多半 → 前缀 + 包含合并
        seen, out = set(), []
        for pattern in (q, f"{q}%", f"%{q}%"):
            rows = con.execute(
                """SELECT * FROM mystic_codes
                    WHERE name LIKE ? OR name_jp LIKE ?
                 ORDER BY CAST(id AS INTEGER) LIMIT ?""",
                (pattern, pattern, limit),
            ).fetchall()
            for r in rows:
                if r["id"] in seen:
                    continue
                seen.add(r["id"])
                out.append(r)
            if len(out) >= limit:
                break
        return out[:limit]
    finally:
        con.close()


def _fmt_cd(cd: str) -> str:
    """冷却 15→15→…→13 压成「15 → 13」。"""
    parts = [p.strip() for p in (cd or "").split("→") if p.strip()]
    if not parts:
        return "—"
    return parts[0] if len(parts) == 1 or parts[0] == parts[-1] else f"{parts[0]} → {parts[-1]}"


def format_mystic(row) -> str:
    import json as _json

    keys = row.keys()
    skills = []
    try:
        skills = _json.loads(row["skills"] or "[]")
    except Exception:
        skills = []
    lines = [f"【御主衣服】{row['name']}"]
    extra = []
    if "name_jp" in keys and row["name_jp"] and row["name_jp"] != row["name"]:
        extra.append(row["name_jp"])
    if "lv_max" in keys and row["lv_max"]:
        extra.append(f"Lv.{row['lv_max']}")
    if extra:
        lines.append("　".join(extra))
    for sk in skills:
        lines.append(f"· {sk.get('name', '')}｜{sk.get('effect', '')}")
        lines.append(f"  冷却 {_fmt_cd(sk.get('cd', ''))}")
    if "detail" in keys and row["detail"]:
        lines.append(f"（{row['detail']}）")
    return "\n".join(lines)


def builtin_aliases(etype: str, eid: str | int) -> list[str]:
    """内置别名表里某个条目的全部叫法（从者/礼装/御主衣服通用）。"""
    out, seen = [], set()
    try:
        con = _conn()
        try:
            rows = con.execute(
                "SELECT alias FROM aliases WHERE entity_type=? AND entity_id=?",
                (etype, str(eid))).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    cno = None
    if etype == "servant":
        try:
            con = _conn()
            try:
                r = con.execute("SELECT cno FROM servant_cno WHERE id = ?",
                                (str(eid),)).fetchone()
                cno = int(r["cno"]) if r and r["cno"] else None
            finally:
                con.close()
        except (sqlite3.Error, TypeError, ValueError):
            cno = None
    for r in rows:
        a = str(r[0] or "").strip()
        if not a or a in seen:
            continue
        # 纯数字别名：等于图鉴编号的已在卡面单独显示，不重复列；别的数字照常显示
        if a.isdigit() and cno is not None and int(a) == cno:
            continue
        seen.add(a)
        out.append(a)
    return out


def override_aliases(name: str) -> list[str]:
    """overrides/aliases.json 里指向这个名字的手工叫法（宝石翁/黑杯这类）。"""
    return [a for a, target in _overrides().items() if target == name]


def bond_bonus_list() -> list[sqlite3.Row]:
    try:
        con = _conn()
        try:
            return con.execute("SELECT * FROM bond_bonus ORDER BY CAST(ce_no AS INTEGER)").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []


def bond_bonus_one(word: str) -> sqlite3.Row | None:
    """按礼装名 / 编号找一张羁绊加成礼装。"""
    q = (word or "").strip()
    if not q:
        return None
    try:
        con = _conn()
        try:
            if q.isdigit():
                return con.execute("SELECT * FROM bond_bonus WHERE ce_no = ?", (q,)).fetchone()
            row = con.execute("SELECT * FROM bond_bonus WHERE name = ?", (q,)).fetchone()
            if row:
                return row
            return con.execute("SELECT * FROM bond_bonus WHERE name LIKE ? LIMIT 1",
                               (f"%{q}%",)).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return None


_CLASS_CN_MAP = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "avenger": "复仇者",
    "alterego": "他人格", "mooncancer": "月之癌", "foreigner": "降临者",
    "pretender": "伪装者", "beast": "兽", "beastii": "兽", "beastiiir": "兽",
    "beastiiil": "兽", "beastiv": "兽", "grandcaster": "魔术师",
    "pretender": "伪装者", "unknown": "未定", "beasth": "兽",
}


def svt_trait_set(sid) -> set[str]:
    """从者的「特性集合」：特性字段 + 阵营（秩序/善…）+ 性别 + 职阶中文名。

    羁绊加成礼装的条件（〔秩序〕且〔女性〕）会用到阵营和性别，
    而这两项不在 traits 字段里，只按 traits 匹配会漏人（如山鲁佐德）。
    """
    asc_traits: list[str] = []
    try:
        con = _conn()
        try:
            r = con.execute(
                "SELECT traits, alignment, gender, servant_class, camp FROM servant_entities"
                " WHERE id = ?", (str(sid),)).fetchone()
            try:
                asc_traits = [str(x[0] or "") for x in con.execute(
                    "SELECT traits FROM svt_ascension WHERE svt_id = ?", (str(sid),))]
            except sqlite3.Error:
                asc_traits = []
        finally:
            con.close()
    except sqlite3.Error:
        return set()
    if not r:
        return set()
    out: set[str] = set()
    for part in str(r["traits"] or "").split("、"):
        if part.strip():
            out.add(part.strip())
    for part in str(r["alignment"] or "").replace("・", "·").split("·"):
        if part.strip():
            out.add(part.strip())
    g = str(r["gender"] or "").strip()
    if g:
        out.add(g)
        if g == "女性":
            out.add("女性")
    camp = str(r["camp"] or "").strip()
    if camp:
        out.add(camp)
        out.add(f"{camp}属性")          # 条件里写的是「星属性」这种
    cls_cn = _CLASS_CN_MAP.get(str(r["servant_class"] or "").lower())
    if cls_cn:
        out.add(cls_cn)
    # 按灵基变化的属性/特性：任一灵基命中就算达标（fgo-wiki 只记基础灵基，会漏）
    for blob in asc_traits:
        for part in blob.split("、"):
            if part.strip():
                out.add(part.strip())
    return out


# 同一特性在不同数据源里的叫法（从者 MD 用「魔兽型从者」，礼装条件写「兽科从者」）
TRAIT_ALIAS = {
    "魔兽型从者": "兽科从者",
}


def normalize_traits(ts: set[str]) -> set[str]:
    out = set(ts)
    for a, b in TRAIT_ALIAS.items():
        if a in out:
            out.add(b)
    return out


SEVEN_CLASS_CN = {"剑士", "弓兵", "枪兵", "骑兵", "魔术师", "暗杀者", "狂战士"}

# 「〔七骑士职阶〕」这种集合词：命中任意一个常规七骑就算
CLASS_GROUP_TERMS = {
    "七骑士职阶": SEVEN_CLASS_CN,
    "七骑士": SEVEN_CLASS_CN,
    "常规七骑士": SEVEN_CLASS_CN,
}


def cond_matches(cond: str, traits: set[str], name: str = "") -> bool:
    """礼装条件是否命中：按「或」拆成子句，每个子句内的〔…〕要全部命中。

    例：``（〔混沌〕且〔七骑士职阶〕）或特指从者「所罗门」``
    → 先看「混沌且七骑士」，不满足再看第二条（指名的从者，用 ``name`` 比）。
    """
    traits = normalize_traits(traits)
    text = str(cond or "")
    for clause in re.split(r"或", text):
        terms = re.findall(r"〔([^〕]+)〕", clause)
        if terms:
            ok = True
            for t in terms:
                group = CLASS_GROUP_TERMS.get(t.strip())
                if group is not None:
                    if not (traits & group):
                        ok = False
                        break
                elif t not in traits:
                    ok = False
                    break
            if ok:
                return True
        m = re.search(r"特指从者[「『]([^」』]+)[」』]", clause)
        if m and name and str(m.group(1)) in str(name):
            return True
    return False


def asc_label(asc: int) -> int:
    """Atlas 的 ascension 索引 → 官方资料卡上的「灵基」编号（1~3，按战斗形象）。

    官方只列 3 个灵基（战斗形象第 1/2/3 阶段），Atlas 的 5 个索引对应关系：
        0 → 灵基1
        1, 2 → 灵基2
        3, 4 → 灵基3（最终再临，索引 4 是同一套数据的副本）
    """
    asc = int(asc)
    if asc <= 0:
        return 1
    if asc <= 2:
        return 2
    return 3


def svt_asc_traits(sid) -> dict[int, set[str]]:
    """{灵基序号(0起): 特性集合}；没有灵基差异的从者返回空 dict。"""
    out: dict[int, set[str]] = {}
    try:
        con = _conn()
        try:
            for r in con.execute(
                    "SELECT asc, traits FROM svt_ascension WHERE svt_id = ?", (str(sid),)):
                ts = {p.strip() for p in str(r[1] or "").split("、") if p.strip()}
                if ts:
                    out[int(r[0])] = ts
        finally:
            con.close()
    except sqlite3.Error:
        return {}
    return out


def bond_bonus_ids_for_svt(sid) -> set[str]:
    """这个从者能吃哪些羁绊加成礼装（编号集合）。

    以 wiki 名单（bond_bonus_svt）为准，条件文本作兜底：
    兽科/灵衣这类条件光靠 traits 判不出来，名单里是人工核对过的。
    """
    traits = svt_trait_set(sid)
    if not traits:
        return set()
    out: set[str] = set()
    try:
        con = _conn()
        try:
            rows = con.execute("SELECT ce_no, cond FROM bond_bonus").fetchall()
            listed = {str(r[0]) for r in con.execute(
                "SELECT ce_no FROM bond_bonus_svt WHERE svt_id = ?", (str(sid),))}
            row = con.execute(
                "SELECT name_cn FROM servant_entities WHERE id = ?",
                (str(sid),)).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return set()
    name = str(row[0] or "") if row else ""
    for r in rows:
        if str(r["ce_no"]) in listed or cond_matches(str(r["cond"] or ""), traits, name):
            out.add(str(r["ce_no"]))
    return out


def bond_bonus_extra_servants(ce_no: str) -> list[dict]:
    """wiki 名单漏掉的达标从者：按条件文本 + 特性/阵营/性别 重新算一遍。

    返回 [{svt_id, name, cls, rarity}]，与 bond_bonus_svt 行结构对齐（取用到的字段）。
    """
    try:
        con = _conn()
        try:
            ce = con.execute("SELECT cond FROM bond_bonus WHERE ce_no = ?",
                             (str(ce_no),)).fetchone()
            if not ce or not ce["cond"]:
                return []
            if not re.search(r"〔[^〕]+〕", str(ce["cond"] or "")):
                return []
            rows = con.execute(
                "SELECT id, name_cn AS name, servant_class, rarity, traits, alignment, gender, camp"
                " FROM servant_entities WHERE cn_released=1"
                "   AND gacha NOT IN ('enemyCollectionDetail', '不可获得')").fetchall()
            asc = {}
            try:
                for a in con.execute("SELECT svt_id, traits FROM svt_ascension"):
                    asc.setdefault(str(a[0]), []).append(str(a[1] or ""))
            except sqlite3.Error:
                asc = {}
        finally:
            con.close()
    except sqlite3.Error:
        return []
    out = []
    for r in rows:
        ts = set()
        for part in str(r["traits"] or "").split("、"):
            if part.strip():
                ts.add(part.strip())
        for part in str(r["alignment"] or "").replace("・", "·").split("·"):
            if part.strip():
                ts.add(part.strip())
        g = str(r["gender"] or "").strip()
        if g:
            ts.add(g)
        camp = str(r["camp"] or "").strip()
        if camp:
            ts.add(camp)
            ts.add(f"{camp}属性")
        cls_cn = _CLASS_CN_MAP.get(str(r["servant_class"] or "").lower())
        if cls_cn:
            ts.add(cls_cn)
        for blob in asc.get(str(r["id"]), []):
            for part in blob.split("、"):
                if part.strip():
                    ts.add(part.strip())
        if cond_matches(str(ce["cond"] or ""), ts, str(r["name"] or "")):
            out.append({"svt_id": str(r["id"]), "name": r["name"],
                        "cls": cls_cn or "", "rarity": int(r["rarity"] or 0),
                        "jp": 0, "count": 0})
    return out


def bond_bonus_servants(ce_no: str) -> list[sqlite3.Row]:
    try:
        con = _conn()
        try:
            rows = con.execute(
                "SELECT * FROM bond_bonus_svt WHERE ce_no = ?"
                " ORDER BY rarity DESC, CAST(svt_id AS INTEGER)", (str(ce_no),)).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    bad = _unobtainable_ids()
    return [r for r in rows if str(r["svt_id"] or "") not in bad]


def _unobtainable_ids() -> set[str]:
    """所有区服都不可获得的从者（单行存储，看 gacha 字段即可）。"""
    try:
        con = _conn()
        try:
            rows = con.execute("SELECT id FROM servant_entities WHERE gacha = '不可获得'").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return set()
    return {str(r[0]) for r in rows}


def bond_bonus_by_class(classes) -> list[sqlite3.Row]:
    """某个（组）职阶下，每张羁绊加成礼装能加成的从者。

    返回行：ce_no / name / cond / mx / svt_id / svt_name / rarity / jp
    """
    cls = [classes] if isinstance(classes, str) else list(classes)
    if not cls:
        return []
    marks = ",".join("?" * len(cls))
    try:
        con = _conn()
        try:
            rows = con.execute(
                "SELECT b.ce_no, b.name AS ce_name, b.cond, b.base, b.mx, b.server, b.ce_id,"
                "       s.svt_id, s.name AS svt_name, s.cls, s.rarity, s.jp"
                "  FROM bond_bonus_svt s JOIN bond_bonus b ON b.ce_no = s.ce_no"
                f" WHERE s.cls IN ({marks})"
                " ORDER BY CAST(b.ce_no AS INTEGER), s.rarity DESC, CAST(s.svt_id AS INTEGER)",
                cls).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    bad = _unobtainable_ids()
    return [r for r in rows if str(r["svt_id"] or "") not in bad]


def bond_bonus_class_only(classes) -> list[sqlite3.Row]:
    """只对某职阶生效的羁绊加成礼装（魔术师/骑兵/剑士 那三张）。"""
    cls = [classes] if isinstance(classes, str) else list(classes)
    if not cls:
        return []
    marks = ",".join("?" * len(cls))
    try:
        con = _conn()
        try:
            return con.execute(
                "SELECT *, name AS ce_name FROM bond_bonus"
                f" WHERE cls_only IN ({marks}) ORDER BY CAST(ce_no AS INTEGER)", cls).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []


def bond_bonus_for_svt(svt_id: str | int) -> list[sqlite3.Row]:
    """这骑能吃到哪些限定条件型羁绊礼装。"""
    try:
        con = _conn()
        try:
            return con.execute(
                "SELECT b.*, s.cls, s.rarity, s.jp FROM bond_bonus_svt s"
                " JOIN bond_bonus b ON b.ce_no = s.ce_no WHERE s.svt_id = ?"
                " ORDER BY CAST(b.ce_no AS INTEGER)", (str(svt_id),)).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []


def summon_text(svt_id: str | int) -> str:
    """从者的召唤台词（只有文本，没有语音）。没有就返回空串。"""
    try:
        con = _conn()
        try:
            row = con.execute("SELECT text FROM svt_voice WHERE id = ?",
                              (str(svt_id),)).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return ""
    return str(row[0] or "").strip() if row else ""


def bond_ce_of(svt_id: str | int) -> list[sqlite3.Row]:
    """这骑从者的羁绊礼装（通常 1 件）。"""
    try:
        con = _conn()
        try:
            return con.execute(
                "SELECT ce_id, name FROM bond_ce WHERE svt_id = ?", (str(svt_id),)).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []


def bond_ce_owner(ce_id: str | int) -> str:
    """羁绊礼装 → 归属从者 svtId（不是羁绊礼装就返回空）。"""
    try:
        con = _conn()
        try:
            row = con.execute("SELECT svt_id FROM bond_ce WHERE ce_id = ?",
                              (str(ce_id),)).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return ""
    return str(row[0]) if row else ""


def entity_name_exists(word: str) -> bool:
    """这个词是不是某个条目的正式名（从者/礼装/御主衣服）。

    正式名不能当别名：别名的口径是「一个叫法只命中一个条目」，名称查询另行处理。
    """
    q = (word or "").strip()
    if not q:
        return False
    con = _conn()
    try:
        for table, cols in (
                ("servant_entities", ("name_cn", "name_jp")),
                ("craft_essences", ("name", "name_jp")),
                ("mystic_codes", ("name", "name_jp"))):
            where = " OR ".join(f"{c} = ? COLLATE NOCASE" for c in cols)
            if con.execute(f"SELECT 1 FROM {table} WHERE {where} LIMIT 1",
                           tuple([q] * len(cols))).fetchone():
                return True
    finally:
        con.close()
    return False


def alias_targets(alias: str) -> list[tuple[str, str]]:
    """内置别名表里某条叫法指向哪些条目（用于添加时判重/判冲突）。"""
    q = _resolve((alias or "").strip())
    if not q:
        return []
    try:
        con = _conn()
        try:
            rows = con.execute(
                "SELECT DISTINCT entity_type, entity_id FROM aliases WHERE alias = ?",
                (q,)).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    return [(str(r[0]), str(r[1])) for r in rows if r[0]]


def alias_total() -> int:
    """内置别名总条数（help / 列表里显示用）。"""
    try:
        con = _conn()
        try:
            return int(con.execute("SELECT COUNT(*) FROM aliases").fetchone()[0] or 0)
        finally:
            con.close()
    except sqlite3.Error:
        return 0


def alias_types(query: str) -> set[str]:
    """查询词在内置别名表里精确命中的实体类型集合（servant / ce / mystic）。"""
    q = _resolve(query).strip()
    if not q:
        return set()
    con = _conn()
    try:
        rows = con.execute(
            "SELECT DISTINCT entity_type FROM aliases WHERE alias = ?", (q,)
        ).fetchall()
        return {r[0] for r in rows if r[0]}
    finally:
        con.close()


def load_entity(etype: str, eid: str) -> dict | None:
    """按类型 + ID 取一行（别名解析用）。"""
    if etype == "servant":          # 单行表：补 name/region 兼容旧调用方
        con = _conn()
        try:
            row = con.execute(
                "SELECT * FROM servant_entities WHERE id = ? LIMIT 1", (str(eid),)
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["name"] = d.get("name_cn") or d.get("name_jp") or ""
            d["region"] = "CN" if d.get("cn_released") else "JP"
            return d
        finally:
            con.close()
    table = {"ce": "craft_essences", "mystic": "mystic_codes"}.get(etype)
    if not table:
        return None
    con = _conn()
    try:
        row = con.execute(
            f"SELECT * FROM {table} WHERE id = ? ORDER BY 1 LIMIT 1", (str(eid),)
        ).fetchone()
        return dict(row) if row else None
    finally:
        con.close()

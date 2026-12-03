# -*- coding: utf-8 -*-
"""卡池短名：卡片上只放一行，需要「一眼能认出是哪个池」。

维护方式：
1. 自动生成 —— ``python tools/make_pool_short.py`` 会把所有卡池算一遍写进
   ``overrides/gacha_short.json``（{pool_id: 短名}）；
2. 手工修正 —— 直接改那个 JSON 里对应条目即可，运行时会优先用它。

短名规则（够用且在卡片宽度内）：
- 「冠位戴冠战：Extra」堤丰… → 「Extra｜堤丰…」（类型前缀 + UP 从者）
- 【每周替换】Kazuradrop推荐召唤 → 「每周替换｜Kazuradrop」
- 其余 → 去掉「推荐召唤/纪念」等套话后截断
"""
from __future__ import annotations

import json
import re
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
OVERRIDE = PKG / "overrides" / "gacha_short.json"          # 脚本自动生成
OVERRIDE_MANUAL = PKG / "overrides" / "gacha_short_manual.json"   # 人工摘要（优先）

MAX_LEN = 16

# 活动名 → 卡片上的短前缀（按「看得懂」为准，不是简单截断）
ACTIVITY = (
    ("情人节", "情人节"),
    ("CBC", "CBC"),
    ("唠唠叨叨新选组", "新选组"),
    ("终结·万圣节", "万圣节"),
    ("迦勒底·Ｕ－夏日岛", "夏日岛"),
    ("落泪之翼", "落泪之翼"),
    ("失落的创世", "失落创世"),
    ("全世界1亿下载纪念", "1亿下载"),
    ("第2部回顾纪念活动", "第2部回顾"),
    ("巡灵的祝祭", "巡灵"),
    ("回忆活动回顾", "回忆"),
    ("三位一体·梅塔特洛尼俄斯", "三位一体"),
    ("因陀罗的大试炼", "因陀罗"),
    ("OVER THE SAME SKY", "OTS"),
    ("培育吧！ 我的小小龙", "小龙"),
    ("培育吧！我的小小龙", "小龙"),
    ("唠唠叨叨龙马千钧一发", "龙马"),
    ("唠唠叨叨邪马台国", "邪马台"),
    ("春之新人御主应援纪念活动", "新人应援"),
    ("简中版10周年专属PV纪念召唤", "简中10周年"),
    ("Fate/Grand Order Fes.", "Fes"),
)

CLASS_SHORT = {
    "Saber": "剑", "Archer": "弓", "Lancer": "枪", "Rider": "骑",
    "Caster": "术", "Assassin": "杀", "Berserker": "狂", "Extra": "Extra",
}
_cache: dict[str, str] | None = None


def overrides() -> dict[str, str]:
    """手工/工具维护的短名表（键是 gacha id 字符串）。"""
    global _cache
    if _cache is None:
        data = {}
        for f in (OVERRIDE, OVERRIDE_MANUAL):      # 人工的放后面覆盖自动的
            try:
                if f.is_file():
                    data.update(json.loads(f.read_text(encoding="utf-8")))
            except Exception:
                pass
        _cache = data
    return _cache


def short(name: str, up: str = "", gid: int | str | None = None) -> str:
    """返回短名：优先维护表，其次按规则推导。"""
    if gid is not None:
        hit = overrides().get(str(gid))
        if hit:
            return str(hit)[:MAX_LEN]
    t = (name or "").strip()
    if not t:
        return "未确定来源"
    m = re.match(r"^「冠位戴冠战[:：]\s*([^」]+)」", t)
    if m:
        cls = m.group(1).strip()
        return f"冠位{CLASS_SHORT.get(cls, cls)}｜{up or cls}"[:MAX_LEN]
    # 福袋：名字里带年份和分组，压成「2026福袋·红额外B肆」这种
    m = re.match(r"^福袋召唤(\d{4})（(.+?)）$", t)
    if m:
        tag = (m.group(2).replace("·", "").replace("宝具", "")
               .replace("【", "").replace("】", ""))
        return f"{m.group(1)}福袋·{tag}"[:MAX_LEN]
    m = re.match(r"^(.+?)福袋召唤(?:\s*(第.+弹))?$", t)
    if m and "福袋" in t:
        return (m.group(1) + "福袋" + (m.group(2) or ""))[:MAX_LEN]
    if t.startswith("Destiny Order召唤"):
        tail = t.replace("Destiny Order召唤", "").strip("（）() ")
        return (f"命运指定｜{tail}" if tail else "命运指定")[:MAX_LEN]
    for key, tag in ACTIVITY:
        if t.startswith(key) or key in t[:24]:
            if t.startswith("「") and "开幕前夕" in t:
                base = t.split("」")[0].strip("「")
                tag2 = next((v for k, v in ACTIVITY if k in base), base)
                return f"{tag2}前夕｜{up}"[:MAX_LEN] if up else f"{tag2}前夕"[:MAX_LEN]
            return (f"{tag}｜{up}" if up else tag)[:MAX_LEN]
    m = re.match(r"^(【.+?】)\s*(.+)$", t)
    if m:
        head = m.group(1).strip("【】").replace("每周替换", "周替")
        tail = up or m.group(2).replace("推荐召唤", "").strip()
        return f"{head}·{tail}"[:MAX_LEN]
    m = re.match(r"^(\d+周年)[^ ]*\s*(.*)$", t)
    if m:
        return f"{m.group(1)}｜{up or m.group(2).replace('推荐召唤', '').strip()}"[:MAX_LEN]
    if up:
        return up[:MAX_LEN]
    t = t.replace("推荐召唤", "").replace("纪念", "")
    t = re.sub(r"[「」【】]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:MAX_LEN] or "未确定来源"

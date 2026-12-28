#!/usr/bin/env python3
"""一键跑完全部 wiki → fgo.db 的同步脚本，并对比条数。

用法：
    python3 tools/sync_all.py            # 顺序执行全部同步
    python3 tools/sync_all.py --check    # 只检查（不写库），报告条数差异
    python3 tools/sync_all.py voice      # 只跑名字里含 voice 的那一步

顺序有依赖：从者/礼装/卡池这类基础表要先有，派生表（别名、羁绊）才能算对。
"""
from __future__ import annotations

import sqlite3
import subprocess
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "fgo.db"
def _wiki() -> Path:
    """wiki 仓库位置：环境变量 FGO_WIKI 优先，默认 ~/fgo-wiki。"""
    return Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()


WIKI = _wiki()

# (脚本, 说明, (表名, 条数 SQL))
STEPS = [
    ("sync_from_wiki.py", "从者 / 活动 / 道具名",
     ("servant_entities", "SELECT COUNT(*) FROM servant_entities")),
    ("sync_official.py", "官网公告（活动/卡池，最近一年）",
     ("official_events", "SELECT COUNT(*) FROM official_events")),
    ("sync_quests.py", "关卡名（wiki 机器契约）",
     ("quest_names", "SELECT COUNT(*) FROM quest_names")),
    ("sync_shops.py", "商店名（wiki 机器契约）",
     ("shop_names", "SELECT COUNT(*) FROM shop_names")),
    ("sync_gacha_ids.py", "卡池 gachaId 映射（wiki 机器契约）",
     ("gacha_names", "SELECT COUNT(*) FROM gacha_names")),
    ("sync_cards_all.py", "从者卡数据（CN/JP 单契约）",
     ("servant_card_entities", "SELECT COUNT(*) FROM servant_card_entities")),
    ("sync_traits.py", "特性索引/成员（wiki 机器契约）",
     ("trait_entities", "SELECT COUNT(*) FROM trait_entities")),
    ("sync_tokou.py", "特攻清单/目标（wiki 机器契约）",
     ("tokou_entities", "SELECT COUNT(*) FROM tokou_entities")),
    ("sync_mystic.py", "御主礼装",
     ("mystic_codes", "SELECT COUNT(*) FROM mystic_codes")),
    ("sync_ce.py", "概念礼装",
     ("craft_essences", "SELECT COUNT(*) FROM craft_essences")),
    ("sync_ce_names.py", "礼装名（wiki 机器契约）",
     ("ce_names", "SELECT COUNT(*) FROM ce_names")),
    ("sync_servant_cno.py", "从者图鉴编号（wiki 机器契约）",
     ("servant_cno", "SELECT COUNT(*) FROM servant_cno")),
    ("sync_bond_ce.py", "羁绊礼装 → 从者（wiki 机器契约）",
     ("bond_ce", "SELECT COUNT(*) FROM bond_ce")),
    ("sync_bond_bonus.py", "羁绊加成礼装（wiki data/bond_bonus.json）",
     ("bond_bonus", "SELECT COUNT(*) FROM bond_bonus")),
    ("sync_voice.py", "召唤台词（wiki data/voices.json）",
     ("svt_voice", "SELECT COUNT(*) FROM svt_voice")),
    ("fix_default_aliases.py", "内置别名表（wiki + 例外表）",
     ("aliases", "SELECT COUNT(*) FROM aliases")),
    ("sync_ascension.py", "战斗形象的阵营/属性/特性（wiki 机器契约）",
     ("svt_forms", "SELECT COUNT(*) FROM svt_forms")),
    ("sync_strengthenings.py", "待强化清单（wiki 机器契约）",
     ("svt_strengthening", "SELECT COUNT(*) FROM svt_strengthening")),
    ("sync_bond_bonus_svt.py", "羁绊加成礼装的达标从者（wiki 机器契约）",
     ("bond_bonus_svt", "SELECT COUNT(*) FROM bond_bonus_svt")),
    ("verify_bond_bonus.py", "羁绊加成礼装的国服/日服状态与译名（wiki 机器契约）",
     ("bond_bonus", "SELECT COUNT(*) FROM bond_bonus WHERE server = '国服'")),
    ("sync_material_drops.py", "素材掉落索引（wiki 机器契约）",
     ("material_drop_quests", "SELECT COUNT(*) FROM material_drop_quests")),
    ("sync_servant_materials.py", "从者素材需求（wiki 机器契约）",
     ("servant_materials", "SELECT COUNT(*) FROM servant_materials")),
    ("sync_gacha_probability.py", "抽卡概率规则（wiki 机器契约）",
     ("gacha_probability", "SELECT COUNT(*) FROM gacha_probability")),
]


def _count(sql: str) -> int | None:
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        try:
            return int(con.execute(sql).fetchone()[0])
        finally:
            con.close()
    except sqlite3.Error:
        return None


def _run(script: str, check: bool) -> tuple[bool, str]:
    path = ROOT / "tools" / script
    if not path.is_file():
        return False, "脚本不存在"
    if check:                       # 检查模式只读库，不执行脚本
        return True, "（未执行）"
    r = subprocess.run([sys.executable, str(path)],
                       capture_output=True, text=True, timeout=1800)
    out = (r.stdout or "").strip().splitlines()
    tail = out[-1] if out else (r.stderr or "").strip().splitlines()[-1:] or ""
    return r.returncode == 0, str(tail)[:120]


def main(argv: list[str]) -> int:
    check = "--check" in argv
    only = [a for a in argv[1:] if not a.startswith("-")]

    wiki = _wiki()
    if not wiki.is_dir():
        print(f"✗ 找不到 wiki 仓库：{wiki}（用 FGO_WIKI=/路径 指定）")
        return 1
    if not DB.is_file():
        print(f"✗ 找不到数据库：{DB}")
        return 1

    steps = [s for s in STEPS if not only or any(k in s[0] for k in only)]
    if not steps:
        print("没有匹配的同步步骤")
        return 1

    print(f"{'检查' if check else '同步'} {len(steps)} 个步骤 → {DB}")
    fails = []
    for script, desc, (table, sql) in steps:
        before = _count(sql)
        ok, tail = _run(script, check)
        after = _count(sql)
        flag = "✓" if ok else "✗"
        delta = "" if before is None or after is None or before == after else f"  {before} → {after}"
        print(f"  {flag} {script:26s} {desc:34s} {table}={after}{delta}")
        if not ok:
            fails.append((script, tail))

    print()
    if fails:
        print(f"✗ {len(fails)} 个步骤失败：")
        for script, tail in fails:
            print(f"  · {script}: {tail}")
        return 1
    print(f"✓ 全部完成（{len(steps)} 步）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

#!/usr/bin/env python3
"""按 fgo-wiki 的特殊从者登记表，给 servant_cards 补「多套技能/宝具」。

不重新解析 API：直接复用 wiki 的 ``card-render/build_data.py`` 解析器，
只是把 MD 里被「强化前/强化后」「技能模组 N」分隔的块分别解析一遍，
再写回已有卡片的 JSON（``skill_modules`` / ``np_variants``）。

数据来源：
- ``data/special_servants.json``（登记表：哪些从者是多模组、np_nums 等）
- ``entities/servants/CN/{id}.md``（wiki 生成的 MD）
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sqlite3
import zlib
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
DB = PKG / "data" / "fgo.db"
WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
CR = WIKI / "card-render"


def load_parser():
    path = CR / "build_data.py"
    spec = importlib.util.spec_from_file_location("wiki_card_build_data", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    mod.WIKI = WIKI
    mod.ASSETS = CR / "assets"
    return mod


def _split_blocks(section: str, pattern: str) -> list[tuple[str, str]]:
    parts = re.split(pattern, section, flags=re.M)
    out = []
    for i in range(1, len(parts) - 1, 2):
        out.append((parts[i], parts[i + 1]))
    return out


def parse_skill_modules(mod, text: str) -> list[list[dict]]:
    """技能模组：MD 里 ``### 技能模组 N`` 分段；没有就返回空。"""
    body = mod._section(text, "持有技能")
    blocks = _split_blocks(body, r"^###\s*技能模组\s*(\d+)\s*$")
    if not blocks:
        return []
    # parse_skills 需要「## 持有技能」这一行作为锚点
    return [mod.parse_skills("## 持有技能\n" + block)
            for _no, block in sorted(blocks, key=lambda b: int(b[0]))]


def parse_np_variants(mod, text: str, sid: str) -> tuple[list[dict], bool]:
    """宝具：按「宝具模组 N」或「强化前/强化后」分段，各自解析成一个宝具。

    返回 (列表, 是否来自「宝具模组」分段)。
    - 宝具模组：每段都是独立宝具（可以同名，如卫宫/玉兔），全部保留
    - 强化前/后：同名的只留最后一个（强化），名字不同才是真形态切换（梅柳齐娜）
    """
    body = mod._section(text, "宝具")
    blocks = _split_blocks(body, r"^\*\*宝具模组\s*(\d+)\*\*\s*$")
    from_modules = bool(blocks)
    if not blocks:
        blocks = _split_blocks(body, r"^\*\*(未强化|强化前|强化后)\*\*\s*$")
    if not blocks:
        return [], False
    out = []
    for no, block in blocks:
        try:
            np = mod._parse_np_block(block, sid)
        except Exception:
            continue
        if np and np.get("name") and not np.get("name") == "？？？":
            np["module"] = len(out) + 1        # 重新编号，避免出现「宝具 4」
            out.append(np)
    return out, from_modules


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=DB)
    ap.add_argument("--wiki", type=Path, default=WIKI)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    reg = json.loads((a.wiki / "data" / "special_servants.json").read_text(encoding="utf-8"))
    mod = load_parser()
    con = sqlite3.connect(a.db)
    done = 0
    for ent in reg.get("servants", []):
        sid = str(ent["internalId"])
        feats = ent.get("features") or {}
        row = con.execute("SELECT current_data AS data FROM servant_card_entities WHERE id = ?", (sid,)).fetchone()
        if not row:
            print(f"  跳过 {sid} {ent.get('name')}：库里没有卡片数据")
            continue
        model = json.loads(zlib.decompress(row[0]))
        md = (a.wiki / "entities" / "servants" / ent.get("region", "CN") / f"{sid}.md")
        if not md.is_file():
            print(f"  跳过 {sid}：缺 MD")
            continue
        text = md.read_text(encoding="utf-8")

        # 不只看登记表的 np_modules：MD 里同名不同「强化前/后」的宝具也可能是真形态切换
        # （梅柳齐娜 对人/对界），所以统一按「名称是否不同」来判断
        npv, from_modules = parse_np_variants(mod, text, sid)
        skm = parse_skill_modules(mod, text)
        # 宝具模组只保留实际不同的（名字或数值不同）
        uniq, seen = [], set()
        if from_modules:
            # 模组分段：同名也算不同宝具，只按内容去重
            for n in npv:
                sig = json.dumps({k: n.get(k) for k in ("name", "rank", "effects")},
                                 ensure_ascii=False, sort_keys=True)
                if n.get("name") != "？？？" and sig not in seen:
                    seen.add(sig)
                    uniq.append(n)
        else:
            by_name: dict[str, dict] = {}
            for n in npv:
                if n.get("name") and n.get("name") != "？？？":
                    by_name[str(n["name"])] = n      # 同名取最后一个（强化版）
            uniq = list(by_name.values())
        # 登记表写了 np_nums 就以它为准（MD 可能还多出「强化前」块）
        want = feats.get("np_nums") or []
        if feats.get("np_modules") and want and len(uniq) > len(want):
            uniq = uniq[-len(want):] if from_modules else uniq[:len(want)]
        model["np_variants"] = uniq
        model["skill_modules"] = skm
        model["_special"] = {"features": feats, "status": ent.get("status"),
                             "note": ent.get("note")}
        warn = ""
        if feats.get("np_modules") and len(uniq) < len(want):
            warn += f"  ⚠ MD 缺宝具模组（登记表 {len(want)}，MD 只解析出 {len(uniq)}）"
        if feats.get("skill_modules") and not skm:
            warn += "  ⚠ MD 缺技能模组分段"
        print(f"  {sid} {ent.get('name')}: 宝具模组 {len(uniq)}，技能模组 {len(skm)}{warn}")
        if not a.dry:
            blob = zlib.compress(json.dumps(model, ensure_ascii=False).encode("utf-8"), 9)
            con.execute("UPDATE servant_card_entities SET current_data = ?, latest_data = ? WHERE id = ?",
                (blob, blob, sid))
            done += 1
    if not a.dry:
        con.commit()
    con.close()
    print(f"完成：更新 {done} 条" + ("（dry run）" if a.dry else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

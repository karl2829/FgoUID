#!/usr/bin/env python3
"""把从者的「召唤台词」文本抽进 fgo.db（只取文字，不碰音频）。

来源：``~/fgo-wiki/raw/servants/{CN,JP}/{id}.json`` 里 ``profile.voices[*].voiceLines[*]``
中 ``condType == "svtGet"`` 的那条（name 一般是「召唤」/「召喚」）。

CN 为��，CN 缺（有些从者国服 raw 还没语音数据）就用 JP 补。

用法：python3 tools/sync_voice.py
"""
from __future__ import annotations

import os

import json
import re
import sqlite3
from pathlib import Path

RAW = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser() / "raw/servants".rstrip("/")
DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"

# Atlas 的文本里有些游戏内标记：[r] 换行、[k] 停顿、[ruby] 注音
CLEAN = [
    (re.compile(r"\[ruby=[^\]]*\](.*?)\[/ruby\]"), r"\1"),
    (re.compile(r"\[r\]"), "\n"),
    (re.compile(r"\[k\]"), ""),
    (re.compile(r"\[[a-zA-Z]+(?:=[^\]]*)?\]"), ""),
]


def clean(text: str) -> str:
    t = str(text or "").strip()
    for pat, rep in CLEAN:
        t = pat.sub(rep, t)
    t = t.replace("\r", "").strip()
    t = re.sub(r"\n{2,}", "\n", t)
    return t.strip()


def summon_of(fp: Path) -> str:
    try:
        d = json.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        return ""
    for grp in (d.get("profile") or {}).get("voices") or []:
        for ln in grp.get("voiceLines") or []:
            if ln.get("condType") != "svtGet":
                continue
            texts = ln.get("text") or []
            if texts:
                return clean(texts[0])
    return ""


def main() -> int:
    rows = {}
    # CN 优先；JP 只补「国服 raw 里根本没有这个从者」的（日服独有），
    # 国服有从者但缺语音的就不硬塞日文了，让卡片回落到通用召唤语
    cn_ids = {fp.stem for fp in (RAW / "CN").glob("*.json")}
    for region in ("CN", "JP"):
        d = RAW / region
        if not d.is_dir():
            continue
        for fp in d.glob("*.json"):
            sid = fp.stem
            if sid in rows or (region == "JP" and sid in cn_ids):
                continue
            txt = summon_of(fp)
            if txt:
                rows[sid] = txt

    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS svt_voice(id TEXT PRIMARY KEY, text TEXT)")
    con.execute("DELETE FROM svt_voice")
    con.executemany("INSERT OR REPLACE INTO svt_voice VALUES (?,?)", list(rows.items()))
    con.commit()
    con.close()
    print(f"召唤台词 {len(rows)} 条 → {DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

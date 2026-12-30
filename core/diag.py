# -*- coding: utf-8 -*-
"""自检：数据版本、素材缓存、渲染可用性、当前账号状态。

定位是「出问题时先发一条，能看出是数据旧了还是素材缺了」，
所以只读、不改任何东西，也不联网。
"""
from __future__ import annotations

import time
from pathlib import Path

from . import render, store
from .db import DB_PATH, _conn

# 只挑用户能感知到的几张表
TABLES = [
    ("从者", "servant_entities"),
    ("从者卡", "servant_card_entities"),
    ("礼装", "craft_essences"),
    ("卡池", "gacha_names"),
    ("活动", "events"),
    ("别名", "aliases"),
    ("召唤台词", "svt_voice"),
    ("羁绊礼装", "bond_ce"),
    ("羁绊加成", "bond_bonus"),
]


def db_stats() -> list[tuple[str, int]]:
    out = []
    con = _conn()
    try:
        for label, table in TABLES:
            try:
                n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except Exception:
                n = -1
            out.append((label, int(n)))
    finally:
        con.close()
    return out


def db_mtime() -> str:
    try:
        return time.strftime("%Y-%m-%d", time.localtime(DB_PATH.stat().st_mtime))
    except OSError:
        return "—"


def asset_stats() -> dict:
    """素材缓存：卡片渲染用的 art_/face_/ce_ 之类。"""
    base = store.data_dir()
    arts = faces = 0
    size = 0
    for folder in (base / "art", base / "cards", base):
        if not folder.is_dir():
            continue
        for p in folder.glob("*.png"):
            name = p.name
            if name.startswith(("art_", "ce_art_")):
                arts += 1
            elif name.startswith("face_"):
                faces += 1
    for p in base.rglob("*"):
        if p.is_file():
            try:
                size += p.stat().st_size
            except OSError:
                pass
    cards = len(list((base / "cards").glob("*.img"))) if (base / "cards").is_dir() else 0
    return {"art": arts, "face": faces, "cards": cards,
            "size_mb": size / 1024 / 1024}


def render_ok() -> bool:
    try:
        return bool(render.available())
    except Exception:
        return False


def hist_line(uid: str) -> str:
    """详细抽卡记录攒到什么程度（起止时间 / 卡池数 / 条数）。"""
    try:
        from . import userprofile

        meta = userprofile.load_meta(uid) or {}
        sync = meta.get("sync") or {}
        rng = sync.get("hist_range") or {}
        if not rng.get("rows"):
            return "抽卡记录：暂无（下次同步开始累积）"
        start, end = int(rng.get("start") or 0), int(rng.get("end") or 0)
        days = max((end - start) // 86400, 0) if start and end else 0
        action = {"append": "继续累积", "reset": "断档后重新开始",
                  "keep": "本次无新增"}.get(str(rng.get("action")), "")
        text = (f"抽卡记录：{time.strftime('%Y-%m-%d', time.localtime(start))} ~ "
                f"{time.strftime('%Y-%m-%d', time.localtime(end))}"
                f"　{rng.get('pools', 0)} 个卡池 / {rng.get('rows', 0):,} 条"
                f"　跨度 {days} 天")
        if action:
            text += f"　（{action}）"
        return text
    except Exception:
        return "抽卡记录：读取失败"


def report(uid: str | None = None, session_left: int = 0) -> str:
    lines = ["FGOUID 自检"]
    lines.append(f"数据：{db_mtime()}　" + "　".join(
        f"{k} {v:,}" for k, v in db_stats() if v >= 0))
    a = asset_stats()
    lines.append(f"素材：立绘 {a['art']}　头像 {a['face']}　卡片缓存 {a['cards']} 张"
                 f"　目录 {a['size_mb']:.0f}MB")
    lines.append(f"渲染：{'pytakumi 可用' if render_ok() else '⚠ pytakumi 不可用（只能出文字）'}")
    if uid:
        from .userprofile import REGION_CN, split_account

        region, num = split_account(uid)
        tag = REGION_CN.get(region, region)
        lines.append(f"你的档案：已同步（{num}" + (f" · {tag}" if tag else "") + "）")
        if session_left:
            lines.append(f"登录会话：还剩 {session_left // 60} 分钟（可 fgo刷新）")
        else:
            lines.append("登录会话：已失效（要 fgo刷新 得先 fgo登录）")
        lines.append(hist_line(uid))
        try:
            from . import snapshot, userprofile

            lines.append("年度快照：" + snapshot.summary(userprofile.load_meta(uid) or {}))
        except Exception:
            pass
        try:
            from . import year_rebuild

            lines.append(year_rebuild.summary(uid))
        except Exception:
            pass
    else:
        lines.append("你的档案：还没有（fgo登录 或 fgo导入）")
    return "\n".join(lines)

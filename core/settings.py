# -*- coding: utf-8 -*-
"""按群/按人的偏好设置（不需要账号数据的那些开关）。

存 ``<data>/FGOUID/settings.json``，结构 ``{"g:<群号>": {...}, "u:<QQ号>": {...}}``：
群聊按群走（换了谁的号都一样），私聊按人走。没设置过的键用默认值，不写盘。

为什么不用 GsCore 的插件配置：那套是按「插件」全局配置、需要重启/网页端改；
这里要的是用户当场发指令就能改的开关。
"""
from __future__ import annotations

import json
import threading

from .store import file

FILE = "settings.json"
_lock = threading.Lock()

DEFAULTS: dict[str, object] = {
    "image": True,     # 出图开关：关掉后所有卡片命令回落到文字
    "lang": "zh",      # zh / jp（名称语言，日文名数据来自模型里的 name_jp）
    # 默认 PNG：WebP 在部分 QQ 客户端/适配器下会「图片无法预览」
    "quality": "hd",   # hd 高清 PNG（默认）／ std WebP ／ lite 小图 WebP
    "skill": "compact",  # compact 只显示 Lv.1/6/10 ／ full 显示十级数值
    "notice": False,     # 订阅官网维护公告（每小时扫一次，白天 8-23 点）
    "rate": 12,          # 每分钟最多几条指令（0 = 不限）
    "hist": True,        # 保留详细抽卡记录（关掉后不同步、也不起后台整理任务）
    "region": "CN",      # 数据进度：CN=国服已实装 / JP=最新（含国服未实装）
}

# 给「fgo设置」文案用的中文名
LABELS = {"image": "出图", "lang": "语言", "quality": "画质", "skill": "技能数值",
          "notice": "公告订阅", "rate": "限频", "hist": "抽卡记录", "region": "数据进度"}
CHOICES = {
    "image": {True: "开", False: "关"},
    "lang": {"zh": "中文", "jp": "日文"},
    "quality": {"hd": "高清（PNG，默认）", "std": "标准（WebP）", "lite": "省流（小图 WebP）"},
    "skill": {"compact": "精简（Lv.1/6/10）", "full": "完整（十级）"},
    "notice": {True: "开（维护公告）", False: "关"},
    "hist": {True: "保留（默认）", False: "不保留"},
    "region": {"CN": "国服（已实装）", "JP": "最新（日服）"},
    "rate": None,        # 数字，单独显示
}


def scope_of(ev) -> str:
    gid = getattr(ev, "group_id", None)
    if gid and str(gid) not in ("0", "None", ""):
        return f"g:{gid}"
    return f"u:{getattr(ev, 'user_id', '0')}"


def _load() -> dict:
    p = file(FILE)
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(data: dict) -> None:
    p = file(FILE)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def get(scope: str, key: str):
    with _lock:
        data = _load()
    return data.get(scope, {}).get(key, DEFAULTS.get(key))


def put(scope: str, key: str, value) -> None:
    with _lock:
        data = _load()
        data.setdefault(scope, {})[key] = value
        _save(data)


def all_of(scope: str) -> dict:
    with _lock:
        data = _load()
    merged = dict(DEFAULTS)
    merged.update(data.get(scope, {}))
    return merged


HIST_SCOPE = "global"


def hist_on() -> bool:
    """是否保留详细抽卡记录（全局开关，默认开）。

    关掉后：同步不再拉逐抽记录，后台整理任务也不会创建。
    """
    try:
        return bool(get(HIST_SCOPE, "hist"))
    except Exception:
        return True


def set_hist(on: bool) -> None:
    put(HIST_SCOPE, "hist", bool(on))


def image_on(ev) -> bool:
    return bool(get(scope_of(ev), "image"))


def parse_bool(text: str) -> bool | None:
    t = (text or "").strip().lower()
    if t in ("开", "开图", "on", "true", "1", "是", "图片", "图"):
        return True
    if t in ("关", "关图", "off", "false", "0", "否", "文字", "别发图", "不发图"):
        return False
    return None


def parse_quality(text: str) -> str | None:
    t = (text or "").strip().lower()
    if t in ("高清", "hd", "高", "原图"):
        return "hd"
    if t in ("标准", "std", "中", "普通"):
        return "std"
    if t in ("省流", "lite", "小", "低", "压缩"):
        return "lite"
    return None


def notice_of(ev) -> bool:
    return bool(get(scope_of(ev), "notice"))


def parse_region(text: str) -> str | None:
    t = (text or "").strip().lower()
    if t in ("国服", "cn", "国", "陆服"):
        return "CN"
    if t in ("日服", "jp", "日", "日版", "最新", "最新进度"):
        return "JP"
    return None


def region_of(ev) -> str:
    return str(get(scope_of(ev), "region") or "CN")


def parse_skill(text: str) -> str | None:
    t = (text or "").strip().lower()
    if t in ("完整", "full", "全部", "十级", "详细"):
        return "full"
    if t in ("精简", "compact", "简", "简略", "断点"):
        return "compact"
    return None


def skill_of(ev) -> str:
    return str(get(scope_of(ev), "skill") or "compact")


def quality_of(ev) -> str:
    return str(get(scope_of(ev), "quality") or "std")


def format_settings(ev) -> str:
    scope = scope_of(ev)
    cur = all_of(scope)
    where = "本群" if scope.startswith("g:") else "私聊"
    lines = [f"【FGOUID 设置】{where}"]
    for key in ("image", "lang", "quality", "skill", "region", "notice", "rate"):
        val = cur.get(key)
        shown = CHOICES.get(key, {}).get(val, str(val)) if CHOICES.get(key) else f"{val} 次/分"
        lines.append(f"{LABELS[key]}：{shown}")
    lines.append(f"抽卡记录：{CHOICES['hist'][hist_on()]}")
    lines.append("")
    lines.append("fgo设置出图 开/关 — 关掉后只看文字")
    lines.append("fgo设置语言 中/日 — 从者卡/礼装卡的名称语言")
    lines.append("fgo设置画质 高清/标准/省流 — 图大小：1.3MB / 360KB / 200KB")
    lines.append("fgo设置技能 完整/精简 — 技能数值显示十级，还是只显示 Lv.1/6/10")
    lines.append("fgo设置公告 开/关 — 订阅官网维护公告（8-23 点每小时扫一次）")
    lines.append("fgo设置限频 <次数> — 每分钟最多几条指令，0 = 不限（默认 12）")
    lines.append("fgo设置抽卡记录 开/关 — 是否累积保留逐抽记录（全局，默认开）")
    return "\n".join(lines)

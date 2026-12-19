# -*- coding: utf-8 -*-
"""插件黑名单：指定 QQ 不能使用 FGOUID。

**不自己存文件**，直接写进 GsCore 的 SV 配置（``config_plugins['FGOUID']['sv']['FGO查询']['black_list']``）：

  * GsCore 在消息分发阶段就会拦掉（``handler._sv_authorized`` 里判断），
    插件这边不用每个指令入口都加判断
  * Web Console 的插件设置里能直接看到、也能手改，两边不会打架
  * 重启后由 ``SV.__init__`` 从同一份配置读回来，不会丢

管理员只读 GsCore 的 ``masters``（config.json）；``FGOUID_WHITELIST_UIDS``
（旧名 ``FGOUID_REMEMBER_UIDS`` 兼容）是记住登录白名单，不授予管理员权限。
"""
from __future__ import annotations

SV_NAME = "FGO查询"

_SV = None          # 由 __init__.py 在创建 sv 之后注入，避免循环导入


def bind(sv) -> None:
    global _SV
    _SV = sv


def _sv():
    if _SV is not None:
        return _SV
    try:                                  # 兜底：按名字在 SL 里找
        from gsuid_core.sv import SL

        return SL.lst.get(SV_NAME)
    except Exception:
        return None


# ---------------------------------------------------------------- 管理员

def masters() -> list[str]:
    """GsCore 配置里的管理员（config.json 的 masters）。"""
    try:
        from gsuid_core.config import core_config

        return [str(x) for x in (core_config.get_config("masters") or []) if str(x).strip()]
    except Exception:
        return []


def is_admin(qq: str | int) -> bool:
    from .admin import is_admin_uid

    return is_admin_uid(qq)


# ---------------------------------------------------------------- 名单

def blocked() -> list[str]:
    sv = _sv()
    return [str(x) for x in (getattr(sv, "black_list", None) or [])]


def is_blocked(qq: str | int) -> bool:
    return str(qq or "").strip() in blocked()


def _save(items: list[str]) -> bool:
    """写进 GsCore 的 SV 配置并落盘（SV.set 只标脏不落盘，这里补一次 save）。"""
    sv = _sv()
    if sv is None:
        return False
    items = [str(x) for x in items]
    sv.black_list = items                      # 当前进程立即生效
    name = getattr(sv, "self_plugin_name", "") or "FGOUID"
    try:
        sv.set(black_list=items)               # 同步到 config_plugins
    except Exception:
        pass
    try:
        from gsuid_core.config import plugin_config_store

        cfg = plugin_config_store.get_all().setdefault(name, {})
        cfg.setdefault("sv", {}).setdefault(getattr(sv, "name", SV_NAME), {})["black_list"] = items
        plugin_config_store.save(name)         # 真正落盘
        return True
    except Exception:
        return False


def add(qq: str | int) -> str:
    """返回 ok / exists / admin / bad。"""
    q = str(qq or "").strip()
    if not (q.isdigit() and 5 <= len(q) <= 12):
        return "bad"
    if is_admin(q):
        return "admin"
    items = blocked()
    if q in items:
        return "exists"
    if not _save(items + [q]):
        return "fail"
    return "ok"


def remove(qq: str | int) -> str:
    """返回 ok / missing / bad。"""
    q = str(qq or "").strip()
    if not q:
        return "bad"
    items = blocked()
    if q not in items:
        return "missing"
    if not _save([x for x in items if x != q]):
        return "fail"
    return "ok"


def describe() -> str:
    items = blocked()
    if not items:
        return "黑名单是空的。\n拉黑：fgo拉黑 <QQ>　解黑：fgo解黑 <QQ>"
    lines = [f"插件黑名单（{len(items)} 个），这些 QQ 发 fgo 指令不会有任何回复："]
    for i, q in enumerate(items[:30], 1):
        lines.append(f"{i:>2}. {q}")
    if len(items) > 30:
        lines.append(f"……还有 {len(items) - 30} 个")
    lines.append("解黑：fgo解黑 <QQ>")
    return "\n".join(lines)

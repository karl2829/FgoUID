#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自用账号密码登录：换一次 access_key 存起来，之后 `fgo刷新` 免扫码续期。

这不是插件功能，是给部署者自己的命令行工具：
- 没有任何指令入口，插件里也没有任何地方会读用户的账号密码；
- 密码只在内存里用一次，不落盘、不进日志、不进 shell 历史（getpass）；
- 存下来的只有 access_key（约 30 天）、区服和 UID，文件权限 600。

常用：

    python tools/self_login.py login --account you@example.com --qq 123456
    python tools/self_login.py status
    python tools/self_login.py renew --qq 123456
    python tools/self_login.py forget

access_key 过期（约 30 天）或改密码后，重新跑一次 `login` 即可。
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import login, passport, self_login  # noqa: E402

REGIONS = {"android": "安卓", "ios": "苹果", "uo": "渠道"}


def _fail(message: str) -> int:
    print(f"✗ {message}", file=sys.stderr)
    return 2


def _in_repo(file: Path) -> bool:
    return any((p / ".git").exists() for p in [file.parent, *file.parent.parents])


def cmd_login(args) -> int:
    if args.region not in REGIONS:
        return _fail(f"区服只能是 {'/'.join(REGIONS)}")
    account = (args.account or "").strip() or input("B站账号（邮箱或手机号）：").strip()
    if not account:
        return _fail("账号不能为空")
    qq = (args.qq or "").strip() or input("机器人绑定的 QQ：").strip()
    if not qq.isdigit():
        return _fail("QQ 必须是数字（要和 fgo登录 用的那个 QQ 一致）")

    password = getpass.getpass("B站密码（不回显、不保存）：")
    if not password:
        return _fail("密码不能为空")

    try:
        auth = passport.login_with_password(account, password)
    except passport.VerificationRequired as err:
        return _fail(f"{err}\n  在手机上用 B站App 完成一次安全验证后再试，或改用 fgo登录 扫码。")
    except passport.PasswordLoginFailed as err:
        return _fail(str(err))
    finally:
        password = None

    bili_uid, access_key = auth["uid"], auth["access_key"]
    nickname = auth.get("uname") or ""
    try:
        sess = login.login_game(access_key, bili_uid, nickname, args.region)
        rep, _usk = asyncio.run(login.top_login(sess))
        game_uid = int((rep.get("userGame") or [{}])[0].get("userId") or 0)
    except Exception as err:  # 进程内只留一句，不带凭据
        return _fail(f"换游戏会话失败：{type(err).__name__}（账号密码已用掉，未保存）")

    rec = {
        "qq": qq,
        "bili_uid": bili_uid,
        "username": account,
        "uname": nickname,
        "nickname": nickname,
        "access_key": access_key,
        "region": args.region,
        "game_uid": game_uid,
    }
    file = self_login.save(rec)
    if _in_repo(file):
        print("⚠ 凭据文件在 git 仓库目录里，建议用 FGOUID_SELF_LOGIN_CRED "
              "指到仓库外（例如 ~/.config/fgouid/credentials.json）。", file=sys.stderr)

    print(f"✓ 已保存：QQ {self_login._mask(qq)} · B站 UID {self_login._mask(str(bili_uid))} · "
          f"游戏 UID {game_uid or '未知'} · 区服 {REGIONS[args.region]}")
    print(f"  文件：{file}（权限 600，不含密码）")
    print("  现在去机器人私聊发 fgo刷新 即可；会话过期会自动用它续期。")
    return 0


def cmd_status(_args) -> int:
    info = self_login.status()
    if not info.get("configured"):
        print(f"未配置。凭据文件：{info['path']}")
        return 1
    print(f"凭据文件：{info['path']}")
    print(f"QQ {info['qq']} · 账号 {info['account']} · 区服 {info['region']} · "
          f"游戏 UID {info['game_uid'] or '未知'}")
    print(f"保存于 {info['age_days']} 天前"
          f"{'（约 30 天会过期，过期后重新 login）' if info['age_days'] >= 25 else ''}")
    if self_login.disabled():
        print("⚠ 环境变量 FGOUID_SELF_LOGIN 已关闭自动续期")
    return 0


def cmd_renew(args) -> int:
    qq = (args.qq or "").strip() or input("机器人绑定的 QQ：").strip()
    if not qq.isdigit():
        return _fail("QQ 必须是数字")
    sess = self_login.renew(qq)
    if not sess:
        return _fail("续期失败：access_key 可能已过期或与绑定档案不一致，重新跑 login")
    print(f"✓ 会话已刷新（区服 {REGIONS.get(str(sess.get('region')), sess.get('region'))}）")
    return 0


def cmd_forget(_args) -> int:
    file = self_login.path()
    self_login.clear()
    print(f"✓ 已删除凭据：{file}")
    print("  已缓存的登录会话不会自动作废；需要的话再发一次 fgo登出。")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="FGOUID 自用登录（无指令入口）")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_login = sub.add_parser("login", help="账号密码换 access_key 并保存")
    p_login.add_argument("--account", help="B站账号（邮箱/手机号），不填会提示输入")
    p_login.add_argument("--qq", help="机器人绑定的 QQ，不填会提示输入")
    p_login.add_argument("--region", default="android", choices=list(REGIONS),
                         help="角色所在区服，默认 android")
    p_login.set_defaults(func=cmd_login)

    p_status = sub.add_parser("status", help="看有没有配置、保存了多久")
    p_status.set_defaults(func=cmd_status)

    p_renew = sub.add_parser("renew", help="手动续期一次（排查用）")
    p_renew.add_argument("--qq")
    p_renew.set_defaults(func=cmd_renew)

    p_forget = sub.add_parser("forget", help="删掉保存的 access_key")
    p_forget.set_defaults(func=cmd_forget)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

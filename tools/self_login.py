#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自用登录：把 access_key 存下来，之后 `fgo刷新` 免扫码续期。

这不是插件功能，是给部署者自己的命令行工具：
- 没有任何指令入口，插件里也没有任何地方会读用户的账号密码；
- 密码只在内存里用一次，不落盘、不进日志、不进 shell 历史（getpass）；
- 存下来的只有 access_key（约 30 天）、区服和 UID，文件权限 600。

推荐用**扫码**（`scan`）：不需要密码，也不会撞验证码。
账号密码（`login`）是备选，服务器/数据中心 IP 往往直接被要求人机验证。

常用：

    python tools/self_login.py check
    python tools/self_login.py scan --qq 123456          # 扫码换 access_key
    python tools/self_login.py login --account you@example.com --qq 123456
    python tools/self_login.py capture-rg          # 诊断：记下 rguid/rgusk
    python tools/self_login.py probe               # 诊断：rguid/rgusk 有没有变
    python tools/self_login.py probe --rg          # 诊断：旧 rgusk 还能不能换会话
    python tools/self_login.py status
    python tools/self_login.py renew --qq 123456
    python tools/self_login.py forget

实现说明与排查：同目录 `SELF-LOGIN.md`。
"""
from __future__ import annotations

import argparse
import getpass
import importlib.util
import os
import sys
import tempfile
import time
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


def _ask_qq(value: str | None) -> str:
    qq = (value or "").strip() or input("机器人绑定的 QQ：").strip()
    return qq if qq.isdigit() else ""


def _report(rec: dict, file: Path) -> None:
    if _in_repo(file):
        print("⚠ 凭据文件在 git 仓库目录里，建议用 FGOUID_SELF_LOGIN_CRED "
              "指到仓库外（例如 ~/.config/fgouid/credentials.json）。", file=sys.stderr)
    print(f"✓ 已保存：QQ {self_login._mask(str(rec['qq']))} · "
          f"B站 UID {self_login._mask(str(rec['bili_uid']))} · "
          f"游戏 UID {rec.get('game_uid') or '未知'} · 区服 {REGIONS.get(rec['region'], rec['region'])}")
    print(f"  文件：{file}（权限 600，不含密码）")
    print("  现在去机器人私聊发 fgo刷新 即可；会话过期会自动续期。")


def _adopt(qq: str, auth: dict, region: str) -> int:
    try:
        rec = self_login.adopt(qq, auth, region)
    except Exception as err:
        return _fail(f"换游戏会话失败：{type(err).__name__}（未保存凭据）")
    _report(rec, self_login.path())
    return 0


def _show_qr(url: str, png: str | None) -> None:
    import qrcode

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if png:
        qrcode.make(url).save(png)
        print(f"二维码已保存：{png}")
        print("  把图片弄到手机上扫（scp / 面板文件管理 / 直接打开图片所在目录）")
        return
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    try:
        qr.print_ascii(invert=True)
    except Exception:
        path = Path(tempfile.gettempdir()) / "fgouid_login_qr.png"
        qrcode.make(url).save(path)
        print(f"终端画不出二维码，已保存图片：{path}")
        print("  把这张图弄到手机上扫")


def cmd_scan(args) -> int:
    """扫码换 access_key：推荐方式，不需要密码，不撞登录接口的验证码。"""
    if args.region not in REGIONS:
        return _fail(f"区服只能是 {'/'.join(REGIONS)}")
    qq = _ask_qq(args.qq)
    if not qq:
        return _fail("QQ 必须是数字（要和 fgo登录 用的那个 QQ 一致）")
    if importlib.util.find_spec("qrcode") is None:
        return _fail(
            "缺少 qrcode，画不了二维码（插件容器里是自带的）。三选一：\n"
            "  · 进容器跑：docker exec -it ng-gscore bash -c \"cd /gsuid_core/data/plugins/FGOUID && "
            "python3 tools/self_login.py scan --qq <QQ>\"\n"
            "  · 给当前 Python 装：pip install qrcode\n"
            "  · 用仓库 venv：../.venv/bin/pip install qrcode")

    if hasattr(os, "geteuid") and os.geteuid() == 0:
        print("⚠ 以 root 运行：凭据会存到 /root/.config/fgouid/，"
              "容器里的插件通常读不到。建议用 FGOUID_SELF_LOGIN_CRED 指到挂载目录。",
              file=sys.stderr)

    try:
        ticket, url = login.issue_qr()
    except Exception as err:
        return _fail(f"创建二维码失败：{type(err).__name__}")
    _show_qr(url, args.qr_png)
    print("用 B站App 扫码并确认（页面应显示「命运-冠位指定」）…", flush=True)
    print("  （二维码里是一段 biligame:// 授权地址，用浏览器打开只会提示"
          "「请使用哔哩哔哩客户端扫码」，不能当网页用）", flush=True)

    auth = None
    deadline = time.time() + args.timeout
    while time.time() < deadline:
        time.sleep(2)
        try:
            data = login.poll_ticket(ticket)
        except Exception:
            continue
        code = str(data.get("code"))
        if code == "0":
            body = data.get("data") or {}
            key = body.get("access_key") or body.get("access_token")
            if key:
                auth = {"uid": str(body.get("uid") or ""),
                        "access_key": str(key),
                        "uname": str(body.get("uname") or "")}
            break
        if code == "710001":
            break
    if not auth:
        return _fail(f"扫码超时或二维码已失效（{args.timeout} 秒）。重新运行一次。")
    print("授权成功，正在换游戏会话…", flush=True)
    return _adopt(qq, auth, args.region)


def cmd_login(args) -> int:
    if args.region not in REGIONS:
        return _fail(f"区服只能是 {'/'.join(REGIONS)}")
    account = (args.account or "").strip() or input("B站账号（邮箱或手机号）：").strip()
    if not account:
        return _fail("账号不能为空")
    qq = _ask_qq(args.qq)
    if not qq:
        return _fail("QQ 必须是数字（要和 fgo登录 用的那个 QQ 一致）")

    password = getpass.getpass("B站密码（不回显、不保存）：")
    if not password:
        return _fail("密码不能为空")
    try:
        auth = passport.login_with_password(account, password)
    except passport.VerificationRequired as err:
        return _fail(
            f"{err}\n"
            "  这是出口 IP / 设备被风控，脚本没法完成滑块。\n"
            "  建议改用扫码：python tools/self_login.py scan --qq <QQ>\n"
            "  或者换到家里的网络（手机热点也行）再用 login。")
    except passport.PasswordLoginFailed as err:
        return _fail(str(err))
    finally:
        password = None

    print("登录成功，正在换游戏会话…", flush=True)
    return _adopt(qq, auth, args.region)


def _pick_cred(args):
    """选一个要操作的 QQ 凭据：--qq 指定，或唯一那个；多个时报错。"""
    users = self_login.load_all()
    if not users:
        _fail("还没有已记住的凭据（机器人里 fgo登录 → fgo确认 记住我，或跑 scan）")
        return None
    q = getattr(args, "qq", None)
    if q:
        if str(q) not in users:
            _fail(f"QQ {q} 还没记住授权")
            return None
        return str(q), users[str(q)]
    if len(users) == 1:
        qq = next(iter(users))
        return qq, users[qq]
    _fail("有多个已记住的用户，请加 --qq 指定：" + "、".join(sorted(users)))
    return None


def cmd_capture_rg(args) -> int:
    """诊断：把 member 返回的 rguid/rgusk 存下来（rgusk 实测是一次性的）。"""
    picked = _pick_cred(args)
    if not picked:
        return 2
    _qq, rec = picked
    try:
        info = login.login_game(
            str(rec["access_key"]), str(rec.get("bili_uid") or ""),
            str(rec.get("uname") or ""), str(rec.get("region") or "android"),
            member_only=True)
    except Exception as err:
        return _fail(f"member 失败：{type(err).__name__}（access_key 可能已过期）")
    try:
        self_login.store_rg(rec, info)
    except ValueError as err:
        return _fail(str(err))
    print(f"✓ 已记录 rguid {self_login._mask(str(info['rguid']))} 与 rgusk"
          f"（{time.strftime('%Y-%m-%d %H:%M')}）")
    print("  之后用 probe --member 看它们有没有变，probe --rg 测旧值还能不能用")
    return 0


def cmd_probe(args) -> int:
    """诊断：member 是否还能用 / rguid 有没有变 / 旧 rgusk 还能不能换会话。"""
    picked = _pick_cred(args)
    if not picked:
        return 2
    qq, rec = picked
    region = str(rec.get("region") or "android")

    if args.rg:
        if not rec.get("rguid") or not rec.get("rgusk"):
            return _fail("还没记录 rguid/rgusk，先跑 capture-rg")
        print("⚠ 这一步会用 rguid/rgusk 建会话，会顶掉手机上的游戏", file=sys.stderr)
        try:
            _sess, raw = login.session_from_rg(
                str(rec["rguid"]), str(rec["rgusk"]), region,
                str(rec.get("dateVer") or "0"),
                str(rec.get("dataVer") or "0"),
                str(rec.get("deviceid") or ""), return_raw=True)
            print("  login.php 返回字段：" + ",".join(sorted(raw.keys())))
            print("  提示：rgusk 实测是一次性的，这次用掉后就作废")
        except Exception as err:
            print(f"✗ 旧 rguid/rgusk 换会话失败：{type(err).__name__}：{err}"
                  f"（已保存 {self_login.status(qq).get('rg_days', 0)} 天）")
            print("  说明：每次 member 都会换一把新 rgusk，旧值可能已被后续刷新顶掉；"
                  "也可能是旧值到期。")
            return 2
        print(f"✓ 旧 rgusk 仍能换会话（已保存 {self_login.status(qq).get('rg_days', 0)} 天）")
        return 0

    try:
        info = login.login_game(
            str(rec["access_key"]), str(rec.get("bili_uid") or ""),
            str(rec.get("uname") or ""), region, member_only=True)
    except Exception as err:
        print(f"✗ access_key 已不可用：{type(err).__name__}（可能过期了）")
        return 2
    same_guid = info.get("rguid") == rec.get("rguid")
    same_sk = info.get("rgusk") == rec.get("rgusk")
    print("✓ member 正常（access_key 还有效）")
    if not rec.get("rguid"):
        print("  还没记录 rguid/rgusk，跑一次 capture-rg 再对比")
        return 0
    print(f"  rguid：{'没变' if same_guid else '变了'}")
    print(f"  rgusk：{'没变' if same_sk else '变了'}")
    if not same_sk:
        print("  rgusk 每次登录都会变 → 旧的能不能用，用 probe --rg 测")
    return 0


def cmd_check(_args) -> int:
    """不涉及账号的连通性自检：签名、接口、加密依赖。"""
    print(f"协议配置：{login.PROTO_PATH}")
    try:
        root = passport._sdk_post(passport._CIPHER_PATH, {"cipher_type": "bili_login_rsa"})
    except Exception as err:
        return _fail(f"连不上 B站 账号服务：{err}")
    if str(root.get("code")) != "0":
        return _fail(f"账号服务返回 code={root.get('code')}")
    print("✓ 签名与接口正常（已拿到加密公钥）")
    try:
        passport._encrypt("probe-only", str(root.get("hash") or ""),
                          str(root.get("cipher_key") or ""))
    except passport.PasswordLoginFailed as err:
        return _fail(str(err))
    print("✓ 加密可用（cryptography 已安装）")
    print("  扫码登录不依赖 cryptography；账号密码登录才需要。")
    return 0


def cmd_status(args) -> int:
    users = self_login.load_all()
    wanted = getattr(args, "qq", None)
    if wanted:
        users = {str(wanted): users[str(wanted)]} if str(wanted) in users else {}
    if not users:
        info = self_login.status()
        print(f"未配置。凭据文件：{info['path']}")
        return 1
    for i, qq in enumerate(sorted(users)):
        info = self_login.status(qq)
        if i:
            print("---")
        print(f"凭据文件：{info['path']}")
        print(f"QQ {info['qq']} · 账号 {info['account']} · 区服 {info['region']} · "
              f"游戏 UID {info['game_uid'] or '未知'}")
        ok = info.get("last_ok_at") or 0
        print(f"保存于 {info['age_days']} 天前"
              f"{'（约 30 天会过期，过期后重新 fgo登录）' if info['age_days'] >= 25 else ''}")
        print(f"最近一次续期成功：{info['ok_days']} 天前" if ok
              else "最近一次续期成功：还没有（等第一次 fgo刷新 或 renew）")
        by = info.get("last_renew_by") or ""
        if by:
            print(f"最近续期方式：{'rguid/rgusk' if by == 'rg' else 'access_key'}")
        if info.get("has_rg"):
            print(f"rguid/rgusk 已保存 {info.get('rg_days', 0)} 天（诊断用；续期已不使用）")
    if self_login.disabled():
        print("⚠ 环境变量 FGOUID_SELF_LOGIN 已关闭自动续期")
    return 0


def cmd_renew(args) -> int:
    qq = _ask_qq(args.qq)
    if not qq:
        return _fail("QQ 必须是数字")
    sess = self_login.renew(qq)
    if not sess:
        return _fail("续期失败：access_key 可能已过期或与绑定档案不一致，重新 scan/login")
    print(f"✓ 会话已刷新（区服 {REGIONS.get(str(sess.get('region')), sess.get('region'))}）")
    return 0


def cmd_forget_rg(args) -> int:
    """清掉诊断用的 rguid/rgusk 字段（rgusk 是一次性的，留着也没用）。"""
    picked = _pick_cred(args)
    if not picked:
        return 2
    qq, rec = picked
    keys = ("rguid", "rgusk", "rg_saved_at", "deviceid", "dateVer", "dataVer",
            "last_renew_by", "last_renew_at")
    removed = [k for k in keys if k in rec]
    for k in keys:
        rec.pop(k, None)
    self_login.save(rec)
    print(f"✓ 已清掉 QQ {self_login._mask(qq)} 的 rguid/rgusk 等字段"
          f"（{', '.join(removed) or '本来就没有'}）")
    return 0


def cmd_forget(args) -> int:
    qq = getattr(args, "qq", None)
    if qq:
        self_login.clear(str(qq))
        print(f"✓ 已删除 QQ {self_login._mask(str(qq))} 的凭据")
    else:
        self_login.clear()
        print(f"✓ 已删除所有凭据（{self_login.path()}）")
    print("  已缓存的登录会话不会自动作废；需要的话再发一次 fgo登出。")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="FGOUID 自用登录（无指令入口）")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan", help="扫码换 access_key（推荐，不需要密码）")
    p_scan.add_argument("--qq", help="机器人绑定的 QQ")
    p_scan.add_argument("--region", default="android", choices=list(REGIONS))
    p_scan.add_argument("--timeout", type=int, default=180, help="等待扫码秒数，默认 180")
    p_scan.add_argument("--qr-png", help="把二维码存成 PNG（终端画不出时用）")
    p_scan.set_defaults(func=cmd_scan)

    p_login = sub.add_parser("login", help="账号密码换 access_key（备选，可能撞验证码）")
    p_login.add_argument("--account", help="B站账号（邮箱/手机号），不填会提示输入")
    p_login.add_argument("--qq", help="机器人绑定的 QQ，不填会提示输入")
    p_login.add_argument("--region", default="android", choices=list(REGIONS),
                         help="角色所在区服，默认 android")
    p_login.set_defaults(func=cmd_login)

    p_cap = sub.add_parser("capture-rg", help="诊断：记下 rguid/rgusk")
    p_cap.add_argument("--qq", help="多个已记住用户时指定")
    p_cap.set_defaults(func=cmd_capture_rg)

    p_probe = sub.add_parser("probe", help="诊断：access_key 是否有效 / rguid 是否变化 / 旧 rgusk 是否可用")
    p_probe.add_argument("--member", action="store_true", help="只调 member（默认；不顶号）")
    p_probe.add_argument("--rg", action="store_true", help="用存下的 rguid/rgusk 换会话（会顶号）")
    p_probe.add_argument("--qq", help="多个已记住用户时指定")
    p_probe.set_defaults(func=cmd_probe)

    p_check = sub.add_parser("check", help="自检：签名、接口、加密依赖（不需要账号）")
    p_check.set_defaults(func=cmd_check)

    p_status = sub.add_parser("status", help="看有没有配置、保存了多久")
    p_status.add_argument("--qq", help="只看这个 QQ")
    p_status.set_defaults(func=cmd_status)

    p_renew = sub.add_parser("renew", help="手动续期一次（排查用）")
    p_renew.add_argument("--qq")
    p_renew.set_defaults(func=cmd_renew)

    p_forget = sub.add_parser("forget", help="删掉保存的 access_key（--qq 只删一个人）")
    p_forget.add_argument("--qq", help="只删这个 QQ 的凭据")
    p_forget.set_defaults(func=cmd_forget)

    p_forget_rg = sub.add_parser("forget-rg", help="清掉诊断用的 rguid/rgusk 字段")
    p_forget_rg.add_argument("--qq", help="多个已记住用户时指定")
    p_forget_rg.set_defaults(func=cmd_forget_rg)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

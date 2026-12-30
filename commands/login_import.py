from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    Bot,
    CONFIRM_TTL,
    Event,
    IMPORT_HELP_TEXT,
    LOGIN_COOLDOWN,
    MessageSegment,
    QR_PENDING_LIMIT,
    SESSION_TTL,
    _drop_session,
    _extra_meta,
    _load_session,
    _login_sync_job,
    _qq_targets,
    _rate_limited,
    _refresh_job,
    _renew_self_session,
    _save_session,
    _session_left,
    _schedule_year_rebuild,
    _spawn_sync,
    _summon_text,
    _wait_scan,
    asyncio,
    blacklist_mod,
    image_on,
    import_meta,
    import_stage,
    logger,
    quality_of,
    re,
    self_login_remember,
    self_login_remember_allowed,
    sv,
    time,
    userprofile_load,
)

@sv.on_command(("添加白名单", "加白名单", "加入白名单", "加白"), block=True)
async def fgo_allow_add(bot: Bot, ev: Event):
    """把 QQ 加进「记住我」白名单（管理员）。"""
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    from ..core import self_login

    raw = (ev.text or "").strip()
    if raw in ("", "列表", "名单", "list"):
        return await bot.send(self_login.describe_allow())
    targets = _qq_targets(ev, raw)
    if not targets:
        return await bot.send("用法：fgo添加白名单 <QQ号>　｜　fgo删除白名单 <QQ>　｜　fgo白名单列表")
    ok, skipped = [], []
    for q in targets:
        r = self_login.allow_add(q)
        if r == "ok":
            ok.append(q)
        else:
            skipped.append((q, r))
    lines = []
    if ok:
        lines.append(f"已加入白名单 {len(ok)} 个：" + "、".join(ok))
        lines.append("他们发 fgo确认 记住我 时会记住 access_key")
    for q, r in skipped:
        lines.append({"exists": f"{q} 已经在白名单里了",
                      "env": f"{q} 已在环境变量白名单里",
                      "bad": f"{q} 不是有效 QQ 号",
                      "fail": f"{q} 写入失败（数据目录不可写？）"}.get(r, f"{q} 失败"))
    await bot.send("\n".join(lines))

@sv.on_command(("删除白名单", "移除白名单", "取消白名单", "解白"), block=True)
async def fgo_allow_remove(bot: Bot, ev: Event):
    """把 QQ 移出「记住我」白名单（管理员）。"""
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    from ..core import self_login

    targets = _qq_targets(ev, ev.text or "")
    if not targets:
        return await bot.send("用法：fgo删除白名单 <QQ号>　｜　fgo白名单列表")
    done, skipped = [], []
    for q in targets:
        r = self_login.allow_remove(q)
        if r == "ok":
            done.append(q)
        else:
            skipped.append((q, r))
    lines = []
    if done:
        lines.append("已移出白名单：" + "、".join(done))
    for q, r in skipped:
        lines.append({"env": f"{q} 在环境变量白名单里，指令删不掉（改 FGOUID_WHITELIST_UIDS）",
                      "missing": f"{q} 不在白名单里",
                      "bad": f"{q} 不是有效 QQ 号",
                      "fail": f"{q} 写入失败（数据目录不可写？）"}.get(r, f"{q} 失败"))
    await bot.send("\n".join(lines))

@sv.on_command(("白名单列表", "记住列表", "记住白名单"), block=True)
async def fgo_allow_list(bot: Bot, ev: Event):
    """看「记住我」白名单（管理员）。"""
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    from ..core import self_login

    await bot.send(self_login.describe_allow())

@sv.on_fullmatch(("刷新", "增量"), block=True)
async def fgo_refresh(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    """用当前会话做增量同步，不重新扫码。"""
    from ..core import profile_store

    account = profile_store.uid_of(ev.user_id)
    info = _load_session(ev.user_id)
    if not info or time.time() - info["at"] > SESSION_TTL:
        _runtime._SESSIONS.pop(ev.user_id, None)
        info = await _renew_self_session(ev.user_id, account)
        if not info:
            from ..core import self_login

            hint = ("\n本机记住的授权自动续期没成功（可能过期了），"
                    "重新发 fgo登录 扫码即可；想清掉记录可以发 fgo登出。"
                    if self_login.available(ev.user_id) else "")
            return await bot.send(
                "登录会话已失效（约 1 小时），需要重新 fgo登录 一次。" + hint)

    sess = info["sess"]
    region = str(sess.get("region") or "")
    if not region and account and ":" in account:
        # 旧会话文件没写 region：至少沿用已绑定区服，别把区服档案写回裸 UID
        region = account.split(":", 1)[0]
        sess["region"] = region
    if account and ":" in account:
        bound_region = account.split(":", 1)[0]
        if region and bound_region != region:
            bound_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(
                bound_region, bound_region)
            region_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(region, region)
            return await bot.send(
                f"当前 QQ 绑定的是「{bound_cn}」账号，"
                f"但本次登录会话是「{region_cn}」。\n"
                "请重新 fgo登录 并用 fgo确认 指定区服；或先 fgo登出 再绑定。")

    first = not account      # 首次同步被中断过：没有档案，但授权还在
    await bot.send("开始首次同步…（首次约 1~3 分钟）" if first else "开始增量同步…")
    # 和登录同步一样放后台任务：首次/补池可能跑几分钟，
    # 挂在消息处理里一旦适配器断线或超时就会被取消（用户只看到「开始」没下文）
    _spawn_sync(_refresh_job(bot, ev, info, account, region, quality_of(ev)))

@sv.on_fullmatch(("登录", "登陆", "绑定", "授权"), block=True)
async def fgo_login(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from ..core import profile_store

    qq = str(ev.user_id)
    if getattr(ev, "group_id", None):
        return await bot.send("扫码登录涉及账号授权，请私聊我再发送 fgo登录")
    left = _session_left(qq)
    if left > 60 and profile_store.uid_of(qq):
        return await bot.send(
            f"当前登录状态仍然有效（还能用 {left // 60} 分钟）。\n"
            "直接用 fgo刷新 就能更新数据，不需要重新扫码。")
    if left > 60:                      # 有会话但没绑定（比如刚登出过）→ 允许重扫
        _drop_session(qq)
    _runtime._PENDING_CONFIRM[qq] = time.time() + CONFIRM_TTL
    await bot.send(
        "扫码前先看两条：\n"
        "⚠ 会顶掉手机上正在运行的游戏，先关游戏再扫\n"
        "⚠ 只扫码你信任的机器人；更推荐使用 fgo导入 <链接>\n"
        "\n"
        "扫码授权只用一次，登录状态保留约 1 小时，数据只用于生成你的卡片\n"
        "\n"
        f"回复 fgo确认 继续（{CONFIRM_TTL // 60} 分钟内有效，每小时限 1 次）\n"
        "ios用户需要指定：fgo确认 苹果")

@sv.on_command(("确认", "继续", "登录确认", "登陆确认"), block=True)
async def fgo_login_confirm(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from ..core import login as fgo_login_core
    from ..core import profile_store, userprofile
    from ..core.account_card import card_model, get_card_png
    from ..core.qr import make_png

    qq = str(ev.user_id)
    if getattr(ev, "group_id", None):
        return await bot.send("请私聊我发送 fgo确认")
    exp = _runtime._PENDING_CONFIRM.pop(qq, 0)
    if not exp or time.time() > exp:
        return await bot.send("没有待确认的登录，请先发送 fgo登录")
    left = _session_left(qq)
    if left > 60:
        return await bot.send(
            f"当前登录状态仍然有效（还能用 {left // 60} 分钟），不用重新扫码。\n"
            "直接发送 fgo刷新 即可更新数据。")
    now = time.time()
    if qq in _runtime._LOGIN_TASKS:
        return await bot.send("上一次登录还没结束，稍等一下")
    if now - _runtime._LOGIN_LOCK.get(qq, 0) < LOGIN_COOLDOWN:
        wait = int((LOGIN_COOLDOWN - (now - _runtime._LOGIN_LOCK[qq])) // 60) + 1
        return await bot.send(
            f"扫码登录每小时只能 1 次，请 {wait} 分钟后再试。\n"
            "期间可以用 fgo刷新 更新数据。")
    if len(_runtime._LOGIN_TASKS) >= QR_PENDING_LIMIT:
        return await bot.send(f"现在有 {len(_runtime._LOGIN_TASKS)} 个账号在登录中，请稍后再试")

    try:
        ticket, url = await asyncio.to_thread(fgo_login_core.issue_qr)
    except Exception as e:
        logger.warning(f"[FGOUID] 创建二维码失败：{e}")
        return await bot.send("二维码创建失败，稍后再试")
    png = make_png(url)
    if not png:
        return await bot.send(f"缺少二维码依赖，请让管理员安装 qrcode。\n扫码地址：{url}")

    _runtime._LOGIN_TASKS.add(qq)
    await bot.send([MessageSegment.image(png),
                    MessageSegment.text(
                        "\n请用 B站App 扫码并确认授权（应用应显示「命运-冠位指定」）\n"
                        "二维码 3 分钟内有效；授权后会自动同步数据")])
    try:
        access_key = await _wait_scan(ticket, timeout=150)
        if not access_key:
            return await bot.send("二维码已失效，请重新发送 fgo登录")
        uid, nickname, access_key = access_key
        await bot.send("授权成功，正在登录游戏…")
        from ..core.parsing import parse_region as _parse_region

        want = _parse_region(ev.text or "")
        order = tuple([want] + [r for r in ("android", "ios", "uo") if r != want])\
            if want else ("android", "ios", "uo")
        sess, region, pools = await asyncio.to_thread(
            fgo_login_core.probe_region, access_key, uid, nickname, order)
        region_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(region, region)
        logger.info(f"[FGOUID] 登录区服：{region}（userGacha {pools} 个池，指定={want or '自动'}）")
        # 「记住我」：白名单里的 QQ（FGOUID_WHITELIST_UIDS）在 fgo确认 后带这三个字才记住
        if "记住我" in (ev.text or "") and self_login_remember_allowed(qq):
            self_login_remember(qq, uid, access_key, nickname, region)
            await bot.send(
                "已记住授权：约 30 天内免扫码；本机保存的是账号级授权，"
                "发 fgo登出 可清除。")
        if pools == 0:
            await bot.send(
                "⚠ 这个账号在这几个入口都没拿到抽卡记录。\n"
                "如果你安卓/苹果都有号，试试重新 fgo登录 后发「fgo确认 苹果」或「fgo确认 安卓」指定区服。")
        _save_session(qq, sess)
        # 同步放后台任务：首次同步要拉几百个卡池，2~3 分钟很正常，
        # 挂在消息处理任务里一旦适配器断线就会被取消（用户看到「同步半天没反应」）
        _spawn_sync(_login_sync_job(bot, ev, qq, sess, region_cn, quality_of(ev)))
    except Exception as e:
        logger.exception(f"[FGOUID] 登录流程失败：{e}")
        if "SessionExpired" in type(e).__name__ or "resCode 88" in str(e):
            _drop_session(qq)
            await bot.send("游戏会话没建立成功（可能被其它端顶掉），请重新 fgo登录。")
        else:
            await bot.send("登录过程中出错了，请稍后重试")
    finally:
        _runtime._LOGIN_TASKS.discard(qq)

@sv.on_fullmatch(("登出", "解绑"), block=True)
async def fgo_logout(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from ..core import profile_store, userprofile

    qq = str(ev.user_id)
    uid = profile_store.uid_of(qq)
    if not uid:
        return await bot.send("你还没有绑定账号")
    profile_store.unbind(qq)
    try:
        userprofile.path_for(uid).unlink(missing_ok=True)
        # 区服键是从旧版裸 UID 迁移来的话，旧文件也一起删，避免登出后残留
        _region, _num = userprofile.split_account(uid)
        if _region:
            userprofile.path_for(_num).unlink(missing_ok=True)
    except Exception:
        pass
    # 会话、待确认、登录锁一并清掉，否则再 fgo登录 会被「当前登录状态仍然有效」挡住
    _drop_session(qq)
    try:
        from ..core import self_login

        self_login.clear(qq)
    except Exception:
        pass
    _runtime._PENDING_CONFIRM.pop(qq, None)
    _runtime._LOGIN_TASKS.discard(qq)
    _runtime._LOGIN_LOCK.pop(qq, None)
    await bot.send("已解绑，本地数据已删除，登录会话也已作废。\n需要重新使用时再发 fgo登录。")

@sv.on_command(("账号密码登录", "密码登录"), block=True)
async def fgo_password_login(bot: Bot, ev: Event):
    """白名单 QQ：生成账号密码登录网页链接（不收集聊天里的账号密码）。"""
    if _rate_limited(bot, ev):
        return
    from ..core import profile_store, web_login

    qq = str(ev.user_id)
    if getattr(ev, "group_id", None):
        return await bot.send("账号密码登录涉及账号授权，请私聊我再发送 fgo账号密码登录")
    if not self_login_remember_allowed(qq):
        return await bot.send("这个登录方式目前只对白名单开放")
    if qq in _runtime._LOGIN_TASKS:
        return await bot.send("上一次登录还没结束，稍等一下")
    if _session_left(qq) > 60 and profile_store.uid_of(qq):
        return await bot.send(
            "当前登录状态仍然有效，直接用 fgo刷新 就能更新数据，不需要重新登录。\n"
            "确实要重新登录请先发 fgo登出。")
    now = time.time()
    if now - _runtime._LOGIN_LOCK.get(qq, 0) < LOGIN_COOLDOWN:
        wait = int((LOGIN_COOLDOWN - (now - _runtime._LOGIN_LOCK[qq])) // 60) + 1
        return await bot.send(f"登录太频繁了，请 {wait} 分钟后再试。")
    token = web_login.create_token(qq, bot=bot, quality=quality_of(ev))
    await bot.send(
        "请打开下面的页面进行登录，10分钟内有效（数据绑定QQ，仅限本人使用）：\n"
        f"{web_login.link_for(token)}\n\n"
        "只限本次登录访问游戏服务器使用，请在信任的机器人登录，更推荐fgo导入<链接>。")

@sv.on_file("txt", block=False, prefix=False)
@sv.on_file("json", block=False, prefix=False)
@sv.on_file("TXT", block=False, prefix=False)
@sv.on_file("JSON", block=False, prefix=False)
@sv.on_file("php", block=False, prefix=False)
@sv.on_file("PHP", block=False, prefix=False)
async def fgo_import_file(bot: Bot, ev: Event):
    """私聊收到 .txt/.json/.php 抓包响应文件：只暂存，不发指令不自动建档。"""
    if str(ev.user_type) != "direct":
        return
    if _rate_limited(bot, ev):
        return
    if not ev.file or not ev.file_name:
        return
    entry = import_stage.stage_file(
        str(ev.user_id), str(ev.file), str(ev.file_name),
        file_type=str(ev.file_type or ""), scope="direct")
    safe_name = re.sub(r"[\r\n`]", "", str(entry.get("file_name") or ""))[:80]
    mins = max(1, import_stage.TTL // 60)
    await bot.send(
        f"已收到文件「{safe_name}」。\n"
        f"如需导入，请再私聊发送「fgo导入」或「fgo导入 苹果/安卓/渠道」"
        f"（{mins} 分钟内有效，不会自动建档；只使用你最后发送的文件）。")

@sv.on_command(("导入", "导入数据"), block=True)
async def fgo_import(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    """导入抓包/导出数据（A 路线）：不扫码也能出卡。"""
    # fgo导入帮助 / fgo导入教程 / fgo导入 帮助：返回抓包导入步骤
    _arg = (ev.text or "").strip()
    if _arg in ("帮助", "教程", "说明", "怎么用", "怎么导入", "步骤") or _arg.startswith(("帮助", "教程")):
        return await bot.send(IMPORT_HELP_TEXT)
    from ..core import import_json, profile_store, userprofile
    from ..core.account_card import card_model, get_card_png

    text = (ev.text or "").strip()
    m = re.search(r"https?://\S+", text)
    # 区服只从命令前缀里取，避免链接里恰好含 ios 之类
    from ..core.parsing import parse_region as _platform_region

    region = _platform_region(text[:m.start()] if m else text)
    note_region = ""
    raw: bytes | None = None
    staged = None
    if not m and "{" not in text:
        # 私聊抓包文件：只有「fgo导入」/「fgo导入 <区服>」才消费暂存文件
        if str(ev.user_type) == "direct" and (not text or region):
            staged = import_stage.take_file(ev.user_id, scope="direct")
        if staged is None:
            file_hint = (
                "私聊也可以先发送 .txt/.json 抓包响应文件，再发 fgo导入 [苹果/安卓/渠道]。\n"
                if str(ev.user_type) == "direct" else "")
            return await bot.send(
                "用法：fgo导入 [苹果/安卓/渠道] <链接>\n"
                "链接指向抓包导出的 login 响应（base64 或已解码 JSON 都行）。\n"
                "也可以把 JSON 内容直接跟在命令后面。\n"
                + file_hint +
                "区服不写时按安卓官服建档；苹果/渠道请显式写。")
    try:
        if m:
            raw = await asyncio.to_thread(
                import_stage.load_bytes,
                {"file": m.group(0), "file_type": "url"},
                max_bytes=import_stage.MAX_BYTES,
                timeout=60,
            )
        elif "{" in text:
            # 允许 fgo导入 苹果 {...}：区服前缀已经解析，正文从第一个 { 开始
            raw = text[text.index("{"):].encode()
        else:
            raw = await asyncio.to_thread(import_stage.load_bytes, staged)
    except Exception as e:
        logger.warning(f"[FGOUID] 导入数据读取失败：{e}")
        if isinstance(e, ValueError):
            return await bot.send(f"数据读取失败：{e}")
        if staged is not None:
            return await bot.send(
                "文件读取失败（可能 QQ 文件链接已过期或文件为空），请重新发送文件后再发 fgo导入。")
        return await bot.send("这份数据解析不了，请确认是召唤记录/login 的响应")
    try:
        rep = await asyncio.to_thread(import_json.parse, raw)
    except Exception as e:
        logger.warning(f"[FGOUID] 导入解析失败：{e}")
        if isinstance(e, import_json.DecodeLimitError):
            return await bot.send(f"导入数据解析失败：{e}")
        if staged is not None:
            return await bot.send(
                "文件解析不了：需要 key=toplogin 的抓包响应正文（不是请求 URL / curl，"
                "也不是 gacha_draw_history 等其它接口响应）。请重新抓包后私聊发送文件，再发 fgo导入。")
        return await bot.send("这份数据解析不了，请确认是召唤记录/login 的响应")

    try:
        meta = _extra_meta(rep)
        # 导入也要补齐 sync 元数据和旅程模型，否则旅程/全部抽卡记录等缺数据
        meta["sync"] = import_meta.sync_meta(rep)
        model = card_model(rep, {}, "year", snapshots={})
        uid = int((rep.get("userGame") or [{}])[0].get("userId") or 0)
        if not uid:
            return await bot.send("数据里没有找到 UID")
        if not region:
            loaded = rep.get("region") or rep.get("server") or ""
            region = loaded if str(loaded) in ("android", "ios", "uo") else ""
        if not region:
            old = profile_store.uid_of(ev.user_id)
            if old and ":" in old:
                region = old.split(":", 1)[0]
        if not region:
            info = _load_session(ev.user_id)
            if info and time.time() - info["at"] <= SESSION_TTL:
                region = str((info.get("sess") or {}).get("region") or "")
        if region not in ("android", "ios", "uo"):
            region = "android"
            note_region = "未指定区服，先按「安卓官服」建档；苹果/渠道请写 fgo导入 苹果 / fgo导入 渠道 指定"
        account = userprofile.account_key(region, uid)
        meta["source"] = "import"
        # 旅程需要的 userQuest / userSvtStorage / 羁绊等只在本次 rep 里，保存前算好
        try:
            from ..core import journey as journey_mod

            model["journey"] = journey_mod.build(rep, model, meta)
        except Exception as e:
            logger.warning(f"[FGOUID] 导入旅程数据计算失败：{e}")
        userprofile.save(account, model, meta)
        _schedule_year_rebuild(account)
        profile_store.bind(ev.user_id, uid, region)
    except Exception as e:
        logger.warning(f"[FGOUID] 导入建档失败：{e}")
        return await bot.send("数据解析成功，但建档失败")

    if note_region:
        await bot.send(note_region)
    region_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(region, region)
    await bot.send(f"导入成功：{model['name']} Lv.{model['lv']} · 五星 {model['five_owned']} 骑"
                   f"（{region_cn}区）")
    # 导入后默认展示「全部抽卡记录」（与扫码登录一致）
    try:
        all_model = userprofile_load(account, "all") or model
    except Exception:
        all_model = model
    if not image_on(ev):
        return await bot.send(_summon_text(all_model, "all"))
    png = await get_card_png(all_model, quality_of(ev))
    if png:
        return await bot.send(MessageSegment.image(png))
    await bot.send(_summon_text(all_model, "all"))


# ---------------------------------------------------------------- 账号密码网页登录路由
# 挂在 GsCore 的 FastAPI app 上（与其它插件的 /waves/i/{token} 同一做法）。
# 只依赖请求 token；账号密码只在本次 POST 内存里用一次，不回显、不落盘、不记日志。
try:  # pragma: no cover - 单测环境没有 GsCore/FastAPI
    from fastapi import Request as _WebRequest
    from fastapi.responses import HTMLResponse as _WebHTML, JSONResponse as _WebJSON
    from gsuid_core.web_app import app as _fgo_web_app
except Exception:  # pragma: no cover
    _fgo_web_app = None

_WEB_NOSTORE = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}
_WEB_PAGE_HEADERS = {
    **_WEB_NOSTORE,
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "connect-src 'self'; frame-src 'self'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Frame-Options": "DENY",
}
_WEB_FRAME_HEADERS = {
    **_WEB_NOSTORE,
    "Content-Security-Policy": (
        "default-src 'self' https://*.geetest.com; "
        "script-src 'self' 'unsafe-inline' https://static.geetest.com https://*.geetest.com; "
        "style-src 'self' 'unsafe-inline' https://*.geetest.com; "
        "img-src 'self' data: https://*.geetest.com; "
        "connect-src https://*.geetest.com wss://*.geetest.com; "
        "base-uri 'none'; form-action 'none'"
    ),
    "X-Frame-Options": "SAMEORIGIN",
}

if _fgo_web_app is not None:  # pragma: no cover - GsCore 运行时才注册

    @_fgo_web_app.get("/fgo/i/{token}")
    async def fgo_web_login_page(token: str):
        from ..core import web_login

        if web_login.get_state(token) is None:
            return _WebHTML(web_login.render_expired_page(), headers=_WEB_PAGE_HEADERS)
        return _WebHTML(web_login.render_page(token), headers=_WEB_PAGE_HEADERS)

    @_fgo_web_app.get("/fgo/captcha-frame")
    async def fgo_web_captcha_frame():
        from ..core import web_login

        return _WebHTML(web_login.render_captcha_frame(), headers=_WEB_FRAME_HEADERS)

    @_fgo_web_app.post("/fgo/api/login")
    async def fgo_web_login_submit(request: _WebRequest):
        from ..core import login as fgo_login_core
        from ..core import web_login

        try:
            body = await request.json()
        except Exception:
            return _WebJSON({"status": "error", "message": "请求格式不对"}, headers=_WEB_NOSTORE)
        if not isinstance(body, dict):
            return _WebJSON({"status": "error", "message": "请求格式不对"}, headers=_WEB_NOSTORE)
        result = await asyncio.to_thread(
            web_login.submit, str(body.get("token") or ""), body.get("account"),
            body.get("password"), body.get("region"), body.get("remember"),
            body.get("captcha"))
        if result.get("status") != "ok":
            return _WebJSON(result, headers=_WEB_NOSTORE)

        auth = result["auth"]
        qq = result["qq"]
        want = result.get("region") or "android"
        order = tuple([want] + [r for r in web_login.REGIONS if r != want])
        try:
            sess, region, pools = await asyncio.to_thread(
                fgo_login_core.probe_region, auth["access_key"], auth["uid"],
                auth.get("uname", ""), order)
        except Exception as e:
            logger.warning(f"[FGOUID] 网页登录：游戏登录失败（{type(e).__name__}）")
            return _WebJSON({"status": "error",
                             "message": "游戏登录失败（可能被风控或区服不符），请稍后重试"},
                            headers=_WEB_NOSTORE)
        try:
            if result.get("remember") and self_login_remember_allowed(qq):
                self_login_remember(qq, auth["uid"], auth["access_key"],
                                    auth.get("uname", ""), region)
            _save_session(qq, sess)
            region_cn = web_login.REGION_CN.get(region, region)
            _spawn_sync(_login_sync_job(result.get("bot"), None, qq, sess, region_cn,
                                        result.get("quality") or "std"))
        except Exception as e:
            logger.warning(f"[FGOUID] 网页登录：保存会话失败（{type(e).__name__}）")
            return _WebJSON({"status": "error",
                             "message": "登录成功但保存会话失败，请重试"},
                            headers=_WEB_NOSTORE)
        if pools == 0:
            message = "登录成功，但这个区服没有抽卡记录（区服可能选错了）"
        else:
            message = f"登录成功（{region_cn}区），正在同步数据…"
        return _WebJSON({"status": "ok", "message": message,
                         "redirect": web_login.redirect_url()},
                        headers=_WEB_NOSTORE)

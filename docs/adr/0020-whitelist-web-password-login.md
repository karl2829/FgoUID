# 0020. 白名单账号密码网页登录（游戏 SDK + geetest）

- 日期：2026-12-29
- 状态：已采纳
- 相关：[`docs/modules/login-import.md`](../modules/login-import.md)、[`tools/SELF-LOGIN.md`](../../tools/SELF-LOGIN.md)、`core/passport.py`、`core/web_login.py`、`commands/login_import.py`

## 背景

早先的约定是：不向公开用户收集 B站/游戏账号密码，密码只在 CLI 内存里用一次，
不落盘、不进日志；密码登录遇到安全验证即停止。随后维护者要求提供
「游戏客户端同款的账号密码登录」网页入口（不是 B站 网页登录）：页面能过验证码、选区服、
勾选「记住我」（白名单内生效）、成功后跳转 GitHub 并走正常同步流程。

## 决定

1. **只对白名单 QQ 开放**：`fgo账号密码登录` 只对白名单 QQ 生效；同一 QQ 只保留最新一条链接；
   管理员不再特殊。
2. **走游戏 SDK 账号密码流程**（`line3-sdk-center-login`，与游戏客户端账号登录同一套接口）：
   `issue/cipher/v3` → RSA → `login/v3`；返回验证码 code 时按 code 调
   `start_captcha`（`200006` 走 `/api/external/start_captcha/v3`，其余走 `/api/client/start_captcha`），
   页面用 geetest 过一次；带验证字段重试一次，仍要求验证/短信（含 `86154`）就失败，不循环。
3. **密码只在单次请求内存里用一次**：不写盘、不进日志、不回显；页面 geetest 在 sandbox iframe 中运行，
   父页面只接收 `challenge/validate/seccode`；成功后仅按既有白名单逻辑保存 `access_key`。
4. **复用登录后半段**：成功后同扫码登录一样 `probe_region` → 会话 → 后台同步；`_login_sync_job`
   允许无 bot（网页登录没有聊天事件，仍落盘，不发消息）。
5. **页面挂 GsCore 端口**：路由 `/fgo/i/{token}`、`/fgo/captcha-frame`、`/fgo/api/login`
   用 `gsuid_core.web_app.app`（与其它插件 `/waves/i/{token}` 同一做法）；页面基址用
   `FGOUID_LOGIN_URL`（支持 `https://`，不配回退 GsCore `HOST:PORT`），成功跳转用 `FGOUID_LOGIN_REDIRECT`。
6. **一次性 token**：10 分钟、绑定 QQ、仅内存、使用后失效、每 token 最多 5 次提交；
   不在帮助/README 等公开文档宣传。

## 影响

- 新增 `core/web_login.py`、`web/{login,captcha,expired}.html`、`fgo_password_login` 指令与三条路由；
  `core/passport.py` 增加 `CaptchaRequired` / `start_captcha` / `build_verification`；
  `_login_sync_job` 支持 `bot=None`。
- 部署需设置 `FGOUID_LOGIN_URL`；生产已启用 `https://fgo.login.karlhub.cn`（本机 nginx 仅把 `/fgo/`
  反代到 GsCore 8765，HTTP 跳转 HTTPS，Let's Encrypt 证书自动续期）。
- 协议（游戏 SDK / geetest）变化或风控策略变化时该入口可能失效；扫码登录仍是默认主路径。
- 白名单、记住我、凭据存储规则不变；普通用户仍看不到该功能。

## 验证

- `tests/test_passport.py`（验证码挑战接口、带验证字段重试一次、不再循环、参数校验）
- `tests/test_web_login.py`（token 生命周期/一次性、白名单、验证码流转、失效页/页面隔离、参数）
- `tests/test_plugin_layout.py`（handler 登记与模块归属）
- 线上冒烟：`/fgo/i/<invalid>` 返回失效页、`/fgo/api/login` 返回 JSON、插件导入成功
- 实机：白名单 QQ 发 `fgo账号密码登录` → 打开页面 → 过 geetest → 区服 → 记住我 → 跳转 GitHub → 同步完成

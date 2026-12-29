# 记住登录（白名单免扫码）

> **只对 `FGOUID_WHITELIST_UIDS` 白名单里的 QQ 生效（部署者自己也要在里面），不是公开功能。**
> 公开用户仍只有「扫码」和「导入」，插件不会向任何用户索要账号密码。本文和实现放在一起，改协议时两处一起改。

## 1. 两条路

| 方式 | 做什么 | 需要什么 | 推荐度 |
|---|---|---|---|
| **机器人内「记住我」**（默认） | 白名单 QQ 发 `fgo登录` → `fgo确认 记住我`，插件**记住这次拿到的 `access_key`** | QQ 在 `FGOUID_WHITELIST_UIDS` 里 | ✅ 首选 |
| **CLI 扫码/密码**（备选） | `tools/self_login.py scan` / `login`，手动换 `access_key` | `qrcode`（scan）/ `cryptography`（login） | 没有机器人环境时用 |

两条路的产物一样：一份只含 `access_key`（约 30 天）、区服、UID 的凭据文件（600）。
之后聊天里发 `fgo刷新`，插件发现会话过期就用它换新会话，**不用再扫码**。

代价：续期 = 重新登录 = **顶掉手机上的游戏会话**。所以只在不在游戏里时刷新。

## 2. 机器人内「记住我」（最短路径）

```text
白名单 QQ 私聊：fgo登录 → fgo确认 记住我 → 手机扫码
        │
        ├─ SDK status 返回 access_key
        ├─ 插件顺手 self_login.remember(): 存 {qq, bili_uid, region, access_key}
        └─ 首次同步后 self_login.set_game_uid(): 补上游戏 UID（单账号绑定用）

之后聊天里：fgo刷新
        └─ 会话过期 → self_login.renew(): access_key → member → login.php → 新会话
```

- 条件：`fgo确认` 的文字里含「记住我」，且 QQ 在白名单里；
  **管理员不再特殊**，不在白名单的人照样只能扫码/导入；
- 扫码那次会提示「已记住授权：约 30 天内免扫码；本机保存的是账号级授权，发 fgo登出 可清除。」；
- 凭据按 QQ 分开存（文件 v2，兼容旧单条记录）；`fgo登出` **只删自己那条**。

### 白名单怎么维护

两种来源合并生效：

- **机器人指令**（仅 GsCore `masters` 里的管理员）：
  - `fgo添加白名单 <QQ>`（别名 `fgo加白` / `fgo加白名单` / `fgo加入白名单`；多个 QQ 用空格或逗号）
  - `fgo删除白名单 <QQ>`（别名 `fgo解白` / `fgo移除白名单` / `fgo取消白名单`）
  - `fgo白名单列表`（别名 记住列表 / 记住白名单）
  - 存 `<数据目录>/FGOUID/remember_uids.json`（600），改完立即生效、不用重启；
- **环境变量** `FGOUID_WHITELIST_UIDS=QQ1,QQ2`（旧名 `FGOUID_REMEMBER_UIDS` 兼容）：只读兜底；指令加不了（提示已在环境变量里），
  指令也删不掉（提示改环境变量），列表里会标「（环境变量）」。

### 为什么不用密码

扫码走的是二维码接口，**不碰「账号密码换 token」那一步**，所以不会撞验证码；而服务器/
数据中心出口 IP 跑密码登录几乎必被要求人机验证（实测：连不存在的账号都会直接返回
「需要安全验证」）。扫码换到的 `access_key` 和密码登录换到的完全一样。

## 2.1 账号密码网页登录（白名单）

给白名单熟人的「游戏账号密码登录」网页，走**游戏 SDK**（和游戏客户端里的账号密码登录同一套接口），
**不是 B站 网页登录**。实现：`core/passport.py`、`core/web_login.py`、`web/{login,captcha,expired}.html`、
`commands/login_import.py`（指令 + 路由）。

- 指令：私聊 `fgo账号密码登录`（别名 `fgo密码登录`）→ 回复一次性链接 `{FGOUID_LOGIN_URL}/fgo/i/{token}`；
  token 10 分钟有效、绑定 QQ、仅内存；同一 QQ 再发会让旧链接失效；只有白名单 QQ 能用；
- 配置：`FGOUID_LOGIN_URL` 页面基址（支持 `https://`；不配回退 GsCore `HOST:PORT`；生产为 `https://fgo.login.karlhub.cn`）；
  `FGOUID_LOGIN_REDIRECT` 成功后的跳转地址（默认 GitHub 仓库页）；
- 页面：账号 / 密码 / 区服（安卓·苹果·渠道）/「记住我」→ `POST /fgo/api/login`；
- 验证码（游戏 SDK 返回 code 时）：
  - `200006` → `POST /api/external/start_captcha/v3`（`captcha_category=acctAntiFraud`，`captcha_type=geetest`，带 `ctoken`）；
  - `200000/200001/200005/200007` → `POST /api/client/start_captcha`（`version=1`，`captcha_type="1"`，带 `gt_user_id`）；
  - 页面 geetest（`static.geetest.com/static/js/gt.0.5.0.js`，sandbox iframe）拿 `challenge/validate/seccode`，
    再带 `captcha_type/ctoken/gt_user_id(仅 type=1)/challenge/validate/seccode` 重试 `login/v3` 一次；
    仍要验证/短信（如 86154）→ 直接失败，不循环；
- 成功后：`probe_region`（页面所选区服优先）→ `_save_session` → 勾了「记住我」且在白名单 → `self_login.remember()`；
  然后后台跑 `_login_sync_job`（可无 bot，只落盘不发消息）→ 页面跳转 GitHub；
- 安全：密码只在单次请求内存里用一次，不落盘、不进日志；页面响应 `no-store` + CSP + 禁止被 iframe；
  geetest 在无同源权限的 sandbox iframe 里跑，父页面只收验证结果；每 token 最多 5 次提交；
- 路由挂在 GsCore 的 FastAPI app（`from gsuid_core.web_app import app`，同其它插件的 `/waves/i/{token}` 做法）。

## 3. CLI（没有机器人环境时的备选）

```bash
# 扫码换 access_key（推荐）
python3 tools/self_login.py scan --qq 123456

# 账号密码换 access_key（备选，可能撞验证码）
python3 tools/self_login.py login --account you@example.com --qq 123456

python3 tools/self_login.py check     # 自检：签名、接口、加密依赖（不需要账号）
python3 tools/self_login.py status    # 看存了多久、游戏 UID、最近一次续期成功
python3 tools/self_login.py renew --qq 123456   # 手动续期（排查用）
python3 tools/self_login.py forget    # 删掉凭据（三个可能位置都删）
```

`scan` 的二维码画在终端里；画不出来就加 `--qr-png /tmp/qr.png` 存成图片再扫。
二维码 180 秒失效，超时重跑即可。

### Docker 里怎么跑

插件代码在 `/gsuid_core/gsuid_core/plugins/FGOUID`，数据目录在 `/gsuid_core/data/FGOUID`
（**不是**同一个地方，别跑错）：

```bash
docker exec -it ng-gscore bash
cd /gsuid_core/gsuid_core/plugins/FGOUID
python3 tools/self_login.py scan --qq 123456
```

凭据默认写进 GsCore 数据目录（容器里唯一持久的位置），插件会自动找到；也可以用
`FGOUID_SELF_LOGIN_CRED` 显式指定。

### 依赖

| 命令 | 需要 | 缺了会怎样 |
|---|---|---|
| 白名单 QQ `fgo确认 记住我` | 无 | — |
| `scan` | `qrcode`（插件容器自带） | 直接报错并给出安装方式 |
| `login` | `cryptography` | 提示 `pip install cryptography` |
| `check` | `cryptography`（只测加密） | 明确报出缺依赖 |
| `status` / `renew` / 插件运行与续期 | 无 | — |

## 4. 验证

| 方式 | 验证什么 |
|---|---|
| `fgo登录` → `fgo确认 记住我` → `fgo刷新` | 端到端：扫码 → 记住 → 自动续期 → 同步 |
| `check` | 签名、SDK 接口可达、RSA 公钥可解析（不需要账号） |
| `status` | 存了多久、游戏 UID、最近一次续期成功时间 |
| `renew --qq <QQ>` | 已有 `access_key` 还能不能换会话 |

`check` 正常输出：

```text
协议配置：/…/FGOUID/data/fgo_protocol.json
✓ 签名与接口正常（已拿到加密公钥）
✓ 加密可用（cryptography 已安装）
```

## 5. 文件与职责

| 文件 | 职责 |
|---|---|
| `__init__.py` | `fgo确认 记住我`（白名单）里 `remember()`；管理员指令 `fgo添加白名单`/`fgo删除白名单`/`fgo白名单列表`；首次同步 `set_game_uid()`；`fgo刷新` 触发续期；`fgo登出` 清理自己 |
| `core/self_login.py` | 凭据存取（字段白名单、按 QQ 分开）、`remember/adopt/set_game_uid/renew`、单账号/区服校验 |
| `core/passport.py` | 账号密码 → `access_key`（仅 CLI `login` 用）；验证码即停 |
| `tools/self_login.py` | CLI：`scan` / `login` / `check` / `status` / `renew` / `forget` |
| `core/web_login.py` + `web/` | 账号密码网页登录：一次性 token、提交/验证码、页面模板 |
| `commands/login_import.py` | `fgo账号密码登录` 指令 + `/fgo/i/{token}` `/fgo/captcha-frame` `/fgo/api/login` 路由 |
| `tests/test_passport.py` / `tests/test_self_login.py` | 加密回环、错误码、密码不落盘/不进日志、无指令注册 |

## 6. 凭据与权限

按优先级找三个位置（都是 600）：

1. `FGOUID_SELF_LOGIN_CRED` 指定的路径；
2. `~/.config/fgouid/credentials.json`；
3. GsCore 数据目录 `<data>/FGOUID/self_credentials.json`（容器里默认写这里）。

| 字段 | 说明 |
|---|---|
| `qq` | 机器人绑定用的 QQ |
| `bili_uid` | B站账号 UID（`member` 的 `rkuid`） |
| `game_uid` | 游戏内 UID（单账号绑定；扫码时先存 0，首次同步补上） |
| `region` | `android` / `ios` / `uo` |
| `uname` / `nickname` | 昵称（`member` 的 `username`） |
| `access_key` | 约 30 天的账号令牌 |
| `saved_at` / `last_ok_at` | 保存时间 / 最近一次续期成功时间 |

**没有密码字段。** `save()` 只写白名单里的键，多塞一个 `password` 也写不进文件。
多个用户时文件是 `{"version": 2, "users": {"<qq>": {...}}}`，旧的单条记录仍能读。

### 30 天是估计，不是实测

`status` 里的「最近一次续期成功」就是量尺：哪天续不上了，距离那天多少天就是真实寿命。
建议头两周隔天看一眼。

## 7. 安全约束（代码级）

| 约束 | 落点 | 守护测试 |
|---|---|---|
| 白名单 + 记住我 | `remember_allowed(qq)` 且 `fgo确认` 文字含「记住我」才 `remember` | `test_remember_allowed_reads_env`、`test_allowlist_file_ops` |
| 白名单维护仅管理员 | 三个白名单指令都先查 `blacklist_mod.is_admin` | 人工核对 |
| 多人隔离 | 按 QQ 存取；`clear(qq)` 只删自己 | `test_multi_user_remember_and_isolation` |
| 不注册指令 | 三个文件都没有 `sv` / `on_command` | `test_no_command_registration` |
| 密码不落盘 | 凭据白名单无 `password` | `test_save_drops_unknown_fields` |
| 密码不进日志 | `passport` 不打日志，异常不带密码 | `test_password_never_logged` |
| 单账号绑定 | `renew()` 校验 `game_uid` | `test_renew_rejects_uid_mismatch` |
| 区服绑定 | `renew()` 校验 `region` | `test_renew_rejects_region_mismatch` |
| 验证码即停 | `VerificationRequired` 只抛不重试 | `test_captcha_raises_and_does_not_retry` |
| 默认关闭 | 没凭据 / `FGOUID_SELF_LOGIN=off` 时行为不变 | `test_disabled_switch` |
| 登出清理 | `fgo登出` 调 `clear(qq)` | `test_multi_user_remember_and_isolation` |

## 8. 失败排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `fgo确认 记住我` 后没说「已记住」 | QQ 不在白名单里 | 管理员发 `fgo添加白名单 <QQ>`（立即生效）或加进 `FGOUID_WHITELIST_UIDS` |
| `fgo账号密码登录` 提示仅白名单 | QQ 不在白名单 | 管理员发 `fgo添加白名单 <QQ>` |
| 网页提示链接已失效 | token 过期 / 被同 QQ 新链接顶掉 / 容器重启 | 重新私聊 `fgo账号密码登录` |
| 页面要求短信/其它验证 | B站风控（只支持 geetest 一次） | 换扫码登录或稍后再试 |
| `fgo刷新` 说「本机的自动登录没成功」 | access_key 过期 / UID 或区服不符 | `status` 看天数与 UID；`renew` 定位；重新扫码 |
| 手机游戏被踢下线 | 续期就是重新登录 | 正常现象，别边挂机边刷 |
| `scan` 打出网址不是二维码 | 没装 `qrcode` | 进容器跑 / `pip install qrcode` / `--qr-png` |
| `scan` 二维码乱码 | 终端字体 | `--qr-png /tmp/qr.png` |
| `login` 要安全验证 | 出口 IP 被风控 | 用扫码；或换家庭网络 |
| 容器重建后失效 | 凭据在容器 `~` | 写在数据目录（默认）或用 `FGOUID_SELF_LOGIN_CRED` |
| 用 sudo 跑 CLI | root 的 HOME 是 `/root` | 别用 sudo |

## 9. 协议要点（只列字段名，不含密钥）

**扫码**：`/api/external/qrcode.login/generate/v3` → 二维码 → `status/v3` 轮询 → `access_key`；
之后 `member`（`rkuid` / `access_token` / `rksdkid` / `rkchannel` / `bundleid`）→ `login.php` → `ac.php`。

**账号密码（备选）**：

1. `POST /api/external/issue/cipher/v3`，`cipher_type=bili_login_rsa` → `cipher_key`、`hash`；
2. RSA/PKCS#1 v1.5 加密 `salt + password` → base64；
3. `POST /api/external/login/v3`，`user_id`、`pwd` → `uid`、`access_key`；
4. `sign = md5(按 key 排序拼接值 + sdk_key)`，另带 `timestamp`、`domain`；
5. 错误码：`200000/200001/200005/200006/200007/86154` = 需人机验证；`-662` = 公钥/盐失效；
   `60010` = 重新申请密文。

## 10. 维护提示

- **改协议**：`core/login.py` / `core/passport.py` + 本文档 + 对应测试同一提交。
- **改凭据字段**：`core/self_login.py` 的 `keep` 白名单 + `tests/test_self_login.py`。
- **不要把它包成指令**（`AGENTS.md` 已写死）；`fgo登录 账号 密码` 这类入口一律拒绝。
- **不要**把真实账号、密码、`access_key`、抓包原文贴进 issue / 群 / 仓库 / 对话。

## 11. 已知结论与待实测

### 11.1 access_key 按「账号级」处理（2026-12-14）

- **实测**（无效 key）：`api.bilibili.com/x/web-interface/nav?access_key=…` 返回 `-101`，
  说明这类 web 接口是把 `access_key` 当**登录凭据**用的，不是游戏专用令牌；
- **公开资料**：B站 已于 2026-01 用律师函清理系统性 API 文档仓库
  （`SocialSisterYi/bilibili-API-collect` 已关停），拿不到权威的 scope 说明；
- **结论**：按最大可能性当作「**B站账号级登录态**」——能读账号数据，写操作不能假设无效，
  约 30 天，改密码才会失效。

⇒ **公开用户绝不存**；只有白名单熟人（含部署者）能显式「记住我」，且要知道这是账号级凭据，不是游戏钥匙。

### 11.2 access_key 真实寿命（进行中）

- **记录什么**：保存日（`status` 的「保存于」）、每次续期成功的日期、第一次失败的日期；
- **现成的历史**：续期成功会打日志，直接翻：

  ```bash
  docker logs ng-gscore --since 60d 2>&1 | grep "自用登录：会话已自动续期"
  ```

- **结论口径**：第一次失败那天 − 保存日 = 寿命；
- 预期 🟡 约 30 天，实测后把本文和 `status` 的文案改成真值。

### 11.3 rguid / rgusk（已可测）

```bash
# 1) 记下当前这对（需要 access_key 还有效；只调 member，不顶号）
python3 tools/self_login.py capture-rg

# 2) 隔几天再看：access_key 还有效吗？rguid/rgusk 有没有变？（不顶号）
python3 tools/self_login.py probe

# 3) 用存下的那对直接换会话（会顶号）：成功 = 旧 rgusk 还能用
python3 tools/self_login.py probe --rg
```

要回答的三个问题：

| 观察 | 含义 |
|---|---|
| `probe` 里 `rguid` 一直没变 | 它是稳定账号 ID |
| `probe` 里 `rgusk` 每次不同 | 它会轮换（旧的能不能用还要看 `probe --rg`） |
| `probe --rg` 隔 N 天仍成功 | 旧 `rgusk` 长期可用 |
| access_key 过期后 `probe` 失败、但 `probe --rg` 成功 | **rgusk 能接手长期续期**（关键结论） |

**结论（2026-12-16 02:18 实测）：`rgusk` 是一次性的**

```text
02:18  capture-rg（只调 member，不建会话） → 存下 P
02:18  probe --rg                           → ✅ 成功（用掉 P）
02:18  probe --rg 立刻再来一次               → ❌ resCode 88
```

同一把 `rgusk` 几秒内第二次就用不了 ⇒ **每个 `rgusk` 只能被 `login.php` 消费一次**。

之前现象都对得上：

| 时间 | 结果 | 原因 |
|---|---|---|
| 12-15 21:37 | 成功 | 用的是 18:46 capture 后**没用过**的一把 |
| 12-16 00:46 | 失败 | 21:37 已经把它用掉了 |
| 12-16 02:16 | 失败 | 02:04 回退时 member 返回的 `rgusk` 紧接着就被同一次 `login.php` 用掉了 |

**据此定案：**

- `rgusk` 不能做长期凭据，也不能给用户存；续期**只能用 `access_key`**；
- `fgo登录` 不再额外存 `rgusk`；`fgo刷新` 续期直接走 `access_key`；
- `capture-rg` / `probe` 仅保留作排障工具；`forget-rg` 可清掉凭据里的 rg 字段；
- `rguid` 稳定不变；手机登录游戏会顶掉会话（`resCode 88`），但**不会作废 `access_key`**。

（历史：12-14 首轮看到 rguid 稳定、rgusk 每次 `member` 都变、旧值轮换后立刻还能用一次；
12-15 实机里 `rgusk` 成功一次后，后面几次都是失败回退 `access_key`。）

### 11.4 什么数据会改变结论

| 实测结果 | 结论 |
|---|---|
| access_key ≥ 30 天 | 维持现状（白名单扫码即可，公开用户不值得存） |
| access_key 只有几天 | 缩短重扫周期（rgusk 不能替代） |
| rgusk 一次性（**已证实**） | 不能替代 access_key；也不给用户 |

## 12. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-12-14 | 初版：CLI `check/login/status/renew/forget`、凭据白名单、单账号/区服校验、自动续期 |
| 2026-12-14 | 实测服务器 `login` 必撞验证 → 新增 `scan`；缺 `qrcode` 时直接报错 |
| 2026-12-14 | **改为主路径：`fgo登录` 扫码即记住 `access_key`**；CLI 降为备选；`fgo登出` 清理凭据 |
| 2026-12-14 | 增加「待实测」一节：access_key 寿命 / rgusk 稳定性，以及什么结果会改变结论 |
| 2026-12-14 | access_key 定为「账号级」；新增 `capture-rg` / `probe` 两个诊断命令 |
| 2026-12-14 | 首轮观察：rguid 稳定、rgusk 每次轮换、旧值轮换后立刻仍可用 |
| 2026-12-15 | 第二轮：隔 1 天旧 rgusk 已失效 → 结论：不可作为长期凭据，仅保留 access_key |
| 2026-12-15 | 管理员续期改为「先 rgusk、失败回退 access_key」，用于实机测 rgusk 有效期 |
| 2026-12-16 | 实机：21:37 rgusk 成功；00:46、02:04 均失败(resCode 88)回退 access_key |
| 2026-12-16 | **定案：rgusk 一次性，续期改回只用 access_key**；新增 `forget-rg` |
| 2026-12-16 | **白名单 + `记住我`**：白名单里的 QQ 才记；管理员不再特殊；多人按 QQ 分开存；`fgo登出` 只删自己 |
| 2026-12-16 | 白名单可用管理员指令维护：`fgo添加白名单` / `fgo删除白名单` / `fgo白名单列表`（`remember_uids.json`）；环境变量为只读兜底 |
| 2026-12-29 | 新增账号密码网页登录（白名单）：`fgo账号密码登录`、游戏 SDK 密码 + geetest、区服、记住我、跳转 GitHub、复用同步 |
| 2026-12-30 | 生产启用 HTTPS 域名 `https://fgo.login.karlhub.cn`（nginx 仅反代 `/fgo/` 到 GsCore 8765） |

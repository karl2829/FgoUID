# 自用登录（`tools/self_login.py`）

> **只给部署者本人用，不是插件功能。** 用户侧永远只有「扫码」和「导入」，插件里没有任何
> 指令会向用户索要账号密码。本文和脚本放在一起，改协议时两处一起改。

## 1. 解决什么问题

维护期一天要扫好几次码，而且会话约 1 小时就失效。这个工具让你：

1. 用**扫码**（推荐）或**账号密码**（备选）换一次 `access_key`（约 30 天）；
2. 之后在聊天里发 `fgo刷新`，插件发现会话过期就**自动用它续期**，不用再扫码。

代价：续期 = 重新登录 = **顶掉手机上的游戏会话**。所以只在不在游戏里时刷新。

## 2. 一分钟流程

```text
tools/self_login.py scan --qq <QQ>        ← 用 B站App 扫一次码（不需要密码）
        │
        ├─ login.issue_qr() → ticket + 二维码（biligame://…）
        ├─ 轮询 status → access_key（约 30 天）
        └─ self_login.adopt()：login_game + top_login 拿到游戏 UID
           └─ 存 {qq, bili_uid, game_uid, region, access_key} 到凭据文件（600）

聊天发 fgo刷新
        └─ __init__._renew_self_session()
           ├─ self_login.renew(): access_key → member → login.php → 新会话
           └─ 失败（过期/UID 不符/区服不符）→ 退回原来的「请重新登录」提示
```

**为什么推荐扫码**：扫码走的是游戏 SDK 的二维码接口，**不经过「账号密码换 token」那一步**，
所以不会撞验证码；而服务器/数据中心出口 IP 跑 `login` 几乎必然被要求人机验证（实测：连不存在
的账号都直接返回「需要安全验证」）。扫码换到的 `access_key` 和密码登录换到的完全一样。

## 3. 快速开始

### 3.1 服务器 / 本机直接 `scan`（推荐）

```bash
cd /path/to/FGOUID
python3 tools/self_login.py check            # 自检：签名 / 接口（不需要账号）
python3 tools/self_login.py scan --qq 123456 # 终端会画出二维码
```

手机 B站App 扫码并确认（页面应显示「命运-冠位指定」），几秒后提示保存成功。

- 终端画不出二维码（Windows 控制台、字体不全）：加 `--qr-png /tmp/qr.png`，再用任意看图工具打开；
- 二维码 180 秒失效，超时就重跑一次；
- 角色在苹果区服要加 `--region ios`。

### 3.2 插件跑在 Docker 里

容器内的 `~` 重启就没了，把凭据指到持久卷：

```yaml
# docker-compose.yml
environment:
  FGOUID_SELF_LOGIN_CRED: /gsuid_core/data/FGOUID/self_credentials.json
```

然后：

```bash
docker exec -it ng-gscore bash
cd /gsuid_core/data/plugins/FGOUID
export FGOUID_SELF_LOGIN_CRED=/gsuid_core/data/FGOUID/self_credentials.json
python3 tools/self_login.py scan --qq 123456
```

也可以在自己电脑上 `scan`，再把 `~/.config/fgouid/credentials.json` 拷到上面那个路径。
两条路都不需要 `cryptography`（只有 `login` 才需要）。

### 3.3 账号密码 `login`（备选，可能撞验证码）

```bash
python3 tools/self_login.py login --account you@example.com --qq 123456
```

密码走 `getpass`，不回显、不进 shell 历史，只在内存里用一次。

**它大概率会失败**：服务器出口 IP 触发风控时，官方会要求滑块/短信验证，脚本没有浏览器、
也**不会**去绕过。遇到时用 `scan`，或换到家里的网络（手机热点也行）再试。

### 3.4 依赖

| 命令 | 需要什么 | 缺了会怎样 |
|---|---|---|
| `scan` | `qrcode`（插件容器自带） | 直接报错并给出三条安装/运行方式，不会白申请二维码 |
| `login` | `cryptography` | 提示 `pip install cryptography` |
| `check` | `cryptography`（只测加密那步） | 明确报出缺依赖 |
| `status` / `renew` / 插件运行与续期 | 无 | — |

## 4. 验证

| 命令 | 验证什么 |
|---|---|
| `check` | 签名算法、SDK 接口可达、RSA 公钥能解析（**不需要账号**） |
| `scan` | 二维码接口 + 轮询 + 换游戏会话 + 落凭据（端到端） |
| `status` | 存了多久、游戏 UID、区服（账号打码，不显示 key） |
| `renew --qq <QQ>` | 已有 `access_key` 还能不能换会话 |
| 聊天发 `fgo刷新` | 端到端：自动续期 → 全量/增量同步 |

`check` 正常输出：

```text
协议配置：/…/FGOUID/data/fgo_protocol.json
✓ 签名与接口正常（已拿到加密公钥）
✓ 加密可用（cryptography 已安装）
```

## 5. 文件与职责

| 文件 | 职责 |
|---|---|
| `tools/self_login.py` | CLI：`scan` / `login` / `check` / `status` / `renew` / `forget` |
| `core/passport.py` | 账号密码 → `access_key`（备选路径）；验证码即停 |
| `core/self_login.py` | 凭据存取（字段白名单）、`adopt()`、单账号/区服校验、`renew()` |
| `__init__.py::_renew_self_session` | `fgo刷新` 会话过期时先尝试续期 |
| `tests/test_passport.py` / `tests/test_self_login.py` | 加密回环、错误码、密码不落盘/不进日志、无指令注册 |

## 6. 凭据与权限

默认 `~/.config/fgouid/credentials.json`（可用 `FGOUID_SELF_LOGIN_CRED` 改路径），权限 **600**：

| 字段 | 说明 |
|---|---|
| `qq` | 机器人绑定用的 QQ（和 `fgo登录` 同一个） |
| `bili_uid` | B站账号 UID（`member` 的 `rkuid`） |
| `game_uid` | 游戏内 UID（单账号绑定校验用） |
| `region` | `android` / `ios` / `uo` |
| `uname` / `nickname` | 昵称（`member` 的 `username`） |
| `access_key` | 约 30 天的账号令牌 |
| `saved_at` | 保存时间（`status` 用它算天数） |

**没有密码字段。** `save()` 只写白名单里的键，调用方就算多塞一个 `password` 也写不进文件。

### 为什么不存密码

密码可复用（用户往往多站同密码），`access_key` 只作用于这个账号且会过期。
密码最多在 `login` 那一次出现在内存里，换完就丢；扫码路径根本不碰密码。

### 30 天是估计，不是实测

B站 passport 的惯例是 30 天，但本项目没实测。验证方法：保存后隔 1 天、7 天各发一次
`fgo刷新`（或 `renew`），失效那天就是真实寿命。

## 7. 安全约束（代码级）

| 约束 | 落点 | 守护测试 |
|---|---|---|
| 不注册指令、不读聊天输入 | 三个文件都没有 `sv` / `on_command` | `test_no_command_registration` |
| 密码不落盘 | 凭据白名单无 `password` | `test_save_drops_unknown_fields` |
| 密码不进日志 | `passport` 不打日志，异常不带密码 | `test_password_never_logged` |
| 单账号绑定 | `renew()` 校验 `game_uid` | `test_renew_rejects_uid_mismatch` |
| 区服绑定 | `renew()` 校验 `region` | `test_renew_rejects_region_mismatch` |
| 验证码即停 | `VerificationRequired` 只抛不重试 | `test_captcha_raises_and_does_not_retry` |
| 默认关闭 | 没凭据 / `FGOUID_SELF_LOGIN=off` 时行为不变 | `test_disabled_switch` |

## 8. 失败排查

| 现象 | 原因 | 处理 |
|---|---|---|
| `scan` 打出的是个网址 / 网页，不是二维码 | 当前 Python 没装 `qrcode`，回退成了打印链接；那个 `biligame://` 地址浏览器打开只会提示「用客户端扫码」 | 进容器跑（自带 qrcode）、`pip install qrcode`，或 `--qr-png` |
| `scan` 二维码是乱码 / 方块 | 终端字体或编码 | `--qr-png /tmp/qr.png` 存成图片再扫 |
| 用 sudo 跑，凭据找不到 | root 的 HOME 是 `/root`，插件读不到 | 别用 sudo，或用 `FGOUID_SELF_LOGIN_CRED` 指到挂载目录 |
| `scan` 180 秒超时 | 没扫 / 扫错应用 | 重跑；确认 B站App 里显示的是「命运-冠位指定」 |
| `scan` 报创建二维码失败 | 网络 / SDK 参数变了 | 先 `check`；参数变了改 `core/passport.py` |
| `login` 直接要安全验证 | 出口 IP / 设备被风控 | 改用 `scan`；或换家庭网络重试 |
| `login` 报 `缺少 cryptography` | 环境没装 | `pip install cryptography`（只有 login 需要） |
| `登录失败（code=…）` | 账号密码错 / 账号被限制 | 核对账号；换手机 App 试一次 |
| `续期失败：access_key 可能已过期…` | 超过约 30 天，或与绑定档案不一致 | 重新 `scan`；或 `fgo登出` 后重绑 |
| `fgo刷新` 说「本机的自动登录没成功」 | 过期 / UID 不符 / 区服不符 | `status` + `renew` 定位 |
| 手机游戏被踢下线 | 续期就是重新登录 | 正常现象，别边挂机边刷 |
| 容器重启后失效 | 凭据在容器 `~` 里 | 用 3.2 的持久路径 |

## 9. 协议要点（只列字段名，不含密钥）

**扫码（推荐）**：`/api/external/qrcode.login/generate/v3` → 二维码 → `status/v3` 轮询 →
`access_key`；之后 `member` → `login.php` → `ac.php`。

**账号密码（备选）**：

1. `POST /api/external/issue/cipher/v3`，`cipher_type=bili_login_rsa` → `cipher_key`（PEM 公钥）、`hash`（盐）；
2. RSA/PKCS#1 v1.5 加密 `salt + password` → base64；
3. `POST /api/external/login/v3`，`user_id`、`pwd`（密文）→ `uid`、`access_key`；
4. 两个请求都带 SDK 公共参数 + `timestamp` + `domain`，`sign = md5(按 key 排序拼接值 + sdk_key)`；
5. 错误码：`200000/200001/200005/200006/200007/86154` = 需要人机验证；`-662` = 公钥/盐失效，
   用响应里的参数重算一次；`60010` = 重新申请密文一次。

## 10. 维护提示

- **改协议**：`core/passport.py` / `core/login.py` + 本文档 + 对应测试同一提交更新。
- **改凭据字段**：`core/self_login.py` 的 `keep` 白名单 + `tests/test_self_login.py`。
- **不要把它包成指令**（`AGENTS.md` 已写死）；PR 里出现 `fgo登录 账号 密码` 这类入口应直接拒绝。
- **不要**把真实账号、密码、`access_key`、抓到的原始响应贴进 issue / 群 / 仓库 / 对话。

## 11. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-12-14 | 初版：`check/login/status/renew/forget`、凭据白名单、单账号/区服校验、自动续期接入 `fgo刷新` |
| 2026-12-14 | 实测服务器出口 IP 的 `login` 会直接要求验证 → 新增 `scan`（扫码换 access_key）并改为推荐路径 |
| 2026-12-14 | 缺 `qrcode` 时改为直接报错（不再打印误导性链接）；补 `--qr-png` 与 root/HOME 说明 |

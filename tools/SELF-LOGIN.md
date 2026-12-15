# 自用登录（管理员免扫码）

> **只对部署者（GsCore `masters` 里的 QQ）生效，不是插件功能。** 普通用户永远只有
> 「扫码」和「导入」，插件不会向任何用户索要账号密码。本文和实现放在一起，改协议时两处一起改。

## 1. 两条路

| 方式 | 做什么 | 需要什么 | 推荐度 |
|---|---|---|---|
| **管理员扫码**（默认） | 管理员发一次 `fgo登录` → `fgo确认`，插件**自动记住这次拿到的 `access_key`** | 无 | ✅ 首选 |
| **CLI 扫码/密码**（备选） | `tools/self_login.py scan` / `login`，手动换 `access_key` | `qrcode`（scan）/ `cryptography`（login） | 没有机器人环境时用 |

两条路的产物一样：一份只含 `access_key`（约 30 天）、区服、UID 的凭据文件（600）。
之后聊天里发 `fgo刷新`，插件发现会话过期就用它换新会话，**不用再扫码**。

代价：续期 = 重新登录 = **顶掉手机上的游戏会话**。所以只在不在游戏里时刷新。

## 2. 管理员扫码（最短路径）

```text
管理员私聊：fgo登录 → fgo确认 → 手机扫码
        │
        ├─ SDK status 返回 access_key
        ├─ 插件顺手 self_login.remember(): 存 {qq, bili_uid, region, access_key}
        └─ 首次同步后 self_login.set_game_uid(): 补上游戏 UID（单账号绑定用）

之后聊天里：fgo刷新
        └─ 会话过期 → self_login.renew(): access_key → member → login.php → 新会话
```

- 只有 `is_admin(ev)` 为真（GsCore `masters` 或 `FGOUID_ADMIN_UIDS`）才会记，普通用户不落任何凭据；
- 扫码那次会顺带提示「已记住这次授权（仅管理员）」；
- `fgo登出` 会连凭据一起删掉。

### 为什么不用密码

扫码走的是二维码接口，**不碰「账号密码换 token」那一步**，所以不会撞验证码；而服务器/
数据中心出口 IP 跑密码登录几乎必被要求人机验证（实测：连不存在的账号都会直接返回
「需要安全验证」）。扫码换到的 `access_key` 和密码登录换到的完全一样。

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
| 管理员扫码（`fgo登录`） | 无 | — |
| `scan` | `qrcode`（插件容器自带） | 直接报错并给出安装方式 |
| `login` | `cryptography` | 提示 `pip install cryptography` |
| `check` | `cryptography`（只测加密） | 明确报出缺依赖 |
| `status` / `renew` / 插件运行与续期 | 无 | — |

## 4. 验证

| 方式 | 验证什么 |
|---|---|
| 管理员 `fgo登录` → `fgo刷新` | 端到端：扫码 → 记住 → 自动续期 → 同步 |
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
| `__init__.py` | `fgo登录` 里给管理员 `remember()`；首次同步 `set_game_uid()`；`fgo刷新` 触发续期；`fgo登出` 清理 |
| `core/self_login.py` | 凭据存取（字段白名单）、`remember/adopt/set_game_uid/renew`、单账号/区服校验 |
| `core/passport.py` | 账号密码 → `access_key`（仅 CLI `login` 用）；验证码即停 |
| `tools/self_login.py` | CLI：`scan` / `login` / `check` / `status` / `renew` / `forget` |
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

### 30 天是估计，不是实测

`status` 里的「最近一次续期成功」就是量尺：哪天续不上了，距离那天多少天就是真实寿命。
建议头两周隔天看一眼。

## 7. 安全约束（代码级）

| 约束 | 落点 | 守护测试 |
|---|---|---|
| 仅管理员 | `is_admin(ev)` 才 `remember` | 人工核对 |
| 不注册指令 | 三个文件都没有 `sv` / `on_command` | `test_no_command_registration` |
| 密码不落盘 | 凭据白名单无 `password` | `test_save_drops_unknown_fields` |
| 密码不进日志 | `passport` 不打日志，异常不带密码 | `test_password_never_logged` |
| 单账号绑定 | `renew()` 校验 `game_uid` | `test_renew_rejects_uid_mismatch` |
| 区服绑定 | `renew()` 校验 `region` | `test_renew_rejects_region_mismatch` |
| 验证码即停 | `VerificationRequired` 只抛不重试 | `test_captcha_raises_and_does_not_retry` |
| 默认关闭 | 没凭据 / `FGOUID_SELF_LOGIN=off` 时行为不变 | `test_disabled_switch` |
| 登出清理 | `fgo登出` 调 `clear()` | 人工核对 |

## 8. 失败排查

| 现象 | 原因 | 处理 |
|---|---|---|
| 管理员扫码后没说「已记住」 | 不是 `masters` 里的 QQ | 在 GsCore 配置或 `FGOUID_ADMIN_UIDS` 里加自己 |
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

⇒ **普通用户绝不存**；管理员存可以，但要知道这是账号级凭据，不是游戏钥匙。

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

**续期顺序（2026-12-15 起，管理员实机测试用）**

- 管理员 `fgo登录` 扫码时，除 `access_key` 外会再存一份 `rguid/rgusk`；
- `fgo刷新` 续期**先试 `rguid/rgusk`**（不调 `member`，不会自己把 `rgusk` 换掉）；
  失败再回退 `access_key`（会调 `member`，并顺手把最新 `rgusk` 存回来）；
- 日志：`自用登录：续期方式=rgusk` 或 `=access_key`；失败会打 `rgusk 续期失败：…`
- `status` 的「最近续期方式」直接显示上一次走的是哪条路。

**实机观察（2026-12-15 ~ 12-16，管理员号）**

| 时间 | 续期方式 | 备注 |
|---|---|---|
| 12-15 21:37 | `rgusk` 成功 | 用的还是 18:46 存的那对（期间有 2 次 access_key 续期，说明轮换后旧值没立刻死） |
| 12-16 00:46 | `rgusk` 失败（resCode 88）→ 回退 `access_key` 成功 | 那对已存约 6 小时；回退时顺手更新了 rgusk |
| 12-16 02:04 | `rgusk` 失败（resCode 88）→ 回退 `access_key` 成功 | **用户刚登录过游戏**；回退又更新了 rgusk |

- 注意：用户在 00:48 曾以为「rgusk 用了 5 小时还能用」，其实 00:46 已经回退到 access_key 了；
  日志里 `续期方式=access_key` 才是真实路径。
- 目前只看到「隔几小时失效」，还分不清是**时间到期**还是**被游戏客户端登录轮换**（02:04 那次正好在登录游戏之后）。
- 续期每次失败都会自动存回最新 rgusk，所以**想测纯寿命：测试期间不要登录游戏**（也不跑 `probe --member`/`capture-rg`）。

**首轮观察（2026-12-14 16:57，维护者自己的号）**

- `rguid`：两次 `member` **未变** ⇒ 稳定账号 ID；
- `rgusk`：每次 `member` **都会换一把** ⇒ 会轮换；
- 刚被轮换掉的旧 `rgusk` **立刻仍能换会话** ⇒ 轮换不是"立即作废"，存在重叠窗口。

**第二轮（2026-12-15 18:47，存了 1 天的那对）**

- `probe --rg` 失败（旧值不能换会话）；期间账号经历过 3 次 `fgo刷新` 续期（18:51 / 21:38 / 01:28），
  每次续期都会调 `member` 换新 `rgusk`；
- 结论：**`rgusk` 是「每次 `member` 轮换」的短命密钥**。玩家只要登录一次游戏（客户端自己会调
  `member`），存下的旧值就会作废——所以它不适合给用户（也不适合管理员）当长期凭据。
- 长期凭据只保留 `access_key` 一条路：手机登录游戏不会作废它，只顶掉会话（`resCode 88`），
  下一次 `fgo刷新` 续期即可。
- 诊断命令 `capture-rg` / `probe` 保留供以后排查，但**不再支持「存 rgusk 长期用」这条决策**。

⇒ 所以现在的问题不是"能不能用"，而是**旧 `rgusk` 能活多久**。测法：

```text
T0       capture-rg → 存 A（16:57 那对）
T+1d     probe --rg 测 A → 记结果 → capture-rg 换 B
T+7d     probe --rg 测 B → 记结果 → capture-rg 换 C
到期那天  probe（应失败）→ probe --rg 测 C
```

中间正常发 `fgo刷新`（续期会用 access_key 调 `member`，不断轮换 `rgusk`，正好模拟真实使用）。
若到期那天 C 仍能换会话 ⇒ **rgusk 比 access_key 活得久**，这才值得讨论给用户存。

注意：

- `capture-rg` 会把 `rguid`/`rgusk` 存进同一个 600 凭据文件（只在本机），`forget` 会一起删；
- `probe --rg` 会顶掉手机上的游戏，别在打游戏时跑；
- `member` 不顶号，所以日常用 `probe` 观察就行。

### 11.4 什么数据会改变结论

| 实测结果 | 结论 |
|---|---|
| access_key ≥ 30 天 | 维持现状（管理员扫码即可，普通用户不值得存） |
| access_key 只有几天 | 再评估：是否给管理员改存 rgusk |
| rgusk 短期轮换 | 可考虑给用户存（退化成短期令牌，风险与 access_key 同级） |
| rgusk 长期 + 不可撤销 | **维持只给管理员**，不给用户 |
| 游戏侧出现撤销入口 | 重新评估 |

## 12. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-12-14 | 初版：CLI `check/login/status/renew/forget`、凭据白名单、单账号/区服校验、自动续期 |
| 2026-12-14 | 实测服务器 `login` 必撞验证 → 新增 `scan`；缺 `qrcode` 时直接报错 |
| 2026-12-14 | **改为主路径：管理员 `fgo登录` 扫码即记住 `access_key`**；CLI 降为备选；`fgo登出` 清理凭据 |
| 2026-12-14 | 增加「待实测」一节：access_key 寿命 / rgusk 稳定性，以及什么结果会改变结论 |
| 2026-12-14 | access_key 定为「账号级」；新增 `capture-rg` / `probe` 两个诊断命令 |
| 2026-12-14 | 首轮观察：rguid 稳定、rgusk 每次轮换、旧值轮换后立刻仍可用 |
| 2026-12-15 | 第二轮：隔 1 天旧 rgusk 已失效 → 结论：不可作为长期凭据，仅保留 access_key |
| 2026-12-15 | 管理员续期改为「先 rgusk、失败回退 access_key」，用于实机测 rgusk 有效期 |
| 2026-12-16 | 实机：21:37 rgusk 成功；00:46、02:04 均失败(resCode 88)回退 access_key |

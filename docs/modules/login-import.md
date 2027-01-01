---
module: login-import
title: 登录 / 导入
status: stable
updated: 2027-01-02
code: [core/login.py, core/passport.py, core/web_login.py, web/, core/import_json.py, core/import_stage.py, core/import_meta.py, core/journey.py, core/snapshot.py, core/userprofile.py, core/profile_store.py, core/usv.py, commands/login_import.py, commands/runtime.py]
tests: [tests/test_passport.py, tests/test_web_login.py, tests/test_master_avatar_fallback.py, tests/test_hist_store.py, tests/test_snapshot.py, tests/test_userprofile_archive.py, tests/test_command_merge.py, tests/test_account_region.py, tests/test_import_stage.py, tests/test_usv_raw.py]
depends: []
---

# 登录 / 导入

## 0. 30 秒摘要

- 是什么：把游戏账号数据（扫码登录或抓包导入）落成本地快照，供后续所有个人卡片使用。
- 给谁用：`fgo登录`、`fgo确认`、`fgo刷新`、`fgo导入`、`fgo导入帮助`、`fgo登出`。
- 关键文件：`core/login.py`（扫码/游戏登录/topLogin）、`core/import_json.py`（抓包解码）、
  `core/import_stage.py`（私聊抓包文件暂存 + 受限 URL 下载）、`core/import_meta.py`（导入补 sync 元数据）、`core/snapshot.py`（快照模型）、`core/userprofile.py`（原子落盘）、`core/import_json.py`（受限解码/解压）。
- **不要做**：把登录数据写进 `fgo.db`；在同步任务里阻塞事件循环；猜缺失字段。

## 1. 需求背景与目标

- 问题：FGO 没有公开个人数据 API，只能通过扫码授权或抓包拿到 `topLogin` 快照。
- 目标：
  1. 扫码/导入两条路产出同一种模型。
  2. 首次登录完整同步，之后只补新增池，刷新可中断重跑。
  3. 会话过期、平台选错、导入格式异常都有明确提示。
- 非目标：保存密码/access_key 明文给用户看；跨账号合并。

## 2. 前置知识

- 数据字段语义（`userSvt` / `userSvtCollection` / `userGacha` / `gachadrawhistory`）见
  [`../DATA-RULES.md`](../DATA-RULES.md) 第一、二节；**逐抽记录只保留约 60 天**。
- 平台：`ios` / `android` / `uo`（应用宝渠道）；同账号双区数据不同，必须选对。
- 存储：`data/FGOUID/users/<region>/<uid>.json.gz`（gzip JSON：`model` + `meta`）。  
  账号唯一键是 **区服 + UID**（`android:100` / `ios:100` / `uo:100`），安卓和苹果同 UID 不会互相覆盖；
  旧版 `users/<uid>.json.gz` 仍可读，首次用区服键读取/保存时会复制过来。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| `fgo登录` | 用户 | 生成二维码，等待扫码 |
| `fgo确认 [苹果/安卓/渠道]` | 用户 | 扫码后确认平台并开始同步 |
| `fgo导入 [苹果/安卓/渠道] <链接/JSON>` | 用户 | Reqable/Charles 抓包的 login 响应正文（国服/台服可 URL 编码 + base64 + gzip/zlib；也可带 HTTP 响应头/chunked/gzip，自动剥头解码）；区服省略按安卓 |
| `fgo导入 [苹果/安卓/渠道]`（先私聊发文件）| 用户 | 先私聊发 `.txt` / `.json` / `.php` 抓包响应文件（抓包工具按 `ac.php` 路径存成 `.php` 也认），再发本命令；文件暂存 5 分钟，命令才解析建档；群聊不支持文件 |
| `fgo导入帮助` / `fgo导入教程` / `fgo导入说明` | 用户 | 文字返回完整抓包导入步骤、区服写法、隐私提醒和常见错误（不涉及扫码/导入）|
| `fgo刷新` | 用户 | 只拉抽数变化的池子；成功后出「抽卡记录」图（不是档案卡）|
| 游戏 `topLogin` | B站 SDK / 导入包 | 从者/图鉴/礼装/御主礼装/抽卡/羁绊；`userGame.genderType`（1 男/2 女）落 `model.gender` |

## 4. 输出

| 输出 | 位置 | 说明 |
|---|---|---|
| 账号模型 | `users/<region>/<uid>.json.gz` | `model` + `meta`（含 region、bonds、monthly、sync）|
| 绑定关系 | `users/index.json` + `meta.region/uid` | QQ ↔ 区服:UID |
| 默认回复 | 消息 | 登录/导入成功默认发「全部抽卡记录」卡 |
| 归档 | `meta.prev_model` / 归档文件 | 年终总结跨年用 |

## 4.1 用户数据存哪

| 数据 | 位置 | 说明 |
|---|---|---|
| 账号汇总模型 | `data/FGOUID/users/<region>/<uid>.json.gz` → `model` | 当前年度统计/御主信息（含 `model.gender`，旧档需刷新/重登/导入补齐）|
| 旅程汇总 | 同文件 `model.journey` | 起点/持有/百级/十绊/主线/推荐从者；同步时算，旧档需刷新 |
| 原始快照数组 | 同文件 `meta.usv_raw` / `coll_raw` / `gacha_raw` | 登录时解析出的原始行 |
| 详细抽卡记录 | 同文件 `meta.sync.hist` | 累积保留，最多 730 天 / 20 万行；关“保留抽卡记录”则不存 |
| 羁绊/日常/硬币/快照 | 同文件 `meta.bonds/daily/coins/snapshots`（`snapshots` 按**游戏年度**存五星累计；跨年每年冻结一次） | 账号数据 |
| 通关排行 | 同文件 `meta.quest_clear` | 同步/导入从 `userQuest` 提取的总数 + 前 20（只存 id/次数）；旧档需 `fgo刷新` |
| 上一年模型 | 同文件 `meta.prev_model` | 年终总结跨年 |
| 订阅推送状态 | `data/FGOUID/fgouid.db` | 机器人状态，不是账号数据 |
| 公共数据 | `data/fgo.db` | 只读，不含任何用户数据 |

> 原始 `topLogin` 不整包落盘；解析成上述模型/数组后丢弃。
>
> `meta.usv_raw` 同一 `svtId` 多副本行的合并口径：`createdAt` 取最早有效值、
> `treasureDeviceLv1` 累加（总持有数）、`lv` 取最高（`core/usv.py::merge_rows`）；
> 另落 `np_max`（单只最高宝具等级，满宝=5，不是累加）与 `np_lv`（最高宝具副本的等级，
> 同宝具取等级最高），供年度从者展示。2026-12-22 / 2026-12-28 前的旧档需发一次 `fgo刷新` 重建。

## 5. 核心规则

1. **首次同步全量**：遍历所有抽过的池（几百个，1–3 分钟）；之后只补 `changed_pools`。
2. **同一 QQ 同时只允许一个登录任务**（`_LOGIN_LOCK` 冷却）；同步跑在后台任务，断线不取消。
3. **会话过期**（`SessionExpired` / `resCode 88`）→ 丢弃会话，提示重新登录。
4. **平台必须匹配**：扫码后默认自动探测；失败提示 `fgo确认 苹果` / `fgo确认 安卓` / `fgo确认 渠道`。
5. **刷新可重跑**：对比 `meta.sync.nums` 与当前抽数，只拉变化的池；中断后重跑不重复计。
6. **导入与扫码同构**：`import_json.decode_payload` 先剥离 HTTP 响应头（处理 `Transfer-Encoding: chunked`、`Content-Encoding: gzip/zlib`），再层层解 base64/gzip/zlib，最终交给同一套 `snapshot` 逻辑；裸 JSON/base64 仍兼容。
7. **账号键 = 区服:UID**：安卓/苹果同 UID 分开存档；`fgo导入` 可用 `苹果/安卓/渠道` 指定，省略按安卓。
8. **文件导入必须二次指令**：收到私聊 `.txt/.json` 只暂存（按发送者、5 分钟 TTL、只保留最新一份），
   回复提示后**不解析、不建档**；用户再发 `fgo导入 [区服]` 才读取文件；群聊文件不暂存、不响应。
   读取后仍校验 `topLogin`（需有 `userGame`），`gacha_draw_history` 等响应拒绝并提示，不覆盖已有档案。
   文件读取上限 64MB（`FGOUID_IMPORT_FILE_MAX_MB`），QQ 下载链接过期时提示重发文件。
9. **导入后默认发全部记录卡**：与扫码登录一致，保存后取 `userprofile_load(account, "all") or model` 出「全部抽卡记录」卡片；图片关闭时发 `all` 文字摘要；不再发年度记录卡。
9.1 **导入也要算旅程和 sync**：`fgo导入` 保存前用 `import_meta.sync_meta(rep)` 写入 `meta["sync"]` 骨架（`nums`、`gacha_raw`、空 `hist`/`hist_gaps` 等），并用 `journey.build(rep, model, meta)` 写入 `model["journey"]`；
   否则导入用户查 `fgo旅程记录` 会提示旧版快照、持有/百级/主线等空缺，`fgo全部抽卡记录` 的 TOP 卡池也可能缺失。`topLogin` 不包含逐抽 `gachadrawhistory`：`fgo抽卡记录` 的逐抽内容仍要等扫码登录或 `fgo刷新` 补；`fgo抽卡明细` 可先显示导入的池抽数（新导入读 `meta.sync.nums`，旧档回退 `model.year_pool_draws`），全部标「未统计·无逐抽记录」，核实抽数=0、已统计卡池数=0。
10. **导入帮助内置**：`fgo导入帮助` / `fgo导入教程` / `fgo导入说明` 走 `fgo_import` 的参数分支（`ev.text` 为帮助/教程/说明），返回 `IMPORT_HELP_TEXT` 步骤：找准 `ac.php` 的 `_key=toplogin` 响应 → 私聊发文件 → 再发 `fgo导入`，并说明群聊不支持、隐私提醒和失败原因。
11. **数据不猜**：快照缺字段就留空，卡片显示「未知」；不根据名字反推 ID。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 扫码 | `core/login.py` | 二维码生成、轮询、B站 SDK、access_key、游戏登录 |
| 指令 | `commands/login_import.py::fgo_login/fgo_login_confirm/fgo_refresh/fgo_import/fgo_logout` + `IMPORT_HELP_TEXT` | 入口、锁、后台任务、导入帮助步骤 |
| 抓包解码 | `core/import_json.py::decode_payload/to_replaced/parse` | 剥离 HTTP 响应头（chunked/gzip）、多层 base64/gzip/zlib 解码，输出统一结构 |
| 文件暂存 | `core/import_stage.py::stage_file/take_file/load_bytes` | 私聊文件 URL/base64 暂存、TTL、大小限制 |
| 导入补元数据 | `core/import_meta.py::sync_meta` | 从 `userGacha` 生成 `meta.sync` 最小骨架（`nums`/`gacha_raw`，无逐抽 `hist`）；`fgo_import` 同时写 `model["journey"]` |
| 文件接收 | `commands/login_import.py::fgo_import_file`（`sv.on_file("txt"/"json")`）| 仅私聊、只暂存并提示，不自动建档 |
| URL 导入安全 | `core/import_stage.py::_validate_public_url/load_bytes`、`commands/login_import.py::fgo_import` | 仅公开 http(s)，拒绝 loopback/私网/链路本地，校验重定向，线程内下载并限制 64MB；不再在事件循环内同步 `urlopen` |
| 解码上限 | `core/import_json.py::_decompress_gzip/_decompress_zlib`、`MAX_DECODED_BYTES` | gzip/zlib 流式限制输出，默认 64MB（`FGOUID_IMPORT_MAX_DECODED_MB`），防解压炸弹 |
| 快照 | `core/snapshot.py` | `topLogin` → 模型（从者/图鉴/礼装/抽卡/羁绊）|
| 落盘 | `core/userprofile.py::save/load/load_meta/update_meta` + `core/atomic.py::write_bytes` | gzip JSON；`prev_model` 归档；临时文件 + fsync + `os.replace` 原子写（0600） |
| 绑定 | `core/userprofile.py` + `core/profile_store.py` + `commands/runtime.py` | QQ ↔ 区服:UID；登出解绑 |
| 账号密码网页登录 | `core/passport.py`（SDK 登录 + geetest 挑战/重试）、`core/web_login.py`（一次性 token/提交/页面）、`web/{login,captcha,expired}.html`、`commands/login_import.py::fgo_password_login` + 路由 `/fgo/i/{token}` `/fgo/captcha-frame` `/fgo/api/login` | 白名单专用；见 §9.2 |

**导入资源边界**：URL 文件和 QQ 文件最终都走 `import_stage.load_bytes` 的大小上限（默认 64MB，`FGOUID_IMPORT_FILE_MAX_MB`）；解压/解码后的输出上限默认 64MB（`FGOUID_IMPORT_MAX_DECODED_MB`），超限直接拒绝并提示。

数据流：

```text
扫码/抓包 → access_key/topLogin → snapshot 模型
          → userprofile.save(uid, model, meta)
          → 卡片按需 load(uid)
```

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 登录锁 | 内置 | 同 QQ 并发登录 |
| 代理 | cron/环境变量 | 拉取游戏接口 |
| 平台 | 自动探测 | `fgo确认 苹果/安卓/渠道` 覆盖 |
| 会话有效期 | 游戏侧 | 过期需重登 |
| `FGOUID_IMPORT_FILE_TTL` | 300 秒 | 私聊文件暂存有效期（最少 30 秒） |
| `FGOUID_IMPORT_FILE_MAX_MB` | 64 MB | 私聊文件下载/读取大小上限 |
| `FGOUID_LOGIN_URL` | GsCore `HOST:PORT` | 账号密码登录页基址（支持 `https://`；生产为 `https://fgo.login.karlhub.cn`） |
| `FGOUID_LOGIN_REDIRECT` | `https://github.com/karl2829/FgoUID` | 网页登录成功后的跳转地址 |

## 8. 验证

- 测试：`tests/test_snapshot.py`、`tests/test_userprofile_archive.py`、`tests/test_command_merge.py`、`tests/test_import_stage.py`
- 手工：
  - `fgo登录` → 扫码 → `fgo确认` → 收到「全部抽卡记录」
  - `fgo刷新` → 只补新池；重复跑不重复
  - `fgo导入帮助` / `fgo导入教程` → 返回完整步骤，不发卡
  - `fgo导入`（Reqable 响应）→ 与扫码同结构，默认发「全部抽卡记录」卡；导入档案应同时有 `model.journey` 与 `meta.sync.nums/gacha_raw`
  - 私聊发 `topLogin` 响应 `.txt` → 收到暂存提示 → `fgo导入` → 与扫码同结构并发送全部抽卡记录卡；发 `gacha_draw_history` 文件则提示不是 topLogin
  - `fgo登出` → 解绑并删除本地数据
  - 白名单 QQ 私聊 `fgo账号密码登录` → 收到一次性链接；页面输入账号密码/选区服/验证码 → 成功后跳转 GitHub，后台走登录同步
  - 非白名单 QQ 发 `fgo账号密码登录` → 提示仅白名单可用的；白名单外提交链接 → 拒绝

## 9. 已知限制与坑

- 逐抽记录只有 60 天，过期补不回来；年度统计靠 `totalGetNum` + 快照。跨年时按 [`YEARLY-ROLLOVER.md`](../YEARLY-ROLLOVER.md) 跑 `tools/annual_snapshot.py` 冻结上一年的 `snapshots`/`year_agg`/`prev_model`。
- 同账号 iOS/安卓数据不同，平台选错会得到另一套数据；现在按「区服:UID」分开存，不会互相覆盖。
- 旧版裸 UID 没有区服信息：第一次用区服键登录/刷新时按本次区服归属并复制旧档；如果同一 UID
  在安卓/苹果都有号，另一个区服要单独登录/导入一次才会生成自己的档案。
- 登录同步耗时较长，重启容器会打断；部署前先看同步日志。
- 导入包可能是 URL 编码 + 多层 base64（最多 5 层）+ gzip/zlib 混合，解码失败先看原始响应是不是登录接口；带 HTTP 响应头的整段导出（如 `HTTP/1.1 200 OK` + gzip/chunked）现已支持自动剥头；也可以用 Chaldea decoder（URL decode -> base64 decode）手工验证，手工解出的 JSON 能导入即说明机器人也应支持该原始文件。
- 文件导入只支持私聊 `.txt` / `.json` / `.php`；群聊不支持（防误触发/误覆盖）。QQ 文件下载链接会过期，过期需重发文件；暂存只保留 5 分钟内最后一份。
- `topLogin` 响应不包含逐抽 `gachadrawhistory`：导入能完整得到图鉴/持有/抽数/主线/冠位/羁绊/旅程等快照字段，但 `fgo抽卡记录` / `fgo时间轴` 的逐抽明细仍需扫码登录或 `fgo刷新` 后由游戏接口补齐；`fgo抽卡明细` 可展示导入的池抽数，但全部未统计（无逐抽记录，核实抽数/已统计=0）。
- `fgo引用` 不是现有功能：GsCore 事件只带被引用消息 id，不传被引用文件内容；需要引用文件时应改用“先发文件，再发 fgo导入”。
- `userSvt.createdAt` 是单只副本时间，不是首次获得（详见 DATA-RULES）。

## 9.1 自用登录（脚本触发，无指令）

**定位**：给**白名单里的熟人**（含部署者自己）省掉反复扫码的工具，不是面向公开用户的功能。
实现细节、排查表和协议要点见 [`tools/SELF-LOGIN.md`](../../tools/SELF-LOGIN.md)。
用户侧永远只有「扫码」和「导入」两条路，**没有任何地方会向用户索要账号密码**。

| 层 | 文件 | 作用 |
|---|---|---|
| **记住入口** | `commands/login_import.py::fgo_login_confirm` | 白名单里的 QQ 在 `fgo确认` 后带「记住我」时 `remember()` 记住 `access_key`；其他用户不落任何凭据 |
| **白名单维护** | `commands/login_import.py::fgo_allow_add` / `fgo_allow_remove` / `fgo_allow_list` | 仅管理员（`masters`）：`fgo添加白名单 <QQ>` / `fgo删除白名单 <QQ>` / `fgo白名单列表`；存数据目录 `remember_uids.json`，与环境变量 `FGOUID_WHITELIST_UIDS` 合并（旧名 `FGOUID_REMEMBER_UIDS` 兼容） |
| 换 token | `core/passport.py` | 账号密码 → `access_key`（CLI 备选，RSA 加密上送，密码只在内存） |
| 存续期 | `core/self_login.py` | 只存 `access_key` + 区服 + UID（600，仓库外）；按 QQ 分开存；`renew()` 免扫码换会话 |
| 命令 | `tools/self_login.py` | `scan`（推荐）/ `login`（备选）/ `check` / `status` / `renew` / `forget` / `forget-rg` |
| 插件接入 | `commands/runtime.py::_renew_self_session` | `fgo刷新` 发现会话过期时先尝试续期，失败才退回「请重新登录」 |

**规则（硬）**

1. **白名单 + 记住我**：只有白名单里的 QQ 且 `fgo确认` 文字含「记住我」才会记住凭据（管理员也走白名单）；`fgo登出` 只删自己那条。白名单 = 管理员指令维护的 `remember_uids.json` + 环境变量 `FGOUID_WHITELIST_UIDS`（只读）。
2. **不注册指令**：`self_login` / `passport` 不出现在任何 `@sv.on_command` / `on_fullmatch` 里，
   `tests/test_self_login.py::test_no_command_registration` 守着。
3. **密码不落盘、不进日志**：只走 `getpass`；`save()` 有字段白名单，多塞的键写不进文件。
4. **单账号绑定**：凭据里的 `game_uid` 必须与当前绑定档案一致，否则 `renew()` 直接返回 `None`。
5. **不绕验证**：官方返回安全验证 / 风控时抛 `VerificationRequired`，脚本失败退出，不重试。
6. **默认关闭**：没有凭据文件、或 `FGOUID_SELF_LOGIN=off` 时，行为与改动前逐字一致。
7. **多人隔离**：凭据文件 v2 按 QQ 分开存（兼容旧单条记录）；`renew(qq)` 只读该 QQ 的记录。

**用法**

```bash
# 白名单维护（仅管理员，聊天里发）：
#   fgo添加白名单 <QQ>（别名 fgo加白）/ fgo删除白名单 <QQ>（别名 fgo解白）/ fgo白名单列表

# 推荐：白名单里的人在机器人里 fgo登录 → fgo确认 记住我 → 扫码，会记住 access_key
# 下面是命令行备选（没有机器人环境时）：

python tools/self_login.py scan --qq <QQ>      # 扫码换 access_key，不撞验证码
python tools/self_login.py login --account you@example.com --qq <QQ>   # 备选
python tools/self_login.py check
python tools/self_login.py status
python tools/self_login.py renew --qq <QQ>     # 排查用
python tools/self_login.py forget --qq <QQ>     # 只删这个人的凭据（不传 --qq 清空全部）
```

扫码和密码最后换到的是同一个 `access_key`，区别只是「怎么拿」：
扫码走二维码接口（不会遇到验证码），密码走 `login/v3`（服务器 IP 容易被要求人机验证）。

凭据默认在 `~/.config/fgouid/credentials.json`，可用 `FGOUID_SELF_LOGIN_CRED` 改路径。
`access_key` 约 30 天过期（未实测），过期后重跑 `login`。

**已知限制**

- 账号密码登录容易被风控：服务器/数据中心出口 IP 实测会直接要求人机验证（无浏览器无法完成）。
  **优先用 `scan`**（扫码换 access_key）；换到的凭据一样能续期，且不碰登录接口。
- 续期 = 重新登录 = **顶掉手机上的游戏会话**；只在不在游戏里时刷新。
- 依赖 `cryptography`（只在跑 `login` 时需要）；缺依赖时报错提示，不影响插件运行。

## 9.2 账号密码网页登录（白名单，走游戏 SDK）

**定位**：白名单 QQ 的「游戏账号密码登录」网页入口——等价于游戏客户端里的账号密码登录（biligame SDK），
不经过 B站 网页登录。密码只走页面表单，**绝不在聊天里收集**。决策记录见
[ADR 0020](../adr/0020-whitelist-web-password-login.md)。

**流程**

1. 白名单 QQ 私聊 `fgo账号密码登录`（`commands/login_import.py::fgo_password_login`）→ 生成一次性 token（10 分钟有效、绑定 QQ、仅内存）→ 回复 `{页面基址}/fgo/i/{token}`；
2. 页面填账号/密码、选区服、勾选「记住我」→ `POST /fgo/api/login`；
3. 服务端走 `core/passport.py`：`issue/cipher/v3` → RSA(salt+密码) → `login/v3`；
   - 返回验证码 code（`200000/200001/200005/200006/200007`）时调用 `start_captcha`：
     `200006` 走 `/api/external/start_captcha/v3`（`captcha_category=acctAntiFraud`，`captcha_type=geetest`），
     其余走 `/api/client/start_captcha`（`version=1`，`captcha_type="1"`，`gs="1"`）；
   - 页面用 geetest（`static.geetest.com/static/js/gt.0.5.0.js`，sandbox iframe）拿 `challenge/validate/seccode`，
     再提交一次；服务端带 `captcha_type/ctoken/gt_user_id(仅 type=1)/challenge/validate/seccode` 重试 `login/v3`；
   - 只允许一次在线验证；仍要求验证 / `86154` / 短信等 → 直接失败，不重试；
4. 成功后 `probe_region`（按所选区服优先）→ `_save_session` → 若勾选「记住我」且 QQ 在白名单 → `self_login.remember()`；
   否则只保留约 1 小时会话；勾选但不在白名单（如刚被移出）不保存，页面提示；
5. 后台复用登录同步（`_login_sync_job`）；成功页短暂提示后跳转 GitHub 项目页（默认 `https://github.com/karl2829/FgoUID`，
   `FGOUID_LOGIN_REDIRECT` 可覆盖）。同步完成/失败照旧通过机器人发给该 QQ。

**路由**（挂在 GsCore FastAPI app 上，同 `XutheringWavesUID` 的 `/waves/i/{token}` 做法）：
`GET /fgo/i/{token}`（页面）、`GET /fgo/captcha-frame`（geetest sandbox 框架）、`POST /fgo/api/login`（提交）。
生产通过本机 nginx 域名 `https://fgo.login.karlhub.cn` 只反代 `/fgo/` 到 GsCore 8765（其它路径 404，
HTTP 301 到 HTTPS，证书 Let's Encrypt 自动续期）。

**配置**

| 配置 | 默认 | 说明 |
|---|---|---|
| `FGOUID_LOGIN_URL` | GsCore `HOST:PORT` 拼 `http://…` | 页面基址，支持 `https://`；建议线上显式配置 |
| `FGOUID_LOGIN_REDIRECT` | `https://github.com/karl2829/FgoUID` | 登录成功后的跳转地址 |

**安全约束**

- 密码只存在单次请求内存里，不写盘、不进日志、不进 `data/`、不进异常信息；输入框 `autocomplete=off`；
- token 一次性、10 分钟 TTL、绑定 QQ；指令只在私聊发链接，避免 token 泄露到群里；
- 页面响应 `Cache-Control: no-store`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`；
- geetest 脚本跑在 sandbox iframe（`allow-scripts`，不同源），父页面只通过 `postMessage` 收验证结果；
- 同一 token 最多 5 次提交；验证码只做一次；不做自动重试；
- 使用范围 = 白名单（`self_login.remember_allowed`）；管理员不特殊。

**限制**：token 只存内存，重启 / 多 worker 下链接失效；只支持账号密码 + geetest；短信等二次验证不支持；
必须配置可外部访问的地址（HTTPS 推荐）。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-30 | 年终窗口内同步时，新用户或缺少上一年 `prev_model` 的账号用本次完整 topLogin 补建并归档上一游戏年度模型；旧模型早于窗口年度时不覆盖 `userprofile.save` 的归档 | 本次 |
| 2026-12-28 | 共享 `_extra_meta` 的 `meta.usv_raw` 新增 `np_max`/`np_lv`（由 `core/usv.py::merge_rows` 生成，年度从者展示用）；登录/导入流程未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 接入运行时 DB 自动更新（bootstrap/数据目录）与本模块共享的 `core/db.py` DB 路径选择，本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 新增预热自动补齐/查询后立绘预取，本模块行为未变 | 本次 |
| 2026-12-25 | 共享 `_extra_meta` 新增 `meta.quest_clear`（`userQuest` 前 20，供 `fgo我的通关` 使用）；同步/导入共用提取，本模块登录/导入流程未变 | 本次 |
| 2026-12-25 | 逐抽抓取：`filter_hist_rows` 先按行内 `gachaId`、再按卡池开放窗口（`gacha_names.started_at..ended_at`，缺失用 `userGacha` 兜底）过滤；修复轮换池整系列行混入导致的抽卡明细假缺口，旧脏池由刷新重拉替换 | 本次 |
| 2026-12-24 | 登录/刷新/导入把 `userGame.genderType`（1 男/2 女）归一化写入 `model.gender`；旧档缺该字段需刷新/重登/导入，卡面在缺性别时默认男主头像 | 本次 |
| 2026-12-23 | 共享 `commands/runtime.py`/卡池数据读取更新（特殊池可获得名单字段），本模块行为未变 | 本次 |
| 2026-12-08 | 建立模块文档（P1）| 本次 |
| 2026-12-09 | 随活动/卡池官网公告重构核对（规则未变）| 本次 |
| 2026-12-09 | 同步时生成 `model.journey`，供 `fgo旅程记录` 使用 | 本次 |
| 2026-12-10 | `__init__.py` 接入从者资料细分卡入口，未改登录/同步流程 | 75ce317 |
| 2026-12-11 | 个人数据新增我的从者/我的百级从者，登录/快照入口未变 | 本次 |
| 2026-12-12 | 逐抽抓取：成功/明确跳过的池才推进 `hist_seen`，失败下次重试；老池按记录窗口过滤 | 本次 |
| 2026-12-13 | 抽卡排行读取 GsCore `coreuser` 群用户表（插件不新增群成员存储） | 本次 |
| 2026-12-14 | 登录提示语改为白话；账号唯一键改「区服:UID」 | 562038c / ba157af |
| 2026-12-14 | 新增自用登录（`passport` / `self_login` / CLI）：脚本触发、无指令、密码不落盘 | 本次 |
| 2026-12-15 | 路由新增 `fgo立绘` 等入口（`__init__.py`），账号登录/导入逻辑未变 | 本次 |
| 2026-12-16 | 路由新增特性/特攻新指令、移除旧指令入口并接入职阶筛选/100 位上限（`__init__.py`），账号登录/同步逻辑未变 | 本次 |
| 2026-12-18 | `fgo抽卡明细` 支持导入档：新导入用 `meta.sync.nums`，旧档回退 `model.year_pool_draws` / `year_pools`；核实抽数=0、已统计=0，原因「未统计·无逐抽记录」 | 本次 |
| 2026-12-18 | 帮助卡登录/导入组调整顺序：抓包导入（`fgo导入 / fgo导入帮助`）在前，扫码登录（`fgo登录 → fgo确认`）在后；`HELP_TEXT` 同步 | 本次 |
| 2026-12-19 | 共享 `__init__.py` 新增素材掉落命令，账号登录/导入逻辑未变 | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/login_import.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | 链接导入只允许公开 http(s) 主机并校验重定向/大小，URL 下载移入线程；抓包解码增加解压上限；用户档案/索引/会话改为原子落盘；管理员判定统一走 GsCore `masters`；记住登录白名单环境变量改名为 `FGOUID_WHITELIST_UIDS`（旧名 `FGOUID_REMEMBER_UIDS` 兼容），不授予管理员权限 | 本次 |
| 2026-12-22 | `meta.usv_raw` 合并改走 `core/usv.py::merge_rows`：同一 `svtId` 多副本 `lv` 取最高（原按行序覆盖会丢弃高等级副本），最早 `createdAt` 与宝具累加保持不变；旧档需 `fgo刷新` 重建 | 本次 |
| 2026-12-29 | 修复扫码登录后同步结束消息/卡片不发：`_login_sync_job` 内部 `_send` 误递归调用自己，改为 `await bot.send(payload)`；同步本身此前已落盘，只是结束提示与默认卡被吞 | 本次 |
| 2026-12-29 | 同步写档保留旧年度快照：`snapshot.carry_forward(old, new)` 合并 `snapshots`/`snapshots_at` 并保留 `year_agg`/`prev_saved_at`，避免跨年首次同步冲掉上一年数据；已修复线上 7 个账号 | 本次 |
| 2026-12-29 | 年度快照口径接入 `core/game_year.py`（`snapshots` 按游戏年度）；新增 `tools/annual_snapshot.py` 跨年冻结现有用户数据；流程见 `YEARLY-ROLLOVER.md` | 本次 |
| 2026-12-29 | 新增「账号密码网页登录」（白名单、游戏 SDK 账号密码 + geetest、区服选择、记住我、跳转 GitHub、复用同步） | 本次 |
| 2026-12-30 | 生产启用 HTTPS 域名 `https://fgo.login.karlhub.cn`（nginx 只反代 `/fgo/` 到 GsCore 8765，HTTP→HTTPS）；代码未变 | 本次 |
| 2026-12-30 | 修复登录页 geetest iframe 高度 330→450（320x410 的提示/确认按钮被裁掉），移动端加宽验证码容器 | 本次 |
| 2026-12-30 | 调整 `fgo账号密码登录` 回复文案（绑定 QQ 仅限本人 / 仅本次登录访问游戏服务器 / 推荐 fgo导入） | 本次 |
| 2026-12-30 | `fgo账号密码登录` 首行补回「10分钟内有效」，仍注明绑定 QQ 仅限本人 | 本次 |
| 2026-12-31 | 共享 `commands/runtime.py` 支持读取上一年度年卡；本模块行为未变 | 本次 |
| 2026-12-31 | 首次扫码/密码登录及导入建档保存后触发年度历史重建后台任务；不改登录同步流程 | 本次 |
| 2027-01-02 | 共享文件仅同步字段语义注释（首次遭遇≠获得时间，runtime/account_card/year_rebuild），本模块业务行为未变 | 本次 |

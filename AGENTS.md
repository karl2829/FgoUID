# AGENTS.md —— 给 AI 助手 / 新维护者的项目地图

FGOUID 是 **GsCore（早柚核心）** 的 FGO 国服查询插件：**只做指令，不接 AI 对话**。
所有输出都是「一条指令 → 一张图」。

先读这一页，再进具体目录看那个目录的 `README.md`，不需要通读代码。

## 文档驱动开发（新会话先读）

0. [`docs/DEV-WORKFLOW.md`](docs/DEV-WORKFLOW.md)——**强制执行**的开发/修复/数据/发布流程（worktree 短分支、门禁、合并、部署、跨仓库顺序、AI 约束）。
1. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)——全局目标、架构、核心规则、开发流程。
2. [`docs/GLOSSARY.md`](docs/GLOSSARY.md)——游戏术语与项目术语（灵基、图鉴编号、礼装、数据进度…）。
3. [`docs/modules/README.md`](docs/modules/README.md)——模块索引；**改哪个模块，先读
   `docs/modules/<模块>.md`，改完在同一提交更新它**。

> 如果需要发布、备份或回滚，再读 [`docs/RELEASE.md`](docs/RELEASE.md)。
> **后续 AI 会话必须按 `docs/DEV-WORKFLOW.md` 执行**（见下一节硬约束）。

**硬规则：代码/规则变了，对应模块文档必须同提交更新**（`updated` + 变更记录）。文档与代码不一致视为 bug。
重要设计取舍写 [`docs/adr/`](docs/adr/README.md)，不要只在聊天里定。

**模块归属以 [`docs/modules/README.md`](docs/modules/README.md) 的「模块 ↔ 功能 ↔ 数据来源」表为准**：
只有**个人数据**、**抽卡记录**、**数据汇总** 3 个模块读登录快照；
`fgo羁绊户口` / `fgo待强化` 是公共 wiki，`fgo阵容` 是 Chaldea。不要按“看起来像个人数据”归类。

旧文档仍可查：`FEATURES.md`（指令总表，逐步拆进模块）、`DATA-SOURCES.md`（数据来源）、
`DATA-RULES.md`（账号口径）、`WIKI-FIRST.md`（数据收口路线）、`HANDOFF.md`（近况与待办）。

## 开发流程硬约束（必须执行）

完整步骤、命令和模板见 [`docs/DEV-WORKFLOW.md`](docs/DEV-WORKFLOW.md)。以下为不可跳过的底线：

- **主检出目录保持默认分支**：`~/fgo/FGOUID` 留 `master`、`~/fgo-wiki` 留 `main`；20:00 的 fgo-wiki `scripts/daily_sync.py` 负责同步并把数据提交推送到 `main`，20:30 的 FGOUID `tools/daily_sync.py` 只消费已发布 `main` 构建 DB（Release 产物 + 更新服务器运行时 DB，**不再提交 FGOUID `master`**）；FGOUID 主检出仍需干净 `master` 以构建/测试并发布数据。功能/bug 在 `git worktree` 短分支开发，不能长期占用主检出。
- **功能/bug 必须走短分支**；纯文档/注释小改可改默认分支，但同样跑门禁。合并前必须 rebase 最新默认分支并重跑测试。
- **文档先行、模块文档同提交**：先定需求/规则，再写代码；实现提交必须同时更新目标模块文档 `updated` 与变更记录；数据口径先改 `DATA-RULES.md` / wiki 契约。
- **数据提交独立**：`data:` 只放生成数据；禁止手改 `data/fgo.db`；FGOUID 的 `data/fgo.db` 是冻结 bootstrap，每日版本走 GitHub Release + 运行时 DB，不提交 master；跨仓库顺序为 wiki 文档/契约 → wiki 代码+测试 → wiki 数据提交 → FGOUID 文档 → FGOUID 代码+测试 → DB 产物发布。
- **合并前门禁必须全绿**：`FGO_WIKI=~/fgo-wiki bash tools/test.sh -q`、`python3 tools/check_docs.py --strict`、`python3 tools/check_sensitive.py`、`git diff --check`；wiki 侧跑 `gen_material_drops.py --check`、`gen_servant_materials.py --check`、`fetch_official_announcements.py --check` + `test_material_drops`/`test_generate_resources`/`test_gacha_ids`/`test_servant_materials`/`test_official_announcements`/`test_daily_sync` 六个 unittest 套件 + `check_sensitive.py`。pre-commit 钩子 `git config core.hooksPath .githooks`。
- **推送**：FGOUID 合并到 `master` 后推 `origin` 和 `server`；fgo-wiki 推 `origin main`。部署（`tools/deploy.sh --dry-run` → `tools/deploy.sh`，文档/纯工具可 `--no-restart`）须遵守重启纪律和任务授权；不跳过同步等待。
- **禁止**：不把敏感信息/真实用户快照写进仓库；不 force push 默认分支；不擅自重写历史、打 tag、做生产回滚或删除生产数据；不绕过 pre-commit/CI；不在每日同步窗口（20:00 wiki / 20:30 FGOUID）把主检出切到功能分支。
- **AI 回复要求**：说明改动文件、执行的门禁结果、是否已推送/部署、遗留风险；遇到阻塞先报告。

## 一分钟上手

```bash
bash tools/test.sh                     # 跑全部测试，含 pyflakes 检查
python tools/sync_all.py --check       # 看本地数据与 wiki 的条数差异（只读）
python tools/sync_ascension.py         # 按灵基补从者阵营/副属性（新从者上线后跑）
python tools/make_pool_short.py        # 新卡池补短名
```

**指令代码结构**：根 `__init__.py` 只做装配；`commands/` **严格按 `docs/modules` 的模块归属**拆分（`wiki_data/alias/bond_bonus/gacha_event/material_drop/chaldea/login_import/gacha_history/profile/fun/summary/settings/ops/search_routing`），
共享 helper/状态/`sv` 初始化与 `_HANDLER_ORDER` 延迟注册在 `commands/runtime.py`。新增指令先登记模块文档，再放进对应模块文件，并把 handler 名加入 `_HANDLER_ORDER`。
**部署 / 重启 / 排查请按 [`docs/MAINTENANCE.md`](docs/MAINTENANCE.md) 操作**——
里面有重启纪律（有同步在跑要等）、缓存清理、人工维护文件清单。
**新从者上线**（含 API 监控、中文试译、通用数值解析、`daily_sync`、验证清单）见 [`docs/NEW-SERVANT-FLOW.md`](docs/NEW-SERVANT-FLOW.md)。
**跨年（一年一次）**（新年池年度边界、旧年度用户快照、overrides/验证清单）见 [`docs/YEARLY-ROLLOVER.md`](docs/YEARLY-ROLLOVER.md)。
**改卡片视觉/主题层**先读 [`docs/CARD-STYLE.md`](docs/CARD-STYLE.md)、[`docs/RENDERING.md`](docs/RENDERING.md) §5.2 与 [`docs/CARD-OPTIMIZATION.md`](docs/CARD-OPTIMIZATION.md)（沿革、AI 评分/费用、后续项与新增卡检查清单）。

## 目录职责

| 目录 | 放什么 | 说明文件 |
|---|---|---|
| `__init__.py` | 装配入口：import `commands/` 各模块并在最后 flush 延迟注册（不要在这里写业务）| — |
| `commands/` | 与 `docs/modules` 一一对应的模块文件 + `runtime.py`（共享 helper/状态/`sv` 初始化/`_HANDLER_ORDER`）| `docs/modules/<module>.md` |
| `core/` | 业务逻辑：每张卡的模型与渲染、数据库读写、数据同步 | `core/README.md` |
| `card/` | 从者详情卡的渲染工具包与素材 | `card/README.md` |
| `templates/` | 卡片 HTML/CSS 模板（只放样式，数据由 Python 填）| `templates/README.md` |
| `assets/` | 随包小图标与字体 | `assets/README.md` |
| `data/` | `fgo.db` 索引 + 运行时用户目录 | `data/README.md` |
| `overrides/` | 人工修正表（别名、UP 名单、年度记录）| `overrides/README.md` |
| `tools/` | 运维/开发脚本，不参与运行时 | `tools/README.md` |
| `tests/` | pytest 用例 | `tests/README.md` |
| `docs/` | 手册、待办、视觉规范 | `docs/README.md` |

## 文件放置规则

| 要加什么 | 放哪里 |
|---|---|
| 新卡片 | `core/<名>_card.py` + `templates/<名>_card.html` + `tests/test_<名>_card.py` |
| 新指令 | 按 `docs/modules` 归属放到 `commands/<module>.py`（连字符改下划线），并把 handler 名按原顺序加入 `commands/runtime.py::_HANDLER_ORDER`；根入口最后统一 flush；`core/` 不依赖 GsCore |
| 注册命令 | **不要写 `fgo` 前缀**：`Plugins(force_prefix=["fgo"])` 会自动加，写 `@sv.on_command("图鉴")` 即可 |
| 新数据表 / 同步脚本 | `tools/sync_<名>.py`，并登记到 `tools/sync_all.py` 的 `STEPS` |
| 人工修正数据 | `overrides/*.json`，**不要**改 `data/fgo.db` 里的行 |
| 静态小图标 | `assets/`（从者卡专用的放 `card/assets/`）|

## GsCore 规范要点

- 前缀：`Plugins(name="FGOUID", force_prefix=["fgo"], allow_empty_prefix=False)`，注册时**不加前缀**
- 定时任务：用 `gsuid_core.aps.scheduler.add_job(...)`，别手写 `while True + sleep`
- 资源目录：一律 `gsuid_core.data_store.get_res_path("FGOUID")`（core/store.py）
- ⚠️ 改 `Plugins` 默认值对**已安装用户无效**：值在首次启动写进
  `<gsuid_core>/data/plugins_configs/FGOUID.json`，老用户要手动改或删该文件重新生成

## 数据规则（重要）

**动数据逻辑前先读 [`docs/DATA-RULES.md`](docs/DATA-RULES.md)**，里面是实测过的结论（术语先看 [`docs/GLOSSARY.md`](docs/GLOSSARY.md)：**灵基 1/2/3 = 战斗形象，只有三套，不是突破次数**）：

- `userSvt.createdAt` 是「这一只副本」的时间；满宝后多出的副本是独立一行 → 首次获取取 `min`
- `userSvtCollection.createdAt` 是**首次遭遇 / 图鉴点亮时间**，不是玩家获得时间；首次获得只能用 `userSvt`
- `userGacha` = `gachaId + num + createdAt/updatedAt/freeDrawAt`；没有显式起止时间/类型，
  `createdAt` ≈ 卡池开放日，可用于未收录池的窗口判断/时间兜底
- 总抽数要排除 `gacha_type='friendPoint'`（不能按池名判断）
- 抽卡记录的出货率 =（核实五星 − 福袋五星）/（核实抽数 − 福袋抽数）
- 年度窗口以「新年卡池开池时间」为界，不是 1 月 1 日

## 部署纪律（重要）

测试期间有多个真实用户在使用，**重启容器会打断正在进行的登录同步**
（首次同步要跑几分钟，任务被中断后用户会以为「登录失败」）。

- **没有同步在跑时可以直接重启**（维护者已授权）；有同步在跑就等它完成再重启
- 判断命令（部署前必看）：
  ```bash
  docker logs ng-gscore --since 5m 2>&1 | grep -E "同步进度|同步完成|开始首次"
  ```
  有「同步进度 x/y」且 x < y → 用户正在同步，**等它跑完**（约 1 个池/0.5 秒，几十秒到几分钟）
  没有这类日志 → 可以立即重启
- 只改文档/纯前端模板可以先 `git fetch + reset`，**不重启**也能等到合适时机再生效
- 用户数据丢失比「晚几分钟上线」代价大得多

## 五条硬规则

1. **数据准确优先**：所有数字必须能追溯到「游戏登录快照 / fgo-wiki / Mooncall / Atlas API / Chaldea」之一；
   拿不到就显示「未知」，不要猜。页脚必须写明来源（见各模板 `.foot`）。
2. **不接 AI 对话**：只用 `@sv.on_command` / `on_fullmatch`，不要写自然语言处理。
3. **渲染缓存按 HTML 哈希**：改模板/样式/主题层后必须清 `data/FGOUID/cards/*.img` **和根目录 `data/FGOUID/*.img`**（`ce_*`/`help_*` 独立缓存），否则会一直返回旧图；`tools/deploy.sh` 已包含两步清理。
4. **文档同步**：改模块代码/规则必须同提交更新 `docs/modules/<模块>.md`；
   新术语先加 `docs/GLOSSARY.md`，重要决策写 `docs/adr/`。
5. **按流程交付**：功能/bug 必须按 [`docs/DEV-WORKFLOW.md`](docs/DEV-WORKFLOW.md) 使用 worktree 短分支，
   完成文档、测试、敏感门禁后再合并默认分支并推送；不得跳过门禁或在主检出目录开发功能。

## 记住登录（白名单免扫码）

- 文件：`core/passport.py`（账号密码换 `access_key`）、`core/self_login.py`（存 / 续期）、`tools/self_login.py`（CLI）
- 实现/排查文档：`tools/SELF-LOGIN.md`（和脚本放一起，改协议时同步更新）
- **不得**把自用登录包成公开指令、**不得**读聊天输入里的密码、**不得**写进 help / README 的用户功能
  （例外：白名单专用的 `fgo账号密码登录` + 页面表单，见下）
- 密码只在 CLI / 网页单次请求内存里用一次，**不得**落盘、进日志、进 `data/`；只存 `access_key`（600，仓库外）
- 账号密码网页登录（仅白名单）：`fgo账号密码登录` 生成一次性链接；页面 `web/`，路由挂在 GsCore FastAPI app；
  走游戏 SDK 账号密码 + geetest（`core/passport.py::start_captcha/login_with_password`）；`FGOUID_LOGIN_URL` / `FGOUID_LOGIN_REDIRECT` 配置
- **白名单 + 显式开关**：只有白名单里的 QQ 在 `fgo确认` 后带「记住我」才 `remember()`；**管理员不再特殊**，其他人一律不落任何凭据
- 白名单来源（合并）：机器人管理员（GsCore `masters`）的 `fgo添加白名单 <QQ>` / `fgo删除白名单 <QQ>` / `fgo白名单列表`（存数据目录 `remember_uids.json`）+ 环境变量 `FGOUID_WHITELIST_UIDS`（只读兜底；旧名 `FGOUID_REMEMBER_UIDS` 兼容）
- **管理员权限只认 GsCore `masters`**；`FGOUID_WHITELIST_UIDS` 只是“记住登录”白名单，不授予任何设置/运维指令的管理员权限。
- 凭据按 QQ 分开存（文件 v2，兼容旧单条记录）；`fgo登出` 只删自己那条
- 单账号绑定：凭据里的游戏 UID 必须与当前档案一致，否则不续期
- 官方要求安全验证时直接失败，**不重试、不绕过**

## 素材来源规则（优先解包）

- 图标等静态素材**优先使用游戏解包素材**（通过 `FGO_APK_SLICES` / `--unpacked` 显式指向解包 `_slices`，不默认读 wiki raw），
  例如职阶图标统一用 `DownloadClassIconsAtlas` 的切片（`tools/make_class_icons.py` 映射生成 `assets/cls_*`）；
  不要用 CDN/截图放大/二次转绘替代解包图。
- **解包缺少素材时先提醒维护者补充**：列出缺少的职阶/档位与目标文件（脚本应非零退出或显式打印缺项），
  不得静默用非解包/损坏素材兜底；临时占位必须在文档/提交说明中标注，拿到解包图后立即替换。

## 数据来源分工

| 数据 | 来源 |
|---|---|
| 你的账号数据（从者、抽卡、体力…）| 游戏登录快照（`fgo登录` 扫码）|
| 从者/礼装/技能/宝具 | Atlas Academy API + fgo-wiki |
| 卡池名称、UP 名单 | Mooncell 卡池一览（经 fgo-wiki 落地）|
| 关卡名、周常任务名 | Mooncell |
| 活动、公告 | 官网（经 fgo-wiki 清洗成 `data/official_announcements.json` 落库）；维护公告订阅推送为 FGOUID 运行时例外（只写 `fgouid.db`，不回写 wiki）|
| 阵容 | Chaldea 玩家共享（运行时例外）|

> 允许 FGOUID 运行时直连的例外清单（登录快照 / Chaldea / 维护订阅扫描 / 素材 CDN）见 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) §3.1；数据来源明细见 [`docs/DATA-SOURCES.md`](docs/DATA-SOURCES.md)。礼装数据更新统一由 fgo-wiki 的 `scripts/sync_all.py` / `scripts/generate_ce.py` 负责，FGOUID 不再有 `tools/update_ce.sh`。

## 已知限制（别再反复查）

- 逐抽记录只有 **60 天**（游戏端滚动删除），更早的只能靠「图鉴累计次数 + 年度快照」
- `userSvt.createdAt` 是**单只副本**的时间（满宝后多出的副本独立成行）→ 首次获取要取 `min`
- `userSvtCollection.createdAt` = **首次遭遇 / 图鉴点亮时间**，不是玩家获得时间（详见 `docs/DATA-RULES.md`）
- `userGacha` = gachaId + num + createdAt/updatedAt/freeDrawAt；没有显式类型/名称
- 福袋必出五星，但记录过期后**无法定位是哪只** → 卡片上用问号占位
- 详细口径见 `docs/DATA-RULES.md`，待办见 `docs/TODO.md`「已知限制」

# FGOUID 全局架构与开发规范

> 文档体系入口。新会话按这个顺序读：
> **本页 → [`GLOSSARY.md`](GLOSSARY.md) → [`modules/README.md`](modules/README.md) → 目标模块文档**。
> 最后核对：2027-01-02。

## 0. 文档地图

| 文档 | 作用 | 什么时候读 |
|---|---|---|
| 本页 `ARCHITECTURE.md` | 全局目标、架构、规则、流程 | 每次新会话 / 大改前 |
| [`GLOSSARY.md`](GLOSSARY.md) | 游戏术语 + 项目术语 | 看到不懂的词、写规则前 |
| [`modules/README.md`](modules/README.md) | 13 个模块索引（12 业务 + 1 横切）| 定位改哪里 |
| [`RENDERING.md`](RENDERING.md) | 渲染/素材/缓存（基础设施，不是模块）| 改模板/缓存/素材前 |
| `modules/<模块>.md` | 单个模块的需求与实现 | 改该模块前必读 |
| [`adr/`](adr/README.md) | 架构决策记录（不可逆/反复争论的）| 想推翻旧设计前 |
| [`DATA-RULES.md`](DATA-RULES.md) | 账号数据口径（实测结论）| 动数字前 |
| [`PROBABILITY-MODEL.md`](PROBABILITY-MODEL.md) | 历史概率模型 v4 的实现、验证与提升路线 | 改历史年度/概率模型前 |
| [`DATA-SOURCES.md`](DATA-SOURCES.md) | 每个数字/每张图的来源 | 接数据源前 |
| [`FEATURES.md`](FEATURES.md) | 旧版指令总表（逐步拆进模块文档）| 查历史实现 |
| [`CARD-STYLE.md`](CARD-STYLE.md) | 卡片视觉规范 | 改模板/样式前 |
| [`CARD-OPTIMIZATION.md`](CARD-OPTIMIZATION.md) | 卡片视觉优化历程、评分/费用、后续路线与检查清单 | 继续打磨卡片/接手视觉 |
| [`MAINTENANCE.md`](MAINTENANCE.md) | 部署、重启、缓存、排查 | 上线/运维 |
| [`HANDOFF.md`](HANDOFF.md) | 最近改动与当前待办 | 刚接手 |

**一条规则只写一处。** 模块文档里重复解释的，改成链接到本页 / GLOSSARY / DATA-RULES。

## 1. 项目定位

FGOUID 是 **GsCore（早柚核心）** 的 FGO 国服查询插件：**一条指令 → 一张图**。

- 目标：用游戏登录快照 + fgo-wiki 机器数据，稳定产出准确的从者/礼装/卡池/账号卡片。
- 用户：FGO 国服玩家（群聊/私聊），由机器人管理员安装。
- **非目标**：不接 AI 对话、不做网页前端、不做游戏自动操作、不在构建期直连 Atlas/Mooncell。

## 2. 技术栈

| 层 | 技术 |
|---|---|
| 宿主 | GsCore（插件框架，`Plugins(force_prefix=["fgo"])`）|
| 语言 | Python 3.12 |
| 数据 | SQLite（`data/fgo.db`，只读查询）+ JSON 快照 |
| 渲染 | HTML/CSS → pytakumi/Skia（`core/render.py`、`card/cardkit/`）|
| 数据源 | fgo-wiki（唯一机器数据基准）、Atlas、Mooncell、Chaldea、游戏登录快照 |
| 测试 | pytest（`bash tools/test.sh`，含 pyflakes）|

## 3. 架构与数据流

```text
fgo-wiki（数据仓）
   │  tools/sync_*.py（构建期，只读 wiki）
   ▼
data/fgo.db（从者/礼装/活动/卡池 official_*/别名/羁绊…索引，**只读**）
   │  core/db.py（只读查询）
   ▼
core/*_card.py（模型 dict）
   │  templates/*.html（只放样式，数据由 Python 填）
   ▼
core/render.py → pytakumi/Skia → PNG → data/FGOUID/cards/*.img（缓存）

游戏登录快照 / 导入包
   │  core/login.py / import_json.py
   ▼
data/FGOUID/<uid>/（账号数据、历史、快照）
data/FGOUID/fgouid.db（机器人自己的库：订阅推送状态等，**可写**）
```

边界：

- **构建期**从 fgo-wiki 产物构建；官网公告由 fgo-wiki 抓取/清洗成 `data/official_announcements.json`，FGOUID 不直连 Atlas/Mooncell 或官网取展示数据。
- **运行期完全不写 `fgo.db`**（它是 fgo-wiki 产物，随插件更新）；机器人自己的状态写
  `data/FGOUID/fgouid.db`（可读写）。
- 活动/卡池数据只认**官网公告**，不再使用 Atlas/Mooncell 的预估/日服数据。
- `core/` **不得 import `gsuid_core`**；指令注册在 `commands/<文档模块>.py`，根 `__init__.py` 只做装配并按 `_HANDLER_ORDER` flush 延迟注册。
- `card/` 负责“模型 → HTML → 位图”，不查数据库。

### 3.1 允许的运行时例外（2026-12-28 标定）

下表是 **允许 FGOUID 在运行期直接获取** 的数据/素材；它们不属于 fgo-wiki 管理的静态游戏数据基准，或需要实时/个人化。除本表外，展示用结构化数据一律以 fgo-wiki 契约为准，运行期不直连 Atlas/Mooncell/官网取展示数据；`fgo.db` 由每日产物更新，运行期不写。

| 例外 | 来源 | 触发与落点 | 为什么不在 wiki |
|---|---|---|---|
| 账号登录快照 | B站 SDK + 国服游戏服 | `fgo登录`/`fgo刷新`（及会话续期）→ 用户档 `data/FGOUID/users/` | 个人数据，每天变化，wiki 不存 |
| Chaldea 共享阵容/关卡结构 | `api.chaldea.center` / `api.atlas.chaldea.center` | `fgo阵容` 等按需请求并缓存 | 动态社区数据，以 Chaldea 为准 |
| 维护公告订阅扫描 | `api.biligame.com/news` | 有订阅时 8–22 点整点（`fgo公告测试` 手动）→ 本地 `fgouid.db` 的 `news` 表 | 只推维护公告、只写 `fgouid.db`，不回写 wiki；展示用活动/卡池/公告仍由 wiki `data/official_announcements.json` 提供 |
| 卡片素材/头像 CDN | `static.atlasacademy.io`、jsdelivr（卡池横幅）、`hdslb`（公告图）、`qlogo.cn`（QQ/群头像） | 渲染/出图时按需下载 → 本地 `art/`、`art_v2/` 缓存 | 图片素材不是数据基准；体积大、按需缓存即可 |

补充：`tools/` 中数据同步链（`sync_*.py`、`sync_all.py` 等）构建期不直连 Atlas/Mooncell/官网等外部数据源（`tests/test_data_contract.py` 门禁，覆盖 `.py`/`.sh`）；登录、发布、检查等运维 CLI 属于人工入口，不在此限。完整来源地图见 [`DATA-SOURCES.md`](DATA-SOURCES.md)。

## 4. 目录职责

| 目录 | 职责 |
|---|---|
| `__init__.py` / `commands/` | 根文件只装配并 flush；`commands/` 与 `docs/modules` 一一对应（`wiki_data.py`、`login_import.py`…），`runtime.py` 放共享 helper/状态/`sv` 初始化和延迟注册 |
| `core/` | 业务逻辑：每张卡的模型、数据库读写、设置 |
| `card/` | 从者卡渲染工具包与素材 |
| `templates/` | 卡片 HTML/CSS 模板（只放样式）|
| `assets/` | 随包小图标与字体 |
| `data/` | `fgo.db`（只读 fgo-wiki 产物）+ `FGOUID/fgouid.db`（可写）+ 运行时用户目录；`data/cache/` 为历史遗留缓存，不入库 |
| `overrides/` | 人工修正表（别名、UP 名单等）|
| `tools/` | 同步/运维脚本，不参与运行时 |
| `tests/` | pytest 用例 |
| `docs/` | 本套文档 |

## 5. 核心规则

### 5.1 数据准确优先

所有数字必须能追溯到「游戏登录快照 / fgo-wiki / Mooncell / Atlas / Chaldea」之一；
拿不到就显示「未知」，**不要猜**。卡片页脚写明来源。

**例外（更严格）**：活动/卡池只认官网公告，不用 Atlas/Mooncell 的预估/日服数据；
官网没写的时间就显示「未知」，不推算。

### 5.2 不接 AI 对话

只用 `@sv.on_command` / `on_fullmatch`，不写自然语言处理。不匹配就静默。

### 5.3 渲染缓存按 HTML 哈希

改模板/样式/主题层后必须 `rm -f data/FGOUID/cards/*.img data/FGOUID/*.img`（后者含 ce_*/help_* 独立缓存）；缓存 key 含 HTML、画质、模板指纹（主题层在渲染前注入，改主题需靠清缓存，`deploy.sh` 已包含）。

### 5.4 编号与别名

- 只有 `fgo从者` / `fgo礼装` 支持图鉴编号，且编号优先于别名。
- 自由查询 `fgo<词>` 与 `fgo别名` 只认名称/别名，不把数字当编号。
- 详见 [`GLOSSARY.md`](GLOSSARY.md) 与 [`adr/`](adr/README.md)。

### 5.5 数据进度，不是区服

fgo-wiki 只存一份 canonical：中文/日文是语言字段，国服是否实装是进度字段。
设置里的 `数据进度` 只有「国服 / 最新」；代码里不建 CN/JP 副本。

### 5.6 数据库边界

- `data/fgo.db`：fgo-wiki 生成的只读库，随插件更新；运行期**绝不写入**。
- `data/FGOUID/fgouid.db`：机器人可读写的库，存订阅推送状态等运行期数据。
- 旧表 `events`/`gacha` 仍保留给抽卡记录/历史归属；活动/卡池展示只读
  `official_events`/`official_gacha`。

### 5.7 游戏常识

灵基、再临、灵衣、图鉴编号、宝具三要素等术语统一看 [`GLOSSARY.md`](GLOSSARY.md)。
**灵基 1/2/3 = 战斗形象，只有三套，不是突破次数。**

## 6. 交互原则

- 一条指令对应一张图；出图失败降级为文字，不报错刷屏。
- 自由查询未命中时**静默**，不回复“没找到”（显式指令才提示）。
- 多候选时不再列候选：按类型优先（从者 → 礼装 → 御主衣服）、同类型图鉴编号/数字 ID 最小（本体）自动出默认项；仍可用职阶/星级/类型前缀显式收窄。
- 文案用中文，不用「国服/日服区服」说法，统一用「国服已实装 / 最新」。
- 限频、权限、黑名单在指令入口统一处理。

## 7. 开发流程（文档驱动）

> 可执行的完整流程、分支/worktree 规范、门禁命令、合并推送与部署步骤见
> [`DEV-WORKFLOW.md`](DEV-WORKFLOW.md)（强制）。本节保留原则概览。

1. **需求**：先改目标模块文档的「需求背景 / 输入输出 / 核心规则」。
2. **实现**：补「实现方案」（文件、函数、表、缓存），再写代码。
3. **测试**：补「验证」，跑 `bash tools/test.sh`、`check_docs.py --strict`、`check_sensitive.py`。
4. **分支与合并**：功能/bug 在 `git worktree` 短分支开发；主检出保持默认分支（每日同步窗口 20:00 wiki / 20:30 FGOUID 占用）；合并前 rebase 并重跑门禁。
5. **发布**：按 [`MAINTENANCE.md`](MAINTENANCE.md) 部署，按 [`RELEASE.md`](RELEASE.md) 备份/回滚/打 tag，更新模块文档 `updated` 与「变更记录」。

**硬规则：改模块代码/规则，必须在同一提交更新对应模块文档。** 文档和代码不一致视为 bug。

## 8. 模块索引

见 [`modules/README.md`](modules/README.md)（13 个模块：12 个业务模块 + 1 个横切模块「检索与路由」；业务含 wiki 数据与卡片、别名、礼装羁绊加成、卡池活动、Chaldea、登录导入、抽卡记录、个人数据、趣味、数据汇总、设置、运维与自检）。
渲染/素材/缓存是所有卡片共用的**基础设施**，见 [`RENDERING.md`](RENDERING.md)。

## 9. 文档维护

- 模板：[`modules/_TEMPLATE.md`](modules/_TEMPLATE.md)；单页 ≤ 200 行，超了拆 `<模块>-impl.md`。
- 状态：`draft`（在写）/ `stable`（与代码一致）/ `deprecated`（保留索引）。
- 重要决策写 ADR（一决策一文件），不要只在聊天里定。
- 文档测试：`tests/test_docs.py` 检查索引完整、必需章节、内链、`code:`/`tests:` 路径、ADR 格式。
- 新鲜度巡检：`python3 tools/check_docs.py`（代码提交日期晚于 `updated` 时警告；`--strict` 可卡 CI）。

## 10. 已知限制与待办

- 账号数据口径：[`DATA-RULES.md`](DATA-RULES.md)
- 待办与迁移计划：[`TODO.md`](TODO.md)

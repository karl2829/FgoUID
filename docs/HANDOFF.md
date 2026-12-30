# 新会话交接（2026-12-18）

> 给「完全没有上下文的下一个自己」。读完这一页再动代码。
> 当前以 `git log -1` 为准；本页最后按 **2026-12-18** 的同步状态维护。更细的运维步骤见 [`MAINTENANCE.md`](MAINTENANCE.md)，
> 数据口径见 [`DATA-RULES.md`](DATA-RULES.md)，视觉规范见 [`CARD-STYLE.md`](CARD-STYLE.md)。

## 1. 六十秒现状

- FGOUID 是 **GsCore（早柚核心）** 的 FGO 国服查询插件：**只做指令，不接 AI 对话**，
  一条指令返回一张图。用户是真实玩家（测试期 9 人绑定），**数据准确性第一**。
- 仓库：`~/fgo/FGOUID`，分支 `master`；以 `git log -1` 为准（2026-12-18 完成卡片视觉优化与共享主题层全卡生效，见 [`CARD-OPTIMIZATION.md`](CARD-OPTIMIZATION.md)）。
- 远端：`origin`（GitHub `karl2829/FgoUID`）和 `server`（服务器裸仓库）均已同步到 `master` 最新提交。
- 服务器：`<部署用户>@<部署主机>`，容器 `ng-gscore`，插件目录 `/opt/ng-data/gscore/plugins/FGOUID`。
- 测试：`bash tools/test.sh` → 全量用例通过；`python3 tools/check_docs.py` → 通过。
- 最近一次部署（2026-12-18）：共享主题层（展示衬线标题/星点底纹/金条与面板 token，`FGOUID_THEME=0` 可关）已全卡生效；`deploy.sh` 清缓存补根目录 `*.img`（ce/help）；全卡抽样验证通过，作为上线版冻结。

## 2. 东西都在哪

| 东西 | 位置 |
|---|---|
| 插件本体 | `~/fgo/FGOUID`（`master`）|
| 数据仓库 | `~/fgo-wiki`（`main`，维护者已有 ACL 读写）|
| 预览图 | `~/fgo/preview/` |
| 服务器 | `<部署用户>@<部署主机>`，密钥 `~/.ssh/id_ed25519_gscore` |
| 容器 | `ng-gscore`，插件目录 `/opt/ng-data/gscore/plugins/FGOUID` |
| 用户数据 | 容器内 `/gsuid_core/data/FGOUID/`（**不在插件目录，重装不丢**）|
| 裸仓库 | `/opt/ng-data/repos/FGOUID.git`（服务器从这里 reset）|
| 渲染缓存 | 容器内 `/gsuid_core/data/FGOUID/cards/*.img` + 根目录 `/gsuid_core/data/FGOUID/*.img`（`ce_*`/`help_*` 独立缓存） |

## 2.1 上游 fgo-wiki（知识库）

- `~/fgo-wiki` 是**独立仓库**（`main`，`origin git@github.com:karl2829/fgo-wiki.git`），不是 FGOUID 的子目录。
- FGOUID 的公共 wiki 卡只读自己的 `data/fgo.db`，不直连 Atlas/Mooncell；数据由 fgo-wiki 生成后，经 FGOUID `tools/sync_*.py` 入库。
- **无区服 canonical（2026-12-15 收尾）**：`entities/{servants,craft-essences,events,gacha}/<id>.md` 都是单文件，
  没有 CN/JP 目录；中文/日文是字段，国服实装写 `## 进度`。旧 `entities/*/CN|JP` 不允许再生成。
- 生成链：`raw` → `gen_canonical_servants.py` / `gen_canonical_ce.py` / `gen_canonical_events.py`；
  从者资料/语音在 `references/lore|voices/<内部ID>.md`（一文件内中/日两段）。
- **新从者上线第一时间的完整流程**：见 [`NEW-SERVANT-FLOW.md`](NEW-SERVANT-FLOW.md)（API 监控 → JP raw → 中文试译/人工覆盖 → 通用数值解析回归 → `daily_sync.py` → 验证/提交/部署）。
- **JP-only 中文试译（2026-12-16）**：`scripts/jp_translation.py` + `gen_jp_translations.py` 为 30 位日服先行从者生成
  `regions.CN_TL`（人工覆盖 `overrides/jp_servant_translations.json` > TM/离线 AI 缓存 `data/jp_translation_cache.json`）；
  下游默认显示中文试译并标「日服试译 · 非官方」，`fgo从者 ... 日/最新` 保持 JP 原文；不改变 `cn_released`；
  规则见 fgo-wiki `rules/jp_translation.md`，FGOUID 侧见 [`modules/wiki-data.md`](modules/wiki-data.md) §6.10。
- **导入链路（2026-12-17）**：`fgo导入` 只接受 `topLogin` 响应正文；私聊 `.txt`/`.json`/`.php` 文件先暂存（5 分钟、只留最新一份），
  再发 `fgo导入` 才建档；支持 HTTP 响应头/chunked/gzip/URL 编码+Base64；`fgo导入帮助` 返回步骤；导入成功后默认发送「全部抽卡记录」卡。
  群聊文件不支持；详见 [`modules/login-import.md`](modules/login-import.md)。
- 若需求涉及知识库/从者卡契约：
  1. 先读 fgo-wiki 的 `README.md`、`RULES.md`、`SCHEMA.md`，以及 FGOUID [wiki-data.md](modules/wiki-data.md)；
  2. `data/*.json` 是生成物，不手改；从者卡管线是 `scripts/gen_servant_cards.py`（raw 直出）；
  3. 修改后跑 fgo-wiki `scripts/sync_all.py`（或对应 `--only`），再回 FGOUID 同步、测试、`check_docs.py`；
  4. 旧 `gen_cards_jp.py` / `data/servant_cards_jp.json` / CN/JP 目录已退役，不要恢复。

## 3. 新会话先读什么

按顺序，不要一上来翻代码：

1. [`../AGENTS.md`](../AGENTS.md) —— 目录职责、文件放置、四条硬规则。
2. [`ARCHITECTURE.md`](ARCHITECTURE.md) —— 全局目标、架构、开发流程。
3. [`modules/README.md`](modules/README.md) —— **模块 ↔ 功能 ↔ 数据来源的硬边界**。
4. 要做哪个模块，读 `docs/modules/<模块>.md`；改卡片再读
   [`RENDERING.md`](RENDERING.md) 和 [`CARD-STYLE.md`](CARD-STYLE.md)。

**硬规则：代码/规则变了，对应模块文档必须同提交更新**（`updated` + 变更记录）。
文档与代码不一致视为 bug。新术语先加 [`GLOSSARY.md`](GLOSSARY.md)，重要取舍写 `docs/adr/`。

## 4. 模块边界（先记住，别再分错）

**只有 3 个模块读登录快照**：

| 模块 | 指令 |
|---|---|
| **个人数据** | `fgo档案`（`fgo我的档案`）、`fgo周常`（`fgo日常`）、`fgo我的硬币`、`fgo我的图鉴`、`fgo我的羁绊`、`fgo我的通关`（`我的副本`/`我的free本`） |
| **抽卡记录** | `fgo抽卡记录`、`fgo全部抽卡记录`、`fgo时间轴` |
| **数据汇总** | `fgo旅程记录`、`fgo年终总结`、`fgo年度从者` |

**公共 wiki / Chaldea（不读登录快照）**：

- `fgo羁绊户口`、`fgo待强化`、`fgo从者`、`fgo立绘`、`fgo礼装`、`fgo御主衣服` → 公共 wiki
- `fgo阵容` → Chaldea 社区接口

> 不要因为「看起来像个人数据」就把 `fgo羁绊户口` / `fgo待强化` / `fgo阵容` 归进个人数据。
> 新增指令先在这张表登记归属，再写实现。

## 5. 功能进度总览（✅ 已上线 / ⚠️ 部分可用 / ⬜ 未做）

| 指令 | 状态 | 说明 |
|---|---|---|
| `fgo测试` `fgo帮助` `fgo诊断` | ✅ | 链路自检、帮助卡、自检 |
| `fgo登录` / `fgo确认` / `fgo刷新` / `fgo登出` | ✅ | 扫码登录、首同步、增量、解绑；`登陆` 也认 |
| `fgo导入` / `fgo导入帮助` | ✅ | 私聊抓包导入（HTTP 头/URL 编码/base64/gzip），默认发全部抽卡记录卡；帮助内置步骤；群聊不支持文件 |
| JP-only 从者中文试译 | ✅ | 30 位日服先行从者默认 `CN_TL` 试译卡/资料，标「日服试译 · 非官方」；`日/最新` 保持 JP 原文；官方 CN 实装后自动让位 |
| `fgo档案` | ✅ | 御主档案卡（等级、御主礼装、资源、数据统计）|
| `fgo从者 <名> [套号]` | ✅ | 详情卡；多套技能/宝具/形态可切换（`fgo玛修 2`）|
| `fgo立绘 <名/编号>` / `fgo<名>立绘` | ✅ | 从者 4 张原立绘 2×2 卡；底部透明叠加信息（职阶/星级/名称/No./画师/声优/来源） |
| `fgo礼装` `fgo御主衣服` | ✅ | 礼装卡、御主礼装卡 |
| `fgo活动` `fgo卡池` | ✅ | 活动 / 卡池卡（含 UP、福袋标记）|
| `fgo日历` | ✅ | 活动日历 |
| `fgo我的图鉴` | ✅ | 收集率卡（5★/4★/3★ 分段）|
| `fgo我的羁绊 [职阶] [全部]` | ✅ | 从者羁绊一览（默认 10+，按等级分行；全部前 200）|
| `fgo我的通关 [别名 我的副本/free本]` | ✅ | 通关次数前 20（从高到低；档案卡已移除通关一览；旧档需 `fgo刷新`）|
| `fgo抽卡记录` / `fgo全部抽卡记录` | ✅ | 年度记录 / 全部记录；本年小结只在年度记录 |
| `fgo时间轴` | ✅ | KPI 总览面板 + 逐月五星/抽数双柱图 + 数据分析 |
| `fgo年终总结 [年份]` | ✅ | 年度档案卡 V6（12-27 ~ 次年 1-15 开放；2026 年度已提前至 12-24 开放；带年份可查往年）|
| `fgo年度从者 [从者/自动]` | ✅ | 指定/查看/清除年度从者（V6 新增；仅今年获得的 5★）|
| `fgo旅程记录` | ✅ | 御主旅程长图：hero + 四数据条 + 主线时间轴 + 冠位 7 席 |
| `fgo阵容 [活动] [从者] [N]` | ✅ | Chaldea 共享阵容；`N操作` 查攻略 |
| `fgo阵容配置 [活动/关卡/ID]` / `fgo阵容敌方配置 [活动/关卡/ID]` | ✅ | Atlas JP 关卡配置卡（4 行信息/限制/敌方/战利品/奖励）；无参数沿用上次阵容查询 |
| `fgo羁绊加成 <礼装>` | ✅ | 11 张礼装名单已按 Mooncell 校订；日服礼装标「日服」|
| `fgo羁绊礼装 [从者]` | ✅ | 从者 → 羁绊礼装 |
| `fgo羁绊户口 [职阶/EX1/EX2/户口数/从者名或别名]` | ✅ | 按礼装组合分组；默认前 15 组；数字筛户口；特殊职阶与 EX1/EX2；从者名/别名反查完全一致/完全匹配/半匹配 |
| `fgo周常`（`fgo日常`） `fgo我的硬币` | ✅ | 周常/月常、从者币 |
| `fgo待强化` / `fgo强化 <名>` | ✅ | 强化列表 / 强化详情（公共 wiki）|
| `fgo别名` | ✅ | 查/加/删；含「名字 职阶」写法 |
| `fgo今日老婆/老公` | ✅ | 随机从者卡 |
| `fgo反馈` / `fgo问题列表` | ✅ | 问题收集（只追加 jsonl）|
| `fgo设置` | ✅ | 开关：出图、语言、技能详略、限频等 |
| 活动时间表 | ⚠️ | `overrides/event_schedule.json` 手工维护，需随版本更新 |
| 卡池短名 | ⚠️ | 52 条手工 + 自动；新池需补手工名 |
| 阵容卡攻略内容 | ✅ | `fgo阵容 N操作` 可用；内容源继续随 Chaldea/Atlas 数据打磨 |
| 从者卡「多灵基属性」图片版 | ⬜ | 文字版已有「灵基属性：秩序·善 灵基1…」|

## 6. 刚完成（2026-12-09 ~ 12-18）

### 6.1 数据截至时间统一

- 新增 `core/card_time.py`：`labels(saved_at)` 统一返回 `(TODAY, 数据截至, 是否过期)`。
- **10 张个人数据卡**右上角统一为「生成日期 + `数据截至 YYYY-MM-DD HH:MM`」；
  当天也不再缩成 `16:02`，始终带年月日。
- 超过 **24 小时**变琥珀色 `#E8C877`（`.at.warn`）；无 `saved_at` 显示「历史存档」或「上次同步」。
- 覆盖：档案、周常、硬币、图鉴、我的羁绊、抽卡记录、全部抽卡记录、时间轴、旅程、年终总结。
- 公共 wiki / Chaldea 卡**不加**个人数据时间。
- 文档：`CARD-STYLE.md` §2.3、`RENDERING.md` §5.1、`TODO.md`；测试 `tests/test_card_time.py`。

### 6.2 旅程记录排版定稿

- 主线只显示章节短名（如「奏章Ⅳ 人类裁决法庭」），不再显示任务名 / 任务 ID。
- 持有按 **box 396** 显示；官方页 435 口径不明，不再追。
- 冠位 7 席一行；明年 11 席按 7+4 自动换行，第二行居中。
- hero：昵称 / Lv / ID / 圣晶石 / 累计·连续登录 ｜ 中意从者大圆头像。
- 四数据条：五星 / 百级 / 持有 / 十绊；时间轴「启程 ●─■ 现在」。

### 6.3 模块边界纠正（重要）

上一轮曾把 `fgo羁绊户口` / `fgo待强化` / `fgo阵容` 误当个人数据。已修正并写死：

- [`modules/README.md`](modules/README.md) 顶部「模块 ↔ 功能 ↔ 数据来源（硬边界）」；
- `profile.md` / `gacha-history.md` / `summary.md` / `bond-bonus.md` / `wiki-data.md` /
  `chaldea.md` 各加 0.1 边界节；
- `FEATURES.md` / `DATA-SOURCES.md` / `AGENTS.md` / `ARCHITECTURE.md` / `_TEMPLATE.md` 同步。
- 新模块文档必须写清「本模块是否读登录快照」。

### 6.4 fgo-wiki 无区服收尾（2026-12-15）

- 从者/礼装/活动/卡池 canonical MD 全部单文件，`entities/*/CN|JP` 不再生成；
- 礼装补全 CN/JP 双语文档（2725 份 canonical），活动补 `80652`、修 `80594`；
- `references/lore|voices/{id}.md` 与 `references/skills/{class,append}/<技能>.md` 均为「一文件内中/日两段」；
- 生成器不再写 references；删除 `gen_cards_jp.py`、`data/servant_cards_jp.json` 和试点目录；
- FGOUID 侧 `sync_all` 19/19 通过，`craft_essences` 2725、`ce_details` 2735；测试 476 passed（本次维护时已增至 533 个用例）。

### 6.5 从者中文试译与抓包导入（2026-12-16 ~ 12-17）

- JP-only 30 位从者接入 `CN_TL` 中文试译投影（上游 `data/servant_cards.json` → 下游 `servant_card_entities.current_data`）；
  主卡/四类资料卡/文字降级显示「日服试译 · 非官方」；中文名可检索，`fgo从者 ... 日/最新` 保持 JP 原文；
  官方 CN 存在时上游不生成 `CN_TL`，`cn_released` 不变。
- 导入支持私聊先发 `.txt`/`.json`/`.php` 抓包响应文件再发 `fgo导入`；补齐 HTTP 响应头/chunked/gzip、裸 gzip、
  国服 URL 编码 + base64 解码；新增 `fgo导入帮助`；导入后默认发「全部抽卡记录」卡；`.php` 后缀可收；
  `fgo导入 [区服] {JSON}` 修复区服前缀混入 JSON；导入建档补 `model.journey` 与 `meta.sync`（`nums`/`gacha_raw`，逐抽 hist 留空），修复导入用户旅程/全部卡池缺数据。

### 6.6 卡片视觉优化（2026-12-18）

- 基线审计 39 张 → 批次 1（职阶/特性名中文化、未核实 id 过滤、周常 UID、老婆页脚、明细默认 30、星 17px）→ 批次 2（全卡标题 44 / 内边距 40 / bleed 40、资料卡名字 44→22、立绘压暗、chips/文案精简）→ ∅ 试验移除后**按用户要求回退** → 批次 3（礼装效果入右列、最近抽卡单池布局/统计同行、全部记录 9 列带名/日期、日期统一 YYYY-MM-DD、帮助门面/网格均衡、明细行高/统计条、页脚来源测试）。
- 三轮 Opus 5.5 咨询合计 $0.2536（8 卡挑刺 → 6 卡打分 7.3 → 主题层后复评 7.60）；建议均按用户拍板筛选（拒绝 20/22px 小字、两行名字、逐卡重排）。
- 新增共享主题层 `templates/_theme.css` + `core/card_theme.py` + `assets/theme/stars.png`：`render_png` 注入展示衬线标题/星点底纹/顶部氛围光/分区金条/面板描边 token；`FGOUID_THEME=0` 可关；全卡生效；`deploy.sh` 清缓存补根目录 `*.img`。
- 收尾验证：6 张代表卡 + 5 张风险卡 + 10 张其余模板（含群聊抽卡排行），共 21 张模板；测试 `tests/test_card_theme.py`、`tests/test_footer_sources.py`。
- 详细历程、评分/费用、后续可做项与新增卡检查清单：见 [`CARD-OPTIMIZATION.md`](CARD-OPTIMIZATION.md)。

## 7. 下一个新功能怎么开（照这个顺序）

### 第 0 步：先定模块

| 新功能类型 | 放哪个模块 | 数据从哪来 |
|---|---|---|
| 新的个人维度（材料、礼装 box、任务进度…）| **个人数据** | 登录快照；没有字段就写「未知」|
| 新的抽卡统计 / 时间轴视图 | **抽卡记录** | 登录快照 + 逐抽历史 |
| 跨维度汇总（年度、旅程、阶段回顾…）| **数据汇总** | 上述模型组合 |
| 从者 / 礼装 / 关卡 / 强化资料 | **wiki 数据与卡片** | 公共 wiki / Atlas |
| 配队 | **Chaldea 阵容** | Chaldea 接口 |
| 偏好开关 / 公告 | **设置** | 不碰业务数据 |
| 帮助 / 诊断 / 反馈 / 黑名单 | **运维** | 只读或独立文件 |

拿不准就看 [`modules/README.md`](modules/README.md)。**新模块**要同时加索引行、
从 [`modules/_TEMPLATE.md`](modules/_TEMPLATE.md) 建文档，并写明数据边界。

### 第 1 步：先写文档，不写代码

在对应 `docs/modules/<模块>.md` 里补：

- 需求背景（谁要、解决什么）
- 输入（指令、参数、数据字段）
- 核心规则（口径、边界、失败兜底）
- 输出（卡片/文字、模板占位符）
- 数据来源与「未知」处理
- 测试点

`status: draft` 起步，代码与实测对上后再改 `stable`。

### 第 2 步：确认数据真的存在

- 登录快照：`data/FGOUID/users/<region>/<uid>.json.gz` 里的 `model` + `meta`；
  先写只读探针看字段，**不要靠猜**。
- 公共数据：`data/fgo.db` 对应表；新字段先加 `tools/sync_*.py` 并登记到 `tools/sync_all.py`。
- 拿不到就显示「未知」并写进 [`TODO.md`](TODO.md)「已知限制」，不要编数字。

### 第 3 步：按文件放置规则实现

| 要加什么 | 放哪里 |
|---|---|
| 新卡片 | `core/<名>_card.py` + `templates/<名>_card.html` + `tests/test_<名>_card.py` |
| 新指令 | 按 `docs/modules` 归属放 `commands/<module>.py`，并登记 `commands/runtime.py::_HANDLER_ORDER`（根入口只装配+flush；`core/` 不能 import `gsuid_core`）|
| 注册命令 | 不写 `fgo` 前缀（`force_prefix=["fgo"]` 会自动加）|
| 新数据表 / 同步脚本 | `tools/sync_<名>.py` + 登记 `tools/sync_all.py` 的 `STEPS` |
| 人工修正数据 | `overrides/*.json`，不要手改 `data/fgo.db` |
| 静态小图标 | `assets/`（从者卡专用放 `card/assets/`）|

### 第 4 步：测试与实测

```bash
cd ~/fgo/FGOUID
bash tools/test.sh                 # 533 个用例起步，新增功能要加用例
python3 tools/check_docs.py        # 模块文档日期与代码提交一致
```

出图必须实测。**`ws_test.sh` 在工作区根目录 `~/fgo/tools/ws_test.sh`，不在 `FGOUID/tools/`**（插件仓库里只有 `render_card.py` / `render_base.py` / `test.sh` 等）。

端到端（需要 `~/.ssh/id_ed25519_gscore`、服务器 `<部署用户>@<部署主机>`、容器 `ng-gscore`）：

```bash
# 1) 发指令，图片落在容器的 /tmp/ws_img_0.png
SAVE_IMG=1 bash ~/fgo/tools/ws_test.sh 'fgo新指令' 30

# 2) 从服务器容器取回本地
ssh <部署用户>@<部署主机> 'docker cp ng-gscore:/tmp/ws_img_0.png /tmp/ws_img_0.png'
scp <部署用户>@<部署主机>:/tmp/ws_img_0.png ~/fgo/preview/new.png
```

如果新会话没有 `~/fgo/tools/ws_test.sh` 或没有 SSH key，**不要硬用 ws_test**，改用离线渲染：

```bash
cd ~/fgo/FGOUID
../.venv/bin/python tools/render_card.py 704000 -o out/card.png   # 从者卡
../.venv/bin/python tools/render_base.py -o out/base.png          # 基础模板
```

时间轴/排行/图鉴等没有现成 CLI，可在 `.render-venv` 或 `ng-gscore` 容器里写临时脚本调用对应 card 模块的 `get_png`（如 `timeline_card.get_timeline_png(model, meta)`），用合成 model 或已保存的 `users/<region>/<uid>.json.gz`，不需要 QQ/机器人。

注意：图鉴 / 羁绊大图输出常是 **WebP** 存成 `.jpg`，`read_image` 前先用 PIL 转 PNG。

### 第 5 步：同提交更新文档

- 模块文档 `updated` + 变更记录；
- 视觉变了 → `CARD-STYLE.md` / `RENDERING.md`；
- 待办 / 已知限制 → `TODO.md`；
- 新术语 → `GLOSSARY.md`；重要取舍 → `docs/adr/`。

### 第 6 步：部署

**优先用一键脚本**（等价于下面 ①~⑤，并自动等同步跑完）：

```bash
bash tools/deploy.sh              # 推两远端 → reset → 清缓存 → 等同步 → 重启 → 校验
bash tools/deploy.sh --no-restart # 只更新代码+清缓存（纯文档/模板改动）
```

手动步骤（脚本不可用时）：

```bash
# ① 提交并推两个远端
cd ~/fgo/FGOUID
git add -A && git commit -m "..." && git push origin master && git push server master

# ② 服务器取代码
ssh -i ~/.ssh/id_ed25519_gscore <部署用户>@<部署主机> \
  'cd /opt/ng-data/gscore/plugins/FGOUID &&
   git fetch /opt/ng-data/repos/FGOUID.git master -q && git reset --hard FETCH_HEAD -q'

# ③ 清渲染缓存（改模板/样式/卡片必做）
ssh -i ~/.ssh/id_ed25519_gscore <部署用户>@<部署主机> \
  'docker exec ng-gscore sh -c "rm -f /gsuid_core/data/FGOUID/cards/*.img /gsuid_core/data/FGOUID/*.img"'

# ④ 看有没有人在登录同步（有就等）
ssh -i ~/.ssh/id_ed25519_gscore <部署用户>@<部署主机> \
  'docker logs ng-gscore --since 5m 2>&1 | grep -E "同步进度|同步完成|开始首次"'

# ⑤ 没有同步在跑 → 重启并确认
ssh -i ~/.ssh/id_ed25519_gscore <部署用户>@<部署主机> 'docker restart ng-gscore'
ssh -i ~/.ssh/id_ed25519_gscore <部署用户>@<部署主机> \
  'docker logs ng-gscore --since 2m 2>&1 | grep "插件FGOUID导入成功"'
```

**重启纪律**：日志有「同步进度 x/y」且 x<y → **等它跑完**（几十秒到几分钟）。
只改文档可以先 reset 不重启。用户数据丢失比晚几分钟上线代价大得多。

## 8. 立刻会踩的坑

| 坑 | 现象 | 对策 |
|---|---|---|
| 渲染缓存按 HTML 哈希 | 改了模板/主题还是旧图（含 ce/help 根目录缓存） | 清 `cards/*.img` 与根目录 `*.img` 后重启 |
| 模板占位符没填 | 卡片降级成文字 / 日志「还有未填充占位符」| 新占位符必须同时改 Python，跑 `tests/test_templates.py` |
| `sqlite3.Row` 不可赋值 | 加字段静默失败 | 先 `dict(row)` |
| 字符串 replace 不命中 | 改了没生效 | `py_compile` + 单测 + 实渲染 |
| pytakumi 布局 | `flex-wrap` 均分不换行、`absolute` 在 flex 里不可靠、空 `src` 抛错 | 绝对定位 + 内联宽高；占位用 div |
| 大图输出 | 图鉴/羁绊图是 WebP 存 `.jpg` | PIL 转 PNG 再读 |
| 440/435 vs 396 | 持有口径不一致 | 已拍板按 box 396，不再追 |
| 插件配置缓存 | 改 `Plugins` 默认值对老用户无效 | `<data>/plugins_configs/FGOUID.json` |
| 老用户没新字段 | 新存进 `meta` 的数据不出现 | 提示 `fgo刷新` 一次 |
| 图片 >4MB | base64 截断 | `docker cp` 拷出来看 |
| 同步中重启 | 用户以为登录失败 | 先 grep「同步进度」|

## 9. 待办（按优先级）

### 工程

1. **插件商店登记**：`docs/plugin_list_entry.json` 已写好，尚未提交审核（P1 唯一工程项）。
2. **冠位 11 席**：代码已支持 7+4，等实际到 11 个后验证第二行居中。
3. **`fgo年终总结 2025` 无数据**：游戏只保留当年度明细；`prev_saved_at` 已存，
   等实际跨年后生效。

### 数据 / 内容

4. **4★ 活动/免费从者常不在 DB**（collectionNo 0）→ 图鉴与记录里会缺人。
5. **早期卡池无名字映射（2017~2018）**：7 个池在 Atlas 查不到，福袋次数只能给下限。
6. 卡池短名：新池上线后 `python3 tools/make_pool_short.py`，太长的补
   `overrides/gacha_short_manual.json`。
7. 活动时间表 `overrides/event_schedule.json` 随版本手工更新。
8. `fgo阵容 N操作` 的攻略内容源继续打磨。

### 卡片视觉（可选，详见 CARD-OPTIMIZATION.md §8）

9. 密集卡小字提亮/密排、记录类空状态与长图密度、面板 token 逐卡对齐、头像墙短名策略（需用户重新授权）；当前 7.6 分可作为上线版，不必继续。

### 可选

10. 多套宝具「同名不同数值」的差异说明（卫宫/太空伊什塔尔/玉兔/UDK）。
11. 代理池已调研（3proxy + mihomo），暂缓，等同步压力变大再启用。
12. `docs/modules/profile.md` 第 9 节历史重复行（旧快照十绊兜底相关，未修）。
13. 「測定時間の紫弾の薪 B」无官方图标（已知遗留）。

完整清单和依据见 [`TODO.md`](TODO.md)。

## 10. 实测基准数据（QQ 1000000000 / UID 100000000001）

排查数字对不上时先对这张表：

| 项 | 值 |
|---|---|
| 启程日 | 2016-10-15 |
| 累计登录 / 连续 | 3646 / 1651 |
| 御主等级 | Lv 188 |
| 圣晶石 | 1072（免费 1038 / 付费 34）|
| 五星从者 | 144 |
| 百级 | 31 |
| 十绊 | 84 |
| 持有 box | **396** |
| 主线 | 奏章Ⅳ（只显示章节名）|
| 中意从者 | 阿尔托莉雅·潘德拉贡 Lv120 / 绊14 / 宝具5 |
| 冠位 | 9 席 |

## 11. 跟用户沟通

- 中文回复，简洁，先给结论再给表格。
- **不要宣称「改好了」**：出图 / 指令实测过再说，附预览图和验证命令。
- 数据不确定就写「未知」；不要编名字、不要猜日期。
- 用户纠正过的规则必须原样落文档（尤其模块边界）。
- 每次上线后报告：改了什么、验证了什么、还剩什么问题。

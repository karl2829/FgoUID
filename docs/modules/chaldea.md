---
module: chaldea
title: Chaldea 阵容
status: stable
updated: 2027-01-02
code: [core/class_icons.py, core/item_icons.py, core/chaldea.py, core/teams_ui.py, core/teams_action.py, core/quest_config_card.py, commands/chaldea.py, commands/runtime.py]
tests: [tests/test_class_icons.py, tests/test_chaldea_pure.py, tests/test_teams_action.py, tests/test_teams_ui.py, tests/test_quest_config_card.py, tests/test_card_common_frame.py, tests/test_command_merge.py]
depends: []
---

# Chaldea 阵容

## 0. 30 秒摘要

- 是什么：查 Chaldea 玩家共享的周回阵容，并输出关卡配置、敌方配置和逐回合操作图。
- 给谁用：`fgo阵容` / `fgo配队` / `fgo队伍`；子入口 `fgo阵容配置` / `fgo阵容敌方配置` / `N操作`。
- 关键文件：`core/chaldea.py`（取数/解析）、`core/teams_ui.py`（阵容卡）、`core/teams_action.py`（操作卡）、`core/quest_config_card.py`（关卡配置卡）；模板 `templates/teams_card2.html`、`templates/teams_action.html`、`templates/quest_config_card.html`。
- **不要做**：把 Chaldea 数据写进 `fgo.db`；把接口失败伪装成「没有阵容」；把 `fgo阵容` 当个人快照数据；页脚自造数据来源或加说明。

## 0.1 数据来源与页脚（硬规则）

- 不读 `users/<region>/<uid>.json.gz`；阵容/操作来自 Chaldea 社区接口，关卡/敌方/掉落来自 Atlas Academy API，名称/特性/翻译表来自本地 `fgo.db`（fgo-wiki 契约）。
- 页脚**只允许**六个来源名，严格保持官方写法/大小写：`fgo-wiki`、`Atlas Academy API`、`Mooncell`、`Chaldea`、`游戏登录快照`、`游戏官网`。
- 只写卡片**实际用到**的来源；不相关的不写；**不得添加括号说明、别名或额外解释**（如「玩家上传」「JP 关卡阶段接口」）；多个来源用 `・` 连接，不用 `·`。
- 本模块三张卡的固定页脚来源：

  | 卡片 | 页脚来源 |
  |---|---|
  | 阵容卡 | `Chaldea` |
  | 关卡配置卡 | `fgo-wiki・Atlas Academy API` |
  | 阵容操作卡 | `Chaldea・fgo-wiki・Atlas Academy API` |

- 页脚格式固定：`数据来源　<来源>　｜　版权所有　TYPE-MOON / FGO PROJECT`；完整规则见 [`../CARD-STYLE.md`](../CARD-STYLE.md) §〇、[`../RENDERING.md`](../RENDERING.md) §5.1 和 `templates/README.md`。
- 卡片若要显示时间，只能标「Chaldea 数据时间」，不要标「数据截至」冒充个人快照。

## 1. 需求背景与目标

- 问题：玩家想知道当前活动最高难度本用什么队、敌方怎么配、按什么顺序出技能和卡。
- 目标：给前 3/4 队（可指定 N），每队从者/礼装/操作；支持普通/冠位双模式；无图时同一模型文字降级。
- 非目标：自动配队、计算伤害/血量、做 wiki 长文式战斗效果解析。

## 2. 前置知识

- `fgo阵容 [关卡/活动] [N]`：N=1~8，默认 4；`fgo阵容 N操作`（或回复序号）看第 N 队操作；`下一页` 翻页（30 分钟内有效）。
- `fgo阵容配置 [活动/关卡/ID]` / `fgo阵容敌方配置 [活动/关卡/ID]`：无参数时沿用上次阵容查询，否则取当前 JP 关卡；两个入口当前共用同一张关卡配置卡。
- **常驻戴冠战**简写：常规职阶 `fgo阵容 弓冠` / `fgo阵容 狂冠` 等；额外职阶 `fgo阵容 ex1冠`（额外职阶Ⅰ）/ `fgo阵容 ex2冠`（额外职阶Ⅱ），兼容 `ex1戴冠战` / `额外Ⅰ冠`。帮助卡写「常驻戴冠战」+ 下方示例 `fgo阵容 狂冠/ex1冠`，不要写「额外职阶戴冠战」。
- 活动排期以 `overrides/event_schedule.json` 为准：宽窗口 `start/end`、`aliases` 别名、`variants` 职阶变体；具体活动/关卡 ID/职阶映射由该文件与 `core/chaldea.py` 维护，**不要在本 doc 复制临时活动清单**（容易过期）。例：`fgo阵容 终章击退战 狂`。
- 数据源：Chaldea 社区阵容/操作（`api.chaldea.center` / `api.atlas.chaldea.center`）+ Atlas 关卡敌方数据（`api.atlas.chaldea.center` 的 quest phase）；本地 `fgo.db` 提供名称、技能、特性等 fgo-wiki 数据。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| 关卡/活动 | 用户参数或当前活动 | 默认当前活动最高难度周回本 |
| 队伍数 N | 用户 | 1~8，默认 4 |
| 接口数据 | Chaldea / Atlas Academy API | 队伍、从者、礼装、操作、关卡敌方 |
| 翻页状态 | 内存 | 30 分钟内有效 |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 阵容卡 | PNG/文字 | 每队一面板；普通/冠位双模式；作者/点赞/从者/礼装/御主礼装 |
| 关卡配置卡 | PNG/文字 | 4 行关卡信息、编队限制、WAVE 敌方、战利品、通关奖励 |
| 操作说明 | PNG/文字 | 关卡敌方、队伍、逐回合技能/目标/出卡/宝具；无图时同一模型文字降级 |
| 翻页/操作 | 卡片 | `下一页` 翻页；`N操作` / 回复序号查操作 |

## 5. 核心规则

### 5.1 通用

1. 默认取当前活动最高难度周回本；用户可传关卡名/关卡 ID。
2. 队伍数 N=1~8，默认 4；6 队以上 `hd` 自动改 `std` WebP（8 队 PNG 约 5.3MB）。
3. 翻页窗口 30 分钟；超过后提示重新查询。
4. 接口超时/空数据：明确提示「接口暂时不可用/没有阵容」，不返回空白图、不静默。
5. 数据只读，不写库；可缓存短时间结果。
6. 活动排期是宽窗口而非精确开放时间：`start/end` 只决定裸 `fgo阵容` 当前活动（后开优先、到期自动换下一条）；显式 `fgo阵容 <活动名> [职阶]` 按 `name/aliases/variants` 匹配，即使未到 `start` 也认名字。
7. 排期匹配到活动但上游暂无关卡 ID/数据：显式查询提示「已排期但暂无数据/ID」，裸 `fgo阵容` 返回 pending；不退回已过期常驻占位活动。
8. 自动回退 Atlas 时排除 `endedAt` 超过 400 天的常驻占位（如冠位戴冠战本体）；日服前瞻按关卡名扫描超前的非国服 JP war，兼容击退战多关卡活动。
9. 活动名 + 职阶简称（如 `fgo阵容 终章击退战 骑`）不能把职阶词当从者名拆分：`_split_quest_servant` 先检查 `parsing.parse_class_filter(最后一段)`，命中职阶就保留整串交给 `match_schedule`，避免职阶词误命中从者名导致排期变体丢失。
10. 从者名/别名多命中不再列候选：按默认项取本体（图鉴编号最小）筛选对应从者；同名多职阶也取默认本体；可用职阶/星级前缀指定其他形态。

### 5.2 阵容卡

1. **普通阵容**：所有队伍无 `grandSvt` 冠位从者；头像框内下方叠等级/技能追加 → 紧接与头像同宽的长方形礼装（`EquipFaces`，最多 1 张）→ 星级/名字；无礼装时星级/名字紧接头像；单从者只占一列。
2. **支持冠位从者**（任一队伍含冠位从者即整图切换，顶部徽标显示）：所有席位改用竖版窄立绘 `NarrowFigure`（缺失回退 `CharaGraph b@2`，再回退头像）；冠位从者蓝白冠位框 + 固定 3 张礼装槽（第 2 槽为羁绊礼装，空槽灰底「无礼装要求」）；普通从者置灰框 + 固定 1 槽。
3. 立绘框内自上而下：等级（`Lv120`）→ 技能/追加技能 → 礼装横图；满破用 `grand/ce_mb_star.png` 小图标；羁绊礼装按 `classBoardData.grandBondEquipSkillChange` 区分通常效果（羁绊礼装图标）与 50NP 效果（文字徽标 `NP`）。
4. 宝具数角标只有 5 宝用金色，低于 5 宝用普通深色。
5. 保留作者/点赞/御主礼装；视觉与旅程记录卡的冠位编队一致。

### 5.3 关卡配置卡

1. 数据统一取 **Atlas JP 关卡 phase 接口**（`fetch_quest(qid, phase, "JP")`，JP 缺失才回落 CN）；中文没有就保留日文；物品名本地 `item_names` 优先，缺了显示 `item #id`。
2. **关卡信息固定 4 行**，不足 4 格的行右侧留空：
   - 第 1 行：开始时间、关闭时间；
   - 第 2 行：推荐Lv、消费AP、羁绊、经验；
   - 第 3 行：类型、章节、地点、场地特性；
   - 第 4 行：通关后、Battle数、阶段列表。
   - **不显示关卡 ID**；已知场地特性（如 `fieldAir` → 空中）显示在「场地特性」，未知项不输出。
3. **不输出「接口附加信息」**（`extraDetail`/hashes/groups/messages 等原始字段整体去掉）；WAVE 的 `场地效果` / `开场效果` 只有接口 ID、无法翻译，直接显示 `获取失败`。
4. 编队限制 `restrictions` 显示名称、dialog/notice、类型与频率（如 `冠位编成限制 / 仅一次`）。
5. 每个 WAVE 敌方显示头像、名字、职阶、属性、Lv/HP/ATK/充能/npcId、技能名/CD、职阶被动、宝具、翻译后的特性；敌方特性隐藏内部技术项（可参战/非从者等），职阶/属性单独显示；`undead`/`ghost`/星级从者等也补中文。
6. **敌方配置排版**：默认一排 2 个；任一 WAVE 敌方数 **≥3** 时整张卡所有 WAVE 切为一排 3 个（固定 319px × 3，余位留空）；单个职阶被动 nowrap 不拆行。
7. 战利品 `drops` 按 `(type, objectId)` 聚合，期望 = Σ(`dropExpected` × `num`)，显示数量档位、样本局数；QP=objectId 1；非 item 类型与 item 同网格展示，用本地 `svt_info` 补中文名 + `Faces/f_{id}0.png` 图标（如 9770500→睿智的业火）；通关奖励读 `gifts`/`presents`/`phaseGifts`。
8. **战利品按游戏展示顺序排序**：苹果 → 兽之足迹 → 金材料 → 银材料 → 铜材料 → 秘石 → 魔石 → 辉石 → 金棋子 → 银棋子 → 五星狗粮 → 四星狗粮 → 三星狗粮 → 量子；同类别按 Atlas `dropPriority` 降序（稀有优先）。分类用 Atlas item `type`/`background`，item 元数据在 `load_model` 按需取 `/nice/JP/item/{id}` 并 7 天缓存；`build_model` 可接收 `item_meta` 以便测试。
9. 图标：素材/奖励图标优先用 Atlas item 元数据的 `icon` URL（未取到才回落 `Items/{id}.png`；如魔力棱镜 3→`Items/7.png`、QP→`Items/5.png`），所有道具图标统一用 URL 哈希缓存名 `item_<sha1(url)[:12]>.png`（`core/item_icons.py`）；敌方头像取 `svt.face` 并带 URL 摘要，缺失 `Enemys/*00.png` 时回落同组 `01.png`，仍缺用首字占位；职阶图标统一用本地 `assets/cls_<class>_silver.png`（`core/class_icons.py`，特殊/兽阶自动归一，缺图回退 `cls_unknown.png`）。
10. 特性/场地译名来自 fgo-wiki 翻译契约（运行时读已同步的 `fgo.db.trait_entities`，无 fgo-wiki 运行时依赖）；`afterClear`、关卡类型、限制类型/频率、宝具 rank/card（`なし`→无、`1`→技（蓝））中文化；敌方技能/宝具/限制原文保持日文。
11. **Atlas 不提供成段战斗效果长文**：只输出敌方技能/被动/特性等结构化信息，不做 wiki 长文解析；`drops` 为 Atlas 统计估算，不标必掉。
12. 两个命令当前共用同一张关卡配置卡；无图时 `format_text` 降级。

### 5.4 详细操作卡

1. 关卡敌方按 `stages` 全部 wave 展示：头像、职阶、名字、Lv、HP（CN 缺敌方数据回落 JP）。
2. 队伍区直接复用阵容卡（`teams_card2.html`）的队伍面板：按该队是否有冠位从者自动用普通/冠位样式（编号/作者/点赞/从者立绘与礼装槽/御主礼装）；操作图用 `.lu` 作用域注入阵容 CSS，不重复维护。
3. 操作按 `attack` 切回合；每回合显示技能图标/名称/Lv/单体目标与出卡顺序；从者统一称 **一号位/二号位/三号位**（技能/目标/出卡一致）。
4. 技能目标紧跟技能名/Lv 同行；操作者/目标头像与技能图标统一 28px；技能名过长省略。
5. **出卡目标**显示在回合头 `WAVE 回合N` 后（头像 32px、13.5px 文字胶囊），出卡行不重复；「攻击」行文案为 **出卡**；宝具/暴击用合成卡图 `assets/cards/np_{buster,arts,quick}.png` / `crit_{buster,arts,quick}.png`（`cardType` 1=arts、2=buster、3=quick），普通卡用 `card_A/B/Q.png`。
6. Chaldea actions 没有显式 wave 字段：按「回合数 vs 关卡 wave 数」推断（常见 3 wave=3 回合、1 wave=1 回合），多出的回合归最后一 wave。
7. 不计算伤害/HP 预测（载荷无模拟结果）；目标判定来自本地技能效果文字（己方单体/敌方单体），缺数据回落 Atlas functions。

### 5.5 三张 Chaldea 卡公共骨架与页脚

1. 三张模板均按 [`../RENDERING.md`](../RENDERING.md) §5.1 接入公共骨架 CSS（各模板内联复制，不引用 `templates/base_card.html`）：1080 宽 `.card` 22px 金属环 + `.inner` 20.5px、金属环外发光/内阴影、`top-gloss`、`sheen`、四角 `corner`、页眉后 `.rule` 渐变金线、正文结束 `.orn`（两侧渐隐金线 + 中间 7px 菱形）、居中 `foot.l1` 13.5px 页脚。
2. **页脚来源只能使用 0.1 的六种官方名**，按实际使用列出，不得加说明/括号/别名；多个来源用 `・` 连接；本模块固定来源见 0.1 表；操作卡页脚不再显示关卡 QID。
3. 三卡保留 `--pad-x:40px` 而非公共默认 48：阵容面板坐标基准 1000px、关卡信息 4×242px 网格、操作卡 `.lu` 固定 1000px 都按 40 设计，改 48 会挤压/裁切；头部标题 44px、眉题 13px 适配长关卡名（标题仍按全卡统一 44px）。
4. `teams_action._lineup_css()` 从 `.panel{` 提取到其后 `.foot{`（若公共 `.foot` 已前移则到 style 末尾），避免公共骨架加入后操作卡队伍样式丢失。

## 6. 实现方案

| 层 | 文件 | 说明 |
|---|---|---|
| 取数 | `core/chaldea.py` | 请求/解析/缓存/超时/排期 |
| 阵容模型 | `core/teams_ui.py` | 队伍 → 阵容卡模型；`is_grand_mode`/`display_ces`/立绘+礼装素材映射与兜底 |
| 阵容模板 | `templates/teams_card2.html` | 面板/列/礼装小图；普通/冠位双模式、`gw` 竖版立绘框、框内等级技能与礼装；公共骨架 |
| 操作模型 | `core/teams_action.py` | actions 扁平载荷 → 回合/目标/卡序/敌方/技能 |
| 操作模板 | `templates/teams_action.html` | 操作流程图；公共骨架；队伍面板 CSS 从 `teams_card2.html` 注入 `.lu` |
| 关卡配置模型 | `core/quest_config_card.py` | JP 关卡 phase → 4 行信息/限制/敌方/掉落/奖励模型；`aggregate_drops`、`parse_command_arg` |
| 关卡配置模板 | `templates/quest_config_card.html` | 4 行信息/编队条件/敌方/按游戏优先级排序战利品/奖励；公共骨架 |
| 指令 | `commands/chaldea.py::fgo_teams` / `commands/runtime.py::_teams_ops` | 参数解析、翻页、操作/配置出图与文字降级；`grand_quest` / `search_next_quests` 网络查询放到 `asyncio.to_thread`，不阻塞事件循环 |

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 默认队伍数 | 4 | 卡片高度 |
| 翻页有效期 | 30 分钟 | 内存状态 |
| 画质 | 高清 | 6+ 队转 WebP |
| 活动排期 | `overrides/event_schedule.json` | 宽窗口当前活动、别名、职阶变体；手写，不重启 |

## 8. 验证

- 测试：`tests/test_chaldea_pure.py`（解析/模型纯函数）、`tests/test_teams_ui.py`（普通/冠位模式、礼装槽、徽标、羁绊礼装 NP 标识、占位高度）、`tests/test_teams_action.py`（回合/目标/卡序/文字/复用队伍 CSS）、`tests/test_quest_config_card.py`（配置卡字段映射/掉落聚合/排序/敌方布局/图标/限制奖励）、`tests/test_card_common_frame.py`（三卡公共骨架/严格页脚来源）。
- 手工：`fgo阵容`、`fgo阵容 枪冠`、`fgo阵容 终章击退战 狂`、`fgo阵容 2操作`、`fgo阵容 下一页`、`fgo阵容 ex1冠`、`fgo阵容配置 枪冠`、`fgo阵容敌方配置 4000806`。

## 9. 已知限制与坑

- Chaldea 接口必须带 `questId`；排期只能提前识别/宽窗口，不能凭空生成关卡 ID；新活动真实 ID 需等 Atlas/日服/Chaldea 数据或人工补 `qid`。
- 操作卡不模拟伤害/血量；目标标记依赖技能效果文字/Atlas functions，缺数据可能不显示目标；wave 归属按回合数推断。
- 队伍从者/技能元数据本地 `servant_card_entities` 优先，缺项回落 Atlas skill/MC 接口（7 天缓存）；技能图标/头像/礼装/敌方头像按需下载并缓存。
- 接口偶尔超时/限流，必须明确提示；不要静默失败。
- 6 队以上必须 WebP；阵容卡模式按整张图判定（任一队含冠位从者，所有队统一切冠位样式）；冠位立绘框高度约 `w×2.8`，席位多时同步缩小。
- 翻页状态存内存，重启后失效；不把阵容数据落库，避免与 wiki 数据混淆。
- 关卡配置卡始终以 JP 接口为主（CN 缺失回落），不确定/无法翻译的字段保留日文或显示「获取失败」，不编造。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-28 | 共享 `commands/runtime.py` 的运行时 DB 更新调度调整（不再每 6 小时轮询，改发布窗口 + 兜底），本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 接入运行时 DB 自动更新（bootstrap/数据目录）与本模块共享的 `core/db.py` DB 路径选择，本模块行为未变 | 本次 |
| 2026-12-27 | 道具图标统一 URL 哈希缓存名（`core/item_icons.py`），共享 T0 预热与缓存 | 本次 |
| 2026-12-26 | `fgo阵容 <从者名>` 多命中不再列候选：统一取默认本体（图鉴编号最小，`_split_quest_servant` 同步单 ID），不再按同名合并多 ID 或输出候选列表 | 本次 |
| 2026-12-25 | 共享 `commands/runtime.py` 新增羁绊户口从者反查分支，本模块行为未变 | 本次 |
| 2026-12-23 | 共享 `commands/runtime.py`/卡池数据读取更新（特殊池可获得名单字段），本模块行为未变 | 本次 |
| 2026-12-22 | 职阶图标统一：阵容/阵容操作/关卡配置的职阶图标改从根 `assets/cls_*` 读取并走 `core/class_icons.py`；不再依赖 `card/assets/{class}_*.png` | 本次 |
| 2026-12-18 | 文档同步：公共骨架不再引用 `base_card.html`；标题统一 44px（原 30px 描述已旧） | 本次 |
| 2026-12-18 | 页脚亮度/字号统一提亮（#8E9CB0） | 本次 |
| 2026-12-18 | 共享阵容卡：作者文字 12→13px（颜色提亮）、从者星级 14→15px（字距 1.2px） | 本次 |
| 2026-12-18 | 阵容/关卡配置/操作卡统一标题 44px、内边距 40、bleed 40（原 26，外边距对称） | 本次 |
| 2026-12-18 | 三张 Chaldea 卡接入公共骨架（外框/四角/金线/orn/居中页脚）；页脚来源严格限六种官方名，多来源用 `・`；关卡配置卡固定 4 行信息、游戏顺序战利品、敌方 ≥3 切三列、非 item 掉落解析、图标/头像缓存修正；操作卡页脚去 QID | 本次 |
| 2026-12-17 | 新增 `fgo阵容配置` / `fgo阵容敌方配置` 与 `N操作` 详细操作图；操作图复用阵容面板并改为「一号位」+合成卡图 | 本次 |
| 2026-12-17 | 阵容卡明确普通/冠位双模式、礼装固定槽位、羁绊礼装 NP 标识、5 宝金色角标 | 本次 |
| 2026-12-12 | 冠位戴冠战支持额外职阶Ⅰ/Ⅱ（`ex1冠`/`ex2冠`） | 本次 |
| 2026-12-08 | 建立模块文档（P1） | 本次 |
| 2026-12-18 | 帮助卡文案校正：`额外职阶戴冠战` → `常驻戴冠战`，示例改为 `fgo阵容 狂冠/ex1冠`；补模块规则说明与测试 | 本次 |
| 2026-12-19 | 共享 `__init__.py` 新增素材掉落命令，Chaldea 阵容逻辑未变 | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/chaldea.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | `_teams_for()` 的 `grand_quest` / `search_next_quests` 网络查询移入 `asyncio.to_thread`，修复阵容查询阻塞事件循环 | 本次 |
| 2026-12-22 | 共享 `commands/runtime.py` 的 `usv_raw` 多副本合并修复（`core/usv.py`），本模块行为未变 | 本次 |
| 2026-12-29 | 共享 `commands/runtime.py` 登记账号密码网页登录 handler（`fgo_password_login`），登录同步支持无 bot；本模块行为未变 | 本次 |
| 2026-12-31 | 共享 `commands/runtime.py` 支持读取上一年度年卡；本模块行为未变 | 本次 |
| 2027-01-02 | 共享文件仅同步字段语义注释（首次遭遇≠获得时间，runtime/account_card/year_rebuild），本模块业务行为未变 | 本次 |

---
module: profile
title: 个人数据
status: stable
updated: 2027-01-03
code: [core/class_icons.py, core/item_icons.py, core/account_card.py, core/collection_card.py, core/bond_list.py, core/bond_list_card.py, core/servant_levels.py, core/servant_levels_card.py, core/item_list.py, core/item_list_card.py, core/quest_clear.py, core/quest_clear_card.py, core/servant_material.py, core/servant_material_card.py, templates/servant_material_card.html, core/player_identity.py, core/coins_card.py, core/daily.py, core/daily_card.py, core/grand_view.py, core/usv.py, core/nickname.py, commands/profile.py, commands/runtime.py]
tests: [tests/test_master_avatar_fallback.py, tests/test_item_icons.py, tests/test_class_icons.py, tests/test_account_model.py, tests/test_bond_list.py, tests/test_bond_card_pages.py, tests/test_servant_levels.py, tests/test_servant_levels_card.py, tests/test_item_list.py, tests/test_item_list_card.py, tests/test_quest_clear.py, tests/test_quest_clear_card.py, tests/test_servant_material_card.py, tests/test_servant_material_plan.py, tests/test_usv_raw.py, tests/test_personal_identity_cards.py, tests/test_grand_view.py, tests/test_grand_tolerance.py, tests/test_nickname.py, tests/test_daily.py]
depends: [login-import, wiki-data]
---

# 个人数据

## 0. 30 秒摘要

- 是什么：个人账号的「档案 / 周常 / 硬币 / 图鉴 / 我的羁绊」卡片；V1 新增「我的从者 / 我的百级从者 / 我的道具」。
- 给谁用：
  - `fgo档案`（别名 `fgo我的档案`、`fgo御主档案`；**不支持裸 `fgo我的`**，避免与多条 `我的…` 指令冲突）
  - `fgo周常`（别名 日常 / 状态 / 待办 / 月常）
  - `fgo我的硬币`（旧别名 `fgo硬币`）
  - `fgo我的图鉴`（旧别名 `fgo图鉴`）
  - `fgo我的羁绊`
  - `fgo我的通关`（别名 `fgo我的副本` / `fgo我的free本`）
- V1：`fgo我的从者` / `fgo我的百级从者`（见 5.7）；`fgo我的道具`（见 5.8）；`fgo我的通关`（见 5.9）。
- 从者素材规划：`fgo从者素材规划 <从者>` / `fgo<从者>素材规划`（见 5.10；公共版在 `wiki-data`）。
- 关键文件：`core/account_card.py`（档案）、`core/daily.py` + `daily_card.py`（周常）、
  `core/coins_card.py`（硬币）、`core/collection_card.py`（图鉴）、
  `core/bond_list.py` + `bond_list_card.py`（我的羁绊）；
  `core/quest_clear.py` + `quest_clear_card.py`（我的通关）；
  `core/servant_material.py` + `servant_material_card.py`（素材规划）。
- **不要做**：把「我的羁绊等级」和「羁绊加成礼装」混在一起（后者是 bond-bonus 模块）；
  把 `fgo羁绊户口`、`fgo待强化`、`fgo阵容` 算进本模块（前两个是公共 wiki，最后一个是 Chaldea）。

## 0.1 数据来源边界（本模块 = 个人数据）

本模块与 [抽卡记录](gacha-history.md)、[数据汇总](summary.md) 是全插件**仅有的 3 个读登录快照的模块**。
本模块已上线功能与 V1 功能，全部来自 `users/<region>/<uid>.json.gz` 的 `model` / `meta` + `fgo.db` 索引，
不读 Chaldea，也不读 `bond_bonus` 的条件判定。

| 功能 | 读什么 | 不读什么 |
|---|---|---|
| 2026-12-23 | 共享 `account_card.py` 的卡池类型/特殊池来源判定同步；档案/年度记录字段不变 | 本次 |
| `fgo档案` | 快照基础字段 + 抽卡统计 + 冠位 | Chaldea |
| `fgo周常` | `meta.daily` / 快照任务字段 | 公共 wiki 活动结构（仅做名称映射）|
| `fgo我的硬币` | 快照硬币字段 | Chaldea |
| `fgo我的图鉴` | `meta.coll_raw` / `usv_raw` + `servant_entities` | `bond_bonus` |
| `fgo我的羁绊` | `meta.bonds` + `meta.bonds_exceed`（`friendshipExceedCount`） | `bond_bonus` / `bond_bonus_svt` |
| `fgo我的从者` / `fgo我的百级从者`（V1）| `meta.usv_raw` 的 `lv` + `servant_entities` | Chaldea / `bond_bonus` / 灵基保管室 |
| `fgo我的道具`（V1）| `meta.items_raw` + `item_names`（名称/类型/图标）+ `model.base` 的 `userGame` 货币字段 | Chaldea / `userSvtCoin` / 礼物箱 |
| `fgo我的通关` / `fgo我的副本` / `fgo我的free本` | `meta.quest_clear`（同步时从 `rep.userQuest` 提取前 20）+ `quest_names` | Chaldea / 实时游戏接口 |
| `fgo从者素材规划` / `fgo<从者>素材规划`（2026-12-25）| `meta.items_raw` + `model.base.qp` + `fgo.db.servant_materials` / `item_names`（公共：wiki-data）| 不自动刷新、不写快照；未绑定/旧档缺道具数据回退公共版 |

## 1. 需求背景与目标

- 问题：玩家想快速看账号进度、图鉴缺口、羁绊等级、硬币排行。
- 目标：所有分母/分子口径可追溯，和游戏内显示/Chaldea 对得上。
- 新增需求（2026-12-25）：档案卡移除「通关一览」，独立卡片展示用户通关次数前 20 的副本（从高到低）。
- 新增需求（2026-12-25）：从者素材规划——在公共素材需求上叠加本人持有道具与 QP，按当前格子所需标绿/红；未绑定或旧档缺道具数据时回退公共版并提示。只比较，不模拟消耗、不写快照。
- 非目标：替代游戏内图鉴；记录每一只副本（见 DATA-RULES）。

## 2. 前置知识

- 快照字段：`userSvt` / `userSvtCollection`（`totalGetNum`/`getNum`）、`meta.bonds` + `meta.bonds_exceed`、硬币数据；道具来自 `userItem`（同步落 `meta.items_raw`）和 `userGame` 的货币字段。
- 道具主数据：`item_names`（CN 名称优先、JP 名兜底、`type`、`icon`）；图鉴编号：`servant_cno`；五星分母：`servant_entities` + 进度。
- 术语见 [`../GLOSSARY.md`](../GLOSSARY.md)。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| 账号模型 | `userprofile.load(uid)` | 从者/图鉴/羁绊/硬币 |
| 从者主数据 | `servant_entities`（`cn_released=1`）| 星级/职阶/卡池类别 |
| 图鉴编号 | `servant_cno` | 排序与展示 |
| 从者等级 | `meta["usv_raw"][sid]["lv"]` | 当前 box 的 `userSvt`；不含灵基保管室 |
| 持有道具 | `meta["items_raw"]` | 本次同步/导入的 `userItem`，只存 `num > 0` |
| 货币/资源 | `model["base"]` | `userGame` 的 `freeStone`/`chargeStone`/`qp`/`mana`/`rarePri`，作为虚拟道具并入 |
| 道具主数据 | `item_names` | 道具名称（CN 优先/JP 兜底）、`type` 分类、`icon` 图标 URL |
| 通关副本 | `meta["quest_clear"]` + `quest_names` | 同步/导入时存前 20（questId/clearNum）；查询时补名称/类型/章节 |
| 从者素材需求 | `fgo.db.servant_materials` + `item_names` | 公共 wiki 的灵基/技能/追加技能阶段与 QP；由 `wiki-data` 同步 |
| 设置 | 数据进度 / 画质 / 图片开关 | 分母、图片质量与文字降级 |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 档案卡 | PNG/文字 | 御主信息 + 抽卡统计 + 图鉴进度 + 评级 |
| 图鉴卡 | PNG/文字 | 5★/4★ 头像网格，已获得/未获得/不可获得；右上角数据时间 |
| 我的羁绊 | PNG/文字 | 按羁绊等级分行，默认 ≥10；右上角数据时间 |
| 我的从者 / 我的百级从者（V1 设计稿）| PNG/文字 | 按 120 / 101–119 / 100 分节，默认只展示 100+；右上角数据时间 |
| 我的道具（V1）| PNG/文字 | 按道具类型分组展示数量大于 0 的道具：图标 + 名称 + 数量；右上角数据时间 |
| 硬币卡 | PNG/文字 | 从者币排行或单个从者 |
| 周常卡 | PNG/文字 | 通用 1080 卡骨架；御主 7 格 + 本周任务逐条完成状态 + 本月 3 格 |
| 我的通关卡 | PNG/文字 | 按通关次数从高到低展示前 20 个副本；类型标签/章节/次数；前 3 名排名徽章 |
| 从者素材规划卡 | PNG/文字 | 公共版四段素材表 + 本人持有（按当前格需求绿/红）；顶部身份条与个人道具数据时间；未绑定/旧档缺道具数据回退公共版并提示 |

## 5. 核心规则

### 5.1 档案

- 内容：御主名/等级/御主礼装/连续登录/总抽数/福袋次数/五星数/图鉴进度/欧非评级。
- 昵称颜色标记（`[g]` 金色 / `[FFC0CB]` 十六进制）解析成颜色，标记本身不显示（`core/nickname.py`）。
- 通用御主身份入口：`core/player_identity.py` 提供 `name_plain()` / `name_html()`（昵称解析 + 清理尾部空白）、`master_face_for()` / `master_figure_for()`、`build()`；新卡片统一走这里，不要各自拼 `nickname`。旧档缺 `gender` 默认男主头像/半身像，不编造性别。
- 冠位助战 **9 席一排竖卡**（档案卡与旅程卡共用 `cards_html_board()`，不再用紧凑版；
  见 [summary.md](summary.md) 与 `docs/CARD-STYLE.md`）：
  固定 9 席 = 常规七骑每职阶 1 席 + EX 特殊职阶合计 2 席；EX 池共享两席，
  **不再固定 EX1 / EX2 各一席**，`grand_slot_of` 将所有 EX 职阶归入 `"ex"`；
  模型构建与渲染前都走 `normalize_slots`：先丢弃旧模型 `empty=True` 占位、再分配
  常规席和 EX 两个席位、最后补缺少的卡背，避免旧「ex1 空占位 + 两骑 ex2」挤出
  第 10 席另起一行；玩家撤下某冠位后残留的空记录（`svtId=0` / 空职阶空名）在
  `account_card` 构建时跳过，`normalize_slots` 也会过滤，缺少的席位只渲染对应卡背
  （不出现问号职阶 / Lv.0 / 第 10 席）；
- 冠位卡背分层（2026-12-30）：每席先铺对应席位的冠位卡背（常规七骑按 `slot` 用
  `grand_<class>_select.png`，EX1/EX2 用 `grand_extra_class_select.png` / `_b.png`），再叠从者立绘、
  职阶图标/宝具/等级与礼装。无冠位从者时整席只显示卡背；有从者但礼装缺失/不全时，缺失礼装槽
  显示该卡背对应区域的裁切，已有礼装与从者立绘覆盖在卡背之上；
- 档案卡与旅程卡共用 `core/grand_view.py::cards_html_board()` 与 `BOARD_CSS`：两个模板都放
  `{{GRAND_CSS}}` 占位，由各自的渲染入口注入，改一处两端生效；
- 竖卡版式：左上角 Atlas 冠位职阶图标（`grandcls_{id}.png`）、右上角宝具数、
  等级金色居中在礼装上方、3 行礼装横向小图标；不显示职阶大徽记/技能/生命攻击。
- 五星图鉴分母：CN 可获得 5★（剔除「不可获得」和 enemyCollectionDetail）；2026-12 为 185。
- 评级：出货率 ÷ 1% → 冠位欧皇…终局非酋，样式取 `core/rating.py::style`（与群排行同表；普通纯色，冠位橙红→金渐变；记录卡评级与百分比同一外层元素）；档案卡的评级和出货率统一用该样式。
- 纯抽卡口径：分子扣福袋五星和自选/赠送（历史修正 `NON_GACHA_FIVE=4`）。
- **档案固定资源图标**：模板写 `item_<道具id>.png`，渲染时由 `item_icons.asset_for_id(id)` 按 `item_names.icon` 的 URL 换成哈希缓存名。魔力棱镜必须用**道具 id 3**（图标 URL `Items/7.png`），不能用图标文件号 7（id 7 是圣晶石，图标 URL `Items/6.png`）；固定资源清单 `account_card._PROFILE_ICON_IDS` 与 `hot_assets.PROFILE_ITEM_IDS` 同步包含 3，不包含 7。

> 2026-12-25：档案卡不再显示「通关一览」TOP5（原前 3 名排名徽章一并移除），改由独立指令 `fgo我的通关` / `fgo我的副本` / `fgo我的free本` 展示，见 5.9。

### 5.2 图鉴

- 分母 = `servant_entities WHERE cn_released=1 AND rarity IN (5/4) AND gacha != 'enemyCollectionDetail'`，
  **包含**「不可获得」NPC（显示灰格）。
- 持有数 = `coll_raw`/`usv_raw` 的 `max(totalGetNum, getNum)`；玛修/赠送从者按 1 兜底。
- 排序：`servant_cno.cno` 倒序（新实装在前）。
- 顶部身份条：96px 中意从者头像 + 27px 御主名 + 18px UID；`144/192 · 收集率` 放在身份条下面，之后用 `.rule` 金线隔开正文头像墙。
- 100 项以上 hd PNG 会到 8MB+ → 自动 WebP。

### 5.3 我的羁绊

- 数据：`meta["bonds"]`（同步时存的羁绊等级 `userSvtCollection.friendshipRank`）与 `meta["bonds_exceed"]`（`userSvtCollection.friendshipExceedCount`，喂梦火突破次数；官方登录响应确有该字段）。**普通从者羁绊上限 = `min(16, 10 + friendshipExceedCount)`**，例如杀狐 11 级、`friendshipExceedCount=2` → `11/12`；**玛修（800100）按 `min(16, 5 + friendshipExceedCount)`**（官方响应里以 5 为基数；实测 count=8 时游戏为 13/13，避免显示成 13/15 或 13/14）。
- 版式：按羁绊等级分行（15→1），默认只看 ≥10；说明行放在身份条下方，不再放页眉/右上角。
- **头像右上角徽章**：每个头像显示 `当前羁绊/上限`（如 `11/12`、`14/14`、`10/10`；`全部` 模式下低羁绊也显示 `5/10`），字号随头像尺寸自适应；旧档未存 `bonds_exceed` 时只显示当前等级，不猜上限，刷新后补全。
- **羁绊未满统计**：卡片 `羁绊 10+` 标签后紧跟「羁绊未满 N 位」，统计**当前展示列表**（默认只列羁绊 10+；`全部` 模式列所有有羁绊记录的从者，均受 200 展示上限与职阶筛选约束）中，上限已知且 `rank < rank_max`（未达到该从者当前羁绊上限，如 `11/12`、`10/12`）的从者：
  - 默认模式：只统计羁绊 ≥10 的未满从者（如杀狐 11/12）；低于 10 的不计入；
  - `全部` 模式：列出的所有羁绊等级都参与，例如 5/10、9/10 也算未满；
  - `10/10`、`14/14`、`15/15` 算已满不计数；旧档缺 `bonds_exceed` 的从者上限未知，不猜也不计入；文字版同步带出该统计。
- 头像自适应：`shown<50` 100px/9 列；`50–99` 86px/10 列；`100–199` 74px/12 列；`≥200` 64px/13 列。
- 上限 200 骑；超过时只展示前 200，并在内容末尾提示「另有 N 骑未展示」，不再显示固定操作说明。
- 身份条与「我的从者」一致：96px 中意从者头像 + 27px 御主名（`core/nickname.py` 解析颜色）+ 18px 游戏 UID；不显示中意从者名。
- chips 与身份条同一行右对齐；身份条下留 26px 放说明行，再进羁绊分节。
- 通用装饰：外框/内框、top-gloss、sheen、四角 `.corner`；内容结束 `.orn` 金线+菱形后接页脚。
- 头像 >40 张 hd 改 WebP。

### 5.4 硬币

- `fgo我的硬币`（旧别名 `fgo硬币`）：从者币排行或单个从者详情（`core/coins_card.py`）；排行前 3 名用 `assets/rank_1~3.png` 金/银/铜徽章（36px），4 名起文字数字。
- 顶部身份条：96px 中意从者头像 + 27px 御主名 + 18px UID；不显示中意从者名。
- 数据来自快照硬币字段，缺就显示未知。

### 5.5 周常

- `fgo周常`（别名 日常/状态/待办/月常）：御主信息 + 本周御主任务 + 本月兑换/圣杯铸造；
  不再只显示圣杯铸造、礼物箱、职阶星图、连续登录。
- 数据来自登录快照；缺字段显示「未知」，不猜；只读，不写库。
- **本周集合定位（2026-12-21）**：`weekly_sets` 历史表最后真实带日期的是 100490
  （2026-12-07~13），100491 之后是 2038 占位值；`core/daily.py::current_weekly_set`
  先用真实时间窗，没有则以最近真实周为锚点按「每 7 天 id+1」推算（2026-12-21
  对应 100492），id 空档再用快照任务 id 交集兜底。找不到当前集合时返回空，不猜任务名。
- **完成判定（2026-12-21）**：`userEventMission` 只含已完成条目的旧响应保持
  “出现即完成”；带 `clearFlag` 的按标记判断；带 `progress/maxProgress` 的只有
  达到上限才算完成，未完成条目必须保留为未完成。每项写入 `tasks`（id/name/done/progress），
  并保留 `done_names`/`todo` 兼容旧档。`weekly_status` 校验当前周集合 id：
  不是本周（stale）或缺失（missing）时文字/图片只提示「请发 fgo刷新 后查看」，
  **绝不能显示「本周任务已全部完成」**。
- **卡片版式（2026-12-21）**：通用 1080 卡骨架（`templates/daily_card.html`：
  金属外框/内框、sheen、四角、金线、星点主题层、`.orn`、居中页脚），信息分四层：
  1. **身份条**：昵称/UID + 等级/COST/连续登录/好友/礼物箱（不再 7 个同权重小方盒）；
  2. **本周驾驶舱**：大号完成数 `done/7` + 状态胶囊 + 7 个编号进度节点（已完成金填/未完成空心）
     + 剩余任务与完成度 + 圣晶片进度条；
  3. **任务逐条**：已完成金勾+绿标，未完成暖橙左描边+空心圆+橙标，带进度 mini bar；
  4. **本月兑换**：呼符/梦火/圣杯铸造统一为图标+数量+等分进度点+状态标签+口径副文。
  缺失/过期显示警示面板；文字版同样逐条输出 `✓/○` 与 `未完成 N 条（已完成 x/7）`。
- 所有 PNG 右上角显示「生成日期 + 数据截至 YYYY-MM-DD HH:MM」；超过 24 小时变琥珀色
  （`core/card_time.py`）。

### 5.6 用户数据位置

本模块只读 `data/FGOUID/users/<region>/<uid>.json.gz`（`model` + `meta`），不写 `fgo.db`；
详细抽卡记录在同文件 `meta.sync.hist`。公共数据在只读的 `data/fgo.db`。

### 5.7 我的从者 / 我的百级从者

> 已实现：两条指令同输出；只查 100+；最多 100 位；只读当前 box。

**指令**

- `fgo我的从者`
- `fgo我的百级从者`
- V1 两条指令输出相同：**只展示 100–120 级**；`我的百级从者` 是显式别名。
- V1 不接受参数；多余文字回用法提示，不静默忽略。
- 个人数据 `我的*` 全部是独立精确指令；**裸 `fgo我的` 不再作为档案别名**（`我的档案`/`我的羁绊`/`我的从者`/`我的硬币` 等都很长，统一用完整词），不再靠长命令优先级抢。

**数据**

- 只读 `meta["usv_raw"]`：`userSvt` 当前 box 的 `svtId` / `lv` / `limitCount`。
- **不读** `userSvtStorage`（灵基保管室）；同一 `svtId` 多行时取最高 `lv` 合并。
  同步落盘 `meta["usv_raw"]` 时走 `core/usv.py::merge_rows`：`createdAt` 取最早有效值、
  `treasureDeviceLv1` 累加、`lv` 取最高，不会按行序把高等级副本覆盖成低等级；
  另落 `np_max`（单只最高宝具等级，满宝=5，不是累加）与 `np_lv`（最高宝具副本的等级，
  同宝具取等级最高），供年度从者展示。2026-12-22 / 2026-12-28 前同步的旧档仍是旧合并结果，
  需发一次 `fgo刷新` 重建 `usv_raw`。
- 名称/职阶/星级/图鉴号来自 `servant_entities`（`cn_released=1`）+ `servant_cno`。
- `lv` 缺失/0 → 跳过；`lv < 100` → 默认不展示；`lv > 120` 按 120 处理。
- 库里查不到的 `svtId`（新从者未同步）跳过，并在模型里记 `unmatched` 数。
- `meta["usv_raw"]` 不存在 → 提示「从者数据还没同步，发一次 fgo刷新」。

**分节与排序**

| 节 | 条件 | 节内排序 |
|---|---|---|
| `120 级` | `lv == 120` | 职阶顺序 → 稀有度降序 → 图鉴号/名字 |
| `101–119 级` | `101 <= lv <= 119` | 等级降序 → 职阶顺序 → 稀有度降序 → 图鉴号/名字 |
| `100 级` | `lv == 100` | 职阶顺序 → 稀有度降序 → 图鉴号/名字 |

- 空节不显示。
- 职阶顺序沿用 `bond_list.CLS_ORDER`：剑→弓→枪→骑→术→杀→狂→盾→裁定→复仇→月癌→他人格→降临→伪装→兽。
- 默认最多 100 位；超过时按上述排序取前 100，并记 `capped`，卡上提示「只展示前 100 位」。
- 计数仍按全量 `100+` 统计，不因截断变小。

**卡片**

- 复用 `templates/bond_list_card.html` 的视觉语言，新建 `templates/servant_levels_card.html`；不改羁绊卡。
- 页眉：`F G O U I D ／ 我 的 从 者` + 标题 `从者等级`；右侧只留 `数据截至 YYYY-MM-DD HH:MM`（`card_time.labels`，超 24h 琥珀色），不显示等级区间。
- 顺序：标题 → 身份条（96px 中意从者头像 + 27px 御主名 + 18px UID；暂不显示中意从者名）与 chips 同一行（chips 右对齐）→ **留 26px 空白** → 说明行「按等级分节 · 同等级按职阶排序」（chips 已显示 120/101–119/100 计数）→ 分节；身份条与规则/内容模块用空白分隔。
- 不显示底部「默认只显示 100 级及以上…」说明行。
- chips：`持有 N 位`、`百级 N 位`、`120 N 位`、`101–119 N 位`、`100 N 位`、`最高 Lv.120`。
- 节标题：`120 级` / `101–119 级` / `100 级` + 该节人数；9 个头像一行手工切行（不用 `flex-wrap`）。
- 每个头像 100×100：左上角职阶图标（按星级配色），右上角 `Lv.120` 等级徽章，底部名字；名字超宽单行省略。
- 职阶图标统一走 `core/class_icons.py`：`BeastEresh` 等兽阶归 `beast`，未知/未定位用 `cls_unknown.png`；头像墙金/银/铜 = `assets/cls_<class>` / `_silver` / `_bronze`。
- 通用装饰：外框/内框、top-gloss、sheen、四角 `.corner`；内容结束 `.orn`（金线+菱形）后再接页脚。
- 页脚：`数据来源　游戏登录快照・fgo-wiki　｜　版权所有　TYPE-MOON / FGO PROJECT`。
- 无 100+ 从者：文字提示「还没有 100 级及以上的从者」；不强行出空卡。
- 头像 >40 张时 hd 改 `std` WebP（同羁绊卡）。

**文字降级**

```
我的从者（百级及以上）12 位
120 级｜A、B
101–119 级｜C（Lv.119）、D（Lv.105）
100 级｜E、F
```

**边界（已确认）**

1. `fgo我的从者` 与 `fgo我的百级从者` 同输出，两条都保留。
2. V1 不提供 `全部` / 职阶筛选 / 等级筛选；只查百级及以上。
3. 只读当前 box，不读灵基保管室；同一从者多副本取最高等级。
4. `lv > 120` 按 120 处理；`lv` 缺失/0 跳过。
5. 最多 100 位，超出截断并提示；不自动分页。
6. 查不到的 `svtId` 跳过并计数，不猜名字/职阶。
7. 同等级按职阶顺序；职阶内按稀有度降序、图鉴号/名字。
8. 大图 >40 头像自动 `std` WebP；不另做分页。

**验收**

- 模型 fixture：`120 / 119 / 105 / 100 / 99 / 0 / 重复 svtId` → 只出 3 节，重复取最高，99/0 不出现。
- 排序 fixture：同等级不同职阶按 `CLS_ORDER`；101–119 内先按等级降序。
- 指令：`fgo我的从者`、`fgo我的百级从者` 都出图；无快照/无 `usv_raw`/无 100+ 分别给对应提示；多余参数给用法。
- 卡片：3 节标题、等级徽章、数据截至、页脚；9 个一行；无占位符残留。
- 文字降级：不出图时内容与图片同源。
- 测试：新增 `tests/test_servant_levels.py`、`tests/test_servant_levels_card.py`；`bash tools/test.sh` 全绿；`python3 tools/check_docs.py` 通过。
- 手工：清 `cards/*.img` 后跑两条指令，核对 120/101–119/100 分节和同等级职阶顺序。

### 5.8 我的道具

**指令**

- `fgo我的道具`：查看本人登录快照中持有数量大于 0 的道具；只能查绑定账号，私聊/群聊入口同个人数据其它指令。
- V1 不接受参数；带多余文字返回用法，不静默忽略。
- 文字/图片开关跟随 `fgo设置图片`：图片关闭或渲染失败时走文字版；数据缺失给明确提示，不画空卡。

**数据来源与落盘**

- 同步/导入时（`commands/runtime.py::_extra_meta`）把 `rep.userItem` 落到 `meta["items_raw"]`：
  - 只保存 `num > 0` 的道具，格式 `{ "itemId": num }`，键为字符串、值为整数；
  - 同一 `itemId` 出现多行取最大 `num`（不累加，避免重复行翻倍）；非法条目跳过；
  - `meta["items_raw"] = {}` 表示已同步且没有数量大于 0 的道具；字段缺失表示旧档未同步。
- **数据范围（全量）** = `meta.items_raw` 全部道具 + `model.base` 中的 `userGame` 货币/资源；展示层只输出 4 个分组（`VISIBLE_GROUPS`）：货币与资源 / 消耗品 / 兑换与选择券 / 强化素材；从者硬币、活动与道具、未收录、未知 type 与 `rpAdd` 不展示、不计入 chips：
  - `QP`（道具 id 1）← `base.qp`；
  - `圣晶石（免费）`（id 2）← `base.free_stone`；
  - `圣晶石（付费）`（id 6）← `base.charge_stone`；
  - `魔力棱镜`（id 3）← `base.mana`；
  - `稀有魔力棱镜`（id 18）← `base.rare_pri`。
  - `userGame.stone` 是免费+付费总数，**不单独再显示**，避免与免费/付费重复；
  - 同一 id 同时来自 `userItem` 和上述货币字段时，以 `userGame` 货币字段为准覆盖数量，不重复成两行；
  - 合并后再次过滤 `num > 0`（落实“只展示数量大于 0 的道具”）。
- V1 暂不并入 `userSvtCoin`（独立从者硬币数组）、礼物箱、AP/御主经验/好友栏位等非道具字段；如游戏持有道具一览还含其它字段，确认后另行增补/剔除。
- 旧档没有 `meta["items_raw"]`：提示「道具数据还没同步（这是新加的字段）。发一次 fgo刷新 就有了（或重新 fgo登录 / fgo导入）」，不拿 `model` 的部分资源假装全量。
- 展示前按 `item_names.ended_at`（fgo-wiki `material_drops.json` 的 Atlas `endedAt`）过滤**已到期**的道具：`0 < ended_at < 当前时间` 即不展示；`0` 或 2038 永久哨兵 `2145888000` 视为无到期。旧快照不改写，过期判断在渲染时实时生效。
- **同名多版本合并**：已过期版本过滤后，同一展示分组内同名道具（如灵脉石、占星茶壶的不同活动 ID）合并为一行，数量相加；代表条目取剩余版本中到期最晚者（`ended_at` 较大，便于稳定复用图标/ID）。例如占星茶壶 2026-12 与 2027-01 两版同时有效时显示合并数量。

**限时任务道具判明**

- `item_names.type = "rpAdd"` 为限时任务回复道具（黄金饭团、力量饭团、勇气/黄金吉备团子等），官方明细均为活动限时道具，已全部过期；展示层按 `HIDDEN_TYPES = {"rpAdd"}` **直接不展示**，不靠道具名硬编码。
- 其他类型仍按上述 `ended_at` 过期规则统一过滤，例如旧版灵脉石、旧版占星茶壶会先被移除，剩余的当前版本再合并；同组隐藏类型还有从者硬币（`svtCoin`/`exchangeSvtCoin`）、活动与道具（`eventItem`/`eventPoint` 等）、未收录及未知 type。

**名称、图标、分类**

- 名称查 `item_names.id = itemId`：`name`（CN）优先，空则 `name_jp`，再空则 `未收录道具 #ID`；id 2/6 分别显示 `圣晶石（免费）` / `圣晶石（付费）`。
- 图标取 `item_names.icon` 的实际 URL（**不能自行拼 `Items/{id}.png`**：魔力棱镜 id 3 用 `Items/7.png`、圣晶石/魔力棱镜等特殊物品、从者币用 `Coins/...`）；统一用 `core/item_icons.py::cache_name(url)` 生成 `item_<sha1(url)[:12]>.png`，所有卡共用同一缓存名，避免同一 URL 多份缓存；下载失败/无 icon 用占位，不允许空 `<img src="">`。图标来源为 Atlas URL 时通过渲染层 `extra_images` 注入。
- 圣晶片 id 11 的官方 icon 被活动改成「2倍!!」宣传图，展示时**改用 id 16 的图标**（`ICON_ID_ALIAS`；表里没有 16 时回退 11）。
- 展示分组由官方 `item_names.type` 映射（`TYPE_GROUP`），固定顺序：**货币与资源 → 消耗品 → 兑换与选择券 → 强化素材**（强化素材最下面）；**从者硬币、活动与道具、未收录以及未映射 type 不展示**；`rpAdd` 限时任务道具不展示。
- 组内按重要度/道具类型排序：
  - **货币与资源**：圣晶石（免费/付费）→ 圣晶片 → 呼符 → 稀有魔力棱镜 → 魔力棱镜 → 纯净棱镜 → 纯净棱镜兑换库存重置券 → 其余（量子、友情点、无记名灵基、风暴罐、巡灵之叶等，顺序固定即可）。
  - **消耗品**：黄金果实 → 白银果实 → 赤铜果实 → 青铜果实 → 灵脉石 → 占星茶壶（`friendshipUpItem`）→ 其余（续关/战斗道具等）；`rpAdd` 不展示。
  - **强化素材**：按种类分桶，再按金/银/铜与职阶排序，最后其他杂项：
    1. 固定最前：圣杯（7999）→ 圣杯之滴（7998）→ 传承结晶（6999）→ 迦勒底梦火（1000）→ 大梦火（1001，若有）；
    2. 兽之足迹：本尊（2000）→ 各职阶（2000 变体 2101–2109，职阶顺序 **剑→枪→弓→骑→术→杀→狂→EX1→EX2**）；
    3. 回溯罗盘（70）→ 纹章开启器/移除器（5000–5003）→ 火炬（新星/明星/极星，51–53）；
    4. 金素材 → 银素材 → 铜素材（普通素材按 `background` 金/银/铜；同色按官方 `priority` 升序）；
    5. 金秘石 → 银秘石 → 铜秘石（官方名：秘石/魔石/辉石，按 `background` 金/银/铜；同类按职阶顺序）；
    6. 金棋子 → 银棋子（金像/银棋，按 `background` 金/银；同类按职阶顺序；铜棋子若未来存在同桶）；
    7. 各职阶回归沙漏（71–79，按职阶顺序 **剑→枪→弓→骑→术→杀→狂→EX1→EX2**）；
    8. 其他杂项（星冠结晶、星光之砂等未归类素材，按 `priority` 升序）。
  - **兑换与选择券**：按 `itemId` 升序。
- 后续调整展示分组/顺序只改 `core/item_list.py` 的 `VISIBLE_GROUPS` / `GROUP_META` / 排序函数并记录到本文件，**不改已存快照，用户不必重新同步**。

**展示与排序**

- 图片卡：1080 宽暗金通用骨架；顶部标题 `我的道具` + 右上角 `数据截至 YYYY-MM-DD HH:MM`（`saved_at`，超 24h 琥珀）；身份条复用 96px 中意从者头像 + 26px 昵称（`nickname` 颜色解析）+ 18px UID；不显示中意从者名。
- 摘要：`共 N 类 · M 种道具 · 仅数量 > 0`（数量不跨种类相加，避免 QP 与道具相加无意义）；已去掉卡片里的 scope 说明行，摘要下直接进入分类。
- 每个分类一节：分类标题 + 该类 `K 种`；每项显示图标、名称、数量（千分位逗号）；4 列网格排布，名称过长最多两行省略，数量不截断。
- V1 单张长图**全量展示、不截断、不分页**；若后续实测道具过多导致图片过长，再确认是否加分页。
- 页脚固定：`数据来源　游戏登录快照・fgo-wiki・Atlas Academy API　｜　版权所有　TYPE-MOON / FGO PROJECT`。
- 文字降级：同一模型按分类分段输出 `分类：名称 ×数量、...`，全量不截断；无道具时回「当前没有数量大于 0 的道具。」；无 `items_raw` 只提示刷新，不出空图。

**边界**

1. 只读快照，不写库、不联网查道具；名称/图标缺失用占位；未收录/隐藏组不展示。
2. 道具数量为 0 一律不显示；数量过大按千分位显示。
3. 旧档缺 `items_raw` 必须提示 `fgo刷新`/重新登录/导入，不能只展示 `model` 里的部分资源。
4. 友情点/友情点池等若出现在 `userItem` 中则按普通道具全量显示，不做额外剔除；由后续反馈决定去留。
5. `fgo我的道具` 与 `fgo素材`（公共 wiki 素材掉落）互不替代；本指令读个人快照。
6. 已确认并实现：数据范围（`userItem` + 5 个 `userGame` 货币字段）；展示四分组、隐藏从者硬币/活动与道具/未收录/未映射 type 与 `rpAdd`；按 `ended_at` 去掉过期、同名有效版本合并；组内按上述重要度排序；单张长图不分页。

**验收**

- 同步/导入测试：`userItem` 含 `0/正数/重复 itemId/非法行` → `meta.items_raw` 只留正数且重复取最大；缺字段旧档提示刷新；空 `{}` 提示无道具。
- 模型测试：`items_raw` + `base` 合并 5 个货币项、同 id 覆盖、`num=0` 过滤；隐藏分组/未知 type/`rpAdd` 不输出；按 `ended_at` 过滤过期、同名多版本合并数量与代表条目；货币/消耗品/强化素材分桶、金银铜、职阶与杂项排序稳定。
- 卡片测试：标题/数据截至/身份条/摘要/分类标题/图标占位/数量千分位/页脚；无 scope 说明行；隐藏组不出现；无空 `<img src="">`；长名称省略。
- 指令测试：绑定账号出图/文字、无绑定提示、旧档提示、空道具提示、带参数回用法、`fgo设置图片 关` 文字降级。
- 手工：`fgo我的道具` 与游戏内持有道具一览核对；清渲染缓存后重新出图；跑全量测试 + `check_docs.py --strict`。

### 5.9 我的通关 / 我的副本 / 我的free本

> 已实现（2026-12-25）：档案卡移除「通关一览」，新增独立个人卡；读取同步时保存的 top20。

**指令**

- `fgo我的通关` / `fgo我的副本` / `fgo我的free本`：三条指令同输出，严格按通关次数从高到低展示前 20 个通关副本（`userQuest.clearNum > 0`，单个 questId）。
- 不接受参数；带多余文字返回用法提示。
- 旧档缺 `meta["quest_clear"]`：提示「通关数据还没同步（这是新加的字段）。发一次 fgo刷新 就有了（或重新 fgo登录 / fgo导入）」；不拿旧模型 `quest_top` 冒充前 20。

**数据与落盘**

- 同步/导入时（`commands/runtime.py::_extra_meta`）调用 `core/quest_clear.py::extract_quest_clear(rep)`：
  - 遍历 `rep.userQuest`，只保留 `questId > 0` 且 `clearNum > 0`；
  - 同一 `questId` 多行取最大 `clearNum`，不累加；非法行跳过；
  - 排序：`clearNum` 降序，同次数按 `questId` 升序；
  - 取前 20 条；`total` = 去重后通关副本总数；
  - 落 `meta["quest_clear"] = {"total": N, "top": [{"quest_id": id, "n": 次数}, ...]}`，只存 id/次数，不存整份 `userQuest`。
- 查询时用 `quest_names` 补 `name` / `type` / `war`：
  - 查不到名称显示 `未知副本 #ID`，不丢行；
  - `war` 的换行转成 `·`；
  - 类型标签：`main` 主线 / `free` 自由本 / `event` 活动 / `friendship` 羁绊 / `warBoard` 战线 / `autoExecute` 自动；未知类型原样显示。
- 档案卡不再在 `card_model` 计算 `quest_top`，模板/渲染不再显示「通关一览」；旧模型遗留的 `quest_top` 字段直接忽略。
- 排序固定为通关次数从高到低；不足 20 条全出；最多 20 条。
- **戴冠战 / 团体战（仅类型标签）**：戴冠战和团体战也按 `userQuest` 的**单个 questId** 正常参与前 20 排序，不按模式或职阶汇总、不用 `model.battles`、不保底、不额外追加、不出独立面板。
  - 查询时 `quest_names.war` 以「冠位戴冠战」开头（或名称以「冠位」开头）→ 类型标签 `戴冠战`；
  - `war = 终章` 且名称含「追忆战」→ 类型标签 `团体战`（游戏正式名称，不写「击退战」）；
  - 其余沿用 `type` 映射；次数就是单个 questId 自己的 `clearNum`，与游戏副本列表显示一致。

**卡片**

- 1080 暗金个人卡（`templates/quest_clear_card.html`）；标题 `我的通关`；右上角生成日期 + `数据截至 YYYY-MM-DD HH:MM`（`card_time`，超过 24 小时琥珀）。
- 身份条：96px 中意从者头像（无则主角头像兜底）+ 御主名 + UID；chips 显示 `通关副本 N 个` / `本次展示 N 个` / `最高 N 次`。
- 说明行：`按通关次数从高到低 · 最多展示前 20 个通关副本`。
- 每行显示排名、类型标签、副本名、章节（`war`）、通关次数（千分位）；前 3 名用 `assets/rank_1~3.png`（32px），4 名起灰底数字；行高固定、名字/章节过长单行省略。
- **类型标签**：戴冠战/团体战条目也按普通榜单行展示，仅在行首类型标签区分；不额外占位。
- 页脚固定：`数据来源　游戏登录快照・fgo-wiki　｜　版权所有　TYPE-MOON / FGO PROJECT`。
- 文字降级：`1. [主线] 副本名 · 章节 · 123 次`；戴冠战/团体战条目同格式（仅类型标签不同，如 `[戴冠战]`、`[团体战]`）；缺字段/无数据分别提示；不出空图。

**边界**

1. 只读登录快照（`meta.quest_clear`）+ 本地 `quest_names`，不写库、不联网。
2. 没有 `meta.quest_clear` 的旧档必须 `fgo刷新`（或重新登录/导入）；不能拿档案旧模型 `quest_top` 仅 5 条代替前 20。
3. 只统计 `clearNum > 0` 的通关记录；同次数按 `questId` 升序；最多前 20。
4. 类型包括主线/自由本/活动/羁绊/战线等全部 `userQuest` 类型，不按 free 本过滤（`我的free本` 只是别名）。
5. 名称查不到时保留行并显示 `未知副本 #ID`。
6. 戴冠战/团体战只是类型标签，不汇总 `model.battles`、不按职阶聚合、不保底；用单个 questId 的 `clearNum` 参与统一前 20 截断，未进前 20 就不显示。

### 5.10 从者素材规划（2026-12-25）

**指令**

- `fgo从者素材规划 <从者>`（`fgo从者` 子路由；名称/别名/编号按 `find_servants`）。
- `fgo<从者>素材规划`（`fgo_any` 后缀；只认名称/别名，不认编号）；与公共版 `fgo<从者>素材` 共享同一模型和卡片。
- 空参数给用法；同名多形态/多命中按默认项选本体（从者图鉴编号最小；硬币先筛已拥有记录），未找到给提示；不猜、不自动补充别的东西。

**个人数据读取**

- 只读当前 QQ 绑定账号：`profile_store.uid_of` → `userprofile.load_meta/uid`。
- 持有道具：`meta["items_raw"]`（同步时存 `{itemId: num}`、只留 >0；缺失表示旧档未同步）；QP 取 `model["base"]["qp"]`，覆盖同 id 的虚拟值。
- 不读 Chaldea、不读 `userSvt` 等级/羁绊、不联网、不写快照或数据库、不发刷新请求；不发 `fgo刷新`。
- 个人道具数据时间取该快照 `saved_at`，卡片显示「数据截至 YYYY-MM-DD HH:MM」，超 24h 用琥珀提示（`card_time.labels`）。

**回退**

- 未绑定账号，或旧档缺少 `meta["items_raw"]`：**回退公共版**——仍出四段素材表，顶部提示「未绑定账号」或「道具数据未同步，发一次 fgo刷新」；不标个人数量、不画绿/红、不显示个人数据时间。
- `meta["items_raw"] == {}` 是已同步且没有正数道具，按个人数据可用处理（持有量按 0，全部不满足）；不能当成旧档缺失。
- 回退是正常输出，不是错误；不因缺个人数据拒绝出图。

**标色与数量**

- 每个阶段格按该格需求量比较：`持有 >= 需求` 标绿，`持有 < 需求` 标红；每个 `总计` 行按该表总计需求量比较。**不同格子不共用同一颜色**（同一种素材在不同阶段可能一绿一红）。
- 每个素材格展示需求数量 + `持 N`；QP 同样展示 `持 N`；不显示缺口/剩余（不把持有量扣减模拟消耗）。
- 文本降级同样输出 `持 N ✓` / `持 N ✗`，不靠颜色才能读。
- 不把「满足单格」解释为「可完成整只从者」；总计行给出该表整体是否足够。

**输出**

- 与公共版同四段（灵基再临 / 技能强化 / 再临与技能总计 / 追加技能强化）；追加只按单个追加技能展示，追加可用数仅提示。
- 与公共版共用从者信息区（128px 圆形从者头像 + 顶部职阶图标替代职阶文字）与正文两列阶段网格；QP 为阶段右侧固定槽，素材格最多 4 种且单行；个人版每个素材格多一行 `持 N ✓/✗`。
- **个人版御主信息放在从者信息区右侧**（不再上下叠放）：从左到右为 128px 从者头像/名称/标签 → 金色竖线 → 68px 御主头像/御主名/UID/区服 + 「御主」「我的持有」「逐格比较」标签；顶部只保留日期与个人道具时间。左侧从者名按可用宽度自适应字号，避免长名截断。
- **个人版素材图标随三行文字同步变高（约 42px），匹配「名称+需求数量+持有数量」三行；公共版为两行高（约 30px）**；图标不按素材种类缩放。
- 总计面板与公共版统一采用主题深蓝底 + 金色顶线/徽标；个人版总计格的绿/红底覆盖公共版深色槽位，QP 槽也按 QP 是否足够绿/红。
- 公共版不出现御主区，也不读取个人数据；个人版未绑定/旧档缺 `items_raw` 时不渲染右侧御主区（回退公共版样式 + 顶部提示）。
- 图/文字双输出；图片开关关闭、渲染失败或超时回落文字；缓存按 HTML 哈希（包含持有数量/绿红状态）。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 档案 | `core/account_card.py::card_model`（profile 部分）| 统计 + 评级；昵称颜色 |
| 冠位助战 | `core/grand_view.py` | 档案与旅程共用 9 席竖卡棋盘版（同数据源；空席仅完整卡背） |
| 昵称颜色 | `core/nickname.py` | `[g]` / 十六进制 → HTML 颜色 |
| 图鉴 | `core/collection_card.py::collect/get_png` | 分母/持有/排序 |
| 我的羁绊 | `core/bond_list.py::build` + `bond_list_card.py` | 分行/分页 |
| 我的从者 | `core/servant_levels.py::build` + `servant_levels_card.py` | 等级分组/排序/100 上限 |
| 持有原始行 | `core/usv.py::merge_rows` + `commands/runtime.py::_extra_meta` | `userSvt` 多副本：最早时间/总持有 NP 累加/最高等级/最高宝具副本（`np_max`、`np_lv`） |
| 身份条 | `core/player_identity.py` | 御主名/UID/中意从者头像；无中意从者时按 `model.gender` 用主角头像兜底 |
| 硬币 | `core/coins_card.py` | 排行/单查 |
| 周常 | `core/daily.py::current_weekly_set/_weekly_progress/weekly_status/weekly_tasks` + `daily_card.py` | 当前周推算、逐条状态、过期/缺失警示、通用模板 |
| 冠位助战 | `core/grand_view.py::normalize_slots/grand_slot_of/cards_html_board` + `account_card.py` 模型构建 | 9 席竖卡、常规七骑各 1 席 + EX 共享 2 席；丢弃旧空占位防第 10 席 |
| 指令 | `commands/profile.py::fgo_profile/fgo_collection/fgo_bond_level_list/fgo_coins/fgo_daily` | 入口；新命令 `我的图鉴`/`我的硬币` |
| 指令 | `commands/profile.py::fgo_my_servants` | `我的从者` / `我的百级从者` |
| 我的道具 | `core/item_list.py::build/extract_items_raw/text/_material_sort_key` + `core/item_list_card.py` + `templates/item_list_card.html` + `commands/profile.py::fgo_my_items` | 快照 `items_raw` + `userGame` 货币 + `item_names`（含起止时间/排序）；过期过滤、同名合并、四分组排序展示 |
| 道具原始行 | `commands/runtime.py::_extra_meta`（同步/导入共用）| 落 `meta["items_raw"]`（只存 `num>0`） |
| 我的通关 | `core/quest_clear.py::extract_quest_clear/build/text` + `core/quest_clear_card.py` + `templates/quest_clear_card.html` + `commands/profile.py::fgo_my_quests` | `userQuest` 单个副本统一排序取前 20；戴冠战/团体战仅改类型标签；个人卡/文字降级 |
| 从者素材规划 | `core/servant_material.py::build`（传 `holdings`）+ `core/servant_material_card.py` + `templates/servant_material_card.html` + `commands/profile.py::_servant_material_plan` | `meta.items_raw` + `base.qp` + 公共 `servant_materials`；逐格绿/红、QP；未绑定/缺 `items_raw` 回退公共版并加提示 |
| 素材规划入口 | `commands/wiki_data.py::fgo_servant`（`素材规划` 子路由）+ `commands/search_routing.py::fgo_any`（`素材规划` 后缀）| 只做路由，实际构建/个人数据读取在 profile；`素材规划` 先于 `素材` 判断 |
| 通关原始行 | `commands/runtime.py::_extra_meta`（同步/导入共用）| 落 `meta["quest_clear"]`（`total` + 前 20 条 id/次数） |

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 数据进度 | 国服 | 图鉴/档案分母 |
| 画质 | 高清 | 大图自动 WebP |
| 羁绊显示下限 | 10 | 我的羁绊默认行 |
| 从者等级下限 | 100 | 我的从者默认只显示 100+ |
| 我的从者上限 | 100 | 超出截断并提示 |
| 我的羁绊上限 | 200 | 超出只展示前 200 并提示省略数 |
| 我的道具过滤 | 隐藏从者硬币/活动与道具/未收录/未映射 type/`rpAdd`；按 `ended_at` 过滤过期 | 只展示数量 > 0；同名有效版本合并；显示分组固定为货币与资源/消耗品/兑换与选择券/强化素材 |
| 我的道具分页 | 不分页（V1 单张长图） | 道具过多时再确认是否加分页 |
| 我的通关上限 | 20 | 按 `clearNum` 降序取前 20；总数超过时只展示前 20 |
| 从者素材规划标色 | 逐格比较；`持有 >= 需求` 绿、否则红 | 不扣减模拟消耗；总计行按该表总需比较 |
| 从者素材规划回退 | 未绑定/缺 `meta.items_raw` 回退公共版 | 顶部提示，不标个人数量/颜色 |

## 8. 验证

- 测试：`tests/test_account_model.py`、`tests/test_bond_list.py`、`tests/test_bond_card_pages.py`、
  `tests/test_grand_view.py`、`tests/test_nickname.py`、`tests/test_daily.py`
- 周常专项：`tests/test_daily.py` 覆盖 100492 当前周推算、`clearFlag`/进度完成判定、
  旧响应存在即完成、缺失/过期不误报完成、文字与图片逐条状态、通用骨架 token 与页脚。
- 冠位专项：`tests/test_grand_tolerance.py` 覆盖两骑 EX2 + 旧 ex1 空占位仍为 9 席单行、
  两骑 EX1 共享两席、单骑 EX + 空位只补一个卡背，以及撤下冠位后的残留空壳被丢弃、缺枪席只补一张完整卡背（单行 9 席、无问号/等级 0/礼装）；`tests/test_grand_view.py` 覆盖图标映射与空态；`tests/test_account_model.py` 覆盖 `svtId<=0`/无元数据空壳跳过。
- 新增：`tests/test_servant_levels.py`、`tests/test_servant_levels_card.py`、`tests/test_usv_raw.py`
- 重复副本合并：`tests/test_usv_raw.py` 覆盖同一 `svtId` 的 120/90 两行按两种顺序进入时都取 120，
  且保留最早 `createdAt`、累加宝具等级，并验证 `我的从者` 不会漏掉 120 级副本
- 身份条：`tests/test_bond_list.py`、`tests/test_servant_levels_card.py`、`tests/test_personal_identity_cards.py` 覆盖有/无中意从者
- 羁绊上限：`tests/test_bond_list.py` 覆盖 `friendshipExceedCount` → `rank/rank_max`、16 封顶、玛修 5 基数（count=8、13/13 不再显示成 13/15/14）、旧档缺字段只显示当前等级、头像右上角 `.bd` 徽章渲染，以及「羁绊未满 N 位」统计（默认 10+ 未满 / `全部` 模式含低羁绊列出从者 / 已满不计 / 缺字段不计 / 职阶筛选 / 文字版）
- 手工：`fgo档案`、`fgo周常`、`fgo我的硬币`、`fgo我的图鉴`、`fgo我的羁绊`；图鉴分母与游戏内对照。
- 手工：`fgo我的从者`、`fgo我的百级从者`；核对 120 / 101–119 / 100 分节与同等级职阶顺序。
- 我的道具：`tests/test_item_list.py`、`tests/test_item_list_card.py` 覆盖 `items_raw` 提取过滤/去重、5 个货币字段合并与覆盖、隐藏分组/未知 type、四分组顺序与重要度排序、文字/图片降级、图标占位、身份条/页脚/旧档提示；`tests/test_help_card.py` 覆盖帮助入口；手工对照游戏持有道具一览。
- 我的通关：`tests/test_quest_clear.py` 覆盖 `userQuest` 提取（只留 >0、同 id 取最大、按次数降序/同次数按 id、取前 20、总数）、旧档缺字段/空数据/名称缺失回退、戴冠战/团体战单个 questId 标签（war=冠位戴冠战→戴冠战；war=终章+追忆战→团体战；普通活动仍为活动）、不汇总/不保底/不追加、最多 20 行、文字版；`tests/test_quest_clear_card.py` 覆盖卡片标题/身份条/排名徽章/类型标签/章节/次数/页脚/旧数据时间，以及戴冠战/团体战普通行渲染；`tests/test_personal_identity_cards.py` 验证档案卡不再渲染通关；`tests/test_footer_sources.py` 验证新模板页脚；`tests/test_command_merge.py` 验证 `fgo我的档案` 别名与移除裸 `fgo我的`。
- 从者素材规划：`tests/test_servant_material_plan.py` 覆盖绑定账号正常出图、`items_raw` 缺字段回退公共版、空 `{}` 按 0 处理、QP 从 `base.qp` 覆盖、逐格绿/红（阶段/总计分别比较）、未绑定回退、文本降级 `✓/✗`、不读快照的公共命令边界、`fgo从者素材规划` 与 `fgo<从者>素材规划` 同结果；`tests/test_servant_material.py` 覆盖公共模型与同源数据；`tests/test_servant_material_card.py` 覆盖个人版御主右侧布局、68px 御主头像、QP 槽绿红、42px 三行图标高度、长从者名自适应与公共版无御主区。

## 9. 已知限制与坑

- **图鉴分母 ≠ 档案五星分母**：图鉴含不可获得 NPC，档案只算可获得；别混用。
- 玛修 800100 / 赠送从者的持有数按 1 兜底，不要用 `totalGetNum` 判 0。
- 我的羁绊与羁绊加成礼装是两套数据，不要互相引用。
- `fgo周常`（旧称 `fgo日常`）从趣味模块移入（2026-12-08）；不要再放回 fun。
- **2026-12-09 纠偏**：本模块只覆盖 `fgo档案`/`fgo周常`/`fgo我的硬币`/`fgo我的图鉴`/`fgo我的羁绊`；
  `fgo羁绊户口`/`fgo待强化` 是公共 wiki，`fgo阵容` 是 Chaldea，不要再混进来。
- 大图 base64 有截断风险，超过阈值必须转 WebP。
- 我的从者 V1 只读当前 box 的 `usv_raw`，不含灵基保管室；`lv > 120` 按 120 处理，`lv < 100` 默认不展示。
- 修复前同步的旧档 `usv_raw.lv` 可能被低等级副本覆盖（玩家实际 120 级副本丢失），
  需要 `fgo刷新` 重新拉 `userSvt` 重建；不要在查询时凭空推断旧档被覆盖前的等级。
- 我的从者最多 100 位，超出截断；V1 不提供全部/筛选/分页。
- 我的羁绊最多 200 位，超出只展示前 200；头像尺寸/列数按展示人数自适应。
- 旧档 `meta` 只有 `bonds`、没有 `bonds_exceed`：头像只显示当前羁绊等级，需 `fgo刷新`（或重新登录/导入）后才会显示 `当前/上限`；不凭空按当前等级推断上限。
- 身份条 UID 用登录快照的 `userGame.userId`，不是好友码；中意从者为空时按 `userGame.genderType`（1 男/2 女，落 `model.gender`）取主角头像兜底，缺失默认男主；完全无账号数据时仍显示 `?`。
- **我的道具 V1**：只覆盖 `userItem` + 5 个 `userGame` 货币字段；不并入 `userSvtCoin`/礼物箱/AP 等；旧档缺 `meta.items_raw` 需 `fgo刷新` / 重新登录 / `fgo导入`；展示四分组（货币与资源/消耗品/兑换与选择券/强化素材），隐藏从者硬币/活动与道具/未收录/未知 type/`rpAdd`；按 `ended_at` 去掉过期并合并同名有效版本；强化素材按种类+金银铜/职阶/沙漏/杂项排序；单张长图不分页。测试/预览依赖同步后的 `item_names.started_at/ended_at`（wiki `material_drops.json`）。
- **我的通关**：旧档缺 `meta.quest_clear` 需 `fgo刷新` / 重新登录 / `fgo导入`；查询只读本地 `quest_names`，查不到名称保留为 `未知副本 #ID`；`我的free本` 只是别名，不按 free 类型过滤。
- **从者素材规划**：只读当前绑定快照；旧档缺 `meta.items_raw` 或未绑定时回退公共版并提示，不猜持有量。持有数据不随查询刷新，需用户自己发 `fgo刷新`；素材需求数据依赖 wiki `servant_materials.json` 已同步。标色只表示当前格/总计是否足够，不表示已扣除其他格消耗或能完成整只从者。`meta.items_raw` 为空对象表示已同步且无持有道具，不能当旧档。公共命令 `fgo从者素材` 不得调用本模块的登录快照读取。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-30 | 冠位助战卡背补齐：每席以对应冠位卡背为底，无冠位从者整席显示卡背，有从者但礼装缺失/不全时缺失槽显示卡背对应区域裁切；档案卡与旅程卡共用 `cards_html_board()` 与 `BOARD_CSS`，两模板统一通过 `{{GRAND_CSS}}` 注入 | 本次 |
| 2026-12-28 | 修复档案卡魔力棱镜图标：模板由 `item_7.png`（资源改版后按道具 id 7 解析成圣晶石）改回 `item_3.png`；档案固定图标清单改用道具 id 3，`hot_assets.PROFILE_ITEM_IDS` 同步；我的道具核对无问题（一直按 `item_names.icon` 解析 id 3 → `Items/7.png`）；补回归测试 | 本次 |
| 2026-12-27 | 玛修羁绊上限基数从 6 修正为 5：`count=8` → `13/13`，补回归测试 | 本次 |
| 2026-12-27 | 修正玛修羁绊上限：`friendshipExceedCount` 以 6 为基数；普通从者上限提升到 16（11 周年 Lv.16），补测试 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 接入运行时 DB 自动更新（bootstrap/数据目录）与本模块共享的 `core/db.py` DB 路径选择，本模块行为未变 | 本次 |
| 2026-12-27 | 道具图标统一缓存名为 `item_<sha1(url)[:12]>.png`（`core/item_icons.py`），档案/周常/我的道具/从者素材共用；道具图标按实际使用去重纳入 T0 预热（297 URL、约 5.1MiB） | 本次 |
| 2026-12-26 | 从者名多命中不再列候选：`fgo从者素材规划` 与 `fgo我的硬币/从者币 <从者>` 走默认项（硬币先筛已拥有，同型取图鉴编号最小）| 本次 |
| 2026-12-26 | 个人版首屏改版：御主信息移入从者信息区右侧同排（68px 头像/名称/UID/区服/标签），移除上方独立御主行；从者名按剩余宽度自适应字号 | 本次 |
| 2026-12-26 | 素材规划卡改版：QP 独立固定槽（绿/红跟随 QP 持有）；个人素材图标高度提升至三行文字高度（约 42px），不再按素材数量缩放；总计格同步 | 本次 |
| 2026-12-25 | 实机反馈修正：职阶图标移至顶部替代文字；阶段网格间距/2–5 项单行自适应图标；总计面板与公共版统一为主题深蓝 + 独立槽位，绿/红格覆盖槽位背景 | 本次 |
| 2026-12-25 | 从者素材规划卡视觉跟随公共版改版：128px 从者头像、两列阶段网格、独立持有行与整行总计；同步测试/文档/预览 | 本次 |
| 2026-12-25 | 新增 `fgo从者素材规划` / `fgo<从者>素材规划`：公共素材需求 + 本人 `items_raw`/`base.qp`；逐格绿/红、QP、身份条/数据时间；未绑定或旧档缺 `items_raw` 回退公共版并提示；补模型/卡片/路由/测试 | 本次 |
| 2026-12-25 | 修正口径：`我的通关` 恢复严格按 `userQuest` 单个 questId 的 `clearNum` 排序取前 20；移除 `model.battles` 职阶汇总/保底/超 20 行；戴冠战/团体战只保留类型标签（`戴冠战`/`团体战`）；次数以单个副本为准（如冠位钻研战〔魔术师〕Ⅶ=252、〔狂战士〕Ⅶ=339） | 本次 |
| 2026-12-25 | 修复戴冠战/团体战不可见：`userQuest` 单关次数都低于 top20 截断线；改为按职阶逐条（复用 `model.battles`）：冠位 9 职阶标 `戴冠战`、终章 8 职阶标 `团体战`，名称用职阶名（如 `魔术师`→`[戴冠战] 魔术师`，774 次可见）；0 次跳过；同类单关不重复列；普通前 20 + 有次数职阶全部保留合并排序（可超 20 行），不按模式合并/无面板 | 本次 |
| 2026-12-25 | `我的通关` 戴冠战/团体战改回逐副本展示：不聚合、不保底、不单独出面板；`userQuest` 单条正常参与排行，仅类型标签分别标 `戴冠战`（war=冠位戴冠战）/`团体战`（war=终章+追忆战） | 本次 |
| 2026-12-25 | `我的通关` 特殊战历改为榜单条目：冠位戴冠战聚合为 `[戴冠战] 冠位戴冠战`、终章击退战（游戏正式名 `团体战`）聚合为 `[团体战] 终章团体战`，副行显示各职阶明细（含 0 次），按合计次数与普通副本一起排序并参与前 20；移除卡片下方独立面板；补测试 | 本次 |
| 2026-12-25 | 修复/补齐：① `fgo我的档案` 重新作为 `fgo档案` 别名支持，同时移除裸 `fgo我的` 别名（避免与大量 `我的…` 指令冲突）；② `我的通关` 卡片下方增加戴冠战/终章击退战面板（后续改为榜单条目）；补测试与帮助卡 | 本次 |
| 2026-12-25 | 新增 `fgo我的通关` / `fgo我的副本` / `fgo我的free本`：同步/导入提取 `userQuest` 前 20（`clearNum` 降序、同次数按 id，落 `meta.quest_clear`），独立个人卡展示；档案卡移除通关一览及 `quest_top` 计算；旧档需 `fgo刷新`；补 `tests/test_quest_clear*.py` | 本次 |
| 2026-12-25 | 「羁绊未满」统计改按当前展示列表：默认只算 10+；`fgo我的羁绊 全部` 时低羁绊（如 5/10）也计入未满，仍受 200 展示上限和职阶筛选约束；补测试与文档 | 本次 |
| 2026-12-25 | `fgo我的羁绊` 在「羁绊 10+」标签后新增「羁绊未满 N 位」统计：当前筛选范围内羁绊 ≥10 且未达上限（如 11/12；10/10、14/14 不算）的数量；旧档缺 `bonds_exceed` 不计入；文字版同步；补测试 | 本次 |
| 2026-12-25 | 修复撤下冠位从者后的渲染：跳过 `userSvtGrand` 空壳/`svtId=0` 记录，`normalize_slots` 过滤畸形空占位；空席返回完整 `.gbs > .gbc.gbvac` 卡背，不再出现窄半卡、问号职阶、Lv.0 或第 10 席；补测试 | 本次 |
| 2026-12-24 | 通用御主身份入口：`player_identity.name_plain/name_html` 统一昵称解析并清理尾部空白，`master_figure_for` 提供半身像素材；个人卡仍优中意从者，年终卡固定展示御主头像/半身像；各卡片昵称改走统一入口 | 本次 |
| 2026-12-24 | 御主头像兜底：无中意从者时按 `userGame.genderType`（1 男/2 女）取 `assets/master_face_equip00001/00002.png`；覆盖身份条（我的从者/羁绊/图鉴/硬币/道具）、档案卡、年度/全部记录卡、最近抽卡、时间轴、旅程卡、道具卡本地头像保留；`card_model` 记 `model.gender`，旧档未刷新默认男主；新增 `test_master_avatar_fallback` | 本次 |
| 2026-12-24 | `fgo我的羁绊` 头像右上角新增 `当前羁绊/上限` 徽章：同步 `userSvtCollection.friendshipExceedCount` 落 `meta.bonds_exceed`，上限 `min(15,10+次数)`（如 11/12）；旧档缺字段只显示当前等级；补测试与预览 | 本次 |
| 2026-12-24 | `fgo我的道具` 按反馈调整：接入 wiki `material_drops.json` 的 `started_at/ended_at`，按 `ended_at` 去掉已到期道具；同名多版本（灵脉石/占星茶壶等）有效数量合并；`rpAdd`（黄金饭团/力量饭团等限时任务道具）按官方 type 隐藏；占星茶壶改归消耗品；强化素材改为种类+金/银/铜与职阶排序（圣杯系→兽之足迹→回溯/开启器/火炬→金/银/铜素材→秘石→棋子→沙漏→其他）；补测试 | 本次 |
| 2026-12-23 | `fgo我的道具` 微调：圣晶片提到圣晶石（付费）后、呼符前；圣晶片 id 11 图标改用 id 16（修复显示「2倍!!」宣传图）；补测试 | 本次 |
| 2026-12-23 | 按反馈调整 `fgo我的道具`：去掉卡片 scope 说明行；分类顺序改为货币与资源→消耗品→兑换与选择券→强化素材；组内按重要度/道具类型排序（圣晶石→呼符→稀有/魔力/纯净棱镜与重置券；圣杯→滴→结晶→梦火→兽之足迹→占星茶壶→金银铜；消耗品原序）；隐藏从者硬币/活动与道具/未收录/未知 type；补排序测试 | 本次 |
| 2026-12-23 | 实现 `fgo我的道具`：同步/导入落 `meta.items_raw`（>0 去重）；并入 `userGame` 五个货币字段；`item_names.type` 映射展示分组（货币与资源/强化素材/消耗品/从者硬币/兑换与选择券/活动与道具/未收录），图标按实际 URL 下载/失败占位；1080 单张全量卡 + 文字降级 + 帮助入口；补 `tests/test_item_list*.py` | 本次 |
| 2026-12-23 | 需求文档：新增 `fgo我的道具`（V1 全量展示 `meta.items_raw` + `userGame` 货币 + `item_names` 图标/名称，按类型分组，仅数量 >0，文字/图片双输出；待确认后实现） | 本次 |
| 2026-12-22 | 职阶图标统一：我的从者/我的羁绊/硬币/档案/图鉴柱状图全部改用根 `assets/cls_*` + `core/class_icons.py`；修复兽阶显示问号、`BeastEresh`（艾蕾）缺图；未定位/未知单独用问号占位 `cls_unknown.png`（解包暂无 unknown 切片，待补充） | 本次 |
| 2026-12-19 | 排名徽章：档案「通关一览 TOP5」前 3 名（24px）、硬币排行前 3 名（36px）统一用 `assets/rank_1~3.png` 金/银/铜徽章；4 名起文字数字；测试同步 | 本次 |
| 2026-12-18 | 文档同步：等级卡说明行改「按等级分节 · 同等级按职阶排序」（chips 已显示计数） | 本次 |
| 2026-12-18 | 从者等级卡顶部 chips 去掉重复「百级」总数并改「120级/101–119级/100级」；副标题精简为「按等级分节 · 同等级按职阶排序」；全卡标题 44 / 内边距 40 / bleed 40 | 本次 |
| 2026-12-18 | 周常卡御主格 UID 字号改 14px（修复 12 位 UID 顶到等级格）；羁绊户口页脚来源顺序统一为 `游戏登录快照・fgo-wiki` | 本次 |
| 2026-12-15 | 移除排查期页脚 `build` 水印；冠位席位归一化到 `grand_view.normalize_slots`（含 shielder→EX1） | 本次 |
| 2026-12-15 | 档案卡冠位区：席位归一化（EX1 含 shielder）、图片星级、特殊职阶图标重建 | 本次 |
| 2026-12-08 | 接收 `fgo周常`（旧称 `fgo日常`，从趣味模块移入）| 本次 |
| 2026-12-09 | 随立绘/头像改日服原版核对（展示口径未变）| 本次 |
| 2026-12-09 | 昵称颜色解析（`[g]` 金色）；冠位助战改 7 席一行、冠位职阶图标、32px 礼装图标；与旅程记录共用 `grand_view.py` | 本次 |
| 2026-12-09 | 冠位等级移入头像底部（金色居中），昵称居中 | 本次 |
| 2026-12-14 | 档案卡冠位区改用**九席竖卡版式**（与旅程卡同一套 `grand_view.cards_html_board`），含空席卡背/礼装槽位/满破星标/羁绊礼装图标；宝具等级仅满级金色 | 本次 |
| 2026-12-14 | grand 条目新增 `art`/`art_url`（全身立绘 `CharaGraph/{id}/{id}a@1.png`）、`skills`（`skillLvs`）、礼装 `art`/`art_url`/`mb`（`limitCount>=4`）；供旅程卡竖卡版使用，档案卡版式不变 | 本次 |
| 2026-12-09 | 去掉等级上方横线；礼装 36px，三行同宽 116px | 本次 |
| 2026-12-12 | 全部/年度记录改用 `userSvt.createdAt` 作为玩家获得时间；`userSvtCollection.createdAt` 是首次遭遇/图鉴点亮时间（2027-01-02 更正原“实装/图鉴登记日”表述），不再冒充首次获得 | 本次 |
| 2026-12-09 | 头像/昵称/礼装三行同轴左对齐，修正右侧偏移 | 本次 |
| 2026-12-09 | 图鉴/我的羁绊补右上角数据截至；全模块 24h 琥珀提示 | 本次 |
| 2026-12-10 | 新增 `fgo我的从者` / `fgo我的百级从者`（100+，最多 100 位，等级卡；两条同输出）| 本次 |
| 2026-12-11 | 我的羁绊/我的从者加身份条：御主名 + 游戏 UID + 中意从者头像 | 本次 |
| 2026-12-11 | 我的从者：说明行与身份条调换；去掉中意从者、右上等级区间、底部说明 | 本次 |
| 2026-12-11 | 我的从者身份条放大到 64px 头像/18px 名字，chips 同行右对齐 | 本次 |
| 2026-12-11 | 身份条再放大到 96px 头像/27px 名字/18px UID（+50%）| 本次 |
| 2026-12-11 | 我的从者补通用装饰 top-gloss/sheen/四角与 `.orn` 金线+菱形 | 本次 |
| 2026-12-11 | 硬币/图鉴改名我的硬币/我的图鉴；硬币、图鉴、羁绊补 96px 身份条与通用装饰 | 本次 |
| 2026-12-11 | 我的羁绊：说明移到身份条下，删右上共 N 位/底部说明；头像按人数自适应，200 上限提示省略 | 本次 |
| 2026-12-11 | 我的图鉴：`144/192` 移到身份条下，身份条与头像墙之间加 `.rule` 金线 | 本次 |
| 2026-12-14 | 身份条显示 UID · 区服；图鉴/羁绊/硬币等按「区服:UID」账号键读档 | 本次 |
| 2026-12-15 | 档案/账号卡评级改用统一入口 `core/rating.py::rating`，评级标签与出货率数字同用群排行等级色 | 本次 |
| 2026-12-16 | 档案/账号卡评级与出货率改用 `rating.style` 的 `TIER_STYLE`；冠位欧皇为蓝金文字渐变 | 本次 |
| 2026-12-16 | 账号记录卡「评级 + 百分比」合并到 `.verdict-line`，百分比用 `span.rate-num` 只控字号；冠位渐变改橙红→金 183deg | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/profile.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | 用户汇总档/索引落盘改用原子写，避免中断导致档案损坏；路径组件增加单级文件名安全化 | 本次 |
| 2026-12-21 | 修复周常数据：`weekly_sets` 2038 占位周按 7 天 id+1 推算当前周；`clearFlag`/进度判定不把未完成任务当完成；缺失/过期只提示 `fgo刷新`；卡片改用通用 1080 骨架并逐条显示 `已完成/未完成`，文字同步逐条状态 | 本次 |
| 2026-12-21 | 周常卡二次重排：身份条 + 本周进度驾驶舱（7 节点/圣晶片/剩余）+ 未完成高亮任务条 + 本月等分进度点，替换平铺盒子列表 | 本次 |
| 2026-12-21 | 修复冠位助战 EX 规则：常规七骑各 1 席 + EX 特殊职阶共 2 席（EX 池不再固定 EX1/EX2 各一）；`normalize_slots` 先丢弃旧空占位再排席，解决两骑 EX2 的档案卡第 10 席（所长）另起一行 | 本次 |
| 2026-12-22 | 修复 `usv_raw` 多副本合并：同一 `svtId` 的 `lv` 取最高（原按行序最后一行覆盖，导致「我的从者」漏掉 120 级副本），保留最早 `createdAt` 与宝具累加；旧档需 `fgo刷新` 重建；补 `tests/test_usv_raw.py` | 本次 |
| 2026-12-28 | `usv_raw` 合并新增 `np_max`（单只最高宝具等级，满宝=5，不是累加）与 `np_lv`（最高宝具副本的等级，同宝具取等级最高）；总持有仍用 `treasureDeviceLv1` 累加，我的从者仍用 `lv` 最高；旧档需 `fgo刷新` 重建；补 `tests/test_usv_raw.py` 覆盖 | 本次 |
| 2026-12-29 | 共享 `commands/runtime.py` 登记账号密码网页登录 handler（`fgo_password_login`），登录同步支持无 bot；本模块行为未变 | 本次 |
| 2026-12-31 | 共享 `core/account_card.py` 新增年卡 UP 投入榜；个人数据/档案卡行为不变 | 本次 |
| 2027-01-02 | 字段语义更正：`userSvtCollection.createdAt` 是首次遭遇/图鉴点亮时间，不是实装/获得时间；全部/年度记录仍只用 `userSvt.createdAt` | 本次 |

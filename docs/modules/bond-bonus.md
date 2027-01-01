---
module: bond-bonus
title: 礼装羁绊加成
status: stable
updated: 2027-01-02
code: [core/class_icons.py, core/bond_rank.py, core/bond_rank_card.py, core/bond_card.py, core/db.py, tools/sync_bond_bonus.py, tools/sync_bond_bonus_svt.py, tools/verify_bond_bonus.py, tools/sync_ascension.py, commands/bond_bonus.py, commands/runtime.py]
tests: [tests/test_class_icons.py, tests/test_bond_cond.py, tests/test_bond_card.py, tests/test_bond_card_pages.py, tests/test_parse_bond.py, tests/test_bond_rank_card.py, tests/test_servant_card.py]
depends: [wiki-data]
---

# 礼装羁绊加成

## 0. 30 秒摘要

- 是什么：**羁绊加成礼装**的条件判定、达标名单、组合（户口）与卡片。
- 给谁用：`fgo羁绊加成 <礼装>`、`fgo羁绊户口`。
- 关键文件：`core/bond_rank.py`（构建/缓存）、`core/bond_rank_card.py`、`core/bond_card.py`、
  `core/db.py::cond_matches/svt_forms/svt_cond_form_label`、`tools/sync_bond_bonus*.py`。
- **不要做**：把「我的羁绊等级」放进来（profile）；把 `fgo羁绊礼装` 放进来（wiki-data）；只看条件不看名单（或反过来）。
  把 `fgo羁绊户口` 当个人数据（它是公共 wiki 判定，不读登录快照）。

## 0.1 数据来源边界（本模块 = 公共 wiki）

**不读** `users/<region>/<uid>.json.gz`，也不显示“个人数据截至时间”。

| 功能 | 读什么 | 不读什么 |
|---|---|---|
| 2026-12-19 | 发布审计：仓库脱敏，数据源文件改相对路径/维护者账号信息外置；行为不变 | 本次 |
| `fgo羁绊加成 <礼装>` | `bond_bonus` / `bond_bonus_svt` / `servant_entities` / `svt_forms` | 用户快照 |
| `fgo羁绊户口 [职阶/分组] [户口数]` | 同上 + 逐战斗形象判定 | 用户快照、`meta.bonds` |
| `fgo羁绊户口 <从者名/别名>` | 同上 + 目标从者各战斗形象的户口组合 + 全库同组合 | 用户快照、`meta.bonds` |

`fgo我的羁绊` 读 `meta.bonds`，属于个人数据，不在本模块。

## 1. 需求背景与目标

- 问题：羁绊加成礼装的条件是文本（〔秩序〕且〔女性〕、特指从者、灵衣追加特性），玩家很难手算谁能吃。
- 目标：
  1. 一张礼装 → 列出所有达标从者（按职阶分组）。
  2. 一个从者 → 能吃多少张加成礼装（户口数）与具体组合。
  3. 多形态从者按战斗形象（第1/2/3阶段 + 灵衣）分别判定，不抹平差异。
  4. 从者名/别名反查：列出同属当前户口的从者，并向上/向下拓展相关户口组合。
- 非目标：计算羁绊点数收益；替玩家配队。

## 2. 前置知识

- 条件文本 `cond`：如 `〔秩序〕且〔女性〕`、`特指从者「摩根」`、`〔七骑士职阶〕`。
- 从者特性集合 = `traits` + 阵营 + 属性 + 性别 + 职阶中文（`svt_trait_set`，只用于快速判断/降级）。
- 战斗形象：`svt_forms` 每形态的 `label`/`traits`/`alignment`/`attribute`（第1/2/3阶段 + 各灵衣 + Jekyll/Hyde 特殊形态）。
- 数据表：`bond_bonus`（礼装条件）、`bond_bonus_svt`（权威达标名单）、`bond_ce`（从者↔羁绊礼装）。
- 术语见 [`../GLOSSARY.md`](../GLOSSARY.md)。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| 礼装条件 | `bond_bonus.cond` | 文本条件 + 星级/服务器 |
| 达标名单 | `bond_bonus_svt` | wiki 名单（含灵衣追加特性）|
| 从者特性 | `servant_entities.traits` + `svt_forms`/`svt_ascension` | 按战斗形象（阶段+灵衣） |
| 指令 | 用户 | `fgo羁绊加成 迦勒底之人`、`fgo羁绊户口`、`fgo羁绊户口 5`、`fgo羁绊户口 术 5`、`fgo羁绊户口 ex1`、`fgo羁绊户口 苍崎青子`（从者名/别名） |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 加成礼装卡 | PNG/文字 | 条件 + 达标从者（职阶分组，分页）|
| 户口卡 | PNG/文字 | 每个从者的加成礼装数/组合；仅单个第1/2/3阶段用 ①/②/③，其余形态组合从④起且**一个组合只挂一个编号**，图例展开该组合全部形态（全形态命中不标）|
| 从者户口拓展卡 | PNG/文字 | 按目标从者的每个户口组合分段；相关组合按户口数从高到低；标注完全一致/完全匹配/半匹配；完全一致行醒目高亮 |

## 5. 核心规则

1. **条件匹配** `cond_matches`：支持〔七骑士职阶〕集合词、`特指从者「X」`、特性词、`或/且`。
2. **名单定位**：2026-12-16 校准后，逐战斗形象 raw 判定为主；`bond_bonus_svt` 只用于校验/显示
   （名单里与 raw 不符的条目会被过滤；Mooncell 已知错误 #413 苍崎青子已从 `异星之神` 剔除）。
2.1 **职阶标签以 `bond_bonus_svt.cls` 实际值为唯一口径**：数据库里是
   `他人格`（Alterego）/`伪装者`（Pretender）/`兽`（Beast）/`月之癌`（MoonCancer）/
   `降临者`（Foreigner）/`盾兵`/`裁定者`/`复仇者`，不是英文 `MoonCancer`/`Alterego`/`Pretender`/`Beast`。
   `core/parsing.py::BOND_CLS/EX1/EX2/BOND_GROUPS` 与 `core/bond_card.py::EX1/EX2/CLS_KEY/CLS_ORDER`
   必须全部使用 DB 中文标签；显示/筛选/分组/图标映射共用一份标签，禁止混用英文 canonical，
   否则 `ex`、`ex1`、`ex2` 和单职阶筛选会漏掉额外职阶从者。
3. **逐形态**：每个战斗形象独立匹配条件；`count` = 各形态命中礼装的并集（排序/筛选用），
   `combos` = 不同礼装组合，只对部分形态显示的组带 `form_label`（如 `战斗形象「第1阶段」`）。
4. **日服前瞻**：只统计 JP 独有从者（`cn_released=0`），卡片标「日」角标；国服从者按国服名单。
5. **服务器/译名**：`verify_bond_bonus.py` 按 `data/ce_regions.json` 校正 `bond_bonus.server/name`（name_cn 优先）。
6. **分页**：按职阶边界断开，每页最多 N 个头像。
7. **从者反查**：`fgo羁绊户口 <从者名/别名>` 用统一 `find_servants`（内置/自定义别名、标点容错）解析；多命中选择默认本体（图鉴编号最小），不再列候选；0 户口明确提示。按目标从者每个户口组合各出一段结果。
8. **匹配口径**：候选组合与目标组合按礼装集合比较（不按户口数量或条件文本）：
   - **完全一致**：礼装集合完全相同；该行醒目高亮。
   - **完全匹配**：严格包含目标组合的全部礼装（更高户口，如 3→4）；向上取所有更高组合，不截断。
   - **半匹配**：目标组合的非空真子集（更低户口，如 2/1）；向下取所有非空真子集，按合计最多 5 行截断，优先多户口（户口数高者优先，同户口数时从者多者优先）。
   - 展示顺序仍按户口数从高到低。
9. **多组合目标**：目标从者有多个户口组合（多战斗形象）时，每个组合各返回一段结果，不合并、不互相去重。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 条件 | `core/db.py::cond_matches`、`normalize_traits`、`TERM_ALIAS` | 文本条件 → 布尔（含拥有/持有灵衣别名） |
| 形态 | `core/db.py::svt_forms`、`svt_cond_form_label` | 逐战斗形象特性/标签；`svt_trait_set` 仅作并集/降级 |
| 构建 | `core/bond_rank.py::build` | 启动一次性 + TTL 缓存；逐战斗形象匹配，组合按 CE 集合分组 |
| 从者反查 | `core/bond_rank.py::servant_model/servant_text` | 按目标从者每个户口组合拆分全库组合；完全一致/完全匹配/半匹配；向下合计最多 5 行、优先多户口 |
| 卡片 | `core/bond_rank_card.py` | 户口卡：礼装区宽按 `len(ces)` 动态计算，头像起点 `max(430, 72+len(ces)*78+12)`；5 户口及以上显示全部礼装并让每行头像数自适应；`core/bond_card.py` | 加成礼装卡 |
| 从者卡片 | `core/bond_rank_card.py`（从者模式分支） | 每组合一段分段头；行内匹配徽章；完全一致行金色高亮 | 从者户口拓展卡 |
| 同步 | `tools/sync_ascension.py`、`sync_bond_bonus.py`（读 `data/bond_bonus.json`）、`sync_bond_bonus_svt.py`、`verify_bond_bonus.py` | 形态/条件/名单/校正 |
| 指令 | `commands/bond_bonus.py::fgo_bond_rank_cmd/fgo_bond_bonus` | 入口 |

数据流：

```text
wiki ascension.json → sync_ascension → svt_forms（阶段/灵衣/属性覆盖）
wiki data/bond_bonus.json → sync_bond_bonus → bond_bonus
wiki bond_bonus_svt.json → sync_bond_bonus_svt → bond_bonus_svt
                 ↓
bond_rank.build（条件 + 逐战斗形象特性）→ 卡片
```

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| TTL 缓存 | 内置 | 启动后复用 |
| 星级过滤 | 5★/4★ | `全部` 看全 |
| 默认展示 | 15 组 | 无职阶/户口数时；不再按数字 top N |
| 户口数筛选 | 数字 | `fgo羁绊户口 5`、`fgo羁绊户口 术 5` |
| 数据进度 | 国服 | 日服前瞻角标 |
| 从者向下拓展上限 | 5 组 | 半匹配行合计最多 5 行，优先多户口 |

## 8. 验证

- 测试：`tests/test_bond_cond.py`（条件/特性/逐战斗形象）、`tests/test_bond_card.py`、`tests/test_bond_card_pages.py`
- 手工：
  - `fgo羁绊加成 迦勒底之人` → 混沌七骑士 + 所罗门
  - `fgo羁绊户口 术` → 该职阶的户口分组
  - `fgo羁绊户口 苍崎青子` → 3 户口目标、完全一致高亮、4 户口完全匹配、2/1 户口半匹配（合计最多 5 行）
- 自动：`tests/test_bond_cond.py` 覆盖从者反查、完全/半匹配、向下 5 行上限、多组合分段；`tests/test_bond_rank_card.py` 覆盖匹配徽章与完全一致高亮。

## 9. 已知限制与坑

- **条件文本与逐形态 raw 判定为主**：`bond_bonus_svt` 是人工校准名单，不能覆盖 raw 的矛盾条目；
  2026-12 已核实 Mooncell `副属性：星` 误收 #413 苍崎青子，`异星之神` 不收录。
- 迦勒底之人礼装是「混沌七骑士 或 所罗门」，别按单一条件写死。
- `sync_bond_bonus` 必须写显式列名（`bond_bonus` 被 verify 加过 `verified` 列，按位置插入会炸）。
- `ascensionAdd.attribute` 会改写个别灵基的属性（所长第3阶段→人、响&千键第3阶段→星等）；
  只读 `individuality` 会错误给所有形态加基础属性。形态数据由上游 `ascension.json` 的 `forms` 提供。
- 全形态都命中条件时不显示形态角标；部分形态命中时头像只挂**一个**编号：仅单个战斗形象第1/2/3阶段固定用 ①/②/③；其余任何组合（多阶段、灵衣、特殊形态等）从 ④ 起、**在整张卡片内跨户口组连续递增，不在下一组重新从 ④ 开始**，图例把这组支持条件的全部 `战斗形象「…」` 写全（`core/form_ui.py`）。
- Jekyll/Hyde 是特殊形态（`灵基为〔杰基尔〕`/`战斗形象「未知灵基11」`），由上游生成脚本显式校准。
- 日服从者只用于前瞻，不参与国服户口统计。
- 从者反查按礼装集合匹配，不看职阶或条件文本是否相近；不同礼装组合即使条件文本相近也分开。
- 向下只列非空真子集；目标 0 户口无拓展；完全一致行同时计入完全匹配展示。

## 9.1 边界

- `fgo羁绊礼装`（从者 ↔ 羁绊礼装）是 wiki 实体查询，归 [wiki-data](wiki-data.md)。
- `fgo羁绊` 旧指路指令已删除（2026-12-08），避免和三个羁绊指令前缀冲突。
- 「我的羁绊」等级墙归 [profile](profile.md)。

## 10.1 按户口数量 / 特殊职阶筛选（2026-12-15 已实现）

用户选择方案 A：**数字 = 户口数量**；默认展示前 15 组。

- `fgo羁绊户口` → 默认前 **15** 组（不再是 10 组）。
- `fgo羁绊户口 5` → 筛 **5 户口** 的所有组（不再表示 top 5）。
- `fgo羁绊户口 术 5` / `fgo羁绊户口 5 术` → 术阶 + 5 户口；职阶和数量可交换。
- 特殊职阶：`尺`（ruler）、`盾`（shielder）、`月癌`（mooncancer）、`复仇`（avenger）、
  `丑`（alterego）、`外星人` / `降临者`（foreigner）、`伪`（pretender）、`兽`（全部 Beast 类）。
- 额外分组：`ex1` = 盾/尺/复仇/月癌；`ex2` = 丑/外星人/伪/兽。
- **移除** `额外` / `extra` / `ex` 的组合筛选（卡片太长）；`parse_query` 返回明确错误。
- 旧 `fgo羁绊户口 15` 现在表示 **15 户口**（当前 DB 无此类，结果为空），不再表示 top 15；
  需要更多组时用默认 15 或职阶筛选。
- 解析：`core/bond_rank.py::parse_query`；分组筛选：`rank_grouped(..., count=...)`；
  `ex1/ex2/beast` 用 `GROUP_CLS` 映射；`count` 过滤后重新计算 `total_groups/total_svts/jp_total`。
- `fgo从者羁绊户口` / `fgo户口` 复用同一解析；`parse_class` 仍保留 `额外` 给
  `fgo我的羁绊`（`bond_list`），但 `羁绊户口` 的 `parse_query` 会拒绝。

## 10.2 按从者名/别名查询与同户口拓展（2026-12-25 已实现）

- `fgo羁绊户口 <从者名/别名>`（含 `fgo户口` / `fgo从者羁绊户口` 路由）按当前从者的每个户口组合分段输出；
  名单解析复用 `find_servants`（内置别名 + 自定义别名 + 标点容错），多命中按默认项选本体（图鉴编号最小）。
- 与目标组合比较：完全一致（集合相同，高亮）/ 完全匹配（严格超集，所有更高户口组合）/ 半匹配（非空真子集，合计最多 5 行，优先多户口）。
- 展示仍按户口数高→低；每行带匹配徽章，完全一致行金色面板 + 徽章强调。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-28 | 共享 `commands/runtime.py` 的运行时 DB 更新调度调整（不再每 6 小时轮询，改发布窗口 + 兜底），本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 接入运行时 DB 自动更新（bootstrap/数据目录）与本模块共享的 `core/db.py` DB 路径选择，本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 新增预热自动补齐/查询后立绘预取，本模块行为未变 | 本次 |
| 2026-12-26 | 从者名/别名多命中不再列候选：`fgo羁绊加成`、`fgo羁绊户口` 统一按默认项选本体（图鉴编号最小）；保留礼装优先/0 户口提示 | 本次 |
| 2026-12-25 | `fgo羁绊户口 <从者名/别名>`：按目标从者每个户口组合输出完全一致/完全匹配（所有更高户口）/半匹配（更低户口，合计最多 5 行、优先多户口）；多组合分段；完全一致行高亮 | 本次 |
| 2026-12-24 | 修 `fgo羁绊加成 … ex` 漏职阶：解析与卡片筛选改用 `bond_bonus_svt.cls` 实际中文标签（月之癌/他人格/伪装者/兽），补回 MoonCancer/Alterego/Pretender/Beast 达标从者；补回归测试 | 本次 |
| 2026-12-23 | 共享 `commands/runtime.py`/卡池数据读取更新（特殊池可获得名单字段），本模块行为未变 | 本次 |
| 2026-12-22 | 职阶图标统一：羁绊加成卡分节图标改用 `core/class_icons.py` 官方菱形徽章，不再读 `card/assets`；随包 `card/assets` 职阶副本移除 | 本次 |
| 2026-12-18 | 页脚字号 10.5→12.5px、颜色 #8E9CB0 提亮 | 本次 |
| 2026-12-18 | 羁绊户口卡标签改「户口 / N 位从者」（原「户口 · N 位」）；礼装名 10.5px/条件 9.5px；标题 44px、内边距 40、bleed 40 | 本次 |
| 2026-12-08 | 模块边界：羁绊礼装移 wiki-data，删除 `fgo羁绊` 旧指令 | 本次 |
| 2026-12-09 | 随活动/卡池官网公告重构核对（规则未变）| 本次 |
| 2026-12-15 | 户口卡动态排版：礼装区显示全部礼装，头像起点按礼装数量右移（5 户口起不再压第 5 张），每行头像数自适应；新增 `tests/test_bond_rank_card.py` | 本次 |
| 2026-12-15 | 羁绊户口查询升级：数字改为户口数量；默认前 15 组；支持尺/盾/月癌/复仇/丑/外星人/伪/兽 + ex1/ex2；移除额外/ex | 本次 |
| 2026-12-15 | 测试补充：`parse_query` 默认 15 / 数字户口 / ex1/ex2 / 移除额外；`rank_grouped` count 过滤 | 本次 |
| 2026-12-16 | 逐战斗形象（第1/2/3阶段+灵衣+特殊形态）判定；显示 Mooncell 形态标签；修正属性覆盖/兽科/traitAdd；剔除 Mooncell #413 错误；去掉名单扩展到全形态的兜底 | 本次 |
| 2026-12-16 | 形态角标改为编号 + 组内图例；只有单个第1/2/3阶段使用 ①/②/③，其余组合从④起且一个组合只挂一个编号；非阶段编号在整张卡内连续递增、不跨组重置；全形态命中不标；图例展开组合内全部形态；羁绊加成/户口/特性/特攻卡统一，不遮盖头像 | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/bond_bonus.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | 共享 `commands/runtime.py` 的安全/异步/落盘修复，本模块行为未变 | 本次 |
| 2026-12-22 | 共享 `commands/runtime.py` 的 `usv_raw` 多副本合并修复（`core/usv.py`），本模块行为未变 | 本次 |
| 2026-12-29 | 共享 `commands/runtime.py` 登记账号密码网页登录 handler（`fgo_password_login`），登录同步支持无 bot；本模块行为未变 | 本次 |
| 2026-12-31 | 共享 `commands/runtime.py` 支持读取上一年度年卡；本模块行为未变 | 本次 |
| 2027-01-02 | 共享文件仅同步字段语义注释（首次遭遇≠获得时间，runtime/account_card/year_rebuild），本模块业务行为未变 | 本次 |

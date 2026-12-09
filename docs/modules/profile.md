---
module: profile
title: 个人数据
status: stable
updated: 2026-12-09
code: [core/account_card.py, core/collection_card.py, core/bond_list.py, core/bond_list_card.py, core/coins_card.py, core/daily.py, core/daily_card.py, core/grand_view.py, core/nickname.py]
tests: [tests/test_account_model.py, tests/test_bond_list.py, tests/test_bond_card_pages.py, tests/test_grand_view.py, tests/test_nickname.py]
depends: [login-import, wiki-data]
---

# 个人数据

## 0. 30 秒摘要

- 是什么：个人账号的「档案 / 周常 / 硬币 / 图鉴 / 我的羁绊」卡片。
- 给谁用：
  - `fgo档案`（别名 `fgo我的`、`fgo御主档案`）
  - `fgo周常`（别名 日常 / 状态 / 待办 / 月常）
  - `fgo硬币`
  - `fgo图鉴`
  - `fgo我的羁绊`
- 关键文件：`core/account_card.py`（档案）、`core/daily.py` + `daily_card.py`（周常）、
  `core/coins_card.py`（硬币）、`core/collection_card.py`（图鉴）、
  `core/bond_list.py` + `bond_list_card.py`（我的羁绊）。
- **不要做**：把「我的羁绊等级」和「羁绊加成礼装」混在一起（后者是 bond-bonus 模块）；
  把 `fgo羁绊户口`、`fgo待强化`、`fgo阵容` 算进本模块（前两个是公共 wiki，最后一个是 Chaldea）。

## 0.1 数据来源边界（本模块 = 个人数据）

本模块与 [抽卡记录](gacha-history.md)、[数据汇总](summary.md) 是全插件**仅有的 3 个读登录快照的模块**。
本模块 5 条功能全部来自 `users/<uid>.json.gz` 的 `model` / `meta` + `fgo.db` 索引，
不读 Chaldea，也不读 `bond_bonus` 的条件判定。

| 功能 | 读什么 | 不读什么 |
|---|---|---|
| `fgo档案` | 快照基础字段 + 抽卡统计 + 冠位 | Chaldea |
| `fgo周常` | `meta.daily` / 快照任务字段 | 公共 wiki 活动结构（仅做名称映射）|
| `fgo硬币` | 快照硬币字段 | Chaldea |
| `fgo图鉴` | `meta.coll_raw` / `usv_raw` + `servant_entities` | `bond_bonus` |
| `fgo我的羁绊` | `meta.bonds` | `bond_bonus` / `bond_bonus_svt` |

## 1. 需求背景与目标

- 问题：玩家想快速看账号进度、图鉴缺口、羁绊等级、硬币排行。
- 目标：所有分母/分子口径可追溯，和游戏内显示/Chaldea 对得上。
- 非目标：替代游戏内图鉴；记录每一只副本（见 DATA-RULES）。

## 2. 前置知识

- 快照字段：`userSvt` / `userSvtCollection`（`totalGetNum`/`getNum`）、`meta.bonds`、硬币数据。
- 图鉴编号：`servant_cno`；五星分母：`servant_entities` + 进度。
- 术语见 [`../GLOSSARY.md`](../GLOSSARY.md)。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| 账号模型 | `userprofile.load(uid)` | 从者/图鉴/羁绊/硬币 |
| 从者主数据 | `servant_entities`（`cn_released=1`）| 星级/职阶/卡池类别 |
| 图鉴编号 | `servant_cno` | 排序与展示 |
| 设置 | 数据进度 / 画质 | 分母与图片质量 |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 档案卡 | PNG/文字 | 御主信息 + 抽卡统计 + 图鉴进度 + 评级 |
| 图鉴卡 | PNG/文字 | 5★/4★ 头像网格，已获得/未获得/不可获得；右上角数据时间 |
| 我的羁绊 | PNG/文字 | 按羁绊等级分行，默认 ≥10；右上角数据时间 |
| 硬币卡 | PNG/文字 | 从者币排行或单个从者 |
| 周常卡 | PNG/文字 | 圣杯铸造/礼物箱/职阶星图/连续登录 |

## 5. 核心规则

### 5.1 档案

- 内容：御主名/等级/御主礼装/连续登录/总抽数/福袋次数/五星数/图鉴进度/欧非评级。
- 昵称颜色标记（`[g]` 金色 / `[FFC0CB]` 十六进制）解析成颜色，标记本身不显示（`core/nickname.py`）。
- 冠位助战 7 席一行、无外框：左上角 Atlas 冠位职阶图标（`grandcls_{id}.png`）、右上角宝具数、
  等级在头像底部（金色居中，不要加横线）、昵称下方顶格单行省略；
  头像/昵称/礼装三行同宽 116px 且左对齐，礼装图标 36px、不写「礼装」二字；
  与旅程记录共用 `core/grand_view.py`，两处版式必须一致。
- 五星图鉴分母：CN 可获得 5★（剔除「不可获得」和 enemyCollectionDetail）；2026-12 为 185。
- 评级：出货率 ÷ 1% → S/A/B/C（`core/rating.py`）。
- 纯抽卡口径：分子扣福袋五星和自选/赠送（历史修正 `NON_GACHA_FIVE=4`）。

### 5.2 图鉴

- 分母 = `servant_entities WHERE cn_released=1 AND rarity IN (5/4) AND gacha != 'enemyCollectionDetail'`，
  **包含**「不可获得」NPC（显示灰格）。
- 持有数 = `coll_raw`/`usv_raw` 的 `max(totalGetNum, getNum)`；玛修/赠送从者按 1 兜底。
- 排序：`servant_cno.cno` 倒序（新实装在前）。
- 100 项以上 hd PNG 会到 8MB+ → 自动 WebP。

### 5.3 我的羁绊

- 数据：`meta["bonds"]`（同步时存的羁绊等级）。
- 版式：按羁绊等级分行（15→1），默认只看 ≥10；9 个一行手工切行。
- 头像 >40 张 hd 改 WebP。

### 5.4 硬币

- `fgo硬币`：从者币排行或单个从者详情（`core/coins_card.py`）。
- 数据来自快照硬币字段，缺就显示未知。

### 5.5 周常

- `fgo周常`（别名 日常/状态/待办/月常）：圣杯铸造、礼物箱、职阶星图、连续登录。
- 数据来自登录快照；缺字段显示「未知」，不猜。
- 只读，不写库。
- 所有 PNG 右上角显示「生成日期 + 数据截至 YYYY-MM-DD HH:MM」；超过 24 小时变琥珀色
  （`core/card_time.py`）。

## 5.6 用户数据位置

本模块只读 `data/FGOUID/users/<uid>.json.gz`（`model` + `meta`），不写 `fgo.db`；
详细抽卡记录在同文件 `meta.sync.hist`。公共数据在只读的 `data/fgo.db`。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 档案 | `core/account_card.py::card_model`（profile 部分）| 统计 + 评级；昵称颜色 |
| 冠位助战 | `core/grand_view.py` | 7 席一行，档案/旅程共用 |
| 昵称颜色 | `core/nickname.py` | `[g]` / 十六进制 → HTML 颜色 |
| 图鉴 | `core/collection_card.py::collect/get_png` | 分母/持有/排序 |
| 我的羁绊 | `core/bond_list.py::build` + `bond_list_card.py` | 分行/分页 |
| 硬币 | `core/coins_card.py` | 排行/单查 |
| 周常 | `core/daily.py` + `daily_card.py` | 圣杯/礼物箱/星图/登录 |
| 指令 | `__init__.py::fgo_profile/fgo_collection/fgo_my_bonds/fgo_coins/fgo_daily` | 入口 |

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 数据进度 | 国服 | 图鉴/档案分母 |
| 画质 | 高清 | 大图自动 WebP |
| 羁绊显示下限 | 10 | 我的羁绊默认行 |

## 8. 验证

- 测试：`tests/test_account_model.py`、`tests/test_bond_list.py`、`tests/test_bond_card_pages.py`、
  `tests/test_grand_view.py`、`tests/test_nickname.py`
- 手工：`fgo档案`、`fgo周常`、`fgo硬币`、`fgo图鉴`、`fgo我的羁绊`；图鉴分母与游戏内对照。

## 9. 已知限制与坑

- **图鉴分母 ≠ 档案五星分母**：图鉴含不可获得 NPC，档案只算可获得；别混用。
- 玛修 800100 / 赠送从者的持有数按 1 兜底，不要用 `totalGetNum` 判 0。
- 我的羁绊与羁绊加成礼装是两套数据，不要互相引用。
- `fgo周常`（旧称 `fgo日常`）从趣味模块移入（2026-12-08）；不要再放回 fun。
- **2026-12-09 纠偏**：本模块只覆盖 `fgo档案`/`fgo周常`/`fgo硬币`/`fgo图鉴`/`fgo我的羁绊`；
  `fgo羁绊户口`/`fgo待强化` 是公共 wiki，`fgo阵容` 是 Chaldea，不要再混进来。
- 大图 base64 有截断风险，超过阈值必须转 WebP。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-08 | 接收 `fgo周常`（旧称 `fgo日常`，从趣味模块移入）| 本次 |
| 2026-12-09 | 随立绘/头像改日服原版核对（展示口径未变）| 本次 |
| 2026-12-09 | 昵称颜色解析（`[g]` 金色）；冠位助战改 7 席一行、冠位职阶图标、32px 礼装图标；与旅程记录共用 `grand_view.py` | 本次 |
| 2026-12-09 | 冠位等级移入头像底部（金色居中），昵称居中 | 本次 |
| 2026-12-09 | 去掉等级上方横线；礼装 36px，三行同宽 116px | 本次 |
| 2026-12-09 | 头像/昵称/礼装三行同轴左对齐，修正右侧偏移 | 本次 |
| 2026-12-09 | 图鉴/我的羁绊补右上角数据截至；全模块 24h 琥珀提示 | 本次 |

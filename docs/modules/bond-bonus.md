---
module: bond-bonus
title: 礼装羁绊加成
status: stable
updated: 2026-12-15
code: [core/bond_rank.py, core/bond_rank_card.py, core/bond_card.py, core/db.py, tools/sync_bond_bonus.py, tools/sync_bond_bonus_svt.py, tools/verify_bond_bonus.py]
tests: [tests/test_bond_cond.py, tests/test_bond_card.py, tests/test_bond_card_pages.py, tests/test_bond_rank_card.py]
depends: [wiki-data]
---

# 礼装羁绊加成

## 0. 30 秒摘要

- 是什么：**羁绊加成礼装**的条件判定、达标名单、组合（户口）与卡片。
- 给谁用：`fgo羁绊加成 <礼装>`、`fgo羁绊户口`。
- 关键文件：`core/bond_rank.py`（构建/缓存）、`core/bond_rank_card.py`、`core/bond_card.py`、
  `core/db.py::cond_matches/svt_trait_set`、`tools/sync_bond_bonus*.py`。
- **不要做**：把「我的羁绊等级」放进来（profile）；把 `fgo羁绊礼装` 放进来（wiki-data）；只看条件不看名单（或反过来）。
  把 `fgo羁绊户口` 当个人数据（它是公共 wiki 判定，不读登录快照）。

## 0.1 数据来源边界（本模块 = 公共 wiki）

**不读** `users/<region>/<uid>.json.gz`，也不显示“个人数据截至时间”。

| 功能 | 读什么 | 不读什么 |
|---|---|---|
| `fgo羁绊加成 <礼装>` | `bond_bonus` / `bond_bonus_svt` / `servant_entities` / `svt_ascension` | 用户快照 |
| `fgo羁绊户口 [职阶]` | 同上 + 特性/灵基判定 | 用户快照、`meta.bonds` |

`fgo我的羁绊` 读 `meta.bonds`，属于个人数据，不在本模块。

## 1. 需求背景与目标

- 问题：羁绊加成礼装的条件是文本（〔秩序〕且〔女性〕、特指从者、灵衣追加特性），玩家很难手算谁能吃。
- 目标：
  1. 一张礼装 → 列出所有达标从者（按职阶分组）。
  2. 一个从者 → 能吃多少张加成礼装（户口数）与具体组合。
  3. 多灵基从者按灵基分别判定，不抹平差异。
- 非目标：计算羁绊点数收益；替玩家配队。

## 2. 前置知识

- 条件文本 `cond`：如 `〔秩序〕且〔女性〕`、`特指从者「摩根」`、`〔七骑士职阶〕`。
- 从者特性集合 = `traits` + 阵营 + 属性 + 性别 + 职阶中文（`svt_trait_set`）。
- 多灵基：`svt_ascension` 每档的 `traits`/`alignment`。
- 数据表：`bond_bonus`（礼装条件）、`bond_bonus_svt`（权威达标名单）、`bond_ce`（从者↔羁绊礼装）。
- 术语见 [`../GLOSSARY.md`](../GLOSSARY.md)。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| 礼装条件 | `bond_bonus.cond` | 文本条件 + 星级/服务器 |
| 达标名单 | `bond_bonus_svt` | wiki 名单（含灵衣追加特性）|
| 从者特性 | `servant_entities.traits` + `svt_ascension` | 按灵基 |
| 指令 | 用户 | `fgo羁绊加成 迦勒底之人`、`fgo羁绊户口`、`fgo羁绊户口 术` |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 加成礼装卡 | PNG/文字 | 条件 + 达标从者（职阶分组，分页）|
| 户口卡 | PNG/文字 | 每个从者的加成礼装数/组合（灵基1、灵基2·3…）|

## 5. 核心规则

1. **条件匹配** `cond_matches`：支持〔七骑士职阶〕集合词、`特指从者「X」`、特性词、`或/且`。
2. **名单兜底**：`bond_bonus_svt` 只在所有灵基都判不出来时追加，避免抹平灵基差异。
3. **多灵基**：每档灵基各算一遍；`count` = 并集，`combos` = 不同组合（如灵基1 一套、灵基2·3 另一套）。
4. **日服前瞻**：只统计 JP 独有从者（`cn_released=0`），卡片标「日」角标；国服从者按国服名单。
5. **服务器/译名**：`verify_bond_bonus.py` 按 `data/ce_regions.json` 校正 `bond_bonus.server/name`（name_cn 优先）。
6. **分页**：按职阶边界断开，每页最多 N 个头像。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 条件 | `core/db.py::cond_matches`、`normalize_traits` | 文本条件 → 布尔 |
| 特性 | `core/db.py::svt_trait_set` | traits + 阵营/属性/性别/职阶 + 灵基 |
| 构建 | `core/bond_rank.py::build` | 启动一次性 + TTL 缓存；多灵基并集 |
| 卡片 | `core/bond_rank_card.py` | 户口卡：礼装区宽按 `len(ces)` 动态计算，头像起点 `max(430, 72+len(ces)*78+12)`；5 户口及以上显示全部礼装并让每行头像数自适应；`core/bond_card.py` | 加成礼装卡 |
| 同步 | `tools/sync_bond_bonus.py`、`sync_bond_bonus_svt.py`、`verify_bond_bonus.py` | 条件/名单/校正 |
| 指令 | `__init__.py::fgo_bond_rank/fgo_bond_bonus` | 入口 |

数据流：

```text
wiki bond-bonus MD → sync_bond_bonus → bond_bonus
wiki bond_bonus_svt.json → sync_bond_bonus_svt → bond_bonus_svt
                 ↓
bond_rank.build（条件 + 特性 + 灵基）→ 卡片
```

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| TTL 缓存 | 内置 | 启动后复用 |
| 星级过滤 | 5★/4★ | `全部` 看全 |
| 数据进度 | 国服 | 日服前瞻角标 |

## 8. 验证

- 测试：`tests/test_bond_cond.py`（条件/特性/多灵基）、`tests/test_bond_card.py`、`tests/test_bond_card_pages.py`
- 手工：
  - `fgo羁绊加成 迦勒底之人` → 混沌七骑士 + 所罗门
  - `fgo羁绊户口 术` → 该职阶的户口分组

## 9. 已知限制与坑

- **条件文本与名单两条都要看**：只按文本会漏灵衣追加特性，只按名单会漏条件可推的从者。
- 迦勒底之人礼装是「混沌七骑士 或 所罗门」，别按单一条件写死。
- `sync_bond_bonus` 必须写显式列名（`bond_bonus` 被 verify 加过 `verified` 列，按位置插入会炸）。
- 多灵基从者的名单兜底只在所有灵基都判不出时追加；提前追加会抹平灵基差异。
- 日服从者只用于前瞻，不参与国服户口统计。

## 9.1 边界

- `fgo羁绊礼装`（从者 ↔ 羁绊礼装）是 wiki 实体查询，归 [wiki-data](wiki-data.md)。
- `fgo羁绊` 旧指路指令已删除（2026-12-08），避免和三个羁绊指令前缀冲突。
- 「我的羁绊」等级墙归 [profile](profile.md)。

## 10.1 待确认：按户口数量查询（未实现）

当前实现（2026-12-15 前）：

- `fgo羁绊户口 数字` 的数字是**显示前 N 组**（默认 10，`arg.isdigit()` → `top_n`）；
- `fgo羁绊户口 术 5` 的 `术 5` 交给 `parse_class`，认不出职阶 → 直接报错；
- `fgo从者羁绊户口 数字` / `fgo户口 数字` 复用同一实现，同样冲突。

拟支持 `fgo羁绊户口 5` / `fgo羁绊户口 术 5` 时的冲突项：

| # | 输入 | 现在的行为 | 改成「户口数量」后的冲突 |
|---|---|---|---|
| 1 | `fgo羁绊户口 5` | 显示前 5 组 | 改为筛「5 户口」；语义直接冲突 |
| 2 | `fgo羁绊户口 15` | 显示前 15 组（错误提示里也这样写） | 改为筛「15 户口」；当前 DB 无 15 户口组，结果为空 |
| 3 | `fgo羁绊户口 术 5` | `术 5` 无法识别职阶而报错 | 新语义为「术阶 + 5 户口」，需要拆两个参数 |
| 4 | `fgo羁绊户口 0` | `max(1, min(0,20))=1`，显示前 1 组 | 新语义是筛 0 户口（当前 DB 有 1 组 0 户口）|
| 5 | `fgo从者羁绊户口 5` / `fgo户口 5` | 复用上面逻辑，top N | 随主路由一起变 |
| 6 | `fgo羁绊户口 摩根` | 当前代码拒绝（非职阶），文档旧示例曾写可查 | 文档/行为既有不一致，改参数解析时一并清理 |

可选方案：

- **A（推荐）**：数字=户口数量；原 top N 改成 `fgo羁绊户口 前5` / `fgo羁绊户口 术 前5`，或直接移除 top N。符合用户示例，需同步帮助/错误文案/文档。
- **B（向后兼容）**：保留数字=top N；新增 `fgo羁绊户口 户口5` / `fgo羁绊户口 5户口` 筛选。不会破坏旧用法，但不满足 `fgo羁绊户口 5` 的示例。
- **C（启发式）**：小于等于最大户口的数字当户口数，否则当 top N；不推荐，边界随数据变化。

待用户确认后再实现；本次只修卡片排版，未改指令语义。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-08 | 模块边界：羁绊礼装移 wiki-data，删除 `fgo羁绊` 旧指令 | 本次 |
| 2026-12-09 | 随活动/卡池官网公告重构核对（规则未变）| 本次 |
| 2026-12-15 | 户口卡动态排版：礼装区显示全部礼装，头像起点按礼装数量右移（5 户口起不再压第 5 张），每行头像数自适应；新增 `tests/test_bond_rank_card.py` | 本次 |
| 2026-12-15 | 记录「按户口数量查询」的指令冲突与方案（未实现，待确认） | 本次 |

---
module: gacha-history
title: 抽卡记录
status: stable
updated: 2026-12-09
code: [core/timeline.py, core/timeline_card.py, core/hist_store.py, core/rating.py, core/poolname.py, core/account_card.py]
tests: [tests/test_hist_store.py, tests/test_timeline.py, tests/test_year_pools.py, tests/test_pool_window.py]
depends: [login-import, gacha-event]
---

# 抽卡记录

## 0. 30 秒摘要

- 是什么：把账号快照 + 逐抽记录还原成「当年抽到了谁、来自哪个池、多少抽、出货率」；只做**抽卡相关**的汇总（含时间轴）。
- 给谁用：`fgo抽卡记录`、`fgo全部抽卡记录`、`fgo时间轴`（别名 `fgo抽卡时间轴` / `fgo抽卡曲线`）。
- 关键文件：`core/account_card.py`（当年/全部记录模型）、`core/timeline.py` + `timeline_card.py`（月度）、
  `core/hist_store.py`（历史快照/逐抽存储）、`core/rating.py`（欧非）、`core/poolname.py`（池名短名）。
- **不要做**：把常驻池单独成框；把福袋双黄拆开；用过期记录猜归属。
  把 `fgo我的图鉴` 算进来（个人数据）；把 `fgo年终总结` 算进来（数据汇总）。

## 0.1 数据来源边界（本模块 = 抽卡记录）

本模块与 [个人数据](profile.md)、[数据汇总](summary.md) 是仅有的 3 个读登录快照的模块。

| 功能 | 读什么 | 不读什么 |
|---|---|---|
| `fgo抽卡记录` | `model` 当年记录 + `meta.hist` + `gacha_names` | 个人数据卡 |
| `fgo全部抽卡记录` | 历史 `grid` + 卡池表 | 档案/图鉴 |
| `fgo时间轴` | 月度抽数/五星 + `meta.hist` | 年终总结逻辑 |

`fgo我的图鉴` 是个人数据；`fgo年终总结` 是数据汇总；`fgo羁绊户口` 是公共 wiki。

## 1. 需求背景与目标

- 问题：游戏只给「图鉴累计次数 + 当前副本 + 60 天逐抽」，没有完整抽卡流水。
- 目标：
  1. 当年记录尽量精确到池；不能确定的明确标「未确定」。
  2. 数量、出货率、福袋口径与 Chaldea 对齐。
  3. 历史记录可回溯（全部记录/时间轴/年度快照）。
- 非目标：还原 60 天前的逐抽时间；定位过期福袋的具体五星。

## 2. 前置知识

- 字段语义：[`../DATA-RULES.md`](../DATA-RULES.md) 第一、二节（`createdAt`/`totalGetNum`/`userGacha`/60 天）。
- 卡池数据：`gacha_names`（gachaId → 池名/类型/开池时间）、`gacha`（UP 名单）。
- 年度窗口：以「新年卡池开池时间」为界，不是 1 月 1 日。
- 人工修正：`overrides/year_pick.json`（年度自选）、`overrides/pool_spook.json`（歪池范围）、
  `overrides/year_record.json`（人工记录）。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| `rep.userSvtCollection` | 登录快照 | 图鉴累计（`totalGetNum`/`getNum`）|
| `rep.userSvt` | 登录快照 | 当前副本与获得时间 |
| `histories` | 登录快照 | 逐抽，约 60 天 |
| `userGacha.num` | 登录快照 | 每池抽数 |
| 卡池表 | `fgo.db` | 池名/类型/UP/开池时间 |
| 修正表 | `overrides/` | 自选、歪池、人工记录 |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 当年记录 | PNG/文字 | 按池分框，标 UP/福袋/歪/未定/自选/赠送 |
| 全部记录 | PNG/文字 | 已存档案 `grid` 按时间倒序 + 历史卡池 TOP10 |
| 时间轴 | PNG | 近 12 个月抽数/五星/出货率；右上角数据截至（`core/card_time.py`）|

## 5. 核心规则

### 5.1 年度窗口

- 国服 2026 年度从 **2025-12-30 新年池开池**开始；取不到开池时间退回 12-31。
- 12-30 及之后获得/开池的归下一年 1 月；12-25 圣诞池是当年最后一个池，不滚动。

### 5.2 收录范围

1. 图鉴首次获得在今年；
2. 往年获得、今年又抽到（`userSvt`）；
3. 逐抽记录里今年出的。
同一从者只取一次（`seen_sid`）。

### 5.3 来源判定（优先级）

1. `match_pool`：逐抽记录同一秒（±5s）有这只 → 精确归属。
2. `attribute_pool`：当时开着、最近 180 天内开、你抽过：
   - UP 名单含它 → 该池；
   - Destiny Order（七骑士/额外）→ 按职阶分组匹配；
   - 都没有 → 兜底「当时抽得最多、且能歪出它」的池。
3. 常驻/剧情池不单独成框 → 记「来源未确定」。
4. 逐抽区间内、前后 5 分钟没抽卡 → **赠送**（`src=gift`）。

### 5.4 歪池范围

| 从者类别 | 能歪到它的池 |
|---|---|
| 常驻 | 任何圣晶石池 |
| 剧情限定 | 只有剧情池/常驻池 |
| 限定 | 歪不出来（来源不明记未知）|
| 福袋 | 只有固定名单 |

个别池用 `overrides/pool_spook.json` 指定。

### 5.5 年度自选

- 只有活动窗内、没被 UP 池解释、且不是活动固定赠送的常驻/剧情限定五星，才可能算自选。
- 窗内前 `count` 只（优先 unknown、再按时间从早到晚）→ `src=pick`。
- 窗外不明来源 → 保持「未确定」，不判自选。
- **自选判定必须在分框之前执行**（改 src 后框要跟着变）。

### 5.6 福袋

- 11 抽 = 一次购买 = 同一时刻出五星；双黄（同一时刻）保留。
- 同池不同时刻多出的五星 → 挪到当时开着、还有空位的福袋池；挪不动记未知。
- 福袋容量 = `draws // 11`。

### 5.7 数量口径

- 当年第一只：`max(totalGetNum, getNum, treasureDeviceLv1)`（赠送 5 宝只记 1 次获得，但 NP=5）。
- 往年补抽的第 N 只：固定 1。
- 全部记录：同样取 `max(...)`。

### 5.8 分框与排序

- 按池名合并（复刻多个 gachaId 一个框）；同池同角色多次合并计数。
- 赠送/自选按「日期」各自成框，不能并进同一个框。
- 框按时间倒序；框内 UP → 福袋 → 歪 → 未定 → 自选/赠送。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 当年模型 | `core/account_card.py::card_model` | 收录/归属/分框/数量 |
| 全部记录 | `core/account_card.py::build_all` | 档案 grid + TOP10 |
| 归属 | `_match_pool` / `_attribute_pool` / `_spook_ok` / `_destiny_group` | 见规则 |
| 福袋 | `fix_bag_attribution` | 容量与双黄 |
| 时间轴 | `core/timeline.py` + `timeline_card.py` | `meta.monthly` 或现算 |
| 存储 | `core/hist_store.py` | 历史快照/逐抽 |
| 评级 | `core/rating.py` | 出货率 → S/A/B/C |
| 池名 | `core/poolname.py` | 短名/展示名 |

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 年度窗口 | 新年池 | 见 5.1 |
| 自选 | `overrides/year_pick.json` | 年度自选判定 |
| 歪池 | `overrides/pool_spook.json` | 特殊池范围 |
| 人工记录 | `overrides/year_record.json` | 修正结果 |

## 8. 验证

- 测试：`tests/test_year_pools.py`、`tests/test_pool_window.py`、`tests/test_timeline.py`、`tests/test_hist_store.py`
- 手工：`fgo抽卡记录`、`fgo全部抽卡记录`、`fgo时间轴`（别名 `fgo抽卡时间轴`）；与 Chaldea 对账（DATA-RULES 第五节）。

## 8.1 边界与命令路线

- 本模块**只做抽卡相关**：明细记录 + 抽卡时间轴 + 抽卡口径的汇总。
- 非抽卡的跨维度汇总（年度综合、账号/图鉴里程碑）归[数据汇总](summary.md)。
- 命令路线（已定）：
  - 当前：`fgo抽卡记录`（当年）、`fgo全部抽卡记录`、`fgo时间轴`（`fgo抽卡时间轴`）。
  - 以后：新增 `fgo最近抽卡记录` 顶替现在的 `fgo抽卡记录`；
    现在的 `fgo抽卡记录` 改为按年份的 `fgo2026抽卡记录`、`fgo2027抽卡记录`。
  - 改命令名时保留旧名做别名/指路，避免用户旧习惯失效。

## 9. 已知限制与坑

- 逐抽只有 60 天：更早的池只能靠累计次数 + 年度快照，归属会标「未确定」。
- 福袋过期后无法定位具体五星 → 卡片用问号占位。
- 常驻/剧情池不单独成框是产品规则，不是漏算。
- 自选判定顺序错了会导致「框里没有但记录里有」；改代码时先看 5.5。
- 80 骑以上 hd PNG 过大（base64 截断风险）→ 自动 WebP。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-08 | 明确只做抽卡相关汇总；记录命令路线（最近/按年份）| 本次 |
| 2026-12-09 | 随立绘/头像改日服原版核对（展示口径未变）| 本次 |
| 2026-12-09 | 时间轴补右上角数据截至 | 本次 |

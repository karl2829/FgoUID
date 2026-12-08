---
module: gacha-event
title: 卡池与活动
status: stable
updated: 2026-12-08
code: [core/gacha_card.py, core/event_card.py, core/calendar_card.py, core/poolname.py]
tests: [tests/test_year_pools.py, tests/test_pool_window.py]
depends: [wiki-data]
---

# 卡池与活动

## 0. 30 秒摘要

- 是什么：查近期/未来卡池、活动、日历（公告 + 活动 + 卡池时间轴）。
- 给谁用：`fgo卡池`、`fgo活动`、`fgo日历`。
- 关键文件：`core/gacha_card.py`、`core/event_card.py`、`core/calendar_card.py`、`core/poolname.py`。
- **不要做**：把国服/最新卡池按名字合并；把活动 ID 当卡池 ID；手改 `fgo.db` 的档期。

## 1. 需求背景与目标

- 问题：玩家想知道「现在开什么池/接下来有什么活动/今天有什么公告」。
- 目标：按时间展示当前+未来档期，标 UP/类型/进度；卡池短名可读。
- 非目标：预测未公布卡池；抓取实时公告正文（公告有单独模块）。

## 2. 前置知识

- `events`：`id, region, name, event_type, start_time, end_time, status, banner`。
- `gacha`：`id, region, name, gacha_type, status, start_time, end_time, up_servants, up_ids, banner`。
- `gacha_names`：游戏 `gachaId` → 池名/类型/开池时间（`data/gacha_ids.json`）。
- **卡池 ID 含日期+名称**，国服/最新 ID 不同，不能按名称跨区合并；活动 ID 也不同。
- 术语见 [`../GLOSSARY.md`](../GLOSSARY.md)。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| 活动 | `events`（wiki canonical）| 当前+未来，按开始时间 |
| 卡池 | `gacha` + `gacha_names` | 横幅/UP/短名 |
| 公告 | `news` 表 | 官网公告 |
| 短名 | `overrides/gacha_short.json` + `core/poolname.py` | 人工短名优先，其次规则 |
| 指令参数 | 用户 | `fgo卡池 [词]`、`fgo活动 [词]`、`fgo日历` |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 卡池卡 | PNG/文字 | 时间轴 + UP 头像 + 横幅 |
| 活动卡 | PNG/文字 | 横幅 + 标题 + 时间条 |
| 日历卡 | PNG/文字 | 公告/活动/卡池分泳道时间轴 |

## 5. 核心规则

1. 活动：当前+未来，按开始时间排序；无横幅降级文字。
2. 卡池：按开池时间；UP 名单来自 `gacha.up_servants/up_ids`；短名人工优先。
3. 进度：国服/最新档期各自展示，不合并；「最新」只用于前瞻。
4. 时间统一按国服时区展示；跨年池归到开池年份（见 gacha-history 年度窗口）。
5. 日历：公告 + 活动 + 卡池三条泳道，按时间排；翻页/缓存按卡片实现。

## 6. 实现方案

| 层 | 文件 | 说明 |
|---|---|---|
| 卡池 | `core/gacha_card.py` | 模型 + 模板 `gacha_card.html` |
| 活动 | `core/event_card.py` | 模型 + 模板 `list_card.html`/`event_card.html` |
| 日历 | `core/calendar_card.py` | `news` + 活动 + 卡池 |
| 短名 | `core/poolname.py` | 规则短名；人工表覆盖 |
| 数据 | `gacha` / `events` / `gacha_names` / `news` | 由 wiki 同步写入 |

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 数据进度 | 国服 | 展示哪套档期 |
| 短名表 | `overrides/gacha_short.json` | 池名可读性 |
| 画质 | 高清 | 大图 WebP |

## 8. 验证

- 测试：`tests/test_year_pools.py`、`tests/test_pool_window.py`
- 手工：`fgo卡池`、`fgo活动`、`fgo日历`；与游戏内公告/卡池时间对照。

## 9. 已知限制与坑

- 卡池/活动 ID 不同，跨区同名不是同一条记录；不要按名称 join。
- 公告正文可能含 HTML/换行，卡片只取标题+时间，详情给文字。
- 无横幅/无 UP 名单时降级，不要显示空图。
- 日历泳道按数据量自适应，活动过多时先截断再提示。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-08 | 建立模块文档（P1）| 本次 |

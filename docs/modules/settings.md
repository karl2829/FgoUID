---
module: settings
title: 设置相关
status: stable
updated: 2026-12-08
code: [core/settings.py, core/settings_card.py, core/blacklist.py, core/feedback.py, core/diag.py, core/help_card.py]
tests: [tests/test_settings.py, tests/test_admin.py, tests/test_feedback.py, tests/test_diag.py, tests/test_help_card.py]
depends: []
---

# 设置相关

## 0. 30 秒摘要

- 是什么：用户/群偏好开关、黑名单、反馈、帮助与诊断。
- 给谁用：`fgo设置`、`fgo设置抽卡记录`、`fgo拉黑/解黑/黑名单`、`fgo问题`、`fgo帮助`、`fgo诊断`。
- 关键文件：`core/settings.py`（偏好）、`core/settings_card.py`、`core/blacklist.py`、
  `core/feedback.py`、`core/diag.py`、`core/help_card.py`。
- **不要做**：用 GsCore 插件配置存“用户当场改”的开关；把设置写进 `fgo.db`。

## 1. 需求背景与目标

- 问题：出图/语言/画质/限频等偏好要“发指令当场生效”，不能重启。
- 目标：按群/按人隔离、默认值明确、卡片可读、管理操作有权限。
- 非目标：插件级全局配置（那套在 GsCore 配置里）。

## 2. 前置知识

- 作用域：群聊按群（`g:<群号>`），私聊按人（`u:<QQ号>`）；`scope_of(ev)` 决定。
- 存储：`<data>/FGOUID/settings.json`；没设置过的键用默认值，不写盘。
- 黑名单写 GsCore 的 SV 配置 `black_list`，由框架在分发阶段拦截。
- 术语见 [`../GLOSSARY.md`](../GLOSSARY.md)。

## 3. 输入

| 指令 | 参数 | 说明 |
|---|---|---|
| `fgo设置` | — | 出设置卡 |
| `fgo设置 <项> <值>` | 出图/语言/画质/技能/数据进度/限频/公告/抽卡记录 | 当场生效 |
| `fgo设置抽卡记录` | 开/关 | 逐抽记录累积策略 |
| `fgo拉黑/解黑/黑名单` | QQ | 仅管理员 |
| `fgo问题 <描述>` | — | 追加到 `feedback.jsonl` |
| `fgo帮助` / `fgo诊断` | — | 说明卡 / 自检 |
| `fgo公告测试` / `fgo推送测试` | — | 手动发最近一条维护公告，检查推送/渲染链路 |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 设置卡 | PNG/文字 | 当前值 + 指令表 |
| 设置结果 | 文字 | 改完提示当前值 |
| 黑名单结果 | 文字 | 管理员操作 |
| 反馈 | 文件 | `data/FGOUID/feedback.jsonl`（append-only）|
| 诊断 | 文字 | 数据/素材/渲染/账号自检 |
| 公告测试 | 文字/卡片 | 最近一条维护公告 |

## 5. 核心规则

### 5.1 设置项与默认值

| 键 | 默认 | 取值 |
|---|---|---|
| `image` 出图 | 开 | 开/关 |
| `lang` 语言 | 中文 | 中/日 |
| `quality` 画质 | 高清 | hd/std/lite |
| `skill` 技能数值 | 精简 | 精简（Lv.1/6/10）/完整 |
| `region` 数据进度 | 国服 | 国服/最新 |
| `rate` 限频 | 12 次/分 | 0 = 不限 |
| `notice` 公告订阅 | 关 | 开/关 |
| `hist` 抽卡记录 | 保留 | 开/关 |

### 5.2 规则

1. 群聊设置对群内所有人生效；私聊设置只影响本人。
2. 改设置当场生效，不需要重启；未设置的键读默认值。
3. `fgo设置` 的卡片与文字共用 `format_settings()`，出图失败降级文字。
4. 黑名单直接改 GsCore `black_list`，插件内不另存一份。
5. 反馈只追加不修改；`fgo问题列表` 倒序展示最近 N 条。
6. 诊断只读、不联网；缺数据不抛异常。

## 6. 实现方案

| 层 | 文件 | 说明 |
|---|---|---|
| 偏好 | `core/settings.py::get/put/all_of/scope_of` | 读写 settings.json；默认值 |
| 设置卡 | `core/settings_card.py` | 模型 + `settings_card.html` |
| 指令 | `__init__.py::fgo_settings/fgo_set_*` | 参数解析/校验 |
| 黑名单 | `core/blacklist.py` | GsCore SV 配置 |
| 反馈 | `core/feedback.py` | JSONL 追加/列表 |
| 帮助/诊断 | `core/help_card.py`、`core/diag.py` | 说明卡/自检 |
| 公告测试 | `__init__.py::fgo_notice_test` + `core/news.py` | 拉最近公告并推送 |

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| settings.json | 空 | 用户偏好 |
| 限频 | 12/分 | 所有指令入口 |
| 公告推送 | 关 | 每小时扫描（白天）|

## 8. 验证

- 测试：`tests/test_settings.py`、`tests/test_admin.py`、`tests/test_feedback.py`、`tests/test_diag.py`、`tests/test_help_card.py`
- 手工：`fgo设置` → 改画质/数据进度 → 再发设置卡确认；`fgo诊断` 四段有数；`fgo公告测试` 能发一条公告。

## 9. 已知限制与坑

- GsCore 插件配置与 `settings.json` 是两套：前者全局、需重启；后者当场生效。
- `fgo设置` 的项名有别名（数据进度/进度、出图/图片…），新增项要同时改 `SETTING_ITEMS`、`LABELS`、`CHOICES`、设置卡。
- 黑名单是框架级拦截，被拉黑用户不会收到“你被拉黑”提示。
- 诊断不联网：素材缺失只报数量，不自动下载。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-08 | 设置卡补数据进度；区服文案改数据进度 | dde0fae / a7c0b9d |
| 2026-12-08 | 建立模块文档（P1）| 本次 |

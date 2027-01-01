---
module: fun
title: 趣味模块
status: stable
updated: 2027-01-02
code: [core/class_icons.py, core/fun.py, core/waifu_card.py, commands/fun.py, commands/runtime.py]
tests: [tests/test_class_icons.py, tests/test_fun_waifu.py]
depends: [login-import, wiki-data]
---

# 趣味模块

## 0. 30 秒摘要

- 是什么：轻量互动——今日老婆 / 今日老公。
- 给谁用：`fgo今日老婆`、`fgo今日老公`。
- 关键文件：`core/fun.py`、`core/waifu_card.py`。
- **不要做**：把随机结果做成真随机（同人同天必须固定）；把「周常」塞进来（那是个人数据）。

## 1. 需求背景与目标

- 问题：玩家想要每天一个确定的“老婆/老公”，可重复、不冒犯。
- 目标：同人同天结果固定；排除不可获得剧情从者。
- 非目标：抽卡建议、强度榜。

## 2. 前置知识

- 候选池：CN 可获得从者（剔除 `enemyCollectionDetail` / 不可获得）。
- 结果复用从者卡渲染（[`../RENDERING.md`](../RENDERING.md)）。
- 术语见 [`../GLOSSARY.md`](../GLOSSARY.md)。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| `fgo今日老婆` / `fgo今日老公` | 用户 | 无参数 |
| 用户 ID + 日期 | 事件 | 作为确定性种子 |
| 候选池 | `servant_entities` | `cn_released=1` 且可获得 |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 今日老婆/老公 | PNG/文字 | 从者卡 + 日期；出图失败降级文字 |

## 5. 核心规则

1. 确定性：`sha1(user_id + 日期 + 盐)` 对候选池取模；同人同天结果固定。
2. 候选池排除不可获得/剧情 NPC，避免抽到敌人。
3. 性别筛选：老婆池/老公池按 `gender` 过滤（缺性别不猜）。
4. 结果只读，不写用户数据。

## 6. 实现方案

| 层 | 文件 | 说明 |
|---|---|---|
| 选人 | `core/fun.py` | 种子、候选池、性别过滤 |
| 卡片 | `core/waifu_card.py` | 复用从者卡模型/模板 |
| 指令 | `commands/fun.py::fgo_waifu/fgo_husband` | 入口 |

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 盐 | 代码内置 | 改动会变历史结果 |
| 画质 | 高清 | 卡片质量 |

## 8. 验证

- 测试：`tests/test_fun_waifu.py`
- 手工：同一天重复 `fgo今日老婆` 结果一致；`fgo今日老公` 只出男性候选。

## 9. 已知限制与坑

- 改盐/候选池会让“今天是谁”变化，属于产品行为，改前说明。
- 候选池依赖 wiki 数据（进度/可获得），数据未同步时会偏少。
- 从者卡模板/缓存规则变化会直接影响本卡。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-28 | 共享 `commands/runtime.py` 的运行时 DB 更新调度调整（不再每 6 小时轮询，改发布窗口 + 兜底），本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 接入运行时 DB 自动更新（bootstrap/数据目录）与本模块共享的 `core/db.py` DB 路径选择，本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 新增预热自动补齐/查询后立绘预取，本模块行为未变 | 本次 |
| 2026-12-25 | 共享 `commands/runtime.py` 新增羁绊户口从者反查分支，本模块行为未变 | 本次 |
| 2026-12-23 | 共享 `commands/runtime.py`/卡池数据读取更新（特殊池可获得名单字段），本模块行为未变 | 本次 |
| 2026-12-22 | 职阶图标统一：今日老婆卡职阶图标改用 `core/class_icons.py`（兽阶归 `beast`，未知 `cls_unknown.png`） | 本次 |
| 2026-12-18 | 今日老婆卡标题 44px（原 54px）、内边距 40、bleed 40；页脚补版权（同批） | 本次 |
| 2026-12-18 | 今日老婆卡页脚补「版权所有 TYPE-MOON / FGO PROJECT」（页脚硬规则）| 本次 |
| 2026-12-15 | 老婆卡星级改用统一 `stars.span()`（去掉 19px 单独字号，跟随 `STAR_PX=17`） | 本次 |
| 2026-12-08 | `fgo周常`（旧称 `fgo日常`）移到个人数据模块；本模块只保留今日老婆/老公 | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/fun.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | 共享 `commands/runtime.py` 的安全/异步/落盘修复，本模块行为未变 | 本次 |
| 2026-12-22 | 共享 `commands/runtime.py` 的 `usv_raw` 多副本合并修复（`core/usv.py`），本模块行为未变 | 本次 |
| 2026-12-29 | 共享 `commands/runtime.py` 登记账号密码网页登录 handler（`fgo_password_login`），登录同步支持无 bot；本模块行为未变 | 本次 |
| 2026-12-31 | 共享 `commands/runtime.py` 支持读取上一年度年卡；本模块行为未变 | 本次 |
| 2027-01-02 | 共享文件仅同步字段语义注释（首次遭遇≠获得时间，runtime/account_card/year_rebuild），本模块业务行为未变 | 本次 |

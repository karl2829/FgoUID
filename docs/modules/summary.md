---
module: summary
title: 年终总结
status: stable
updated: 2026-12-08
code: [core/summary.py, core/summary_card.py, core/account_card.py]
tests: [tests/test_summary.py]
depends: [gacha-history, profile]
---

# 年终总结

## 0. 30 秒摘要

- 是什么：按年度汇总抽卡：总抽/福袋/五星/出货率/欧非/最欧最非/年度最佳。
- 给谁用：`fgo年终总结`（12-15 ~ 次年 1-15 开放，可带年份）。
- 关键文件：`core/summary.py`（模型）、`core/summary_card.py`（卡片）。
- **不要做**：把“今年”与“当前年度窗口”混为一谈；重复计算跨年快照。

## 1. 需求背景与目标

- 问题：玩家想看全年抽卡成绩单，但逐抽记录只有 60 天。
- 目标：用累计次数 + 年度快照 + 逐抽，给出可解释的年度统计；跨年可查往年。
- 非目标：精确到每一抽的时间线（见 gacha-history）。

## 2. 前置知识

- 年度窗口以「新年卡池开池」为界（见 [`gacha-history.md`](gacha-history.md)）。
- 跨年：`userprofile.save` 把上一年模型存 `meta.prev_model`。
- 统计口径见 [`../DATA-RULES.md`](../DATA-RULES.md) 第二节。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| 当前/往年模型 | `userprofile` + `meta.prev_model` | 年度快照 |
| 抽卡记录 | `account_card` 的年度模型 | 总抽/五星/福袋 |
| 评级 | `core/rating.py` | 欧非 |
| 年份参数 | 用户 | `fgo年终总结 2025` |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 年终总结卡 | PNG/文字 | 总抽/福袋/五星/出货率/欧非/最欧最非/年度最佳 |

## 5. 核心规则

1. 开放窗口：12-15 ~ 次年 1-15；窗口外可查往年但需年份参数。
2. 跨年数据取 `meta.prev_model`，不把上一年算进今年。
3. 福袋/自选/赠送按 gacha-history 的口径扣除或单列。
4. 最欧/最非按单池出货率或抽数判定（实现内定义），避免用单抽运气。

## 6. 实现方案

| 层 | 文件 | 说明 |
|---|---|---|
| 模型 | `core/summary.py::build` | 年度统计 |
| 卡片 | `core/summary_card.py` | 模板 `summary_card.html` |
| 入口 | `__init__.py::fgo_summary` | 窗口/年份解析 |

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 开放窗口 | 12-15 ~ 1-15 | 是否可查当年 |
| 数据进度 | 国服 | 分母/评级 |

## 8. 验证

- 测试：`tests/test_summary.py`
- 手工：`fgo年终总结`、`fgo年终总结 2025`；与当年抽卡记录总数对账。

## 9. 已知限制与坑

- 逐抽过期后，年度统计只能靠累计次数 + 快照；不要承诺“精确到池”。
- 跨年窗口以新年池为界，1 月 1 日不是分界。
- 往年数据依赖 `meta.prev_model`；用户清档/换号后无法补。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-08 | 建立模块文档（P1）| 本次 |

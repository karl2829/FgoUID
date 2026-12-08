---
module: gacha-history
title: 抽卡记录
status: draft
updated: 2026-12-08
code: [core/timeline.py, core/timeline_card.py, core/hist_store.py, core/rating.py, core/poolname.py]
tests: [tests/test_hist_store.py, tests/test_timeline.py, tests/test_year_pools.py]
depends: [login-import, gacha-event]
---

# 抽卡记录

> 状态：**P1 待迁移**（骨架已建，内容未填）。
> 迁移来源：docs/FEATURES.md 抽卡记录/时间轴段、docs/DATA-RULES.md
> 填完后把 `status` 改为 `stable`，并在「变更记录」写日期与提交。

## 待办

- [ ] 按 [`_TEMPLATE.md`](_TEMPLATE.md) 的 10 节填需求背景、输入输出、核心规则、实现方案、验证、坑。
- [ ] 校对 `code:` / `tests:` 元数据，删掉已退役文件。
- [ ] 旧文档对应段落改成“已迁移 → 本页”链接。

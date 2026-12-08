---
module: bond-bonus
title: 礼装羁绊加成
status: draft
updated: 2026-12-08
code: [core/bond_rank.py, core/bond_rank_card.py, tools/sync_bond_bonus.py, tools/sync_bond_bonus_svt.py, tools/verify_bond_bonus.py]
tests: [tests/test_bond_cond.py]
depends: [wiki-data]
---

# 礼装羁绊加成

> 状态：**P1 待迁移**（骨架已建，内容未填）。
> 迁移来源：docs/FEATURES.md 羁绊加成礼装段、docs/DATA-SOURCES.md
> 填完后把 `status` 改为 `stable`，并在「变更记录」写日期与提交。

## 待办

- [ ] 按 [`_TEMPLATE.md`](_TEMPLATE.md) 的 10 节填需求背景、输入输出、核心规则、实现方案、验证、坑。
- [ ] 校对 `code:` / `tests:` 元数据，删掉已退役文件。
- [ ] 旧文档对应段落改成“已迁移 → 本页”链接。

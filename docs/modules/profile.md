---
module: profile
title: 档案数据
status: draft
updated: 2026-12-08
code: [core/account_card.py, core/collection_card.py, core/bond_list.py, core/bond_list_card.py, core/coins_card.py]
tests: [tests/test_account_model.py, tests/test_bond_list.py]
depends: [login-import, wiki-data]
---

# 档案数据

> 状态：**P1 待迁移**（骨架已建，内容未填）。
> 迁移来源：docs/FEATURES.md 档案/图鉴/硬币/我的羁绊段
> 填完后把 `status` 改为 `stable`，并在「变更记录」写日期与提交。

## 待办

- [ ] 按 [`_TEMPLATE.md`](_TEMPLATE.md) 的 10 节填需求背景、输入输出、核心规则、实现方案、验证、坑。
- [ ] 校对 `code:` / `tests:` 元数据，删掉已退役文件。
- [ ] 旧文档对应段落改成“已迁移 → 本页”链接。

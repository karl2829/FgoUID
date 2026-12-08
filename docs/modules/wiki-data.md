---
module: wiki-data
title: wiki 数据与同步
status: draft
updated: 2026-12-08
code: [tools/sync_from_wiki.py, tools/sync_all.py, tools/sync_cards_all.py, tools/sync_ce.py]
tests: [tests/test_sync_all.py, tests/test_data_contract.py]
depends: []
---

# wiki 数据与同步

> 状态：**P1 待迁移**（骨架已建，内容未填）。
> 迁移来源：docs/DATA-SOURCES.md、docs/WIKI-FIRST.md、docs/FEATURES.md §2
> 填完后把 `status` 改为 `stable`，并在「变更记录」写日期与提交。

## 待办

- [ ] 按 [`_TEMPLATE.md`](_TEMPLATE.md) 的 10 节填需求背景、输入输出、核心规则、实现方案、验证、坑。
- [ ] 校对 `code:` / `tests:` 元数据，删掉已退役文件。
- [ ] 旧文档对应段落改成“已迁移 → 本页”链接。

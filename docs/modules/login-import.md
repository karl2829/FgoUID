---
module: login-import
title: 登录 / 导入
status: draft
updated: 2026-12-08
code: [core/login.py, core/import_json.py, core/snapshot.py, core/userprofile.py]
tests: [tests/test_snapshot.py, tests/test_userprofile_archive.py]
depends: []
---

# 登录 / 导入

> 状态：**P1 待迁移**（骨架已建，内容未填）。
> 迁移来源：docs/DATA-RULES.md 前半、docs/FEATURES.md 登录/导入段
> 填完后把 `status` 改为 `stable`，并在「变更记录」写日期与提交。

## 待办

- [ ] 按 [`_TEMPLATE.md`](_TEMPLATE.md) 的 10 节填需求背景、输入输出、核心规则、实现方案、验证、坑。
- [ ] 校对 `code:` / `tests:` 元数据，删掉已退役文件。
- [ ] 旧文档对应段落改成“已迁移 → 本页”链接。

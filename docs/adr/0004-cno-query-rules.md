# 0004. 编号查询规则

- 状态：accepted
- 日期：2026-12-08
- 相关：[alias](../modules/alias.md)、[search-routing](../modules/search-routing.md)

## 背景

`fgo215` 命中了图鉴 No.215（斯卡哈·斯卡蒂），但 215 也是剑式的真实别名；
同时别名表把「等于自身图鉴编号」的数字也当别名存，导致自由查询把 NO.id 当叫法。

## 选项

1. 所有查询都先按图鉴编号解析。
2. 只有显式指令查编号；自由查询/别名只认名称与别名。

## 决定

采用方案 2：

- `fgo从者 215` / `fgo礼装 34`：编号/名称优先，别名兜底。
- `fgo215` / `fgo别名 215`：只认名称/别名，不查编号。
- 别名表不存「等于自身图鉴编号」的数字；真实数字别名保留（如剑式 215）。
- 别名卡显示数字别名，但等于自身图鉴编号的不重复显示。

## 影响

- `find_servants/find_ces/resolve` 增加 `allow_cno`；自由查询传 `False`。
- `sync_from_wiki` 写入别名时跳过自身 cno；`builtin_aliases` 过滤规则调整。
- 测试 `tests/test_query_rules.py` 守卫行为。

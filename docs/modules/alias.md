---
module: alias
title: 别名系统
status: stable
updated: 2027-01-02
code: [core/class_icons.py, core/aliases.py, core/alias_card.py, core/db.py, tools/fix_default_aliases.py, tools/sync_from_wiki.py, commands/alias.py, commands/runtime.py]
tests: [tests/test_class_icons.py, tests/test_aliases.py, tests/test_alias_card.py, tests/test_query_rules.py, tests/test_alias_clean.py]
depends: [wiki-data, search-routing]
---

# 别名系统

## 0. 30 秒摘要

- 是什么：把「玩家叫法」映射到从者/礼装/御主衣服实体；分**内置**与**自定义**两类。
  内置别名的硬规则：**一个别名只命中一个条目**；命中不了唯一目标的别名直接删掉。
- 给谁用：自由查询 `fgo<词>`、`fgo别名`、别名添加/删除、卡片显示，以及按从者名查询的指令（含 `fgo从者特攻对象 <从者>`，走 `find_servants`）。
- 关键文件：`core/aliases.py`（自定义别名存储）、`core/alias_card.py`（别名卡）、
  `core/db.py`（内置别名查询）、`tools/sync_from_wiki.py`（内置别名落库；解析/过滤在 wiki `scripts/gen_db_contracts.py`）。
- **不要做**：把图鉴编号当别名；把正式名当别名；保留拼音缩写；让内置别名可删。

## 1. 需求背景与目标

- 问题：FGO 从者/礼装叫法极多（全名、简称、拼音、日文、外号），用户不会记全名。
- 目标：
  1. 一条查询词能命中名称、日文名、内置别名、自定义别名。
  2. 别名指向明确；添加/查询目标多命中时按统一默认口径选本体（从者 > 礼装 > 御主衣服，同类型图鉴编号最小），不乱选；可用类型/职阶/星级前缀显式指定。
  3. 内置别名来自 wiki（可追溯），自定义别名可增删。
- 非目标：不做模糊语义；拼音缩写已从内置别名表清除（2026-12-09）。

## 2. 前置知识

- 实体类型：`servant` / `ce` / `mystic`。
- 内置别名来源：`<wiki>/data/alias_map.json`（人工维护 + Mooncell 昵称整理），
  先跑 `<wiki>/scripts/clean_aliases.py` 清理，再由 wiki `scripts/gen_db_contracts.py::build_servants_base`
  过滤正式名/自身 cno，生成 `data/servants_base.json` 并在 FGOUID `sync_from_wiki.py` 落 `aliases` 表。
- **正式名不写别名表**：从者/礼装/御主衣服/活动的正式名走各自 `name` 字段查询，
  别名表只放真正的叫法。2026-12-16 起正式名集合也包含 JP-only 从者的中文试译名
  （canonical 标题 `# 中文译名｜日文原名`；fgo-wiki `clean_aliases.py` 纳入），因此「代达罗斯」等
  中文试译正式名直接从内置别名表删除，不能再作为别名重复命中。
  2026-12-20 补充：正式名会随每日同步变化（如 9947530 中文试译名转正为「马里斯·迦勒底亚斯」），
  wiki `scripts/gen_db_contracts.py::_load_formal_names` 直接读当前 canonical 标题并在生成契约前过滤，
  不再依赖 wiki `alias_map.json` 是否已重新跑过 `clean_aliases.py`。
- 自定义别名：`<data>/FGOUID/user_aliases.json`，全局 `bot` 桶（老的 `g:`/`u:` 分桶会自动并入）。
- 编号规则见 [`../GLOSSARY.md`](../GLOSSARY.md) 第三节。

## 3. 输入

| 输入 | 来源 | 示例 |
|---|---|---|
| 2026-12-19 | 发布审计：仓库脱敏，数据源文件改相对路径/维护者账号信息外置；行为不变 | 本次 |
| 查询词 | 用户 | `fgoC呆`、`fgo215`、`fgo别名 剑 5星 两仪式` |
| 添加/删除 | 用户 | `fgo别名 添加 摩根 蛾子王`、`fgo别名 删除 蛾子王` |
| 内置别名 | wiki `alias_map.json`（已清理） | 只含真实别名；正式名不入库 |
| 手工修正 | `overrides/aliases.json` | 指向某名字的额外叫法 |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 命中实体 | 查询结果 | 别名精确命中时直接出卡；多命中按默认项选本体 |
| 别名卡 | PNG/文字 | 默认别名（内置）+ 自定义别名两栏 |
| 写入 | `user_aliases.json` | 全局生效，按添加时间倒序 |

## 5. 核心规则

### 5.1 查询优先级

1. 自定义别名精确命中（`alias_store.find`）→ 直接该实体。
2. 内置别名精确命中（`alias_types` 只有一种类型时）→ 该类型检索。
3. 名称/图鉴编号（仅 `fgo从者`/`fgo礼装`）→ 名称前缀/包含。
4. 自由查询 `fgo<词>` 与 `fgo别名` **不查编号**（`allow_cno=False`）。

### 5.2 数字别名

- 等于自身图鉴编号的纯数字**不写进 `aliases`**（那是 NO.id，不是叫法）。
- 真实数字别名保留（如剑式 `215`），但 `fgo从者 215` 仍优先按 No.215 查。
- 别名卡显示数字别名，但等于自身图鉴编号的不重复显示（卡面已有「图鉴 No.」）。

### 5.3 添加/删除

- 添加：`fgo别名 添加 <名称/叫法> <叫法>`；目标多命中时按默认项选本体（类型优先 从者 > 礼装 > 御主衣服，同类型图鉴编号最小），不再列候选；可用 `礼装` 等类型前缀、或 `剑 5星 宫本武藏` 这类职阶/星级前缀指定目标。
- 正式名拒绝：`fgo别名 添加 摩根 摩根` 这类会提示“这是正式名”，直接发名字即可。
- 冲突：同名已指向别的条目 → 提示先删；指向同条目 → 提示已存在。
- 内置别名不可删；保留词（`从者`/`礼装`/`图鉴`…）不能当别名。
- 别名长度 ≤ 20 字，空值拒绝。

### 5.4 唯一性规则（2026-12-09 定）

| 情况 | 处理 |
|---|---|
| 别名等于任何实体正式名（从者/礼装/御主衣服）| 删除别名 |
| 拼音简写/缩写（纯小写 ASCII，官方英文名除外）| 删除 |
| 指向多个从者、但基础名相同（同角色多形态）| 改指向「本体」（图鉴编号最小）|
| 跨角色歧义（`威廉`、`玛丽`、`Lily` 等）| 删除，不猜 |
| 数字别名（`215`、`1001`）| 保留；别名系统不再按编号查询 |
| 单目标别名 | 保留 |

清理脚本：`<wiki>/scripts/clean_aliases.py`（`--dry-run` / `--report`）。
同步后 `tests/test_alias_clean.py` 会检查：无多目标别名、别名不等于正式名、拼音缩写已清。

### 5.5 显示

- 别名卡两栏：**默认别名**（内置，排除等于自身图鉴编号的数字）+ **自定义别名**（不显示作者 QQ）。
- 内置别名只从 `aliases` 表取；`overrides/aliases.json` 的额外叫法合并进默认别名。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 内置写入 | wiki `scripts/gen_db_contracts.py::build_servants_base` → `tools/sync_from_wiki.py` | 读 `alias_map.json` + canonical 标题，过滤所有正式名（含新转正试译名）与等于自身 cno 的纯数字，写 `data/servants_base.json`；FGOUID 只按契约写 `aliases` |
| 清理 | `<wiki>/scripts/clean_aliases.py` | 正式名/拼音/歧义清理，同角色指向本体 |
| 正式名校验 | `core/db.py::entity_name_exists` | 添加别名时拒绝正式名 |
| 内置修正 | `tools/fix_default_aliases.py` | 同名从者的别名按职阶/编号归位 |
| 查询 | `core/db.py::find_servants` / `alias_targets` / `alias_types` / `builtin_aliases` | 从者卡/特攻对象等指令先查自定义别名再查内置别名；别名 → 实体；卡面显示 |
| 自定义 | `core/aliases.py::add/remove/list_of/for_target` | `user_aliases.json`，`bot` 桶，线程锁 |
| 别名卡 | `core/alias_card.py::model_for/alias_html` | 内置+自定义两栏；数字别名过滤规则 |
| 指令 | `commands/alias.py::fgo_alias`、`commands/runtime.py::_alias_query` | 添加/删除/查询；查询 `allow_cno=False` |
| 自由查询 | `core/search.py::resolve` | 先自定义、再内置别名、再名称 |

数据流：

```text
wiki alias_map.json → sync_from_wiki → aliases 表 → alias_targets/alias_types
用户添加 → user_aliases.json → alias_store.find → 命中实体
```

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| `MAX_ALIAS` | 20 | 单个别名最大长度 |
| `SCOPE` | `bot` | 全局共用；旧分桶自动迁移 |
| `RESERVED` | 指令词集合 | 禁止占用 |

## 8. 验证

- 测试：`tests/test_aliases.py`、`tests/test_alias_card.py`、`tests/test_query_rules.py`、`tests/test_alias_clean.py`
- 手工：
  - `fgoC呆` → 阿尔托莉雅·卡斯特
  - `fgo215` → 剑式（别名）；`fgo从者 215` → 斯卡蒂（No.215）
  - `fgo别名 剑 5星 两仪式` → 别名卡含 `215`
  - `fgo别名 添加 摩根 蛾子王` → 再发 `fgo蛾子王` 命中摩根
  - `fgo别名 添加 阿尔托莉雅·卡斯特 汇呆` → `fgo从者特攻对象 汇呆` 命中该从者

## 9. 已知限制与坑

- `alias_map.json` 是人工维护；改完必须跑 `clean_aliases.py` → `sync_from_wiki`。
- 同名变体的正式名查询命中多个时按默认项取本体（同类型图鉴编号最小）；别名仍强制唯一。
- `aliases` 表有 CN/JP 两行重复，查询用 `DISTINCT` 去重；不要按行数统计“别名个数”。
- 自由查询不查编号后，`fgo34` 这类纯数字不会命中；需要编号请用 `fgo从者 34`。
- 自定义别名（`user_aliases.json`）是用户数据，不做批量清理；新增时按正式名/冲突规则拦截。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-28 | 共享 `commands/runtime.py` 的运行时 DB 更新调度调整（不再每 6 小时轮询，改发布窗口 + 兜底），本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 接入运行时 DB 自动更新（bootstrap/数据目录）与本模块共享的 `core/db.py` DB 路径选择，本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 新增预热自动补齐/查询后立绘预取，本模块行为未变 | 本次 |
| 2026-12-26 | 别名添加/别名查询/自由查询多命中改用默认项（类型优先 + 同类型本体/图鉴编号最小），不再列候选；`fgo宝石翁` 等 overrides 别名按精确别名直出 | 本次 |
| 2026-12-25 | 共享 `commands/runtime.py` 新增羁绊户口从者反查分支，本模块行为未变 | 本次 |
| 2026-12-23 | 共享 `commands/runtime.py`/卡池数据读取更新（特殊池可获得名单字段），本模块行为未变 | 本次 |
| 2026-12-22 | 职阶图标统一：别名卡条目职阶图标改指根 `assets/cls_*`（`core/class_icons.py`），`BeastEresh` 等兽阶归 `beast`，未知用 `cls_unknown.png` | 本次 |
| 2026-12-18 | 页脚字号 10.5→12.5px、颜色 #8E9CB0 提亮 | 本次 |
| 2026-12-20 | `sync_from_wiki` 写入前按 canonical 正式名过滤别名：旧中文试译名转正后不再重复进 `aliases` | 本次 |
| 2026-12-18 | 别名库卡标题 44px、职阶显示改全中文（由「伪」→「伪装者」等）、内边距 40、bleed 40 | 本次 |
| 2026-12-08 | 编号查询规则；215 归剑式；`グレイ` 归格蕾；数字别名显示规则 | 95eab31 / 4d7e279 / eb56976 |
| 2026-12-08 | 建立模块文档（P1）| 本次 |
| 2026-12-09 | 别名唯一化：清理正式名/拼音/跨角色歧义；同角色指向本体；正式名拒绝添加 | 本次 |
| 2026-12-09 | 修正 Alter 别名：黑无毛→No.3，骑无毛→No.179 | 本次 |
| 2026-12-16 | 从者名查询（`find_servants`）统一读取用户自定义别名；`fgo从者特攻对象` 等指令可用 `汇呆` 等别名 | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/alias.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | 共享 `commands/runtime.py` 的安全/异步/落盘修复，本模块行为未变 | 本次 |
| 2026-12-22 | 共享 `commands/runtime.py` 的 `usv_raw` 多副本合并修复（`core/usv.py`），本模块行为未变 | 本次 |
| 2026-12-29 | 共享 `commands/runtime.py` 登记账号密码网页登录 handler（`fgo_password_login`），登录同步支持无 bot；本模块行为未变 | 本次 |
| 2026-12-31 | 共享 `commands/runtime.py` 支持读取上一年度年卡；本模块行为未变 | 本次 |
| 2027-01-02 | 共享文件仅同步字段语义注释（首次遭遇≠获得时间，runtime/account_card/year_rebuild），本模块业务行为未变 | 本次 |

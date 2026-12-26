# 0010. 多命中不再列候选，统一取默认项

- 状态：accepted
- 日期：2026-12-26
- 相关：`docs/modules/search-routing.md`、`docs/modules/alias.md`、`docs/modules/wiki-data.md`、`docs/modules/profile.md`、`docs/modules/summary.md`、`docs/modules/bond-bonus.md`、`docs/modules/chaldea.md`

## 背景

`fgo<名称>` 以及显式名称查询（从者/礼装/御主衣服、资料/立绘/素材、强化、特攻对象、别名、硬币、年度从者、阵容、羁绊户口/礼装等）在命中多个对象时统一回复候选列表，让用户再发一次指令收窄。实际体验割裂：同角色不同职阶/灵基、同名从者与礼装撞名、或自由查询跨类型命中时，用户本来只想看最常用的那一位，却先收到一段列表。

## 选项

- **A. 统一默认项（采用）**：按固定优先级自动出卡，不再列候选：
  1. 类型优先：从者 > 礼装 > 御主衣服（通用 `fgo<名称>`；显式类型指令只在该类型内选）。
  2. 同类型内「本体」优先：图鉴编号（NO.）最小的优先，即 `servant_cno.cno` / `ce_details.collection_no` 升序；没有编号时按数字 ID 升序（御主衣服同上）。与别名清理规则「同角色多形态指向图鉴编号最小」一致。
  3. 已存在更具体的匹配优先级保留：自定义别名/内置别名精确命中 > 名称查询；同一类型内 `find_*` 已有的精确名 > 前缀/包含等匹配层不变。
  4. 命令语义过滤先于默认项：年度从者先限今年已获得五星；硬币先限已拥有记录；强化在「唯一有待强化候选」时优先该候选；羁绊加成保留礼装优先。
- B. 继续列候选：实现最省，但不满足本次体验诉求。
- C. 只对自由查询默认、显式指令仍列候选：用户仍需记住两套规则，且显式入口同样高频，不采用。

## 决定

1. `core/db.py`：新增 `sort_default(etype, rows)` 与内部 `_sort_default_rows()`；`find_servants` / `find_ces` / `find_mystic_codes` 返回结果按本体优先排序（图鉴编号/数字 ID 升序，缺失编号排最后，再按 ID 定序）。名称/前缀/包含查询在多条结果时用排序后的 `[0]`。
2. `core/search.py`：`resolve()` 不再做跨类型 exact 过滤，返回全类型命中；新增 `pick_default(matches)` / `pick_default_row(etype, rows)` / `resolve_default()`，按 `TYPE_ORDER = (servant, ce, mystic)` 与本体排序选默认。
3. 命令入口移除 `candidate_text` / `_entity_rows` 候选列表，统一取默认项：自由查询 `_reply_matches`、资料/立绘/素材/规划、从者/礼装/御主衣服、强化、特攻对象、别名添加/查询、我的硬币/从者币、年度从者、阵容、羁绊加成/户口、羁绊礼装从者。
4. 自由查询仍保留「名称完全一致或以前缀开头」的过滤（防短词包含匹配泛滥）；别名精确命中（含 `overrides/aliases.json` 的 `宝石翁`/`黑杯` 等）优先通过。
5. 显式收窄仍可用：`fgo从者 <职阶> <星级> <名>`、礼装/御主衣服类型前缀、`fgo别名 添加 礼装 ...` 等。

## 影响

- 用户少一步选择：`fgo宫本武藏` → Saber（No.153）而非候选列表；`fgo玉藻前` → Caster（No.62）而非 Lancer；`fgo伊什` → 从者 Archer（No.142）而非从者+礼装候选。
- 取其他形态需显式带职阶/星级或完整名；文档与模块说明已同步（search-routing / alias / wiki-data / profile / summary / bond-bonus / chaldea），并新增 ADR 与回归测试。
- 保留的边界：礼装/御主衣服同类型多命中同样取编号/ID 最小；素材名检索仍按原规则列候选（不是实体名称查询）；自由查询未命中仍静默。
- 兼容性：不涉及数据库 schema 与外部契约；`search.resolve()` 返回组数可能变多（不再跨类型 exact 收敛），调用方需使用 `pick_default` 或自行按类型选择；已有内部调用（`bond_ce_lookup`）仍遍历 CE 组，行为保持。

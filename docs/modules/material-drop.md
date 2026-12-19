---
module: material-drop
title: 素材掉落与刷本推荐
status: stable
updated: 2026-12-19
code: [__init__.py, core/material_drop.py, core/material_drop_card.py, templates/material_drop_card.html, tools/sync_material_drops.py, core/help_card.py]
tests: [tests/test_material_drop.py, tests/test_material_drop_card.py, tests/test_sync_all.py, tests/test_data_contract.py, tests/test_footer_sources.py, tests/test_help_card.py]
depends: [wiki-data]
---

# 素材掉落与刷本推荐

## 0. 30 秒摘要

- 是什么：按素材名查询「常驻自由本在哪刷」，给出高效率和副本 Top 5；公共 wiki 能力，不读登录快照。
- 给谁用：需要刷从者灵基/技能强化素材的玩家。
- 覆盖指令：`fgo素材 <素材名>`（别名：`fgo刷素材 <素材名>`）。
- 数据来源：fgo-wiki `data/material_drops.json`（Atlas Academy API 日服 free quest phase 掉落样本 + CN/JP 道具名）；运行期只读 `fgo.db` + 本地素材，不联网查掉落。
- **数据基准**：日服自由本玩家样本估算，**不是官方概率，也不是国服实时活动数据**。
- 素材名翻译：国服已有该素材时，展示 Atlas CN 的物品名；国服还没有的日服素材才回退日文名并标「日服素材」。
- 数据表：`material_drop_quests`（素材→关卡效率索引），`item_names`（由同一契约同步，CN 名称优先）。
- 关键文件：`core/material_drop.py`、`core/material_drop_card.py`、`templates/material_drop_card.html`、`tools/sync_material_drops.py`。

## 0.1 数据来源边界

- 读登录快照：**否**。
- 公共 wiki：是（只读 `data/fgo.db` 与本地素材；图标运行时从 Atlas CDN 取）。
- 本模块覆盖指令：
  - `fgo素材 <素材名>` / `fgo刷素材 <素材名>`

## 1. 需求背景与目标

- 问题：从者强化素材卡只告诉玩家缺什么，不告诉玩家去哪刷；Atlas API 没有「素材 → 副本」反向查询接口，也不能直接把所有 quest phase 在运行时爬一遍。
- 目标（可验证）：
  1. 输入素材名后离线返回该素材的常驻自由本推荐；默认 Top 5。
  2. 以 `expected_per_run = drop_expected × num` 计算期望，按 `AP / 期望数量` 升序排序。
  3. 展示副本名、章节、AP、预计 AP/个、平均每次获得数量、样本次数；显示「JP 掉落样本 · 非官方概率」边界。
  4. 素材名称按 Atlas CN 物品名显示；CN 未实装/未收录的素材回退 JP 名并标「日服素材」。
  5. 无图/渲染失败降级为同内容文字；无数据不编造。
- 非目标（首版）：
  - 不查询活动本、主线、修炼场或活动商店；activity/event 掉落随活动变化，且 Atlas CN 掉落数据为空，不能冒充 CN 当前活动。
  - 不提供实时官方掉率、不计算活动兑换效率、不展示敌方配置。
  - 不在素材卡里修改现有从者卡布局；独立指令入口。

## 2. 前置知识

- 掉落样本口径：Atlas `NiceQuestPhase.drops[]` 的 `dropExpected = dropCount / runs`；`num` 是单次掉落数量档位；实际每次期望数量为 `dropExpected × num`。
- 参考区服：JP。`/nice/CN/quest/...` 当前 `drops=[]`，不能用 CN 数据做掉率排序；同一常驻自由本 ID 的 JP 样本作为参考。
- 名称口径：`data/material_drops.json.items` 的 `name` 优先取 Atlas CN `nice_item` 名称，CN 不存在时取 JP 名并记录 `name_region=JP`。已有 `quest_names` 表提供国服关卡名/章节，展示时优先使用。
- 依赖模块：wiki-data（`quest_names`、数据同步契约）；见 [`wiki-data.md`](wiki-data.md)。

## 3. 输入

| 输入 | 来源 | 格式 / 示例 | 校验 |
|---|---|---|---|
| 素材名 | 用户 | `fgo素材 龙之牙`；`fgo刷素材 凶骨`；支持国服名和日文名 | 空参数给用法；精确匹配优先，其次包含匹配；多候选列候选，不猜 |
| 素材掉落契约 | fgo-wiki `data/material_drops.json` | `schema_version=1`；`items` + `quests` | `tools/sync_material_drops.py` 校验 schema；缺失/异常不同步 |
| 道具名/类型/图标 | 同上 `items` | `id/name/name_jp/name_region/type/icon` | 同步写 `item_names` |
| 关卡名叠层 | `fgo.db.quest_names` | 按 quest_id 取 CN 关卡名/章节；没有则回落契约中的 JP 名 | 运行期只读，不访问 wiki |
| 掉落索引 | `fgo.db.material_drop_quests` | 每行一个 (item_id, quest_id, phase) 的期望掉落 | 查询 `runs` 与 `drop_expected` |

## 4. 输出

| 输出 | 形式 | 落地位置 | 失败时 |
|---|---|---|---|
| 素材掉落卡 | PNG 1080 宽 | `data/FGOUID/cards/material_drop_<hash>.img`（质量档缓存） | 降级文字 |
| 文字结果 | 消息 | — | 未找到素材/多候选/无数据给明确说明 |
| 空状态卡 | PNG | 同上 | 「当前没有可用的常驻自由本掉落样本」 |

卡片内容：

- 顶部：素材图标 + 中文素材名（或「日服素材」标记）、素材类型（技能强化/灵基再临等）。
- 主体：`常驻自由本 TOP 5`，每行显示排名、副本名、章节、AP、`预计 AP/个`、平均每次获得数量、样本数。
- 底部说明：`以日服自由本掉落样本估算 · 非官方概率`，页脚来源固定 `fgo-wiki・Atlas Academy API`。

## 5. 核心规则

1. **素材解析**：先按 CN 名/JP 名做归一化精确匹配；无精确命中再做包含匹配。多个候选返回候选列表（最多 8 条，含日文名）；无候选回「未找到素材」并给示例，不猜测。
2. **掉落范围**：契约仅收录 JP `type=free` 的每个 quest 最新 phase（一个 quest 只留一条，避免同一副本多个 phase 重复霸榜）；不收录 main/event。
3. **效率**：`expected_per_run = drop_expected * num`；`ap_per_item = consume / expected_per_run`（仅 `consume_type='ap'` 且 `expected_per_run>0`）。按 `ap_per_item` 升序，其次 `runs` 降序、`quest_id` 升序。
4. **样本门槛**：默认只展示 `runs >= 100` 的行；若没有达标行，则展示低样本行并在卡上明确标注「样本不足 100 次」，不把低样本结果包装成稳定结论。
5. **条数**：默认固定 Top 5，不分页；无结果时出空状态卡或文字，不补位、不编造。
6. **名称与地区**：`item_names.name` 优先 CN 名（来自 Atlas CN `nice_item`），CN 没有时用 JP 名且 `name_region='JP'`，卡上显示「日服素材」；关卡名优先本地 `quest_names.name`，章节优先 `quest_names.war`，没有时回退契约 JP 名。
7. **显示口径**：`drop_expected` 不当「掉率百分比」直接展示；展示平均每次获得数量、AP/个与样本量，避免 `num>1` 时误读。
8. **降级**：`image_on` 关闭、渲染不可用或渲染异常时走 `format_text`，内容与卡片一致；数据库无表/无数据时返回可理解提示。
9. **运行期边界**：不在运行期访问 Atlas/Mooncell/wiki；不写 `fgo.db`。
10. **不做事件本**：首版不提供 `活动`/`全部` 过滤；若用户输入额外活动词，明确提示当前仅支持常驻自由本，不把 JP 活动数据当 CN 当前活动。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| wiki 数据生成 | `scripts/gen_material_drops.py`（fgo-wiki） | 抓 JP free quest 最新 phase 掉落与 CN/JP 道具导出，生成 `data/material_drops.json` |
| 同步 | `tools/sync_material_drops.py` | 校验 `schema_version`，重建 `material_drop_quests` 与 `item_names` |
| 查询模型 | `core/material_drop.py::find_materials` / `load_model` | 名称解析、SQL 查询、效率计算、样本过滤、Top 5 |
| 渲染 | `core/material_drop_card.py::build_html` / `get_png` | HTML 模板、图标 remote fetch、缓存与降级 |
| 模板 | `templates/material_drop_card.html` | 1080 暗金素材掉落卡 |
| 入口 | `__init__.py` 的 `素材`/`刷素材` handler | 解析参数、出图/文字降级 |
| 帮助 | `core/help_card.py`、`__init__.py::HELP_TEXT` | 帮助卡与文字帮助加入 `fgo素材` |

数据流：

```text
fgo素材 龙之牙
  → material_drop.find_materials("龙之牙")
  → material_drop.load_model(item_id, limit=5)
  → material_drop_card.build_html / get_png
  → PNG（失败 → format_text）
```

## 7. 配置与开关

| 设置 / 环境 | 默认 | 影响 |
|---|---|---|
| 图片开关（现有 `image_on`） | 开 | 关闭时发文字；与其它卡一致 |
| 画质（现有 `quality_of`） | 用户设置 | `material_drop_card.get_png` 缓存与渲染档位 |
| 样本门槛 | `MIN_RUNS = 100` | 实时过滤与卡片提示；常量在 `core/material_drop.py` |
| Top N | `TOP_N = 5` | 首版固定；后续可扩展为参数但需补文档和测试 |

## 8. 验证

- 测试：`tests/test_material_drop.py`（名称解析 CN 优先/回退、效率排序、样本门槛、多候选、空态）、`tests/test_material_drop_card.py`（HTML/降级/模板占位符/页脚）、`tests/test_sync_all.py`（步骤存在）、`tests/test_data_contract.py`（契约映射）、`tests/test_footer_sources.py`、`tests/test_help_card.py`。
- 命令：
  ```bash
  cd /home/user/fgo/FGOUID
  FGO_WIKI=/home/user/fgo-wiki bash tools/test.sh -q
  python3 tools/check_docs.py --strict
  ```
- 手工样例：`fgo素材 龙之牙` → 显示 CN 名「龙之牙」与常驻自由本 Top 5；`fgo素材 竜の牙` → 支持日文名查询但展示仍优先 CN 名；`fgo素材 不存在的素材` → 明确未找到。
- 数据核对：`SELECT COUNT(*) FROM material_drop_quests; SELECT COUNT(*) FROM item_names;`；对 `龙之牙`（6512）确认 `name='龙之牙'`、存在 `quest_type='free'` 的掉落行。

## 9. 已知限制与坑

- 掉落来自 JP Rayshift/Atlas 玩家样本，只能作为参考；样本少时效率波动大，默认门槛 100 次。
- CN 侧 `NiceQuestPhase.drops` 当前为空（Atlas 无 CN 掉落样本），因此不能展示「官方 CN 掉率」；日服已有素材名用 CN 导出翻译，不代表掉率也来自 CN。
- 首版只收录 JP 常驻自由本；活动本、修炼场、主线首通奖励不在范围内；后续若加入活动本，必须单独做 CN 活动排期/开放态过滤，不能直接套 JP 时间。
- 同一 free quest 多 phase 时契约只保留最新 phase；这不代表所有 phase 难度一致，卡片展示的是该副本的参考样本。
- 图标运行时走 Atlas CDN；首次渲染可能受网络影响，失败显示占位，不影响文字/数据。
- 新增数据表后需重跑 `tools/sync_material_drops.py` 或 `tools/sync_all.py`；旧 DB 没表时指令给出空数据提示，需先同步。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-19 | 首版：JP 常驻自由本素材掉落 Top 5、CN 素材名优先、样本≥100、卡片/文字降级与契约同步 | 本次 |

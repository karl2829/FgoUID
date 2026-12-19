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

- 是什么：按素材名查询「在哪刷效率高」，给出常驻常刷副本 Top 5；公共 wiki 能力，不读登录快照。
- 给谁用：需要刷从者灵基/技能强化素材的玩家。
- 覆盖指令：`fgo素材 <素材名>`（别名：`fgo刷素材 <素材名>`）；可选范围词 `常驻`（默认）/`活动`/`全部`（支持后缀或前缀，例如 `fgo素材 龙之牙 活动`、`fgo素材 活动 龙之牙`；`活动本` 同 `活动`）；`活动` = 日服最近一年（含当前/未来）限时活动本，作为国服未来一年排期参考。
- 数据来源：fgo-wiki `data/material_drops.json`（Atlas Academy API 日服副本掉落样本 + CN/JP 道具名）；运行期只读 `fgo.db` + 本地素材，不联网查掉落。
- **数据基准**：日服常驻副本玩家样本估算，**不是官方概率，也不是国服实时活动数据**。
- 收录范围：普通常驻自由本 + **白纸化地球常驻自由本** + **常驻冠位戴冠战（冠位研鑽戦）** + **日服最近一年（含当前/未来）限时活动本**（`event`，生成时刻 365 天窗口内已结束/进行中/尚未开始的活动；每日同步自然滚动，超过 365 天自动移除；不收录更早历史活动/永久主线/幕间/冠位名代战）。默认只查常驻三类；`活动` 只查近一年活动本；`全部` 混排常驻与活动并标类别。
- 素材名翻译：国服已有该素材时，展示 Atlas CN 的物品名；国服还没有的日服素材才回退日文名并标「日服素材」。
- **可刷取过滤**：只允许查询在收录副本（含近一年活动本）掉落中出现的道具；圣晶石、圣杯、传承结晶等不出现在掉落表的道具直接提示「不可刷取素材」，不提供空卡。
- 数据表：`material_drop_quests`（素材→关卡效率索引，含 `category`/`spot_cn`/`enemies` 简略配置），`item_names`（CN 名称优先 + `farmable`）。
- 关键文件：`core/material_drop.py`、`core/material_drop_card.py`、`templates/material_drop_card.html`、`tools/sync_material_drops.py`。

## 0.1 数据来源边界

- 读登录快照：**否**。
- 公共 wiki：是（只读 `data/fgo.db` 与本地素材；图标运行时从 Atlas CDN 取）。
- 本模块覆盖指令：
  - `fgo素材 <素材名>` / `fgo刷素材 <素材名>`

## 1. 需求背景与目标

- 问题：从者强化素材卡只告诉玩家缺什么，不告诉玩家去哪刷；Atlas API 没有「素材 → 副本」反向查询接口，也不能直接把所有 quest phase 在运行时爬一遍。
- 目标（可验证）：
  1. 输入素材名后离线返回该素材的常驻高效率副本；默认 Top 5。
  2. 副本范围覆盖普通常驻自由本、白纸化地球常驻自由本、常驻冠位戴冠战（冠位研鑽戦），并标注类别。
  3. 以 `expected_per_run = drop_expected × num` 计算期望，按 `AP / 期望数量` 升序排序。
  4. 展示副本名、章节、AP、预计 AP/个、平均每次获得数量、样本次数；同时展示副本简略信息：**各 wave 敌人与血量、其他掉落素材名称**。
  5. 素材名称按 Atlas CN 物品名显示；CN 未实装/未收录的素材回退 JP 名并标「日服素材」。
  6. 只查询允许刷取的素材：圣晶石、圣杯、传承结晶等不可刷取道具给出明确拒绝提示，不出空 Top 5。
  7. 无图/渲染失败降级为同内容文字；无数据不编造。
- 非目标：
  - 不查询超过 365 天的历史活动、主线、修炼场或活动商店；`活动`/`全部` 仅收录生成时刻近一年（含当前/未来）的日服限时活动本，并明确标注为日服参考，不能用 JP 活动数据冒充 CN 当前活动。
  - 不提供实时官方掉率、不计算活动兑换效率、不展示敌方技能/等级/特性。
  - 不在素材卡里修改现有从者卡布局；独立指令入口。

## 2. 前置知识

- 掉落样本口径：Atlas `NiceQuestPhase.drops[]` 的 `dropExpected = dropCount / runs`；`num` 是单次掉落数量档位；实际每次期望数量为 `dropExpected × num`。
- 参考区服：JP。`/nice/CN/quest/...` 当前 `drops=[]`（没有敌人和掉落样本），不能用 CN 数据做掉率排序；同一副本 ID 的 JP 样本作为参考。
- 名称口径：`data/material_drops.json.items` 的 `name` 优先取 Atlas CN `nice_item` 名称，CN 不存在时取 JP 名并记录 `name_region=JP`。已有 `quest_names` 表提供国服关卡名/章节，展示时优先使用。
- 敌人口径：`data/material_drops.json.quests[].enemies` 从 JP nice phase 的 `stages[].enemies[]` 提取，按 wave 保存 `{name, hp}`（名称为 JP 原文）；CN phase 的敌人/掉落为空，因此无法提供 CN 敌人名。
- 可刷取口径：`items[].farmable` 在生成器确定三类副本后计算：出现在任一收录副本 `drops` 中即 `true`，否则 `false`。FGOUID 查询时只接受 `farmable=1` 的道具；不维护人工黑名单。
- 依赖模块：wiki-data（`quest_names`、数据同步契约）；见 [`wiki-data.md`](wiki-data.md)。

## 3. 输入

| 输入 | 来源 | 格式 / 示例 | 校验 |
|---|---|---|---|
| 素材名 + 范围 | 用户 | `fgo素材 龙之牙`（默认常驻）；`fgo素材 龙之牙 活动` / `fgo素材 活动 龙之牙`；`fgo素材 龙之牙 全部`；`fgo刷素材 凶骨`；支持国服名和日文名 | 空参数给用法；精确匹配优先，其次包含匹配；只返回 `farmable=1` 的候选；非刷取道具给明确提示；范围词仅识别 `常驻`/`自由`/`常驻自由本`/`活动`/`活动本`/`全部` |
| 素材掉落契约 | fgo-wiki `data/material_drops.json` | `schema_version=1`；`items` + `quests`（`category`/`enemies`/`farmable`） | `tools/sync_material_drops.py` 校验 schema；缺失/异常不同步 |
| 道具名/类型/图标/可刷取 | 同上 `items` | `id/name/name_jp/name_region/type/icon/farmable` | 同步写 `item_names` |
| 关卡名叠层 | `fgo.db.quest_names` | 按 quest_id 取 CN 关卡名/章节；没有则回落契约中的 JP 名 | 运行期只读，不访问 wiki |
| 掉落索引 | `fgo.db.material_drop_quests` | 每行一个 (item_id, quest_id, phase, num) 的期望掉落，含 category/enemies | 查询 `runs` 与 `drop_expected` |

## 4. 输出

| 输出 | 形式 | 落地位置 | 失败时 |
|---|---|---|---|
| 素材掉落卡 | PNG 1080 宽 | `data/FGOUID/cards/material_drop_<hash>.img`（质量档缓存） | 降级文字 |
| 文字结果 | 消息 | — | 未找到素材/不可刷取/多候选/无数据给明确说明 |
| 空状态卡 | PNG | 同上 | 「当前没有可用的常驻副本掉落样本」 |

卡片内容：

- 顶部：素材图标 + 中文素材名（或「日服素材」标记）、素材类型（技能强化/灵基再临等）；右上范围提示按 `scope` 显示「日服常驻副本参考」/「日服近一年活动参考」/「日服常驻+近一年活动参考」。
- 主体：范围标题随 `scope` 变化（常驻 `常驻刷取副本 TOP 5`；活动 `活动副本 TOP 5`；全部 `常驻 + 活动副本 TOP 5`）；每行显示排名、副本类别标签（自由本 / 白纸化 / 常驻戴冠战 / **活动**）、副本名、**推荐等级徽标**（如 `推荐等级 90++`）、章节/地点、AP 成本（白纸化/常驻戴冠战显示 `AP 40 + 风暴罐×1`）、`预计 AP/个`、平均每次获得数量、样本数；版式较上一版留出更充足的内边距/行距，避免拥挤。
- 每行简略信息：
  - `敌人配置`：独立区块，左侧固定 `敌人配置` 标签，右侧每面一行（`第1面`、`第2面`…）；敌人逐个列出名称与 HP，**不合并 `×N`、不写「共 N 面」/「N 体」**，直接看到每个敌人标签即可知道数量和每面构成。
  - 版式尽量压缩高度：面板内边距、标签间距和字号收紧，敌人区块左侧标签与 wave 行并排使用横向空间。
  - `其他掉落`：同一副本除当前查询素材外的其他素材名称，单独一行，**每个素材带小图标**（取 `item_names.icon`，通过 Atlas CDN 拉取并按缓存名复用）；用 CN 名，没有则 JP 名；按期望降序最多展示 6 种，超出显示 `等 N 种`。图标下载失败时自动降级为无图标名称，不影响出卡。
- 活动副本额外显示活动名与 JP 日期行：`活动：<event_name_jp>（YYYY-MM-DD ~ YYYY-MM-DD）`，日期按 JP 时间换算（来自 `basic_event.startedAt/endedAt`）。
- 底部说明按范围变化：常驻沿用现注；活动/全部注明「日服近一年活动参考」「国服未来一年参考」「非国服当前活动」等边界；页脚来源固定 `fgo-wiki・Atlas Academy API`。

## 5. 核心规则

1. **素材解析、范围与可刷取过滤**：先解析可选范围词（默认 `permanent`；`活动`→`event`；`全部`→`all`）；再按 CN 名/JP 名做归一化精确匹配；无精确命中再做包含/按序字符匹配。默认只返回 `farmable=1` 的候选；若没有任何可刷取候选但命中了不可刷取道具（如圣晶石、圣杯、传承结晶），返回明确「不是可刷取素材」提示，不猜、不出空卡。多个可刷取候选返回候选列表（最多 8 条，含日文名）。默认范围无行但活动范围有行时，给提示建议改用 `活动`/`全部`。
2. **掉落范围**：
   - `free`：普通常驻自由本（每个 quest 最新 phase）；
   - `white_paper`：白纸化地球常驻自由本（war 401；`type=free`、`afterClear=repeatLast`、永久 `closedAt`、非 `notRetrievable`/`forceToNoDrop`）；
   - `crown`：常驻冠位戴冠战（`冠位研鑽戦`；`type=event`、`afterClear=repeatLast`、永久 `closedAt`）；
   - `event`：**日服最近一年（含当前/未来）限时活动本**（`basic_event` 非永久哨兵且 `endedAt >= now - 365×86400`；war 内 `type=event`、`afterClear=repeatLast`、`consumeType=ap/apAndItem`、非 `notRetrievable`/`forceToNoDrop`；不按 quest `closedAt` 二次排除）；`event` 随每日同步滚动，超过 365 天移除，不收录更早历史活动。
   - 不收录一次性高难、奥尔加玛丽关卡、限时重演、冠位解放/認定/名代战等非常驻副本；每个 quest 只留一条 phase，避免重复霸榜。
3. **效率**：`expected_per_run = drop_expected * num`；`ap_per_item = consume / expected_per_run`（仅 `consume_type ∈ {ap, apAndItem}` 且 `expected_per_run>0`；AP/个只按 AP 计算，额外风暴罐不折算）。白纸化/常驻戴冠战 `consume_type=apAndItem` 时卡片展示 `AP + 风暴罐×1`。同一 quest/phase 同一道具可能有多个 `num` 档位（典型 QP），按 quest 合并期望。按 `ap_per_item` 升序，其次 `runs` 降序、`quest_id` 升序。
4. **样本门槛**：默认只展示 `runs >= 100` 的行；若没有达标行，则展示低样本行并在卡上明确标注「样本不足 100 次」，不把低样本结果包装成稳定结论。
5. **条数**：默认固定 Top 5，不分页；无结果时出空状态卡或文字，不补位、不编造。
6. **名称、地区与推荐等级**：`item_names.name` 优先 CN 名（来自 Atlas CN `nice_item`），CN 没有时用 JP 名且 `name_region='JP'`，卡上显示「日服素材」；关卡名优先本地 `quest_names.name`，章节优先 `quest_names.war`，没有时回退契约 JP `war_jp`；**地点优先契约 `spot_cn`（CN 地图坐标），为空才回落 `spot_jp`**；位置统一显示为「章节 ｜ 地点」，如 `Ordeal Call ｜ 大洋洲南部区域`。活动行另显示契约的 `event_name_jp` 与 `event_start_at/event_end_at`（JP 日期）；非活动行不显示。**推荐等级取契约 `recommend_lv`（Atlas `recommendLv` 原文，如 `90++`/`90★★`），在标题行显示，缺失时不显示**；不参与效率排序。其他掉落图标由模型读取的 `item_names.icon` 提供；敌人名使用 JP 原文（CN API 无敌人数据）。
7. **展示口径**：`drop_expected` 不当「掉率百分比」直接展示；展示平均每次获得数量、AP/个与样本量，避免 `num>1` 时误读。其他掉落只列素材名称（最多 6 种，超出显示等 N 种），不含 QP/数量；敌人只列名称与 HP，不含等级/技能/特性；敌人配置逐面成行、每个敌人单独展示，不合并 `×N` 也不显示面数/怪数汇总，避免把所有 wave 拼成一行难读。
8. **降级**：`image_on` 关闭、渲染不可用或渲染异常时走 `format_text`，内容与卡片一致（含类别、章节+地点、效率、逐面敌人配置、其他掉落）；数据库无表/无数据时返回可理解提示。
9. **运行期边界**：不在运行期访问 Atlas/Mooncell/wiki；不写 `fgo.db`。
10. **只做最近一年活动**：`活动`/`全部` 只含生成时刻近一年（含当前/未来）的日服限时活动本，不含超过 365 天的历史活动；卡片/文字必须标注日服近一年活动参考与「非国服当前活动」，不把 JP 活动数据当 CN 当前活动。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| wiki 数据生成 | `scripts/gen_material_drops.py`（fgo-wiki） | 抓 JP 普通 free + 白纸化 war 401 + 常驻戴冠战 war；提取掉落、敌人 wave、CN/JP 道具名与 `farmable`，生成 `data/material_drops.json` |
| 同步 | `tools/sync_material_drops.py` | 校验 `schema_version`，重建 `material_drop_quests`（含 category/enemies/recommend_lv）与 `item_names`（含 farmable/icon） |
| 查询模型 | `core/material_drop.py::find_materials` / `load_model(scope=...)` | 可刷取过滤、名称解析、范围过滤（permanent/event/all）、SQL 查询（章节/CN 地图地点/效率/活动名与日期/推荐等级）、样本过滤、Top 5、其他掉落（含图标 URL）与敌人配置读取 |
| 渲染 | `core/material_drop_card.py::build_html` / `get_png` | HTML 模板、类别标签、敌人/其他掉落行、图标 remote fetch、缓存与降级 |
| 模板 | `templates/material_drop_card.html` | 1080 暗金素材掉落卡；类别含活动、活动名/日期行、范围提示/空状态/底部说明随 scope 变化 |
| 入口 | `__init__.py` 的 `素材`/`刷素材` handler | 解析素材名与 `常驻`/`活动`/`全部`（前后缀）、不可刷取提示、默认空但活动有数据时提示、出图/文字降级 |
| 帮助 | `core/help_card.py`、`__init__.py::HELP_TEXT` | 帮助卡与文字帮助加入 `fgo素材` |

数据流：

```text
fgo素材 龙之牙
  → material_drop.find_materials("龙之牙")（默认只查 farmable=1）
  → material_drop.load_model(item_id, limit=5)（合并类别、读 enemies/其他掉落）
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
| 其他掉落类型 | `skillLvUp` / `tdLvUp`，排除 QP | 模型层 `other_drops` 过滤；不含数量/期望展示 |

## 8. 验证

- 测试：`tests/test_material_drop.py`（CN 名称优先/回退、可刷取过滤与不可刷取提示、效率排序、样本门槛、候选、地点 `spot_cn` 回落、其他掉落与敌人配置）、`tests/test_material_drop_card.py`（HTML/面板排版/逐面敌人与其他掉落/降级/模板占位符/页脚）、`tests/test_sync_all.py`（步骤存在）、`tests/test_data_contract.py`（契约映射与 DB 表字段/category/spot_cn/farmable）、`tests/test_footer_sources.py`、`tests/test_help_card.py`。
- 命令：
  ```bash
  cd /home/user/fgo/FGOUID
  FGO_WIKI=/home/user/fgo-wiki bash tools/test.sh -q
  python3 tools/check_docs.py --strict
  ```
- 手工样例：`fgo素材 龙之牙` → 默认只显示常驻三类 Top 5；`fgo素材 龙之牙 活动` / `fgo素材 活动 龙之牙` → 只显示近一年活动本（类别 `活动`），无数据显示活动空状态；`fgo素材 龙之牙 全部` → 常驻+活动混排；`fgo素材 鬼炎鬼灯 活动` → 应出现 2026-06-12～06-26 的「夏予習版:雀のお宿の活動日誌～閻魔亭繁盛記～」（war 9201）90++ 任务及活动日期，并显示推荐等级与其他掉落小图标；`fgo素材 龙之逆鳞` 的蛇龙的恶作剧行应显示 `Ordeal Call ｜ 大洋洲南部区域`；`fgo素材 圣晶石` / `圣杯` / `传承结晶` → 明确不可刷取提示；`fgo素材 竜の牙` → 支持日文名但展示优先 CN 名；`fgo素材 不存在的素材` → 明确未找到。
- 数据核对：`SELECT COUNT(*) FROM material_drop_quests; SELECT category,COUNT(DISTINCT quest_id) FROM material_drop_quests GROUP BY category;`；`SELECT name,farmable FROM item_names WHERE id IN (6512,2,6999,7999);`；白纸化 `93040101` 与常驻戴冠战 `94145431` 应存在且 `enemies` 非空。

## 9. 已知限制与坑

- 掉落来自 JP Rayshift/Atlas 玩家样本，只能作为参考；样本少时效率波动大，默认门槛 100 次。
- CN 侧 `NiceQuestPhase.drops` 与敌人 `stages[].enemies` 当前为空，因此只能展示 JP 掉落样本和 JP 敌人名；日服已有素材名/关卡名用 CN 导出翻译，不代表掉率来自 CN。
- 只收录 JP 的普通常驻自由本、白纸化地球常驻自由本（war 401 `afterClear=repeatLast`）、常驻冠位戴冠战（`冠位研鑽戦` 永久版本）和**日服最近一年（含当前/未来）限时活动本**（生成时刻 365 天窗口）；更早历史活动、修炼场、主线首通、高难一次性本、奥尔加玛丽关卡/限时重演、永久冠位名代战不在范围内。活动本掉落/名称/地点为日服数据，CN 尚未实装时回退 JP 原文并标注“日服近一年活动参考 · 国服未来一年参考 · 非国服当前活动”；活动结束超过 365 天后下次同步自动移除。白纸化/常驻戴冠战每局另耗风暴罐×1，AP/个仅按 AP 计算。
- 同一 free quest 多 phase 时契约只保留最新 phase；白纸化/戴冠战常驻版本只取 `afterClear=repeatLast` 且永久 `closedAt` 的条目，避免把一次性或限时本当成可刷副本。
- 地点 `spot_cn` 来自 CN nice_war 的 spot 名称；冠位戴冠战 quest 在 CN war 中挂空 spot，生成器用该 war 唯一非空 spot `迦勒底之门` 补齐；CN 尚未收录的关卡（如部分新章节）`spot_cn` 为空，卡片会回退日文 `spot_jp`。
- 敌人配置仅列 name+hp（按 wave；同名同血展示为 ×N），不含等级/技能/特性；其他掉落只列素材名，不展示期望和 QP 数量。
- `farmable` 随当前收录副本（常驻三类 + 近一年活动本）的掉落动态计算；只被近一年活动本掉落的素材也可查询，默认常驻无数据时会提示改用 `活动`/`全部`。超过 365 天的历史活动数据移除后，素材可能先变为常驻无样本/最终不可刷取。
- 图标运行时走 Atlas CDN；首次渲染可能受网络影响，失败显示占位，不影响文字/数据。
- 新增数据表后需重跑 `tools/sync_material_drops.py` 或 `tools/sync_all.py`；旧 DB 没表时指令给出空数据提示，需先同步。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-19 | 首版：JP 常驻自由本素材掉落 Top 5、CN 素材名优先、样本≥100、卡片/文字降级与契约同步 | 本次 |
| 2026-12-19 | 扩展：加入白纸化地球常驻自由本与常驻冠位戴冠战；只查 `farmable` 可刷取素材并提示不可刷取道具；卡片/文字增加敌人简略（wave+HP）与其他掉落素材 | 本次 |
| 2026-12-19 | 修复：显示完整章节+CN 地图地点（如 `Ordeal Call ｜ 大洋洲南部区域`）；素材卡重新面板化排版，标题更大、敌人配置逐面成行并标注每面怪数、其他掉落独立成行 | 本次 |
| 2026-12-19 | 精简：敌人逐个展示（不合并 ×N），移除「共N面」「N体」汇总；素材卡紧凑化压缩高度 | 本次 |
| 2026-12-19 | 新增范围筛选：默认常驻，`活动`=当前/未来日服限时活动本，`全部`=常驻+活动；支持前后缀；活动为空/默认无数据提示；卡片类别/范围提示/空状态/底部说明随 scope 变化 | 本次 |
| 2026-12-19 | 修正活动口径：`活动`=日服最近一年（含当前/未来）限时活动本，作为国服未来一年参考；事件 quest 不再按 `closedAt` 二次过滤；卡片显示活动名+JP 起止日期 | 本次 |
| 2026-12-19 | 体验优化：增加推荐等级徽标；其他掉落带素材小图标；放宽卡片内边距与间距，缓解拥挤 | 本次 |

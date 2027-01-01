---
module: wiki-data
title: wiki 数据与卡片
status: stable
updated: 2027-01-02
code: [tools/make_class_icons.py, core/class_icons.py, tools/sync_all.py, tools/sync_official.py, tools/sync_from_wiki.py, tools/db_release.py, core/db_version.py, core/db_update.py, tools/sync_cards_all.py, tools/sync_servant_materials.py, tools/sync_gacha_probability.py, tools/sync_traits.py, tools/sync_tokou.py, tools/sync_ce.py, tools/daily_sync.py, tools/sync_material_drops.py, data/manual_servant_cards.json, core/item_icons.py, core/hot_assets.py, core/prewarm.py, card/fetch.py, core/card.py, card/build.py, card/templates/servant_card_data.html, templates/servant_detail_card.html, core/servant_rank.py, core/servant_art.py, core/servant_art_card.py, core/servant_material.py, core/servant_material_card.py, templates/servant_material_card.html, core/gacha_expectation.py, core/gacha_expectation_card.py, templates/gacha_expectation_card.html, core/ce_card.py, core/mystic_card.py, core/strengthen_card.py, core/servant_detail.py, core/servant_detail_card.py, core/trait.py, core/trait_card.py, core/tokou.py, core/tokou_card.py, commands/wiki_data.py, commands/runtime.py]
tests: [tests/test_class_icons.py, tests/test_db_release.py, tests/test_db_update.py, tests/test_daily_sync.py, tests/test_hot_assets.py, tests/test_prewarm_locality.py, tests/test_item_icons.py, tests/test_fetch_backoff.py, tests/test_sync_all.py, tests/test_material_drop.py, tests/test_data_contract.py, tests/test_servant_card.py, tests/test_servant_rank.py, tests/test_servant_art.py, tests/test_servant_art_card.py, tests/test_servant_material.py, tests/test_servant_material_card.py, tests/test_gacha_expectation.py, tests/test_gacha_expectation_card.py, tests/test_ce_card.py, tests/test_servant_detail.py, tests/test_traits.py, tests/test_tokou.py, tests/test_jp_translation.py]
depends: []
---

# wiki 数据与卡片

## 0. 30 秒摘要

- 是什么：把 **fgo-wiki（唯一机器数据基准）** 同步成 FGOUID 的 DB（仓库 `data/fgo.db` 为冻结 bootstrap，运行时 DB 由 Release 自动更新）。
- 给谁用：所有卡片/查询的底座；用户不直接看到。
  2026-12-10 起新增三条从者资料卡：`fgo从者技能`、`fgo从者宝具`、`fgo从者追加技能`（见 6.6）。
  2026-12-11 新增第四条从者资料卡：`fgo从者职阶技能`，见 6.7。
  2026-12-15 新增特性/特攻查询（`fgo特性`、`fgo从者特性 <特性>` / `fgo<特性>特性从者`、`fgo特攻`、`fgo从者特攻 <从者>`）；从者相关输出统一头像墙，见 6.9。
  2026-12-16 特性索引隐藏 16 个常用/可另查项并标注未展示数；`兽科` 作为 `魔兽型从者` 的别名；从者列表最多展示 100 位，支持按职阶/EX 分组筛选并在顶部提示未展示完全，见 6.9。
  2026-12-16 JP-only 从者中文试译投影 `CN_TL`：默认查询用中文试译并在卡片/资料显示「日服试译 · 非官方」，日服/最新区域仍查看 JP 原文；不改变 `cn_released`，见 6.10。
  2026-12-25 新增公共从者素材需求：`fgo从者素材 <从者>` / `fgo<从者>素材`，输出四段素材表，不读登录快照，见 6.11。
  2026-12-26 从者名称/别名多命中统一默认项（图鉴编号最小/本体），不再列候选；资料/立绘/素材/强化/礼装/衣服查询同步，见 5.1/6.7/6.8/6.11。
- 关键文件：`tools/sync_all.py`（编排）、`tools/sync_from_wiki.py`（从者/礼装/活动/卡池/别名）、
  `tools/sync_cards_all.py`（从者卡模型）、`tools/sync_servant_materials.py`（从者素材需求）、`tools/sync_gacha_probability.py`（抽卡概率规则）、`tools/sync_ce.py`（礼装详情）、`tools/daily_sync.py`（每日自动同步）。
- 素材掉落查询已拆为独立模块 [`material-drop.md`](material-drop.md)：`fgo素材 <素材名> [常驻|活动|全部]` 读 `material_drop_quests`/`item_names`，不读登录快照；默认常驻，`活动` 含日服最近一年（含当前/未来）活动本；`item_names` 改由同一契约同步。
- **不要做**：运行期写 `data/fgo.db`；构建期直连 Atlas/Mooncell；让 CN/JP 目录复活。
  活动/卡池只用官网公告，不用 Atlas/Mooncell 的预估数据。
  把 `fgo待强化` 当个人数据（它是公共 wiki 清单，不读登录快照）。

## 0.1 数据来源边界（本模块 = 公共 wiki）

本模块所有查询/卡片只读 `data/fgo.db` + 本地素材，**不读登录快照**。
`fgo待强化` 是“国服未开的强化清单”，不是“我的从者还差什么强化”；不要给它加个人数据时间。
2026-12-15 新增的特性/特攻查询同样只读公共 wiki，不读登录快照。

## 0.2 覆盖指令

wiki 实体卡的查询/展示都属于本模块（渲染技术细节见 [`../RENDERING.md`](../RENDERING.md)）：

| 指令 | 别名 | 说明 | 代码 |
|---|---|---|---|
| 2026-12-23 | `gacha_names` 同步 wiki `data/gacha_ids.json` 新字段 `available`（2026 特殊池可获得从者；`featured` 仍为 UP）；不手改 DB | 本次 |
| `fgo从者 <名/编号>` | — | 从者卡（技能/宝具/灵基/多套）| `core/card.py`、`card/` |
| `fgo从者技能 <名/编号> [套号]` / `fgo<名>技能 [套号]` | — | 只出 3 个持有技能详情（精确式认编号，简略式只认名称/别名）| `core/servant_detail.py`、`core/servant_detail_card.py` |
| `fgo从者宝具 <名/编号> [套号]` / `fgo<名>宝具 [套号]` | — | 只出 1 个宝具详情（多宝具可查第 N 套）| 同上 |
| `fgo从者追加技能 <名/编号>` / `fgo<名>追加技能` | — | 只出 5 个追加技能 | 同上 |
| `fgo从者职阶技能 <名/编号>` / `fgo<名>职阶技能` / `fgo<名> 职阶技能` | — | 出全部职阶技能（数量不固定、无等级）| 同上 |
| `fgo从者素材 <从者>` / `fgo<从者>素材` | — | 从者素材需求四段表（灵基/技能/再临与技能总计/追加；公共版，不读快照）| `core/servant_material.py`、`core/servant_material_card.py`（见 6.11）|
| `fgo立绘 <名/别名/编号>` / `fgo<名>立绘` / `fgo从者 <名> 立绘` | — | 从者 4 张原始立绘 2×2 卡（见 6.8）| `core/servant_art.py`、`core/servant_art_card.py` |
| `fgo礼装 <名/编号>` | — | 概念礼装卡 | `core/ce_card.py` |
| `fgo御主衣服 <名>` | — | 御主礼装卡 | `core/mystic_card.py` |
| `fgo待强化` | 强化列表、强化待办 | 国服未开的强化清单 | `core/strengthen_card.py` |
| `fgo强化 <名>` | 强化详情 | 某从者强化细则 | `core/strengthen_card.py` |
| `fgo羁绊礼装` | 羁绊礼装从者 | 从者 ↔ 羁绊礼装对照（`bond_ce`）| `commands/wiki_data.py::fgo_bond_ce` |
| `fgo特性` | — | 特性索引卡（显示 73 个特性 + 命中从者数；隐藏 16 个并标注，别名如 `魔兽型从者（兽科）`）| `core/trait.py`、`core/trait_card.py` |
| `fgo从者特性 <特性> [职阶/分组]` / `fgo<特性>特性从者 [职阶]` | — | 持有该特性的从者列表（按职阶头像墙，最多 100 位；支持别名/省略尾缀与职阶筛选）| 同上 |
| `fgo特攻` | — | 特攻索引（89 个类别：常规目标 + 万物 + 状态目标；顶部四段拼音区间 + 万物索引，每项显示拥有该特攻的从者数）| `core/tokou.py`、`core/tokou_card.py` |
| `fgo从者特攻 <类别> [职阶]` | — | 拥有该特攻的从者列表（按职阶头像墙；标 `多重`；最多 100 位；支持职阶筛选）| 同上 |
| `fgo从者特攻对象 <从者> [类别]` | — | 某从者的全部特攻组合：按精确命中组合分桶（三重/二重/一重，不重复头像），默认整卡最多 100 位、**只省略单重组合、二重/三重完整保留**；指定类别时显示该类别全部对象不截断；万物只回文字提示 | 同上 |
| `fgo抽卡期望` / `fgo抽卡期望 四星` | — | 单 UP 目标从者抽卡期望表：五星 1~6 份、四星 1~10 份；10%~99% 分位、100%、期望抽数/圣晶石 | `core/gacha_expectation.py`、`core/gacha_expectation_card.py`（见 5.4/6.12）|

> 2026-12-15 指令改版：旧 `fgo特性索引`、`fgo持有<特性>从者`、`fgo<特性>从者`、`fgo特攻从者`、`fgo<从者>特攻对象` 已废弃；命中旧写法时只回迁移提示，不再出图。
> 2026-12-16 特攻改版：`fgo特攻` 改为特攻索引；`fgo从者特攻 <类别>` 查拥有该特攻的从者；`fgo从者特攻对象 <从者> [类别]` 查某从者的特攻对象（万物只回文字提示）。
> 只做“wiki 实体 → 卡片”；用户账号数据卡片（个人数据/抽卡记录/数据汇总）不在这里。
> `fgo待强化` 属于本模块的公共 wiki 清单，不是个人数据。

## 1. 需求背景与目标

- 问题：游戏接口只给“当前快照”，历史/图鉴/未来档期都要靠 wiki 整理；插件不能每次查询都联网。
- 目标：
  1. 运行期零 wiki、零外网依赖，只读本地 `fgo.db`。
  2. 每日自动跟进新从者/礼装/活动/卡池，失败可回滚、不部署半截数据。
  3. 同一实体只存一份（无区服副本），进度单独标。
- **2026-12-10 新需求（从者资料细分卡）**：
  1. 现有 `fgo从者` 一张卡同时塞技能/宝具/灵基/羁绊，手机端技能与宝具文字过小；需要按资料维度拆成三条精确指令。
  2. 三条指令只读公共 wiki（`data/fgo.db`），不读登录快照、不掺个人数据。
  3. 身份头（这是谁）保持一致；详情只出单一维度：3 技能 / 1 宝具 / 5 追加技能。
  4. 多宝具/多套技能的从者不能硬塞一张；先出第 1 套并提示，用户可用套号看第 2 套。
- **2026-12-15 新需求（特性 / 特攻）**：
  1. 从者卡上已有特性，但没有「有哪些特性」和「谁持有某特性」的输出；技能/宝具中有特攻效果，但没有特攻清单和对象查询。
  2. 新增 `fgo特性`、`fgo从者特性 <特性>` / `fgo<特性>特性从者`、`fgo特攻`、`fgo从者特攻 <从者>`；全部输出图片，参照公共卡片模板。
  3. 数据与判定全部以 fgo-wiki 为准：特性用反向索引，特攻从技能（含职阶技能）/宝具功能判定；FGOUID 不自行推断、不解析展示文本。
  4. 从者条目统一用头像墙展示（参考 `fgo羁绊加成 迦勒底之人`），仍按职阶排序；查不到或非从者常驻特性显示未知/特殊说明，不编造。
- 非目标：在 FGOUID 里解析 MD/爬 Mooncell（都在 wiki 仓完成）。
- **2026-12-25 新需求（从者素材需求，公共版）**：
  1. 玩家规划从者时，需要像 Mooncell 一样按灵基再临、技能强化、再临与技能总计、追加技能强化看到素材和 QP。
  2. 公共版只读 fgo-wiki 契约，不读登录快照、不显示个人持有；个人版（`fgo从者素材规划`，见 `profile.md`）在此之上标个人持有。
  3. 素材表按单个技能/单个追加技能展示；`再临与技能总计` 按灵基再临 + 当前技能数汇总；总数不猜、不补造。
  4. 输入支持精确式 `fgo从者素材 <从者>` 与后缀式 `fgo<从者>素材`；不破坏既有 `fgo素材 <素材名>` 掉落查询。

## 2. 前置知识

- canonical 单文件：`entities/servants/<id>.md`、`entities/craft-essences/<id>.md`、`entities/events/<id>.md`、
  `entities/gacha/<id>.md`；中文/日文是字段，`国服实装` 是进度。
- 契约文件：`data/servant_cards.json`（schema_version=1，`items[id].regions.CN/JP`）、
  `data/progress.json`（`cn_progress` 日期）、`data/servant_cno.json`、`data/alias_map.json`、
  `data/ce_names.json`、`data/ce_names_jp.json`、`data/strengthenings.json` 等。
- 特性/特攻契约：`data/traits.json`（特性索引 + 每个特性的从者成员/职阶）、
  `data/tokou.json`（特攻从者 + 技能/宝具来源 + 目标集合 + 万物/多重标记），均为
  `schema_version=1`；字段口径见 fgo-wiki 的 `rules/traits.md`、`rules/tokou.md`。
- 手工卡：玛修 800100 不自动解析，模型在 `data/manual_servant_cards.json`，同步时注入。
- 详见 [`../DATA-SOURCES.md`](../DATA-SOURCES.md)、[`../WIKI-FIRST.md`](../WIKI-FIRST.md)。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| 简略式 | 用户 | `fgo蓝呆技能` / `fgo蓝呆宝具` / `fgo蓝呆追加技能`；只认名称/别名，不认编号；可带套号 `fgo蓝呆技能 2` |
| 精确式 | 用户 | `fgo从者技能 蓝呆` / `fgo从者技能2`（No.2）/ `fgo从者技能 玛修 2`（第 2 套）；编号形式按 `find_servants` |
| 从者名/编号 | 用户 | 正式名、别名、`2` / `No.2` / `#2` / `002` / `图鉴2`；精确式允许编号，简略式不允许 |
| 套号 | 用户 | 仅技能/宝具支持末尾数字；`fgo从者技能 玛修 2`、`fgo蓝呆技能 2`；追加技能/职阶技能无套号 |
| 职阶技能 | 用户 | `fgo从者职阶技能 蓝呆` / `fgo蓝呆职阶技能` / `fgo蓝呆 职阶技能`；名称或别名；精确式兼容编号 |
| 特性/特攻指令 | 用户 | `fgo特性`；`fgo从者特性 兽科 常规七骑` / `fgo兽科特性从者 常规七骑`；`fgo特攻`；`fgo从者特攻 魔性 [职阶]`；`fgo从者特攻对象 阿尔托莉雅·卡斯特 混沌`；类别名/特性别名精确匹配（如 `兽科`=魔兽型从者）；从者按 `find_servants`（编号优先，标点容错）；末尾可加职阶筛选 |
| 数据 | `fgo.db` | `servant_card_entities`（技能/宝具/形态/追加技能/职阶技能）；数据来源见 6.6/6.7；素材掉落见 material-drop |
| 素材掉落契约 | `<wiki>/data/material_drops.json` | CN 物品名优先/JP 兜底；JP 常驻自由本/白纸化/常驻戴冠战/近一年（含当前/未来）活动本掉落样本；含 `spot_cn`/`recommend_lv`/event 字段/道具排序元数据；`schema_version=1` |
| 从者素材需求契约 | `<wiki>/data/servant_materials.json` | 灵基再临/技能强化/追加技能强化的阶段 QP + 道具；逐字段 CN 优先/JP 回退；`schema_version=1`（见 fgo-wiki `rules/servant_materials.md`）|
| 从者素材需求表 | `fgo.db.servant_materials` | `sync_servant_materials.py` 落库；服务运行期只读 |
| 抽卡概率规则表 | `fgo.db.gacha_probability` | `sync_gacha_probability.py` 落库（单行 JSON，来源 wiki `data/gacha_probability.json`）；服务运行期只读 |
| canonical MD | `<wiki>/entities/{servants,craft-essences,events,gacha}/*.md` | 人类可读 + 机器解析 |
| 机器契约 JSON | `<wiki>/data/*.json` | 优先于 MD 解析（schema_version 校验）|
| 特性/特攻契约 | `<wiki>/data/traits.json`、`data/tokou.json` | 特性索引与特攻清单；schema_version=1；FGOUID 只读契约 |
| 官网公告数据 | `<wiki>/data/official_announcements.json` | 活动/维护/卡池；由 fgo-wiki `scripts/fetch_official_announcements.py` 抓取/清洗/写入，合并旧档保留 365 天 |
| raw 抓取 | `<wiki>/raw/**` | 卡面/图标/详情兜底（如 `ce_details`）|
| 环境 | `FGO_WIKI` | wiki 仓库路径，默认 `~/fgo-wiki` |

## 4. 输出

| 输出 | 位置 | 说明 |
|---|---|---|
| 从者资料细分卡 | `data/FGOUID/cards/*.img`、PNG 1080 宽 | 上图：身份头（头像/名称/职阶/星级/编号/套号）；下图：单一维度详情（3 技能 / 1 宝具 / 5 追加技能）。失败降级文字。 |
| 从者主数据 | `servant_entities`（489，单行 + `cn_released`）| 名称/职阶/星级/属性/特性/卡池/进度；另含 `cn_release_at` / `jp_release_at` / `jp_release_estimated` / `updated_at`（首次可获得日期与 wiki 资料最近更新时间） |
| **官网活动** | `official_events` | 官网公告清洗后的活动（title/start/end/kind/url）|
| **官网卡池** | `official_gacha` | 官网公告清洗后的卡池（title/start/end/banner）|
| 从者卡模型 | `servant_card_entities`（489，`current_data`/`latest_data`）| zlib JSON；含 `art_urls`（四再临+灵衣，来自 raw），玛修手工注入 |
| 礼装 | `craft_essences`（2725，单行 `name`/`name_jp`/`cn_released`）| 同 ID 一行 |
| 礼装详情 | `ce_details`（2735，单行）| 卡面/效果/解说，国服优先、日服补空 |
| 活动/卡池（旧）| `events` / `gacha` / `gacha_names` | 保留给抽卡记录/历史归属，**不再用于活动/卡池展示** |
| 别名/派生 | `aliases`（仅真实别名，一别名一条目）、`servant_cno`、`bond_ce`、`bond_bonus*`、`svt_ascension` / `svt_forms`、`svt_strengthening`、`quest_names`、`shop_names`、`mystic_codes`、`craft_essences`… | 由各 sync 脚本写入 |
| 素材掉落索引 | `item_names`（CN 名优先/JP 兜底、type/icon/background/drop_priority/priority/farmable、道具起止时间 `started_at`/`ended_at`）、`material_drop_quests`（素材→常驻自由本/白纸化/常驻戴冠战/近一年活动 Top N 源数据，含 category/enemies/spot_cn/recommend_lv/event 字段）| `tools/sync_material_drops.py`；见 [`material-drop.md`](material-drop.md) |
| 从者素材需求表 | `servant_materials`（每从者一行：素材阶段/QP/技能数）| `tools/sync_servant_materials.py`；素材需求公共卡见 6.11 |
| 抽卡期望卡 | PNG 1080 宽；`data/FGOUID/cards/gacha_expectation_*.img` | 目标份数 × 10%~99% 分位、100%、期望抽数/圣晶石；失败降级文字 |
| 特性卡 | PNG 1080 宽；`data/FGOUID/cards/trait_*.img` | 特性索引（列表+人数）或持有某特性的从者（按职阶）；失败降级文字 |
| 特攻卡 | PNG 1080 宽；`data/FGOUID/cards/tokou_*.img` | 特攻索引（89 类 + 万物组）、某类特攻从者（按职阶，万物/多重/日服标签）或某从者的特攻组合对象（精确分桶、单重省略）；失败降级文字 |

## 5. 核心规则

1. **wiki 是唯一机器数据源**：构建期从 wiki 产物构建；官网公告也由 wiki 抓取/清洗成 `data/official_announcements.json`，FGOUID 不直连 Atlas/Mooncell 或官网取展示数据（`tests/test_data_contract.py` 门禁）。
2. **单文件、无区服**：同一实体一份 MD；中文/日文是字段，国服实装是 `cn_released`。
3. **契约优先**：有 `data/*.json` 的（从者卡/图鉴编号/强化/关卡/商店/卡池 ID/羁绊）只读契约并校验 `schema_version`。
4. **顺序有依赖**：基础表（从者/礼装/卡池）先落，派生表（别名/羁绊/关卡）后算；见 `sync_all.STEPS`。
5. **手工数据不可覆盖**：玛修 800100 从 `manual_servant_cards.json` 注入；全量重建后 `forms` 必须仍为 3。
6. **失败回滚**：`daily_sync.py` 落库前备份 `fgo.db`；校验不过（CN 从者数/五星分母/卡片数/玛修 forms）→ 回滚、不部署。
7. **NO.id 不是别名**：等于自身图鉴编号的纯数字别名在同步时丢弃（见 alias 模块）。
8. **活动/卡池只认官网公告**：`official_events` / `official_gacha` 由 wiki `fetch_official_announcements.py` 清洗后的公告数据生成，
   只保留最近一年；不写 Atlas/Mooncell 的预估/日服数据。
9. **运行时 `fgo.db` 运行期只读**：机器人自己的状态写 `data/FGOUID/fgouid.db`，不写 `fgo.db`；运行时 DB 位于 GsCore 数据目录，由插件自动更新。

### 5.1 从者资料细分卡规则（2026-12-10）

10. **只读公共 wiki**：三条指令只读 `data/fgo.db` + 本地素材，不读登录快照；卡片不加「数据截至」个人时间。
11. **精确式**：`fgo从者技能 ...` / `fgo从者宝具 ...` / `fgo从者追加技能 ...`，指令名完全匹配；不写 `fgo` 前缀，不做模糊联想/自然语言。
    - `fgo从者技能 蓝呆` → 按名称/别名查。
    - `fgo从者技能2`（命令后直接跟数字）→ 图鉴编号 No.2；`No.2` / `#2` / `002` / `图鉴2` 按 `find_servants` 既有规则。
    - `fgo从者技能 玛修 2` → 第 2 套（末尾空格 + 套号）。
    - `fgo从者技能 2`（有空格、只给数字）→ 按 No.2；`fgo从者技能蓝呆`（无空格接名字）→ 不响应。
12. **简略式**：`fgo蓝呆技能` / `fgo蓝呆宝具` / `fgo蓝呆追加技能`，只认名称/别名，**不认图鉴编号**（与 `fgo蓝呆` 一致）。
    - `fgo蓝呆技能 2` → 第 2 套；`fgo蓝呆技能2` → 不按编号解析，按未命中处理。
13. **从者解析**：精确式复用 `find_servants`（允许编号）；简略式复用 `searcher.resolve(..., allow_cno=False)`；多命中选择默认本体（同类型图鉴编号最小），不再列候选；需要其他形态可用职阶/星级/编号显式指定。
14. **一套一张**：普通从者（单宝具、单套技能）只出 1 张图；多套从者先出第 1 套并在图上用全宽 `.setbar` 切换条提示当前套/阶段与下一套指令（「套装 1/2」「下一套 → 指令」；多形态用「形态 1/3」「下一形态 → 指令」；提示里的指令优先人工短别名，如 `fgo所长 2`）；用户给套号才出对应套，**不一次拼多张**。
15. **数量固定（已上线三条）**：技能固定 3 条（当前套）、宝具固定 1 条、追加技能固定 5 条；缺失/未实装显示「未知」或「无」，**不补位、不编造**。职阶技能例外：数量不固定，见 20–24。
16. **共用一个模板**：三条指令共用 `templates/servant_detail_card.html`；身份头 `BRIEF` 相同，详情 `DETAIL` 由 Python 按 mode 生成；模板占位符必须全部填充（`tests/test_templates.py` 门禁）。
17. **多套判定**：优先 `forms`（玛修形态）→ `skill_modules` / `skills > 3`（技能多套）→ `np_variants`（宝具多套），与 `fgo从者` 的 `apply_set` 同一口径。
18. **追加技能数据来源**：wiki raw 的 `appendPassive` 已有 5 条，缺的是契约解析；本次在 wiki `scripts/servant_card_parser.py` 把它写入 `servant_cards.json`，FGOUID 只读契约。11 位可玩 NPC/Beast/所罗门 raw 无 `appendPassive` → 显示「无/未知」，不拿通用模板冒充。
19. **V1 视觉骨架**：信息模块 = `FGOUID / 卡片名` + 右上 `No.` → 96×96 圆形头像（与右侧三行垂直居中）→ 职阶+★ / 名称（44→22px 自适应，超宽加 …）/ 阵营+特性（左侧 2px 竖线、最多两行、超出 …）；追加技能不显示套数。信息模块与正文之间 `.rule` 金线，正文结束 `.orn` 金线+菱形，页脚只留数据来源/版权。超高卡（>3600px 或 hd PNG >2MB）自动降 `std` WebP。
20. **职阶技能只读公共 wiki**：与技能/宝具/追加技能同源，读 `servant_card_entities` 的 `class_skills`，不读登录快照；数量按数据实际条数，**不固定 2/3/5**。
21. **职阶技能无等级、有固定值**：raw `classPassive` 没有 Lv.1–10/CD/rank，但 `functions` 里有固定效果值（如对魔力 20%、骑乘 8%、神性 +250、每回合暴击星 4 个）；卡片把固定效果值嵌回官方描述句（Mooncell 风格），不显示独立的数值行/Lv.1–10 数值格。
22. **职阶技能不会变更**：不参与 `forms` / `skill_modules` / `np_variants` 的套数判定，始终取基础模型，不显示「第 N 套」或套数行。
23. **不补位**：`classPassive` 为空 → 显示「该从者没有职阶技能数据（NPC/未实装从者常见）」；不足数量不补占位、不编造。
24. **样式调整**：沿用 `templates/servant_detail_card.html` 的 `sk` 面板，但不显示追加技能的 Lv.1–10 数值格；把固定效果值插在对应效果短语后；分节标题「职阶技能」后显示「共 N 个」，不是「共 N 套技能」。
25. **特殊从者（多技能组/多形态/多宝具）展示**：
   - 阶段标签用短格式 `第1/2阶段`/`第3阶段`（不再把 Mooncell 长标签 `战斗形象「第1阶段」` 塞进 NP 标题）；`_form_label` 保留短标签供上下文/资料卡头部使用。
   - NP 标题标签 `_np_label`：多形态=形态名（玛修）；多宝具=`宝具 N`（伊丽莎白/托勒密/梅柳齐娜等）；**共用一套宝具时不挂阶段标签**（U-奥尔加玛丽双技能组共用宝具 → NP 标题只有「宝具 · NOBLE PHANTASM」）。
   - NP 标题区 `.np-head .t`/`.stamp`/`.np-mark`/`.np-mod` 全部 nowrap，`.np-mod` 超长省略，防止挤压折行（修复所长「宝 具」竖排/NOBLE 被挤出）。
   - 套装切换条 `.setbar`：整行少金色，左「套装 1/2 或 形态 1/3」+ 当前阶段/形态（多宝具/多形态等无阶段上下文时省略），右「下一套/下一形态 →」+ 命令 chip；由 `apply_set` 产出 `_hint_tag/_hint_ctx/_hint_act/_hint_cmd`，模板 `<!--SETHINT-->` 渲染；旧 `.sethint` 居中行已废弃。

### 5.2 特性与特攻（2026-12-15 已实现）

25. **只读公共 wiki，不读登录快照**：四类指令只读 `data/fgo.db` 的 `trait_entities` / `tokou_entities` / `tokou_targets`（`trait_meta` 只提供计数摘要），不加「数据截至」个人时间。
26. **特性索引以契约为准**：`fgo特性` 只显示 `data/traits.json` 的索引特性及 `count`；FGOUID 不按 raw 重算人数。当前特性集合为常规 + 组合特性，并补齐 `混沌`、`中庸`；属性/性别/职阶等条件不进特性索引，由特攻目标集合解析。索引隐藏 16 个常用/可另查项：`BeastⅣ`、`BeastⅢ／L`、`BeastⅢ／R`、`BeastⅠ`、`BeastⅡ`、`MoonCancer`、`Saber职阶从者`、`冠位Caster`、`宏玛丽`、`星之力或恶`、`持有灵衣之人`、`活在当下的人类`、`混沌且七骑士`、`火玛丽`、`秩序且善`、`秩序的女性`；副标题在收录从者数后标注「16 个特性未展示」，隐藏项仍可按名查询。
27. **特性反查**：`fgo从者特性 <X> [职阶]` / `fgo<X>特性从者 [职阶]` 以特性名/别名精确匹配（去首尾空白），不模糊联想；先匹配完整名、key、别名，别名未命中才省略尾部「从者」再试。上游 `NAME_OVERRIDES` 给 `魔兽型从者` 增加别名 `兽科`（查询 `兽科` / `魔兽型` → 魔兽型从者，`兽科从者` 仍用全名/`动物特性` 查），索引卡显示别名（如 `魔兽型从者（兽科）`）。未知特性回复提示。结果按职阶固定顺序分组，段内头像墙展示，保留 `日服`、`部`、`补` 角标。固定指令 `fgo特性` 与既有 `fgo从者` 前缀优先，不得被自由查询吞掉。
28. **特攻不解析展示文本**：`fgo特攻` / `fgo从者特攻 <类别>` / `fgo从者特攻对象 <从者>` 只读 `data/tokou.json` 的 `items`/`targets`；不从从者卡或技能/宝具说明文字反推。
29. **标签口径**：契约 `multiple=true` = 当前技能/宝具中有 2 个及以上不同目标组；`universal=true` = fgo-wiki 人工核对的万物特攻特殊分类。展示时 `万物` 优先于 `多重`（按 万物 → 多重 顺序显示），顶部同时显示计数。
30. **目标列表**：`trait`/`condition` 目标按契约 `servants` 分组展示；同一从者的多个目标按精确命中组合分桶（三重/二重/单重，每个目标只出现一次，不重复头像），整卡默认最多 100 位且只省略单重组合，二重/三重完整保留；`state`/`unknown` 没有固定从者名单，显示目标名 + 说明，不硬凑名单；无成员显示「无匹配从者」；万物特攻从者直接文字提示「X是万物特攻从者」，不画卡片。
31. **从者解析**：`fgo从者特攻对象 <从者> [类别]` 复用 `find_servants`（名称/内置别名/用户自定义别名/图鉴编号；编号优先，支持省略 `·` 的标点容错），末尾类别词先识别。多命中选择默认本体（图鉴编号最小），不再列候选；无参/未找到给用法提示；万物从者直接文字提示「X是万物特攻从者」，不画卡片。
32. **不做/边界**：不提供分页、套号参数；职阶筛选与 100 位上限见第 35 条。不改从者卡立绘/技能/宝具版式；不改 `art_urls` / `servant_card_entities` 结构；运行期不写 `fgo.db`。
33. **缓存与重卡**：按 HTML 哈希缓存；改模板/样式清 `cards/*.img`。展示条数（头像格/列表项）超过 80 时预估直接按 `std` 渲染，避免先渲染 HD 再超限重渲染；仍保留超 3600px / 2MB 的 `std` 兜底，不设 60s 强制超时避免长卡误降级文字。当前最多展示 100 位、不分页；后续若嫌长只加筛选，不加分页。
34. **从者展示规则**：所有从者条目统一用头像墙（参考 `fgo羁绊加成 迦勒底之人`）：按职阶排序，职阶图标 + 中文职阶 + 数量占一行；段内 100×100 头像 + 底部名字覆盖层；日服/部/补用角标；不再用纯文字三列名单。头像走 Atlas Faces，与羁绊加成卡共用缓存。
35. **列表上限与职阶筛选**：特性/特攻从者列表按职阶顺序最多展示 100 位；超出时卡片顶部显示 `⚠ 未展示完全：…另有 X 位未展示` 与筛选提示。筛选词追加在命令末尾：`常规七骑`/`常规`/`七骑`/`7骑`；单职阶 `剑/弓/枪/骑/术/杀/狂`（含全称、英文、日文别名）；`盾/尺/裁/仇/月癌/丑/伪/外/兽`；`ex`（全部特殊职阶）、`ex1`（盾/尺/仇/月癌）、`ex2`（丑/伪/外/兽，含各 Beast 变体）。`fgo特攻` 索引不带职阶；`fgo从者特攻 <类别>` 支持职阶筛选和特性别名（如 `兽科`）。`fgo从者特攻对象 <从者>` 按精确组合分桶，整卡默认最多 100 位且只省略单重组合头像（二重/三重完整保留，省略处末尾追加 `… 等 N 位`）；带 `<类别>` 时显示该类别全部对象不截断；从者名支持内置与用户自定义别名。实现复用 `core/parsing.py`。

### 5.3 从者素材需求（公共版，2026-12-25）

1. **数据源与边界**：只读 `fgo.db.servant_materials`（来源 fgo-wiki `data/servant_materials.json`）与 `item_names`；不读登录快照、不读个人道具数量。公共版永远不会出现「持有」、绿/红标色或个人数据时间。
2. **指令**：精确式 `fgo从者素材 <从者>`（`fgo从者` 子路由；名称/别名/编号按 `find_servants`）；后缀式 `fgo<从者>素材`（`fgo_any` 路由；只认名称/别名，不认编号）。多命中选择默认本体（图鉴编号最小），不再列候选；未找到给用法，不猜。
3. **四段输出**：`灵基再临（从者进化）`、`技能强化`、`再临与技能总计`、`追加技能强化`。前三段/后一段按素材表展示：
   - `灵基再临`：raw 阶段 `0→1` … `3→4` + 该段总计；
   - `技能强化`：**单个技能**的阶段 `1→2` … `9→10` + 单技能总计，不乘技能数；
   - `再临与技能总计`：灵基再临合计 + `skill_count` × 单技能合计；不并入追加技能；
   - `追加技能强化`：**单个追加技能**的阶段 `1→2` … `9→10` + 单追加技能总计，不乘 `append_skill_count`。
4. **QP**：每阶段展示 raw `qp`；各表总计为阶段 QP 之和；`再临与技能总计` 的 QP 按同一公式汇总。QP 用 `万/亿` 简写（如 `5440万` / `1.676亿`），原始整数同时保留在模型里。
5. **素材汇总**：每表总计按 item id 合并数量；阶段行保持 raw 道具顺序，总计行按 `item_names` 类型（`tdLvUp` 棋子/像优先 → `skillLvUp`）+ `priority` 升序 + id 排序，QP 放最后。与 Mooncell 截图的顺序口径一致。
6. **名称/图标**：主名称读 `item_names.name`（CN 优先、JP 兜底），再回退契约 raw `name`，最后 `未收录道具 #ID`；图标读 `item_names.icon` 按需拉取并缓存；缺失显示占位，不编造。
7. **区域提示**：契约逐字段 CN 优先/JP 回退；若当前从者字段来自 JP（国服未实装/缺项），卡片用简短说明标注「素材数据：日服（国服未收录/缺项）」，不改变从者持有/图鉴状态。
8. **缺失**：整个从者无素材数据 / 小节无数据 → 明确「暂无素材需求数据」；`再临与技能总计` 缺少灵基或技能任一侧时不硬凑总数，显示「数据不完整」。
9. **展示**：1080 暗金卡；顶部从者信息区 128px 圆形头像（Atlas Faces，缺图回退职阶图标且不重复）+ 顶部职阶图标（替代职阶文字）/名称/日文名/No./星级/区域标签；**个人版在从者信息区右侧同排显示御主区（68px 头像+御主名/UID/区服+标签，见 `profile.md`），不再上下叠放两个头像**，左侧从者名按宽度自适应字号；四段正文为**两列阶段网格（间距 16px）**，每格阶段徽标 + 素材格；**QP 独立为阶段右侧固定槽**（图标+数量，个人加持有），素材格最多 4 种且始终单行，**素材图标不按种类缩放**：公共版约 30px（名称+数量两行高），个人版约 42px（名称+需求数量+持有三行高），个人版图标随三行文字同步变高；`总计` 为主题深蓝面板（金色顶线/徽标），总计格为独立深色槽位并沿用同图标/行高；公共卡无「数据截至」个人时间。文字降级与图片同源，逐阶段输出事件清单（QP、名称 ×数量、`再临与技能总计`），不省略数据。出图关闭、渲染失败或超时回落文字。
10. **路由与兼容**：`fgo素材 <素材名>` 掉落查询保持原行为；`fgo从者素材` 在 `fgo从者` 处理器内先于普通从者查询分流；后缀式在 `fgo_any` 的别名/从者检索前识别，`素材规划` 长于 `素材` 先判断。帮助卡加入素材需求与素材规划入口。
11. **缓存**：图片按 HTML 哈希缓存；清 `data/FGOUID/cards/*.img` 后用 `fgo从者素材`/`fgo<名>素材` 复核。

### 5.4 抽卡期望（公共版，2026-12-28）

1. **数据源与边界**：只读 `fgo.db.gacha_probability`（来源 fgo-wiki `data/gacha_probability.json`，`schema_version=1`）；不读登录快照、不读个人抽卡记录、不直连 wiki/外网。
2. **目标口径**：只计算**单 UP 目标从者**的 N 份（不处理多 UP 分摊、礼装、福袋）；5★ 取 `pickup_rates.servant.5.1`（当前 0.8%/抽），四星取 `pickup_rates.servant.4.1`（当前 2.1%/抽）。目标份数由满配硬币需求决定：满配 900 币（5 追加技能 600 + 120 级 300）；五星每份 90 币，6 份 540 + 14 绊 360 = 900；限定四星每份 50 币，10 份 500 + 15 绊 420 = 920 ≥ 900。默认 `fgo抽卡期望` 查五星；`fgo抽卡期望 四星` 查四星；显式 `五星` 等同于默认；其它参数给用法。
3. **保底**：五星使用 `pity.threshold_summons`（330 抽）：前 329 抽未出目标时第 330 抽必得，提前出目标后重新从 0 计数；每份等待时间为上限 330 的截断几何分布。四星不适用 330 保底（`pity.scope` 为限时推荐召唤的五星），等待时间为无上限几何分布，**100% 列显示 `—`**（无法用有限抽数保证）。
4. **分位与期望**：对 N 份目标，将 N 个独立同分布的等待时间相加；10/25/50/75/90/95/99% 为累计概率首次达到该阈值的最小抽数；`100%` 列对五星为 `N×330` 抽，对四星为 `—`。期望抽数 = N × 单份期望（五星含 330 天井，四星为 `1/p`）。
5. **圣晶石口径**：抽数包含十连的额外 1 抽（`summon.ten_pull.total_draws=11`，`cost_quartz=30`）。表内“圣晶石数”为**全十连期望圣晶石**：`30 × E[ceil(S_N / 11)]`（最后不足 11 抽按整组十连计），不是简单的 `期望抽数 × 30/11`；五星 `100% = N×330 抽 = N×900 石` 的保底成本在脚注说明。
6. **假设与边界**：按每张卡独立使用契约单 UP 概率计算；11 连的 4★以上/3★以上保底槽分布官方未公开，按不改变目标 ★5/★4 单抽率处理；不把羁绊/活动等其它从者币来源计入目标份数（6 份/10 份分别是本功能采用的五星/四星满配目标数）。
7. **展示**：一张 1080 暗金表格卡片；列固定为 `目标数量 | 10% | 25% | 50% | 75% | 90% | 95% | 99% | 100% | 期望抽数 | 圣晶石数`；五星 6 行、四星 10 行；副标题注明概率/保底口径，脚注精简为满配硬币需求（6 份五星 / 10 份限定四星的原因）、概率列口径、100% 保底/四星无保底与全十连口径；不重复 10 连=11 抽等玩家常识；页脚数据来源 `fgo-wiki`。图片关闭/渲染失败回落同源文字表。
8. **不做**：不写 `fgo.db`、不按卡池/个人保存期望、不预测未来卡池、不改个人抽卡记录/汇总；`fgo抽卡期望` 必须注册为独立指令，不能被 `fgo_any` 自由查询吞掉。

## 6. 实现方案

### 6.1 编排 `tools/sync_all.py`

`STEPS` 顺序（23 步，2026-12）：

| # | 脚本 | 写入表 |
|---|---|---|
| 1 | `sync_from_wiki.py` | `servant_entities`、`craft_essences`、`events`、`gacha`、`aliases` |
| 2 | `sync_official.py` | `official_events` / `official_gacha`（官网公告，最近一年）|
| 3 | `sync_quests.py` | `quest_names` |
| 4 | `sync_shops.py` | `shop_names` |
| 5 | `sync_gacha_ids.py` | `gacha_names`（含 `available` 池内可获得名单）|
| 6 | `sync_cards_all.py` | `servant_card_entities` |
| 7 | `sync_traits.py` | `trait_entities`、`trait_meta` |
| 8 | `sync_tokou.py` | `tokou_entities`、`tokou_targets` |
| 9 | `sync_mystic.py` | `mystic_codes` |
| 10 | `sync_ce.py` | `ce_details` |
| 11 | `sync_ce_names.py` | `ce_names` |
| 12 | `sync_servant_cno.py` | `servant_cno` |
| 13 | `sync_bond_ce.py` | `bond_ce` |
| 14 | `sync_bond_bonus.py` | `bond_bonus` |
| 15 | `sync_voice.py` | `svt_voice` |
| 16 | `fix_default_aliases.py` | 修正 `aliases` 指向 |
| 17 | `sync_ascension.py` | `svt_ascension` / `svt_forms` |
| 18 | `sync_strengthenings.py` | `svt_strengthening` |
| 19 | `sync_bond_bonus_svt.py` | `bond_bonus_svt` |
| 20 | `verify_bond_bonus.py` | 校正 `bond_bonus` 服务器/译名 |
| 21 | `sync_material_drops.py` | `material_drop_quests`、`item_names`（素材掉落契约）|
| 22 | `sync_servant_materials.py` | `servant_materials`（从者素材需求契约）|
| 23 | `sync_gacha_probability.py` | `gacha_probability`（抽卡概率规则契约，单行 JSON）|

- `--check` 只读库对比条数；传关键词只跑匹配步骤。
- 每步统计前后行数，失败汇总但不静默。

### 6.2 `sync_from_wiki.py`

- 基础表全部从 wiki `data/*.json` 契约读取，FGOUID 不再解析 wiki MD/raw：
  - `data/servants_base.json` → `servant_entities` + `aliases`（别名由 wiki `gen_db_contracts.py::build_servants_base` 按正式名/自身 cno 过滤；CN 实装写 CN/JP 两行，否则只写 JP）；国服/日服实装日期与资料最近更新时间随该表落入 `cn_release_at` / `jp_release_at` / `jp_release_estimated` / `updated_at`；
  - `data/craft_essences.json` → `craft_essences`（单行；效果取中文，未实装取日文）；
  - `data/events_gacha.json` → `events` / `gacha`（含 raw banner/UP 回填，按 ID+region 各存一行）。
- 立绘：`sync_cards_all` 直接使用 wiki `servant_cards.json` 契约里的 `art_urls`（wiki 生成时从 raw 提取；CN_TL 用 JP 桶）；不再读 wiki raw；
  礼装 `ce_details.art_url` 写日服原版路径，运行期下载失败回退国服。
- 旧 `sync_gacha.py` 与 `sync_special_servants.py` 已删除；卡片特殊模组在 wiki `gen_servant_cards.py` 直接写入 `servant_cards.json`。
- 别名清理规则见 `<wiki>/scripts/clean_aliases.py`；lint 与正式名过滤在 wiki 生成契约时完成。

### 6.3 `sync_cards_all.py`

- 读 `data/servant_cards.json`（schema_version=1），一项含 CN/JP 两个投影；JP-only 另有可选 `regions.CN_TL` 中文试译投影。
- 写单行 `servant_card_entities(id, current_data, latest_data, built_at)`：`current_data` 优先 `CN`，无 CN 时用 `CN_TL`（`translated: true`）；`latest_data` 始终 JP 原文；缺一边互相回退由读取层处理。
- `art_urls` 与特殊从者的 `skill_modules` / `np_variants` / `_special` 由 wiki `gen_servant_cards.py` 生成进契约；`CN_TL` 的 `art_urls` 用 JP 桶。`tools/sync_special_servants.py` 已删除，不再从 card-render 导入解析器。
- 玛修 800100 跳过契约，从 `data/manual_servant_cards.json` 注入。
- 旧 `sync_cards.py` / `sync_cards_jp.py` 已退役为转调包装。

### 6.4 `sync_ce.py`

- 读 wiki `data/ce_details.json`（schema_version=1）；单行 `ce_details`，国服优先、日服补空、效果/解说/获取途径的解析都在 wiki `gen_db_contracts.py::build_ce_details`。
- 每次重建 `ce_details`（派生数据，可重算）；FGOUID 不再读 wiki raw/craft-essences 或 entities/craft-essences。
- 御主礼装 `sync_mystic.py` 同样改读 `data/mystic_codes.json`（MD 技能表 + raw 图标/立绘/解说在 wiki 收口）。

### 6.5 每日自动同步（wiki 20:00 → FGOUID 20:30）

**fgo-wiki 侧 `scripts/daily_sync.py`（20:00，cron）**

1. 要求当前 wiki 在 `main`；运行 `scripts/sync_all.py`（增量拉取 → canonical 从者/礼装/活动 + references + 卡契约；含 `official` 步骤抓官网公告 → `data/official_announcements.json`，与旧文件合并、按 365 天裁剪；soft 步骤失败沿用旧档）；
2. 仅把 `entities/ data/ references/` 的变更提交为 `data: 每日同步 YYYY-MM-DD` 并推送 `origin main`；失败时保留本地提交供补跑继续推送；
3. wiki 自己的失败补偿：标准 20:00 失败写 `~/.config/fgo-wiki/daily_sync_failed.json`，cron 20:35/20:50/21:05/21:20 运行 `--retry-if-failed`（最多 5 次），告警写 `~/fgo/logs/wiki_sync_alerts.log`（可选 webhook：`~/.config/fgo-wiki/alert_webhook` / `FGO_WIKI_ALERT_WEBHOOK`），日志 `~/fgo/logs/wiki_sync.log`。

**FGOUID 侧 `tools/daily_sync.py`（20:30，cron；只消费已发布 main）**

1. 要求 FGOUID 在干净、已推送的 `master`；要求 wiki 已发布：分支 `main`、`entities/data/references` 干净、`HEAD == origin/main`（否则拒绝构建，不写 wiki）；
2. 对比上次发布记录 `~/.config/fgouid/last_wiki_commit`：wiki 无新提交且无待发布标记/`--force-db` 时跳过；成功后记录当前 wiki commit；
3. FGOUID `tools/sync_all.py`（含 `sync_official.py` → 临时构建 `data/fgo.db`）；
4. 校验（从者/五星/卡片/玛修/官网活动与卡池非空）＋门禁：`PRAGMA integrity_check`、关键表行数与上一版对比、`tools/test.sh -q`、`tools/check_docs.py --strict`、schema；
5. manifest 生成后发布 **GitHub Release**（`db-YYYYMMDD` 的 manifest + fgo.db，默认保留最近 7 版）；校验线上插件 `DB_SCHEMA_VERSION` 后，通过 SSH 上传并原子替换服务器运行时 DB `/gsuid_core/data/FGOUID/fgo.db`（保留 `fgo.db.prev`）；**不重启容器**；成功写入 `last_wiki_commit`；
6. 恢复仓库中的冻结 bootstrap `data/fgo.db`；**不再提交/推送 FGOUID `master`**。
- cron 无代理变量：脚本内补 `HTTP(S)_PROXY=127.0.0.1:7890`；wiki 侧脚本同样处理。
- 运行时 DB 由 `core/db.py` 选择；插件启动时强制检查一次，每天 20:00–20:40（Asia/Shanghai）发布窗口每 5 分钟检查一次、窗口外每小时兜底，失败按 10/20/30 分钟退避；只比对 `manifest.json` 的 sha256（GitHub API 用 ETag 条件请求），有变化才下载校验并原子替换，失败保留旧库。服务器运行时 DB 仍由 FGOUID daily_sync 发布时直接替换（0 延迟；20:30 标准发布落在 20:00–20:40 窗口内）。
- FGOUID 失败补偿：标准 20:30 运行失败（exit != 0）写 `~/.config/fgouid/daily_sync_failed.json`（日期/次数/exit）并告警到 `~/fgo/logs/daily_sync_alerts.log`（可选通用 webhook：`~/.config/fgouid/alert_webhook` 或 `FGOUID_ALERT_WEBHOOK`）；cron 在 21:00 / 21:30 / 22:00 / 22:30 运行 `--retry-if-failed`，当天有标记才补跑，最多 5 次；即使无标记，若检测到 wiki 有新发布提交而当前 DB 未消费也会补拉构建；成功清除标记并记录恢复。`--dry-run` / `--no-deploy` / `--force-db` 等手工模式不写失败标记，锁被占用时不计数也不清标记。
- wiki 单步默认最多尝试 5 次（`FGO_SYNC_ATTEMPTS`）；同步失败由 wiki 自己的 5 分钟补跑与告警兜底（FGOUID 不再整轮重试 wiki）。
- `references/lore|voices/{id}.md` 按内部 ID、一个文件内中/日两段；FGOUID 不消费 references。
- 旧 `gen_cards_jp.py` / `data/servant_cards_jp.json` 已退役；从者卡契约只保留 `data/servant_cards.json`。
- 旧 `data/fgo.db` 的 Git 历史已清理；旧 `tools/prune_db_history.sh` 已移除，DB 发布统一走 Release 产物。

### 6.6 从者资料细分卡（2026-12-10）

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 入口 | `commands/wiki_data.py::fgo_servant` / `commands/runtime.py::_send_detail_arg`（精确式）+ `commands/search_routing.py::fgo_any`（简略式后缀） | 精确式挂 `从者` 命令的 `技能/宝具/追加技能` 前缀，并处理 `技能2` 编号；简略式在 `fgo<名>技能` 末尾拆 `技能/宝具/追加技能`；两条入口都复用套号/区服解析 |
| 模型 | `core/servant_detail.py::build(servant_id, mode, set_no)` | `load_card_model` → `apply_set` 选套 → 组 `BRIEF` / `DETAIL` / `set_line`；不查库、不联网 |
| 模板 | `templates/servant_detail_card.html` | 1080 暗金；外框/页脚按公共骨架（不引用 `templates/base_card.html`）；`{{BRIEF}}` + `.rule` + `{{SECTION_TITLE}}` + `{{SET_LINE}}` + `{{DETAIL}}` + `.orn` + `{{FOOT}}`；四条指令共用 |
| 渲染 | `core/servant_detail_card.py::get_png` | 按 HTML 哈希缓存到 `cards/detail_*.img`；超高卡（>3600px 或 hd >2MB）自动降 `std` WebP；渲染失败返回 `None`，入口降级文字 |
| 数据 | wiki `scripts/servant_card_parser.py::parse_append_skills` | 从 `<wiki>/raw/servants/{CN,JP}/{id}.json` 的 `appendPassive` 生成 `append_skills`（中文名/日文名/描述/图标/Lv.1~10 主数值）；CN 日文名按 appendPassive 顺序取 JP raw |
| 数据 | wiki `scripts/gen_servant_cards.py` | 重新生成 `data/servant_cards.json`，契约新增 `append_skills`；FGOUID 不需要再解析 raw |
| 数据 | `tools/sync_cards_all.py` | 重跑即把 `np.modules`（卫宫/太空伊什塔尔/玉兔等）与 `append_skills` 落库；当前 DB 是旧契约 |

数据流：

```text
fgo从者技能 摩根 / fgo从者技能2 / fgo摩根技能
  → 精确式 find_servants / 简略式 searcher.resolve(allow_cno=False)
  → load_card_model(id) → apply_set(model, 套号) → build(mode=skills)
  → 模板 BRIEF + DETAIL → render_png → cards/detail_*.img
```

详情内容口径：

| 模式 | 详情内容 | 多套时的提示 |
|---|---|---|
| 技能 | 3 条：图标、名称、日文名、等级、CD、效果（desc + 数值） | `.sec-h` 标题「持有技能」后紧跟 `共 N 套技能 · 当前第 X 套`；不在页脚重复指令 |
| 宝具 | 1 条：名称、读音、等级、卡色/类型/范围、效果（desc + 数值/fixed） | `.sec-h` 标题「宝具详情」后紧跟 `共 N 套技能 · 当前第 X 套` |
| 追加技能 | 5 条：图标、名称、效果描述（游戏原文）；有 Lv1~10 数值就显示，没有只显示描述 | 固定 5 条；不显示套数 |

2026-12-15：**四张资料卡（技能/宝具/追加技能/职阶技能）** 的身份头 `.info` 右侧统一显示
ATK/HP 与排名，数据来自 `servant_rank.ranks_for`（JP 可获取 475；简洁版每项一行
`职阶 x/y · 全从者 x/y`；不可获得显示 `-`），字段为 `brief.atk/hp/level`。
`servant_detail_card.STATS_MODES` 已包含全部四种模式。

### 6.7 职阶技能（2026-12-11）

> 已实现：wiki 契约新增 `class_skills`，FGOUID `mode="class"`；边界按本节执行。

**指令 / 路由**

- 精确式：`fgo从者职阶技能 <名/编号>`。
- 简略式：`fgo<名>职阶技能`、`fgo<名> 职阶技能`。
- 从者解析复用 `find_servants`（精确式允许编号）；简略式复用 `searcher.resolve(..., allow_cno=False)`；支持别名。
- 不提供套号：`fgo从者职阶技能 蓝呆 2` 不按第 2 套处理（职阶技能不会变更），给用法提示。
- 多命中选择默认本体（图鉴编号最小），不再列候选。

**数据来源**

```text
fgo-wiki raw/servants/{CN,JP}/{id}.json
  → classPassive[]（name / detail / icon；数量不固定，无 lv/cd/rank）
  → scripts/servant_card_parser.py::parse_class_skills()
  → data/servant_cards.json 的 regions.CN.class_skills / regions.JP.class_skills
  → tools/sync_cards_all.py（整包写入，无需新表）
  → servant_card_entities.current_data.class_skills
  → FGOUID db.load_card_model()
```

- 契约 `schema_version` 仍为 1；`class_skills` 是新增字段，读取层缺字段时按「无数据」处理。
- 每条字段：`id` / `name` / `name_jp` / `detail` / `icon` / `funcs`（`type`/`label`/`value`）。`funcs` 是**固定效果值**，不是等级数值；只显示可确认的百分比/固定值，未知/扁平值不强行转百分比。
- **隐藏 function**：raw `classPassive.functions` 可能比 `detail` 多（如诺克娜蕾「融化之心」多出暴击率）；只显示 `detail` 真正提到的效果。
- **子技能 ID**：部分 `Value` 是子技能 ID（如所长「逆光」970733）；生成契约时从 `raw/skills/<region>/<id>.json` 展开为 20%/10%/1000，缓存缺失时显示「数值暂缺（源数据未拆分）」。
- 只取当前数据进度（默认 CN）；不把 CN/JP 两份混排。
- `classPassive` 为空 / 契约缺字段 → 详情区提示，不拿追加技能或通用模板冒充。

**模型 / 卡片**

| 层 | 计划文件 / 函数 | 说明 |
|---|---|---|
| wiki 解析（已实现）| `scripts/servant_card_parser.py::parse_class_skills` | 读 `classPassive`，输出 `class_skills` 列表 |
| 契约（已实现）| `data/servant_cards.json` | CN/JP 各一份 `class_skills`；`schema_version=1` |
| 入库（已实现）| `tools/sync_cards_all.py` | 既有逻辑整包写 `current_data`，不改表 |
| 模型（已实现）| `core/servant_detail.py::build(..., mode="class")` | `MODES["class"]="职阶技能"`、`CARD_TITLES["class"]="从者职阶技能"`、`MODE_CMD["class"]="fgo从者职阶技能"`；`set_line="共 N 个"`，不参与套数 |
| 渲染（已实现）| `core/servant_detail_card.py` | `kind="class"`：复用 `.sk` 面板，只出图标/名称/描述；不调用数值格 |
| 入口（已实现）| `commands/wiki_data.py::fgo_servant` + `commands/runtime.py::_send_detail_arg` | 精确式 `从者职阶技能` 前缀；简略式在 `fgo_any` 末尾拆后缀；别名走既有检索 |

**卡片版式**

- 页眉、身份头、`.rule`、`.orn`、页脚与现有资料卡完全一致。
- 标题：`从者职阶技能`；分节标题：`职阶技能` + `共 N 个`（N 为实际条数，不是固定 5）。
- 每条：图标 + 中文名 + 日文名 + 官方描述；固定效果值嵌在句内（如「弱化耐性提升(20%)」「迅指令卡性能提升(8%)」）；**不显示** Lv./CD/rank/10 格/∅。
- 数量不固定：2 条就 2 条，0 条显示缺失提示；不补位。
- 不加套数、不加「当前第 N 套」、不加查套号提示。

**边界（已确认）**

1. 精确式 `fgo从者职阶技能` 允许图鉴编号（`fgo从者职阶技能2` / `No.2`）；简略式仍只认名称/别名。
2. 不支持套号、区服后缀、等级/职阶筛选；`fgo从者职阶技能 蓝呆 2` 按用法错误处理。
3. 职阶技能只取基础模型，不参与 `forms` / 多套判定；这条从者有哪些就出哪些。
4. `classPassive` 为空 / 契约缺字段都显示缺失提示；不把追加技能当职阶技能。
5. 描述按游戏原文原样输出，不做数值占位符替换（职阶技能没有 `Lv.1→10`）。
6. 不新增缓存表；沿用 `servant_detail` 的现有图片缓存（`cards/detail_*.img`）。

**验收（实现后必须全过）**

- 契约 fixture：选 3 位从者（2 条 / 3 条 / 0 条职阶技能），确认 `class_skills` 数量、名称、图标、描述与 raw `classPassive` 一致。
- 模型：`build(mode="class")` 的 `items` 数量不固定；`set_line == ""`；不读取 `forms` / 套号。
- 指令：`fgo从者职阶技能 蓝呆`、`fgo从者职阶技能2`、`fgo蓝呆职阶技能`、`fgo蓝呆 职阶技能`、别名查询均命中；无数据/同名默认本体/套号参数分别给对应提示。
- 卡片：标题/分节「共 N 个」；固定效果值嵌在句内（对魔力 20%、骑乘 8%）；诺克娜蕾「融化之心」只显示暴击星 20%，不显示隐藏的暴击率；所长「逆光」显示 20%/10%/1000，不出现 `97073.3%`；不出现 `Lv.`、`CD`、`∅`、`第 N 套`。
- 文字降级：不出图时内容与图片同源。
- 测试：扩展 `tests/test_servant_detail.py`；`bash tools/test.sh` 全绿；`python3 tools/check_docs.py` 通过。
- 手工：wiki 重新生成 `servant_cards.json` → `sync_cards_all.py` → 清 `cards/*.img` → 跑 4 种指令形式核对。

### 6.8 从者立绘（2026-12-15 已实现）

> 独立功能：只读 `data/fgo.db` 的从者模型 + Atlas 立绘 CDN，不读登录快照，不改从者卡/资料卡的现有样式。
> 已确认：**信息透明叠加在立绘底部（无信息底板/无背景色）：第三张底部一行放职阶图标/星级/名称/No./画师/声优，第四张底部一行放数据来源/版权所有；缺图格「立绘暂缺」**。

**需求与命令**

- `fgo立绘 <从者名/别名/编号No.>`：精确式，`find_servants` 允许编号。
- `fgo<从者名/别名>立绘`：简略式后缀（`fgo_any`，名称/别名，`allow_cno=False`）。
- 支持 `fgo从者 <名/别名/编号> 立绘`（从者命令尾部后缀），与资料卡简略式手感一致。
- 多命中选择默认本体（图鉴编号最小）；未找到给提示；不加前缀的裸「立绘」不响应。
- 支持现有区服后缀（`日` / `国`），默认 CN；不提供套号/星级/职阶筛选。
- 输出：**一张 1080 宽的 2×2 立绘拼图**，不是四条消息：
  - 左上=第 1 立绘、右上=第 2 立绘；
  - 左下=第 3 立绘、右下=第 4（最终）立绘。

**原始立绘口径**

- 数据：`servant_card_entities` 的 `current_data/latest_data.art_urls`（`db.load_card_model` 按区服选，优先日服原版）。
- `art_urls` 目前是「4 张再临 + 全部灵衣」；**只取前 4 张**，灵衣/第 5 张起不展示，不按 URL 去重。
- **赠送四星**前 3 张相同、只有第 4 张变化时，仍按位置展示 4 张（不合并、不替换）。
- `<4` 张的边界：
  - 0 张（手工玛修 800100 的模型没有 `art_urls`）：按 `CharaGraph/{region}/{sid}/{sid}a@1.png`、`a@2`、`b@1`、`b@2` 生成 4 个候选 URL；下载失败/缺图用暗色占位，不拿同一张重复凑数。
  - 1~3 张（部分 NPC/兽）：有几张显示几张，其余格子显示「立绘暂缺」占位。
- **不新增数据表/契约字段**；不修改 `sync_cards_all.py` 的 `art_urls` 语义。
- 不使用 `fgo登录` 数据；不使用 `art_urls` 之外的立绘顺序。

**卡片版式（已确认）**

- 画布：参考附件，2×2 **全幅拼接**；每格 540 宽、按 512×724 比例（约 764 高），总高约 1528；2px 深色/金色细缝，不裁切立绘。
- 信息位置：**透明叠加在立绘底部**（无信息底板、无背景色；用文字阴影保证可读），不额外增加卡片高度：
  - **第三张立绘底部（左栏）**：职阶图标 → 星级图标 → 从者名 → `No.002` → 画师 → 声优；
  - **第四张立绘底部（右栏）**：数据来源 + 版权所有。
- 信息内容：
  - 职阶图标（按稀有度取金/银/铜职阶图标；统一由 `core/class_icons.py::icon_name` 取用，缺图/未知回退 `assets/cls_unknown.png`；`Beast*` 归一为 `beast`）；
  - 星级图标（复用 `core/stars.span` / `starN.png`；0★ 用 `★0` 文字或占位，不伪造星级图）；
  - 从者名；
  - `No.002`；
  - `画师 武内崇`；
  - `声优 川澄绫子`；
  - 右栏来源/版权。
- 页脚：`数据来源　fgo-wiki・Atlas Academy API　｜　版权所有　TYPE-MOON / FGO PROJECT`（放右栏单行小字）。
- 底图与文案：暗色/暗金从者卡语言；不引入新头像、不改变立绘原图比例；信息不压在立绘脸部。

**实现（已落地）**

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 模型 | `core/servant_art.py` | `build(servant_id, region)`：读 `load_card_model`，取 `art_urls[:4]`，补 0/1~3 张边界、No./星级/画师/声优/职阶/名称、区服；只读 |
| 渲染 | `core/servant_art_card.py` | `build_html` + `get_png`；用 `card.fetch.remote_images` 拉 4 张（缓存名含 URL 哈希，避免和 `art_<sid>.png` 冲突）；HTML 哈希缓存 `cards/art_*.img`；hd 图 >2MB/高 >3600 自动降 std |
| 模板 | `templates/servant_art_card.html` | 1080 宽 2×2 + 底部透明叠加两栏单行小字（左：职阶/星级/名称/No./画师/声优；右：来源/版权）；不改成 `servant_card_data.html` |
| 入口 | `commands/wiki_data.py::fgo_art` + `commands/search_routing.py::fgo_any` | 注册 `@sv.on_command("立绘")`；`fgo_any` 末尾识别 `立绘`；`fgo_servant` 支持尾部 `立绘`；`KNOWN_SUBCOMMANDS` 加 `立绘`；复用 `find_servants` / `_split_region` |
| 帮助 | `core/help_card.py` | 已补 `fgo立绘` 入口 |
| 测试 | `tests/test_servant_art.py`、`tests/test_servant_art_card.py` | 见下 |

- 独立实现，**不改** `card/fetch.py` 的既有 `_url_for`；用其公开的 `remote_images`/缓存目录。
- 不新增 `fgo.db` 表/字段；不改 `servant_card_entities` 的 `art_urls`。
- 缓存：`cards/art_<sid>_<hash>.img`；改模板/样式后按惯例清 `data/FGOUID/cards/*.img`。
- 五星从者的全部立绘（`art_urls`）已纳入素材预热 T1；四星/低星未预热立绘按需下载。

**验收 / 测试计划**

1. 数据模型：普通 5★（如阿尔托莉雅 100100）取前 4 张，第 5 张灵衣不出现；赠送四星（如 100300/活动四星）前 3 张重复仍保留 4 格；1 张/0 张（所罗门、玛修）走占位/补 URL，不伪造重复图。
2. 指令：`fgo立绘 蓝呆`、`fgo立绘 002`、`fgo立绘 阿尔托莉雅·潘德拉贡`、`fgo蓝呆立绘`、`fgo从者 蓝呆 立绘`、别名、同名默认本体、未找到、区服后缀均验证。
3. HTML：恰好 4 个 `img` 槽位/占位；位置顺序 1/2/3/4；左下信息含 `No.`、星级图、画师、声优、职阶图标；页脚来源存在；无未填占位符。
4. 回归：不改从者卡/技能/宝具/追加/职阶技能卡；`bash tools/test.sh` 全绿；`python3 tools/check_docs.py` 通过。
5. 实测：`ws_test.sh` 出图后检查 2×2 位置、信息可读、不裁切立绘；清 `cards/*.img` 后复测；另出赠送四星与所罗门边界图。

**已确认（2026-12-15）**

1. 信息位置：透明叠加在立绘底部（无底板/无背景色），第三张底部放职阶/星级/名称/No./画师/声优，第四张底部放来源/版权；
2. 职阶图标：左栏最左；
3. 0~3 张立绘：缺的格子用「立绘暂缺」占位；
4. 信息加入从者名。

### 6.9 特性与特攻（2026-12-15 已实现）

> 改前核对（2026-12-15）：`entities/traits/` 有 87 个特性页，`index.md` 有 26 处计数与文件不一致且没有生成脚本；`entities/tokou/特攻一览.md` 只看 189 人，按 MD 文本正则提取，会漏状态特攻/多目标写法，且没有 `万物特攻.md`、`data/traits.json`、`data/tokou.json`。因此先补上游契约，FGOUID 只读契约，不自行推断。
>
> 实现生成（2026-12-15）：特性 **89** 个 / **489** 位从者（新增 `混沌`、`中庸`）；特攻从者 **228**（CN 202 + JP-only 26），其中多重特攻 71、万物特攻 32；目标组 88；礼装 94 / 纹章 38。数字以当次 `data/artifacts_meta.json` / `data/tokou.json` 为准。

**上游 fgo-wiki（先行）**

| 层 | 文件 | 实现 |
|---|---|---|
| 特性生成 | `scripts/gen_trait_stats.py` | 从 raw 生成 `entities/traits/*` + `index.md` + `data/traits.json`；补齐 `混沌`/`中庸`；计数/成员/日服标记自检 |
| 特攻生成 | `scripts/gen_tokou_overview.py` | 改从技能（`skills`/`classPassive`/`appendPassive`）/宝具 `noblePhantasms` 的 `functions` 解析（NP 用 `TargetList`/`Target`、技能用 `upDamage*` 的 `tvals`/`ckOpIndv`）；生成 `特攻一览.md`、`万物特攻.md`、`data/tokou.json` |
| 万物特攻 | `overrides/tokou_universal.json` | 人工名单；写清从者/状态/技能宝具来源；脚本校验后生成，不自动推断 |
| 编排 | `scripts/sync_all.py` | 登记 traits/tokou 两个生成步骤，位于从者 canonical/契约之后；生成脚本各自更新 `artifacts_meta.json` |
| 契约 | `data/traits.json` / `data/tokou.json` | `schema_version=1`；字段见 fgo-wiki `rules/traits.md`、`rules/tokou.md`；不手改 |

**下游入库**

| 层 | 文件 / 表 | 说明 |
|---|---|---|
| 同步 | `tools/sync_traits.py` → `trait_entities(key, ord, name, aliases, kind, count, jp_only, data, built_at)` + `trait_meta(key, value)` | 读 `data/traits.json`，校验 `schema_version`；`data` 存完整 JSON（含 servants）；`trait_meta` 存 counts/generated_at |
| 同步 | `tools/sync_tokou.py` → `tokou_entities(id, collection_no, name, class, data, built_at)`、`tokou_targets(key, name, kind, count, data, built_at)` | 读 `data/tokou.json`，校验 `schema_version`；全量重建 |
| 编排 | `tools/sync_all.py::STEPS` | 在末尾加入素材掉落与从者素材需求步骤（共 23 步）；`test_data_contract.py` 同步登记契约与 `schema_version` 检查 |
| 模型 | `core/trait.py` | `index(include_hidden=False)`（73 个可见）、`hidden_count()`/`total_traits()`、`total_servants()`、`find(name_or_alias)`（`兽科`→魔兽型从者）、`parse_query`（返回 `(特性, 筛选键, 标签)`）、`format_index`、`format_members`；只读 DB |
| 模型 | `core/tokou.py` | `list_servants()`、`for_servant(sid)`、`categories()`、`find_category()`、`index_groups()`、`combo_groups()`、`format_index()`、`format_category_list()`、`format_targets()`、`group_sources`；只读 DB |
| 解析 | `core/parsing.py` | `parse_class_filter`、`class_filter_matches`、`split_class_filter`、`select_servants`；EX1/EX2/常规七骑与 100 位上限 |
| 渲染 | `core/trait_card.py` / `core/tokou_card.py` | `index_html/members_html`、`list_html/target_html`、`tokou_card.index_html` 与 `get_*_png`；从者条目为头像墙，`fetch_faces` 只取实际展示行；对象卡头像带头像职阶图标（按星级金/银/铜）、日服角标在左下角；HTML 哈希缓存 `trait_index_<hash>.img`、`trait_members_<hash>.img`、`tokou_index_<hash>.img`、`tokou_list_<hash>.img`、`tokou_target_<hash>.img` |

**指令与路由**

- `fgo特性`：固定指令（`on_fullmatch("特性")`）；无参数；无数据给文字提示；显示 73 个索引项并在副标题标注「16 个特性未展示」。
- `fgo从者特性 <特性> [职阶/分组]`：走既有 `fgo从者` 指令（`on_command("从者")`），在 `fgo_servant` 中识别 `特性` 前缀；`parse_class_filter`/`split_class_filter` 拆末尾职阶；按特性名/别名精确匹配（`兽科`→`魔兽型从者` 别名优先）；未知特性给「未收录特性」+ `fgo特性` 提示。
- `fgo<特性>特性从者 [职阶]`：`fgo_any` 在自由查询前用 `trait.parse_query` 解析，返回 `(特性, 筛选键, 标签)`；与 `fgo从者特性` 共用同一出图/提示。
- `fgo特攻`：`on_command("特攻")`，不带参数渲染特攻索引卡；带参数回用法提示。
- `fgo从者特攻 <类别> [职阶]`：走既有 `fgo从者` 指令，在 `fgo_servant` 中识别 `特攻` 前缀；先拆末尾职阶筛选，其余匹配特攻类别（名称/key/特性别名，如 `兽科`），渲染某类特攻从者卡。
- `fgo从者特攻对象 <从者> [类别]`：同一 `从者` 路由先识别 `特攻对象` 前缀；从者名复用 `find_servants`（编号优先、标点容错、内置/自定义别名），末尾可带类别名；万物从者直接回文字提示。
- `特性`、`特攻` 加入 `KNOWN_SUBCOMMANDS`，防止 `fgo_any` 重复响应；`fgo从者特性` / `fgo从者特攻` 走既有 `从者` 前缀，不新增独立 `on_command`；旧命令不再注册，命中旧写法时给迁移提示（`特性索引` 由 `fgo_any`，`特攻从者` 由 `fgo_tokou_list` 承接）。`HELP_TEXT` 与 `core/help_card.py` 已更新入口与 `[类别]` 参数。

**卡片版式（参照公共模板；不改个人数据卡）**

- 画布 1080 宽；外框/页眉/页脚/`.rule`/`.orn` 沿用公共暗金模板（`templates/trait_card.html` / `templates/tokou_card.html`）；页脚 `数据来源  fgo-wiki`；**不加个人数据时间**。
- **从者展示规则**（参考 `fgo羁绊加成 迦勒底之人`）：按职阶排序；职阶图标 + 中文职阶 + 数量占一行；段内头像墙 `100×100` + 底部名字覆盖层；`日服` 角标区分 CN/JP，`部`/`补` 角标保留；不再用纯文字 `名称(#No.)` 三列。
- 特性索引卡：标题「特性索引」；副标题「共 89 个特性 · 收录 489 位从者 · 16 个特性未展示」；正文 3 列 `特性名（别名）` + `N 人`（顺序以契约 `items` 为准，只列 73 个可见项）；无个人时间。
- 从者特性卡：标题「从者特性 · <特性名>」；副标题「N 位从者 · 按职阶」或「仅看 <职阶> · N 位 / 共 M 位」；按 `class_rank` 分节，段内头像墙；日服标 `日服`、部分形态标 `部`、Mooncell 补充标 `补`；默认最多 100 位，超过时正文顶部显示 `.warn` 提醒未展示完全与职阶筛选；按职阶筛选时顶部标明筛选范围与未展示数。
- 特攻索引卡：标题「特攻索引」；副标题「共 N 个特攻 · 收录 M 位特攻从者」；顶部索引条 `索引 0–9/A–G · H–N · O–T · U–Z · 万物`；每项显示类别名 + 拥有该特攻的从者数；`万物` 组列万物 + 状态目标（爱炎/魅惑/毒/灼伤…）。
- 某类特攻从者卡：标题「特攻从者 · <类别>」；副标题「N 位拥有该特攻的从者 · 按职阶」；按职阶分节、头像墙；头像角标 `日服`/`万物`/`多重`；最多 100 位；支持职阶筛选。
- 从者特攻对象卡：标题「从者特攻对象」；身份头（头像/名称/职阶图标/星级/No. + `多重特攻` 标签）；来源行；每个精确命中组合一节（`特攻从者--人类威胁，混沌，神性` 等，按重数从高到低），段内头像墙；头像左上角显示按星级着色的职阶图标（4/5★金、3★银、1/2★铜）、`日服` 角标位于左下角（名字条上方）；被省略的单重组合在最后一个头像后追加 `… 等 N 位` 虚线格。整卡默认最多 100 位，**只从单重组合（如混沌/神性单类）省略头像，二重/三重组合完整保留**；指定类别时显示该类别全部对象不截断。万物从者不画卡，文字回「X是万物特攻从者」。
- 超高/超大卡：展示条数超过 80 位时预估直接按 `std` 渲染（避免 HD→std 二次渲染），仍保留超 3600px / 2MB 的兜底；模板改动后清 `cards/*.img`。当前最多 100 位、不分页；过长时只加筛选，不加分页。

**数据流**

```text
fgo特性                        → trait.index() + hidden_count() → trait_card
fgo从者特性 <特性> [职阶]      → trait.find(name/alias) + select_servants → trait_card
fgo<特性>特性从者 [职阶]       → trait.parse_query() + trait.find/select_servants → trait_card
fgo特攻                          → tokou.categories() + tokou.index_groups → tokou_card.index_html
fgo从者特攻 <类别> [职阶]       → tokou.find_category + select_servants → tokou_card.list_html
fgo从者特攻对象 <从者> [类别]   → find_servants + tokou.combo_groups → tokou_card.target_html
```

**验收 / 测试计划**

1. 上游：`data/traits.json` 的 index/成员/计数与 `entities/traits` 完全一致；`data/tokou.json` 样本：
   Archetype：Earth（2300500）→ 混沌；迦摩（复仇者，1101100）→ 爱炎/魅惑且 `universal=true`；
   吉娜可·加里吉利（2300300）→ 秩序；紫式部（术，504200）→ 混沌/善/魔性且 `multiple=true`；
   千子村正（104900）→ 王（职阶技能）；Kazuradrop（1001800）→ 樱系列/职阶（职阶技能）；
   `fgo-wiki` 的 `gen_machine_data.py --check` 通过。
2. 入库：`trait_entities` 89 / `trait_meta` counts / `tokou_entities` 228 / `tokou_targets` 88（当次契约）一致；
   `schema_version` 不匹配时同步脚本失败；改契约后重跑 `FGO_WIKI=... python3 tools/sync_all.py`。
3. 指令：`fgo特性`（73 项 + 未展示 16 个；`魔兽型从者（兽科）` 标注）；`fgo从者特性 兽科`、`fgo兽科特性从者`（→ 魔兽型从者）、`fgo从者特性 兽科从者`（→ 兽科从者 60 位）、`fgo从者特性 龙`、`fgo从者特性 动物特性`；
   `fgo从者特性 人型`（前 100 位 + 未展示提醒）、`fgo从者特性 人型 剑`、`fgo从者特性 人型 常规七骑`、`fgo从者特性 人型 ex1`、`fgo从者特性 人型 ex2`、`fgo从者特性 人型 盾`、`fgo从者特性 人型 仇`；
   `fgo特攻`（索引 89 项 + 四段/万物分组）、`fgo从者特攻 魔性 ex1`、`fgo从者特攻 万物` 等；
   `fgo从者特攻对象 阿尔托莉雅·卡斯特`、`fgo从者特攻对象 阿尔托莉雅·卡斯特 混沌`、`fgo从者特攻对象 迦摩`；未知类别、未找到从者、同名默认本体、万物文字提示均有正确行为。
   旧指令（`fgo特性索引` / `fgo持有...` / `fgo特攻从者` / `fgo...特攻对象`）只回迁移提示，不再出图。
4. 卡片：按职阶分组、数量/标签正确；`人型`/`善`/紫式部多目标默认截到前 100 位并顶部显示未展示提醒；
   按职阶筛选后只展示命中职阶并顶部标明筛选范围；无未填占位符；文字降级与图片同源；改模板后清缓存复测。
   2026-12-15 头像墙改版实测示例（dpr=2）：特性索引 2192×3427 PNG；从者特性·龙 2192×4929 WebP。
   2026-12-16 起列表最多 100 位，>80 位预估 `std`；对象卡按精确组合分桶，整卡默认最多 100 位且只省略单重组合，带类别时全部展示；不分页。
5. 回归：不改从者卡/资料卡/立绘卡既有版式；`bash tools/test.sh` 全绿；
   `python3 tools/check_docs.py` 通过；实测用 `WS_GROUP=888888888` 的 `ws_test.sh`，
   前后清 `coreuser`/`coregroup` 的 `TestAdapter-%` 测试行。
6. 环境：不使用登录快照；不直连 Atlas/Mooncell；不手改 `data/*.json` 或 `fgo.db`。
7. 已加测试：`tests/test_traits.py`、`tests/test_tokou.py`、`tests/test_data_contract.py::test_traits_and_tokou_tables_loaded`；`tests/test_templates.py` 覆盖新模板占位符。


### 6.10 JP-only 从者中文试译（`CN_TL`，2026-12-16）

- **来源与分层**：fgo-wiki 对 30 位 JP-only 从者（JP raw 存在、CN raw 缺失）建立试译：
  官方国服 CN raw > `overrides/jp_servant_translations.json`（人工）> 翻译记忆/离线 AI 缓存
  `data/jp_translation_cache.json`（按 `jp_hash` 失效）> 日文回退。AI 只离线跑缓存，同步默认 `--no-ai`。
- **可搜索中文名**：上游 canonical 标题为 `# 中文译名｜日文原名`，`sync_from_wiki.py` 把中文译名写入
  `servant_entities.name_cn`，因此 `fgo从者 中文名` / `fgo从者技能 中文名` 等名称查询可直接命中；
  `cn_released` 仍为 0，`国服实装` 仍显示 ❌。正式名从 `aliases` 移除（`clean_aliases.py` 纳入 canonical 标题）。
- **模型与区域**：`load_card_model(id)` 默认读 `current_data` → JP-only 得到 `CN_TL`（`translated: true`，
  技能/宝具/追加技能/职阶技能和函数标签为中文，攻击/血量/NP 数值仍由原 JP raw functions 计算）；
  `load_card_model(id, "JP")` / 最新区域读 `latest_data`，返回 JP 原文且不带 `translated`。
  `CN_TL` 的 `_region` 设为 `JP`，确保头像/立绘/图标继续走 JP 桶，不产生 CN 404。
- **标识**：主从者卡、四类资料细分卡（图）在中文试译视图显示 `日服试译 · 非官方`，文字降级输出
  （`format_servant` / `servant_detail.format_text`）同样标注；JP 原文视图与官方 CN 视图不显示。
  官方 CN 实装后 `sync_cards_all` 的 `current_data` 自动切回 `CN`，下游页面不再使用试译模型。
- **输入输出与代码**：上游 `data/servant_cards.json` 的 `regions.CN_TL`（生成规则见 fgo-wiki `rules/jp_translation.md`）；`sync_cards_all.py` 落库；
  `core/db.py::load_card_model`、`card/build.py`、`card/templates/servant_card_data.html`、
  `core/servant_detail.py`、`core/servant_detail_card.py`、`templates/servant_detail_card.html`。
- **验证**：`tests/test_jp_translation.py` 覆盖默认 CN_TL、JP 原文、中文搜索、`cn_released=0`、
  current/latest 分离、卡/资料卡标识、官方 CN 不误用；实际出图用
  `FGO_WIKI=~/fgo-wiki bash tools/render_card.py 2501700` 与四类资料卡核对。
- **限制**：试译为日服先行版本的 AI/记忆库译文，不替代官方 CN；canonical 的资料/语音只保留 `### 日文` 原文段（不标中文），
  卡片羁绊礼装文本、`traits.json`/`tokou.json` 中的 JP-only 名称仍保持原文/人工补，后续可按需接入同一翻译解析器。

### 6.11 从者素材需求（公共版，2026-12-25）

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| wiki 契约 | `<wiki>/data/servant_materials.json`、`scripts/gen_servant_materials.py` | 三组 raw 素材阶段 + QP；逐字段 CN 优先/JP 回退；`schema_version=1`；示例 `106500` 灵基 QP 440 万、单技能 5440 万、`skill_count=3`、`append_skill_count=5` |
| 同步 | `tools/sync_servant_materials.py` | 校验 schema 后重建 `servant_materials(servant_id, skill_count, append_skill_count, data, synced_at)`；挂到 `sync_all.STEPS` |
| 模型 | `core/servant_material.py::build` | 读 `servant_materials` + `servant_entities`/`servant_cno` + `item_names`；生成四段、阶段/总计、QP、名称/图标/排序；可选 `holdings` 参数供个人版复用；公共版不传 |
| 卡片 | `core/servant_material_card.py`、`templates/servant_material_card.html` | 1080 暗金卡；128px 从者头像 + 顶部职阶图标；两列阶段网格 + QP 独立固定槽 + 固定素材图标（公共 30px/个人 42px）+ 主题深蓝总计面板与独立槽位；服务端 HTML 哈希缓存；文字降级 `format_text` |
| 入口 | `commands/wiki_data.py::fgo_servant`（`素材` 子路由）与 `commands/search_routing.py::fgo_any`（`素材` 后缀）| 精确式 `fgo从者素材 <从者>` 与后缀式 `fgo<从者>素材`；`fgo素材` 掉落查询不受影响 |
| 帮助 | `commands/runtime.py::HELP_TEXT`、`core/help_card.py` | 帮助卡加入公共素材入口（个人规划入口同时加入）|

- **数据流**：`fgo从者素材 领主洛格雷斯` → `fgo从者` 子路由解析 `素材` + 名称 → `find_servants` 命中 `106500` → `servant_material.build` 读 `servant_materials` → 卡片/文字；`fgo领主洛格雷斯素材` 走 `fgo_any` 后缀 → 同一构建与渲染。
- **服务端字段**：`data` 为 wiki 条目 JSON（`ascension`/`skill`/`append_skill` 各含 `region` 与 `stages`）；`skill_count`/`append_skill_count` 单独列便于汇总。
- **输出校验**：`core/servant_material.py::text` 与卡片同源；`tests/test_servant_material.py` 覆盖阶段/总计、QP、排序、缺数据、区域提示、名称回退、公共版不出现持股字段；`tests/test_servant_material_card.py` 覆盖四段标题、数值、页脚、模板占位符与图标占位、职阶图标替代文字、QP 独立槽/绿红、素材图标 30/42px 高度、个人版御主右侧布局与长从者名自适应。
- **手工**：先同步 DB，再清 `data/FGOUID/cards/*.img`，跑 `fgo从者素材 领主洛格雷斯` / `fgo领主洛格雷斯素材` 核对四段、QP 与 Mooncell；跑 `fgo素材 龙之牙` 确认旧掉落查询未受影响。

### 6.12 抽卡期望（公共版，2026-12-28）

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| wiki 契约 | `<wiki>/data/gacha_probability.json` | 全局概率/保底规则；`rules/gacha_probability.md`；`schema_version=2`（新增 `pity.history` 国服三阶段）；单 UP 概率、10 连=11 抽、当前 330 抽保底、福袋/友情点 |
| 同步 | `tools/sync_gacha_probability.py` | 校验 schema 与关键字段（含 `pity.history` 阶段）、写入 `gacha_probability(id=1, schema_version, verified_at, data, synced_at)`；挂到 `sync_all.STEPS`；缺文件/坏契约报错，不静默 |
| 模型 | `core/gacha_expectation.py` | 读 `gacha_probability`；计算 1~6 份（五星）或 1~10 份（四星）的分位、100%、期望抽数与全十连期望圣晶石；提供文字降级 `format_text`；不依赖登录快照 |
| 卡片 | `core/gacha_expectation_card.py`、`templates/gacha_expectation_card.html` | 1080 暗金表格式卡；标题/副标题/目标行；`{{BODY}}`/`{{NOTE}}`/`{{FOOT}}` 等占位符；HTML 哈希缓存；失败由入口降级文字 |
| 入口 | `commands/wiki_data.py::fgo_gacha_expectation` | `@sv.on_command("抽卡期望", block=True)`；参数解析 `五星/四星`；登记 `_HANDLER_ORDER` 且位于 `fgo_any` 前；`KNOWN_SUBCOMMANDS` 加 `抽卡期望` |
| 帮助 | `commands/runtime.py::HELP_TEXT`、`core/help_card.py` | 帮助卡 WIKI 查询组与文字帮助加入 `fgo抽卡期望 [四星]` |
| 测试 | `tests/test_gacha_expectation.py`、`tests/test_gacha_expectation_card.py` | 数值分位/期望/圣晶石、保底与无保底差异、参数解析、DB 缺失提示、注册顺序/帮助/路由、模板占位符/页脚/无个人时间 |

- **数据流**：`fgo抽卡期望 [四星]` → `gacha_expectation.build(rarity)` 读取 `gacha_probability.data` → 取单 UP 概率/330 阈值/十连口径 → 计算分位和期望 → 模型 dict → `gacha_expectation_card` → PNG；图片关闭/失败 → `format_text`。
- **验收样例（当前 wiki 契约）**：
  - 五星 N=1：分位 `14/36/87/173/287/330/330/330`，期望 `116.17` 抽，期望圣晶石约 `329.7`；
  - 五星 N=6：分位 `395/523/682/854/1017/1117/1307/1980`，期望 `697.04` 抽，期望圣晶石约 `1914.7`；
  - 四星 N=1：分位 `5/14/33/66/109/142/217/—`，期望 `47.62` 抽，期望圣晶石约 `144.1`；
  - 四星 N=10：分位 `298/369/461/566/674/745/890/—`，期望 `476.19` 抽，期望圣晶石约 `1312.3`。
- **异常**：`gacha_probability` 表/行缺失、JSON 损坏或 schema 不匹配 → 入口回「抽卡概率数据尚未同步……」；参数不认识 → 用法提示；不抛异常到用户侧。历史阶段由 `core/pity_history.py` 消费，用于年度 UP 单池校验。
- **缓存/手工**：`tools/deploy.sh` 清 `cards/*.img` 与根目录 `*.img`；手工验证前先保证 DB 已同步该表。

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| `FGO_WIKI` | `~/fgo-wiki` | wiki 仓路径 |
| `--check` | 关 | 只读对比，不写库 |
| `HTTP(S)_PROXY` | cron 内 7890 | wiki 拉取 |
| 状态文件 | `data/*_sync_state*.json` | 增量判断，时间戳不算新增 |

## 8. 验证

```bash
cd ~/fgo/FGOUID
FGO_WIKI=~/fgo-wiki python3 tools/sync_all.py          # 21/21
FGO_WIKI=~/fgo-wiki python3 tools/sync_all.py --check  # 只读对比
bash tools/test.sh                                              # 含契约门禁
```

新增资料细分卡验证：

> 职阶技能：wiki 重新生成 → `sync_cards_all.py` → `fgo从者职阶技能 蓝呆` / `fgo蓝呆职阶技能` / `fgo蓝呆 职阶技能` 出图核对；无数据从者给提示。

```bash
# 0) wiki 契约补 append_skills 后，重新生成 + 落库（数据存在，只是契约没解析）
cd ~/fgo-wiki && FGO_DEPS=~/fgo/.deps \
  python3 scripts/gen_servant_cards.py
cd ~/fgo/FGOUID && FGO_WIKI=~/fgo-wiki \
  python3 tools/sync_cards_all.py

# 1) 模型/条数/套号/占位符（不依赖渲染器）
../.venv/bin/python -m pytest -c tests/pytest.ini tests/test_servant_detail.py

# 2) 出图实测（先清缓存）
rm -f data/FGOUID/cards/*.img
SAVE_IMG=1 bash ~/fgo/tools/ws_test.sh 'fgo从者技能 玛修' 30
SAVE_IMG=1 bash ~/fgo/tools/ws_test.sh 'fgo从者技能 玛修 2' 30
SAVE_IMG=1 bash ~/fgo/tools/ws_test.sh 'fgo从者宝具 卫宫' 30
SAVE_IMG=1 bash ~/fgo/tools/ws_test.sh 'fgo从者追加技能 玛修' 30
```

手工核对：

```sql
SELECT COUNT(*) FROM servant_entities;        -- 489
SELECT COUNT(*) FROM servant_card_entities;   -- 489
SELECT COUNT(*) FROM craft_essences;          -- 2725
SELECT COUNT(*) FROM ce_details;              -- 2735
SELECT COUNT(*) FROM official_events;         -- 16（活动+维护）
SELECT COUNT(*) FROM official_gacha;          -- 12
```

### 8.1 V1 验收清单（出图前逐项勾）

- [ ] 页眉是 `FGOUID / 从者技能|从者宝具|从者追加技能`，右上 `No.xxx`，不是「从者资料」。
- [ ] 96×96 圆形头像与右侧三行垂直居中；不是被拉伸的矩形。
- [ ] 右侧三行顺序：职阶图标+★ → 名称 → 阵营+特性。
- [ ] 长名字已缩字号（44→22），仍超宽有 `…`，没有换行/溢出。
- [ ] 特性无「阵营/特性」标签、无金色、无背景块；左侧 2px 竖线；最多两行，超出 `…`。
- [ ] 追加技能词条按游戏原文（含 Lv.1 数值），不显示套数，无数值不出现空 `∅`。
- [ ] 信息模块与正文之间有 `.rule` 金线；正文结束有 `.orn` 金线+菱形。
- [ ] 页脚只显示「数据来源…｜版权所有…」，没有提示行/套数/指令。
- [ ] 超高卡（>3600px 或 hd PNG >2MB）自动降 `std` WebP。
- [ ] `bash tools/test.sh` 全绿；`python3 tools/check_docs.py` 通过；改模板后已清 `cards/*.img` 并实际出图核对。
- [ ] 从者素材公共版：`fgo从者素材 领主洛格雷斯` / `fgo领主洛格雷斯素材` 四段一致；`106500` 灵基 QP 440 万、技能 5440 万、总计 1.676 亿；`fgo素材 龙之牙` 旧掉落查询不受影响。

## 9. 已知限制与坑

- **官网公告只保留一年**：更早的活动/卡池只在旧 `events`/`gacha` 历史表里，不用于展示。
- **JP-only 试译范围**：资料/语音、羁绊礼装文本、特性/特攻索引中的 JP-only 名称未纳入首期试译；试译视图仅覆盖从者名、持有技能、宝具、追加技能、职阶技能与函数标签。人工覆盖优先且不随自动缓存被覆盖。
- 官网没写日期就存空，卡片显示「未知」，**不推算**。
- 旧 `events` 表来自 Atlas eventQuest，日期全空，只能给历史/归属用，不能拿来展示活动。
- `fgo.db` 随插件更新，非订阅用户不更新插件就看不到新公告数据。

- **全量重建会清空派生表**：`sync_from_wiki` 会 drop `ce_details`/`mystic_codes` 等，必须让 `sync_all` 跑完；单跑前先确认。
- 6 个 raw 校验失败从者（106400/205600/306100/505900/605200/1102100）：契约沿用上一版模型，raw 刷新后自动恢复。
- 不要手工跑 `sync_from_wiki + sync_cards_all` 补单个新从者：玛修手工卡/礼装详情会被重算，走定向流程（见 HANDOFF）。
- 礼装 `effect` 解析依赖 `- **效果**：` 行；新格式变化要同步改 `sync_from_wiki.py`。
- 卡池 ID 含日期+名称，国服/最新 ID 不同，不能按名称跨区合并。
- **当前 DB 是旧契约**：`data/fgo.db` 的 `np` 还没有 `modules`、也没有 `append_skills`；wiki `data/servant_cards.json` 里卫宫/太空伊什塔尔/玉兔的 `np.modules` 已存在。重跑 `sync_cards_all.py` 即可，不是代码 bug。
- **追加技能契约缺口**：wiki raw 的 `appendPassive` 已有数据，但 `scripts/servant_card_parser.py` 未解析进契约；本次在 wiki 侧补 `append_skills` 后重新生成。11 位可玩 NPC/Beast/所罗门 raw 无 `appendPassive` → 显示「无/未知」。
- 多套提示只在数据确实有多套时出现；数据缺失时按单套出图并在页脚说明，不假装有第 2 套。
- 职阶技能只读 `class_skills` 契约；契约缺字段时提示，不回落成追加技能/通用技能。职阶技能没有等级，任何 Lv./CD 文案都是错的；固定效果值只在能确认语义时显示，并嵌回描述句。
- raw `classPassive` 对复合类职阶技能（如逆光）只给子技能 ID，不是数值；必须展开 `raw/skills` 缓存，不能直接把 Value 当百分比。
- **特性/特攻先做上游再做下游**：特性索引/特攻清单一律由 fgo-wiki 脚本生成，不能为了赶进度在 FGOUID 里解析 MD/raw 或手改 `data/*.json`。
- **特性收录口径**：canonical 489 位含 JP 先行与不可获得/NPC；卡片头写「收录/命中从者数」，不要写「可召唤」。
- **特攻不代表必定生效**：状态特攻（魅惑/爱炎/灼伤等）要求敌人处于对应状态；就业内约定归入 `万物特攻` 的特殊分类只认 `overrides/tokou_universal.json`，不要按「状态特攻」自动推断。
- **目标集合边界**：`state`/`unknown`/活动场地类目标无固定从者名单，卡片显示说明；`servants=[]` 不当成「全是从者」。
- **长列表**：从者条目改为头像墙后高度更大；当前最多展示 100 位并支持职阶筛选（`常规七骑`/单职阶/`ex`/`ex1`/`ex2`），>80 位预估直接 `std`；实测示例 `从者特性·龙` 2192×4929 WebP；不分页，后续若嫌过长只加筛选，不加分页。
- **从者素材需求**：`skill` / `append_skill` 是单技能口径，不乘数量；`再临与技能总计` 按契约 `skill_count` 汇总但不含追加技能；追加数只展示提示，不参与总计。部分 NPC/玛修 raw 缺灵基素材，相关小节显示无数据，不补造。公共版不读登录快照，个人持有只在 `fgo从者素材规划` 中由 profile 模块叠加。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-28 | 抽卡期望脚注精简：补充满配硬币 900 需求与 6 份五星/10 份限定四星原因，删除常识性重复说明；同步测试 | 本次 |
| 2026-12-28 | 新增公共抽卡期望：`fgo抽卡期望`（默认五星）/`fgo抽卡期望 四星`；读 wiki `data/gacha_probability.json` 同步到 `gacha_probability`，计算 1~6/1~10 份分位、100%、期望抽数/圣晶石；表格卡 + 文字降级 + 帮助入口；不读快照 | 本次 |
| 2026-12-28 | 第 6 项：overrides 归属评估（ADR 0019）；`default_aliases_exceptions.json` 迁为 wiki `data/alias_exceptions.json` 契约，`fix_default_aliases.py` 改读契约；UP/卡池名/档期补录列为后续迁移候选 | 本次 |
| 2026-12-28 | 第 3 项：wiki 移除 `card-render/`、`assets/`、render_* 展示脚本与素材拉取工具，只保留数据/契约；`scripts/servant_card_parser.py` 承接从者卡解析（旧 `card-render/build_data.py`），`gen_servant_cards.py` 改引该解析器，FGOUID 不再依赖 wiki 渲染模块 | 本次 |
| 2026-12-28 | 第 4 项阶段 B：wiki 新增 `data/{servants_base,craft_essences,ce_details,mystic_codes}.json`；FGOUID `sync_from_wiki`/`sync_ce`/`sync_mystic` 改读契约，构建期工具不再直读 wiki `entities/`、`raw/`、`references/`，只读 `data/*.json` | 本次 |
| 2026-12-28 | 第 4 项阶段 A：wiki 新增 `data/{voices,bond_bonus,bondce,events_gacha}.json` 契约与 `gen_db_contracts.py`；`servant_cards.json` 增加 `art_urls` 与特殊从者 `skill_modules`/`np_variants`；FGOUID `sync_voice`/`sync_bond_bonus`/`sync_bondce`/`sync_from_wiki`(events_gacha)/`sync_cards_all` 改读契约，删除 `sync_gacha.py`/`sync_special_servants.py`，`make_class_icons`/`make_card_assets` 不再默认读 wiki raw/APK；基础从者/礼装/御主礼装 MD 与 raw 读取留待阶段 B | 本次 |
| 2026-12-28 | 每日同步拆分：fgo-wiki `scripts/daily_sync.py` 接管 wiki 同步+提交+推送（20:00；失败补偿 20:35/20:50/21:05/21:20）；FGOUID `tools/daily_sync.py` 只消费已发布 `main`（校验分支/干净/HEAD==origin/main，记录 `~/.config/fgouid/last_wiki_commit`），标准 20:30 + 21:00/21:30/22:00/22:30 补跑（含 wiki 新提交补拉）；FGOUID 移除 wiki 同步/提交/推送；新增 `fgo-wiki/scripts/test_daily_sync.py` | 本次 |
| 2026-12-28 | 移除遗留 `tools/update_ce.sh`（FGOUID 不再直连 Atlas/触发 wiki 生成；礼装更新统一走 fgo-wiki `scripts/sync_all.py`/`generate_ce.py`）；`tests/test_data_contract.py` 门禁扩展覆盖 `tools/*.sh` 并把官网 API 列入禁直连；同步 `DATA-SOURCES`/`ARCHITECTURE` §3.1 运行时例外与官网公告展示口径 | 本次 |
| 2026-12-28 | `daily_sync.py` 失败补偿：失败标记 + cron 定时 `--retry-if-failed` 自动补跑（20:30/21:00/21:30/22:00，最多 5 次）+ 告警日志/可选 webhook + 恢复通知；手工模式不触发；新增 `tests/test_daily_sync.py` | 本次 |
| 2026-12-28 | 官网公告抓取/清洗/写入迁到 fgo-wiki（`scripts/fetch_official_announcements.py` + `rules/official_announcements.md`）；FGOUID 删除 `tools/export_official.py`/`core/official.py`，`tools/sync_official.py` 只读 wiki 契约并校验 `schema_version=1`（缺失/坏契约失败）；`daily_sync` 去掉 ①.5 步 | 本次 |
| 2026-12-28 | 运行时 DB 更新调度：启动强制检查 + 20:00–20:40 发布窗口每 5 分钟 + 窗口外每小时兜底 + 失败 10/20/30 分钟退避；`manifest.json` 只比对 sha256，GitHub API 用 ETag 条件请求；不再每 6 小时轮询 | 本次 |
| 2026-12-28 | 共享 `core/hot_assets.py` 的档案固定资源清单改用道具 id 3（魔力棱镜，图标 URL `Items/7.png`），替换误用的 id 7；wiki 数据/卡片读取未变 | 本次 |
| 2026-12-27 | 移除旧 `tools/prune_db_history.sh`（保留 3 版 DB 的旧方案），更新文档指向 Release 流程 | 本次 |
| 2026-12-27 | wiki 变更检测覆盖完整 `data/`，避免仅契约时间戳变化时遗留脏树跳过同步 | 本次 |
| 2026-12-27 | 每日同步对 wiki 失败增加整轮 60s 后重试，单步重试上限 5 次 | 本次 |
| 2026-12-27 | 从者卡优先选已缓存立绘；发卡后后台按局部性预取同从者一张其它立绘；热点分档改为 T0 头像+道具图标、T1 技能+五星单张、T2 其余立绘；道具图标统一 URL 哈希缓存名 | 本次 |
| 2026-12-26 | 从者/礼装/御主衣服名称多命中统一默认项（同类型图鉴编号最小/本体，不再列候选）：`fgo从者`、资料细分、立绘、素材/素材规划、强化、特攻对象、礼装、御主衣服、羁绊礼装从者；礼装/御主衣服返回按默认顺序 | 本次 |
| 2026-12-26 | 宝具固定特攻数据修正：fgo-wiki `get_oc_values()` 在 Correction 全 0 时改取 `Value2`，宫本武藏（剑）NP「对〔他人格〕〔月之癌〕特攻」由误解析的 0% 修为 150%；重跑 `sync_cards_all` 落库，补资料卡显示回归测试 | 本次 |
| 2026-12-26 | 个人版首屏改版：御主信息从从者信息区上方移到右侧同排（68px 御主头像 + 名称/UID/区服 + 标签，金色竖分隔），移除独立御主行；从者名按剩余宽度自适应字号 | 本次 |
| 2026-12-26 | 素材卡改版为 QP 独立固定槽：素材取消按项数缩放，公共版图标 30px 对齐名称+数量两行、个人版 42px 对齐三行持有文字；QP 槽显示图标/数量/个人持有并按足够与否绿红；总计格同步固定尺寸 | 本次 |
| 2026-12-25 | 实机反馈修正：职阶图标移至顶部替代职阶文字并移除头像右下角圆底徽标；阶段网格间距 16px；2–5 项素材强制单行并按项数缩放图标；总计改为主题深蓝面板 + 金色顶线/徽标 + 独立槽位 | 本次 |
| 2026-12-25 | 从者素材卡视觉改版：新增 128px 从者头像 + 职阶徽标/区域标签；正文改为两列阶段网格、整行金色总计面板、素材格独立持有行；同步测试与预览 | 本次 |
| 2026-12-25 | 新增从者素材需求公共版：`fgo从者素材` / `fgo<从者>素材`；读 wiki `servant_materials.json`，四段（灵基再临/技能强化/再临与技能总计/追加技能强化）；单技能与总计口径、QP、排序、无数据和文字降级；见 5.3/6.11 | 本次 |
| 2026-12-25 | 共享 `commands/runtime.py` 新增羁绊户口从者反查分支，本模块行为未变 | 本次 |
| 2026-12-22 | 职阶图标统一：根 `assets/cls_*` 改用官方菱形徽章（**优先解包**：`tools/make_class_icons.py` 映射 `DownloadClassIconsAtlas` 的 15 职阶 × 金/银/铜切片生成 176px；fgo-wiki 转绘图特殊职阶掉色/镂空弃用）；`core/class_icons.py` 统一映射 `Beast*`/`BeastEresh`、`loreGrandCaster`、`U-OlgaMarie*`/UnBeast，全卡改用 helper；`card/assets` 第二套职阶图标与 `card/fetch` 别名移除；`cls_13` 不再冒充未知，未定位改独立问号占位 `cls_unknown.png`（解包暂无 unknown 切片，缺素材提醒补充） | 本次 |
| 2026-12-18 | 特殊从者展示修复：NP 标题只保留短标签（所长共用宝具不标阶段；长「战斗形象「…」」不再挤压折行），新增全宽 `.setbar` 套装/形态切换条替代旧 sethint，套号提示命令优先人工短别名（`fgo所长 2`）；`_form_label` 改短阶段标签；测试/文档同步 | 本次 |
| 2026-12-18 | 文档同步：资料卡模板行改「公共骨架（不引用 base_card.html）」 | 本次 |
| 2026-12-18 | 从者卡宝具名「首字裁切」经原字体字形比对，判定为 `skewX(-7deg)` 斜切效果而非裁切，未改 CSS；立绘卡叠加来源字 9→11px 提亮，#8E9CB0 页脚提亮 | 本次 |
| 2026-12-18 | 礼装卡效果区移入右侧信息列（与卡面并排，标题 44px）；资料卡/主从者卡 ∅ 虚线占位保留（撤销同批移除） | 本次 |
| 2026-12-18 | 资料卡/主从者卡无数值效果保留 ∅ 虚线占位（Mooncell 风格；短暂试行移除后按反馈回退）| 本次 |
| 2026-12-18 | 全卡标题统一 44px / 内边距 40px / bleed 40；从者资料卡名字自适应 44→22；从者立绘卡底部加渐变压暗条提升叠加字可读性；星级统一 17px（立绘卡/特攻对象卡去掉 12/15px 覆盖） | 本次 |
| 2026-12-18 | 特殊职阶/特性名展示中文化（`core/class_names.py`：Alterego→他人格、MoonCancer→月之癌、Pretender→伪装者、Beast→兽；查询 key 不变）；未核实 `id:10062` 目标不再进特攻索引 | 本次 |
| 2026-12-18 | 从者立绘卡/特攻对象卡星级改回统一 `STAR_PX=17`（去掉 12px/15px 单卡覆盖）| 本次 |
| 2026-12-08 | 建立模块文档（P0 骨架 → P1 填充）| f10fd0e |
| 2026-12-07 | 礼装单行化、日文名回填、无区服收尾 | 0f3a4c7 / a1704a8 |
| 2026-12-09 | 随活动/卡池官网公告重构核对（规则未变）| 本次 |
| 2026-12-10 | 新增从者资料细分卡（技能/宝具/追加技能）；wiki 契约补 `append_skills`，重跑 `sync_cards_all` 落库；已实测出图 | 75ce317 / f7799ed |
| 2026-12-10 | 资料卡头像缓存按从者区分、样式对齐从者卡；wiki 修复 NP 效果段错配（梅柳齐娜 NP1）；重同步 DB | ce830a73 / 69f84587 / 97719d0 / 97030ab / 84f5d6f |
| 2026-12-10 | 技能/宝具无数值词条补 ∅ / 固定值占位；取消 Lv.10 数值高亮 | 本次 |
| 2026-12-10 | 固定值词条取消高亮；技能等级移到技能名称后 | 本次 |
| 2026-12-10 | 资料卡信息头补阵营/特性，职阶改图标 | 本次 |
| 2026-12-10 | 资料卡改用 `base_card.html` 公共骨架；特性复用从者卡 `.traits-inline` | 本次 |
| 2026-12-10 | 信息头回归公共单栏：右上获取方式胶囊；移除画师/声优/获取信息块 | 本次 |
| 2026-12-10 | 公共页眉只放标题/副标题+获取方式；头像与阵营/特性移入从者信息块 | 本次 |
| 2026-12-10 | 页眉 h1 改为当前卡片名；移除从者资料副标题/三指令提示/获取方式胶囊 | 本次 |
| 2026-12-10 | 页眉按公共卡：眉题=卡片名，h1=从者名，右上=条数/套数统计 | 本次 |
| 2026-12-10 | 页眉 h1=卡片名；从者身份（头像+名字+职阶）合并在信息块，不再上下拆开 | 本次 |
| 2026-12-10 | 页眉按 RENDERING §5.1：眉题 15/h1 52/sub 17 + 右侧统计；阵营特性去掉背景块 | 本次 |
| 2026-12-10 | 从者信息模块按指定结构：顶行+No./头像+名称/职阶+★/右侧阵营特性/套数行/金色结束标 | 本次 |
| 2026-12-10 | 接回通用模板的 `.rule` 金线与 `.orn` 金线+菱形结束标 | 本次 |
| 2026-12-10 | 加回「持有技能」分节标题，套数紧跟在标题后 | 本次 |
| 2026-12-10 | 阵营/特性值内联到职阶+星级后，去重、去标签、去金色 | 本次 |
| 2026-12-10 | 头像放大到三行总高；职阶+★移到名称上方；特性单独一行 | 本次 |
| 2026-12-10 | 头像按比例裁剪不拉伸；特性最多两行，超出省略 | 本次 |
| 2026-12-10 | 头像改 96×96 圆形，与职阶/名称/特性垂直居中 | 本次 |
| 2026-12-10 | 追加技能 detail 的 Lv.1 数值改占位符，数值格标题改 Lv.1→Lv.10，去掉重复词条 | 本次 |
| 2026-12-10 | 追加技能 detail 恢复游戏原文（含 Lv.1 数值），去掉 Lv.1→Lv.10 标题 | 本次 |
| 2026-12-10 | 追加技能不显示套数；特性前导 ◇、行高 1.8、最多两行 | 本次 |
| 2026-12-10 | V1 收尾：特性改左侧竖线分组；长名字自适应；超高卡降 std；补视觉回归测试与验收清单 | 本次 |
| 2026-12-11 | 新增职阶技能：`classPassive` 解析进契约、`mode=class`、固定效果值嵌回描述句；过滤隐藏 function，展开子技能 ID；追加/职阶技能补日文名 | 本次 |
| 2026-12-15 | 记录从者卡 HP/ATK 排名方案（待确认）：数据源、区服/可获取范围、并列规则、模板与缓存影响、测试计划（ADR 0007） | 本次 |
| 2026-12-15 | 实现从者卡 HP/ATK 排名：JP 可获取 475 口径、职阶/全从者竞赛排名、简洁版每项一行带总数、不可获得显示 `-`；新增 `core/servant_rank.py`、模板/CSS、离线工具与测试 | 本次 |
| 2026-12-15 | 排名样式收敛为简洁版：每项一行 `职阶 x/y · 全从者 x/y`，去掉细线/标签层级/「第」 | 本次 |
| 2026-12-16 | 特性/特攻指令改版 + 头像墙：`fgo特性`/`fgo从者特性 <特性>`/`fgo<特性>特性从者`/`fgo特攻`/`fgo从者特攻 <从者>`；废弃旧指令；从者条目统一按 `fgo羁绊加成 迦勒底之人` 的头像墙展示，按职阶排序、名字覆盖层、日服/部/补角标 | 本次 |
| 2026-12-16 | 特攻索引改版：`fgo特攻` → 特攻类别索引（89 类：常规 + 万物组含状态目标，显示拥有该特攻的从者数）；`fgo从者特攻 <类别>` → 该类特攻从者（按职阶、多重标记、100 位）；`fgo从者特攻对象 <从者> [类别]` → 按精确命中组合分桶（三重/二重/一重不重复），整卡 100 位且只省略单重组合，指定类别全部展示；万物只回文字提示 | 本次 |
| 2026-12-16 | 特攻别名与对象卡优化：支持特性别名（`兽科`）；单重组合头像末尾加 `… 等 N 位` 提示；多重组合不再被截断；对象卡头像加按星级着色的职阶图标、日服角标挪到左下角 | 本次 |
| 2026-12-16 | `find_servants` 支持用户自定义从者别名（`user_aliases.json`，如 `汇呆`）；对象卡职阶图标按星级改金/银/铜；定版同步文档 | 本次 |
| 2026-12-16 | 特性索引隐藏 16 个常用项并标注未展示数；`兽科` 作为 `魔兽型从者` 别名；从者列表最多 100 位，支持 `常规七骑`/单职阶/`ex`/`ex1`（盾尺仇月癌）/`ex2`（丑伪外兽）筛选，顶部提示未展示完全；`fgo特攻` 改 `on_command` 支持职阶参数 | 本次 |
| 2026-12-17 | 新日服先行从者 306500/506100 接入 `CN_TL` 中文试译（30 位 JP-only）；修复日服 NP/星/HP 资源效果缺数值的通用解析，相关从者技能 MD/数据合同步补全，回归确认只补值不改旧值 | 本次 |
| 2026-12-16 | JP-only 中文试译：28 位 JP-only 从者接入 `regions.CN_TL` 兜底；中文译名/技能/宝具/追加/职阶技能可搜索展示，卡片与资料标「日服试译 · 非官方」；JP 原文/最新区域仍保留；官方 CN 存在时自动优先，`cn_released=0` 不变 | 本次 |
| 2026-12-15 | 特性/特攻上线后优化：>150 位列表预估直接 `std` 渲染，去掉特攻对象卡 60s 超时，避免大卡渲染失败降级文字 | 本次 |
| 2026-12-15 | 特性/特攻已实现：上游 `gen_trait_stats.py` / `gen_tokou_overview.py` 生成 89 特性 / 226 特攻从者 / 32 万物特攻，新增 `data/traits.json`、`data/tokou.json` 契约；下游 `sync_traits.py` / `sync_tokou.py`、`trait_entities` / `trait_meta` / `tokou_entities` / `tokou_targets`、四类卡与完整式/简化式指令；补 `tests/test_traits.py`、`tests/test_tokou.py`、契约测试与帮助入口 | 本次 |

## 11. 从者卡 HP/ATK 排名（已实现）

口径确认（2026-12-15，详见 [ADR 0007](../adr/0007-servant-stat-rank.md)）：

- 从者卡右侧 `.nums` 的 ATK / HP 数值下各加一行小字：
  `职阶 x/y · 全从者 x/y`；带总数（简洁版）。
- 排名只读 `servant_entities.atk_max/hp_max`，**全从者固定用 JP 可获取集合**
  （`gacha` 不含「不可获得」），当前 DB 475 位；CN 卡也用这 475 位，不按 CN 448 切。
- 职阶用同一 JP 可获取集合内的 `servant_class`；不可获得/NPC 不进分母。
- 数值不叠圣杯/芙芙；并列采用竞赛排名（1,2,2,4）；当前从者自己计入总数。
- 当前从者不可获得/不在表/缺数值时，卡面排名显示 **`-`**。
- 实现：`core/servant_rank.py::ranks_for`；`core/card.py::_attach_stat_ranks` 注入
  `model["stat_ranks"]`；`card/build.py::_rank_cell`、模板 `.rk`、离线
  `tools/render_card.py`；缓存 key 随 model 变化自动失效。
- 测试：`tests/test_servant_rank.py`、`tests/test_servant_card.py`。
| 2026-12-15 | 技能资料卡试点：头部右侧 ATK/HP + 简洁版职阶/全从者排名（JP 475，不可获得 `-`）；`STATS_MODES` 暂只开 `skills`，其余资料卡待确认后同步 | 本次 |
| 2026-12-15 | 版式确认后把 ATK/HP 排名同步到宝具、追加技能、职阶技能四张资料卡（`STATS_MODES` 全开） | 本次 |
| 2026-12-15 | 记录从者立绘方案（待确认）：fgo立绘/fgo<名>立绘、4 张原立绘 2×2、赠送四星重复保留、左下信息（No./星级/画师/声优/职阶图标）、职阶图标位置与占位边界；暂未改代码 | 本次 |
| 2026-12-15 | 实现从者立绘：`fgo立绘` / `fgo<名>立绘` / `fgo从者 <名> 立绘`；2×2 前 4 张原立绘、赠送四星重复保留、左下角信息含从者名/职阶/No./星级/画师/声优/来源；缺图占位；新增 `core/servant_art.py`、`core/servant_art_card.py`、模板与测试 | 本次 |
| 2026-12-15 | 立绘卡版式调整：取消左下叠加，改为底部两栏单行小字（第三张下：职阶/星级/名称/No./画师/声优；第四张下：来源/版权） | 本次 |
| 2026-12-15 | 立绘卡信息改为透明叠加（无底板/无背景色）：第三张底部职阶/星级/名称/No./画师/声优，第四张底部来源/版权；不分割卡片 | 本次 |
| 2026-12-18 | 资料/立绘/礼装/御主衣服页脚来源统一严格官方名与 `・` 分隔；页脚规则归并到 CARD-STYLE §〇 / RENDERING §5.1 | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/wiki_data.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | 共享 `commands/runtime.py` 的安全/异步/落盘修复，本模块行为未变 | 本次 |
| 2026-12-22 | 共享 `commands/runtime.py` 的 `usv_raw` 多副本合并修复（`core/usv.py`），本模块行为未变 | 本次 |
| 2026-12-29 | 共享 `commands/runtime.py` 登记账号密码网页登录 handler（`fgo_password_login`），登录同步支持无 bot；本模块行为未变 | 本次 |
| 2026-12-31 | 共享 `commands/runtime.py` 支持读取上一年度年卡；本模块行为未变 | 本次 |
| 2027-01-01 | 抽卡概率契约升级 schema v2：新增 `pity.history` 国服三阶段（无保底 / 单池1次 / 单池每330抽1个）；FGOUID 兼容旧 schema1 并新增 `core/pity_history.py` 供年度 UP 单池校验 | 本次 |
| 2027-01-02 | 共享文件仅同步字段语义注释（首次遭遇≠获得时间，runtime/account_card/year_rebuild），本模块业务行为未变 | 本次 |
| 2027-01-02 | 修复 wiki 自动同步：升级 fgo-api-types 至 2027.1.1.14.1.54，generate.py 为 Python 3.12 补 `Enum._add_alias_` 兼容垫片（校验 506200/JP 通过）；wiki 补跑窗口移到 20:35/20:50/21:05/21:20，重跑每日同步并发布数据 | 本次 |

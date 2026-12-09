---
module: wiki-data
title: wiki 数据与卡片
status: stable
updated: 2026-12-09
code: [tools/sync_all.py, tools/sync_from_wiki.py, tools/sync_cards_all.py, tools/sync_ce.py, tools/daily_sync.py, data/manual_servant_cards.json, core/card.py, core/ce_card.py, core/mystic_card.py, core/strengthen_card.py]
tests: [tests/test_sync_all.py, tests/test_data_contract.py, tests/test_servant_card.py, tests/test_ce_card.py, tests/test_official.py]
depends: []
---

# wiki 数据与卡片

## 0. 30 秒摘要

- 是什么：把 **fgo-wiki（唯一机器数据基准）** 同步成 FGOUID 的 `data/fgo.db`（**只读**，随插件更新）。
- 给谁用：所有卡片/查询的底座；用户不直接看到。
- 关键文件：`tools/sync_all.py`（编排）、`tools/sync_from_wiki.py`（从者/礼装/活动/卡池/别名）、
  `tools/sync_cards_all.py`（从者卡模型）、`tools/sync_ce.py`（礼装详情）、`tools/daily_sync.py`（每日自动同步）。
- **不要做**：运行期写 `data/fgo.db`；构建期直连 Atlas/Mooncell；让 CN/JP 目录复活。
  活动/卡池只用官网公告，不用 Atlas/Mooncell 的预估数据。
  把 `fgo待强化` 当个人数据（它是公共 wiki 清单，不读登录快照）。

## 0.1 数据来源边界（本模块 = 公共 wiki）

本模块所有查询/卡片只读 `data/fgo.db` + 本地素材，**不读登录快照**。
`fgo待强化` 是“国服未开的强化清单”，不是“我的从者还差什么强化”；不要给它加个人数据时间。

## 0.2 覆盖指令

wiki 实体卡的查询/展示都属于本模块（渲染技术细节见 [`../RENDERING.md`](../RENDERING.md)）：

| 指令 | 别名 | 说明 | 代码 |
|---|---|---|---|
| `fgo从者 <名/编号>` | — | 从者卡（技能/宝具/灵基/多套）| `core/card.py`、`card/` |
| `fgo礼装 <名/编号>` | — | 概念礼装卡 | `core/ce_card.py` |
| `fgo御主衣服 <名>` | — | 御主礼装卡 | `core/mystic_card.py` |
| `fgo待强化` | 强化列表、强化待办 | 国服未开的强化清单 | `core/strengthen_card.py` |
| `fgo强化 <名>` | 强化详情 | 某从者强化细则 | `core/strengthen_card.py` |
| `fgo羁绊礼装` | 羁绊礼装从者 | 从者 ↔ 羁绊礼装对照（`bond_ce`）| `__init__.py::fgo_bond_ce` |

> 只做“wiki 实体 → 卡片”；用户账号数据卡片（个人数据/抽卡记录/数据汇总）不在这里。
> `fgo待强化` 属于本模块的公共 wiki 清单，不是个人数据。

## 1. 需求背景与目标

- 问题：游戏接口只给“当前快照”，历史/图鉴/未来档期都要靠 wiki 整理；插件不能每次查询都联网。
- 目标：
  1. 运行期零 wiki、零外网依赖，只读本地 `fgo.db`。
  2. 每日自动跟进新从者/礼装/活动/卡池，失败可回滚、不部署半截数据。
  3. 同一实体只存一份（无区服副本），进度单独标。
- 非目标：在 FGOUID 里解析 MD/爬 Mooncell（都在 wiki 仓完成）。

## 2. 前置知识

- canonical 单文件：`entities/servants/<id>.md`、`entities/craft-essences/<id>.md`、`entities/events/<id>.md`、
  `entities/gacha/<id>.md`；中文/日文是字段，`国服实装` 是进度。
- 契约文件：`data/servant_cards.json`（schema_version=1，`items[id].regions.CN/JP`）、
  `data/progress.json`（`cn_progress` 日期）、`data/servant_cno.json`、`data/alias_map.json`、
  `data/ce_names.json`、`data/ce_names_jp.json`、`data/strengthenings.json` 等。
- 手工卡：玛修 800100 不自动解析，模型在 `data/manual_servant_cards.json`，同步时注入。
- 详见 [`../DATA-SOURCES.md`](../DATA-SOURCES.md)、[`../WIKI-FIRST.md`](../WIKI-FIRST.md)。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| canonical MD | `<wiki>/entities/{servants,craft-essences,events,gacha}/*.md` | 人类可读 + 机器解析 |
| 机器契约 JSON | `<wiki>/data/*.json` | 优先于 MD 解析（schema_version 校验）|
| 官网公告数据 | `<wiki>/data/official_announcements.json` | 活动/卡池；导出时合并旧数据、保留 365 天 |
| raw 抓取 | `<wiki>/raw/**` | 卡面/图标/详情兜底（如 `ce_details`）|
| 环境 | `FGO_WIKI` | wiki 仓库路径，默认 `~/fgo-wiki` |

## 4. 输出

| 输出 | 位置 | 说明 |
|---|---|---|
| 从者主数据 | `servant_entities`（487，单行 + `cn_released`）| 名称/职阶/星级/属性/特性/卡池/进度 |
| **官网活动** | `official_events` | 官网公告清洗后的活动（title/start/end/kind/url）|
| **官网卡池** | `official_gacha` | 官网公告清洗后的卡池（title/start/end/banner）|
| 从者卡模型 | `servant_card_entities`（487，`current_data`/`latest_data`）| zlib JSON；含 `art_urls`（四再临+灵衣，来自 raw），玛修手工注入 |
| 礼装 | `craft_essences`（2723，单行 `name`/`name_jp`/`cn_released`）| 同 ID 一行 |
| 礼装详情 | `ce_details`（2733，单行）| 卡面/效果/解说，国服优先、日服补空 |
| 活动/卡池（旧）| `events` / `gacha` / `gacha_names` | 保留给抽卡记录/历史归属，**不再用于活动/卡池展示** |
| 别名/派生 | `aliases`（仅真实别名，一别名一条目）、`servant_cno`、`bond_ce`、`bond_bonus*`、`svt_ascension`、`svt_strengthening`、`quest_names`、`shop_names`、`mystic_codes`、`craft_essences`… | 由各 sync 脚本写入 |

## 5. 核心规则

1. **wiki 是唯一机器数据源**：构建期从 wiki 产物构建；活动/卡池额外抓官网公告清洗，不直连 Atlas/Mooncell 取展示数据（`tests/test_data_contract.py` 门禁）。
2. **单文件、无区服**：同一实体一份 MD；中文/日文是字段，国服实装是 `cn_released`。
3. **契约优先**：有 `data/*.json` 的（从者卡/图鉴编号/强化/关卡/商店/卡池 ID/羁绊）只读契约并校验 `schema_version`。
4. **顺序有依赖**：基础表（从者/礼装/卡池）先落，派生表（别名/羁绊/关卡）后算；见 `sync_all.STEPS`。
5. **手工数据不可覆盖**：玛修 800100 从 `manual_servant_cards.json` 注入；全量重建后 `forms` 必须仍为 3。
6. **失败回滚**：`daily_sync.py` 落库前备份 `fgo.db`；校验不过（CN 从者数/五星分母/卡片数/玛修 forms）→ 回滚、不部署。
7. **NO.id 不是别名**：等于自身图鉴编号的纯数字别名在同步时丢弃（见 alias 模块）。
8. **活动/卡池只认官网公告**：`official_events` / `official_gacha` 由 wiki 清洗后的公告数据生成，
   只保留最近一年；不写 Atlas/Mooncell 的预估/日服数据。
9. **`fgo.db` 运行期只读**：机器人自己的状态写 `data/FGOUID/fgouid.db`，不写 `fgo.db`。

## 6. 实现方案

### 6.1 编排 `tools/sync_all.py`

`STEPS` 顺序（19 步，2026-12）：

| # | 脚本 | 写入表 |
|---|---|---|
| 1 | `sync_from_wiki.py` | `servant_entities`、`craft_essences`、`events`、`gacha`、`aliases`、`item_names` |
| 1.1 | `sync_official.py` | `official_events` / `official_gacha`（官网公告，最近一年）|
| 2 | `sync_quests.py` | `quest_names` |
| 3 | `sync_shops.py` | `shop_names` |
| 4 | `sync_gacha.py` | 回填 `gacha`（banner/UP）|
| 5 | `sync_gacha_ids.py` | `gacha_names` |
| 5.1 | `sync_official.py` | `official_events` / `official_gacha`（官网公告，保留 1 年）|
| 6 | `sync_cards_all.py` | `servant_card_entities` |
| 7 | `sync_mystic.py` | `mystic_codes` |
| 8 | `sync_ce.py` | `ce_details` |
| 9 | `sync_ce_names.py` | `ce_names` |
| 10 | `sync_servant_cno.py` | `servant_cno` |
| 11 | `sync_bond_ce.py` | `bond_ce` |
| 12 | `sync_bond_bonus.py` | `bond_bonus` |
| 13 | `sync_voice.py` | `svt_voice` |
| 14 | `fix_default_aliases.py` | 修正 `aliases` 指向 |
| 15 | `sync_ascension.py` | `svt_ascension` |
| 16 | `sync_strengthenings.py` | `svt_strengthening` |
| 17 | `sync_bond_bonus_svt.py` | `bond_bonus_svt` |
| 18 | `verify_bond_bonus.py` | 校正 `bond_bonus` 服务器/译名 |

- `--check` 只读库对比条数；传关键词只跑匹配步骤。
- 每步统计前后行数，失败汇总但不静默。

### 6.2 `sync_from_wiki.py`

- 从者：解析 canonical MD → `servant_entities`；别名写 `aliases`（正式名不写、纯数字等于自身 cno 的跳过）。
- 礼装：单行 `craft_essences`；效果取「中文（未实装取日文）」；日文名优先 `data/ce_names_jp.json`（canonical 已回填）。
- 立绘：`sync_cards_all` 从 wiki raw 的 `extraAssets.charaGraph` 读 `art_urls`；
  礼装 `ce_details.art_url` 写日服原版路径，运行期下载失败回退国服。
- 活动/卡池：按 ID 各存一份（ID 本身不同，不跨区合并）；活动档期分国服/最新两列。
- 同时重建 `aliases` 表：只写 `alias_map.json` 里真正的别名（不含正式名），
  清理规则见 `<wiki>/scripts/clean_aliases.py`（正式名/拼音/歧义 → 删除或指向本体）。

### 6.3 `sync_cards_all.py`

- 读 `data/servant_cards.json`（schema_version=1），一项含 CN/JP 两个投影。
- 写单行 `servant_card_entities(id, current_data, latest_data, built_at)`；缺一边互相回退由读取层处理。
- 玛修 800100 跳过契约，从 `data/manual_servant_cards.json` 注入。
- 旧 `sync_cards.py` / `sync_cards_jp.py` 已退役为转调包装。

### 6.4 `sync_ce.py`

- 读 `raw/craft-essences/{CN,JP}/*.json`；国服先读、日服只补空字段；同一 ID 一行。
- 效果文本清洗 `[servantName id](职阶)`；解说去掉 MD 页脚。
- 每次重建 `ce_details`（派生数据，可重算）。

### 6.5 每日自动同步 `tools/daily_sync.py`（cron 20:00）

1. wiki `scripts/sync_all.py`（增量拉取 → 生成 canonical/契约）
2. FGOUID `tools/export_official.py`（官网公告 → wiki `data/official_announcements.json`；与旧文件合并、按 365 天裁剪）
3. FGOUID `tools/sync_all.py`（含 `sync_official.py` → `fgo.db`）
4. 校验（从者/五星/卡片/玛修/官网活动与卡池非空）→ 提交两仓 → push origin+server → 服务器 reset（**不重启容器**）
- cron 无代理变量：脚本内补 `HTTP(S)_PROXY=127.0.0.1:7890`。

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| `FGO_WIKI` | `~/fgo-wiki` | wiki 仓路径 |
| `--check` | 关 | 只读对比，不写库 |
| `HTTP(S)_PROXY` | cron 内 7890 | wiki 拉取 |
| 状态文件 | `data/*_sync_state*.json` | 增量判断，时间戳不算新增 |

## 8. 验证

```bash
cd /home/user/fgo/FGOUID
FGO_WIKI=/home/user/fgo-wiki python3 tools/sync_all.py          # 19/19
FGO_WIKI=/home/user/fgo-wiki python3 tools/sync_all.py --check  # 只读对比
bash tools/test.sh                                              # 含契约门禁
```

手工核对：

```sql
SELECT COUNT(*) FROM servant_entities;        -- 487
SELECT COUNT(*) FROM servant_card_entities;   -- 487
SELECT COUNT(*) FROM craft_essences;          -- 2723
SELECT COUNT(*) FROM ce_details;              -- 2733
SELECT COUNT(*) FROM official_events;         -- 16（活动+维护）
SELECT COUNT(*) FROM official_gacha;          -- 12
```

## 9. 已知限制与坑

- **官网公告只保留一年**：更早的活动/卡池只在旧 `events`/`gacha` 历史表里，不用于展示。
- 官网没写日期就存空，卡片显示「未知」，**不推算**。
- 旧 `events` 表来自 Atlas eventQuest，日期全空，只能给历史/归属用，不能拿来展示活动。
- `fgo.db` 随插件更新，非订阅用户不更新插件就看不到新公告数据。

- **全量重建会清空派生表**：`sync_from_wiki` 会 drop `ce_details`/`mystic_codes` 等，必须让 `sync_all` 跑完；单跑前先确认。
- 6 个 raw 校验失败从者（106400/205600/306100/505900/605200/1102100）：契约沿用上一版模型，raw 刷新后自动恢复。
- 不要手工跑 `sync_from_wiki + sync_cards_all` 补单个新从者：玛修手工卡/礼装详情会被重算，走定向流程（见 HANDOFF）。
- 礼装 `effect` 解析依赖 `- **效果**：` 行；新格式变化要同步改 `sync_from_wiki.py`。
- 卡池 ID 含日期+名称，国服/最新 ID 不同，不能按名称跨区合并。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-08 | 建立模块文档（P0 骨架 → P1 填充）| f10fd0e |
| 2026-12-07 | 礼装单行化、日文名回填、无区服收尾 | 0f3a4c7 / a1704a8 |
| 2026-12-09 | 随活动/卡池官网公告重构核对（规则未变）| 本次 |

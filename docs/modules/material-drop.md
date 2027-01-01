---
module: material-drop
title: 素材掉落与刷本推荐
status: stable
updated: 2027-01-02
code: [commands/material_drop.py, core/item_icons.py, core/material_drop.py, core/material_drop_card.py, templates/material_drop_card.html, tools/sync_material_drops.py, core/help_card.py, commands/runtime.py]
tests: [tests/test_material_drop.py, tests/test_material_drop_card.py, tests/test_sync_all.py, tests/test_data_contract.py, tests/test_footer_sources.py, tests/test_help_card.py]
depends: [wiki-data]
---

# 素材掉落与刷本推荐

## 0. 30 秒摘要

- 是什么：按素材名查询「去哪刷效率高」，按范围给出最多 5 个效率最高的副本；公共 wiki 能力，不读登录快照。
- 给谁用：需要刷从者灵基/技能强化素材的玩家；活动玩家可按推荐等级找最高等级本。
- 覆盖指令：`fgo素材 <素材名>`（别名 `fgo刷素材 <素材名>`）。
  - 范围词默认 `常驻`；可选 `活动` / `全部`，支持后缀或前缀（如 `fgo素材 龙之牙 活动`、`fgo素材 活动 龙之牙`）；`活动本` 同 `活动`。
  - `常驻` = 普通自由本 / 白纸化地球 / 常驻冠位戴冠战；`活动` = 日服最近一年（含当前/未来）限时活动本，作为国服未来一年排期参考；`全部` = 常驻 + 近一年活动混排。
- 数据来源：fgo-wiki `data/material_drops.json`（Atlas Academy API 日服副本掉落样本、CN/JP 道具名、CN 地图地点、推荐等级、道具排序元数据）；运行期只读 `fgo.db`，图标按需从 Atlas CDN 取。
- **数据基准**：日服副本玩家样本估算，**不是官方概率，也不是国服实时活动数据**；活动名/日期是 JP 原文与 JP 时间，作为国服未来一年排期参考。
- 收录范围：普通常驻自由本 + **白纸化地球常驻自由本** + **常驻冠位戴冠战（冠位研鑽戦）** + **日服最近一年（含当前/未来）限时活动本**。活动按生成时刻 365 天窗口滚动；更早历史活动、永久主线/幕间、冠位名代战不在范围。
- 素材名翻译：国服已有该素材时展示 Atlas CN 物品名；国服没有的日服素材回退日文名并标「日服素材」。
- **可刷取过滤**：只允许查询在收录副本（含近一年活动本）掉落中出现的道具；圣晶石、圣杯、传承结晶等不出现在掉落表的道具直接提示「不可刷取素材」，不提供空卡。
- 数据表：`material_drop_quests`（素材→关卡效率索引，含 `category`/`spot_cn`/`enemies`/`recommend_lv`/`event_name_jp`/`event_start_at`/`event_end_at`），`item_names`（CN 名称优先、type/icon/farmable、`background`/`drop_priority`/`priority` 排序元数据）。
- 关键文件：`core/material_drop.py`、`core/material_drop_card.py`、`templates/material_drop_card.html`、`tools/sync_material_drops.py`。

## 0.1 数据来源边界

- 读登录快照：**否**。
- 公共 wiki：是（只读 `data/fgo.db` 与本地素材；主素材/其他掉落图标运行时从 Atlas CDN 取并缓存）。
- 本模块覆盖指令：
  - `fgo素材 <素材名> [常驻|活动|全部]` / `fgo刷素材 <素材名> [常驻|活动|全部]`

## 1. 需求背景与目标

- 问题：从者强化素材卡只告诉玩家缺什么，不告诉玩家去哪刷；Atlas API 没有「素材 → 副本」反向查询接口，也不能把所有 quest phase 在运行时爬一遍。
- 目标（可验证）：
  1. 输入素材名后离线返回该素材的高效率副本；默认 Top 5。
  2. 副本范围覆盖普通常驻自由本、白纸化地球常驻自由本、常驻冠位戴冠战（冠位研鑽戦）以及日服最近一年（含当前/未来）限时活动本，并标注类别。
  3. 以 `expected_per_run = drop_expected × num` 计算期望，按 `AP / 期望数量` 升序排序。
  4. 展示副本名、推荐等级、章节/地点、AP 成本、预计 AP/个、平均每次获得数量、样本次数；同时展示逐面敌人名称+血量、其他掉落素材名称+图标（按 `fgo阵容配置` 同一掉落展示顺序）。
  5. 素材名称按 Atlas CN 物品名显示；CN 未实装/未收录的素材回退 JP 名并标「日服素材」；关卡/地图地点优先 CN，CN 缺失回退 JP。
  6. 只查询允许刷取的素材：圣晶石、圣杯、传承结晶等不可刷取道具给出明确拒绝提示，不出空 Top 5。
  7. 卡片/文字输出一致；渲染失败或无图设置时降级文字；无数据不编造。
- 非目标：
  - 不查询超过 365 天的历史活动、主线、修炼场或活动商店；`活动`/`全部` 仅收录生成时刻近一年（含当前/未来）的日服限时活动本，并明确标注为日服参考，不能用 JP 活动数据冒充 CN 当前活动。
  - 不提供实时官方掉率、不计算活动兑换效率、不展示敌方技能/等级/特性。
  - 不在素材卡里修改现有从者卡布局；独立指令入口。

## 2. 前置知识

- 掉落样本口径：Atlas `NiceQuestPhase.drops[]` 的 `dropExpected = dropCount / runs`；`num` 是单次掉落数量档位；实际每次期望数量为 `dropExpected × num`。
- 参考区服：JP。`/nice/CN/quest/...` 当前 `drops=[]`（没有敌人和掉落样本），不能用 CN 数据做掉率排序；同一副本 ID 的 JP 样本作为参考。
- 名称口径：`data/material_drops.json.items` 的 `name` 优先取 Atlas CN `nice_item` 名称，CN 不存在时取 JP 名并记录 `name_region=JP`。已有 `quest_names` 表提供国服关卡名/章节，展示时优先使用。
- 敌人口径：`data/material_drops.json.quests[].enemies` 从 JP nice phase 的 `stages[].enemies[]` 提取，按 wave 保存 `{name, hp}`（名称为 JP 原文）；CN phase 的敌人/掉落为空，因此无法提供 CN 敌人名。
- 推荐等级口径：`quests[].recommend_lv` 取 JP nice phase 的 `recommendLv` 原文（如 `90++`、`90★★`、`90+`），缺失为空字符串；展示在标题行，不参与效率排序。
- 活动口径：`category="event"` 收录生成时刻满足 `endedAt >= now - 365×86400`（且非永久哨兵）的日服限时活动；带 `event_name_jp`（`basic_event.name`）和 `event_start_at`/`event_end_at`（Unix 时间戳，消费端按 JP 时间显示日期）。非活动 quest 这三个字段为空/0。
- 可刷取口径：`items[].farmable` 在生成器确定全部收录副本（常驻三类 + 近一年活动）后计算：出现在任一收录副本 `drops` 中即 `true`，否则 `false`。FGOUID 查询时只接受 `farmable=1` 的道具；不维护人工黑名单。
- 其他掉落排序口径：与 `fgo阵容配置`（`core/quest_config_card.py` 的 `DROP_CATEGORY_ORDER` / `_drop_category`）保持同一分类顺序：**特殊道具（苹果 / 兽之足迹）→ 金素材 → 银素材 → 铜素材 → 秘石 → 魔石 → 辉石 → 金棋子（金像等）→ 银棋子（银棋等）→ 5★/4★/3★狗粮 → 其他 → 量子**；同分类按道具 `dropPriority` 降序、`priority` 降序。素材卡其他掉落只收 `skillLvUp`/`tdLvUp` 并排除查询素材与 QP，因此实际主要出现 金/银/铜素材、秘石/魔石/辉石、金/银棋子、其他。分类由 `type`、名称关键词（`金像/金棋`、`银棋/银像`、`秘石/魔石/辉石`）与 `background` 决定；所需元数据在契约 `items[].background/drop_priority/priority`，同步到 `item_names`。
- 图标口径：主素材与其他掉落图标 URL 来自契约 `items[].icon`（`item_names.icon`）；首次渲染按统一缓存名 `item_<sha1(url)[:12]>.png`（`core/item_icons.py`）从 Atlas CDN 拉取复用，与其它卡共享缓存。主图标失败显示占位，其他掉落图标失败降级为无图标名称。
- 依赖模块：wiki-data（`quest_names`、数据同步契约）；见 [`wiki-data.md`](wiki-data.md)。

## 3. 输入

| 输入 | 来源 | 格式 / 示例 | 校验 |
|---|---|---|---|
| 素材名 + 范围 | 用户 | `fgo素材 龙之牙`（默认常驻）；`fgo素材 龙之牙 活动` / `fgo素材 活动 龙之牙`；`fgo素材 龙之牙 全部`；`fgo刷素材 凶骨`；支持国服名和日文名 | 空参数给用法；精确匹配优先，其次包含匹配；只返回 `farmable=1` 的候选；非刷取道具给明确提示；范围词仅识别 `常驻`/`自由`/`常驻自由本`/`活动`/`活动本`/`全部`（可前/后缀，只解析一个） |
| 素材掉落契约 | fgo-wiki `data/material_drops.json` | `schema_version=1`；`items`（含 `background/drop_priority/priority/started_at/ended_at`）+ `quests`（`category`/`enemies`/`spot_cn`/`recommend_lv`/event 字段/farmable） | `tools/sync_material_drops.py` 校验 schema；缺失/异常不同步 |
| 道具名/类型/图标/可刷取/排序/起止时间 | 同上 `items` | `id/name/name_jp/name_region/type/icon/background/drop_priority/priority/started_at/ended_at/farmable` | 同步写 `item_names`（`started_at/ended_at` 供我的道具过滤到期） |
| 关卡名叠层 | `fgo.db.quest_names` | 按 quest_id 取 CN 关卡名/章节；没有则回落契约中的 JP 名 | 运行期只读，不访问 wiki |
| 掉落索引 | `fgo.db.material_drop_quests` | 每行一个 (item_id, quest_id, phase, num) 的期望掉落，含 category/enemies/spot_cn/recommend_lv/event 字段 | 查询 `runs` 与 `drop_expected` |

## 4. 输出规则（定版）

### 4.1 输出路由与异常

1. **空参数**：直接回用法文字，不出图。
2. **素材解析**：先按 CN 名/JP 名归一化精确匹配，无精确命中再包含匹配；只返回 `farmable=1` 的候选。
3. **多个候选**：返回候选列表（最多 8 条，含日文名差异）；超过 8 条补 `……还有 N 个，加关键词再查`。
4. **不可刷取**：若未命中可刷取素材但命中不可刷取道具（如圣晶石、圣杯、传承结晶），返回「不是可刷取素材」提示并说明只支持常驻或近一年活动副本；不出空卡。
5. **未找到 / 数据不可用**：返回明确文字提示，不编造数据。
6. **默认常驻无行但活动有行**：保持默认不出空卡，返回提示建议改用 `fgo素材 <素材名> 活动` 或 `全部`（附当前/未来活动本样本条数）。
7. **正常出图**：`image_on` 开启且渲染可用时出 PNG 卡片；`image_on` 关闭、渲染不可用或出图异常/超时时降级 `format_text`，内容与卡片一致。
8. **无数据**：按 `scope` 输出对应空状态文字/空状态卡（见 4.3）；没有达标样本但有低样本行时仍出图/文字，并在顶部加「样本不足 100 次，以下结果仅供参考」。

### 4.2 卡片结构（1080 暗金卡）

- **顶部**：素材图标 + 中文素材名（或「日服素材」标记）、素材类型（技能强化/灵基再临等）；右上范围提示按 `scope` 变化（见 4.3）。
- **主体**：范围标题随 `scope` 变化（见 4.3）；每个副本为一个独立面板，按排名 1–5 从上到下排列。
- **面板顶部**：排名徽标 + 类别标签（自由本 / 白纸化 / 常驻戴冠战 / 活动）+ 大号副本名；**推荐等级徽标**放在标题行右侧（如 `推荐等级 90++`，`recommend_lv` 缺失时不显示）；右侧固定显示大号 `AP/个`。
- **信息行**：
  - `章节 / 地点：<war> ｜ <spot>`：章节优先 CN `quest_names.war`，无则 JP `war_jp`；地点优先 `spot_cn`，空则 `spot_jp`；无地点时仅显示已有部分，都没有显示 `—`。
  - 活动副本额外一行 `活动：<event_name_jp>（YYYY-MM-DD ~ YYYY-MM-DD）`；日期按 JP 时间（UTC+9）换算；非活动行不显示。
  - 效率标签：`成本 <AP + 额外消耗>`、`平均每次 <N> 个`、`样本 <N> 次`；白纸化/常驻戴冠战显示 `AP 40 + 风暴罐×1`，其它额外消耗按 `cost_items` 追加。
- **敌人配置**：独立区块，左侧固定 `敌人配置` 标签；右侧每面一行 `第1面`、`第2面`…；每个敌人单独显示「名称 + HP」小标签（**不合并 ×N、不写「共 N 面」/「N 体」**）；敌人名使用 JP 原文，仅名称与 HP，无等级/技能/特性。无敌人时右侧显示 `暂无`。
- **其他掉落**：独立区块，左侧 `其他掉落` 标签；右侧以「图标 + 名称」小标签列出同一副本除查询素材外的其他素材，按 2 中排序口径排序；名称 CN 优先/JP 兜底；最多展示 6 种，超出显示 `等 N 种`；不含 QP、数量、期望。图标按需从 Atlas CDN 拉取并缓存；失败自动降级为无图标名称。
- **版式**：面板内边距、行距、标签间距较紧凑版放宽；标题行容纳推荐等级，敌人/其他掉落各自成区块并留间距，避免信息挤在一起。
- **底部**：范围说明文字（见 4.3）+ 固定页脚 `数据来源　fgo-wiki・Atlas Academy API　｜　版权所有　TYPE-MOON / FGO PROJECT`。

### 4.3 范围文案表

| scope | 命令示例 | 右上提示 | 主体标题 | 空状态 | 底部说明 |
|---|---|---|---|---|---|
| `permanent`（默认） | `fgo素材 龙之牙` / `fgo素材 龙之牙 常驻` | 日服常驻副本参考 | 常驻刷取副本 TOP 5 | 当前没有可用的常驻副本掉落样本。 | 以日服常驻副本掉落样本估算 · 非官方概率 · AP/个仅按 AP 计 · 白纸化/戴冠战另耗风暴罐 |
| `event` | `fgo素材 鬼炎鬼灯 活动` / `fgo素材 活动 鬼炎鬼灯` | 日服近一年活动参考 | 活动副本 TOP 5 | 日服近一年活动本暂无该素材掉落样本。 | 以日服近一年（含当前/未来）活动本玩家样本估算 · 国服未来一年参考 · 非国服当前活动 · 非官方概率 |
| `all` | `fgo素材 龙之牙 全部` | 日服常驻+近一年活动参考 | 常驻 + 活动副本 TOP 5 | 当前没有可用的常驻或活动副本掉落样本。 | 以日服常驻副本与近一年活动本样本估算 · 国服未来一年参考 · 非国服当前活动 · 非官方概率 · AP/个仅按 AP 计 |

- 右上提示实际文案不带「日服」外的引号；上表为精确显示文本。
- 低样本提示固定为 `样本不足 100 次，以下结果仅供参考`，出现在主体标题下、首个副本面板前。

### 4.4 文字降级格式

图片关闭或出图失败时走 `format_text`，与卡片内容保持同源（同一模型）。格式：

```text
<素材名>（<类型>）
[日服素材 · 国服名称待实装]                    # 仅 JP-only 素材
[提示：样本不足 100 次，以下结果仅供参考]      # 仅低样本
日服<范围标题>：
1. [<类别>] <副本名>
   推荐等级：<recommend_lv>                   # 非空才显示
   章节 / 地点：<war> ｜ <spot>
   活动：<event_name_jp>（<YYYY-MM-DD> ~ <YYYY-MM-DD>）  # 仅活动且字段非空
   效率：<成本> ｜ 预计 <AP/个> AP/个 ｜ 平均每次 <N> 个 ｜ 样本 <N> 次
   敌人配置：
     第1面：<敌人1> HP <hp> / <敌人2> HP <hp> / ...
   其他掉落：<素材1>、<素材2>、... [等 N 种]
<范围底部说明>
```

- 范围标题为 `日服{SCOPE_TITLE[scope]}：`（常驻 `日服常驻刷取副本 TOP 5：`，活动 `日服活动副本 TOP 5：`，全部 `日服常驻 + 活动副本 TOP 5：`）。
- 其他掉落文本按同样排序规则取前 6 种，用 `、` 连接，超出补 ` 等 N 种`；图标仅卡片展示，文字不输出图标。
- 每个敌人单独输出，不合并 `×N`；不输出面数/怪数汇总。

### 4.5 条目、排序与截断

- 默认固定 Top 5（`TOP_N = 5`），不分页；无结果不补位、不编造。
- 同一 quest/phase 同一道具的多个 `num` 档位合并期望（`Σ drop_expected × num`），避免只取一个桶低估效率。
- 按 quest 合并后：`expected_per_run = drop_expected × num`；`ap_per_item = consume / expected_per_run`（仅 `consume_type ∈ {ap, apAndItem}` 且 `expected_per_run > 0`；AP/个只按 AP 计算，额外风暴罐不折算）。
- 排序：`AP/个` 升序 → `runs` 降序 → `quest_id` 升序；`scope` 过滤先于样本门槛；`all` 将常驻与活动一起排序。
- 样本门槛：默认只展示 `runs >= 100` 的行；若该范围内没有任何达标行才展示低样本行并提示；不把低样本包装成稳定结论。
- 其他掉落：排除查询素材与 QP，只保留 `skillLvUp`/`tdLvUp`；按本节排序口径排序后最多展示 6 种（`all`/卡片/文字一致）。
- 多候选最多列 8 个；超出补剩余数量提示。
- 活动范围：只含生成时刻近一年（含当前/未来）的日服限时活动本；超过 365 天的不收录；同一 quest 只保留最新/常驻 phase。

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
7. **展示口径**：`drop_expected` 不当「掉率百分比」直接展示；展示平均每次获得数量、AP/个与样本量，避免 `num>1` 时误读。其他掉落显示图标+素材名称，按与 `fgo阵容配置` 同一掉落顺序排序，最多 6 种（超出显示 `等 N 种`），不含 QP/数量/期望；敌人只列名称与 HP，不含等级/技能/特性；敌人配置逐面成行、每个敌人单独展示，不合并 `×N` 也不显示面数/怪数汇总，避免把所有 wave 拼成一行难读。
8. **降级**：`image_on` 关闭、渲染不可用或渲染异常时走 `format_text`，内容与卡片一致（含类别、推荐等级、章节+地点、活动名/日期、效率、逐面敌人配置、其他掉落）；数据库无表/无数据时返回可理解提示；主图标失败显示占位，其他掉落图标失败降级无图标。
9. **运行期边界**：不访问 Atlas/Mooncell 的数据查询接口，不在运行期查掉落，不写 `fgo.db`；仅按需从 Atlas CDN 拉取素材图标并缓存。
10. **只做最近一年活动**：`活动`/`全部` 只含生成时刻近一年（含当前/未来）的日服限时活动本，不含超过 365 天的历史活动；卡片/文字必须标注日服近一年活动参考与「非国服当前活动」，不把 JP 活动数据当 CN 当前活动。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| wiki 数据生成 | `scripts/gen_material_drops.py`（fgo-wiki） | 抓 JP 普通 free + 白纸化 war 401 + 常驻戴冠战 war + 最近一年活动 war；提取掉落、敌人 wave、推荐等级、CN/JP 道具名、道具排序元数据与 `farmable`，生成 `data/material_drops.json` |
| 同步 | `tools/sync_material_drops.py` | 校验 `schema_version`，重建 `material_drop_quests`（含 category/enemies/spot_cn/recommend_lv/event 字段）与 `item_names`（含 icon/background/drop_priority/priority/farmable/started_at/ended_at） |
| 查询模型 | `core/material_drop.py::find_materials` / `load_model(scope=...)` | 可刷取过滤、名称解析、范围过滤（permanent/event/all）、SQL 查询（章节/CN 地图地点/效率/活动名与日期/推荐等级）、样本过滤、Top 5、其他掉落（图标 URL + 排序元数据）与敌人配置读取 |
| 渲染 | `core/material_drop_card.py::build_html` / `get_png` | HTML 模板、类别标签、推荐等级、活动行、敌人/其他掉落区块、主/掉落图标 remote fetch、缓存与降级 |
| 模板 | `templates/material_drop_card.html` | 1080 暗金素材掉落卡；类别含活动、活动名/日期行、推荐等级徽标、范围提示/空状态/底部说明随 scope 变化；较宽松版式 |
| 入口 | `commands/material_drop.py::fgo_material_drop`（`素材`/`刷素材`） | 解析素材名与 `常驻`/`活动`/`全部`（前后缀）、不可刷取提示、默认空但活动有数据时提示、出图/文字降级 |
| 帮助 | `core/help_card.py`、`commands/runtime.py::HELP_TEXT` | 帮助卡与文字帮助加入 `fgo素材` 及 `[常驻/活动/全部]` |

数据流：

```text
fgo素材 龙之牙 活动
  → 解析范围词 → scope=event，素材名=龙之牙
  → material_drop.find_materials("龙之牙")（默认只查 farmable=1）
  → material_drop.load_model(item_id, limit=5, scope="event")（按范围过滤、合并期望、读 enemies/其他掉落）
  → material_drop_card.build_html / get_png
  → PNG（失败 → format_text）
```

## 7. 配置与开关

| 设置 / 环境 | 默认 | 影响 |
|---|---|---|
| 图片开关（现有 `image_on`） | 开 | 关闭时发文字；与其它卡一致 |
| 画质（现有 `quality_of`） | 用户设置 | `material_drop_card.get_png` 缓存与渲染档位 |
| 样本门槛 | `MIN_RUNS = 100` | 实时过滤与卡片提示；常量在 `core/material_drop.py` |
| Top N | `TOP_N = 5` | 固定 Top 5；后续如扩展参数需补文档和测试 |
| 其他掉落类型/排序 | `skillLvUp` / `tdLvUp`，排除 QP；按与 `fgo阵容配置` 同一掉落顺序 | 模型层 `other_drops` 过滤与排序；最多展示 6 种，不含数量/期望 |
| 活动窗口 | 生成时刻向前 365 天（含当前/未来） | wiki 生成器 `EVENT_LOOKBACK_SECONDS`；消费端只按已同步 data 查询 |
| 图标缓存 | `<数据目录>/FGOUID/art_v2`（共享 `card/fetch.py` 缓存） | 主素材/其他掉落图标按需下载复用；失败自动降级 |

## 8. 验证

- 测试：`tests/test_material_drop.py`（CN 名称优先/回退、可刷取过滤与不可刷取提示、效率排序、样本门槛、候选、地点 `spot_cn` 回落、推荐等级、其他掉落排序与图标字段、敌人配置、范围 permanent/event/all）、`tests/test_material_drop_card.py`（HTML/面板排版/推荐等级/活动名日期/逐面敌人与其他掉落图标/降级/模板占位符/页脚）、`tests/test_sync_all.py`（步骤存在）、`tests/test_data_contract.py`（契约映射与 DB 表字段/category/spot_cn/recommend_lv/event/farmable）、`tests/test_footer_sources.py`、`tests/test_help_card.py`。
- 命令：
  ```bash
  cd ~/fgo/FGOUID
  FGO_WIKI=~/fgo-wiki bash tools/test.sh -q
  python3 tools/check_docs.py --strict
  ```
- 手工样例：`fgo素材 龙之牙` → 默认只显示常驻三类 Top 5；`fgo素材 龙之牙 活动` / `fgo素材 活动 龙之牙` → 只显示近一年活动本（类别 `活动`），无数据显示活动空状态；`fgo素材 龙之牙 全部` → 常驻+活动混排；`fgo素材 鬼炎鬼灯 活动` → 应出现 2026-06-12～06-26 的「夏予習版:雀のお宿の活動日誌～閻魔亭繁盛記～」（war 9201）90++ 任务及活动日期，并显示推荐等级与其他掉落小图标；`fgo素材 龙之逆鳞` 的蛇龙的恶作剧行应显示 `Ordeal Call ｜ 大洋洲南部区域`；`fgo素材 圣晶石` / `圣杯` / `传承结晶` → 明确不可刷取提示；`fgo素材 竜の牙` → 支持日文名但展示优先 CN 名；`fgo素材 不存在的素材` → 明确未找到。
- 数据核对：`SELECT COUNT(*) FROM material_drop_quests; SELECT category,COUNT(DISTINCT quest_id) FROM material_drop_quests GROUP BY category;`；`SELECT name,farmable,background,drop_priority,priority FROM item_names WHERE id IN (6512,2,6999,7999);`；白纸化 `93040101` 与常驻戴冠战 `94145431` 应存在且 `enemies` 非空；`SELECT quest_id,recommend_lv FROM material_drop_quests WHERE quest_id IN (93040101,94157612)`。

## 9. 已知限制与坑

- 掉落来自 JP Rayshift/Atlas 玩家样本，只能作为参考；样本少时效率波动大，默认门槛 100 次。
- CN 侧 `NiceQuestPhase.drops` 与敌人 `stages[].enemies` 当前为空，因此只能展示 JP 掉落样本和 JP 敌人名；日服已有素材名/关卡名用 CN 导出翻译，不代表掉率来自 CN。
- 只收录 JP 的普通常驻自由本、白纸化地球常驻自由本（war 401 `afterClear=repeatLast`）、常驻冠位戴冠战（`冠位研鑽戦` 永久版本）和**日服最近一年（含当前/未来）限时活动本**（生成时刻 365 天窗口）；更早历史活动、修炼场、主线首通、高难一次性本、奥尔加玛丽关卡/限时重演、永久冠位名代战不在范围内。活动本掉落/名称/地点为日服数据，CN 尚未实装时回退 JP 原文并标注“日服近一年活动参考 · 国服未来一年参考 · 非国服当前活动”；活动结束超过 365 天后下次同步自动移除。白纸化/常驻戴冠战每局另耗风暴罐×1，AP/个仅按 AP 计算。
- 同一 free quest 多 phase 时契约只保留最新 phase；白纸化/戴冠战常驻版本只取 `afterClear=repeatLast` 且永久 `closedAt` 的条目，避免把一次性或限时本当成可刷副本。
- 地点 `spot_cn` 来自 CN nice_war 的 spot 名称；冠位戴冠战 quest 在 CN war 中挂空 spot，生成器用该 war 唯一非空 spot `迦勒底之门` 补齐；CN 尚未收录的关卡（如部分新章节）`spot_cn` 为空，卡片会回退日文 `spot_jp`。
- 敌人配置仅列 name+hp（按 wave；每个敌人单独展示，不合并 ×N、不写面数/怪数汇总），不含等级/技能/特性；其他掉落只显示图标+素材名，不展示期望/QP/数量；其他掉落分类顺序依赖道具契约的 `background/dropPriority/priority`，缺失时归入「其他」并按期望/ID 兜底。
- 推荐等级取 JP nice phase `recommendLv` 原文（如 `90++`/`90★★`），不做本地化换算；缺失时不显示，不影响效率排序。
- `farmable` 随当前收录副本（常驻三类 + 近一年活动本）的掉落动态计算；只被近一年活动本掉落的素材也可查询，默认常驻无数据时会提示改用 `活动`/`全部`。超过 365 天的历史活动数据移除后，素材可能先变为常驻无样本/最终不可刷取。
- 图标运行时走 Atlas CDN；首次渲染可能受网络影响：主图标失败显示占位，其他掉落图标失败降级为无图标名称，不影响文字/数据。
- 新增数据表后需重跑 `tools/sync_material_drops.py` 或 `tools/sync_all.py`；旧 DB 没表时指令给出空数据提示，需先同步。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-28 | 共享 `commands/runtime.py` 的运行时 DB 更新调度调整（不再每 6 小时轮询，改发布窗口 + 兜底），本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 接入运行时 DB 自动更新（bootstrap/数据目录）与本模块共享的 `core/db.py` DB 路径选择，本模块行为未变 | 本次 |
| 2026-12-27 | 道具图标改用统一 URL 哈希缓存名（`core/item_icons.py`）；T0 预热纳入素材掉落用到的 157 个可刷取图标 | 本次 |
| 2026-12-25 | 共享 `commands/runtime.py` 新增羁绊户口从者反查分支，本模块行为未变 | 本次 |
| 2026-12-23 | 共享 `commands/runtime.py`/卡池数据读取更新（特殊池可获得名单字段），本模块行为未变 | 本次 |
| 2026-12-19 | 排名徽章：TOP5 前 3 名改用 `assets/rank_1~3.png`（40px 金/银/铜月桂+数字，修复旧 `.rk.r1~r3` 同金色）；4/5 名改灰底数字；测试同步 | 本次 |
| 2026-12-19 | 首版：JP 常驻自由本素材掉落 Top 5、CN 素材名优先、样本≥100、卡片/文字降级与契约同步 | 本次 |
| 2026-12-19 | 扩展：加入白纸化地球常驻自由本与常驻冠位戴冠战；只查 `farmable` 可刷取素材并提示不可刷取道具；卡片/文字增加敌人简略（wave+HP）与其他掉落素材 | 本次 |
| 2026-12-19 | 修复：显示完整章节+CN 地图地点（如 `Ordeal Call ｜ 大洋洲南部区域`）；素材卡重新面板化排版，标题更大、敌人配置逐面成行并标注每面怪数、其他掉落独立成行 | 本次 |
| 2026-12-19 | 精简：敌人逐个展示（不合并 ×N），移除「共N面」「N体」汇总；素材卡紧凑化压缩高度 | 本次 |
| 2026-12-19 | 新增范围筛选：默认常驻，`活动`=当前/未来日服限时活动本，`全部`=常驻+活动；支持前后缀；活动为空/默认无数据提示；卡片类别/范围提示/空状态/底部说明随 scope 变化 | 本次 |
| 2026-12-19 | 修正活动口径：`活动`=日服最近一年（含当前/未来）限时活动本，作为国服未来一年参考；事件 quest 不再按 `closedAt` 二次过滤；卡片显示活动名+JP 起止日期 | 本次 |
| 2026-12-19 | 体验优化：增加推荐等级徽标；其他掉落带素材小图标；放宽卡片内边距与间距，缓解拥挤 | 本次 |
| 2026-12-19 | 定版文档：明确输出路由、卡片/文字输出规则、范围文案表、排序截断与降级；其他掉落改为与 `fgo阵容配置` 同一掉落展示顺序（金/银/铜素材→秘石/魔石/辉石→金/银棋子等，按 dropPriority/priority） | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/material_drop.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | 共享 `commands/runtime.py` 的安全/异步/落盘修复，本模块行为未变 | 本次 |
| 2026-12-22 | 共享 `commands/runtime.py` 的 `usv_raw` 多副本合并修复（`core/usv.py`），本模块行为未变 | 本次 |
| 2026-12-29 | 共享 `commands/runtime.py` 登记账号密码网页登录 handler（`fgo_password_login`），登录同步支持无 bot；本模块行为未变 | 本次 |
| 2026-12-31 | 共享 `commands/runtime.py` 支持读取上一年度年卡；本模块行为未变 | 本次 |
| 2027-01-02 | 共享文件仅同步字段语义注释（首次遭遇≠获得时间，runtime/account_card/year_rebuild），本模块业务行为未变 | 本次 |

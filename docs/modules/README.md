# 模块文档索引

> **14 个模块 = 13 个业务模块 + 1 个横切模块**（检索与路由）；另有 1 份基础设施文档
> [`../RENDERING.md`](../RENDERING.md)（渲染/素材/缓存，所有卡片共用，不算模块）。
> 每个模块一份「需求 + 实现」文档。改代码前先读对应文档；改完在同一提交更新它。
> 模板见 [`_TEMPLATE.md`](_TEMPLATE.md)，全局规则见 [`../ARCHITECTURE.md`](../ARCHITECTURE.md)。
> 状态：`draft` 在写 / `stable` 与代码一致 / `deprecated` 仅保留索引。

## 模块 ↔ 功能 ↔ 数据来源（硬边界）

**只有 3 个模块读登录快照**；其他模块不要因为“看起来像个人数据”就把它们算进来。

| 数据模块 | 对应功能 | 数据来源 |
|---|---|---|
| **个人数据** [profile.md](profile.md) | `fgo档案`（别名 `fgo我的档案`/`fgo御主档案`）、`fgo周常`（别名 日常/状态/待办/月常）、`fgo我的硬币`、`fgo我的图鉴`、`fgo我的羁绊`、`fgo我的从者`/`fgo我的百级从者`、`fgo我的道具`、`fgo我的通关`（别名 `我的副本`/`我的free本`）、`fgo从者素材规划`/`fgo<从者>素材规划` | 登录快照（`users/<region>/<uid>.json.gz`）+ 公共 wiki |
| **抽卡记录** [gacha-history.md](gacha-history.md) | `fgo抽卡记录`、`fgo抽卡明细`、`fgo全部抽卡记录`、`fgo时间轴`（别名 `fgo抽卡时间轴`/`fgo抽卡曲线`）、`fgo抽卡排行`（欧/非，别名 `fgo抽卡群排行`） | 登录快照 + 逐抽历史 + 群成员/QQ/群头像 |
| **数据汇总** [summary.md](summary.md) | `fgo旅程记录`（别名 `fgo旅程`）、`fgo年终总结` | 登录快照 + 抽卡记录 + 个人数据 |

**公共 wiki / Chaldea（不读登录快照）**

| 模块 | 对应功能 | 数据来源 |
|---|---|---|
| 礼装羁绊加成 [bond-bonus.md](bond-bonus.md) | `fgo羁绊加成`、`fgo羁绊户口` | 公共 wiki：`bond_bonus` / `bond_bonus_svt` / `servant_entities` |
| wiki 数据与卡片 [wiki-data.md](wiki-data.md) | `fgo从者`、`fgo立绘`、`fgo从者技能`、`fgo从者宝具`、`fgo从者追加技能`、`fgo从者职阶技能`、`fgo从者素材`/`fgo<从者>素材`、`fgo礼装`、`fgo御主衣服`、`fgo待强化`、`fgo强化`、`fgo羁绊礼装`、`fgo特性`、`fgo从者特性 <特性> [职阶]`/`fgo<特性>特性从者 [职阶]`、`fgo特攻`、`fgo从者特攻 <类别> [职阶]`、`fgo从者特攻对象 <从者> [类别]`、`fgo抽卡期望 [四星]` | 公共 wiki / Atlas CDN；不读登录快照 |
| 素材掉落 [material-drop.md](material-drop.md) | `fgo素材 <素材名> [常驻|活动|全部]`（`fgo刷素材 <素材名>`） | 公共 wiki：`item_names` / `material_drop_quests`（Atlas JP 自由本/白纸化/常驻戴冠战/近一年活动样本，只查可刷取，CN 素材名/地点优先；输出规则见模块文档）|
| Chaldea 阵容 [chaldea.md](chaldea.md) | `fgo阵容`（别名 `fgo配队`/`fgo队伍`）、`fgo阵容配置`、`fgo阵容敌方配置`、`N操作` | Chaldea；关卡配置/操作另用 Atlas Academy API + fgo-wiki（页脚按卡固定，见 CARD-STYLE §〇） |

> `fgo羁绊户口` 和 `fgo待强化` **不是个人数据**；`fgo阵容` **不是登录快照**。
> 以后新增指令先在这张表登记模块归属，再写实现。

| 类型 | 模块 | 文档 | 主要代码 | 测试 | 依赖 | 状态 |
|---|---|---|---|---|---|---|
| 业务 | wiki 数据与卡片 | [wiki-data.md](wiki-data.md) | `tools/sync_*.py`、`core/card.py`、`core/db.py`、`core/ce_card.py`、`core/mystic_card.py`、`core/strengthen_card.py`、`core/servant_detail.py`、`core/servant_detail_card.py`、`core/servant_material.py`、`core/servant_material_card.py`、`core/gacha_expectation.py`、`core/gacha_expectation_card.py`、`templates/gacha_expectation_card.html`、`tools/sync_gacha_probability.py` | `test_sync_all.py`、`test_data_contract.py`、`test_daily_sync.py`、`test_servant_card.py`、`test_servant_material.py`、`test_servant_material_card.py`、`test_gacha_expectation.py`、`test_gacha_expectation_card.py`、`test_jp_translation.py` | — | **stable** |
| 业务 | 别名系统 | [alias.md](alias.md) | `core/aliases.py`、`core/alias_card.py`、`core/db.py` | `test_aliases.py`、`test_alias_card.py`、`test_query_rules.py` | wiki-data | **stable** |
| 业务 | 礼装羁绊加成 | [bond-bonus.md](bond-bonus.md) | `core/bond_rank.py`、`core/bond_rank_card.py`、`tools/sync_bond_bonus*.py` | `test_bond_cond.py` | wiki-data | **stable** |
| 业务 | 卡池与活动 | [gacha-event.md](gacha-event.md) | `core/gacha_card.py`、`core/calendar_card.py` | `test_calendar_card.py`、`test_news.py`、`test_year_pools.py`、`test_pool_window.py` | wiki-data | **stable** |
| 业务 | 素材掉落与刷本推荐 | [material-drop.md](material-drop.md) | `core/material_drop.py`、`core/material_drop_card.py`、`templates/material_drop_card.html`、`tools/sync_material_drops.py`、`commands/material_drop.py`、`core/help_card.py` | `test_material_drop.py`、`test_material_drop_card.py`、`test_sync_all.py`、`test_data_contract.py`、`test_footer_sources.py`、`test_help_card.py` | wiki-data | **stable** |
| 业务 | Chaldea 阵容 | [chaldea.md](chaldea.md) | `core/chaldea.py`、`core/teams_ui.py`、`core/teams_action.py`、`core/quest_config_card.py` | `test_chaldea_pure.py`、`test_teams_action.py`、`test_teams_ui.py`、`test_quest_config_card.py`、`test_card_common_frame.py` | — | **stable** |
| 业务 | 登录 / 导入 | [login-import.md](login-import.md) | `core/login.py`、`core/import_json.py`、`core/import_stage.py`、`core/import_meta.py`、`core/journey.py`、`core/snapshot.py`、`core/userprofile.py` | `test_snapshot.py`、`test_userprofile_archive.py`、`test_import_stage.py` | — | **stable** |
| 业务 | 抽卡记录 | [gacha-history.md](gacha-history.md) | `core/timeline.py`、`core/timeline_card.py`、`core/hist_store.py`、`core/gacha_rank.py`、`core/gacha_rank_card.py` | `test_hist_store.py`、`test_timeline.py`、`test_gacha_rank.py` | login-import、gacha-event | **stable** |
| 业务 | 个人数据 | [profile.md](profile.md) | `core/account_card.py`、`core/collection_card.py`、`core/bond_list.py`、`core/servant_levels.py`、`core/servant_levels_card.py`、`core/item_list.py`、`core/item_list_card.py`、`core/quest_clear.py`、`core/quest_clear_card.py`、`core/servant_material.py`、`core/servant_material_card.py`、`core/player_identity.py`、`core/coins_card.py`、`core/daily.py`、`core/grand_view.py`、`core/nickname.py` | `test_account_model.py`、`test_bond_list.py`、`test_servant_levels.py`、`test_servant_levels_card.py`、`test_item_list.py`、`test_item_list_card.py`、`test_quest_clear.py`、`test_quest_clear_card.py`、`test_servant_material_plan.py`、`test_servant_material_card.py`、`test_personal_identity_cards.py`、`test_grand_view.py`、`test_nickname.py` | login-import、wiki-data | **stable** |
| 业务 | 趣味模块 | [fun.md](fun.md) | `core/fun.py`、`core/waifu_card.py` | `test_fun_waifu.py` | login-import | **stable** |
| 业务 | 数据汇总 | [summary.md](summary.md) | `core/summary.py`、`core/summary_card.py`、`core/journey.py`、`core/journey_card.py`、`core/grand_view.py`、`core/nickname.py` | `test_summary.py`、`test_journey.py`、`test_grand_view.py`、`test_nickname.py` | login-import、gacha-history、profile、wiki-data | **stable** |
| 业务 | 设置相关 | [settings.md](settings.md) | `core/settings.py`、`core/settings_card.py`、`core/news.py` | `test_settings.py`、`test_news.py` | — | **stable** |
| 业务 | 运维与自检 | [ops.md](ops.md) | `core/diag.py`、`core/help_card.py`、`core/feedback.py`、`core/blacklist.py` | `test_diag.py`、`test_help_card.py`、`test_feedback.py`、`test_admin.py` | — | **stable** |
| 横切 | 检索与指令路由 | [search-routing.md](search-routing.md) | `core/search.py`、`core/parsing.py`、`commands/search_routing.py`、`commands/runtime.py` | `test_search_resolve.py`、`test_command_merge.py` | alias、wiki-data | **stable** |

> 每个模块的指令实现在 `commands/<module>.py`（连字符改下划线，如 `gacha-history` → `gacha_history.py`）；
> 共享 helper/状态与延迟注册顺序表在 `commands/runtime.py`。

## 模块边界速记

- **wiki 数据**：把 wiki 变成 fgo.db，并提供所有 wiki 实体卡（从者/礼装/御主衣服/待强化/强化/羁绊礼装/特性/特攻）；不碰用户数据。
- **素材掉落**：公共 wiki 的日服常驻/近一年活动副本掉落参考；`fgo素材` 不读登录快照，不把 JP 样本说成 CN 官方掉率；默认常驻，`活动`/`全部` 才含日服近一年活动，输出按 `material-drop.md` 定版规则。
- **从者素材需求**：公共版 `fgo从者素材` 在 `wiki-data`，不读快照；个人规划 `fgo从者素材规划` 在 `profile`，只在同一模型上叠加持有对比，不复制公共数据、不写快照。
- **礼装羁绊加成**：公共 wiki 判定（羁绊加成/户口），不读登录快照；不要把 `fgo羁绊户口` 当个人数据。
- **Chaldea 阵容**：只读 Chaldea 社区接口，不读登录快照；不要把 `fgo阵容` 当个人数据。
- **登录/导入**：把抓包变成用户目录，不查 wiki 数据；私聊 `.txt`/`.json`/`.php` 文件只暂存，收到 `fgo导入` 才解析建档；群聊文件不支持；`fgo导入帮助` 只回步骤；导入成功默认发全部抽卡记录卡。
- **个人数据 / 抽卡记录 / 数据汇总**：只有这 3 个模块读登录快照，产出模型，不写库；
  个人数据=快照直读（档案/周常/硬币/图鉴/我的羁绊/我的道具/我的通关），抽卡记录=抽卡相关汇总，汇总=跨维度汇总。
- **设置**：只管偏好开关（含公告测试）；帮助/诊断/反馈/黑名单在 **运维**。
- **运维**：帮助、测试、诊断、反馈、黑名单；只读或写独立文件，不碰业务数据。
- **检索路由（横切）**：只负责“这句话指向哪个实体/哪张卡”，不实现卡片内容。
- **渲染（基础设施，不是模块）**：只吃模型 dict，不查库、不联网；所有卡片模块共用。

## 基础设施（不计入模块）

| 文档 | 内容 | 谁看 |
|---|---|---|
| [`../RENDERING.md`](../RENDERING.md) | 渲染/素材/缓存/字体/各卡种技术要点 | 改模板、缓存、素材前 |
| [`../MAINTENANCE.md`](../MAINTENANCE.md) | 部署/重启/排查 | 上线运维 |

## P1 迁移来源

内容从这些旧文档拆过来，拆完在旧文档留一行“已迁移”链接，避免两份规则：

| 旧文档 | 去向 |
|---|---|
| `FEATURES.md` | 各模块「需求背景/核心规则/实现」|
| `DATA-RULES.md` | 登录导入、抽卡记录、档案、GLOSSARY |
| `DATA-SOURCES.md` | wiki 数据、各模块「输入」|
| `CARD-STYLE.md` | 渲染、设置 |

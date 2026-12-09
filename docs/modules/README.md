# 模块文档索引

> **13 个模块 = 12 个业务模块 + 1 个横切模块**（检索与路由）；另有 1 份基础设施文档
> [`../RENDERING.md`](../RENDERING.md)（渲染/素材/缓存，所有卡片共用，不算模块）。
> 每个模块一份「需求 + 实现」文档。改代码前先读对应文档；改完在同一提交更新它。
> 模板见 [`_TEMPLATE.md`](_TEMPLATE.md)，全局规则见 [`../ARCHITECTURE.md`](../ARCHITECTURE.md)。
> 状态：`draft` 在写 / `stable` 与代码一致 / `deprecated` 仅保留索引。

| 类型 | 模块 | 文档 | 主要代码 | 测试 | 依赖 | 状态 |
|---|---|---|---|---|---|---|
| 业务 | wiki 数据与卡片 | [wiki-data.md](wiki-data.md) | `tools/sync_*.py`、`core/card.py`、`core/ce_card.py`、`core/mystic_card.py`、`core/strengthen_card.py` | `test_sync_all.py`、`test_data_contract.py`、`test_servant_card.py`、`test_official.py` | — | **stable** |
| 业务 | 别名系统 | [alias.md](alias.md) | `core/aliases.py`、`core/alias_card.py`、`core/db.py` | `test_aliases.py`、`test_alias_card.py`、`test_query_rules.py` | wiki-data | **stable** |
| 业务 | 礼装羁绊加成 | [bond-bonus.md](bond-bonus.md) | `core/bond_rank.py`、`core/bond_rank_card.py`、`tools/sync_bond_bonus*.py` | `test_bond_cond.py` | wiki-data | **stable** |
| 业务 | 卡池与活动 | [gacha-event.md](gacha-event.md) | `core/gacha_card.py`、`core/calendar_card.py` | `test_official.py`、`test_year_pools.py`、`test_pool_window.py` | wiki-data | **stable** |
| 业务 | Chaldea 阵容 | [chaldea.md](chaldea.md) | `core/chaldea.py`、`core/teams_ui.py` | `test_chaldea_pure.py` | — | **stable** |
| 业务 | 登录 / 导入 | [login-import.md](login-import.md) | `core/login.py`、`core/import_json.py`、`core/snapshot.py`、`core/userprofile.py` | `test_snapshot.py`、`test_userprofile_archive.py` | — | **stable** |
| 业务 | 抽卡记录 | [gacha-history.md](gacha-history.md) | `core/timeline.py`、`core/timeline_card.py`、`core/hist_store.py` | `test_hist_store.py`、`test_timeline.py` | login-import、gacha-event | **stable** |
| 业务 | 档案数据 | [profile.md](profile.md) | `core/account_card.py`、`core/collection_card.py`、`core/bond_list.py`、`core/coins_card.py`、`core/daily.py`、`core/grand_view.py`、`core/nickname.py` | `test_account_model.py`、`test_bond_list.py`、`test_grand_view.py`、`test_nickname.py` | login-import、wiki-data | **stable** |
| 业务 | 趣味模块 | [fun.md](fun.md) | `core/fun.py`、`core/waifu_card.py` | `test_fun_waifu.py` | login-import | **stable** |
| 业务 | 数据汇总 | [summary.md](summary.md) | `core/summary.py`、`core/summary_card.py`、`core/journey.py`、`core/journey_card.py`、`core/grand_view.py`、`core/nickname.py` | `test_summary.py`、`test_journey.py`、`test_grand_view.py`、`test_nickname.py` | login-import、gacha-history、profile、wiki-data | **stable** |
| 业务 | 设置相关 | [settings.md](settings.md) | `core/settings.py`、`core/settings_card.py`、`core/news.py` | `test_settings.py`、`test_news.py` | — | **stable** |
| 业务 | 运维与自检 | [ops.md](ops.md) | `core/diag.py`、`core/help_card.py`、`core/feedback.py`、`core/blacklist.py` | `test_diag.py`、`test_help_card.py`、`test_feedback.py`、`test_admin.py` | — | **stable** |
| 横切 | 检索与指令路由 | [search-routing.md](search-routing.md) | `core/search.py`、`core/parsing.py`、`__init__.py` | `test_search_resolve.py`、`test_command_merge.py` | alias、wiki-data | **stable** |

## 模块边界速记

- **wiki 数据**：把 wiki 变成 fgo.db，并提供所有 wiki 实体卡（从者/礼装/御主衣服/待强化/强化/羁绊礼装）；不碰用户数据。
- **登录/导入**：把抓包变成用户目录，不查 wiki 数据。
- **档案/抽卡/汇总/日常**：只读用户数据 + fgo.db，产出模型，不写库；档案=快照直读，抽卡=抽卡相关汇总，汇总=跨维度汇总。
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

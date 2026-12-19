# 无区服重构交接（2026-12-07；2026-12-15 善后收尾）

## 结论

CN/JP 区服副本已全部下线：wiki 只存一份 canonical（中文/日文是语言字段，进度单独标），
FGOUID 从者/卡模型改单行存储，`servants` / `servant_cards` 兼容视图已删除。

## 完成清单

### wiki 实体（CN/JP 目录已删除）
| 类型 | canonical 文件 | 字段 |
|---|---|---|
| 从者 | 487 | 中文/日文、数值一份、进度、强化历史 |
| 礼装 | 2725 | 双语效果/解说、进度 |
| 活动 | 396 | 双语、国服/日服档期 |
| 卡池 | 89 | 单 ID（CN/JP ID 不同，不跨区合并）、进度 |

- 生成器：`scripts/gen_canonical_servants.py` / `gen_canonical_ce.py` / `gen_canonical_events.py` / `gen_canonical_gacha.py`
- 契约：`data/servant_cards.json`（CN/JP 两投影，486 自动 + 玛修手工）
- `data/progress.json`：国服进度 `2025-12-31`
- 6 个 raw 校验失败从者：106400、205600、306100、505900、605200、1102100（raw 刷新后自动恢复）

### FGOUID
- 单行表：`servant_entities`（487，`cn_released`）、`servant_card_entities`（487，`current_data/latest_data`）、
  `craft_essences`（2725，`name`/`name_jp`/`cn_released`）、`ce_details`（2735，同 ID 一行）
- 视图：`servants` / `servant_cards` 已删除（`tests/test_data_contract.py::test_no_region_compat_views` 守卫）
- 手工玛修：`data/manual_servant_cards.json`（全量重建时注入，不覆盖）
- 设置：`数据进度 国服/最新`，`fgo<名> 最新`
- 已迁移：搜索/图鉴/账号卡/羁绊/老婆池/chaldea/waifu/hot_assets/diag/同步工具全部单行
- 旧 `tools/sync_cards.py`、`sync_cards_jp.py` 已退役为转调 `sync_cards_all.py`
- 稳定性：全量同步 19/19，测试 **476 passed**

## 批次记录

| 批次 | 提交 | 内容 |
|---|---|---|
| A | `c3b5e34` | 退役 `sync_cards*`、`sync_gacha` 改 `servant_entities`、契约测试守卫 |
| B | `d4d5b76` | `load_card_model`/`svt_trait_set`/`load_entity`/`account_card`/`sync_ce`/`sync_all` 去视图 |
| C | `a1704a8` | 删 `CREATE VIEW`、删 DB 视图、测试改单行、`diag` 表名、文档收尾 |
| D | `0f3a4c7` / `756bab8` / `ea76277` | 礼装单行化：`craft_essences`/`ce_details` 同 ID 一行（`name`/`name_jp`/`cn_released`）；效果/解说解析修复 |

## 验证命令

```bash
cd ~/fgo-wiki && FGO_WIKI=$PWD python3 scripts/gen_canonical_servants.py
cd ~/fgo/FGOUID && FGO_WIKI=~/fgo-wiki python3 tools/sync_all.py
cd ~/fgo/FGOUID && bash tools/test.sh
```

## 注意

- 视图已删：新代码一律查 `servant_entities` / `servant_card_entities`，不要再建兼容视图；
- 玛修手工模型不要覆盖（改 `data/manual_servant_cards.json`，不要改库）；
- 从者卡 `current/latest` 缺一边要互相回退；
- 礼装已收成单行（批次 D）：`craft_essences`/`ce_details` 同一 ID 一行，`name`/`name_jp`/`cn_released`；
- 活动/卡池仍按 CN/JP 投影行：这两类国服/日服 ID 本身就不同、档期独立，不是重复副本。

## 2026-12-15 善后收尾

- 四个 active 生成器全部从 raw 直出，不再写 CN/JP 目录：`gen_canonical_servants.py`、
  `gen_canonical_ce.py`、`gen_canonical_events.py`、`gen_gacha_md.py`；
- `references/lore|voices/{id}.md` 改为内部 ID、一个文件内中/日两段；`generate.py` 不再写 references；
- `references/skills` 与 `skills_jp` 合并为按技能名的中/日双语单文件，删除 `skills_jp`；
- 删除仓库里遗留的试点目录 `entities/servants_canonical/`、`servants_canonical_v2/`；
- `sync_all` 接入 references / 礼装 canonical / 活动 canonical；
- `daily_sync` 提交范围加 `references/`；
- 删除旧 `gen_cards_jp.py`、`data/servant_cards_jp.json`、`generate_all_servants.py`、
  `regen_all_servants.py`、`update_kb.py`、`gen_canonical_gacha.py`；
- `card-render/build_data.py` 改 raw → 内存 MD，`FGO_WIKI` 生效；
- wiki 文档（README/RULES/SCHEMA/card-render）同步为无区服模型。

## 部署记录（2026-12-07）

- 批次 C `a1704a8` 已 reset 到服务器并重启（`ng-gscore`），插件导入成功。
- 设置卡补「数据进度」`dde0fae`、加宽 `a7c0b9d` 已部署。
- ws 实测：`fgo从者 摩根`、`fgo从者 玛修`（手工卡）、`fgo从者 摩根 最新`、`fgo我的图鉴`、`fgo设置`、
  `fgo设置 数据进度 最新/国服` 均正常；设置卡状态条 8 项单行显示。
- 批次 D 后 ws 实测：`fgo礼装 万华镜`、`fgo礼装 英霊極点：蘆屋道満`（国服未实装）正常，
  解说/效果不再为空，帮助卡计数 2515 / 2725。


## 2026-12-19 指令模块拆分（按 `docs/modules` 模块归属）

- 根 `__init__.py` 只装配并按顺序 flush 延迟注册；不再放业务代码。
- `commands/` 与 `docs/modules` **一一对应**（14 个模块文件）：
  `wiki_data.py`、`alias.py`、`bond_bonus.py`、`gacha_event.py`、`material_drop.py`、`chaldea.py`、
  `login_import.py`、`gacha_history.py`、`profile.py`、`fun.py`、`summary.py`、`settings.py`、`ops.py`、`search_routing.py`。
  模块内 handler 归属以模块文档为准（例如 `fgo_allow_*` 在 `login_import.py`、`fgo_event/fgo_gacha/fgo_calendar` 在 `gacha_event.py`、
  `fgo_notice_test` 在 `settings.py`、`fgo_prewarm` 在 `ops.py`、`fgo_any/fgo_space_dispatch` 在 `search_routing.py`）。
- 共享 helper/常量/可变状态仍集中在 `commands/runtime.py`；`_settings_dispatch` 等跨模块调用改为函数内局部 import。
- **注册顺序**：GsCore 对同优先级触发器按注册顺序处理。模块按文档拆分后 handler 天然交错，不能再靠 import 顺序；
  `runtime.py` 用 `_HANDLER_ORDER`（原始 59 个 handler 顺序）+ `_DeferredSV` 缓冲装饰器，根入口最后 `flush_registrations()`
  统一按原顺序注册。新增/改名 handler 必须同步 `_HANDLER_ORDER`；测试 `tests/test_plugin_layout.py` 锁定模块集合、根装配顺序和注册表。
- 插件名取实际安装目录名（`PLUGIN_NAME = Path(__file__).resolve().parents[1].name`），`git clone .../FgoUID.git` 默认目录 `FgoUID` 可直接加载；老目录 `FGOUID` 兼容。
- `data/cache/asc`（旧版误入库 459 个 Atlas raw 缓存，约 64MB，运行期无引用）已从当前树清除并加入 `.gitignore`；历史清理见 `docs/REPO-AUDIT.md`。
- 验证：`bash tools/test.sh` 全量通过；待全新 GsCore 容器按 `FgoUID` 目录做导入与 `fgo测试/帮助/摩根` 冒烟（本轮重跑）。

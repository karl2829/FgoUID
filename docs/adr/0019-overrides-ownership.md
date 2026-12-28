# 0019. overrides 数据归属：数据源校正进 wiki，产品/用户配置留插件

- 日期：2026-12-28
- 状态：已采纳
- 相关：[`overrides/README.md`](../../overrides/README.md)、[`docs/WIKI-FIRST.md`](../WIKI-FIRST.md)、[`docs/DATA-SOURCES.md`](../DATA-SOURCES.md)、`tools/fix_default_aliases.py`、fgo-wiki `scripts/gen_db_contracts.py`

## 背景

`FGOUID/overrides/` 同时放了三类东西：

1. 数据源层的人工校正（别名清理例外、缺 UP/卡池名补录、活动档期补录）；
2. 产品口径/展示配置（短名、歪池范围、年度自选规则、战果汇总配置）；
3. 用户数据修正（`year_record.json`）。

第 4 项收口后 FGOUID 构建期只读 wiki `data/*.json`，但 `overrides/` 仍存在与 wiki 重复维护的风险：例如 `default_aliases_exceptions.json` 与 wiki `overrides/alias_exceptions.json` 内容相同，却各存一份。

## 决定

1. **数据源层校正归 wiki**：属于游戏事实/上游 API 缺口的补录，应由 wiki 落成 `overrides/` 或直接生成到 `data/*.json` 契约，FGOUID 只消费契约/DB；构建期不得直接读 wiki `overrides/` 文件。
2. **产品口径/展示配置归 FGOUID**：短名（`gacha_short*.json`）、查询别名补充（`aliases.json`）、歪池范围（`pool_spook.json`）、战果展示配置（`summary_battles.json`）、年度自选规则（`year_pick.json`）留在插件侧；这些不是上游数据事实。
3. **用户数据修正归 FGOUID 用户侧**：`year_record.json` 继续留在插件侧，按用户数据对待。
4. **本次立即落地**：`default_aliases_exceptions.json` 与 wiki 重复，统一由 wiki `overrides/alias_exceptions.json` 生成 `data/alias_exceptions.json`（schema_version=1），FGOUID `tools/fix_default_aliases.py` 改读契约并校验 schema；删除 FGOUID 本地副本。
5. **后续迁移候选（本次只评估，未改变读取链）**：
   - `gacha_featured.json`、`gacha_names_manual.json` → wiki `data/gacha_ids.json`/`events_gacha.json` 的补录字段；
   - `event_schedule.json` → 活动档期部分由 wiki 活动/公告契约提供，`query/variants` 等命令检索映射仍留 FGOUID；
   - 迁移前这些文件继续由 FGOUID 运行时读取，避免半迁移造成两处读不同源。

## 影响

- `fix_default_aliases.py` 需要 `FGO_WIKI`（或默认 `~/fgo-wiki`）下存在 `data/alias_exceptions.json`；契约缺失/版本不符会报错退出，不再静默跳过例外。
- wiki 需要把 `alias_exceptions.json` 纳入每日同步/契约生成；文件内容变化仍走 wiki 数据提交。
- 后续迁移 `gacha_featured`/`gacha_names_manual`/`event_schedule` 时，必须同时改 wiki 生成器、FGOUID 运行时读取与测试，不能只删插件文件。

## 验证

- wiki `scripts/test_db_contracts.py` 覆盖 `build_alias_exceptions`；FGOUID `tests/test_data_contract.py` 登记 `fix_default_aliases.py → alias_exceptions.json`，并跑全量门禁。

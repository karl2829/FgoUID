# 跨年任务清单（一年一次）

> 触发时机：**新年卡池开池**，不是 1 月 1 日。国服 2026-12-29 维护后开启 `新年2027` 卡池，因此 **2027 游戏年度从 2026-12-29 开池时刻开始**。
> 归属：维护者一次执行；改年度/月度口径前先看 [`DATA-RULES.md`](DATA-RULES.md) §2.5 与本页。

## 0. 年度边界（硬规则）

```text
游戏年度 year = [新年{year} 卡池最早开池时间, 新年{year+1} 卡池最早开池时间)
```

- 以国服 `gacha_names` 中名称以 `新年{year}` 开头的最早 `started_at` 为准；`新年2027` 是 2026-12-29 开池，所以 12-29 及之后的新年卡池数据属于 **2027 年度**。
- 取不到新年池记录时回退到 `year-1` 年 **12-29 00:00**（旧代码的 12-30/12-31 已废弃）；如后续年份实际开池日变化，先更新 `core/game_year.py` 的回退值和测试，再改文档。
- 所有年度/月度归属统一调用 `core/game_year.py`：
  - `year_start(year)` / `year_bounds(year)`：年度窗口；
  - `year_of(ts)` / `current_year()`：时间戳/当前所属游戏年度；
  - `month_key(ts)`：12 月底的新年池数据归到次年 `01` 月。
- 影响面：`core/account_card.py`（年度模型/月度抽数）、`core/recent_record.py`（`year_of`/`year_summary`）、`core/timeline.py`（时间轴月份）、`core/summary.py`（年度卡月度）、`core/snapshot.py`（年度快照键）、`commands/runtime.py`（当前年度/整理任务）都要跟它一致，禁止再写死 `12-30`。

## 1. 开池前 / 维护期间（必须做）

按顺序执行，操作前确认没有账号正在登录同步（`_SYNCING_UIDS` 锁/日志）。

### 1.1 备份与确认窗口

- [ ] 备份用户目录（默认 `<gsuid_core>/data/FGOUID/`，至少 `users/`；主机侧按 `MAINTENANCE.md` 的备份方式）。
- [ ] 确认服务器时间/时区与官方开池时间一致（Asia/Shanghai）。
- [ ] 确认 fgo-wiki 已更新、FGOUID 运行时 DB 有 `gacha_names` 的 `新年{year}` 行，并核对实际 `started_at`；若 DB 尚未同步，`core/game_year.py` 会回退到 12-29 00:00，**上线前必须核对**。
- [ ] 检查新年池短名/官网公告：需要时更新 `overrides/gacha_short_manual.json`、`overrides/gacha_featured.json`、`overrides/event_schedule.json`。

### 1.2 冻结上一游戏年度的用户数据（年度快照）

工具：`tools/annual_snapshot.py`（默认 dry-run，只打印汇总，不显示账号/昵称）。

```bash
# 先看汇总；--year 必须是刚结束的年度（例如 2026）
python3 tools/annual_snapshot.py --year 2026
# 确认无误后写入（保留每份用户档原 saved_at，不伪造“数据截至”）
python3 tools/annual_snapshot.py --year 2026 --apply
```

每个用户档固化三类数据（已存在则不覆盖，避免把下一年的数据倒灌）：

| 字段 | 内容 | 用途 |
|---|---|---|
| `meta.snapshots["{prev}"]` | 五星图鉴累计获得次数 `{svtId: max(totalGetNum,getNum)}` | 下一年 `card_model` 用「当前 − 上年末」算今年新增五星 |
| `meta.year_agg["{prev}"]` | 上一年的逐池年度聚合（`recent_record.year_summary`，有 `sync.hist` 才生成） | 历史年度明细留档；不依赖 60 天逐抽窗口 |
| `meta.prev_model` / `prev_saved_at` | 上一年的年度模型与数据时间 | 12-27 ~ 次年 1-15 的 `fgo年终总结 {prev}` 回顾 |

- 已有 `snapshots[prev]` 的用户：保留旧值；缺失但有 `meta.coll_raw` 的从 `coll_raw` 重建（只在开池前有意义的末次同步值）。
- `year_agg` 已有则保留；没有 `sync.hist` 的账号跳过，不编造。
- 当前 `model.year == prev` 时补 `prev_model`；已是下一年度则不覆盖。
- 跑完检查工具输出的 `scanned / had_snapshot / added_snapshot / added_year_agg / added_prev_model / skipped / errors`。
- **不要开池后重跑本工具来补缺失的 `snapshots`**：`coll_raw` 已含新年度抽卡，用它重建旧年会算错；本工具只保证“已有键不覆盖”，缺失时应由维护者按新年度快照减去 `model.grid_year` 的当年获得量恢复，并补跑 `year_agg`。

### 1.3 新年度配置与代码检查

- [ ] `overrides/year_pick.json`：新年度自选次数/活动窗/赠送从者；跨年旧年度窗口是否封存。
- [ ] `overrides/summary_battles.json`：新增下一年度的冠位/终章配置（没有就留空，年终卡显示刷新提示）。
- [ ] `overrides/event_schedule.json`、`overrides/gacha_featured.json`、`overrides/gacha_names_manual.json`：新年活动/卡池/UP 名单。
- [ ] 年度总结开放日：`core/summary.py::EARLY_OPEN_DAY` 只对需要提前开放的年份登记；默认 12-27 ~ 次年 1-15。
- [ ] 跑 `tests/test_game_year.py`、`test_snapshot.py`、`test_recent_record.py`、`test_timeline.py`、`test_summary.py`、`test_userprofile_archive.py`，以及全量门禁。
- [ ] 如需改代码：按 `DEV-WORKFLOW.md` 走 worktree 分支、门禁、合并推送；数据类改动先在 wiki/DB 发布。

### 1.4 年度重建已移除（不改写年度快照）

- `core/year_rebuild.py`、`core/history_year.py` 和年度重建侧车已删除；首次接入/同步不再生成年度重建后台任务。
- 历史年度卡按需由 `core/history_prob_model.py`（概率模型 v4）根据固定库存/首抽/抽数/卡池概率生成；当前/上一年度精确年卡中的抽卡来源是固定证据，输出按从者的来源概率/期望与年度期望汇总，年度总数只作为输出，不设「未定」硬类别。模型实现与后续提升路线见 [PROBABILITY-MODEL.md](PROBABILITY-MODEL.md)。
- 旧侧车中仅 `pick/self/bag` 等可验证固定事件迁移到 `core/gacha_facts.py`；`known/inferred/assigned_pool/unlocated`、年度总数、`up/normal` 补充全部丢弃。
- 不写入 `meta.snapshots`；正式 `snapshots` 仍只由真实登录观测值更新；概率推断不混入月度统计与命中率。

## 2. 开池后验证（当天 / 第一次同步后）

- [ ] `fgo抽卡记录` / `fgo年抽卡记录` 应把新年池及 12-29 之后的抽卡归入新年度；`fgo2027抽卡记录` 有数据。
- [ ] `fgo时间轴` 中 12-29 之后的记录落在 `2027-01`，不是 `2026-12`。
- [ ] `fgo年终总结 2026` 仍可在 2027-01-15 前正常回顾；2027 年度总结等 2027 年开放窗口。
- [ ] 抽一个老用户/新用户核对：`meta.snapshots` 同时保留 2026 与（同步后）2027；2026 的 `year_agg` 和 `prev_model` 未被覆盖；`model.year` 变为 2027（首次同步后），`gained_this_year` 用 2026 快照。
- [ ] 新年池 `gacha_names.started_at` 与年度边界一致；DB 同步/发布日志正常；如有异常保留用户档并先查 `DATA-RULES.md` §2.5/§2.7。
- [ ] 记录本年度执行结果到下方「执行记录」，并更新本页日期/示例（下一年只改年份和边界）。

## 3. 年度参考：易忘清单

- `docs/DATA-RULES.md` §2.5 年度窗口、§2.7 年度档案口径。
- `docs/modules/gacha-history.md` §5.1 年度窗口/保留期；`docs/modules/summary.md` 5.5 年终总结；`docs/modules/login-import.md` 汇总档/快照。
- `core/game_year.py`、`core/snapshot.py`、`tools/annual_snapshot.py`。
- fgo-wiki 侧：`data/gacha_ids.json` 新年池、`data/official_announcements.json`、`entities/gacha`/`entities/events`；每日同步 20:00 → FGOUID 20:30。
- 用户数据目录（运行时）：`<gsuid_core>/data/FGOUID/users/<region>/<uid>.json.gz`；不要提交进仓库。

## 4. 执行记录

| 游戏年度 | 执行日期 | 新年池开池（年度起点） | 操作 | 结果 |
|---|---|---|---|---|
| 2027 | 2026-12-29 | `新年2027`，2026-12-29 维护后（实际 `started_at` 2026-12-29 14:00:00；回退边界 2026-12-29 00:00） | 年度/月度统一到 `core/game_year.py`；新增 `tools/annual_snapshot.py`；在服务器执行 `--year 2026 --apply`（38 个现有账号，保留原 saved_at）；wiki 每日同步 + FGOUID DB `db-20261229` 发布 | 快照后首次 2027 同步发现旧 `_sync_account` 重建 meta 会丢 `snapshots` 旧年份/`year_agg`；已加 `snapshot.carry_forward` 并部署（925077d），7 个受影响账号从 `snapshots[2027] - model.grid_year` 恢复 `snapshots[2026]`，补跑 `year_agg[2026]`；最终 38 账号：`prev_model[2026]=38`、`year_agg[2026]=34`、`snapshots[2026]` 非空 37、`snapshots[2027]` 7；1 个旧档无 snapshot 且无 coll_raw（无法重建，未编造），errors=0 |

# 0018. 每日同步归属拆分：fgo-wiki 自同步/发布，FGOUID 只消费已发布 main

- 日期：2026-12-28
- 状态：已采纳
- 相关：[`docs/MAINTENANCE.md`](../MAINTENANCE.md) §2.0/§2.1.3/§2.6、[`docs/modules/wiki-data.md`](../modules/wiki-data.md) §6.5、`tools/daily_sync.py`、fgo-wiki `scripts/daily_sync.py`、`tests/test_daily_sync.py`、fgo-wiki `scripts/test_daily_sync.py`
- 相关前序：[ADR 0015](0015-db-artifacts-and-runtime-update.md)、[ADR 0016](0016-official-data-owner-and-db-update-cadence.md)、[ADR 0017](0017-daily-sync-failure-compensation.md)

## 背景

原 `FGOUID/tools/daily_sync.py` 在 20:00 一次完成：

1. 在 fgo-wiki 运行 `scripts/sync_all.py`；
2. 在 fgo-wiki 执行 `git add entities data references` / `commit` / `push origin main`；
3. 从 wiki 重建 `fgo.db`、跑门禁、发布 GitHub Release、更新服务器运行时 DB。

这带来两个定位问题：

- 展示仓库（FGOUID）驱动了数据源仓库（fgo-wiki）的同步和 git 发布，数据源无法独立按自己的节奏同步；
- wiki 的未提交变更、本地提交都可能被 FGOUID 读到，边界依赖时序，不是干净的「上游发布 → 下游消费」。

## 决定

1. **fgo-wiki 自己负责每日同步与数据发布**：新增 `scripts/daily_sync.py`，cron 20:00 运行 `scripts/sync_all.py`，仅提交 `entities/ data/ references/`（提交信息 `data: 每日同步 YYYY-MM-DD`）并推送 `origin main`。
2. **FGOUID 只消费已发布 wiki**：`tools/daily_sync.py` 不再运行 wiki 同步、不写 wiki。构建前必须满足：wiki 处于 `main`、数据路径干净、`HEAD == origin/main`。用 `~/.config/fgouid/last_wiki_commit` 记录上次已发布 DB 对应的 wiki 提交，无新提交且无待发布标记/`--force-db` 时跳过。
3. **调度错峰**：wiki 标准 20:00，补跑 20:35 / 20:50 / 21:05 / 21:20（2027-01-02 调整，原 20:05–20:20 落在首轮可能耗时内，会导致补跑全部错过）；FGOUID 标准 20:30，补跑 21:00 / 21:30 / 22:00 / 22:30。FGOUID 20:30 发布仍落在运行时 DB 自动更新的 20:00–20:40 窗口内。
4. **两侧各自失败补偿**：wiki 失败写 `~/.config/fgo-wiki/daily_sync_failed.json`，告警到 `~/fgo/logs/wiki_sync_alerts.log`（日志 `wiki_sync.log`）；FGOUID 仍写 `~/.config/fgouid/daily_sync_failed.json` 与 `~/fgo/logs/daily_sync_alerts.log`。FGOUID `--retry-if-failed` 在当天无失败标记时也会检测 wiki 是否发布了新提交并补拉，覆盖 wiki 晚于 20:30 才完成的情况。
5. **手工语义**：FGOUID `--dry-run` 只检查 wiki 发布状态与上次构建记录，不再触发 wiki 同步；`--no-deploy` / `--force-db` 仍要求 wiki `main` 已发布。

## 影响

- 主检出 `~/fgo-wiki` 必须保持 `main`；每日数据提交由 wiki 自己的 cron 产生，FGOUID 不提交 wiki。
- 手工只改了 wiki working tree 未提交/未推送时，FGOUID 每日同步会拒绝构建并报错；需先在 wiki 完成提交推送（或运行 wiki `scripts/daily_sync.py`）。
- 两个仓库各自维护每日同步脚本的测试与失败补偿；FGOUID 的 `--retry-if-failed` 语义扩展为「失败补跑或 wiki 新提交补拉」。

## 验证

- FGOUID：`tests/test_daily_sync.py` 覆盖失败标记/补跑/恢复/锁跳过/手工模式，以及 wiki 发布状态校验、状态文件、无标记时 wiki 新提交补拉。
- fgo-wiki：`scripts/test_daily_sync.py` 覆盖失败标记/补跑/恢复/锁跳过/`--dry-run`/非 main 拒绝。

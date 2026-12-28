# 0017. daily_sync 失败补偿：失败标记 + 定时补跑 + 告警

> 2026-12-28 后续调整：wiki 同步拆给 fgo-wiki 自己的每日同步与失败补偿；FGOUID 标准时间改为 20:30，补跑为 21:00/21:30/22:00/22:30，并在无失败标记时检测 wiki 新提交补拉；详见 [ADR 0018](0018-wiki-owned-daily-sync.md)。

- 状态：accepted
- 日期：2026-12-28
- 相关：[`docs/MAINTENANCE.md`](../MAINTENANCE.md) §2.1.3、[`docs/modules/wiki-data.md`](../modules/wiki-data.md) §6.5、`tools/daily_sync.py`、`tests/test_daily_sync.py`

## 背景

每日 20:00 只有一条 cron 跑 `tools/daily_sync.py`。已有的单轮内重试（wiki 单步最多 5 次、整轮失败 60 秒后再试一次）和发布阶段 PENDING 标记，无法解决：

- 网络/接口在 20:00 之后恢复时，当天不再自动重跑，只能等第二天或人工执行；
- 失败只写日志，没有主动告警；
- 手工模式（`--dry-run` / `--no-deploy` / `--force-db`）不应触发自动补跑。

## 决定

1. **失败标记**：标准 20:00 运行（无手工参数）失败时写 `~/.config/fgouid/daily_sync_failed.json`，记录日期（Asia/Shanghai）、失败时间、已尝试次数、exit code；成功时清除。锁被占用（另一轮在跑）返回内部 `LOCK_SKIPPED`，不计数、不清标记。
2. **定时补跑**：cron 增加 20:30 / 21:00 / 21:30 / 22:00 四个时段的 `daily_sync.py --retry-if-failed`；只有当天存在失败标记且未达上限时才真正执行。最多 5 次尝试（首次 + 4 次补跑）；达到上限停止自动补跑但保留标记（供人工排查，次日 20:00 正常运行会重新开始）。
3. **手工模式隔离**：`--dry-run` / `--no-deploy` / `--force-db` 不写失败标记、不告警、不触发补跑。
4. **告警**：首次失败、达到上限、以及从失败恢复成功时写 `~/fgo/logs/daily_sync_alerts.log`（同时打印到 daily_sync.log）；可选配置通用 webhook（`~/.config/fgouid/alert_webhook` 或 `FGOUID_ALERT_WEBHOOK`，POST JSON `{"text": ...}`），webhook 失败不影响同步流程。
5. 其余机制保持：wiki 同步整轮 60 秒重试、单步重试、本地 DB 回滚、PENDING 发布重试、服务器/插件旧库保留。

## 影响

- 20:00 失败后，最迟会在 22:00 前多试 4 次；瞬时网络错误可自动恢复，不需要人工介入。
- 失败原因可在 `daily_sync_failed.json` + `daily_sync.log` / `daily_sync_alerts.log` 查看。
- 需要维护机 crontab 增加三条补跑条目（见 MAINTENANCE §2.1.3）；这是本机 cron 配置，不入仓库。
- 测试：`tests/test_daily_sync.py` 覆盖失败标记、补跑次数上限、恢复清理、过期标记、手工模式、锁占用与告警日志。

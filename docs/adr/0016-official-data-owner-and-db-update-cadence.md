# 0016. 官网公告由 fgo-wiki 产出；运行时 DB 更新与 20:00 发布对齐

> 2026-12-28 后续调整：每日同步归属拆分后，fgo-wiki 20:00 自同步/发布，FGOUID 每日 DB 发布标准时间改为 20:30（运行时 DB 更新窗口仍为 20:00–20:40）；详见 [ADR 0018](0018-wiki-owned-daily-sync.md)。

- 状态：accepted
- 日期：2026-12-28
- 相关：[`docs/modules/wiki-data.md`](../modules/wiki-data.md)、[`docs/modules/gacha-event.md`](../modules/gacha-event.md)、[`docs/modules/ops.md`](../modules/ops.md)、[`docs/MAINTENANCE.md`](../MAINTENANCE.md)、[`docs/DEV-WORKFLOW.md`](../DEV-WORKFLOW.md)、ADR 0015

## 背景

1. **官网公告数据归属反了**：活动/卡池展示数据 `data/official_announcements.json`
   原本由 FGOUID `tools/export_official.py` 抓 B 站官网、清洗后写入 fgo-wiki；
   wiki 自己的 `scripts/sync_all.py` 没有官网公告步骤，README 契约表也没有登记。
   这违反「fgo-wiki 是唯一数据源、FGOUID 只消费 wiki 产物」的分工，也让
   FGOUID 的构建流程承担跨仓库写操作。
2. **运行时 DB 更新节奏不合理**：每日数据在 20:00 发布（daily_sync → GitHub Release
   + 服务器运行时 DB），插件却固定每 6 小时轮询一次，与发布时点错位：
   可能在 20:00 前刚检查完再等 6 小时；同时检查 manifest 时每次都打 GitHub API，
   多机器人共 IP 容易撞配额。
3. 维护公告订阅保持只推维护公告；它由 FGOUID 自己每小时扫描官网（8–23 点），
   不读 `official_announcements.json`，不在本次调整范围。

## 选项

- 官网公告：
  - A. 留在 FGOUID（现状，数据归属与写入仓库反向）。
  - B. 迁到 fgo-wiki：wiki 负责抓取/清洗/写入并登记契约与测试，FGOUID 只读契约（选定）。
- 更新节奏：
  - A. 固定 6 小时轮询（现状，与 20:00 发布错位）。
  - B. 发布窗口内短轮询 + 窗口外轻量兜底 + 失败退避 + 条件请求（选定）。
  - C. 推送到各机器人（需要公网端点/webhook，多机器人部署不可行）。

## 决定

1. **fgo-wiki 接管官网公告**：新增 `scripts/fetch_official_announcements.py`
   （抓官网 → 分类清洗 → 合并旧档保留一年 → 写 `data/official_announcements.json`），
   登记到 `scripts/sync_all.py` 的 `official` 步骤（soft 步骤，失败沿用旧档），
   补 `rules/official_announcements.md`、README/SCHEMA/RULES/AGENTS 契约与
   `scripts/test_official_announcements.py`；无数据变化时不重写文件。
2. **FGOUID 只读契约**：删除 `core/official.py`、`tools/export_official.py` 和对应
   清洗测试（迁到 wiki）；`tools/daily_sync.py` 去掉 ①.5 抓取官网步骤；
   `tools/sync_official.py` 校验 `schema_version=1`，缺失/坏契约直接失败（不再置空旧表）。
3. **运行时 DB 更新调度**（`core/db_update.py` + `commands/runtime.py`）：
   - 启动时强制检查一次；
   - 每天 20:00–20:40（Asia/Shanghai）发布窗口每 5 分钟检查一次（任务每 5 分钟 tick，
     带 0–60 秒随机抖动；是否到点由 `check_delay` 决定）；
   - 窗口外每小时兜底一次，覆盖延迟发布/失败重跑/手工发布；
   - 失败按 10/20/30 分钟退避（封顶 30 分钟），成功或已最新则清零；
   - 例行检查只取 `manifest.json` 比对 sha256/db_version；GitHub Releases API 用
     ETag/If-None-Match（304 不算配额，复用缓存资产地址），有变化才下载 fgo.db。
4. 服务器 ng-gscore 的运行时 DB 仍由 `daily_sync` 发布时直接替换（0 延迟）；
   插件轮询只影响其他独立安装的机器人。

## 影响

- fgo-wiki 的 `sync_all.py` 增加 `official` 步骤；每日同步不再由 FGOUID 写 wiki；
  官网公告接口偶发失败不阻断其余 wiki 同步（soft），沿用上一版公告数据。
- FGOUID 构建期零外网约束进一步收紧（官网公告也由 wiki 产出），
  `tests/test_data_contract.py` 把 `sync_official.py` 纳入契约校验。
- 已安装机器人无需操作：部署插件新代码后自动按新节奏检查 Release；旧状态文件
  `db_update.json` 兼容（`last_check`/`last_error` 等字段含义不变，新增
  `consecutive_failures`/`releases_etag`/`latest_assets`）。
- 文档：`gacha-event.md`、`wiki-data.md`、`ops.md`、`ARCHITECTURE.md`、
  `MAINTENANCE.md`、`DEV-WORKFLOW.md` 与两仓库 README/RULES/AGENTS 同步更新。

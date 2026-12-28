# 0015. DB 从每日 Git 提交改为独立产物 + 运行时自动更新

- 状态：accepted
- 日期：2026-12-27
- 相关：`docs/MAINTENANCE.md` §2、`docs/modules/wiki-data.md` §6.5、`docs/DEV-WORKFLOW.md`、`tools/daily_sync.py`、`tools/db_release.py`、`core/db_update.py`、`core/db.py`、`core/db_version.py`

## 背景

原来的每日 20:00 同步会：

- 从 fgo-wiki 构建 `fgo.db` 后**直接提交并推送到 FGOUID `master`**；
- 之后服务器 `git reset --hard`，插件换新库；
- 每天一个 16MB 二进制提交，FGOUID `.git` 已约 157MB；旧版本仍留在历史中。

同时，日常自动推送缺少完整门禁和代码/DB 兼容性检查；而如果直接删除仓库里的 DB 或重写历史，现有其他 GsCore 机器人用户会在 `git pull` 时遇到文件消失/历史分叉，不符合“其他机器人主人无感知”的要求。

## 决定

1. **FGOUID `master` 只保留一份冻结 bootstrap `data/fgo.db`**，不再每日提交；它继续保证开箱可用、旧用户 pull 不丢库。
2. **运行时 DB** 放到 GsCore 数据目录：`<gsuid_core>/data/FGOUID/fgo.db`；`core/db.py` 在 GsCore 环境优先使用它，缺失时从 bootstrap 复制，测试/无 GsCore 环境继续使用仓库 DB。因此 `git pull` 不会与运行时 DB 冲突。
3. 每日同步构建后先跑完整门禁（SQLite integrity、关键表数量对比、`tools/test.sh -q`、`check_docs --strict`、schema/服务器兼容性），再把 DB 发布为 **GitHub Release**（tag `db-YYYYMMDD`，assets `manifest.json` + `fgo.db`，默认保留最近 7 版）并校验后原子替换服务器运行时 DB（保留 `fgo.db.prev`）。
4. **FGOUID master 不再接收每日 DB 提交**；wiki 的源数据仍按原流程提交 `main`。每日同步要求 FGOUID 在干净、已推送的 `master` 上运行。
5. 插件启动和每 6 小时自动检查 GitHub Releases（无需用户操作、无需重启）：下载 manifest/DB，校验 schema、sha256、size、SQLite integrity 与关键表行数，然后原子替换运行时 DB；失败/不兼容保留旧库。失败不影响现有查询。
   > 2026-12-28 后续调整：检查节奏改为启动强制 + 20:00–20:40 发布窗口每 5 分钟 + 窗口外每小时兜底 + 失败退避，详见 [ADR 0016](0016-official-data-owner-and-db-update-cadence.md)。
6. `core/db_version.py` 提供 `DB_SCHEMA_VERSION`；表结构/契约不兼容变化必须递增，并先发布代码再发布新 DB。
7. 旧历史不随日常同步增长；是否重写历史需单独授权。旧 `tools/prune_db_history.sh` 已移除。
8. GitHub token 仅存本机 `~/.config/fgouid/github_token`（600），脚本只读取不打印；发布 token 需要 `Contents: Read and write`。

## 影响

- 主仓库 HEAD 只有一份 bootstrap DB；随后每日 DB 版本不进入 Git 历史，旧历史不自动缩小（未来如需可单独清理）。
- 现有 GsCore 机器人主人正常更新插件后，首次启动把 bootstrap 复制到数据目录，后台自动更新最新 DB；个人数据目录、用户档、缓存不受影响，不需手动脚本。
- 每日同步不再需要向 FGOUID master 提交/推送；失败不会覆盖线上运行时 DB；发布产物保留最近 7 版，服务器保留当前 + 上一版。
- 新增配置/凭据：`~/.config/fgouid/github_token`（600）；旧 `tools/prune_db_history.sh` 已于 2026-12-27 移除。
- 测试：`tests/test_db_update.py`（自动更新/校验/失败保留旧库/bootstrap 复制）、`tests/test_db_release.py`（manifest/schema/关键表检查）；每日同步门禁在 `tools/daily_sync.py` 内。


## 后续执行：2026-12-27 历史清理

试运营期间维护者明确确认“能做的现在都做了”，因此执行了一次性历史清理：

- 从旧的 `master` 历史中移除所有 `data/fgo.db` blob；当前 HEAD 只保留一份冻结 bootstrap DB；
- 旧历史改写后重新创建 `db-YYYYMMDD` Release，使其 tag 指向新的 HEAD；
- `origin/master` 与服务器裸仓库 `master` 已 force push 对齐；服务器插件目录已重新 fetch/reset 并清理旧对象；
- 清理前已生成完整 bundle、bootstrap DB、发布物 DB/manifest 备份（保留在维护机备份目录，未入库）；
- 因此 **清理前已 clone 的其他机器人目录会与新历史分叉**，需要重新 clone 或由维护者重置；新 clone 无影响。用户数据处理逻辑与运行时 DB 不受影响。
- fgo-wiki 的源数据历史不在本次清理范围。

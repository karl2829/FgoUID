# 仓库内容与历史审计（2026-12-19）

> 目的：确认整个仓库是否还有「不该提交/推送」的文件，判断是否需要单独做一次受控历史清理。
> 审计范围：FGOUID 主仓库（GitHub public + 服务器裸仓库）；fgo-wiki 另仓，不包含在本报告。

## 0. 结论

1. **当前树没有发现新的多余文件**：除正常打包的 `data/fgo.db`（约 14MB）外，没有 `__pycache__`、日志、虚拟环境、
   临时图片、凭据或构建产物被跟踪；没有「已跟踪但被 `.gitignore` 忽略」的文件；本地 `main` 分支是旧分支且未推送，
   远端只有 `master`，无 tag。
2. **历史里仍有已清理的旧对象**：`data/cache/asc`（459 个文件，约 62MB 唯一 blob）和 `data/fgo.db` 的 84 个历史版本
   （约 790MB 唯一 blob）仍能被旧提交访问；当前移除只影响新树，不会自动缩小 GitHub 历史。
3. **建议单独做一次受控历史清理**（不现在自动执行）：删除历史中的 `data/cache/asc`，并按既有「只保留最近 N 版」
   策略压缩 `data/fgo.db` 历史；需要维护者明确确认、临时处理 force push 规则并备份。详见 §3。

## 1. 当前树审计

| 检查项 | 结果 |
|---|---|
| 跟踪文件 | 603（模块归位后；`commands/` 16 个文件 = 14 个文档模块 + `runtime.py` + `__init__.py`）|
| 已跟踪但命中 `.gitignore` | 0 |
| 可疑跟踪路径（缓存/日志/pyc/venv/压缩包/临时图等）| 无（`data/fgo.db` 已按正式数据单独确认，属预期入库）|
| `data/` 跟踪内容 | `fgo.db`、`fgo_protocol.json`、`meta.json`、`manual_servant_cards.json`、`FGOUID/users/.gitkeep`、`README.md` |
| `assets/` | 图标/字体/帮助图等正式素材（约 9.8MB），入库符合规划 |
| 当前 `data/` 体积（工作树）| 约 14.2MB（主要是 `fgo.db`）|
| 分支 / tag | 远端仅 `master`；无 tag；本地 `main` 为旧分支，未推送 |
| 敏感信息扫描 | 当前树、暂存区、CI 历史检查通过（历史仅剩测试中的合成标识）|

补充：`data/manual_servant_cards.json` 是手工玛修卡数据的正式输入文件，属于预期跟踪项；`data/cache/asc` 不是正式数据，
已从当前树删除并在 `.gitignore` 增加 `data/cache/`。

## 2. 历史对象审计（全部可达提交）

| 指标 | 数值 |
|---|---|
| 提交数 | 1273 |
| 可达唯一 blob 总大小（未压缩）| 约 992.2MB / 5243 个 blob |
| 当前 `.git` 体积 / pack 体积 | 约 271MB / 264.1MB |
| `data/fgo.db` 历史 | 约 789.6MB / 84 个 blob |
| `data/cache/*` 历史（旧版误入库）| 约 62.3MB / 459 个 blob |
| `assets/*` 历史 | 约 55.2MB / 281 个 blob |
| 其余代码/文档/模板等 | 约 85.1MB |

- 除 `data/cache/asc` 外，历史路径中**没有**其他缓存/日志/pyc/临时压缩包/环境目录类可疑文件（之前的脱敏清理已移除历史 `.pyc`）。
- 已执行 `tools/check_sensitive.py --history` 复核；无真实凭据/个人标识/主机信息（测试合成值按允许列表跳过）。

## 3. 受控历史清理建议（待明确确认后单独执行）

**是否值得做：是。** 不清理的话，GitHub 公开仓库的新用户 clone 仍会下载旧缓存和大量旧数据库版本；清理后历史对象里约 85%
以上的未压缩体积可被移除（实际 pack 压缩后减少多少以 dry-run 为准）。

### 3.1 清理范围

1. 从全部历史移除 `data/cache/asc`（不再需要保留任何旧版 raw 缓存）。
2. 按 `docs/HANDBOOK.md` 既有政策压缩 `data/fgo.db` 历史，只保留最近 3 版（或维护者指定 N 版）；
   当前树和最新提交的 `data/fgo.db` 内容必须保持不变。

### 3.2 执行前

- 选择非 20:00 的维护窗口，确认 `daily_sync` 没有在跑；必要时暂停 scheduled task。
- 导出备份并校验：
  - 完整 mirror + bundle 到仓库外独立目录（记录 sha256）；
  - 当前 `data/fgo.db` 副本与 sha256；
  - 服务器裸仓库与插件目录状态。
- 在备份副本上 dry-run / 验证清理脚本，确认当前树文件内容与清理前逐字节一致。
- GitHub 仓库规则当前阻止 force push；需维护者显式授权并临时调整规则集或使用人工放行方式，**不能绕过审计**。

### 3.3 执行与验收

1. 用审核过的过滤脚本移除 `data/cache/asc` 并压缩 `data/fgo.db` 历史（现有 `tools/prune_db_history.sh` 只处理 db；
   建议补一个统一受控脚本，先 dry-run 再 `--apply`）。
2. `git gc --prune=now`；验证：
   - 当前树 `git diff <旧HEAD> <新HEAD>` 为空（文件内容不变）；
   - `git fsck`、全量测试、`check_docs.py --strict`、`check_sensitive.py --history` 通过；
   - 历史中最新的 `data/fgo.db` 仍为同一快照，旧 `data/cache/asc` 对象不可达。
3. 更新远端：`git push --force-with-lease origin master` 和服务器裸仓库；若使用 `origin` 规则限制，先完成规则授权。
4. 服务器插件目录因历史改写需重新 fetch/reset，清理旧对象；重新导入插件并跑 `fgo测试`/`fgo帮助`。
5. 通知协作者重新 clone；GitHub 已缓存旧对象可能需要等待服务端 gc 或联系支持进一步清除。

### 3.4 风险与回滚

- 历史哈希全部变化；所有旧 clone 不能直接 pull，只能重新 clone；本地分支需重新对齐。
- 无 tag（当前没有 tag 需要重打）；CI/PR 引用旧 commit 的链接会失效。
- 回滚：用备份 mirror/bundle 恢复并再次 force push；保留备份直到生产验证和协作方确认完成。

> 本报告只做审计与方案确认，**未执行任何历史重写或 force push**。

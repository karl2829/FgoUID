# 开发与交付流程（功能 / Bug / 数据 / 发布）

> 适用：FGOUID 与 fgo-wiki。状态 stable，更新 2026-12-28。
> 配套文档：[RELEASE.md](RELEASE.md)（发布/回滚/备份）、[MAINTENANCE.md](MAINTENANCE.md)（部署操作）、
> [ARCHITECTURE.md](ARCHITECTURE.md)（架构与文档规则）。

## 0. 必须遵守的总则

1. **主检出目录留在默认分支**：FGOUID 主检出在 `master`，fgo-wiki 主检出在 `main`。
   每日 20:00 的 fgo-wiki `scripts/daily_sync.py` 同步并提交数据、推送 `main`；20:30 的 FGOUID `tools/daily_sync.py` 只消费已发布 `main`，用于构建/测试并发布 DB Release（不提交 FGOUID `master`），所以必须保持干净的 `master` 和已发布的 wiki `main`。
2. **功能与 Bug 一律用短分支 + `git worktree` 开发**，不要直接在主检出目录改功能；纯文档/注释小修可直接提交默认分支，仍须跑门禁。
3. **文档先行，模块文档与代码同提交**：先确定/更新需求或规则文档，再写实现；最终实现提交必须同时更新对应 `docs/modules/<模块>.md` 的 `updated`、实现说明与变更记录。
4. **数据同步单独提交**：`data:` 提交只放生成数据；不把 wiki 脏文件、无关改动塞进功能提交；不手改 `data/fgo.db`。FGOUID 的 DB 每日版本不提交 master，而是发 GitHub Release + 更新服务器运行时 DB。
5. **不提交敏感信息**：主机地址、账号/QQ/UID、密钥、token、本机路径不进仓库；本地配置放 `~/.config/fgouid/`（GitHub token 放 `github_token`，600 权限，脚本只读取不打印），文档用占位符，测试用合成标识。
6. **默认不执行破坏性操作**：不打 tag、不 force push、不重写历史、不删除生产数据、不做生产回滚，除非用户明确要求并已按 `RELEASE.md` 备份。
7. **普通功能/修复任务**默认做到：分支完成 → 门禁通过 → 合并默认分支 → 推送；**部署**按任务是否要求执行/先确认；部署前必做 dry-run 并遵守重启纪律。

## 1. 环境与工作区

| 用途 | 位置 | 说明 |
|---|---|---|
| FGOUID 主检出 | `~/fgo/FGOUID`（`master`） | 部署脚本、cron 使用此目录；保持干净 |
| fgo-wiki 主检出 | `~/fgo-wiki`（`main`） | 每日由自身 `scripts/daily_sync.py` 同步、提交并推送 `main` |
| 运行时 DB | `<gsuid_core>/data/FGOUID/fgo.db` | 插件自动更新；服务器由每日同步校验替换；仓库 `data/fgo.db` 只是冻结 bootstrap |
| 功能/Bug worktree | `~/fgo/FGOUID-worktrees/<name>`、`~/fgo/fgo-wiki-worktrees/<name>` | 短生命周期，合并后删除 |
| 维护者本机配置 | `~/.config/fgouid/{server,wiki,deps}` | 600 权限，不进仓库 |

创建 worktree：

```bash
# FGOUID（从最新 origin/master 建分支）
cd ~/fgo/FGOUID
git fetch origin
git worktree add ~/fgo/FGOUID-worktrees/feat-xxx -b feat/xxx origin/master
cd ~/fgo/FGOUID-worktrees/feat-xxx
git config core.hooksPath .githooks
# 检查：git status 应为干净，pre-commit 钩子生效

# fgo-wiki（从最新 origin/main 建分支）
cd ~/fgo-wiki
git fetch origin
git worktree add ~/fgo/fgo-wiki-worktrees/feat-xxx -b feat/xxx origin/main
cd ~/fgo/fgo-wiki-worktrees/feat-xxx
git config core.hooksPath .githooks
```

分支命名：`feat/<模块>-<简述>`、`fix/<模块>-<简述>`、`docs/<主题>`、`release/<版本>`。
工作树只是短分支隔离，不是长期平行主分支；合并后删除：
`git worktree remove <路径>` + `git branch -d <分支>`。

## 2. 新功能流程

1. **读约束**：`AGENTS.md`、本文件、`docs/ARCHITECTURE.md`、目标模块的 `docs/modules/<模块>.md`；
   数据口径先查 `docs/DATA-RULES.md`；发布相关再看 `docs/RELEASE.md`。
2. **需求文档先行**：先改模块文档的「需求背景 / 输入输出 / 核心规则」，小提交：
   `docs(<模块>): ...`。
3. **实现**：在 worktree 写代码；遵守「新指令按模块文档归属放 `commands/<module>.py`，并登记 `commands/runtime.py::_HANDLER_ORDER`」「新表登记 `sync_all.py`」「人工修正写 `overrides/`」等既有规则。
4. **实现提交**：代码 + 测试 + 对应模块文档的「实现方案 / 验证 / `updated` / 变更记录」在同一提交；必要时补充技术文档。
5. **跨仓库功能**：先 fgo-wiki 契约/数据生成，后 FGOUID 读取；顺序见 §6。
6. **合并到默认分支**：

```bash
# 在 worktree 内先 rebase 最新默认分支并跑门禁
git fetch origin
git rebase origin/master            # fgo-wiki 用 origin/main
# 回主检出目录合并
cd ~/fgo/FGOUID
git switch master
git pull --ff-only
git merge --no-ff feat/xxx
# 合并后至少重跑一次门禁
FGO_WIKI=~/fgo-wiki bash tools/test.sh -q
python3 tools/check_docs.py --strict
git push origin master
git push server master              # FGOUID 两个远端都推；fgo-wiki 只推 origin main
```

7. **部署与冒烟**（任务要求或发布授权时）：
   ```bash
   bash tools/deploy.sh --dry-run
   bash tools/deploy.sh                 # 改 Python/模板：完整部署（清缓存+等同步+重启）
   # 仅文档/纯工具/数据：bash tools/deploy.sh --no-restart
   ```
   确认 `插件FGOUID导入成功`，再跑 `fgo测试` 和相关指令冒烟；改卡片视觉需按 `CARD-STYLE.md` 检查清单出图对比。
8. **发布 tag** 只在发版节点，规则见 §7；普通功能提交不逐个打 tag。

## 3. Bug 修复流程

1. 从最新 `origin/master`（或 wiki `origin/main`）建 `fix/<模块>-<简述>` worktree。
2. **先补能复现问题的回归测试**（pytest/unittest）；先确认测试失败，再修复。
3. 修复代码；更新对应模块文档的 `updated` 与变更记录；如属数据口径问题，先记入 `DATA-RULES.md`。
4. 跑完整门禁（见 §4）→ rebase 默认分支 → 合并 → 推送。
5. 需要热修复时仍走短分支；紧急情况下可缩短流程，但不能跳过测试、敏感扫描和备份/回滚检查。修复上线后在模块文档记录原因与验证方式。
6. 涉及用户数据损坏、数据库 schema、线上配置的 bug：先按 `RELEASE.md` 备份，再改；禁止直接手改生产 `data/FGOUID/` 或用户数据库。

## 4. 合并前门禁（必须全部通过）

Fast/日常（任一失败不合并、不推送）：

```bash
# FGOUID（主检出或 worktree 根目录）
FGO_WIKI=~/fgo-wiki bash tools/test.sh -q   # pytest + pyflakes + 敏感信息当前树检查
python3 tools/check_docs.py --strict        # 模块文档日期/内链/契约
python3 tools/check_sensitive.py            # 当前树
git diff --check

# fgo-wiki（wiki 目录）
FGO_WIKI="$PWD" .venv/bin/python scripts/gen_material_drops.py --check
FGO_WIKI="$PWD" .venv/bin/python scripts/gen_servant_materials.py --check
FGO_WIKI="$PWD" .venv/bin/python scripts/fetch_official_announcements.py --check
FGO_WIKI="$PWD" .venv/bin/python -m unittest scripts.test_material_drops scripts.test_generate_resources scripts.test_gacha_ids scripts.test_servant_materials scripts.test_official_announcements
.venv/bin/python scripts/check_sensitive.py
```

发布前/重要改动追加：

```bash
python3 tools/check_sensitive.py --history   # 历史新增行（较慢）
python3 tools/check_sensitive.py --staged    # pre-commit 已自动执行；本地手动复核也可
```

- pre-commit 钩子安装：每台机器/新 clone 执行一次 `git config core.hooksPath .githooks`（FGOUID 和 fgo-wiki 各自执行）。
- 敏感扫描规则、合成测试标识、放行标记见 `tools/README.md` 与 `.github/workflows/sensitive-guard.yml`；CI 是事后兜底，不能替代本地检查。
- 涉及模板/样式/数组的测试不能靠“旧缓存出图”验证；必须清对应缓存后重出。

## 5. 提交、合并与推送纪律

- 提交类型：`feat(<模块>)` / `fix(<模块>)` / `docs(<模块>)` / `style(<模块>)` / `chore(...)` / `data: ...`。
- 一个提交只解决一个模块/一个主题；代码与测试、模块文档同提交；数据产物单独 `data:` 提交。
- 合并前先 `fetch` + rebase/merge 最新默认分支；**推送前若远端有新提交必须重新 rebase 并重跑门禁**，不要强推。
- `master`/`main` 受规则保护：禁止删除默认分支、禁止 force push；保留线性可读历史，禁止把 feature 分支直接强推成默认分支。
- 只改文档/工具时也不得顺手提交 wiki 的每日脏数据或本地用户数据。
- 合并后清理 worktree 和本地分支；工作区必须干净再离开。
- 每日同步窗口前（20:00 wiki / 20:30 FGOUID）确保主检出目录在默认分支且 FGOUID 工作区干净；wiki 同步与推送由 wiki 自己完成，FGOUID 只读已发布 `main`、构建并恢复冻结 bootstrap，不产生 FGOUID master DB 提交。

## 6. fgo-wiki 与跨仓库改动

1. wiki 改动同样用 worktree，主检出 `~/fgo-wiki` 留给每日同步。
2. 先改 wiki 规则/契约文档与测试，再改生成脚本；`raw/`、`cache/`、临时素材不入库。
3. 生成的 `data/*.json`、`entities/*.md`、`references/*` 等作为独立 `data:` 提交；不要混入功能代码提交。
4. 契约/字段变更完成并推送 wiki 后，再在 FGOUID 改读取代码/表结构；用 `tools/sync_all.py` 从 wiki 重建 `data/fgo.db`（临时），表结构变化需提升 `core/db_version.py::DB_SCHEMA_VERSION`；每日由 fgo-wiki `scripts/daily_sync.py` 发布数据到 `main`，再由 FGOUID `tools/daily_sync.py` 只读已发布 `main` 构建并发布 GitHub Release、更新服务器运行时 DB，不提交 FGOUID master。
5. 跨仓库功能顺序：**wiki 文档/契约 → wiki 代码+测试 → wiki 数据提交 → FGOUID 文档 → FGOUID 代码+测试 → DB 产物发布**。
6. Mila 帮助源在 `docs/mila-help/`，导出到 fgo-wiki 的 `help/fgouid/`；改用户可见指令、别名、帮助卡、设置、管理员/安装说明时同步更新源并跑 `tests/test_mila_help.py`，发布时用 `tools/export_mila_help.py --write/--check <fgo-wiki-root>`。help 导出属于普通文档改动，不并入 `data:`/每日同步，流程见 [MILA-HELP.md](MILA-HELP.md)。
7. 不兼容契约提升 `schema_version`，在发布说明中写明迁移/回滚。

## 7. 版本、发布与回滚

- 当前试运营版本以 `pyproject.toml` 为准（0.x.y）；发布前必须走 [RELEASE.md](RELEASE.md) 的检查清单。
- 发布节点由维护者确认后打 annotated tag：FGOUID `v0.1.0` 等；fgo-wiki 用对应 `v0.1.0-wiki` 或 `data-YYYY.MM.DD`；在发布说明记录两仓库 commit 和 `fgo.db` 校验。
- 发布前备份用户数据/配置/数据库并完成回滚演练；回滚按 `RELEASE.md`：恢复备份 → 恢复对应版本插件/数据库 → 清缓存 → 重启 → `fgo测试`。
- 生产回滚、打 tag、force push、历史重写、清理生产数据必须明确确认；紧急发布后补 tag 和原因说明。

## 8. AI 会话必须执行

- 开工前：读根目录 `AGENTS.md`、本文件、目标模块文档；发布相关读 `RELEASE.md`；数据口径读 `DATA-RULES.md`。
- 默认保持主检出在 `master`/`main`；功能/bug 使用 worktree 短分支，文档/工具小改可直接默认分支。
- 按“文档先行 → 实现+测试+模块文档同提交 → 门禁 → 合并 → 推送（→按任务部署）”执行；不跳门禁、不混无关改动、不手改 DB。
- 不把真实主机/账号/QQ/UID/密钥/路径写进任何提交或文档；不确定是否敏感时按 `AGENTS.md` 敏感信息约束处理。
- 不擅自 force push、不擅自重写历史、不打未确认的 tag、不做生产回滚/删除；遇到阻塞或发现既有问题，先报告再决定。
- 完成时在回复中说明：改了哪些文件、执行的测试/门禁、是否已推送/部署、遗留风险。

## 9. Definition of Done

- [ ] 功能/bug 有对应需求或规则说明，模块文档 `updated`/变更记录已更新；
- [ ] 新增/修复有测试；全量门禁与 `check_docs.py --strict` 通过；
- [ ] 敏感信息扫描（当前树 + pre-commit/提交）通过；
- [ ] 提交按模块拆分，数据提交独立；工作区干净；
- [ ] 合并默认分支后已推送对应远端（FGOUID origin+server；fgo-wiki origin）；
- [ ] 如部署：重启同步纪律、`插件FGOUID导入成功`、冒烟通过；
- [ ] 如发布：tag、发布说明、备份/回滚路径、灰度观察安排完成。

# 发布与试运营检查清单（v0.1 试运营）

> 适用：FGOUID 插件 + fgo-wiki 数据契约 + 线上 GsCore 部署。
> 最近审计：2026-12-19；审计基线：FGOUID `ddaa9fc`、fgo-wiki `06925ee9`（审计中另有 wiki 文档修复提交）。
> **当前结论：暂不打试运营 tag，先关闭下方「阻塞项」。**

## 1. 本次审计记录（2026-12-19）

### 已通过

- **FGOUID 工作区**：干净；本地 `master` 与 `origin/master`、`server/master` 一致（`ddaa9fc`）。
- **FGOUID 干净克隆测试**：从 GitHub 全新 clone → 全新 venv → `pip install -r requirements.txt` + `pytest` → `tools/test.sh -q` 全部通过。
- **发布包隔离**：`git archive HEAD` 只含 `data/FGOUID/users/.gitkeep`；本机被忽略的用户档/索引/凭据不会进入发布包。
- **敏感内容扫描（当前树+历史）**：未发现真实私钥、access token、cookie 或 API key；仅发现合成测试密码字符串与部署/文档中的环境信息（见阻塞项 1）。
- **fgo-wiki 干净克隆**：`data/material_drops.json --check` 通过；`scripts.test_material_drops` 9 项通过；依赖/测试流程已补到 wiki `README.md` + `requirements.txt`。
- **线上基线**：审计时服务器插件目录 HEAD 与本地 `ddaa9fc` 一致；此前部署栈已确认 `插件FGOUID导入成功`。

### 阻塞项（试运营 tag 前必须处理）

1. **公共仓库敏感信息暴露**
   - 两个 GitHub 仓库当前均为 public；当前树与 git 历史中存在部署主机/登录用户名、个人测试 QQ/UID、个人提交邮箱、维护者本地家目录等可识别信息（不在此文档重复具体值）。
   - 处理二选一：
     - **A. 仓库转私有**：最省事，但 README/AI-INSTALL 的公开 `git clone` 安装方式要改成私有分发/压缩包，并评估用户安装体验。
     - **B. 保持公开并彻底脱敏**：当前树替换为占位符/合成测试数据；用 `git filter-repo`（或 BFG）清理历史；两个 GitHub 仓库与服务器裸仓库同步 force push；更新本地克隆；然后复查历史扫描。**历史重写前先备份所有 refs/tags，并确认没有其他协作者。**
   - 无论哪种：检查 SSH 只允许密钥登录、关闭密码登录、限制来源/防火墙；若曾暴露任何真实私钥/access token，必须立即轮换。本次审计未发现真实私钥/token，但部署主机地址与个人标识已公开。
2. **fgo-wiki 未提交数据 + 每日同步失败**
   - 审计时工作区有 22 个已修改文件 + 1 个未跟踪文件（`data/`、`entities/` 的同步产物）；不要直接 `git add -A`；需决定作为独立数据提交保留，还是丢弃/重建。
   - `~/fgo/logs/daily_sync.log` 显示 2026-12-16～12-18 连续失败（涉及 `servants`、`craft_essences`、`events`、`campaigns` 等步骤），本轮不落库、不部署；最近一次成功落库时间需在修复后确认。
   - `tools/daily_sync.py` 日志只保留 wiki 输出尾部 12 行，失败时根因可能被截掉；需保留失败步骤完整错误输出/单独日志，并让 cron 失败有可见告警。
   - 修复后在维护机手动跑一次 `python3 tools/daily_sync.py`，确认 wiki 步骤全绿、落库校验通过、数据提交/推送成功；再观察至少 3 个 20:00 cron 周期。
3. **全新环境安装/上线演练未覆盖 GsCore 端到端**
   - 仓库侧干净克隆测试已过；但还没在全新容器/全新 GsCore 环境按 [AI-INSTALL.md](AI-INSTALL.md)/README 完整走一遍 clone → 依赖自动安装 → 重启 → `fgo测试`/`fgo帮助`/`fgo摩根` 自检。
   - 至少再用一个测试群/测试账号跑一轮系统命令冒烟（含首次无缓存、旧 DB 升级、插件更新后重启）。
4. **备份与回滚演练未做**
   - 发布前备份：`data/fgo.db`、`<gsuid_core>/data/FGOUID/`（用户档、sessions、cards/art 缓存）、插件根目录配置；记录数据库 hash、两个仓库 commit、pyproject 版本。
   - 演练一次：部署失败 → checkout 上一版/恢复 DB → 清缓存/必要时重启 → 验证 `fgo测试`；确认回滚步骤不破坏用户数据。
5. **没有版本 tag**
   - 当前无任何 git tag；先完成 1～4 再打试运营 tag（版本策略见 §3）。

### 已顺手修复的文档项

- `README.md` / `docs/AI-INSTALL.md`：`fgo下载资源` 标注 **仅管理员**；`fgo.db` 大小更新为约 15MB。
- 本文件补充发布检查清单与版本管理计划；`docs/README.md` 已登记。
- 部署/同步脚本移除硬编码主机与本地路径，改为读 `~/.config/fgouid/{server,wiki,deps}`（环境变量可覆盖）；文档已改为占位符。
- fgo-wiki：新增 `requirements.txt`（`fgo-api-types` 锁定版本）和 README「维护者本地环境」，区分不依赖 raw 的本地回归与需要 raw 的 `test_generate_resources`。
- `tools/check_docs.py --strict` 审计时发现 `gacha-history.md` / `profile.md` 的 `updated` 日期落后于 12-19 排名徽章代码提交，已补日期并通过校验（`4e3d471`）。

## 2. 发布前检查清单

### A. 代码与数据冻结

- [ ] 两个仓库 `git status` 干净；没有未决 dirty 文件；`data/FGOUID/users/*` 等本地用户数据不在 archive/提交中。
- [ ] 公共仓库敏感信息处理方案已执行（私有或当前树+历史脱敏）；复查工作区、`git log -p --all`、tag/分支。
- [ ] fgo-wiki 工作区数据变更单独成 `data:` 提交；不混入功能提交；推送 origin。
- [ ] FGOUID 代码/模板/文档按模块提交；`data/fgo.db` 由契约生成并验证；不手改 DB。
- [ ] 记录本次发布版本：FGOUID commit、fgo-wiki commit、`fgo.db` sha256、pyproject 版本。

### B. 自动检查（发布前在干净克隆/维护环境执行）

```bash
# wiki 侧
cd <fgo-wiki>
FGO_WIKI="$PWD" .venv/bin/python scripts/gen_material_drops.py --check
FGO_WIKI="$PWD" .venv/bin/python -m unittest scripts.test_material_drops
# 有 raw 时：FGO_WIKI="$PWD" .venv/bin/python -m unittest scripts.test_generate_resources

# FGOUID 侧
cd <FGOUID>
FGO_WIKI=<fgo-wiki> bash tools/test.sh -q
python3 tools/check_docs.py --strict
git diff --check
```

- [ ] FGOUID 全量测试通过（含素材卡/文档/DATA_SOURCES/模板占位符）。
- [ ] wiki 契约校验/回归通过（需要 raw 的测试单独确认）。
- [ ] 文档校验 `check_docs.py --strict` 通过；`README` / `AI-INSTALL` / 帮助卡命令与实际一致。
- [ ] 敏感信息扫描通过（工作区 + 历史；真实密钥/个人标识为零）。

### C. 安装/升级演练

- [ ] 全新目录按 README 手动 clone 安装；依赖 `pytakumi`/`pillow`/`qrcode` 正常；重启 core 后插件导入成功。
- [ ] 旧版本升级演练：保留用户数据目录，更新插件，验证 `fgo测试`、`fgo帮助`、个人数据查询。
- [ ] `fgo下载资源` 仅管理员可触发，普通用户得到清晰提示；普通用户不依赖预热也能出图（慢但可用）。
- [ ] 私聊登录/导入/登出流程正常，用户数据只在数据目录，日志不打印凭据/快照内容。

### D. 备份与发布

- [ ] 备份数据库、用户数据目录、配置、缓存策略（只清渲染缓存，不删用户档）。
- [ ] 打 annotated tag（见 §3）并推送两个仓库及服务器裸仓库。
- [ ] `bash tools/deploy.sh --dry-run` 核对远程/步骤；正式部署后确认 `插件FGOUID导入成功` 且无 Traceback。
- [ ] 回滚命令/备份路径已写在值班记录里；必要时能 10 分钟内回滚。

### E. 试运营观察

- [ ] 小范围群/账号灰度；跑冒烟命令（fgo测试/帮助/从者/素材/阵容/日历/个人数据）。
- [ ] 观察日志：渲染失败率、响应耗时、磁盘/内存、缓存增长、错误堆栈；不记录敏感信息。
- [ ] 观察每日 20:00 同步连续 3 天成功；失败有告警与自动/人工回滚。
- [ ] 反馈入口/已知问题列表/维护公告可用；管理员命令限权生效。
- [ ] 明确用户数据保存/删除方式，隐私与免责声明可见。

## 3. 版本管理计划

### 分支与提交

- `master`（FGOUID）/ `main`（fgo-wiki）保持可发布；功能开发用短分支或本地提交队列，合并前测试通过，不允许半成品长期留主干。
- 提交信息建议：`feat(<模块>): …`、`fix(<模块>): …`、`docs(<模块>): …`、`style(<模块>): …`、`data: 每日同步 YYYY-MM-DD`。
- **文档先行**：先改规则/模块文档并单独提交，再提交代码/测试/数据；功能提交必须包含对应测试与文档更新。
- **数据同步单独提交**：`data:` 提交只放同步产物，不混功能代码；不同步/提交无关的日常脏文件。
- 一次提交只解决一个模块/一个功能点；提交前跑对应测试和 `git diff --check`。

### 版本号与 tag

- 试运营阶段用 SemVer `0.x.y` 预发布版本（当前 pyproject `0.1.0`，对应首个试运营候选）。
- 每次可部署的正式提交同时打两个仓库的 tag：
  - FGOUID：`v0.1.0`、`v0.1.1` …（annotated tag）
  - fgo-wiki：`data-YYYY.MM.DD` 或与 FGOUID 对应的 `v0.1.0-wiki`；在发布说明里记录两者对应 commit。
- 发布说明（tag annotation 或 `CHANGELOG.md`）至少包含：新增/修复、数据截止日期、数据库/契约 schema 变化、已知问题、回滚版本。
- 热修复从对应 tag/分支修，合并回主干；紧急部署后补 tag 与说明。
- 禁止在生产插件目录手改代码；禁止对生产 tag force push（历史脱敏这类维护操作需单独窗口、备份、通知）。

### 建议节奏

- 试运营：先小范围灰度 3～7 天，每天检查同步/日志/错误率；稳定后再次版本评审。
- 稳定后转 `v1.0.0`；每日数据同步继续独立 `data:` 提交与 cron，功能发布按 tag。
- 数据源/契约字段变更必须先 wiki 产出并提交，再改 FGOUID 读取；不兼容变更提升 `schema_version` 并写迁移说明。

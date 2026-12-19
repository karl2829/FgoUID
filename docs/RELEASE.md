# 发布与试运营检查清单（v0.1 试运营）

> 适用：FGOUID 插件 + fgo-wiki 数据契约 + 线上 GsCore 部署。
> 最近审计：2026-12-19（脱敏/同步修复后复检）。
> **当前结论：敏感信息与每日同步两个阻塞项已处理；打试运营 tag 前只剩「全新 GsCore 安装/灰度冒烟」「备份与回滚演练」两项。**

## 1. 本次审计记录（2026-12-19）

### 已通过

- **公共仓库脱敏（方案 B 已执行）**：两个 GitHub 仓库与服务器裸仓库已重写历史并 force push；当前树与全部历史中的部署主机/登录用户名、个人测试 QQ/UID、个人提交邮箱、本机家目录路径已清理（改用占位符、合成测试标识、相对源路径或不入库的 `~/.config/fgouid/` 配置）。历史 `.pyc` 缓存已移除。
  - 复检：`git log --all -S<各敏感模式>` 为 0，当前树 `git grep` 为 0；历史扫描仅剩测试文件里的合成假密码字符串。
  - 数据库内源文件路径已改为 `entities/...` 相对路径，历史 SQLite 二进制做等长替换并校验 `PRAGMA integrity_check=ok`。
  - 历史重写前已做全 refs 备份（`~/fgo/release-sanitize-backup-*` 下 bundle），当前未创建任何 tag。GitHub 服务端可能短暂缓存旧对象；如需严格清除，可再联系 GitHub 支持并清理服务器裸仓库旧对象。
- **部署/同步配置外置**：`tools/deploy.sh` / `tools/daily_sync.py` 不再含硬编码主机与本地路径，统一读 `~/.config/fgouid/{server,wiki,deps}`（环境变量 `FGOUID_SERVER` / `FGO_WIKI` / `FGOUID_DEPS` 可覆盖）；本机已创建 600 权限配置，cron 继续可用。
- **fgo-wiki 同步与脏数据已处理**：先修复网络抖动重试（`servant_refresh._get`、`sync_all.py` 每步重试 + 依赖下载重试）和失败日志保留（`daily_sync.py` 保留 80 行并写 `~/fgo/logs/wiki_sync_last.log`），随后执行完整同步成功（全部 23 步），未提交的 22 个修改 + 1 个未跟踪产物作为独立 `data:` 提交（2026-12-19）收口。
- **cron 实测**：2026-12-19 20:00 的 `daily_sync.py` 已全绿完成（wiki 全部步骤成功、落库校验通过、数据提交推送；与本次人工 force push 并行时服务器推送曾失败，已由本轮部署补齐）。
- **FGOUID**：工作区干净；`master` 与 `origin/master` 一致，部署后服务器插件目录将同步到最新。全量测试、`check_docs.py --strict`、`git diff --check` 通过。
- **FGOUID 干净克隆测试**：从 GitHub 全新 clone → 全新 venv → `pip install -r requirements.txt` + `pytest` → `tools/test.sh -q` 全部通过（脱敏后仍通过）。
- **发布包隔离**：`git archive HEAD` 只含 `data/FGOUID/users/.gitkeep`；本机被忽略的用户档/索引/凭据不会进入发布包。
- **fgo-wiki 干净克隆**：`data/material_drops.json --check` 通过；`scripts.test_material_drops` 9 项通过；依赖/测试流程已补到 wiki `README.md` + `requirements.txt`；需要 raw 的 `test_generate_resources` 在维护环境 16 项全通过。
- **文档项**：`README.md` / `docs/AI-INSTALL.md` 已标注 `fgo下载资源` 仅管理员、`fgo.db` 约 15MB；`gacha-history.md` / `profile.md` / `alias.md` / `bond-bonus.md` 模块文档日期与 12-19 代码同步；`tools/check_docs.py --strict` 通过。

### 防敏感信息回灌门禁

- **本地 pre-commit**：`git config core.hooksPath .githooks`（每台机器一次）；提交时自动扫描暂存内容。
- **脚本**：`python3 tools/check_sensitive.py`（当前树）、`--staged`（暂存区）、`--history`（历史新增行）。
  规则覆盖私钥/常见 token/密码赋值/公网 IP/家目录路径/带 QQ/UID 标签的个人标识/个人邮箱；
  只报位置不回显值；合成测试值维护在 `ALLOW_SYNTHETIC_IDS`；非敏感样例行可显式标注 `sensitive-guard: allow`。
- **CI**：`.github/workflows/sensitive-guard.yml` 在 push/PR 运行当前树 + 历史检查；建议在 GitHub 仓库设置里
  开启 **Secret scanning / Push protection**，并把 `scan` 设为分支保护的必需检查（CI 事后检查不能替代分支保护）。
- **流程**：主机/账号/路径只放 `~/.config/fgouid/`（600）或环境变量；文档用占位符，测试只用合成标识；
  `data/FGOUID/users/`、`.env`、密钥文件由 `.gitignore` 拦截；`tools/test.sh` 已内置当前树检查。
- 这是兜底门禁，不替代人工 review；真正凭据即使已 force push，也应立即轮换。

### 仍待完成（打 tag 前）

1. **全新环境安装/上线演练未覆盖 GsCore 端到端**
   - 仓库侧干净克隆测试已过；但还没在全新容器/全新 GsCore 环境按 [AI-INSTALL.md](AI-INSTALL.md)/README 完整走一遍 clone → 依赖自动安装 → 重启 → `fgo测试`/`fgo帮助`/`fgo摩根` 自检。
   - 至少再用一个测试群/测试账号跑一轮系统命令冒烟（含首次无缓存、旧 DB 升级、插件更新后重启）。
2. **备份与回滚演练未做**
   - 发布前备份：`data/fgo.db`、`<gsuid_core>/data/FGOUID/`（用户档、sessions、cards/art 缓存）、插件根目录配置；记录数据库 hash、两个仓库 commit、pyproject 版本。
   - 演练一次：部署失败 → 回退上一版/恢复 DB → 清缓存/必要时重启 → 验证 `fgo测试`；确认回滚步骤不破坏用户数据。
3. **观察期与安全加固**
   - 观察每日 20:00 cron 连续 3 天成功；失败有可见告警。
   - SSH 仅允许密钥登录、关闭密码登录、限制来源；GitHub 旧对象缓存如需清理另办。
4. **没有版本 tag**
   - 当前无任何 git tag；先完成上面 1～2 再打试运营 tag（版本策略见 §3）。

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

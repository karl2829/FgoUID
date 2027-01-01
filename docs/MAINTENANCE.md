# 维护手册（给「没有会话记忆」的下一个自己看）

> 这份文档只写**操作步骤**。字段语义/统计口径看 `DATA-RULES.md`，
> 卡片视觉看 `CARD-STYLE.md`，历史结论看 `TODO.md`。

## 0. 四条铁律

1. **数据准确优先**：拿不到就写「未知」，不猜。
2. **重启前先看有没有同步在跑**（见 §1.3）。
3. **用户数据在数据目录，不在插件目录**：`<gsuid_core>/data/FGOUID/`，
   重装插件不会丢；但也别手贱删。
4. **不把敏感信息提交到公共仓库**：主机/账号/凭据/本机路径只放 `~/.config/fgouid/` 或环境变量；
   文档用占位符、测试用合成标识。每台机器先安装一次：
   `git config core.hooksPath .githooks`（提交前自动检查暂存区）；改完跑 `python3 tools/check_sensitive.py`，
   发布前再跑 `--history`。详见 `tools/README.md` 与 `docs/RELEASE.md`。

## 0.5 两个仓库的分工（谁负责什么）

| 仓库 | 路径 | 分支 | 作用 |
|---|---|---|---|
| **fgo-wiki** | `~/fgo-wiki`（属主为 wiki 运行账号，维护者已加 ACL 可读写）| `main` | 数据仓库：抓 Atlas/官网 → `raw/` → 解析成 `entities/*.md`，插件从这里同步 |
| **FGOUID** | `~/fgo/FGOUID` | `master` | 插件本体，只读 fgo-wiki |

维护者（AI 助手）**同时负责两边**。wiki 侧不需要切账号，直接用：

```bash
# 单个从者重生成 canonical MD + references（无区服目录）
cd ~/fgo-wiki
FGO_WIKI=~/fgo-wiki .venv/bin/python scripts/gen_canonical_servants.py --ids <从者id>
FGO_WIKI=~/fgo-wiki .venv/bin/python scripts/gen_references.py
# 需要更新机器契约时
FGO_WIKI=~/fgo-wiki .venv/bin/python scripts/gen_servant_cards.py

# 提交（只加自己改的文件）
git add entities/servants/<id>.md references/lore/<id>.md references/voices/<id>.md
git commit -m "data(servant): ..."
git push origin main
```

> 维护机给维护者账号配置 ACL 写权限（`setfacl -R -m u:<维护者>:rwX <fgo-wiki>`），无需切换 wiki 属主账号；属主账号只读该目录。

**特殊从者登记表**：`fgo-wiki/data/special_servants.json`（哪些从者多技能/多宝具、
`np_nums` 等）。改它之后要重生成对应 MD，再跑插件同步：

```bash
cd ~/fgo/FGOUID
```

## 1. 部署

### 1.0 本机部署配置（不进仓库）

仓库不保存服务器地址/维护机路径；`tools/deploy.sh` 与 `tools/daily_sync.py` 从下面文件读取，环境变量 `FGOUID_SERVER` / `FGO_WIKI` / `FGOUID_DEPS` 可覆盖：

```bash
mkdir -p ~/.config/fgouid
printf '%s\n' '<部署用户>@<部署主机>' > ~/.config/fgouid/server
printf '%s\n' '<fgo-wiki 路径>' > ~/.config/fgouid/wiki
chmod 700 ~/.config/fgouid
chmod 600 ~/.config/fgouid/server ~/.config/fgouid/wiki
```

- 凭据/私钥不入仓库、不进日志；文档里 `<部署用户>@<部署主机>`、`~/fgo/FGOUID`、`~/fgo-wiki` 为占位写法。
- cron 运行时同样依赖 `~/.config/fgouid/server`（用户数据目录权限需为 600）。

### 1.1 推代码（两个远端）

```bash
cd ~/fgo/FGOUID
git add -A && git commit -m "..."
git push origin master        # GitHub
git push server master        # 服务器上的裸仓库
```

> 服务器从 GitHub 拉经常超时，所以专门配了 `server` 远端（`/opt/ng-data/repos/FGOUID.git`）。

### 1.2 服务器更新

```bash
ssh <部署用户>@<部署主机>
cd /opt/ng-data/gscore/plugins/FGOUID
git fetch /opt/ng-data/repos/FGOUID.git master
git reset --hard FETCH_HEAD
```

> 代码仓库里的 `data/fgo.db` 只是冻结 bootstrap，不再随每日数据变化；实际查询使用
> GsCore 数据目录的运行时 DB，由每日同步独立更新，所以 `git reset` 不需要碰数据库。
> 改了 Python 代码/模板才需要清缓存 + 重启。

改了模板/卡片样式后，**必须清渲染缓存**，否则一直返回旧图：

```bash
docker exec ng-gscore sh -c "rm -f /gsuid_core/data/FGOUID/cards/*.img /gsuid_core/data/FGOUID/*.img"
```

### 1.3 重启（有纪律）

```bash
# ① 先看有没有人在同步
docker logs ng-gscore --since 5m 2>&1 | grep -E "同步进度|同步完成|开始首次"
#   有「同步进度 x/y」且 x < y → 等它跑完（每个池约 0.45s）
#   没有 → 直接重启
docker restart ng-gscore
# ② 确认插件起来了
docker logs ng-gscore --since 2m 2>&1 | grep "插件FGOUID导入成功"
```

**没有同步在跑就可以直接重启**（维护者已授权）；有同步在跑必须等。

## 2. 数据更新（周期性）

> **2026-12 起数据链路已收口：结构化数据全部来自 fgo-wiki（正式机器契约为 `data/*.json`），
> FGOUID 的数据同步链（`tools/sync_*.py`、`tools/sync_all.py` 及 `tools/*.sh`）构建期不直连 Atlas/Mooncell/官网等数据源**（`tests/test_data_contract.py` 门禁）。登录、发布、部署等运维 CLI 与运行时例外见 `ARCHITECTURE.md` §3.1。

### 2.0 两种更新路径

| 场景 | 怎么做 |
|---|---|
| **日常（推荐）** | 什么都不用做：20:00 cron 跑 fgo-wiki `scripts/daily_sync.py`（wiki 同步 → 仅提交推送 `entities/data/references` 到 `main`）；20:30 cron 跑 FGOUID `tools/daily_sync.py`（校验 wiki 已发布 → 本地重建 → 门禁 → GitHub Release + 服务器运行时 DB）。日志：`~/fgo/logs/wiki_sync.log`、`~/fgo/logs/daily_sync.log` |
| **想立刻更新** | 先 `cd ~/fgo-wiki && ~/fgo/.venv/bin/python scripts/daily_sync.py`（同步+提交+推送 `main`），再 `cd ~/fgo/FGOUID && python3 tools/daily_sync.py`（落库+发布；加 `--no-deploy` 只构建+门禁，不发布/不改线上）|
| **只更新数据、不改代码** | 同上；wiki `main` 无新提交时 FGOUID 自动跳过落库（`--force-db` 可强制）；每日发布不修改 FGOUID master |
| **改了代码/模板** | 走 §1 部署（测试 → 提交 → 服务器 reset → 清缓存 → 重启）；DB 相关 schema 变更需先提升 `DB_SCHEMA_VERSION` 并部署代码，再跑每日同步 |

### 2.1 手动分步（排查时用）

```bash
# ① wiki 侧：同步 + 提交 + 推送 main（FGOUID 只消费已发布 main）
cd ~/fgo-wiki
~/fgo/.venv/bin/python scripts/daily_sync.py

# ② FGOUID 侧：只读已发布 wiki 产物落库（--no-deploy 只构建+门禁）
cd ~/fgo/FGOUID
FGO_WIKI=~/fgo-wiki python3 tools/daily_sync.py --no-deploy
FGO_WIKI=~/fgo-wiki python3 tools/sync_all.py --check
```

wiki 的 `sync_all.py` 步骤：从者/礼装/活动/道具/御主礼装/纹章/活动奖励 + **`atlas_exports`**（下载
war/shop/gacha/basic_equip）+ **`data_artifacts`**（生成 `data/*.json`）+ **`bond_svt`**（Mooncell 校订名单）+ **`official`**（抓官网公告并清洗成 `data/official_announcements.json`，soft 步骤）。

### 2.1.1 从者 raw 刷新（ETag 增量，CN+JP）

以前只拉「本地没有的 id」，已实装从者**永远不刷新**（日服新开强化本、国服实装强化都发现不了）。
现在改为 ETag 增量（`wiki/scripts/servant_refresh.py`）：

| 时机 | 开销 |
|---|---|
| 平时（无游戏更新）| 2 个条件请求（If-None-Match → 304），KB 级 |
| 游戏更新日 | 下载 CN/JP 全量导出各约 57/67MB → 对比签名 → 只对变化/新增的 id 单条重拉（0.6s/条，保留 lore）|
| 手动全量 | `python3 scripts/fetch_servants.py` + 删除状态文件 `data/servant_sync_state_*.json` 即可强制全量 |

- 签名覆盖：技能/宝具版本（priority/condQuestId/id）、灵衣、名称/图鉴号 → 强化一定会触发。
- 状态：`data/servant_sync_state_CN.json` / `_JP.json`（etag + 每个 id 的签名）。
- 之后 `generate_all_servants.py --changed` 只重生成「raw 比 MD 新」的 MD，`strengthenings` / `cards_jp` 等产物自动重算。
- cno=0 的未实装/数据挖掘占位不生成 MD，不参与图鉴/待强化。

### 2.1.2 数据契约变更（新增字段/新表）

顺序不能反：**先在 wiki 产出 `data/*.json` 并提交 → 再改 FGOUID 的 sync 去读**。
FGOUID 的 sync 必须校验 `schema_version`，缺产物时直接报错，不要回退网络。

### 2.1.2 素材预热（热点分档）

`fgo下载资源`（**仅管理员**）按 `docs/ASSETS-HOT.md` 的新分档在后台连续下载（默认 4 路并发）：
T0 全部头像（含 1–3★）+ 道具图标；T1 4/5★ 技能图标 + 五星单张主立绘；默认只下 T0+T1（约 127MB），
启动时与每 6 小时还会自动对账补齐 T0+T1。T2 是五星其它立绘/四星立绘，查询时按需并后台预取一张；
`fgo下载资源 全部` 才带上 T2–T4（羁绊礼装与礼装头像）。进度以磁盘文件为准；`fgo下载资源 状态/重试` 可查进度/清失败冷却。

### 2.1.3 DB 产物与运行时自动更新

- 仓库 `data/fgo.db` 是**冻结 bootstrap**，每日同步只临时写入用于构建/测试，结束后恢复，不再提交到 FGOUID master。
- 每日同步把产物发布为 GitHub Release：
  - tag：`db-YYYYMMDD`；
  - assets：`manifest.json`（版本/schema/sha256/size/关键表行数/来源 commit）+ `fgo.db`；
  - 默认保留最近 7 个 DB Release（`FGOUID_DB_KEEP_RELEASES` 可调）。
- 服务器运行时 DB：`/gsuid_core/data/FGOUID/fgo.db`（宿主机 `/opt/ng-data/gscore/data/FGOUID/fgo.db`），每日同步通过 SSH 上传、校验 sha256/schema/integrity/表行数后原子替换，保留 `fgo.db.prev`。
- 门禁（任一失败不发布）：
  - `PRAGMA integrity_check`；
  - 关键表行数相对上一版异常下降；
  - `DB_SCHEMA_VERSION` 与线上插件代码一致；
  - `tools/test.sh -q`、`tools/check_docs.py --strict`、敏感检查；
  - 发布前要求 FGOUID 在干净的 `master` 且与 `origin/master` 一致。
- 插件启动时强制检查一次；每天 20:00–20:40（Asia/Shanghai）发布窗口每 5 分钟检查一次、窗口外每小时兜底，失败按 10/20/30 分钟退避；只比对 `manifest.json` 的 sha256（GitHub API 用 ETag 条件请求），有变化才下载校验并更新自己的运行时 DB；失败保留旧库，不打扰用户。没有网络时继续使用已有/bootstrap 库。服务器上的 ng-gscore 仍由 daily_sync 发布时直接替换运行时 DB（0 延迟），轮询只影响其他独立安装的机器人。
- 所有 GsCore 机器人主人不需要手动执行 `fetch_db` 或改文件；更新插件代码并重启后自动迁移。
- 本地需要用最新数据测试时，在 **已发布** wiki `main` 上跑 `python3 tools/daily_sync.py --no-deploy`（只构建+门禁，不改线上）或 `python3 tools/daily_sync.py`（会恢复 bootstrap），或从 GitHub Releases 手动下载当前产物。`--dry-run` 只检查 wiki 发布状态与上次构建记录，不运行任何同步。
- **FGOUID 失败补偿**：标准 20:30 运行 exit != 0 时写失败标记 `~/.config/fgouid/daily_sync_failed.json`；crontab 另有 21:00 / 21:30 / 22:00 / 22:30 四条 `daily_sync.py --retry-if-failed`，当天有失败标记才补跑，最多 5 次（首次 + 4 次）；即使无失败标记，若检测到 wiki 发布了尚未消费的新提交也会补拉构建。成功清除标记。告警追加到 `~/fgo/logs/daily_sync_alerts.log`，另可在 `~/.config/fgouid/alert_webhook`（600，或环境变量 `FGOUID_ALERT_WEBHOOK`）配置通用 webhook（POST JSON `{"text": ...}`）；首次失败、补跑达上限、以及恢复成功都会告警。`--dry-run` / `--no-deploy` / `--force-db` 手工运行不写标记、不触发自动补跑。
- **fgo-wiki 失败补偿**：标准 20:00 运行 `scripts/daily_sync.py` 失败时写 `~/.config/fgo-wiki/daily_sync_failed.json`；cron 在 20:35 / 20:50 / 21:05 / 21:20 运行 `--retry-if-failed`（最多 5 次），告警写 `~/fgo/logs/wiki_sync_alerts.log`（可选 webhook：`~/.config/fgo-wiki/alert_webhook` 或 `FGO_WIKI_ALERT_WEBHOOK`）；日志见 `~/fgo/logs/wiki_sync.log`。FGOUID 不负责 wiki 同步/提交/推送，wiki 未发布时 FGOUID 拒绝构建。

### 2.2 新从者上线后

**完整流程见 [`NEW-SERVANT-FLOW.md`](NEW-SERVANT-FLOW.md)**：API 监控 → 拉 JP raw → 中文试译（含人工修正）→
通用解析回归（如缺数值）→ wiki `scripts/daily_sync.py` → FGOUID `tools/daily_sync.py` → 验证/测试 → 补提交。日常按此顺序跑两条每日同步即可。

```bash
python tools/sync_ascension.py       # 补充：按灵基补阵营/属性/特性（daily_sync 已含该步）
python tools/make_pool_short.py      # 补充：新卡池补短名（只补缺失，不动手工条目）
```

`sync_ascension.py` 命中率不高是正常的：**只有属性随灵基变化的从者**才有行
（目前 458 位里 58 位有）。看到「覆盖 58 位」不要以为失败。

### 2.3 新卡池 / 活动

| 要做什么 | 改哪里 |
|---|---|
| 新卡池上卡片后名字太长/看不懂 | 手工加 `overrides/gacha_short_manual.json`（`{池ID: 短名}`，优先于自动生成）|
| 当前周回活动换了（`fgo阵容` 指错活动）| 改 `overrides/event_schedule.json`（`start/end/query`，知道 qid 就填 `qid`）|
| UP 名单不全（歪/UP 判错）| 改 `overrides/gacha_featured.json` |

改完这两张 JSON 不需要重启（下次查询自动读），但要确认缓存没把旧结果顶上：
`fgo阵容` 的当前活动有 30 分钟缓存，急着看就重启或等半小时。

### 2.3.1 跨年（一年一次）

**完整清单见 [`YEARLY-ROLLOVER.md`](YEARLY-ROLLOVER.md)**。国服新年池 2026-12-29 开池，**2027 游戏年度从 2026-12-29 开始**（不是 1 月 1 日，也不是固定 12-30）。开池前先执行：

```bash
cd ~/fgo/FGOUID
python3 tools/annual_snapshot.py --year 2026            # dry-run 看汇总
python3 tools/annual_snapshot.py --year 2026 --apply    # 冻结 snapshots/year_agg/prev_model
```

年度边界统一由 `core/game_year.py` 从 `gacha_names` 的新年池开池时间计算；缺记录回退 12-29。开池后按清单验证 `fgo年抽卡记录`、`fgo时间轴` 与 `fgo年终总结 2026`。

### 2.4 羁绊加成礼装的国服进度 / 译名

数据来自 wiki 的 `data/ce_regions.json`（有国服名 = 国服已实装，否则标「日服」）。

```bash
# wiki 侧刷新（需要 raw 里有最新礼装）
cd ~/fgo-wiki && FGO_WIKI=~/fgo-wiki \
  ~/fgo/.venv/bin/python scripts/gen_machine_data.py

# 插件侧校验
cd ~/fgo/FGOUID && FGO_WIKI=~/fgo-wiki python3 tools/verify_bond_bonus.py
```

### 2.5 羁绊加成礼装的达标从者

数据来自 wiki 的 `data/bond_bonus_svt.json`（`scripts/gen_bond_bonus_data.py` 用 Mooncell 特性页校订）。

```bash
# wiki 侧刷新
cd ~/fgo-wiki && FGO_WIKI=~/fgo-wiki \
  ~/fgo/.venv/bin/python scripts/gen_bond_bonus_data.py

# 插件侧对比/写入
cd ~/fgo/FGOUID && FGO_WIKI=~/fgo-wiki python3 tools/sync_bond_bonus_svt.py --dry
```

为什么必须用 Mooncell：有的从者只有穿特定灵衣才追加该特性（如「持有灵衣之人」），
本地 `servant_entities.traits` 没有这类条件特性。

### 2.6 概念礼装

礼装数据更新由 fgo-wiki 负责（FGOUID 不再有 `update_ce.sh`，也不直连 Atlas 导出）：

```bash
cd ~/fgo-wiki
~/fgo/.venv/bin/python scripts/daily_sync.py   # 同步（含礼装 raw 刷新 + canonical MD）→ 提交并推送 main

# 在 FGOUID 侧消费已发布 main（--no-deploy 只本地构建+门禁，不发布/不改线上）
cd ~/fgo/FGOUID
python3 tools/daily_sync.py --no-deploy
```

需要单独补礼装时，仍在 wiki 侧运行 `scripts/generate_ce.py --force` 与 `scripts/gen_canonical_ce.py`；生成的数据必须先在 wiki 侧提交并推送 `main`（可走 `scripts/daily_sync.py` 或手动 `data:` 提交），FGOUID 才会消费。不要从 FGOUID 直连 Atlas，也不要手动提交 `data/fgo.db`（每日产物走 Release + 运行时 DB）。

## 3. 人工维护文件一览（`overrides/`）

| 文件 | 作用 | 谁生成 |
|---|---|---|
| `aliases.json` | 产品查询别名补充（宝石翁/黑杯/所长等）| 人 |
| `gacha_short.json` | 卡池短名（**脚本生成，别手改**）| `tools/make_pool_short.py` |
| `gacha_short_manual.json` | 卡池短名（**手写，优先**）| 人 |
| `gacha_names_manual.json` | 卡池名/时间人工补录（迁移候选）| 人 |
| `gacha_featured.json` | 卡池 UP 名单补录（迁移候选）| 人 |
| `event_schedule.json` | 周回活动时间表（当前活动判定；迁移候选）| 人 |
| `pool_spook.json` | 歪池范围人工指定 | 人 |
| `summary_battles.json` | 年度总结战历配置 | 人 |
| `year_pick.json` | 年度自选次数/活动窗/赠送从者 | 人 |
| `year_record.json` | 用户年度记录人工修正 | 人 |

数据归属与迁移分层见 `docs/adr/0019-overrides-ownership.md`；别名清理例外已迁至 wiki `data/alias_exceptions.json`。

## 4. 用户数据（`<gsuid_core>/data/FGOUID/`）

```
users/<region>/<fgo_uid>.json.gz     # 每个玩家的档案（model + meta）
users/index.json            # QQ → 区服:UID
sessions/<qq>.json          # 登录会话（约 1 小时有效）
sessions/hist_tmp/          # 同步中间文件
feedback.jsonl              # 问题反馈（只追加）
cards/*.img                 # 渲染缓存（可随时删）
*.img                       # 根目录独立缓存：ce_*.img / help_*.img（改样式也要清）
```

备份：

```bash
docker exec ng-gscore sh -c "tar czf /tmp/fgouid_users.tar.gz -C /gsuid_core/data/FGOUID users sessions"
docker cp ng-gscore:/tmp/fgouid_users.tar.gz ./
```

## 5. 排查（常见症状 → 看什么）

| 症状 | 先查 |
|---|---|
| 某指令不出图 | `docker logs ng-gscore --since 5m \| grep "渲染失败"` |
| 登录没反应 | `grep "登录同步失败\|取消\|resCode"`；确认用户发的是 `fgo登录` 不是繁体 |
| 同步很久 | `grep "同步进度"`；一个池 0.45s，首同步几十秒正常 |
| 数字不对 | 先看 `DATA-RULES.md` 对应口径，再查 `meta.sync` 里的原始字段 |
| 卡片还是旧样式 | 清 `cards/*.img` 与根目录 `*.img`（ce_*/help_*）后按需重启 |
| 前缀不生效/重复回复 | 看 `<gsuid_core>/data/plugins_configs/FGOUID.json` 的 `force_prefix`/`allow_empty_prefix` |

单点复现（不经过 QQ）：

```bash
bash ~/fgo/tools/ws_test.sh "fgo我的图鉴" 30
# ws_test.sh 在工作区根目录，不在 FGOUID/tools；取图见 HANDOFF「第 4 步」
```

## 6. 仓库卫生

`data/fgo.db` 每日版本不再进入 FGOUID Git 历史；`data/fgo.db` 在当前树中保留为冻结 bootstrap。

2026-12-27 试运营期间已执行一次历史清理：旧 `data/fgo.db` blob 已从 `master` 历史移除并 force push 到 `origin`/`server`，当前历史只保留 HEAD 的 bootstrap。清理前的完整 bundle 与 DB/Release 备份保留在维护机备份目录。清理前 clone 的其他机器人目录会与新历史分叉，需要重新 clone（不影响 `<gsuid_core>/data/FGOUID` 用户数据）；新 clone 正常。旧的 `tools/prune_db_history.sh` 已于 2026-12-27 移除；DB 发布统一走 `daily_sync.py` + GitHub Release。

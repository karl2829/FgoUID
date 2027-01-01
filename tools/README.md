# tools/ —— 运维与开发脚本

**这些脚本不参与运行时**，只在开发/部署时手动执行。

三类用途：

| 前缀 | 用途 | 典型命令 |
|---|---|---|
| `sync_*.py` | 把 fgo-wiki 的数据同步进 `data/fgo.db` | `python tools/sync_all.py` |
| `render_*.py` / `asset_manifest.py` | 离线渲染、素材清单（排查版式用） | `python tools/render_card.py 105300` |
| `check_sensitive.py` | 发布前/提交前敏感信息门禁（当前树、暂存区、历史） | `python3 tools/check_sensitive.py` |
| `deploy.sh` | **一键部署**：推两远端 → 服务器 reset → 清 `cards/*.img` → 等同步 → 重启 → 校验导入 | `bash tools/deploy.sh`（`--no-restart` 只更新代码） |

> 礼装数据更新入口在 fgo-wiki 侧（`scripts/generate_ce.py` / `scripts/gen_canonical_ce.py`，日常随 `scripts/sync_all.py`）；FGOUID 不再维护 `update_ce.sh`，构建期脚本也不直连 Atlas/Mooncell/官网（`tests/test_data_contract.py` 门禁，覆盖 `.py`/`.sh`）。

数据源位置：所有脚本默认读 `~/fgo-wiki`，可用环境变量覆盖：

```bash
FGO_WIKI=/path/to/fgo-wiki python tools/sync_all.py --check
```

规则：**新增同步脚本要登记到 `sync_all.py` 的 `STEPS` 里**，否则不会被一键同步跑到。

## 敏感信息门禁

提交前检查当前树/暂存区/历史，防止主机地址、账号标识、密钥、凭据再进入公共仓库：

```bash
python3 tools/check_sensitive.py            # 当前树
python3 tools/check_sensitive.py --staged   # 只查暂存区（pre-commit 用）
python3 tools/check_sensitive.py --history  # 历史新增行（CI / 发布前复核）
git config core.hooksPath .githooks         # 安装本地 pre-commit 钩子（每台机器执行一次）
```

规则只报告 `文件:行 [规则]`，不回显值；合成测试标识在脚本 `ALLOW_SYNTHETIC_IDS` 中维护。
密钥/主机/本机路径放 `~/.config/fgouid/` 或环境变量，文档一律用占位符；CI 见 `.github/workflows/sensitive-guard.yml`。
该脚本是兜底，不能替代 GitHub Secret Scanning / Push Protection 和人工 review。

## 部署

`bash tools/deploy.sh` 等价于 HANDOFF 第 6 步的 ①~⑤，并自动遵守重启纪律：
日志里出现「同步进度 x/y」且 x<y 时会等待（最多 10 分钟）再重启；
重启后还会轮询 WS 端口 8765 就绪（避免紧接着发指令 ConnectionRefused）。

- `--no-restart`：只 reset + 清缓存，不重启（纯文档/模板改动可先这样）
- `--dry-run`：只打印步骤

## 实测出图（ws_test 不在本目录）

`ws_test.sh` 在工作区根目录 `~/fgo/tools/ws_test.sh`，**不在 `FGOUID/tools/`**；部署/同步路径读 `~/.config/fgouid/`；
它通过模拟 WS 适配器向服务器上的 GsCore 发一条指令，需要 `~/.ssh/id_ed25519_gscore`、
服务器 `<部署用户>@<部署主机>` 和容器 `ng-gscore`。取图命令见 `docs/HANDOFF.md` 第 4 步。

没有 SSH/ws_test 时用本目录的离线渲染：
- `render_card.py`：从 `data/fgo.db` 渲染一张从者卡；
- `render_base.py`：历史骨架评审工具（渲染 `templates/base_card.html`；该模板已无业务引用）；
- 时间轴/排行等：写临时脚本调用对应 card 模块的 `get_png`，用合成 model 或已保存的 `users/<region>/<uid>.json.gz`。

## 文件一览

| 文件 | 作用 |
|---|---|
| `audit_gacha_data.py` | 只读审计卡池/福袋基础数据：有效 featured、补录覆盖、缺失名单、池名/同名候选；见 `docs/GACHA-DATA-AUDIT.md` |
| `asset_manifest.py` | 统计所有从者卡引用了哪些素材（决定什么随包、什么按需拉） |
| `fix_default_aliases.py` | 把「同名从者」里指错本体的默认别名挪回编号最小的那位 |
| `rebuild_pools.py` | 一次性迁移：用已存的 meta.sync.hist 重建「按池聚合」的卡池结构 |
| `render_base.py` | 渲染历史基础模板 `templates/base_card.html`（已无业务引用，仅版式评审参考）|
| `render_card.py` | 从 FGOUID 数据库渲染一张从者卡（开发期自测用，不需要 GsCore） |
| `render_help.py` | 渲染 fgo帮助 卡片图（构建期一次性生成 ``assets/help.png``，作为渲染失败时的兜底） |
| `self_login.py` | **部署者自用**：扫码（或账号密码）换 `access_key` 存到 `~/.config/fgouid/`（600），之后 `fgo刷新` 会话过期自动续期。无指令入口、密码不落盘；实现与排查见 [SELF-LOGIN.md](SELF-LOGIN.md) |
| `sync_all.py` | 一键跑完全部 wiki → fgo.db 的同步脚本，并对比条数 |
| `daily_sync.py` | 每日（20:30）只消费已发布 wiki `main` → 构建/门禁/发布 DB；不运行 wiki 同步、不提交 wiki；失败补偿 `--retry-if-failed`（21:00/21:30/22:00/22:30，并检测 wiki 新提交补拉） |
| `sync_bond_bonus.py` | 读 wiki `data/bond_bonus.json`（条件/达标名单契约）入库 `bond_bonus` / `bond_bonus_svt` |
| `sync_bond_ce.py` | 同步「羁绊礼装 ↔ 从者」映射到 fgo.db |
| `sync_bondce.py` | 读 wiki `data/bondce.json` 固化成 `card/bondce.json`（不再 import wiki card-render） |
| `sync_cards_all.py` | 读 wiki `data/servant_cards.json`（含 `art_urls` / 特殊从者 `skill_modules`、`np_variants`）写 `servant_card_entities` |
| `sync_cards.py` / `sync_cards_jp.py` | **已退役**：只保留文件名转调 `sync_cards_all.py`（单行表 `servant_card_entities`） |
| `sync_ce.py` | 读 wiki `data/ce_details.json` 写礼装详情（卡面/效果/ATK/HP/图鉴/解说） |
| `sync_ce_names.py` | 把 Atlas 的礼装名写进 fgo.db（ce_names），补 wiki 未收录的礼装 |
| `sync_from_wiki.py` | 读 wiki `data/{servants_base,craft_essences,events_gacha}.json` 生成基础索引；不再解析 MD |
| `sync_gacha_ids.py` | 用 Atlas 的 nice_gacha 补齐「游戏里的 gachaId → 卡池名」映射 |
| `sync_mystic.py` | 读 wiki `data/mystic_codes.json` 入库御主礼装 |
| `sync_quests.py` | 把 Atlas 的关卡名写进 fgo.db（通关一览用） |
| `sync_ascension.py` | **按灵基同步从者阵营/副属性/特性**（fgo-wiki 只有基础灵基，梣/有珠/所长这类靠它）|
| `make_pool_short.py` | 生成卡池短名表 `overrides/gacha_short.json`（卡片上的一行池名）|
| `sync_servant_cno.py` | 补全 servant_cno（图鉴编号 ↔ 内部 svtId） |
| `sync_servant_materials.py` | 从 fgo-wiki `data/servant_materials.json` 同步灵基/技能/追加技能素材需求到 `servant_materials` |
| `sync_gacha_probability.py` | 从 fgo-wiki `data/gacha_probability.json` 同步全局抽卡概率/保底规则到 `gacha_probability`（单行 JSON）|
| `annual_snapshot.py` | 跨年一次性冻结现有用户的上一游戏年度 `snapshots`/`year_agg`/`prev_model`（默认 dry-run；`--year YYYY --apply`）|
| `sync_shops.py` | 把 Atlas 的商店表写进 fgo.db（shop_names），用于识别每月兑换项 |
| `sync_voice.py` | 读 wiki `data/voices.json` 写 `svt_voice`（只取文字，不碰音频） |

## 开发期素材生成
- `make_card_assets.py` —— 需设置 `FGO_APK_SLICES`（不再默认读 wiki raw）；生成 `assets/cards/{cmd,crit,np}_{buster,arts,quick}.png`（解包卡底 + 颜色图标 + 自绘文字，字体用随包 Noto Serif SC Black（有 fonts_local 商业字体则优先））；换字/换色改 `TEXTS`/`ACCENT` 重跑。
- `make_theme_assets.py` —— 生成共享主题层星点底纹 `assets/theme/stars.png`（固定种子，重复生成一致；改了底纹后需清卡片缓存并重出试点卡验收）。
- `make_class_icons.py` —— **优先解包**：映射解包 `DownloadClassIconsAtlas` 的 82×82 切片（15 职阶 × 金/银/铜，含特殊职阶与兽阶）生成统一 176×176 `assets/cls_<class>{,_silver,_bronze}.png`；缺解包切片会列清单并非零退出，提醒维护者补充，不抓 CDN/不重绘；`cls_unknown.png` 暂时保留问号占位并提醒补充 unknown 解包图；删除旧编号备用图；改完清缓存并复出相关卡片。
- `make_rank_icons.py` —— 生成排名/统计前三名徽章 `assets/rank_1~3.png`（192×192，金/银/铜月桂+数字 1/2/3，1 名小星冠；依赖 `assets/emblem.png` + 随包 Noto Serif 字体；改完需清缓存并复出抽卡排行/素材掉落/档案/硬币卡）。

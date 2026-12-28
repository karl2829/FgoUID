# 以 fgo-wiki 为数据基准：可行性报告

> 问题：FGOUID 的数据来源太杂（游戏快照 / wiki / Atlas 直连 / Mooncell / Chaldea / 官网 / 人工表），
> 缺少单一基准线。提议：**一切结构化数据以 fgo-wiki 为准**，维护好 wiki 就能保证 FGOUID 准确。
> 本文是调研结论：哪些能收、哪些不能、怎么收、代价多大。
>
> **状态更新（2026-12-28）**：官网公告展示数据已由 fgo-wiki 产出（`data/official_announcements.json`，FGOUID 经 `tools/sync_official.py` 落库）；维护公告订阅推送保留为 FGOUID 运行时例外（只写 `fgouid.db`、不回写 wiki）。运行时例外清单见 `ARCHITECTURE.md` §3.1。

## 一、结论（先看这里）

**方向可行，且推荐做，但要把「数据」和另外三层分开：**

| 层 | 内容 | 是否收进 wiki |
|---|---|---|
| **数据层**（结构化数据）| 从者/礼装/御主礼装/活动/卡池/关卡/商店/羁绊/图鉴编号/别名/特性 | ✅ **以 wiki 为唯一基准** |
| **用户层**（账号数据）| 登录快照：持有从者、抽卡记录、羁绊、硬币、进度 | ❌ 本质是用户数据，不进 wiki |
| **素材层**（图片）| 头像、立绘、图标、横幅 | ⚠️ 不纳入「数据基准」；可另做镜像（可选）|
| **动态层**（社区）| Chaldea 共享阵容、官网公告 | ⚠️ 阵容保持外链；官网公告展示数据已搬 wiki（2026-12-28）；维护订阅推送保留 FGOUID 运行时例外 |

目标状态：**FGOUID 构建期外网请求清零**（除执行 wiki 同步本身），
所有表由 wiki 的版本化产物生成；数据出问题时先查 wiki，再查 FGOUID。

## 二、现状盘点

### 2.1 20 张表的来源

| 来源 | 表 | 数量 |
|---|---|---|
| **已在 wiki**（MD/raw 派生）| `servants`、`servant_cards`、`craft_essences`、`ce_details`、`mystic_codes`、`events`、`gacha`、`bond_bonus`、`svt_voice`、`aliases` | 10 |
| **FGOUID 直连外网** | `servant_cno`、`ce_names`、`gacha_names`、`quest_names`、`shop_names`、`bond_ce`、`svt_ascension`、`bond_bonus_svt` | 8 |
| **历史表（无同步工具）** | `weekly_sets` | 1 |

即：**一半已经收进来了**，剩下 8 张是这次要处理的。

### 2.2 FGOUID 构建期直连清单（9 处）

| 工具 | 直连 | 用途 |
|---|---|---|
| `sync_ascension.py` | Atlas `nice/CN/servant/{id}` | 按灵基的阵营/副属性/特性 |
| `sync_servant_cno.py` | Atlas `export/{CN,JP}/basic_servant.json` | 图鉴编号 |
| `sync_ce_names.py` | Atlas `export/CN/nice_equip.json` | 礼装名 |
| `sync_bond_ce.py` | Atlas `export/CN/basic_equip.json` | 羁绊礼装→从者 |
| `sync_gacha_ids.py` | Atlas `export/{CN,JP}/nice_gacha.json` | 游戏 gachaId→池名/UP |
| `sync_quests.py` | Atlas `export/CN/nice_war.json` | 关卡名 |
| `sync_shops.py` | Atlas `export/CN/nice_shop.json` | 商店名 |
| `verify_bond_bonus.py` | Atlas `nice/{region}/equip/{id}` | 羁绊礼装国服/日服状态 |
| `sync_bond_bonus_svt.py` | Mooncell 特性页 | 羁绊礼装达标名单 |

### 2.3 wiki 现有产物与缺口

| 项 | 现状 |
|---|---|
| `entities/`（MD）| **5305 个文件 / 35MB，已入 git**，每日同步更新 |
| `raw/`（原始 JSON）| **396MB，全部被 `.gitignore` 忽略**（0 个入库）|
| `data/`（结构化产物）| 42 个 JSON 已入库（alias_map、gacha_mapping、costumes…）|

**关键发现：`raw/` 不进仓库。** 现在说「以 wiki 为准」，实际基准是「这台机器上的 wiki 工作区」，
不是仓库；机器/raw 丢了就不可再生（entities 可重建，但需要重新拉 raw）。

**可解析资产**：
- 从者 MD 头部有 `图鉴编号` → `servant_cno` 可派生（无需网络）。
- 礼装 MD 有名称 → `ce_names` 可派生。
- 从者 raw 的 `ascensionAdd`（attribute/individuality/ascension+costume 按形态）→ `svt_forms` 可派生。
- 其余 5 项（basic_equip / nice_gacha / nice_war / nice_shop / Mooncell 特性页）wiki 没有现成产物，
  需要新增「抓取 → 版本化产物」。

## 三、目标架构

```
┌─────────────────────────────────────────────────────┐
│ fgo-wiki（唯一基准）                                  │
│  entities/*.md        ← 人读                          │
│  data/*.json          ← 机器读（版本化契约）            │
│    ├ ascension.json       （战斗形象/阶段/灵衣数据）      │
│    ├ gacha_ids.json       （游戏 gachaId→池名/UP/时间） │
│    ├ quests.json          （关卡名）                   │
│    ├ shops.json           （商店名）                   │
│    ├ bond_ce.json         （羁绊礼装↔从者）             │
│    ├ bond_bonus_svt.json  （羁绊加成达标名单）           │
│    └ official_announcements.json（官网公告）            │
│  （raw/ 只是本地缓存，不作为契约）                       │
└─────────────────────────────────────────────────────┘
                 │ 每日 20:00 wiki scripts/daily_sync.py（同步→提交推送 main）
                 ▼
┌─────────────────────────────────────────────────────┐
│ FGOUID（只消费已发布 main，构建期零外网）                │
│  tools/sync_*.py  →  fgo.db（20 张表）                │
│  20:30 每日发布 → GitHub Release + 运行时 DB（不进 master）│
└─────────────────────────────────────────────────────┘
                 │
                 ▼
        卡片渲染（快照 + DB + 素材 CDN）
```

**契约原则**：
1. FGOUID 的 `tools/` 里不允许出现 `api.atlasacademy.io` / Mooncell / `api.biligame.com`（CI 门禁）。
2. wiki 的 `data/*.json` 是唯一输入；字段变更要同步改两边（版本字段 `schema`）。
3. `raw/` 可以留，但只能被 wiki 自己读；FGOUID 不读 raw（否则 raw 成为隐性契约）。
4. 素材（头像/立绘）仍走 Atlas CDN，归类为「素材层」，不算数据基准；以后可选镜像。

## 四、差距与方案（逐项）

| # | 项 | 现在 | 方案 | 新抓取？ | 工作量 |
|---|---|---|---|---|---|
| 1 | `servant_cno` | Atlas basic_servant | 解析从者 MD 头部「图鉴编号」 | 否 | 0.5 天 |
| 2 | `ce_names` | Atlas nice_equip | 解析礼装 MD 名称 | 否 | 0.5 天 |
| 3 | `svt_ascension` / `svt_forms` | Atlas nice/servant | wiki 生成 `data/ascension.json`（从 raw 的 `ascensionAdd` + costume + 属性覆盖）| 否（raw 已有）| 0.5 天 |
| 4 | `bond_ce` | Atlas basic_equip | wiki 生成 `data/bond_ce.json`（`bondEquipOwner`）| 是（basic_equip 2 请求/天）| 1 天 |
| 5 | `gacha_names` | Atlas nice_gacha | wiki 生成 `data/gacha_ids.json`（id/名/类型/时间/featured）| 是（2 请求/天）| 1 天 |
| 6 | `quest_names` | Atlas nice_war | wiki 生成 `data/quests.json` | 是（1-2 请求/天，~15k 行/1MB）| 1 天 |
| 7 | `shop_names` | Atlas nice_shop | wiki 生成 `data/shops.json` | 是（1 请求/天）| 0.5 天 |
| 8 | `bond_bonus` 校验 | Atlas nice/equip 逐条 | wiki 在 bond-ce 产物里带 `server/译名`，FGOUID 只读 | 是（并入 #4）| 1 天 |
| 9 | `bond_bonus_svt` | Mooncell 特性页 | wiki 生成 `data/bond_bonus_svt.json`（并入 traits 生成流程）| 是（复用 Mooncell 抓取）| 1-2 天 |
| 10 | 官网公告 | 运行时 biligame | ✅ 已完成（2026-12-28）：wiki 每日抓取 → `data/official_announcements.json` → FGOUID 读 DB；维护订阅推送作为运行时例外保留 | 是 | 已完成 |

**合计：约 6~8 人日**（不含素材镜像、不含 Chaldea）。

### 不建议/不需要收的

| 项 | 原因 |
|---|---|
| 游戏登录快照 | 用户数据，每天变化，wiki 不该存 |
| Chaldea 共享阵容 | 动态社区数据，以 Chaldea 为准；可做 1 小时缓存 |
| 图片素材（Atlas CDN）| 是「图」不是「数据」；镜像成本高（~GB），保持 CDN + 本地缓存 |
| 人工修正表 `overrides/` | 按 ADR 0019 分层：数据源层校正（别名例外已迁 wiki；UP/卡池名/档期补录为后续迁移候选）进 wiki 契约；产品/展示/用户配置（短名、歪池、战历、自选、用户记录）留插件 |

## 五、迁移路线

> **进度（2026-12-06）**：
> - P0 ✅：`ascension`、`servant_cno`、`ce_names` 三个产物 + 3 个 sync 改读，直连 9 → 6。
> - P1 ✅：`bond_ce`、`gacha_ids`、`quests`、`shops` 四个产物（wiki 新增
>   `fetch_atlas_exports.py` 下载 4 个 Atlas 导出，raw/atlas 缓存 20h）+ 4 个 sync 改读，
>   直连 6 → 2（只剩 `verify_bond_bonus` 与 `sync_bond_bonus_svt`）。
> - 对账：bond_ce 448/448、quest 15353/15353、shop 4523/4523 完全一致；gacha 3218→3219（+1 新池）。
> - P2 ✅：`bond_bonus_svt`（wiki 用 Mooncell 特性页校订后产出图鉴编号）与
>   `ce_regions`（礼装国服/日服名称）两个产物；FGOUID 的 2 个工具改读，
>   **构建期直连 9 → 0**（`tests/test_data_contract.py` 门禁防止回退）。
> - 已完成（2026-12-28）：官网公告搬 wiki（`data/official_announcements.json`，FGOUID `tools/sync_official.py` 只读校验）。仅维护公告订阅推送仍在 FGOUID 运行时扫官网并写 `fgouid.db`，作为运行时例外（见 `ARCHITECTURE.md` §3.1）。

| 阶段 | 内容 | 验收 |
|---|---|---|
| **P0**（0.5-1 天）| `servant_cno`、`ce_names` 改解析 MD；`svt_ascension` 改读 `data/ascension.json` | FGOUID 构建期请求从 9 → 6 |
| **P1**（3-4 天）| wiki 新增 fetch（basic_equip / nice_gacha / nice_war / nice_shop）+ 生成 4 个 `data/*.json`；FGOUID 改读 | 请求 6 → 2（只剩 bond_bonus_svt、verify）|
| **P2**（2-3 天）| Mooncell 达标名单 + 礼装校验并入 wiki 产物；公告搬 wiki（可选）| FGOUID 构建期**零外网** |
| **P3**（1 天）| 门禁 + 对账 + 文档：`tools/` 禁直连检查、`sync_all --check` 扩展为「wiki 产物 ↔ DB 条数」、CI 脚本 | 连续 7 天对账 0 差异 |

## 六、验收标准

1. **门禁**（CI/本地脚本）：
   ```bash
   # 构建期不允许直连（登录/Chaldea/素材 CDN 以及维护订阅推送属于运行时例外，见 ARCHITECTURE §3.1）
   grep -rn "api.atlasacademy.io\|api.chaldea.center\|api.biligame.com\|mooncell" tools/ --include=*.py --include=*.sh
   # 期望：0 行（fetch 脚本移入 wiki 仓库）
   ```
2. **顺序**：每日同步必须 wiki `scripts/daily_sync.py` 成功并推送 `main` → FGOUID `tools/daily_sync.py` 才消费（现在这么做的；FGOUID 校验 `HEAD == origin/main`、数据路径干净）。
3. **对账**：`sync_all --check` 输出「wiki 产物条数 vs DB 条数」，全部一致；不一致告警。
4. **可重建**：删掉 `data/fgo.db` 后，只跑「wiki 同步 + FGOUID sync_all」能重建全部 20 张表（不联网）。

## 七、风险与对策

| 风险 | 说明 | 对策 |
|---|---|---|
| **wiki 单点** | wiki 同步失败 → 数据停更 | 已有「失败不落库 + 回滚」；加每日告警（日志/群通知）|
| **raw 无备份** | `raw/` 396MB 未入库，机器丢 = 不可再生 | 要么 raw 只做缓存（产物全部版本化），要么对象存储/LFS 备份；**这是必须解决的** |
| Mooncell 爬虫脆弱 | 卡池/特性页改版会抓空 | 产物带「数据日期 + 条数」，异常时不覆盖旧值 |
| 产物变大 | quests ~1MB、gacha ~1MB | 控制字段、gzip 可选；可接受 |
| 素材 CDN 不可用 | 卡片黑块 | 已做 LRU 缓存 + 预热 + 失败退本地图标；素材镜像另立项 |
| 公告时效 | wiki 每日一次，公告要实时 | 展示数据：wiki 每日抓取落库，FGOUID 读 `fgo.db`（读不到沿用旧库）；维护订阅：保留 FGOUID 运行时整点扫描官网（只写 `fgouid.db`）|
| 社区镜像（fgo-images）| 非官方仓库 | 卡池横幅仍在用；职阶图标已随包统一为 `assets/cls_*`（2026-12-22） |

## 八、结论与建议

**结论：合适，值得做。** 现在的「杂」主要是 8 张表直连外网，而其中 3 项 wiki 已有数据、
5 项只是没人把抓取放进 wiki。收口后 wiki 就是唯一基准线，FGOUID 的准确性可以由 wiki 的准确性直接保证。

**建议顺序**：
1. 先做 P0（1 天，收益立竿见影：3 个直连直接消失）。
2. 同步解决 **raw 备份/产物版本化**（关键前提，否则「基准」只是单机状态）。
3. 再做 P1 的 4 个产物（工作量最大，但与现有 wiki 脚本模式一致，风险低）。
4. 最后 P2/P3 收尾 + 门禁，防止以后又有人在 FGOUID 里直连。

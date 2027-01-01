---
module: gacha-event
title: 卡池与活动
status: stable
updated: 2027-01-02
code: [core/gacha_card.py, core/calendar_card.py, core/db.py, core/poolname.py, core/news.py, commands/gacha_event.py, commands/runtime.py]
tests: [tests/test_calendar_card.py, tests/test_news.py, tests/test_year_pools.py, tests/test_pool_window.py]
depends: [wiki-data]
---

# 卡池与活动

> 数据源：官网公告（由 fgo-wiki 抓取/清洗成 `data/official_announcements.json`），
> FGOUID 只读 `fgo.db` 的 `official_events` / `official_gacha`；
> 不再实时抓官网、不用 Atlas/Mooncell 预估数据。

## 0. 30 秒摘要

- 是什么：查官网公告里的活动、卡池、日历（活动 + 维护时间轴）。
- 给谁用：`fgo活动`（= `fgo日历`，同一张官网公告日历）、`fgo卡池`。
- 关键文件：`core/gacha_card.py`、`core/calendar_card.py`、`core/db.py`。
- **不要做**：用 Atlas/Mooncell 的预估/日服数据；运行期写 `fgo.db`；在卡片路径实时抓官网。

## 1. 需求背景与目标

- 问题：之前卡池/活动混用了官网公告、Atlas eventQuest、Mooncell 预估，出现
  “介绍Saber职阶的推荐召唤内容！”被当卡池、活动日期全空、日服预估混进国服列表。
- 目标：
  1. 活动/卡池**只认官网公告**，官网显示什么就展示什么（仅做排版清洗）。
  2. 官网没写日期就显示「未知」，不推算、不补日服进度。
  3. 非订阅用户靠插件更新拿到最新 `fgo.db`；订阅只推送维护公告，不参与数据。
- 非目标：预测未来卡池；展示日服未来视；实时抓取。

## 2. 前置知识

- `fgo.db` 由 fgo-wiki 数据构建，**运行期只读**；官网公告数据保留最近一年。
- 数据表：
  - `official_events(id, title, raw_title, start_at, end_at, kind, detail_url, banner_url)`
  - `official_gacha(id, title, raw_title, start_at, end_at, banner_url)`
- `title` = 清洗后的展示名；`raw_title` = 官网原文（留档/排查）。
- 订阅公告只推**维护公告**，见 [settings](settings.md)。
- 术语见 [`../GLOSSARY.md`](../GLOSSARY.md)。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| 活动数据 | `fgo.db::official_events` | wiki 清洗后的官网活动公告，最近一年 |
| 卡池数据 | `fgo.db::official_gacha` | wiki 清洗后的官网卡池公告，最近一年 |
| 指令 | 用户 | `fgo活动` = `fgo日历`（同一张卡）；`fgo卡池 [词]` |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 日历 | PNG/文字 | 官网活动 + 维护时间轴；`fgo活动` / `fgo日历` 共用 |
| 卡池列表 | PNG/文字 | 官网卡池（当前+未来），标题/时间/横幅 |

## 5. 核心规则

1. **唯一数据源**：`official_events` / `official_gacha`；不再读 `events` / `gacha` 做展示。
   公告抓取/清洗/写入由 fgo-wiki `scripts/fetch_official_announcements.py` 负责（规则见
   fgo-wiki `rules/official_announcements.md`），FGOUID `tools/sync_official.py` 只读
   `data/official_announcements.json` 并校验 `schema_version=1`，缺产物/坏契约直接失败。
   `fgo活动` 与 `fgo日历` 走同一个 handler，输出同一张官网公告日历；旧活动列表卡已删除。
2. **官网优先**：标题、时间、横幅以官网公告为准；官网没写日期 → 「未知」。
3. **标题清洗**：只去排版符号（`【限时】`、`『』`、`「」`、结尾 `！` 等），**不删改文字**；
   清洗后的 `title` 入库，`raw_title` 保留原文。
4. **分类**：只收录官网明确的活动/卡池公告；“介绍…内容/详情”“赠送…礼装”“兑换券”
   等说明/福利公告不算活动/卡池。官网列表标为「公告」但标题为正式开幕/开启
   （如「第2部 终章」开幕）的，按活动收录；带 PV/预告/维护后字样的预告或
   无日期 PV 不归活动、也不归维护（2026-12-20）。
5. **不做预估**：不展示 `未来 ⚠预估`、不补日服进度；没有国服公告就不显示。
6. **日历**：活动 + 维护两条泳道，读 `fgo.db`；不再实时抓官网。
6.1 **维护按维护日过滤**（2026-12-17，2026-12-20 补充）：`official_calendar` 与 `calendar_card.build_model` 对 `kind=maint` 以 `start_at` 为维护日；`start_at < 今天` 即不再展示（即使公告 `end_at` 仍在未来），避免「维护后开幕」类公告把旧日期维护一直挂在时间轴末尾。分类兜底由 fgo-wiki 清洗脚本负责：标题为「维护后开幕/开启」的 PV 预告不归维护；正式开幕公告（官网标「公告」、标题为「第2部 终章」开幕等、非 PV）归活动并保留官网起止日期。合并时源列表仍存在但已不再收录的旧条目会从 `official_announcements.json` 中移除，避免旧误分类长期残留（fgo-wiki `scripts/fetch_official_announcements.py::merge_records`）。
7. **订阅分离**：订阅公告只推送维护公告，不清洗、不写 `fgo.db`、不影响活动/卡池数据。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 卡池 | `core/gacha_card.py` | 读 `official_gacha` → 模型/卡片 |
| 日历 | `core/calendar_card.py` | 读 `official_events` + 维护公告 |
| 查询 | `core/db.py::search_official_events/search_official_gacha` | 关键词/时间过滤 |
| 指令 | `commands/gacha_event.py::fgo_event/fgo_gacha/fgo_calendar` | 活动 = 日历（同一 handler）；卡池；官网公告卡片/降级 |
| 数据 | `fgo.db::official_events/official_gacha` + `tools/sync_official.py` | wiki 抓取/清洗，最近一年；已从源列表重新分类排除的旧条目在 wiki 侧移除 |

```text
fgo-wiki scripts/fetch_official_announcements.py（抓官网 → 清洗 → 写 data/official_announcements.json）
  → FGOUID tools/sync_official.py（校验 schema_version=1）→ fgo.db
                                                              ↓ 只读
fgo活动 / fgo日历 ← calendar_card；fgo卡池 ← gacha_card
```

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 数据进度 | 国服 | 活动/卡池固定国服官网，不再有“最新/日服” |
| 公告订阅 | 关 | 只影响维护公告推送，不影响卡片数据 |

## 8. 验证

- 测试：`tests/test_calendar_card.py`、`tests/test_news.py`、`tests/test_year_pools.py`、`tests/test_pool_window.py`；
  官网公告清洗/分类/合并规则在 fgo-wiki `scripts/test_official_announcements.py`（契约见 `rules/official_announcements.md`）。
- 手工：
  - `fgo卡池` → 只出现官网卡池，不出现“介绍…推荐召唤内容”
  - `fgo活动` → 官网活动，标题/时间与官网一致
  - `fgo日历` → 活动 + 维护，无日服预估
  - 关闭订阅/不更新插件 → 数据停在插件包里的 `fgo.db`

## 9. 已知限制与坑

- `fgo.db` 只保留最近一年公告；更早活动/卡池不展示。
- 非订阅用户不更新插件就看不到新数据（产品接受）。
- 官网公告常有多条（预告/开幕/提醒），标题相近但不是重复；去重规则要按公告 ID，不按标题。
- 旧 `events` / `gacha` 表还在，但只能给抽卡记录/历史用，禁止再接到活动/卡池卡片。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-28 | 官网公告抓取/清洗/写入迁到 fgo-wiki（`scripts/fetch_official_announcements.py` + `rules/official_announcements.md`）；FGOUID 删除 `core/official.py`/`tools/export_official.py`，`tools/sync_official.py` 改为只读 wiki 契约并校验 `schema_version=1`（缺失/坏契约失败），展示行为不变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 接入运行时 DB 自动更新（bootstrap/数据目录）与本模块共享的 `core/db.py` DB 路径选择，本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 新增预热自动补齐/查询后立绘预取，本模块行为未变 | 本次 |
| 2026-12-25 | 共享 `commands/runtime.py` 新增羁绊户口从者反查分支，本模块行为未变 | 本次 |
| 2026-12-23 | 共享 `commands/runtime.py`/卡池数据读取更新（特殊池可获得名单字段），本模块行为未变 | 本次 |
| 2026-12-18 | 页脚亮度统一提亮（#8E9CB0） | 本次 |
| 2026-12-18 | 活动日历/卡池时间轴页眉日期区间统一为 `YYYY-MM-DD — YYYY-MM-DD` | 本次 |
| 2026-12-18 | 活动日历/卡池日历标题 44px、内边距 40、bleed 40 | 本次 |
| 2026-12-09 | `fgo活动` 直接指向 `fgo日历`，删除旧活动列表卡 | d45cec3 |
| 2026-12-09 | 日历/卡池卡统一基础模板，页脚居中 | a5c91ee / dd973f1 |
| 2026-12-09 | 重构：数据源改为官网公告（`official_*`），只读 `fgo.db`，订阅只推维护 | a327d8c |
| 2026-12-17 | 日历维护按维护日开始日过滤，过期维护不显示；PV 预告不误判为维护公告 | 本次 |
| 2026-12-18 | 卡池/日历页脚来源统一为严格官方名（`fgo-wiki・游戏官网`），多来源用 `・` | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/gacha_event.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | 共享 `commands/runtime.py` 的安全/异步/落盘修复，本模块行为未变 | 本次 |
| 2026-12-20 | 修复官网「公告」类正式开幕（如「第2部 终章」开幕）被漏收：归活动并保留官网日期；PV/预告仍排除；导出合并移除源库已不再收录的旧误分类条目 | 本次 |
| 2026-12-22 | 共享 `commands/runtime.py` 的 `usv_raw` 多副本合并修复（`core/usv.py`），本模块行为未变 | 本次 |
| 2026-12-29 | 共享 `commands/runtime.py` 登记账号密码网页登录 handler（`fgo_password_login`），登录同步支持无 bot；本模块行为未变 | 本次 |
| 2026-12-31 | 共享 `commands/runtime.py` 支持读取上一年度年卡；本模块行为未变 | 本次 |
| 2027-01-02 | 共享文件仅同步字段语义注释（首次遭遇≠获得时间，runtime/account_card/year_rebuild），本模块业务行为未变 | 本次 |

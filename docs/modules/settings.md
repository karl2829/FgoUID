---
module: settings
title: 设置相关
status: stable
updated: 2026-12-28
code: [core/settings.py, core/settings_card.py, core/news.py, core/news_card.py, commands/settings.py, commands/runtime.py]
tests: [tests/test_settings.py, tests/test_news.py]
depends: []
---

# 设置相关

## 0. 30 秒摘要

- 是什么：用户/群偏好开关（语言/画质/技能/进度/限频/公告订阅/抽卡记录）+ 公告测试。
  公告订阅只推送**维护公告**，按群/人分别设置，不参与活动/卡池数据。
- 出图固定默认开启，不再提供 `fgo设置出图` 开关；渲染失败/超时由调用方发文字保底。
- 给谁用：`fgo设置`、`fgo设置抽卡记录`、`fgo公告测试/推送测试`。
- 关键文件：`core/settings.py`（偏好）、`core/settings_card.py`、`core/news.py`（公告测试）。
- **不要做**：用 GsCore 插件配置存“用户当场改”的开关；把设置写进 `fgo.db`；把帮助/诊断/反馈/黑名单塞回来（见 ops 模块）。

## 1. 需求背景与目标

- 问题：语言/画质/限频等偏好要“发指令当场生效”，不能重启。
- 目标：按群/按人隔离、默认值明确、卡片可读、管理操作有权限。
- 非目标：插件级全局配置（那套在 GsCore 配置里）。

## 2. 前置知识

- 作用域：群聊按群（`g:<群号>`），私聊按人（`u:<QQ号>`）；`scope_of(ev)` 决定。
- 存储：`<data>/FGOUID/settings.json`；没设置过的键用默认值，不写盘。
- 帮助/诊断/反馈/黑名单已拆到 [ops](ops.md) 模块。
- 术语见 [`../GLOSSARY.md`](../GLOSSARY.md)。

## 3. 输入

| 指令 | 参数 | 说明 |
|---|---|---|
| `fgo设置` | — | 出设置卡（PNG；渲染失败降级文字） |
| `fgo设置 <项> <值>` | 语言/画质/技能/数据进度/限频/公告/抽卡记录 | 当场生效；不再提供出图项 |
| `fgo设置抽卡记录` | 开/关 | 逐抽记录累积策略（全局） |
| `fgo公告测试` / `fgo推送测试` | — | **仅管理员**；手动发最近一条维护公告，检查推送/渲染链路 |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 设置卡 | PNG / 文字保底 | 当前 7 项值 + 8 条指令；通用 1080 模板，页脚仅版权所有 |
| 设置结果 | 文字 | 改完提示当前值 |
| 公告测试 | 文字/卡片 | 最近一条维护公告 |

## 5. 核心规则

### 5.1 设置项与默认值

| 键 | 默认 | 取值 |
|---|---|---|
| `lang` 语言 | 中文 | 中/日 |
| `quality` 画质 | 高清 | hd/std/lite |
| `skill` 技能数值 | 精简 | 精简（Lv.1/6/10）/完整 |
| `region` 数据进度 | 国服 | 国服/最新 |
| `rate` 限频 | 12 次/分 | 0 = 不限 |
| `notice` 公告订阅 | 关 | 开/关（只推维护公告，按群/人）|
| `hist` 抽卡记录 | 保留 | 开/关 |

出图不设配置项：`image_on(ev)` 固定返回 `True`，默认出图；旧 `settings.json` 里的 `image=false` 不再生效。渲染不可用/超时/异常时仍由调用方发送文字保底。

### 5.2 规则

1. 群聊设置对群内所有人生效；私聊设置只影响本人。
2. 改设置当场生效，不需要重启；未设置的键读默认值。
3. `fgo设置` 的卡片与文字数据同源；设置卡渲染失败/超时降级 `format_settings()` 文字。设置卡与其它卡一样走通用 1080 模板（外框/四角/top-gloss/sheen/`.rule`/`.orn`/居中页脚）；无数据来源，页脚只写 `版权所有　TYPE-MOON / FGO PROJECT`。
4. 公告订阅只推送维护公告；推送去重状态写 `data/FGOUID/fgouid.db`，不清洗、不写 `fgo.db`。
5. 公告测试只发最近一条维护公告，用于检查推送/渲染链路。
6. 维护公告推送卡（`templates/news_card.html` + `core/news_card.py`）走暗金公共骨架（金属外框/四角/top-gloss/sheen/`.rule`/`.orn`/居中页脚，主标题 44px）；内容按「标题 → 弱化开场白 → 维护时间主信息块 → 维护内容逐条换行 → 维护补偿面板」展示，编号行不截断、正文可换行，HTML 实体（`&times;` 等）先还原再展示。

## 6. 实现方案

| 层 | 文件 | 说明 |
|---|---|---|
| 偏好 | `core/settings.py::get/put/all_of/scope_of` | 读写 settings.json；默认值；出图固定 |
| 设置卡 | `core/settings_card.py` | 模型 + `settings_card.html`（通用 1080 模板，页脚仅版权） |
| 指令 | `commands/settings.py::fgo_settings/fgo_set_hist` + `commands/runtime.py::fgo_set_*` | 参数解析/校验；无出图 handler |
| 公告测试 | `commands/settings.py::fgo_notice_test` + `core/news.py` | 拉最近维护公告并推送 |
| 订阅推送 | `core/news.py` + `core/settings.py` | 按群/人订阅；状态写 `fgouid.db` |
| 公告推送卡 | `core/news_card.py` + `templates/news_card.html` | 暗金公共骨架 + 可读正文；`fgo公告测试`/订阅推送共用；渲染失败降级文字 |

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| settings.json | 空 | 用户偏好 |
| 限频 | 12/分 | 所有指令入口 |
| 公告推送 | 关 | 每小时扫描（白天）|

## 8. 验证

- 测试：`tests/test_settings.py`、`tests/test_news.py`
- 手工：`fgo设置` → 改画质/数据进度 → 再发设置卡确认；`fgo公告测试` 能发一条公告。

## 9. 已知限制与坑

- GsCore 插件配置与 `settings.json` 是两套：前者全局、需重启；后者当场生效。
- `fgo设置` 的项名有别名（数据进度/进度、公告/订阅…），新增项要同时改 `SETTING_ITEMS`、`LABELS`、`CHOICES`、设置卡。
- 出图开关已移除：不要再恢复 `SETTING_ITEMS` 的 `出图/图片/image`、`fgo_set_image` 或设置卡/文字里的出图项；`image_on(ev)` 固定 `True`，只保留渲染失败的文字保底。
- 设置卡不读取外部数据，没有数据来源，页脚只显示 `版权所有　TYPE-MOON / FGO PROJECT`；不要补 `数据来源` 或 `FGOUID 设置` 前缀。
- 帮助/诊断/反馈/黑名单不在本模块（见 [ops](ops.md)），避免设置文档变成杂物间。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-28 | 维护公告推送卡重做为暗金公共骨架（此前共享主题层给白底卡注入深色 `.inner` 导致文字难读）：44px 金标题、弱化开场白、维护时间主信息块、维护内容可换行不截断、维护补偿面板、居中页脚；`_clean` 还原 `&times;` 等 HTML 实体；新增骨架/实体/换行回归测试 | 本次 |
| 2026-12-28 | 共享 `commands/runtime.py` 的运行时 DB 更新调度调整（不再每 6 小时轮询，改发布窗口 + 兜底），本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 接入运行时 DB 自动更新（bootstrap/数据目录）与本模块共享的 `core/db.py` DB 路径选择，本模块行为未变 | 本次 |
| 2026-12-27 | 共享 `commands/runtime.py` 新增预热自动补齐/查询后立绘预取，本模块行为未变 | 本次 |
| 2026-12-25 | 共享 `commands/runtime.py` 新增羁绊户口从者反查分支，本模块行为未变 | 本次 |
| 2026-12-23 | 共享 `commands/runtime.py`/卡池数据读取更新（特殊池可获得名单字段），本模块行为未变 | 本次 |
| 2026-12-18 | 页脚亮度统一提亮（#8E9CB0） | 本次 |
| 2026-12-18 | 设置卡标题 44px、内边距 40、bleed 40 | 本次 |
| 2026-12-08 | 设置卡补数据进度；区服文案改数据进度 | dde0fae / a7c0b9d |
| 2026-12-08 | 建立模块文档（P1）| 本次 |
| 2026-12-09 | 随活动/卡池官网公告重构核对（规则未变）| 本次 |
| 2026-12-18 | 移除出图开关（`fgo设置出图`、设置卡/文字出图项、`image` 配置/handler）；出图固定默认开启，渲染失败文字保底；设置卡改走通用 1080 模板（`.rule`/`.orn`/居中页脚），无数据来源页脚仅版权 | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/settings.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | `fgo公告测试/推送测试` 增加 `@admin_only`，与会触发外部同步的设置类测试指令权限一致 | 本次 |
| 2026-12-22 | 共享 `commands/runtime.py` 的 `usv_raw` 多副本合并修复（`core/usv.py`），本模块行为未变 | 本次 |

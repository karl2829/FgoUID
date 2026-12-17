---
module: ops
title: 运维与自检
status: stable
updated: 2026-12-18
code: [core/diag.py, core/help_card.py, core/feedback.py, core/blacklist.py, __init__.py]
tests: [tests/test_diag.py, tests/test_help_card.py, tests/test_feedback.py, tests/test_admin.py]
depends: []
---

# 运维与自检

## 0. 30 秒摘要

- 是什么：帮助、链路测试、数据/素材/渲染自检、用户反馈、黑名单。
- 给谁用：`fgo帮助`、`fgo测试`、`fgo诊断`、`fgo问题`、`fgo拉黑/解黑/黑名单`。
- 关键文件：`core/help_card.py`、`core/diag.py`、`core/feedback.py`、`core/blacklist.py`、`__init__.py`。
- **不要做**：让诊断联网/写库；把反馈做成可编辑数据库；在插件里再存一份黑名单。

## 1. 需求背景与目标

- 问题：出问题时需要快速判断“是数据旧了、素材缺了、还是渲染挂了”；用户反馈需要留痕；管理员需要拉黑。
- 目标：
  1. 一条 `fgo诊断` 能看出数据版本/素材/渲染/账号状态。
  2. 反馈只追加、可倒序查看。
  3. 黑名单复用 GsCore 配置，分发阶段拦截。
- 非目标：自动修复；远程日志上报。

## 2. 前置知识

- `fgo.db` 只读；素材在 `data/FGOUID/art_v2/`、`cards/`；渲染可用性见 `core/render.py::available`。
- 黑名单：GsCore SV 配置 `black_list`，由框架在分发阶段拦截。
- 术语见 [`../GLOSSARY.md`](../GLOSSARY.md)。

## 3. 输入

| 指令 | 参数 | 权限 | 说明 |
|---|---|---|---|
| `fgo帮助` | — | 所有人 | 指令说明卡（空 `fgo` 同）|
| `fgo测试` | — | 所有人 | 链路是否通 |
| `fgo诊断` / `fgo自检` | — | 所有人 | 数据/素材/渲染/账号自检 |
| `fgo问题` / `fgo反馈` / `fgo bug` | 描述 | 所有人 | 追加反馈 |
| `fgo问题列表` / `fgo反馈列表` | — | 管理员 | 倒序看最近反馈 |
| `fgo拉黑` / `fgo屏蔽` | QQ | 管理员 | 加入黑名单 |
| `fgo解黑` / `fgo解除屏蔽` | QQ | 管理员 | 移出黑名单 |
| `fgo黑名单` / `fgo拉黑列表` | — | 管理员 | 查看名单 |

## 4. 输出

| 输出 | 形式 | 落地 |
|---|---|---|
| 帮助卡 | PNG/文字 | 缓存 `assets/help.png` 兜底 |
| 测试 | 文字 | 不落盘 |
| 诊断 | 文字 | 只读，不落盘 |
| 反馈 | JSONL | `data/FGOUID/feedback.jsonl`（append-only）|
| 黑名单 | GsCore 配置 | `black_list` |

## 5. 核心规则

1. 诊断只读、不联网；缺数据不抛异常，显示「—/0」。
2. 诊断四段：数据（表条数/更新时间）、素材（art/face/cards 数量与体积）、渲染（pytakumi 可用）、账号（当前绑定/会话）。
3. 反馈只追加不修改；列表按时间倒序取最近 N 条。
4. 黑名单写 GsCore `black_list`；插件内不另存一份，避免两套名单不一致。
5. 帮助卡模型与渲染分离；出图失败降级文字。
6. 管理指令校验 `is_admin`，非管理员静默/提示无权限。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 帮助 | `core/help_card.py::help_model/help_html` | 指令分组 + 统计条 |
| 诊断 | `core/diag.py::report/db_stats/asset_stats` | 四段自检 |
| 反馈 | `core/feedback.py` | JSONL 追加/读取 |
| 黑名单 | `core/blacklist.py` | GsCore SV 配置读写 |
| 指令 | `__init__.py::fgo_help/fgo_ping/fgo_diag/fgo_feedback*/fgo_block*` | 入口与权限 |

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| `black_list` | 空 | 分发阶段拦截 |
| 反馈文件 | `feedback.jsonl` | 只追加 |
| 诊断 | 只读 | 不影响运行 |

## 8. 验证

- 测试：`tests/test_diag.py`、`tests/test_help_card.py`、`tests/test_feedback.py`、`tests/test_admin.py`
- 手工：
  - `fgo帮助` → 说明卡；关出图后回文字
  - `fgo诊断` → 四段都有数
  - `fgo问题 测试反馈` → `fgo问题列表` 能看到
  - `fgo拉黑 <QQ>` → 该用户指令被框架拦截

## 9. 已知限制与坑

- 诊断不联网：素材缺失只报数量，不自动下载。
- 反馈是本地文件，不跨机器同步；换服务器会丢历史。
- 黑名单是框架级拦截，被拉黑用户不会收到提示。
- 帮助卡内容与指令注册容易漂移：新增指令要同步更新 `help_card.py` 的分组。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-08 | 从「设置相关」拆出独立运维模块（帮助/测试/诊断/反馈/黑名单）| 本次 |
| 2026-12-09 | 随活动/卡池官网公告重构核对（规则未变）| 本次 |
| 2026-12-09 | 帮助卡个人数据组新增 `fgo旅程记录` 入口 | 本次 |
| 2026-12-10 | 帮助文案新增从者技能/宝具/追加技能入口 | 75ce317 |
| 2026-12-11 | 帮助卡个人数据组新增我的从者/我的百级从者入口；图鉴/硬币改我的图鉴/我的硬币 | 本次 |
| 2026-12-12 | 帮助卡个人数据组：`fgo抽卡记录` 改为最近记录，新增 `fgo年抽卡记录` | 本次 |
| 2026-12-13 | 帮助卡个人数据组新增 `fgo抽卡排行` 入口 | 本次 |
| 2026-12-14 | 账号键改区服:UID；`fgo诊断` 显示区服，`fgo导入` 支持 苹果/安卓/渠道 前缀 | 本次 |
| 2026-12-15 | 帮助卡 WIKI 查询组新增 `fgo立绘` 入口 | 本次 |
| 2026-12-16 | 帮助文案与帮助卡 WIKI 查询组更新为 `fgo特性`/`fgo从者特性`/`fgo特攻`/`fgo从者特攻 <类别>`/`fgo从者特攻对象 <从者> [类别]`，并补充 `[职阶]` 筛选与 100 位提示 | 本次 |
| 2026-12-18 | 帮助卡全量来源页脚统一为六种官方名、`・` 分隔（按 CARD-STYLE §〇） | 本次 |

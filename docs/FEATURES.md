# 指令索引（FEATURES）

> 本文件已从「指令总表 + 实现细节」缩成**索引**：详细需求/规则/实现见 `docs/modules/`。
> 全局规则见 [`ARCHITECTURE.md`](ARCHITECTURE.md)，术语见 [`GLOSSARY.md`](GLOSSARY.md)。
> 旧版全文保留在 git 历史里（2026-12-08 之前）。

## 数据来源边界（硬边界）

**只有 3 个模块读登录快照：**

| 模块 | 指令 |
|---|---|
| 个人数据 | `fgo档案`（`fgo我的档案`）、`fgo周常`（`fgo日常`）、`fgo我的硬币`、`fgo我的图鉴`、`fgo我的羁绊`、`fgo我的通关`（`我的副本`/`我的free本`） |
| 抽卡记录 | `fgo抽卡记录`、`fgo抽卡明细`、`fgo全部抽卡记录`、`fgo时间轴`（`fgo抽卡时间轴`）、`fgo抽卡排行`（欧/非，别名 `fgo抽卡群排行`；也支持 `fgo 抽卡排行/抽卡群排行`） |
| 数据汇总 | `fgo旅程记录`、`fgo年终总结`、`fgo年度从者` |

`fgo羁绊户口` / `fgo待强化` 是**公共 wiki**；`fgo阵容` 是 **Chaldea**；`fgo阵容配置` / `fgo阵容敌方配置` 用 Atlas Academy API + fgo-wiki；都不读登录快照。

## 模块索引

| 模块 | 文档 | 覆盖的指令 |
|---|---|---|
| wiki 数据与卡片 | [modules/wiki-data.md](modules/wiki-data.md) | `fgo从者`、`fgo立绘`、`fgo礼装`、`fgo御主衣服`、`fgo从者素材`、`fgo待强化`、`fgo强化`、`fgo羁绊礼装`、`fgo抽卡期望 [四星]` |
| 别名系统 | [modules/alias.md](modules/alias.md) | `fgo别名`、自由查询的别名部分 |
| 素材掉落 | [modules/material-drop.md](modules/material-drop.md) | `fgo素材 <素材名> [常驻|活动|全部]`（`fgo刷素材`）；默认常驻，活动含日服最近一年（含当前/未来）限时活动（国服未来一年参考）；显示推荐等级、其他掉落图标与敌人配置；只查可刷取素材 |
| 礼装羁绊加成 | [modules/bond-bonus.md](modules/bond-bonus.md) | `fgo羁绊户口`、`fgo羁绊加成` |
| 卡池与活动 | [modules/gacha-event.md](modules/gacha-event.md) | `fgo卡池`、`fgo活动`、`fgo日历` |
| Chaldea 阵容 | [modules/chaldea.md](modules/chaldea.md) | `fgo阵容/配队/队伍`、`fgo阵容配置`、`fgo阵容敌方配置`、`N操作` |
| 登录 / 导入 | [modules/login-import.md](modules/login-import.md) | `fgo登录/确认/刷新/导入/导入帮助/登出` |
| 抽卡记录 | [modules/gacha-history.md](modules/gacha-history.md) | `fgo抽卡记录`、`fgo抽卡明细`、`fgo全部抽卡记录`、`fgo时间轴`（`fgo抽卡时间轴`）、`fgo抽卡排行`（`fgo抽卡群排行`） |
| 个人数据 | [modules/profile.md](modules/profile.md) | `fgo档案`（`fgo我的档案`）、`fgo周常`（`fgo日常`）、`fgo我的硬币`、`fgo我的图鉴`、`fgo我的羁绊`、`fgo我的通关`（`我的副本`/`我的free本`） |
| 趣味模块 | [modules/fun.md](modules/fun.md) | `fgo今日老婆/老公` |
| 数据汇总 | [modules/summary.md](modules/summary.md) | `fgo年终总结`、`fgo旅程记录`（以后跨维度汇总指令放这里）|
| 设置相关 | [modules/settings.md](modules/settings.md) | `fgo设置`、`fgo设置抽卡记录`、`fgo公告测试` |
| 运维与自检 | [modules/ops.md](modules/ops.md) | `fgo帮助`、`fgo测试`、`fgo诊断`、`fgo问题`、`fgo问题列表`、`fgo拉黑/解黑/黑名单` |
| 渲染 / 素材 / 缓存（基础设施）| [RENDERING.md](RENDERING.md) | 所有卡片共用；不是业务模块 |
| 检索与指令路由 | [modules/search-routing.md](modules/search-routing.md) | `fgo<词>`、`fgo从者`、`fgo礼装`、`fgo御主衣服` |

**从者中文试译（JP-only `CN_TL`）**：日服先行、国服未实装的从者默认使用中文试译视图，卡片/资料显示「日服试译 · 非官方」；`fgo从者 ... 日/最新` 保持 JP 原文；不改变国服实装进度。详见 [wiki-data.md](modules/wiki-data.md) §6.10。

## 指令 → 模块速查

| 指令 | 别名 | 模块 |
|---|---|---|
| `fgo测试` | — | ops（链路自检）|
| `fgo帮助` | — | ops |
| `fgo从者 <名/编号>` | — | wiki-data（从者卡；检索见 search-routing）|
| `fgo立绘 <名/编号>` / `fgo<名>立绘` | — | wiki-data（从者 4 张原立绘 2×2 卡）|
| `fgo礼装 <名/编号>` | — | wiki-data（礼装卡；检索见 search-routing）|
| `fgo素材 <素材名> [常驻|活动|全部]` | `fgo刷素材 <素材名>` | material-drop（默认常驻自由本/白纸化/常驻戴冠战；`活动`日服近一年（含当前/未来）活动；`全部`两者；只查可刷取；显示推荐等级、活动名/日期、逐面敌人、带图标其他掉落；其他掉落与阵容配置同序）|
| `fgo从者素材 <从者>` / `fgo<从者>素材` | — | wiki-data（灵基再临/技能强化/再临与技能总计/追加技能强化四段；单个技能与追加；不读登录快照）|
| `fgo从者素材规划 <从者>` / `fgo<从者>素材规划` | — | profile（公共素材 + 本人 items_raw/base.qp；逐格绿/红；未绑定/缺道具数据回退并提示）|
| `fgo御主衣服 <名>` | — | wiki-data（御主衣服卡；检索见 search-routing）|
| `fgo活动` / `fgo卡池` / `fgo日历` | 活动日历 | gacha-event |
| `fgo阵容 <关卡> [N]` | 配队/队伍 | chaldea |
| `fgo阵容配置 [关卡/活动/ID]` / `fgo阵容敌方配置 [关卡/活动/ID]` | 关卡配置 | chaldea |
| `fgo我的图鉴 [四星] [职阶]` | 从者图鉴/图鉴 | profile |
| `fgo档案` | 我的档案/御主档案 | profile |
| `fgo我的羁绊` | 羁绊一览/羁绊查询 | profile |
| `fgo我的从者` / `fgo我的百级从者` | —（两条同输出）| profile |
| `fgo我的硬币 [从者]` | 硬币/币/金币 | profile |
| `fgo我的通关` | 我的副本/我的free本（三条同输出） | profile |
| `fgo羁绊户口 [职阶/EX1/EX2/户口数/从者名或别名]` | 户口 | bond-bonus |
| `fgo羁绊加成 <礼装>` | 羁绊加成礼装 | bond-bonus |
| `fgo羁绊礼装` | 羁绊礼装从者 | wiki-data |
| `fgo抽卡记录` | 召唤记录/记录抽卡 | gacha-history |
| `fgo全部抽卡记录` | 全部召唤记录… | gacha-history |
| `fgo时间轴` | 抽卡时间轴/抽卡曲线 | gacha-history |
| `fgo抽卡排行` | 抽卡排行欧/抽卡排行非/抽卡群排行 | gacha-history |
| `fgo年终总结 [年份]` | 年度档案（V6） | summary（数据汇总）|
| `fgo年度从者 [从者]` | 指定/查看/清除年度从者 | summary（数据汇总）|
| `fgo旅程记录` | 旅程 | summary（数据汇总）|
| `fgo今日老婆/老公` | 老婆/老公 | fun |
| `fgo周常` | 日常/状态/待办/月常 | profile |
| `fgo别名` | — | alias |
| `fgo设置` | — | settings |
| `fgo拉黑/解黑/黑名单` | 屏蔽/解除屏蔽/拉黑列表 | ops |
| `fgo下载资源` | — | 基础设施（[RENDERING.md](RENDERING.md)）|
| `fgo待强化` / `fgo强化 <名>` | 强化列表/强化待办/强化详情 | wiki-data |
| `fgo登录` / `fgo确认` | 登陆/绑定/授权 | login-import |
| `fgo刷新` | 增量 | login-import |
| `fgo导入` | 导入数据 | login-import（成功后默认发全部抽卡记录卡）|
| `fgo导入帮助` | 导入教程/导入说明 | login-import（抓包导入步骤）|
| `fgo登出` | 解绑 | login-import |
| `fgo问题` / `fgo问题列表` | 反馈/bug | ops |
| `fgo诊断` | 自检 | ops |
| `fgo公告测试` | 推送测试 | settings |
| `fgo<任意词>` | — | search-routing |
| `fgo <指令> …`（带空格）| — | search-routing（空格分发）|

## 维护约定

- 新增/修改指令：先改对应模块文档的「输入/核心规则/实现」，再改代码。
- 本索引只加行，不写细节；细节写进模块文档，避免两份规则打架。
- 旧的 `FEATURES.md` 全文可通过 `git log -- docs/FEATURES.md` 查。

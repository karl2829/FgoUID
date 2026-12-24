---
module: summary
title: 数据汇总
status: stable
updated: 2026-12-25
code: [core/summary.py, core/summary_card.py, core/summary_battles.py, core/account_card.py, core/player_identity.py, core/journey.py, core/journey_card.py, core/grand_view.py, core/nickname.py, commands/summary.py, commands/runtime.py]
tests: [tests/test_master_avatar_fallback.py, tests/test_summary.py, tests/test_journey.py, tests/test_grand_view.py, tests/test_grand_tolerance.py, tests/test_nickname.py]
depends: [login-import, gacha-history, profile, wiki-data]
---

# 数据汇总

## 0. 30 秒摘要

- 是什么：在登录快照 + 抽卡记录之上做**跨维度汇总**，给玩家更直观的年度/阶段结论。
- 给谁用：`fgo年终总结`、`fgo旅程记录`（别名 `fgo旅程`）。
- 关键文件：`core/summary.py`（年度模型）、`core/summary_card.py`（年度卡 V5）、`core/summary_battles.py`（战历模型）、`core/journey.py`（旅程模型）、`core/journey_card.py`（旅程卡）。
- **不要做**：把只和抽卡有关的统计放进来（那是[抽卡记录](gacha-history.md)）；
  把快照原样字段搬进来（那是[个人数据](profile.md)）；把旅程做成实时刷新；
  把 `fgo羁绊户口` / `fgo待强化` / `fgo阵容` 算进来（公共 wiki / Chaldea）。

## 0.1 数据来源边界（本模块 = 数据汇总）

本模块只有两条功能，和 [个人数据](profile.md)、[抽卡记录](gacha-history.md) 并列为
**仅有的 3 个读登录快照的模块**。

| 功能 | 读什么 | 不读什么 |
|---|---|---|
| `fgo旅程记录` | 登录快照 `model` / `meta` + 档案/抽卡模型 | 实时游戏接口 |
| `fgo年终总结` | `model` 年度模型（含 `battles`、`base.act`、`name/lv/seq_days`）+ 抽卡记录 + `meta.prev_model` + `fgo.db`（战历/特性/UP 名单） | 个人数据卡原样字段；实时游戏接口 |

`fgo抽卡时间轴` 属于抽卡记录；`fgo我的图鉴` 属于个人数据；`fgo羁绊户口` 属于公共 wiki。

## 1. 需求背景与目标

- 问题：
  1. 玩家不想看一堆原始记录，想要“这一年怎么样”的结论。
  2. 官方小程序新增「旅程记录」页，字段全但排版一般；玩家想要一张更适合保存/转发的版本。
- 目标：
  1. 汇总范围**不止抽卡**：抽卡、账号进度、图鉴、福袋/自选、最欧最非等。
  2. 数据可解释：每个数字能追溯到快照/抽卡记录/档案。
  3. 跨年可查往年（`meta.prev_model`）。
  4. 旅程记录复刻官方页的**全部可获取字段**，并明确标注数据截至时间。
- 非目标：替代抽卡明细；替代档案的实时查询；做官方页的分享/跳转按钮；还原历史旅程。

## 2. 前置知识

- 数据分层：
  - **个人数据**：快照字段直接映射（档案/周常/硬币/图鉴/我的羁绊）。
  - **抽卡记录**：只做抽卡相关（当年/全部记录、抽卡时间轴）。
  - **数据汇总**：在以上数据上做跨维度分析（年终总结、旅程记录）。
- 年度窗口以「新年卡池开池」为界（见 [gacha-history](gacha-history.md)）。
- 跨年：`userprofile.save` 把上一年模型存 `meta.prev_model`。
- 统计口径见 [`../DATA-RULES.md`](../DATA-RULES.md) 第二节。
- **旅程记录是快照仪表盘**：不是新的追踪系统，所有数字来自最近一次 `fgo登录` /
  `fgo刷新` 的 `topLogin` 快照；不实时刷新，卡片必须显示“截至 …”。

## 3. 输入

### 3.1 官方页字段与本地数据源

> 结论：官方「旅程记录」页的字段都有来源；「持有/百级」只数 `userSvt`（box）里的
> 真实从者，灵基保管室不重复计；「主线」需要在同步时从 `userQuest` 算好落盘。

| 官方页字段 | 本地来源 | 现状 |
|---|---|---|
| 启程日（加入迦勒底） | `userGame.createdAt` | ✅ 已有 |
| 累计登录 | `userLogin.totalLoginCount` | ✅ 已有 |
| 连续登录 | `userLogin.seqLoginCount` | ✅ 已有（官方页未展示，本卡补上） |
| 御主名 / 等级 | `userGame.name` / `lv`；昵称颜色标记解析成颜色 | ✅ 已有 |
| 好友 ID | `userGame.friendCode` | ✅ 已有 |
| 圣晶石 | `userGame.stone`（总）/ `freeStone` / `chargeStone` | ✅ 已有 |
| 五星从者总数 | `userSvt` 去重后的 5★ | ✅ 实测 144 |
| 百级从者总数 | 同上，`lv >= 100`（含 120） | ✅ 实测 31 |
| 持有从者总数 | 同上，全部真实从者（含 0★ 小安） | ✅ 按 box 实测 396 显示；官方 435 口径不明，已决定不追 |
| 十牵绊从者总数 | `meta.bonds` 中 `friendshipRank >= 10` | ✅ 实测 84 |
| 推荐从者 | `userGame.pushUserSvtId` / `favoriteUserSvtId` → `userSvt`；羁绊 `meta.bonds`；宝具取该 `svtId` 的最大 `treasureDeviceLv1` | ✅ 已有 |
| 主线「当前通关至」 | `userQuest` 中 `clearNum > 0` 的主线任务 + `quest_names` | ⚠️ 同步时算；旧快照缺 |
| 冠位编队 | `userSvtGrand`（模型里的 `grand`） | ✅ 已有；未编队则「未设置」 |

### 3.2 输入表

| 输入 | 来源 | 说明 |
|---|---|---|
| 当前/往年模型 | `userprofile` + `meta.prev_model` | 账号快照 |
| 抽卡记录模型 | `core/account_card.py` | 当年/全部记录（年终总结用） |
| 个人数据 | `core/account_card.py`（profile）/ `collection_card.py` | 图鉴/进度 |
| 从者原始行 | `rep.userSvt` | 当前 box；`rep.userSvtStorage` 只做诊断参考，不重复计 |
| 图鉴/羁绊 | `rep.userSvtCollection` → `meta.bonds` | `friendshipRank` |
| 主线任务 | `rep.userQuest` + `fgo.db::quest_names` | `clearNum` / `type` / `war` |
| 冠位助战 | `rep.userSvtGrand` | 模型 `grand` |
| 年份参数 | 用户 | `fgo年终总结 2025` |

## 4. 输出

| 输出 | 形式 | 说明 |
|---|---|---|
| 年终总结卡（V5） | PNG/文字 | 单张 1080 宽长图：主视觉（超大年份、御主头像/半身像、日食环）→ 旅程/全勤 → 冠位+终章逐职阶战历/AP（金苹果图标）→ 2026 召唤（出货率刻度、月度柱状图、最欧最非、五星墙）→ 玩家类型 XP 画像 → 年度回望与下一站；右上角数据截至；无三口径标签/长说明 |
| 旅程记录卡 | PNG | 1080 宽纵向单图；主视觉（昵称/圣晶石/中意从者）→ 四数据条 → 起点→现在时间轴 → 冠位 9 席竖卡一排（7 常规 + EX 共享 2 席）；右上角数据截至 |

## 5. 核心规则

### 5.1 通用

1. 开放窗口：年终总结 **12-27 ~ 次年 1-15**；2026 年原受终章进度影响延期，
   2026-12-24 按维护者安排**提前开放用于实机验证**（`summary._open_day(2026)=24`，
   其他年份仍 12-27），窗口外可查往年但需年份参数；旅程记录**不设窗口**，任何时候都可查。
   开放前统一返回带开池日的提示；测试/调整完成后可按需恢复 12-27。
2. 跨年数据取 `meta.prev_model`，不把上一年算进今年。
3. 福袋/自选/赠送按抽卡记录口径扣除或单列。
4. 汇总维度可以跨模块取数，但**不重复实现**：抽卡明细用 gacha-history 的模型，
   档案用 profile 的模型。
5. 当前只有 `fgo年终总结` 和 `fgo旅程记录`；以后新增的“跨维度汇总”指令都放本模块。

### 5.2 旅程记录字段口径

1. **数据截至**：页眉右上写「日期 + 数据时间」（暂定；页脚只放来源/版权），
   并提示 `fgo刷新` 可更新；不把快照数据说成“实时”。
2. **启程日** = `userGame.createdAt` → `YYYY-MM-DD`。
3. **累计登录 / 连续登录** = `userLogin.totalLoginCount` / `seqLoginCount`。
4. **持有从者总数** = `userSvt` 中 `svtId` 去重后的**真实从者**数量（含 0★ 小安）：
   - 只统计能在 `fgo.db::servant_entities` 里查到的 ID；CE/指令纹章等 ID 不计。
   - 灵基保管室不重复计：`userSvtStorage` 里的从者即使不在 box，也不加进这个数；
     只在 `diag.storage_real` 里留作核对。
   - 玛修（800100）等主线赠送从者按实际持有计入。
5. **五星从者总数** = 上述 box 中 `rarity = 5` 的去重数量。
6. **百级从者总数** = 上述 box 中 `lv >= 100` 的去重数量；120 级也算，不是“刚好 100 级”。
7. **十牵绊从者总数** = `meta.bonds` 中 `friendshipRank >= 10` 的数量；
   这是图鉴级数据（含保管室/已卖），与官方页 84 的口径一致。
8. **推荐从者** = 游戏内「中意从者」（`pushUserSvtId` / `favoriteUserSvtId`），不是官方另算的推荐算法：
   - 头像/Lv 取 `userSvt` 当前行；羁绊取 `meta.bonds`；宝具等级取该 `svtId` 所有副本的**最大**
     `treasureDeviceLv1`（不是副本数之和）。
   - 未设置中意从者时显示「未设置」，头像按 `model.gender` 用主角头像兜底；不要拿最高等级从者顶替。
9. **主线进度**：
   - 只取 `userQuest` 中 `clearNum > 0` 且 `quest_names.type = 'main'`、`id < 10000000` 的任务；
     排除 94xxxxxx 的活动 main。
   - 按章节顺序 `war_id` 倒序、同章节内 `questId` 倒序取第一条；只按 `questId` 会误选
     `4000600 终章_序`（`war_id=401` 的 Ordeal Call），而官方页显示的是奏章Ⅳ（405）。
   - **只显示章节短名**（`war` 前两段，如「奏章Ⅳ 人类裁决法庭」）；
    不显示具体任务名、也不显示裸 `questId`（用户不认识 `#4000552`，任务名也未必有辨识度）。
  - 任务名/ID 仍存 `model["journey"]["main"]` 里供对账，但不上卡；章节查不到显示「未知」。
   - 只显示“当前通关至哪一章”，不显示百分比：主线总任务数会受未实装/活动影响，算百分比会误导。
10. **冠位编队** = `model.grand`（`userSvtGrand`）；按席位排序，**9 席一排**
    （常规七骑各 1 席 + EX 特殊职阶共享 2 席，不再固定 EX1/EX2 各一席；
    `normalize_slots` 丢弃旧 `empty=True` 空占位后再排席补卡背，避免两骑 EX2
    因旧 ex1 占位挤出第 10 席；超过 9 席才自动换行、余数行居中）：
    - **竖卡版式**（1:1 复刻游戏内「冠位编队」）：每席 **98×342**，全身立绘铺满卡片，
      下方 3 行**礼装小图标**（`EquipFaces/f_{ceId}0.png`，94×44，**与立绘同宽、铺满卡片**）压在立绘上、**遮住下半身**；
    - 左上角冠位职阶图标（Atlas `ClassIcons/class1_{id}.png`，`grandcls_{id}.png`），右上角宝具数量；
    - 等级**金色居中、位于礼装块上方**（`bottom:132px`，紧贴礼装块），背景透明，只加一层淡径向暗影保证可读；
    - **不显示**：职阶大徽记、技能等级（`10/10/10`）、生命/攻击（快照里没有，见 `TODO.md` 已知限制）；
    - **立绘用「窄立绘」`NarrowFigure/{id}/{id}@0.png`**（148×375，头到胯，与游戏内卡片同款素材）：
      卡片按 cover 居中裁切两侧；没有窄立绘的从者拉取失败时**回退全身立绘最终再临**（`CharaGraph b@2`）并重渲染一次；
    - 礼装统一用**横向小图标 `EquipFaces`**（150×68，与 94×44 行同比，基本完整显示）；
      **不再**优先使用快照里的 `art`/`art_url`（那是卡面竖图 512×875，裁 2:1 会变成脸部特写，
      导致新老快照显示不一致——曾经的 bug）；最多 3 张，三行紧贴无间隙；
    - **羁绊礼装标记**：礼装 id 命中 `data/fgo.db` 的 `bond_ce` 表（448 条）时，左上角叠羁绊礼装图标
      （`assets/grand/bond_ce.png`，14px 圆形）；
    - **满破星标**：`ce_is_mb()` 渲染期统一判定——优先 `meta.limitCount >= 4`，
      旧快照回退 `mb` 字段，羁绊礼装（`bond`）按游戏规则直接算满破；命中时右下角叠星标
      （`assets/grand/ce_mb_star.png` = `icon_star_small_gold`，14px，带阴影）；
    - **宝具等级**：仅 **宝具 5（满级）** 用金色徽记（`.gnp2.max`），其余等级用中性深底白字，与游戏一致；
    - 昵称单行超出省略（8 字）；
    - 与 `fgo档案` 共用 `core/grand_view.py`：**档案仍用紧凑版** `cards_html()`（116px 头像、7 席一行），
      旅程用竖卡版 `cards_html_board()`——两处数据同源、版式按各自卡片空间取用；
    - 未编队显示「未设置」。
11. **圣晶石** = `userGame.stone` 总数；可拆 `freeStone`（免费）/ `chargeStone`（付费）显示。
12. **昵称颜色**：`[g]karl` / `[FFC0CB]露娜` 等标记解析成颜色，标记本身不显示；
    用 `core/nickname.py`，档案/旅程共用；`[g]` 为金色，未知单字母标记直接去掉。
13. **不猜**：任何字段缺失显示「未知」或「未设置」，不用其他字段推算。
14. **页脚来源动态**：只写实际用到的来源——账号数据写 `游戏登录快照`；
    用了章节/从者库写 `fgo-wiki`；用了头像/职阶图标写 `Atlas Academy API`。
    没有对应数据就不写，不要固定抄三行。

### 5.3 数据落盘与旧快照

1. 旅程字段在**同步时**计算一次，写进 `model["journey"]`，渲染时只读模型，不再解析原始 `rep`。
2. 旧快照没有 `model["journey"]` 时：
   - 启程日/登录天数/等级/圣晶石/五星/十绊/推荐从者等已有字段照常显示；
   - 持有总数、百级、主线显示「需刷新」；
   - 卡片提示：`数据是旧版快照，发 fgo刷新 后可查看持有总数 / 百级 / 主线进度`。
3. `fgo刷新` 会重新拉 `topLogin`，因此能补 `userQuest`（以及诊断用的 `userSvtStorage`）；
   会话过期则按登录流程重新扫码。

### 5.4 指令与边界

- 指令：`fgo旅程记录`，别名 `fgo旅程`；长期保留。
- 与 `fgo档案` 的边界：档案是原始字段/评级，旅程是**展示型跨维度汇总**；
  旅程复用档案/模型的数，不重复实现评级、图鉴分母、抽卡统计。
- 不照搬官方页的「前往分享 / 前往灵基一览 / 去查看」按钮；不做可点击元素。
- 版式**不按官方页顺序**：主视觉合并昵称/圣晶石/中意从者；下面四数据条、起点→现在时间轴，最后冠位；
  不再为每个区块套独立圆角盒子。

### 5.5 年终总结 V5（2026 年度档案）

1. **布局与文案**：`fgo年终总结` 输出 1080 宽单张长图（超大年份、日食环、章节幽灵编号、暗金/冰蓝战报、XP 档案、年度回望）。主视觉右侧展示**御主半身像**（`assets/master_figure_equip00001/00002.png`），身份行展示**御主头像**（`assets/master_face_equip00001/00002.png`）；按 `model.gender` 选用，旧档缺 gender 默认男主。**不再展示**三口径标签、顶部图例、DATA NOTES 长说明、「仅全勤显示」「预计结束」等半成品式注记；删除「年度总结」字样（章节改「年度回望 & 下一站」，说明不写 `THANK YOU`，改「还在迦勒底」）。时间/数据等必要短注保留。五星统一称「五星」不写「金光」（4★也是金光）。
2. **通用御主身份入口**：`core/player_identity.py` 统一提供 `name_plain()` / `name_html()`（走 `core/nickname.py` 解析 `[g]`/十六进制颜色并清理尾部空白）、`master_face_for()` / `master_figure_for()`、`build()`；所有卡片御主名都走 `name_html()`（档案/最近抽卡/时间轴/明细/周常/旅程等），避免年终卡漏解析直接显示 `[g]`。个人卡仍优先中意从者头像；**年终主视觉固定展示玩家御主头像/半身像**，不用中意从者顶替。
3. **旅程**：年份按 2016 开服算第 1 年（2026 = 第 11 年）；全勤时只显示 `2026 全勤 · N 天`（`N` 为截至数据日期的当年日历天数，最多全年），非全勤隐藏。详见 [DATA-RULES](../DATA-RULES.md) §2.7。
4. **战历**：冠位戴冠战 9 职阶（七骑 + 额外Ⅰ/Ⅱ）与终章击退战 8 职阶（七骑 + 伪装者）逐职阶 `clearNum`。冠位只计 `冠位钻研战`（不含一次性解放/认定与额外职阶单次解放）；终章关卡 ID 复用 `overrides/event_schedule.json` 的 `终章击退战` 变体。职阶/AP/状态配置在 `overrides/summary_battles.json`；状态只写「进行中 / 已结束」，不写预计结束时间。
5. **AP 与金苹果**：AP = 活动内通关次数 × 40（标称值，不含风暴罐/减半/失败/体力药）；合计后按快照 `actMax` 计算 `ceil(AP ÷ actMax)` 等价金苹果，卡片显示 `assets/item_100.png` 金苹果图标，只在区块内留一句极短折算说明；不显示风暴罐。
6. **召唤与卡池五星**：沿用 gacha-history 年度口径；月度柱状图、最欧/最非、福袋/自选、今年新实装五星、五星墙；五星墙前 12 位。`summary` 的卡池五星优先读同步写入的 `model["pool_five"]`（多复刻池按逐抽证据 + 首次池/各 UP 池保底拆分；详见 [DATA-RULES](../DATA-RULES.md) §2.7），旧档无该字段时现场用 `grid_year + year_pool_draws + featured` 兜底，避免把第二次 UP 的 265 抽 1 个显示成 0。
7. **XP 画像（玩家类型）**：按年度非福袋/非常驻池的 5★ UP 投入权重生成 `强度党 / 熟女党 / 萝莉控 / 帅哥控 / 美少女党 / 兽控 / 专一党` 等玩家画像标签（不再展示职阶/神性/龙等特性词）；按权重取前 3，并展示投入前 4 的 5★ UP；4★ UP 全年明细缺口不伪装成完整统计。规则见 [DATA-RULES](../DATA-RULES.md) §2.7。
8. **数据落盘**：`card_model` 每年同步时写入 `model["battles"]`（配置缺失/失败为空）、`model["pool_five"]`（本年度 5★ 卡池归属），并写 `uid`；`prev_model` 随年度模型保留。旧模型缺 `battles` 时战历显示「需刷新」占位，缺 `pool_five` 时年终卡兜底拆分。
9. **旧实现退场**：旧 `summary_card` 通用版式/「通关副本 TOP」不保留；`core/journey.py`、旅程卡不变。
10. **年度称号彩蛋**：`_annual_title` 按战历总次数分档（`≥1000 人理肝帝` / `≥300 迦勒底常驻` / `≥50 星之开拓者` / 其余 `迦勒底新星`；无战历 `迦勒底年度御主`），仅作彩蛋；其余彩蛋（欧非评级、最非池、福袋命中、本命 UP）均来自实际字段。
10.1 **玩家玩法标签 + 结尾文案（5 类 × 2 套 = 10 套）**：`core/summary.py::build_style` 按年度战历/抽卡/累计登录打「肝帝 / 重氪 / 签到党 / 咸鱼 / 均衡党」标签（可多标签，规则见 [DATA-RULES](../DATA-RULES.md) §2.7），结果写 `model["style"]`，并在年度彩蛋行显示「玩法标签」。签到党文案用累计登录天数，不再要求全年全勤。`core/summary_card.py::FINAL_COPY_SETS` 为 5 种风格（`grind/whale/signin/casual/balanced`）各准备 2 套「年度回望 + 下一站」配对文案，共 10 套；按 `sha1("{year}:{玩家UID}:{区服}:{风格}")` 选套，**同一玩家同一年固定不变**，不同玩家分布随机；2027 部分用祝愿口吻而不是说教（肝帝「身边每处都是风景」、重氪「十连满宝 / 次次双黄 / 呼符出五星」、签到党「万事皆顺」、咸鱼「时间自由」、均衡「生活与游戏刚刚好」）；不依赖每次渲染随机数，不写入快照。`summary_html(model, copy_index=None)` 可注入索引供测试。
11. **昵称/素材**：御主头像/半身像与金苹果图标随包本地素材（不依赖请求时外网）；昵称颜色解析继续用 `core/nickname.py`，通过 `core/player_identity.py` 的统一入口输出 HTML；`[g]` 金色，尾部空白清理。

## 6. 实现方案

| 层 | 文件 / 函数 | 说明 |
|---|---|---|
| 年度模型 | `core/summary.py::build` | 年度统计（跨抽卡/档案）+ 旅程全勤/XP 归因；`build(model, saved_at=None, region="", uid="")` |
| 战历模型 | `core/summary_battles.py::build_battles` | 同步时算 `model["battles"]`；读 `overrides/summary_battles.json` + `event_schedule.json` + `quest_names/userQuest` |
| 年度卡片 | `core/summary_card.py` | 模板 `summary_card.html`（V5 单张长图）；动态生成战历/XP/柱状图/五星墙/鸡蛋占位 |
| 旅程模型 | `core/journey.py::build(rep, model, meta)` | 同步时算 `model["journey"]` |
| 旅程卡片 | `core/journey_card.py` | 模板 `journey_card.html` |
| 冠位卡片 | `core/grand_view.py` | 档案/旅程共用：9 席竖卡、常规七骑 + EX 两席池；`normalize_slots` 防旧空占位错位 |
| 昵称颜色 | `core/nickname.py` | `[g]` / `[FFC0CB]` → 颜色 |
| 入口 | `commands/summary.py::fgo_year_summary` / `fgo_journey` | 窗口/年份解析、数据新鲜度提示 |
| 同步挂载 | `commands/runtime.py::_sync_account` | `model` + `meta` 算完后调用 `journey.build` 再 `save` |

数据流：

```text
topLogin(rep) → card_model + _extra_meta → journey.build(rep, model, meta)
             → model["journey"] → userprofile.save
fgo旅程记录 → userprofile.load → journey_card.get_png(model)
```

`model["journey"]` 只放新算的汇总字段；`five_owned`/`owned`/`lv100` 都是 **box 口径**
（不含保管室），和模型原有的 `five_owned` 一致：

```json
{
  "v": 1,
  "owned": 396,
  "lv100": 31,
  "bond10": 84,
  "five_owned": 144,
  "main": {"war": "奏章Ⅳ 人类裁决法庭 三位一体·梅塔特洛尼俄斯",
            "quest_id": 4000552, "name": "天草四郎的委托"},
  "push": {"svt_id": 100100, "lv": 120, "bond": 14, "np": 5},
  "grand_n": 9,
  "diag": {"box_real": 396, "storage_real": 33, "union_real": 396,
            "lv100_box": 31, "lv100_union": 31, "bond10": 84,
            "five_box": 144, "five_union": 144, "main_top": []}
}
```

`diag` 只放计数，不存原始 ID；和官方页对不上时先看它：
`box_real`（当前 box）/ `storage_real`（保管室，仅参考）/ `union_real`（并集，仅参考）/
`five_box`/`five_union`、`lv100_box`/`lv100_union`、`bond10`、`main_top`、`push_bond`/`push_np`。
截图账号实测 `box_real=396`、`storage_real=33`（33 个全在 box）、`union_real=396`。

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 开放窗口 | 12-27 ~ 1-15 | 年终总结是否可查当年（旅程不受影响）；2026 年受终章进度影响延期 |
| 战历配置 | `overrides/summary_battles.json` | 按年份登记冠位/终章职阶、war/变体、图标、标称 AP、状态文案；不重启，下次同步/查询生效 |
| 战历开关 | 配置 `years.<year>` 不存在 | 该年无战历数据（旧档/未来年份），不影响其他区块 |
| 数据进度 | 国服 | 分母/评级；旅程章节名跟随 `quest_names` |

## 8. 验证

- 测试：
  - `tests/test_summary.py`（年度总结，保持）
  - `tests/test_journey.py`（新增）：
    - box 口径、保管室不重复计、CE/敌方 ID 剔除
      （`test_journey_counts_box_only_and_skips_enemies`）；
    - 百级含 120、多副本去重（同上）；
    - 推荐从者取最大宝具等级（`test_push_uses_max_np_and_bond`）；
    - 主线取 `clearNum>0` 且排除活动 main（`test_main_story_*`）；
    - 无中意从者/无冠位时不崩、显示未设置（`test_journey_card_no_push_no_grand_placeholders`）；
    - 冠位 9 席一排、竖卡版式、礼装卡面、单行省略（`test_grand_view.py`）；
    - 两骑 EX2 + 旧 ex1 空占位仍为 9 席单行、EX1/EX2 共享两席（`test_grand_tolerance.py`）；
    - `[g]` / 六位十六进制昵称颜色（`test_nickname.py`）；
    - 旧模型无 `journey` 时给出刷新提示（`test_journey_card_old_snapshot_has_refresh_hint_and_no_empty_src`）。
- 2026-12-24 V5 新增测试：`tests/test_summary.py` 覆盖开放窗口/旧口径回归、全勤判定（全勤显示/缺勤隐藏/跨年截断/无 saved_at）、`summary_battles`（冠位九职阶剔除解放/认定、终章配置读取、AP/金苹果、旧档无 battles）、XP 归因（只计 5★ featured、4★ 缺口标注）、模板占位符全填充；`tests/test_summary_card.py` 可补渲染 smoke（无真实账号）。
- 手工（截图账号 100000000001）：
  - 启程日 2016-10-15；累计登录/连续登录；Lv；
  - 五星 144、百级 31、十绊 84；持有实测 396（官方页 435，差 39 待确认）；
  - 推荐从者 Lv120 / 羁绊 14 / 宝具 5；
  - 主线「奏章Ⅳ 人类裁决法庭」；
  - 冠位编队 9 席（以账号实际为准）；
  - 与 `fgo档案`、`fgo我的羁绊` 对账，差异必须能解释。
- 回归：改模板后 `rm -f data/FGOUID/cards/*.img`，再走一次 `ws_test`。

## 9. 已知限制与坑

- **快照不是实时**：等级/登录天数/圣晶石/主线只在登录或刷新时更新；不要写“今天”。
- **持有/百级只数 box**：`userSvtStorage`（灵基保管室）不重复计；截图账号实测保管室
  33 个真实从者全部也在 box，并入也不会改变 396。
- **官方页 435 与 box 396 差 39，已决定不追**：box 分布是 0★1 / 1★12 / 2★15 / 3★49 /
  4★175 / 5★144；保留室 33 个全在 box。官方可能用图鉴/历史获得/保管室/0★特殊灵基口径，
  但未确认；不要为了凑 435 改公式，卡片按 396 显示。
- **`usv_raw` 的 `lv` 已改为多副本取最高**（2026-12-22，`core/usv.py`）：旧档在修复前合并时只保留了
  最后一行的等级，不是最高等级，需 `fgo刷新` 重建；旅程口径仍按原始 `userSvt` 去重取 `max(lv)` 计算百级。
- **推荐从者 = 中意从者**，不是官方推荐算法；用户没设置就显示未设置（头像用按性别的主角头像兜底）。
- **主线只到章节**：不显示百分比；`quest_names` 未同步到的新章节会显示「未知」。
- **冠位编队不是每个号都有**；没有就显示未设置，不要用普通助战顶替。
- **不做历史旅程**：只保留当前快照，没有“去年今天的旅程”这种回放。
- 官方页的圣晶石可能是“免费/付费”两格；我们总数 + 拆分都有，排版按两格展示。
- **和官方页对不上时**：先看 `model["journey"]["diag"]`：
  `box_real`/`storage_real`/`union_real` 判断是不是保管室口径；
  `lv100_box`/`lv100_union` 判断百级差在 box 还是保管室；
  `main_top` 判断主线选章是否正确；`push_bond`/`push_np` 判断推荐从者。
  只有确认是规则问题才改代码；官方口径本身不同（如把已卖/图鉴算进持有）就记录差异，不硬凑数字。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-25 | 重写 2027 结尾文案：5 类玩家各 2 套祝愿口吻（不再说教）；肝帝身边每处都是风景、重氪十连满宝/双黄/呼符出五星、签到党万事皆顺、咸鱼时间自由、均衡生活游戏刚刚好 | 本次 |
| 2026-12-24 | 玩法标签阈值调整：肝帝 ≥3000 战、重氪 ≥4000 抽、签到党累计登录 >300 且战历 <300 / 抽数 <1000、咸鱼战历 <400 / 抽数 <500；签到党文案改累计登录天数 | 本次 |
| 2026-12-24 | 结尾文案改玩法标签：肝帝/重氪/签到党/咸鱼/均衡党 5 类，每类 2 套共 10 套；按玩家 UID+年份+风格稳定选定，卡片彩蛋显示玩法标签；不同分类文案分别侧重战斗/抽卡/签到/摸鱼/均衡 | 本次 |
| 2026-12-24 | 结尾文案改 5 套配对随机：基于玩家 UID + 年份哈希稳定选定，同一玩家同一年不变；文案改玩家口吻（年度回望/下一站） | 本次 |
| 2026-12-24 | 年终卡 V5 实机反馈修订：精简说明/取消三口径标签与 DATA NOTES；换掉 THANK YOU/年度总结/2027 祝愿文案与「金光」；主视觉加御主头像+半身像并统一昵称入口 `player_identity`；战历 AP 加金苹果图标；新增 `pool_five` 多池五星拆分；XP 改为强度党/熟女党/萝莉控等玩家类型 | 本次 |
| 2026-12-24 | 御主头像兜底：旅程卡/最近抽卡/时间轴无中意从者时按 `model.gender` 取 `assets/master_face_equip00001/00002.png`，文字仍「未设置」；`journey_card` 不再显示空图；补 `test_master_avatar_fallback` | 本次 |
| 2026-12-24 | 2026 年终总结提前到 12-24 开放用于实机验证（仅 2026；其他年份仍 12-27），开放窗口提示同步使用当年开池日；其余逻辑不变 | 本次 |
| 2026-12-24 | **年终总结 V5 重构**：单张 1080 长图年度档案（旅程年份/全勤、冠位九职阶 + 终章八职阶战历/AP/金苹果、出货率刻度/柱状图/五星墙、XP 画像）；移除通关副本 TOP；新增 `core/summary_battles.py` 与 `overrides/summary_battles.json` 同步落盘 `model["battles"]`；三口径标签/缺口说明 | 本次 |
| 2026-12-23 | 共享 `commands/runtime.py`/卡池数据读取更新（特殊池可获得名单字段），本模块行为未变 | 本次 |
| 2026-12-18 | 旅程卡来源顺序提取为常量 `JOURNEY_SOURCE_ORDER`（游戏登录快照→fgo-wiki→Atlas Academy API）并纳入页脚校验 | 本次 |
| 2026-12-18 | 旅程/年终总结卡统一标题 44px、内边距 40、bleed 40 | 本次 |
| 2026-12-08 | 模块改名「数据汇总」：从“年终总结”扩为跨维度汇总；明确与档案/抽卡记录的边界 | 本次 |
| 2026-12-09 | 随立绘/头像改日服原版核对（展示口径未变） | 本次 |
| 2026-12-09 | 新增「旅程记录」：字段口径、官方页数据可用性、卡片与指令规划（先文档后代码） | 本次 |
| 2026-12-09 | 实现 `core/journey.py` / `journey_card.py` / `fgo旅程记录`，同步时写 `model["journey"]`，补测试 | 本次 |
| 2026-12-09 | 登录实测：主线改按 `war_id` 选章（避开终章_序）；推荐从者按 `userSvt.id → svtId` 解析；持有改为 box 口径（保管室不重复计）；435/396 差 39 待确认 | 本次 |
| 2026-12-09 | 昵称颜色解析；冠位助战改 7 席一行（图标/宝具/等级/昵称省略/礼装）；档案同步；页脚来源按实际数据动态 | 本次 |
| 2026-12-09 | 旅程记录重排：主视觉合并昵称/圣晶石/中意从者 → 四数据条 → 时间轴 → 无框冠位；冠位用 Atlas 冠位职阶图标，礼装 32px 去文字 | 本次 |
| 2026-12-09 | 冠位等级移入头像底部（金色居中），昵称居中；档案同步 | 本次 |
| 2026-12-09 | 去掉等级上方横线；礼装图标 36px，头像/昵称/礼装三行同宽 116px | 本次 |
| 2026-12-09 | 头像、昵称、礼装三行同轴左对齐，去掉昵称/礼装右侧偏移 | 本次 |
| 2026-12-09 | 年终总结补右上角数据截至；数据时间统一带年月日 | 本次 |
| 2026-12-14 | 年终总结开放日从 12-15 推迟到 12-27（受终章进度影响）；开放前/未开放时统一返回延期提示，往年仍可查 | 本次 |
| 2026-12-14 | 竖卡补：礼装满破金色星标（`mb` 由 `limitCount>=4` 判定） | 本次 |
| 2026-12-14 | 立绘改**窄立绘 `NarrowFigure@0`**（与游戏卡片同款），失败回退全身立绘最终再临 | 本次 |
| 2026-12-14 | 礼装改小图标 `EquipFaces` 后又改回**卡面裁宽条**（对照游戏截图，游戏用的是卡面）；行高 44px、铺满卡片 | 本次 |
| 2026-12-14 | 礼装锚点默认 22%、三行无间隙；新增 `overrides/grand_ce_offset.json` 按 ce_id 逐张调，首批适配 11 张羁绊加成礼装 | 本次 |
| 2026-12-14 | 礼装行左上角叠羁绊礼装图标（`bond_ce` 表判定）；已知限制：报文无「通常/NP效果」字段，故不区分效果类型 | 本次 |
| 2026-12-15 | 移除排查期页脚 `build <hash>` 水印（功能定版）；移除礼装 `grand_ce_offset.json` 偏移机制（改小图标后不再需要） | 本次 |
| 2026-12-15 | 修 `shielder` 未归入 EX1 导致玛修被拆到第二行；席位归一化（补位/去重/老快照无 slot 时按职阶推）挪到 `grand_view.normalize_slots` | 本次 |
| 2026-12-15 | 特殊职阶图标重建（他人格/伪装者/月癌/复仇者/降临者）：原图标符号被菱形底板裁掉，改从解包图集重建，映射记入 `overrides/class_icons.json` | 本次 |
| 2026-12-14 | 星级改**图片版**：`stars.span()` 用解包 **整条星级图** `star1..5.png`（5/4 金、3 银、2 以下铜），全插件统一入口生效 | 本次 |
| 2026-12-14 | 冠位竖卡版式移植到**档案卡**（`account_card` 改用 `cards_html_board`，棋盘 CSS 同步进 `profile_card.html`）；宝具等级仅满级金色 | 本次 |
| 2026-12-14 | 冠位席位规则修正为「常规七骑 + EX1（盾/尺/仇/月癌）+ EX2（丑/伪/外/兽）」，空席改为纯卡背 | 本次 |
| 2026-12-14 | **修复**：`ce_art_for` 不再按快照有无 `art` 字段分流（新快照走卡面竖图导致裁切变形），统一 `EquipFaces` 横图；页脚加 `build <hash>` 便于对版本 | 本次 |
| 2026-12-14 | 冠位编队改 **9 席一排竖卡版式**（1:1 复刻游戏内）：全身立绘 + 3 行礼装卡面遮挡下半身、职阶图标左上、宝具右上、等级金色居中在礼装上方；去掉职阶大徽记/技能行/生命攻击；`core/grand_view.py` 新增 `cards_html_board()`，档案仍用紧凑版 | 本次 |
| 2026-12-15 | 年终总结评级标签与出货率 KPI 统一用 `core/rating.py` 的等级色（与群排行同表） | 本次 |
| 2026-12-16 | 年终总结评级/出货率改用 `rating.style` 的 `TIER_STYLE`；冠位欧皇显示蓝金文字渐变 | 本次 |
| 2026-12-16 | 年终总结沿用统一 `rating.style`；冠位渐变颜色/角度随全局改为橙红→金 183deg | 本次 |
| 2026-12-18 | 旅程记录页脚来源动态列表改用 `・` 分隔（来源名保持官方六种） | 本次 |
| 2026-12-19 | 指令入口按模块文档边界归位到 `commands/summary.py`；注册顺序由 `commands/runtime.py` 延迟注册保持；行为不变 | 本次 |
| 2026-12-20 | 共享 `commands/runtime.py` 的安全/异步/落盘修复，本模块行为未变 | 本次 |
| 2026-12-21 | 冠位助战规则修正：常规七骑各 1 席 + EX 特殊职阶共 2 席；`normalize_slots` 过滤旧空占位后再排席，两骑 EX2 不再把所长挤到第 10 席另起一行；档案/旅程文档同步 | 本次 |
| 2026-12-22 | 随 `usv_raw` 多副本合并修复更新已知限制：`lv` 已取最高，旧档需 `fgo刷新` 重建；旅程百级口径不变 | 本次 |

# templates/ —— 卡片 HTML/CSS 模板

**模板里只放样式与结构，不放数据**。所有 `{{占位符}}` 必须由 `core/*_card.py` 填充，
`tests/test_templates.py` 会静态检查有没有漏填。板式/配色/字号规范见
[`docs/CARD-STYLE.md`](../docs/CARD-STYLE.md)，渲染/缓存/主题注入见 [`docs/RENDERING.md`](../docs/RENDERING.md) §5.2，
优化历程与后续路线见 [`docs/CARD-OPTIMIZATION.md`](../docs/CARD-OPTIMIZATION.md)。

## 公共骨架与共享主题层（2026-12-18）

- **没有运行时公共模板**：外框/内框/四角/top-gloss/sheen/rule/orn/foot 仍由各模板内联复制同一套公共骨架 CSS
  （`docs/CARD-STYLE.md` §2.6、`docs/RENDERING.md` §5.1）。`base_card.html` 是**历史评审稿、已无业务代码引用**，
  不要再复制它，也不要按旧文档找它；新建/改版请参考现役模板（`help_card.html`、`recent_record_card.html`、`ce_card.html`、`coins_card.html` 等）。
- **统一尺寸**：`body padding:40px`、渲染 `bleed=40`、主标题 `44px`；`--pad-x` 现为 40/44/48 三档（高密/坐标卡 40、档案类 44、常规 48），
  不强制统一。页脚来源/版权由 `tests/test_footer_sources.py` 校验。
- **共享主题层**：`templates/_theme.css` 由 `core/card_theme.py::inject` 在 `core/render.py::render_png` 渲染前注入到 `</head>` 之前，
  **不逐个改模板 CSS**：
  - 展示衬线字体作用于 `h1 / .title / .head .name / .head .t / .hd-l .name / .theme-title / .htx .tt / .sec-h .t / .sec .t`；
    裸 `.name` 主标题（bond/ce/waifu/从者卡/资料卡）带 `.theme-title`。新卡主标题若不在上述选择器内，请加 `theme-title` 类。
  - `.inner` 叠加 `assets/theme/stars.png`（760px 平铺星点）+ 顶部金/蓝径向光 + 原底色渐变；模板需保留
    `<div class="inner">` 与 `--bg-top/--bg-base/--bg-bottom` 变量（粉主题 `waifu_card.html` 无 `.inner`，不套星点）。
  - 分区金条（`.sec-h .bar` / `.sec .bar`）金属渐变+微光；面板 token `--theme-panel-1/2/3`、`--theme-line*` 已在 `:root` 定义，
    目前仅 CE `.ef/.lore` 与帮助 `.cmds .row` 的顶部金发丝线落地（`border-top-color`）。
  - 整体开关：环境变量 `FGOUID_THEME=0`（`off/false/no`）→ 原样返回；底纹 `assets/theme/stars.png` 由
    `tools/make_theme_assets.py` 固定种子生成。
- **缓存**：卡片图片缓存 key 是渲染前 HTML 哈希（主题层不参与）；改模板/主题后须清
  `/gsuid_core/data/FGOUID/cards/*.img` **与** `/gsuid_core/data/FGOUID/*.img`（`ce_*`/`help_*` 独立缓存）；
  `tools/deploy.sh` 已包含两步清理。

## pytakumi 0.1.5 约束（踩过坑）

- 不支持 `::before` / `::after` / `clip-path` / `filter:blur` / `backdrop-filter` / CSS `calc()`；需要图形用真元素 + `background-image`。
- 不要用 `position:absolute` 放在 flex 父容器里（会失效）；flex 子元素禁用百分比高度，一律算 px。
- 空字符串在 JS 侧是「真值」，条件渲染要在 Python 里判空；空 `src` 会抛错，占位用 div。
- 正文 ≥12px、微标签 ≥11px；页脚常规 13.5px（历史高密卡 12.5–13px，waifu 粉主题 12/14px）。

## 模板一览

| 模板 | 对应卡片 / 模块 |
|---|---|
| `card/templates/servant_card_data.html`（由 `card/build.py` 填充）| 从者卡（`fgo从者`）|
| `servant_art_card.html` | 从者立绘卡（`fgo立绘`）|
| `servant_detail_card.html` | 从者资料细分卡（技能/宝具/追加技能/职阶技能）|
| `ce_card.html` | 概念礼装（`fgo礼装`）|
| `mystic_card.html` | 御主礼装（`fgo御主衣服`）|
| `list_card.html` | 活动列表（`fgo活动`）、卡池共用列表结构 |
| `gacha_card.html` | 卡池时间轴（`fgo卡池`）|
| `gacha_rank_card.html` | 抽卡群排行（`fgo抽卡排行`，仅群聊）|
| `calendar_card.html` | 活动日历（`fgo日历`）|
| `help_card.html` | 帮助卡（`fgo帮助`）|
| `alias_card.html` | 别名库（`fgo别名`）|
| `profile_card.html` | 御主档案（`fgo档案`）|
| `quest_clear_card.html` | 我的通关（`fgo我的通关` / `我的副本` / `我的free本`）|
| `account_card.html` | 召唤记录（`fgo抽卡记录` / `fgo全部抽卡记录` / `fgo年抽卡记录`）|
| `recent_record_card.html` | 最近抽卡记录 / 单池记录 |
| `draw_ledger_card.html` | 抽卡明细（默认最近 30 池，不分页）|
| `daily_card.html` | 周常/日常（`fgo周常`）|
| `coins_card.html` | 从者币（`fgo我的硬币`）|
| `collection_card.html` | 图鉴收集率（`fgo我的图鉴`）|
| `bond_list_card.html` | 羁绊一览（`fgo我的羁绊`）|
| `servant_levels_card.html` | 从者等级卡（`fgo我的从者` / `fgo我的百级从者`）|
| `bond_rank.html` | 羁绊户口（`fgo羁绊户口`）|
| `bond_card.html` | 羁绊礼装 / 羁绊加成 |
| `strengthen_card.html` | 待强化列表 / 强化详情（`fgo待强化` / `fgo强化`）|
| `timeline_card.html` | 抽卡时间轴（`fgo时间轴`）|
| `summary_card.html` | 年终总结（`fgo年终总结`）|
| `journey_card.html` | 旅程记录（`fgo旅程记录`）|
| `tokou_card.html` | 特攻索引 / 特攻从者 / 特攻对象（`fgo特攻` 等）|
| `trait_card.html` | 特性索引 / 特性从者（`fgo特性` / `fgo从者特性`）|
| `teams_card2.html` | 共享阵容卡（`fgo阵容`，`core/teams_ui.py`）|
| `teams_action.html` | 阵容详细操作（`fgo阵容 N操作`，复用 teams 面板 CSS）|
| `quest_config_card.html` | 关卡配置卡（`fgo阵容配置` / `fgo阵容敌方配置`）|
| `material_drop_card.html` | 素材掉落卡（`fgo素材` / `fgo刷素材`）|
| `servant_material_card.html` | 从者素材需求/规划卡（`fgo从者素材` / `fgo从者素材规划`）|
| `gacha_expectation_card.html` | 抽卡期望表（`fgo抽卡期望` / `fgo抽卡期望 四星`）|
| `settings_card.html` | 设置卡（`fgo设置`）|
| `waifu_card.html` | 今日老婆/老公（粉主题，无 `.inner` 星点）|
| `news_card.html` | 公告推送卡（订阅维护公告 / `fgo公告测试`；暗金公共骨架，不在帮助卡指令内）|
| `base_card.html` | **历史评审骨架，无代码引用**（不要复制）|

> 指令级的版式要点见 `docs/CARD-STYLE.md` §三；模块边界与数据来源见各 `docs/modules/*.md`。

## 新增/改版卡片检查清单

1. 先读 `docs/CARD-STYLE.md` §2.6（组件）、§2.7（pytakumi 约束）、§2.8（主题层）与 `docs/RENDERING.md` §5.2。
2. 模板按现役模板复制公共骨架（**不要复制 `base_card.html`**）：`body padding:40px`、渲染调用 `bleed=40`、标题 `44px`。
   主标题不是主题层选择器覆盖的写法时加 `.theme-title`；保留 `<div class="inner">` 与 `--bg-top/base/bottom` 变量。
3. 页脚来源用官方名 + `・` 连接、含版权；`tests/test_footer_sources.py` 增加对应条目（写死模板或模块常量）。
4. 运行 `bash tools/test.sh -q` 与 `python tools/check_docs.py`；改模板/主题后清两处缓存（`cards/*.img` + 根目录 `*.img`），
   重新出受影响卡并对比图高/溢出/对比度（主题层全局变更需复出代表卡：帮助/从者/档案/记录/礼装/特性）。
5. 同步文档：`docs/CARD-STYLE.md`、`docs/RENDERING.md`、对应模块文档（`updated:`+变更记录）、本 README 模板表、必要时 `docs/CARD-OPTIMIZATION.md`。
6. 部署：`bash tools/deploy.sh`（改 Python/运行时需重启；纯模板/文档可 `--no-restart`）；有登录同步进行中先等同步完成。

## 页脚数据来源硬规则

页脚 `数据来源` **只允许**这六个名称，严格区分大小写/官方写法：

`fgo-wiki` · `Atlas Academy API` · `Mooncell` · `Chaldea` · `游戏登录快照` · `游戏官网`

- 按卡片**实际使用的数据**列出；不相关的不写，不得添加括号说明、别名或「玩家上传」「JP 接口」等额外说明；
- 多个来源用 `・` 连接（不要用 `·`）；格式：`数据来源　<来源>・<来源>　｜　版权所有　TYPE-MOON / FGO PROJECT`；
- 完整规则见 `docs/RENDERING.md` §5.1 与 `docs/CARD-STYLE.md` §〇；当前三张 Chaldea 卡：
  阵容=`Chaldea`，关卡配置=`fgo-wiki・Atlas Academy API`，阵容操作=`Chaldea・fgo-wiki・Atlas Academy API`；
- 设置卡不读外部数据，页脚只留版权（`版权所有　TYPE-MOON / FGO PROJECT`）；`tests/test_footer_sources.py` 已覆盖。

# FGOUID 出图标准

> 最后更新：2026-12-18　｜　适用版本：`fgo` 插件当前 master

> **试译标识（2026-12-16）**：JP-only 从者使用 fgo-wiki `CN_TL` 中文试译时，主从者卡在日文名下方、四类资料细分卡在名字下方显示 `日服试译 · 非官方` 胶囊；JP 原文/最新区域视图和官方 CN 视图不显示。试译文本/数值来自上游契约，FGOUID 不改写原文。

一句话：**所有卡片都是 1080 宽、暗金主题、pytakumi（HTML/CSS→Skia）渲染**。
阵容卡 2026-12 起也已 HTML 化（`core/teams_ui.py` + `templates/teams_card2.html`），
旧的 PIL 渲染器（`core/teams_card.py`）及专用素材已删除。
下面按「通用底层 → 视觉骨架 → 五类卡片 → 接入清单」四段写。

---

## 〇、数据来源（页尾硬规则）

- **数据来源只写在页尾**；正文、提示行、副标题里不再重复写来源。
- 页尾格式固定：`数据来源　<来源>・<来源>　｜　版权所有　TYPE-MOON / FGO PROJECT`（多来源用 `・` 连接，不要用 `·`）
- 页尾必须居中（`justify-content:center`）；外框/页眉/页脚统一规范见 [`RENDERING.md`](RENDERING.md) §5.1
- **只允许这 6 个来源名**，并**严格按官方写法区分大小写**（不要写成全小写/全大写）：

  `fgo-wiki`、`Atlas Academy API`、`Mooncell`、`Chaldea`、`游戏登录快照`、`游戏官网`

  > 大小写：`fgo-wiki` 小写；`Atlas Academy API` / `Mooncell` / `Chaldea` 首字母大写；
  > 中文来源照常写。

- **多来源必须全部展示**：按卡片实际用到的数据逐一列出，用 `・` 连接，不能只写一个来源、不能省略、不能用 `·` 或括号解释。
- 按卡片**实际用到的数据**选，不相关的不写、不加括号解释：
  | 卡片 | 页尾来源 |
  |---|---|
  | 从者卡 | `Atlas Academy API・Mooncell` |
  | 从者立绘卡 / 资料细分卡 / 礼装 / 待强化 / 羁绊加成（礼装） | `fgo-wiki・Atlas Academy API` |
  | 特性 / 特攻 | `fgo-wiki` |
  | 我的羁绊 / 从者币 / 羁绊户口 / 抽卡记录（最近）/ 时间轴 / 年度总结 | `游戏登录快照・fgo-wiki` |
  | 全部抽卡记录 / 年度抽卡记录 | `游戏登录快照・fgo-wiki・Atlas Academy API` |
  | 图鉴 / 档案 / 今日老婆 | `游戏登录快照・fgo-wiki・Atlas Academy API` |
  | 卡池 / 活动日历 | `fgo-wiki・游戏官网` |
  | 共享阵容 | `Chaldea` |
  | 关卡配置 / 素材掉落 | `fgo-wiki・Atlas Academy API` |
  | 阵容操作 | `Chaldea・fgo-wiki・Atlas Academy API` |
  | 周常 | `游戏登录快照・fgo-wiki・Mooncell` |
  | 抽卡明细 / 抽卡排行 | `游戏登录快照・fgo-wiki・Atlas Academy API` |
  | 别名库 | `fgo-wiki` |
  | 设置 | `版权所有`（无来源） |
  | 公告 | `游戏官网` |
  | 帮助卡（数据规模页）| 全部 6 种 |
- 反例（已清理）：`游戏登录快照（userSvtCollection.friendshipRank）`、`Chaldea 玩家共享`、
  `atlas academy api`（大小写不对）、在正文里写「数据来源 …」。

## 一、通用底层

### 1.1 渲染管线

| 项 | 值 |
|---|---|
| 引擎 | `pytakumi 0.1.5`（HTML/CSS → Skia 位图），不启浏览器 |
| 入口 | `core/render.py::render_png(html, base, quality=, extra_images=, bleed=, margin=)` |
| 画布宽 | **1080px**（设计稿固定值，全部卡片一致） |
| 边距 | **`body padding: 40px`（2026-12-18 统一）**；`bleed=40`、`margin` 8/10 → 左右可见外边距 = margin，不再出现左右不对称/右缘被裁 |
| 出血/裁边 | **全卡统一 `bleed=40`**；`margin` 8/10 决定可见外边距（= margin，左右对称）；不再用 28/30/32 等旧值 |
| 并发 | `Semaphore(2)`；实测 2C2G 容器 dpr=2 单张 ≈1.1s、峰值 +82MB |

> 早期原型 `templates/base_card.html` 已无代码引用（从者卡实际模板是 `card/templates/servant_card_data.html`，由 `card/build.py` 生成），不要再按旧文档找它。

### 1.2 画质档（用户 `fgo设置画质`）

| 档 | dpr | 编码 | 体积 |
|---|---|---|---|
| `hd` 高清 | 2 | PNG | ~1.3MB |
| `std` 标准（默认） | 2 | WebP q88 | ~1/3.6 |
| `lite` 省流 | 1.5 | WebP q85 | ~1/6 |

### 1.3 字体

| 层 | 字体 | 用在哪 |
|---|---|---|
| 正文 | GsCore **MiSans** → 系统文泉驿 → DejaVu 兜底 | 卡片所有正文/数字 |
| 衬线（随包） | **Shippori Mincho B1**（日文）/ **Noto Serif SC**（中文），均为 OFL 子集 | 宝具名 + 读音 |
| 衬线（本地可选） | `assets/fonts_local/` 里的 **FOT-テロップ明朝** / 筑紫Aオールド明朝 / 方正小标宋 | 有就用（优先级最高）|

- 字体栈：`FOT-TelopMin ProN → TEST-TsukuAOldMin Pr6N → Shippori Mincho → Zen Old Mincho → Noto Serif SC`
- 子集生成：`tools/subset_fonts.py`（只保留 wiki 数据里出现的字符，1.4MB / 1.7MB）
- 本地商业字体放 `assets/fonts_local/`（已 gitignore），重启生效；许可自负
- pytakumi 不扫系统字体，字体必须显式注入（`core/render.py::load_fonts` 会扫 `assets/fonts/` 与 `assets/fonts_local/`）；缺字会渲染成豆腐块

### 1.4 图片素材

| 层 | 位置 | 说明 |
|---|---|---|
| 随包小素材 | `card/assets/`（约 880KB） | 职阶图标（金/银/铜）、星级、徽标、指令卡、点赞图标|
| 运行时大图 | `<data>/FGOUID/art_v2/` | 立绘 / 礼装卡面 / 御主衣服图标 / 技能图标；JP 原版优先，1200MB LRU |
| 卡面缓存 | `<data>/FGOUID/cards/` | 渲染结果，key = 模型 JSON + 模板内容 + 画质 |

远程图必须通过 `extra_images` 注入（pytakumi 不自己读盘、不自己联网）；模板里用
`src="../assets/<name>"` 当 key。

素材预热按热点分档（头像（含五星）→ 五星全部立绘 + 四星单张 → 技能图标（含五星）→ 羁绊礼装 → 礼装头像）；热点下载默认 4 路并发，
清单与体积见 [`ASSETS-HOT.md`](./ASSETS-HOT.md)。

---

## 二、视觉骨架（所有卡片共用）

### 2.1 画布与卡片

```
页面底色   #080d15
卡片描边   1.5px 金属渐变（9 段金：#6E5620 → #C9A227 → #F8EDCB → … → #8A6E1A）
圆角       22px（内层 20.5px）
卡内底色   三段渐变 #17243D → #131E33(46%) → #0C1524
质感       内阴影 inset 0 0 0 1px rgba(0,0,0,.30) + 顶部 1.5px 高光带
```

### 2.2 配色

| 变量 | 值 | 用途 |
|---|---|---|
| `--gold-hi` | `#F5E3AE` | 标题、高亮 |
| `--gold` | `#E3C36B` | 次级高亮 |
| `--gold-mid` | `#C9A227` | 描边、竖条、英文小字 |
| `--num` | `#FFE9AE` | 大号数字 |
| 正文 | `#FFFFFF` / `#A9B8CC` / `#8E9CB0` | 主 / 次 / 弱 |

### 2.3 页眉

```
eyebrow   15px，letter-spacing .20em，金色系，左「F G O U I D」，右「模块名」
标题      **44px**，金色 #F5E3AE / 暖白 #FBF3DF 等（随卡主题），letter-spacing .06–.14em（2026-12-18 全卡统一；原 26–60px 混用已收口；主题层套展示衬线字体）
副标题    17px，弱色
右侧      一行日期（12.5–13px）+ 一行「数据截至 YYYY-MM-DD HH:MM」（11–12px，弱色）
          超过 24 小时：`at` 加 `warn` 类，颜色 #E8C877（琥珀）
          只用于 3 个读登录快照的模块；公共 wiki / Chaldea 不加个人数据时间
```

### 2.4 分节头

```
▌ 竖条 5×24px（金渐变）+ 中文标题 22px（letter-spacing .22em；各卡按密度 19–24px）
+ 右侧英文 13.5px（letter-spacing .18em，弱色）
+ 中间 1px 金色渐隐横线
```

### 2.5 页脚

居中灰字：`数据来源 … ｜ 版权所有 TYPE-MOON / FGO PROJECT`。常规卡 13.5px，高密表格/记录类历史沿用 12.5–13px（未统一，见 `CARD-OPTIMIZATION.md` §8），老婆卡粉主题另用 12/14px；颜色统一 #8E9CB0（waifu 玫瑰色）。
来源名严格按第〇节写（例如共享阵容写 `Chaldea`，**不要**写「Chaldea 玩家共享」）。所有卡片的来源/版权行由 `tests/test_footer_sources.py` 自动校验（写死模板与模块常量都覆盖）。

### 2.6 组件规范（2026-12-18 统一口径）

| 组件 | 规格 | 用在哪 |
|---|---|---|
| 页面主标题 | **44px**、金色/暖白（随卡主题）、letter-spacing .06–.14em；主题层套展示衬线字体；超长名字走各卡缩字号逻辑（从者卡 44→27、资料卡 44→22） | 所有卡片 `h1` / `.title` / `.head .name` / `.head .t` / `.hd-l .name` / `.theme-title` / `.htx .tt` |
| 页眉行 | 左：eyebrow 15px + 主标题 + 副标题 17px；右：日期（`YYYY-MM-DD 周X`）+ `数据截至 YYYY-MM-DD HH:MM` 或状态胶囊 | 所有卡片 |
| 日期 | 统一 `YYYY-MM-DD`；区间 `YYYY-MM-DD — YYYY-MM-DD`；时间轴刻度可简写 `MM-DD` | 全卡（活动/卡池页眉区间亦已统一） |
| section head | 金竖条 `▌` + 中文标题（页级 22px；宽表/密集列表可 18–20px 保排）+ 细线 + 英文小字 13.5px | `.sec-h` / `.sec` |
| stat chip | 圆角胶囊 9–10px、内边距 3–5px 8–10px、12px；数值可加粗金色；边框 `--g48` 或 1px 白 8% | 顶栏统计/筛选/属性 |
| 数值格 | 5 列/10 列网格或通栏固定值；高 28–29px、圆角 5px、底色 `--slot`、边 1px 白 10%；**无数值效果保留 ∅ 虚线格（Mooncell 习惯）** | 从者卡/资料卡技能与宝具 |
| 进度条 | 高 6px、圆角 3px、底 `--slot`、填充金渐变；右/左配数值 | 从者币/统计卡 |
| 头像墙 | 100px 为主（随数量降至 86/74/64px）；左上职阶图标、右上角标/状态；名字下方单行省略（短名/两行策略搁置） | 特性/特攻/图鉴/我的从者 |
| 页脚 | 居中灰字（常规 **13.5px**，高密记录/表格类历史 12.5–13px，waifu 粉主题 12/14px；**颜色统一 #8E9CB0**，原 #6C7A90/#3C4657 已提亮）；来源顺序 `游戏登录快照・fgo-wiki・Atlas Academy API`（按需增减，用 `・` 分隔），`｜ 版权所有 TYPE-MOON / FGO PROJECT`；由 `tests/test_footer_sources.py` 校验 | 全卡（设置卡无来源，只留版权） |

> 说明：A4「组件统一」不再对旧卡做整卡重排；新改/新加卡按上表，历史模板保留各自既有变体（如宽表 section head 20px）。

### 2.7 硬性约束（pytakumi 不支持）

`::before/::after`、`clip-path`、`filter:blur`、`backdrop-filter`、CSS `calc()`
—— 版式里一律不用；需要图形就用真元素 + `background-image`。
flex 子元素**禁止用百分比高度**，一律算 px。
正式卡正文字号 ≥12px，微标签 ≥11px，页脚常规 13.5px（历史 12.5–13px 未统一）；低于此不用于正式卡。

### 2.8 共享主题层（2026-12-18，注入式）

不修改各模板 CSS，由 `core/card_theme.py` 在 `render_png` 前把 `templates/_theme.css` 注入 `</head>` 之前（`FGOUID_THEME=0` 可整体关闭）。当前只做 4 类跨卡展示层：

| 项 | 规则 |
|---|---|
| 标题展示字体 | `h1 / .title / .head .name / .head .t / .hd-l .name / .theme-title / .htx .tt / .sec-h .t / .sec .t` → `FZXiaoBiaoSong-B05`、`方正小标宋_GBK`（缺省回退 Shippori/Noto Serif），400 字重；正文不用衬线。主标题不是上述选择器的卡，给元素加 `.theme-title` |
| 背景氛围 | `.inner` 叠加 `assets/theme/stars.png`（星点 760px 平铺）+ 顶部金/蓝径向光 + 原底色渐变；只做低对比氛围，面板下不压字 |
| 分区金条 | `.sec-h .bar / .sec .bar` 统一金属渐变 + 微光；不改宽高 |
| 面板 token | `--theme-panel-1/2/3`、`--theme-line/hi`；本轮先统一 CE `.ef/.lore` 与帮助 `.cmds .row` 的顶部金发丝线（仅 border-top-color） |
| 字体/风格约束 | 保留深蓝金主题、现有字号下限（正文≥12px/微标签≥11px）与图高；不逐卡美术重排 |

底纹素材：`assets/theme/stars.png`（`tools/make_theme_assets.py` 固定种子生成，透明 512×512 PNG）。**2026-12-18 已完成全卡 rollout**：先 6 张代表卡试点，再抽查 15 张其余模板（含群聊抽卡排行/长日文标题/粉主题老婆卡）；改主题后必须清缓存（`deploy.sh` 清 `cards/*.img` + 根目录 `*.img`，含 ce/help 独立缓存）并复出代表卡。完整过程/后续路线见 [`CARD-OPTIMIZATION.md`](CARD-OPTIMIZATION.md)。

---

## 三、五类卡片

### A. 公共 wiki 查询（不需要登录）

| 指令 | 出图 | 模板 | padding | 版式要点 |
|---|---|---|---|---|
| `fgo<任意词>` / `fgo从者` | 从者卡 | `card/templates/servant_card_data.html` | 40 | **指令卡保留英文官方卡面 `card_Q/A/B`（中文卡面是国服审查替换件，不换）**；立绘 + 六维 + 宝具 + 技能；中日双语名（`fgo设置语言`）；名字按宽度 44→27px 缩字号不折行；多战斗形象属性/副属性仅列与基础形态不同的形态，属性行下方一行「形态差异 第3阶段 秩序·善（人）」（阶段合并+灵衣，Mooncell 口径，不换行不套框）；部分形态命中的从者头像只挂一个编号（仅单个第1/2/3阶段用 ①/②/③；其余组合从④起，整卡连续递增不复用），图例展开该组合全部 `战斗形象「…」`；形态/套数切换条 `.setbar`（占一整行：左「形态 2/3 或 套装 1/2」胶囊 + 当前阶段/形态短文本，右「下一形态/下一套 →」+ 指令 chip；指令优先人工短别名如 `fgo所长 2`，旧居中 sethint 已废弃）；NP 标题 `.np-mod` 只放短标签（`宝具 N` / 形态名；**共用宝具不挂阶段标签**），主标题/英文/编号 nowrap、标签超长省略，避免长形态名挤折行；玛修 3 形态技能带图标与日文名，缺图标时用「技」占位；羁绊礼装模块运行时从 `bond_ce`+礼装表补、效果全文换行不截断（Atlas 的 `[servantName]` 占位符会换成从者名）；获取方式在 `hr-top` 内右对齐、放不下整行下移；宝具标签三套色（卡色红/绿/蓝、类型金、范围单体青/全体紫）；ATK/HP 下方各一行职阶/全从者排名（简洁版 `职阶 x/y · 全从者 x/y`；JP 可获取 475 口径，不可获得显示 `-`）；指令卡 46px 并底部对齐（与 ATK/HP 排名行、行底金线齐平）；宝具名 `.np-name` 的 `skewX(-7deg)` 是正常斜切设计（首字看似偏右并非裁切，勿加 padding 修）；无数值效果保留 ∅ 虚线占位格（Mooncell 习惯） |
| `fgo立绘 <名称/编号>` / `fgo<名称>立绘` / `fgo从者 <名称> 立绘` | 从者立绘卡 | `servant_art_card.html` | 40 | 2×2 四张原始立绘（取 `art_urls` 前 4 张；赠送四星前 3 张相同仍保留；第 5 张灵衣不展示；缺图占位「立绘暂缺」）；底部透明叠加单行小字（无底板/无背景色，带文字阴影）：第三张底部为职阶图标、星级图、从者名、`No.`、画师、声优；第四张底部为数据来源、版权所有；不显示 ATK/HP/技能 |
| `fgo从者技能` / `fgo从者宝具` / `fgo从者追加技能` / `fgo从者职阶技能` | 从者资料细分卡 | `servant_detail_card.html` | 40 | 外框/页脚按公共骨架（不引用 `templates/base_card.html`）；从者信息模块：顶行 `FGOUID / 卡片名` + 右上 `No.`；下行 96×96 圆形头像，与右侧三行垂直居中；右侧三行：职阶图标+★ → 名称（按宽度 44→22px 缩字号，仍超宽截断加 …）→ 阵营/特性值单独一行（去重、无标签、无金色，左侧 2px 竖线分组，12.5px/1.8，最多两行，超出省略）；追加技能 detail 按游戏原文保留 Lv.1 数值，显示中文名+日文名，数值格不加等级标题，追加技能不显示套数；职阶技能数量不固定、无等级/有固定效果值（嵌回官方描述句，Mooncell 风格），显示中文名+日文名，过滤隐藏 function、展开子技能 ID，分节标题为「共 N 个」；信息模块与正文之间 `.rule` 金线；`.sec-h` 标题（持有技能/宝具详情/追加技能）后紧跟「共 N 套技能 · 当前第 X 套」；技能 10 列 / 宝具 5 列；固定值/∅ 占位（无值效果保留 ∅ 虚线框，Mooncell 习惯）；Lv.10 不高亮；解析结束 `.orn` 金线+金色菱形；页脚只留数据来源/版权；2026-12-15：四张资料卡（技能/宝具/追加技能/职阶技能）头部右侧统一显示 ATK/HP 与一行简洁排名（JP 475，不可获得 `-`） |
| `fgo特性` | 特性索引卡 | `trait_card.html` | 36 | 顶部索引条 + 四段分组：`0–9 / A–G`、`H–N`、`O–T`、`U–Z`（中文按拼音首字母归档，未识别归「其他」），避免 A-Z 全细分把卡片拉高；组内 3 列 `特性名（别名）` + `N 人`；隐藏 16 个常用/可另查项，副标题标注「16 个特性未展示」；页脚 `fgo-wiki`；无个人数据时间 |
| `fgo从者特性 <特性> [职阶]` / `fgo<特性>特性从者 [职阶]` | 从者特性卡 | `trait_card.html` | 36 | 参考 `fgo羁绊加成 迦勒底之人`：按职阶分节（职阶图标+中文职阶+人数一行）；段内 100×100 头像墙，底部名字覆盖层；`日服`=仅日服、`补`=Mooncell 补充；部分形态成员头像只挂一个编号（仅单个第1/2/3阶段用 ①/②/③；其余组合从④起、整卡连续），职阶区底部图例展开该组合全部 `战斗形象「…」`；最多 100 位，超限顶部 `.warn` 提醒未展示完全；职阶筛选支持 `常规七骑/剑/…/ex/ex1/ex2/盾/仇/…`；>80 位预估直接 `std` |
| `fgo特攻` | 特攻索引卡 | `tokou_card.html` | 36 | 类似特性索引：顶部索引条 + 四段分组 `0–9/A–G`、`H–N`、`O–T`、`U–Z` + `万物` 组；每项类别名 + 拥有该特攻的从者数；万物组下含状态目标（爱炎/魅惑/毒/灼伤…）；无底部说明 |
| `fgo从者特攻 <类别> [职阶]` | 某类特攻从者卡 | `tokou_card.html` | 36 | 标题「特攻从者 · 类别」；按职阶分节 + 100×100 头像墙；角标 `日服`/`万物`/`多重`；最多 100 位并按职阶筛选；支持职阶筛选 |
| `fgo从者特攻对象 <从者> [类别]` | 从者特攻对象卡 | `tokou_card.html` | 36 | 身份头（头像/职阶图标/星级/No./多重特攻）；来源行；按精确命中组合分节（三重→二重→一重，不重复头像），每节头像墙；头像左上角按星级着色的职阶图标（4/5★金、3★银、1/2★铜）、左下角日服角标；整卡默认最多 100 位且只省略单重组合头像，多重组合完整展示，省略处在最后一个头像后追加 `… 等 N 位` 虚线格；带类别时显示该类别全部对象不截断；万物只回文字提示不入卡；>80 位预估直接 `std` |
| `fgo礼装` | 礼装卡 | `ce_card.html` | 40 | 卡面 + 星级/COST；标题 44px 与从者卡一致、下方 18px 日文名；左上角图标用 Atlas `Faces` 128×128 原图，64px 显示（2x ≈ 1:1）、`object-fit:cover` 不拉伸；展示名一律用 `name`，日文名用 `name_jp`；ATK/HP 无成长的固定等级礼装（到手即满破）效果统一标「满破效果」、数值显示单值；2026-12-18 效果区移入右侧信息列（与卡面同列，消掉右侧大段空白）|
| `fgo御主衣服` | 衣服卡 | `mystic_card.html` | 40 | 衣服图 + 技能词条逐级数值 |
| `fgo活动 [词]` | 活动列表 | `list_card.html` | 40 | 横幅 + 标题 + 时间条 |
| `fgo卡池 [词]` | 卡池时间轴 | `gacha_card.html` | 36 | 时间轴 + UP 从者头像；日期区间统一 `YYYY-MM-DD — YYYY-MM-DD` |
| `fgo日历` | 日历 | `calendar_card.html` | 36 | 按周排的公告轴；时间轴区间 `YYYY-MM-DD — YYYY-MM-DD` |
| `fgo帮助` | 帮助卡 | `help_card.html` | 40 | 顶部横幅 + hero 统计条（深色半透明底+金边，标签 14px #E9DFC7、数字 36px）+ 指令语法 13px #B4C4D9 + 三列网格行内项数均分（4→2+2、7→3+2+2，避免尾行孤项）+ 8 模块标题（54px 圆形金属环阿尔托莉雅脸头像，按图鉴编号 No.2/119/129/179/284/86/155/3 顺序，`assets/help_avatars/` + 单行模块标题 + 渐隐横线）+ 三列 Lucide 线性图标清单（`assets/help_icons/`，ISC；功能名主标题、指令小字、无单卡/面板边框）；公共页脚 |
| `fgo别名 <名称>` / `fgo<名称>别名` | **别名库卡** | `alias_card.html` | 36 | 标题固定「别名库」；条目行带头像/职阶图标/金色星级；「默认别名」+「自定义别名」两栏胶囊；页脚数据来源与版权 |

共性：先查本地 `fgo.db`，命中直接出；卡片失败**降级成纯文字**，帮助卡还有仓库内预渲染图兜底。

### B. 登录 / 个人数据（需扫码或导入）

| 指令 | 出图 | 模板 | 版式要点 |
|---|---|---|---|
| `fgo登录` → `fgo确认` | 二维码（**PIL/qrcode**，非模板） | — | `core/qr.py`，box=8，border=2 |
| `fgo档案` | 御主档案卡 | `profile_card.html` | 页眉信息块 + 资源格 + 图鉴柱状图（ALL + 7+7 职阶）+ 冠位助战（7 席一行）+ 通关 TOP5 |
| `fgo抽卡记录` / `fgo全部抽卡记录` / `fgo年抽卡记录` | 召唤记录卡 | `account_card.html` | 总记录（评级/出货率/平均）+ 五星网格 + 卡池明细；**全部记录 = 9 列 × 90px 头像（横向间距 22px、行距 6px），上方名字 12px + 头像内数量/获得日期 YYYY-MM-DD**；年度记录保持 8 列卡池框（名字/日期/UP 等标签）；近期卡池/历史 TOP10 |
| `fgo周常` | 周常卡 | `daily_card.html` | 御主 7 chips + 本周步进方块 + 本月 3 格 |
| `fgo我的硬币` | 从者币卡 | `coins_card.html` | 身份条（96px 头像/27px 御主名/18px UID）+ 统计条 + 排行条（头像/进度条/现存/累计）或单从者大图；结束 `.orn` |
| `fgo我的图鉴` | 图鉴卡 | `collection_card.html` | 身份条（96px 头像/27px 御主名/18px UID）→ `144/192 · 收集率` → `.rule` 金线 → 五星/四星头像墙；右上角数据时间；结束 `.orn` |
| `fgo我的羁绊` | 羁绊一览卡 | `bond_list_card.html` | 按羁绊等级分行；顶部 96px 身份条 + chips；说明行在身份条下；头像按人数 100/86/74/64px 自适应，≥200 只展示前 200 并提示省略；右上只留数据时间；结束 `.orn` |
| `fgo羁绊户口 [职阶/EX1/EX2/户口数]` | 羁绊户口卡 | `bond_rank.html` | 每组「户数 + 礼装图标 + 从者头像墙」；礼装区显示全部礼装，头像起点按 `len(ces)` 动态右移（`max(430, 72 + n×78 + 12)`），每行头像数按剩余宽度自适应，5 户口及以上不重叠；默认前 15 组；数字筛户口 |
| `fgo我的从者` / `fgo我的百级从者` | 从者等级卡 | `servant_levels_card.html` | 复用羁绊卡头像墙：120 / 101–119 / 100 分节；顶部身份条（96px 头像/27px 御主名/18px UID，暂不显示中意从者），chips 同行右对齐；身份条下留 26px 空白再放说明行；头像左上职阶图标、右上等级徽章；右上角只留数据时间；结束 `.orn` 金线+菱形后接页脚 |
| `fgo时间轴` | 抽卡时间轴卡 | `timeline_card.html` | 月度柱状图 + 数据分析；右上角数据时间 |
| `fgo年终总结` | 年度总结卡 | `summary_card.html` | 月度柱状图 + 五星墙；右上角数据时间/历史存档 |
| `fgo旅程记录` | 旅程记录卡 | `journey_card.html` | 主视觉：昵称/圣晶石/中意从者；四数据条 → 起点→现在时间轴 → 冠位 9 席一排竖卡；不用独立圆角盒子 |

规则：
- 3 个个人数据模块（个人数据 / 抽卡记录 / 数据汇总）的出图，右上角固定
  「生成日期 + 数据截至 YYYY-MM-DD HH:MM」，让用户知道数字是哪次的；超过 24 小时变琥珀色。
- 欧非评级/出货率样式唯一入口：`core/rating.py::style(rate)`（数据取 `rating(rate)`，
  与群排行同表）。普通等级为纯色；冠位欧皇例外，用橙红→金文字渐变
  `linear-gradient(183deg,#ff5a2a,#fbe546)` + `background-clip:text` + `color:transparent`。
  抽卡记录/年记录/全部记录的「评级 + 百分比」放在同一个 `.verdict-line` 外层元素，
  百分比放内层 `.rate-num` span 只控制字号；**评级标题在上、出货率在下**（用 `<br>` +
  内联 span，不要用 block 子元素，否则 background-clip:text 丢字）；渐变只加外层，
  不要让 span 重新起渐变。
  抽卡记录、年记录、全部记录、时间轴、年终总结、档案的评级标签与出货率数字统一用
  `TIER_STYLE`，不要在卡片内另写色值/渐变色副本。
- 公共 wiki 卡 / Chaldea 阵容卡**不加**个人数据时间。
- 数据来自 `<data>/FGOUID/users/<region>/<uid>.json.gz`（只存解析后的模型，不存逐抽）
- 读的时候过一遍 `reconcile()`，把「口径类」字段（图鉴分母、无记名灵基折算）按当前标准重算，**老档案不用重新同步**

### B·补：冠位助战（档案紧凑版 / 旅程竖卡版）

**数据同源**（`model.grand`），版式按卡片空间取用两种：

| 用在 | 函数 | 版式 |
|---|---|---|
| `fgo档案` | `cards_html()` | 7 席一行、卡片宽 132px、头像 116px、无外框、文字直接铺底 |
| `fgo旅程记录` | `cards_html_board()` | **9 席一排竖卡**（1:1 复刻游戏内冠位编队） |

紧凑版（档案）：

- 头像**左上角** Atlas 冠位职阶图标（`grandcls_{id}.png`），**右上角**宝具数量；
  **等级在头像底部、金色居中**；昵称在头像下方**顶格左对齐**（单行，超出省略）；
  头像/昵称/礼装三行同宽 116px 且左对齐；携带礼装图标（36px，最多 3 个，无则「无礼装」）。

竖卡版（旅程）：

- 每席 **98×342**，整行 9 席（7 常规 + 额外职阶Ⅰ/Ⅱ），间距 14px 居中；
- **全身立绘铺满卡片**（`object-fit:cover`，顶部对齐），下方 **3 行礼装卡面**（卡面裁 94×44，与立绘同宽、无边框、三行紧贴）
  压在立绘上，**遮住下半身**；
- 左上角冠位职阶图标（22px 圆形，深底 + 金描边），右上角宝具数（金底深字）；
- **等级金色居中、位于礼装块上方**（`bottom:132px`，12px，紧贴礼装块），背景透明，只加淡径向暗影；
- 立绘用**窄立绘 `NarrowFigure@0`**（148×375，头到胯，与游戏卡片同款），cover 居中裁切；
  缺窄立绘时该席回退全身立绘最终再临（`b@2`）重渲染；礼装用横向小图标 `EquipFaces`（150×68），`object-fit:cover; object-position:center`，不再需要逐张偏移；
- 礼装满破时右下角叠星标（`assets/grand/ce_mb_star.png` = `icon_star_small_gold`，14px + 投影）；
- **不显示**职阶大徽记、技能等级、生命/攻击。

### C. 设置（通用模板 1080 卡）

| 指令 | 出图 | 说明 |
|---|---|---|
| `fgo设置` | **设置卡（通用 1080 宽）** | 当前 7 项值 + 8 条指令；改完当场生效 |
| `fgo设置语言/画质/技能/数据进度/公告` | 纯文字确认 | 单项改动只需要一句回执 |
| `fgo拉黑 / 解黑 / 黑名单` | 纯文字 | 管理员专用 |

设置卡与其它卡一样走通用 1080 模板（外框/内框/四角/top-gloss/sheen/页眉后 `.rule`/结尾 `.orn`/居中页脚，`width=1080, bleed=40, margin=8`）。它不读取外部数据，**没有数据来源**，页脚只显示 `版权所有　TYPE-MOON / FGO PROJECT`，不写 `FGOUID 设置` 前缀。出图固定默认开启，不再提供 `fgo设置出图` 开关；渲染失败/超时由调用方发文字保底。

### D. 互动

| 指令 | 出图 | 说明 |
|---|---|---|
| `fgo今日老婆` | 从者卡同款外观（`templates/waifu_card.html`，粉主题；不套 `.inner` 星点底纹） | 按「账号 + 日期」定种子，同一天固定 |
| `fgo每日一抽` | 纯文字 | 出货记进图鉴 |
| `fgo我的图鉴` | 纯文字 | 星级分布 + 最近几抽 |

### E. 阵容（HTML 版）

| 项 | 值 |
|---|---|
| 模块 | `core/teams_ui.py` + `templates/teams_card2.html`（**pytakumi，与其它卡统一**）|
| 尺寸 | 设计稿 **1080 宽**，dpr=2 → 实际 2160 宽 |
| 版式 | 每队一个带边框面板；每个从者一竖列；顶部模式徽标：**普通阵容**（全部无冠位从者：头像框内下方叠等级/技能追加 → 紧贴长方形横图礼装（与头像同宽，最多 1 张）→ 星级/名字；无礼装时星级/名字直接紧接头像）或 **支持冠位从者**（任一队含冠位从者：窄立绘框；冠位从者蓝白冠位框 + **固定 3 槽**（槽 2 为羁绊礼装，空槽不透明灰底「无礼装要求」）；普通从者置灰框 + **固定 1 槽**（无礼装时该 1 槽灰底「无礼装要求」）；框内自上而下 等级/技能追加技能/礼装）；宝具角标仅 5 宝金色；满破礼装用右下角图标；羁绊礼装按 `grandBondEquipSkillChange` 显示羁绊礼装图标（通常）或 `NP` 文字（50NP 效果） |
| 素材 | 点赞图标 `thumb_up.png`（Bootstrap Icons，MIT）；普通模式头像 Faces + 礼装方图；冠位模式 `NarrowFigure` 立绘（缺省回退 `CharaGraph b@2` → Faces）+ `EquipFaces` 横版礼装（缺省回退 Faces）；职阶/冠位图标由 Atlas 远程图注入 |
| 大图保护 | 6 队以上 `hd` 自动改 `std`（同分辨率 WebP，防 base64 截断）|
| 缓存 | key = 渲染 HTML + 画质 的 sha1 |
| 公共骨架 | 与其它卡统一：公共外框/内框、金属环发光、四角、top-gloss/sheen、页眉下 `.rule` 金线、结尾 `.orn`、居中 13.5px 页脚（来源 `Chaldea`）；`--pad-x:40px` 保留以兼容 1000px 面板坐标 |
| 历史 | PIL 版（`core/teams_card.py`）与专用素材已于 2026-12-07 删除，仅 HTML 版 |

### E·补：关卡配置卡（2026-12-17）

| 项 | 值 |
|---|---|
| 模块 | `core/quest_config_card.py` + `templates/quest_config_card.html` |
| 指令 | `fgo阵容配置` / `fgo阵容敌方配置`（可跟活动/关卡/ID；无参数沿用上次阵容查询或当前 JP 关卡）|
| 数据 | Atlas JP quest phase：`bond`/`exp`/`recommendLv`/`consume`、`restrictions`、`stages[].enemies`（头像/职阶/属性/Lv/HP/ATK/技能/被动/宝具/特性）、`drops`（按 `(type,objectId)` 聚合，期望=Σ`dropExpected×num`；非 item 用 `svt_info` 解析名字/图标）、`gifts`/`presents`/`phaseGifts` |
| 视觉 | 1080 暗金卡：关卡信息固定 4 行（开始/关闭时间；推荐Lv/消费AP/羁绊/经验；类型/章节/地点/场地特性；通关后/Battle数/阶段列表；不足 4 格右侧留空）→ 编队条件 → WAVE 敌方卡片（技能/宝具/特性）→ 战利品图标+期望（含 `svt_info` 解析的非 item 掉落）→ 通关奖励；无接口附加信息区；素材/奖励图标优先 Atlas item 元数据 `icon` URL（缺省回落 `JP/Items/{id}.png`），非 item 用 `Faces/f_{id}0.png`；名字本地 `item_names`/`svt_info` 优先 |
| 掉落顺序 | 苹果 → 兽之足迹 → 金材料 → 银材料 → 铜材料 → 秘石 → 魔石 → 辉石 → 金棋子 → 银棋子 → 5★狗粮 → 4★狗粮 → 3★狗粮 → 量子；同类别按 Atlas `dropPriority` 降序 |
| 敌方排版 | 默认一排 2 个；任一 WAVE 敌方数 ≥3 时整卡敌方配置统一切一排 3 个（319px×3，余位留空；`枪冠` 的 3 敌也一排 3 个）；单条职阶被动 nowrap 不折行（如「气息遮断 D」）；敌方头像资源名带 URL 摘要，避免跨关卡旧缓存 |
| 图标 | 素材/奖励图标优先用 Atlas item 元数据 `icon` URL（非默认 URL 文件名带摘要，防旧缓存），如魔力棱镜 id 3→`Items/7.png`；不能默认 `Items/{id}.png` 对所有道具都正确；敌方头像 `Enemys/*00.png` 缺失时回落 `01.png`，再缺才占位 |
| 译名 | 特性取自 fgo-wiki 翻译契约（运行时 `fgo.db.trait_entities` + 场地 `fieldAir` 等映射）；属性/职阶/关卡类型/通关后/限制类型与频率/宝具 rank/card 中文化；内部技术特性隐藏；已知场地特性显示在关卡信息 |
| 公共骨架 | 与其它卡统一：公共外框/内框、四角、top-gloss/sheen、页眉下 `.rule` 金线、结尾 `.orn`、居中 13.5px 页脚（来源严格为 `fgo-wiki・Atlas Academy API`）；`--pad-x:40px` 保留（信息 4×242px 网格）；标题 44px（2026-12-18 全卡统一） |
| 边界 | 战斗效果长文不在 Atlas 接口中；`场地效果/开场效果` 只有 ID 无名称，卡片显示「获取失败」；敌方技能/限制原文日文；掉落为统计估算，非必掉；两个入口当前仍共用同一张配置卡 |

### E·补：素材掉落卡（2026-12-19）

| 项 | 值 |
|---|---|
| 模块 | `core/material_drop.py`、`core/material_drop_card.py` + `templates/material_drop_card.html` |
| 指令 | `fgo素材 <素材名>`（别名 `fgo刷素材 <素材名>`）|
| 数据 | fgo-wiki `data/material_drops.json`：JP 普通常驻自由本、白纸化地球常驻自由本（war 401 `afterClear=repeatLast`）、常驻冠位戴冠战（`冠位研鑽戦` 永久版本）掉落样本（`dropExpected × num` 为每次期望；`AP/个 = consume / 期望`）；CN 物品名优先、JP 名仅在 CN 无该素材时回退并标「日服素材」；只查 `farmable=1`，圣晶石/圣杯/传承结晶等提示不可刷取；关卡名/章节优先本地 `quest_names` |
| 视觉 | 1080 暗金卡：顶部图标+素材名+类型；主体 `常驻刷取副本 TOP 5` 行（排名、类别标签「自由本/白纸化/常驻戴冠战」、副本名、章节、AP、预计 AP/个、平均每次数量、样本数；每行简略信息含按 wave 的敌人名+HP（JP 原文）与其他掉落素材名）；无样本时空状态；底注「以日服常驻副本掉落样本估算 · 非官方概率 · 含自由本/白纸化/常驻戴冠战」；页脚严格 `fgo-wiki・Atlas Academy API` |
| 算法/门槛 | 默认 `runs >= 100`；按 `AP/个` 升序（同值按样本量降序）；无达标样本才展示低样本并明示；不含活动/主线/修炼场/一次性高难/奥尔加玛丽关卡/限时重演/冠位名代战 |
| 边界 | 运行期只读 DB + Atlas CDN 图标；不联网查掉落；渲染失败降级文字；不把 JP 样本写成 CN 官方掉率 |

### E·补：详细操作卡（2026-12-17）

| 项 | 值 |
|---|---|
| 模块 | `core/teams_action.py` + `templates/teams_action.html` |
| 队伍区 | 直接复用 `teams_card2.html` 的队伍面板 HTML 与 CSS（`.lu` 作用域），自动匹配普通/冠位模式 |
| 操作流程 | `回合N` 标题下逐行展示；操作者/目标统一用 `一号位/二号位/三号位`，技能名仍标 `技能1/2/3` |
| 目标 | 技能目标紧跟技能名右侧同一行（不另起行、不推到最右）；出卡目标放在回合头 `WAVE 回合N` 后放大显示（头像 32px、13.5px 文字胶囊）；操作者/目标头像统一 28px 与技能图标同大 |
| 公共骨架 | 与其它卡统一：公共外框/内框、四角、top-gloss/sheen、页眉下 `.rule` 金线、结尾 `.orn`、居中 13.5px 页脚（来源严格为 `Chaldea・fgo-wiki・Atlas Academy API`）；页脚不再塞关卡 QID；`--pad-x:40px`、`.lu` 1000px 保持以复用阵容面板 |
| 出卡 | 文案为「出卡」；宝具/暴击使用 `assets/cards/np_{buster,arts,quick}.png` / `crit_{buster,arts,quick}.png` 合成卡图，不再叠加文字角标；普通卡用 `card_A/B/Q.png` |

---

## 三·补：从者头像的职阶图标规则（2026-12 定）

**凡是显示从者头像、但头像上不标星级的场景**（头像墙 / 待强化列表 / 以后的列表卡），
在头像**左上角**叠一个**职阶图标**，颜色随稀有度：

| 稀有度 | 图标颜色 | 资产 |
|---|---|---|
| 5★ / 4★ | 金 | `assets/cls_{class}_gold.png` |
| 3★ | 银 | `assets/cls_{class}_silver.png` |
| 2★ / 1★ | 铜 | `assets/cls_{class}_bronze.png` |

- 图标尺寸 22×22，绝对定位 `left:2px; top:2px`，带轻微投影保证深色头像上也看得清。
- 已有应用：`我的羁绊`（`templates/bond_list_card.html`）、`待强化`（`strengthen_card.html`）。
- 为什么：头像墙格子里塞「5★」文字会挤占立绘；用职阶图标+金属色既能看出职阶，也能看出稀有度。
- 新卡如果画头像墙，复用 `core/strengthen_card.py::_cells` 的写法与这套资产。

## 四、新增一张卡片的接入清单

1. **模板**：`templates/xxx_card.html`，按 §2.6 骨架与 §2.8 主题层要求参考现役模板（如 `coins_card.html`/`help_card.html`；`base_card.html` 已无引用，不要复制）；`body padding:40px`、渲染 `bleed=40`、主标题 `44px`；主标题不是主题层选择器覆盖的写法时加 `.theme-title`；保留 `.inner` 与 `--bg-top/base/bottom` 变量；模板清单见 `templates/README.md`
2. **模块**：`core/xxx_card.py`
   - `xxx_html(model)`：只做字符串替换，末尾**必须检查未填充占位符**（`left = [m for m in html.split("{{") …]`）
   - `get_xxx_png(model, quality)`：缓存 key = `sha1(html + quality)` → `store.file("cards")/xxx_<key>.img`
   - 远程图走 `card/fetch.py::remote_images`，冷启动先并发预取
3. **指令**：默认出图（`image_on(ev)` 固定 `True`，无出图开关）→ 渲染失败/超时**一定降级文字**
4. **帮助卡**：按 `docs/modules/README.md` 的模块边界在 `core/help_card.py` 对应区块加一行（`on=True/False`）；说明保持一行短句，并重新生成 `assets/help.png`
5. **文档**：`templates/README.md` 模板表 + `docs/CARD-STYLE.md`/`docs/RENDERING.md`（如涉及视觉）+ 对应 `docs/modules/*.md`（`updated:`+变更记录）+ `docs/TODO.md`

---

## 附：降级策略

| 场景 | 行为 |
|---|---|
| pytakumi 不可用 | 帮助卡发仓库内预渲染图 `assets/help.png`，其余发文字 |
| 渲染超时 | 活动/卡池 25s、礼装卡 45s、御主衣服 40s（这三条显式 `wait_for`）；从者卡不设超时、异常即降级。超时先发文字并提示「再发一次就有图」 |
| 渲染异常 | 记 `logger.warning`，发文字 |
| 远程图拉不到 | 缺图位置留同尺寸占位，版式不跳 |
## 星级展示（图片版）

统一入口 `core/stars.py`：

- `text(n)` → 纯文字 `★N`（文字输出、降级场景用）；
- `span(n)` → **图片星级**：用官方解包的**整条星级图** `../assets/star{N}.png`（1★~5★ 各一张，
  来源 `CommonUIAtlas` 的 单星/★★/★★★/★★★★/★★★★★）；5/4★ 金（原始色）、3★ 染银、2★ 及以下染铜。
- **高度统一 `STAR_PX = 17px`**（`core/stars.py`）：对齐从者卡「No. 编号」字高；
  所有卡片都不再单独传字号（老婆卡原来的 19px 已去掉），要调就改这一个常量。

`span()` 会自动从 `extra` 里的 `font-size:Npx` 推导图片尺寸，保证与旧文字版排版一致。

## 职阶图标

- 来源：`card/assets/<class>_{gold,silver,bronze}.png`（从者卡/别名卡）、`assets/cls_<class>*.png`（冠位卡）；
- **特殊职阶**（他人格/伪装者/月之癌/复仇者/降临者）原先的图标符号超出菱形底板、被裁掉一块，
  已按 `overrides/class_icons.json` 记录的映射从解包 `DownloadClassIconsAtlas` 重建（80×80 与 176×176 两套，
  金=原始、银/铜按色调重染）。

# FGOUID 出图标准

> 最后更新：2026-12-15　｜　适用版本：`fgo` 插件当前 master

一句话：**所有卡片都是 1080 宽、暗金主题、pytakumi（HTML/CSS→Skia）渲染**。
阵容卡 2026-12 起也已 HTML 化（`core/teams_ui.py` + `templates/teams_card2.html`），
旧的 PIL 渲染器（`core/teams_card.py`）及专用素材已删除。
下面按「通用底层 → 视觉骨架 → 五类卡片 → 接入清单」四段写。

---

## 〇、数据来源（页尾硬规则）

- **数据来源只写在页尾**；正文、提示行、副标题里不再重复写来源。
- 页尾格式固定：`数据来源　<来源> · <来源>　｜　版权所有　TYPE-MOON / FGO PROJECT`
- 页尾必须居中（`justify-content:center`）；外框/页眉/页脚统一规范见 [`RENDERING.md`](RENDERING.md) §5.1
- **只允许这 6 个来源名**，并**严格按官方写法区分大小写**（不要写成全小写/全大写）：

  `fgo-wiki` · `Atlas Academy API` · `Mooncell` · `Chaldea` · `游戏登录快照` · `游戏官网`

  > 大小写：`fgo-wiki` 小写；`Atlas Academy API` / `Mooncell` / `Chaldea` 首字母大写；
  > 中文来源照常写。

- 按卡片**实际用到的数据**选，不相关的不写、不加括号解释：
  | 卡片 | 页尾来源 |
  |---|---|
  | 从者卡 / 礼装 / 活动 / 待强化 | `fgo-wiki · Atlas Academy API` |
  | 我的羁绊 / 抽卡记录 / 年度总结 / 从者币 | `游戏登录快照 · fgo-wiki` |
  | 图鉴 / 档案 / 今日老婆 | `游戏登录快照 · fgo-wiki · Atlas Academy API` |
  | 卡池 / 活动日历 | `fgo-wiki · Mooncell` |
  | 共享阵容 | `Chaldea` |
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
| 边距 | `body padding`: 36px（档案/统计/时间轴/别名：`profile` `account` `coins` `daily` `gacha` `calendar` `news` `alias`）；40px（单条目卡：`base` `ce` `mystic` `help` `list`） |
| 出血/裁边 | 默认 `bleed=40, margin=10`；后加的卡统一 `bleed=28, margin=8`（裁得更紧，四周不浪费） |
| 并发 | `Semaphore(2)`；实测 2C2G 容器 dpr=2 单张 ≈1.1s、峰值 +82MB |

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
| 运行时大图 | `<data>/FGOUID/art_v2/` | 立绘 / 礼装卡面 / 御主衣服图标 / 技能图标；JP 原版优先，300MB LRU |
| 卡面缓存 | `<data>/FGOUID/cards/` | 渲染结果，key = 模型 JSON + 模板内容 + 画质 |

远程图必须通过 `extra_images` 注入（pytakumi 不自己读盘、不自己联网）；模板里用
`src="../assets/<name>"` 当 key。

素材预热按热点分档（头像 → 4/5★立绘 → 技能图标 → 羁绊礼装 → 礼装头像），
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
标题      52px，#F5E3AE，letter-spacing .06–.14em（2026-12-09 起新卡统一；旧卡 34px 逐步迁移）
副标题    17px，弱色
右侧      一行日期（12.5–13px）+ 一行「数据截至 YYYY-MM-DD HH:MM」（11–12px，弱色）
          超过 24 小时：`at` 加 `warn` 类，颜色 #E8C877（琥珀）
          只用于 3 个读登录快照的模块；公共 wiki / Chaldea 不加个人数据时间
```

### 2.4 分节头

```
▌ 竖条 5×24px（金渐变）+ 中文标题 22px（letter-spacing .22em）
+ 右侧英文 13.5px（letter-spacing .18em，弱色）
+ 中间 1px 金色渐隐横线
```

### 2.5 页脚

13.5px 居中灰字：`数据来源 … ｜ 版权所有 TYPE-MOON / FGO PROJECT`。
来源名严格按第〇节写（例如共享阵容写 `Chaldea`，**不要**写「Chaldea 玩家共享」）。

### 2.6 硬性约束（pytakumi 不支持）

`::before/::after`、`clip-path`、`filter:blur`、`backdrop-filter`、CSS `calc()`
—— 版式里一律不用；需要图形就用真元素 + `background-image`。
flex 子元素**禁止用百分比高度**，一律算 px。
正式卡正文字号 ≥12px，微标签 ≥11px，页脚 13.5px；低于此不用于正式卡。

---

## 三、五类卡片

### A. 公共 wiki 查询（不需要登录）

| 指令 | 出图 | 模板 | padding | 版式要点 |
|---|---|---|---|---|
| `fgo<任意词>` / `fgo从者` | 从者卡 | `base_card.html` | 40 | 立绘 + 六维 + 宝具 + 技能；中日双语名（`fgo设置语言`）；名字按宽度 42→27px 缩字号不折行；多灵基属性在属性行下方按「灵基 1·2 秩序·恶」分组显示；形态/套数提示用胶囊行（形态 1/3 +「看下一形态 fgo玛修 2」）；玛修 3 形态技能带图标与日文名，缺图标时用「技」占位；羁绊礼装模块运行时从 `bond_ce`+礼装表补、效果全文换行不截断（Atlas 的 `[servantName]` 占位符会换成从者名）；获取方式在 `hr-top` 内右对齐、放不下整行下移；宝具标签三套色（卡色红/绿/蓝、类型金、范围单体青/全体紫）；ATK/HP 下方各一行职阶/全从者排名（简洁版 `职阶 x/y · 全从者 x/y`；JP 可获取 475 口径，不可获得显示 `-`）；指令卡 46px 并底部对齐（与 ATK/HP 排名行、行底金线齐平） |
| `fgo立绘 <名称/编号>` / `fgo<名称>立绘` / `fgo从者 <名称> 立绘` | 从者立绘卡 | `servant_art_card.html` | 40 | 2×2 四张原始立绘（取 `art_urls` 前 4 张；赠送四星前 3 张相同仍保留；第 5 张灵衣不展示；缺图占位「立绘暂缺」）；底部透明叠加单行小字（无底板/无背景色，带文字阴影）：第三张底部为职阶图标、星级图、从者名、`No.`、画师、声优；第四张底部为数据来源、版权所有；不显示 ATK/HP/技能 |
| `fgo从者技能` / `fgo从者宝具` / `fgo从者追加技能` / `fgo从者职阶技能` | 从者资料细分卡 | `servant_detail_card.html` | 40 | 外框/页脚沿用 `base_card.html`；从者信息模块：顶行 `FGOUID / 卡片名` + 右上 `No.`；下行 96×96 圆形头像，与右侧三行垂直居中；右侧三行：职阶图标+★ → 名称（按宽度 30→22px 缩字号，仍超宽截断加 …）→ 阵营/特性值单独一行（去重、无标签、无金色，左侧 2px 竖线分组，12.5px/1.8，最多两行，超出省略）；追加技能 detail 按游戏原文保留 Lv.1 数值，显示中文名+日文名，数值格不加等级标题，追加技能不显示套数；职阶技能数量不固定、无等级/有固定效果值（嵌回官方描述句，Mooncell 风格），显示中文名+日文名，过滤隐藏 function、展开子技能 ID，分节标题为「共 N 个」；信息模块与正文之间 `.rule` 金线；`.sec-h` 标题（持有技能/宝具详情/追加技能）后紧跟「共 N 套技能 · 当前第 X 套」；技能 10 列 / 宝具 5 列；固定值/∅ 占位；Lv.10 不高亮；解析结束 `.orn` 金线+金色菱形；页脚只留数据来源/版权；2026-12-15：四张资料卡（技能/宝具/追加技能/职阶技能）头部右侧统一显示 ATK/HP 与一行简洁排名（JP 475，不可获得 `-`） |
| `fgo礼装` | 礼装卡 | `ce_card.html` | 40 | 卡面 + 星级/COST；标题 42px 与从者卡一致、下方 18px 日文名；左上角图标用 Atlas `Faces` 128×128 原图，64px 显示（2x ≈ 1:1）、`object-fit:cover` 不拉伸；展示名一律用 `name`，日文名用 `name_jp`；ATK/HP 无成长的固定等级礼装（到手即满破）效果统一标「满破效果」、数值显示单值 |
| `fgo御主衣服` | 衣服卡 | `mystic_card.html` | 40 | 衣服图 + 技能词条逐级数值 |
| `fgo活动 [词]` | 活动列表 | `list_card.html` | 40 | 横幅 + 标题 + 时间条 |
| `fgo卡池 [词]` | 卡池时间轴 | `gacha_card.html` | 36 | 时间轴 + UP 从者头像 |
| `fgo日历` | 日历 | `calendar_card.html` | 36 | 按周排的公告轴 |
| `fgo帮助` | 帮助卡 | `help_card.html` | 40 | 统计条 + 四栏指令网格 + 提示 |
| `fgo别名 <名称>` / `fgo<名称>别名` | **别名库卡** | `alias_card.html` | 36 | 标题固定「别名库」；条目行带头像/职阶图标/金色星级；「默认别名」+「自定义别名」两栏胶囊；页脚数据来源与版权 |

共性：先查本地 `fgo.db`，命中直接出；卡片失败**降级成纯文字**，帮助卡还有仓库内预渲染图兜底。

### B. 登录 / 个人数据（需扫码或导入）

| 指令 | 出图 | 模板 | 版式要点 |
|---|---|---|---|
| `fgo登录` → `fgo确认` | 二维码（**PIL/qrcode**，非模板） | — | `core/qr.py`，box=8，border=2 |
| `fgo档案` | 御主档案卡 | `profile_card.html` | 页眉信息块 + 资源格 + 图鉴柱状图（ALL + 7+7 职阶）+ 冠位助战（7 席一行）+ 通关 TOP5 |
| `fgo抽卡记录` / `fgo全部抽卡记录` | 召唤记录卡 | `account_card.html` | 总记录（评级/出货率/平均） + 年度五星网格 + 卡池明细 |
| `fgo周常` | 周常卡 | `daily_card.html` | 御主 7 chips + 本周步进方块 + 本月 3 格 |
| `fgo我的硬币` | 从者币卡 | `coins_card.html` | 身份条（96px 头像/27px 御主名/18px UID）+ 统计条 + 排行条（头像/进度条/现存/累计）或单从者大图；结束 `.orn` |
| `fgo我的图鉴` | 图鉴卡 | `collection_card.html` | 身份条（96px 头像/27px 御主名/18px UID）→ `144/192 · 收集率` → `.rule` 金线 → 五星/四星头像墙；右上角数据时间；结束 `.orn` |
| `fgo我的羁绊` | 羁绊一览卡 | `bond_list_card.html` | 按羁绊等级分行；顶部 96px 身份条 + chips；说明行在身份条下；头像按人数 100/86/74/64px 自适应，≥200 只展示前 200 并提示省略；右上只留数据时间；结束 `.orn` |
| `fgo我的从者` / `fgo我的百级从者` | 从者等级卡 | `servant_levels_card.html` | 复用羁绊卡头像墙：120 / 101–119 / 100 分节；顶部身份条（96px 头像/27px 御主名/18px UID，暂不显示中意从者），chips 同行右对齐；身份条下留 26px 空白再放说明行；头像左上职阶图标、右上等级徽章；右上角只留数据时间；结束 `.orn` 金线+菱形后接页脚 |
| `fgo时间轴` | 抽卡时间轴卡 | `timeline_card.html` | 月度柱状图 + 数据分析；右上角数据时间 |
| `fgo年终总结` | 年度总结卡 | `summary_card.html` | 月度柱状图 + 五星墙；右上角数据时间/历史存档 |
| `fgo旅程记录` | 旅程记录卡 | `journey_card.html` | 主视觉：昵称/圣晶石/中意从者；四数据条 → 起点→现在时间轴 → 冠位 9 席一排竖卡；不用独立圆角盒子 |

规则：
- 3 个个人数据模块（个人数据 / 抽卡记录 / 数据汇总）的出图，右上角固定
  「生成日期 + 数据截至 YYYY-MM-DD HH:MM」，让用户知道数字是哪次的；超过 24 小时变琥珀色。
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

### C. 设置（一张窄卡）

| 指令 | 出图 | 说明 |
|---|---|---|
| `fgo设置` | **设置小卡（760 宽）** | 当前五项值 + 六条指令；改完当场生效 |
| `fgo设置出图/语言/画质/技能/公告` | 纯文字确认 | 单项改动只需要一句回执 |
| `fgo拉黑 / 解黑 / 黑名单` | 纯文字 | 管理员专用 |

**唯一不按 1080 出图的卡**：设置项少、纯文字，拉满 1080 会显得空，所以固定
`width=760, bleed=24, margin=8`（渲染参数也进缓存 key，改宽度不会命中旧图）。

### D. 互动

| 指令 | 出图 | 说明 |
|---|---|---|
| `fgo今日老婆` | 从者卡（复用 A 的 `base_card.html`） | 按「账号 + 日期」定种子，同一天固定 |
| `fgo每日一抽` | 纯文字 | 出货记进图鉴 |
| `fgo我的图鉴` | 纯文字 | 星级分布 + 最近几抽 |

### E. 阵容（HTML 版）

| 项 | 值 |
|---|---|
| 模块 | `core/teams_ui.py` + `templates/teams_card2.html`（**pytakumi，与其它卡统一**）|
| 尺寸 | 设计稿 **1080 宽**，dpr=2 → 实际 2160 宽 |
| 版式 | 每队一个带边框面板；每个从者一竖列（职阶图标 / 宝具数 / 星级 / 名字 / 等级技能追加 / 礼装小图）；面板高度按礼装数自适应 |
| 素材 | 点赞图标 `thumb_up.png`（Bootstrap Icons，MIT）；职阶/冠位图标由 Atlas 远程图注入 |
| 大图保护 | 6 队以上 `hd` 自动改 `std`（同分辨率 WebP，防 base64 截断）|
| 缓存 | key = 渲染 HTML + 画质 的 sha1 |
| 历史 | PIL 版（`core/teams_card.py`）与专用素材已于 2026-12-07 删除，仅 HTML 版 |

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

1. **模板**：`templates/xxx_card.html`，照抄 `coins_card.html` 的 `:root` 变量与 `.card/.inner/.head/.foot` 结构
2. **模块**：`core/xxx_card.py`
   - `xxx_html(model)`：只做字符串替换，末尾**必须检查未填充占位符**（`left = [m for m in html.split("{{") …]`）
   - `get_xxx_png(model, quality)`：缓存 key = `sha1(html + quality)` → `store.file("cards")/xxx_<key>.img`
   - 远程图走 `card/fetch.py::remote_images`，冷启动先并发预取
3. **指令**：`__init__.py` 里 `image_on(ev)` 判断 → 渲染失败/超时**一定降级文字**
4. **帮助卡**：`core/help_card.py` 对应区块加一行（`on=True/False`）
5. **文档**：README 指令表 + `docs/TODO.md`

---

## 附：降级策略

| 场景 | 行为 |
|---|---|
| `fgo设置出图 关` | 全部发文字 |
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

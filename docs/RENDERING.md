---
type: infra
title: 渲染 / 素材 / 缓存
status: stable
updated: 2026-12-28
code: [core/render.py, core/card_theme.py, card/build.py, card/fetch.py, card/cardkit/, templates/, templates/_theme.css, tools/make_theme_assets.py, assets/theme/, core/hot_assets.py, core/prewarm.py, core/store.py]
tests: [tests/test_templates.py, tests/test_fonts.py, tests/test_card_np_size.py, tests/test_card_theme.py, tests/test_footer_sources.py, tests/test_rank_assets.py, tests/test_class_icons.py, tests/test_ce_card.py, tests/test_servant_card.py, tests/test_hot_assets.py]
depends: []
---

# 渲染 / 素材 / 缓存（基础能力）

> **这不是业务模块**：所有卡片模块（从者/礼装/御主衣服/活动/卡池/档案…）共用这一层。
> 模块索引只列业务模块；本文件属于基础设施文档，改模板/缓存/素材前必读。

## 0. 30 秒摘要

- 是什么：模型 dict → HTML/CSS → pytakumi/Skia → PNG/WebP；素材下载、字体、卡片缓存、热点预热。
- 给谁用：所有出图指令。
- 关键文件：`core/render.py`、`card/build.py`、`card/fetch.py`、`card/cardkit/`、`templates/`、
  `core/hot_assets.py`、`core/prewarm.py`。
- **不要做**：在模板里写数据；改模板后不清缓存；用 pytakumi 不支持的 CSS。

## 1. 需求背景与目标

- 问题：服务器不能跑浏览器，卡片又要高信息密度、稳定出图。
- 目标：进程内渲染、并发受限、失败降级文字、缓存命中快。
- 非目标：像素级还原网页；支持所有 CSS。

## 2. 前置知识

- 引擎：pytakumi（HTML → Skia）。**禁写** `::before/::after`、`blur`、`backdrop-filter`、`clip-path`。
- 字体：随包开源子集（`assets/fonts/`）+ 用户自备（`fonts_local/`，gitignore）；中文必须显式注入。
- 画质：`hd`（PNG, dpr2）、`std`（WebP, dpr2）、`lite`（WebP, dpr1.5）。
- 缓存：`<data>/FGOUID/cards/*.img`；key = HTML 哈希 + 画质 + 模板指纹。
- 素材：立绘/灵衣/头像/图标优先 **日服原版**（`static.atlasacademy.io/JP`），
  下载失败回退国服（`/CN/`）；国服和谐不影响原版立绘。
- 术语见 [`GLOSSARY.md`](GLOSSARY.md)。

## 3. 输入

| 输入 | 来源 | 说明 |
|---|---|---|
| 模型 dict | 各 `core/*_card.py` | 模板占位符的值 |
| 模板 | `templates/*.html`、`card/templates/` | 只放样式 |
| 素材 | 随包 `assets/`、`card/assets/`、CDN | 立绘/图标/横幅 |
| 画质 | 设置 | hd/std/lite |

## 4. 输出

| 输出 | 位置 | 说明 |
|---|---|---|
| 卡片图 | `data/FGOUID/cards/` | 按卡种前缀命名（如 `set_`、`ce_`）|
| 图片 bytes | 消息 | PNG/WebP |
| 素材缓存 | `data/FGOUID/art_v2/` | LRU（默认 1200MB）；JP 优先，CN 兜底 |

## 5. 核心规则

1. **模板只放样式**，数据由 Python 替换 `{{KEY}}`；渲染前检查未填充占位符并抛错。
2. **缓存 key 必须包含** HTML、画质、模板指纹；改模板/样式后缓存自动失效，仍建议清 `cards/*.img`。
3. **失败降级**：渲染不可用/超时 → 返回文字，不报错刷屏。
4. **大图保护**：头像 >40 张、队伍 ≥6、图鉴 ≥100 项等自动 WebP，避免 base64 截断。
5. **素材命名约定**：`art_<id>.png`、`face_<id>.png`、`bond_ce_<id>.png`、`skill_*.png`、`ce_<id>.png`。
5.1 **体积保护**：单卡高度 >3600px 或 hd PNG >2MB 时，默认降为 `std` WebP；旅程记录当前约 2679px / 1.35MB，仍在阈值内。
6. **随包素材优先**：`assets/` 命中就不下载；下载走 `card/fetch.py`，有 429/403 退避与并发限制。
7. **立绘原版优先**：从者四张再临 + 全部灵衣随机抽一张；同从者多立绘缓存保留并优先复用已有变体；CE/头像/图标同样 JP 优先、CN 兜底。
8. **立绘缓存按 URL 哈希**：随机立绘文件名 `art_<id>_<hash>.png`（与 `art_url` 相同的那张用 `art_<id>.png`），与热点预热共用 `core/art_names.py`，避免旧图串缓存。热点预热支持五星全部 `art_urls`，默认 4 路并发。
8.1 **冠位竖卡素材**：窄立绘 `JP/NarrowFigure/{id}/{id}@0.png`（148×375，游戏卡片同款；缺失回退 `CharaGraph b@2`），礼装小图标 `JP/EquipFaces/f_{ceId}0.png`；由 `core/account_card.py` 的 `ART_SVT` / `ART_CE` 生成，经 `fetch.remote_images` 注入，命名 `art_<id>.png` / `ceart_<id>.png`。
    **旧快照兼容**：模型里没有 `art` 字段时，`grand_view.art_for()` / `ce_art_for()` 从 `face_<id>.png` /
    `ce_<id>.png` 反推 id 生成 URL，用户不必重新 `fgo刷新`。

## 5.1 卡片基础模板（页眉 / 页脚 / 外框）

所有卡片共用同一套外框/页眉/页脚骨架 CSS（各模板内联复制；早期 `templates/base_card.html` 已无代码引用）。
新建卡片时按 `docs/CARD-STYLE.md` 的骨架与组件表写；跨卡展示样式统一由共享主题层注入（见 §5.2）。

| 部位 | 规则 |
|---|---|
| 外框 | `.card` 金属环 `padding:1.5px` + `border-radius:22px`；`.inner` 20.5px、暗蓝渐变、顶部高光 |
| 装饰 | 必须有 `.top-gloss`、`.sheen`、四角 `.corner tl/tr/bl/br` |
| 分隔/结束 | 页眉与正文之间必须有 `.rule` 金线；正文结束必须有 `.orn`（两侧渐隐金线 + 中央 7px 金色菱形）；页脚前不要省 |
| 页眉 | `.hd` 左右布局，左：eyebrow（15px，`.20em`，`F G O U I D ／ 模块`）+ h1（44px）+ sub（17px）；右：pill 或统计。密集长名卡（Chaldea 三卡）允许紧凑头：眉题 13px、副题 13px（主标题仍统一 44px），装饰/分隔/页脚必须相同 |
| 数据时间 | 仅 3 个个人数据模块；右上角两行：日期 12.5–13px + `数据截至 YYYY-MM-DD HH:MM` 11–12px；超过 24 小时加 `warn`，色 `#E8C877`；页脚不放时间 |
| 页脚 | **居中**：`display:flex; justify-content:center;`，常规字号 13.5px（高密记录/表格类历史 12.5–13px，waifu 粉主题 12/14px）、色 `#8E9CB0`，一行写「数据来源…｜版权所有…」。来源名**严格限定**为：`fgo-wiki`、`Atlas Academy API`、`Mooncell`、`Chaldea`、`游戏登录快照`、`游戏官网`；只能写卡片实际用到的来源，严格保持官方名称与大小写，**不得加括号说明、别名或额外说明**（如「玩家上传」「JP 关卡阶段接口」）；多个来源用 `・` 连接（不要用 `·`），完整规则见 `docs/CARD-STYLE.md` §〇。 |
| 例外 | 设置卡不读取外部数据、**没有数据来源**：页脚只写 `版权所有　TYPE-MOON / FGO PROJECT`，不写 `数据来源`/`FGOUID 设置` 前缀；其余外框、装饰、`.rule`、`.orn`、居中 13.5px 页脚仍相同。 |
| 间距 | 全卡 `body padding:40px`、`bleed=40`；模板内容列距 `--pad-x` 现为 40/44/48 三档（高密/坐标卡 40，档案类 44，常规 48），不强制统一；间距用 8 的倍数（`--sp-1..4`），不要随手 14/26/30 |
| 宽度 | 卡片 1080px，`body` padding 40px |

**页脚禁止**：只有一个左侧块却用 `justify-content:space-between`（会靠左）；
有多块时也先居中容器，再在内部排布。

改模板后必须清 `data/FGOUID/cards/*.img`。

## 5.2 共享主题层（2026-12-18）

跨卡共用的展示规则集中在 `templates/_theme.css`，由 `core/card_theme.py::inject` 在
`core/render.py::render_png` 渲染前插入到 HTML `</head>` 之前（每张卡都会生效，模板本身不改 CSS）。

- **关闭开关**：环境变量 `FGOUID_THEME=0`（或 `off/false/no`）→ `inject` 原样返回，等价回退到注入前外观；删除/修改 `_theme.css` 后按常规清缓存（`deploy.sh` 会清 `cards/*.img` 与根目录 `*.img`——后者是 ce/help 的独立缓存）。
- **展示字体**：`h1`、`.title`、`.head .name`、`.head .t`、`.hd-l .name`、`.theme-title`、`.htx .tt`、`.sec-h .t`、`.sec .t` 使用 `--theme-display`（`FZXiaoBiaoSong-B05`/`方正小标宋_GBK` → Shippori Mincho → Noto Serif SC 兜底）400 字重 + 轻金微光；正文保持无衬线。裸 `.name` 主标题（bond/ce/waifu/从者卡/资料卡）在模板或生成器上加了 `theme-title` 类；新增卡若主标题不是 h1/.title/.head .name，请同样加 `theme-title`。
- **背景底纹**：`.inner` 叠加 `assets/theme/stars.png`（760px 平铺，低透明星点）+ 顶部金/蓝氛围光 + 原有底色渐变（兼容未定义 CSS 变量的卡用后备色）；底纹由 `tools/make_theme_assets.py` 固定种子生成（512×512、透明 PNG、~20KB）。
- **面板 token**：`:root` 定义 `--theme-panel-1/2/3`、`--theme-line*` 供后续模板对齐；本轮先落地分区金条统一金属渐变+微光、`.cmds .row/.ef/.lore` 顶部金发丝线（只改 border-top-color，不动布局）；其余模板面板保持原样，待后续逐卡对齐。
- **易读**：不影响字号规则；皮肤纹理在面板下方，正文区仍有不透明面板承托。
- **验证**：`tests/test_card_theme.py`（注入位置/幂等/开关/相对路径/素材/全部主标题形式）；2026-12-18 已完成 6 张代表卡 + 15 张其余模板抽查（含 `gacha_rank` 群聊模拟）；完整历程见 [`CARD-OPTIMIZATION.md`](CARD-OPTIMIZATION.md)。

## 6. 实现方案

| 层 | 文件 | 说明 |
|---|---|---|
| 渲染入口 | `core/render.py::render_png/available/profile` | dpr/格式/并发/字体 |
| 从者卡 | `card/build.py::build_html` | 模板填充、NP 字号、特性 |
| 素材 | `card/fetch.py::extra_images/ensure` | 按名字找 URL、下载、缓存 |
| 工具包 | `card/cardkit/` | 渲染/字体/文本宽度 |
| 模板 | `templates/*.html` | 每卡一份 |
| 预热 | `core/hot_assets.py`、`core/prewarm.py` | 热点素材清单/下载 |
| 诊断 | `core/diag.py::asset_stats` | 素材数量/体积 |

### 6.1 各卡种要点

| 卡种 | 模板 | 模型/代码 | 关键规则 |
|---|---|---|---|
| 公告推送卡 | `templates/news_card.html` | `core/news_card.py` | 暗金公共骨架（外框/四角/top-gloss/sheen/`.rule`/`.orn`/居中页脚）；标题 44px→34px 自适应暖白；开场说明按句分段（15px 弱色，保留在时间前）；维护时间主信息（36px 亮金）；维护内容 17px 单列可换行不截断；维护补偿与时间同款低调面板；`&times;` 等 HTML 实体还原；页脚来源 `游戏官网` |
| 从者素材需求 / 规划卡 | `templates/servant_material_card.html` | `core/servant_material.py`、`core/servant_material_card.py` | 公共版从者信息区 128px 头像 + 顶部职阶图标（替代职阶文字）；个人版御主信息放右侧同排（68px 头像/名称/UID/区服/标签），从者名按剩余宽度缩字号；正文两列阶段网格（间距 16px），阶段 QP 独立右侧固定槽，素材最多 4 种且单行，图标固定 30px（公共两行）/42px（个人三行）；总计主题深蓝面板 + 独立槽位；页脚公共 `fgo-wiki・Atlas Academy API` / 个人 `游戏登录快照・fgo-wiki・Atlas Academy API` |
| 从者资料细分卡（含职阶技能）| `templates/servant_detail_card.html` | `core/servant_detail.py`、`core/servant_detail_card.py` | 外框/页脚按公共骨架（不引用 `base_card.html`）；从者信息模块顶行 `FGOUID / 卡片名` + 右上 `No.`，下行 96×96 圆形头像与右侧三行垂直居中，右侧三行：职阶图标+★ → 名称（44→22px 自适应，超宽截断加 …）→ 阵营/特性值单独一行（去重、无标签、左侧 2px 竖线、12.5px/1.8、最多两行，超出省略）；追加技能 detail 按游戏原文保留 Lv.1 数值，显示中文名+日文名，数值格不加等级标题，追加技能不显示套数；职阶技能数量不固定、无等级/有固定效果值（嵌回官方描述句，Mooncell 风格），显示中文名+日文名，过滤隐藏 function、展开子技能 ID，分节标题「共 N 个」；信息模块后 `.rule` 金线 + `.sec-h` 标题，套数紧跟标题；技能 10 列 / 宝具 5 列；结束 `.orn` 金线+菱形；页脚只留数据来源/版权 |
| 特性卡（索引/从者特性）| `templates/trait_card.html` | `core/trait.py`、`core/trait_card.py` | 索引 3 列特性+人数，隐藏 16 项并标注未展示数/别名；从者特性按职阶分节 + 100×100 头像墙（名字覆盖层、`日服`/`部`/`补` 角标），参考羁绊加成卡；最多 100 位并在顶部提醒未展示完全，支持职阶筛选（常规七骑/单职阶/ex/ex1/ex2）；>80 位预估直接 `std`；缓存 `trait_index_*` / `trait_members_*` |
| 特攻卡（索引/类别/对象）| `templates/tokou_card.html` | `core/tokou.py`、`core/tokou_card.py` | 索引页四段 + 万物组（类别 + 从者数）；类别卡按职阶分节 + 头像墙（`日服`/`万物`/`多重` 角标），最多 100 位并顶部提示；对象卡身份头（头像/职阶图标/星级/No./多重特攻）+ 来源行 + 精确命中组合节（三重→二重→单重），头像左上角按星级着色职阶图标、左下角日服角标；默认整卡最多 100 位且只省略单重组合，末尾 `… 等 N 位` 虚线格；带类别时全部展示；万物只回文字；>80 位预估直接 `std`；当前不分页、不设 60s 单卡超时；缓存 `tokou_index_*` / `tokou_list_*` / `tokou_target_*` |
| 抽卡期望表 | `templates/gacha_expectation_card.html` | `core/gacha_expectation.py`、`core/gacha_expectation_card.py` | 11 列 CSS grid（目标数量 / 10%~99% / 100% / 期望抽数 / 圣晶石数）；五星 6 行、四星 10 行；无头像/无外部图片；100% 五星为 N×330、四星为 `—`；脚注精简为满配硬币需求、概率列、100% 保底与全十连口径；缓存 `gacha_expectation_*`；页脚 `fgo-wiki` |
| 从者卡 | `card/templates/servant_card_data.html` | `core/card.py`、`card/build.py` | 名字按宽度 44→27px；NP 三套色；羁绊礼装运行时补；多战斗形象属性差异行（仅列变化形态，如「形态差异 第3阶段 秩序·善（人）」）；多套/多形态用全宽 `.setbar` 切换条（左套装/形态摘要，右下一套指令，指令优先人工短别名）；NP 标题只放短标签（`宝具 N`/形态名，共用宝具不标阶段），主标题/英文/编号 nowrap；指令卡 36px；玛修 3 形态；**立绘从再临+灵衣池随机，缓存复用已有立绘变体** |
| 礼装卡 | `templates/ce_card.html` | `core/ce_card.py` | 同 ID 单行；图标 64px；固定等级礼装效果标满破；日文名 `name_jp` |
| 御主衣服 | `templates/mystic_card.html` | `core/mystic_card.py` | 衣服图 + 技能词条逐级数值 |
| 活动/卡池 | `templates/calendar_card.html`、`gacha_card.html` | `core/calendar_card.py`、`core/gacha_card.py` | 官网公告；`fgo活动`=`fgo日历`，旧活动列表卡已删除 |
| 待强化 | `templates/strengthen_card.html` | `core/strengthen_card.py` | 数据来自 `svt_strengthening`；`fgo待强化` / `fgo强化 <从者>` |
| 图鉴/档案/总结等 | 各自模板 | 对应模块 | 见 modules 索引 |
| 阵容 / 关卡配置 / 阵容操作 | `templates/teams_card2.html`、`templates/quest_config_card.html`、`templates/teams_action.html` | `core/teams_ui.py`、`core/quest_config_card.py`、`core/teams_action.py` | 三卡均接入本节公共骨架（外框/内框、top-gloss/sheen、四角、页眉后 `.rule`、结尾 `.orn`、居中 13.5px 页脚）；保留 `--pad-x:40px`（面板坐标 1000 / 关卡 4×242 网格 / 操作 `.lu` 1000），标题 44px、眉题 13px；页脚来源严格按 CARD-STYLE §〇：阵容=`Chaldea`、关卡配置=`fgo-wiki・Atlas Academy API`、操作=`Chaldea・fgo-wiki・Atlas Academy API` |
| 旅程记录 | `templates/journey_card.html` | `core/journey_card.py` | 主视觉合并昵称/圣晶石/中意从者；四数据条 → 时间轴（右侧「现在+章节」内容自适应，连线随章节名伸缩）→ 无框冠位 7 席；数据时间放页眉 |
| 御主档案 | `templates/profile_card.html` | `core/account_card.py` | 冠位助战 7 席一行，与旅程共用 `core/grand_view.py` |

> 卡种规则改动时，同步更新本表与对应模块文档；模板改动后清 `cards/*.img`。

## 7. 配置与开关

| 配置 | 默认 | 影响 |
|---|---|---|
| 画质 | hd | dpr/格式/体积 |
| `FGOUID_FONT_DIR` | 空 | 额外字体目录 |
| 素材 LRU | 1200MB | 缓存淘汰 |
| 渲染并发 | 内置 | 内存峰值 |

## 8. 验证

- 测试：`tests/test_templates.py`（占位符/静态检查）、`tests/test_fonts.py`、`tests/test_card_np_size.py`、
  `tests/test_servant_card.py`、`tests/test_ce_card.py`、`tests/test_hot_assets.py`
- 手工：`fgo从者 摩根`、`fgo礼装 万华镜`、`fgo帮助`；改模板后清缓存再出图。

## 9. 已知限制与坑

- pytakumi 不支持部分 CSS（伪元素/模糊/clip-path），用了会静默失效或报错。
- 改模板后不清 `data/FGOUID/cards/*.img` 可能拿到旧图；缓存 key 虽含 HTML，但素材/字体变化不在 key 里。
- 图片尺寸写死会拉伸非方图；用 `object-fit`/等比容器（礼装图标曾踩过）。
- base64 有大小上限：大图必须 WebP，否则 QQ 适配器截断。
- 字体缺字会显示豆腐块；新增字形要跑 `tools/subset_fonts.py`。

## 10. 变更记录

| 日期 | 变更 | 提交 |
|---|---|---|
| 2026-12-28 | 公告推送卡精简：开场说明按句分段（不挪到文末）、标题自适应、去重复标签/计数、正文 17px、时间与补偿统一面板、收紧留白 | 本次 |
| 2026-12-28 | 公告推送卡重做为暗金公共骨架（适配共享主题层的 `.inner` 底纹）：维护时间/维护内容/维护补偿层级，正文可换行、HTML 实体还原、居中页脚 | 本次 |
| 2026-12-27 | 素材局部性预取：T0 头像+统一缓存名道具图标、T1 技能+五星单张主立绘、T2 其余立绘按需；查询优先已缓存立绘并在发卡后后台补同从者一张其它立绘；默认预热 T0+T1 并自动补齐；道具图标统一 `item_<sha1[:12]>.png` | 本次 |
| 2026-12-18 | 新增共享主题层 `core/card_theme.py` + `templates/_theme.css`（标题展示衬线字体、星点底纹/顶部氛围光、分区金条/面板描边 token；`FGOUID_THEME=0` 可关）；底纹 `assets/theme/stars.png` 由 `tools/make_theme_assets.py` 生成；模板主标题加 `theme-title` 标记；特性头像墙名字 11→12px/图例 10.5px | 本次 |
| 2026-12-08 | 礼装图标 64px/object-fit；从者卡名字缩字号/指令卡 36px | de51ac8 / e68d24b |
| 2026-12-09 | 立绘/头像/图标改日服原版优先；从者立绘随机（含灵衣）；缓存 `art_v2` | 本次 |
| 2026-12-09 | 日历/卡池/设置卡统一基础模板（金属框/四角/页眉字号/页脚居中）| a5c91ee / dd973f1 / 4e7046f / b87f468 |
| 2026-12-09 | 旅程记录卡按基础模板重排（52px 页眉 / 22px 分节 / 居中页脚 / 5 列冠位）| c80076b |
| 2026-12-09 | 昵称颜色解析；冠位助战统一 7 席一行（档案/旅程共用）| 017c60e |
| 2026-12-09 | 旅程记录重排为「主视觉 + 数据条 + 时间轴 + 无框冠位」；冠位用 Atlas 冠位职阶图标、礼装 32px | ca3ef86 |
| 2026-12-09 | 冠位等级移入头像底部金色居中，昵称居中 | 638eee3 |
| 2026-12-09 | 去掉等级上方横线；礼装 36px，头像/昵称/礼装三行同宽 116px | ba69345 |
| 2026-12-09 | 头像/昵称/礼装三行同轴左对齐（昵称/礼装顶格）| cabf4d5 |
| 2026-12-08 | 建立模块文档（P1）| 本次 |
| 2026-12-18 | 阵容/关卡配置/操作三张 Chaldea 卡接入公共基础模板（外框/四角/top-gloss/sheen/.rule/.orn/居中页脚）；保留 40px 内容边距与固定坐标 | 本次 |
| 2026-12-18 | 页脚数据来源硬规则写入通用模板说明与 `base_card.html` 注释/`templates/README.md`；三张 Chaldea 卡来源改为严格官方名（关卡配置 `fgo-wiki・Atlas Academy API`，操作 `Chaldea・fgo-wiki・Atlas Academy API`） | 本次 |
| 2026-12-18 | 设置卡按通用模板补齐 `.rule`/`.orn`/居中 `.foot .l1` 骨架；因无数据来源，页脚只显示 `版权所有　TYPE-MOON / FGO PROJECT` | 本次 |
| 2026-12-18 | 热点素材补齐五星全部立绘（随机立绘与预热共用 `core/art_names.py` 命名），`fgo下载资源` 后台并发 3→4 路，缓存上限默认 1200MB；文档同步 T0-T4 口径/体积/预算 | 本次 |

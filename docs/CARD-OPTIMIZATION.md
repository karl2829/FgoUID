# 卡片视觉优化历程与后续指南

> 最后更新：2026-12-26　｜　范围：所有 1080 宽暗蓝金出图卡片（HTML/CSS → pytakumi/Skia）
> 配套规范：[`CARD-STYLE.md`](CARD-STYLE.md)（视觉/组件/主题层）、[`RENDERING.md`](RENDERING.md)（渲染/缓存/主题注入）
> 视觉评分与费用证据（开发工作区，未入库）：`preview/score_round1/review.md`、`preview/theme_round_report.md`、`preview/opus55_review.md`

## 0. 一句话现状

- 2026-12-18 完成一轮「上线前视觉审计 → 分批修复 → AI 咨询 → 共享主题层 → 全卡 rollout」。
- 当前主观评分 **约 7.6 / 10**（Opus 对 6 张代表卡复评 7.60；我的全卡预估 7.5–7.7）；上线合格、质感在线，未到逐卡精修精品级。
- 共享主题层已**全卡生效**（`render_png` 注入，不需逐卡改模板）；`FGOUID_THEME=0` 可整体回退。
- 剩余问题均为**可选/低优先**：密集中小字可读性、记录类长图与空状态、面板 token 未逐卡对齐、头像墙长名策略（用户已搁置）。

## 1. 范围与已拍板原则

来自用户决定，后续改动必须继续遵守：

| 项 | 决定 |
|---|---|
| 主标题/内边距 | 全卡主标题 **44px**、`body padding: 40px`、`bleed: 40`（可见外边距 = margin，左右对称） |
| 从者卡指令卡 | **保留英文官方卡面** `card_Q/A/B`（中文 `cmd_*` 仅通用素材备选，不替换） |
| 图鉴卡 | **保留「已获得/未获得」文字**；未改 8 列（维持 10 列） |
| 抽卡明细 | **不分页**，默认最近 **30** 个卡池（原 50） |
| 全部记录 | **不分页**；最终 **9 列 × 90px 头像**（横向 22px、行距 6px），名字/数量/获得日期 |
| 空数值效果 | **保留 ∅ 虚线占位**（Mooncell 习惯；曾尝试移除，用户要求回退） |
| 头像墙长名字 | 单行省略；两行显示/短名策略**搁置**（会改高度/准确性） |
| 数据/文案 | 不改数据来源/文案规则、不加新功能；来源以 `tests/test_footer_sources.py` 为准 |
| 修改风格 | 不做逐卡美术重排；高性价比改动用共享主题层；每轮需前后对比+测试+缓存清理 |

## 2. 时间线（2026-12-17 晚 ~ 12-18）

| 阶段 | 提交 | 内容 |
|---|---|---|
| 前置基础（审计前） | 12-17 多个提交（`26882b6` 等） | 通用指令/宝具/暴击卡三层素材 + `tools/make_card_assets.py`；星级图统一 17px；职阶图标重建；冠位 9 席一行 + `shielder→EX1` 修正（测试见 `tests/test_grand_tolerance.py`） |
| 基线审计 | — | 用固定测试账号（QQ 1000000000 / UID 100000000001）出 39 张卡基线，整理 42 命令清单/问题项；发现 P0/P1 视觉问题（详见 §3） |
| 第一批修复 | `cf92371` | 特殊职阶/特性名中文化（`core/class_names.py`）；未核实 `id:10062` 不进特攻索引（90→89）；周常 UID 14px；老婆卡页脚版权；明细默认 30；立绘/对象卡星 17px；页脚来源/文档对齐 |
| 第二批规范 | `08b62a4` | 全卡标题 44px / 内边距 40 / bleed 40；资料卡名字 44→22；立绘卡底部压暗；从者等级 chips 精简；特攻对象/羁绊户口/别名/硬币文案与字号修正；CARD-STYLE/RENDERING 同步 |
| ∅ 移除试验 | `993fc70` | 主从者卡与资料卡无数值效果不再画 ∅（后按用户反馈回退） |
| 回退 + 第三批 | `54e143d` | **恢复 ∅ 占位**；礼装卡效果区移入右侧信息列（2193→1708px）；抽卡记录单池收紧+统计同行；全部记录改 8 列带名字/日期（后改 9 列）；日期统一 `YYYY-MM-DD`；帮助 hero 统计深底金边/标签 14/数字 36、指令语法 13px、网格行项均分；阵容字距；页脚来源校验测试 `tests/test_footer_sources.py` |
| 组件规范表 | `47b50af` | `CARD-STYLE.md` 新增 §2.6 组件规范（标题/页眉/日期/section head/chip/数值格/进度条/头像墙/页脚） |
| 全部记录调整 | `e3f5044` | 8 列→**9 列**（头像 90px；横向 22px、行距 6px；图高 7087→6395px），按用户反馈执行 |
| 第一轮 AI 咨询 | `30795e3` | Opus 5.5 8 卡挑刺后按筛选实现：抽卡记录单池布局；帮助门面/语法/网格；明细行高 min-height 82px 与统计条；全卡页脚 `#8E9CB0` 提亮、小字提亮；立绘叠加来源 11px |
| NP 误报撤销 | `1d005a9` | Opus 报「宝具名首字裁切」：用服务器同款方正小标宋字形比对，确认是 `skewX(-7deg)` 斜切视觉而非裁切；撤销试探性 padding |
| 共享主题层 | `9d60ba7` | 新增 `templates/_theme.css` + `core/card_theme.py`；`render_png` 注入；展示衬线标题、星点底纹/顶部氛围光、分区金条/面板 token；`FGOUID_THEME=0` 开关；特性墙名字 12px/图例提亮；`tests/test_card_theme.py` |
| 缓存修复 | `aaffde1` | `deploy.sh` 清缓存补根目录 `*.img`（ce/help 独立缓存），否则主题/模板改动对这两类卡不生效 |
| 全卡收尾 | `c0ce112` | 补 `gacha_rank` 主标题 `.htx .tt` 展示字体；全卡主标题形式覆盖测试；6 代表卡+15 张其余模板抽查后冻结上线 |

## 3. 基线审计发现 → 最终处理

**已修**
- P0：周常 UID 溢出；特殊职阶中英混排（Alterego/MoonCancer/Pretender/Beast/冠位Caster 等）；未核实 `id:10062`；今日老婆页脚缺版权；明细默认 50 过长；礼装卡右栏大段空白；空 ∅ 占位（试验移除后按用户要求恢复）。
- P1：标题 26–60px 混用；内边距 32/34/36/40 与 bleed 不对称裁切；星级 12/15/17px 混用；从者等级 chips 重复；特攻对象页眉重复 No./副标题；羁绊户口标签语义（「户口 · N 位」→ 户口 / N 位从者）；别名职阶「伪」未汉化；从者币标题星图太小；抽卡记录单卡居中+统计重复；全部记录 12 列无名字；帮助指令语法过暗；明细行高跳动；全卡页脚/弱文字过暗。
- 明确**不做/搁置**：图鉴 8 列、指令卡中文化、头像墙两行/短名（用户）、逐卡美术重排、面板全面重写、分页。
- **判定非问题**：活动/卡池日历的「日期标/紫蓝条」是时间轴（条宽=剩余天数），不是缺图占位；抽卡排行在私聊不可用（需群聊）；宝具名首字「裁切」是斜切字体视觉。

## 4. AI 咨询记录（成本控制）

| 轮次 | 输入 | 模型 | 费用 | 产出 |
|---|---|---|---|---|
| 1）上线前挑刺 | 8 张代表卡 | `anthropic/claude-opus-5.5`（OpenRouter） | $0.0673（首答截断）+ $0.0718（精简重发） | 6 条 P0–P2 建议；筛选后落地 `30795e3`；拒绝 20px 字号等过量项 |
| 2）样式外观打分 | 6 张代表卡（560px 宽） | 同上 | $0.0654 | 总均分 7.3（7 张维度 × 6 维）；提出共享主题层 4 项 |
| 3）主题层后复评 | 同 6 张 | 同上 | $0.0491 | 总均分 7.60（+0.30）；再提小字 22px/名字两行（不采纳） |
| **合计** | | | **$0.2536** | 余额约 $3.40（初始 $3.65） |

- 成本控制方法：只挑代表卡；统一压到 560–600px 宽 JPEG；单次调用、限 `max_tokens`、要求紧凑输出；拒绝自动多轮追问；先本地自评再决定是否调用。
- 用户原则：**「我的都做是我建议的都做，不能完全按 Claude 的建议」**——AI 建议必须按项目约束/成本/可读性过滤。

## 5. 共享主题层（当前架构）

- **文件**：`templates/_theme.css`（规则）、`core/card_theme.py`（注入器）、`assets/theme/stars.png`（星点底纹，`tools/make_theme_assets.py` 固定种子生成，512×512 透明 PNG ~20KB）。
- **注入**：`core/render.py::render_png` 渲染前调用 `card_theme.inject(html, Path(base))`，把 `<style data-theme="fgouid">` 插到 `</head>` 前；**不改各模板 CSS**。
- **开关**：环境变量 `FGOUID_THEME=0`（`off/false/no`）→ 原样返回；移除/改 `_theme.css` 后必须清缓存。
- **展示字体**：`h1 / .title / .head .name / .head .t / .hd-l .name / .theme-title / .htx .tt / .sec-h .t / .sec .t` → `FZXiaoBiaoSong-B05` / `方正小标宋_GBK`（缺省回退 Shippori/Noto Serif），400 字重 + 轻金微光；正文保持无衬线。
- **裸 `.name` 主标题**（bond/ce/waifu/从者卡/资料卡）加 `.theme-title` 标记；新增卡若主标题不在上述选择器内需加该类。
- **背景**：`.inner` 叠加星点底纹（760px 平铺）+ 顶部金/蓝径向光 + 原底色渐变（兼容各模板 `--bg-top/base/bottom`）；只有暗色 `.inner` 卡生效（老婆粉卡不套）。
- **面板 token**：`:root` 定义 `--theme-panel-1/2/3`、`--theme-line/hi`；本轮落地分区金条统一金属渐变+微光、`.cmds .row/.ef/.lore` 顶部金发丝线（只改 `border-top-color`）。
- **缓存**：卡片图片缓存 key 是渲染前 HTML 哈希，主题层不参与；`tools/deploy.sh` 现清 `cards/*.img` **与根目录 `*.img`**（`ce_*.img`/`help_*.img`）；手动清缓存同样要两者都清。
- **测试**：`tests/test_card_theme.py`（注入位置/幂等/关闭开关/相对路径/底纹素材/全卡主标题形式覆盖）；`tests/test_footer_sources.py`（写死来源+模块常量+旅程顺序+设置卡版权）。

## 6. 评分与结论

Opus 6 张代表卡（帮助/从者/个人档案/抽卡记录/礼装/从者特性）：

| 卡 | 主题层前 | 主题层后 | 变化 |
|---|---:|---:|---:|
| 帮助卡 | 7.9 | 7.83 | -0.07（波动） |
| 从者卡 | 7.8 | 7.92 | +0.12 |
| 个人档案 | 7.4 | 7.58 | +0.18 |
| 抽卡记录 | 7.0 | 7.25 | +0.25 |
| 礼装卡 | 7.2 | 7.58 | +0.38 |
| 从者特性 | 6.9 | 7.42 | +0.52 |
| **总均分** | **7.3** | **7.60** | **+0.30** |

我的自评约 **7.6/10**（质感/高级感 7.8、游戏感 7.6、易读 7.3、层级 7.4、一致性 8.2、信息效率 7.5）；注意 Opus 只问了 6 张，全卡未逐张打分，7.5–7.7 为预估。主题层优于「逐卡小修」，但提升不是质变；主要受限于静态竖长图、HTML→Skia（无动效/模糊）。

## 7. 已验收的卡片范围（主题层后）

- 试点 6 张：帮助、从者、个人档案、抽卡记录、礼装、从者特性。
- 风险/长标题 5 张：共享阵容（长日文标题）、关卡配置、活动日历、抽卡明细、今日老婆（粉主题）。
- 收尾 10 张：抽卡排行（群聊模拟，验证 `.htx .tt`）、从者立绘、从者技能（资料卡模板）、特攻索引、御主衣服、周常、图鉴、羁绊户口、抽卡时间轴、全部抽卡记录。
- 共 21 个模板代表；其余模板（如 tokou_list/target、servant_np/append/classskill 变体、trait_index、event_list、alias、strengthen(_detail)、bond_bonus/ce、coins、bond_list、my_servants、journey、summary、settings、year_record 等）未逐张后再出图，但共享层是全局注入且主标题形式有测试兜底；后续按需抽查即可。

## 8. 如果后续还想做（按优先级）

1. **小字可读性（P1，收益中）**：不采用「所有小字≥22px」；只把密集卡的弱标签/图例/表单元提到 ≥11–12px 并提亮。重点：特性/特攻头像墙、抽卡记录/明细、个人档案数据格。改完需检查宽度/换行/图高。
2. **数据卡空状态与密度（P1/P2）**：抽卡记录单行/空状态、抽卡明细行高与长池名（当前统一 min-height 82px 导致 6070px 高）、全部记录长度（6395px，9 列已折中）；不引入分页（用户明确不分页）。
3. **面板 token 逐卡对齐（P2）**：把 `--theme-panel-*` 落到各模板的 L1/L2/L3 面板（目前只有 CE `.ef/.lore` 与帮助 `.cmds .row` 的顶部金线）；需逐模板改 CSS 并复查对比度，收益约 +0.2~0.4 质感/一致性。
4. **共享装饰组件（P2）**：用真实 PNG/SVG 元素（不能用伪元素）做 section head 的菱形+渐隐线、标题徽记；对 pytakumi 支持有限，先小范围试点。
5. **头像墙长名策略（需用户重新授权）**：两行显示或短名映射会提高识别度但改高度/维护表；当前已搁置，不能自行恢复。
6. **P2 可选项（未做）**：礼装右栏纵向拉伸对齐（不建议，会把一行效果卡片拉空）、全部记录 section 标题字距统一（Opus 前提有误，同卡内本一致，不建议）。
7. **AI 复评（可选）**：同样 6 张、560px 宽、单次约 $0.05–0.07；先自评再决定；任何建议都要按 §1 过滤（尤其拒绝 20/22px 字号、两行名字、动效/滤镜类）。

### 不建议做
- 逐卡重新美术设计、加动效/模糊/伪元素、改数据口径或来源、砍掉注明的信息结构、为视觉改分页策略。
- 继续围绕同一 6 张反复微调刷分；边际收益 <0.2 且易反复。

## 9. 新增/修改卡片检查清单

1. 读 [`CARD-STYLE.md`](CARD-STYLE.md) §2（标题 44 / 内边距 40 / 组件规范 / 主题层）与 [`RENDERING.md`](RENDERING.md) §5.2。
2. 模板：`body padding:40px`、`bleed=40`、页脚来源/版权符合 `tests/test_footer_sources.py`；主标题如不是 `h1/.title/.head .name/.head .t/.hd-l .name/.htx .tt/.sec-h .t/.sec .t`，给元素加 `.theme-title`；保证 `<div class="inner">` 与 `--bg-top/base/bottom` 变量（否则主题底纹不生效/被覆盖成默认暗色）。
3. 字号下限：正文 ≥12px、微标签 ≥11px；页脚 13.5px `#8E9CB0`；不要动数据规则。
4. 测试：`bash tools/test.sh -q`、`~/fgo/.venv/bin/python tools/check_docs.py`（或对应 venv）；渲染改动的卡并前后对比，检查图高/溢出/对比度。
5. 文档：改样式更新 `CARD-STYLE.md`、`RENDERING.md`；改模块行为更新对应 `docs/modules/*.md`（`updated:` + 变更记录）；素材/工具变更更新 `assets/README.md`/`tools/README.md`。
6. 部署：`bash tools/deploy.sh`（会清 `cards/*.img` 与根目录 `*.img`）；只有 `--no-restart` 且纯模板/文档才可跳过重启；若改 Python 需等无登录同步再重启。部署后至少复出受影响卡；改主题/全局模板要复出代表卡。
7. 若要让 Opus 评估：挑 6–8 张代表卡（帮助/从者/档案/记录/礼装/特性必备），压 560px，单次调用，预算上限 $0.4 内；结果必须筛选。

## 10. 关键文件索引

- 规范：`docs/CARD-STYLE.md`（§〇 来源、§2.6 组件、§2.8 主题层、§三 各卡）、`docs/RENDERING.md`（§5.2 共享主题层、缓存/字体）、`templates/README.md`（模板一览/公共骨架/主题层/新增卡检查清单）。
- 主题层：`templates/_theme.css`、`core/card_theme.py`、`core/render.py::render_png`、`assets/theme/stars.png`、`tools/make_theme_assets.py`、`tests/test_card_theme.py`。
- 重要卡片代码：`core/card.py` + `card/build.py` + `card/templates/servant_card_data.html`（从者卡）、`core/servant_detail_card.py`、`core/ce_card.py`、`core/recent_record_card.py`、`core/draw_ledger_card.py`、`core/account_card.py`、`core/help_card.py`、`core/class_names.py`、`core/stars.py`。
- 测试门禁：`tests/test_templates.py`、`tests/test_servant_card.py`、`tests/test_servant_detail.py`、`tests/test_ce_card.py`、`tests/test_recent_record.py`、`tests/test_draw_ledger.py`、`tests/test_traits.py`、`tests/test_tokou.py`、`tests/test_card_theme.py`、`tests/test_footer_sources.py`。
- 部署/缓存：`tools/deploy.sh`、`docs/MAINTENANCE.md` §1.2、`docs/HANDOFF.md` §7/§8。
- 开发工作区证据（未入库）：`preview/audit_before/`、`preview/audit_view/`、`preview/score_round1/`、`preview/theme_round_report.md`。

## 11. 复盘（经验）

- **先拍板约束再动手**：用户决定（英文指令卡/保留 ∅/不分页/不改图鉴文字/名字单行）比 AI 建议优先；写进文档以免反复。
- **AI 审美意见要验证**：宝具名「裁切」实为斜切视觉，凭原字体字号比对才避免错改；「辅助字统一 20/22px」会破坏密集卡；「单条行均分列宽」改成了更合理的行项数均衡。
- **审计图要认清楚**：日历条是时间条不是缺图；抽卡排行私聊返回文字是设计行为；长图卡（全部记录/明细）高度要显式验收。
- **缓存是独立坑**：渲染缓存有 `cards/*.img` 与根目录 `ce_*/help_*.img` 两处，改样式/主题必须都清；缓存 key 是渲染前 HTML 哈希，不包含主题层。
- **共享主题层 > 逐卡改**：一次注入带来全卡统一的标题/底纹/金条，且 `FGOUID_THEME=0` 可回退；但面板 token/小字仍需逐卡取舍，单轮提升约 +0.3 分。
- **成本可控**：三轮 Opus 合计 $0.2536，均为 6–8 张压缩图单次调用；后续复评一次约 $0.05–0.07。

## 12. 追加修复（2026-12-18 晚）：特殊从者展示（U-奥尔加玛丽等）

- **背景**：按 fgo-wiki `rules/servant.md` 多模组从者规则与 `data/special_servants.json`，U-奥尔加玛丽（4000100）是 **2 套技能组 + 共用 1 套宝具**；旧实现把 `战斗形象「第1阶段」、战斗形象「第2阶段」` 长标签塞进 NP 标题，`.np-head` 被挤压成 `宝 具` 两行、`NOBLE PHANTASM` 截断；旧居中 `.sethint`（「第 1 / 2 套　看下一套 fgoＵ－奥尔加玛丽 2」）观感差且重复。
- **修复**：
  - `core/card.py::apply_set` 新增 `_np_label`（NP 标题短标签）：多形态=形态名；多宝具=`宝具 N`；**共用宝具不挂阶段标签**；`_form_label` 改为短阶段标签 `第1/2阶段`/`第3阶段`（资料卡 `_brief` 同步）。
  - `card/build.py` 使用 `_np_label`；`<!--SETHINT-->` 改为全宽 `.setbar`（左套装/形态胶囊 + 当前阶段/形态，右下一套/下一形态 → 命令 chip）；`fgo_name_hint()` 优先人工短别名（`fgo所长 2`），同名仍用「职阶+星级」消歧。
  - `card/templates/servant_card_data.html`：`.setbar` 新增、旧 `.sethint` 删除；`.np-head .t/.stamp/.np-mark` nowrap，`.np-mod` max-width 220px + ellipsis，防止任何形态标签再挤压 NP 标题。
- **验证**：`tests/test_servant_sets.py`（U-奥尔加玛丽/托勒密）、`tests/test_servant_card.py`（setbar/nowrap 保护）；出图验收 `fgo所长`、`fgo所长 2`、`fgo玛修`、`fgo玛修 2`、`fgo托勒密`、`fgo从者 枪 5星 伊丽莎白·巴托里`，普通从者 `fgo从者 奥伯龙` 无回归；前后图见开发工作区 `preview/special_*_compare.png`。
- **文档**：`docs/modules/wiki-data.md` §5.1 规则 14/25 + 变更记录、`docs/CARD-STYLE.md` 从者卡行、`docs/RENDERING.md` 从者卡行。

## 13. 排名/统计 1/2/3 素材统一（2026-12-19）

- **素材**：升级 `assets/rank_1~3.png` 为 192×192 金/银/铜月桂奖章（深色章面 + 金属渐变环 + Noto Serif 数字 1/2/3；1 名加小星冠，2/3 名靠银/铜区分），由 `tools/make_rank_icons.py` 用自有 `assets/emblem.png` + 随包字体生成，不引入外部许可。
- **统一落位**：抽卡群排行（64px，沿用路径）；素材掉落 TOP5（前 3 名 40px，修复旧 r1-r3 同金色）；我的通关 TOP20（前 3 名 32px；原档案通关一览已迁移为独立指令）；从者币排行（前 3 名 36px）；4 名起保留文字/灰底数字，不套徽章。
- **曾评估的开源替代**：Twemoji 🥇🥈🥉（CC-BY 4.0）、OpenMoji（CC BY-SA 4.0）、Lucide（ISC，无数字）、game-icons.net（CC BY 3.0，rank-1~3 为军衔杠非名次）；本地 FGO `AssetStorage_JP.txt` 有 `Image/cut700_medal_01~05`、`cut402_trophy`、`cut821_medal` 但未解包、Atlas 静态站 404，最终按用户选择采用「本地月桂升级」。
- **测试**：`tests/test_rank_assets.py`（192×192、RGBA、三张不同）+ 素材掉落/硬币/档案的 1~3 图检查。

## 14. 职阶图标统一（2026-12-22）

- **问题**：`card/assets`（80px 官方菱形）、根 `assets/cls_*`（176px 混合无底板符号/菱形）、jsDelivr 金色图三套并存；`assets/cls_beast*.png` 是问号且复用作“未定位”；`BeastEresh`（艾蕾）缺映射，`我的从者` 引用不存在的 `cls_beasteresh.png`。
- **方案**：采用 ADR [`0008`](adr/0008-class-icon-unification.md)。根 `assets/cls_<class>{,_silver,_bronze}.png` 统一为官方菱形徽章（176×176，`tools/make_class_icons.py` **映射解包 `DownloadClassIconsAtlas` 的 15 职阶 × 金/银/铜切片**生成；fgo-wiki 转绘特殊职阶图有掉色/镂空，弃用），新增 `assets/cls_unknown.png`（问号占位，待补充解包 unknown 切片）；`core/class_icons.py` 集中处理 `Beast*→beast`、`loreGrandCaster→caster`、`U-OlgaMarie*/UnBeast→unknown` 及存在性兜底；所有卡片调用 `icon_name()`。素材规则：优先解包，缺解包切片列清单提醒维护者补充。
- **清理**：移除 `card/assets` 职阶图标副本、`card/fetch.py` 职阶别名、旧 `cls_1~7`/`cls_13`、`overrides/class_icons.json`；`account_card` 不再下载 jsDelivr 普通职阶图；冠位 Atlas 冠位图标保留为例外。
- **验证**：`tests/test_class_icons.py`（别名/全 DB 职阶×星级文件存在/模板路径/旧副本删除）+ 我的从者 Eresh 回归；测试与文档门禁通过后复出相关卡片。


## 15. 从者素材需求 / 规划卡（2026-12-25 ~ 12-26）

- **数据**：fgo-wiki `data/servant_materials.json`（489 位从者，CN 优先/JP 回退；`skill_count` / `append_skill_count`）；FGOUID `servant_materials` 表 + `item_names`。命名规则：技能/追加按单个技能展示，再临与技能总计=灵基再临 + `skill_count` 个技能。
- **迭代**：
  1. 初版四段卡 + 个人持有逐格绿/红；随后按实机反馈加入 128px 从者头像、两列阶段网格。
  2. 去除头像右下角圆底职阶徽标与职阶文字重复：职阶图标移至顶部信息行替代文字；阶段网格间距 16px；总计从金色棕底改为主题深蓝面板 + 金色顶线/独立槽位。
  3. 取消按素材数量缩放格子（4/5 项图标缩得过小）：QP 独立为阶段右侧固定槽；素材最多 4 种单行，公共版图标 30px（名称+数量两行高），个人版 42px（名称+需求+持有三行高）。
  4. 个人版首屏去掉上方独立御主行，御主信息移入从者信息区右侧（68px 头像/名称/UID/区服/标签 + 金色竖分隔）；从者名按剩余宽度自适应字号。
- **验收**：`fgo从者素材 领主洛格雷斯` / `fgo领主洛格雷斯素材` / `fgo从者素材规划 …` / `fgo领主洛格雷斯素材规划`；覆盖 106500（剑阶 4 项）、900100（裁定者 5 项）、204200（长从者名）及 103000（7 字素材名）。测试：`tests/test_servant_material.py`、`tests/test_servant_material_card.py`、`tests/test_servant_material_plan.py`。
- **文件**：`core/servant_material.py`、`core/servant_material_card.py`、`templates/servant_material_card.html`、`tools/sync_servant_materials.py`；视觉规范见 `CARD-STYLE.md` E·补。

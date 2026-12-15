> **历史方案（2026-12-07 已执行，后续善后在 2026-12-15 收尾）。** 当前规范以
> [`modules/wiki-data.md`](modules/wiki-data.md)、`docs/HANDOFF.md` 和 fgo-wiki 的 `RULES.md`/`SCHEMA.md` 为准；
> 本文保留两轮调研记录。

# fgo-wiki 国服/日服合并 —— 完整调研与可行性方案

> 2026-12-07 第二轮调研（用户决定「一步到位」重构）。
> 结论：**可以一步到位，但用「区服块 + 适配器」的方式做，保证 946 份旧内容可逐字节还原**；
> 不建议同时做「共享段去重/双语内联」，那是第二步的可选优化。

## 1. 现状（实测）

### 1.1 规模

| 项 | 国服 | 日服 | 说明 |
|---|---|---|---|
| 从者 MD | 459 | 487 | 交集 459，**日服独有 28**，国服独有 0 |
| 体积 | 7.3MB | 7.7MB | 平均 332 行 / ~15KB 一份 |
| 卡模型 | 同步时解析 MD | `data/servant_cards_jp.json`（1.7MB） | 压缩后 1.4KB/张 |
| FGOUID DB | 459 行 | 487 行 | `servants`、`servant_cards` 都是双份行 |
| 强化标记 | — | — | `未强化` 284 份、`强化前` 296 份、`强化后` 188 份、`幕间物语/强化关卡` 316 份 |
| 待强化清单 | — | — | `data/strengthenings.json` 49 个从者，已含 `quest_name/opened_at/opened_date` |

### 1.2 两服差异（抽样 40 个共同从者）

| 章节 | 两服完全相同 | 结论 |
|---|---|---|
| 数值 | 100% | 可共享，但不必强求 |
| 材料需求 | 95% | 基本可共享 |
| 持有技能 / 宝具 / 追加技能 | 2% | 主要是**语言不同**，结构偶有差异 |
| 资料 / 语音 / 关联内容 | 0~2% | 语言 + 区服进度不同 |
| 基础信息 / 视觉资源 | 0% | 名称、图源 CDN/相对路径不同 |

整体差异行中位 **26%**（15%~55%）。→ 两服不是「同一份数据换个语言」，**不能简单合并成一份文字**。

### 1.3 现有维护方式

- 两个 MD 都是 `scripts/generate_all_servants.py --region CN/JP` **自动生成**，不是手写；
  只有 `800100`（玛修，多形态）是手工例外。
- 每日同步：`fetch_servants` / `fetch_jp_servants`（ETag 增量）→ `servants_gen` / `servants_jp_gen` →
  `gen_cards_jp`（只导出 JP 卡模型 JSON）→ FGOUID 同步。
- 国服卡模型是 FGOUID `tools/sync_cards.py` 在同步时**现解析 CN MD**；
  日服卡模型是 wiki `scripts/gen_cards_jp.py` 先导出 JSON 再同步——两条通路不一致。

### 1.4 读取 MD 的代码（10 个 wiki 文件 + 3 个 FGOUID 文件）

wiki：`generate.py`、`card-render/build_data.py`、`scripts/generate_all_servants.py`、
`scripts/regen_all_servants.py`、`scripts/gen_cards_jp.py`、`scripts/rebuild_servants_id.py`、
`scripts/update_kb.py`、`scripts/render_skill_final.py`、`scripts/gen_tokou_overview.py`、
`scripts/batch_fetch_servants.py`。

FGOUID：`tools/sync_from_wiki.py`（扫目录建 servants 表）、`tools/sync_cards.py`（CN）、
`tools/sync_cards_jp.py`（JP JSON）、`tests/test_data_contract.py`。

## 2. 目标格式：单文件 + 区服块 + 自动差异表

一个从者一份 `entities/servants/{id}.md`：

```markdown
# 摩根｜モルガン

<!-- region:CN -->
> **ID**: 704000 | **图鉴编号**: 309 | **职阶**: ... berserker | **星级**: ★★★★★ | **No.**: 309

## 基础信息
...原 CN 内容原样...
<!-- /region:CN -->

<!-- region:JP -->
> **ID**: 704000 | **图鉴编号**: 309 | **职阶**: ... berserker | **星级**: ★★★★★ | **No.**: 309

## 基础信息
...原 JP 内容原样...
<!-- /region:JP -->

## 区域差异（自动生成，勿手改）
| 项目 | 国服 | 日服 |
|---|---|---|
| 名称 | 摩根 | モルガン |
| 实装 | ✅ | ✅ |
| 技能强化 | — | 湖之加护（强化关卡，2026-08-09 开放）|
| 宝具强化 | — | — |
| 数值/材料 | 一致 | 一致 |
```

### 2.1 关键点：区服块是「旧文件去掉标题行」原样搬运

- CN 块 = 原 `entities/servants/CN/{id}.md` 去掉第一行 `# 摩根` 后的全部内容；
- JP 块 = 原 `entities/servants/JP/{id}.md` 去掉第一行 `# モルガン` 后的全部内容；
- 读取适配器 `region_text(sid, region)`：
  - 找 `<!-- region:XX -->` 块；
  - 在块前补 `# {该区服标题}`；
  - 输出**与旧文件逐字节一致**的文本（仅标题行按区服选择）。
- 因此 `parse_servant`、`generate.py`、`rebuild_servants_id` 等**现有解析逻辑完全不用改**，
  只需要把「读文件」换成「调适配器」。

### 2.2 为什么不做共享段去重

- 数值/材料虽 95%+ 相同，但只占约 39% 行数；去重最多省 ~20% 体积，
  却要引入「共享段 + 区服覆盖」的合并语义，解析器和生成器复杂度显著上升。
- 先做区服块（内容零改动、可逐字节校验），等稳定后再单独评估去重。

### 2.3 差异表内容（自动生成）

数据来源：CN/JP raw + `data/strengthenings.json` + `data/quests.json`：
- 名称/卡池/实装状态；
- 技能强化、宝具强化（含强化关卡名与开放日期）；
- 数值/材料是否有差异；
- 国服未实装（JP-only）从者直接在第一行标注。

差异表只是「索引/说明」，**不是数据源**；卡模型仍从区服块解析。

### 2.4 特殊文件

| 文件 | 处理 |
|---|---|
| `800100`（玛修，多形态） | 两个区服块原样搬运；生成器继续跳过，保持手工维护 |
| 28 个 JP-only | 只有 JP 块；CN 适配器返回 `None`，FGOUID 回退 JP |
| `entities/servants/index.md` | 改为「国服 / 日服」两张表，仍按区服列出 |

## 3. 影响面矩阵

| 位置 | 改什么 | 风险 |
|---|---|---|
| `entities/servants/` | 946 文件 → 487 单文件（区块） | 低（内容原样） |
| `generate.py` | 基本不动；新增「生成区服块」入口 | 低 |
| `scripts/generate_all_servants.py` | 输出改为合并文件；`--region` 生成单块后合并 | 中 |
| `scripts/regen_all_servants.py` | 扫合并目录 | 低 |
| `scripts/gen_cards_jp.py` | 改 `gen_cards.py`，输出 `data/servant_cards.json`（含 CN/JP） | 中 |
| `scripts/rebuild_servants_id.py` | 扫合并目录；CN/JP 名称都进映射 | 中 |
| `scripts/update_kb.py` | 手工 JP 写入改合并格式（或标记停用） | 低 |
| `scripts/render_skill_final.py` | 读 CN 块 | 低 |
| `scripts/gen_tokou_overview.py` | 读 CN/JP 块 | 低 |
| `scripts/batch_fetch_servants.py` | 目录遍历适配 | 低 |
| `card-render/build_data.py` | `parse_servant/parse_forms/parse_bond` 改调适配器 | 低（接口不变） |
| FGOUID `tools/sync_from_wiki.py` | 扫合并目录，按区服块建 servants/aliases | 中 |
| FGOUID `tools/sync_cards.py` | CN 卡走适配器 | 低 |
| FGOUID `tools/sync_cards_jp.py` | 改读一份 `servant_cards.json` 的 `regions` | 中 |
| FGOUID `tools/sync_all.py` | 步骤合并/重命名 | 低 |
| FGOUID `tests/test_data_contract.py` | 路径/条数/契约断言 | 低 |
| 文档 `SCHEMA.md`/`RULES.md`/`rules/servant.md`/`README.md` | 更新「双份存储」规则 | 低 |
| 礼装/活动/卡池 | **不动**（仍分服） | 无 |

## 4. 分阶段执行计划（一个分支内完成，三个验证闸门）

### Gate 0：冻结与基线
- `git tag pre-region-merge`，保存 946 份 MD 的 SHA256 清单；
- 保存 459 CN + 487 JP 的 `parse_servant` 模型 JSON（作为验收基线）。

### Gate 1：生成器 + 适配器（不改目录）
- 新增 `scripts/merge_servant_md.py`：读旧目录 → 生成合并文件到 `entities/servants_merged/`；
- 新增 `card-render/region_md.py`（适配器，双布局可用）；
- 新增 `scripts/verify_region_merge.py`：逐字节校验 `region_text` 与旧文件、模型 deep-equal。
- **验收**：946/946 逐字节一致；模型 100% 一致。

### Gate 2：消费方切换（双读模式）
- 10 个 wiki 脚本 + `card-render` + FGOUID 3 个 sync 全部改调适配器；
- 用环境变量 `WIKI_LAYOUT=split|merged` 控制，默认先 `split`；
- 合并目录与旧目录并存，跑一次完整 `sync_all --check` 对比条数。
- **验收**：`servants` 459/487、`servant_cards` 459/487、FGOUID 234 tests 全过；
  抽样 20 张卡图与旧版 pixel diff < 0.1%。

### Gate 3：切换 + 收尾
- 默认 `WIKI_LAYOUT=merged`；旧目录移入 `archive/`（保留一个版本）后删除；
- 每日同步改为「CN/JP raw → 合并 MD → 一份卡模型 JSON」；
- 更新规则文档、index、差异表生成；
- 观察 1~2 天，无异常后移除 split 旧代码。

## 5. 验收标准

1. `region_text` 对 946 份旧文件的还原 **SHA256 完全一致**；
2. `parse_servant(sid, CN/JP)` 与基线模型 **deep-equal**（忽略新增的 `_region`）；
3. 抽样渲染 30 张卡（含 483/484/467/800100/444/摩根）像素差 < 0.1%；
4. FGOUID：`bash tools/test.sh` 通过、`sync_all --check` 条数不变；
5. wiki 全链路：`sync_all` 干跑成功、index 链接无死链、`git diff` 只增不改内容；
6. 每日同步一次真实运行，产物与手工运行一致。

## 6. 工作量与风险

| 项 | 估算 |
|---|---|
| 适配器 + 合并/校验脚本 | 1 天 |
| 10 个 wiki 消费方 | 1~1.5 天 |
| FGOUID 3 个 sync + 契约 | 1~1.5 天 |
| 全量校验 + 出图对比 + 每日同步 | 1 天 |
| 文档/规则/index | 0.5 天 |
| **合计** | **约 5 天（含缓冲）** |

主要风险：
- **结构漂移**：CN/JP 同一技能分组可能不同，但区服块方案不合并语义，风险转移到「差异表生成」；
- **消费方遗漏**：10+3 处路径，必须用 `region_text` 统一出口，禁止再直接拼 `entities/servants/{region}`；
- **手工文件**：800100 与 28 个 JP-only 要单独跑通；
- **同步顺序**：合并文件依赖 CN/JP raw 都就绪，每日步骤要排在两个 fetch 之后；
- **回滚**：`WIKI_LAYOUT=split` + git tag 可快速回退；FGOUID 同步脚本同时兼容两种布局一个版本。

## 7. FGOUID 区服查询（配合合并）

目标语义：**主区服 + 字段回退 + 角标**。

| 设置 | 行为 |
|---|---|
| `fgo设置 数据区服 国服` | CN 主显；缺从者/缺字段回退 JP，角标「日服」|
| `fgo设置 数据区服 日服` | JP 主显；缺字段回退 CN，角标「国服」|
| `fgo<名> 日/国` | 单次覆盖 |
| （可选）`自动` | 有 JP 用 JP，否则 CN |

需要修的现存缺口：
1. `find_servants` / 别名解析 **CN 优先**，不跟 `region_of`；
2. 文字模式（出图关）用 CN 行，不看区服；
3. `load_card_model` 只在**整卡缺失**时回退，没有字段级回退；
4. 没有「日服先行」角标；
5. `待强化`、`图鉴`、`材料` 等列表命令未统一读 `region_of`。

## 8. 需要你拍板的点

1. **旧目录保留策略**：切换后保留一个版本（`archive/`）还是一次性删除？
2. **差异表是否包含强化本日期**：`strengthenings.json` 已有 `opened_date`，建议包含；
3. **index.md**：保持「国服/日服两张表」，还是改成单表加区服列？
4. **800100**：继续手工维护，还是借这次机会也纳入生成？
5. 是否接受「区服块原样搬运、暂不去重」作为最终形态（推荐），还是必须再省体积？

---

# 附：无区服模型（canonical + 进度）—— 按「wiki 不该有 CN/JP 概念」重做

> 用户澄清：wiki 里不应存在「国服实体 / 日服实体」，只应有
> **一份实体数据 + 国服是否已实装（进度）**。
> 这比「区服块」更彻底：不是把两份文件放一起，而是**取消区服作为实体维度**。

## A. 目标定义

- 一个从者 = 一份 `entities/servants/{id}.md`，目录里**没有 CN/JP**；
- 字段只有两类：
  1. **数据字段**：名称（中文/日文原名）、数值、技能、宝具、资料……
  2. **进度字段**：`国服已实装 / 国服未实装`、国服实装日期（可得时）、
     日服上线日期、强化本开放日期、当前国服进度落后量；
- 同一技能/宝具只写一个实体，**语言是字段**（中文效果 / 日文原文），不是两份；
- 强化/新内容的历史用「版本 + 进度」表达：
  「基础版（国服现行）」→「强化后（日服 2026-08-09，国服未实装）」；
- 活动/卡池/礼装同理：一份实体 + `国服档期 / 日服档期`（或 `已实装/未实装`），
  不再有 `events/CN`、`events/JP` 目录。

## B. 单文件长什么样（摩根示例）

```markdown
# 摩根｜モルガン
> 图鉴 309 · berserker · ★5 · **国服已实装** · 日服上线 2020-06-29

## 基础信息
| 字段 | 值 |
|---|---|
| 中文名 | 摩根 |
| 日文原名 | モルガン |
| 属性/阵营/性别 | 秩序·恶 / 地 / 女性 |
| 特性 | 地、恶、秩序、妖精、人型、阿尔托莉雅脸、被EA特攻、王、持有灵衣之人 |
| 国服实装 | ✅ 2022-06-01（日期可得时写，否则只写 ✅）|

## 数值（两服一致）
...

## 持有技能

### 渴望的魅力 B｜渇望のカリスマ B
- 中文效果：己方全体的攻击力提升(3回合)
- 日文效果：味方全体の攻撃力アップ(3ターン)
- 充能：8→7→6
- 国服状态：✅ 现行
- 强化历史：—（日服未强化）

| Lv.1 | … | Lv.10 |
|---|---|---|
| 10% | … | 20% |

## 宝具
### 业已无法抵达的理想乡｜はや辿り着けぬ理想郷
- 中文效果：…
- 日文效果：…
- 国服状态：✅
- 日服强化：无
...

## 进度
| 项目 | 国服状态 | 备注 |
|---|---|---|
| 从者实装 | ✅ 已实装 |  |
| 技能强化本 | — |  |
| 宝具强化本 | — |  |
```

国服未实装从者（如 483）：
```markdown
# 玉藻艾莉亚｜タマモアリア
> 图鉴 483 · **国服未实装**（日服 2026-xx 上线）

## 进度
| 项目 | 状态 |
|---|---|
| 国服实装 | ❌ 未实装 |
| 日服实装 | ✅ 2026-xx |
```

## C. 与「区服块」方案的本质区别

| 维度 | 区服块（上一版） | 无区服 canonical |
|---|---|---|
| 目录/标签 | 单文件，但仍可见 `region:CN/JP` 块 | **没有 CN/JP 块**，只有中文/日文字段和进度 |
| 数据内容 | 两份原文原样搬运，不合并 | 需要**按 ID/版本对齐**中文与日文，合并成一个实体 |
| 技能/宝具结构差异 | 不处理，各块保留 | 必须处理：日服强化后版本 vs 国服现行版本 |
| 校验 | 逐字节还原，100% 可验证 | 语义校验（字段对比 + 抽样人工复核）|
| 工作量 | ~5 天 | **2~3 周**（生成器/解析器重写）|
| 风险 | 低 | 中高（结构漂移、国服本地化差异）|

## D. 关键技术问题（必须解决）

1. **语言字段化**：技能/宝具的中文与日文都要保留；中文是国服译名/效果，日文是原名。
   现有 CN/JP raw 结构不同（强化后可能多效果、分组不同），需要按 **技能 id / 宝具 priority** 对齐。
2. **版本/进度**：
   - 基础版 vs 强化版：以「日服最新」为 current，把国服现行版本标为 `国服现行`；
   - 「国服未实装」= 该版本/从者在国服 raw/MD 中不存在（现有 JP-only 28 可直接判定）；
   - 强化本日期来自 `data/strengthenings.json`（已有 quest_name/opened_date）。
3. **国服本地化差异**：国服有译名、部分卡面/文本调整；这些不是「区服实体」，而是
   `国服本地化` 字段（名称、卡面 URL 覆盖），需要保留。
4. **活动/卡池时间**：一份实体 + 两个档期（国服/日服），未实装就是国服档期为空；
   这不是区服实体，只是排期字段。
5. **FGOUID 设置**：`fgo设置 数据区服` 改成 **进度口径**：
   - `国服`：只显示国服已实装内容（未实装隐藏/标灰）；
   - `最新`：显示日服最新内容，未实装部分标「国服未实装」角标；
   - 单次 `fgo<名> 最新/国服` 覆盖。

## E. 影响面（在区服块基础上增加的部分）

- `generate.py`：从「按 raw 渲染一种语言」改为「合并 CN/JP raw 渲染双语 + 版本/进度」；
- `card-render/build_data.py`：解析双语字段 + 版本选择（`progress` 参数）；
- 所有生成器（从者/礼装/活动/卡池）：输出单实体 + 进度字段，删除区域目录；
- FGOUID：`servants`/`servant_cards` 由「双行」改为「单行 + 进度投影」，或保留双行但由 canonical 生成；
- 契约：`data/servant_cards.json` 一份，含双语与进度；
- 文档：SCHEMA/RULES 重写「禁止 CN/JP 目录」；`rules/servant.md` 重写双语/版本规则。

## F. 建议

如果确定按「无区服」做，**不要先做区服块再改**——会白做一遍。直接做 canonical：
1. 先定 schema（双语字段 + 进度 + 本地化覆盖），拿 10 个从者做样例评审；
2. 写合并器（CN/JP raw → canonical MD），先产出到临时目录，人工抽检 30 个；
3. 解析器改成 canonical（card-render + FGOUID），出图对比；
4. 全量迁移 487 份，跑契约/每日同步；
5. 删掉 `entities/*/CN|JP` 目录（礼装/活动/卡池同样迁移，但可分实体推进）。

**预估 2~3 周，建议先只做从者，礼装/活动/卡池随后用同一 schema。**


## G. 样例（已生成，供评审）

运行：
```bash
FGO_WIKI=/home/user/fgo-wiki python3 scripts/canonicalize_servant.py 704000 406000 2801400 800100
```

输出在 `entities/servants_canonical/`（临时目录，未覆盖现有 MD）：
- `704000.md` 摩根（两服都有，双语技能/宝具）
- `406000.md` 图鉴 483 玉藻艾莉亚（国服未实装）
- `2801400.md` 图鉴 484 卑弥呼＆壱与（国服未实装）
- `800100.md` 玛修（多形态手工文件）

样例里已去掉 CN/JP 目录与标签：
- 标题 `# 摩根｜モルガン`
- 基础信息有 `中文名 / 日文原名 / 国服实装`
- 技能为 `### 中文名｜日文名` + `#### 中文` / `#### 日文`
- 数值/材料只存一份
- `## 进度` 只有「国服状态 + 备注」，没有日服列

## H. v2 试点结果（2026-12-07）

已用 `scripts/canonical_v2.py` 对全部 487 个从者做了一次 dry-run（输出到
`entities/servants_canonical_v2/`，未覆盖现有数据）：

- 487/487 生成成功；8.6MB（原 CN+JP 14.9MB，约 **-42%**）；
- 摩根/483/484/玛修样例已人工检查：标题、中文名/日文原名、双语技能说明、
  单份数值表、进度表、待核查段均符合预期；
- **发现机械合并的硬问题**：带强化本的从者（如 703600 宫本武藏）CN/JP 的
  「强化前/强化后」块数量和结构不一致，按序号配对会生成两个同名宝具块，
  且「**强化后**」文本漏进说明。
  → 最终生成器必须**从 raw 按技能 id / 宝具 priority 对齐版本**，
  不能只做 MD 文本拼接。

### FGOUID 数据覆盖核查结论

| 数据 | 结论 |
|---|---|
| 从者基础字段 | 459 个共同从者：ATK/HP/六维/星级/获取/别名 **全部 0 差异**；仅名称 425、特性 10 不同 |
| 从者卡模型 | 需支持「中文现行 + 日文最新 + 版本/进度」；`sync_special_servants` 只读 CN MD，要改适配器 |
| 礼装 | 需 CE canonical（双语效果/解说/进度）；`sync_ce` 现读 region 目录 |
| 活动/卡池 | **ID 不同**（卡池 ID 含日期+名称，活动 ID 也不同）→ canonical 必须存「国服 ID / 日服 ID + 双档期」；抽卡记录/公告依赖 |
| 语音/灵基/羁绊 | 走 raw 或 data JSON，不受 MD 重构影响 |
| 图片 | 实测 CN/JP 同域、速度同量级；JP 主 + CN 兜底 URL；FGOUID 侧可配置/回退 |

### 下一步

1. 写 canonical 生成器（raw → 双语 + 版本 + 进度），先覆盖 20 个从者（含 703600/444/800100）评审；
2. 适配器 + 10 个 wiki 消费方；
3. FGOUID 3 个 sync + 契约；
4. 礼装 → 活动 → 卡池按同一 schema 推进。

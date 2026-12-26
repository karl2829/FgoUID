# 数据规则与字段语义（踩过的坑都在这）

> 这份文档是**结论**，不是推导过程。下次遇到「数字对不上」「时间不对」先查这里，
> 不要重新从接口字段开始研究——下面每一条都是实测验证过的。

## 零、FGO 游戏常识

已迁移到 [`GLOSSARY.md`](GLOSSARY.md)（灵基/再临/灵衣、图鉴编号与查询规则、宝具三要素）。
写规则或文案先查术语表；本文件只保留**账号数据口径**。

### 0.1 冠位编队（`userSvtGrand`）的席位规则

- 固定 **9 席**：常规七骑 `saber/archer/lancer/rider/caster/assassin/berserker`
  每职阶 1 席 + **EX 特殊职阶合计 2 席**；
- **EX 池**包含所有额外职阶：盾兵（`shielder`，玛修属这类；注意职阶键是 `shielder`
  不是 `shield`）/ 裁定者 / 复仇者 / 月之癌 / 丑职 / 伪装者 / 外星人 / 兽；
- **不再固定 EX1 一席 + EX2 一席**：两席由 EX 池共用，按快照顺序依次占 `ex1`/`ex2`；
  玩家两骑都是 EX2（如伪装者 + 兽）或都是 EX1 时也正常并排两席，不会挤出第 10 席；
- **旧模型空占位不占席位**：`normalize_slots` 先丢弃 `empty=True` 的旧补位，以及无职阶且无名字的畸形空壳记录（例如玩家撤下某冠位后残留的 `svtId=0` / 未知占位），再重新分配
  常规席/EX 两席，最后只补缺少的卡背；旧档案里「ex1 空占位 + 两骑 ex2」不再渲染成
  9 席 + 另起一行；已撤下冠位不会生成「问号职阶 + Lv.0」的临时第 10 席；
- 所以不能按「每个职阶一席」补位，也不能给空席猜职阶图标——**空席只画卡背**：
  `_card_board` 对空席返回完整的 `.gbs > .gbc.gbvac`（与实卡同宽同高，只含卡背，
  不显示职阶图标、宝具、等级、礼装），一张空席只占一个完整卡位；
- 每席礼装 **3 个槽位**（`equipTarget1..3`），空槽要保留位置（`slot` 1/2/3），
  不能把第 3 张顶到第 2 行；
- 满破判定在渲染期统一：`limitCount >= 4` → 满破；羁绊礼装（`bond_ce` 表）恒为满破。

### 0.2 导入快照与中文试译口径（2026-12-17）

- **导入只认 `topLogin` 响应**：`fgo导入` 解析的是 `ac.php?_key=toplogin` 那条 POST 的响应正文（`cache.replaced.userGame` / `userSvt` / `userSvtCollection` / `userGacha` 等），和扫码登录产出的快照同构。
  - `/message` 接口、`gacha_draw_history` 响应、请求 URL / curl 都不是登录快照，解析会明确拒绝；
  - 国服/台服响应常见「URL 编码 + Base64」（Chaldea decoder 顺序：URL decode → base64 decode），也支持 HTTP 响应头 / `chunked` / `gzip` / 多层 base64/gzip/zlib；
  - 私聊 `.txt`/`.json`/`.php` 文件只暂存 5 分钟（每人只留最新一份），必须再发 `fgo导入` 才解析建档；群聊文件不支持；失败不覆盖旧档案。
  - 导入建档时要从本次 `topLogin` 补 `meta.sync`（`nums`/`gacha_raw`，逐抽 `hist` 留空）和 `model.journey`，否则旅程/全部卡池等缺数据；`topLogin` 不含逐抽历史，`fgo抽卡记录`/抽卡明细需后续扫码登录或 `fgo刷新` 补齐。
  - 详细步骤见 `fgo导入帮助` 与 [`modules/login-import.md`](modules/login-import.md)。
- **JP-only 中文试译不是官方 CN**：fgo-wiki 对日服先行、国服未实装（JP-only）从者生成的 `CN_TL` 仅作显示/检索兜底；
  - 不改变 `cn_released` 与「国服实装」进度；官方 CN raw 存在时优先官方，实装后自动切回官方并停止生成 `CN_TL`；
  - 默认中文查询命中试译名时显示「日服试译 · 非官方」标识；带 `日/日服/最新` 的查询仍返回 JP 原文，不显示试译标识；
  - 试译范围：从者名、持有技能、宝具、追加技能、职阶技能与函数标签；资料/语音、羁绊礼装文本、`traits.json`/`tokou.json` 中的 JP-only 名称仍未纳入首期试译（保持原文/人工补）；
  - 详细契约见 [`modules/wiki-data.md`](modules/wiki-data.md) §6.10 与 fgo-wiki `SCHEMA.md` / `rules/jp_translation.md`。

### 0.3 从者素材需求与个人持有对比（2026-12-25）

- 素材需求是公共 wiki 数据（`data/fgo.db.servant_materials`，来源 fgo-wiki `data/servant_materials.json`）：`ascensionMaterials` / `skillMaterials` / `appendSkillMaterials` 逐字段 CN 优先、缺项回退 JP；每阶段保留 raw `qp` 与 `items`。
- **口径**：`灵基再临` 为 4 阶段；`技能强化` 是**单个技能**；`再临与技能总计` = 灵基再临合计 + `skill_count` × 单技能合计（不含追加）；`追加技能强化` 是**单个追加技能**，不乘 `append_skill_count`。`skill_count` / `append_skill_count` 只作汇总/提示。
- 个人版只读当前绑定账号的 `meta.items_raw` + `model.base.qp`（QP 覆盖同 id 虚拟值）；`meta.items_raw` 缺失（旧档）或未绑定 → 回退公共版并提示，不猜持有量；`{ }` 是已同步且无正数持有道具。
- **标色**：逐格比较 `持有 >= 该格需求` → 绿，否则红；`总计` 行按该表合计需求比较。不扣减其他格消耗，不推演「还能剩多少」，不代表能完成整只从者。
- 只做展示，不写快照、不自动 `fgo刷新`；公共版 `fgo从者素材` 不得读登录快照。

## 一、游戏接口的三个数据表

| 表 | 语义 | 关键字段 |
|---|---|---|
| `userSvt` | **当前持有的每一只从者副本** | `svtId` / `createdAt` / `treasureDeviceLv1`(宝具等级) |
| `userSvtCollection` | **图鉴 + 羁绊**（历史累计/当前羁绊） | `svtId` / `createdAt` / `totalGetNum` / `getNum` / `friendshipRank`（当前羁绊等级）/ `friendshipExceedCount`（喂梦火突破次数，羁绊上限 = `min(15, 10 + 次数)`） |
| `userGacha` | 每个卡池抽了多少 + 记录时间 | `gachaId` / `num` / `createdAt` / `updatedAt` / `freeDrawAt` |
| `gachadrawhistory` | 逐抽记录（**只保留约 60 天**）；轮换系列可能返回多天/多个 `gachaId` 的行，行内 `gachaId` 可能缺失，需按卡池开放窗口过滤 | `gachaId` / `createdAt` / `giftType` / `objectId` |

### 1.1 `userSvt.createdAt` = **这一只副本**的获得时间，不是首次获得

**满宝（NP5）之后多出来的副本，在 `userSvt` 里是独立的一行。**

```
{svtId: 601800, createdAt: 2026-10-14, treasureDeviceLv1: 1}   ← 第 6 只（多出来的）
{svtId: 601800, createdAt: 2017-04-08, treasureDeviceLv1: 5}   ← 原来的 5 宝
```

所以：

- **首次获得时间** = 同一 `svtId` 所有行的 `min(createdAt)`
- **真实宝具数** = 同一 `svtId` 所有行的 `treasureDeviceLv1` **之和**（这就是 Chaldea 442 vs 我们 420 的差）
- **最高等级** = 同一 `svtId` 所有行的 `max(lv)`：同步落盘 `meta["usv_raw"]` 时
  `createdAt` 取最早有效值、`treasureDeviceLv1` 累加、`lv` 取最高（`core/usv.py::merge_rows`）。
  不能按行序用最后一行覆盖，否则另练的高等级副本会被低等级副本盖掉（`我的从者` 漏显示 120 级）。
  2026-12-22 前的旧档 `usv_raw` 仍是旧合并结果，需 `fgo刷新` 重建。

```python
prev = usv_first.get(sid)
usv_first[sid] = ts if prev is None else min(prev, ts)
usv_np[sid] = usv_np.get(sid, 0) + int(r.get("treasureDeviceLv1") or 1)
```

### 1.2 `userSvtCollection.createdAt` = 从者实装 / 图鉴登记日，**不是玩家获得时间**

实测（特斯拉）：`userSvtCollection.createdAt` = 2017-01-19（上线日），
`userSvt.createdAt` = 2026-11-07（玩家实际抽到）。两者差近 10 年。

所以：

- **全部记录/年度记录里的「获得时间」和排序一律用 `userSvt.createdAt`**（同 `svtId` 取 `min`）；
  不能再拿图鉴 `createdAt` 去 `min` 兜底，否则会显示成实装日期。
- 它**不会因为新抽到而更新**（巴泽特今天抽到，它的 createdAt/updatedAt 都没变），
  「某只什么时候又抽到了」也不能靠它判断。
- 它可靠的字段只有 `totalGetNum` / `getNum`（累计次数）。
- 当前副本全卖掉的从者，真实首次获得时间无法还原；宁可显示「未知」，不要用实装日期冒充。

### 1.3 `totalGetNum` = 累计获得次数（含重复、含已卖掉）

「今年获得几只五星」必须用它，不能用 `userSvt`（只保留当前副本，5 宝会被算成 1 只）。

### 1.4 `userGacha`：gachaId + num + 记录时间

字段：`gachaId` / `num` / `tenNum` / `freeDrawAt` / `updatedAt` / `createdAt` / `status`。

- **没有显式的 `openedAt/closedAt`**，也没有卡池类型/名称。
- `createdAt` / `updatedAt` 是「这个池的记录建立/更新时间」，实测 `createdAt` ≈ **卡池开放日**
  （例：500139 剧情池 `createdAt=2026-08-12`，与卡池表开池日一致；5003558 河上池 `2026-09-24`）。
  它不是玩家最后一次抽卡时间（后续抽卡不会更新它）。
- 因此未收录/卡池表时间缺失的 gachaId，可以用 `userGacha.createdAt` **兜底开池时间**；
  同步候选池也用它补窗口判断，不再只依赖 `gacha_names`。
- 未映射的 `gachaId` 仍无法判断类型（福袋/友情），福袋次数只能给下限。

### 1.5 逐抽记录只有 60 天

`gachadrawhistory` 是滚动窗口。超过 60 天的抽取只能靠
「`totalGetNum` 累计 + 年度快照」倒推，无法还原到具体卡池。

### 1.6 玩家性别 `userGame.genderType` 与御主头像兜底（2026-12-24）

- `topLogin` 的 `userGame.genderType`：`1` = 男、`2` = 女（字符串/数字均兼容）；同步/刷新/导入时写入汇总模型 `model.gender`（`male` / `female`，缺失为空）。
- 卡面御主头像优先用中意从者 `model.push`；**没有中意从者时按 `model.gender` 取随包主角头像**（男 `assets/master_face_equip00001.png`、女 `assets/master_face_equip00002.png`）。性别缺失时默认男主头像；不拿最高等级从者顶替，中意从者文字仍显示「未设置」。
- 2026-12-24 之前保存的旧档没有 `model.gender`，需 `fgo刷新` / 重新登录 / 导入后才有；刷新前默认男主头像（无账号数据时仍用 `?`）。
- 主角素材来自 Atlas（fgo-wiki `assets/masters/`，经 `fetch_assets.py --masters` 入库），不是解包图；FGOUID 只随包携带男/女两张兜底。

## 二、统计口径（与 Chaldea 对齐过）

### 2.1 总抽数

```
总抽数 = Σ userGacha.num，排除 gacha_names.gacha_type = 'friendPoint' 的池
```

⚠️ 不能按池名判断友情池（「限时 岸波白野推荐召唤」这种名字里没有「友情」，但类型是 friendPoint）。

### 2.2 五星

| 指标 | 算法 |
|---|---|
| 五星总数（召唤数）| `Σ totalGetNum`（含已卖、含重复）|
| 五星持有（从者数）| `userSvt` 里去重后的 5★ `svtId` 数量 |
| 五星持有（宝具数）| `Σ treasureDeviceLv1`（多副本行累加）|

### 2.3 出货率（Chaldea 口径）

```
(五星总数 − 福袋次数) / (总抽数 − 福袋抽数 + 福袋次数)
```

- 分子分母**都扣掉福袋次数**（不是福袋抽数——他们的口径里福袋算 1 次召唤）
- 我们额外扣了 4 个「自选/赠送」，所以会比他们低 0.01% 左右
- 实测：481 五星 / 39,290 抽 → 我们 1.16%，Chaldea 1.15%（差 1 只）

### 2.4 福袋

```
福袋次数 = 年度窗口内、gacha_type = 'chargeStone' 且有抽数的卡池数量
```

- **按池计数，不按五星归属计数**：五星定位不到的池也要占一格（卡片上显示 `?`）
- 未映射的池只有「10 连 / 11 连」才可能是福袋，作为下限候选（`≥N`）
- ⚠️ 老号未映射池很多，不能把所有未映射池都算进去（会出现「≥111 次」这种离谱值）

### 2.4a 卡池类型与特殊池

- 卡池展示类型固定 4 种：`限定` / `特殊` / `福袋` / `常驻`（友情点池仍内部排除）。
  - `福袋`：`gacha_type = chargeStone`（含 Destiny Order），名称含「福袋」也归此类；
  - `常驻`：`剧情召唤` 连续 ID 链（Atlas 会按剧情更新拆成多个 id，部分分段很短，整条链仍是一个长期开放的常驻剧情池），以及早期 `剧情池` 历史状态；
  - `特殊`：非福袋、`featured` 为空且 fgo-wiki `available` 有池内可获得名单的池（如 OTS、简中版 PV 纪念、英灵极点）；
  - `限定`：其余带 UP 的圣晶石池，**按限时开放判断，不看 UP 从者本身属于限定/剧情限定/常驻**。
- `featured` 仍是**概率提升的 UP 名单**；`available` 是**池内可获得从者名单**（含 4★/3★，不是 UP）。2026 特殊池的 `featured=[]`，`available` 来自上游 fgo-wiki `data/gacha_ids.json`，经 `sync_gacha_ids.py` 落到 `gacha_names.available`。
- 特殊池五星来源：抽到的从者在 `available` 内 → 记 `UP`（计入 UP 命中率）；不在 `available` 内 → 记 `歪`；不再因 `featured` 为空而显示「未定」。
- 「未定」仅保留给历史缺 UP 数据且无法判定来源的池；上述判据在年度记录、最近记录、抽卡明细/时间轴共用。

### 2.4b 详细记录断档判定

- 断档核对只比较**非友情点池**：`gacha_type='friendPoint'` 不参与抽卡统计，也不能进入 `hist_seen` / `missing_draws` / 缺口；旧档里残留的友情点 `hist_seen` 在同步时清掉。
- **抽卡总数没有增长就不记缺口**：比较上次同步的 `nums` 与本次 `nums` 的非友情点合计；没有增长（完全没抽，或只抽了友情点）时，即使距上次同步超过 60 天，也不写 `hist_gaps`、不置 `hist_incomplete`。只有总数确实增长且池级增量对不上，才记缺口。
- 旧版 `hist_gaps` 未排除友情点、可能大量误报；`hist_gap_ver < 2` 的旧缺口不再显示，下次同步按新规则清零重写 `hist_gap_ver=2`。

### 2.5 年度窗口

```
年度 = [新年{year} 卡池的开池时间, 新年{year+1} 卡池的开池时间)
```

国服 2025-12-30 20:20 同时开新年池和福袋池，所以 2026 年度从那一刻开始，**不是 1 月 1 日**。

### 2.6 卡池时间窗口（同步范围）

同步只拉「窗口内还开着」的池：

```sql
ended_at >= since  OR  (ended_at = 0 AND started_at >= since)
```

- `ended_at = 0` 表示时间未知，**不能当成「永久开着」**（之前这么写导致 510 个池拉了 330 个）
- 两个时间都没有的池直接跳过，不可能有窗口内的抽取

### 2.7 年度档案（年终总结 V6）口径

> **改版（2026-12-26）**：年终总结 V6 在 V5 数据口径不变的基础上改版展示：开服至今登录占比、年度从者全身像、五星墙放大、XP 前 5 半身像按抽数高亮、结尾改为年度关键词（删除回望/2027 文案）。本节与 `docs/modules/summary.md` §5.5、`tests/test_summary.py` 共同构成基线；变更需先改文档再改代码与测试。

- **旅程年份**：国服 2016 开服算第 1 年，`年份 − 2016 + 1`；2026 = 第 11 年（不是周年差）。
- **全勤登录天数**：只在本年度全勤时显示。按快照 `saved_at` 的本地日期计算「当年 1 月 1 日 ~ 数据日期（超过年末按 12-31 截断）」的日历天数 `elapsed`；`userLogin.seqLoginCount >= elapsed` 才算全勤，显示 `elapsed` 天；否则整项隐藏，不估算。无 `saved_at` 的旧档不显示。
- **开服至今登录占比（`login_share`，V6）**：分子 = 快照累计登录 `login_days`；分母 = 账号区服开服日到数据日期 `saved_at` 的日历天数（含首尾日）：iOS 2016-09-29、Android/渠道 2016-10-13，区服未知按 iOS 首开 2016-09-29。百分比 = `login_days ÷ 开服至今天数 × 100`，clamp 0~100，保留 1 位小数（`.0` 省略）；卡片右侧日食环按该百分比注入，环内同时显示百分比和累计登录天数。无 `saved_at` 或 `login_days ≤ 0` 时不画进度、百分比显示「—」（不拿当前日期猜）。只用于展示，不参与抽卡/战历统计。
- **年度从者（`annual_servant`，V6 修订）**：从本年度 `grid_year` 已获得的 5★ 中选。支持用户手动指定（`fgo年度从者 <从者>` 写入用户档案 `meta.annual_servant = {year, svt_id, name}`，仅该年份有效，必须为今年已获得 5★；`fgo年度从者 自动/清除` 清掉）；手动指定优先。未指定时按综合评分自动选：
  - 各项指标在候选间做 min-max 归一化后加权：**首次获得卡池出货率 40%**（取该 5★ 首次获得池 gid 的 `pool_five ÷ draws × 100`；池未知/`pool_id=0` 记 0；福袋若为首次获得池按实际比例）、**当前等级 25%**（`meta.usv_raw[sid].lv`，取多副本最高等级）、**宝具等级 25%**（`meta.usv_raw[sid].treasureDeviceLv1`，多副本累计；缺 `usv_raw` 时宝具回退今年获得次数、等级记 0）、**中意从者 10%**（`model.push.svt_id` 命中候选时加满该分）。
  - 综合分相同：首次获得时间更晚 → 今年获得次数更多 → `svt_id` 较大者优先。权重常量为 `summary.ANNUAL_WEIGHTS`。
  - 卡片展示全身立绘（Atlas `CharaGraph/{id}/{id}b@1.png`，三破全身构图；最终再临 `b@2` 可能是横卧/场景构图，不保证全身）与名称/职阶/Lv/宝具/今年获得次数/首次池出货率/首次获得日期；无今年 5★ 时显示占位。年度从者仅是展示选择，不改变抽卡/XP 口径；同步会保留已设置的 `meta.annual_servant`。
- **冠位戴冠战/终章击退战**：按 `overrides/summary_battles.json` 的年度配置汇总 `userQuest.clearNum`；冠位只计 `quest_names.name` 含「冠位钻研战」的九组（七骑 + 额外Ⅰ/Ⅱ），不计一次性冠位解放战/认定战和额外职阶单次解放；**同一章节下同名副本会有多个内部 questId（如冠位钻研战〔魔术师〕Ⅶ 有 3 个 ID），这些是同一副本的不同版本记录，按 `(war, name)` 取最大 `clearNum`，不累加**，再按职阶合计各唯一副本；终章击退战按 `event_schedule.json` 对应活动 `variants` 的 8 个关卡 ID 汇总。次数为活动期间累计（两活动均在 2026），AP = 次数 × 40（标称值，不含风暴罐/减半/失败/体力药）。
- **黄金果实等价数** = `ceil(总 AP ÷ 当前 AP 上限)`；当前 AP 上限取快照 `userGame.actMax`（模型 `base.act`），AP 上限缺失或为 0 时不显示等价数；这是 100% 回复的等效估算，不是实际消耗的苹果库存。
- **年度 5★ 卡池归属（`model.pool_five`）**：卡池展示的五星数不再简单等同于 `grid_year.pool_id`（同一从者多池复刻时，`grid_year` 只有首次获得池，会把第二次 265 抽 1 个显示成 0）。同步时用当前年度逐抽 `hist` 里的五星卡行按 `gachaId` 精确计数；对 60 天外的未知副本，以首次获得池为基准，对其余本年开过且有抽数的 UP 池各保底 1 只、剩余归首次池（只影响年度卡池展示，不改 `grid_year`/总五星）。旧模型没有 `pool_five` 时，年终卡按相同规则用 `grid_year` + `year_pool_draws` + `featured` 现场兜底。该拆分是快照可见证据下的近似，不伪造不存在的逐抽记录。
- **最高 / 最低出货池的准确范围（V6 修订）**：FGO 单池一次开放期内 330 抽保底必出五星，**0 五星只可能来自旧从者/重复获得无法归属的统计缺口**（本插件只准确掌握今年首次获得的 5★）。因此只比较同时满足：非福袋、非常驻（`kind` 不含福袋/常驻）、`draws ≥ 30`、且合并池中至少一个 gid 的 `pool_five > 0`（有今年新获 5★ 可归属）的池；没有满足条件的池显示「暂无」。字段仍为 `best_pool` / `worst_pool`（相对最高/最低），**不再把最低池直接叫「最非」**：展示评级用 `core/rating.py` 按官方 1% 基准计算（如 1.33% = 异闻带欧皇），池卡左右分栏：左侧大号评级 + 抽数/五星/出货率，右侧半身像，不写池名；优先该合并池中首次获得的本年 5★（按获得次数/时间），否则取该池 `gacha_names.featured` 的首个 5★；并加一句极短注记说明统计范围。年度总结关键词卡的「最高出货 / 最低出货」也显示该评级与抽数/比例。
- **卡池 XP 画像（玩家类型）**：按年度窗口内 `year_pool_draws` 的非福袋/非常驻池抽数累计到该池 `gacha_names.featured` 的五星 UP 从者，按投入权重归类为玩家画像，不再展示职阶/神性/龙等从者特性：
  - `强度党`：投入落在强度参考名单（`summary.XP_STRONG_IDS`，人工维护的常用强度/人权五星）的比例 ≥ 30%；
  - `熟女党`：女性且不带「孩童从者」的五星投入比例 ≥ 40%；
  - `萝莉控`：女性且带「孩童从者」的五星投入比例 ≥ 25%；
  - `帅哥控`：男性五星投入比例 ≥ 40%；
  - `美少女党`：女性比例 ≥ 50% 但未达到熟女/萝莉阈值时的兜底；
  - `兽控`：兽阶或带「兽/兽科从者/魔兽型从者/猛兽」等兽系特性的五星投入比例 ≥ 30%；
  - `专一党`：第一名 UP 占比 ≥ 50%。
  标签按权重取前 3；投入只看 5★ UP 抽数（4★ UP 全年明细仍缺，不伪装成完整统计）。榜上仍展示投入最多的前 5 位 5★ UP。
  - **中意从者计入 XP**：模型 `push.svt_id` 存在时，按年度 5★ UP 投入合计的约 50% 作为额外权重加入画像计算（不改变 UP 榜的抽取/抽数）；`xp.favorite` 仍保留在模型中。V6 修订后的 XP 画像不再单独展示中意从者/第二个半身像：UP 榜前 5 位用**半身像**（`NarrowFigure/{id}/{id}@0.png`）卡片（排名/名称/抽数/职阶），**按抽数高亮**（抽数越高越不透明、光晕越强，第一名额外高亮边框）；移除圆形头像、进度条和全身立绘。
- **说明精简**：卡片不再放「精确可得 / 累计口径 / 缺口」三口径标签、图例和 DATA NOTES；只保留数据截止时间、页脚来源与必要的极短注记。V6 结尾删除「年度回望 + 2027 下一站」两段文案，改为「年度总结」关键词卡（年度称号 / 玩法标签 / 欧非评级 / 年度从者 / 年度 XP / 年度 UP / 最高出货 / 最低出货），全部来自模型字段，不生成展望文字。
- **玩家玩法标签（年度总结关键词）**：`core/summary.py::build_style` 按年度数据打标签，可多标签；模型写 `style: {key, tags}`（阈值已按 2026-12-25 去重后的战历口径校准）：
  - `肝帝`：有战历数据且年度战历总次数 ≥ 1500；
  - `重氪`：年度抽卡总抽数 ≥ 4000；
  - `签到党`：累计登录（`model.login_days`）> 300、非肝帝/重氪、战历总次数 < 150（无战历则忽略）、抽数 < 1000；
  - `咸鱼`：有战历数据、非肝帝/重氪/签到党、战历总次数 < 200 且抽数 < 500；
  - 以上都没有 → `均衡党`；
  - 组合 key 优先级：`签到党 → signin`、`咸鱼 → casual`、`肝帝 → grind`（同时重氪时标签仍显示「肝帝 / 重氪」）、`重氪 → whale`、其余 `balanced`。
  玩法标签只是玩家风格化的趣味总结，不参与抽卡/战历统计口径；V6 不再生成固定文案/随机文案（删除 `FINAL_COPY_SETS` 与 `final_copy_index`），只在年度总结关键词卡展示标签。

## 三、渲染层（pytakumi）的坑

| 现象 | 原因 | 解法 |
|---|---|---|
| 卡片被拉宽、一行只放 6 个 | pytakumi 的 `flex-wrap` 是**把条目平均分配**，不是按宽度折行 | 在 Python 里算好坐标，用 `position:absolute` |
| `<img src="">` 直接崩 | 渲染器对空 src 硬报错 | 没有图就渲染占位块（`.noimg`）|
| 换图后卡片不更新 | 缓存按 HTML 哈希，图片变了 HTML 没变 | HTML 里带版本号（如 `data-hero`）|
| `::before/::after`、`calc()` | 不支持 | 用真实元素 + 固定像素 |
| `position:absolute` 在 flex 父容器里失效 | 引擎限制 | 父容器用普通块级 + `position:relative` |

## 四、其它已知特例

| 项 | 说明 |
|---|---|
| **玛修** | 主线赠送，不进 `userSvtCollection`，持有判定要「图鉴 ∪ userSvt」|
| **不可获得从者** | `gacha = '不可获得'` 的 5★（NPC/兽），图鉴里要标「不可获得」并保持亮色 |
| **已卖掉的五星** | 不在 `userSvt`，「全部记录」只含当前持有的 |
| **福袋五星** | 必出一只，但记录过期后无法定位是哪只 → 卡片显示 `?` |
| **自选/赠送** | 靠「逐抽记录前后 5 分钟无抽卡」判定；全服统一扣 4 个 |
| **早期卡池（2017~2018）** | 只有 gachaId 没有名称映射，Atlas / fgo-wiki / Chaldea 都查不到 |

## 五、和 Chaldea 的对账结果（2026-12-02）

| 项目 | Chaldea | 我们 |
|---|---|---|
| 总抽数 | 39,290 | 39,290 ✅ |
| 五星总获取 | 481 | 481 ✅ |
| 五星持有 | 143 | 143 ✅ |
| 五星图鉴 | 143/184 | 143/184 ✅ |
| 四星持有 | 175 | 175 ✅（玛修补上后）|
| 福袋 | ≥29 | ≥26（早期池缺映射）|
| 宝具数 | 442 | 442 ✅（多副本累加后）|

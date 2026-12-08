# FGOUID 功能规格（需求 + 实现方案）

> **维护用文档。** 改功能前先读对应小节；这里记录了每条规则的「业务口径」和「为什么这么写」，
> 大部分 bug 都是因为改代码时忘了这里的某条规则。
> 对外的使用说明在 `README.md`；部署/事故记忆在 `HANDOFF.md`；待办在 `TODO.md`；
> 接口字段口径在 `DATA-RULES.md`（数字对不上先查它）；重启/维护流程在 `MAINTENANCE.md`。

---

## 0. 全局硬规则

| 规则 | 说明 |
|---|---|
| 不接 AI 对话 | 只用 `on_command` / `on_fullmatch`，不做自由聊天 |
| 指令匹配是前缀匹配 | `on_command` 是 `startswith("fgo"+keyword)`；更具体的指令**必须先注册**（`block=True` 会截断）|
| 每条指令一张图 | 渲染失败降级文字，不能「没反应」；任何用户可见指令都要有兜底回复 |
| 数据准确优先 | 推导不出来就写「未知 / 来源未确定」，不硬猜；脚注标数据来源 |
| 模板改动要清缓存 | 改 `templates/*.html` / 样式后必须删 `data/FGOUID/cards/*.img`（缓存 key 含模板指纹，但保险起见）|
| 不重复实现 | 数据同步复用 `wiki/scripts/sync_all.py` 和 `tools/sync_all.py`，只写编排 |
| 测试 | `bash tools/test.sh`（pytest + pyflakes），改了逻辑必须补测试 |
| 重启纪律 | 部署前 `docker logs ng-gscore --since 5m | grep 同步进度` 确认没有同步在跑 |
| 部署链 | 本地 `git push origin master` + `git push server master` → 服务器 `fetch/reset` → 清缓存 → `docker restart ng-gscore` |
| 单条指令都要限流 | 每个 handler 开头 `_rate_limited(bot, ev)` |

## 1. 指令总览

| 指令 | 别名 | 需求 | 实现 |
|---|---|---|---|
| `fgo测试` | — | 链路是否通 | `fgo_ping` |
| `fgo帮助` | — | 指令说明卡 | `core/help_card.py` |
| `fgo从者 <名>` | — | 从者卡（技能/宝具/灵基/多套） | `core/card.py` + `core/search.py` |
| `fgo礼装 <名>` | — | 礼装卡 | `core/ce_card.py` |
| `fgo御主衣服 <名>` | — | 御主礼装卡 | `core/mystic_card.py` |
| `fgo活动` | — | 活动列表 | `core/event_card.py` |
| `fgo卡池` | — | 卡池列表 | `core/gacha_card.py` |
| `fgo阵容 <关卡> [N]` | 配队/队伍 | Chaldea 共享阵容，N=1~8 队 | `core/chaldea.py` + `core/teams_ui.py` |
| `fgo图鉴 [四星] [职阶]` | 从者图鉴 | 五星/四星图鉴，标持有数量 | `core/collection_card.py` |
| `fgo羁绊户口` | 户口 | 每个从者能吃多少羁绊加成礼装 | `core/bond_rank*.py` |
| `fgo我的羁绊` | 羁绊一览/羁绊查询 | 按羁绊等级分行的从者墙 | `core/bond_list*.py` |
| `fgo羁绊加成 <礼装>` | 羁绊加成礼装 | 某礼装的达标从者 | `core/bond_card.py` |
| `fgo羁绊礼装` | 羁绊礼装从者 | 从者↔羁绊礼装对照 | `fgo_bond_ce` |
| `fgo档案` | 我的/御主档案 | 御主档案 + 欧非评级 + 图鉴进度 | `core/account_card.py`（profile 部分）|
| `fgo抽卡记录` | 召唤记录/记录抽卡 | 当年记录（按卡池分框） | `core/account_card.py` |
| `fgo全部抽卡记录` | 全部召唤记录… | 全部五星按获得时间平铺 + 历史卡池 TOP10 | `core/account_card.py::build_all` |
| `fgo抽卡时间轴` | 时间轴/抽卡曲线 | 按月抽数/出货率 | `core/timeline*.py` |
| `fgo年终总结 [年份]` | 年度总结 | 年度回顾（12-15~1-15 开放） | `core/summary*.py` |
| `fgo日历` | 活动日历 | 活动/卡池/维护时间轴 | `core/calendar_card.py` |
| `fgo日常` | 状态/待办/周常/月常 | 圣杯/礼物箱/星图/登录 | `core/daily*.py` |
| `fgo硬币 [从者]` | 币/金币 | 从者币排行/单个 | `core/coins_card.py` |
| `fgo别名 [名]` | — | 查/加别名 | `core/alias_card.py` + `core/aliases.py` |
| `fgo今日老婆` | 老婆 | 确定性选人 | `core/fun.py` + `core/waifu_card.py` |
| `fgo设置` | — | 出图/画质/语言/数据区服/推送等开关（**仅管理员**）| `core/settings.py` |
| `fgo下载资源` | — | 按热点分档后台预热素材（**仅管理员**，见 `ASSETS-HOT.md`）| `core/prewarm.py` |
| `fgo待强化` | 强化列表/强化待办 | 日服已开、国服未开的从者清单（头像墙卡）| `fgo_strengthen_list` |
| `fgo强化 <名>` | 强化详情 | 某从者的强化细则（国服/日服效果、强化本）| `fgo_strengthen_detail` |
| `fgo登录` / `fgo确认` | 登陆/绑定/授权 | 扫码登录 + 同步 | `core/login.py` |
| `fgo刷新` | 增量 | 只补新卡池 | `core/login.py` |
| `fgo导入` | 导入数据 | 抓包 JSON 导入 | `core/import_json.py` |
| `fgo登出` | 解绑 | 清除会话/绑定 | `fgo_logout` |
| `fgo问题` / `fgo问题列表` | 反馈/bug | 用户反馈落盘 | `core/feedback.py` |
| `fgo下载资源` | — | 预拉立绘/图标 | `core/prewarm.py` |
| `fgo诊断` | 自检 | 数据/素材/渲染自检 | `core/diag.py` |
| `fgo<指令> …`（带空格） | — | 兼容「fgo 从者 xxx」写法 | `fgo_space_dispatch` |

---

## 2. 登录 / 同步 / 数据管线

### 2.1 扫码登录 `fgo登录` → `fgo确认`
- **需求**：扫码授权国服账号，把 `topLogin` 里的所有数据（从者、图鉴、礼装、御主礼装、抽卡记录、羁绊）拉下来存档。
- **实现**：`core/login.py`（二维码 → 轮询 → B站 SDK → access_key → 游戏登录 → topLogin）；
  `__init__.py::fgo_login` / `fgo_login_confirm`；同步在 `_login_sync_job` 后台任务里跑（避免断线取消）。
- **规则**：
  - 首次同步要遍历所有抽过卡的池子（几百个，1~3 分钟），之后只补新增池（`changed_pools`）。
  - 同一 QQ 同一时间只允许一个登录任务；`_LOGIN_LOCK` 冷却。
  - 会话过期（SessionExpired / resCode 88）→ 丢会话提示重登。
  - 同步成功：`userprofile.save(uid, model, meta)`，绑定 QQ↔UID，**默认发「全部抽卡记录」卡**。
- **坑**：安卓/苹果双区要 `fgo确认 苹果` / `fgo确认 安卓`；逐抽记录只保留 60 天，过期补不回来。

### 2.2 `fgo刷新`
- 只拉「抽数变了」的池子（`meta.sync.nums` 对比 + `hist`）。
- 中断可重跑；同步结果落 `users/<uid>.json.gz`（gzip JSON：`model` + `meta`）。

### 2.3 `fgo导入`
- 支持 Reqable/Charles 抓包原文（可能多层 base64/gzip）。输出与扫码同结构。

### 2.4 每日数据同步（20:00）
- **需求**：国服/日服新从者、新礼装、新御主礼装、活动等自动跟进；用户不去手动更新数据。
- **实现**：`tools/daily_sync.py`（cron `0 20 * * *`），编排：
  1. `wiki/scripts/sync_all.py`（servants/CE/events/items/mystic/command codes/campaigns，各自内部增量）
  2. `tools/sync_all.py`（15 步落库）
  3. 提交两个仓库的数据 → push origin+server → 服务器 reset（**不重启容器**，DB 每查询现开）
- **增量方式**：
  - 从者/礼装：`basic_servant.json` / `basic_equip.json`（每区 1 请求）diff → 只为新 id 拉 detail。
  - 御主礼装：id 连续，wiki 脚本用「步长 +10 探测」到取不到为止。
  - 内部 id 不连续（2801200 vs 9935530），**不能**按最大 id +1 探测；图鉴编号 Atlas 不支持直接查。
- **保护**：
  - wiki 同步失败 → 不落库。
  - 落库前备份 `fgo.db`；`sync_all` 任何一步失败或校验不过（CN 从者数/五星分母/卡片数/玛修 forms）→ 回滚、不部署。
  - `entities/` 无变化 → 跳过落库（data/*_sync_state.json 的时间戳不算新增）。
  - cron 环境没有代理变量 → 脚本内补 `HTTP(S)_PROXY=127.0.0.1:7890`。
- **坑**：
  - **不要手工跑全量 `sync_from_wiki + sync_cards_all`** 来补单个新从者：玛修(800100) 手工 3 形态卡会被解析成 8 段宝具、
    `mystic_codes`/`ce_details` 会被清空。现在 `sync_cards_all` 从 `data/manual_servant_cards.json` 注入玛修手工模型，不会覆盖。
  - 新增从者走「临时库取单条 + 定向 INSERT」流程（见 `HANDOFF.md`）。
  - `sync_bond_bonus` 必须写显式列名（表被 verify 加过 `verified` 列，按位置插入会炸）。

---

## 3. 从者卡 `fgo从者`

- **需求**：一张卡显示从者全信息：立绘、职阶、星级、ATK/HP、指令卡、NP/技能（含充能、效果、升级数值）、灵基形态。
- **实现**：`core/card.py`（模型+渲染）、`core/search.py`（检索+别名）、`templates/card.html`、`card/` 素材。
- **规则**：
  - 检索顺序：图鉴编号 / 名称完全一致 → 别名（内置+自定义）→ 名称前缀/包含。
  - **编号查询只在这里支持**：`fgo从者 215` = 图鉴 No.215（优先于别名）。
    自由查询 `fgo215` 不查编号，只按名称/别名走（规则见 §2.5）。
  - **同名多形态**（如 玛修 800100 / 所罗门多 id）：出候选列表并提示 `fgo从者 <职阶中文> <星级>星 <名>`。
  - **多套技能/宝具**：`apply_set(model, set_no)`；`fgo从者 名 2` 看第二套；提示文案
    `技能 X 套 · 宝具 Y 套　当前第 N 套　查第 N+1 套：<hint>`。
  - **灵基形态**（`> 【第N再临形象时】` / `【阶段形象时】`）：按形态分段技能/宝具；`_phase_stages` 支持阿拉伯数字。
  - 套号在别名捷径里也要透传（否则 `fgo玛修 2` 永远第 1 套）。
  - 缓存：HTML 哈希 → `data/FGOUID/cards/*.img`；改模板后清缓存。
- **坑**：`fgo 从者 xxx`（带空格）由空格分发层兜底；`fgo名字 职阶` 的拆分在 `fgo_any`，别从 `core.card` 导解析函数。

## 4. 礼装卡 `fgo礼装`
- 数据：`craft_essences`（MD 派生：名称/星级/COST/类型/效果）+ `ce_details`（Atlas：立绘/图标/等级/效果明细/解说）。
- 规则：`ce_details` 缺就回退 `craft_essences` 的一行效果；技能按 未破/满破 分列。
- 检索顺序：**礼装图鉴编号** / 名称完全一致 → 名称前缀/包含 → 别名。
  `fgo礼装 34` = 礼装 No.34（万华镜）；自由查询 `fgo34` 不查礼装编号。

## 4.1 自由查询 `fgo<词>`

- 只按 **名称 / 日文名 / 别名** 检索，**不把数字当图鉴编号或内部 ID**（`fgo34` 不会查 No.34）。
- 需要按编号查时用显式指令：`fgo从者 34`、`fgo礼装 34`；`fgo别名 <词>` 同样不查编号。
- 别名表里不再存「等于自身图鉴编号」的数字（那是 NO.id，不是叫法）；
  真实数字别名保留，例如剑式的 `215`，`fgo215` 会按别名命中剑式。

## 5. 御主礼装 `fgo御主衣服`
- 数据：`mystic_codes`（衣服图 + 技能效果/冷却曲线 + 5 格断点）。缓存 key 含模型+画质+模板指纹。

## 6. 活动 / 卡池 / 日历
- `fgo活动`：`events` 表（当前+未来），按开始时间排；横幅 `events.banner`。
- `fgo卡池`：`gacha` 表 + 横幅；短名用 `overrides/gacha_short.json`（人工维护）+ `core/poolname.py` 规则。
- `fgo日历`：`news` 表 + 活动/卡池，时间轴 + 分泳道。

## 7. 图鉴 `fgo图鉴`
- **需求**：按图鉴编号倒序铺 5★（默认）/4★ 头像，标「已获得 ×N / 未获得 / 不可获得」。
- **实现**：`core/collection_card.py`。
- **口径**：
  - 分母 = 库里 `servant_entities WHERE cn_released=1 AND rarity IN (5/4) AND gacha != 'enemyCollectionDetail'`
    **包含**「不可获得」的 NPC（显示为「不可获得」灰格）。
  - 持有数 = `coll_raw`/`usv_raw` 的 `max(totalGetNum, getNum)`；玛修、赠送从者按 1 兜底。
  - 排序 `servant_cno.cno` 倒序（实装从新到旧）。
  - 100 项以上 hd PNG 会到 8MB+ → 自动改同分辨率 WebP。

## 8. 档案 `fgo档案`
- `core/account_card.py` profile 部分：御主名/等级/御主礼装/连续登录/总抽数/福袋次数/五星数/图鉴进度/欧非评级。
- **五星图鉴分母**：`five_totals()` = CN 可获得 5★（**剔除**「不可获得」和日服 enemyCollectionDetail），2026-12 为 185。
- 评级：出货率 ÷ 1% → S/A/B/C…（`core/rating.py`）。
- 纯抽卡口径：分子扣福袋五星和自选/赠送（`NON_GACHA_FIVE=4` 的历史修正）。

## 9. 抽卡记录（当年）`fgo抽卡记录`

### 9.1 数据来源
修：`rep.userSvtCollection`（图鉴累计）+ `rep.userSvt`（当前实例/获得时间）+ `histories`（逐抽，60 天）+ `userGacha.num`。

### 9.2 记录范围
- 年度分界看「新年卡池」：国服 2026 年度从 2025-12-30 开池那一刻开始。
- 收录：① 图鉴首次获得在今年；② 往年获得、今年又抽到（userSvt）；③ 逐抽记录里今年出的。
  同一从者只取一次（`seen_sid`）。

### 9.3 来源判定（优先级）
1. `match_pool`：逐抽记录里同一秒（±5s）有这只 → 精确归属。
2. `attribute_pool`：当时开着、最近 180 天内开、你抽过、且
   - UP 名单含它 → 该池；
   - Destiny Order（七骑士/额外）→ 按职阶分组匹配；
   - 都没有 → 兜底「当时抽得最多的、**能歪出它**的池」。
3. 常驻/剧情池不单独成框 → 记「来源未确定」（交给自选判定）。
4. 逐抽区间内、前后 5 分钟没抽卡 → **赠送**（`src=gift`）。

- **destiny 分组**：`_destiny_group` → `normal7`（七骑士）/ `extra`（额外职阶）；`NORMAL7_CLS` 七职阶。

### 9.4 年度自选（`overrides/year_pick.json`）
```json
"2026": {"count": 1, "campaign": "全世界1亿下载突破纪念",
          "start": "2026-11-07 09:00", "end": "2026-12-14 15:59",
          "gift_servants": [2801200]}
```
- **只有活动窗内、没被 UP 池解释掉、且不是活动固定赠送的常驻/剧情限定五星**，才可能算自选。
- 窗内前 `count` 只（优先 unknown、再按时间从早到晚）→ `src=pick`；超出的按能歪的池记歪。
- 窗外的不明来源 → 保持「未确定」，**不判自选**。
- ⚠ 自选判定必须在**分框之前**执行（之前踩过：判定跑在分组后，src 改了框不更新）。
- 人工修正：`overrides/year_record.json`。

### 9.5 歪池范围（`_spook_ok`）
| 从者类别 | 能歪到它的池 |
|---|---|
| 常驻 | 任何圣晶石池 |
| 剧情限定 | 只有「剧情池 / 常驻池」（限定 UP 池的歪池只有常驻）|
| 限定 | 歪不出来（来源不明就记未知）|
| 福袋（chargeStone） | 没有歪池，只有固定名单 |
- 个别「常驻+剧情限定都能歪」的池 → `overrides/pool_spook.json` 指定（`{gid: "常驻+剧情限定"}`）。

### 9.6 福袋
- 11 抽 = 一次购买 = 只可能在同一时刻出五星。
- `fix_bag_attribution`：同一福袋池上挂不同时刻的五星 → 多出来的挪到当时开着、还有空位的福袋池
  （优先 Destiny Order 职阶匹配），挪不动记未知；同一次 11 连的双黄（同一时刻）保留。
- 福袋容量 = `draws // 11`。

### 9.7 数量口径（右上角 ×N）
- 当年记录第一只：`max(totalGetNum, getNum, treasureDeviceLv1)`——赠送的 5 宝（所罗门）游戏只记 1 次获得，但 NP=5。
- 往年补抽的第 N 只：固定 1。
- 全部记录（`build_all`）：同样取 `max(totalGetNum, getNum, treasureDeviceLv1)`。

### 9.8 分框与时间轴
- 按池名合并（同池复刻多个 gachaId 一个框）；同池同角色多次抽取合并计数。
- **赠送 / 自选按「日期」各自成框**，不能把不同时间的赠送和自选并进同一个框。
- 框按时间倒序；卡内排序 UP → 福袋 → 歪 → 未定 → 自选/赠送。

## 10. 全部抽卡记录 `fgo全部抽卡记录`
- `build_all(model, nums, gtype)`：用已存档案的 `grid` 按获得时间倒序平铺；历史卡池 TOP10（按抽数）。
- 登录成功后**默认发这张**。
- 80 骑以上 hd 改 WebP（144 骑 PNG 4.8MB，base64 有截断风险）。

## 11. 年终总结 `fgo年终总结`
- 开放窗口：12-15 ~ 次年 1-15；可带年份查往年。
- 跨年：`userprofile.save` 把上一年模型存 `meta.prev_model`。
- 内容：总抽数/福袋/五星/出货率/欧非/最欧最非/年度最佳等（`core/summary.py` → `summary_card.py`）。

## 12. 抽卡时间轴 `fgo抽卡时间轴`
- 按月：抽数/五星/出货率；数据来自 `meta.monthly` 或现算（`core/timeline.py`）。

## 13. 羁绊户口 `fgo羁绊户口`
- **需求**：每个从者能吃多少张「羁绊加成礼装」（户口数）+ 能触发哪些礼装。
- **实现**：`core/bond_rank.py` 构建（启动时一次性，TTL 缓存）+ `core/bond_rank_card.py`。
- **判定**：
  - 礼装条件 `cond` 是文本（`core/db.py::cond_matches`）：支持〔七骑士职阶〕集合词、`特指从者「X」`、特性词。
  - 从者特性集合 = `traits` + 阵营 + 属性 + 性别 + 职阶中文（`svt_trait_set`）。
  - **多灵基**：每档灵基各算一遍（`core_no_align` + 该档 traits）→ `count`=并集，`combos`=不同组合（`灵基1`/`灵基2·3`）。
  - 名单兜底（`bond_bonus_svt`）只在**所有灵档都判不出来**时追加，避免抹平灵基差异。
  - 日服：只统计 JP 独有从者（`region='JP' AND id NOT IN CN`），卡片标「日」角标。
- **坑**：礼装的「可触发名单」与「特性条件」两条都要看；迦勒底之人礼装是「混沌七骑士 或 所罗门」。

## 14. 我的羁绊 `fgo我的羁绊`
- 数据：`meta["bonds"]`（同步时存的羁绊等级）+ `userprofile`。
- 版式：按羁绊等级分行（15→1），默认只看 ≥10；9 个一行手工切行。
- 头像 >40 张时 hd 改 WebP。

## 15. 羁绊加成礼装 `fgo羁绊加成 <礼装>`
- 一张礼装 → 达标从者（按职阶分组，5★/4★ 默认，`全部` 看全）。
- 分页：每页最多 N 个头像，尽量在「职阶」边界断开。

## 16. 羁绊礼装从者 `fgo羁绊礼装`
- 从者 ↔ 羁绊礼装对照（`bond_ce` 表）。

## 17. 阵容 `fgo阵容`
- **需求**：查 Chaldea 玩家共享阵容（默认当前活动最高难度周回本前 3/4 队）。
- **实现**：`core/chaldea.py`（Atlas API `api.atlas.chaldea.center` + 社区阵容接口）+ `core/teams_ui.py`。
- 规则：
  - 参数：`fgo阵容 [关卡] [N]`，N=1~8 队（默认 4）；`N操作` 看第 N 队操作；`下一页` 翻页（30 分钟内）。
  - 6 队以上 hd 改 WebP（8 队 PNG 5.3MB）。
  - 接口偶尔抽风，超时给明确提示；数据缓存。

## 18. 日常 `fgo日常`
- 圣杯铸造/礼物箱/职阶星图/连续登录（`core/daily.py` + `daily_card.py`）。

## 19. 硬币 `fgo硬币`
- 从者币排行或单个从者（`core/coins_card.py`）。

## 20. 别名 `fgo别名`
- 全机器人共用一份，存 `data/FGOUID/user_aliases.json`；支持从者/礼装/御主衣服。
- 内置别名表由 `tools/fix_default_aliases.py` 生成（wiki + 例外表）。
- 同名从者（不同职阶/泳装）默认别名按图鉴编号归位（`scripts/normalize_aliases.py`）。

## 21. 设置 / 黑名单
- `fgo设置`：出图开关、画质（hd/std/lite）、推送等，按群/按人（`core/settings.py`）。
- `fgo设置抽卡记录`：控制逐抽记录的历史累积策略（`fgo_set_hist`）。
- `fgo拉黑/解黑/黑名单`：直接写 GsCore 的 SV 配置 `black_list`（`core/blacklist.py`），GsCore 在分发阶段拦截。

## 22. 反馈 `fgo问题`
- `fgo问题 <模块> <描述>` → `data/FGOUID/feedback.jsonl`（append-only）；`fgo问题列表` 倒序看最近。

## 23. 今日老婆/老公
- 确定性：`sha1(user_id + 日期 + 盐)` 对候选池取模；同人同天同一人。排除不可获得剧情从者。

## 24. 日历/公告
- `fgo日历`：`news` 表 + 活动/卡池时间轴。
- 维护推送：官网公告抓取（`core/news.py`）+ `news_card.py`。
- `fgo公告测试` / `推送测试`：手动发一条公告推送用于检查渲染/推送链路（`fgo_notice_test`）。

## 25. 帮助/测试/诊断
- `fgo帮助`：指令说明卡（`core/help_card.py`，模型与渲染分离）。
- `fgo测试`：链路自检。
- `fgo诊断`：数据版本/素材缓存/渲染可用性/当前账号（只读、不联网）。

## 26. 数据库表与口径（`data/fgo.db`）

| 表 | 内容 | 生成方 |
|---|---|---|
| `servant_entities` | 从者主数据（单行，含 `cn_released` 进度、gacha 类别）| `tools/sync_from_wiki.py` |
| `servant_card_entities` | 从者卡模型（zlib JSON，含技能/宝具/形态；单行 `current_data`/`latest_data`）| `tools/sync_cards_all.py`（玛修手工模型从 `data/manual_servant_cards.json` 注入）|
| `servant_cno` | 图鉴编号↔内部 id（CN+JP）| `tools/sync_servant_cno.py` |
| `craft_essences` / `ce_details` | 概念礼装（同 ID 单行：`name`/`name_jp`/`cn_released`）| `sync_from_wiki` / `sync_ce` |
| `mystic_codes` | 御主礼装 | `sync_mystic` |
| `events` / `gacha` / `gacha_names` | 活动/卡池 | wiki + `sync_gacha` |
| `bond_bonus` / `bond_bonus_svt` | 羁绊加成礼装/名单 | `sync_bond_bonus*` |
| `svt_ascension` | 按灵基的阵营/属性/特性 | `sync_ascension` |
| `aliases` | 别名（内置+默认）| `fix_default_aliases` |

**五星口径**：`region='CN' AND rarity=5 AND gacha NOT IN ('不可获得','enemyCollectionDetail')`（2026-12 = 185）。
**图鉴口径**：不剔除不可获得（图鉴里它们是灰格「不可获得」）。

## 27. 渲染与缓存
- `core/render.py`：pytakumi（HTML/CSS → Skia），不启浏览器。
- 画质：`hd`=dpr2 PNG / `std`=dpr2 WebP / `lite`=1.5x WebP。
- 缓存：HTML 哈希 → `data/FGOUID/cards/<前缀>_<hash>.img`；改模板要清。
- 大图保护：图鉴 ≥100 项、阵容 ≥6 队、全部记录 ≥80 骑 → 自动 WebP（避免 base64 截断）。
- 素材：立绘/头像走 `static.atlasacademy.io` 按需拉取并缓存（`core/card.py::fetch`）。

## 29. 数据进度切换（国服已实装 / 最新）

- **需求**：同一个从者能按「国服已实装 / 最新（日服）」展示（日服已开强化时数值/文本不同）。
- **实现**：
  - wiki 产出 `data/servant_cards.json`（一项含 CN/JP 两投影，双语/进度在 canonical MD）；
  - FGOUID `sync_cards_all.py` 写单行 `servant_card_entities(current_data, latest_data)`；
  - `load_card_model(id, region)` 按进度取模型（`国服`→current，`最新`→latest，缺一边互相回退）；
  - 设置：`fgo设置 数据进度 国服|最新`（默认国服）；
  - 临时覆盖：`fgo摩根 最新` / `fgo从者 摩根 最新`（只影响这一次）。
- **范围**：只影响从者卡；图鉴、档案、抽卡记录、羁绊等仍是国服账号口径。
- **坑**：JP 卡是日文原文；`lang` 设置（名称语言）与 `region`（数据区服）是两件事。

## 30. 待强化 / 强化详情

- **需求**：列出「日服已开强化本、国服还没开」的从者；按名称/别名查强化细则。
- **实现**：
  - wiki `scripts/gen_strengthenings.py` 对比 CN/JP raw 的 `priority/condQuestId` →
    `data/strengthenings.json`（49 位 / 49 条：技能 43、宝具 6）；
  - FGOUID `sync_strengthenings.py` → `svt_strengthening` 表；
  - `fgo待强化`：头像墙卡（按职阶分组，**组内按强化时间正序**，每格显示开放日期；
    头像左上角职阶图标按稀有度金银铜——规则见 `CARD-STYLE.md`）；
  - `fgo强化 <名>`：技能/宝具、国服当前效果、日服强化后效果、强化本（名称 + 开放日期）。
- **判定口径**：同一技能/宝具在日服有更高 `priority` 的版本 = 日服已强化；国服没有该版本 = 待强化。
- **坑**：强化本 ID 在国服 `quest_names` 里可能还没有名称，此时显示 `#id`。

## 28. 已知坑速查

1. 指令前缀匹配：更长的指令先注册，否则被截断。
2. `fgo 从者 xxx` 空格写法 → 空格分发层；不要依赖 `on_command` 自动去空格。
3. 套号在别名捷径里丢失过 → 传 `set_no`。
4. 图鉴分母/档案分母口径不同，别混用。
5. 抽卡记录：来源判定优先级、自选时间窗、福袋 11 抽限容、数量取 NP 兜底。
6. 羁绊户口：多灵基逐档匹配取并集；名单兜底不能放进每一档。
7. 全量重建不会破坏玛修手工卡：`sync_cards_all` 从 `data/manual_servant_cards.json` 注入。
8. 每日同步：cron 无代理会挂死；无新增时跳过；失败回滚。
9. 大图 base64 截断 → WebP 保护；清缓存要清 `cards/*.img`。
10. 数据源更新滞后 → 新从者/新礼装要跑 daily sync 或手工定向补录。

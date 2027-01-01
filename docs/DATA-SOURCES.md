# FGOUID 数据来源地图（按功能维度）

> 目的：把「这张卡上的每个数字/每张图从哪来」讲清楚，避免出现「同一数据两个来源、改一个忘一个」。
> 与 `DATA-RULES.md`（字段口径）、`FEATURES.md`（功能规格）配合看。

## 〇、模块 ↔ 功能 ↔ 数据来源（权威）

**只有 3 个模块读登录快照**；其他功能不要因为“看起来像个人数据”就算进来。

| 模块 | 对应功能 | 数据来源 |
|---|---|---|
| 个人数据 `profile` | `fgo档案`（`fgo我的档案`）、`fgo周常`（`fgo日常`）、`fgo我的硬币`、`fgo我的图鉴`、`fgo我的羁绊`、`fgo我的通关`（`我的副本`/`我的free本`） | 登录快照 + `fgo.db` 索引 |
| 抽卡记录 `gacha-history` | `fgo抽卡记录`、`fgo全部抽卡记录`、`fgo时间轴`（`fgo抽卡时间轴`）、`fgo抽卡排行`（`fgo抽卡群排行`） | 登录快照 + 逐抽历史 + 卡池表（排行另有群 `coreuser` 与 QQ 头像） |
| 数据汇总 `summary` | `fgo旅程记录`、`fgo年终总结` | 登录快照 + 抽卡记录 + 个人数据 |
| 礼装羁绊加成 `bond-bonus` | `fgo羁绊加成`、`fgo羁绊户口` | **公共 wiki**，不读快照 |
| wiki 数据 `wiki-data` | `fgo从者`、`fgo礼装`、`fgo御主衣服`、`fgo待强化`、`fgo强化`、`fgo羁绊礼装`、`fgo特性`、`fgo从者特性 [职阶]`、`fgo特攻`、`fgo从者特攻 <类别> [职阶]`、`fgo从者特攻对象 <从者> [类别]` | **公共 wiki/Atlas CDN**，不读快照 |
| Chaldea 阵容 `chaldea` | `fgo阵容`（`fgo配队`/`fgo队伍`）、`fgo阵容配置`、`fgo阵容敌方配置`、`N操作` | **Chaldea / Atlas / 本地 fgo-wiki**，不读快照（页脚按卡固定，见 CARD-STYLE §〇） |

> 记忆点：`fgo羁绊户口`、`fgo待强化` 是公共 wiki；`fgo阵容` 是 Chaldea。
> 只有个人数据、抽卡记录、数据汇总这 3 个模块需要“数据截至”。

## 一、来源总览（9 类）

| 代号 | 来源 | 提供什么 | 什么时候连 |
|---|---|---|---|
| **快照** | 游戏登录快照（B站 SDK + 国服游戏服）| 账号数据：从者/图鉴/礼装/御主礼装/抽卡记录/羁绊/道具/任务/硬币 | 用户 `fgo登录` / `fgo刷新` 时 |
| **wiki** | fgo-wiki 本地仓库（数据落地层，由 Atlas + Mooncell 生成 MD/raw）| 从者/礼装/活动/卡池/羁绊礼装/别名/道具名 | 每日 20:00 fgo-wiki `scripts/daily_sync.py`（提交/推送 `main`）；FGOUID 20:30 落库 |
| **Atlas-构建** | `api.atlasacademy.io`（仅 fgo-wiki 构建期直连）| wiki 的从者/礼装/图鉴/卡池/关卡/商店等 raw 与契约输入 | fgo-wiki 构建/补数据时（FGOUID 构建期不直连） |
| **Atlas-CDN** | `static.atlasacademy.io`（运行时）| 头像、立绘、技能图标、宝具卡面、礼装图、御主礼装图、职阶图标、道具图标 | 渲染卡片时按需 |
| **jsdelivr** | `cdn.jsdelivr.net/gh/karl2829/fgo-images`（运行时）| 卡池横幅（普通职阶图标已统一为本地 `assets/cls_*`，不再远程拉金色职阶图） | 渲染卡片时按需 |
| **Mooncell** | Mooncell 图鉴（经 fgo-wiki 落地）| 卡池名/UP 名单/礼装获取途径/活动/关卡/任务名 | 每日同步时（wiki 侧）|
| **Chaldea** | `api.chaldea.center` / `api.atlas.chaldea.center`（运行时）| 玩家共享阵容、关卡/活动结构 | `fgo阵容` 时 |
| **官网** | `api.biligame.com/news`（运行时仅维护订阅扫描）| 维护公告订阅推送 → 本地 `fgouid.db.news`；展示用活动/卡池/公告由 wiki `data/official_announcements.json` 落库 | 有订阅时 8–22 点整点 / `fgo公告测试` 手动 |
| **本地/人工** | `assets/`、`card/assets/`、`overrides/*.json`、`user_aliases.json` | 小图标、人工修正、别名 | 常驻 |

> 运行时可直接访问的外部来源仅限 `ARCHITECTURE.md` §3.1 的例外清单：账号登录快照、Chaldea、维护公告订阅扫描、卡片素材 CDN。其余展示用结构化数据从本地 `fgo.db` 读取。

## 二、运行时数据流

```
fgo登录 / fgo刷新
   └─ 游戏快照 → data/FGOUID/users/<region>/<uid>.json.gz   （model + meta，唯一账号数据源）
fgo<功能>
   ├─ 读 users/<region>/<uid>.json.gz（账号相关）
   ├─ 读运行时 fgo.db（GsCore 数据目录；从者/礼装/活动/卡池/羁绊…）
   ├─ 按需拉素材 CDN（static.atlasacademy.io / jsdelivr / hdslb / QQ 头像）
   ├─ fgo阵容 按需请求 Chaldea
   └─ 维护公告订阅（有订阅时整点）→ 扫官网写 fgouid.db.news（只推维护，不回写 wiki）
```

**运行时公共数据**：阵容/操作/关卡配置会按需请求 Chaldea/Atlas 接口（关卡 phase、item 元数据、敌方/技能等）；其余结构化数据来自本地 `fgo.db` 和用户档。官网公告的展示数据来自本地 `fgo.db` 的 `official_events` / `official_gacha`（wiki 契约落库）；`fgouid.db.news` 只服务维护公告订阅推送。运行时例外以 [`ARCHITECTURE.md`](ARCHITECTURE.md) §3.1 为准。

## 三、按功能维度：数据来源

### 3.1 从者卡 `fgo从者`
| 数据 | 来源 | 落点 |
|---|---|---|
| 名称/职阶/星级/COST/属性/阵营/性别/特性/ATK/HP | wiki 从者 MD（Atlas CN/JP）| `servant_entities` |
| 技能/宝具/充能/升级数值/灵基形态/多套 | wiki 从者 MD（wiki `scripts/servant_card_parser.py` 解析，Atlas CN）| `servant_card_entities`（zlib JSON）|
| 追加技能 5 条（名称/描述/图标/Lv.1~10 数值）| wiki raw `appendPassive` → wiki `scripts/servant_card_parser.py` → `data/servant_cards.json` | `servant_card_entities.append_skills` |
| 立绘 / 宝具卡面 / 技能图标 | Atlas CDN（**JP 原版优先，CN 兜底**）：`CharaGraph/{id}/…`、`Servants/Commands/{id}/…`、`SkillIcons/…` | `data/FGOUID/art_v2/`（LRU 1200MB）|
| 指令卡/星级/徽标 | 本地 `card/assets/`（随包）| 无 |
| 职阶图标 | 本地 `assets/cls_*`（`tools/make_class_icons.py` 映射**解包 `DownloadClassIconsAtlas` 切片**生成，15 职阶 × 3 档）| 无 |
| 别名命中 | `aliases`（wiki alias_map + 内置例外）| DB |

### 3.2 礼装卡 `fgo礼装`
| 数据 | 来源 | 落点 |
|---|---|---|
| 名称/星级/COST/类型/一行效果 | wiki 礼装 MD | `craft_essences` |
| 立绘/图标/等级/效果明细/解说/获取途径 | wiki raw（Atlas nice_equip，**卡面存 JP 原版路径**）+ Mooncell 获取途径快照 `raw/acquisition/ces.json` | `ce_details` |
| 方脸头像 | Atlas CDN `Faces/f_{id}0.png`（JP 优先，CN 兜底）| `art_v2/` 缓存 |

### 3.3 御主礼装 `fgo御主衣服`
| 数据 | 来源 | 落点 |
|---|---|---|
| 名称/技能/冷却/解说 | wiki 御主礼装 MD（Atlas `nice/CN/MC/{id}`）| `mystic_codes` |
| 衣服图/模型图 | `extraAssets` 里的 URL（Atlas CDN）| `art/` 缓存 |

### 3.4 图鉴 `fgo我的图鉴`
| 数据 | 来源 |
|---|---|
| 五星/四星全量 + 图鉴编号 + 获取类别 | `servant_entities` + `servant_cno`（wiki/Atlas basic_servant）|
| 持有数量 | 用户档 `meta.coll_raw` / `meta.usv_raw`（游戏快照）|
| 头像 | Atlas CDN `Faces/f_{id}0.png` |
| 身份条 | `model.name` / `userGame.userId` / `model.push`（中意从者头像；无则 `model.gender` 主角头像兜底）|

### 3.5 个人数据：档案 / 周常 / 硬币 / 通关 `fgo档案` / `fgo周常` / `fgo我的硬币` / `fgo我的通关`
| 数据 | 来源 |
|---|---|
| 御主名/等级/ID/连续登录/御主礼装 | 游戏快照（`model` 基础字段）|
| 总抽数/福袋次数/五星数/出货率/评级 | 快照 + `gacha_names`（类型/开池时间）+ 年度快照 |
| 五星图鉴分母 | `servant_entities`（口径见 FEATURES 第 8 节）|
| 周常/月常/礼物箱/圣杯铸造/职阶星图 | 游戏快照 `meta.daily`（`fgo周常`）|
| 从者币 | 游戏快照硬币字段（`fgo我的硬币`）|
| 我的通关（前 20）| 登录快照 `userQuest` 同步落 `meta.quest_clear`（只存 id/次数）+ `quest_names`（名称/类型/章节）|
| 身份条 | `model.name` / `userGame.userId` / `model.push`（中意从者头像；无则 `model.gender` 主角头像兜底）|

### 3.6 抽卡记录（当年 / 全部 / 时间轴）
| 数据 | 来源 |
|---|---|
| 每只五星的获得时间/数量/宝具等级 | 用户档 `meta.usv_raw`（获得/副本）+ `meta.coll_raw`（首次遭遇、累计次数）+ `hist`（60 天逐抽）|
| 时间轴·近一年新增图鉴 | `model`/`meta.prev_model` 的 `grid_year` 中 `from=coll` 的首次获得条目（`svt_id` 全窗口去重；旧档缺 `from` 时退回按月不重复）|
| 卡池名/类型/开池时间/UP 名单 | `gacha_names`（wiki Mooncell 卡池一览 + Atlas 回填 featured）|
| 福袋判定 | `gacha_names.gacha_type = chargeStone` |
| 自选/赠送判定 | 规则在 `FEATURES.md` 9.4；人工配置 `overrides/year_pick.json` |
| 人工修正 | `overrides/year_record.json` |
| 头像 | Atlas CDN Faces |

### 3.6A 抽卡群排行 `fgo抽卡排行` / `fgo抽卡群排行`
| 数据 | 来源 |
|---|---|
| 本群成员 QQ → QQ 昵称 | GsCore `coreuser`（在该群发过言的用户，由 `_group_members` 读取；插件不另存群成员）|
| 入榜数值（总抽数/出货率/平均/五星总数/UID） | 已落盘汇总档 `model`（`draws/rate/avg/coll_five/friend_code`）；不读逐抽、不重新同步 |
| 群头像 | QQ 动态群头像 `https://p.qlogo.cn/gh/<gid>/<gid>/640`（失败回退 `/100`）；按群号缓存 `art/group_<gid>.png`；取不到回退随包 `assets/emblem.png` 迦勒底纹章 |
| QQ 头像 | `https://q1.qlogo.cn/g?b=qq&nk=<qq>&s=100`；失败用昵称首字占位（`art/qq_<qq>.png` 缓存）|
| 排行卡背景/徽章 | 随包本地素材：`assets/gacha_rank_bg_ou.png` / `gacha_rank_bg_fei.png`（欧/非，OpenRouter+PIL 制作）、`assets/rank_1~3.png`；非背景幻想气泡内已嵌入 Atlas 官方图标 `JP/Faces/f_1065001.png`（领主洛格雷斯第 2 阶段） |
| 评级色 | 统一 `core/rating.py`（迦勒底欧皇 `#C49435` / 异闻带欧皇 `#F5D466` 等）|

### 3.6B 数据汇总：旅程 / 年终总结
| 数据 | 来源 |
|---|---|
| 旅程：启程/登录/从者数/持有/主线/冠位 | 登录快照 `model` / `meta`（由 `journey.py` 同步时算）|
| 年终：年度抽数/五星/福袋/自选/最欧最非 | 登录快照 + 抽卡记录 + `meta.prev_model` |
| 头像/章节/职阶图标 | Atlas CDN + `quest_names`/`servant_entities` |

### 3.7 我的羁绊 `fgo我的羁绊`（个人数据）
| 数据 | 来源 |
|---|---|
| 我的羁绊等级 | 用户档 `meta.bonds`（游戏快照）|
| 头像/职阶图标 | Atlas CDN Faces / 本地职阶图标 |

### 3.7A 羁绊户口 / 羁绊加成 / 羁绊礼装（公共 wiki，不读个人快照）
| 数据 | 来源 |
|---|---|
| 从者特性/阵营/属性/性别/职阶 | `servant_entities`（wiki）+ `svt_forms`（战斗形象：阶段/灵衣；`svt_ascension` 兼容旧查询）|
| 礼装条件文本/服务器/达标名单 | `bond_bonus`（wiki 羁绊礼装 MD）+ `bond_bonus_svt`（Mooncell 特性页 + Atlas CN 校验）|
| 从者↔羁绊礼装 | `bond_ce`（wiki）|
| 头像（日服从者）| Atlas JP Faces `Faces/f_{id}0.png` |

### 3.7B 素材掉落 / 刷本推荐（公共 wiki，不读个人快照）
| 数据 | 来源 |
|---|---|
| 素材名称/类型/图标/可刷取/排序元数据 | fgo-wiki `data/material_drops.json`（Atlas CN `nice_item` 优先；CN 无此物品时回退 JP 名；`farmable` 由是否出现在收录副本掉落计算；`background/drop_priority/priority` 取首选道具源的 `background/dropPriority/priority`，供与 `fgo阵容配置` 相同的掉落展示排序）→ `item_names` |
| 素材→常驻/近一年活动副本掉落/期望/样本/敌人简略/地点 | fgo-wiki `data/material_drops.json`（Atlas JP nice phase：普通 `free`、白纸化 war 401 `afterClear=repeatLast`、常驻冠位戴冠战 `冠位研鑽戦` 永久版本、**日服最近一年（含当前/未来）限时活动本** `event`（带 `event_name_jp`/`event_start_at`/`event_end_at`）；`enemies` 取 `stages[].enemies[].svt.name`+`hp`；`recommend_lv` 取 nice phase `recommendLv`（JP 原文）；`spot_cn` 来自 Atlas CN `nice_war` spots，白纸化/戴冠战补齐地图坐标）+ `quest_names`（CN 关卡名/章节）→ `material_drop_quests(category,spot_cn,enemies,...)` |
| 掉落口径 | `expected_per_run = dropExpected × num`；`AP/个 = consume / expected_per_run`；白纸化/常驻冠位戴冠战另耗风暴罐×1（`consume_type=apAndItem`，卡片显示）；只按样本 `runs` 参考，非官方概率；只查询 `farmable=1` 的素材，圣晶石/圣杯/传承结晶等拒绝查询；`活动`查日服最近一年（含当前/未来）限时活动（按生成时刻 365 天滚动，不收录更早历史活动），`全部`常驻+活动；活动卡显示活动名与 JP 起止日期并标注「日服近一年活动参考 · 国服未来一年参考 · 非国服当前活动」 |
| 卡片简略信息 | 面板化排版：大号副本名+类别（自由本/白纸化/常驻戴冠战/活动）+ 推荐等级徽标（`recommend_lv`）+ 章节/`spot_cn` 地图地点 + 活动名/JP 起止日期 + AP/个；敌人独立区块逐面显示 `第N面`（左侧 `敌人配置` 标签），每个敌人单独显示名称+HP（JP 原文，不合并 ×N、不写面数/怪数汇总）；其他掉落独立一行，带素材小图标+CN 名（图标取 `item_names.icon`，skillLvUp/tdLvUp，排除 QP，最多 6 种；**排序与 `fgo阵容配置` 相同：特殊道具→金/银/铜材料→秘石/魔石/辉石→金/银棋子→狗粮→其他→量子，同类按 dropPriority/priority 降序**；拉取失败自动无图标降级）|

### 3.7C 从者素材需求（公共 wiki；个人版另读登录快照）
| 数据 | 来源 |
|---|---|
| 灵基再临/技能强化/追加技能强化阶段、QP、单技能/追加数 | fgo-wiki `data/servant_materials.json`（raw `ascensionMaterials` / `skillMaterials` / `appendSkillMaterials` 逐字段 CN 优先、缺项 JP 回退）→ `servant_materials`（`tools/sync_servant_materials.py`）|
| 素材名称/图标/排序 | `item_names`（CN 名优先、JP 兜底；优先级 `priority`；QP 用 id 1）→ `core/servant_material.py` 模型 |
| 个人持有（仅 `fgo从者素材规划`）| 登录快照 `meta.items_raw` + `model.base.qp`；未绑定或旧档缺 `items_raw` 回退公共版并提示（`profile` 模块）|

### 3.7D 抽卡期望（公共 wiki，不读个人快照）
| 数据 | 来源 |
|---|---|
| 全局单 UP 概率、330 抽保底、10 连=11 抽、福袋/友情点规则 | fgo-wiki `data/gacha_probability.json`（人工维护的全局版本级规则，带 `sources`/`verified_at`；见 `rules/gacha_probability.md`）→ `gacha_probability`（`tools/sync_gacha_probability.py`，单行 JSON）|
| 5★ 1~6 份 / 四星 1~10 份概率分位、100%、期望抽数、全十连期望圣晶石 | `core/gacha_expectation.py` 按 `gacha_probability.data` 的 `pickup_rates.servant.<5|4>.1`、`pity.threshold_summons`、`summon.ten_pull` 计算；运行期只读 DB，不读登录快照、不直连 wiki/外网 |
| 展示 | `core/gacha_expectation_card.py` + `templates/gacha_expectation_card.html`（11 列网格表，页脚 `fgo-wiki`）；图片关闭/失败回落 `format_text` |

### 3.8 阵容 / 关卡配置 / 操作（Chaldea + Atlas + fgo-wiki，不读个人快照）
| 数据 | 来源 |
|---|---|
| 玩家共享阵容、队伍 actions | Chaldea：`api.chaldea.center/api/v1/teams/`（关卡结构走 `api.atlas.chaldea.center`） |
| 关卡 phase、敌方、掉落、编队限制、通关奖励 | Atlas Academy API：`/nice/JP/quest/{id}/{phase}`、item 元数据 `/nice/JP/item/{id}` |
| 物品名、特性译名、本地从者/技能元数据 | fgo-wiki（经每日同步落 `fgo.db`：`item_names`/`trait_entities`/`servant_card_entities`）；`item_names` 现由素材掉落契约同步（CN 名优先） |
| 从者头像/礼装头像/御主礼装图标/职阶图标/敌方头像 | Atlas CDN（Faces/Enemys/CharaGraph/MysticCode/ClassIcons）+ 本地 `assets/cls_*` / `card/assets` |
| 礼装名 | `ce_names`（fgo-wiki 同步） |

**页脚来源固定**（CARD-STYLE §〇）：阵容卡=`Chaldea`；关卡配置卡=`fgo-wiki・Atlas Academy API`；操作卡=`Chaldea・fgo-wiki・Atlas Academy API`。多来源必须全部列出并用 `・` 连接，不得加括号说明。

### 3.9 活动 / 卡池 / 日历 / 公告
| 数据 | 来源 |
|---|---|
| 活动名称/时间/类型/横幅 | wiki `data/official_announcements.json`（官网公告，最近一年）→ `official_events`（含 `kind=event/maint`）|
| 卡池名称/时间/类型/横幅 | wiki `data/official_announcements.json` → `official_gacha` |
| 日历 | `official_events` + `official_gacha` 的时间轴（活动 + 维护泳道）|
| 维护公告订阅 / `fgo公告测试` | FGOUID 运行时 `core/news.py` 抓 `api.biligame.com/news` → `fgouid.db.news`；只用于订阅推送，不写 `fgo.db`、不回写 wiki |

### 3.10 硬币 / 日常
| 数据 | 来源 |
|---|---|
| 从者币数量/未换 | 游戏快照 `meta.coins`（`userSvt` 硬币字段）|
| 圣杯/礼物箱/星图/任务 | 游戏快照（`model` 内字段）|
| 周常/月常任务名 | `weekly_sets`（历史表，当前流水线不更新；运行时按最近真实周每 7 天 id+1 推算当前周，见风险 7.4）|
| 道具图标 | Atlas CDN `Items/{id}.png` |

### 3.11 别名 / 今日老婆
| 数据 | 来源 |
|---|---|
| 内置别名 | wiki `data/alias_map.json` + wiki `data/alias_exceptions.json`（由 `overrides/alias_exceptions.json` 生成）→ `aliases` |
| 用户自定义别名 | `data/FGOUID/user_aliases.json`（机器人共用）|
| 今日老婆候选 + 立绘 | `servant_entities` / `servant_card_entities.art_url`（Atlas CDN 立绘）|

### 3.12 帮助 / 测试 / 诊断
| 数据 | 来源 |
|---|---|
| 帮助文案 | `core/help_card.py` 写死 + 本地素材 |
| 诊断 | `data/fgo.db` 版本、`data/FGOUID/art_v2` 缓存、渲染可用性、当前绑定（不联网）|

### 3.13 旅程记录 `fgo旅程记录`
| 数据 | 来源 |
|---|---|
| 启程日 / 累计登录 / 连续登录 / 等级 / 圣晶石 / 中意从者 / 玩家性别（`genderType`→`model.gender`） | 游戏快照 `userGame` + `userLogin`；无中意从者时按性别用主角头像兜底 |
| 持有 / 百级 / 五星 | `userSvt` 去重（`servant_entities` 判真实从者；保管室不重复计）|
| 十牵绊 | `meta.bonds`（`friendshipRank >= 10`）|
| 羁绊上限 | `meta.bonds_exceed`（`userSvtCollection.friendshipExceedCount`；普通 `min(16, 10 + 次数)`，玛修 `min(16, 5 + 次数)`）|
| 主线「当前通关至」 | `userQuest.clearNum` + `quest_names`（同步时算）|
| 冠位编队 | `userSvtGrand`（模型 `grand`）|
| 头像 / 职阶图标 | Atlas CDN Faces / 本地 `cls_*.png` |

### 3.14 特性 / 特攻

| 数据 | 来源 |
|---|---|
| 特性索引 / 成员 / 别名 / 计数 | **wiki `data/traits.json`**（由 `raw/servants` traits + Mooncell 显式补充生成；含 `混沌`、`中庸`）→ `trait_entities`（计数摘要 `trait_meta`）|
| 特攻从者 / 目标组 / 命中名单 / 多重、万物标记 | **wiki `data/tokou.json`**（由 raw 技能/职阶技能/宝具的 `functions` 生成；万物特攻见 `overrides/tokou_universal.json`）→ `tokou_entities` / `tokou_targets` |
| 特性/特攻卡片 | `trait_entities` / `tokou_entities` / `tokou_targets`；目标从者头像 = Atlas Faces；不读登录快照 |

## 四、图片素材清单

| 素材 | URL 模板 | 使用方 | 缓存 |
|---|---|---|---|
| 从者方头像 | `static.atlasacademy.io/{CN\|JP}/Faces/f_{id}0.png` | 图鉴/记录/档案/羁绊/硬币/别名/阵容 | `art/` |
| 从者立绘 | `CharaGraph/{id}/{file}`（wiki 生成契约时写入 `art_url/art_urls`）| 从者卡/今日老婆/阵容 | `art/` |
| 宝具卡面 | `Servants/Commands/{id}/card_servant_np*.png` | 从者卡 | `art/` |
| 技能图标 | `SkillIcons/{icon}.png`（CN 缺→JP）| 从者卡/御主礼装 | `art/` |
| 指令卡图标 | 本地 `card/assets/` | 从者卡/礼装卡 | 随包 |
| 职阶图标（金/银/铜）| 本地 `assets/cls_<class>{,_silver,_bronze}.png`（官方菱形徽章；`core/class_icons.py` 统一映射/兜底）| 从者卡/记录/档案/我的从者/硬币/阵容/关卡配置 | 随包 |
| 礼装方脸 | `Faces/f_{id}0.png` | 礼装卡/羁绊/阵容 | `art/` |
| 礼装立绘 | `ce_details.art_url`（from `extraAssets.charaGraph`）| 礼装卡 | `art/` |
| 御主礼装图 | `MysticCode/{id}.png` | 御主衣服/阵容 | `art/` |
| 活动横幅 | Atlas `Banner/event_war_*.png` | 活动/日历 | 直接 URL |
| 卡池横幅 | jsdelivr fgo-images | 卡池/日历 | 直接 URL |
| 道具图标 | `Items/{id}.png` | 日常/档案 | `art/` |
| 星星/徽标/指令卡 | 本地 `card/assets/` | 多张卡 | 随包 |
| 主角头像兜底 | 本地 `assets/master_face_equip00001.png` / `master_face_equip00002.png`（Atlas `MasterFace`，来自 fgo-wiki `assets/masters/`）| 御主身份条/档案/记录/时间轴/旅程 | 随包 |
| 公告图 | 官网返回图片 | 公告卡 | 直接 URL |

**缓存**：大图在 `data/FGOUID/art_v2/`（LRU，默认 1200MB，`FGOUID_ART_CACHE_MB` 可调）；JP 优先、CN 兜底。
卡片图在 `data/FGOUID/cards/*.img`（HTML 哈希）。

## 五、数据库表来源清单（`data/fgo.db`）

| 表 | 来源 | 生成方 |
|---|---|---|
| `servant_entities` | **wiki `data/servants_base.json`**（canonical MD 解析、别名已过滤、单行 + `cn_released`；含国服/日服首次可获得日期与资料最近更新时间）| `tools/sync_from_wiki.py` |
| `servant_card_entities` | **wiki `data/servant_cards.json`**（CN/JP 两投影；JP-only 可选 `CN_TL` 试译投影；单行 `current_data`/`latest_data`；含 `art_urls` 与特殊从者 `skill_modules`/`np_variants`）| `tools/sync_cards_all.py`（旧 `sync_cards*.py` 仅转调）|
| `trait_entities` / `trait_meta` | **wiki `data/traits.json`**（特性索引+成员；`trait_meta` 存 counts/generated_at）| `tools/sync_traits.py` |
| `tokou_entities` / `tokou_targets` | **wiki `data/tokou.json`**（特攻从者/目标集合；含状态与条件目标）| `tools/sync_tokou.py` |
| `svt_strengthening` | **wiki `data/strengthenings.json`**（CN/JP raw 强化版本对比）| `tools/sync_strengthenings.py` |
| `servant_cno` | **wiki `data/servant_cno.json`**（原 Atlas basic_servant）| `tools/sync_servant_cno.py` |
| `craft_essences` | wiki 礼装 MD（**单行**：`name`/`name_jp`/`cn_released`/`effect`）| `sync_from_wiki` |
| `ce_details` | **wiki `data/ce_details.json`**（Atlas nice_equip **单行**：国服优先、日服补空 + Mooncell 获取途径 + MD 解说）| `tools/sync_ce.py` |
| `ce_names` | **wiki `data/ce_names.json`** | `tools/sync_ce_names.py` |
| 礼装日文名 | **wiki `data/craft_essences.json`**（canonical MD 已回填；另见 `ce_names_jp.json`）| `tools/sync_from_wiki.py` |
| `mystic_codes` | **wiki `data/mystic_codes.json`**（御主礼装 MD + raw Atlas MC）| `tools/sync_mystic.py` |
| `events` | **wiki `data/events_gacha.json`**（活动 MD + raw 横幅/改名回填）| `sync_from_wiki` |
| `gacha` / `gacha_names` | `gacha`：**wiki `data/events_gacha.json`**（卡池 MD + raw 横幅/UP 回填）；`gacha_names`：**wiki `data/gacha_ids.json`** | `sync_from_wiki` / `sync_gacha_ids` |
| `quest_names` | **wiki `data/quests.json`**（原 Atlas nice_war）| `tools/sync_quests.py` |
| `shop_names` | **wiki `data/shops.json`**（原 Atlas nice_shop）| `tools/sync_shops.py` |
| `bond_bonus` / `bond_bonus_svt` | `bond_bonus`：**wiki `data/bond_bonus.json`**（条件/达标名单契约）；`bond_bonus_svt`：**wiki `data/bond_bonus_svt.json`**（Mooncell 校订）；区服/译名：**wiki `data/ce_regions.json`** | `sync_bond_bonus` / `sync_bond_bonus_svt` / `verify_bond_bonus` |
| `bond_ce` | **wiki `data/bond_ce.json`**（原 Atlas basic_equip）| `tools/sync_bond_ce.py` |
| `svt_voice` | **wiki `data/voices.json`**（CN 优先，JP 补缺）| `tools/sync_voice.py` |
| `svt_ascension` / `svt_forms` | **wiki `data/ascension.json`**（原 Atlas nice；`forms` 含阶段/灵衣/属性覆盖）| `tools/sync_ascension.py` |
| `aliases` | wiki alias_map + 例外表 + 自定义 | `fix_default_aliases` / `aliases.py` |
| `item_names` | **wiki `data/material_drops.json`**（CN 物品名优先，JP 兜底；含 type/icon/background/priority/farmable 与起止时间 `started_at`/`ended_at`）| `tools/sync_material_drops.py` |
| `material_drop_quests` | **wiki `data/material_drops.json`**（JP 常驻自由本/白纸化/常驻戴冠战掉落样本；含 category/enemies）| `tools/sync_material_drops.py` |
| `servant_materials` | **wiki `data/servant_materials.json`**（从者三组素材阶段 + QP；逐字段 CN 优先/JP 回退；`schema_version=1`）| `tools/sync_servant_materials.py` |
| `gacha_probability` | **wiki `data/gacha_probability.json`**（全局抽卡概率/保底规则，单行 JSON；带来源与核对日期；`schema_version=2`，含 `pity.history` 三阶段历史）| `tools/sync_gacha_probability.py` |
| `weekly_sets` | 历史脚本（当前流水线未更新）| — |

## 六、请求与缓存策略

| 时机 | 会连什么 | 频率 |
|---|---|---|
| 用户 `fgo登录`/`fgo刷新` | 游戏服（topLogin + 卡池历史）| 用户触发 |
| 渲染任意卡 | 素材 CDN：Atlas CDN / jsdelivr / hdslb / QQ 头像（按缺哪张拉哪张）| 首次拉、之后缓存 |
| `fgo阵容` | Chaldea（关卡 + 共享阵容）| 用户触发（结果缓存）|
| 维护公告订阅 / `fgo公告测试` | B站官网 `api.biligame.com/news` → `fgouid.db.news` | 有订阅时 8–22 点整点；公告测试手动 |
| 每日 20:00 | fgo-wiki `scripts/daily_sync.py`：同步（Atlas/Mooncell/官网）→ 仅提交推送 `entities/data/references` 到 `main` | 每天一次 |
| 每日 20:30 | FGOUID `tools/daily_sync.py`：只读已发布 `main` → 落库 → GitHub Release + 运行时 DB | 每天一次 |

运行时**不访问** `api.atlasacademy.io` 的结构化接口；展示用结构化数据全部来自本地 `fgo.db`，运行时仅上表列出的例外允许直连（边界见 [`ARCHITECTURE.md`](ARCHITECTURE.md) §3.1）。

构建期数据同步链（`tools/sync_*.py`、`tools/sync_all.py` 及 `tools/*.sh`）不直连 Atlas/Mooncell/官网等外部数据源（`tests/test_data_contract.py` 门禁）；发布、部署、登录等运维 CLI 属于人工入口。FGOUID 构建期只读 fgo-wiki 仓库：机器契约是 `data/*.json`。第 4 项阶段 A/B 已将语音/羁绊加成/羁绊礼装反查/旧活动卡池/卡片 art_urls/特殊卡模组/基础从者/礼装/御主礼装全部收口为 data 契约（见 `docs/modules/wiki-data.md`）；APK 素材生成显式通过 `FGO_APK_SLICES` 读取解包切片，不依赖 wiki raw 路径。

## 七、风险与建议

1. **同一数据多来源**：
   - 卡池名/UP 名单：Mooncell（wiki 卡池 MD）与 Atlas `featuredSvtIds` 两条链，最终以 `gacha_names.featured` 为准；
     官方/Atlas 都没名单的池用 `overrides/gacha_featured.json` 手工补（年度记录与最近抽卡记录共用）。
   - 从者中文名：国服已实装用 Atlas CN 名称（wiki MD）；日服独有从者使用 fgo-wiki 中文试译（人工覆盖/记忆库/离线 AI 缓存，随 wiki `CN_TL` 契约同步），卡片标「日服试译 · 非官方」，官方 CN 实装后自动切换。
2. **截图类快照可能滞后**：礼装获取途径来自 Mooncell 快照 `raw/acquisition/ces.json`，礼装新出时可能缺。
3. **CDN 依赖**：头像/立绘全在 `static.atlasacademy.io`，抽风时卡片会黑块（已做 LRU + 预热 + 失败退本地图标）。
4. **历史表**：`weekly_sets` 当前没有同步工具（`daily` 用它，运行时对 2038 占位周按最近真实周每 7 天 id+1 推算当前周，并校验快照完成状态）；需要时补 `tools/sync_items.py`；`item_names` 已改由 `sync_material_drops.py` 从素材掉落契约同步（CN 优先）。
5. **日服数据**：从者/头像走 Atlas JP；日服专属从者在羁绊户口里单独标「日」。
6. **Chaldea 是社区接口**：偶尔超时，阵容卡已有超时提示。
7. **官网公告双轨**：展示用活动/卡池/维护数据由 wiki `data/official_announcements.json` 落库；维护公告订阅推送仍由 FGOUID 运行时扫官网并写 `fgouid.db.news`，只推维护、不写 `fgo.db`、不回写 wiki（见 `ARCHITECTURE.md` §3.1）。
8. **新增数据源时**：先在本表登记来源和落库位置，再写 `tools/sync_<名>.py` 并登记到 `tools/sync_all.py` 的 STEPS；
   纯人工数据放 `overrides/`，不要手改 `data/fgo.db`。

## 四、图片素材来源规则（2026-12-15 定版）

### 4.1 随包本地素材（不联网，改了要重新部署）

| 用途 | 路径 | 来源 |
|---|---|---|
| 星级（1★~5★ 整条） | `assets/star1.png`~`star5.png` + `card/assets/star*.png` | 解包 `CommonUIAtlas` 的 单星/★★/★★★/★★★★/★★★★★ 切片；3★ 染银、1★/2★ 染铜、4★/5★ 原始金 |
| 职阶图标（全卡统一） | 根 `assets/cls_<class>{,_silver,_bronze}.png` + `assets/cls_unknown.png` | 统一为解包 `DownloadClassIconsAtlas` 切片（82×82，15 职阶金/银/铜齐全，`tools/make_class_icons.py` 放大为 176×176；**素材规则：优先解包，缺切片列清单提醒维护者补充，不静默用 CDN/fgo-wiki 转绘**）；`cls_unknown` 暂为问号占位（解包无 unknown 切片，待补充）；`Beast*` → `beast`、`loreGrandCaster` → `caster`、U-奥尔加玛丽/UnBeast/未知 → `cls_unknown`，映射只在 `core/class_icons.py` 维护 |
| 冠位卡用图标 | `assets/grand/bond_ce.png`、`assets/grand/ce_mb_star.png` | 解包 `CommonUIAtlas`（羁绊礼装圆章、满破星 `icon_star_small_gold`） |
| 指令卡（从者卡） | `card/assets/card_Q.png` / `card_A.png` / `card_B.png` | 现有英文版（Quick/Arts/Buster）；**中文版已拼好放在 `assets/cards/cmd_*.png`**，要换随时可换 |
| 指令卡 / 宝具卡 / 暴击卡（通用，正方形 270×270） | `assets/cards/cmd_*.png`、`crit_*.png`、`np_*.png`（各红/蓝/绿 3 张） | **三层**：解包 `CommandAtlas` 卡底 + 颜色图标（`ef_cardsealed_burst` / `ef_star_burst_blue` / `ef_ring_green_slash`）+ 自绘文字（`tools/make_card_assets.py`，字体栈同卡片标题：本地商业字体 > Noto Serif SC Black）|

### 4.2 远程（Atlas API，首次下载后缓存到 `art_v2/`）

| 用途 | URL 模板 |
|---|---|
| 从者头像 | `JP/Faces/f_{sid}0.png` |
| 从者立绘（窄立绘，冠位卡） | `JP/NarrowFigure/{id}/{id}@0.png`（缺失回退全身立绘 `CharaGraph b@2` → `a@1`） |
| 礼装图标（礼装行/礼装卡） | `JP/EquipFaces/f_{ceId}0.png`（横图 150×68，**不要**用 `CharaGraph` 竖图裁宽条） |
| 技能图标 | `JP/SkillIcons/...` |
| 御主礼装 | `JP/MysticCode/{id}.png` |

### 4.3 硬规则（踩过的坑）

1. **不要再按「快照有没有某字段」切换图源**：礼装行曾因新快照有 `art` 字段走竖图、旧快照走横图，
   同一版本号下不同用户显示完全不同 → 现在统一 `EquipFaces`；
2. **卡片模板里的 `../assets/` 指向模板所在目录的上级**：`templates/` → 插件 `assets/`，
   `card/templates/` → `card/assets/`。两边都要放的文件（星级图）必须**两处都复制**；
3. **星级只能用 `core/stars.py` 的 `span()`**（图片）或 `text()`（纯文本），不要再手写 `★`；
4. **职阶图标恢复/重建**统一用 `tools/make_class_icons.py` 从**解包** `DownloadClassIconsAtlas` 切片重建并提交 `assets/cls_*`（缺解包切片脚本会提醒补充，不要用 fgo-wiki `assets/classes` 的转绘图兜底，尤其特殊职阶那张已严重掉色/镂空）；不要复制到 `card/assets/`；映射/兜底只在 `core/class_icons.py`；
5. 大批量改礼装/从者显示后，**现场出图验证**（`tools/ws_test.sh`），不要只看单元测试。

> **素材规则（2026-12-22）**：静态图标优先使用游戏解包素材；解包缺少素材时提醒维护者补充，不要静默用 CDN/截图/损坏转绘图替代。职阶图标的具体映射见 `tools/make_class_icons.py::UNPACKED_SLICES`。

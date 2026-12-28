# core/ —— 业务逻辑层

**这一层不碰 GsCore**（除 `__init__.py` 外），全部是纯 Python，方便单测。

分工：

| 后缀 / 名字 | 职责 |
|---|---|
| `*_card.py` | 一张卡片的「模型 → HTML → 渲染 → 缓存」全流程 |
| `sync` / `db.py` | 本地索引（SQLite）读写 |
| `login.py` / `userprofile.py` / `snapshot.py` / `hist_store.py` | 游戏数据同步与汇总档 |
| 其它 | 纯工具（解析、评级、渲染、素材、设置） |

新增卡片时按这个顺序写：
1. `core/<名字>_card.py`（模型 + HTML 投影 + `get_png`）
2. `templates/<名字>_card.html`
3. `tests/test_<名字>_card.py`

## 文件一览

| 文件 | 作用 |
|---|---|
| `account_card.py` | 账号卡片：抽卡记录（五星网格 + 出金历史 + 欧非评级） |
| `alias_card.py` | 别名卡：某个从者/礼装/御主衣服在机器人里有哪些叫法 |
| `aliases.py` | 自定义别名：**整个机器人共用一份**，支持从者、礼装、御主衣服三类目标 |
| `blacklist.py` | 插件黑名单：指定 QQ 不能使用 FGOUID |
| `bond_card.py` | 羁绊加成礼装卡：一张礼装 → 达标从者（按职阶分组，5★/4★ 默认，``全部`` 看全） |
| `calendar_card.py` | 活动日历卡：时间轴 + 分类泳道（活动 / 召唤 / 维护） |
| `card.py` | 从者卡：数据库模型 → 素材按需拉取 → pytakumi 渲染 → 磁盘缓存 |
| `ce_card.py` | 概念礼装卡：craft_essences + ce_details → 模型 → HTML → pytakumi 渲染 → 磁盘缓存 |
| `chaldea.py` | Chaldea 阵容查询（只读）：关卡 → 玩家共享阵容 → 结构化模型 |
| `coins_card.py` | 从者币卡片：五星/四星排行，或单个从者查询 |
| `collection_card.py` | 从者图鉴卡：按实装顺序（图鉴编号倒序）铺头像，标持有数量与获得状态 |
| `daily.py` | 日常状态：圣杯铸造、礼物箱、职阶星图、连续登录等 |
| `daily_card.py` | 日常卡片：基础 / 本周 / 本月，越往下越醒目 |
| `db.py` | FGOUID 本地索引查询（SQLite，只读，运行时零 wiki 依赖） |
| `diag.py` | 自检：数据版本、素材缓存、渲染可用性、当前账号状态 |
| `event_card.py` | 活动日历卡：events 行 → 模型 → HTML → pytakumi 渲染 → 磁盘缓存 |
| `feedback.py` | 问题反馈：``fgo问题 <模块> <问题描述>`` |
| `fun.py` | 趣味互动：今日老婆等不需要账号数据的小玩法 |
| `gacha_card.py` | 卡池日历卡：gacha 行 → 模型 → HTML 投影 → pytakumi 渲染 → 磁盘缓存 |
| `grand_view.py` | 冠位助战公共版式：7 席一行，图标/宝具/等级/昵称/礼装 |
| `nickname.py` | 昵称颜色标记解析（`[g]` / 十六进制）→ HTML |
| `help_card.py` | 帮助卡：数据模型 → HTML 投影 →（将来可换）PIL 投影 |
| `hist_store.py` | 详细抽卡记录的累积保留与整理 |
| `import_json.py` | 导入外部抓包/导出数据（A 路线）：不扫码也能出卡 |
| `journey.py` | 旅程记录模型：起点/持有/百级/十绊/主线/推荐从者（同步时算） |
| `journey_card.py` | 旅程记录卡：1080 宽纵向图，暗蓝星空 + 金色标题 |
| `login.py` | FGO 国服扫码登录 + 数据同步（插件内实现） |
| `mystic_card.py` | 御主衣服（魔术礼装）卡：衣服图 + 技能（效果/冷却曲线/5 格断点）+ 解说 |
| `news.py` | B 站 FGO 官网公告：抓取 / 分类 / 入库（`fgouid.db.news`）/ 维护订阅推送；展示用活动/卡池不读它，读 wiki `official_announcements.json` 落库 |
| `news_card.py` | 官网公告卡（白底黑字）：维护公告推送用 |
| `parsing.py` | 指令参数解析（纯函数，不依赖 gsuid_core，方便单元测试） |
| `prewarm.py` | 素材预热/查询预取：T0+T1 默认自动补齐、真实文件对账、失败冷却、限流退避；按文件下载默认 4 路 |
| `profile_store.py` | QQ ↔ FGO UID 绑定与汇总档读取 |
| `quest_clear.py` | 我的通关：`userQuest` 前 20 提取、`quest_names` 补齐、文字版 |
| `quest_clear_card.py` | 我的通关卡：模型 → HTML → 渲染 → 缓存 |
| `qr.py` | 二维码生成：优先 qrcode，其次 segno，都没有就返回 None |
| `rating.py` | 欧非评级：出货率 ÷ 官方 1% → 评级 + 一句话说明 |
| `render.py` | 服务器端卡片渲染：pytakumi（HTML/CSS → Skia 位图），不启浏览器进程 |
| `search.py` | 统一检索：一条查询词同时试「从者（含自定义别名）/ 礼装 / 御主衣服」三个维度 |
| `settings.py` | 按群/按人的偏好设置（不需要账号数据的那些开关） |
| `settings_card.py` | 设置卡：通用 1080 模板，当前偏好 + 对应指令，页脚仅版权 |
| `snapshot.py` | 年度快照：每年存一份五星「累计获得次数」，用于来年算年度增量 |
| `art_names.py` | 立绘缓存命名：随机立绘与热点预热共用 `art_cache_name` |
| `item_icons.py` | 道具图标统一缓存名 `item_<sha1(url)[:12]>.png`（全卡共用） |
| `hot_assets.py` | T0–T4 素材 manifest：头像/道具图标/技能/五星单张/其余立绘/羁绊礼装/礼装头像 |
| `stars.py` | 星级展示：全插件统一成从者卡的样式 —— ``★N``，按稀有度配色 |
| `summary.py` | 年终总结模型：年度抽数/五星/出货率/欧非/最欧最非 |
| `summary_card.py` | 年终总结卡：月度柱状图 + 五星墙 |
| `store.py` | 运行时数据目录（``<gsuid_core>/data/FGOUID``）与只读数据包 ``data/`` 分开 |
| `teams_card.py` | 阵容卡：Chaldea 玩家共享阵容 → FGOUID 暗金主题（PIL 出图） |
| `timeline.py` | 抽卡时间轴：按月统计「抽数 / 五星 / 出货率」 |
| `timeline_card.py` | 抽卡时间轴卡：每月五星柱状（全历史）+ 近 6 个月明细（抽数只给准确范围） |
| `userprofile.py` | 个人数据「汇总档」：只保存分析后的结果，不保存原始召唤记录 |
| `waifu_card.py` | 今日老婆卡：粉色恋爱风，主角是大立绘 + 一句召唤语 |

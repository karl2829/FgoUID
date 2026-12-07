# AGENTS.md —— 给 AI 助手 / 新维护者的项目地图

FGOUID 是 **GsCore（早柚核心）** 的 FGO 国服查询插件：**只做指令，不接 AI 对话**。
所有输出都是「一条指令 → 一张图」。

先读这一页，再进具体目录看那个目录的 `README.md`，不需要通读代码。

**改功能前先读 [`docs/FEATURES.md`](docs/FEATURES.md)**——每条指令的需求、判定规则和实现位置都在里面。
**接新数据源 / 改来源前先读 [`docs/DATA-SOURCES.md`](docs/DATA-SOURCES.md)**——按功能列了每个数字和每张图的来源。
数据源收口的目标与路线见 [`docs/WIKI-FIRST.md`](docs/WIKI-FIRST.md)（以此为准，构建期不直连外网）。

**新会话 / 刚接手：先读 [`docs/HANDOFF.md`](docs/HANDOFF.md)**——里面有环境确认命令、
上线五步、最近改动、立刻会踩的坑和当前待办。

## 一分钟上手

```bash
bash tools/test.sh                     # 跑全部测试，含 pyflakes 检查
python tools/sync_all.py --check       # 看本地数据与 wiki 的条数差异（只读）
python tools/sync_ascension.py         # 按灵基补从者阵营/副属性（新从者上线后跑）
python tools/make_pool_short.py        # 新卡池补短名
bash tools/update_ce.sh --check        # 看礼装是否有新数据
```

**部署 / 重启 / 排查请按 [`docs/MAINTENANCE.md`](docs/MAINTENANCE.md) 操作**——
里面有重启纪律（有同步在跑要等）、缓存清理、人工维护文件清单。

## 目录职责

| 目录 | 放什么 | 说明文件 |
|---|---|---|
| `__init__.py` | **所有指令注册**（`@sv.on_command`）+ 登录/同步/刷新流程 | — |
| `core/` | 业务逻辑：每张卡的模型与渲染、数据库读写、数据同步 | `core/README.md` |
| `card/` | 从者详情卡的渲染工具包与素材 | `card/README.md` |
| `templates/` | 卡片 HTML/CSS 模板（只放样式，数据由 Python 填）| `templates/README.md` |
| `assets/` | 随包小图标与字体 | `assets/README.md` |
| `data/` | `fgo.db` 索引 + 运行时用户目录 | `data/README.md` |
| `overrides/` | 人工修正表（别名、UP 名单、年度记录）| `overrides/README.md` |
| `tools/` | 运维/开发脚本，不参与运行时 | `tools/README.md` |
| `tests/` | pytest 用例 | `tests/README.md` |
| `docs/` | 手册、待办、视觉规范 | `docs/README.md` |

## 文件放置规则

| 要加什么 | 放哪里 |
|---|---|
| 新卡片 | `core/<名>_card.py` + `templates/<名>_card.html` + `tests/test_<名>_card.py` |
| 新指令 | 只改 `__init__.py`（`core/` 不依赖 GsCore，不能 import `gsuid_core`）|
| 注册命令 | **不要写 `fgo` 前缀**：`Plugins(force_prefix=["fgo"])` 会自动加，写 `@sv.on_command("图鉴")` 即可 |
| 新数据表 / 同步脚本 | `tools/sync_<名>.py`，并登记到 `tools/sync_all.py` 的 `STEPS` |
| 人工修正数据 | `overrides/*.json`，**不要**改 `data/fgo.db` 里的行 |
| 静态小图标 | `assets/`（从者卡专用的放 `card/assets/`）|

## GsCore 规范要点

- 前缀：`Plugins(name="FGOUID", force_prefix=["fgo"], allow_empty_prefix=False)`，注册时**不加前缀**
- 定时任务：用 `gsuid_core.aps.scheduler.add_job(...)`，别手写 `while True + sleep`
- 资源目录：一律 `gsuid_core.data_store.get_res_path("FGOUID")`（core/store.py）
- ⚠️ 改 `Plugins` 默认值对**已安装用户无效**：值在首次启动写进
  `<gsuid_core>/data/plugins_configs/FGOUID.json`，老用户要手动改或删该文件重新生成

## 数据规则（重要）

**动数据逻辑前先读 [`docs/DATA-RULES.md`](docs/DATA-RULES.md)**，里面是实测过的结论（开头「零、FGO 游戏常识」先对齐术语：**灵基 1/2/3 = 战斗形象，只有三套，不是突破次数**）：

- `userSvt.createdAt` 是「这一只副本」的时间；满宝后多出的副本是独立一行 → 首次获取取 `min`
- `userSvtCollection.createdAt` 是首次获得，但不会随新抽到更新
- `userGacha` 只有 `gachaId + num`，没有时间/类型 → 未映射池无法判断年份
- 总抽数要排除 `gacha_type='friendPoint'`（不能按池名判断）
- 出货率 = (五星 − 福袋次数) / (总抽 − 福袋抽数 + 福袋次数)
- 年度窗口以「新年卡池开池时间」为界，不是 1 月 1 日

## 部署纪律（重要）

测试期间有多个真实用户在使用，**重启容器会打断正在进行的登录同步**
（首次同步要跑几分钟，任务被中断后用户会以为「登录失败」）。

- **没有同步在跑时可以直接重启**（维护者已授权）；有同步在跑就等它完成再重启
- 判断命令（部署前必看）：
  ```bash
  docker logs ng-gscore --since 5m 2>&1 | grep -E "同步进度|同步完成|开始首次"
  ```
  有「同步进度 x/y」且 x < y → 用户正在同步，**等它跑完**（约 1 个池/0.5 秒，几十秒到几分钟）
  没有这类日志 → 可以立即重启
- 只改文档/纯前端模板可以先 `git fetch + reset`，**不重启**也能等到合适时机再生效
- 用户数据丢失比「晚几分钟上线」代价大得多

## 三条硬规则

1. **数据准确优先**：所有数字必须能追溯到「游戏登录快照 / fgo-wiki / Mooncall / Atlas API / Chaldea」之一；
   拿不到就显示「未知」，不要猜。页脚必须写明来源（见各模板 `.foot`）。
2. **不接 AI 对话**：只用 `@sv.on_command` / `on_fullmatch`，不要写自然语言处理。
3. **渲染缓存按 HTML 哈希**：改模板/样式后必须
   `rm -f data/FGOUID/cards/*.img`，否则会一直返回旧图。

## 数据来源分工

| 数据 | 来源 |
|---|---|
| 你的账号数据（从者、抽卡、体力…）| 游戏登录快照（`fgo登录` 扫码）|
| 从者/礼装/技能/宝具 | Atlas Academy API + fgo-wiki |
| 卡池名称、UP 名单 | Mooncell 卡池一览（经 fgo-wiki 落地）|
| 关卡名、周常任务名 | Mooncell |
| 活动、公告 | Atlas / 游戏官网 |
| 阵容 | Chaldea 玩家共享 |

## 已知限制（别再反复查）

- 逐抽记录只有 **60 天**（游戏端滚动删除），更早的只能靠「图鉴累计次数 + 年度快照」
- `userSvt.createdAt` 是**单只副本**的时间（满宝后多出的副本独立成行）→ 首次获取要取 `min`
- `userSvtCollection.createdAt` = 首次获得，但**不随新抽到更新**
- `userGacha` 只有 `gachaId + num`，没有时间/类型
- 福袋必出五星，但记录过期后**无法定位是哪只** → 卡片上用问号占位
- 详细口径见 `docs/DATA-RULES.md`，待办见 `docs/TODO.md`「已知限制」

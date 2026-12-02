# tests/ —— 单元测试

```bash
bash tools/test.sh          # 全量（含 pyflakes 未定义变量检查）
bash tools/test.sh -k 图鉴   # 只跑名字含关键字的用例
```

约定：

- 文件名 `test_<模块>.py`，一个模块一个文件
- 纯函数优先测（`parsing.py`、`rating.py`、`stars.py`），渲染只用「模板占位符是否被填」这类静态检查
- 数据目录由 `conftest.py` 指到临时目录，不会污染 `data/FGOUID`

## 文件一览

| 文件 | 作用 |
|---|---|
| `test_account_model.py` | 账号模型冒烟：最小 rep 也要能算出来（抓 UnboundLocalError 这类崩） |
| `test_alias_card.py` | 别名卡模型：从者/礼装/御主衣服都能出，且内置叫法来自统一别名表 |
| `test_aliases.py` | 自定义别名库：加/删/重名冲突/保留字 |
| `test_bond_card_pages.py` | 羁绊加成卡：分页不超限、职阶限定礼装排最前、职阶筛选 |
| `test_chaldea_pure.py` | Chaldea：纯函数（不联网）——队伍载荷解码、日文名转写、关卡 ID 解析 |
| `test_command_merge.py` | 指令合并：统一入口的解析表，以及旧写法的兼容 |
| `test_db.py` | 本地库：图鉴编号解析、别名反查、召唤台词、羁绊表 |
| `test_diag.py` | 自检：各段都能出数，缺数据不抛异常 |
| `test_feedback.py` | 问题反馈：模块解析、落盘、列表 |
| `test_fun_waifu.py` | 今日老婆/老公：池子按性别分流、同日幂等、最近 N 天不重复 |
| `test_help_card.py` | 帮助卡：模型结构 + HTML 投影 + 分区配色 + 顶部插画 |
| `test_hist_store.py` | 详细抽卡记录的累积/断档/整理规则 |
| `test_parse_bond.py` | 指令参数解析：羁绊加成 / 别名（纯函数，不依赖 gsuid_core） |
| `test_pool_window.py` | 首次同步的卡池窗口过滤：只拉窗口内还开过的池 |
| `test_search_resolve.py` | 统一检索：内置别名、自定义别名、图鉴编号 |
| `test_settings.py` | 偏好设置：默认值、按 scope 隔离、取值解析 |
| `test_snapshot.py` | 年度快照：累计次数、只留最近 3 年、跨年固化 |
| `test_stars.py` | 星级展示：全插件统一 ★N + 稀有度配色（从者卡样式） |
| `test_sync_all.py` | 同步编排脚本：步骤表完整、检查模式只读 |
| `test_templates.py` | 模板静态检查：每个 {{占位符}} 都要在渲染它的代码里出现过 |
| `test_timeline.py` | 抽卡时间轴：近一年 五星出货 / 新增图鉴 / 抽数 / 出货率 / 福袋 |
| `test_year_pools.py` | 2026 记录：来源分类（UP/歪/福袋/自选）、按获得时间倒序、同池合并计数 |

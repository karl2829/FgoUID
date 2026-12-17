# templates/ —— 卡片 HTML/CSS 模板

**模板里只放样式与结构，不放数据**。所有 `{{占位符}}` 必须由 `core/*_card.py` 填充，
`tests/test_templates.py` 会静态检查有没有漏填。

约束（pytakumi 0.1.5 的限制，踩过坑）：

- 不支持 `::before` / `::after` / `calc()`
- 不要用 `position:absolute` 放在 flex 父容器里（会失效）
- 空字符串在 JS 侧是「真值」，条件渲染要在 Python 里判空

| 模板 | 对应卡片 |
|---|---|
| `account_card.html` | 抽卡记录（五星网格 + 近期卡池 + 汇总行）|
| `profile_card.html` | 御主档案 |
| `summary_card.html` | 年终总结 |
| `journey_card.html` | 旅程记录（起点/从者/主线/冠位）|
| `collection_card.html` | 从者图鉴（5★/4★ × 职阶）|
| `timeline_card.html` | 抽卡时间轴（双柱）|
| `daily_card.html` | 日常周常 |
| `coins_card.html` | 从者币 |
| `bond_card.html` | 羁绊加成礼装 |
| `ce_card.html` | 概念礼装 |
| `mystic_card.html` | 御主礼装 |
| `gacha_card.html` / `list_card.html` | 卡池列表 / 卡池日历 |
| `calendar_card.html` | 活动日历 |
| `event_card.html` → 用 `list_card.html` | 活动 |
| `alias_card.html` | 别名 |
| `base_card.html` | 版式骨架（评审用，不接数据）|
| `help_card.html` | 帮助 |
| `news_card.html` | 公告 |
| `settings_card.html` | 设置 |
| `waifu_card.html` | 今日老婆/老公 |

新增卡片：先复制 `base_card.html` 的公共骨架（外框/内框/四角/top-gloss/sheen/.rule/.orn/.foot），参考 `coins_card.html` 的 `:root` 与内容结构，再改内容。


### 页脚数据来源硬规则

页脚 `数据来源` **只允许**这六个名称，严格区分大小写/官方写法：

`fgo-wiki` · `Atlas Academy API` · `Mooncell` · `Chaldea` · `游戏登录快照` · `游戏官网`

- 按卡片**实际使用的数据**列出；不相关的不写，不得添加括号说明、别名或「玩家上传」「JP 接口」等额外说明；
- 多个来源用 `・` 连接（不要用 `·`）；格式：`数据来源　<来源>・<来源>　｜　版权所有　TYPE-MOON / FGO PROJECT`；
- 完整规则见 `docs/RENDERING.md` §5.1 与 `docs/CARD-STYLE.md` §〇；当前三张 Chaldea 卡：
  阵容=`Chaldea`，关卡配置=`fgo-wiki・Atlas Academy API`，阵容操作=`Chaldea・fgo-wiki・Atlas Academy API`。

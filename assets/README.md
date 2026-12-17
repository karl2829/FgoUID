# assets/ —— 随插件打包的静态素材

**只放体积小、必须离线可用的东西**；大图（立绘/卡面）由 `card/fetch.py` 按需从 Atlas 拉取并缓存。

| 文件 | 用途 |
|---|---|
| `cls_*.png` | 职阶图标（代码里按 `f"cls_{key}.png"` 拼名，**不要删**）|
| `cls_1.png` ~ `cls_7.png`、`cls_13.png` | 按 FGO 职阶编号命名的备用图标 |
| `cls_beast.png` | 兽阶图标 —— 实际是**问号**，图鉴「未定位」占位用它 |
| `star1.png`~`star5.png` | 星级整条图（解包 CommonUIAtlas，1★~5★）；`card/assets/` 也放一份（从者卡模板指向那里） |
| `all_gold.png` | ALL 星芒图标（御主档案卡职阶分布列）|
| `emblem.png` | 迦勒底纹章 |
| `rank_1.png` ~ `rank_3.png` | 抽卡排行前三名金/银/铜月桂素材（`tools/make_rank_icons.py` 生成）|
| `help.png` | 帮助卡兜底图（渲染失败时发送）|
| `fonts/DejaVuSans.ttf` | 渲染字体（容器里没有中文字体，符号/数字靠它）|

## assets/cards/ —— 指令卡 / 宝具卡（解包 CommandAtlas 拼接）

| 文件 | 含义 |
|---|---|
| `cmd_buster.png` / `cmd_arts.png` / `cmd_quick.png` | 红 力击 / 蓝 技击 / 绿 迅击（普通指令卡 / 暴击卡） |
| `np_buster.png` / `np_arts.png` / `np_quick.png` | 红/蓝/绿 宝具卡（卡底 + 金色「宝具」字样） |

拼法：卡底 `CommandAtlas/card_{buster_red,arts_blue,quick_green}`（135×172）
+ 文字 `text_力击/技击/迅击`（~128×76，宽 86%）或 `CommonUIAtlas` 的「宝具」字形（37×23，宽 66%），
居中偏上 50%。**游戏内战斗里还会叠从者立绘和爆裂光效**，这里是无从者的通用版。

# assets/ —— 随插件打包的静态素材

**只放体积小、必须离线可用的东西**；大图（立绘/卡面）由 `card/fetch.py` 按需从 Atlas 拉取并缓存。

| 文件 | 用途 |
|---|---|
| `cls_<class>.png` / `cls_<class>_silver.png` / `cls_<class>_bronze.png` | 统一职阶图标（176×176，官方菱形徽章；4/5★金、3★银、1/2★铜；金档不带 `_gold` 后缀）。**优先使用解包素材**：由 `tools/make_class_icons.py` 映射解包 `DownloadClassIconsAtlas` 切片生成（全部 15 职阶 × 3 档），**不要手改/删**；全卡经 `core/class_icons.py` 取用。缺解包切片先提醒维护者补充，不要用 CDN/截图替代 |
| `cls_unknown.png` | 未知/未定位职阶问号占位（解包暂无官方 unknown 切片；兽阶已改用真实解包兽阶图，未定位不再借用兽阶图）。拿到解包未知图标后替换并告知维护者 |
| `master_face_equip00001.png` / `master_face_equip00002.png` | 御主头像（男/女，256×256）；来源 Atlas `MasterFace/equip00001|00002`（fgo-wiki `assets/masters/`）；由 `core/player_identity.py` 按 `model.gender` 选用；无中意从者时个人卡用作兜底，年终卡主视觉固定展示御主头像 |
| `master_figure_equip00001.png` / `master_figure_equip00002.png` | 御主半身像（男/女，透明 PNG；源图 1024×1024，随包按 alpha 裁掉透明边后男 446×1024 / 女 630×1013）；来源 Atlas `MasterFigure/equip00001|00002`（fgo-wiki `assets/masters/`）；由 `core/player_identity.py::master_figure_for()` 选用，年终卡主视觉右侧使用 |
| `item_100.png` | 金苹果图标（Atlas `Items/100.png`，fgo-wiki `assets/items/100.png`）；战历 AP 折算展示用 |
| `star1.png`~`star5.png` | 星级整条图（解包 CommonUIAtlas，1★~5★）；`card/assets/` 也放一份（从者卡模板指向那里） |
| `all_gold.png` | ALL 星芒图标（御主档案卡职阶分布列）|
| `emblem.png` | 迦勒底纹章 |
| `rank_1.png` ~ `rank_3.png` | 排名/统计前三名金/银/铜月桂奖章（192×192，金/银/铜+1/2/3，1 名加小星冠；`tools/make_rank_icons.py` 生成；抽卡排行/素材掉落 TOP5/通关一览/硬币排行共用）|
| `gacha_rank_bg_ou.png` / `gacha_rank_bg_fei.png` | 抽卡群排行顶部横幅背景（欧/非，1080×400）：咕哒子新年和服神社祈愿；欧=暖金神木/鸟居/绘马架/签筒「大吉大利」（无圣晶石/呼符），非=冷蓝雨夜神社强化（空手祈愿，无纸签/小晶石）+「下抽必出」幻想气泡（内嵌 Atlas 官方领主洛格雷斯第 2 阶段图标 `Faces/f_1065001.png`，无下方星级）；背景只保留标语，不加红印「欧/非」（标题已带）；OpenRouter `google/gemini-3.1-flash-lite-image` 生图 + PIL 后期叠字/贴图标（Noto Serif SC Black）；提示词/后处理见 `assets/gacha_rank_bg.txt`；`core/gacha_rank_card.py` 按模式选用 |
| `help.png` | 帮助卡兜底图（渲染失败时发送）|
| `theme/stars.png` | 共享主题层星点底纹（512×512 透明 PNG、760px 平铺，`tools/make_theme_assets.py` 生成；`templates/_theme.css` 引用）|
| `fonts/DejaVuSans.ttf` | 渲染字体（容器里没有中文字体，符号/数字靠它）|

## assets/cards/ —— 指令卡 / 宝具卡 / 暴击卡（解包卡底 + 自绘文字）

`tools/make_card_assets.py` 生成（**正方形 270×270**，2 倍；整张竖版卡底压成正方形保留四边金框圆角），**三层构图**（对齐官方卡）：
1. 底板：解包 `CommandAtlas` 红/蓝/绿卡底（`card_buster_red` / `card_arts_blue` / `card_quick_green`）；
2. **颜色图标层**（官方第二层）：`ef_cardsealed_burst`（红橙爆裂）/ `ef_star_burst_blue`（蓝星芒）/ `ef_ring_green_slash`（绿环斩），
   裁 alpha 包围盒后按卡宽 100% 居中；
3. 文字层：**随包中文衬线 `Noto Serif SC Black` 自绘**（与宝具名/标题同一字体栈；
   若 `assets/fonts_local/` 放了自备商业字体（Telop / 筑紫 / 方正小标宋），脚本按栈优先自动改用），
   金色渐变 + 深棕内描边 + 红/蓝/绿外描边 + 右下投影。

| 文件 | 文字（均为 270×270 正方形，文件名 `{cmd,crit,np}_{buster,arts,quick}.png`） |
|---|---|
| `cmd_{buster,arts,quick}.png` | 力击 / 技击 / 迅击（游戏原文字精灵，同款卡面） |
| `crit_{buster,arts,quick}.png` | 暴击（红/蓝/绿） |
| `np_{buster,arts,quick}.png` | 宝具（红/蓝/绿） |

不改文字只换色 Tier → 改 `tools/make_card_assets.py` 的 `ACCENT` / `TEXTS` 后重跑。

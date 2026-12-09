# card/ —— 从者卡渲染工具包

从者详情卡的「素材 + 渲染器 + 卡面主题」都在这里，和 `core/` 的其它卡片分开维护。

| 路径 | 用途 |
|---|---|
| `build.py` | 从者卡渲染入口：数据模型 → HTML → pytakumi/Skia 位图 |
| `fetch.py` | 素材层：小图标随包，大图按需从 Atlas 拉取并缓存到 `data/FGOUID/art_v2` |
| `cardkit/render.py` | 渲染器封装（pytakumi，不启浏览器进程）|
| `cardkit/palette.py` | 暗色主题调色板（金色系）|
| `cardkit/bondce.py` | 羁绊加成礼装反查（读 `bondce.json`）|
| `bondce.json` | 从者 ↔ 羁绊加成礼装 的固化反查表（由 `tools/sync_bondce.py` 生成）|
| `assets/` | 卡片专用图标（职阶、星星、队伍框等，**不要和根 `assets/` 混用**）|
| `templates/` | 从者卡专用模板 |

改了 `card/` 下的模板或样式，记得清缓存：`rm -f data/FGOUID/cards/*.img`。

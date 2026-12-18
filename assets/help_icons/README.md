# 帮助卡图标素材

来源：[Lucide Icons](https://github.com/lucide-icons/lucide)（`main` 分支原始 SVG，2026-12-18 取用）。

- 许可：ISC License（见同目录 `LICENSE`，其中部分 Feather 衍生图标为 MIT）。
- 取用方式：SVG 默认 `currentColor` 替换为 `#F5E3AE`（帮助卡金色），用 cairosvg 输出 128×128 透明 PNG。
- 使用位置：`core/help_card.py` 每个指令项的 `i` 字段 + `templates/help_card.html` 的 `.ico img`。

| 图标 | 含义 | 图标 | 含义 |
|---|---|---|---|
| `search` | 自由查询 | `user-round` | 从者卡 |
| `shirt` | 礼装 / 御主礼装 | `file-text` | 资料细分 |
| `image` | 立绘 | `hammer` | 强化 |
| `sparkles` | 特性 | `swords` | 特攻 |
| `target` | 特攻对象 | `heart-handshake` | 羁绊加成 |
| `users` | 羁绊户口 | `tags` | 别名 |
| `calendar-days` | 官网活动日历 | `dices` | 卡池 |
| `users-round` | 共享阵容 | `crown` | 戴冠战 |
| `map` | 关卡配置 | `workflow` | 操作流程 |
| `id-card` | 御主档案 | `calendar-check` | 周常 |
| `book-open` | 图鉴 | `link` | 我的羁绊 |
| `star` | 百级从者 | `coins` | 从者硬币 |
| `scroll-text` | 最近抽卡记录 | `receipt-text` | 抽卡明细 |
| `archive` | 全部抽卡记录 | `chart-column` | 抽卡时间轴 |
| `trophy` | 抽卡排行 | `route` | 御主旅程 |
| `party-popper` | 年终总结 | `heart` | 今日老婆 |
| `qr-code` | 扫码登录 | `file-input` | 抓包导入 |
| `refresh-cw` | 增量刷新 | `log-out` | 解绑登出 |
| `settings` | 偏好设置 | `sliders-horizontal` | 修改设置 |
| `toggle-left` | 抽卡记录开关 | `download` | 素材预热 |
| `ban` | 黑名单 | `stethoscope` | 自检诊断 |
| `megaphone` | 公告 / 链路测试 | | |

模块标题图标：

| 图标 | 模块 |
|---|---|
| `library-big` | WIKI 查询 |
| `calendar-range` | 卡池 / 活动 |
| `users-round` | Chaldea 阵容 |
| `id-card` | 个人数据 |
| `scroll-text` | 抽卡记录 |
| `layout-dashboard` | 数据汇总 / 趣味 |
| `log-in` | 登录 / 导入 |
| `settings` | 设置 / 运维 |

重新生成：

```bash
curl -s -o /tmp/icon.svg \
  https://raw.githubusercontent.com/lucide-icons/lucide/main/icons/search.svg
python - <<'PY'
import cairosvg
svg = open('/tmp/icon.svg').read().replace('currentColor', '#F5E3AE')
open('assets/help_icons/search.png', 'wb').write(
    cairosvg.svg2png(bytestring=svg.encode(), output_width=128, output_height=128))
PY
```

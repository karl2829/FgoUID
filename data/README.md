# data/ —— 随插件打包的数据与运行时目录

| 路径 | 内容 | 进 git？ |
|---|---|---|
| `fgo.db` | 自包含索引：从者/礼装/卡池/关卡/别名/台词/素材需求（约 8MB）| ✅ 是（插件开箱即用）|
| `meta.json` | 数据快照的版本与条数（帮助卡页脚展示）| ✅ |
| `fgo_protocol.json` | 游戏接口协议字段定义 | ✅ |
| `FGOUID/users/` | 每个 QQ 的汇总档（`<uid>.json.gz`）| ❌ 忽略 |
| `FGOUID/sessions/` | 扫码会话 token | ❌ 忽略 |
| `FGOUID/art/` | 运行时素材缓存（立绘/头像/礼装图）| ❌ 忽略 |
| `FGOUID/cards/` | 渲染出的卡片 PNG 缓存（按 HTML 哈希命名）| ❌ 忽略 |
| `cache/` | 历史遗留 Atlas raw 缓存（旧版本误入库，当前代码不读取；已清出仓库并忽略）| ❌ 忽略 |

**注意**：`fgo.db` 每次数据更新都会提交一次，历史版本很占空间。
超过 3 版时跑 `bash tools/prune_db_history.sh --apply` 压缩（见 `docs/HANDBOOK.md`）。

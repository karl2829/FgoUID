# data/ —— 随插件打包的数据与运行时目录

| 路径 | 内容 | 进 git？ |
|---|---|---|
| `fgo.db` | 冻结 bootstrap 自包含索引（从者/礼装/卡池/关卡/别名/台词/素材需求/抽卡概率规则）| ✅ 是（开箱可用；每日新版本走 Release，不在 master）|
| `meta.json` | 数据快照的版本与条数（帮助卡页脚展示）| ✅ |
| `fgo_protocol.json` | 游戏接口协议字段定义 | ✅ |
| `FGOUID/users/` | 每个 QQ 的汇总档（`<uid>.json.gz`）| ❌ 忽略 |
| `FGOUID/sessions/` | 扫码会话 token | ❌ 忽略 |
| `FGOUID/art/` | 运行时素材缓存（立绘/头像/礼装图）| ❌ 忽略 |
| `FGOUID/cards/` | 渲染出的卡片 PNG 缓存（按 HTML 哈希命名）| ❌ 忽略 |
| `cache/` | 历史遗留 Atlas raw 缓存（旧版本误入库，当前代码不读取；已清出仓库并忽略）| ❌ 忽略 |

**注意**：仓库里的 `fgo.db` 是冻结 bootstrap，不再每天提交到 Git；运行时 DB 位于
`<gsuid_core>/data/FGOUID/fgo.db`，由插件从 GitHub Releases 自动更新。
2026-12-27 已清理旧 DB 历史（当前历史仅 HEAD 一份 bootstrap）；清理前 clone 的目录需重新 clone。
旧 `prune_db_history.sh` 已移除；DB 发布统一走 GitHub Release。

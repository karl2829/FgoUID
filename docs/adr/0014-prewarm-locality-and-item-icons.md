# 0014. 预热按局部性重划 T0–T4，并统一道具图标缓存

- 状态：accepted
- 日期：2026-12-27
- 相关：`docs/ASSETS-HOT.md`、`docs/modules/ops.md`、`docs/modules/profile.md`、`docs/modules/material-drop.md`、`docs/modules/chaldea.md`、`core/prewarm.py`、`core/hot_assets.py`、`core/item_icons.py`、`card/fetch.py`、`tests/test_hot_assets.py`、`tests/test_prewarm_locality.py`

## 背景

旧方案把 `fgo下载资源` 默认做成 T0–T2（头像 + 五星全部立绘 + 技能图标，约 600MB/75 分钟），并且：

- `commands/ops.py` 引用了未定义的 `_PREWARM_TASK`（2026-12-19 拆分 commands 时遗漏），管理员触发直接 `NameError`；
- `prewarm.json` 的 `done` 被当作“文件一定存在”，与 1200MB LRU 缓存/清理/改名不一致；
- 道具图标不在任何预热档，档案/我的道具/素材/关卡配置各用 `item_<id>.png`、`item_<id>_<hash>.png`、`matitem_...` 多套缓存名，同一 URL 重复占缓存；
- 查询出立绘时随机选一张，会命中未缓存立绘，且没有利用“同一从者其它立绘相邻访问”的局部性；
- 默认热点里 558MB 花在五星全量立绘，而最常用的头像/技能/道具图标很小；管理员不手动执行就不会补齐。

## 选项

1. 继续把 T0–T2 全量作为默认，只修 `_PREWARM_TASK`。
2. 把全部素材打包进插件或随仓库分发（约 1GB，放弃）。
3. 按时间/空间局部性缩小默认热点，并把查询路径与缓存淘汰分层。

## 决定

1. **T0**：全部国服实装头像（含 1–3★，460）+ 插件实际使用的道具图标（去重 URL 297，统一缓存名 `item_<sha1(url)[:12]>.png`，约 5.1MiB）。
2. **T1**：4/5★ 技能图标（83）+ 五星单张主立绘（192），约 107MB。四星单张不进 T1（用户确认）。
3. **T2**：五星其它再临/灵衣 + 四星单张（823，约 453MB），不默认批量下载；查询后按局部性后台预取一张。T3/T4 仍是羁绊礼装/礼装头像，仅 `全部`。
4. `fgo下载资源` 默认只下 T0+T1（约 127MB，预算 45 分钟）；`全部` 才下 T0–T4（约 967MB，180 分钟）；新增 `状态`/`重试`。
5. 启动时与每 6 小时自动对账 T0+T1，缺文件在后台补齐；`T0+T1` 文件为 pinned，不参与 LRU 淘汰。
6. 进度以磁盘文件为准，`prewarm.json` 只保存失败冷却/速度；限流退避期间不把被挡文件记为失败，失败冷却 12 小时可清除。
7. 查询从者卡时：渲染缓存优先；无卡缓存则优先用已缓存立绘；发卡成功后后台队列为同从者预取最多一张其它立绘（10 分钟防抖、单 worker、不阻塞回复）。
8. 统一所有卡的道具图标缓存名为 `item_<sha1(url)[:12]>.png`（`core/item_icons.py`），T0 预热条目按实际使用来源去重。

## 影响

- 无数据库 schema/用户快照变化；旧 `prewarm.json.done` 不再作为真相，旧缓存文件仍可用磁盘存在性直接复用。
- 旧道具图标缓存名（`item_<id>.png`、`matitem_...` 等）不再被新代码引用，留在 `art_v2` 中由 LRU 逐步淘汰；新 canonical 名首次需补约 5MB。
- 首次启动/升级后自动补齐 T0+T1 会产生约 127MB 回源下载；之后新增从者只补增量。默认热点不再自动下载 T1 之外的五星全量立绘。
- 查询回复不等待后台预取；同从者 10 分钟内最多触发一次预取；CDN 限流时预取直接跳过。
- 测试：`tests/test_hot_assets.py`（新分档/去重/五星拆分/默认参数）、`tests/test_prewarm_locality.py`（真实文件进度、预取选图、限流不误记）、`tests/test_item_icons.py`（统一缓存名）、`tests/test_fetch_backoff.py`（CN/JP 互回退、pinned 淘汰）；`tools/test.sh` 的 pyflakes 范围扩到 `commands/*.py` 与 `card/*.py`，防止命令未定义名再次漏过。

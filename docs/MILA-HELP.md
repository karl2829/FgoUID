# Mila 帮助源维护（FGOUID 使用手册）

Mila（聊天机器人）通过只读工具 `fgo_wiki` 的 `scope="help"` 读取 fgo-wiki 仓库中的
`help/fgouid/*.md`。这些 Markdown 的**唯一源**在本仓库的 `docs/mila-help/`；fgo-wiki 里的
`help/fgouid/` 是导出镜像，不直接手改。Mila 自身不执行 FGOUID、不能查个人账号或发图。

## 文件与职责

| 文件 | 内容 |
|---|---|
| `docs/mila-help/README.md` | 总览、快速开始、帮助图入口、权限与隐私、常见问法 |
| `docs/mila-help/commands.md` | 公共查询：从者/礼装/技能/素材/特性/特攻/羁绊/别名、卡池活动、阵容 |
| `docs/mila-help/personal.md` | 导入、登录、个人数据、抽卡记录、时间轴、年度总结与趣味 |
| `docs/mila-help/admin.md` | 管理员设置/拉黑/白名单、反馈、安装更新基础说明、常见问题 |
| `tools/export_mila_help.py` | 确定性导出与 `--check` |
| `tests/test_mila_help.py` | 指令/别名/帮助卡覆盖与导出工具回归 |

帮助源是**面向群友的公开使用说明**，不是内部手册：

- 不写内部部署路径、服务器/容器名、账号、真实 QQ/UID、密钥、token、内部发布流程；
- 不写帮助图头部的动态统计数字（从者/礼装数量等）；
- `fgo导入` 抓包文件、扫码/密码登录必须写清“私聊 FGOUID 机器人，不要发群里或发给 Mila”；
- 管理员指令、设置、白名单/黑名单要明确标注权限；账号密码登录只对白名单开放，不公开推广；
- 指令以代码注册和当前帮助卡为准，帮助卡里未列出但代码实际存在的用户可见指令也要补。

## 什么时候必须更新帮助源

以下内容变化时，同一改动里更新 `docs/mila-help/` 对应文件：

1. `commands/` 中新增/改名/删除用户可见指令、别名、参数或权限；
2. `commands/runtime.py` 的 `_SPACE_CMD` 或 `KNOWN_SUBCOMMANDS` 改变用户可见写法；
3. `core/help_card.py` 增加/修改条目，或 `core/settings_card.py` 的设置项变化；
4. 管理员指令、安装/更新基础说明、隐私/权限说明或 Mila 边界变化；
5. 发现帮助源与代码/帮助卡不一致。

## 检查、导出与提交

```bash
# 1. 源内覆盖检查（FGOUID 门禁；不需要 fgo-wiki 目录）
python3 -m pytest -q tests/test_mila_help.py
# 全量门禁里也会运行它：
FGO_WIKI=~/fgo-wiki bash tools/test.sh -q

# 2. 导出/比对（<fgo-wiki-root> 指本机 fgo-wiki 检出目录）
python3 tools/export_mila_help.py --check <fgo-wiki-root>
python3 tools/export_mila_help.py --write <fgo-wiki-root>
```

- `--write` 只写 `<fgo-wiki-root>/help/fgouid/`：镜像全部 `*.md`，删除该目录下源中已不存在的旧
  `*.md`，不碰 fgo-wiki 其他文件、不调用 LLM、不执行 git 提交/推送。
- `--check` 逐文件比较内容及文件集合（缺失、内容漂移、多余旧文件），任何不一致返回非零；
  此检查需要 fgo-wiki 检出，因此在本地维护/发布流程执行，不能让干净 CI 依赖它。
- fgo-wiki 侧把 `help/fgouid/` 的变更作为普通文档提交并推送 `main`；**不要**把它加入
  `scripts/daily_sync.py` 的 `DATA_PATHS`，也不要改 `entities/`、`data/`、`references/`。
- 文件权限保持目录 755、文件 644；Mila 运行用户需可读。发布后 Mila 会在约 120 秒索引缓存后
  看到新内容，**不要重启 Mila**、也不要改 Mila 的 bundle/QQ profile。

## 覆盖检查的口径

`tests/test_mila_help.py` 从代码动态提取用户可见写法，要求它们都出现在 `docs/mila-help/`：

- `commands/*.py` 中 `@sv.on_command` / `on_fullmatch` / `on_keyword` / `on_startswith` 的字面量；
- `commands/runtime.py` 的 `_SPACE_CMD` 键；
- `core/help_card.py` 的帮助条目标题/命令中的 `fgo...` 写法；
- `core/settings_card.py` 的设置指令写法。

空的 `fgo`、纯空格、`on_file` 扩展名不进提取；泛查询 `fgo<名称>` 由帮助源单独覆盖。当前没有
“不公开”的排除项，管理员/测试指令也写进了 `admin.md`。如果以后确实有不应公开的新内部指令，应在
测试的排除表中显式写明理由，而不是让帮助源“漏掉但测试不管”。

新增用户可见指令时，**先补 `docs/mila-help/`，再让 `tests/test_mila_help.py` 通过**；不要只改
`commands/` 或导出目录。Mila 是只读消费者，不应反向修改帮助。

## 验证清单

- [ ] `tests/test_mila_help.py` 通过，覆盖提取没有缺项；
- [ ] `FGO_WIKI=~/fgo-wiki bash tools/test.sh -q`、`tools/check_docs.py --strict`、`tools/check_sensitive.py` 通过；
- [ ] `export_mila_help.py --write <fgo-wiki-root>` 后 `--check` 通过；
- [ ] fgo-wiki `help/fgouid/` 文件集合/权限符合要求，并已推送 `main`；
- [ ] 用只读方式确认 Mila 的 `scope=help` 检索和读取可用；需要帮助图时只引导去 FGOUID 发 `fgo帮助`。

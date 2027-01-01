# 新从者上线快速落地流程（fgo-wiki + FGOUID）

> 适用：日服维护/开服后出现新从者，想**第一时间**在 fgo-wiki 与 FGOUID 拿到资料。
> 建立：2026-12-17（306500/506100 实测）；命令与路径发生变化时以脚本 `--help` / `git log` 为准。
> 相关文档：[`MAINTENANCE.md`](MAINTENANCE.md)、[`HANDOFF.md`](HANDOFF.md)、fgo-wiki `rules/jp_translation.md`。

## 0. TL;DR（最快路径）

```bash
# ① 开服前启动 API 监控（后台跑，检测到新 ID 自动退出）
nohup python3 ~/fgo/tools/poll_new_servant.py --target "2026-12-17 17:00" \
  > /tmp/poll_new_servant.out 2>&1 &

# ② 确认新 ID 后，拉日服 raw（ETag 增量，新从者才会有下载）
cd ~/fgo-wiki
FGO_WIKI=~/fgo-wiki ~/fgo/.venv/bin/python scripts/fetch_jp_servants.py

# ③ 生成中文试译（需要 OPENROUTER_API_KEY；--sid 可重复）
FGO_WIKI=~/fgo-wiki ~/fgo/.venv/bin/python scripts/gen_jp_translations.py \
  --apply --sid 306500 --sid 506100

# ④ 走每日同步：先 wiki 同步并提交推送 main，再由 FGOUID 消费已发布 main 构建/发布
cd ~/fgo-wiki
~/fgo/.venv/bin/python scripts/daily_sync.py
cd ~/fgo/FGOUID
~/fgo/.venv/bin/python tools/daily_sync.py

# ⑤ 验证/补提交（见 §6、§7）
```

若只想先拿到日文原始资料、试译稍后补：先跑 ④，再跑 ③，再跑一次 ④（第二次会复用已有 cache）。

---

## 1. API 更新监控（定位新从者 + 记录延迟）

工具：`~/fgo/tools/poll_new_servant.py`（工作区运维目录；FGOUID 仓库 `tools/` 禁止直连外网，监控脚本不放进插件仓库）

```bash
python3 ~/fgo/tools/poll_new_servant.py --target "2026-12-17 17:00" \
  [--interval 60] [--max-hours 6] [--out-dir ~/fgo]
```

- 同时轮询官方 `https://api.atlasacademy.io/export/JP/basic_servant.json`
  与镜像 `https://api.atlas.chaldea.center/export/JP/basic_servant.json`。
- 启动时记录两源当前 id 集合为基线；之后用 ETag 条件请求（未变化时 304，不重复下载）。
- 出现基线外的新 id 即退出，并输出：
  - `new_servant_poll.jsonl`：每次轮询一行（时间、状态、计数、新 ID）
  - `new_servant_poll_baseline.json`：基线
  - `new_servant_poll_summary.json`：新从者、检测时间、`Last-Modified`、距 target 秒数
- **时间口径**：`target` 按北京时间（Asia/Shanghai）解析；API 的 `Last-Modified` 是实际数据更新时间，
  轮询时间有最多 `--interval` 的观测滞后，汇报时两者都写。
- **必须在预期更新时间前启动**：若启动时 API 已经把新从者写进基线，脚本不会把它算作“新增”。

### 2026-12-17 实测

- 基线：两源 487 位，`Last-Modified: Tue, 15 Dec 2026 04:03:01 GMT`。
- 北京时间 17:00 开服；17:02:51 轮询两源均 304；17:03:51 轮询两源均 200，新 ID：306500、506100。
- 响应头 `Last-Modified: Thu, 17 Dec 2026 09:03:34 GMT` = 北京时间 **17:03:34**；
  距 17:00 约 **3 分 34 秒**（轮询观测到为 17:03:51，约 3 分 52 秒）。
- 两源内容/ETag 一致；`basic_servant.json` 计数 487 → 489。

---

## 2. 从者 raw 与数据源

```bash
cd ~/fgo-wiki
FGO_WIKI=~/fgo-wiki ~/fgo/.venv/bin/python scripts/fetch_jp_servants.py
```

- 日服新从者走 JP raw；若未来国服也实装同一从者，再跑 `fetch_servants.py`（CN）。
- 脚本用 `export/JP/nice_servant.json` 的 ETag 判断是否变化；无变化时 2 个条件请求，变化时才拉导出并只重拉新增/变化的 id。
- 网络 SSL EOF / 超时可重试；本机代理环境未配置时显式设置
  `HTTP_PROXY/HTTPS_PROXY=http://127.0.0.1:7890`（cron/后台脚本尤其容易缺代理）。
- `raw/` 不提交 Git；不要手改 raw。

---

## 3. JP-only 中文试译

```bash
cd ~/fgo-wiki
FGO_WIKI=~/fgo-wiki ~/fgo/.venv/bin/python scripts/gen_jp_translations.py \
  --apply --sid 306500 --sid 506100
```

- 需要环境已有 `OPENROUTER_API_KEY`（不要打印/提交 key）；默认模型 `deepseek/deepseek-chat`，可 `--model` 指定。
- 只处理 `raw/servants/JP/<id>.json` 存在、`raw/servants/CN/<id>.json` 不存在且 `collectionNo > 0` 的 JP-only 从者。
- 输出应确认：
  - `仍需 AI/人工：0`
  - `展示文本残余：已清空`
  - 缓存写入 `data/jp_translation_cache.json`
- **人工复核译名/关键技能**：AI 可能记错人名（本次 306500 曾被译成带 `Lily`，实际为 `贞德·Alter·Santa`）。
  发现错误改 `overrides/jp_servant_translations.json`：

```json
{
  "servants": {
    "306500": {
      "fields": {
        "servant:name": {
          "cn": "贞德·Alter·Santa",
          "jp": "ジャンヌ・ダルク・オルタ・サンタ",
          "jp_hash": "6aba1eb7327d392e1efd",
          "method": "human",
          "reviewed": true
        }
      }
    }
  }
}
```

  `jp_hash = sha256(jp)[:20]`（UTF-8、无额外换行）。改完跑：

```bash
... scripts/gen_jp_translations.py --report --no-ai   # 确认仍需 0、无失效人工项
... scripts/gen_jp_translations.py --apply --no-ai    # 应用人工覆盖并清理过期 AI 缓存
```

- `overrides/jp_servant_translations.json` **不在** wiki `scripts/daily_sync.py` 自动提交范围，需单独提交。
- 默认 wiki `scripts/sync_all.py`（由 `scripts/daily_sync.py` 调用）跑的是 `gen_jp_translations --apply --no-ai`：会复用已写入的 AI cache 和人工覆盖，不会重新调 AI。
- 试译相关测试：`scripts/test_jp_translation.py`（JP-only 数量、人工覆盖数量会随新增/人工修正更新）。

---

## 4. 技能数值缺失的通用解析修复（按需）

如果新从者的技能效果只出文字、不出数值（如日服 raw 的 `NPを増やす`、`自身のNPを増やす`、`スターを大量獲得`）：

1. 在 fgo-wiki `generate.py` 的 `_render_skill_parts` / 资源关键词匹配里补日文关键词
   （如 `NP`、`スター`、`獲得`），同时保留排除：`獲得量/获得量`、`集中`、`掉落率`、`每回合`。
2. 加回归用例到 `scripts/test_generate_resources.py`（JP 的 NP 增加、自身 NP、暴击星）。
3. **必须做全量回归**：对比修改前后 `format_skill_detail` 对全部 CN+JP raw 技能的输出：
   - 只允许新增数值行/数值表，**不允许删除或改已有数值**；
   - 每条新增数值必须能在该技能对应 `gainNp/gainStar/gainHp` 的 raw `svals` 中对上；
   - 注意 raw 里强化前/旧版技能也会被解析，实际 canonical MD 只输出当前版本。
4. 重新跑 wiki `scripts/daily_sync.py`（再跑 FGOUID `tools/daily_sync.py`）才会把修复反映到 `entities/servants/*.md`、`data/servant_cards.json`、FGOUID `current_data`。

本次改动前/后扫描 373 个技能输出差异，新增 312 条数值行、0 删除/改值；MD 实际变更 55 个（含试译更新）。

---

## 5. 同步与发布：wiki 发布 → FGOUID 消费

正常落地**先跑 wiki 每日同步（提交并推送 `main`），再跑 FGOUID 每日同步（只消费已发布 `main`）**；cron 时间为 20:00 / 20:30：

```bash
cd ~/fgo-wiki
~/fgo/.venv/bin/python scripts/daily_sync.py

cd ~/fgo/FGOUID
~/fgo/.venv/bin/python tools/daily_sync.py
```

流程：

1. fgo-wiki `scripts/daily_sync.py` 运行 `scripts/sync_all.py`：raw 增量 → 试译 cache → canonical MD → references → 机器契约 `data/*.json` → 从者卡契约 → traits/tokou → 官网公告 → 其他数据；
2. fgo-wiki 仅把 `entities/ data/ references/` 提交为 `data: 每日同步 YYYY-MM-DD` 并推送 `main`（`HEAD == origin/main`）；
3. FGOUID 校验 wiki `main` 已发布（分支 `main`、数据路径干净、`HEAD == origin/main`），与上次构建记录 `~/.config/fgouid/last_wiki_commit` 比较；无新提交则跳过（`--force-db` 可强制）；
4. 备份 bootstrap `data/fgo.db` → FGOUID `tools/sync_all.py`（21 步）→ 数量/玛修 forms 安全检查；
5. 门禁：SQLite integrity、关键表行数对比、`tools/test.sh -q`、文档严格检查；
6. 生成 manifest → GitHub Release（`db-YYYYMMDD`）→ 校验并原子替换服务器运行时 DB（`/gsuid_core/data/FGOUID/fgo.db`）→ 记录 `last_wiki_commit`；
7. FGOUID 仓库的 bootstrap `data/fgo.db` 恢复，**不提交 FGOUID master**；不重启容器（运行时 DB 每次查询现开）。

失败处理：

- wiki 同步/提交/推送失败 → wiki 侧自动补跑（20:35/20:50/21:05/21:20）并告警；查看 `~/fgo/logs/wiki_sync.log` / `wiki_sync_alerts.log`；修复后重跑 `scripts/daily_sync.py`（脚本幂等）。FGOUID 不会消费未发布的 wiki `main`。
- FGOUID 落库安全检查失败 → 自动回滚 `fgo.db`，不部署；查看 `~/fgo/logs/daily_sync.log`。
- 不要只手工跑 `sync_from_wiki + sync_cards_all` 补单个新从者（会绕过保护/影响玛修手工卡）；
  统一走 wiki `scripts/daily_sync.py`（或单个 wiki 脚本生成后先在 wiki 提交推送 `main`），再走 FGOUID `tools/daily_sync.py`。

---

## 6. 验证清单

### 6.1 fgo-wiki

- `entities/servants/<id>.md`：
  - 标题 `# 中文名｜日文名`（试译从者为 `中文试译名｜日文名`，标「日服试译，非官方」）
  - `国服实装：❌ 未实装`（`cn_released=0` 不因试译改变）
  - 技能/宝具的「中文说明（日服试译）」有内容；数值表正常（尤其 NP/星/HP）
- `data/servant_cards.json`：`counts.CN_TL` 应等于当前 JP-only 数量（本次 30）；新从者出现在 `JP`、`CN_TL`。
- 运行：
  ```bash
  FGO_WIKI=~/fgo-wiki PYTHONPATH=~/fgo/.deps \
    ~/fgo/.venv/bin/python scripts/test_jp_translation.py
  PYTHONPATH=~/fgo/.deps \
    ~/fgo/.venv/bin/python -m unittest scripts.test_generate_resources -v
  ```

### 6.2 FGOUID 数据库

```bash
cd ~/fgo/FGOUID
python3 - <<'PY'
import sqlite3
con = sqlite3.connect("data/fgo.db")
print(con.execute("SELECT COUNT(*) FROM servant_cno").fetchone())
print(con.execute("SELECT COUNT(*) FROM servant_card_entities WHERE current_data IS NOT NULL").fetchone())
print(con.execute("SELECT id, name_cn, name_jp, cn_released FROM servant_entities WHERE id IN ('306500','506100')").fetchall())
PY
```

- `servant_cno`、可用卡片数与最新总数一致（本次 489）。
- 新从者 `cn_released=0`，`name_cn` 为中文试译名。
- 卡片技能效果 `values` 不应为 `None`（若存在 NP 增加/星/HP 等应补上数值）。

### 6.3 测试/文档/服务器

```bash
cd ~/fgo/FGOUID
bash tools/test.sh -q
python3 tools/check_docs.py --strict
ssh -i ~/.ssh/id_ed25519_gscore -o BatchMode=yes <部署用户>@<部署主机> \
  'cd /opt/ng-data/gscore/plugins/FGOUID && git log -1 --oneline'
```

数据条数变化时，已知需要同步更新的硬编码口径：

- `docs/HANDOFF.md`、`docs/TODO.md`、`docs/modules/wiki-data.md` 的总数/JP-only 数量；
- fgo-wiki `README.md`、`SCHEMA.md`、`rules/{jp_translation,traits,tokou,battle-forms}.md` 数量；
- FGOUID `tests/test_servant_detail.py`（全从者排名分母）、`tests/test_traits.py`（人型/总从者/未展示数）、
  `tests/test_tokou.py`（类别数、组合总数、混沌目标数、more 省略数）；
- fgo-wiki `scripts/test_jp_translation.py`（JP-only 数、人工覆盖数）。
- 添加人工覆盖后，人工覆盖数量断言也会 +1。

---

## 7. 提交边界与部署

fgo-wiki 的 `scripts/daily_sync.py` 只自动提交 **wiki 的生成数据**（`entities/data/references`）并推送 `main`；FGOUID `tools/daily_sync.py` 只消费已发布 `main`，其 DB 每日版本走 Release 与运行时 DB，不提交 `master`。
**不会**提交代码、测试、人工覆盖和运行手册：

| 变更 | 仓库 | 处理 |
|---|---|---|
| 新从者 MD、`data/*.json` | fgo-wiki | wiki `scripts/daily_sync.py` 自动提交+推送 `main` |
| `fgo.db` 每日版本 | GitHub Release + GsCore 数据目录 | FGOUID `tools/daily_sync.py` 消费已发布 wiki `main`，发布产物并校验替换运行时 DB，不改 FGOUID master |
| `generate.py` 修复、回归测试 | fgo-wiki | 手动 `git add/commit/push origin main` |
| `overrides/jp_servant_translations.json` | fgo-wiki | 手动提交 |
| README/rules/SCHEMA 文档 | fgo-wiki | 手动提交 |
| FGOUID tests/docs | FGOUID | 手动 `git add/commit/push origin master && git push server master` |

- FGOUID 只有数据更新时不需要重启容器；如提交了文档/测试/工具（不涉及运行时代码）可
  `bash tools/deploy.sh --no-restart` 让服务器 reset 到最新提交。
- 涉及运行时代码/模板时按 [`MAINTENANCE.md`](MAINTENANCE.md) 走正常部署与重启纪律。
- 仓库内不要混入 `raw/`、未被 wiki `scripts/daily_sync.py` 纳入的临时文件；若上次同步失败留下 dirty 数据，
  先确认生成物完整再同步/提交，不要手改 `data/*.json`。

## 8. 本次落地记录（2026-12-17）

- API：17:03:34 CST 更新（开服 17:00 后 3m34s），新从者 `306500`（贞德·Alter·Santa，5★ Lancer，图鉴 No.488）与
  `506100`（天草四郎〔圣诞〕，4★ Caster，图鉴 No.489）；两源一致。
- 试译：306500 人工覆盖修正名，506100 AI 试译；JP-only 30 位全部有 `CN_TL`。
- 通用解析：`generate.py` 补日文 NP/星/HP 资源数值匹配，回归 312 行新增、0 删除/错值。
- 提交：
  - fgo-wiki：`87bc544c`（数据/译文）、`36377fd9`（解析修复/测试/文档）
  - FGOUID：`cc3641a`（数据/译文落库）、`9b72578`（测试/文档口径）
  - 服务器已更新到 `9b72578`，全量测试/文档检查通过。

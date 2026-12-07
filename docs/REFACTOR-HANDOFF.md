# 无区服重构交接（2026-12-07）

## 已完成

### wiki 实体（CN/JP 目录已删除）
| 类型 | canonical 文件 | 字段 |
|---|---|---|
| 从者 | 487 | 中文/日文、数值一份、进度、强化历史 |
| 礼装 | 2723 | 双语效果/解说、进度 |
| 活动 | 395 | 双语、国服/日服档期 |
| 卡池 | 89 | 单 ID（CN/JP ID 不同，不跨区合并）、进度 |

- 生成器：`scripts/gen_canonical_servants.py` / `gen_canonical_ce.py` / `gen_canonical_events.py` / `gen_canonical_gacha.py`
- 契约：`data/servant_cards.json`（CN/JP 两投影，486 自动 + 玛修手工）
- `data/progress.json`：国服进度 `2025-12-31`
- 6 个 raw 校验失败从者：106400、205600、306100、505900、605200、1102100（暂时沿用上一版模型）

### FGOUID
- 单行表：`servant_entities`（487，`cn_released`）、`servant_card_entities`（487，`current_data/latest_data`）
- 兼容视图：`servants` / `servant_cards`（仍存在，供旧脚本）
- 手工玛修：`data/manual_servant_cards.json`
- 设置：`数据进度 国服/最新`，`fgo<名> 最新`
- 已迁移查询：搜索、图鉴、账号卡、羁绊、老婆池、chaldea、waifu、hot_assets、部分工具
- 最新提交：FGOUID `3f23619`、wiki `9119c563`
- 稳定性：全量同步 18/18，测试 **234 passed**

## 剩余（最后一步）

删除 `servants` / `servant_cards` 视图。直接删会 **19 failed**，因为仍有：

- `tools/sync_gacha.py`：`FROM servants`
- 旧 `tools/sync_cards.py`、`tools/sync_cards_jp.py`（可退役）
- `core/db.py`：`_lookup` 兜底、`bond_*`、`load_card_model` 兼容分支
- `tools/sync_ce.py` 的从者名查询（旧路径）
- `tools/sync_all.py` 的计数 SQL
- 少量工具脚本

## 建议分批

### 批次 A
- `sync_gacha.py` 改用 `servant_entities`/`name_cn`
- 退役 `sync_cards.py`、`sync_cards_jp.py`（改 wrapper 或删，更新 `tests/test_data_contract.py`）
- 跑 `pytest`

### 批次 B
- `core/db.py` 的 `_lookup` 兜底、`bond_*`、`load_card_model` 兼容分支去掉
- `sync_ce.py` 从者名查询
- `sync_all.py` 计数改 `servant_entities` / `servant_card_entities`

### 批次 C
- 从 `sync_from_wiki.py` / `sync_cards_all.py` 删除 `CREATE VIEW`
- 全量 `sync_all` + `bash tools/test.sh`
- 删 `servants`/`servant_cards` 视图并回归

## 验证命令

```bash
cd /home/user/fgo-wiki && FGO_WIKI=$PWD python3 scripts/gen_canonical_servants.py
cd /home/user/fgo/FGOUID && FGO_WIKI=/home/user/fgo-wiki python3 tools/sync_all.py
cd /home/user/fgo/FGOUID && bash tools/test.sh
```

## 注意

- 删除视图前必须先改写入路径，否则每日同步会断；
- 玛修手工模型不要覆盖；
- 从者卡 `current/latest` 缺一边要互相回退；
- 礼装/卡池表目前仍按 CN/JP 投影行，属于最后收尾范围。

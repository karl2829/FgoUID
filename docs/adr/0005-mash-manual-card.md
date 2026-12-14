# 0005. 玛修手工卡

- 状态：accepted
- 日期：2026-12-08
- 相关：[wiki-data](../modules/wiki-data.md)

## 背景

玛修（800100）的契约卡会被自动解析成 8 段宝具/多套技能，且全量重建会覆盖人工修正；
`sync_from_wiki + sync_cards_all` 还会清空 `mystic_codes`/`ce_details`。

## 选项

1. 继续让自动解析处理玛修，人工每次修。
2. 玛修走手工模型，同步时注入，不参与自动解析。

## 决定

采用方案 2：

- 手工模型存 `data/manual_servant_cards.json`（3 形态、9 技能）。
- `sync_cards_all.py` 对 800100 跳过契约，直接注入手工模型。
- `daily_sync.py` 落库后校验 `forms == 3`，不满足回滚、不部署。
- 补单个新从者不走全量重建，走定向 INSERT 流程。

## 影响

- 全量重建不再破坏玛修卡；失败会阻止部署。
- 手工卡更新要改 JSON 并重跑 `sync_cards_all`。

# 0001. 去区服：wiki 单文件 + 数据库单行

- 状态：accepted
- 日期：2026-12-08
- 相关：[wiki-data](../modules/wiki-data.md)

## 背景

早期 fgo-wiki 的从者/礼装按 CN/JP 各存一份 MD，FGOUID 也按区服建表/视图。
两份数据长期漂移：礼装效果/解说一边有一边空、别名重复、查询要判断区服，
同一实体在不同表里 id 相同但内容不同。

## 选项

1. 继续维护 CN/JP 两份，查询时按设置选一份。
2. 合并成一份 canonical：中文/日文是字段，国服是否实装是进度字段。

## 决定

采用方案 2：

- `entities/servants/<id>.md`、`entities/craft-essences/<id>.md` 等一实体一份。
- 名称/日文名/效果按语言字段存；`国服实装` 是进度，不是区服。
- 数据库单行：`servant_entities`、`craft_essences`、`ce_details` 同 ID 一行。
- 删除 `servants` / `servant_cards` 兼容视图，查询统一走单行表。

## 影响

- 同步脚本只写一份；读取层用 `cn_released` 判断进度。
- `tests/test_data_contract.py::test_no_region_compat_views` 守卫视图不复活。
- 旧的 CN/JP 双份 MD、双表写法不再接受。

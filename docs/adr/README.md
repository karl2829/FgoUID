# 架构决策记录（ADR）

> 记录**不可逆**或**反复争论过**的决策：背景、选项、结论、影响。
> 目的：新会话先读这里，不要重新推导/推翻已经定过的事。
> 一决策一文件，文件名 `NNNN-短横线标题.md`。

## 什么时候写

- 改了数据模型/存储结构（如单行化、去区服）。
- 定了用户可见规则（如编号查询、灵基展示、静默条件）。
- 推翻了以前的实现，且原因是“设计取舍”而不是“修 bug”。

## 文件格式

```md
# NNNN. 标题

- 状态：accepted / superseded / rejected
- 日期：YYYY-MM-DD
- 相关：模块文档 / 提交

## 背景
## 选项
## 决定
## 影响（代码/文档/兼容）
```

## 已计划回填（P2）

| 编号 | 主题 | 文件 |
|---|---|---|
| 0001 | 去区服 / canonical 单文件 | [0001-canonical-single-file.md](0001-canonical-single-file.md) |
| 0002 | 数据进度代替区服 | [0002-data-progress-not-region.md](0002-data-progress-not-region.md) |
| 0003 | 灵基 = 战斗形象 | [0003-ascension-is-battle-sprite.md](0003-ascension-is-battle-sprite.md) |
| 0004 | 编号查询规则 | [0004-cno-query-rules.md](0004-cno-query-rules.md) |
| 0005 | 玛修手工卡 | [0005-mash-manual-card.md](0005-mash-manual-card.md) |
| 0006 | 渲染缓存 | [0006-render-cache.md](0006-render-cache.md) |
| 0007 | 从者卡 HP/ATK 排名 | [0007-servant-stat-rank.md](0007-servant-stat-rank.md) |
| 0008 | 职阶图标统一为官方菱形徽章 | [0008-class-icon-unification.md](0008-class-icon-unification.md) |
| 0009 | 无中意从者时的御主头像兜底 | [0009-master-avatar-fallback.md](0009-master-avatar-fallback.md) |
| 0010 | 多命中不再列候选，统一取默认项 | [0010-default-entity-pick.md](0010-default-entity-pick.md) |
| 0011 | 年度从者按宝具等级动态分配等级/出货率权重 | [0011-annual-dynamic-weights.md](0011-annual-dynamic-weights.md) |
| 0012 | 年度从者新增本年度新实装 10% | [0012-annual-debut-bonus.md](0012-annual-debut-bonus.md) |
| 0013 | 年度从者新实装加分改从今年获得次数/等级各取 5% | [0013-annual-new-bonus-source.md](0013-annual-new-bonus-source.md) |
| 0014 | 预热按局部性重划 T0–T4，并统一道具图标缓存 | [0014-prewarm-locality-and-item-icons.md](0014-prewarm-locality-and-item-icons.md) |
| 0015 | DB 独立产物 + 运行时自动更新（FGOUID master 不再每日提交 DB） | [0015-db-artifacts-and-runtime-update.md](0015-db-artifacts-and-runtime-update.md) |
| 0016 | 官网公告由 fgo-wiki 产出；运行时 DB 更新与 20:00 发布对齐 | [0016-official-data-owner-and-db-update-cadence.md](0016-official-data-owner-and-db-update-cadence.md) |
| 0017 | daily_sync 失败补偿：失败标记 + 定时补跑 + 告警 | [0017-daily-sync-failure-compensation.md](0017-daily-sync-failure-compensation.md) |
| 0018 | 每日同步归属拆分：fgo-wiki 自同步/发布，FGOUID 只消费已发布 main | [0018-wiki-owned-daily-sync.md](0018-wiki-owned-daily-sync.md) |
| 0019 | overrides 数据归属：数据源校正进 wiki，产品/用户配置留插件 | [0019-overrides-ownership.md](0019-overrides-ownership.md) |
| 0020 | 白名单账号密码网页登录（游戏 SDK + geetest） | [0020-whitelist-web-password-login.md](0020-whitelist-web-password-login.md) |
| 0021 | 历史卡池归属改为固定事实的概率重建 | [0021-probabilistic-history-allocation.md](0021-probabilistic-history-allocation.md) |

> 新决策继续按 `NNNN-短横线标题.md` 增加，并更新本表。

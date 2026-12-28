# overrides/ —— 人工修正表

官方接口拿不到、或数据有误时，在这里打补丁。**平时不需要动**。

| 文件 | 用途 |
|---|---|
| `aliases.json` | 常见外号 → 正式名（全局默认别名）|
| `gacha_featured.json` | 官方没给 UP 名单的卡池，手动补 `{gachaId: [从者ID]}`；年度记录与最近抽卡记录共用（空名单不生效）|
| `year_record.json` | 年度抽卡记录的人工修正 `{从者ID: {count, src, ts}}` |

优先级：`overrides/` > 数据库 > 接口推断。

数据归属（详见 ADR 0019）：`default_aliases_exceptions.json` 已移入 wiki，由 wiki `overrides/alias_exceptions.json` 生成 `data/alias_exceptions.json` 契约；`gacha_featured.json`/`gacha_names_manual.json`/`event_schedule.json` 属于上游事实补录，是后续迁移候选；其余短名/歪池/战历/自选/用户记录留在插件侧。

## 卡池 / 活动相关（新增）

| 文件 | 作用 | 维护方式 |
|---|---|---|
| `gacha_short.json` | 卡池短名表（卡片上一行显示）| `python tools/make_pool_short.py` 生成，**别手改** |
| `gacha_short_manual.json` | 卡池短名人工覆盖（优先于上表）| 手写 `{"池ID": "短名"}` |
| `gacha_names_manual.json` | 卡池表未收录的 gachaId 补名/补开池时间 | 手写 `{"池ID": {"name","gtype","started_at","ended_at"}}`；可从 Atlas 单池接口人工核对 |
| `event_schedule.json` | 周回活动时间表，决定 `fgo阵容` 的「当前活动」与提前查询 | 手写；`start/end` 支持宽窗口（日期或日期时间，只决定裸 `fgo阵容` 当前活动，后开优先、到期自动换下一条）；`aliases` 别名；`variants` 职阶→`qid`/`query`（如终章追忆战职阶直接指向最高难度 α）；显式 `fgo阵容 <活动名> [职阶]` 未到 start 也可提前查 |
| `summary_battles.json` | 年终总结战历：按年份登记冠位戴冠战/终章击退战，职阶→`war`/变体/图标、标称 AP、状态文案（只写「进行中/已结束」，不写预计结束时间） | 手写；`years.<年>` 下 `crown` 按 `war` + `name_keyword` 汇总 `userQuest.clearNum`（同 war 同名副本的多个内部 questId 取最大，不累加），`raid` 按 `event_schedule.json` 的 `variants` 取关卡 ID；AP 不计风暴罐 |

改这两张表**不需要重启**，下次查询自动生效（`fgo阵容` 有 30 分钟缓存）。

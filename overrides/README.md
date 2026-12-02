# overrides/ —— 人工修正表

官方接口拿不到、或数据有误时，在这里打补丁。**平时不需要动**。

| 文件 | 用途 |
|---|---|
| `aliases.json` | 常见外号 → 正式名（全局默认别名）|
| `default_aliases_exceptions.json` | 同名从者不按「本体」纠正的例外表 |
| `gacha_featured.json` | 官方没给 UP 名单的卡池，手动补 `{gachaId: [从者ID]}` |
| `year_record.json` | 年度抽卡记录的人工修正 `{从者ID: {count, src, ts}}` |

优先级：`overrides/` > 数据库 > 接口推断。

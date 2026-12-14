# 0007. 从者卡显示 HP / ATK 的职阶与全从者排名

- 状态：accepted
- 日期：2026-12-15
- 相关：[wiki-data](../modules/wiki-data.md)

## 背景

从者卡（`fgo从者` / `fgo<从者名>`）右侧 `.nums` 区域目前是三格：

```text
A T K 11,221 Lv.90       H P 15,150 Lv.90       指令卡 [Q][A][B]
```

需求：在 **ATK / HP 两格**里各增加两行说明：

- ATK 在本职阶排第几 / 职阶共几位；
- ATK 在全从者排第几 / 全从者共几位；
- HP 同样两组。

现状：`servant_card_entities` 的 `atk/hp` 与 `servant_entities.atk_max/hp_max`
一致（抽检阿尔托莉雅 100100 = 11221/15150、摩根 704000 = 12193/12440），
是满级值；`servant_entities` 还有 `servant_class`、`gacha`、`cn_released`，
可直接用于排名，**不需要改 `servant_card_entities` 的数据结构**。

## 决定

用户确认（2026-12-15）：

1. **全从者按 JP（日服）可获取集合统计**：排除 `gacha` 含「不可获得」的 NPC/兽，
   当前 DB 共 **475** 位；CN 卡也用这 475 位，不按 CN 已实装人数切。
2. **并列用竞赛排名**：`rank = 1 + 严格大于当前值的人数`，并列同名次、后续跳号
   （1,2,2,4）；不显示「并列 X 人」。
3. **简洁版每项一行并带总数**：`职阶 x/y · 全从者 x/y`（2026-12-15 样式迭代，原两行方案弃用）。
4. **不可获得卡显示 `-`**（不隐藏）。

补充口径：

- 数据源 `servant_entities.atk_max/hp_max`；不叠加圣杯/金芙芙/等级变化。
- 职阶 = `servant_entities.servant_class` 相同的 JP 可获取集合；
  JP 当前：剑 59、枪 56、术 53、骑 52、弓 52、狂 49、杀 48、仇 22、丑 20、
  裁 18、降 16、伪 14、月 12、盾 1、兽类各 1。
- 当前从者自己计入总数。
- 不可排名（当前从者 `gacha` 含「不可获得」/不在表/数值缺失）→ 卡面显示 `-`。
- 卡片数据仍按原设置选 CN/JP，只有排名分母固定 JP 475。

## 选项

| 方案 | 全从者分母 | 取舍 |
|---|---:|---|
| 全 487（含 NPC/CN 未实装） | 487 | NPC/兽会挤压名次；CN 用户会看到未实装从者 |
| CN 448（已实装可获取） | 448 | CN 玩家范围准确，但不是所有从者 |
| **JP 475（可获取，已采用）** | **475** | 与「全从者」语义一致，含 JP 已实装、排除 NPC；CN/JP 卡共用 |
| 只统计 5★ | 5★ | 低星高 HP/ATK 会失真 |

## 实现方案

### 排名计算 `core/servant_rank.py`

`ranks_for(servant_id, region="JP") -> dict | None`：

- 查 `servant_entities` 当前行；`gacha` 含「不可获得」/无行/`atk_max` 或 `hp_max` ≤ 0 → `None`。
- 全集条件：`COALESCE(gacha,'') NOT LIKE '%不可获得%'`；默认 `region="JP"`。
  `region="CN"` 仅保留作测试/将来扩展（`cn_released=1`），卡面不传。
- 4 个 `COUNT(*)` 算职阶/全集、ATK/HP 名次；总数取集合人数。
- 只读 `core.db._conn()`，参数化 SQL，不写库、不读个人数据。

### 注入卡模型 `core/card.py`

- 新增 `_attach_stat_ranks(model, servant_id)`：调用 `ranks_for`，写
  `model["stat_ranks"]`；失败/不可排名写 `None`。
- 调用点：
  - `render_cards`：`load_card_model` 后、`apply_set` 前；
  - `render_card`：`load_card_model` 后；
  - `render_card_from_model`：模型无 `stat_ranks` 时补算（测试/离线入口也生效）。
- `_card_cache_key` 已哈希整个 model + 模板/构建代码指纹；排名写入 model 后
  新从者/数据更新会自动生成新缓存 key。

### 模板与 `card/build.py`

- `card/templates/servant_card_data.html`：ATK / HP 的 `.v` 下方加
  `<div class="rk">{{ATK_RANK}}</div>` / `{{HP_RANK}}`。
- `card/build.py::_rank_cell`：
  - 有排名 → 一行：`职阶 <b>x</b>/y · 全从者 <b>x</b>/y`；
  - 无排名 → `-`。
- CSS：`.nums` 改 `align-items:flex-start`；`.rk` 一行、10px、`white-space:nowrap`，
  数字暖金、其余灰，不加边框/分隔线，不挤压指令卡。
- `tools/render_card.py` 离线入口同样填 `stat_ranks`。

### 测试

- 新 `tests/test_servant_rank.py`：临时 SQLite 覆盖 JP/CN 集合、并列 1,2,2,4、
  不可获得/缺数据 → None、JP 含 CN 未实装。
- `tests/test_servant_card.py`：有排名输出两组 `.rk` + 职阶/全从者文字；
  所罗门等不可获得卡输出 `-`；原有卡面不回归。

## 影响

- 只读 `fgo.db`，不新增表/字段；不读登录快照。
- 卡面右侧多两行小字；`.nums` 顶部对齐，指令卡/获取方式不挤压。
- 依赖 `servant_entities.gacha` 过滤；新从者实装后排名自动变化（缓存 key 随 model 变化）。
- CN 卡与 JP 卡使用同一个 JP 分母 475，这是用户选定的口径。

## 已确认

1. JP 475；2. 竞赛排名；3. 简洁版每项一行带总数；4. 不可获得显示 `-`。

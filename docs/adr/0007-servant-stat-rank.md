# 0007. 从者卡显示 HP / ATK 的职阶与全从者排名

- 状态：**proposed（方案稿，待确认后再实现）**
- 日期：2026-12-15
- 相关：[wiki-data](../modules/wiki-data.md)、`card/templates/servant_card_data.html`、`core/card.py`

## 1. 背景

从者卡（`fgo从者` / `fgo<从者名>`）右侧 `.nums` 区域目前是三格：

```text
A T K 1,1221 Lv.90     H P 15,150 Lv.90     指令卡 [Q][A][B]
```

需求：在 **ATK / HP 两格**里增加说明，显示当前从者：

- ATK 在本职阶排第几 / 职阶共几位；
- ATK 在全从者排第几 / 全从者共几位；
- HP 同样两组。

### 现有实现（已确认）

- 卡片数据：`data/fgo.db` 的 `servant_card_entities.current_data/latest_data`（zlib JSON）；
  `core/db.py::load_card_model` 按 `region` 选 CN/JP，并写 `model["_region"]`。
- 卡面入口：`core/card.py::render_cards` / `render_card` / `render_card_from_model`；
  `card/build.py::build_html` 填模板。
- 模板：`card/templates/servant_card_data.html`，右侧 `.nums .cell` 的 `{{ATK}}` / `{{HP}}`。
- 卡面数值 `atk/hp` 与 `servant_entities.atk_max/hp_max` 一致（抽检：阿尔托莉雅 100100 =
  11221 / 15150，摩根 704000 = 12193 / 12440），是**满级值**（`level` 90/80）。
- `servant_entities` 还存 `servant_class`、`rarity`、`gacha`、`cn_released`，
  可直接用于排名；**不需要动 `servant_card_entities` 的数据结构**。

## 2. 统计口径（建议，需确认）

### 2.1 数据源

- 只读 `data/fgo.db.servant_entities`，不读登录快照。
- 排名值：`atk_max` / `hp_max`（与卡面显示的 `atk` / `hp` 相同）。
- 不叠加圣杯、金芙芙、等级变化；不改变现有 `Level` 显示。

### 2.2 统计范围

推荐「**与卡片数据进度一致、可获取的从者**」：

| 区服 | 过滤 | 当前数量（2026-12-14 的 DB） |
|---|---|---:|
| CN | `cn_released=1` 且 `gacha` 不含「不可获得」 | 448 |
| JP | `gacha` 不含「不可获得」 | 475 |

- 排除 12 位 `不可获得`（所罗门、盖提亚、Beast 等 NPC/兽）；
  CN 未实装的 28 位不进 CN 集合。
- 不限稀有度（含 0★）；活动赠送/友情点/常驻都参与。
- **一个从者一行**（按 `servant_entities.id`）；多形态、多套技能/宝具不拆成多个人。
- 职阶：同 `servant_entities.servant_class` 的上述集合。
  当前 CN 集合：剑 56、枪 54、术 50、弓 50、骑 48、狂 46、杀 46、仇 20、裁 18、
  丑 18、降 15、伪 12、月 11、盾 1、兽类各 1。
  特殊职阶只有 1 位时显示 `1/1`，接受这一结果。

### 2.3 排名规则

采用**竞赛排名**（standard competition ranking）：

```text
rank = 1 + count(同集合中 atk_max/hp_max 严格大于当前值的从者)
```

- 并列同名次，跳过后面的名次（1, 2, 2, 4）；
- 当前从者自己计入总数；
- 总分总人数 = 2.2 的全集/职阶集合人数，不把不可获得/NPC 算进去。

### 2.4 当前从者不可排名时

- 当前从者本身不可获得（`gacha` 含「不可获得」），或当前区服未实装且没有对应卡片数据：
  **不显示排名行**（不要显示 `—` 或 0，避免被当成「倒数第一」）。
- 卡面其余内容不变；`build_html` 去掉两个排名节点，不留空白。

### 2.5 区服

- 用 `model["_region"]`（`load_card_model` 写入）决定集合：
  - `CN` → CN 448 集合；
  - `JP` → JP 475 集合；
  - CN 数据缺失回退 JP 时 `_region=JP`，按 JP 集合。
- 同一从者在 CN/JP 卡上的「全从者」分母可能不同，这是预期结果。

### 2.6 展示格式（建议两行）

在 ATK / HP 数值下方各加两行小字（`.rk`）：

```text
职阶第 12/56
全从者第 123/448
```

- `职阶` / `全从者` 用弱化色（`--text-3` 一类）；
- 数字用金色/等宽数字；`/` 后是总数；
- 不做「并列」标记（如果后续需要可加小字）；
- 不压缩右侧指令卡区域；出现放不下时优先缩排名小字，不换行。

## 3. 实现方案（待确认后再动代码）

### 3.1 新模块 `core/servant_rank.py`

```python
def ranks_for(servant_id: str, region: str = "CN") -> dict | None:
    # 返回：
    # {
    #   "region": "CN",
    #   "atk": {"class_rank": 12, "class_total": 56,
    #           "all_rank": 123, "all_total": 448},
    #   "hp":  {...},
    # }
```

- 先查当前行（`atk_max,hp_max,servant_class,gacha,cn_released`）；
  不满足区服/可获取/数值缺失 → `None`。
- 用参数化 SQL 做 4 个 `COUNT(*)`（当前职阶/全集、ATK/HP）并取总数；
  `rank = 1 + count(> 当前值)`。
- 只读 `core.db._conn()`；不写库、不读用户数据。
- 性能：每次渲染 4 个 COUNT，表 487 行；首版不加缓存也足够。
  若后续有批量出卡需求，可加按 `(DB mtime, region, class, atk, hp)` 的轻量缓存。

### 3.2 注入卡模型 `core/card.py`

新增 `_attach_stat_ranks(model, servant_id)`：按 `model.get("_region") or "CN"`
调用 `ranks_for`，写入 `model["stat_ranks"]`；`None` 时也写（让模板知道不显示）。

调用点：

- `render_cards`：`load_card_model` 之后、`apply_set` 之前；
- `render_card`：`load_card_model` 之后；
- `render_card_from_model`：若模型里没有 `stat_ranks`，补算一次（测试/离线直接调用也生效）。

缓存：

- `_card_cache_key` 已经哈希整个 `model` JSON + 模板/构建代码指纹；
  `stat_ranks` 进入模型后，排名变化（新从者/区服切换）会自动产生新 key。
- 旧缓存不需要迁移；上线后旧图按旧 key 自然失效（模板也变了）。
- **不把排名写回 `fgo.db`**；不同新从者实装后排名自动跟着变。

### 3.3 模板与 `card/build.py`

- `card/templates/servant_card_data.html`：在 ATK / HP cell 的 `.v` 下方加：

```html
<div class="rk">{{ATK_RANK}}</div>
```

（HP 同理 `{{HP_RANK}}`）

- `card/build.py::build_html`：
  - `data["stat_ranks"]` 存在 → 生成两行 HTML（如
    `<span>职阶第 <b>12</b>/<b>56</b></span>`）；
  - 不存在 → 用正则去掉两个 `.rk` 节点；
  - 原 `{{ATK}}` / `{{HP}}` / `{{LEVEL}}` / `{{CARDS}}` 完全保留。
- CSS：
  - `.nums .rk` 约 10.5px、行高 1.45、两行、`white-space:nowrap`、数字金色；
  - `.nums` 目前 `align-items:flex-end`；加入两行后需调整垂直对齐
    （建议改 `flex-start`，指令卡 cell 用 `margin-top` 对齐数值行，实现时出图确认）；
  - 不改变 ATK/HP 的 26px 主数值、指令卡 36px 高度。
- `tools/render_card.py`（离线渲染工具）补调用 `_attach_stat_ranks`，否则离线预览看不到排名。

### 3.4 测试计划

- 新 `tests/test_servant_rank.py`：用临时 SQLite 构造最小 `servant_entities`：
  - CN/JP 集合、不可获得排除、class/all 计数；
  - 并列：1,2,2,4；
  - 当前不可获得/不在集合 → `None`；
  - 缺 `atk_max/hp_max` → `None`；
  - 当前 DB 的 448/475 和职阶计数做冒烟（不写死未来数字）。
- `tests/test_servant_card.py`：
  - 有 `stat_ranks` 时 HTML 出现两组 `.rk` 与「职阶第」「全从者第」；
  - 无 `stat_ranks` 时没有 `.rk` 节点；
  - 原 ATK/HP/指令卡不回归。
- 缓存：同 model + 同排名命中旧 key；排名变化生成新 key。
- 出图验收：用 `ws_test`（或离线 `render_card`）各出一张：
  - 正常 5★、长名字、CN/JP、不可获得卡（无排名）；
  - 检查右侧不挤压指令卡/获取方式，数字对齐。

### 3.5 文档更新（实现后）

- `wiki-data.md`：`updated`、测试清单、变更记录；
- `CARD-STYLE.md`：从者卡行补「ATK/HP 下两行排名」；
- 本 ADR 状态改 `accepted`；
- 如需，补 `RENDERING.md` 右侧 `nums` 高度说明。

## 4. 选项对比

| 方案 | 全从者分母 | 问题 |
|---|---:|---|
| A. 全 487（含 NPC/CN 未实装） | 487 | NPC/兽会挤压正常从者的名次；CN 用户会看到还没实装的从者 |
| B. CN 459（已实装，含不可获得） | 459 | 所罗门/兽等 NPC 仍在分母里，标准不一 |
| **C. 按进度可获取（推荐）** | **CN 448 / JP 475** | 分母随版本变化，但符合玩家实际能抽到的范围；CN/JP 分母不同 |
| D. 只统计 5★ | 5★ 可获取 | 低星从者有高 HP/ATK 时名次失真；不推荐 |

## 5. 待确认（请拍板）

1. 「全从者」范围用 **CN 已实装可获取 448 / JP 可获取 475**（推荐），还是全 487 / CN 459？
2. 职阶用 `servant_class` 原值；特殊职阶 1 人显示 `1/1` 是否接受？
3. 并列用竞赛排名（1,2,2,4）；是否要「并列 X 人」小字？
4. 显示两行 `职阶第 x/y` + `全从者第 x/y` 且带总数，还是一项只显示名次？
5. 不可获得卡隐藏排名（推荐），还是显示 `—`？
6. JP 卡是否也按 JP 集合同步显示？

确认以上后，我再改 `core/card.py`、新增 `core/servant_rank.py`、模板/CSS、离线工具和测试。

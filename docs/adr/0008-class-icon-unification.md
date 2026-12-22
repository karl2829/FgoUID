# 0008. 职阶图标统一为官方菱形徽章

- 状态：accepted
- 日期：2026-12-22
- 相关：`docs/CARD-STYLE.md`、`docs/DATA-SOURCES.md`、`docs/modules/wiki-data.md`、`docs/modules/profile.md`

## 背景

职阶图标长期存在三套来源：`card/assets` 的 80px 官方菱形图、根 `assets/cls_*` 的混合 176px 符号/菱形图、
以及 `account_card` 运行时的 jsDelivr 金色职阶图。`assets/cls_beast*.png` 实际是问号占位，且同时被
「兽阶」和「未定位」语义复用；`BeastEresh`（艾蕾）等兽阶子类没有别名映射，导致「我的从者」直接引用
不存在的 `cls_beasteresh.png`。同一职阶在不同卡片出现不同画风、问号或空白。

## 选项

- **A. 统一官方菱形徽章（采用）**：单套根 `assets/cls_<class>{,_silver,_bronze}.png`，由
  `tools/make_class_icons.py` 从 fgo-wiki 官方 `assets/classes` 生成；`core/class_icons.py` 统一归一化和兜底；
  移除 `card/assets` 第二套职阶图标及 jsDelivr 普通职阶图标。冠位图标继续用 Atlas `ClassIcons/class1_*` 特殊例外。
- B. 保留两套，按卡片场景各用一套：维护成本高，已证明会持续漂移；不采用。
- C. 继续用无底板符号图标统一：与从者卡/游戏内视觉不一致，且需要重新做特殊职阶；不采用。

## 决定

1. 唯一规范素材为根 `assets/cls_<class>.png`（金）/`_silver`/`_bronze`（176×176），`assets/cls_unknown.png` 为未知/未定位占位。
2. `Beast*`（含 `BeastEresh`/`BeastIV` 等）→ `beast`；`loreGrandCaster`/`grandCaster` → `caster`；
   `U-OlgaMarie*`/`UnBeast` → `unknown`；其余未知值 → `unknown`。所有代码只调 `core/class_icons.py::icon_name()`。
3. 4/5★ 金、3★ 银、1/2★ 铜；兽阶官方无铜档时由银档染铜；缺文件链回退 `cls_unknown.png`，禁止输出 404 图片路径。
4. 删除 `card/assets` 职阶副本、`card/fetch.py` 职阶别名、`cls_1~7`/`cls_13` 备用图、`overrides/class_icons.json` 旧切片映射；
   冠位图标是独立官方套装，保留 Atlas 远程 `grandcls_*`。
5. 「未定位」改用 `cls_unknown.png`，不再与兽阶共用问号图。

## 影响

- 所有卡片统一画风和尺寸；Eresh 兽阶在「我的从者」等头像墙显示兽阶徽章；兽阶不再显示问号。
- `tools/make_class_icons.py` 负责重建素材；修改职阶别名/兜底只改 `core/class_icons.py`，并跑 `tests/test_class_icons.py`
  + 全量测试；部署时清缓存并复出素材卡/从者卡/档案/阵容/关卡配置代表图。

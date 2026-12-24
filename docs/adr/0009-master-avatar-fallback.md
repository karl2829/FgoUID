# 0009. 没有中意从者时的御主头像兜底

- 状态：accepted
- 日期：2026-12-24
- 相关：`docs/CARD-STYLE.md`、`docs/DATA-RULES.md`、`docs/modules/profile.md`、`docs/modules/summary.md`、`docs/modules/gacha-history.md`

## 背景

很多个人数据卡的御主身份块（我的从者/我的羁绊/我的图鉴/我的硬币/我的道具）、档案、抽卡记录、时间轴和旅程卡都使用玩家设置的「中意从者」头像。玩家没有设置中意从者时，旧实现会显示 `?` 或空 `<div class="noimg">`，卡片看起来像坏了。

## 选项

- **A. 按玩家性别用主角头像兜底（采用）**：`topLogin.userGame.genderType`（1 男 / 2 女）落 `model.gender`；无中意从者时取随包 `assets/master_face_equip00001.png`（男）/ `assets/master_face_equip00002.png`（女）；性别缺失默认男主头像。
- B. 继续显示 `?` / 空图：不满足「不要空头像」的实际使用诉求，不采用。
- C. 用最高等级从者顶替：语义错误，也违反中意从者是玩家主动设置的规则，不采用。

## 决定

1. `core/player_identity.py` 提供 `normalize_gender()` / `master_face_for()` / `push_face()`：有中意从者返回其头像与 URL；无则返回主角头像（URL 为空，读本地随包资源）。
2. `core/account_card.card_model()` 从 `userGame.genderType` 记录 `model.gender`；旧档缺该字段时不猜，默认男主头像，后续 `fgo刷新`/重新登录/导入后生效。
3. 兼容范围：`player_identity.build()` 的个人卡身份条；`account_card.profile_html()/card_html()`；`recent_record.build()`；`timeline.build()`；`journey_card._push_block()`；`item_list_card` 不把本地兜底头像过滤成空。
4. 无账号数据（`player_identity.build(None)`、身份条 owner 缺失）仍保留 `?`；中意从者文字仍显示「未设置」，不拿最高等级从者顶替。
5. 主角头像来自 Atlas（fgo-wiki `assets/masters/`，2026-12-24 按用户授权补齐）；FGOUID 随包只带男/女两张兜底图。

## 影响

- 没有设置中意从者的玩家不再看到空头像，身份条/档案/抽卡卡/旅程卡统一显示对应性别的御主头像。
- 旧档头像性别可能默认男主，直到刷新/重新登录/导入写入 `model.gender`；不会编造性别。
- 修改模板/样式后仍按既有规则清两处渲染缓存。

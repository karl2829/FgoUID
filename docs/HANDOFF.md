# 新会话上手（5 分钟）

> 这份给「完全没有上下文的下一个自己」。读完这页再动代码。
> 更细的操作步骤见 `MAINTENANCE.md`，数据口径见 `DATA-RULES.md`，视觉规范见 `CARD-STYLE.md`。

## 1. 三十秒背景

FGOUID 是 **GsCore（早柚核心）** 的 FGO 国服查询插件：**只做指令、不接 AI 对话**，
每条指令返回一张图。用户是真实玩家（测试期 9 人绑定），**数据准确性是第一优先级**，
一切数字要能追溯到：游戏登录快照 / fgo-wiki / Mooncell / Atlas API / Chaldea。

## 2. 东西都在哪

| 东西 | 位置 |
|---|---|
| 插件本体 | `/home/user/fgo/FGOUID`（分支 `master`）|
| 数据仓库 | `/home/user/fgo-wiki`（分支 `main`，dsh 已有 ACL 读写）|
| 预览图 | `/home/user/fgo/preview/` |
| 服务器 | `karl@YOUR_SERVER_HOST`，密钥 `~/.ssh/id_ed25519_gscore` |
| 容器 | `ng-gscore`，插件目录 `/opt/ng-data/gscore/plugins/FGOUID` |
| 用户数据 | 容器内 `/gsuid_core/data/FGOUID/`（**不在插件目录，重装不丢**）|
| 裸仓库 | `/opt/ng-data/repos/FGOUID.git`（服务器从这里 reset）|

## 3. 四条命令确认环境

```bash
cd /home/user/fgo/FGOUID
bash tools/test.sh                                   # 165 passed 才算正常
ssh -i ~/.ssh/id_ed25519_gscore karl@YOUR_SERVER_HOST \
    'docker ps --format "{{.Names}} {{.Status}}" | grep ng-gscore'
git log --oneline -1 && git -C /home/user/fgo-wiki log --oneline -1
cd /home/user/fgo && timeout 90 bash tools/ws_test.sh "fgo测试" 30   # 链路自测
```

## 4. 上线五步（顺序别乱）

```bash
# ① 提交
git add -A && git commit -m "..." && git push origin master && git push server master
# ② 服务器取代码
ssh ... 'cd /opt/ng-data/gscore/plugins/FGOUID &&
         git fetch /opt/ng-data/repos/FGOUID.git master -q && git reset --hard FETCH_HEAD -q'
# ③ 清渲染缓存（改模板/样式/卡片必做）
ssh ... 'docker exec ng-gscore sh -c "rm -f /gsuid_core/data/FGOUID/cards/*.img"'
# ④ 看有没有人在登录同步（有就等，见下）
ssh ... 'docker logs ng-gscore --since 5m 2>&1 | grep -E "同步进度|同步完成"'
# ⑤ 重启 + 确认
ssh ... 'docker restart ng-gscore'
ssh ... 'docker logs ng-gscore --since 2m 2>&1 | grep "插件FGOUID导入成功"'
```

**重启纪律**：日志里有「同步进度 x/y」且 x<y → **等它跑完**（首次同步几十秒到几分钟）；
没有同步 → 直接重启（维护者已授权）。只改文档/模板可以先 reset 不重启。

## 5. 功能进度总览（✅ 已上线 / ⚠️ 部分可用 / ⬜ 未做）

| 指令 | 状态 | 说明 |
|---|---|---|
| `fgo测试` `fgo帮助` `fgo诊断` | ✅ | 链路自检、帮助卡、自检 |
| `fgo登录` / `fgo确认` / `fgo刷新` / `fgo登出` | ✅ | 扫码登录、首同步、增量、解绑；`登陆` 也认 |
| `fgo档案` | ✅ | 御主档案卡（等级、御主礼装、数据统计）|
| `fgo从者 <名> [套号]` | ✅ | 详情卡；多套技能/宝具/形态可切换（`fgo玛修 2`，套号也认别名）|
| `fgo礼装` `fgo御主衣服` | ✅ | 礼装卡、御主礼装卡 |
| `fgo活动` `fgo卡池` | ✅ | 活动 / 卡池卡（含 UP、福袋标记）|
| `fgo日历` | ✅ | 活动日历 |
| `fgo图鉴` | ✅ | 收集率卡（5★/4★/3★ 分段）|
| `fgo我的羁绊 [职阶] [全部]` | ✅ | 从者羁绊一览（默认 10+，按等级分行；全部前 150）|
| `fgo抽卡记录` / `fgo全部抽卡记录` | ✅ | 年度记录 / 全部记录；昵称颜色码已解析；本年小结只在年度记录 |
| `fgo抽卡时间轴` | ✅ | 逐月双柱图 |
| `fgo年终总结 [年份]` | ✅ | 年度回顾卡（12 月中 ~ 次年 1 月中开放；带年份可查往年）|
| `fgo阵容 [活动] [从者] [N]` | ✅ | Chaldea 共享阵容；N=1~8（默认 4）；`fgo阵容 N操作` 查攻略 |
| `fgo羁绊加成 <礼装>` | ✅ | 11 张礼装名单已按 Mooncell 校订；日服礼装标「日服」|
| `fgo羁绊礼装 [从者]` | ✅ | 从者 → 羁绊礼装 |
| `fgo羁绊户口 [职阶/组数]` | ✅ | 按礼装组合分组、单档灵基计户口（`fgo从者羁绊户口` 仍可用）|
| `fgo周常`（`fgo日常`） `fgo硬币` | ✅ | 周常/月常、从者币 |
| `fgo别名`（查/加/删）| ✅ | 含「名字 职阶」写法 |
| `fgo今日老婆/老公` | ✅ | 随机从者卡 |
| `fgo反馈` / `fgo问题列表` | ✅ | 问题收集（只追加 jsonl）|
| `fgo设置` | ✅ | 开关：出图、语言、技能详略等 |
| 活动时间表 | ⚠️ | `overrides/event_schedule.json` 手工维护，需随版本更新 |
| 卡池短名 | ⚠️ | 52 条手工 + 3218 条自动；新池需补手工名 |
| 从者卡「多灵基属性」图片版 | ⬜ | 文字版已有「灵基属性：秩序·善 灵基1…」|
| 阵容卡攻略内容 | ⚠️ | `fgo阵容 N操作` 可用，内容源还在打磨 |

### 本轮（2026-12-04）改动

- 阵容卡重做：独立面板、礼装方图（56%）、👍+作者、冠位图标、按人数自适应头像、`N操作`
- 羁绊加成：11 张礼装名单按 **Mooncell 特性页**校订（兽科从者 62 位含灵衣条件）；
  「部分灵基达标」的从者头像右上角标 `灵基N`
- 羁绊户口：按礼装组合分组，户口数按**单档灵基**算（善/恶不叠加）；
  命中判定改成「wiki 名单 ∪ 条件文本」——兽科/灵衣/点名（所罗门）这类条件
  光靠特性算不出来；条件里的〔七骑士职阶〕按「任意七骑」匹配（之前当成了不存在的特性词）；
  多灵基从者改成**三档都算再取并集**，组合不同的（灵基1 / 灵基2·3）在卡上各占一行；
  户口卡同时包含日服已实装、国服未上的从者（挂「日」角标，头像走 JP 图库）；指令 `fgo羁绊户口`；
  修掉礼装缩略图「阶梯状」错位（`.chip` 同时写了 absolute/relative，后写生效导致块级堆叠）
- 灵基数据：`tools/sync_ascension.py`（58 位从者有灵基差异）
- 特殊从者：`tools/sync_special_servants.py` 复用 **wiki 登记表 + 官方解析器**，
  `fgo<名> 2` 切换套数（所长 2 套技能、玛修 3 形态、玉兔/卫宫/梅柳齐娜多宝具）
- 记录卡：昵称颜色码全解析；本年小结只在抽卡记录
- 登录/同步：首同步窗口收紧到 100 天、探针失败回落 75 天
- 特殊从者数据核对：梅柳齐娜/托勒密其实**没有**两套技能（登记表判据过宽，已改 false）；
  埃列什基伽勒重复的「宝具模组 2」在 wiki 生成器里按内容判重（wiki 提交 `8d0032da`）
- 多套技能/宝具收尾：修掉 `fgo<名> 2` 走别名捷径时丢套号的 bug（之前永远出第 1 套）；
  「阶段形象时」分段的技能（托勒密/梅柳齐娜/所长）现在按灵基过滤，切套只显示对应形态；
  伊丽莎白·巴托里 No.457 的两套形态宝具纳入（wiki `27590a68`）；套数提示改成
  「技能 X 套 · 宝具 Y 套」，多形态从者写「N 种形态」
- 线上报错结算：12-03 的 `羁绊加成卡渲染失败：'jp'` 已由 `e62e6f2` 修复（运行时补的达标
  从者没有 jp 字段），12-03 23:37 之后未再出现
- **数据源收口 P2 完成**（2026-12-06）：wiki 新增 `scripts/gen_bond_bonus_data.py`（Mooncell 特性页
  校订 → `data/bond_bonus_svt.json`）与 `data/ce_regions.json`；FGOUID 最后 2 个直连改读，
  **构建期零外网**；新增 `tests/test_data_contract.py` 门禁。对账：bond_bonus_svt 849/849、
  bond_bonus 0 差异。
- **数据源收口 P1 完成**（2026-12-06）：wiki 新增 `scripts/fetch_atlas_exports.py`（war/shop/gacha/
  basic_equip，raw/atlas 缓存 20h）与 4 个产物（bond_ce/gacha_ids/quests/shops）；FGOUID 4 个 sync
  改读产物，**构建期直连 9 → 2**（只剩 bond_bonus_svt / verify_bond_bonus）。对账全一致。
- **数据源收口 P0 完成**（2026-12-06）：wiki 产出 `data/ascension.json`、`data/servant_cno.json`、
  `data/ce_names.json`（`scripts/gen_machine_data.py`，带 schema/条数/时间戳/抓空保护）；
  FGOUID 三个 sync 改读产物，构建期直连 9 → 6；`ce_names` 也进了每日 `sync_all`。
  详见 `docs/WIKI-FIRST.md`。
- **扫码登录默认发「全部抽卡记录」**（2026-12-05，用户要求）：登录同步完成后用 `build_all()`
  构造全部记录卡（按五星获得时间平铺 + 历史卡池 TOP10），完成提示改为「已导出全部抽卡记录」；
  全部卡 80+ 骑时 hd 改同分辨率 WebP（144 骑 PNG 4.8MB）。
- **年度自选★5 / 歪池范围**（2026-12-05，karl 反馈）：
  - `overrides/year_pick.json` 维护每年自选次数与**送五星活动的时窗**（2026=1 次，
    1亿下载纪念 11-07 09:00~12-14 15:59；窗外的来源不明五星不判自选）
  - 没被 UP 池解释掉的常驻/剧情限定五星：前 N 只 → 自选；多余的 → 按当时开着的池记歪
  - 歪池范围：常驻任何石池可歪、剧情限定只有剧情/常驻池能歪、福袋无歪池、限定歪不出
  - `overrides/pool_spook.json` 可指定个别池「常驻+剧情限定都能歪」
  - 赠送 5 宝（所罗门）数量标识取 max(累计获得, 宝具等级)
- **每日数据同步（20:00）**：`tools/daily_sync.py` 编排 `wiki/scripts/sync_all.py` → `tools/sync_all.py`
  → 提交部署，cron 每天 20:00 跑一次（国服/日服晚上更新）。
  - 无新增数据时直接跳过落库（只看 `entities/` 是否变化，state 时间戳不算）
  - 落库失败/校验不过（五星分母、卡片数、玛修 forms）自动回滚 `fgo.db`、不部署
  - cron 环境没有代理变量 → 脚本内置 `127.0.0.1:7890` 默认代理，否则外网请求会挂死
  - 新增从者/礼装不需要手工补：wiki 增量拉取 → MD → 定向重建
- **国服 No.459 所罗门（2801200, pretender）补进图鉴**：Atlas CN 12-03 实装，但 wiki 的 CN 从者快照
  只有 458 个 → 图鉴分母一直 184。拉 raw+MD 后定向写入 DB（**不要全量 sync_from_wiki+sync_cards_all**：
  会把玛修手工 forms 卡冲成 8 段宝具、并清空 mystic_codes/ce_details），分母 184 → 185。
  ⚠ 新增从者建议走「临时库取单条 + 定向 INSERT」流程。
- **福袋归属纠错**（反馈：同一个福袋显示两只五星、日期不同）：没有逐抽记录时按「当时开着的池」
  推断归属，长期挂着的福袋（第2部通关应援/冲刺福袋）会被套到后面几个月抽到的五星上。
  新增 `fix_bag_attribution()`：福袋按「11 抽 = 一次购买」限容，同一池多出来的不同时刻五星
  挪到当时开着、还有空位的福袋池（优先 Destiny Order 职阶匹配），挪不动标「来源未确定」。
  ⚠ 老档案要 `fgo刷新` 一次才会重算。
- **`fgo我的羁绊` 上线**（原 `fgo羁绊`，避免和「羁绊加成/礼装/户口」撞前缀）：`core/bond_list.py` + `core/bond_list_card.py` + `templates/bond_list_card.html`；
  同步时把 `userSvtCollection.friendshipRank` 存进 `meta["bonds"]`（老用户要 `fgo刷新` 一次）；
  默认羁绊 10+，`全部` 看前 150，支持职阶筛选（剑/弓/枪/骑/术/杀/狂/盾/额外）
- **`fgo年终总结` 上线**（`core/summary.py` + `core/summary_card.py` + `templates/summary_card.html`）：
  12-15 ~ 次年 1-15 开放，带年份可查往年；含月度双柱、最欧/最非池、福袋/自选、五星墙。
  配套：`card_model(year=...)` 支持回顾上一年、`refresh_year_pool_draws()` 给老汇总档补池数据、
  `userprofile.save()` 跨年时把上一年模型存进 `meta.prev_model`（1 月还能看）

## 6. 立刻会踩的坑

| 坑 | 现象 | 对策 |
|---|---|---|
| 渲染缓存按 HTML 哈希 | 改了模板还是旧图 | 清 `cards/*.img` 后重启 |
| `sqlite3.Row` 不可赋值 | 加字段静默失败 | 先 `dict(row)` |
| 字符串 replace 不命中 | 改了没生效（如 `asc` 字段没进分组） | 改完 `python -m py_compile` + 跑单测 + 实渲染验证 |
| pytakumi 布局 | `flex-wrap` 会均分不换行、`absolute` 在 flex 里不可靠、空 `src` 直接抛错 | 用绝对定位 + 内联宽高；占位用 div |
| 同步探针 | 拿常驻池历史当边界 → 遍历几百个池 | 已收紧到 100 天；失败回落 75 天 |
| 插件配置缓存 | 改 `Plugins` 默认值对老用户无效 | `<data>/plugins_configs/FGOUID.json` |
| 图片 >4MB | base64 截断 | 用 `docker cp` 拷出来看 |

## 7. 待办（按优先级）

### 数据正确性（高）

1. ~~梅柳齐娜 / 托勒密的「技能模组」~~ **已核实（2026-12-04）**：CN/JP API 都只有技能 3
   有两个 priority 副本，且**名字相同、condQuestId=0**（同一技能的形态差异，不是两套模组）；
   技能 1/2 各一份 → 登记表判据过宽。`special_servants.json` 已改 `skill_modules: false`。
2. ~~埃列什基伽勒两个「宝具模组」内容相同~~ **已修（2026-12-04）**：`generate.py` 新增
   `dedup_identical_nps()`，不同 num 但名字/卡色/functions 全同的副本只留一份；
   已重生成 `entities/servants/CN/3300200.md`（现只有 1 个宝具块）。同 num 的强化前/后不受影响。
3. **4★ 活动/免费从者常不在 DB**（collectionNo 0）→ 图鉴与记录里会缺人。
4. **早期卡池无名字映射**（2017~2018 的 7 个池）：福袋次数只能给下限，已写进 `TODO.md` 已知限制。
5. 卡池短名：新池上线后 `python tools/make_pool_short.py`，太长的补 `overrides/gacha_short_manual.json`。

### 功能（中）

6. 从者卡「多灵基属性」图片版（文字版已完成）。
8. `fgo阵容 N操作` 的攻略内容源打磨。
9. 活动时间表 `overrides/event_schedule.json` 随版本手工更新（当前有冠位戴冠战 3 条）。

### 质量（低）

10. 新增卡片时补 `tests/`（当前 165 个，含 pyflakes 静态检查）。
11. 每日看一眼服务器日志：`grep -E "渲染失败|登录同步失败"`。

## 8. 跟用户沟通

- 中文回复，简洁，先给结论再给表格
- **不要宣称"改好了"**：出图/指令实测过再说，附预览图和验证命令
- 数据不确定就写「未知」；不要编名字、不要猜日期
- 每次上线后报告：改了什么、验证了什么、还剩什么问题

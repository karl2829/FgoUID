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

## 5. 最近做完的（2026-12-04 快照）

- 阵容卡（`fgo阵容`）：面板分格、礼装方图、👍/作者、冠位图标、按人数自适应头像、`fgo阵容 N操作` 查攻略
- 羁绊加成卡（`fgo羁绊加成`）：11 张礼装全部按 **Mooncell 特性页**校订名单；日服礼装标「日服」；
  「部分灵基达标」的从者头像右上角标 `灵基N`
- 从者羁绊户口（`fgo从者羁绊户口`）：按礼装组合分组，户口数按**单档灵基**计算（善/恶不叠加）
- 按灵基数据：`tools/sync_ascension.py`（Atlas `demonicBeastServant` 等），58 位有灵基差异
- 特殊从者：`tools/sync_special_servants.py` 复用 **fgo-wiki 登记表 + 官方解析器**，
  支持 `fgo<名> 2` 切换技能/宝具/形态套数（所长 2 套技能、玛修 3 形态、玉兔/卫宫多宝具）
- 抽卡记录：昵称颜色码全解析（`[RRGGBB]` 多段）、本年小结只在抽卡记录出现
- 登录/同步：`fgo登陆` 简体别名、首同步窗口收紧（100 天）、探针失败回落 75 天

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

## 7. 当前待办（按优先级）

1. **梅柳齐娜 / 托勒密的「技能模组」**：`special_servants.json` 标 `skill_modules: true`，
   但 raw JSON 里只有技能 3 有两个版本（其余各 1）→ `get_skill_modules()` 判为单模组。
   需要确认是登记表过时还是数据缺失。
2. **埃列什基伽勒**：重生成 MD 后两个「宝具模组」内容完全相同，去重后只保留 1 套。
3. **从者卡「多灵基属性」展示**：文字版已有「灵基属性：秩序·善 灵基1…」，图片版还没做。
4. 卡池短名继续人工补充（当前 51 条手工 + 3218 条自动）。
5. 阵容卡：`fgo阵容 N操作` 的攻略内容源还在打磨。

## 8. 跟用户沟通

- 中文回复，简洁，先给结论再给表格
- **不要宣称"改好了"**：出图/指令实测过再说，附预览图和验证命令
- 数据不确定就写「未知」；不要编名字、不要猜日期
- 每次上线后报告：改了什么、验证了什么、还剩什么问题

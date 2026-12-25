# FGOUID

<p align="center">
  <a href="https://github.com/karl2829/FgoUID"><img src="./assets/emblem.png" width="180" alt="FGOUID"></a>
</p>
<h1 align = "center">FGOUID</h1>
<h4 align = "center">🎮 FGO（国服）查询插件 · 不登录也能查 wiki🎮</h4>
<div align = "center">
        <a href="#丨安装方式">安装方式</a> &nbsp; · &nbsp;
        <a href="#丨功能">功能</a> &nbsp; · &nbsp;
        <a href="#丨常见问题">常见问题</a> &nbsp; · &nbsp;
        <a href="#丨加入群聊">加群</a> &nbsp; · &nbsp;
        <a href="./docs/HANDBOOK.md">完整指令表</a> &nbsp; · &nbsp;
        <a href="./docs/AI-INSTALL.md">AI 一句话安装</a>
</div>

> 📁 **想改代码 / 让 AI 接手？** 先看 [`AGENTS.md`](./AGENTS.md) —— 目录职责、文件放置规则、数据来源分工都在那一页，
> 各目录另有 `README.md` 逐文件说明用途。

## 丨这是什么

> **本插件为 [早柚核心 (gsuid_core)](https://github.com/Genshin-bots/gsuid_core) 的扩展，只做指令查询，不涉及 AI。**

给 FGO 玩家用的查询插件，有公共WIKI查询、个人数据查询、Chaldea阵容等内容。

**推荐用 `fgo导入` 上传一次抓包数据**。

## 丨特性

- **免登录就能用**：从者、礼装、御主衣服、活动、卡池、日历、别名库全部走本地快照，漏网查询 0.5s 出图
- **7,000+ 条内置别名**：`fgoC呆`、`fgo宝石翁`、`fgo金闪闪` 直接命中，还能自己加
- **Chaldea 阵容**：`fgo阵容 弓冠` 直接看高分阵容、3T 操作脚本，冠位副本常驻可查
- **羁绊加成速查**：`fgo羁绊加成 术` 一次列出该职阶能用的全部加成礼装
- **从者中文试译**：日服先行、国服未实装的从者默认提供中文试译卡，卡片/资料标「日服试译 · 非官方」；`fgo从者 <名> 日` 保持日文原文
- **个人数据卡片**：御主档案 / 召唤记录 / 周常 / 从者币，四张卡统一视觉
- **离线优先**：查询不联网，服务器上有完整快照，接口挂了也不影响查 wiki

## 丨安装提醒

> **注意：该插件为 [早柚核心 (gsuid_core)](https://github.com/Genshin-bots/gsuid_core) 的扩展，具体安装方式可参考 [GenshinUID](https://github.com/KimigaiiWuyi/GenshinUID)**
>
> 依赖会在插件加载时自动安装（gsCore 的 `AutoInstallDep`），不需要手动 `pip install`
>
> 首次安装后 **必须重启 core** 才会生效

## 丨安装方式

### 方式 A：手动 clone（当前就用这个）

```bash
cd gsuid_core/gsuid_core/plugins
git clone https://github.com/karl2829/FgoUID.git
```

> clone 后默认目录名是 `FgoUID`，直接就是 GsCore 的插件目录；无需再手动新建/改名目录。
> 老教程里安装成 `FGOUID` 目录的也能继续用。插件配置项名跟随目录名（默认 `FgoUID`），数据目录固定为 `data/FGOUID`。

然后重启 core：

```bash
# 容器部署
docker restart <你的 gscore 容器名>
# 或者直接在群里发
gs重启
```

### 方式 B：让 core 自己装（等上架后可用）

```
core安装插件FGOUID
gs重启
```

> 插件商店的名单在 [docs.sayu-bot.com/plugin_list.json](https://docs.sayu-bot.com/plugin_list.json)，
> FGOUID **暂时还没上架**，所以现在发这条会提示找不到。仓库里已经备好登记用的条目：
> [`docs/plugin_list_entry.json`](./docs/plugin_list_entry.json)，上架后这条就能用。

### 依赖

| 包 | 用途 |
|---|---|
| `pytakumi==0.1.5` | HTML/CSS → 图片渲染（所有卡片） |
| `pillow` | 图片处理、阵容卡 |
| `qrcode` | 扫码登录的二维码 |

`pyproject.toml` 里已声明，gsCore 会自动装；手动装的话：

```bash
pip install -r requirements.txt
```

### AI 一句话安装

把 [`docs/AI-INSTALL.md`](./docs/AI-INSTALL.md) 整段发给你的 AI 助手，它就会按步骤装好并自检。

## 丨更新

插件本体和**游戏数据（`data/fgo.db`）在同一个仓库里**，所以：

> **更新插件 = 数据也一起更新**（新从者/新礼装/新卡池都在 DB 里）。

### 手动 clone 安装的

```bash
cd gsuid_core/gsuid_core/plugins/FgoUID   # 老安装可能是 FGOUID，按实际目录名
git pull
# 重启 core 生效
docker restart <你的 gscore 容器名>
# 或群里发：gs重启
```

- 仓库每天 **20:00** 自动提交数据，新从者/新活动上线后拉一次即可；
- **不要改插件目录里的文件**（尤其 `data/fgo.db`），否则 `git pull` 会冲突；
- 只更新**你自己账号**的数据用 `fgo刷新`（增量），和插件更新是两回事；
- 第一次安装后必须重启 core 才会加载插件。

### 插件商店安装的

在商店里点「更新」（或按 GsCore 的插件更新命令）后重启 core。

### 更新后出问题

```bash
# 看日志
docker logs <容器名> --since 10m | grep -E "FgoUID|FGOUID|Traceback"
# 回滚到上一个版本
git log --oneline -5
git checkout <上一个提交>
docker restart <容器名>
```

另外：`fgo-wiki` **只是维护者侧的数据源**，普通用户不需要安装它。

## 丨首次使用

装好后先在群里发这几条确认链路：

| 指令 | 预期 |
|---|---|
| `fgo测试` | 回「FGOUID 插件链路正常 ✅」 |
| `fgo帮助` | 出一张指令帮助卡 |
| `fgo摩根` | 出从者卡（首次要现下素材，会慢） |
| `fgo下载资源` | 后台预热素材；**仅管理员（GsCore masters）可用**，普通用户可忽略 |

想查个人数据：

```
fgo导入        # 推荐：私聊先发抓包响应 .txt/.json/.php，再发 fgo导入（不扫码）
fgo导入帮助    # 抓包导入完整步骤（找 topLogin、私聊发文件、区服写法）
fgo登录        # 备选：扫码授权（约 1 小时有效）
fgo档案
```

## 丨功能

<details><summary>查询 · 从者 / 礼装 / 御主衣服 / 别名</summary><p>

| 指令 | 说明 |
|---|---|
| `fgo<名称>` | 直接查从者、礼装、御主衣服，内置别名也能打 |
| `fgo从者 [职阶] <名称>` | 从者卡：六维、宝具、技能（重名加职阶）；ATK/HP 下方显示职阶/全从者排名（JP 可获取 475 口径，不可获得显示 `-`） |
| `fgo立绘 <名/编号>` / `fgo<名>立绘` | 从者 4 张原始立绘 2×2 拼图；底部透明叠加信息（第三张：职阶/星级/名称/No./画师/声优；第四张：来源/版权） |
| `fgo礼装 <名称>` | 礼装卡：未破/满破效果、COST |
| `fgo御主衣服 <名称>` | 御主衣服：技能逐级数值 |
| `fgo素材 <素材名> [常驻|活动|全部]` / `fgo刷素材 <素材名>` | 素材掉落：默认真日常驻自由本/白纸化/常驻戴冠战；`活动` 查日服最近一年（含当前/未来）限时活动本（国服未来一年参考），`全部` 常驻+活动（CN 素材名/地点优先，只查可刷取素材，样本≥100；显示推荐等级，其他掉落带图标并按阵容配置顺序，逐面敌人配置；非官方掉率） |
| `fgo从者素材 <从者>` / `fgo<从者>素材` | 从者素材需求：灵基再临、技能强化、再临与技能总计、追加技能强化四段素材与 QP（公共版，不显示个人持有）|
| `fgo从者素材规划 <从者>` / `fgo<从者>素材规划` | 从者素材规划：公共素材 + 本人持有道具/QP，按当前格需求标绿/红；未绑定或旧档缺道具数据回退公共版并提示 |
| `fgo<名称>别名` | 反查这个条目有哪些叫法 |
| `fgo别名添加 <名称> <叫法>` | 加叫法（全机器人共用） |
| `fgo别名删除 <叫法>` | 删叫法 |

</p></details>

<details><summary>阵容 · Chaldea 共享配队</summary><p>

| 指令 | 说明 |
|---|---|
| `fgo阵容` | 当前活动最高难度的前 3 队，回 1/2/3 看 3T 操作 |
| `fgo阵容 <活动名>` | 指定关卡，支持 `剑冠`/`术冠`/`额外冠`、关卡 ID、从者名 |
| `fgo阵容 <关卡> <从者>` | 两段式：这个关卡里谁用过该从者 |
| `fgo阵容 下个活动` | 日服进度前瞻（国服还没开的下一个活动） |
| `下一页` | 翻页 |

</p></details>

<details><summary>羁绊加成 · 礼装 ↔ 从者速查</summary><p>

| 指令 | 说明 |
|---|---|
| `fgo羁绊加成` | 列出全部条件限定型加成礼装 |
| `fgo羁绊加成 <礼装名>` | 达标从者（默认常规七骑 + 5★/4★） |
| `fgo羁绊加成 <礼装名> 剑` | 只看某个职阶（`ex`/`ex1`/`ex2` 看特殊职阶） |
| `fgo羁绊加成 <礼装名> 全部` | 包含低星 |
| `fgo羁绊加成 术` | 反查：这个职阶能用的全部加成礼装（戴冠战用） |
| `fgo羁绊加成 <从者名>` | 这骑能吃到哪些加成礼装 |

</p></details>

<details><summary>个人数据 · 需要一次授权</summary><p>

| 指令 | 说明 |
|---|---|
| `fgo导入` | 上传 `topLogin` 抓包数据建档（**推荐**，不扫码、不掉线）；私聊先发 `.txt/.json/.php` 响应文件（支持 HTTP 头 / URL 编码 / base64 / gzip），再发 `fgo导入 [苹果/安卓/渠道]`；成功后默认发「全部抽卡记录」卡；也支持 `fgo导入 <响应直链>` |
| `fgo导入帮助` | 查看抓包导入步骤（找 `ac.php` 的 `_key=toplogin` 响应对应 POST → 私聊发文件 → 再发 `fgo导入`）；也认 `导入教程` / `导入说明` |
| `fgo登录` | 扫码授权（不建议：约 1 小时失效，可能顶号） |
| `fgo刷新` | 免扫码增量更新 |
| `fgo档案` | 资源 / 图鉴 / 冠位助战 / 通关 TOP5 |
| `fgo抽卡记录` | 当年五星记录（按获得时间倒序、卡池分组）、出货率、近期卡池 |
| `fgo全部抽卡记录` | 全部五星时间线 + 历史抽数最高的卡池 TOP 10 |
| `fgo抽卡时间轴` | 近 12 个月五星/抽数双柱 + 数据分析 |
| `fgo年终总结 [年份]` | 年度档案（V5 定版）：战历/AP 与金苹果、抽卡/出货率/五星墙、玩法标签 XP 画像、年度回望与下一站（12 月 27 日 ~ 次年 1 月 15 日开放；2026 年度已提前至 12 月 24 日开放并定版） |
| `fgo从者素材规划 <从者>` / `fgo<从者>素材规划` | 素材需求 + 我的持有道具/QP（逐格绿/红；未绑定或旧档缺道具数据回退公共版并提示）|
| `fgo周常` | 御主任务 / 圣晶片 / 每月兑换 |
| `fgo硬币` | 从者币排行，或单个从者 |
| `fgo登出` | 解绑并删除本地数据 |

</p></details>

<details><summary>活动 / 卡池 / 日历</summary><p>

| 指令 | 说明 |
|---|---|
| `fgo活动 [关键词]` | 活动列表，带词搜历史 |
| `fgo卡池 [关键词]` | 在开卡池时间轴，带词搜历史 |
| `fgo日历` | 官网公告里的当前/未来活动 |

</p></details>

<details><summary>趣味 / 设置 / 反馈</summary><p>

| 指令 | 说明 |
|---|---|
| `fgo今日老婆` | 每天一位（女性 + 性别不明），粉色卡 + 官方召唤台词 |
| `fgo今日老公` | 每天一位（男性 + 性别不明），蓝色卡 |
| `fgo<名称>` | 从者／礼装／御主衣服／别名；**只有名称对得上才回应**，闲聊不会被抢答 |
| `fgo图鉴` | 五星图鉴（按实装倒序，标已获得/未获得/不可获得）|
| `fgo图鉴 四星` | 四星图鉴 |
| `fgo我的羁绊 [职阶] [全部]` | 从者羁绊一览：默认羁绊 10 及以上、按等级分行；`全部` 看前 150 位 |
| `fgo羁绊户口 [职阶/EX1/EX2/户口数]` | 按羁绊加成礼装组合分组；默认前 15 组，数字筛户口 |
| `fgo图鉴 五星 弓` | 按职阶筛选（剑弓枪骑术杀狂裁仇月癌 AE 降临 伪装 盾 兽）|
| `fgo设置` | 语言/画质/技能/数据进度/公告/抽卡记录，改完当场生效；出图固定开启 |
| `fgo设置限频 <次数>` | 每分钟指令上限，0 = 不限（默认 12） |
| `fgo下载资源` | 后台预热素材（仅管理员）|
| `fgo问题 <模块> <描述>` | 问题反馈，只发 `fgo问题` 看格式 |
| `fgo帮助` | 帮助卡 |

</p></details>

> 完整指令表、数据口径、部署细节见 [docs/HANDBOOK.md](./docs/HANDBOOK.md)；发布前检查与版本管理见 [docs/RELEASE.md](./docs/RELEASE.md)。

## 丨常见问题

<details><summary>第一次查从者卡很慢（10s+）</summary><p>

服务器回源带宽只有 ~130KB/s，一张卡要下 3~5 个素材。让管理员发一次 `fgo下载资源` 后台预热，之后就快了；普通用户不发也只能首次慢一点。

</p></details>

<details><summary>卡片不显示 / 报渲染失败</summary><p>

多半是 `pytakumi` 没装上。手动装一次：

```bash
pip install pytakumi==0.1.5
```

然后 `gs重启`。仍然不行时插件会自动降级成纯文字（出图固定默认开启，无需关闭开关）。

</p></details>

<details><summary>fgo刷新 提示「登录会话已失效」</summary><p>

扫码会话约 1 小时过期。重新 `fgo登录` 一次，或者改用 `fgo导入`（不需要会话）。

</p></details>

<details><summary>查某个从者出来好几张卡</summary><p>

同名的从者会有多张（阿尔托莉雅有 6 位）。指令后面加职阶区分：`fgo从者 弓 阿尔托莉雅`。

</p></details>

<details><summary>想关掉某些功能 / 限制刷屏</summary><p>

`fgo设置` 看当前配置；`fgo设置限频 20` 调每分钟上限；管理员可以 `fgo拉黑 <QQ>` 直接屏蔽。

</p></details>

## 丨加入群聊

[点击链接加入群聊【FGOUID许愿群】](https://qm.qq.com/q/iof2yzhMBy)

群号：**133819066**

装插件、报问题、许愿新指令。

## 丨其他

- 数据来源：fgo-wiki 快照、[Atlas Academy](https://atlasacademy.io/)、[Chaldea](https://chaldea.center/) 社区共享阵容、B 站官网公告
- 个人数据仅在本地解析，**不上传**、不用于任何统计
- 本项目仅供学习交流，请勿用于商业用途；FGO 相关素材版权归 TYPE-MOON / FGO PROJECT 所有
- [MIT License](./LICENSE)

---

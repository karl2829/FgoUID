# AI 一句话安装 FGOUID

> 把下面 **「给 AI 的话」** 整段复制给任意具备终端权限的 AI 助手（Claude Code / Cursor / Codex / Copilot 均可），
> 它会自己判断环境、装插件、重启 core 并自检。
> 如果不放心让 AI 动你的服务器，看文末的「人工三步」。

---

## 给 AI 的话（复制这一段）

```
帮我在这台机器上安装 FGOUID 插件（FGO 国服查询插件，GsCore 扩展），装完自检并告诉我结果。

背景：
- 目标插件仓库：https://github.com/karl2829/FgoUID.git
- 它运行在 gsuid_core（早柚核心）上，是 GsCore 的插件，不是独立服务
- 依赖由 gsCore 的 AutoInstallDep 自动安装；pyproject.toml 里已声明 pytakumi==0.1.5 / pillow / qrcode

请按顺序做，每步失败就停下来告诉我具体报错：

1. 找到本机 gsuid_core 的插件目录（通常是 <gsuid_core>/gsuid_core/plugins，
   容器部署时用 `docker ps` 找到 gscore 容器，再 `docker exec <容器> ls /gsuid_core/gsuid_core/plugins` 确认）。
2. 在插件目录里 clone：
   git clone --depth 1 https://github.com/karl2829/FgoUID.git
   默认目录名 FgoUID（GsCore 以目录名作为插件名）；如果目录已存在，改成 cd FgoUID && git pull --ff-only。
   国内服务器直连 GitHub 可能失败（GnuTLS recv error / 443 超时），按顺序试：
     a. 直接重试一次（多数是偶发）
     b. 加 --depth 1 只拉最新提交（体积从 ~80MB 降到 ~17MB）
     c. 换镜像：git clone https://ghproxy.net/https://github.com/karl2829/FgoUID.git
     d. 下载压缩包：curl -L https://codeload.github.com/karl2829/FgoUID/tar.gz/refs/heads/master | tar xz
        然后 mv FgoUID-master FgoUID
3. 确认插件目录（默认 FgoUID）里有 __init__.py、commands/、pyproject.toml、templates/、data/fgo.db（冻结 bootstrap 库，可启动时自动更新运行时 DB）。
4. 重启 core（容器：docker restart <容器名>；裸机：按你的 supervisor/systemd 方式重启）。
5. 等 15 秒，然后看日志确认插件加载：
   docker logs <容器名> --since 2m | grep -i fgo
   出现 FGOUID 相关日志或没有 ImportError 即算成功。
6. 让用户在群里（或私聊机器人）依次发：
   fgo测试            → 应回「FGOUID 插件链路正常 ✅」
   fgo帮助            → 应出一张帮助卡图片
   fgo摩根            → 应出一张从者卡（首次较慢）
   如果 fgo测试 没反应，检查插件是否 enabled、命令前缀是否为 fgo。
7. 告诉用户：`fgo下载资源` 仅管理员可用；默认热点（头像/道具图标/技能图标/五星单张立绘）会自动补齐，普通用户直接查询即可，首次出图慢属正常。

自检通过标准（缺一项就算没装好）：
- 日志出现 `✅ 插件FgoUID导入成功!`（老目录 FGOUID 会显示 `插件FGOUID导入成功`），且没有 ImportError / Traceback
- `fgo测试` 回「FGOUID 插件链路正常 ✅」
- `fgo帮助` 出帮助卡图片
- `fgo摩根` 出从者卡图片（首次较慢，要下立绘）
- `docker exec <容器> ls /gsuid_core/data/FGOUID` 里能看到 users/（账号数据目录）

注意：
- 不要修改插件源码，不要 pip install 到系统 Python（gsCore 用自己的 venv）
- **删除/重装插件前先备份用户数据**：`cp -a <gsuid_core>/data/FGOUID /tmp/FGOUID-data-backup`
  （2026-12 起用户汇总档存在 GsCore 资源目录，重装插件不会丢；但老版本存在插件目录里）
- 如果 gsCore 版本过低导致加载失败，告诉我版本号，我再看兼容性
```

---

## 人工三步（不想让 AI 动手时）

```bash
# 1. 进插件目录并 clone
cd <gsuid_core>/gsuid_core/plugins
git clone https://github.com/karl2829/FgoUID.git

# 2. 重启
docker restart <gscore 容器名>

# 3. 群里验证
#    fgo测试  → FGOUID 插件链路正常 ✅
```

更省事：直接对机器人发 `core安装插件FGOUID`，再发 `gs重启`。

---

## 给 AI 的补充信息（判断问题用）

| 项 | 值 |
|---|---|
| 插件名 | `FGOUID` |
| 命令前缀 | `fgo`（帮助里所有指令都以它开头） |
| 入口 | `__init__.py` 装配；`commands/` 按 `docs/modules` 拆分；`commands/runtime.py` 初始化 `sv = SV("FGO查询")` 并延迟注册 |
| 依赖 | `pytakumi==0.1.5`、`pillow>=10,<14`、`qrcode>=7` |
| 数据 | 仓库 `data/fgo.db` 是冻结 bootstrap；运行时 DB 在 `<gsuid_core>/data/FGOUID/fgo.db`，由插件从 GitHub Releases 自动更新 |
| 用户数据 | `<gsuid_core>/data/FGOUID/`（users 汇总档、sessions 会话、art 素材缓存、cards 出图缓存）|
| 最小 GsCore | 0.10.x（用到 `SV` / `on_command` / `on_prefix` / `on_fullmatch`） |
| 渲染失败时 | 插件会自动降级成纯文字，不会崩；出图固定默认开启，不再提供关闭开关 |

### 常见加载失败原因

| 现象 | 原因 | 处理 |
|---|---|---|
| 日志里 `ImportError: pytakumi` | 依赖没装上 | `pip install pytakumi==0.1.5`（装到 gsCore 的 venv） |
| `takes 2 positional arguments but 3 were given` | GsCore 版本太老，`on_command` 包装行为不同 | 升级 gsCore |
| 发指令没反应 | 插件没 enabled / 前缀冲突 | Web 控制台里检查 FGOUID 是否启用 |
| 出图空白 | 素材没下到 | 等待默认热点自动补齐，或发 `fgo下载资源`；检查服务器能否访问 `static.atlasacademy.io` |

---

## 加入群聊

[点击链接加入群聊【FGOUID许愿群】](https://qm.qq.com/q/iof2yzhMBy)

群号：**133819066**

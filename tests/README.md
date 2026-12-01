# 单元测试

只覆盖**纯逻辑**（解析、筛选、分页、星级、别名、缓存 key 这类），
不碰 pytakumi 渲染、不联网——所以本地没有 GsCore 也能跑。

## 跑法

```bash
bash tools/test.sh          # 推荐，自动用仓库外的 .venv
# 或
pytest -c tests/pytest.ini tests
```

为什么带 `-c tests/pytest.ini`：插件根目录有 `__init__.py`（import 需要 gsuid_core），
pytest 默认会把 `tests/` 当成 `FGOUID.tests` 包去加载，从而触发根 `__init__.py` 报错。
把配置放在 `tests/` 下、rootdir 落在 `tests/`，就不会往上找包。

## 覆盖范围

| 文件 | 覆盖 |
|---|---|
| `test_stars.py` | 星级格式 `★N`、稀有度配色 |
| `test_fun_waifu.py` | 老婆/老公池性别分流、同日幂等、最近 N 天不重复 |
| `test_feedback.py` | 反馈模块解析、落盘、列表 |
| `test_db.py` | 图鉴编号解析、别名反查、召唤台词、羁绊表 |
| `test_settings.py` | 默认值、scope 隔离、取值解析 |
| `test_chaldea_pure.py` | 队伍载荷解码、日文名转写、关卡 ID 解析 |
| `test_bond_card_pages.py` | 羁绊卡分页上限、职阶筛选、职阶限定礼装排最前 |
| `test_aliases.py` | 别名加/删/冲突/保留字 |
| `test_search_resolve.py` | 统一检索（内置别名 / 自定义 / 图鉴编号） |
| `test_alias_card.py` | 别名卡模型（从者/礼装/御主衣服） |
| `test_parse_bond.py` | 指令参数解析（含粘连写法） |

## 加新测试

1. 新建 `tests/test_xxx.py`
2. 写 `tmp_data` 夹具会自动把可写数据目录指到临时目录（`conftest.py`），不会污染真实运行数据
3. 只测纯函数；要测渲染就 mock 掉 `render.available()`

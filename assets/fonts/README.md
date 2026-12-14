# 字体

| 文件 | 来源 | 许可 | 用途 |
|---|---|---|---|
| `DejaVuSans.ttf` | DejaVu 项目 | 免费 | 数学符号兜底 |
| `ShipporiMincho-Bold.subset.ttf` | [Shippori Mincho B1](https://github.com/fontdasu/ShipporiMincho) | OFL（见 `OFL-ShipporiMincho.txt`）| 日文衬线（宝具名/标题），开源近似 FOT-テロップ明朝 |
| `NotoSerifSC-Black.subset.ttf` | [Noto Serif SC](https://fonts.google.com/noto/specimen/Noto+Serif+SC) | OFL（见 `OFL-NotoSerifSC.txt`）| 中文衬线（宝具名/标题），覆盖简体 |

> 两个衬线字体都是**子集**：只保留 wiki 数据里实际出现的字符（约 3500 字），
> 体积 1.4MB / 1.7MB。重新生成见 `tools/subset_fonts.py`。

## 本地商业字体（可选，不入库）

想 100% 还原 FGO 官方字形，可以把自备的字体放到 `assets/fonts_local/`：

```
assets/fonts_local/
  FOT-TelopMinProN-B.otf        # FOT-テロップ明朝（FGO 宝具名/标题）
  test-tsukuaoldminpr6n-b.otf   # 筑紫Aオールド明朝
  方正小标宋_GBK.ttf
```

- 目录已 gitignore，不会提交；`git reset --hard` 也不会删除本地文件。
- 启动时自动加载，字体栈优先级：**Telop > 筑紫 > Shippori Mincho > Zen Old Mincho > Noto Serif SC**。
- 这些是**商业字体**，请确认自己有授权；插件只负责加载，不分发。

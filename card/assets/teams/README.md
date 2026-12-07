# 阵容卡素材（HTML 版）

> 2026-12 起阵容卡改为 HTML，PIL 版用到的 `listframes*_bg.png`、`star_single.png` 已删除。


| 文件 | 来源 | 许可 |
|---|---|---|
| `thumb_up.png` | [Bootstrap Icons](https://github.com/twbs/icons) `hand-thumbs-up-fill` | MIT |

`thumb_up.png` 是 128px 的白色版本（去掉透明边），出图时用 `_tint()` 染成金色。
重新生成：

```bash
curl -s -o bs.svg https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/icons/hand-thumbs-up-fill.svg
python3 - <<'PY'
import cairosvg, io
from PIL import Image
svg = open('bs.svg').read().replace('currentColor', '#FFFFFF')
png = cairosvg.svg2png(bytestring=svg.encode(), output_width=128, output_height=128)
im = Image.open(io.BytesIO(png)).convert('RGBA')
im.crop(im.split()[3].getbbox()).save('card/assets/teams/thumb_up.png')
PY
```

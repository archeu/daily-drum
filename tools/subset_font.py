#!/usr/bin/env python3
"""把得意黑（Smiley Sans）裁成只含页面用字的小字体，输出 fonts/display.woff2。改了文字以后重跑。

依赖：pip install fonttools brotli
用法：python3 tools/subset_font.py 得意黑的路径/SmileySans-Oblique.ttf
下载：https://github.com/atelier-anchor/smiley-sans/releases
许可：SIL OFL 1.1。裁剪后的字体不能沿用保留字体名，所以改名为 DrumDisplay。
"""
import sys
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
chars = {c for f in ("data.js", "index.html", "app.js") for c in (ROOT / f).read_text(encoding="utf-8") if ord(c) > 0x2000}
chars |= {chr(c) for c in range(0x20, 0x7F)}
font = TTFont(sys.argv[1])
missing = sorted(chars - {chr(c) for c in font.getBestCmap()})
opt = subset.Options(); opt.flavor = "woff2"; opt.layout_features = ["*"]
s = subset.Subsetter(opt); s.populate(unicodes=[ord(c) for c in chars]); s.subset(font)
for r in font["name"].names:
    if r.nameID in (1, 3, 4, 6, 16): r.string = "DrumDisplay"
out = ROOT / "fonts" / "display.woff2"
font.flavor = "woff2"; font.save(out)
print(f"{len(chars)} 个字，{out.stat().st_size // 1024} KB；字体里没有的字：{''.join(missing) or '无'}")

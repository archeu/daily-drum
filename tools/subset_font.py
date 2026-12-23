#!/usr/bin/env python3
"""裁毛笔字体：只留页面用得到的字。改过 data.js、index.html 或 app.js 里的字，就重新跑一次。

依赖：pip install fonttools brotli
用法：python3 tools/subset_font.py        原字体第一次会自动下载到 tools/.fonts（不进仓库）

fonts/title.woff2  志莽行书，只写鼓面上的题目
fonts/chant.woff2  马善政楷，四句词、歌词、小标题和古诗文
fonts/latin.woff2  Kaushan Script，英文歌词
fonts/kana.woff2   Yuji Boku，日文歌词
四款都是 SIL OFL 1.1，许可在 fonts/OFL.txt。
"""
import re, urllib.request
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "tools" / ".fonts"
BASE = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
read = lambda f: (ROOT / f).read_text(encoding="utf-8")
data = read("data.js")

join = lambda pattern, text=data: "".join(re.findall(pattern, text))
titles = join(r'title: "([^"]*)"')
lines = "".join(join(r'"([^"]*)"', m) for m in re.findall(r"lines: \[(.*?)\]", data, re.S))
poems = join(r'old: \{ line: "([^"]*)"') + join(r'old: \{ line: "[^"]*", by: "([^"]*)"')
songs = join(r'lang: "zh", words: "([^"]*)"'); kana = join(r'lang: "ja", words: "([^"]*)"'); latin = "".join(map(chr, range(0x21, 0x7F))) + "’"
stages = join(r'\bname: "([^"]*)"', data[data.index("STAGES"):data.index("window.BGM")])
heads = join(r"(?s)<h[12][^>]*>(.*?)</h[12]>", read("index.html")) + "".join(l for l in read("app.js").splitlines() if re.search(r'\$\("(nowLabel|cheerName)"\)', l))

for out, src, text in [("title", "zhimangxing/ZhiMangXing-Regular.ttf", titles), ("chant", "mashanzheng/MaShanZheng-Regular.ttf", titles + lines + poems + stages + heads + songs),
                       ("latin", "kaushanscript/KaushanScript-Regular.ttf", latin), ("kana", "yujiboku/YujiBoku-Regular.ttf", kana)]:
    ttf = CACHE / src.split("/")[1]
    if not ttf.exists():
        CACHE.mkdir(parents=True, exist_ok=True); urllib.request.urlretrieve(BASE + src, ttf)
    font = TTFont(ttf, recalcTimestamp=False); chars = {c for c in text if ord(c) > 0x7F or out == "latin" and c != " "}
    lack = sorted(c for c in chars if ord(c) not in font.getBestCmap())
    opt = subset.Options(); opt.flavor = "woff2"; opt.layout_features = ["vert", "vrt2"]; opt.hinting = False
    s = subset.Subsetter(opt); s.populate(unicodes=[ord(c) for c in chars] + [0x20]); s.subset(font)
    for r in font["name"].names:
        if r.nameID in (1, 3, 4, 6, 16): r.string = "Drum" + out.capitalize()
    path = ROOT / "fonts" / f"{out}.woff2"; font.flavor = "woff2"; font.save(path)
    print(f"{path.name}：{len(chars)} 个字，{path.stat().st_size // 1024} KB；字体里没有、会用系统楷体补的：{''.join(lack) or '无'}")

# 每日一鼓

每天一段鼓点，一仗要打。打开：https://archeu.github.io/daily-drum/

- **鼓**：点一下，放一段约 20 秒的曲子，四句词跟着鼓点出来。曲子由浏览器现场合成，没有用任何音频素材。
- **这一仗**：六段路线，每段五仗，从开口问人到认准一件长期做的事。打完一仗才出下一仗，鼓边多一颗铜钉。
- **听、看、背**：每天一首歌、一句影视原话和它的桥段、一句古诗文。歌只写介绍，不放歌词。

战绩只存在浏览器本地，不上传，页面没有统计脚本。

## 改内容

文字都在 `data.js`。改完运行一次 `python3 tools/subset_font.py SmileySans-Oblique.ttf` 重新裁字体，再推送，GitHub Pages 会自动更新。

本地预览：`python3 -m http.server`，加 `?d=2026-12-25` 可以看某一天。

标题字体裁自得意黑（Smiley Sans），SIL OFL 1.1，许可见 `fonts/OFL.txt`。

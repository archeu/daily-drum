#!/usr/bin/env python3
"""上线前的检查：真开一个浏览器，把页面从头用一遍。约半分钟，全部通过才推送。

依赖：pip install playwright && playwright install chromium
用法：python3 tools/check.py            只检查
      python3 tools/check.py 截图目录    顺便存几张截图，自己看一眼版面
"""
import asyncio, datetime, http.server, json, sys, threading
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
FIRST = datetime.date(2026, 12, 21)          # 第一天，和 app.js 里的 dayNo 一致
TODAY = datetime.datetime(2026, 12, 30, 12)  # 检查时把浏览器的“今天”固定在这一天
KEY = "daily-drum.v1"
bad, errors = [], []


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=str(ROOT), **k)
    def log_message(self, *a): pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{server.server_port}/"


def check(name, ok, detail=""):
    print(("通过  " if ok else "不对  ") + name + ("" if ok else f"：{detail}"))
    if not ok: bad.append(name)


async def new_page(browser, w=390, h=844, now=TODAY):
    ctx = await browser.new_context(viewport={"width": w, "height": h}, timezone_id="Asia/Bangkok")
    page = await ctx.new_page()
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    if now: await page.clock.set_fixed_time(now.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=7))))
    return page


async def content(browser):
    page = await new_page(browser); await page.goto(URL)
    r = await page.evaluate("""() => {
      const out = [], str = x => typeof x === 'string' && x.trim();
      VERSES.forEach((v, i) => { const f = v.film || {}, no = `第 ${i + 1} 份 ${v.title}`;
        if (!str(v.title) || v.title.length > 4) out.push(no + ' 标题要 1 到 4 个字');
        if (!Array.isArray(v.lines) || v.lines.length !== 4 || !v.lines.every(str)) out.push(no + ' 要正好四句');
        if (!v.song || !['name', 'by', 'why'].every(k => str(v.song[k]))) out.push(no + ' 歌缺字段');
        if (!['name', 'lang', 'quote', 'scene', 'find'].every(k => str(f[k])) || typeof f.who !== 'string') out.push(no + ' 影视缺字段');
        if (f.lang !== 'zh' && !str(f.zh)) out.push(no + ' 外语原话缺译文');
        if (!v.old || !str(v.old.line) || !str(v.old.by)) out.push(no + ' 古诗文缺字段'); });
      const t = VERSES.map(v => v.title); if (new Set(t).size !== t.length) out.push('有重复的标题');
      if (STAGES.length !== 6 || STAGES.some(s => s.battles.length !== 5)) out.push('路线要六段，每段五仗');
      return [VERSES.length, out]; }""")
    check(f"内容 {r[0]} 份，字段齐全", not r[1], r[1])
    try:
        from fontTools.ttLib import TTFont
        have = set(TTFont(ROOT / "fonts/display.woff2").getBestCmap())
        lack = {c for f in ("data.js", "index.html") for c in (ROOT / f).read_text(encoding="utf-8") if ord(c) > 0x2000 and ord(c) not in have}
        print(f"提示  标题字体里没有的字，会用系统字体显示：{''.join(sorted(lack)) or '无'}")
    except ImportError:
        print("提示  没装 fonttools，没有检查标题字体缺不缺字")
    await page.context.close(); return r[0]


async def layout(browser, days, w):
    page = await new_page(browser, w, 640); out = []
    for i in days:
        await page.goto(f"{URL}?d={FIRST + datetime.timedelta(i)}"); await page.evaluate("document.fonts.ready")
        r = await page.evaluate("""() => { const $ = id => document.getElementById(id), R = document.createRange(); R.selectNodeContents($('title'));
          return { over: document.documentElement.scrollWidth - innerWidth,
            wrap: [...document.querySelectorAll('#lines p')].filter(p => p.offsetHeight > parseFloat(getComputedStyle(p).lineHeight) * 1.5).map(p => p.textContent),
            wide: R.getBoundingClientRect().width / $('drum').offsetWidth > .8, title: $('title').textContent }; }""")
        if r["over"] > 0 or r["wrap"] or r["wide"]: out.append(r)
    check(f"{w} 像素宽，第 {days[0] + 1} 到 {days[-1] + 1} 份不撑破、不折行", not out, out); await page.context.close()


async def history(browser):
    page = await new_page(browser); await page.goto(URL)
    text = page.inner_text; state = lambda: page.evaluate("['prev','back','next'].map(i => document.getElementById(i).disabled)")
    title = lambda n: page.evaluate("n => VERSES[n % VERSES.length].title", n)
    n = (TODAY.date() - FIRST).days
    check("打开就是今天，不能往后翻", await state() == [False, True, True] and await text("#title") == await title(n) and await text("#back") == "今天", await state())
    await page.click("#prev")
    check("前一天", await text("#title") == await title(n - 1) and "12月29日" in await text("#date") and await state() == [False, False, False] and await text("#back") == "回到今天", await text("#date"))
    await page.click("#drum"); await page.wait_for_timeout(400); await page.click("#prev")
    check("翻页时鼓点会停", await page.evaluate("document.body.className === ''") and await text("#hint") == "点鼓，开声音", await text("#hint"))
    for _ in range(n - 2): await page.click("#prev")
    check("翻到第一天为止", await text("#title") == await title(0) and (await state())[0] and await page.evaluate("document.activeElement.id") == "next", await text("#date"))
    await page.click("#win"); await page.fill("#result", "看往期时打完的"); await page.press("#result", "Enter")
    log = await page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}')).log")
    check("看往期时打完，战绩记在今天", log == [{"d": "2026-12-30", "i": 0, "t": "看往期时打完的"}], log)
    await page.click("#next"); check("后一天", await text("#title") == await title(1), await text("#date"))
    await page.click("#back"); check("回到今天", await text("#title") == await title(n) and await state() == [False, True, True], await text("#date"))
    await page.goto(f"{URL}?d=2027-01-05"); check("网址能预览以后的日子", await text("#title") == await title(15) and "2027年1月5日" in await text("#date") and (await state())[2], await text("#date"))
    await page.click("#back"); check("从预览回到今天，网址也复原", await text("#title") == await title(n) and "?" not in page.url, page.url)
    await page.click("#prev"); await page.clock.set_fixed_time(datetime.datetime(2026, 12, 31, 1, tzinfo=datetime.timezone(datetime.timedelta(hours=7))))
    await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    check("过了零点回到页面，换成新的今天", await text("#title") == await title(n + 1) and "12月31日" in await text("#date"), await text("#date"))
    await page.context.close()


async def battles(browser):
    page = await new_page(browser); await page.goto(URL); studs = page.locator(".stud.on")
    await page.click("text=从这一段开始 >> nth=0"); check("换到第二段", (await page.inner_text("#stageName")).startswith("第二段"))
    await page.click("#win"); await page.fill("#result", "<b>问了</b> 1 个人"); await page.press("#result", "Enter"); await page.reload()
    check("赢一仗，刷新后还在，尖括号当文字显示", await studs.count() == 1 and "<b>问了</b> 1 个人" in await page.evaluate("document.querySelector('#log li').textContent"))
    task = await page.inner_text("#task"); await page.click("#skip"); check("先换一仗", await page.inner_text("#task") != task)
    full = {"pos": 29, "log": [{"d": "2026-12-20", "i": i, "t": "x"} for i in range(29)]}
    await page.evaluate("([k, v]) => localStorage.setItem(k, v)", [KEY, json.dumps(full)]); await page.reload()
    await page.click("#win"); await page.press("#result", "Enter"); check("打完三十仗，三十颗钉全亮", await studs.count() == 30, await studs.count())
    await page.evaluate("k => localStorage.setItem(k, '{坏数据')", KEY); await page.reload()
    check("本地数据坏了也能打开", (await page.inner_text("#stageName")).startswith("第一段")); await page.context.close()


async def sound(browser):
    page = await new_page(browser, now=None); await page.goto(URL + "?d=2026-12-22")
    for bpm, key in [(118, 0), (100, -3), (126, 3)]:
        r = await page.evaluate("""async ([bpm, key]) => { const x = new OfflineAudioContext(1, Math.ceil(44100 * (40 * 60 / bpm + 1.5)), 44100);
          const m = DrumMusic.schedule(x, .05, { bpm, key }), d = (await x.startRendering()).getChannelData(0); let pk = 0, s = 0;
          for (const v of d) { pk = Math.max(pk, Math.abs(v)); s += v * v; } return { pk, rms: Math.sqrt(s / d.length), sec: m.end }; }""", [bpm, key])
        check(f"鼓点 {bpm} 拍：有声音、不破音、不超过 30 秒", r["pk"] <= 1 and r["rms"] > .03 and r["sec"] < 30, r)
    await page.click("#drum"); await page.wait_for_timeout(7600)
    if SHOTS: await page.screenshot(path=SHOTS / "play.png")
    lit = await page.locator("#lines p.lit").count(); check("词跟着鼓点亮", 1 <= lit <= 3, lit)
    await page.wait_for_function("document.getElementById('hint').textContent === '再来一遍'", timeout=25000)
    check("放完能收住", await page.evaluate("document.body.className === ''")); await page.context.close()


async def shots(browser):
    if not SHOTS: return
    for name, w, h in [("phone", 390, 844), ("small", 320, 640), ("wide", 1360, 860)]:
        page = await new_page(browser, w, h); await page.goto(URL); await page.evaluate("document.fonts.ready"); await page.screenshot(path=SHOTS / f"{name}-full.png", full_page=True)
        await page.click("#prev"); await page.wait_for_timeout(200); await page.screenshot(path=SHOTS / f"{name}-past.png"); await page.context.close()


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        n = await content(browser)
        await asyncio.gather(history(browser), battles(browser), sound(browser), shots(browser),
                             *(layout(browser, range(n), w) for w in (320, 900, 1360)))
    check("控制台没有报错", not errors, errors)
    print(f"\n有 {len(bad)} 项不对，先别推送" if bad else "\n全部通过"); sys.exit(bool(bad))


asyncio.run(main())

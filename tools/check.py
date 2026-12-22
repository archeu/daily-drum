#!/usr/bin/env python3
"""上线前的检查：真开一个浏览器，把页面从头用一遍。约半分钟，全部通过才推送。

依赖：pip install playwright && playwright install chromium（想查字体缺不缺字，再装 fonttools brotli）
用法：python3 tools/check.py            只检查
      python3 tools/check.py 截图目录    顺便存几张截图，自己看一眼版面
"""
import asyncio, datetime, http.server, json, sys, threading
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
FIRST = datetime.date(2026, 12, 21)          # 第一天，和 app.js 里的 FIRST 一致
TODAY = datetime.datetime(2026, 12, 30, 12)  # 检查时把浏览器的“今天”固定在这一天
KEY = "daily-drum.v1"
bad, errors = [], []


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=str(ROOT), **k)
    def log_message(self, *a): pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{server.server_port}/"

# 页面里常用的量法。inDrum：鼓面上的字离圆心最远多少（占鼓宽的百分比，鼓皮半径是 39.5）
TOOLS = """window.box = e => e.getBoundingClientRect(); window.$ = id => document.getElementById(id);
window.ink = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };
window.inDrum = () => { const h = box(document.getElementById('head')), cx = h.left + h.width / 2, cy = h.top + h.width / 2;
  return Math.max(...[...document.querySelectorAll('#title span')].map(ink).flatMap(r => [r.left, r.right].flatMap(x => [r.top, r.bottom].map(y => Math.hypot(x - cx, y - cy))))) / h.width * 100; };
window.settle = () => document.getAnimations().forEach(a => a.finish());          // 动画直接跳到头，量的是停下来的样子
window.covered = () => { const d = document.getElementById('drum'), h = box(document.getElementById('head')), out = [];
  for (const k of [0, .3, .48]) for (let a = 0; a < 8; a++) { const x = h.left + h.width / 2 + Math.cos(a * Math.PI / 4) * k * h.width, y = h.top + h.width / 2 + Math.sin(a * Math.PI / 4) * k * h.width, e = document.elementFromPoint(x, y);
    if (y < innerHeight && !d.contains(e)) out.push(e && (e.id || e.className)); } return out; };"""


def check(name, ok, detail=""):
    print(("通过  " if ok else "不对  ") + name + ("" if ok else f"：{detail}"))
    if not ok: bad.append(name)


async def new_page(browser, w=390, h=844, now=TODAY, **more):
    ctx = await browser.new_context(viewport={"width": w, "height": h}, timezone_id="Asia/Bangkok", **more)
    page = await ctx.new_page(); await page.add_init_script(TOOLS)
    # 电脑忙的时候，浏览器会误报“预加载的字体没用上”，不算
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") and "link preload" not in m.text else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    if now: await at(page, now)
    return page


async def at(page, now): await page.clock.set_fixed_time(now.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=7))))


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
      return [VERSES.length, out, t.join(''), VERSES.flatMap(v => v.lines).join('') + STAGES.map(s => s.name).join(''), VERSES.map(v => v.old.line + v.old.by).join('')]; }""")
    check(f"内容 {r[0]} 份，字段齐全", not r[1], r[1])
    try:
        from fontTools.ttLib import TTFont
        lack = lambda f, text: "".join(sorted({c for c in text if ord(c) > 0x7F} - {chr(c) for c in TTFont(ROOT / "fonts" / f).getBestCmap()}))
        no = lack("title.woff2", r[2]) + lack("chant.woff2", r[3])
        check("题目和四句词的字，毛笔字体里都有", not no, f"缺 {no}，重新跑 tools/subset_font.py")
        print(f"提示  古诗文里会用系统楷体补的字：{lack('chant.woff2', r[4]) or '无'}")
    except ImportError:
        print("提示  没装 fonttools，没有检查毛笔字体缺不缺字")
    await page.context.close(); return r[0]


async def layout(browser, n, w):
    # 把“今天”设在第一轮的最后一天，在周历上从头点到尾，每一天都量一遍
    page = await new_page(browser, w, 640 if w < 640 else 800, datetime.datetime(2026, 12, 21, 12) + datetime.timedelta(n - 1)); await page.goto(URL); await page.evaluate("document.fonts.ready")
    days, out = await page.evaluate("""() => { const all = [], el = s => document.querySelector(s), wide = innerWidth >= 1000, days = [...document.querySelectorAll('button.day')].map(b => b.dataset.d);
      const within = (a, b) => a.left >= b.left - 1 && a.right <= b.right + 1 && a.top >= b.top - 1 && a.bottom <= b.bottom + 1;
      for (const d of days) { const out = []; el(`button.day[data-d="${d}"]`).click();
        if (document.documentElement.scrollWidth > innerWidth) out.push('整页撑破'); settle();
        document.querySelectorAll('#lines p').forEach(p => (wide ? [...p.children] : [p]).forEach(e => {
          if (box(e).height > parseFloat(getComputedStyle(e).lineHeight) * 1.5) out.push('词折行：' + p.textContent);
          if (ink(e).left < 10 || ink(e).right > innerWidth - 10) out.push('词贴边：' + p.textContent); }));
        if (inDrum() > 40.6) out.push('题目出圈 ' + inDrum().toFixed(1));
        if (box(el('.days')).bottom > box($('drum')).top || covered().length) out.push('鼓被挡住 ' + covered());
        if (ink($('title')).bottom > ink($('hint')).top + 2) out.push('题目压到小字');
        if (!within(ink($('quote')), box(el('.screen'))) || ($('quoteZh').offsetHeight && !within(ink($('quoteZh')), box(el('.screen'))))) out.push('台词出框');
        if (box(el('.scroll')).right > innerWidth || box(el('.scroll')).left < 0 || !within(ink($('oldBy')), box(el('.scroll'))) || !within(ink($('oldLine')), box(el('.scroll')))) out.push('古诗文或落款出框');
        if ([...$('oldLine').children].some(s => box(s).width > parseFloat(getComputedStyle(s).lineHeight) * 1.5)) out.push('古诗文折列');
        if (out.length) all.push([d, $('title').textContent, ...out]); }
      return [days.length, all]; }""")
    check(f"{w} 像素宽，{n} 份都不撑破、不折行、字不出圈、鼓不被挡", days == n and not out, (days, out)); await page.context.close()


async def history(browser):
    page = await new_page(browser, 320, 640); await page.goto(URL); text = page.inner_text
    title = lambda d: page.evaluate("n => VERSES[n % VERSES.length].title", (d - FIRST).days)
    now = lambda: page.evaluate("document.querySelector('[aria-pressed=true]').dataset.d")
    focus = lambda: page.evaluate("document.activeElement.dataset.d || document.activeElement.id")
    # 正显示的那一周有哪几天能选；整格都在条子里才算看得见
    seen = lambda: page.evaluate("settle(); (s => [...document.querySelectorAll('button.day')].filter(b => box(b).left > s.left - 1 && box(b).right < s.right + 1).map(b => b.dataset.d))(box($('strip')))")
    day = lambda d: f'button.day[data-d="{d}"]'
    clear = lambda: page.evaluate("covered().length === 0")
    today, old = TODAY.date(), datetime.date(2026, 12, 24)
    days = await page.evaluate("[...document.querySelectorAll('button.day')].map(b => b.dataset.d)")
    check("打开就是今天，周历停在这一周，只能选第一天到今天", await text("#title") == await title(today) and await now() == "2026-12-30" and await seen() == days[-3:] and (days[0], len(days)) == ("2026-12-21", 10), (days, await seen()))
    check("翻到最近一周，往后的箭头就按不动了；看今天时没有“回到今天”", await page.locator("#newer").is_disabled() and not await page.locator("#back").is_visible())
    await page.click("#older"); a = await seen(), await clear(), await page.locator("#older").is_disabled()
    check("往前翻一周，鼓没被挡住", a == (days[:7], True, True), a)
    await page.click(day(old))
    check("选一天，整页换成那天，鼓没被挡住", await text("#title") == await title(old) and await now() == str(old) and await text("#hint") == "点鼓，听这一天" and "这一天" in await text("#cheerName") and await clear() and str(old) in await seen(), await now())
    await page.click("#drum"); await page.wait_for_timeout(400); await page.focus(day(old)); await page.keyboard.press("ArrowLeft"); await page.keyboard.press("Enter")
    check("左右键换一天，焦点跟着走", await text("#title") == await title(old - datetime.timedelta(1)) and await focus() == "2026-12-23", (await now(), await focus()))
    check("换一天时鼓点会停", await page.evaluate("document.body.className === ''"))
    await page.click("#win"); await page.fill("#result", "看往期时打完的"); await page.press("#result", "Enter")
    log = await page.evaluate(f"JSON.parse(localStorage.getItem('{KEY}')).log")
    check("看往期时打完，战绩记在今天", log == [{"d": "2026-12-30", "i": 0, "t": "看往期时打完的"}], log)
    nails = await page.evaluate("[...document.querySelectorAll('.day.won')].map(b => b.dataset.d + b.title)"); check("赢过的那天有铜钉", len(nails) == 1 and nails[0].startswith("2026-12-30") and "赢过 1 仗" in nails[0], nails)
    await page.wait_for_timeout(900); await page.click("#back"); check("回到今天", await text("#title") == await title(today) and await focus() == "2026-12-30" and "2026-12-30" in await seen() and not await page.locator("#back").is_visible(), await now())
    await page.set_viewport_size({"width": 1360, "height": 860}); await page.wait_for_timeout(200); check("窗口变宽，周历还停在这一周，鼓没被挡住", await seen() == days[-3:] and await clear(), await seen())
    await page.evaluate("$('strip').scrollLeft = 0"); await page.wait_for_timeout(200); check("用手划过去，箭头跟着变", await page.locator("#older").is_disabled() and await page.locator("#newer").is_enabled())
    await page.goto(f"{URL}?d=2027-01-05"); check("网址能预览以后的日子", await text("#title") == await title(datetime.date(2027, 1, 5)) and await now() == "2027-01-05" and "2027-01-05" in await seen(), await seen())
    await page.click("#back"); check("从预览回到今天，网址也复原", await text("#title") == await title(today) and "?" not in page.url, page.url)
    await page.click("#older"); await page.click(day(old)); await at(page, datetime.datetime(2026, 12, 31, 1)); await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    check("过了零点回到页面，换成新的今天", await text("#title") == await title(datetime.date(2026, 12, 31)) and await now() == "2026-12-31", await now())
    await at(page, datetime.datetime(2028, 3, 1, 9)); await page.goto(URL); weeks = await page.locator(".page").count()
    for _ in range(weeks - 1): await page.click("#older")
    first = await seen(), await page.inner_text("#month")
    check("一年多以后，也能连着按回第一周，往年标出年份", weeks == 63 and first[0] == days[:7] and first[1].split() == ["2026", "12月"], (weeks, first)); await page.context.close()


async def month(browser, w, h):
    # 点月份展开整月：鼓只能被往下推，不能被盖住，也不能被推出第一屏
    page = await new_page(browser, w, h, datetime.datetime(2027, 2, 3, 9)); await page.goto(URL); await page.evaluate("document.fonts.ready"); out = []
    look = lambda: page.evaluate("""() => { settle(); const s = box($('strip')), d = box($('drum')), days = [...document.querySelectorAll('button.day')].filter(b => box(b).left > s.left - 1 && box(b).right < s.right + 1);
      return { month: $('month').innerText.split(/\\s+/).filter(Boolean).join(''), open: $('month').getAttribute('aria-expanded') === 'true', days: days.map(b => b.dataset.d), top: Math.round(d.top), covered: covered().length,
        below: d.bottom > innerHeight || s.bottom > d.top, over: document.documentElement.scrollWidth > innerWidth, older: !$('older').disabled, newer: !$('newer').disabled,
        cols: new Set(days.filter(b => new Date(b.dataset.d).getDay() === 1).map(b => Math.round(box(b).left))).size, title: $('title').textContent, focus: document.activeElement.dataset.d || document.activeElement.id }; }""")
    def expect(step, r, **want):
        want = {"covered": 0, "below": False, "over": False, **want}; no = {k: (r[k], v) for k, v in want.items() if r[k] != v}
        if no: out.append((step, no))
    every = lambda y, m, a, b: [f"{y}-{m:02d}-{d:02d}" for d in range(a, b + 1)]
    shut = await look(); expect("收着", shut, open=False, month="2月", days=every(2027, 2, 1, 3))
    await page.click("#month"); r = await look(); expect("展开", r, open=True, month="2月", days=every(2027, 2, 1, 3), newer=False, older=True); out += [] if r["top"] > shut["top"] + 80 else ["鼓没有往下让"]
    await page.click("#older"); expect("翻到一月", await look(), month="1月", days=every(2027, 1, 1, 31), cols=1, newer=True)
    if SHOTS and w in (390, 1360): await page.screenshot(path=SHOTS / f"month-{w}.png")
    await page.click("#older"); expect("翻到第一个月", await look(), month="202612月", days=every(2026, 12, 21, 31), older=False)
    await page.click('button.day[data-d="2026-12-25"]'); expect("选一天就收起", await look(), open=False, top=shut["top"], month="202612月", days=every(2026, 12, 21, 27), title="开路", focus="2026-12-25")
    await page.click("#month"); await page.focus('button.day[data-d="2026-12-25"]'); await page.keyboard.press("ArrowDown"); await page.wait_for_timeout(150); expect("方向键往下一行，跨到下个月", await look(), focus="2027-01-01", month="1月")
    await page.keyboard.press("Escape"); expect("按 Esc 收起", await look(), open=False, top=shut["top"], days=every(2026, 12, 21, 27), focus="month")
    await page.click("#newer"); await page.click("#newer"); await page.click("#month"); expect("展开时停在正显示的那一周所在的月", await look(), open=True, month="1月"); await page.click("#month")
    check(f"{w}×{h}：展开整月、翻月、选日子、收起，鼓都没被挡住", not out, out); await page.context.close()


async def battles(browser):
    page = await new_page(browser); await page.goto(URL); studs = page.locator(".stud.on")
    await page.click("text=从这一段打起 >> nth=0"); check("换到第二段", (await page.inner_text("#stageName")).startswith("第二段"))
    await page.click("#win"); await page.fill("#result", "<b>问了</b> 1 个人"); await page.press("#result", "Enter"); await page.reload()
    check("赢一仗，刷新后还在，尖括号当文字显示", await studs.count() == 1 and "<b>问了</b> 1 个人" in await page.evaluate("document.querySelector('#log li').textContent"))
    task = await page.inner_text("#task"); await page.click("#skip"); check("先换一仗", await page.inner_text("#task") != task)
    full = {"pos": 29, "log": [{"d": "2026-12-20", "i": i, "t": "x"} for i in range(29)]}
    await page.evaluate("([k, v]) => localStorage.setItem(k, v)", [KEY, json.dumps(full)]); await page.reload()
    await page.click("#win"); await page.press("#result", "Enter"); check("打完三十仗，三十颗钉全亮", await studs.count() == 30, await studs.count())
    await page.evaluate("k => localStorage.setItem(k, '{坏数据')", KEY); await page.reload()
    check("本地数据坏了也能打开", (await page.inner_text("#stageName")).startswith("第一段")); await page.context.close()


async def sound(browser):
    page = await new_page(browser, now=None); await page.goto(URL)
    for bpm, key in [(118, 0), (100, -3), (126, 3)]:
        r = await page.evaluate("""async ([bpm, key]) => { const x = new OfflineAudioContext(1, Math.ceil(44100 * (40 * 60 / bpm + 1.5)), 44100);
          const m = DrumMusic.schedule(x, .05, { bpm, key }), d = (await x.startRendering()).getChannelData(0); let pk = 0, s = 0;
          for (const v of d) { pk = Math.max(pk, Math.abs(v)); s += v * v; } return { pk, rms: Math.sqrt(s / d.length), sec: m.end }; }""", [bpm, key])
        check(f"鼓点 {bpm} 拍：有声音、不破音、不超过 30 秒", r["pk"] <= 1 and r["rms"] > .03 and r["sec"] < 30, r)
    await page.context.close()


async def play(browser):
    page = await new_page(browser, now=None); await page.goto(URL + "?d=2026-12-21"); await page.evaluate("document.fonts.ready")      # 这一天的词最长
    await page.evaluate("""() => { window.said = {}; new MutationObserver(() => { if (document.body.className) said[$('title').textContent] = document.querySelectorAll('#lines p.lit').length; }).observe($('title'), { childList: true });
      window.far = 0; (function look() { if (document.body.className && !$('title').getAnimations().length) far = Math.max(far, inDrum()); requestAnimationFrame(look); })(); }""")
    await page.click("#drum"); await page.wait_for_timeout(7600)
    if SHOTS: await page.screenshot(path=SHOTS / "phone-play.png")
    await page.wait_for_function("document.getElementById('hint').textContent === '再来一遍'", timeout=25000)
    said, far = await page.evaluate("[said, far]"); want = await page.evaluate("VERSES[0].lines.map(t => t.replace(/[，。；：、]/g, ''))")
    check("四句词一句一句砸到鼓面上，同时在下面亮起来，字不出圈", list(said) == want and list(said.values()) == [1, 2, 3, 4] and 0 < far <= 40.6, (said, far))
    check("放完能收住，鼓面换回题目", await page.evaluate("document.body.className === '' && $('title').textContent === VERSES[0].title")); await page.context.close()


async def calm(browser):
    page = await new_page(browser, reduced_motion="reduce"); await page.goto(URL); await page.click("#drum"); await page.wait_for_timeout(700)
    n = await page.evaluate("document.getAnimations().filter(a => !(a instanceof CSSTransition)).length"); check("系统设了“减少动态效果”，鼓不晃", n == 0, n); await page.context.close()


async def shots(browser):
    if not SHOTS: return
    async def one(name, w, h):
        page = await new_page(browser, w, h); await page.goto(URL); await page.evaluate("document.fonts.ready"); await page.wait_for_timeout(500); await page.screenshot(path=SHOTS / f"{name}-full.png", full_page=True)
        await page.evaluate("([k, v]) => localStorage.setItem(k, v)", [KEY, json.dumps({"pos": 7, "log": [{"d": f"2026-12-{d}", "i": i, "t": "x"} for i, d in enumerate((22, 23, 26, 29))]})])
        await page.reload(); await page.click("#older"); await page.click('button.day[data-d="2026-12-24"]'); await page.wait_for_timeout(500); await page.screenshot(path=SHOTS / f"{name}-old-day.png"); await page.context.close()
    await asyncio.gather(one("phone", 390, 844), one("small", 320, 640), one("wide", 1360, 860))


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        n = await content(browser)
        await asyncio.gather(play(browser), history(browser), battles(browser), sound(browser), calm(browser), shots(browser),
                             *(layout(browser, n, w) for w in (320, 390, 1000, 1360)),
                             *(month(browser, w, h) for w, h in ((320, 640), (390, 844), (1000, 800), (1360, 860))))
    check("控制台没有报错", not errors, errors)
    print(f"\n有 {len(bad)} 项不对，先别推送" if bad else "\n全部通过"); sys.exit(bool(bad))


asyncio.run(main())

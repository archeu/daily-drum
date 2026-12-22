#!/usr/bin/env python3
"""上线前的检查：真开一个浏览器，把页面从头用一遍。约半分钟，全部通过才推送。

依赖：pip install playwright && playwright install chromium（想查字体缺不缺字，再装 fonttools brotli）
用法：python3 tools/check.py                    只检查
      python3 tools/check.py 截图目录            顺便存几张截图，自己看一眼版面
      python3 tools/check.py 截图目录 music own  只跑其中几项，名字就是下面的函数名；上线前要全跑
"""
import asyncio, datetime, functools, http.server, json, sys, tempfile, threading, wave
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
ONLY = sys.argv[2:]
FIRST = datetime.date(2026, 12, 21)          # 第一天，和 app.js 里的 FIRST 一致
TODAY = datetime.datetime(2026, 12, 30, 12)  # 检查时把浏览器的“今天”固定在这一天
KEY = "daily-drum.v1"
bad, errors, outside = [], [], []            # outside：页面自己去连了哪些外面的网址，应该一个都没有

# 假的 YouTube 播放器：badTubes 里的来源报“不许嵌入或地区不行”；mute 是浏览器不让自己响；stale 是读到的还停在广告的时间；quiet 记着音量最小到过多少
TUBE = """window.tubes = []; window.YT = { Player: function (hole, o) { const f = document.createElement('iframe'), me = { id: o.videoId, o, gone: false, at: o.playerVars.start, volume: 80, quiet: 80 }; hole.replaceWith(f); tubes.push(me);
  this.destroy = () => { me.gone = true; f.remove(); clearInterval(run); }; this.getCurrentTime = () => window.stale || me.at; this.getDuration = () => 240; this.getPlayerState = () => me.live ? 1 : -1; this.getVolume = () => me.volume; this.setVolume = v => { me.volume = v; me.quiet = Math.min(me.quiet, v); };
  const run = setInterval(() => { if (me.live) me.at += .05; }, 50);
  setTimeout(() => me.gone || ((window.badTubes || []).includes(o.videoId) ? o.events.onError({ data: 150 }) : window.mute ? o.events.onAutoplayBlocked() : (me.live = true, o.events.onStateChange({ data: 1 }))), 20); } }; onYouTubeIframeAPIReady();"""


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


async def elsewhere(route):
    url = route.request.url
    if url == "https://www.youtube.com/iframe_api": await route.fulfill(content_type="text/javascript", body=TUBE)
    else: outside.append(url); await route.abort()


async def new_page(browser, w=390, h=844, now=TODAY, **more):
    ctx = await browser.new_context(viewport={"width": w, "height": h}, timezone_id="Asia/Shanghai", **more); ctx.set_default_timeout(9000)
    await ctx.route(lambda url: not url.startswith((URL, "blob:", "data:", "about:")), elsewhere); page = await ctx.new_page(); await page.add_init_script(TOOLS)
    # 电脑忙的时候，浏览器会误报“预加载的字体没用上”，不算
    page.on("console", lambda m: errors.append(m.text) if m.type in ("error", "warning") and "link preload" not in m.text else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    if now: await at(page, now)
    return page


async def at(page, now): await page.clock.set_fixed_time(now.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=8))))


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
      for (const [kind, all] of [['song', VERSES.map(v => v.song.name)], ['film', VERSES.map(v => v.film.name)]]) {
        all.filter(n => typeof CLIPS[kind][n] !== 'string').forEach(n => out.push(`clips.js 里没有“${n}”，没有官方来源就写空字符串`));
        Object.keys(CLIPS[kind]).filter(n => !all.includes(n)).forEach(n => out.push(`clips.js 里的“${n}”在 data.js 里找不到`));
        Object.values(CLIPS[kind]).join(' ').split(' ').filter(Boolean).forEach(x => { const m = x.match(/^([ctm]:)?[\\w-]{11}@(\\d+)-(\\d+)$/); if (!m) out.push('来源要写成“编号@起-止”：' + x); else if (m[3] - m[2] < 15 || m[3] - m[2] > 65) out.push('一段要 15 到 65 秒：' + x); }); }
      const t = VERSES.map(v => v.title); if (new Set(t).size !== t.length) out.push('有重复的标题');
      if (STAGES.length !== 6 || STAGES.some(s => s.battles.length !== 5)) out.push('路线要六段，每段五仗');
      const team = STAGES.flatMap(s => s.cheer.map(x => x.split(' ').map(n => t.indexOf(n)))), far = (a, b) => { const k = Math.abs(a - b); return Math.min(k, t.length - k) > 6; };
      if (team.length !== 30 || team.flat().includes(-1)) out.push('cheer 要给每一仗配上，写的标题要在 VERSES 里有');
      team.forEach((a, i) => { if (a.some(x => team[(i + 1) % team.length].includes(x))) out.push(`第 ${i + 1} 仗和下一仗配了同一份，换仗会看不出变化`);
        if (t.some((_, d) => !a.some(x => far(x, d)))) out.push(`第 ${i + 1} 仗配的几份挨得太近，有的日子挑不出离得远的`); });
      return [VERSES.length, out, t.join(''), VERSES.flatMap(v => v.lines).join('') + STAGES.map(s => s.name).join(''), VERSES.map(v => v.old.line + v.old.by).join('')]; }""")
    check(f"内容 {r[0]} 份，字段齐全，每部片每首歌都登记过来源", not r[1], r[1])
    credits = (ROOT / "bgm" / "CREDITS.md").read_text(encoding="utf-8"); bgm = await page.evaluate("BGM")
    lost = [b["name"] for b in bgm if not (ROOT / b["file"]).is_file() or f'"{b["name"]}"' not in credits or b["by"] not in credits or not b["url"].startswith("https://")]
    extra = {p.name for p in (ROOT / "bgm").glob("*.mp3")} - {Path(b["file"]).name for b in bgm}
    check("背景音乐七首都在，都署了名，没有来路不明的音频", len(bgm) == 7 and not lost and not extra, (lost, extra))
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
    await page.click("#month"); await page.focus('button.day[data-d="2026-12-25"]'); await page.keyboard.press("ArrowDown"); await page.wait_for_function("$('month').innerText.trim() === '1月'"); expect("方向键往下一行，跨到下个月", await look(), focus="2027-01-01", month="1月")
    await page.keyboard.press("Escape"); expect("按 Esc 收起", await look(), open=False, top=shut["top"], days=every(2026, 12, 21, 27), focus="month")
    await page.click("#newer"); await page.click("#newer"); await page.click("#month"); expect("展开时停在正显示的那一周所在的月", await look(), open=True, month="1月"); await page.click("#month")
    check(f"{w}×{h}：展开整月、翻月、选日子、收起，鼓都没被挡住", not out, out); await page.context.close()


async def battles(browser):
    page = await new_page(browser); await page.goto(URL); studs = page.locator(".stud.on"); text = page.inner_text; shown = lambda s: page.locator(s).is_visible()
    # 来助阵的电影、歌、古诗文出自哪一份；三样对不上同一份，就是空
    who = lambda: page.evaluate("(VERSES.find(v => $('quote').textContent === v.film.quote && $('songName').textContent === v.song.name && $('oldBy').textContent === v.old.by) || {}).title"); a = await who()
    await page.click("text=从这一段打起 >> nth=0"); check("换到第二段，来助阵的跟着换", (await page.inner_text("#stageName")).startswith("第二段") and (a, await who()) == ("顶风", "长记性"), (a, await who()))
    await page.click("#win"); await page.fill("#result", "<b>问了</b> 1 个人"); await page.press("#result", "Enter"); await page.reload()
    check("赢一仗，刷新后还在，尖括号当文字显示", await studs.count() == 1 and "<b>问了</b> 1 个人" in await page.evaluate("document.querySelector('#log li').textContent"))
    check("一天一仗：赢了就收工，下一仗标成明天的", await text("#nowLabel") == "今天赢了，明天打这一仗" and not await shown("#win") and not await shown("#skip") and await shown("#more"), await text("#nowLabel"))
    if SHOTS: await page.screenshot(path=SHOTS / "phone-won.png", full_page=True)
    a = await who(); await page.click("text=从这一段打起 >> nth=0"); b = await who(); await page.click("text=从这一段打起 >> nth=0"); check("赢了以后，今天来助阵的留着不动，给明天挑仗也不动", (a, b, await who()) == ("长记性",) * 3, (a, b, await who()))
    await page.click("#more"); check("还有劲，点一下能接着打，来助阵的换一拨", await text("#nowLabel") == "今天再打一仗" and await shown("#win") and not await shown("#more") and await who() == "种地", (await text("#nowLabel"), await who()))
    task = await text("#task"); await page.click("#skip"); a = await who(); await page.reload(); await page.click("#more"); b = await who()
    check("先换一仗，来助阵的跟着换，离今天太近的不挑；刷新后还是它，鼓面还是今天的", await text("#task") != task and (a, b) == ("上路", "上路") and await text("#title") == "顶风", (a, b, await text("#title")))
    await at(page, TODAY + datetime.timedelta(1)); await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); check("第二天又是今天这一仗，来助阵的是当天那一份", await text("#nowLabel") == "今天这一仗" and await shown("#win") and await who() == "点火", (await text("#nowLabel"), await who()))
    await page.click('button.day[data-d="2026-12-30"]'); a = await who(), await text("#cheerName"); await page.click("#skip"); b = await who(), await text("#cheerName"), await text("#title")
    check("翻回那一天，助阵的还是换过的；这时候再换一仗，先回到今天", a == ("上路", "这一天来助阵的") and b == ("逆流", "今天来助阵的", "点火"), (a, b))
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


# 鼓点缩到 0.6 秒，省时间；bgm 是页面里那个看不见的音乐播放器
QUICK = """const A = window.Audio; window.Audio = function () { return window.bgm = new A(); }; window.drums = 0;
  document.addEventListener('DOMContentLoaded', () => { if (!window.DrumMusic) return; const s = DrumMusic.schedule; DrumMusic.schedule = (c, t, o) => { drums++; const r = s(c, t, o); r.end = t + .6; return r; }; });
  window.now = () => [!bgm.paused, document.body.className === 'playing', !!document.querySelector('.on .player:not([hidden])'), $('music').textContent].join(); window.tune = () => bgm.src.split('/').pop();"""


async def music(browser):
    # 鼓、背景音乐、电影原声、歌，同一时间只响一样。now 依次是：音乐在响、鼓在响、有片子或歌开着、最上面那个按钮写的什么
    page = await new_page(browser); text = page.inner_text; shown = lambda s: page.locator(s).is_visible(); wait = page.wait_for_timeout; ask = page.evaluate; tap = page.click
    await page.add_init_script(QUICK); until = page.wait_for_function; OFF, ON, DRUM = "false,false,false,放音乐", "true,false,false,停音乐", "false,true,false,"
    await page.goto(f"{URL}?d=2026-12-22"); await wait(80); check("打开页面时不出声，也不先下载音乐", await ask("now()") == OFF and not await ask("bgm.src"), await ask("now()"))
    await ask("$('drum').click(); $('drum').click()"); await wait(300); a = await ask("now()"), await ask("drums"); await until("!bgm.paused && bgm.currentTime > 0"); b = await ask("now()"), await ask("tune()")
    check("鼓放完，背景音乐自己接上，星期二从第二首开始；连点两下，鼓只响一遍", a == (DRUM + "放音乐", 1) and b == (ON, "undaunted.mp3"), (a, b))
    await tap("#drum"); await wait(200); a = await ask("now()"); await tap("#drum"); await wait(150); check("再点鼓，音乐先让开；半路点停，音乐接着放", (a, await ask("now()")) == (DRUM + "停音乐", ON), a)
    SONG, TUBE = "#songHear .listen", "tubes.at(-1)"; SHUT = "$('songBox').hidden && $('filmBox').hidden"
    await tap(SONG); await until("window.tubes && tubes.length === 1"); await wait(80); a = await ask("now()"), await text(SONG), await ask("[tubes[0].id, tubes[0].o.host, tubes[0].at >= 50 && tubes[0].at < 51]"), await ask("(b => Math.min(b.width, b.height))(box($('songBox')))"), await text("#song .note")
    check("放歌时音乐让开，直接从副歌放起，播放器够大，用不留记录的网址", a[:3] == ("false,false,true,停音乐", "收起", ["Pf3Ecmnonik", "https://www.youtube-nocookie.com", True]) and a[3] >= 200 and a[4] == "放到 1:31 自己停。想往下听，拖一下进度条。", a)
    await ask("tubes[0].at = 90"); await wait(400); await ask("tubes[0].at = 91.2"); await wait(400); a = await ask("[tubes[0].gone, tubes[0].quiet]"); await ask("tubes[0].at = 200"); await wait(400)
    check("拖过进度条，就不再到点自己停，声音也不会变小", a == [False, 80] and not await ask("tubes[0].gone") and not await shown("#song .note"), a)
    await ask("tubes[0].at = 30.1"); await wait(200); await tap("#songHear >> text=以后从这里放"); a = await text("#song .note"); await tap(SONG); await wait(100); b = await shown("#songHear >> text=改回原来的起点")
    await ask("CLIPS.song['爱拼才会赢'] = 'Pf3Ecmnonik@50-52'"); await tap('button.day[data-d="2026-12-21"]'); await tap('button.day[data-d="2026-12-22"]'); await tap(SONG); await wait(300); c = await ask("tubes[1].o.playerVars.start"), await ask("now()")
    await until(SHUT); check("能把起点改到自己想要的地方，长短不变；到点声音收小，自己停，音乐接着放", a == "记住了，以后从 0:30 放起。" and b and c == (30, "false,false,true,停音乐") and await ask("tubes[1].quiet") < 60 and await ask("now()") == ON, (a, b, c, await ask("tubes[1].quiet")))
    await tap("#songHear >> text=改回原来的起点"); await tap(SONG); await wait(100); check("起点能改回来", await ask("tubes[2].o.playerVars.start") == 50 and not await shown("#songHear >> text=改回原来的起点"))
    await tap("#filmHear .listen"); await wait(120); a = await ask("[tubes[2].gone, tubes[3].id, tubes[3].o.playerVars.start, document.querySelectorAll('.player:not([hidden])').length]"), await text("#film .note"); check("改放电影，歌就停了", a == ([True, "70NhEBzLKU8", 40, 1], "放到 1:12，接着放今天的歌。想往下看，拖一下进度条。"), a)
    if SHOTS: await page.locator("#film").scroll_into_view_if_needed(); await page.screenshot(path=SHOTS / "phone-film.png")
    await ask("tubes[3].o.events.onStateChange({ data: 0 })"); await wait(150); a = await ask("now()"), await ask("[tubes[3].gone, !$('filmBox').children.length, tubes[4].id]"); await ask("tubes[4].o.events.onStateChange({ data: 0 })"); await wait(150)
    check("片子放完自己收起，接着放歌，歌放完音乐再接上", a == ("false,false,true,停音乐", [True, True, "Pf3Ecmnonik"]) and await ask("now()") == ON, (a, await ask("now()")))
    await tap(SONG); await wait(400); await ask("tubes.at(-1).at = 239"); await wait(300); await ask("tubes.at(-1).at = 0.2"); await wait(300); check("短片放完从头再来的，也算放完", await ask(SHUT) and await ask("now()") == ON, await ask("now()"))
    await tap(SONG); await wait(400); await ask("tubes.at(-1).live = false; tubes.at(-1).at = 9"); await wait(400); await ask("tubes.at(-1).at = 50.6; tubes.at(-1).live = true"); await wait(200); a = await text("#song .note"); await until(SHUT)
    check("中间插播广告，不会当成你拖了进度条", a.startswith("放到 0:52 自己停") and await ask("now()") == ON, (a, await ask("now()")))
    await ask("window.stale = 90"); await tap(SONG); await wait(1200); a = await ask(SHUT), await ask("tubes.at(-1).quiet"); await ask("stale = 0"); check("片头广告刚完，读到的还是广告的时间，不会误当成放完了", a == (False, 80), a); await tap(SONG)
    await tap(SONG); await wait(100); await ask("tubes.at(-1).o.events.onError({ data: 150 })"); await wait(100); check("放到一半断了，照实说，音乐接着放", await text("#song .note") == "放到一半断了，再点一次试试。" and await ask("now()") == ON, await text("#song .note"))
    await ask("window.mute = true"); await tap(SONG); await wait(120); a = await text("#song .note"); await tap(SONG); await ask("mute = false"); await tap("#filmHear .listen"); await wait(120); await ask("mute = true; tubes.at(-1).o.events.onStateChange({ data: 0 })"); await wait(200)
    check("浏览器不让自己响：你点的会告诉你再点一下，自己接上来的就算了", "点一下画面里的播放键" in a and await ask("now()") == ON, (a, await ask("now()"))); await ask("mute = false")
    await ask("window.badTubes = ['70NhEBzLKU8', 'GAp2_0JJskk']"); await tap("#filmHear .listen"); await wait(250); a = await ask("tubes.at(-1).id"), await text("#film .note")
    check("来源放不了就自动换下一个，换成了什么会说明", a == ("fDUFP7EeXLE", "片里另一段在你这儿放不了，换成了预告片。"), a)
    await tap("#filmHear .listen"); await ask("badTubes.push('fDUFP7EeXLE')"); await tap("#filmHear .listen"); await wait(250); a = await text("#film .note"), await ask("now()")
    check("全都放不了，会告诉你怎么办，音乐接着放", "多半是地区限制" in a[0] and a[1] == ON and await shown("#filmHear a"), a)
    await tap("#songHear .listen"); await wait(100); await tap('button.day[data-d="2026-12-21"]'); await wait(100); check("换一天，正在放的歌会停，音乐不断", await ask("now()") == ON and await ask("tubes.at(-1).gone"), await ask("now()"))
    await tap("#songHear .listen"); await wait(100); await tap("#skip"); await wait(100); check("换一仗，正在放的歌会停，音乐不断", await ask("now()") == ON and await ask("tubes.at(-1).gone"), await ask("now()"))
    await tap("#tuneNext"); await wait(150); a = await ask("tune()"); await ask("bgm.dispatchEvent(new Event('ended'))"); await wait(150); a = a, await ask("tune()"), await text("#tuneName")
    check("换一首；一首放完接下一首；署名跟着换", a[:2] == ("patagonia.mp3", "song-of-the-forge.mp3") and a[2].startswith("Song Of The Forge，Scott Buckley 作曲。按 CC BY 4.0"), a)
    await ask("bgm.pause()"); await wait(60); check("耳机或锁屏上按了暂停，按钮跟着变", await ask("now()") == OFF, await ask("now()"))
    await tap("#music"); await wait(60); a = await ask("now()"); await tap("#music"); await wait(60); a = a, await ask("now()"); await page.reload(); await tap("#drum"); await until("$('hint').textContent === '再来一遍'"); await wait(150)
    check("停了音乐会记住，下次敲完鼓不再自己响", a == (ON, OFF) and await ask("now()") == OFF, (a, await ask("now()")))
    await page.goto(f"{URL}?d=2027-01-06"); check("没有官方来源的，不给放的按钮，给搜索链接", not await shown("#filmHear .listen") and "search_query" in await page.get_attribute("#filmHear a:visible", "href"))
    await page.goto(f"{URL}?d=2026-12-29"); check("有正好那一段的，就不用出去找", await text("#filmHear .listen") == "放这一段原声" and not await shown("#filmHear a"), await text("#filmHear")); await page.context.close()


async def own(browser):
    page = await new_page(browser); text = page.inner_text; shown = lambda s: page.locator(s).is_visible(); wait = page.wait_for_timeout; ask = page.evaluate
    await page.add_init_script(QUICK); await page.goto(f"{URL}?d=2026-12-29")
    with tempfile.TemporaryDirectory() as tmp:
        async def pick(button, *names):
            paths = [Path(tmp) / n for n in names]
            for p in paths:                                               # 当作“自己的文件”：半秒的小声音；名字里带“整首”的有两分钟，60 秒到 105 秒最响
                with wave.open(str(p), "wb") as w:
                    w.setparams((1, 2, 8000, 0, "NONE", "")); loud, low = bytes([0, 64, 0, 192]) * 4000, bytes([0, 4, 0, 252]) * 4000; w.writeframes(low * 60 + loud * 45 + low * 15 if "整首" in p.name else loud[:8000])
            async with page.expect_file_chooser() as f: await page.click(button)
            await (await f.value).set_files(paths); await wait(200)
        await pick("#songHear button.text:visible", "随便什么名字.wav"); a = await ask("[document.querySelector('#songBox audio').src.startsWith('blob:'), $('songBox').clientHeight < 200]"), await text("#songHear .listen")
        await page.wait_for_function("$('songBox').hidden"); await page.reload(); await wait(150); note = await text("#song .note")
        check("放自己的歌：选了就放，放完收起，刷新还在", a == ([True, True], "收起") and await text("#songHear .listen") == "放我的文件" and "随便什么名字.wav" in note and "没有上传" in note, (a, note))
        await page.click("#songHear button.text:visible"); await page.reload(); await wait(150); check("换回原来的", await text("#songHear .listen") == "放最燃的一段" and not await shown("#song .note"))
        await pick("#songHear button.text:visible", "整首.wav"); sec = "document.querySelector('.player audio').currentTime"; await page.wait_for_function(sec + " > 59"); a = await ask(sec), await text("#song .note"); await page.click("#songHear .listen"); await page.reload(); await wait(150)
        await page.click("#songHear .listen"); await page.wait_for_function(sec + " > 0"); b = await ask(sec); await ask(sec + " = 20"); await wait(400); await page.click("#songHear >> text=以后从这里放"); await page.click("#songHear .listen"); await page.reload(); await wait(150); await page.click("#songHear .listen"); await page.wait_for_function(sec + " > 0"); c = await ask(sec), await text("#song .note")
        check("自己的整首歌，从最响的一段放起，刷新还记得；起点也能改", 59 <= a[0] < 63 and a[1].startswith("放到 1:45") and 59 <= b < 63 and 19 <= c[0] < 23 and c[1].startswith("放到 1:05"), (a, b, c)); await page.click("#songHear .listen"); await page.click("#songHear button.text:visible")
        await pick("#tuneOwn", "甲.wav", "乙.wav"); a = await ask("bgm.src.startsWith('blob:')"), await ask("now()"); await page.reload(); await wait(150); b = await text("#tuneName")
        await page.click("#tuneOwn"); check("背景音乐换成自己的，刷新还在，也能换回来", a == (True, "true,false,false,停音乐") and "你自己的 2 首" in b and "CC BY 4.0" in await text("#tuneName"), (a, b))
        await page.click(".all summary"); await pick("#many", "南征北战 - 骄傲的少年.wav", "Don't Stop Me Now (Live).wav", "洛奇 6 街头.wav", "旅行录像.wav"); a = await text("#manyNote")
        await page.goto(f"{URL}?d=2027-01-17"); await wait(150); b = await text("#songHear .listen"), await text("#filmHear .listen"); await page.goto(f"{URL}?d=2026-12-27"); await wait(150)
        check("一次放进很多个文件，按名字对上，长名字优先", "存好了 3 个：骄傲的少年、Don’t Stop Me Now、洛奇 6。" in a and "没对上 1 个：旅行录像.wav" in a and b == ("放我的文件", "放预告片里的一段") and await text("#songHear .listen") == "放最燃的一段", (a, b))
    await page.context.close()


async def calm(browser):
    page = await new_page(browser, reduced_motion="reduce"); await page.goto(URL); await page.click("#drum"); await page.wait_for_timeout(700)
    n = await page.evaluate("document.getAnimations().filter(a => !(a instanceof CSSTransition)).length"); check("系统设了“减少动态效果”，鼓不晃", n == 0, n); await page.context.close()


# 整页截图时，Chromium 会把最上面那排日子挪一下，图里可能停在第一周。是截图的毛病，页面没事，history 那一项量过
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
        jobs = [play, music, own, history, battles, sound, calm, shots, *(functools.partial(layout, n=n, w=w) for w in (320, 390, 1000, 1360)),
                *(functools.partial(month, w=w, h=h) for w, h in ((320, 640), (390, 844), (1000, 800), (1360, 860)))]
        async def run(j):                                                 # 一项半路出错，别的照样跑完
            name = getattr(j, "func", j).__name__
            try: await j(browser)
            except Exception as e: check(f"{name} 没跑完", False, " / ".join(str(e).split("\n")[:3]))
        await asyncio.gather(*(run(j) for j in jobs if not ONLY or getattr(j, "func", j).__name__ in ONLY))
    check("没点之前不连外面的网址，点了也只连 YouTube", not outside, outside[:5])
    check("控制台没有报错", not errors, errors)
    print(f"\n有 {len(bad)} 项不对，先别推送" if bad else "\n全部通过" if not ONLY else "\n这几项通过，上线前还要全跑一遍"); sys.exit(bool(bad))


asyncio.run(main())

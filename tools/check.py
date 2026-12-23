#!/usr/bin/env python3
"""上线前的检查：真开一个浏览器，把页面从头用一遍。约半分钟，全部通过才推送。

依赖：pip install playwright && playwright install chromium（想查字体缺不缺字，再装 fonttools brotli）
用法：python3 tools/check.py                    只检查
      python3 tools/check.py 截图目录            顺便存几张截图，自己看一眼版面
      python3 tools/check.py 截图目录 disc own  只跑其中几项，名字就是下面的函数名；上线前要全跑
"""
import asyncio, datetime, functools, http.server, io, json, struct, sys, tempfile, threading, wave, zlib
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
ONLY = sys.argv[2:]
FIRST = datetime.date(2026, 12, 21)          # 第一天，和 app.js 里的 FIRST 一致
TODAY = datetime.datetime(2026, 12, 30, 12)  # 检查时把浏览器的“今天”固定在这一天
KEY = "daily-drum.v1"
bad, errors, outside = [], [], []            # outside：除了剧照和音乐，页面还连了哪些外面的网址，应该一个都没有


def png(w, h):                               # 一张上浅下深的假图，剧照用它顶替，检查时不用真去外面取
    line = lambda y: b"\0" + bytes((150 - y * 90 // h, 140 - y * 80 // h, 130 - y * 70 // h)) * w
    part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">2I5B", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(b"".join(map(line, range(h))))) + part(b"IEND", b"")


def wav(seconds):                            # 一段假的音乐
    out = io.BytesIO()
    with wave.open(out, "wb") as w: w.setparams((1, 1, 8000, 0, "NONE", "")); w.writeframes(bytes([96, 160]) * 4000 * seconds)
    return out.getvalue()


STILL, GREY, SONG = png(480, 270), png(120, 90), wav(20)
OUTER, WATCH = "https://music.163.com/song/media/outer/url?id=", "https://www.youtube.com/watch?v="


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
window.settle = () => document.getAnimations().forEach(a => { if (a.effect.getComputedTiming().endTime < Infinity) a.finish(); });        // 动画直接跳到头，量的是停下来的样子；一直转的唱片不管
window.covered = () => { const d = document.getElementById('drum'), h = box(document.getElementById('head')), out = [];
  for (const k of [0, .3, .48]) for (let a = 0; a < 8; a++) { const x = h.left + h.width / 2 + Math.cos(a * Math.PI / 4) * k * h.width, y = h.top + h.width / 2 + Math.sin(a * Math.PI / 4) * k * h.width, e = document.elementFromPoint(x, y);
    if (y < innerHeight && !d.contains(e)) out.push(e && (e.id || e.className)); } return out; };"""


def check(name, ok, detail=""):
    print(("通过  " if ok else "不对  ") + name + ("" if ok else f"：{detail}"))
    if not ok: bad.append(name)


async def elsewhere(route):
    url = route.request.url
    if url.startswith(OUTER) and route.request.headers.get("referer"): errors.append("放歌时带上了自己的网址，网易云可能会拦：" + url)
    if url.startswith(WATCH): return await route.fulfill(content_type="text/html", body="<p>video</p>")       # 点了链接才开的
    dead = getattr(route.request.frame.page.context, "dead", ())          # 这一页里，哪些东西装作取不到
    if url.startswith("https://i.ytimg.com/vi/"): await route.fulfill(content_type="image/png", body=GREY if "still" in dead else STILL)
    elif url.startswith(OUTER):
        gone = "song" in dead or url[len(OUTER):-4] in dead
        await route.fulfill(content_type="text/html" if gone else "audio/wav", body="<p>404</p>" if gone else SONG)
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
        const s = v.song || {}; if (!['name', 'by', 'lang', 'words'].every(k => str(s[k]))) out.push(no + ' 歌缺字段');
        else { if (s.lang !== 'zh' && !str(s.zh)) out.push(no + ' 外文歌词缺译文'); if (s.words.split(' / ').length > 4 || s.words.length > 100) out.push(no + ' 歌词只取一两句，别超过四行'); }
        if (!['name', 'lang', 'quote', 'scene', 'find'].every(k => str(f[k])) || typeof f.who !== 'string') out.push(no + ' 影视缺字段');
        if (f.lang !== 'zh' && !str(f.zh)) out.push(no + ' 外语原话缺译文');
        if (!v.old || !str(v.old.line) || !str(v.old.by)) out.push(no + ' 古诗文缺字段'); });
      VERSES.forEach((v, i) => { const no = `第 ${i + 1} 份 ${v.title}`, f = v.film, zh = f.zh ? f.zh.split(' / ') : [];
        const m = /^[\\w-]{11}\\/(?:hq)?[0-3] (\\d+) (\\d+) (\\d+)$/.exec(f.pic || '');
        if (f.pic !== '' && (!m || +m[1] + +m[3] > 100 || +m[3] < 20)) out.push(`${no} 影视的 pic 要写成“编号/第几张 左 上 宽”，没有就写空字符串`);
        for (const [k, x] of [['歌', v.song], ['影视', f]]) {
          if (!/^(?:[\\w-]{11}@\\d+)?$/.test(x.clip === undefined ? '缺' : x.clip)) out.push(`${no} ${k}的 clip 要写成“编号@秒”，没有就写空字符串`); }
        if (zh.length && zh.length !== f.quote.split(' / ').length) out.push(no + ' 原话和译文的字幕条数对不上'); });
      const t = VERSES.map(v => v.title); if (new Set(t).size !== t.length) out.push('有重复的标题');
      const given = TALKS.flatMap(x => x.days.split(' '));
      TALKS.forEach(x => { if (!['days', 'who', 'at', 'lang', 'quote'].every(k => str(x[k])) || !/^https:/.test(x.url)) out.push('演讲缺字段：' + x.who);
        if (x.lang !== 'zh' && !str(x.zh)) out.push('演讲缺译文：' + x.who); });
      if (given.some(d => !t.includes(d)) || new Set(given).size !== given.length) out.push('演讲的 days 写错了标题，或者一天配了两段');
      if (STAGES.length !== 6 || STAGES.some(s => s.battles.length !== 5)) out.push('路线要六段，每段五仗');
      const team = STAGES.flatMap(s => s.cheer.map(x => x.split(' ').map(n => t.indexOf(n)))), far = (a, b) => { const k = Math.abs(a - b); return Math.min(k, t.length - k) > 6; };
      if (team.length !== 30 || team.flat().includes(-1)) out.push('cheer 要给每一仗配上，写的标题要在 VERSES 里有');
      team.forEach((a, i) => { if (a.some(x => team[(i + 1) % team.length].includes(x))) out.push(`第 ${i + 1} 仗和下一仗配了同一份，换仗会看不出变化`);
        if (t.some((_, d) => !a.some(x => far(x, d)))) out.push(`第 ${i + 1} 仗配的几份挨得太近，有的日子挑不出离得远的`); });
      return [VERSES.length, out, t.join(''), VERSES.flatMap(v => v.lines).join('') + STAGES.map(s => s.name).join(''), VERSES.map(v => v.old.line + v.old.by).join(''), ['zh', 'en', 'ja'].map(l => VERSES.filter(v => v.song.lang === l).map(v => v.song.words.replaceAll(' / ', '')).join(''))]; }""")
    check(f"内容 {r[0]} 份，字段齐全，画面和字幕写对了", not r[1], r[1])
    lost = await page.evaluate("""() => { const ids = BGM.map(b => b.id || b.file), out = BGM.filter(b => !(Number.isInteger(b.id) || b.file) || !b.name || !b.by || !(b.vol > 0 && b.vol <= 1)).map(b => b.name);
      return [ids.length, new Set(ids).size, out]; }""")
    check(f"歌单 {lost[0]} 首，编号、名字、音量都写了，没有重复的", lost[0] > 0 and lost[0] == lost[1] and not lost[2], lost)
    try:
        from fontTools.ttLib import TTFont
        lack = lambda f, text: "".join(sorted(set(text) - {" "} - {chr(c) for c in TTFont(ROOT / "fonts" / f).getBestCmap()}))
        no = lack("title.woff2", r[2]) + lack("chant.woff2", r[3] + r[5][0]) + lack("latin.woff2", r[5][1]) + lack("kana.woff2", r[5][2])
        check("题目、四句词和歌词的字，毛笔字体里都有", not no, f"缺 {no}，重新跑 tools/subset_font.py")
        print(f"提示  古诗文里会用系统楷体补的字：{lack('chant.woff2', r[4]) or '无'}")
    except ImportError:
        print("提示  没装 fonttools，没有检查毛笔字体缺不缺字")
    await page.context.close(); return r[0]


async def layout(browser, n, w, h):
    # 把“今天”设在第一轮的最后一天，在周历上从头点到尾，每一天都量一遍
    page = await new_page(browser, w, h, datetime.datetime(2026, 12, 21, 12) + datetime.timedelta(n - 1)); await page.goto(URL); await page.evaluate("document.fonts.ready")
    days, out = await page.evaluate("""() => { const all = [], el = s => document.querySelector(s), wide = innerWidth >= 1000, days = [...document.querySelectorAll('button.day')].map(b => b.dataset.d);
      const within = (a, b) => a.left >= b.left - 1 && a.right <= b.right + 1 && a.top >= b.top - 1 && a.bottom <= b.bottom + 1;
      for (const d of days) { const out = []; el(`button.day[data-d="${d}"]`).click(); scrollTo(0, 0);
        if (document.documentElement.scrollWidth > innerWidth) out.push('整页撑破'); settle();
        document.querySelectorAll('#lines p').forEach(p => (wide ? [...p.children] : [p]).forEach(e => {
          if (box(e).height > parseFloat(getComputedStyle(e).lineHeight) * 1.5) out.push('词折行：' + p.textContent);
          if (ink(e).left < 10 || ink(e).right > innerWidth - 10) out.push('词贴边：' + p.textContent); }));
        if (inDrum() > 40.6) out.push('题目出圈 ' + inDrum().toFixed(1));
        if (box(el('.days')).bottom > box($('drum')).top || covered().length) out.push('鼓被挡住 ' + covered());
        if (ink($('title')).bottom > ink($('hint')).top + 2) out.push('题目压到小字');
        document.querySelectorAll('.shot').forEach(e => [...e.children].forEach(t => { if (!within(ink(t), box(e))) out.push('字幕出框：' + t.textContent); }));
        const disc = box($('disc')), r = disc.width / 2, far = b => Math.hypot(Math.max(b.left - disc.left - r, 0, disc.left + r - b.right), Math.max(b.top - disc.top - r, 0, disc.top + r - b.bottom)) - r;
        document.querySelectorAll('#lines p > span').forEach(e => { const b = ink(e), pad = (b.height - parseFloat(getComputedStyle(e).fontSize)) / 2; if (far({ left: b.left, right: b.right, top: b.top + pad, bottom: b.bottom - pad }) < 0) out.push('唱片碰到词：' + e.textContent); });
        document.querySelectorAll('#words p').forEach(p => { const b = ink(p); if (b.right > innerWidth - 8 || b.left < 8 || box(p).height > parseFloat(getComputedStyle(p).fontSize) * 1.6) out.push('歌词出边或折行：' + p.textContent); });
        document.querySelectorAll('#talk p').forEach(p => { if (ink(p).right > innerWidth - 8 || box(p).height > parseFloat(getComputedStyle(p).lineHeight) * 2.2) out.push('演讲出边或折成三行：' + p.textContent); });
        const parts = [el('.voices h2'), el('#words'), el('.song figcaption'), el('#shots'), el('.film figcaption'), el('#talk'), el('.talk figcaption'), el('.scroll'), el('.battle')].map(e => [e.id || e.className || e.tagName, box(e)]);
        parts.forEach(([a, x], i) => parts.slice(i + 1).forEach(([b, y]) => { if (Math.min(x.right, y.right) - Math.max(x.left, y.left) > 1 && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 1) out.push(`叠在一起：${a} 和 ${b}`); }));
        if (box(el('.scroll')).right > innerWidth || box(el('.scroll')).left < 0 || !within(ink($('oldBy')), box(el('.scroll'))) || !within(ink($('oldLine')), box(el('.scroll')))) out.push('古诗文或落款出框');
        if ([...$('oldLine').children].some(s => box(s).width > parseFloat(getComputedStyle(s).lineHeight) * 1.5)) out.push('古诗文折列');
        if (out.length) all.push([d, $('title').textContent, ...out]); }
      return [days.length, all]; }""")
    check(f"{w}×{h}，{n} 份都不撑破、不折行、字不出圈，几样东西不叠在一起，唱片不挡鼓也不挡词", days == n and not out, (days, out)); await page.context.close()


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
    # 来助阵的电影、歌、演讲、古诗文出自哪一份；几样对不上同一份，就是空
    who = lambda: page.evaluate("(VERSES.find(v => $('filmName').textContent.endsWith(`《${v.film.name}》`) && $('songName').textContent === `${v.song.by}《${v.song.name}》` && [...$('words').children].map(e => e.textContent).join(' / ') === v.song.words && $('talkWho').textContent === TALKS.find(t => t.days.split(' ').includes(v.title)).who && $('oldBy').textContent === v.old.by) || {}).title"); a = await who()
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


async def sing(browser):
    # 歌词翻到了才一行行亮起来；系统设了“减少动态效果”，一直是亮的
    lit = "getComputedStyle(document.querySelector('#words p:last-child span')).backgroundPositionX"; page = await new_page(browser); await page.goto(URL + "?d=2026-12-22"); await page.wait_for_timeout(300)
    a = await page.evaluate("$('words').className"), await page.evaluate(lit); await page.evaluate("$('words').scrollIntoView({ block: 'center' })"); await page.wait_for_function("$('words').classList.contains('sing')"); await page.wait_for_timeout(500); b = await page.evaluate(lit)
    if SHOTS: await page.wait_for_timeout(600); await page.screenshot(path=SHOTS / "phone-sing.png")
    await page.wait_for_function(lit + " === '0%'"); check("歌词翻到了才从左往右一行行亮，最后全亮", a == ("wait", "100%") and b == "100%", (a, b)); await page.context.close()
    page = await new_page(browser, reduced_motion="reduce"); await page.goto(URL); check("减少动态效果时，歌词直接是亮的", await page.evaluate("$('words').className === '' && getComputedStyle(document.querySelector('#words span')).color === 'rgb(251, 235, 203)'")); await page.context.close()


async def stills(browser):
    # 台词拼图：第一条是整幅剧照，后面几条只露画面底下；取不到图，字照样在
    page = await new_page(browser); ask = page.evaluate; await page.goto(URL + "?d=2026-12-21"); await page.wait_for_function("$('shots').classList.contains('seen')")
    r = await ask("""(f => ({ says: [...document.querySelectorAll('.say')].map(e => e.textContent).join(' ') === f.quote.replaceAll(' / ', ' '), n: document.querySelectorAll('.shot').length === f.quote.split(' / ').length,
      tall: [...document.querySelectorAll('.shot')].map(e => +(box(e).width / box(e).height).toFixed(2)), pic: getComputedStyle($('shots')).getPropertyValue('--pic'), lang: document.querySelector('.say').lang }))(VERSES[0].film)""")
    check("台词一条一条叠在剧照上，第一条是整幅画面", r["says"] and r["n"] and r["tall"][0] == 1.78 and all(x > 4 for x in r["tall"][1:]) and "/vi/sx-1Bmx427U/maxres1.jpg" in r["pic"] and r["lang"] == "en", r)
    if SHOTS: await page.locator(".film").scroll_into_view_if_needed(); await page.screenshot(path=SHOTS / "phone-film.png")
    links = await ask("VERSES.map((v, i) => { const u = f => f.clip ? 'watch?v=' + f.clip.split('@')[0] : 'search_query='; return [u(v.film), u(v.song)]; })"); no = []
    await at(page, datetime.datetime(2026, 12, 21, 12) + datetime.timedelta(len(links) - 1)); await page.goto(URL)
    got = await ask("[...document.querySelectorAll('button.day')].map(b => b.dataset.d).map(d => { document.querySelector(`button.day[data-d=\"${d}\"]`).click(); return [$('filmLink').href, $('songLink').href, $('filmLink').textContent]; })")
    for i, (want, have) in enumerate(zip(links, got)):
        if want[0] not in have[0] or want[1] not in have[1] or (have[2] == "去看这一段") != want[0].startswith("watch"): no.append((i, want, have))
    check("每一天的两个链接都对得上，没有官方片段的给搜索", len(got) == len(links) and not no, no[:3]); await page.context.close()
    page = await new_page(browser); page.context.dead = {"still"}; await page.goto(URL + "?d=2026-12-21"); await page.wait_for_function("$('shots').classList.contains('bare')")
    r = await page.evaluate("[...document.querySelectorAll('.shot')].every(e => ink(e).height > 20 && ink(e.lastChild).bottom <= box(e).bottom)"); check("剧照取不到，台词照样看得清", r); await page.context.close()


# 鼓点缩到 0.6 秒，省时间；bgm 是页面里那个看不见的音乐播放器。now 依次是：音乐在响、鼓在响、唱片在转、歌名抽出来了
QUICK = """const A = window.Audio; window.Audio = function () { return window.bgm = new A(); }; window.drums = 0;
  document.addEventListener('DOMContentLoaded', () => { if (!window.DrumMusic) return; const s = DrumMusic.schedule; DrumMusic.schedule = (c, t, o) => { drums++; const r = s(c, t, o); r.end = t + .6; return r; }; });
  window.now = () => [!bgm.paused, document.body.className === 'playing', $('disc').classList.contains('on'), $('player').classList.contains('open')].map(Number).join('');
  window.tune = () => (bgm.src.match(/id=(\\d+)/) || [])[1] + $('nowName').textContent;"""
HEARD = "!bgm.paused && bgm.currentTime > .1"
async def skip(page): await page.hover("#disc"); await page.click("#player .next")          # 鼠标放到唱片上，歌名就出来


async def disc(browser):
    page = await new_page(browser); text = page.inner_text; wait = page.wait_for_timeout; ask = page.evaluate; tap = page.click; until = page.wait_for_function; ctx = page.context; LOW = "#own >> xpath=preceding-sibling::button"
    await page.add_init_script(QUICK); await page.goto(f"{URL}?d=2026-12-22"); await wait(300); a = await ask("now()"), await ask("[bgm.currentTime, getComputedStyle($('disc'), '::after').display, $('nowName').textContent, $('nowBy').textContent]")
    if SHOTS: await wait(500); await page.screenshot(path=SHOTS / "phone-ask.png")
    check("浏览器不让自己响，就写明点一下页面，唱片露出播放键，当天的歌排在最前", a == ("0001", [0, "block", "点一下页面，音乐就响", "你，冠军"]), a)
    await tap("h1"); await until(HEARD); B = await ask("BGM.map(b => [String(b.id), b.id + b.name])"); a = await ask("now()"), await ask("tune()"), await ask("$('disc').getAnimations({ subtree: true }).map(a => a.animationName).join()"), await ask("!document.querySelector('#player img, .song img')"), await text("#tune")
    check("随便点一下就响，唱片转起来，不放歌手的图，歌名抽出来", a[:4] == ("1011", "548706798你，冠军", "spin", True) and a[4].startswith("正在放：你，冠军，吕大叶"), a)
    if SHOTS: await wait(300); await page.screenshot(path=SHOTS / "phone-disc.png")
    await wait(1100); a = await ask("bgm.volume"); await wait(4300); check("声音慢慢起来，起到这首歌该有的响度；歌名过几秒收回去", a == .9 and await ask("now()") == "1010", (a, await ask("now()")))
    await tap(LOW); await until(HEARD); a = await ask("[now(), tune()]"); await skip(page); await until(HEARD + " && tune().startsWith('" + B[3][0] + "')"); check("换一首，两个地方都能按，歌名跟着换", a == ["1011", B[2][1]] and await ask("now()") == "1011", (a, await ask("now()")))
    await ask("$('drum').click(); $('drum').click()"); await wait(250); a = await ask("[now(), drums, bgm.currentTime]"); await until(HEARD); b = await ask("[now(), tune()]")
    check("敲鼓时音乐让开，连点两下鼓只响一遍，鼓完了音乐接上，不再抽歌名", a[:2] == ["0100", 1] and b == ["1010", B[3][1]], (a, b))
    await tap("#drum"); await wait(200); a = await ask("now()"); await tap("#drum"); await wait(100); check("鼓敲到一半点停，音乐接着放", (a, await ask("now()")) == ("0100", "1010"), (a, await ask("now()")))
    await tap('button.day[data-d="2026-12-24"]'); await tap("#back"); await tap("#skip"); await wait(60); check("换日子、换仗，音乐不断", await ask("now()") == "1010" and (await ask("tune()"))== B[3][1], await ask("now()"))
    async with page.expect_popup() as pop: await tap("#songLink")
    await wait(60); a = await ask("now()"); await (await pop.value).close(); await ask("document.dispatchEvent(new Event('visibilitychange'))"); await wait(60); check("去看片子、听歌时音乐先停，回来接着放", (a, await ask("now()")) == ("0000", "1010"), (a, await ask("now()")))
    await ask("bgm.dispatchEvent(new Event('ended'))"); await wait(60); a = await ask("tune()"); await ask("bgm.pause()"); await wait(60); check("一首放完接下一首；耳机上按了暂停，唱片跟着停", a == B[4][1] and await ask("now()") == "0000", (a, await ask("now()")))
    ctx.dead = {B[5][0], B[6][0]}; await skip(page); await until(HEARD + " && tune().startsWith('" + B[7][0] + "')"); check("有两首放不了，自己跳到能放的那首", await ask("now()") == "1011", await ask("now()"))
    await tap("#disc"); await wait(60); a = await ask("now()"), await ask("sessionStorage.getItem('daily-drum.music')"); await page.reload(); await wait(150); await tap("h1"); await tap("#drum"); await until("$('hint').textContent === '再来一遍'"); await wait(150)
    check("点唱片就停，刷新、敲完鼓都不再自己响", a == ("0000", "off") and await ask("now()") == "0000", (a, await ask("now()")))
    ctx.dead = {"song"}; await tap("#disc"); await until("$('tune').textContent.includes('连不上')"); a = await ask("now()"); ctx.dead = (); await tap("#disc"); await until(HEARD); check("一首都放不了，会说怎么办，不会一直转；通了再点就响", a == "0000" and await ask("now()") == "1011" and "连不上" not in await text("#tune"), a)
    await ctx.close()
    free = await browser.browser_type.launch(args=["--autoplay-policy=no-user-gesture-required"]); page = await new_page(free); await page.add_init_script(QUICK); await page.goto(URL); await page.wait_for_function(HEARD)
    check("浏览器准许的话，打开页面自己就响", await page.evaluate("now() === '1011' && $('nowName').textContent === BGM[9].name"), await page.evaluate("[now(), tune()]"))
    await page.click("#disc"); again = await page.context.new_page(); await again.add_init_script(TOOLS); await again.add_init_script(QUICK); await again.goto(URL); await again.wait_for_function(HEARD); check("上回点停了，下回打开照样自己响", await page.evaluate("now()") == "0000" and await again.evaluate("now()") == "1011"); await free.close()


async def own(browser):
    page = await new_page(browser); text = page.inner_text; wait = page.wait_for_timeout; ask = page.evaluate; await page.add_init_script(QUICK); await page.goto(URL)
    with tempfile.TemporaryDirectory() as tmp:
        async def pick(**files):
            paths = [Path(tmp) / f"{n}.wav" for n in files]
            for q, body in zip(paths, files.values()): q.write_bytes(body)
            async with page.expect_file_chooser() as f: await page.click("#own")
            await (await f.value).set_files(paths); await wait(200)
        await pick(甲=wav(3), 坏的=b"not audio", 乙=wav(3)); a = await ask("[bgm.src.startsWith('blob:'), now(), $('nowName').textContent]"), await text("#tune"); await skip(page); await page.wait_for_function(HEARD + " && $('nowName').textContent === '乙'")
        await page.reload(); await wait(200); await page.click("h1"); await page.wait_for_function(HEARD); b = await text("#tune")
        check("换成自己的几首：选了就放，坏的跳过，刷新还在", a[0] == [True, "1011", "甲"] and a[1] == b == "背景音乐用的是你自己的 3 首，存在这个浏览器里，不上传。正在放：甲。", (a, b))
        await page.click("#own"); await page.wait_for_function(HEARD); await page.reload(); await wait(200); check("换回原来的歌单，刷新还是原来的", "你自己的" not in await text("#tune") and await text("#own") == "换成我自己的", await text("#tune"))
        await pick(坏的=b"not audio"); await page.wait_for_function("$('tune').textContent.includes('MP3')"); check("自己的文件放不了，会说怎么办", await ask("now()") == "0000", await text("#tune"))
    await page.context.close()


async def calm(browser):
    page = await new_page(browser, reduced_motion="reduce"); await page.add_init_script(QUICK); await page.goto(URL); await page.click("h1"); await page.wait_for_function(HEARD); moving = "document.getAnimations().filter(a => !(a instanceof CSSTransition)).length"; a = await page.evaluate(moving)
    await page.click("#drum"); await page.wait_for_timeout(300); a = a, await page.evaluate(moving); check("系统设了“减少动态效果”，鼓不晃，唱片不转", a == (0, 0), a); await page.context.close()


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
        browser = await pw.chromium.launch()
        n = await content(browser)
        jobs = [play, disc, own, sing, stills, history, battles, sound, calm, shots, *(functools.partial(layout, n=n, w=w, h=h) for w, h in ((320, 640), (375, 553), (390, 664), (1000, 800), (1360, 860))),
                *(functools.partial(month, w=w, h=h) for w, h in ((320, 640), (390, 844), (1000, 800), (1360, 860)))]
        async def run(j):                                                 # 一项半路出错，别的照样跑完
            name = getattr(j, "func", j).__name__
            try: await j(browser)
            except Exception as e: check(f"{name} 没跑完", False, " / ".join(str(e).split("\n")[:3]))
        await asyncio.gather(*(run(j) for j in jobs if not ONLY or getattr(j, "func", j).__name__ in ONLY))
    check("只去外面取剧照和音乐，不连别的", not outside, outside[:5])
    check("控制台没有报错", not errors, errors)
    print(f"\n有 {len(bad)} 项不对，先别推送" if bad else "\n全部通过" if not ONLY else "\n这几项通过，上线前还要全跑一遍"); sys.exit(bool(bad))


asyncio.run(main())

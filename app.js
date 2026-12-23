(function () {
  const $ = id => document.getElementById(id);
  const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const KEY = "daily-drum.v1", PER = 5, TOTAL = STAGES.length * PER;
  const NUM = ["一", "二", "三", "四", "五", "六"], WEEK = "日一二三四五六";
  const calm = matchMedia("(prefers-reduced-motion: reduce)");

  // ---- 存取：只在本机浏览器 ----
  let state = { pos: 0, log: [] };
  try {
    const s = JSON.parse(localStorage.getItem(KEY));
    if (s && Array.isArray(s.log) && s.pos >= 0 && s.pos < TOTAL) state = s;
  } catch (_) {}
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); return true; } catch (_) { return false; } };

  // ---- 日期 ----
  // view 是正在翻看的那一天，空着就是今天。战绩永远记在真实的今天，和 view 无关。
  let view = null;
  const q = new URLSearchParams(location.search).get("d");            // ?d=2026-12-25 直接打开某一天，也能预览以后的
  if (/^\d{4}-\d{2}-\d{2}$/.test(q || "")) { const [y, m, d] = q.split("-").map(Number); view = new Date(y, m - 1, d); }
  const viewDay = () => view || new Date();
  const iso = d => [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join("-");
  const FIRST = new Date(2026, 11, 21);                               // 第一天，星期一，用第 1 份
  const utc = d => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()), dayNo = d => Math.round((utc(d) - utc(FIRST)) / 864e5);
  const dayAt = n => new Date(FIRST.getFullYear(), FIRST.getMonth(), FIRST.getDate() + n);
  const verseOf = d => VERSES[((dayNo(d) % VERSES.length) + VERSES.length) % VERSES.length];
  const todayIso = () => iso(new Date());
  let openedOn = todayIso(), verse;

  // ---- 断行：先按标点断，不够再在词与词之间断，不把一个词劈成两行 ----
  const phrases = t => t.match(/[^，。；：、？！]+[，。；：、？！]*/g) || [t], bare = t => t.replace(/[，。；：、]+$/, "");
  const cutter = window.Intl && Intl.Segmenter ? new Intl.Segmenter("zh", { granularity: "word" }) : null;
  function words(t) {
    const out = []; let open = false;
    for (const { segment: w, isWordLike } of cutter ? cutter.segment(t) : [{ segment: t, isWordLike: true }]) {
      const lead = /[“《（]/.test(w), last = out.length - 1;           // 标点、“的了着过”跟着前一个词，数字带上后面的量词
      if (last >= 0 && (open || (!isWordLike && !lead) || /^[的地得了着过吗呢吧]$/.test(w) || /\d\s?$/.test(out[last]))) out[last] += w; else out.push(w);
      open = lead;
    }
    return out;
  }
  const soft = (id, text) => $(id).replaceChildren(...phrases(text).map(x => {
    const s = make("span", "phrase"); words(x).forEach((w, i) => s.append(...(i ? [make("wbr"), w] : [w]))); return s; }));
  // 一句词分成几行：有标点按标点，没标点的长句对半分
  function rows(line) {
    const p = phrases(line); if (p.length > 1 || bare(line).length < 6) return p;
    let a = "", best = 0, half = bare(line).length / 2;
    words(line).forEach(w => { a += w; if (a.length < bare(line).length && Math.abs(a.length - half) < Math.abs(best - half)) best = a.length; });
    return best ? [line.slice(0, best), line.slice(best)] : p;
  }

  // ---- 鼓 ----
  const NS = "http://www.w3.org/2000/svg";
  const el = (n, a, kids) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); (kids || []).forEach(k => e.append(k)); return e; };
  const studs = [], ring = el("circle", { cx: 200, cy: 200, r: 60, class: "ripple" }), wave = el("circle", { cx: 200, cy: 200, r: 196, class: "wave" });
  const top = el("g", { id: "drumTop" }, [
    el("circle", { cx: 200, cy: 200, r: 198, class: "rim" }), el("circle", { cx: 200, cy: 200, r: 161, class: "lip" }), el("circle", { cx: 200, cy: 200, r: 158, class: "skin" }),
    el("circle", { cx: 200, cy: 200, r: 146, class: "ring" }), el("circle", { cx: 200, cy: 200, r: 141, class: "ring" }), ring]);
  for (let i = 0; i < TOTAL; i++) {
    const a = i / TOTAL * Math.PI * 2 - Math.PI / 2;
    const c = el("circle", { cx: (200 + 179.5 * Math.cos(a)).toFixed(1), cy: (200 + 179.5 * Math.sin(a)).toFixed(1), r: 8.5, class: "stud" });
    studs.push(c); top.append(c);
  }
  $("drumSvg").append(
    el("defs", {}, [el("radialGradient", { id: "skin" }, [el("stop", { offset: "0", "stop-color": "#F4DFB3" }), el("stop", { offset: ".72", "stop-color": "#EFD5A2" }), el("stop", { offset: "1", "stop-color": "#DDB878" })])]),
    wave, el("path", { d: "M2 200a198 198 0 0 1 396 0v24a198 198 0 0 1-396 0z", class: "barrel" }), top);
  function drawStuds() {
    const n = state.log.length, lit = n && n % TOTAL === 0 ? TOTAL : n % TOTAL;
    studs.forEach((s, i) => s.classList.toggle("on", i < lit));
    return lit;
  }
  // 鼓面上的字：平时是当天的题目，擂鼓时一句一句换成词。
  // 字号照着圆来算，几行几个字都落在鼓皮里；up 是整块字往上提多少，给鼓槌和小字让地方。
  function face(rows, up) {
    const w = Math.max(...rows.map(r => r.length)), h = rows.length * 1.06, R = 40;
    const a = (w * w + h * h) / 4, b = h * up, c = up * up - R * R, e = $("title");
    e.style.setProperty("--size", Math.min(46, (Math.sqrt(b * b - 4 * a * c) - b) / 2 / a).toFixed(2) + "cqw"); e.style.setProperty("--up", up);
    e.replaceChildren(...rows.map(r => make("span", "", r)));
  }
  const showTitle = () => { const t = verse.title; t.length === 4 ? face([t.slice(0, 2), t.slice(2)], 4.5) : face([t], 2.5); };

  function renderDay() {
    const d = viewDay();
    verse = verseOf(d);
    showTitle();
    $("hint").textContent = view ? "点鼓，听这一天" : "点鼓，开声音";
    $("drum").setAttribute("aria-label", `擂鼓，播放这一天的鼓点：${verse.title}`);
    const split = verse.lines.map(rows), longest = a => Math.max(...a.map(x => bare(x).length));
    const box = $("lines").parentElement.style; box.setProperty("--line", longest(verse.lines)); box.setProperty("--row", longest(split.flat()));
    $("lines").replaceChildren(...split.map(r => { const p = make("p");
      p.append(...r.map(x => { const s = make("span", "", bare(x)); if (x !== bare(x)) s.append(make("i", "stop", x.slice(bare(x).length))); return s; })); return p; }));
    $("back").hidden = !view;
    renderCheer(); drawStrip();
  }

  // ---- 来助阵的：平时是当天那一份。今天换了仗，就换成配那一仗的，记在这一天名下，以后翻回来还是它 ----
  const HELP = "daily-drum.help"; let help = {};                        // { 日期: [给第几仗助阵, 用的第几份] }
  try { help = JSON.parse(localStorage.getItem(HELP)) || {}; } catch (_) {}
  const cheerOf = d => VERSES[(help[iso(d)] || [])[1]] || verseOf(d);
  // 画面用官方视频自带的几张图，直接从 YouTube 的图片地址取。写法是“编号/第几张 左 上 宽”：0 是封面，1 2 3 是片子走到四分之一、一半、四分之三，
  // 前面带 hq 的只有小图，上下有黑边；左、上、宽是取画面的哪一块，都是百分数。tall 是框的高占宽的几成。取不到就不放图，字照样在
  function paint(e, pic, tall) {
    const m = (pic || "").match(/^([\w-]{11})\/(hq)?(\d) (\d+) (\d+) (\d+)$/), img = new Image(), bare = () => { if (e.pic === pic) e.classList.add("bare"); };
    e.pic = pic; e.classList.remove("seen", "bare"); if (!m) { bare(); return; }
    const [, id, hq, n, x, y, w] = m, url = `https://i.ytimg.com/vi/${id}/${hq || "maxres"}${+n || "default"}.jpg`, low = +y + w * tall * 16 / 9, under = hq ? 12.5 + .75 * (100 - low) : 100 - low;
    e.style.setProperty("--z", 100 / w); e.style.setProperty("--x", -x / w); e.style.setProperty("--y", -under * (hq ? .75 : .5625) / w);
    img.onerror = bare; img.onload = () => { if (img.naturalWidth < 300) bare(); else if (e.pic === pic) { e.style.setProperty("--pic", `url("${url}")`); e.classList.add("seen"); } };      // 没有这张图时，YouTube 会给一张 120 宽的灰图
    img.src = url;
  }
  const watch = clip => { const [id, t] = clip.split("@"); return `https://www.youtube.com/watch?v=${id}${+t ? `&t=${t}s` : ""}`; };
  const search = q => "https://www.youtube.com/results?search_query=" + encodeURIComponent(q);
  const tongue = l => l === "zh" ? "zh-CN" : l;
  // 歌词露出来了才开始亮
  const ears = window.IntersectionObserver && !calm.matches ? new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { ears.disconnect(); $("words").classList.add("sing"); } }, { threshold: .35 }) : null;
  function listen() { $("words").classList.remove("sing"); if (ears) { ears.disconnect(); $("words").classList.add("wait"); ears.observe($("words")); } }
  function renderCheer() {
    const d = viewDay(), { title, song, film, old } = cheerOf(d);
    $("cheerName").textContent = view ? "这一天来助阵的" : "今天来助阵的";
    // 台词一句一条，叠成一张拼图。字号按最长的一条算，尽量一条一行
    const wide = film.lang === "en" || film.lang === "hi" ? .53 : 1, tidy = t => wide === 1 ? bare(t) : t, say = film.quote.split(" / ").map(tidy), zh = film.zh ? film.zh.split(" / ") : [];
    $("shots").style.setProperty("--n", Math.max(...say.map(t => t.length)) * wide); $("shots").style.setProperty("--most", say.length > 1 ? "1.625rem" : "2.125rem");
    $("shots").replaceChildren(...say.map((t, i) => { const p = make("p", "shot"), a = make("span", "say", t); a.lang = tongue(film.lang); p.append(a); if (zh[i]) p.append(make("span", "zh", bare(zh[i]))); return p; }));
    paint($("shots"), film.pic, 9 / 16);
    $("filmName").textContent = `${film.who ? film.who + "，" : ""}《${film.name}》`; $("filmScene").textContent = film.scene;
    $("filmLink").textContent = film.clip ? "去看这一段" : "去找这一段"; $("filmLink").href = film.clip ? watch(film.clip) : search(film.find);
    // 歌词一行一行写大，翻到这儿时从左往右一行行亮起来，像正在唱
    const sung = song.words.split(" / "), latin = song.lang === "en";
    $("words").lang = tongue(song.lang); $("words").style.setProperty("--n", Math.max(...sung.map((t, i) => t.length * (latin ? .47 : 1) + i * .5 + .16)));
    $("words").replaceChildren(...sung.map((t, i) => { const p = make("p"), s = make("span", "", t); p.style.setProperty("--i", i); p.append(s); return p; }));
    $("songZh").textContent = (song.zh || "").split(" / ").join("，"); $("songZh").hidden = !song.zh;
    const name = make("span", "", song.name); name.lang = /[\u3040-\u30ff]/.test(song.name) ? "ja" : /[\u4e00-\u9fff]/.test(song.name) ? "zh-CN" : "en"; $("songName").replaceChildren(song.by + "《", name, "》"); $("songLink").href = song.clip ? watch(song.clip) : search(`${song.name} ${song.by}`);
    // 演讲一句比一句大，像声音越抬越高。--f 是这一句占最大字号的几成，--fit 是最大字号最多能到多宽
    const talk = TALKS.find(t => t.days.split(" ").includes(title)) || TALKS[VERSES.findIndex(v => v.title === title) % TALKS.length], said = talk.quote.split(" / "), w = talk.lang === "en" ? .54 : 1;
    const f = said.map((_, i) => said.length < 2 ? 1 : .58 + .42 * i / (said.length - 1));
    $("talk").lang = tongue(talk.lang); $("talk").style.setProperty("--fit", Math.min(...said.map((t, i) => 1 / (f[i] * t.length * w))));
    $("talk").replaceChildren(...said.map((t, i) => { const p = make("p", "", t); p.style.setProperty("--f", f[i]); return p; }));
    $("talkZh").textContent = talk.zh.split(" / ").join(""); $("talkZh").hidden = !talk.zh;
    $("talkWho").textContent = talk.who; $("talkAt").textContent = talk.at; $("talkLink").href = talk.url;
    listen();
    disc.from(dayNo(d));
    const poem = phrases(old.line); $("oldLine").style.setProperty("--cols", poem.length);
    $("oldLine").replaceChildren(...poem.map(x => make("span", "", x))); $("oldBy").textContent = old.by;
  }
  // 给现在这一仗找助阵的。每一仗在 data.js 里配了几份，挑离今天远的：太近的，前几天刚看过，或者过几天就轮到
  function recruit() {
    const n = VERSES.length, now = new Date(), at = VERSES.indexOf(verseOf(now));
    const far = v => { const gap = Math.abs(VERSES.indexOf(v) - at); return Math.min(gap, n - gap) > 6; };
    const fit = STAGES[Math.floor(state.pos / PER)].cheer[state.pos % PER].split(" ").map(t => VERSES.find(v => v.title === t)).filter(v => v && v !== cheerOf(now));
    const had = help[iso(now)];
    if (!had || had[0] !== state.pos) help[iso(now)] = [state.pos, VERSES.indexOf(fit.find(far) || fit[0])];      // 同一仗，一天里不换人
    try { localStorage.setItem(HELP, JSON.stringify(help)); } catch (_) {}
    if (view) go(null); else renderCheer();                               // 正翻看别的日子，就先回到今天
  }

  // ---- 选日子：平时一周一页，点月份展开成一月一页。展开是把鼓往下推，不盖在上面 ----
  const strip = $("strip"); let page = 0, whole = false;               // page：正显示第几页；whole：展开成整月了没有
  const pageOf = n => { const d = dayAt(n); return Math.max(0, whole ? (d.getFullYear() - FIRST.getFullYear()) * 12 + d.getMonth() - FIRST.getMonth() : Math.floor(n / 7)); };
  const pageStart = p => whole ? dayNo(new Date(FIRST.getFullYear(), FIRST.getMonth() + p, 1)) : p * 7;
  // near：要停在哪一天所在的那一页，不写就是正在看的那天
  function drawStrip(near) {
    const held = strip.contains(document.activeElement), tall = strip.offsetHeight, now = dayNo(new Date()), sel = dayNo(viewDay()), wins = {}, pages = [];
    state.log.forEach(x => { wins[x.d] = (wins[x.d] || 0) + 1; });
    const cell = n => {
      const li = make("li"), d = dayAt(n), won = wins[iso(d)], open = (n >= 0 && n <= now) || n === sel, b = make(open ? "button" : "span", "day" + (won ? " won" : ""));
      if (!whole) b.append(make("span", "", WEEK[d.getDay()]));
      b.append(make("span", "num", d.getDate())); li.append(b);
      if (!open) { li.setAttribute("aria-hidden", "true"); return li; }
      b.type = "button"; b.dataset.d = iso(d); b.tabIndex = n === sel ? 0 : -1; b.onclick = () => go(d);
      b.setAttribute("aria-pressed", n === sel); if (n === now) b.setAttribute("aria-current", "date");
      b.title = `${d.getMonth() + 1}月${d.getDate()}日，星期${WEEK[d.getDay()]}，${verseOf(d).title}${won ? `，赢过 ${won} 仗` : ""}`; b.setAttribute("aria-label", b.title);
      return li;
    };
    for (let p = 0; p <= pageOf(Math.max(now, sel, 0)); p++) {
      const ol = make("ol", "page"), from = pageStart(p), to = pageStart(p + 1);
      if (whole) ol.append(...[..."一二三四五六日"].map(w => { const li = make("li", "", w); li.setAttribute("aria-hidden", "true"); return li; }));
      for (let n = from; n < to; n++) ol.append(cell(n));
      if (whole) ol.children[7].style.gridColumnStart = (dayAt(from).getDay() + 6) % 7 + 1;       // 1 号排到它是星期几的那一列
      pages.push(ol);
    }
    strip.replaceChildren(...pages);
    $("days").classList.toggle("whole", whole);
    $("older").hidden = $("newer").hidden = pages.length < 2;             // 箭头会占宽度，先定下来再对齐
    page = pageOf(near === undefined ? sel : near); align();
    if (held) focusDay();
    if (tall && tall !== strip.offsetHeight && !calm.matches) strip.animate([{ height: `${tall}px` }, { height: `${strip.offsetHeight}px` }], { duration: 200, easing: "ease-out" });
  }
  const focusDay = () => { const b = strip.querySelector('[aria-pressed="true"]'); if (b) b.focus({ preventScroll: true }); };
  function align() { strip.scrollLeft = page * strip.clientWidth; showPage(); }
  function showPage() {
    const d = dayAt(pageStart(page)), y = d.getFullYear(), m = d.getMonth() + 1, unit = whole ? "月" : "周";
    $("older").disabled = page <= 0; $("newer").disabled = page >= strip.children.length - 1;
    $("older").setAttribute("aria-label", `往前翻一${unit}`); $("newer").setAttribute("aria-label", `往后翻一${unit}`);
    $("month").replaceChildren(make("span", "", y === new Date().getFullYear() ? "" : y), make("span", "", `${m}月`));
    $("month").setAttribute("aria-expanded", whole); $("month").title = whole ? "收起，只看一周" : "展开，看整月"; $("month").setAttribute("aria-label", `${y}年${m}月，${$("month").title}`);
  }
  function flip(k) {
    page += k; align();
    if (!calm.matches) strip.children[page].animate([{ transform: `translateX(${k * 48}px)`, opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 180, easing: "ease-out" });
  }
  // 展开时停在正显示的那一周所在的月；收起时回到正在看的那天
  function toggleMonth() {
    const sel = dayNo(viewDay()), near = whole || pageOf(sel) === page ? sel : pageStart(page);
    whole = !whole; drawStrip(near);
  }
  $("month").addEventListener("click", toggleMonth);
  $("days").addEventListener("keydown", e => { if (whole && e.key === "Escape") { toggleMonth(); $("month").focus(); } });
  $("older").addEventListener("click", () => flip(-1));
  $("newer").addEventListener("click", () => flip(1));
  strip.addEventListener("scroll", () => { const p = Math.round(strip.scrollLeft / strip.clientWidth); if (p !== page) { page = p; showPage(); } }, { passive: true });
  new ResizeObserver(align).observe(strip);
  strip.addEventListener("keydown", e => {
    const k = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key], all = [...strip.querySelectorAll("button")], to = k && all[all.indexOf(e.target) + k];
    if (to) { e.preventDefault(); to.focus(); }
  });
  function go(d) {
    if (run) { run.stop(); finish(); }
    view = d && iso(d) !== todayIso() ? d : null; whole = false;
    if (location.search) history.replaceState(null, "", location.pathname);
    renderDay(); land();
  }
  $("back").addEventListener("click", () => { go(null); focusDay(); });

  // ---- 擂鼓 ----
  let ctx, run, raf, waking = false;
  const disc = Disc({ on: () => !!run || waking, stop: () => { if (run) { run.stop(); finish(); } } });      // 右下角的唱片：背景音乐归它管
  const audio = () => { ctx = ctx || new (window.AudioContext || window.webkitAudioContext)(); return ctx.state === "suspended" ? ctx.resume() : Promise.resolve(); };
  const sticks = [-1, 1].map(side => {
    const g = el("g", { class: "stick" }, [el("path", { d: "M-6 8L-8 142a8 8 0 0 0 16 0L6 8z", class: "wood" }), el("ellipse", { cx: 0, cy: 0, rx: 13, ry: 17, class: "tip" })]);
    $("sticks").append(el("g", { transform: `translate(${200 + side * 74} 282) rotate(${side * -28})` }, [g])); return g;
  });
  let hand = 0;
  function thump(v) {
    if (calm.matches) return;
    const dip = 9 * Math.min(1.2, v), quick = { duration: 190, easing: "ease-out" };
    [$("drumTop"), $("head")].forEach((e, i) => e.animate([{ transform: "translateY(0)" }, { transform: `translateY(${i ? dip * .25 : dip}${i ? "%" : "px"})`, offset: .22 }, { transform: "translateY(0)" }], quick));
    wave.animate([{ r: "196px", strokeWidth: "16px", opacity: .9 * Math.min(1, v) }, { r: `${238 + 44 * Math.min(1.2, v)}px`, strokeWidth: "3px", opacity: 0 }], { duration: 460, easing: "ease-out" });      // 声浪从鼓边荡出去
    ring.animate([{ r: "40px", opacity: .5 * v }, { r: "156px", opacity: 0 }], { duration: 420, easing: "ease-out" });
    if (run) sticks[hand ^= 1].animate([{ transform: "translateY(26px)" }, { transform: "translateY(0)", offset: .3 }, { transform: "translateY(26px)" }], { duration: 200, easing: "ease-out" });
  }
  function finish(whole) {                                              // whole：一整段放完了，不是半路点停的
    cancelAnimationFrame(raf); run = null;
    document.body.classList.remove("playing");
    [...$("lines").children].forEach(p => p.classList.remove("lit"));
    showTitle();
    $("hint").textContent = "再来一遍";
    disc.after(whole);
  }
  const slam = e => { if (!calm.matches) e.animate([{ transform: "scale(1.7)", opacity: 0 }, { transform: "scale(1)", opacity: 1 }], { duration: 160, easing: "cubic-bezier(.2,.9,.3,1)" }); };
  const land = () => { thump(1); slam($("title")); };                 // 打开页面、换一天时，题目砸到鼓面上（没有声音）
  async function play() {
    if (run) { run.stop(); finish(); return; }
    if (waking) return;                                                 // 头一回点要等声音打开，这时连点两下只算一下
    waking = true; disc.drum();
    try { await audio(); } catch (_) { $("hint").textContent = "这个浏览器放不了声音"; disc.after(); return; } finally { waking = false; }
    const wd = viewDay().getDay();
    run = DrumMusic.schedule(ctx, ctx.currentTime + .12, { bpm: [104, 118, 122, 116, 124, 126, 100][wd], key: [-2, 0, 2, -1, 1, 3, -3][wd] });
    document.body.classList.add("playing");
    $("hint").textContent = "再点一下，停";
    const me = run, ps = [...$("lines").children], text = verse.lines; let h = 0, l = 0;
    (function tick() {
      if (run !== me) return;
      const t = ctx.currentTime;
      while (h < me.hits.length && me.hits[h].t <= t) thump(me.hits[h++].v);
      while (l < 4 && me.lines[l] <= t) {
        ps.forEach((p, i) => p.classList.toggle("lit", i <= l));
        face(rows(text[l]).map(bare), 7); slam($("title")); l++;
      }
      if (t >= me.end) finish(true); else raf = requestAnimationFrame(tick);
    })();
  }
  $("drum").addEventListener("click", play);

  // ---- 路线：一天打一仗。赢了就收工，下一仗留给明天；还有劲，点一下接着打 ----
  let more = false;
  const resting = () => !more && state.log.some(x => x.d === todayIso());      // 今天赢过了，歇着
  const doneSet = () => new Set(state.log.map(x => x.i));
  function nextFrom(i) {
    const done = doneSet();
    for (let k = 1; k < TOTAL; k++) { const j = (i + k) % TOTAL; if (!done.has(j)) return j; }
    return (i + 1) % TOTAL;
  }
  function renderBattle() {
    const s = Math.floor(state.pos / PER), st = STAGES[s], done = doneSet();
    $("stageName").textContent = `第${NUM[s]}段：${st.name}`;
    soft("why", st.why); soft("pass", st.pass);
    const rest = resting();
    $("nowLabel").textContent = rest ? "今天赢了，明天打这一仗" : more ? "今天再打一仗" : "今天这一仗";
    $("win").hidden = $("skip").hidden = rest; $("more").hidden = !rest;
    soft("task", st.battles[state.pos % PER]);
    $("acts").hidden = false; $("report").hidden = true;
    $("route").replaceChildren(...STAGES.map((x, i) => {
      const li = make("li"), five = make("p", "five"), won = x.battles.map((_, k) => done.has(i * PER + k)), n = won.filter(Boolean).length;
      five.append(...won.map((w, k) => make("i", (w ? "on" : "") + (i * PER + k === state.pos ? " next" : ""))), make("span", "count", n === PER ? "五仗全赢" : `赢了 ${n} 仗，共 5 仗`));
      li.append(make("h3", "", x.name), five, make("p", "", x.pass));
      if (i === s) { li.className = "current"; li.setAttribute("aria-current", "step"); li.append(make("p", "here", "正在打这一段")); }
      else { const b = make("button", "text", "从这一段打起"); b.type = "button"; b.setAttribute("aria-label", `从“${x.name}”这一段打起`);
        b.onclick = () => { const f = x.battles.findIndex((_, k) => !done.has(i * PER + k)); state.pos = i * PER + Math.max(0, f); save(); $("status").textContent = ""; if (!resting()) recruit(); renderBattle(); document.querySelector(".battle").scrollIntoView({ behavior: calm.matches ? "auto" : "smooth" }); };
        li.append(b); }
      return li;
    }));
    $("logBox").hidden = !state.log.length;
    $("logSummary").textContent = `看战绩，一共赢了 ${state.log.length} 仗`;
    $("log").replaceChildren(...state.log.slice().reverse().map(x => {
      const li = make("li"), t = make("time", "", x.d); t.dateTime = x.d;
      li.append(t, document.createTextNode(x.t)); return li;
    }));
    drawStuds();
  }
  $("win").addEventListener("click", () => { $("acts").hidden = true; $("report").hidden = false; $("status").textContent = ""; $("result").focus(); });
  $("more").addEventListener("click", () => { more = true; $("status").textContent = ""; recruit(); renderBattle(); });
  $("skip").addEventListener("click", () => { state.pos = nextFrom(state.pos); save(); $("status").textContent = "先放一放，换了一仗，来助阵的也换了。"; recruit(); renderBattle(); });
  $("report").addEventListener("submit", e => {
    e.preventDefault();
    const s = Math.floor(state.pos / PER), text = $("result").value.trim() || STAGES[s].battles[state.pos % PER];
    state.log.push({ d: todayIso(), i: state.pos, t: text }); state.pos = nextFrom(state.pos); more = false;
    const ok = save(); $("result").value = ""; renderBattle(); drawStrip();
    const lit = drawStuds(), stud = studs[lit - 1];
    $("hint").textContent = `第 ${state.log.length} 颗铜钉，钉上了`;
    $("status").textContent = ok ? `赢了。第 ${state.log.length} 颗铜钉钉上了。` : "这颗钉上了，但浏览器不让保存，关掉页面就没了。先用下面的“复制全部战绩”留一份。";
    window.scrollTo({ top: 0, behavior: calm.matches ? "auto" : "smooth" });
    setTimeout(() => {
      audio().then(() => DrumMusic.knock(ctx)).catch(() => {}); thump(1.2);
      if (!calm.matches) stud.animate([{ transform: "scale(4)", opacity: 0 }, { transform: "scale(1)", opacity: 1 }], { duration: 260, easing: "cubic-bezier(.5,0,.9,.4)" });
    }, calm.matches ? 0 : 520);
  });
  $("copy").addEventListener("click", async () => {
    const text = state.log.map(x => `${x.d}　${x.t}`).join("\n");
    try { await navigator.clipboard.writeText(text); $("copy").textContent = "复制好了"; }
    catch (_) { $("copy").textContent = "复制不了，请手动选中上面的文字"; }
    setTimeout(() => { $("copy").textContent = "复制全部战绩"; }, 2500);
  });
  // 过了零点再回到页面，换成新的一天
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { if (run) { run.stop(); finish(); } }
    else if (todayIso() !== openedOn) { openedOn = todayIso(); more = false; go(null); renderBattle(); }
  });
  renderDay(); renderBattle();
  document.fonts.ready.then(land);
})();

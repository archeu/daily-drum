(function () {
  const $ = id => document.getElementById(id);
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
  const FIRST = new Date(2026, 11, 21);                               // 第一天，用第 1 份
  const utc = d => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()), dayNo = d => Math.round((utc(d) - utc(FIRST)) / 864e5);
  const todayIso = () => iso(new Date());
  let openedOn = todayIso(), verse;

  // ---- 鼓 ----
  const NS = "http://www.w3.org/2000/svg";
  const el = (n, a) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); return e; };
  const svg = $("drumSvg"), studs = [];
  svg.append(el("circle", { cx: 200, cy: 200, r: 199, class: "rim" }), el("circle", { cx: 200, cy: 200, r: 166, class: "hide" }),
    el("circle", { cx: 200, cy: 200, r: 152, class: "ring" }), el("circle", { cx: 200, cy: 200, r: 146, class: "ring" }));
  for (let i = 0; i < TOTAL; i++) {
    const a = i / TOTAL * Math.PI * 2 - Math.PI / 2;
    const c = el("circle", { cx: 200 + 182.5 * Math.cos(a), cy: 200 + 182.5 * Math.sin(a), r: 8, class: "stud" });
    studs.push(c); svg.append(c);
  }
  function drawStuds() {
    const n = state.log.length, lit = n && n % TOTAL === 0 ? TOTAL : n % TOTAL;
    studs.forEach((s, i) => s.classList.toggle("on", i < lit));
    return lit;
  }

  const find = q => "https://www.youtube.com/results?search_query=" + encodeURIComponent(q);
  function renderDay() {
    const d = viewDay(), n = dayNo(d);
    verse = VERSES[((n % VERSES.length) + VERSES.length) % VERSES.length];
    const far = d.getFullYear() !== new Date().getFullYear();
    $("date").textContent = `${far ? d.getFullYear() + "年" : ""}${d.getMonth() + 1}月${d.getDate()}日${far ? "" : "，星期" + WEEK[d.getDay()]}`;
    $("date").setAttribute("aria-label", `${$("date").textContent}，选一天看往期`);
    $("hint").textContent = view ? "点鼓，听这一天" : "点鼓，开声音";
    $("title").textContent = verse.title;
    $("title").dataset.len = verse.title.length;
    $("drum").setAttribute("aria-label", `擂鼓，播放这一天的鼓点：${verse.title}`);
    $("lines").replaceChildren(...verse.lines.map(t => { const p = document.createElement("p"); p.textContent = t; return p; }));
    $("songName").textContent = verse.song.name; $("songName").lang = /[\u3040-\u30ff]/.test(verse.song.name) ? "ja" : "zh-CN"; $("songWhy").textContent = `${verse.song.by}。${verse.song.why}`;
    $("songLink").href = find(`${verse.song.name} ${verse.song.by}`);
    $("quote").textContent = verse.film.quote; $("quote").lang = verse.film.lang === "zh" ? "zh-CN" : verse.film.lang;
    $("quoteZh").textContent = verse.film.zh; $("quoteZh").hidden = !verse.film.zh;
    $("filmName").textContent = `${verse.film.who ? verse.film.who + "，" : ""}《${verse.film.name}》`; $("filmScene").textContent = verse.film.scene;
    $("filmLink").href = find(verse.film.find);
    $("oldLine").textContent = verse.old.line; $("oldBy").textContent = verse.old.by;
  }

  // 整张歌单和片单
  $("all").replaceChildren(...VERSES.map(v => {
    const li = document.createElement("li");
    [[v.song.name, `${v.song.name} ${v.song.by}`], [`《${v.film.name}》`, v.film.find]].forEach(([t, q]) => {
      const a = document.createElement("a"); a.textContent = t; a.href = find(q); a.target = "_blank"; a.rel = "noopener"; li.append(a); });
    return li;
  }));

  // ---- 擂鼓 ----
  let ctx, run, raf;
  const audio = () => { ctx = ctx || new (window.AudioContext || window.webkitAudioContext)(); return ctx.state === "suspended" ? ctx.resume() : Promise.resolve(); };
  function thump(v) {
    if (calm.matches) return;
    const s = 1 - .045 * Math.min(1.2, v);
    $("drum").animate([{ transform: "scale(1)" }, { transform: `scale(${s})`, offset: .25 }, { transform: "scale(1)" }], { duration: 170, easing: "ease-out" });
  }
  function finish() {
    cancelAnimationFrame(raf); run = null;
    document.body.classList.remove("playing");
    [...$("lines").children].forEach(p => p.classList.remove("lit"));
    $("hint").textContent = "再来一遍";
  }
  async function play() {
    if (run) { run.stop(); finish(); return; }
    try { await audio(); } catch (_) { $("hint").textContent = "这个浏览器放不了声音"; return; }
    const wd = viewDay().getDay();
    run = DrumMusic.schedule(ctx, ctx.currentTime + .12, { bpm: [104, 118, 122, 116, 124, 126, 100][wd], key: [-2, 0, 2, -1, 1, 3, -3][wd] });
    document.body.classList.add("playing");
    $("hint").textContent = "再点一下，停";
    const me = run, ps = [...$("lines").children]; let h = 0, l = 0;
    (function tick() {
      if (run !== me) return;
      const t = ctx.currentTime;
      while (h < me.hits.length && me.hits[h].t <= t) thump(me.hits[h++].v);
      while (l < 4 && me.lines[l] <= t) {
        const p = ps[l++]; p.classList.add("lit");
        if (!calm.matches) p.animate([{ transform: "scale(1.5)", opacity: 0 }, { transform: "scale(1)", opacity: 1 }], { duration: 150, easing: "cubic-bezier(.2,.9,.3,1)" });
      }
      if (t >= me.end) finish(); else raf = requestAnimationFrame(tick);
    })();
  }
  $("drum").addEventListener("click", play);

  // ---- 看往期：点左上角的日期，打开月历。最早到第一天，最晚到今天 ----
  const cal = $("calendar");
  const plus = (d, k) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + k);
  const canPick = d => dayNo(d) >= 0 && dayNo(d) <= dayNo(new Date());
  const monthNo = d => d.getFullYear() * 12 + d.getMonth();
  let month;                                                          // 月历正翻到哪个月，存的是当月 1 号
  function drawMonth(target) {
    const picked = iso(viewDay()), now = todayIso(), wins = {}, y = month.getFullYear(), m = month.getMonth();
    state.log.forEach(x => { wins[x.d] = (wins[x.d] || 0) + 1; });
    $("month").textContent = `${y}年${m + 1}月`;
    $("monthPrev").disabled = monthNo(month) <= monthNo(FIRST); $("monthNext").disabled = monthNo(month) >= monthNo(new Date());
    const days = [];
    for (let d = month; d.getMonth() === m; d = plus(d, 1)) {
      const b = document.createElement("button"), id = iso(d), n = wins[id];
      b.type = "button"; b.className = n ? "day nailed" : "day"; b.textContent = d.getDate(); b.dataset.d = id; b.tabIndex = -1;
      b.disabled = !canPick(d); b.setAttribute("aria-pressed", id === picked); if (id === now) b.setAttribute("aria-current", "date");
      b.setAttribute("aria-label", `${m + 1}月${d.getDate()}日，星期${WEEK[d.getDay()]}${n ? `，赢过 ${n} 仗` : ""}`);
      const day = d; b.onclick = () => { go(day); closeCal(true); };
      days.push(b);
    }
    days[0].style.gridColumnStart = (month.getDay() + 6) % 7 + 1;
    $("days").replaceChildren(...days);
    const live = days.filter(b => !b.disabled), stop = days.find(b => b.dataset.d === (target || picked) && !b.disabled) || live[live.length - 1];
    if (stop) stop.tabIndex = 0;
    $("won").hidden = !days.some(b => b.classList.contains("nailed")); $("back").hidden = picked === now;
    return stop;
  }
  function openCal() {
    const d = viewDay(); month = new Date(d.getFullYear(), d.getMonth(), 1);
    cal.hidden = false; $("date").setAttribute("aria-expanded", "true"); (drawMonth() || $("back")).focus({ preventScroll: true });
  }
  function closeCal(refocus) {
    if (cal.hidden) return;
    cal.hidden = true; $("date").setAttribute("aria-expanded", "false"); if (refocus) $("date").focus({ preventScroll: true });
  }
  function turn(k) { month = new Date(month.getFullYear(), month.getMonth() + k, 1); const stop = drawMonth(); if (document.activeElement.disabled || document.activeElement === document.body) stop.focus(); }
  $("date").addEventListener("click", () => cal.hidden ? openCal() : closeCal());
  $("monthPrev").addEventListener("click", () => turn(-1));
  $("monthNext").addEventListener("click", () => turn(1));
  $("back").addEventListener("click", () => { go(null); closeCal(true); });
  $("when").addEventListener("keydown", e => {
    if (e.key === "Escape") { closeCal(true); return; }
    const from = e.target.dataset.d, k = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
    if (!from || !k) return;
    e.preventDefault();
    const [y, m, d] = from.split("-").map(Number), to = new Date(y, m - 1, d + k);
    if (canPick(to)) { month = new Date(to.getFullYear(), to.getMonth(), 1); drawMonth(iso(to)).focus(); }
  });
  $("when").addEventListener("focusout", e => { if (e.relatedTarget && !$("when").contains(e.relatedTarget)) closeCal(); });
  document.addEventListener("pointerdown", e => { if (!$("when").contains(e.target)) closeCal(); });
  function go(d) {
    if (run) { run.stop(); finish(); }
    view = d && iso(d) !== todayIso() ? d : null;
    if (location.search) history.replaceState(null, "", location.pathname);
    renderDay();
  }

  // ---- 路线 ----
  const doneSet = () => new Set(state.log.map(x => x.i));
  function nextFrom(i) {
    const done = doneSet();
    for (let k = 1; k < TOTAL; k++) { const j = (i + k) % TOTAL; if (!done.has(j)) return j; }
    return (i + 1) % TOTAL;
  }
  function renderBattle() {
    const s = Math.floor(state.pos / PER), st = STAGES[s], done = doneSet();
    $("stageName").textContent = `第${NUM[s]}段：${st.name}`;
    $("why").textContent = st.why; $("pass").textContent = st.pass;
    $("nowLabel").textContent = state.log.some(x => x.d === todayIso()) ? "今天已经赢了一仗，下一仗是" : "今天这一仗";
    $("task").textContent = st.battles[state.pos % PER];
    $("win").hidden = $("skip").hidden = false; $("report").hidden = true;
    $("route").replaceChildren(...STAGES.map((x, i) => {
      const li = document.createElement("li"), h = document.createElement("h3"), p = document.createElement("p"), c = document.createElement("p");
      const n = x.battles.filter((_, k) => done.has(i * PER + k)).length;
      h.textContent = `第${NUM[i]}段：${x.name}`; p.textContent = x.pass; c.className = "count"; c.textContent = n === PER ? "五仗全赢" : `赢了 ${n} 仗，共 5 仗`;
      li.append(h, p, c);
      if (i === s) { li.className = "current"; li.setAttribute("aria-current", "step"); const b = document.createElement("p"); b.className = "here"; b.textContent = "正在打这一段"; li.append(b); }
      else { const b = document.createElement("button"); b.type = "button"; b.className = "plain"; b.textContent = "从这一段开始"; b.setAttribute("aria-label", `从“${x.name}”这一段开始`);
        b.onclick = () => { const f = x.battles.findIndex((_, k) => !done.has(i * PER + k)); state.pos = i * PER + Math.max(0, f); save(); $("status").textContent = ""; renderBattle(); document.querySelector(".battle").scrollIntoView({ behavior: calm.matches ? "auto" : "smooth" }); };
        li.append(b); }
      return li;
    }));
    $("logBox").hidden = !state.log.length;
    $("logSummary").textContent = `看战绩，一共赢了 ${state.log.length} 仗`;
    $("log").replaceChildren(...state.log.slice().reverse().map(x => {
      const li = document.createElement("li"), t = document.createElement("time"); t.textContent = x.d; t.dateTime = x.d;
      li.append(t, document.createTextNode(x.t)); return li;
    }));
    drawStuds();
  }
  $("win").addEventListener("click", () => { $("win").hidden = $("skip").hidden = true; $("report").hidden = false; $("status").textContent = ""; $("result").focus(); });
  $("skip").addEventListener("click", () => { state.pos = nextFrom(state.pos); save(); $("status").textContent = "先放一放，换了一仗。"; renderBattle(); });
  $("report").addEventListener("submit", e => {
    e.preventDefault();
    const s = Math.floor(state.pos / PER), text = $("result").value.trim() || STAGES[s].battles[state.pos % PER];
    state.log.push({ d: todayIso(), i: state.pos, t: text }); state.pos = nextFrom(state.pos);
    const ok = save(); $("result").value = ""; renderBattle();
    const lit = drawStuds(), stud = studs[lit - 1];
    $("hint").textContent = `第 ${state.log.length} 颗铜钉，钉上了`;
    $("status").textContent = ok ? `赢了。第 ${state.log.length} 颗铜钉钉上了。` : "这颗钉上了，但浏览器不让保存，关掉页面就没了。先用下面的“复制全部战绩”留一份。";
    document.querySelector(".hero").scrollIntoView({ behavior: calm.matches ? "auto" : "smooth" });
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
    else if (todayIso() !== openedOn) { openedOn = todayIso(); closeCal(); go(null); renderBattle(); }
  });
  renderDay(); renderBattle();
})();

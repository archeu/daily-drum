// 放声音：背景音乐、电影原声、歌。同一时间只响一样，别的先让一让。片子和歌只放最有劲的一小段，几点几秒写在 clips.js 里。
// 片子和歌点了才连 YouTube，没点之前不连外网。自己的文件存在这台设备的浏览器里，不上传。
// drum 是鼓那边给的两个动作：on() 鼓正在响没有，stop() 让它停。
window.Sound = function (drum) {
  const $ = id => document.getElementById(id);
  const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; if (tag === "button") e.type = "button"; return e; };
  const out = (text, href) => { const a = make("a", "", text); a.href = href; a.target = "_blank"; a.rel = "noopener"; return a; };
  const search = q => "https://www.youtube.com/results?search_query=" + encodeURIComponent(q);
  const sources = (kind, name) => (CLIPS[kind][name] || "").split(" ").filter(Boolean).map(x => { const [, as = "", id, a = 0, b = 0] = x.match(/^(?:(\w):)?([\w-]{11})(?:@(\d+)-(\d+))?$/); return { as, id, a: +a, b: +b }; });

  // ---- 自己的文件：存在 IndexedDB 里，一个名字对一个文件 ----
  let db;
  const store = () => db = db || new Promise((ok, no) => {
    const r = indexedDB.open("daily-drum", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("files"); r.onsuccess = () => ok(r.result); r.onerror = () => { db = null; no(r.error); };
  });
  const files = async (mode, act) => { const d = await store(); return new Promise((ok, no) => { const t = d.transaction("files", mode), r = act(t.objectStore("files")); t.oncomplete = () => ok(r.result); t.onerror = t.onabort = () => no(t.error); }); };
  const look = key => files("readonly", s => s.get(key)).catch(() => undefined), drop = key => files("readwrite", s => s.delete(key)).catch(() => {});
  const keep = (key, value) => files("readwrite", s => s.put(value, key)).then(() => { if (navigator.storage && navigator.storage.persist) navigator.storage.persist(); });
  const pack = (f, of) => ({ name: f.name, type: f.type, blob: f, of }), FULL = "这个浏览器存不下，这次能放，关掉页面就没了。";
  function choose(many, then) {
    const i = $("file"); i.multiple = many; i.value = "";
    i.onchange = () => { if (i.files.length) then([...i.files]); }; i.click();
  }

  // ---- 谁在响 ----
  const decks = [], busy = () => drum.on() || decks.some(d => d.on);
  const hush = who => { if (who !== drum && drum.on()) drum.stop(); decks.forEach(d => { if (d !== who) d.close(true); }); rest(); };

  // ---- 背景音乐 ----
  const bgm = new Audio(), tune = { on: false, i: -1, list: BGM }, CHOICE = "daily-drum.music";      // CHOICE：记住上次是放还是停
  bgm.preload = "none";
  let weekday = 0, url = "", ours = false, trouble = "";
  const choice = v => { try { if (v) localStorage.setItem(CHOICE, v); return localStorage.getItem(CHOICE); } catch (_) { return null; } };
  const mine = () => tune.list !== BGM, current = () => tune.list[tune.i < 0 ? (mine() ? 0 : weekday) : tune.i];
  function load(i) {
    const n = tune.list.length; tune.i = (i % n + n) % n;
    const t = current(); if (url) URL.revokeObjectURL(url);
    url = t.blob ? URL.createObjectURL(t.blob) : ""; bgm.src = url || t.file;
    if ("mediaSession" in navigator && window.MediaMetadata) navigator.mediaSession.metadata = new MediaMetadata({ title: t.name, artist: t.by || "", album: "每日一鼓", artwork: [{ src: "icons/icon-512.png", sizes: "512x512", type: "image/png" }] });
  }
  const ready = () => { if (tune.i < 0) load(mine() ? 0 : weekday); };
  const rest = () => { if (!bgm.paused) { ours = true; bgm.pause(); } };
  let swell = 0;
  function roll() {
    ready(); trouble = "";
    if (bgm.paused) {                                                     // 半路接着放的，声音慢慢起来；iPhone 不准网页调音量，就直接响
      const half = bgm.currentTime > 1; clearInterval(swell); bgm.volume = half ? 0 : 1;
      if (half) swell = setInterval(() => { bgm.volume = Math.min(1, bgm.volume + .1); if (bgm.volume === 1) clearInterval(swell); }, 120);
    }
    bgm.play().catch(e => {
      if (e.name === "AbortError") return;                              // 刚要放就被鼓或片子打断了，不算出错
      tune.on = false; trouble = e.name === "NotAllowedError" ? "浏览器没让放，再点一次“放音乐”。" : current().blob ? "这个文件浏览器放不了，换成 MP3 再试。" : "音乐没下载下来，看看网络。"; drawTune();
    });
  }
  const settle = () => { if (tune.on && !busy()) roll(); };             // 别的都停了，背景音乐接着放
  function music(on) {
    tune.on = false; hush(null); tune.on = on; choice(on ? "on" : "off");
    if (on) roll();
    drawTune();
  }
  function drawTune() {
    document.querySelectorAll("[data-music]").forEach(b => { b.textContent = tune.on ? "停音乐" : "放音乐"; b.classList.toggle("on", tune.on); });
    const t = current();
    $("tuneName").replaceChildren(...(mine() ? [`你自己的 ${tune.list.length} 首，${tune.on ? "正在放" : "从这首开始"}：${t.name}`]
      : [out(t.name, t.url), `，${t.by} 作曲。按 `, out("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/deed.zh-hans"), " 授权使用，剪短过。"]));
    $("tuneOwn").textContent = mine() ? "换回原来的" : "换成我自己的";
    $("tuneNote").textContent = trouble;
  }
  bgm.addEventListener("ended", () => { load(tune.i + 1); if (tune.on) roll(); drawTune(); });
  bgm.addEventListener("pause", () => {                                 // 耳机、锁屏、来电把它停了，按钮跟着变
    if (ours) { ours = false; return; }
    if (!bgm.ended && tune.on) { tune.on = false; drawTune(); }
  });
  if ("mediaSession" in navigator) for (const [k, f] of [["play", () => music(true)], ["pause", () => bgm.pause()], ["nexttrack", () => $("tuneNext").click()]]) try { navigator.mediaSession.setActionHandler(k, f); } catch (_) {}
  document.querySelectorAll("[data-music]").forEach(b => b.addEventListener("click", () => music(!tune.on)));
  $("tuneNext").addEventListener("click", () => { ready(); load(tune.i + 1); music(true); });
  $("tuneOwn").addEventListener("click", () => {
    if (mine()) { drop("bgm"); tune.list = BGM; load(weekday); trouble = ""; if (tune.on) roll(); drawTune(); return; }
    choose(true, async fs => { const list = fs.map(f => pack(f)); tune.list = list; load(0); music(true); try { await keep("bgm", list); } catch (_) { trouble = FULL; drawTune(); } });
  });
  look("bgm").then(v => { if (v && v.length && tune.i < 0) { tune.list = v; drawTune(); } });

  // ---- YouTube 播放器：第一次点了才去要 ----
  let asked;
  const youtube = () => window.YT && YT.Player ? Promise.resolve() : asked = asked || new Promise((ok, no) => {
    const s = make("script"), fail = () => { asked = null; s.remove(); no(); };
    window.onYouTubeIframeAPIReady = ok; s.onerror = fail; setTimeout(fail, 12000);
    s.src = "https://www.youtube.com/iframe_api"; document.head.append(s);
  });

  // ---- 只放一小段 ----
  const LONG = 45, FADE = 1.5, STARTS = "daily-drum.starts";              // 自己的歌放多少秒；到点以后用几秒把声音收小；STARTS：你改过的起点，{来源编号: 从第几秒放}
  const mark = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const starts = () => { try { return JSON.parse(localStorage.getItem(STARTS)) || {}; } catch (_) { return {}; } };
  const moveStart = (id, t) => { const all = starts(); if (t === null) delete all[id]; else all[id] = t; try { localStorage.setItem(STARTS, JSON.stringify(all)); } catch (_) {} };
  const span = x => { const t = starts()[x.id]; return t === undefined ? [x.a, x.b] : [t, x.b && t + x.b - x.a]; };      // 起点挪了，长短不变
  const dimmer = (get, set) => { let full = null; return x => { if (x < 1) { if (full === null) full = get(); set(full * x); } else if (full !== null) { set(full); full = null; } }; };
  // 自己的整首歌，不知道副歌在哪，就挑最响的 45 秒，多半就是。短的从头放
  async function loudest(blob) {
    if (blob.size > 6e7) return 0;
    const d = await new OfflineAudioContext(1, 1, 8000).decodeAudioData(await blob.arrayBuffer()), x = d.getChannelData(0), n = d.sampleRate, sec = [];
    for (let s = 0; s + n <= x.length; s += n) { let e = 0; for (let i = s; i < s + n; i += 2) e += x[i] * x[i]; sec.push(e); }
    if (sec.length < 2 * LONG) return 0;
    let sum = 0, top = 0, at = 0;
    sec.forEach((e, i) => { sum += e - (i < LONG ? 0 : sec[i - LONG]); if (i >= LONG - 1 && sum > top) { top = sum; at = i - LONG + 1; } });
    return at;
  }

  // ---- 一部片、一首歌各有一个放的地方。来源一个一个试，前一个放不了就换下一个 ----
  const DO = { "": "放这一段原声", c: "放片里另一段", t: "放预告片里的一段", m: "放片里的配乐" };
  const GOT = { "": "原声", c: "片里另一段", t: "预告片", m: "片里的配乐" };
  const TAP = "浏览器没让它自己响，点一下画面里的播放键。", WAIT = "正在打开。前面可能有广告，能跳就跳。";
  function deck(kind, next) {
    const me = { on: false }, card = $(kind), box = $(kind + "Box"), film = kind === "film";
    const btn = make("button", "listen"), link = out(film ? "去 YouTube 找这一段" : "去 YouTube 找这首歌", "#"), note = make("p", "note");
    const from = make("button", "text", "以后从这里放"), own = make("button", "text"), undo = make("button", "text", "改回原来的起点");
    // part：正在放的这一段，从 a 到 b；free：你自己拖过进度条，由着往下放
    let name = "", list = [], k = 0, file = null, lost = false, say = "", turn = 0, tube = null, blob = "", part = null, timer = 0;
    note.setAttribute("role", "status"); btn.setAttribute("aria-controls", box.id); $(kind + "Hear").append(btn, link, from, own, undo); $(kind + "Hear").after(note);
    const save = () => keep(`${kind}:${name}`, file);
    function hint() {
      if (say) return say;
      if (!me.on) return file ? `用的是你自己的文件：${file.name}。只存在这台设备上，没有上传。` : "";
      if (!part) return file ? "" : WAIT;
      return part.b && !part.free ? `放到 ${mark(part.b)}${next && next.can() ? "，接着放今天的歌" : " 自己停"}。想往下${film ? "看" : "听"}，拖一下进度条。` : "";
    }
    function draw() {
      btn.hidden = !file && !list.length; btn.classList.toggle("on", me.on); btn.setAttribute("aria-expanded", me.on);
      btn.textContent = me.on ? "收起" : file ? "放我的文件" : film ? DO[(list[k] || { as: "" }).as] : "放最燃的一段";
      link.hidden = me.on || !!file || !(lost || !list.some(x => !x.as));  // 有正好那一段、又放得出来，就不用出去找
      from.hidden = !me.on || !part; own.hidden = me.on; own.textContent = file ? "换回原来的" : "放我自己的文件";
      undo.hidden = me.on || !(file ? file.moved : list[k] && list[k].id in starts());
      note.textContent = hint(); note.hidden = !note.textContent;
    }
    const empty = () => {
      turn++; clearInterval(timer); if (part) part.volume(1); part = null;
      if (tube) { try { tube.destroy(); } catch (_) {} tube = null; } if (blob) { URL.revokeObjectURL(blob); blob = ""; } box.replaceChildren();
    };
    me.close = quiet => {
      if (!me.on) return;
      empty(); me.on = false; box.hidden = true; card.classList.remove("on"); draw(); if (!quiet) settle();
    };
    const lose = text => { me.close(); lost = true; k = 0; say = text; draw(); };
    // 自己放完的：片子后面接歌，歌后面接背景音乐。你已经翻到别处去了，就直接接背景音乐
    const done = () => { const r = box.getBoundingClientRect(), here = r.bottom > 0 && r.top < innerHeight; me.close(true); if (here && next && next.can()) next.start(true); else settle(); };
    // 盯着放到哪了，到点收声、收起。p 是播放器：time 放到第几秒，live 正在放没有，long 全长，volume 调音量
    function watch(p, a, b) {
      let was = p.time(), at = performance.now(), wait = 20; clearInterval(timer); part = { a, b, free: false, time: p.time, volume: p.volume };
      timer = setInterval(() => {
        const now = performance.now(), lag = (now - at) / 1000; at = now; if (!p.live()) return;      // 暂停、缓冲、插播广告的时候不看
        const t = p.time(), hop = t - was, end = p.long && was > p.long() - 2.5; was = t;
        if (wait) { wait = Math.abs(t - part.a) > 2 ? wait - 1 : 0; return; }      // 广告刚完，读到的可能还是广告的时间，等它到了起点再算，最多等三秒
        if (hop < -2 && end) { done(); return; }                          // YouTube 的竖屏短片放完不停，会从头再来，这时候也算放完
        if (Math.abs(hop) > 2 && Math.abs(hop - lag) > 2 && Math.abs(t - part.a) > 2 && !part.free) { part.free = true; p.volume(1); draw(); }
        if (!part.b || part.free || t < part.b) return;
        if (t < part.b + FADE) p.volume(1 - (t - part.b) / FADE); else done();
      }, 150);
      draw();
    }
    // auto：不是你点的，是前一个放完接上来的。浏览器不让响，就算了
    me.start = auto => {
      if (me.on) { me.close(); return; }
      me.on = true; hush(me); lost = false; say = ""; box.hidden = false; card.classList.add("on"); draw(); if (auto) card.scrollIntoView({ block: "nearest", behavior: "smooth" });
      if (file) local(auto); else remote(auto);
    };
    async function local(auto) {
      const now = turn, f = file, v = make(/^video/.test(f.type) ? "video" : "audio"); blob = URL.createObjectURL(f.blob);
      v.controls = v.playsInline = true; box.classList.toggle("sound", v.tagName === "AUDIO"); box.append(v);
      if (!film && f.a === undefined) {                                   // 头一回放这首，先找最响的一段，记下来，下次直接从那儿放
        say = "头一回放，先找最响的一段，等几秒。"; draw(); const t = await loudest(f.blob).catch(() => 0);
        f.a = t; f.b = t && t + LONG; keep(`${kind}:${f.of}`, f).catch(() => {}); if (now !== turn) return; say = ""; draw();
      }
      v.onloadedmetadata = () => {
        if (f.a) v.currentTime = f.a; watch({ time: () => v.currentTime, live: () => !v.paused, volume: dimmer(() => v.volume, x => v.volume = x) }, f.a || 0, f.b || 0);
        if (!f.b && v.duration > 2 * LONG) { say = "从头放起。拖到想要的地方，点“以后从这里放”。"; draw(); }
      };
      v.onplay = () => hush(me); v.onended = done; v.onerror = () => { me.close(); say = "这个文件浏览器放不了，换成 MP3 或 MP4 再试。"; draw(); };
      v.src = blob; v.play().catch(e => { if (auto && e.name === "NotAllowedError") me.close(); });
    }
    async function remote(auto) {
      empty(); const now = turn; box.classList.remove("sound");
      try { await youtube(); } catch (_) { if (now === turn) lose("连不上 YouTube，看看网络，再点一次。"); return; }
      if (now !== turn) return;                                           // 等的时候已经收起来，或者换了一天
      const hole = make("div"), [a, b] = span(list[k]); box.append(hole);
      const p = tube = new YT.Player(hole, { host: "https://www.youtube-nocookie.com", width: "100%", height: "100%", videoId: list[k].id, playerVars: { autoplay: 1, playsinline: 1, rel: 0, hl: "zh-CN", origin: location.origin, start: a }, events: {
        onError: () => {
          if (now !== turn) return;
          if (part) { lose("放到一半断了，再点一次试试。"); return; }
          const was = list[k].as;
          if (++k >= list.length) { lose(`官方的来源在你这儿都放不了，多半是地区限制。${film ? "可以去 YouTube 找这一段，" : "可以去 YouTube 找这首歌，"}或者放你自己的文件。`); return; }
          if (list[k].as !== was) say = `${GOT[was]}在你这儿放不了，换成了${GOT[list[k].as]}。`;
          draw(); remote(auto);
        },
        onAutoplayBlocked: () => { if (now !== turn || part) return; if (auto) me.close(); else { say = TAP; draw(); } },
        onStateChange: e => {
          if (now !== turn) return;
          if (e.data === 1) hush(me);
          if (e.data === 1 && !part) {                                     // 片头广告不算“在放”，正片开始才计时
            if (say === TAP) say = "";
            watch({ time: () => p.getCurrentTime(), live: () => p.getPlayerState() === 1, long: () => p.getDuration(), volume: dimmer(() => p.getVolume(), x => p.setVolume(x)) }, a, b);
          }
          if (e.data === 0) done();
        } } });
    }
    me.can = () => !!file || !!list.length;
    me.show = (n, q) => {
      me.close(true); name = n; list = sources(kind, n); k = 0; file = null; lost = false; say = ""; link.href = search(q); draw();
      look(`${kind}:${n}`).then(f => { if (f && name === n && !me.on) { file = f; draw(); } });
    };
    btn.addEventListener("click", () => me.start(false));
    from.addEventListener("click", () => {
      const t = Math.floor(part.time()), long = part.b ? part.b - part.a : file ? LONG : 0;
      part.a = t; part.b = long && t + long; part.free = false;
      if (file) { Object.assign(file, { a: t, b: part.b, moved: true }); save().catch(() => {}); } else moveStart(list[k].id, t);
      say = `记住了，以后从 ${mark(t)} 放起。`; draw();
    });
    undo.addEventListener("click", () => {
      if (file) { delete file.a; delete file.b; delete file.moved; save().catch(() => {}); } else moveStart(list[k].id, null);
      say = "改回来了。"; draw();
    });
    own.addEventListener("click", () => {
      const n = name;
      if (file) { me.close(); drop(`${kind}:${n}`); file = null; say = ""; draw(); return; }
      choose(false, async ([f]) => {
        const p = pack(f, n); if (name === n) { me.close(true); file = p; me.start(false); }
        try { await keep(`${kind}:${n}`, p); } catch (_) { if (name === n) { say = FULL; draw(); } }
      });
    });
    decks.push(me); return me;
  }
  const song = deck("song"), film = deck("film", song);

  // ---- 整张歌单和片单，还有一次放进很多个文件 ----
  const best = (kind, name, q) => { const x = sources(kind, name).find(s => !s.as); return x ? `https://www.youtube.com/watch?v=${x.id}${x.a ? `&t=${x.a}s` : ""}` : search(q); };
  $("all").replaceChildren(...VERSES.map(v => {
    const li = make("li"); li.append(out(v.song.name, best("song", v.song.name, `${v.song.name} ${v.song.by}`)), out(`《${v.film.name}》`, best("film", v.film.name, v.film.find))); return li; }));
  const plain = s => s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
  const known = VERSES.flatMap(v => [["song", v.song.name], ["film", v.film.name]]).map(([kind, n]) => ({ kind, n, p: plain(n) })).sort((a, b) => b.p.length - a.p.length);      // 名字长的先对，免得“骄傲的少年”对成“少年”
  $("many").addEventListener("click", () => choose(true, async fs => {
    const got = [], miss = []; let full = false;
    for (const f of fs) {
      const hit = known.find(x => plain(f.name).includes(x.p)); if (!hit) { miss.push(f.name); continue; }
      try { await keep(`${hit.kind}:${hit.n}`, pack(f, hit.n)); got.push(hit.n); } catch (_) { full = true; }
    }
    $("manyNote").textContent = [got.length ? `存好了 ${got.length} 个：${got.join("、")}。` : "", miss.length ? `没对上 ${miss.length} 个：${miss.join("、")}。文件名里带上歌名或片名，再选一次。` : "", full ? "剩下的这个浏览器存不下了。" : ""].join("");
    if (last) sound.day(...last);
  }));

  let last = null;
  const sound = {
    // 换一天：片子和歌换成那天的，背景音乐不断
    day(verse, d) { last = [verse, d]; weekday = (d.getDay() + 6) % 7; film.show(verse.film.name, verse.film.find); song.show(verse.song.name, `${verse.song.name} ${verse.song.by}`); settle(); drawTune(); },
    // 鼓要响了：别的先停。趁手指点下来的这一刻先把背景音乐“点”一下，iPhone 才准它二十秒后自己响
    drum() { const was = tune.on; hush(drum); if (!was && choice() !== "off" && tune.i < 0) { ready(); bgm.preload = "auto"; bgm.play().catch(() => {}); rest(); } },
    // 鼓停了：放完一整段的，背景音乐接上；半路点停的，原来在放才接着放
    after(whole) { if (whole && choice() !== "off") tune.on = true; settle(); drawTune(); }
  };
  return sound;
};

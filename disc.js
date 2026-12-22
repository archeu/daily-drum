// 背景音乐：右下角那张唱片。打开页面自己会响，点一下停，再点接着放；停过就记住，下回不再自己响。
// 鼓响的时候它让开，鼓停了再接上。歌单在 data.js 的 BGM 里；你自己选的文件只存在这台设备的浏览器里，不上传。
// drum 是鼓那边给的两个动作：on() 鼓正在响没有，stop() 让它停。
window.Disc = function (drum) {
  const $ = id => document.getElementById(id), CHOICE = "daily-drum.music";        // CHOICE：上回是放着走的，还是停掉的
  const choice = v => { try { if (v) localStorage.setItem(CHOICE, v); return localStorage.getItem(CHOICE); } catch (_) { return null; } };
  // 歌单里写了 id 的，从网易云放；写了 file 的，放那个地址
  const link = t => t.file || `https://music.163.com/song/media/outer/url?id=${t.id}.mp3`, page = t => t.url || (t.id ? `https://music.163.com/song?id=${t.id}` : ""), art = t => t.pic ? `https://p1.music.126.net/${t.pic}.jpg?param=130y130` : "";
  const a = new Audio();
  let list = BGM, at = 0, want = choice() !== "off", playing = false, fresh = true, misses = 0, trouble = "", url = "", swell = 0, fold = 0;
  const mine = () => list !== BGM, now = () => list[at];

  // ---- 自己的文件：存在 IndexedDB 里 ----
  let db;
  const store = () => db = db || new Promise((ok, no) => {
    const r = indexedDB.open("daily-drum", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("files"); r.onsuccess = () => ok(r.result); r.onerror = () => { db = null; no(r.error); };
  });
  const files = async (mode, act) => { const d = await store(); return new Promise((ok, no) => { const t = d.transaction("files", mode), r = act(t.objectStore("files")); t.oncomplete = () => ok(r.result); t.onerror = t.onabort = () => no(t.error); }); };

  // ---- 放和停 ----
  function load(i) {
    at = (i % list.length + list.length) % list.length; fresh = true;
    const t = now(); if (url) URL.revokeObjectURL(url);
    url = t.blob ? URL.createObjectURL(t.blob) : ""; a.src = url || link(t);
    if ("mediaSession" in navigator && window.MediaMetadata) navigator.mediaSession.metadata = new MediaMetadata({ title: t.name, artist: t.by || "", album: "每日一鼓", artwork: [art(t) ? { src: art(t), sizes: "130x130" } : { src: "icons/icon-512.png", sizes: "512x512", type: "image/png" }] });
  }
  function roll() {
    if (!a.src) load(at);
    // 声音一秒里慢慢起来，到 vol 为止：每首录得有响有轻，vol 把它们拉平。iPhone 不准网页调音量，就直接响
    const top = now().vol || 1; let v = document.hidden ? top : 0;
    trouble = ""; clearInterval(swell); a.volume = v;
    swell = setInterval(() => { v = Math.min(top, v + top / 10); a.volume = v; if (v === top) clearInterval(swell); }, 100);
    a.play().catch(() => {});                                            // 浏览器还没让响、刚要放就被鼓打断：等下一次点。放不了的，下面 error 管
  }
  const rest = () => a.pause();
  function turn(on) { want = on; choice(on ? "on" : "off"); misses = 0; if (on) { fresh = true; if (drum.on()) drum.stop(); roll(); } else rest(); draw(); }
  const skip = () => { load(at + 1); turn(true); show(); };
  // 歌名从唱片底下抽出来，过几秒自己收回去
  function show() { $("player").classList.add("open"); clearTimeout(fold); fold = setTimeout(hide, 5000); }
  function hide() { clearTimeout(fold); $("player").classList.remove("open"); }
  function draw() {
    const t = now(), d = $("disc"), name = t.name + (t.by ? `，${t.by}` : ""), i = $("label");
    d.classList.toggle("on", playing); d.setAttribute("aria-label", playing ? `背景音乐，正在放 ${name}，点一下停` : "放背景音乐");
    if (i.dataset.pic !== art(t)) { i.dataset.pic = art(t); i.hidden = true; if (art(t)) i.src = art(t); }
    $("nowName").textContent = t.name; $("nowBy").textContent = t.by || "你自己的文件";
    const a = document.createElement("a"); a.textContent = t.name; a.target = "_blank"; a.rel = "noopener"; if (page(t)) a.href = page(t);
    $("tune").replaceChildren(...(trouble ? [trouble] : [mine() ? `背景音乐用的是你自己的 ${list.length} 首，` : "", playing ? "正在放：" : "背景音乐：", page(t) ? a : t.name, t.by ? `，${t.by}。` : "。"]));
    $("own").textContent = mine() ? "换回原来的歌单" : "换成我自己的";
  }
  $("label").addEventListener("load", e => { e.target.hidden = !e.target.dataset.pic; });      // 封面取到了才盖上去，没取到就还是那个“鼓”字
  a.addEventListener("play", () => { playing = true; draw(); });
  a.addEventListener("playing", () => { if (fresh) show(); fresh = false; });
  a.addEventListener("timeupdate", () => { if (a.currentTime > 1) misses = 0; });       // 真放出声了才算数
  a.addEventListener("pause", () => { playing = false; hide(); draw(); });
  a.addEventListener("ended", () => { load(at + 1); if (want) roll(); draw(); });
  a.addEventListener("error", () => {                                    // 这首放不了就换下一首；转了一圈都不行，才说
    playing = false;
    if (++misses < list.length) { load(at + 1); if (want && !drum.on()) roll(); }
    else { at = (at + 1) % list.length; a.pause(); a.removeAttribute("src"); misses = 0; want = false; trouble = mine() ? "这些文件浏览器放不了，换成 MP3 再试。" : "网易云的歌现在连不上。过会儿点唱片再试，或者换成你自己的文件。"; hide(); }
    draw();
  });
  if ("mediaSession" in navigator) for (const [k, f] of [["play", () => turn(true)], ["pause", () => turn(false)], ["nexttrack", skip]]) try { navigator.mediaSession.setActionHandler(k, f); } catch (_) {}
  $("disc").addEventListener("click", () => turn(!playing));
  document.querySelectorAll(".next").forEach(b => b.addEventListener("click", skip));
  $("own").addEventListener("click", () => {
    const swap = l => { rest(); list = l; load(0); turn(true); };
    if (mine()) { files("readwrite", s => s.delete("bgm")).catch(() => {}); swap(BGM); return; }
    const i = $("file"); i.value = "";
    i.onchange = async () => {
      const l = [...i.files].map(f => ({ name: f.name.replace(/\.\w+$/, ""), blob: f })); if (!l.length) return;
      swap(l);
      try { await files("readwrite", s => s.put(l, "bgm")); if (navigator.storage && navigator.storage.persist) navigator.storage.persist(); }
      catch (_) { trouble = "这个浏览器存不下，这次能放，关掉页面就没了。"; draw(); }
    };
    i.click();
  });

  // ---- 自己响起来：浏览器多半要等你点一下才准出声。点的是鼓，就等鼓放完；点的是唱片，归唱片管；点别处，就在这时候开始 ----
  // iPhone 上点空白处没有 click，只有 touchend，所以两个都听
  const wake = e => { if (want && !playing && !drum.on() && !e.target.closest("a, #drum, #player, .tune")) roll(); };
  document.addEventListener("click", wake); document.addEventListener("touchend", wake, { passive: true });
  // 点“去看这一段”“去听这首歌”，两边会一起响：先停，回来接着放
  let away = false;
  document.addEventListener("click", e => { if (playing && e.target.closest("#filmLink, #songLink")) { away = true; rest(); } });
  document.addEventListener("visibilitychange", () => { if (away && !document.hidden) { away = false; if (want && !drum.on()) roll(); } });
  files("readonly", s => s.get("bgm")).catch(() => {}).then(v => { if (v && v.length && !playing) { list = v; at = 0; } if (want && !drum.on()) roll(); draw(); });
  draw();

  let was = false;                                                       // 鼓响之前，音乐在放没有
  return {
    from(n) { if (!a.src && !mine()) { at = (n % list.length + list.length) % list.length; draw(); } },      // 每天从不同的一首放起
    // 鼓要响了：先停。趁手指点下来的这一刻先把音乐“点”一下，iPhone 才准它二十秒后自己响
    drum() { was = playing; clearInterval(swell); if (want && !playing) { if (!a.src) load(at); a.play().catch(() => {}); } rest(); },
    // 鼓停了：放完一整段的，音乐接上；半路点停的，原来在放才接着放
    after(whole) { if (want && (whole || was)) roll(); }
  };
};

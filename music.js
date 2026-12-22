// 用浏览器现场合成的一段曲子：大鼓、低音、铜管和主旋律，都是自己写的，没有用任何素材。
// 结构：1 小节鼓点开场，8 小节（每 2 小节出一句词），1 小节收尾。
window.DrumMusic = (function () {
  const CHORDS = [0, -4, 3, -2, 0, -4, 3, -2];            // Am F C G，相对 A 的半音数
  const MELODY = [                                          // [音高（相对 A4 的半音），拍数]
    [[0, 1], [3, .5], [5, .5], [7, 2]],
    [[3, 1], [5, .5], [3, .5], [0, 2]],
    [[-2, 1], [3, 1], [5, .5], [7, 1.5]],
    [[5, 3], [null, 1]],
    [[7, 1], [10, .5], [12, .5], [12, 2]],
    [[12, 1], [10, .5], [7, .5], [3, 2]],
    [[7, 1], [10, 1], [12, 1], [15, 1]],
    [[14, 2], [10, 1], [14, 1]]
  ];
  const hz = (base, n) => base * Math.pow(2, n / 12);

  function noise(ctx) {
    const b = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate), d = b.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    return b;
  }

  function schedule(ctx, t0, opt) {
    const beat = 60 / opt.bpm, bar = beat * 4, key = opt.key || 0, nb = noise(ctx);
    const master = ctx.createGain(), comp = ctx.createDynamicsCompressor();
    master.gain.value = .54; comp.threshold.value = -14; comp.ratio.value = 5;
    master.connect(comp); comp.connect(ctx.destination);
    const nodes = [], hits = [];

    function env(g, t, peak, attack, dur) {
      g.gain.setValueAtTime(.0001, t);
      g.gain.exponentialRampToValueAtTime(peak, t + attack);
      g.gain.exponentialRampToValueAtTime(.0001, t + dur);
    }
    function burst(t, type, freq, peak, dur) {
      const s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
      s.buffer = nb; f.type = type; f.frequency.value = freq; env(g, t, peak, .002, dur);
      s.connect(f); f.connect(g); g.connect(master); s.start(t); s.stop(t + dur + .02); nodes.push(s);
    }
    function big(t, v) {                                    // 大鼓
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.frequency.setValueAtTime(150, t); o.frequency.exponentialRampToValueAtTime(46, t + .16);
      env(g, t, v, .003, .55); o.connect(g); g.connect(master); o.start(t); o.stop(t + .6); nodes.push(o);
      burst(t, "lowpass", 700, v * .5, .07); hits.push({ t, v });
    }
    const rim = (t, v) => { burst(t, "bandpass", 1900, v, .11); burst(t, "highpass", 3500, v * .35, .16); };
    const crash = (t, v) => burst(t, "highpass", 5200, v, 1.5);
    function tone(t, dur, f, type, peak, cut, detune) {
      const o = ctx.createOscillator(), l = ctx.createBiquadFilter(), g = ctx.createGain();
      o.type = type; o.frequency.value = f; o.detune.value = detune || 0; l.type = "lowpass"; l.frequency.value = cut;
      g.gain.setValueAtTime(.0001, t); g.gain.linearRampToValueAtTime(peak, t + .025);
      g.gain.setValueAtTime(peak, t + Math.max(.03, dur * .8)); g.gain.linearRampToValueAtTime(.0001, t + dur);
      o.connect(l); l.connect(g); g.connect(master); o.start(t); o.stop(t + dur + .03); nodes.push(o);
    }
    const lead = (t, dur, n) => { const f = hz(440, n + key);
      tone(t, dur, f, "sawtooth", .13, 3000, -6); tone(t, dur, f, "sawtooth", .13, 3000, 7); tone(t, dur, f / 2, "square", .06, 1600); };
    const brass = (t, dur, n, cut, v) => [0, 7, 12].forEach((k, i) => {
      const f = hz(110, n + k + key); tone(t, dur, f, "sawtooth", v, cut, -8 + i * 8); });

    [0, 1, 2, 2.5, 3, 3.25, 3.5, 3.75].forEach((b, i) => big(t0 + b * beat, .55 + i * .05));   // 开场

    const s = t0 + bar;
    for (let k = 0; k < 8; k++) {
      const t = s + k * bar, late = k >= 4;
      [0, 1.5, 2].concat(late ? [3.5] : []).forEach(b => big(t + b * beat, b ? .75 : 1));
      [1, 3].forEach(b => rim(t + b * beat, .5));
      if (k % 2) [3, 3.25, 3.5, 3.75].forEach((b, i) => big(t + b * beat, .45 + i * .12));
      if (late) for (let b = 0; b < 4; b += .5) burst(t + b * beat, "highpass", 7000, .11, .05);
      if (k % 2 === 0) crash(t, .24);
      brass(t, bar * .96, CHORDS[k], 700 + k * 190, .075 + k * .005);
      for (let b = 0; b < 4; b += .5) tone(t + b * beat, beat * .42, hz(55, CHORDS[k] + key), "square", .16, 320);
      let b = 0; MELODY[k].forEach(([n, d]) => { if (n !== null) lead(t + b * beat, d * beat * .96, n); b += d; });
    }
    const e = s + 8 * bar;                                  // 收尾
    big(e, 1.1); crash(e, .4); brass(e, bar * .9, 0, 2400, .11); lead(e, bar * .9, 12);
    [2, 2.5, 3].forEach((b, i) => big(e + b * beat, i === 2 ? 1.2 : .8));

    return { hits, lines: [0, 1, 2, 3].map(i => s + i * 2 * bar), end: e + bar,
      stop() { master.gain.cancelScheduledValues(ctx.currentTime); master.gain.setTargetAtTime(0, ctx.currentTime, .04);
        nodes.forEach(n => { try { n.stop(ctx.currentTime + .25); } catch (_) {} }); } };
  }
  // 一声鼓，钉铜钉时用
  function knock(ctx) {
    const t = ctx.currentTime + .01, o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.setValueAtTime(170, t); o.frequency.exponentialRampToValueAtTime(46, t + .18);
    g.gain.setValueAtTime(.8, t); g.gain.exponentialRampToValueAtTime(.0001, t + .6);
    o.connect(g); g.connect(ctx.destination); o.start(t); o.stop(t + .65);
  }
  return { schedule, knock };
})();

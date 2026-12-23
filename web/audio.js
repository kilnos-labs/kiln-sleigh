// Sound effects from the game data, music from MIDI files played with a small
// WebAudio synthesizer. No samples besides the game's own effects.
'use strict';
const Sound = (() => {
  let ctx, sfxBus, musBus, on = true, noise;
  const buf = new Map(), chan = [];
  let song = null, volume = 1, paused = false;

  function start() {
    // iPhone: play like a video, so that the ring switch does not mute the game
    try { if (navigator.audioSession) navigator.audioSession.type = 'playback'; } catch (e) { /* older */ }
    if (ctx) { if (ctx.state !== 'running') ctx.resume(); return; }
    const C = window.AudioContext || window.webkitAudioContext;
    if (!C) return;
    ctx = new C();
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -14; comp.knee.value = 10; comp.ratio.value = 8; comp.attack.value = 0.003; comp.release.value = 0.18;
    comp.connect(ctx.destination);
    sfxBus = ctx.createGain(); sfxBus.gain.value = on ? 0.8 : 0; sfxBus.connect(comp);
    musBus = ctx.createGain(); musBus.connect(comp); setVol();
    noise = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
    const d = noise.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    if (song) play(song.name, song.loop);
  }
  function setVol() { if (ctx) musBus.gain.value = on && !paused ? 0.55 * volume : 0; }
  function set(v) { on = v; if (ctx) sfxBus.gain.value = on ? 0.8 : 0; setVol(); }

  // Effects: header (format 3, rate, count), 16 pad bytes, unsigned 8-bit samples.
  async function load(name) {
    if (buf.has(name)) return buf.get(name);
    buf.set(name, null);
    let r;
    try { r = await fetch('lump/' + name + '?' + Sound.build); } catch (e) { buf.delete(name); return null; }   // try again next time
    if (!r.ok) return null;
    const b = new Uint8Array(await r.arrayBuffer()), rate = b[2] | b[3] << 8, n = b.length - 8;
    const a = ctx.createBuffer(1, Math.max(1, n), Math.max(8000, rate)), d = a.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = (b[8 + i] - 128) / 128;
    buf.set(name, a);
    return a;
  }
  async function sfx(ch, vol, sep, name) {
    stop(ch);
    if (!ctx || !on) return;
    const a = await load(name);
    if (!a) return;
    const s = ctx.createBufferSource(), g = ctx.createGain(), p = ctx.createStereoPanner ? ctx.createStereoPanner() : null;
    s.buffer = a; s.playbackRate.value = 0.96 + Math.random() * 0.08;
    s.connect(g);
    if (p) { g.connect(p); p.connect(sfxBus); } else g.connect(sfxBus);
    chan[ch] = { s, g, p }; update(ch, vol, sep);
    s.start();
  }
  function update(ch, vol, sep) {
    const c = chan[ch];
    if (!c) return;
    c.g.gain.value = vol / 127 * 1.6;
    if (c.p) c.p.pan.value = Math.max(-1, Math.min(1, (sep - 128) / 110));
  }
  function stop(ch) { const c = chan[ch]; if (c) { try { c.s.stop(); } catch (e) { /* ended */ } chan[ch] = null; } }

  // Standard MIDI file to a list of notes in seconds.
  function parse(b) {
    let p = 0;
    const u32 = () => (b[p++] << 24 | b[p++] << 16 | b[p++] << 8 | b[p++]) >>> 0, u16 = () => b[p++] << 8 | b[p++];
    if (u32() !== 0x4d546864) return null;
    const hl = u32(), hp = p; p += 2;
    const nt = u16(), div = u16(), ev = [];
    p = hp + hl;
    for (let t = 0; t < nt && p < b.length; t++) {
      const id = u32(), len = u32(), end = p + len;
      if (id !== 0x4d54726b) { p = end; continue; }
      let tick = 0, st = 0;
      const vlq = () => { let v = 0, c; do { c = b[p++]; v = v << 7 | c & 127; } while (c & 128); return v; };
      while (p < end) {
        tick += vlq();
        if (b[p] & 128) st = b[p++];
        if (st === 0xff) {
          const m = b[p++], l = vlq();
          if (m === 0x51) ev.push({ tick, o: 0, tempo: b[p] << 16 | b[p + 1] << 8 | b[p + 2] });
          p += l; st = 0;
          if (m === 0x2f) ev.push({ tick, o: 3, end: true });
        } else if (st === 0xf0 || st === 0xf7) { p += vlq(); st = 0; } else {
          const k = st >> 4, c = st & 15, x = b[p++], y = k === 12 || k === 13 ? 0 : b[p++];
          if (k === 9 && y) ev.push({ tick, o: 2, c, n: x, v: y });
          else if (k === 8 || k === 9) ev.push({ tick, o: 1, c, n: x, v: 0 });
          else if (k === 12) ev.push({ tick, o: 0, c, prog: x });
          else if (k === 11 && x === 7) ev.push({ tick, o: 0, c, cv: y });
        }
      }
      p = end;
    }
    ev.sort((a, z) => a.tick - z.tick || a.o - z.o);
    let us = 500000, last = 0, now = 0;
    const live = {}, notes = [], prog = Array(16).fill(0), cv = Array(16).fill(100);
    let length = 0;
    for (const e of ev) {
      now += (e.tick - last) / div * us / 1e6; last = e.tick; length = now;
      if (e.tempo) us = e.tempo;
      else if (e.prog !== undefined) prog[e.c] = e.prog;
      else if (e.cv !== undefined) cv[e.c] = e.cv;
      else if (e.v !== undefined) {
        const k = e.c * 128 + e.n, l = live[k];
        if (l) { l.d = now - l.t; delete live[k]; }
        if (e.v) { const n = { t: now, d: 0.2, n: e.n, v: e.v / 127 * cv[e.c] / 127, p: e.c === 9 ? -1 : prog[e.c] }; notes.push(n); live[k] = n; }
      }
    }
    return { notes, length };
  }

  // Voices. The sound is made for small speakers: they give little below 300 Hz, so
  // low notes live from their overtones. One oscillator a note where that is enough.
  const VOICES = 26;
  const WAVES = {                                                    // strength of the overtones
    lead: [1, .55, .42, .2, .14, .07, .05, .03], reed: [1, .06, .42, .05, .2, .04, .08, .02, .03],
    bass: [.5, .9, .8, .55, .4, .25, .16, .1, .06], string: [1, .5, .34, .22, .14, .1, .06, .04], guitar: [1, .5, .33, .25, .2, .16, .14, .12]
  };
  let active = 0, fx = null;
  // Made once: the waves, one distortion for the guitar, one echo for bells and tune.
  function shared() {
    if (fx && fx.ctx === ctx) return fx;
    fx = { ctx, wave: {}, amp: ctx.createGain(), echo: ctx.createGain() };
    for (const k in WAVES) fx.wave[k] = ctx.createPeriodicWave(new Float32Array(WAVES[k].length + 1), Float32Array.from([0, ...WAVES[k]]));
    const filter = (type, f) => { const b = ctx.createBiquadFilter(); b.type = type; b.frequency.value = f; b.Q.value = 0.6; return b; };
    const w = ctx.createWaveShaper(), hp = filter('highpass', 160), lp = filter('lowpass', 2800), g = ctx.createGain();
    w.curve = curve; g.gain.value = 0.085;
    fx.amp.connect(w); w.connect(hp); hp.connect(lp); lp.connect(g); g.connect(musBus);
    const d = ctx.createDelay(0.5), back = ctx.createGain(), soft = filter('lowpass', 2600);
    d.delayTime.value = 0.23; back.gain.value = 0.3; fx.echo.gain.value = 0.22;
    fx.echo.connect(d); d.connect(soft); soft.connect(musBus); soft.connect(back); back.connect(d);
    const slow = ctx.createOscillator(); fx.sway = ctx.createGain();       // vibrato for the tune, 9 cents
    slow.frequency.value = 5.4; fx.sway.gain.value = 9; slow.connect(fx.sway); slow.start();
    return fx;
  }
  function env(t, d, peak, a, dec, sus, rel) {
    const g = ctx.createGain(), G = g.gain;
    G.setValueAtTime(0, t); G.linearRampToValueAtTime(peak, t + a);
    G.setTargetAtTime(peak * sus, t + a, dec);
    G.setTargetAtTime(0, t + Math.max(a, d), rel);
    return g;
  }
  function osc(type, f, t, end, out, detune, sway) {
    const o = ctx.createOscillator(), w = shared().wave[type];
    if (w) o.setPeriodicWave(w); else o.type = type;
    o.frequency.value = f; if (detune) o.detune.value = detune; if (sway) sway.connect(o.detune);
    o.connect(out); o.start(t); o.stop(end);
    active++; o.onended = () => { active--; if (sway) sway.disconnect(o.detune); };
  }
  function drum(n, t, v) {
    const hit = (freq, q, len, gain, type) => {
      const s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = env(t, 0.002, gain * v, 0.001, len, 0, len);
      s.buffer = noise; f.type = type || 'bandpass'; f.frequency.value = freq; f.Q.value = q;
      s.connect(f); f.connect(g); g.connect(musBus); s.start(t, Math.random() * 0.5); s.stop(t + len * 6);
    };
    const thump = (from, to, sweep, len, gain) => {
      const g = env(t, 0.01, v * gain, 0.002, len, 0, len), o = ctx.createOscillator();
      o.type = 'triangle'; o.frequency.setValueAtTime(from, t); o.frequency.exponentialRampToValueAtTime(to, t + sweep);
      o.connect(g); g.connect(musBus); o.start(t); o.stop(t + len * 6);
    };
    if (n === 35 || n === 36) thump(420, 52, 0.09, 0.07, 0.6);       // starts high: that part a phone can play
    else if (n === 38 || n === 40) { hit(2100, 0.5, 0.055, 0.6); thump(330, 190, 0.05, 0.04, 0.35);
    } else if (n === 83 || n === 80) hit(7200, 5, 0.045, 1.1);       // sleigh bells
    else if (n === 49 || n === 57) hit(5200, 0.4, 0.3, 0.28, 'highpass');
    else hit(8500, 1, n === 46 ? 0.1 : 0.022, 0.16, 'highpass');
  }
  function note(n, t) {
    if (n.p < 0) { drum(n.n, t, n.v); return; }
    const p = n.p, tune = p >= 56 || (p >= 8 && p <= 9);             // the tune always plays, the rest when there is room
    if (active > VOICES && !tune) return;
    const f = 440 * 2 ** ((n.n - 69) / 12), v = n.v * 0.3, d = Math.max(0.04, n.d), s = shared();
    if (p >= 8 && p <= 15) {                                         // celesta, glockenspiel, music box, bells
      const L = p === 14 ? 0.6 : p === 9 ? 0.22 : 0.3, g = env(t, 0.01, v, 0.002, L, 0, L);
      g.connect(musBus); g.connect(s.echo); osc('sine', f, t, t + L * 6.5, g);
      const h = env(t, 0.01, v * (f > 1500 ? 0.1 : 0.28), 0.001, L / 5, 0, L / 5);
      h.connect(musBus); osc('sine', f * (p === 9 ? 2.76 : 4), t, t + L * 1.5, h);
    } else if (p >= 24 && p <= 31) {                                 // guitar: the note and its fifth into one distortion
      const g = env(t, d, 0.55, 0.004, 0.3, 0.75, 0.02);
      g.connect(s.amp); osc('guitar', f, t, t + d + 0.12, g, -4); osc('guitar', f * 1.4983, t, t + d + 0.12, g, 4);
    } else if (p >= 32 && p <= 39) {                                 // bass
      const g = env(t, d, v * 1.05, 0.005, 0.18, 0.6, 0.03); g.connect(musBus); osc('bass', f, t, t + d + 0.18, g);
    } else if (p === 45) {                                           // plucked
      const g = env(t, 0.02, v * 0.9, 0.003, 0.09, 0, 0.08); g.connect(musBus); osc('string', f, t, t + 0.5, g);
    } else if (p >= 40 && p <= 55) {                                 // strings, choir
      const g = env(t, d, v * 0.7, 0.06, 0.4, 0.8, 0.08); g.connect(musBus); osc('string', f, t, t + d + 0.45, g, n.n % 2 ? 5 : -5);
    } else {                                                         // the tune: warm brass, or a clarinet
      const reed = p >= 64 && p <= 79, g = env(t, d, v * 1.15, 0.014, 0.3, 0.7, 0.045);
      g.connect(musBus); g.connect(s.echo);
      osc(reed ? 'reed' : 'lead', f, t, t + d + 0.27, g, 0, s.sway);
    }
  }
  const curve = new Float32Array(513);
  for (let i = 0; i < 513; i++) curve[i] = Math.tanh((i - 256) / 256 * 4);

  let timer = null;
  function pump() {
    if (!song || !song.m) return;
    const s = song, now = ctx.currentTime;
    if (now - s.t0 - (s.m.notes[s.i] ? s.m.notes[s.i].t : 0) > 0.6) s.t0 = now + 0.05 - (s.m.notes[s.i] ? s.m.notes[s.i].t : 0);
    for (;;) {
      const n = s.m.notes[s.i];
      if (!n) {
        if (!s.loop || !s.m.notes.length) return;
        s.i = 0; s.t0 += s.m.length; continue;
      }
      if (s.t0 + n.t > now + 0.25) return;
      if (on && !paused) note(n, Math.max(now, s.t0 + n.t));
      s.i++;
    }
  }
  async function play(name, loop) {
    if (song && song.name === name && song.m) return;                // the same song goes on, also after a reconnect
    song = { name, loop, m: null, i: 0, t0: 0 };
    if (!ctx) return;                                                // start() comes back here
    const s = song;
    for (let n = 0; song === s && !s.m; n++) {
      if (n) await new Promise((ok) => setTimeout(ok, Math.min(8000, 500 * 2 ** n)));
      try {
        const r = await fetch('lump/' + name + '?' + Sound.build);
        if (r.ok) s.m = parse(new Uint8Array(await r.arrayBuffer()));
      } catch (e) { /* connection lost, once more */ }
    }
    if (song !== s) return;
    s.t0 = ctx.currentTime + 0.1;
    if (!timer) timer = setInterval(pump, 60);
  }
  return { start, set, sfx, update, stop, play, build: 0, stopMusic() { song = null; },
    setVolume(v) { volume = v / 127; setVol(); }, pause(p) { paused = p; setVol(); }, get started() { return !!ctx; }, get running() { return !!ctx && ctx.state === 'running'; }, get song() { return song && song.m ? song.name : ''; } };
})();

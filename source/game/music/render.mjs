// Renders songs through the page's own synthesizer (web/audio.js, also its loop) in a
// headless Chromium to WAV files.
//   node music/render.mjs OUTDIR SONG[:seconds[:solo|:fx]]...
// SONG is a file in music/ without .mid. solo: only the tune (channel 0). fx: with a
// burst of the game's effects, from the data file in $WAD (data/sleigh.wad).
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url)), [out, ...jobs] = process.argv.slice(2);
mkdirSync(out, { recursive: true });

function lump(name) {
  const b = readFileSync(process.env.WAD || join(here, '../data/sleigh.wad')), n = b.readInt32LE(4), at = b.readInt32LE(8);
  for (let i = n - 1; i >= 0; i--) {
    const p = at + i * 16;
    if (b.toString('latin1', p + 8, p + 16).replace(/\0.*/, '') === name) return b.subarray(b.readInt32LE(p), b.readInt32LE(p) + b.readInt32LE(p + 4));
  }
  return null;
}

async function render(name, secs, mode) {                            // runs in the page
  const RATE = 44100, ctx = new OfflineAudioContext(2, secs * RATE, RATE), pumps = [], ends = [];
  window.AudioContext = function () { return ctx; };
  window.setInterval = (f) => { pumps.push(f); return 1; };
  const make = ctx.createOscillator.bind(ctx);
  ctx.createOscillator = () => { const o = make(), a = o.start.bind(o), z = o.stop.bind(o); let t0; o.start = (t) => { t0 = t; a(t); }; o.stop = (t) => { ends.push([t0, 1], [t, -1]); z(t); }; return o; };
  Sound.start(); Sound.setVolume(64);                                // the game's middle setting
  await Sound.play(name + (mode === 'solo' ? '.solo' : ''), 1);
  const until = async (f) => { for (let i = 0; i < 400 && !f(); i++) await new Promise((ok) => setTimeout(ok, 5)); };
  await until(() => pumps.length);
  const FX = ['DSPISTOL', 'DSPISTOL', 'DSPOSIT1', 'DSPISTOL', 'DSSHOTGN', 'DSPODTH1', 'DSITEMUP', 'DSPLASMA', 'DSPLASMA', 'DSRLAUNC', 'DSBAREXP', 'DSWPNUP'];
  if (mode === 'fx') for (const f of new Set(FX)) await Sound.sfx(9, 0, 128, f);
  let k = 0;
  const step = async () => {
    for (const f of pumps) f();
    if (mode === 'fx' && k % 5 === 0 && k % 160 > 60) await Sound.sfx(k / 5 % 6, 90, 128 + (k % 3 - 1) * 40, FX[k / 5 % FX.length]);
    if (++k * 0.1 < secs) ctx.suspend(k * 0.1).then(async () => { await new Promise((ok) => setTimeout(ok, 0)); await step(); ctx.resume(); });
  };
  await step();
  const b = await ctx.startRendering(), L = b.getChannelData(0), R = b.getChannelData(1), n = b.length, v = new DataView(new ArrayBuffer(44 + n * 4));
  const s = (p, t) => [...t].forEach((c, i) => v.setUint8(p + i, c.charCodeAt(0)));
  s(0, 'RIFF'); v.setUint32(4, 36 + n * 4, true); s(8, 'WAVEfmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 2, true);
  v.setUint32(24, RATE, true); v.setUint32(28, RATE * 4, true); v.setUint16(32, 4, true); v.setUint16(34, 16, true); s(36, 'data'); v.setUint32(40, n * 4, true);
  let peak = 0;
  for (let i = 0; i < n; i++) for (const [c, d] of [[0, L], [1, R]]) { peak = Math.max(peak, Math.abs(d[i])); v.setInt16(44 + i * 4 + c * 2, Math.max(-1, Math.min(1, d[i])) * 32767, true); }
  await fetch('/save/' + name, { method: 'POST', body: v.buffer });
  let live = 0, most = 0;
  ends.sort((a, z) => a[0] - z[0] || a[1] - z[1]).forEach((e) => { live += e[1]; most = Math.max(most, live); });
  return `${name}: ${secs} s, peak ${(20 * Math.log10(peak)).toFixed(1)} dBFS, oscillators ${ends.length / 2}, at once ${most}`;
}

function solo(b) {                                                   // the first track: tempo and channel 0
  return b.subarray(0, 14 + 8 + b.readUInt32BE(18));
}

let file;
const srv = createServer((q, r) => {
  const u = q.url.split('?')[0];
  if (u.startsWith('/save/')) { const c = []; q.on('data', (d) => c.push(d)); q.on('end', () => { writeFileSync(file, Buffer.concat(c)); r.end('ok'); }); return; }
  let d = null;
  if (u === '/') { r.setHeader('Content-Type', 'text/html'); d = `<script src="audio.js"></script><script>${render}</script>`; } else if (u === '/audio.js') d = readFileSync(join(here, '../web/audio.js'));
  else if (u.startsWith('/lump/')) {
    const n = u.slice(6), m = join(here, n.replace('.solo', '') + '.mid');
    d = existsSync(m) ? readFileSync(m) : lump(n);
    if (n.endsWith('.solo')) d = solo(d);
  }
  if (!d) r.statusCode = 404;
  r.end(d || '');
}).listen(0, '127.0.0.1', async () => {
  for (const j of jobs) {
    const [name, secs = 60, mode = ''] = j.split(':');
    file = join(out, name + (mode && '_' + mode) + '.wav');
    await new Promise((ok) => spawn('node', [join(here, '../tools/browser.mjs'), `http://127.0.0.1:${srv.address().port}/`, '400x300', `eval:render('${name}',${secs},'${mode}')`], { stdio: 'inherit' }).on('exit', ok));
  }
  srv.close();
});

// Does music really come out of the page, in every state of the game?
//   node tests/music_test.mjs [folder with build/sleigh, data and web]
// Starts a server and a real browser over plain http, takes the effects away and
// measures what goes to the loudspeaker. Also checks that it is the right song.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync, mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
const root = resolve(process.argv[2] || join(dirname(fileURLToPath(import.meta.url)), '..'));
const LEVEL = 0.004;                                           // RMS, 0.004 is -48 dB: clearly not silence
const tmp = mkdtempSync(join(tmpdir(), 'music'));
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
let bad = 0, n = 0;
const kids = [];
process.on('exit', () => { for (const k of kids) { try { k.kill(); } catch { /* gone */ } } });    // also after an error

function server(port, cfg, ...args) {
  const home = join(tmp, 'h' + port); mkdirSync(home, { recursive: true });
  if (cfg) writeFileSync(join(home, 'sleigh.cfg'), cfg);
  const p = spawn('nice', ['-n', '5', join(root, 'build/sleigh'), '-iwad', join(root, 'data/sleigh.wad'), '-web', join(root, 'web'), '-home', home, '-screen', join(home, 'screen'),
    '-bind', '127.0.0.1', '-port', port, '-testsignals', ...args], { stdio: 'ignore' });
  p.on('exit', (c, g) => { if (!p.killed) { bad++; console.log(`FAIL the game on port ${port} ended: ${g || c}`); process.exit(1); } });
  p.home = home; kids.push(p);
  return p;
}
const br = spawn('nice', ['-n', '5', 'chromium', '--headless=new', '--no-sandbox', '--disable-gpu', '--mute-audio', '--remote-debugging-port=0', `--user-data-dir=${tmp}/b`, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
kids.push(br);
const addr = await new Promise((ok) => { let s = ''; br.stderr.on('data', (d) => { s += d; const m = /ws:\/\/([^/]+)\//.exec(s); if (m) ok(m[1]); }); });

// Before the page runs: put a meter in front of the loudspeaker, note songs, drop effects.
const PRE = `(() => {
  window.__songs = [];
  const f = window.fetch;
  window.fetch = async (u, o) => {
    if (/lump\\/DS/i.test(u)) return new Response('', { status: 404 });
    const r = await f(u, o), m = /lump\\/(D_\\w+)/.exec(u);
    if (m) { const h = new Uint8Array(await r.clone().arrayBuffer()).slice(0, 4); window.__songs.push(m[1] + (String.fromCharCode(...h) === 'MThd' ? '' : ' GARBAGE')); }
    return r;
  };
  const c = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (d, ...r) {
    if (d instanceof AudioDestinationNode && !(this instanceof AnalyserNode)) {
      const a = d.context.createAnalyser(); a.fftSize = 8192; window.__meter = a; window.__ctx = d.context; c.call(a, d); return c.call(this, a);
    }
    return c.call(this, d, ...r);
  };
  let hidden = false;
  Object.defineProperty(Document.prototype, 'hidden', { get: () => hidden });
  window.__sleep = (h) => { hidden = h; if (h) __ctx.suspend(); document.dispatchEvent(new Event('visibilitychange')); };
})()`;

async function page(port) {
  const t = await (await fetch(`http://${addr}/json/new?about:blank`, { method: 'PUT' })).json();
  const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise((ok) => { ws.onopen = ok; });
  let id = 0; const wait = new Map();
  ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id) { wait.get(m.id)(m.result || {}); wait.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') { console.log('PAGE ERROR', m.params.exceptionDetails.exception?.description); bad++; } };
  const call = (method, params = {}) => new Promise((ok) => { wait.set(++id, ok); ws.send(JSON.stringify({ id, method, params })); });
  const js = async (x, userGesture = false) => (await call('Runtime.evaluate', { expression: x, returnByValue: true, awaitPromise: true, userGesture })).result?.value;
  await call('Page.enable'); await call('Runtime.enable'); await call('Emulation.setFocusEmulationEnabled', { enabled: true });
  await call('Page.addScriptToEvaluateOnNewDocument', { source: PRE });
  await call('Page.navigate', { url: `http://127.0.0.1:${port}/` });
  await sleep(900);
  const p = { call, js, key: async (k, ms = 90) => { await js(`send(107,1,${k})`); await sleep(ms); await js(`send(107,0,${k})`); await sleep(120); },
    enter: async (how) => { await js(`document.querySelector('${how}').click()`, true); await sleep(300); },
    close: () => call('Page.close') };
  return p;
}
const best = async (p, ms) => {
  let v = 0;
  for (const t = Date.now(); Date.now() - t < ms;) { v = Math.max(v, await p.js('(()=>{if(!window.__meter)return 0;const b=new Float32Array(8192);__meter.getFloatTimeDomainData(b);let s=0;for(const x of b)s+=x*x;return Math.sqrt(s/8192)})()') || 0); await sleep(120); }
  return v;
};
async function check(p, name, song, silent = false) {
  n++;
  if (silent) await sleep(700);
  let v = 0, last = '';
  for (let i = 0; i < 4; i++) { v = await best(p, 1500); last = (await p.js('__songs.at(-1)')) || 'none'; if (silent || (v > LEVEL && last === song)) break; }
  const ok = silent ? v < LEVEL / 4 : v > LEVEL && last === song;
  if (!ok) bad++;
  name += ' [' + await p.js('state+" "+(me?"plays":"watches")') + ']';
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${name.padEnd(56)} ${last.padEnd(16)} ${v ? (20 * Math.log10(v)).toFixed(1).padStart(6) + ' dB' : 'silence'}`);
  return v;
}
const ENTER = 13, ESC = 27, DOWN = 0xaf, USE = 0xa2;
const s1 = server('18511');
await sleep(1200);
let a = await page('18511');
await a.enter('#w-pic');
await check(a, 'title', 'D_INTROA');
await a.key(ESC); await check(a, 'menu', 'D_INTROA');
await a.key(ENTER); await a.key(ENTER); await sleep(1500);
const pid = s1.pid;                                            // nice execs the game, same number
await check(a, 'level 1', 'D_E1M1');
await a.key(ESC); await check(a, 'menu in a level', 'D_E1M1'); await a.key(ESC);
await a.js("toggles.pic(); layout()"); await check(a, 'changed to printer mode', 'D_E1M1');
await a.js("toggles.pic(); layout()"); await check(a, 'and back to the picture', 'D_E1M1');
await a.key(0xbc); await a.key(ENTER); await sleep(600);       // F2, save
process.kill(pid, 'SIGUSR2'); await sleep(1200); await check(a, 'after the player melted', 'D_E1M1');
await a.key(USE); await sleep(900); await check(a, 'after starting again', 'D_E1M1');
process.kill(pid, 'SIGUSR1'); await sleep(1500); await check(a, 'between levels', 'D_INTER');
let b = await page('18511'); await b.enter('#w-ctl'); await check(b, 'phone joins between levels, watching', 'D_INTER');
await b.close();
await a.key(USE); await sleep(500); await a.key(USE); await sleep(500); await a.key(USE); await sleep(2500); await check(a, 'level 2', 'D_E1M2');
await a.key(0xbd); await a.key(ENTER); await sleep(1800); await check(a, 'after loading a game of level 1', 'D_E1M1');
b = await page('18511'); await b.enter('#w-ctl'); await sleep(8600);
await b.js("document.querySelector('#btake').click()", true); await sleep(300);
{ n++; const t = await b.js("document.querySelector('#note').textContent"); if (t) { bad++; console.log('FAIL old note after taking over:', t); } }
if (!(await b.js('me'))) { console.log('FAIL second phone could not take over'); bad++; }
await check(b, 'second phone took over', 'D_E1M1'); await check(a, 'first one now watches', 'D_E1M1');
await a.close();
await b.js('__sleep(true)'); await sleep(2500); await b.js('__sleep(false)'); await sleep(400); await check(b, 'phone asleep and back', 'D_E1M1');
await b.js('ws.close()'); await sleep(2600); await check(b, 'connection lost and back', 'D_E1M1');
await b.close(); s1.kill();
const s2 = server('18512', null, '-warp', '1', '8');
await sleep(1200);
a = await page('18512'); await a.enter('#w-ctl'); await sleep(1500);
await check(a, 'level 3', 'D_E1M8');
process.kill(s2.pid, 'SIGUSR1'); await sleep(2500); await check(a, 'ending', 'D_VICTOR');
b = await page('18512'); await b.enter('#w-pic'); await check(b, 'phone joins at the ending', 'D_VICTOR');
await b.close(); await a.close(); s2.kill();
// loudness follows the setting, also for a page that comes later, and is kept
const v = {};
for (const m of [15, 8, 2, 0]) {
  const port = String(18520 + m), s = server(port, `music_volume                  ${m}\nsfx_volume                    8\n`);
  await sleep(1200); a = await page(port); await a.enter('#w-pic');
  v[m] = await check(a, `music volume ${m} of 15 from the settings file`, 'D_INTROA', m === 0);
  if (m === 8) {
    await a.key(ESC); await a.key(DOWN); await a.key(ENTER);                       // options
    for (let i = 0; i < 5; i++) await a.key(DOWN);
    await a.key(ENTER); await a.key(DOWN); for (let i = 0; i < 7; i++) await a.key(0xae);   // sound, music, louder
    b = await page(port); await b.enter('#w-pic'); const w = await check(b, 'turned up in the menu, page comes later', 'D_INTROA');
    n++; if (w < v[8] * 1.25) { bad++; console.log('FAIL turning up is not heard'); }
    await b.close();
  }
  await a.close(); s.kill();
}
n++; if (!(v[15] > v[8] && v[8] > v[2])) { bad++; console.log('FAIL volumes are not in order', v); }
br.kill(); await sleep(300); try { rmSync(tmp, { recursive: true, force: true }); } catch { /* busy */ }
console.log(bad ? `${bad} of ${n} checks FAILED` : `ok, ${n} checks`);
process.exit(bad ? 1 : 0);

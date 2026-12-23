// A real phone page (Chromium with touch, sound on, printer mode) whose player is out
// again and again. The connection must not close once, and the stick must go on when the
// finger holds still.   node tests/out_phone_test.mjs [times]
import { spawn } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const times = +(process.argv[2] || 12), port = '18606', dir = mkdtempSync(join(tmpdir(), 'out')), sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const g = spawn('build/sleigh', ['-iwad', 'data/sleigh.wad', '-home', dir, '-screen', dir + '/screen', '-bind', '127.0.0.1', '-port', port, '-warp', '1', '1', '-testsignals'], { stdio: ['ignore', 'ignore', 'pipe'] });
let log = ''; g.stderr.on('data', (d) => { log += d; });
const br = spawn('chromium', ['--headless=new', '--no-sandbox', '--disable-gpu', '--mute-audio', '--remote-debugging-port=0', `--user-data-dir=${dir}/b`, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
process.on('exit', () => { g.kill(); br.kill(); });
const addr = await new Promise((ok) => { let s = ''; br.stderr.on('data', (d) => { s += d; const m = /ws:\/\/([^/]+)\//.exec(s); if (m) ok(m[1]); }); });
const t = (await (await fetch(`http://${addr}/json`)).json()).find((x) => x.type === 'page'), ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise((ok) => { ws.onopen = ok; });
let id = 0, errs = 0, loads = 0; const wait = new Map();
ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id) { wait.get(m.id)(m.result || {}); wait.delete(m.id); } if (m.method === 'Runtime.exceptionThrown') { errs++; console.log('PAGE ERROR', m.params.exceptionDetails.exception?.description); } if (m.method === 'Page.loadEventFired') loads++; };
const call = (method, params = {}) => new Promise((ok) => { wait.set(++id, ok); ws.send(JSON.stringify({ id, method, params })); });
const js = async (x) => (await call('Runtime.evaluate', { expression: x, returnByValue: true, awaitPromise: true })).result?.value;
const touch = (type, pts) => call('Input.dispatchTouchEvent', { type, touchPoints: pts.map(([x, y], i) => ({ x, y, id: i })) });
const mid = (sel) => js(`(()=>{const r=document.querySelector('${sel}').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()`);
const tap = async (sel) => { await touch('touchStart', [await mid(sel)]); await sleep(90); await touch('touchEnd', []); await sleep(120); };
await call('Page.enable'); await call('Runtime.enable');
await call('Emulation.setDeviceMetricsOverride', { width: 740, height: 360, deviceScaleFactor: 2, mobile: true });
await call('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 }); await call('Emulation.setFocusEmulationEnabled', { enabled: true });
await call('Page.navigate', { url: `http://127.0.0.1:${port}/` }); await sleep(900);
await tap('#w-ctl'); await sleep(1500);
if (await js('state & 1')) { await tap('#n-back'); await sleep(500); }
let ok = true;
for (let i = 0; i < times; i++) {
  await touch('touchStart', [[120, 250]]); await touch('touchMove', [[150, 215]]); await sleep(150);
  await touch('touchStart', [[150, 215], [650, 260]]);                        // walks, turns and throws
  await sleep(200 + i * 60);
  g.kill('SIGUSR2'); await sleep(300 + (i % 4) * 900);
  if (!(await js('state & 16'))) { ok = false; console.log('FAIL not out, state', await js('state')); }
  await touch('touchEnd', []); await sleep(100);
  await tap('#t-use'); await sleep(1300);
  const s = await js('state');
  if (s !== 4) { ok = false; console.log('FAIL not back in the level, state', s); }
}
const closes = await js('closes.length');
console.log(closes || errs || loads !== 1 ? 'FAIL' : 'ok  ', `${times} times out: closed ${closes} times`, await js('closes.join()'), `loads ${loads}, page errors ${errs}`, log.split('\n').filter((l) => /closed/.test(l)).join());
if (closes || errs || loads !== 1) ok = false;
// what a phone does to a page: hidden, frozen, turned, full screen, another app
{
  const other = (await (await fetch(`http://${addr}/json/new?about:blank`, { method: 'PUT' })).json()).id;
  for (const [name, a, b] of [
    ['hidden 1 s', () => js("Object.defineProperty(Document.prototype,'hidden',{get:()=>window.__h,configurable:true});__h=true;document.dispatchEvent(new Event('visibilitychange'))"), () => js("__h=false;document.dispatchEvent(new Event('visibilitychange'))")],
    ['another tab in front', () => call('Target.activateTarget', { targetId: other }), () => call('Target.activateTarget', { targetId: t.id })],
    ['frozen by the browser', () => call('Page.setWebLifecycleState', { state: 'frozen' }), () => call('Page.setWebLifecycleState', { state: 'active' })],
    ['turned to portrait and back', () => call('Emulation.setDeviceMetricsOverride', { width: 360, height: 740, deviceScaleFactor: 2, mobile: true }), () => call('Emulation.setDeviceMetricsOverride', { width: 740, height: 360, deviceScaleFactor: 2, mobile: true })],
    ['full screen left and entered', () => js('document.exitFullscreen().catch(()=>1)'), () => tap('#bset')],
    ['notification shade (blur)', () => js("dispatchEvent(new Event('blur'))"), () => js("dispatchEvent(new Event('focus'))")]]) {
    await a(); await sleep(1500); await b(); await sleep(900);
    const c = await js('closes.length'), p = await js('me'), good = c === 0 && p;
    if (!good) ok = false;
    console.log(good ? 'ok  ' : 'FAIL', name + ':', `closed ${c} times, player ${p}`);
  }
  await js("document.querySelector('#set').hidden = true");
  if (await js('state & 1')) { await tap('#n-back'); await sleep(600); }
}
const v = await js("(()=>{const v=document.querySelector('#awake');return [awakeOk,isSecureContext,!v.paused,v.muted,v.volume,v.readyState].join()})()");
console.log('screen kept awake by (ok, https, playing, muted, volume, ready):', v);
// 20 s with a finger that does not move at all
await touch('touchStart', [[120, 250]]); await touch('touchMove', [[165, 250]]);
const q = []; for (let i = 0; i < 20; i++) { await sleep(1000); q.push(await js('[stickKeys.size, me, free, Math.round(Head.pos[0])].join("/")')); }
const held = q.every((x) => x.startsWith('1/true/false/')) && q.slice(2).every((x) => Math.abs(+x.split('/')[3]) > 15);
await touch('touchEnd', []);
console.log(held ? 'ok  ' : 'FAIL', 'finger held still for 20 s, stick/player/free/head:', q.filter((_, i) => i % 4 === 3).join('  '));
await sleep(9000); const away = await js('free');
console.log(away ? 'ok  ' : 'FAIL', 'let go: free for others after 8 s');
console.log(ok && held && away ? 'ok' : 'FAILED'); process.exit(ok && held && away ? 0 : 1);

// Drives a headless Chromium for the tests and screenshots.
//   node tools/browser.mjs URL WxH[t] step...
// Steps: wait:ms  key:Code[:holdms]  down:Code  up:Code  shot:file.png  eval:js  click:selector
//        mt:x,y;x,y (fingers down at these places, or moved there)  mtend  tap:selector
// "t" after the size means a phone with touch.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const [url, size, ...steps] = process.argv.slice(2);
const [w, h] = size.replace('t', '').split('x').map(Number), touch = size.endsWith('t');
const dir = mkdtempSync(join(tmpdir(), 'cdp'));
const br = spawn('nice', ['-n', '19', 'chromium', '--headless=new', '--no-sandbox', '--disable-gpu', '--mute-audio', '--autoplay-policy=no-user-gesture-required',
  '--remote-debugging-port=0', `--user-data-dir=${dir}`, `--window-size=${w},${h}`, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const addr = await new Promise((ok, no) => { let s = ''; br.stderr.on('data', (d) => { s += d; const m = /ws:\/\/([^/]+)\//.exec(s); if (m) ok(m[1]); }); setTimeout(() => no(new Error('no browser: ' + s)), 20000); });
const list = await (await fetch(`http://${addr}/json`)).json();
const ws = new WebSocket(list.find((t) => t.type === 'page').webSocketDebuggerUrl);
await new Promise((ok) => { ws.onopen = ok; });
let id = 0; const wait = new Map();
ws.onmessage = (e) => {
  const m = JSON.parse(e.data);
  if (m.id) { wait.get(m.id)(m.result || m.error); wait.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') console.log('PAGE ERROR', m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  if (m.method === 'Page.javascriptDialogOpening') call('Page.handleJavaScriptDialog', { accept: true });
};
const call = (method, params = {}) => new Promise((ok) => { wait.set(++id, ok); ws.send(JSON.stringify({ id, method, params })); });
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const vk = { Enter: 13, Escape: 27, Space: 32, ArrowUp: 38, ArrowDown: 40, ArrowLeft: 37, ArrowRight: 39, ControlLeft: 17, Tab: 9 };
const key = (t, c) => call('Input.dispatchKeyEvent', { type: t, code: c, key: c, windowsVirtualKeyCode: vk[c] || c.charCodeAt(c.length - 1) });
await call('Page.enable'); await call('Runtime.enable');
await call('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: touch });
if (touch) await call('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
await call('Emulation.setFocusEmulationEnabled', { enabled: true });
await call('Page.navigate', { url });
await sleep(700);
let down = false;
for (const s of steps) {
  const [op, a, b] = [s.split(':')[0], s.slice(s.indexOf(':') + 1), s.split(':')[2]];
  const c = a.split(':')[0];
  if (op === 'wait') await sleep(+a);
  else if (op === 'key') { await key('keyDown', c); await sleep(+b || 80); await key('keyUp', c); await sleep(60); } else if (op === 'down') await key('keyDown', c);
  else if (op === 'up') await key('keyUp', c);
  else if (op === 'mt') { const pts = a.split(';').map((p, i) => ({ x: +p.split(',')[0], y: +p.split(',')[1], id: i })); await call('Input.dispatchTouchEvent', { type: down ? 'touchMove' : 'touchStart', touchPoints: pts }); down = true; await sleep(40); }
  else if (op === 'mtend') { await call('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] }); down = false; await sleep(40); }
  else if (op === 'tap') {
    const r = (await call('Runtime.evaluate', { expression: `(()=>{const r=document.querySelector(${JSON.stringify(a)}).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()`, returnByValue: true })).result.value;
    await call('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: r[0], y: r[1] }] }); await sleep(90); await call('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] }); await sleep(60);
  } else if (op === 'shot') writeFileSync(a, Buffer.from((await call('Page.captureScreenshot', { format: 'png' })).data, 'base64'));
  else if (op === 'eval') console.log(JSON.stringify((await call('Runtime.evaluate', { expression: a, returnByValue: true, awaitPromise: true })).result?.value));
  else if (op === 'click') { await call('Runtime.evaluate', { expression: `document.querySelector(${JSON.stringify(a)}).click()` }); await sleep(100); }
}
br.kill('SIGTERM'); await sleep(300); try { rmSync(dir, { recursive: true, force: true }); } catch { /* busy */ }
process.exit(0);

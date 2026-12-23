// Short taps must count: press and release that arrive together.
import { spawn } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms)), port = '18541', home = mkdtempSync(join(tmpdir(), 'tap'));
const g = spawn('build/sleigh', ['-iwad', 'data/sleigh.wad', '-home', home, '-bind', '127.0.0.1', '-port', port, '-warp', '1', '1'], { stdio: 'ignore' });
await sleep(1000);
const w = new WebSocket(`ws://127.0.0.1:${port}/ws`); await new Promise((ok) => { w.onopen = ok; });
let fired = 0; w.binaryType = 'arraybuffer'; w.onmessage = (e) => { const b = new Uint8Array(e.data); if (b[0] === 69 && b[1] === 0) fired++; };
const toy = async () => (await (await fetch(`http://127.0.0.1:${port}/stats`)).json()).toy, say = (...b) => w.send(new Uint8Array(b));
await sleep(1500);
const seen = [await toy()];
for (let i = 0; i < 4; i++) { say(119); await sleep(1300); seen.push(await toy()); }
for (let i = 0; i < 5; i++) { say(107, 1, 0xa3); say(107, 0, 0xa3); await sleep(900); }
const f = fired; say(109, 0, 0, 1); say(109, 0, 0, 0); await sleep(700);
g.kill();
const ok = seen.join() === '1,0,1,0,1' && f === 5 && fired === 6;
console.log(ok ? 'ok' : 'FAIL', 'toys', seen.join(), 'throws', f, 'mouse', fired - f);
process.exit(ok ? 0 : 1);

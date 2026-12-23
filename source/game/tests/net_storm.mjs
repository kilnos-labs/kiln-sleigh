// Throws rubbish at the server: broken HTTP, broken WebSocket frames, random
// messages, clients that vanish or never read. The game must live on.
//   node tests/net_storm.mjs PORT SECONDS SEED
import net from 'node:net';
const [port, secs, seed] = process.argv.slice(2).map(Number);
let x = seed * 2654435761 >>> 0 || 1; const r = (n) => { x ^= x << 13; x >>>= 0; x ^= x >>> 17; x ^= x << 5; x >>>= 0; return x % n; };
const bytes = (n) => Buffer.from(Array.from({ length: n }, () => r(256)));
const frame = (p, op = 2, mask = true) => { const h = p.length < 126 ? [0x80 | op, (mask ? 128 : 0) | p.length] : [0x80 | op, (mask ? 128 : 0) | 126, p.length >> 8, p.length & 255]; const k = bytes(4); return Buffer.concat([Buffer.from(h), mask ? k : Buffer.alloc(0), Buffer.from(p.map((b, i) => (mask ? b ^ k[i & 3] : b)))]); };
const paths = ['/', '/screen', '/about', '/stats', '/lump/D_E1M1', '/lump/DSPISTOL?77', '/lump/PLAYPAL', '/lump/DS', '/../LICENSE', '/%2e%2e/x', '/app.js', '/' + 'a'.repeat(300), '/ws', '/.x', '/awake.mp4?' + 'q'.repeat(180)];
const end = Date.now() + secs * 1000; let n = 0, live = 0;
async function one() {
  while (Date.now() < end) {
    n++; live++;
    await new Promise((done) => {
      const s = net.connect(port, '127.0.0.1'); let t;
      const stop = () => { clearInterval(t); s.destroy(); live--; done(); };
      s.on('error', stop); s.on('close', stop); setTimeout(stop, 200 + r(6000));
      s.on('connect', () => {
        if (r(3) === 0) { s.write(r(2) ? bytes(1 + r(6000)) : `GET ${paths[r(paths.length)]} HTTP/1.1\r\nHost: x\r\n${r(2) ? '\r\n' : ''}`); return; }
        const ws = r(5) ? '/ws' : '/ws-screen';
        s.write(`GET ${ws} HTTP/1.1\r\nHost: x\r\n${r(9) ? 'Sec-WebSocket-Key: ' + bytes(r(5) ? 16 : r(90)).toString('base64') : 'X: y'}\r\n\r\n`);
        if (r(6) === 0) s.pause(); else s.resume();
        const kinds = 'krbmavpowtd';
        t = setInterval(() => {
          const k = r(12), p = k < 9 ? Buffer.concat([Buffer.from(kinds[r(kinds.length)]), bytes(r(5))]) : bytes(r(2) ? r(20) : r(4090));
          if (k < 7 && p[0] === 107 && p.length > 2) { p[1] = r(2); p[2] = [0xad, 0xac, 0xae, 0xa3, 0xa2, 13, 27, 0xaf, 9, 50, 51][r(11)]; }
          s.write(k === 11 ? bytes(r(30)) : k === 10 ? frame(p, r(16), r(4) > 0) : r(5) ? frame(p) : frame(p).subarray(0, r(8)));
          if (r(3)) s.write(frame(Buffer.from('a')));
        }, 5 + r(60));
      });
    });
  }
}
await Promise.all(Array.from({ length: 14 }, one));
const ok = await fetch(`http://127.0.0.1:${port}/stats`).then((q) => q.json()).catch(() => null);
console.log(ok ? `ok, ${n} connections, ${ok.drawn} pictures drawn, ${ok.rss_kb} KB` : 'FAIL the game is gone');
process.exit(ok ? 0 : 1);

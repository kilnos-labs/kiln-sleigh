// A small printer seen from above. Draws the moves of the motion director with
// a quarter of a second delay, about what the real machine adds.
'use strict';
const Head = (() => {
  const c = document.getElementById('head'), g = c.getContext('2d');
  const DELAY = 250, BED = 220, A = 3000;
  const q = [], trail = [];
  let x = 0, y = 0, cur = null, end = 0, light = -1, shown = -1, raf = 0;
  const S = 190 / BED, X = (v) => 110 + v * S, Y = (v) => 118 - v * S;
  function move(nx, ny, v, ms) {
    const now = performance.now(), t = Math.max(now + DELAY, end);
    if (t - now > 900) return;                       // the tab slept
    q.push({ x: nx, y: ny, v, ms, t }); end = t + ms; run();
  }
  // way done after t seconds of a move that starts and ends at rest
  function way(d, v, T, t) {
    const a = Math.min(A, v / Math.max(1e-3, T - d / Math.max(v, 1e-3))), ta = v / a;
    if (t < ta) return a * t * t / 2;
    if (t > T - ta) return d - a * (T - t) ** 2 / 2;
    return v * ta / 2 + v * (t - ta);
  }
  function step(now) {
    for (;;) {
      if (!cur) { if (!q.length || q[0].t > now) break; cur = q.shift(); cur.x0 = x; cur.y0 = y; }
      const d = Math.hypot(cur.x - cur.x0, cur.y - cur.y0), t = (now - cur.t) / 1000, T = cur.ms / 1000;
      if (t >= T || d < 0.05) { x = cur.x; y = cur.y; cur = null; if (t < T) break; continue; }
      const k = Math.max(0, Math.min(1, way(d, cur.v, T, t) / d));
      x = cur.x0 + (cur.x - cur.x0) * k; y = cur.y0 + (cur.y - cur.y0) * k;
      break;
    }
  }
  function draw() {
    const l = shown < 0 ? 0.35 : 0.12 + shown / 115;
    g.clearRect(0, 0, 220, 250);
    g.fillStyle = '#26303f'; g.beginPath(); g.roundRect(4, 4, 212, 226, 10); g.fill();
    g.fillStyle = `rgba(255,244,214,${l * 0.55})`; g.beginPath(); g.roundRect(4, 4, 212, 226, 10); g.fill();
    g.fillStyle = '#1b212b'; g.fillRect(X(-110), Y(110), 190, 190);
    g.fillStyle = `rgba(255,240,205,${l * 0.35})`; g.fillRect(X(-110), Y(110), 190, 190);
    g.strokeStyle = '#ffffff12'; g.lineWidth = 1; g.beginPath();
    for (let i = -100; i <= 100; i += 20) { g.moveTo(X(i), Y(110)); g.lineTo(X(i), Y(-110)); g.moveTo(X(-110), Y(i)); g.lineTo(X(110), Y(i)); }
    g.stroke();
    g.setLineDash([4, 4]); g.strokeStyle = '#f2c14e90'; g.strokeRect(X(-60), Y(60), 120 * S, 120 * S); g.setLineDash([]);
    g.lineWidth = 2; g.lineCap = 'round';
    for (let i = 1; i < trail.length; i++) {
      g.strokeStyle = `rgba(120,200,255,${i / trail.length * 0.8})`;
      g.beginPath(); g.moveTo(X(trail[i - 1][0]), Y(trail[i - 1][1])); g.lineTo(X(trail[i][0]), Y(trail[i][1])); g.stroke();
    }
    g.fillStyle = '#5b6b82'; g.fillRect(6, Y(y) - 3, 208, 6);
    g.fillStyle = '#d9e2f0'; g.beginPath(); g.roundRect(X(x) - 15, Y(y) - 17, 30, 34, 5); g.fill();
    g.fillStyle = '#c8252c'; g.beginPath(); g.moveTo(X(x) - 13, Y(y) - 12); g.quadraticCurveTo(X(x) - 2, Y(y) - 36, X(x) + 16, Y(y) - 22); g.lineTo(X(x) + 13, Y(y) - 12); g.fill();
    g.fillStyle = '#fff'; g.beginPath(); g.roundRect(X(x) - 16, Y(y) - 15, 32, 6, 3); g.fill(); g.beginPath(); g.arc(X(x) + 17, Y(y) - 21, 4, 0, 7); g.fill();
    g.fillStyle = '#ff9d3c'; g.beginPath(); g.arc(X(x), Y(y) + 6, 4, 0, 7); g.fill();
    g.fillStyle = '#a9bedb'; g.font = '12px system-ui'; g.textAlign = 'left';
    g.fillText(`Toolhead  x ${x.toFixed(0)}  y ${y.toFixed(0)}`, 6, 245);
    g.textAlign = 'right'; g.fillText(shown < 0 ? 'light as set' : `light ${Math.round(shown)}%`, 214, 245);
  }
  function loop(now) {
    raf = 0;
    step(now);
    shown = light < 0 ? -1 : shown < 0 ? light : shown + (light - shown) * 0.3;
    if (!trail.length || Math.hypot(trail[trail.length - 1][0] - x, trail[trail.length - 1][1] - y) > 0.3) trail.push([x, y]); else if (trail.length > 1) trail.shift();
    if (trail.length > 60) trail.shift();
    draw();
    if (q.length || cur || trail.length > 1 || (light >= 0 && Math.abs(light - shown) > 0.5)) run();
  }
  function run() { if (!raf && !c.hidden) raf = requestAnimationFrame(loop); }
  return { move, light(v) { light = v === 255 ? -1 : v; setTimeout(run, DELAY); }, show(on) { c.hidden = !on; run(); }, get pos() { return [x, y]; }, get waiting() { return q.length; } };
})();

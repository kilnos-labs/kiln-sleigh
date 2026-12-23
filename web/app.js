// Sleigh the Demons, the page: shows the picture, sends the keys.
'use strict';
const $ = (id) => document.getElementById(id);
const W = 320, H = 200, N = W * H;
const K = { RIGHT: 0xae, LEFT: 0xac, UP: 0xad, DOWN: 0xaf, SL: 0xa0, SR: 0xa1, USE: 0xa2, FIRE: 0xa3, ESC: 27, ENTER: 13, TAB: 9, SHIFT: 0xb6 };
const S = { MENU: 1, YESNO: 2, LEVEL: 4, MAP: 8, DEAD: 16, SUB: 64 };
const view = $('view'), g2 = view.getContext('2d', { alpha: false });
const img = g2.createImageData(W, H), px = new Uint32Array(img.data.buffer), pal = new Uint32Array(256);
const win = new Uint8Array(N * 2);
let ws, state = 0, me = false, someone = false, count = 0, build = 0, screenOk = 0, screenOn = 0;
const stats = window.gameStats = { frames: 0, bytes: 0, decodeMs: 0, state: () => state, role: () => me };

// ---- picture --------------------------------------------------------------
function unpack(b, i, key) {
  if (key) win.fill(0, 0, N); else win.copyWithin(0, N, N * 2);
  let o = N;
  const end = b.length;
  while (i < end) {
    const t = b[i++];
    let n = t >> 4, c;
    if (n === 15) do { c = b[i++]; n += c; } while (c === 255);
    if (o + n > N * 2) return false;
    while (n--) win[o++] = b[i++];
    if (i >= end) break;
    const off = b[i] | b[i + 1] << 8; i += 2;
    n = (t & 15) + 4;
    if (n === 19) do { c = b[i++]; n += c; } while (c === 255);
    if (!off || off > o || o + n > N * 2) return false;
    if (off >= n) { win.copyWithin(o, o - off, o - off + n); o += n; } else while (n--) { win[o] = win[o - off]; o++; }
  }
  return o === N * 2;
}
function paint() {
  for (let i = 0; i < N; i++) px[i] = pal[win[N + i]];
  g2.putImageData(img, 0, 0);
}

// ---- connection -----------------------------------------------------------
const send = (...b) => { if (ws && ws.readyState === 1) ws.send(new Uint8Array(b)); };
const code = (s) => s.charCodeAt(0);
const text = (b, i) => { let s = ''; for (; i < b.length && b[i]; i++) s += String.fromCharCode(b[i]); return s; };

// Says that a new connection comes from this very page, after a short gap. In memory
// only: a reload is a new page.
const pageId = crypto.getRandomValues(new Uint8Array(8));
let gaps = 0;
const closes = window.closes = [];
function connect() {
  ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + location.pathname.replace(/[^/]*$/, '') + 'ws');
  ws.binaryType = 'arraybuffer';
  ws.onopen = () => { send(code('i'), ...pageId); note(''); saidSound = -1; Sound.pause(document.hidden); send(code('p'), opt.pic && $('welcome').hidden ? 1 : 0); told = false; if (document.hidden) send(code('v'), 0); };
  ws.onclose = (e) => { window.lastClose = e.code + ' ' + e.reason + ' ' + e.wasClean; closes.push(window.lastClose); me = false; moves.st = 0; showMoves(); note('Connection lost. Trying again...'); Sound.pause(true); setTimeout(connect, gaps++ ? 1500 : 200); };
  ws.onmessage = (e) => {
    const b = new Uint8Array(e.data);
    switch (String.fromCharCode(b[0])) {
      case 'F': {
        const t = performance.now();
        if (!unpack(b, 4, b[1])) { note('Picture error'); ws.close(); return; }
        paint(); send(code('a'));
        stats.frames++; stats.bytes += b.length; stats.decodeMs += performance.now() - t;
        break;
      }
      case 'T': state = b[1]; onState(); break;
      case 'P':
        for (let i = 0; i < 256; i++) pal[i] = 0xff000000 | b[3 + i * 3] << 16 | b[2 + i * 3] << 8 | b[1 + i * 3];
        if (stats.frames) paint();
        break;
      case 'S': Sound.sfx(b[1], b[2], b[3], text(b, 4)); break;
      case 'U': Sound.update(b[1], b[2], b[3]); break;
      case 'X': Sound.stop(b[1]); break;
      case 'M': Sound.setVolume(b[2]); Sound.play(text(b, 4), b[1]); break;
      case 'V': Sound.setVolume(b[1]); break;
      case 'N': Sound.stopMusic(); break;
      case 'Z': Sound.pause(!!b[1]); break;
      case 'R': {
        const id = b[4] | b[5] << 8 | b[6] << 16 | b[7] << 24;
        if (build && id !== build) { location.reload(); return; }
        build = id; Sound.build = id >>> 0;
        if (!!b[1] !== me) meSince = Date.now();
        gaps = 0;
        me = !!b[1]; someone = !!b[2]; count = b[3]; screenOk = b[8] & 1; screenOn = b[8] >> 1 & 1; if (b[9] !== 255) state = b[9]; free = !!b[10]; allowed = b[11]; if (!screenOk) { $('w-ctl').hidden = true; } onState(); roles();
        break;
      }
      case 'D': { const v = new DataView(b.buffer); Head.move(v.getInt16(1, true) / 10, v.getInt16(3, true) / 10, v.getUint16(5, true), v.getUint16(7, true)); break; }
      case 'W': {
        const was = moves.st;
        Object.assign(moves, { st: b[1], pct: b[2], level: b[3], ctl: b[4], why: text(b, 5) });
        if (moves.st === 3 && moves.level) { lastLevel = moves.level; want(true); }
        layout();
        if ($('welcome').hidden && $('set').hidden && was !== moves.st) { if (moves.st === 3) note('The toolhead moves now'); else if (moves.why && !wanted) note(moves.why); }
        break;
      }
      case 'Y': for (const [k, v] of down) if (v > 0) send(code('k'), 1, k); break;   // the game let go while we were away
      case 'G': Head.light(b[1]); break;
      case 'E':
        if (b[1] === 0) buzz(b[2] === 2 || b[2] === 4 ? 35 : 12);
        else if (b[1] === 1) buzz(Math.min(180, 40 + b[2] * 5));
        else if (b[1] === 2) buzz([60, 30, 90]);
        else if (b[1] === 3) buzz(15);
        else if (b[1] === 9) buzz([200, 80, 300]);
        break;
      default: break;                                  // 'd' toolhead at rest, 'Q' beeper cue
    }
  };
}
function roles() {
  $('btake').hidden = me || !(free || !someone);
  $('btake').textContent = someone ? 'Take over' : 'Play';
  $('who').textContent = me ? (count > 1 ? `${count - 1} watching` : '') : someone ? 'Someone else plays' : 'Nobody plays';
  if (me && !wasMe) note('');                      // took over: the old note is wrong now
  wasMe = me;
  if (!me && document.body.className.indexOf('start') < 0) note(someone ? (free ? 'The player is away. You can take over.' : 'You are watching') : 'Press "Play"');
  if (me && !told) { told = true; if (screenOk) send(code('o'), opt.screen ? 1 : 0); }
  if (!me) told = false;
  $('bexit').hidden = !(me && allowed & 8);
  layout();
}
let noteTimer, wasMe = false, told = false, free = false, allowed = 0;
function note(s) { clearTimeout(noteTimer); $('note').textContent = s; if (s) noteTimer = setTimeout(() => { $('note').textContent = ''; }, 5000); }

// ---- settings -------------------------------------------------------------
const coarse = matchMedia('(pointer: coarse)').matches;
const opt = { screen: true, pic: !coarse, sound: true, buzz: true, touch: coarse, view: true, step: false };
try { Object.assign(opt, JSON.parse(localStorage.getItem('sleigh') || '{}')); } catch (e) { /* private window */ }
const keep = () => { try { localStorage.setItem('sleigh', JSON.stringify(opt)); } catch (e) { /* private window */ } };
const canBuzz = 'vibrate' in navigator;
function buzz(p) { if (opt.buzz && canBuzz && me) navigator.vibrate(p); }
// ---- toolhead moves -------------------------------------------------------
// Off for every new page. The answer to the safety question is never kept: it goes
// to the game once, and the game asks the printer.
const moves = { st: 0, pct: 255, level: 0, ctl: 0, why: '' };          // st: 0 not there, 1 off, 2 homing, 3 on, 4 failed
let meSince = 0, asking = 0, lastLevel = 40, wanted = false;           // wanted: this page had them on and did not switch them off
try { wanted = sessionStorage.getItem('sleigh-moves') === '1'; } catch (e) { /* private window */ }
function want(v) { wanted = v; try { sessionStorage.setItem('sleigh-moves', v ? '1' : '0'); } catch (e) { /* private window */ } }
for (const box of document.querySelectorAll('.moves')) {
  const seg = document.createElement('div'), line = document.createElement('small'), bar = document.createElement('progress'), name = document.createElement('span');
  name.textContent = 'Toolhead moves'; seg.className = 'seg'; bar.max = 100; bar.hidden = true;
  for (const [t, v] of [['Off', 0], ['Gentle', 40], ['Full', 100]]) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = t; b.dataset.level = v;
    b.onclick = () => {
      if (!me) return;
      if (!v) want(false);
      if (!v || moves.st === 3 || (moves.st === 2 && moves.level)) { send(code('d'), v, 0); return; }
      asking = v; $('ask').hidden = false; askTimer();
    };
    seg.append(b);
  }
  box.append(name, seg, line, bar);
}
function askTimer() {
  const left = Math.ceil((5200 - (Date.now() - meSince)) / 1000);
  $('ask-yes').disabled = !me || left > 0;
  $('ask-yes').textContent = left > 0 ? `Confirm: move (${left})` : 'Confirm: move';
  if (left > 0 && !$('ask').hidden) setTimeout(askTimer, 250);
}
$('lost-on').onclick = () => { asking = lastLevel; $('ask').hidden = false; askTimer(); };
$('lost-no').onclick = () => { want(false); layout(); };
$('ask-no').onclick = () => { asking = 0; $('ask').hidden = true; };
$('ask-yes').onclick = () => { if (me && asking) send(code('d'), asking, 1); asking = 0; $('ask').hidden = true; };
function showMoves() {
  const wait = moves.st !== 3 && moves.st !== 2 && moves.level > 0;       // asked, no answer yet
  const now = moves.st === 2 || moves.st === 3 || wait ? moves.level : 0;
  const text = moves.why || (!me ? 'Only the player can switch this.' : wait ? 'Asking the printer...' : ['', '', 'The printer is homing. You can play meanwhile.', 'The toolhead moves. Hands out!', ''][moves.st]);
  for (const box of document.querySelectorAll('.moves')) {
    box.hidden = !moves.ctl || !moves.st;
    for (const b of box.querySelectorAll('button')) { b.setAttribute('aria-pressed', +b.dataset.level === now); b.disabled = !me; }
    const line = box.querySelector('small'), bar = box.querySelector('progress');
    line.textContent = text; line.className = moves.why ? 'bad' : '';
    bar.hidden = moves.st !== 2 && !wait; if (moves.pct <= 100 && moves.st === 2) bar.value = moves.pct; else bar.removeAttribute('value');
  }
  if (!me) { $('ask').hidden = true; asking = 0; }
}

// The printer's beeper is quiet as long as this page makes the music.
let saidSound = -1;
function tellSound() {
  const on = Sound.running && opt.sound && !document.hidden ? 1 : 0;
  if (on !== saidSound && ws && ws.readyState === 1) { saidSound = on; send(code('s'), on); }
}
setInterval(tellSound, 500);
function layout() {
  tellSound(); showMoves();
  const b = document.body, menu = state & S.MENU || !(state & S.LEVEL);
  b.classList.toggle('touch', opt.touch); b.classList.toggle('pic', opt.pic); b.classList.toggle('ctl', !opt.pic); b.classList.toggle('menu', !!menu);
  $('pad').hidden = !opt.touch || menu; $('nav').hidden = !opt.touch || !menu;
  const lost = me && moves.ctl && wanted && (moves.st === 1 || moves.st === 4) && $('welcome').hidden;
  $('lost').hidden = !lost; if (lost) $('losttext').textContent = moves.why || 'The connection to the printer was gone for a while.';
  $('hint').textContent = !screenOn ? 'The printer screen is off' : menu ? 'The menu is on the printer screen' : 'Look at the printer screen';
  Head.show(opt.view && (!moves.ctl || moves.st === 3));
  const t = { screen: screenOk ? (screenOn ? 'On' : 'Off') : 'Not there', pic: opt.pic ? 'On' : 'Off', sound: opt.sound ? 'On' : 'Off', buzz: canBuzz ? (opt.buzz ? 'On' : 'Off') : 'Not possible',
    touch: opt.touch ? 'On' : 'Off', view: opt.view ? 'On' : 'Off', step: opt.step ? 'Steps' : 'Turns', full: document.fullscreenElement ? 'On' : canFull ? 'Off' : 'Not possible' };
  for (const x of document.querySelectorAll('[data-set]')) x.textContent = t[x.dataset.set];
  const n = [];
  if (!awakeOk && opt.touch) n.push('If the phone goes dark, set a longer screen timeout.');
  if (/iPhone|iPad/.test(navigator.userAgent) && !navigator.audioSession) n.push('No sound? Switch the ring/silent switch of the iPhone to ring.');
  if (!canFull) n.push('For full screen add this page to the home screen.');
  $('setnote').textContent = n.join(' ');
}
const canFull = !!document.documentElement.requestFullscreen;
const toggles = {
  screen() { if (!screenOk || !me) return; opt.screen = !screenOn; send(code('o'), opt.screen ? 1 : 0); if (!opt.screen && !opt.pic) toggles.pic(); },
  pic() { opt.pic = !opt.pic; send(code('p'), opt.pic ? 1 : 0); if (!opt.pic && screenOk && !screenOn && me) { opt.screen = true; send(code('o'), 1); } },
  sound() { opt.sound = !opt.sound; Sound.start(); Sound.set(opt.sound); },
  buzz() { opt.buzz = !opt.buzz; buzz(60); },
  touch() { opt.touch = !opt.touch; releaseAll(); },
  view() { opt.view = !opt.view; },
  step() { opt.step = !opt.step; setStick([]); },
  full() { fullscreen(!document.fullscreenElement); },
};
for (const x of document.querySelectorAll('[data-set]')) x.onclick = () => { toggles[x.dataset.set](); keep(); layout(); };
$('bset').onclick = () => { $('set').hidden = !$('set').hidden; if (!$('set').hidden && state & S.LEVEL && !(state & S.MENU)) tap(K.ESC); layout(); };
$('bclose').onclick = () => { $('set').hidden = true; };
$('bexit').onclick = () => { if (confirm('End the game on the printer?')) send(code('x')); };
$('bmenu').onclick = () => { Sound.start(); tap(K.ESC); };
async function fullscreen(on) {
  try {
    if (!on) { await document.exitFullscreen(); return; }
    await document.documentElement.requestFullscreen({ navigationUI: 'hide' });
    if (opt.touch && screen.orientation && screen.orientation.lock) await screen.orientation.lock('landscape');
  } catch (e) { /* not on this device */ }
}
document.addEventListener('fullscreenchange', () => layout());

// Keep the phone awake. The wake lock needs https, which a printer in the home
// network does not have, so a tiny silent video plays instead.
let awakeOk = false, lock = null;
async function awake() {
  if (navigator.wakeLock) {
    try { lock = await navigator.wakeLock.request('screen'); awakeOk = true; return; } catch (e) { /* use the video */ }
  }
  const v = $('awake');
  try { if (!v.src) v.src = 'awake.mp4'; v.hidden = false; await v.play(); awakeOk = true; } catch (e) { awakeOk = false; }
}

// The first tap also unlocks sound, vibration and full screen.
function begin(pic) {
  opt.pic = pic; if (!pic) opt.screen = true;
  keep(); document.body.classList.remove('start'); $('welcome').hidden = true;
  Sound.set(opt.sound); Sound.start(); buzz(40);
  if (opt.touch) { fullscreen(true); awake(); }
  send(code('p'), pic ? 1 : 0);
  if (!pic && me && screenOk) send(code('o'), 1);
  if (!me && (free || !someone)) send(code('t'));
  view.focus(); layout(); roles();
}
$('w-pic').onclick = () => begin(true);
$('w-ctl').onclick = () => begin(false);

// ---- keys -----------------------------------------------------------------
const map = { ArrowRight: K.RIGHT, ArrowLeft: K.LEFT, ArrowUp: K.UP, ArrowDown: K.DOWN, KeyW: K.UP, KeyS: K.DOWN, KeyA: K.SL, KeyD: K.SR,
  ControlLeft: K.FIRE, ControlRight: K.FIRE, KeyX: K.FIRE, Space: K.USE, KeyE: K.USE, ShiftLeft: K.SHIFT, ShiftRight: K.SHIFT,
  Escape: K.ESC, Enter: K.ENTER, NumpadEnter: K.ENTER, Tab: K.TAB, KeyY: code('y'), KeyN: code('n'), Minus: code('-'), Equal: code('=') };
for (let i = 1; i < 8; i++) map['Digit' + i] = 48 + i;
const down = new Map();                                  // game key -> how many sources hold it
function press(k) { const n = down.get(k) || 0; down.set(k, n + 1); if (!n) send(code('k'), 1, k); }
function release(k) { const n = down.get(k) || 0; if (n < 1) return; down.set(k, n - 1); if (n === 1) send(code('k'), 0, k); }
function tap(k) { press(k); setTimeout(() => release(k), 70); }
function releaseAll() { down.clear(); held.clear(); stickKeys.clear(); padKeys.clear(); if (running) { running = false; $('t-run').setAttribute('aria-pressed', false); } send(code('r')); }
setInterval(() => { if (me && (buttons || [...down.values()].some((v) => v > 0))) send(code('h')); }, 500);   // held still is still playing
const held = new Map();                                  // physical key -> game key at the time it went down
addEventListener('keydown', (e) => {
  if (!$('welcome').hidden) return;
  if (e.target.tagName === 'BUTTON' && (e.code === 'Enter' || e.code === 'Space')) e.target.blur();
  let k = map[e.code];
  if (k === undefined || e.metaKey || e.altKey) return;
  e.preventDefault(); Sound.start();
  if (state & S.MENU && e.code === 'Space') k = K.ENTER;
  if (e.repeat) { if (state & S.MENU && down.get(k)) send(code('k'), 1, k); return; }
  if (held.has(e.code)) return;
  held.set(e.code, k); press(k);
});
addEventListener('keyup', (e) => { const k = held.get(e.code); if (k !== undefined) { held.delete(e.code); release(k); e.preventDefault(); } });
addEventListener('blur', () => { releaseAll(); send(code('b')); });
document.addEventListener('visibilitychange', () => { releaseAll(); send(code('v'), document.hidden ? 0 : 1); Sound.pause(document.hidden); if (!document.hidden && Sound.started) Sound.start(); if (!document.hidden && opt.touch && $('welcome').hidden) awake(); });
// Ctrl+W closes the tab and is also "walk and fire".
addEventListener('beforeunload', (e) => { if (me && state & S.LEVEL && Sound.started) { e.preventDefault(); e.returnValue = ''; } });

// ---- mouse ----------------------------------------------------------------
let buttons = 0;
const mouse = (dx) => send(code('m'), dx & 255, dx >> 8 & 255, buttons);
view.addEventListener('mousedown', (e) => {
  Sound.start(); view.focus(); if (opt.touch) return;
  if (document.pointerLockElement === view) { buttons = 1; mouse(0); } else if (state & S.LEVEL && !(state & S.MENU) && me) {
    const p = view.requestPointerLock && view.requestPointerLock(); if (p && p.catch) p.catch(() => {});
  } else tap(K.ENTER);
  e.preventDefault();
});
addEventListener('mouseup', () => { if (buttons) { buttons = 0; mouse(0); } });
let mx = 0;
addEventListener('mousemove', (e) => { if (document.pointerLockElement === view) mx += e.movementX; });
setInterval(() => { if (mx) { mouse(Math.max(-2000, Math.min(2000, Math.round(mx * 4)))); mx = 0; } }, 28);
document.addEventListener('pointerlockchange', () => { if (document.pointerLockElement !== view && me && state & S.LEVEL && !(state & S.MENU) && document.hasFocus()) tap(K.ESC); });

// ---- touch ----------------------------------------------------------------
let stickState = -1;
function onState() {
  const d = state & S.DEAD;
  $('t-use').textContent = d ? 'Again' : 'Open';
  $('n-ok').textContent = state & S.YESNO ? 'Yes' : 'OK'; $('n-back').textContent = state & S.YESNO ? 'No' : 'Back';
  if (state & S.MENU && document.pointerLockElement) document.exitPointerLock();
  const k = state & (S.MENU | S.LEVEL | S.YESNO | S.DEAD);
  if (k !== stickState) { stickState = k; if (stickKeys.size) setStick([]); }     // only when the keys mean something else now
  layout();
}
// Each button follows its own finger, so moving and throwing work together.
function button(id, dn, up) {
  const b = $(id);
  b.addEventListener('pointerdown', (e) => { e.preventDefault(); try { b.setPointerCapture(e.pointerId); } catch (x) { /* gone */ } b.classList.add('on'); Sound.start(); dn(); });
  const end = () => { if (b.classList.contains('on')) { b.classList.remove('on'); if (up) up(); } };
  b.addEventListener('pointerup', end); b.addEventListener('pointercancel', end); b.addEventListener('lostpointercapture', end);
}
const holds = (id, k) => { let was = 0; button(id, () => { was = typeof k === 'function' ? k() : k; press(was); }, () => release(was)); };
holds('t-fire', () => (state & S.DEAD ? K.USE : K.FIRE));
holds('t-use', K.USE);
button('t-weapon', () => { send(code('w')); buzz(10); });
let running = false;
button('t-run', () => { running = !running; $('t-run').setAttribute('aria-pressed', running); if (!running) release(K.SHIFT); else press(K.SHIFT); });
holds('n-up', K.UP); holds('n-down', K.DOWN); holds('n-left', K.LEFT); holds('n-right', K.RIGHT);
holds('n-ok', () => (state & S.YESNO ? code('y') : K.ENTER));
holds('n-back', () => (state & S.YESNO ? code('n') : state & S.SUB ? 0x7f : K.ESC));    // one step back
const stickKeys = new Set();
function setStick(list) {
  for (const k of [...stickKeys]) if (!list.includes(k)) { stickKeys.delete(k); release(k); }
  for (const k of list) if (!stickKeys.has(k)) { stickKeys.add(k); press(k); }
}
{
  // The stick comes to the thumb: wherever it lands on the left half is the middle.
  const area = $('move'), ring = $('ring'), knob = ring.firstElementChild, R = 62;
  let id = null, cx = 0, cy = 0;
  const move = (e) => {
    let x = (e.clientX - cx) / R, y = (e.clientY - cy) / R;
    const d = Math.hypot(x, y);
    if (d > 1.35) { cx += (x - x / d * 1.35) * R; cy += (y - y / d * 1.35) * R; place(); x = x / d * 1.35; y = y / d * 1.35; }   // it follows a far thumb
    const m = Math.max(1, Math.hypot(x, y));
    knob.style.transform = `translate(${x / m * 52}px,${y / m * 52}px)`;
    const l = [];
    if (y < -0.3) l.push(K.UP); if (y > 0.35) l.push(K.DOWN);
    if (x < -0.32) l.push(opt.step ? K.SL : K.LEFT); if (x > 0.32) l.push(opt.step ? K.SR : K.RIGHT);
    setStick(l);
  };
  const place = () => { const r = area.getBoundingClientRect(); const h = ring.offsetWidth / 2; ring.style.left = `${cx - r.left - h}px`; ring.style.top = `${cy - r.top - h}px`; ring.style.bottom = 'auto'; };
  area.addEventListener('pointerdown', (e) => {
    if (id !== null) return;
    id = e.pointerId; try { area.setPointerCapture(id); } catch (x) { /* gone */ }
    cx = e.clientX; cy = e.clientY; place(); Sound.start(); move(e); e.preventDefault();
  });
  area.addEventListener('pointermove', (e) => { if (e.pointerId === id) move(e); });
  const end = (e) => { if (e.pointerId === id) { id = null; knob.style.transform = ''; ring.removeAttribute('style'); setStick([]); } };
  area.addEventListener('pointerup', end); area.addEventListener('pointercancel', end); area.addEventListener('lostpointercapture', end);
}
// Sliding on the right side turns, also with the finger on "Throw".
{
  const last = new Map();
  $('pad').addEventListener('pointerdown', (e) => { if (!e.target.closest('#move')) last.set(e.pointerId, e.clientX); });
  $('pad').addEventListener('pointermove', (e) => { const x = last.get(e.pointerId); if (x === undefined) return; mx += (e.clientX - x) * 1.6; last.set(e.pointerId, e.clientX); });
  for (const t of ['pointerup', 'pointercancel', 'lostpointercapture']) $('pad').addEventListener(t, (e) => last.delete(e.pointerId));
}
for (const t of ['touchstart', 'touchmove', 'gesturestart', 'dblclick']) document.addEventListener(t, (e) => { if (!e.target.closest || !e.target.closest('#set,#welcome,#ask,#lost,#bar')) e.preventDefault(); }, { passive: false });
document.addEventListener('contextmenu', (e) => e.preventDefault());

// ---- gamepad --------------------------------------------------------------
const padKeys = new Set();
function pad() {
  const p = navigator.getGamepads && [...navigator.getGamepads()].find((x) => x);
  if (p) {
    const l = new Set(), a = p.axes, b = (i) => p.buttons[i] && p.buttons[i].pressed, m = state & S.MENU;
    if (a[1] < -0.4 || b(12)) l.add(K.UP); if (a[1] > 0.4 || b(13)) l.add(K.DOWN);
    if (a[0] < -0.4) l.add(m ? K.LEFT : K.SL); if (a[0] > 0.4) l.add(m ? K.RIGHT : K.SR);
    if (a[2] < -0.3 || b(14)) l.add(K.LEFT); if (a[2] > 0.3 || b(15)) l.add(K.RIGHT);
    if (b(0)) l.add(m ? K.ENTER : K.USE); if (b(7) || b(5) || b(2)) l.add(K.FIRE);
    if (b(4) || b(6)) l.add(K.SHIFT); if (b(9) || (m && b(1))) l.add(K.ESC);
    if (b(3) && !pad.y) send(code('w')); pad.y = b(3);
    for (const k of [...padKeys]) if (!l.has(k)) { padKeys.delete(k); release(k); }
    for (const k of l) if (!padKeys.has(k)) { padKeys.add(k); press(k); }
  }
  requestAnimationFrame(pad);
}
if (navigator.getGamepads) requestAnimationFrame(pad);

$('btake').onclick = () => { Sound.start(); send(code('t')); view.focus(); };
layout(); connect();

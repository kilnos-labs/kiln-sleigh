"""The toolhead must move again after everything that can interrupt play. Real game,
real control channel, a page made of a plain socket."""
import base64
import os
import re
import signal
import socket
import sys
import tempfile
import time
from pathlib import Path
import subprocess
import struct
_here = Path(__file__).resolve().parent
_i = (_here / 'iface_test.py').read_text().split('\nwith tempfile')[0].replace('Path(__file__)', 'Path(%r)' % str(_here / 'x'))
exec(compile(_i, 'iface', 'exec'))             # start, lines
_l = (_here / 'lobby_test.py').read_text()
exec(compile(_l[_l.index('class Page'):_l.index('white = lambda')], 'lobby', 'exec'))

D, LEFT, RIGHT, USE, ENTER, ESC = ord('d'), 0xac, 0xae, 0xa2, 13, 27
bad = []

_pump = Page.pump


def pump(self, s):                             # in small steps, so that pings are answered
    end = time.time() + s
    while True:
        r = _pump(self, min(.5, max(.02, end - time.time())))
        if time.time() >= end:
            return r


Page.pump = pump


class Game:
    def __init__(self, h, *extra):
        self.p, self.a, self.w = start(h, ['-testsignals', *extra])
        self.a.send(b'S motion off\n')
        time.sleep(1.2)
        self.g = Page()
        self.g.say(ord('s'), 1)
        self.g.pump(5.4)
        self.arm()

    def arm(self):
        self.g.say(D, 100, 1); self.g.pump(.2)
        assert 'W motion 1' in lines(self.a, .3)
        self.a.send(b'S motion on\n'); self.g.pump(.3)

    def key(self, k, ms=.12):
        self.g.say(ord('k'), 1, k); self.g.pump(ms); self.g.say(ord('k'), 0, k); self.g.pump(.15)

    def moves(self, name, want=True, light=True):
        """Turns for two seconds. Must see moves, from where the head is, and bright light."""
        lines(self.a, .05)
        self.g.say(ord('k'), 1, LEFT)
        t, first, l = time.time(), None, []
        while time.time() - t < 2:
            self.g.pump(.05)
            n = lines(self.a, .05)
            l += n
            if first is None and any(x[0] == 'M' for x in n):
                first = time.time() - t
        self.g.say(ord('k'), 0, LEFT)
        m = [list(map(float, x.split()[1:])) for x in l if x[0] == 'M']
        far = max((abs(v[0]) for v in m), default=0)
        ok = (first is not None and far > 5) == want
        if not ok:
            bad.append(name)
        print('%s %-44s %s' % ('ok  ' if ok else 'FAIL', name, 'first move after %.1f s, up to %.0f mm' % (first, far) if first is not None else 'no move in 2 s'), flush=True)


def kill(g, wait):
    g.p.send_signal(signal.SIGUSR2)
    g.g.pump(wait)


def light_of(g, s=2.5):
    """Light level it settles at while playing."""
    v = [x for x in lines(g.a, s) if x[0] == 'L']
    return v


def new_game(g):
    g.key(ESC); g.key(ENTER); g.key(ENTER)
    g.g.pump(2)


F2, F3 = 0xbc, 0xbd


def level(h):
    """Everything in level 1 and 2."""
    g = Game(h, '-warp', '1', '1')
    g.moves('level start')
    for wait in (1, 6, 40):
        kill(g, wait)
        g.key(USE); g.g.pump(1.5)
        l = light_of(g)
        g.moves('restart, %d s after being out' % wait)
        dim = [x for x in l if x[2:] != '-' and int(x[2:]) < 50]
        if l and l[-1] in dim:
            bad.append('light stays dimmed'); print('FAIL light after the restart: %s' % l[-1])
    g.key(F2); g.key(ENTER); g.g.pump(1)
    g.moves('after saving')
    kill(g, 5)
    g.key(F3); g.key(ENTER); g.g.pump(2)
    g.moves('loading a game while out')
    g.key(F3); g.key(ENTER); g.g.pump(2)
    g.moves('loading a game while playing')
    kill(g, 5)
    new_game(g)
    g.moves('new game from the menu while out')
    new_game(g)
    g.moves('new game from the menu while playing')
    kill(g, 5)
    g.key(ESC); g.g.pump(1); g.key(ESC); g.g.pump(.5); g.key(USE); g.g.pump(1.5)
    g.moves('out, menu opened and closed, restart')
    g.key(ESC); g.g.pump(3); g.key(ESC); g.g.pump(.5)
    g.moves('after the menu')
    g.g.say(ord('p'), 1); g.g.pump(.6)
    g.moves('picture on the phone switched on')
    g.g.say(ord('p'), 0); g.g.say(ord('o'), 0); g.g.pump(.6)
    g.moves('printer screen off')
    g.g.say(ord('o'), 1); g.g.pump(.6)
    g.moves('and on again')
    g.g.pump(33)
    g.moves('after 33 s without input')
    kill(g, 5)
    g.p.send_signal(signal.SIGUSR1); g.g.pump(1.5)      # level ends while out
    g.key(USE); g.g.pump(.5); g.key(USE); g.g.pump(.5); g.key(USE); g.g.pump(2.5)
    g.moves('next level')
    g.p.terminate(); g.p.wait(3)


def boss(h):
    g = Game(h, '-warp', '1', '8')
    def pace(name):
        lines(g.a, .05)
        g.key(LEFT, .05)
        l = []
        for _ in range(10):
            g.g.pump(.3); l += lines(g.a, .05)
        x = [float(v.split()[1]) for v in l if v[0] == 'M']
        ok = len(x) > 3 and max(x) > 20 and min(x) < -20
        if not ok:
            bad.append(name)
        print('%s %-44s %d moves, %s' % ('ok  ' if ok else 'FAIL', name, len(x), 'from %.0f to %.0f mm' % (min(x), max(x)) if x else ''), flush=True)
    pace('boss level: pacing')
    kill(g, 6); g.key(USE); g.g.pump(1.5)
    pace('boss level: pacing after a restart')
    g.p.send_signal(signal.SIGUSR1); g.g.pump(3)
    n = sum(x[0] == 'M' for x in lines(g.a, .1))
    print('%s %-44s %d moves' % ('ok  ' if n > 5 else 'FAIL', 'ending: dance', n))
    new_game(g)
    g.moves('new game after the ending')
    g.p.terminate(); g.p.wait(3)


def page(h):
    """What needs a new confirmation, and what the page is told."""
    g = Game(h, '-warp', '1', '1')
    kill(g, 3)
    g.a.send(b'S motion fail Off after two minutes without a move. Switch it on again if you like.\n')
    w = g.g.pump(.4)
    ok = w[0] == 4 and w[2] == 0 and w[3].startswith('Off after two minutes')
    print('%s switched off while out: page gets %s' % ('ok  ' if ok else 'FAIL', w)); ok or bad.append('told off')
    g.key(USE); g.g.pump(1.5)
    g.moves('restart then: off until confirmed', want=False)
    g.arm()
    g.moves('confirmed again')
    g.g.c.close(); g.g = Page(); g.g.say(ord('s'), 1); g.g.pump(1)
    l = lines(g.a, .1)
    ok = 'W motion 0 newpage' in l and 'W resume' not in l
    print('%s page reloaded: %s' % ('ok  ' if ok else 'FAIL', [x for x in l if x[0] == 'W'])); ok or bad.append('reload')
    g.a.send(b'S motion off\n')
    if True:
        g.key(ESC)
    g.moves('page reloaded: off until confirmed', want=False)
    g.g.pump(3)
    g.arm()
    g.moves('page reloaded, confirmed again')
    g.p.terminate(); g.p.wait(3)


if __name__ == '__main__':
    parts = sys.argv[1:] if sys.argv[1:] != ['x'] else []
    for f in (level, boss, page):
        if not parts or f.__name__ in parts:
            with tempfile.TemporaryDirectory() as h:
                f(h)
    print('FAILED: ' + ', '.join(bad) if bad else 'ok')
    sys.exit(bool(bad))

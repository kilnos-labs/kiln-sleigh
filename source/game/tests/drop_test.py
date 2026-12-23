"""The player's connection drops with the moves on. 1 s and 9 s: the same page goes on
without a question. 11 s, a reload, another page, a takeover: off."""
import runpy
import sys
from pathlib import Path
sys.argv = ['x']
_a = (Path(__file__).resolve().parent / 'again_test.py').read_text().split("\nif __name__ ==")[0]
exec(compile(_a, 'again', 'exec'))


def connect(ident=None):
    p = Page()
    if ident:
        p.say(ord('i'), *ident); p.pump(.3)
    p.say(ord('s'), 1)
    return p


def case(name, want_back, do, hide=False):
    with tempfile.TemporaryDirectory() as h:
        g = Game(h, '-warp', '1', '1')
        me = bytes(range(1, 9))
        g.g.say(ord('i'), *me); g.g.pump(.3)
        g.moves(name + ': before')
        lines(g.a, .1)
        t = time.time()
        if hide:
            g.g.say(ord('v'), 0)
        else:
            g.g.c.close()
        l = lines(g.a, .6)
        assert 'W hold' in l and not any(x.startswith('W motion') for x in l), l
        i = l.index('W hold')
        h0 = [k for k, x in enumerate(l) if x.startswith('H 0')]
        assert not h0 or h0[0] > i, 'hold comes before H 0'
        assert sum(x[0] == 'M' for x in l[i:]) == 0, 'head stops: %s' % l
        l = do(g, me, t)
        off = [x for x in l if x.startswith('W motion 0')]
        if off:
            g.a.send(b'S motion fail Off: a reason.\n'); g.g.pump(.3)
        ok = ('W resume' in l and not off) if want_back else (off and 'W resume' not in l)
        print('%s %-44s %s' % ('ok  ' if ok else 'FAIL', name, off or [x for x in l if x[0] == 'W']), flush=True)
        ok or bad.append(name)
        if not want_back:
            assert g.g.w[0] == 4 and g.g.w[3] == 'Off: a reason.', g.g.w
        g.moves(name + ': moves', want=want_back)
        g.p.terminate(); g.p.wait(3)


def back_after(s, ident=True):
    def f(g, me, t):
        l = lines(g.a, max(0, s - (time.time() - t)))
        g.g = connect(me if ident else bytes(range(9, 17)))
        g.g.pump(1.8)
        if not ident or s > 10:
            g.key(ESC)                             # our menu is open for a page that is new
        return l + lines(g.a, .3)
    return f


def other(g, me, t):
    """Another page comes first, then the old one."""
    b = connect(bytes(range(20, 28))); b.pump(.5)
    g.g = connect(me); g.g.pump(.5)
    l = lines(g.a, .2)
    b.c.close(); g.g.pump(.3); g.g.say(ord('t')); g.g.pump(.5); g.key(ESC)
    return l





def hidden(s, drop=False):
    def f(g, me, t):
        l = lines(g.a, max(0, s - (time.time() - t)))
        if drop:                                   # hidden first, then the connection goes too
            g.g.c.close(); l += lines(g.a, .5); g.g = connect(me)
        else:
            g.g.say(ord('v'), 1)
        g.g.pump(1.2)
        if s > 10:
            g.key(ESC)
        return l + lines(g.a, .3)
    return f


case('page hidden for 1 s', True, hidden(1), hide=True)
case('page hidden for 9 s', True, hidden(9), hide=True)
case('page hidden for 11 s', False, hidden(11), hide=True)
case('hidden 3 s, then the connection drops', True, hidden(3, True), hide=True)
case('back after 1 s', True, back_after(1))
case('back after 9 s', True, back_after(9))
case('back after 11 s', False, back_after(11))
case('reload (new number) after 1 s', False, back_after(1, False))
case('page without a number after 1 s', False, lambda g, me, t: (setattr(g, 'g', connect()), g.g.pump(1.8), g.key(ESC), lines(g.a, .3))[-1])
case('another page first', False, other)
print('FAILED: ' + ', '.join(bad) if bad else 'ok')
sys.exit(bool(bad))

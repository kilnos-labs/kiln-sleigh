"""Sound effects: Freedoom's, only the ones in use, and a few of our own."""
import re
import struct
import numpy as np

RATE = 11025
USED = (' pstart pstop doropn dorcls stnmov swtchn swtchx plpain dmpain popain '
        'oof telept posit1 posit2 posit3 bgsit1 bgsit2 sgtsit brssit sgtatk claw podth1 podth2 podth3 bgdth1 bgdth2 sgtdth brsdth '
        'posact bgact dmact noway tink bdopn bdcls itmbk').split()


def pack(x):
    x = np.clip(x, -1, 1)
    b = (x * 127 + 128).astype(np.uint8).tobytes()
    b = bytes([b[0]]) * 16 + b + bytes([b[-1]]) * 16
    return struct.pack('<HHI', 3, RATE, len(b)) + b


def t(s):
    return np.arange(int(s * RATE)) / RATE


def ding(f, s, dec):
    x = t(s)
    return sum(a * np.sin(2 * np.pi * f * k * x) * np.exp(-x * dec * q) for k, a, q in ((1, .5, 1), (2.76, .25, 1.6), (5.4, .12, 2.4)))


def puff(s, lo, hi, dec, seed):
    x = t(s)
    n = np.random.default_rng(seed).normal(size=len(x))
    k = np.exp(-x * dec)
    f = np.fft.rfft(n * k)
    q = np.fft.rfftfreq(len(x), 1 / RATE)
    f *= np.exp(-((q - lo) / hi) ** 2)
    y = np.fft.irfft(f, len(x)) * np.minimum(1, x * 300)
    return y / abs(y).max() * .85


def seq(notes, each, tail, dec=9):
    n = int((each * len(notes) + tail) * RATE)
    y = np.zeros(n + RATE)
    for i, f in enumerate(notes):
        d = ding(f, tail + each, dec)
        y[int(i * each * RATE):][:len(d)] += d
    return y[:n] * .8


def slide(f0, f1, s, dec, h=.3):
    x = t(s)
    f = f0 * (f1 / f0) ** (x / s)
    p = 2 * np.pi * np.cumsum(f) / RATE
    return (np.sin(p) + h * np.sin(2 * p)) / (1 + h) * np.exp(-x * dec) * np.minimum(1, x * 400)


def brr(s, f, flutter):
    """Shivering: lips that flutter, and teeth that chatter."""
    x = t(s)
    lip = np.clip(np.sin(2 * np.pi * flutter * x), 0, 1) ** .6
    v = np.tanh(2.2 * np.sin(2 * np.pi * (f * x - 14 * x ** 2))) * .55 + np.random.default_rng(31).normal(size=len(x)) * .10
    teeth = np.zeros(len(x))
    for i, k in enumerate(np.arange(.05, s - .05, .5 / flutter * 2)):
        c = puff(.012, 2600, 900, 300, 40 + i % 5) * .5
        j = int(k * RATE)
        teeth[j:j + len(c)] += c[:len(teeth) - j]
    return (v * (.25 + .75 * lip) + teeth) * np.minimum(1, x * 30) * np.minimum(1, (s - x) * 9)


def mix(*a):
    y = np.zeros(max(int(o * RATE) + len(v) for o, v, _ in a))
    for o, v, g in a:
        y[int(o * RATE):][:len(v)] += v * g
    return np.clip(y / max(1, abs(y).max()), -1, 1) * .9


def own():
    whoosh = puff(.22, 900, 700, 15, 11)
    pop = slide(260, 760, .07, 14)
    buzz = lambda f, s: np.tanh(3 * np.sin(2 * np.pi * f * t(s)) * (1 + .5 * np.sin(2 * np.pi * 13 * t(s)))) * .25
    chime = seq([2093, 2637, 3136], .035, .22, 12)
    return {
        # toys, not guns: fwoomp, pop, jingle
        'DSPISTOL': mix((0, whoosh, .8), (.0, slide(300, 150, .12, 18), .4)),
        'DSSHOTGN': mix((0, slide(170, 70, .22, 10), .9), (0, puff(.3, 500, 700, 11, 12), .5), (.04, chime, .5)),
        'DSSGCOCK': seq([1760, 1319], .06, .12, 20),
        'DSPLASMA': mix((0, puff(.2, 1900, 1200, 14, 13), .7), (0, seq([2794], .05, .16, 18), .35)),
        'DSRLAUNC': mix((0, slide(120, 520, .2, 5), .8), (.1, puff(.3, 700, 600, 9, 14), .6), (.16, chime, .4)),
        'DSRXPLOD': mix((0, slide(150, 48, .5, 6), 1), (0, puff(.6, 350, 600, 6, 15), .7), (.1, seq([1568, 2093, 1760, 2637, 2349], .06, .4, 8), .4)),
        'DSBAREXP': mix((0, slide(130, 40, .6, 5), 1), (0, puff(.7, 300, 700, 5, 16), .7), (.12, seq([2093, 1568, 2637, 1760, 3136, 2349], .06, .4, 8), .45)),
        'DSPUNCH': mix((0, slide(220, 90, .1, 22), .8), (0, puff(.12, 400, 400, 24, 17), .6)),
        'DSSAWUP': mix((0, slide(90, 300, .35, 2, .6), .5), (.1, seq([2093, 2349], .08, .2, 10), .3)),
        'DSSAWIDL': buzz(92, .25),
        'DSSAWFUL': mix((0, buzz(150, .3), 1), (0, puff(.3, 3000, 1500, 5, 18), .15)),
        'DSSAWHIT': mix((0, buzz(170, .3), 1), (0, puff(.3, 2200, 1800, 5, 19), .4)),
        'DSPLDETH': mix((0, brr(.75, 118, 24), 1), (.7, seq([1568, 1319, 1175, 988], .11, .5, 6), .5)),
        'DSPDIEHI': mix((0, brr(.95, 132, 27), 1), (.85, seq([1760, 1568, 1319, 1175, 988, 784], .1, .5, 6), .5)),
        'DSPOP': pop,
        'DSITEMUP': seq([1568, 2093], .05, .16, 14),
        'DSWPNUP': seq([784, 988, 1175, 1568], .07, .3, 8),
        'DSGETPOW': seq([1047, 1319, 1568, 2093, 2637], .07, .5, 6),
        'DSFIRSHT': puff(.34, 1300, 900, 11, 1),
        'DSFIRXPL': puff(.42, 420, 520, 9, 2),
        'DSSLOP': np.concatenate([puff(.25, 500, 600, 9, 3), seq([1319, 1760, 2349], .06, .3, 9)]),
    }


def sounds(w, root):
    info = (root.parent / 'upstream/doomgeneric/doomgeneric/sounds.c').read_text(errors='replace')
    known = set(re.findall(r'SOUND\("(\w+)"', info))
    out = {}
    for n in USED:
        l = 'DS' + n.upper()
        if n in known and l in w:
            b = w.get(l)
            rate, n = struct.unpack_from('<HI', b, 2)
            if n > 2.2 * rate:                 # long tails are cut with a fade
                k = int(2.2 * rate)
                x = (np.frombuffer(b, np.uint8, k, 8).astype(float) - 128) * np.minimum(1, np.linspace(6, 0, k))
                b = struct.pack('<HHI', 3, rate, k) + (x + 128).astype(np.uint8).tobytes()
            out[l] = b
    for k, v in own().items():
        if k == 'DSPOP':
            continue
        out[k] = pack(v)
    return dict(sorted(out.items()))

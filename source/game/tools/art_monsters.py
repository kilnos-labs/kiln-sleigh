"""Monsters: Santa hats, sweaters, and falling apart into snow instead of gore."""
import numpy as np
from artlib import *

# Corrections found by looking at the contact sheet (tools/sheet.py):
# lump: (dx, dy, scale), or 'KEY*' for all lumps that start so.
FIX = {'TROOG1': (-30, 11, 1), 'TROOG5': (32, 11, 1)}


def hat(w, d, tilt=0.):
    """Santa hat for a head w pixels wide. d: -1 tip hangs left, 1 right.
    -> picture, x and y of the middle of the brim"""
    W, H = int(w * 2.6) + 8, int(w * 1.75) + 8
    c = Canvas(W, H)
    cx, by = W / 2, H - w * .22 - 3
    k = w / 10
    pts = [(cx, by - 1 * k), (cx + d * .4 * k, by - 4.2 * k), (cx + d * 2.2 * k, by - 7.6 * k),
           (cx + d * 5 * k, by - 8.2 * k), (cx + d * 7.6 * k, by - 6 * k), (cx + d * 8.6 * k, by - 3.6 * k)]
    c.tube(pts, (5.2 * k, 1.3 * k), (208, 20, 26))
    c.ball(cx + d * 8.8 * k, by - 2.6 * k, 2.1 * k, (246, 246, 255), shine=.2)
    # brim: fluffy band
    r = 1.75 * k
    n = 7
    for i in range(n):
        t = (i / (n - 1) - .5) * 2
        c.ball(cx + t * 5.1 * k, by + (1 - t * t) * .9 * k, r * (1.08 if i % 2 else 1), (244, 244, 255), shine=.15)
    c.outline((36, 8, 12), .55)
    return c.idx(), int(round(cx)), int(round(by))


_cache = {}


def hat_for(w, d):
    k = (int(round(w)), d)
    if k not in _cache:
        _cache[k] = hat(*k)
    return _cache[k]


def head(a, prefix):
    """Finds the head in a frame -> middle x, top y, width"""
    ys = np.where((a >= 0).sum(1) >= 3)[0]
    y0 = ys[0]
    row = np.where(a[y0] >= 0)[0]
    seed = int(np.median(row))
    lo = hi = seed
    ext = []
    for y in range(y0, min(a.shape[0], y0 + 9)):
        r = a[y] >= 0
        cand = np.where(r[max(0, lo - 2):hi + 3])[0]
        if not len(cand):
            break
        s = max(0, lo - 2) + int(np.median(cand))
        if not r[s]:
            s = max(0, lo - 2) + cand[np.argmin(abs(cand - (s - max(0, lo - 2))))]
        l = h = s
        while l > 0 and r[l - 1]:
            l -= 1
        while h + 1 < len(r) and r[h + 1]:
            h += 1
        ext.append((l, h))
        lo, hi = l, h
    n = {'BOSS': 6, 'TROO': 5}.get(prefix, 5)
    e = ext[:n]
    l, h = min(x[0] for x in e), max(x[1] for x in e)
    return (l + h) / 2, y0, h - l + 1


def rot_dir(rot):
    return {1: 1, 2: 1, 3: 1, 4: 1, 5: -1, 6: -1, 7: -1, 8: -1, 0: 1}[rot]


SIZE = {'POSS': 11, 'SPOS': 11, 'TROO': 14, 'SARG': 17, 'BOSS': 14}
SINK = {'POSS': 1, 'SPOS': 1, 'TROO': 3, 'SARG': 2, 'BOSS': -1}


def is_red(a):
    c = rgb_of(a)
    return (a >= 0) & (c[..., 0] > 60) & (c[..., 0] > 2.2 * c[..., 1]) & (c[..., 0] > 2.0 * c[..., 2])


def redden_out(a):
    """Blood to snow."""
    m = is_red(a)
    l = rgb_of(a)[..., 0]
    s = quant(np.stack([120 + l * .55, 145 + l * .5, 185 + l * .4], -1))
    a = a.copy()
    a[m] = s[m]
    return a


def sweater(a, y0, y1, cx, kind, only=None):
    """Knit pattern on the body between two rows, keeps the light and shade."""
    a = a.copy()
    h, w = a.shape
    y, x = np.mgrid[0:h, 0:w]
    L = lum(a)
    m = (a >= 0) & (y >= y0) & (y < y1)
    if only is not None:
        m &= only
    if not m.any():
        return a
    ref = max(60., np.percentile(L[m], 80))
    sh = np.clip(.42 + .85 * L / ref, .35, 1.25)[..., None]
    v = (y - y0).astype(int)
    u = (x - int(cx)).astype(int)
    A, B, W_ = kind
    p = np.broadcast_to(np.array(A, float), (h, w, 3)).copy()
    r = v % 9
    p[(r == 4) | (r == 5)] = B
    p[((r == 3) | (r == 6)) & ((u + r // 3) % 2 == 0)] = W_
    p[(r == 0) & (u % 4 == 0)] = W_
    q = quant(p * sh)
    a[m] = q[m]
    return a


KNIT = {'POSS': ((200, 28, 30), (24, 128, 44), (245, 245, 250)),
        'SPOS': ((26, 118, 44), (200, 28, 30), (245, 245, 250)),
        'TROO': ((200, 28, 30), (240, 240, 250), (30, 130, 50)),
        'BOSS': ((196, 22, 26), (24, 120, 40), (250, 250, 255))}


def candy_worm(a):
    """The worm becomes a candy cane."""
    h, w = a.shape
    y, x = np.mgrid[0:h, 0:w]
    L = lum(a)
    m = a >= 0
    sh = np.clip(.3 + L / 150, .3, 1.15)[..., None]
    k = ((y + x * .45) / 11) % 1 < .5
    p = np.where(k[..., None], np.array([222., 26, 30]), np.array([252., 246, 246]))
    dark = L < 26                              # mouth and outline stay
    q = quant(p * sh)
    o = a.copy()
    o[m & ~dark] = q[m & ~dark]
    return o


# ---- new arms: nobody carries a gun ---------------------------------------
# Hands are placed around the body in (forward, to the right, up) and turned
# with the picture, so one table serves all eight directions.

SLEEVE = {'POSS': ((206, 28, 32), (244, 244, 250)), 'SPOS': ((28, 126, 48), (244, 244, 250))}
GLOVE = {'POSS': (30, 136, 52), 'SPOS': (206, 28, 34)}


def pose(pre, f):
    """-> right hand, left hand, what is held: 'ball', 'puff' or shovel blade position"""
    b = {'A': 0, 'B': 1, 'C': 0, 'D': -1}.get(f, 0)
    if pre == 'POSS':
        return {'E': ((-6, 7, 11), (10, -2, 1), 'ball'), 'F': ((14, -2, 2), (-3, -5, -9), 'puff'),
                'G': ((2, 10, 9), (2, -10, 9), None), 'H': ((2, 10, 9), (2, -10, 9), None)}.get(f, ((7, 5, -4 + b), (2 - 4 * b, -5, -11), 'ball'))
    return {'E': ((3, 6, -9), (8, -1, -5), (-11, 10, -10, True)), 'F': ((11, 4, 0), (7, -3, -7), (22, 5, 10, False)),
            'G': ((5, 6, -6), (7, -5, -8), (-4, 13, 8, False)), 'H': ((5, 6, -6), (7, -5, -8), (-4, 13, 8, False))}.get(
                f, ((4, 5, -2 + b), (8, -2, -9 + b), (-9, 6, 15 + b, False)))


def rearm(a, name, lo, to, cx, y0):
    """Takes the old arms and the gun off and draws new ones."""
    pre, f, rot = name[:4], name[4], int(name[5]) or 1
    h, w = a.shape
    y, x = np.mgrid[0:h, 0:w]
    hip = np.where(a[min(h - 1, y0 + 31)] >= 0)[0]
    near = hip[abs(hip - cx) < 12]
    bx = float(near.mean()) if len(near) else cx
    th = (rot - 1) * np.pi / 4
    sn, cs = np.sin(th), np.cos(th)
    half = 6.6 + 2.2 * abs(cs)
    mid = np.where(y < y0 + 22, cx * .5 + bx * .5, bx)
    a = a.copy()
    a[(y >= y0 + 3) & (y < y0 + 27) & (abs(x - mid) > np.where(y < y0 + 11, 8.5, half))] = -1
    a[(y >= y0 + 27) & (y < y0 + (46 if abs(sn) < .8 else 38)) & (abs(x - bx) > 10.5)] = -1
    c3 = rgb_of(a)                             # the old hands hung down to the knees
    hand = (a >= 0) & (y >= y0 + 26) & (y < y0 + 46) & (c3[..., 0] > 52) & (c3[..., 0] > c3[..., 2] * 1.55) & (c3[..., 0] > c3[..., 1] * 1.12)
    for _ in range(2 if pre == 'SPOS' else 1):
        hand |= (np.roll(hand, 1, 1) | np.roll(hand, -1, 1)) & (c3[..., 0] > c3[..., 2] * 1.25) & (a >= 0) & (y >= y0 + 26)
    a[hand & (abs(x - bx) > 8)] = -1
    a[hand & (a >= 0)] = quant(np.array([[34., 38, 26]]) if pre == 'POSS' else np.array([[26., 26, 30]]))[0]
    # drop what is not joined to the body any more
    body = np.zeros_like(hand)
    body[y0 + 12:y0 + 24, int(cx) - 2:int(cx) + 3] = True
    body &= a >= 0
    while True:
        g = body.copy()
        for ax, d in ((0, 1), (0, -1), (1, 1), (1, -1)):
            g |= np.roll(body, d, ax)
        g &= a >= 0
        if (g == body).all():
            break
        body = g
    body[y0 + 34:] |= a[y0 + 34:] >= 0
    a[~body] = -1
    P_ = 28
    a = grow(a, P_, P_, P_, 0)
    cx, y0 = (cx + bx) / 2 + P_, y0 + P_
    H, W = a.shape
    back, front = Canvas(W, H), Canvas(W, H)
    # a new trunk, so that no hole is left where an arm was
    trunk = Canvas(W, H)
    trunk.tube([(cx, y0 + 15), (cx * .4 + (bx + P_) * .6, y0 + 25)], (half - .4, half - 1.6), SLEEVE[pre][0])
    t = trunk.idx()
    t[y0 + 28:] = -1
    m = t >= 0
    m[:y0 + 10] = False
    base = np.where(m & (a < 0), t, a)
    base[m] = t[m]
    base = sweater(base, y0 + 12, y0 + 28, cx, KNIT[pre], m)
    sh_y = y0 + 14
    proj = lambda p, r0=0.: (cx - p[0] * sn - (p[1] + r0) * cs, sh_y - p[2] + p[0] * cs * .16)
    depth = lambda p, r0=0.: p[0] * cs - (p[1] + r0) * sn
    R, L, held = pose(pre, f)
    A, B = SLEEVE[pre]

    def arm(hand, side):
        c = front if depth(hand, side * 2) > -.5 else back
        s = (cx - side * (half - 1.5) * cs, sh_y)
        e = proj((hand[0] * .45 - 2, hand[1] * .75 + side * 3, hand[2] * .5 - 3.5))
        g = proj(hand)
        c.tube([s, e, g], (2.9, 2.3), stripe=(A, B, 6))
        return c, g

    if pre == 'SPOS':                          # snow shovel in both hands
        bl = held[:3]
        c = front if depth(bl) > 0 else back
        g1, g2, q = proj(R), proj(L), proj(bl)
        far = (g2[0] * 1.4 - q[0] * .4, g2[1] * 1.4 - q[1] * .4)
        c.tube([far, g2, g1, q], .95, (150, 98, 50))
        dx, dy = q[0] - g1[0], q[1] - g1[1]
        n = max(3., np.hypot(dx, dy))
        dx, dy = dx / n, dy / n
        k = 4.6
        px, py = -dy * k, dx * k
        if abs(px) < 2.4:
            px = 2.4 if px >= 0 else -2.4
        e = (q[0] + dx * 8.5, q[1] + dy * 8.5)
        blade = c.poly([(q[0] + px, q[1] + py), (e[0] + px, e[1] + py), (e[0] - px, e[1] - py), (q[0] - px, q[1] - py)])
        c.put(blade, np.array([60., 120, 226]) * (1.15 - .4 * abs((c.x - q[0]) * -dy + (c.y - q[1]) * dx) / k)[..., None])
        if held[3]:
            for d in (-2.4, 2.4, 0):
                snow(c, (q[0] + e[0]) / 2 + d, (q[1] + e[1]) / 2 - 3 - (d == 0) * 1.4, 3.4)
        if f == 'F':
            r = np.random.default_rng(rot)
            for i in range(9):
                snow(c, e[0] + r.normal() * 3.4 - sn * i * .8, e[1] - 2 + r.normal() * 3.2, 1 + 1.7 * r.random())
    for hand, side in ((R, 1), (L, -1)):
        c, g = arm(hand, side)
        if pre == 'POSS' and side == 1 and held == 'ball':
            snow(c, g[0], g[1] - 2.6, 3.5)
        c.ball(g[0], g[1], 2.9, GLOVE[pre], shine=.3, amb=.4)
        if pre == 'POSS' and side == 1 and held == 'puff':
            r = np.random.default_rng(rot)
            for i in range(6):
                snow(c, g[0] - sn * 3 + r.normal() * 2.6, g[1] - 2 + r.normal() * 2.6, .9 + 1.1 * r.random())
    for c in (back, front):
        c.outline((24, 14, 20), .45)
    o = back.idx()
    over(o, base, 0, 0)
    head_y = y0 + 9
    over(o, front.idx(), 0, 0)
    q, ox, oy = crop(o)
    return q, lo + P_ - ox, to + P_ - oy, ox - P_, oy - P_


def dress(a, name, lo, to, with_hat=True):
    """One living frame -> picture and offsets."""
    pre, rot = name[:4], int(name[5])
    cx, y0, w = head(a, pre)
    fx = FIX.get(name) or FIX.get(name[:4] + name[5]) or (0, 0, 1)
    cx += fx[0]
    y0 += fx[1]
    H = a.shape[0]
    if pre == 'SARG':
        a = candy_worm(a)
    elif pre in ('POSS', 'SPOS'):
        a = redden_out(a) if name[4] == 'G' and pre == 'SPOS' or name[5] == '0' else a
        a, lo, to, ox, oy = rearm(a, name, lo, to, cx, y0)
        cx -= ox
        y0 -= oy
    elif pre == 'TROO':
        a = sweater(a, y0 + int(H * .40), y0 + int(H * .62), cx, KNIT[pre])
    elif pre == 'BOSS':
        c = rgb_of(a)
        # its bony head looked like a skull: give it the colour of the skin
        y, x = np.mgrid[0:H, 0:a.shape[1]]
        bone = (a >= 0) & (abs(c[..., 0] - c[..., 1]) < 26) & (abs(c[..., 1] - c[..., 2]) < 26) & (y < y0 + 19)
        L = lum(a)
        a = a.copy()
        a[bone] = quant(np.array([124., 178, 92]) * np.clip(.35 + L / 190, .35, 1.25)[..., None])[bone]
        only = (a >= 0) & (y >= y0 + 19) & (abs(c[..., 0] - c[..., 1]) < 26) & (abs(c[..., 1] - c[..., 2]) < 26)
        a = sweater(a, y0 + 18, int(H * .58), a.shape[1] / 2, KNIT[pre], only)
    if not with_hat:
        return a, lo, to
    p, hx, hy = hat_for(SIZE[pre] * fx[2], rot_dir(rot))
    px, py = int(round(cx)) - hx, y0 + SINK[pre] - hy
    l, t = max(0, -px), max(0, -py)
    r, b = max(0, px + p.shape[1] - a.shape[1]), 0
    a = grow(a, l, t, r, b)
    over(a, p, px + l, py + t)
    return a, lo + l, to + t


# ---- falling apart --------------------------------------------------------

def snow_pile(w, h, hat_w, seed=1, extra=None):
    """What is left: a heap of snow with the hat on top."""
    r = np.random.default_rng(seed)
    H = h + int(hat_w * 1.7)
    c = Canvas(w, H)
    n = 9
    for i in list(range(0, n, 2)) + list(range(1, n, 2)):
        t = (i / (n - 1) - .5) * 2
        rx = w * .17
        snow(c, w / 2 + t * (w / 2 - rx), H - h * .30 * (1 - .4 * abs(t)), rx, h * .55 * (1.12 - .5 * t * t))
    c.px[(c.y > H - 1)] = 0
    for _ in range(int(w * .5)):
        x, y = r.random() * w, H - r.random() * h * .8
        c.put(c.disc(x, y, .7) & (c.px[..., 3] > 0), (255, 255, 255))
    if extra:
        extra(c, w, H, h)
    a = c.idx()
    p, hx, hy = hat_for(hat_w, 1)
    over(a, p, int(w * .46) - hx, H - int(h * .72) - hy)
    return a


def burst(w, h, t, seed, tinsel=True):
    """Puff of snow, t from 0 (small, dense) to 1 (wide, thin)."""
    r = np.random.default_rng(seed)
    c = Canvas(w, h)
    n = 26
    for i in range(n):
        a = r.random() * 6.283
        d = (r.random() ** .6) * (.25 + .72 * t)
        x, y = w / 2 + np.cos(a) * d * w * .42, h * .55 + np.sin(a) * d * h * .42
        s = (1 - .62 * t) * min(w, h) * (.12 + .12 * r.random())
        snow(c, x, y, max(s, 1))
    cols = [(225, 30, 30), (30, 160, 50), (245, 200, 50), (60, 110, 250)]
    if tinsel:
        for i in range(16):
            a = r.random() * 6.283
            d = .35 + r.random() * .6 * (.4 + t)
            x, y = w / 2 + np.cos(a) * d * w * .47, h * .5 + np.sin(a) * d * h * .45
            q = r.random() * 3.1
            c.tube([(x - np.cos(q) * 1.6, y - np.sin(q) * 1.6), (x + np.cos(q) * 1.6, y + np.sin(q) * 1.6)], .75, cols[i % 4])
    return c.idx(.45)


def canes(c, w, H, h):
    for x, d in ((w * .16, -1), (w * .80, 1)):
        y = H - h * .3
        c.tube([(x, y), (x + d, y - 9), (x + d * 1.5, y - 12), (x + d * 3.5, y - 13.5), (x + d * 5.5, y - 12), (x + d * 6, y - 9.5)], 1.4,
               stripe=((220, 24, 24), (252, 250, 250), 4))


def bottom(a, w=None):
    """offsets that stand a picture on the floor, in the middle"""
    return a, a.shape[1] // 2, a.shape[0] - 3


def fall(first, n, w, h, hat_w, big=False, seed=3):
    """n death frames. first: the living frame (picture, left, top)."""
    out = []
    a0, lo, to = first
    H = a0.shape[0]
    for i in range(n):
        t = i / (n - 1)
        if i == n - 1 or t > .74:
            out.append(bottom(snow_pile(w, h, hat_w, seed, canes if big else None)))
            continue
        if t < (.2 if big else .3):
            b = burst(int(w * .9), int(H * .6), .15 + t, seed + i)
            a = a0.copy()
            over(a, b, lo - b.shape[1] // 2, int(H * .32))
            out.append((a, lo, to))
            continue
        k = (t - .2) / .55
        bw, bh = int(w * (1.0 + (.5 if big else .15) * k)), int(H * (1 - .45 * k))
        b = burst(bw, bh, .2 + .7 * k, seed + i)
        if k > .45:                            # the heap shows below the cloud
            p = snow_pile(w, max(5, int(h * k)), hat_w, seed)
            m = np.full((max(bh, p.shape[0]), max(bw, p.shape[1])), -1, np.int16)
            over(m, p, (m.shape[1] - p.shape[1]) // 2, m.shape[0] - p.shape[0])
            over(m, b, (m.shape[1] - bw) // 2, m.shape[0] - bh)
            b = m
        else:                                  # the hat flies up
            p, hx, hy = hat_for(hat_w, 1)
            up = int(hat_w * .9)
            b = grow(b, 0, up, 0, 0)
            over(b, p, b.shape[1] // 2 - hx, up - int(hat_w * .1))
        out.append(bottom(b))
    return out


DEATHS = {  # prefix: (first death frame, count, first gib frame, count, width, height of the heap)
    'POSS': ('H', 5, 'M', 9, 40, 13), 'SPOS': ('H', 5, 'M', 9, 40, 13), 'TROO': ('I', 5, 'N', 8, 46, 14),
    'SARG': ('I', 6, None, 0, 52, 16), 'BOSS': ('I', 7, None, 0, 64, 20)}


def monsters(wad, prefixes):
    """-> {lump name: (picture, left, top)}"""
    out = {}
    names = wad.between('S_START', 'S_END')
    for pre in prefixes:
        d0, dn, x0, xn, w, h = DEATHS[pre]
        for n in names:
            if n[:4] == pre and n[4] < d0:
                # the shot frames were lit by the muzzle flash: use the frame before
                src = n
                if pre in ('POSS', 'SPOS') and n[4] in 'FG':     # and they lean when hurt: stand instead
                    src = n.replace(n[4], 'E' if n[4] == 'F' else 'C')
                b, lo, to = wad.pic(src)
                out[n] = dress(b, n, lo, to)
        a, lo, to = wad.pic(pre + ('C1' if pre in ('POSS', 'SPOS') else d0 + '0'))
        first = dress(a, pre + d0 + '0', lo, to)
        for i, f in enumerate(fall(first, dn, w, h, SIZE[pre])):
            out['%s%c0' % (pre, ord(d0) + i)] = f
        for i, f in enumerate(fall(first, xn, w, h, SIZE[pre], True, 11) if xn else []):
            out['%s%c0' % (pre, ord(x0) + i)] = f
    return out

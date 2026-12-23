"""Things, shots, explosions and the weapons in the player's hands."""
import numpy as np
from artlib import *
from art_monsters import hat_for, bottom, burst, snow_pile, redden_out, is_red

CANDY = ((220, 22, 26), (252, 250, 250))


def wrap_box(c, x0, y0, x1, y1, paper, ribbon, dots=None, top=.26, bow=True):
    """A present seen from the front and a little from above."""
    h = y1 - y0
    ty = y0 + h * top
    w = x1 - x0
    sh = (1.06 - .5 * (c.x - x0) / w - .22 * (c.y - ty) / h)[..., None]
    front = c.rect(x0, ty, x1, y1)
    P = np.asarray(paper, float)
    c.put(front, P * sh)
    lid = c.poly([(x0 + w * .1, y0), (x1 - w * .1, y0), (x1, ty), (x0, ty)])
    c.put(lid, np.minimum(P * 1.25 + 22, 255))
    if dots:
        n = max(3.2, w / 6)
        u, v = (c.x - x0) / n, (c.y - y0) / n
        m = (((u + .5 * (np.floor(v) % 2)) % 1 - .5) ** 2 + (v % 1 - .5) ** 2) < .05
        c.put(m & (front | lid), np.asarray(dots, float) * np.clip(sh, .5, 1))
    rw = max(1.6, w * .13)
    m = (abs(c.x - (x0 + x1) / 2) < rw / 2) & (front | lid)
    R = np.asarray(ribbon, float)
    c.put(m, R * np.clip(sh * 1.1, .4, 1.1))
    c.put((abs(c.y - (ty + y1) / 2) < rw / 2) & front, R * np.clip(sh * 1.05, .4, 1.1))
    c.put((abs(c.y - ty) < .5) & front, P * .45)
    if bow:
        cx, b = (x0 + x1) / 2, y0 + h * top * .45
        k = max(1.8, w * .16)
        for d in (-1, 1):
            c.ball(cx + d * k * 1.05, b - k * .55, k, ribbon, ry=k * .7)
            c.put(c.disc(cx + d * k * 1.1, b - k * .5, k * .45, k * .28), R * .45)
        c.ball(cx, b - k * .3, k * .55, ribbon)


def present(w, h, paper, ribbon, dots=None):
    c = Canvas(w + 2, h + 5)
    wrap_box(c, 1, 5, w + 1, h + 4, paper, ribbon, dots)
    c.outline()
    return bottom(crop(c.idx())[0])


def mug(s, cream=False, shine=0):
    w, h = int(13 * s) + 4, int(16 * s) + 3
    c = Canvas(w, h)
    x0, x1, y0, y1 = 1.5, 1.5 + 9 * s, 5 * s, 15.2 * s
    # handle
    hx, hy = x1 + .3 * s, (y0 + y1) / 2
    d = np.hypot((c.x - hx) / (2.7 * s), (c.y - hy) / (3.2 * s))
    c.put((d < 1) & (d > .52) & (c.x > x1 - 1), (190, 20, 24))
    sh = np.clip(1.15 - abs((c.x - x0) / (x1 - x0) - .33) * 1.05, .4, 1.15)[..., None]
    c.put(c.rect(x0, y0, x1, y1) | c.disc((x0 + x1) / 2, y1, (x1 - x0) / 2, 1.2 * s), np.array([216., 26, 30]) * sh)
    c.put(c.rect(x0, y0 + 4 * s, x1, y0 + 6.2 * s), np.array([250., 250, 250]) * sh)
    cx = (x0 + x1) / 2
    c.put(c.disc(cx, y0, (x1 - x0) / 2, 1.7 * s), np.array([240., 236, 236]))
    c.put(c.disc(cx, y0 + .1 * s, (x1 - x0) / 2 - .8 * s, 1.15 * s), (88, 44, 20))
    if cream:
        for i, (dx, dy, r) in enumerate(((-2.2, -.4, 2.1), (2.2, -.4, 2.1), (0, -.9, 2.6), (-.4, -2.6, 1.7))):
            snow(c, cx + dx * s, y0 + dy * s, r * s)
        c.tube([(cx + 2.4 * s, y0 - 1 * s), (cx + 3.8 * s, y0 - 4.6 * s)], .7 * s, stripe=(*CANDY, 2.2 * s))
    else:
        for dx, dy in ((-1.8, -.4), (1.2, .1), (.2, -1)):
            c.ball(cx + dx * s, y0 + dy * s, 1.25 * s, (250, 246, 240), shine=.1, amb=.6)
    if shine:                                  # steam, moves with the frames
        for k, dx in enumerate((-2, 1.5)):
            y = np.linspace(0, 1, 9)
            pts = [(cx + dx * s + np.sin(t * 6 + shine * 1.6 + k) * .9 * s, y0 - (2.2 + t * 4) * s) for t in y]
            c.tube(pts, .38 * s, (225, 232, 245))
    c.outline()
    return bottom(crop(c.idx())[0])


def gingerbread(s=1.):
    c = Canvas(int(26 * s), int(29 * s))
    G = (168, 98, 44)
    cx = 13 * s
    # flat biscuit, not a ball: a light edge and a flat middle
    m = c.disc(cx, 7.2 * s, 5.6 * s)
    for a, b, r in (((cx, 14), (cx, 18), 4.6), ((5, 13.2), (21, 13.2), 2.7), ((cx - 1.5, 18), (8, 25), 3), ((cx + 1.5, 18), (18, 25), 3)):
        a, b = (a[0] if a[0] == cx else a[0] * s, a[1] * s), (b[0] if b[0] == cx else b[0] * s, b[1] * s)
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = np.clip(((c.x - a[0]) * dx + (c.y - a[1]) * dy) / (dx * dx + dy * dy), 0, 1)
        m |= np.hypot(c.x - a[0] - t * dx, c.y - a[1] - t * dy) < r * s
    c.put(m, np.array(G, float) * (1.18 - .35 * (c.y / c.h) - .15 * (c.x / c.w))[..., None])
    inner = m.copy()
    k = int(SS * 1.1 * s)
    for ax, d in ((0, k), (0, -k), (1, k), (1, -k)):
        inner &= np.roll(m, d, ax)
    ring = m & ~inner
    c.put(ring, (118, 62, 24))
    W_ = (255, 252, 250)
    for x in (10.6, 15.4):
        c.put(c.disc(x * s, 6.4 * s, 1.05 * s), W_)
        c.put(c.disc(x * s, 6.6 * s, .5 * s), (30, 16, 10))
    q = np.hypot(c.x - cx, c.y - 7.4 * s)
    c.put((abs(q - 3.1 * s) < .5 * s) & (c.y > 8.6 * s), W_)
    for y, col in ((13.2, (220, 30, 30)), (16.6, (40, 170, 60))):
        c.ball(cx, y * s, 1.3 * s, col)
    for x0, x1, y in ((3.6, 5.2, 0), (20.8, 22.4, 0)):
        c.put(c.rect(x0 * s, 10.6 * s, x1 * s, 15.8 * s) & m, W_)
    for sgn in (-1, 1):
        c.put((abs((c.y - 22.6 * s) + sgn * (c.x - cx) * .42) < .7 * s) & m & (sgn * (c.x - cx) < 0) & (c.y > 19 * s), W_)
    c.outline()
    return bottom(crop(c.idx())[0])


def bell(tilt):
    c = Canvas(16, 17)
    x = 8 + tilt
    c.tube([(8, 2), (x, 4)], .8, (210, 30, 30))
    c.ball(x, 9.5, 5.6, (246, 196, 40))
    c.put((abs(c.y - 10.6) < .75) & c.disc(x, 9.5, 5.6), (120, 74, 10))
    c.put(c.disc(x, 12.6, 1.3), (70, 40, 6))
    c.outline()
    return bottom(crop(c.idx())[0])


def jumper(col, band, gleam=0):
    """Armour is an ugly jumper."""
    c = Canvas(33, 25)
    body = c.poly([(9, 3), (13, 2), (20, 2), (24, 3), (31, 13), (26, 16), (23.5, 12), (23.5, 23), (9.5, 23), (9.5, 12), (7, 16), (2, 13)])
    sh = np.clip(1.12 - abs(c.x - 14) / 24 - c.y / 90, .4, 1.2)[..., None]
    c.put(body, np.array(col, float) * sh)
    u, v = np.floor(c.x), np.floor(c.y)
    c.put(body & (v >= 9) & (v < 10), np.array(band, float) * sh)
    c.put(body & (v >= 16) & (v < 17), np.array(band, float) * sh)
    c.put(body & (v == 8) & (u % 2 == 0), (250, 250, 250))
    c.put(body & (v == 17) & (u % 2 == 0), (250, 250, 250))
    # little tree on the chest
    c.put(c.poly([(16.5, 9.4), (20.2, 15.4), (12.8, 15.4)]), (30, 150, 50) if col[1] < 100 else (250, 250, 250))
    c.put(c.disc(16.5, 9.6, 1), GOLD if not gleam else (255, 255, 255))
    c.put(c.disc(15.4, 13.6, .8) | c.disc(17.9, 14.4, .8), (230, 40, 40) if not gleam else (255, 220, 90))
    c.put(body & (v >= 22), np.array(band, float) * sh * .9)
    c.put(c.disc(16.5, 2, 3.6, 1.5), (40, 16, 18))
    c.outline()
    return bottom(crop(c.idx())[0])


def star(s, face, glow=0):
    c = Canvas(int(s) + 4, int(s) + 4)
    cx, cy, R = s / 2 + 2, s / 2 + 2.6, s / 2 + .6
    pts = [(cx + np.sin(i * np.pi / 5) * (R if i % 2 == 0 else R * .5), cy - np.cos(i * np.pi / 5) * (R if i % 2 == 0 else R * .5)) for i in range(10)]
    m = c.poly(pts)
    sh = np.clip(1.15 - .02 * ((c.x - cx) * 1.2 + (c.y - cy) * 1.8) * 24 / s, .5, 1.3)[..., None]
    c.put(m, np.minimum(np.array([246., 200, 50]) * sh + glow * 14, 255))
    if face:
        for d in (-1, 1):
            c.put(c.disc(cx + d * s * .1, cy - s * .03, s * .045, s * .075), (40, 20, 6))
        q = np.hypot(c.x - cx, c.y - cy - s * .02)
        c.put((abs(q - s * .16) < s * .03) & (c.y > cy + s * .08), (120, 30, 16))
    c.outline()
    return c.idx()


def sack():
    c = Canvas(32, 34)
    c.ball(15.5, 21, 13.5, (184, 24, 26), ry=12, shine=.25)
    c.tube([(11, 9), (15.5, 7.6), (20, 9)], 2.6, (190, 28, 30))
    wrap_box(c, 9, 1, 16, 9, (40, 90, 220), GOLD, bow=False)
    c.tube([(20, 9), (20.5, 3), (22, 1.6), (24, 2.2), (24.5, 4)], 1.1, stripe=(*CANDY, 3.2))
    c.tube([(9, 11), (15.5, 12.4), (22, 11)], 1.5, GOLD)
    c.outline()
    return bottom(crop(c.idx())[0])


def fruitcake():
    c = Canvas(30, 20)
    c.put(c.rect(3, 8, 27, 18) | c.disc(15, 18, 12, 1.5), np.array([112., 60, 26]) * np.clip(1.25 - abs(c.x - 11) / 20, .5, 1.2)[..., None])
    c.put(c.disc(15, 8, 12, 4.2), (246, 246, 250))
    for i in range(7):
        c.tube([(4 + i * 3.6, 8.4), (4 + i * 3.6, 10.5 + (i * 7 % 3))], 1.5, (244, 246, 252))
    r = np.random.default_rng(4)
    for i in range(16):
        c.ball(4.5 + r.random() * 21, 12.6 + r.random() * 4.6, 1, [(220, 30, 40), (50, 160, 60), (240, 190, 50)][i % 3])
    c.ball(15, 5.6, 2.2, (220, 24, 30))
    for d in (-1, 1):
        c.ball(15 + d * 4, 6, 3, (30, 130, 40), ry=1.5)
    c.outline()
    return bottom(crop(c.idx())[0])


def bauble(r, col, cap=True, seed=0):
    c = Canvas(int(2 * r + 4), int(2 * r + 6))
    x, y = r + 2, r + 4
    c.ball(x, y, r, col)
    c.put((abs(c.y - y - r * .1 - np.sin(c.x * 2.2) * .35) < r * .13) & c.disc(x, y, r), (250, 240, 200))
    if cap:
        c.put(c.rect(x - r * .32, y - r * 1.25, x + r * .32, y - r * .86), GOLD)
    c.outline()
    return c.idx()


def pine(w, h, seed=1, lights=0, star_=False, snow_=True):
    """Tree with snow; lights: 0 none, 1 and 2 are the two blinking states."""
    c = Canvas(w, h)
    cx = w / 2
    r = np.random.default_rng(seed)
    c.tube([(cx, h - h * .14), (cx, h - 1)], w * .06, (96, 60, 34))
    layers = 5 if h > 60 else 4
    top = h * (.10 if star_ else .03)
    for i in range(layers):
        t = (layers - 1 - i) / (layers - 1)
        y1 = top + (h * .90 - top) * (.36 + .64 * t)
        y0 = y1 - h * .33 * (.75 + .35 * t)
        hw = w * .48 * (.36 + .64 * t)
        n = max(5, int(hw / 2.6))
        pts = [(cx, y0)]
        for k in range(n * 2 + 1):
            u = k / (n * 2) * 2 - 1
            y = y1 - abs(u) * h * .02 + (h * .028 if k % 2 else 0) - (1 - u * u) * -h * .03
            pts.append((cx - u * hw * (1 if k % 2 else .93), y))
        m = c.poly(pts)
        v = np.clip((c.y - y0) / (y1 - y0), 0, 1)
        side = (c.x - cx) / hw
        g = np.clip(1.15 - .55 * v - .35 * side + .16 * np.sin(c.x * 2.6 + c.y * 1.9), .3, 1.35)
        c.put(m, np.array([26., 116, 44]) * g[..., None])
        if snow_:
            edge = abs(c.x - cx) - hw * v * .93
            sm = m & (edge > -h * .035 * (1 + .6 * np.sin(c.y * 2.1 + i))) & (v < .93)
            c.put(sm, np.where((side < .2)[..., None], np.array([246., 250, 255]), np.array([176., 200, 236])))
    if lights:
        cols = [(255, 70, 60), (255, 226, 90), (90, 150, 255), (255, 120, 220), (120, 255, 130)]
        k = 0
        for i in range(int(h / 7)):
            y = top + h * .16 + i * h * .72 / int(h / 7)
            hw = w * .40 * (y - top) / (h * .88 - top)
            n = max(1, int(hw / 3.4))
            for j in range(n + 1):
                u = (j / n * 2 - 1) if n else 0
                x = cx + u * hw * .86 + (i % 2) * 1.5
                yy = y + (1 - u * u) * h * .02
                on = (k % 2 == lights - 1)
                col = np.array(cols[k % 5], float)
                q = np.hypot(c.x - x, c.y - yy)
                if on:
                    c.put((q < 2.3) & (c.px[..., 3] > 0), c.px[..., :3] * .55 + col * .45)
                    c.put(q < 1.35, np.minimum(col + 60, 255))
                else:
                    c.put(q < 1.1, col * .5)
                k += 1
    if star_:
        s = star(max(9, w * .16), False, 2 * (lights % 2))
    a = c.idx()
    if star_:
        over(a, s, int(cx) - s.shape[1] // 2, 0)
    return a, w // 2, h - 3


def cane_pole(h=64):
    c = Canvas(26, h)
    pts = [(8, h - 2), (8, 11)] + [(8 + 5.5 - 5.5 * np.cos(t), 11 - 7 * np.sin(t)) for t in np.linspace(.3, np.pi, 8)] + [(19, 15)]
    c.tube(pts, 2.6, stripe=(*CANDY, 9))
    for i in range(3):
        snow(c, 5 + i * 3.2, h - 2, 3.4, 2.4)
    for d in (-1, 1):
        c.ball(8 + d * 3.4, 24, 3.2, (30, 140, 50), ry=2.2)
    c.ball(8, 24, 1.7, GOLD)
    c.outline()
    return bottom(crop(c.idx())[0])


def stocking():
    c = Canvas(26, 84)
    c.tube([(12, 0), (12, 24)], .7, (90, 60, 40))
    c.tube([(11, 36), (11, 58), (14, 64), (21, 66)], 6, (204, 24, 28))
    c.ball(20.5, 66, 5, (30, 130, 50), shine=.3)
    for i in range(6):
        snow(c, 4.5 + i * 2.7, 31, 3, 3.4)
    c.tube([(9, 29), (9, 22), (11, 20), (13, 21), (13.4, 23)], 1.2, stripe=(*CANDY, 3.4))
    c.ball(15, 26, 2.8, (60, 100, 230))
    c.outline()
    return crop(c.idx())[0]


def snowball(r, seed, trail=0):
    c = Canvas(int(r * 2) + 8, int(r * 2) + 8)
    x = y = r + 4
    snow(c, x, y, r)
    q = np.random.default_rng(seed)
    for _ in range(9):
        a, d = q.random() * 6.28, q.random() * r * .8
        c.put(c.disc(x + np.cos(a) * d, y + np.sin(a) * d, r * .16), (196, 214, 242))
    for _ in range(5):
        a = q.random() * 6.28
        c.put(c.disc(x + np.cos(a) * (r + 2), y + np.sin(a) * (r + 2), .8), (240, 246, 255))
    return c.idx(.45)


def sprout(r, k):
    """The boss throws Brussels sprouts."""
    c = Canvas(int(r * 2) + 6, int(r * 2) + 6)
    x = y = r + 3
    c.ball(x, y, r, (86, 168, 50))
    for i in range(4):
        t = i / 3 * 2 - 1
        q = np.hypot((c.x - x - t * r * .9) / (r * .9), (c.y - y - r * .9) / (r * 1.7))
        c.put((abs(q - 1) < .055) & c.disc(x, y, r * .96), (176, 226, 120))
    c.ball(x, y + r * .82, r * .28, (222, 232, 170))
    a = c.idx()
    return np.rot90(a, k)


def splat(size, t, seed, cols, base=(90, 170, 60)):
    r = np.random.default_rng(seed)
    c = Canvas(size, size)
    for i in range(24):
        a = r.random() * 6.28
        d = (r.random() ** .5) * size * .42 * (.3 + .7 * t)
        c.ball(size / 2 + np.cos(a) * d, size / 2 + np.sin(a) * d, max(.8, size * .13 * (1.15 - t) * (.5 + r.random())), cols[i % len(cols)])
    return c.idx(.45)


def mid(a):
    return a, a.shape[1] // 2, a.shape[0] // 2


def flake(r, col=(200, 226, 255), rot=0.):
    c = Canvas(int(r * 2) + 4, int(r * 2) + 4)
    x = y = r + 2
    g = np.clip(1 - np.hypot(c.x - x, c.y - y) / r, 0, 1)
    for i in range(6):
        a = i * np.pi / 3 + rot
        ex, ey = np.cos(a), np.sin(a)
        c.tube([(x, y), (x + ex * r, y + ey * r)], .75, col)
        for s in (-1, 1):
            b = a + s * .9
            q = r * .55
            c.tube([(x + ex * q, y + ey * q), (x + ex * q + np.cos(b) * r * .34, y + ey * q + np.sin(b) * r * .34)], .6, col)
    c.put(c.disc(x, y, 1.5), (255, 255, 255))
    return c.idx(.35)


def confetti(a, seed):
    """Red bits of an explosion become paper bits in all colours."""
    r = np.random.default_rng(seed)
    m = is_red(a)
    h, w = a.shape
    g = r.integers(0, 5, (h // 2 + 1, w // 2 + 1)).repeat(2, 0).repeat(2, 1)[:h, :w]
    cols = np.array([(230, 40, 40), (40, 180, 70), (70, 110, 250), (250, 210, 60), (250, 250, 255)], float)
    k = np.clip(lum(a) / 60, .55, 1.1)[..., None]
    a = a.copy()
    a[m] = quant(cols[g] * k)[m]
    return a


def tint(a, col, lo=.25, only=None):
    """Recolour, keep light and shade."""
    m = (a >= 0) if only is None else (a >= 0) & only
    if not m.any():
        return a
    L = lum(a)
    k = lo + L / max(40., np.percentile(L[m], 92)) * (1.05 - lo)
    a = a.copy()
    a[m] = quant(np.asarray(col, float) * k[..., None])[m]
    return a


def skin(a):
    c = rgb_of(a)
    return (a >= 0) & (c[..., 0] > c[..., 1] * 1.22) & (c[..., 1] > c[..., 2] * 1.05) & (c[..., 0] > 34) & (c[..., 1] > c[..., 0] * .38)


# ---- weapons: drawn where they appear on the 320 x 168 view ---------------

def on_view(c):
    a, x, y = crop(c.idx() if isinstance(c, Canvas) else c)
    return a, -x + 1, 16 - y      # the view is 16 lines shorter than the whole screen


def mitten(c, x, y, s, d=1, col=(30, 130, 48)):
    """Hand from below; d is the side of the thumb."""
    if c.h == 200 and y + 14 * s < 166:        # a sleeve down to the edge of the view
        c.tube([(x, y + 15 * s), (x - d * (205 - y) * .22, 212)], (9.5 * s, 13 * s), stripe=((36, 128, 54), (232, 236, 244), 16))
    c.ball(x, y, 13 * s, col, ry=11.5 * s, shine=.12, amb=.25)
    c.ball(x + d * 10.5 * s, y - 3.5 * s, 5 * s, col, ry=7 * s, shine=.12, amb=.25)
    u, v = np.floor(c.x / (1.6 * s)), np.floor(c.y / (1.6 * s))
    m = c.disc(x, y, 12 * s, 10.5 * s) & (abs(c.y - y - 1 * s) < 3.2 * s) & ((u + v) % 2 == 0)
    c.put(m, np.array([238., 240, 246]) * np.clip(1.05 - (c.x - x) / (34 * s), .4, 1)[..., None])
    for i in range(6):
        snow(c, x + (i - 2.5) * 4.7 * s, y + 13 * s, 4.6 * s, 5 * s)


RED_M, GREEN_M = (196, 26, 32), (30, 132, 52)


def peppermint(c, x, y, r, turn=0.):
    c = c.win(x - r, y - r, x + r, y + r)
    a = np.arctan2(c.y - y, c.x - x) + np.hypot(c.x - x, c.y - y) / r * .9 + turn
    k = (a / (2 * np.pi / (6 if r > 5 else 3))) % 1 < .5
    m = c.disc(x, y, r)
    sh = np.clip(1.12 - .12 * ((c.x - x) + (c.y - y)) / r, .7, 1.2)[..., None]
    c.put(m, np.where(k[..., None], np.array([222., 26, 32]), np.array([252., 248, 250])) * sh)


def bulb(c, x, y, r, col, on=True):
    if on:
        q = np.exp(-((c.x - x) ** 2 + (c.y - y) ** 2) / (r * r * 5))[..., None]
        c.px[..., :3] = np.where(c.px[..., 3:] > 0, np.minimum(255, c.px[..., :3] + np.array(col, float) * q * .5), c.px[..., :3])
    c.put(c.rect(x - r * .45, y - r * 1.75, x + r * .45, y - r * .8), (30, 70, 36))
    c.ball(x, y, r, np.minimum(np.array(col, float) + (50 if on else 0), 255) if on else np.array(col, float) * .5, ry=r * 1.25, amb=.75 if on else .4)


LAMP = [(255, 50, 44), (255, 214, 70), (70, 220, 90), (80, 130, 255), (255, 100, 215)]


def magic(c, x, y, size, seed, kinds='pcs'):
    """What comes out: peppermints, confetti, snow, bulbs, flakes. No fire."""
    r = np.random.default_rng(seed)
    n = 26
    for i in range(n):
        a = r.random() * 6.283
        d = size * (.15 + .85 * r.random() ** .7)
        X, Y = x + np.cos(a) * d * 1.15, y + np.sin(a) * d * .8
        k = kinds[i % len(kinds)]
        if k == 'p':
            peppermint(c, X, Y, size * .13 + 1.4, r.random() * 6)
        elif k == 'c':
            q = r.random() * 3.1
            c.tube([(X - np.cos(q) * 2.2, Y - np.sin(q) * 2.2), (X + np.cos(q) * 2.2, Y + np.sin(q) * 2.2)], 1, LAMP[i % 5])
        elif k == 's':
            snow(c, X, Y, size * .10 + 1.6)
        elif k == 'b':
            bulb(c, X, Y, size * .09 + 1.4, LAMP[i % 5])
        elif k == 'f':
            for j in range(3):
                b = j * np.pi / 3 + r.random()
                e = size * .13 + 1.6
                c.tube([(X - np.cos(b) * e, Y - np.sin(b) * e), (X + np.cos(b) * e, Y + np.sin(b) * e)], .7, (226, 240, 255))
    # a few sparkles
    for i in range(5):
        a, d = r.random() * 6.283, size * r.random()
        X, Y = x + np.cos(a) * d, y + np.sin(a) * d * .8
        c.tube([(X - 3, Y), (X + 3, Y)], .55, (255, 246, 190))
        c.tube([(X, Y - 3), (X, Y + 3)], .55, (255, 246, 190))
    return c


def view():
    return Canvas(320, 200)


def done(c):
    c.px[c.y >= 168] = 0
    c.outline((26, 10, 16), .7)
    c.px[c.y >= 168] = 0
    return on_view(c)


def cane(tilt, x0, y0, L, glow=False, hand=.12):
    """The big candy cane, held at its foot like a wand; the crook is on top."""
    c = view()
    dx, dy = -np.sin(tilt), -np.cos(tilt)
    P = lambda t, s=0.: (x0 + dx * L * t - dy * s, y0 + dy * L * t + dx * s)
    r = L * .20
    crook = [P(-.25), P(.72)] + [P(.72 + .30 * np.sin(a), r - r * np.cos(a)) for a in np.linspace(.35, np.pi, 9)] + [P(.62, r * 2)]
    c.tube(crook, (8.6, 7.2), stripe=(*CANDY, 17))
    x, y = P(.50)
    for d in (-1, 1):
        c.ball(x + d * 11, y + 1, 10, GREEN_M, ry=6.4, shine=.35)
        c.put(c.disc(x + d * 12, y + 1.6, 4.6, 2.6), (10, 62, 22))
        c.tube([(x, y + 2), (x + d * 8, y + 15)], 2.6, GREEN_M)
    c.ball(x, y + 2, 5.6, (246, 196, 44))
    c.put((abs(c.y - y - 3) < .8) & c.disc(x, y + 2, 5.2), (110, 66, 8))
    x, y = P(hand)
    mitten(c, x + 2, y + 3, 1.3, -1, RED_M)
    if glow:
        x, y = P(1.0, r)
        q = np.exp(-((c.x - x) ** 2 + (c.y - y) ** 2) / 260)[..., None]
        c.px[..., :3] = np.minimum(255, c.px[..., :3] + np.array([120., 110, 60]) * q)
    return c


def snow_hand(x, y, s, ball=True, open_=False):
    c = view()
    if ball:
        snow(c, x - 1 * s, y - 13 * s, 14 * s)
        q = np.random.default_rng(3)
        for _ in range(12):
            a, d = q.random() * 6.28, q.random() * 11 * s
            c.put(c.disc(x - s + np.cos(a) * d, y - 13 * s + np.sin(a) * d, 1.3 * s), (196, 214, 244))
    if open_:
        for i, dx in enumerate((-9, -3, 3, 9)):
            c.ball(x + dx * s, y - 11 * s + abs(dx) * .4 * s, 4.6 * s, RED_M, ry=9 * s, shine=.12, amb=.3)
    mitten(c, x, y, s, -1, RED_M)
    return c


def reel(turn, dy=0):
    """A wreath of tree lights that throws its bulbs."""
    c = view()
    x, y, R = 160, 132 + dy, 27
    for hx, d in ((x - 34, 1), (x + 34, -1)):
        mitten(c, hx, y + 15, 1.1, d, RED_M)
    q = np.random.default_rng(6)
    for i in range(150):
        t = q.random() * 6.283
        d = R + q.normal() * 4.4
        X, Y = x + np.cos(t) * d, y + np.sin(t) * d * .86
        b = t + 1.3 + q.normal() * .5
        c.tube([(X, Y), (X + np.cos(b) * 7, Y + np.sin(b) * 6)], 1.5, (22 + q.random() * 24, 96 + q.random() * 60, 38))
    w = [(x + np.cos(t) * (R + 3 * np.sin(t * 7)), y + np.sin(t) * (R + 3 * np.sin(t * 7)) * .86) for t in np.linspace(0, 6.283, 60)]
    c.tube(w, 1, (246, 222, 140))
    for i in range(12):
        t = i * 6.283 / 12 + turn * .26
        bulb(c, x + np.cos(t) * R, y + np.sin(t) * R * .86, 4.2, LAMP[(i + turn) % 5], (i + turn) % 2 == 0)
    return c


def gift_box(lid, dy=0):
    """A present in both arms; the lid jumps up and presents fly out."""
    c = view()
    x, y = 160, 128 + dy
    P = np.array([206., 26, 34])
    top = c.poly([(x - 36, y - 6), (x + 36, y - 6), (x + 46, y + 14), (x - 46, y + 14)])
    if lid:
        c.put(top, (66, 12, 18))
        for i, (dx, col, rb) in enumerate(((-20, (44, 84, 224), (250, 250, 252)), (3, (30, 138, 52), (244, 196, 52)), (23, (244, 196, 52), (210, 26, 30)))):
            wrap_box(c, x + dx - 9, y - 11 + i % 2 * 2, x + dx + 9, y + 9, col, rb, bow=False)
    f = c.poly([(x - 46, y + 14), (x + 46, y + 14), (x + 42, 200), (x - 42, 200)])
    c.put(f, P * np.clip(1.1 - abs(c.x - x + 12) / 90, .5, 1.1)[..., None])
    u, v = (c.x - x) / 13, (c.y - y) / 13
    c.put(f & ((((u + .5 * (np.floor(v) % 2)) % 1 - .5) ** 2 + (v % 1 - .5) ** 2) < .05), (255, 200, 196))
    c.put(f & (abs(c.x - x) < 8), np.array(GOLD, float) * np.clip(1.12 - abs(c.x - x + 2) / 16, .6, 1.1)[..., None])
    ly = y - (18 * lid)
    L = c.poly([(x - 40, ly - 8), (x + 40, ly - 8), (x + 50, ly + 14), (x - 50, ly + 14)])
    E = c.poly([(x - 50, ly + 14), (x + 50, ly + 14), (x + 49, ly + 22), (x - 49, ly + 22)])
    if not lid or lid:
        c.put(L, np.minimum(255, P * 1.2 + 16))
        c.put(E, P * .72)
        c.put((L | E) & (abs(c.x - x) < 8), GOLD)
        for d in (-1, 1):
            c.ball(x + d * 14, ly - 6, 13, GOLD, ry=8)
            c.put(c.disc(x + d * 15, ly - 5, 6.4, 3.4), (120, 80, 8))
        c.ball(x, ly - 3, 6, GOLD)
    for d in (-1, 1):
        mitten(c, x + d * 47, y + 36, 1.05, -d, GREEN_M)
    return c


def blower(kick=0):
    """Leaf blower: a wide tube and a round fan housing, blows snowflakes."""
    c = view()
    O = (238, 120, 24)
    k = kick
    c.tube([(236, 178 + k), (204, 158 + k), (176, 140 + k)], (22, 15), O)
    c.tube([(178, 141 + k), (164, 131 + k)], (15, 21), (250, 206, 60))
    c.ball(162, 129 + k, 22, (250, 206, 60), ry=17, shine=.3)
    c.put(c.disc(161, 127.5 + k, 17.5, 13), (60, 104, 220))
    q = np.random.default_rng(3)
    for i in range(6):                         # a snowflake on the fan
        a = i * np.pi / 3 + .3 * k
        ex, ey = np.cos(a) * 14, np.sin(a) * 10.4
        c.tube([(161, 127.5 + k), (161 + ex, 127.5 + k + ey)], 1.3, (240, 248, 255))
        for d in (-1, 1):
            c.tube([(161 + ex * .55, 127.5 + k + ey * .55), (161 + ex * .55 + np.cos(a + d * .9) * 5, 127.5 + k + ey * .55 + np.sin(a + d * .9) * 3.8)], 1, (240, 248, 255))
    for i in range(5):
        c.tube([(204 + i * 5, 146 + i * 3.6 + k), (196 + i * 5, 162 + i * 3.6 + k)], 1, (150, 66, 6))
    mitten(c, 222, 160 + k, 1.25, -1, GREEN_M)
    return c


def cutter(turn, x, y, R):
    """Cookie cutter in the shape of a star, on a crank."""
    c = view()
    c.tube([(x + 34, y + 52), (x + 12, y + 20), (x, y)], (6.5, 4), (150, 96, 50))
    pts = []
    for i in range(11):
        a = i * np.pi / 5 + turn
        r = R if i % 2 == 0 else R * .54
        pts.append((x + np.sin(a) * r, y - np.cos(a) * r * .9))
    for off, col in ((3.2, (104, 112, 132)), (0, (206, 214, 232))):
        c.tube([(a, b + off) for a, b in pts], 2.6, col)
    c.tube(pts, 1, (250, 252, 255))
    for i in range(0, 10, 2):
        c.tube([(x, y), pts[i]], 1.1, (150, 158, 176))
    c.ball(x, y, 5.6, (210, 30, 36))
    q = np.random.default_rng(int(turn * 10) + 2)
    for i in range(7):                         # sugar
        a = q.random() * 6.28
        c.put(c.disc(x + np.cos(a) * R * (1 + q.random() * .3), y + np.sin(a) * R, .9), (255, 246, 220))
    mitten(c, x + 36, y + 50, 1.35, -1, RED_M)
    return c


def weapons(w):
    o = {}
    # fists: mittens
    def fists(r, l):
        c = view()
        for (x, y, s), d in ((l, 1), (r, -1)):
            if s:
                mitten(c, x, y, s, d, RED_M)
        return done(c)
    o['PUNGA0'] = fists((214, 158, 1.5), (106, 160, 1.5))
    o['PUNGB0'] = fists((196, 144, 1.6), (100, 166, 1.4))
    o['PUNGC0'] = fists((172, 118, 1.75), (98, 170, 1.4))
    o['PUNGD0'] = fists((158, 98, 1.6), (98, 172, 1.4))
    # snowballs by hand
    o['PISGA0'] = done(snow_hand(196, 152, 1.35))
    o['PISGB0'] = done(snow_hand(172, 128, 1.15, False, True))
    o['PISGC0'] = done(snow_hand(184, 162, 1.3, False))
    c = view()
    snow(c, 160, 92, 10)
    for i, (dx, dy, r) in enumerate(((-13, 6, 2), (12, 9, 2.4), (4, 16, 1.8), (-6, 17, 1.5))):
        snow(c, 160 + dx, 92 + dy, r)
    o['PISFA0'] = on_view(c)
    # candy cane
    o['SHTGA0'] = done(cane(-.16, 186, 170, 92))
    o['SHTGB0'] = done(cane(.10, 176, 166, 88, True))
    o['SHTGC0'] = done(cane(.62, 200, 168, 84))
    o['SHTGD0'] = done(cane(.30, 206, 172, 84))
    o['SHTFA0'] = on_view(magic(view(), 160, 90, 17, 5))
    o['SHTFB0'] = on_view(magic(view(), 160, 86, 32, 6))
    # tree lights
    o['CHGGA0'] = done(reel(0))
    o['CHGGB0'] = done(reel(1, 2))
    o['CHGFA0'] = on_view(magic(view(), 160, 106, 19, 7, 'bbc'))
    o['CHGFB0'] = on_view(magic(view(), 160, 104, 22, 8, 'bcb'))
    # box of presents
    o['MISGA0'] = done(gift_box(0, 6))
    o['MISGB0'] = done(gift_box(1, 12))
    for i, k in enumerate('ABCD'):
        o['MISF%s0' % k] = on_view(magic(view(), 160, 96 - i * 3, 17 + i * 6, 11 + i, 'ccs' if i < 2 else 'cs'))
    # leaf blower
    o['PLSGA0'] = done(blower())
    o['PLSGB0'] = done(blower(5))
    for i, k in enumerate('AB'):
        o['PLSF%s0' % k] = on_view(magic(view(), 160, 108, 20 + 3 * i, 21 + i, 'fsf'))
    # cookie cutter
    o['SAWGC0'] = done(cutter(0, 176, 126, 34))
    o['SAWGD0'] = done(cutter(.21, 176, 128, 34))
    o['SAWGA0'] = done(cutter(.1, 162, 106, 38))
    o['SAWGB0'] = done(cutter(.42, 163, 104, 38))
    return o


def items(w):
    o = {}
    R, G, B, Y = (210, 26, 30), (30, 138, 52), (44, 84, 224), (244, 196, 52)
    W_ = (250, 250, 252)
    def small(w_, h_, f):
        c = Canvas(w_, h_)
        f(c)
        c.outline()
        return bottom(crop(c.idx())[0])

    def f(c):
        snow(c, 6, 9, 4.6)
        bulb(c, 14, 8.6, 3, LAMP[0])
        bulb(c, 19.4, 9.4, 3, LAMP[3])
    o['CLIPA0'] = small(25, 15, f)

    def f(c):
        c.put(c.rect(2, 9, 34, 22), np.array([44., 84, 200]) * np.clip(1.1 - c.x / 80, .6, 1.1)[..., None])
        c.put(c.rect(2, 13, 34, 17), (250, 214, 90))
        for i in range(6):
            bulb(c, 5 + i * 5.2, 7 - (i % 2) * 1.6, 2.8, LAMP[i % 5])
    o['AMMOA0'] = small(37, 24, f)

    def f(c):
        for x, y in ((5, 9), (12, 5.4), (12.4, 11), (19.4, 9)):
            peppermint(c, x, y, 3.8, x)
    o['SHELA0'] = small(25, 16, f)

    def f(c):
        c.put(c.rect(4, 6, 30, 26) | c.disc(17, 26, 13, 1.4), np.array([190., 214, 240]))
        for i in range(13):
            peppermint(c, 7.6 + (i % 4) * 6.2 + (i // 4 % 2) * 1.6, 24 - (i // 4) * 5.2, 3.6, i)
        c.put(c.rect(4, 6, 6, 26), (240, 248, 255))
        c.put(c.rect(3, 2, 31, 7), np.array([206., 26, 32]) * np.clip(1.15 - c.x / 60, .6, 1.1)[..., None])
    o['SBOXA0'] = small(34, 29, f)
    o['ROCKA0'] = present(13, 11, G, Y)
    c = Canvas(48, 32)
    wrap_box(c, 1, 14, 17, 31, B, W_, bow=False)
    wrap_box(c, 31, 15, 47, 31, Y, R, bow=False)
    wrap_box(c, 16, 17, 32, 31, R, Y, bow=False)
    wrap_box(c, 9, 4, 24, 17, G, R)
    wrap_box(c, 25, 5, 39, 18, (150, 60, 200), Y)
    c.outline()
    o['BROKA0'] = bottom(crop(c.idx())[0])
    a = flake(6.4, (190, 222, 255))
    o['CELLA0'] = bottom(a)

    def f(c):
        c.put(c.rect(3, 6, 27, 25) | c.disc(15, 25, 12, 1.4), np.array([70., 110, 190]))
        c.put(c.rect(3, 6, 5, 25), (200, 226, 255))
        c.put(c.rect(2, 2, 28, 7), np.array([236., 240, 250]) * np.clip(1.1 - c.x / 70, .6, 1.1)[..., None])
    c = Canvas(31, 28)
    f(c)
    c.outline()
    a = c.idx()
    for x, y in ((4, 8), (14, 10), (8, 15), (17, 17)):
        over(a, flake(3.6, (226, 240, 255)), x, y)
    o['CELPA0'] = bottom(a)

    # toys on the floor
    def f(c):
        q = np.random.default_rng(6)
        for i in range(90):
            t = q.random() * 6.283
            X, Y_ = 17 + np.cos(t) * (12 + q.normal()), 12 + np.sin(t) * (8 + q.normal())
            c.tube([(X, Y_), (X + np.cos(t + 1.2) * 3.4, Y_ + np.sin(t + 1.2) * 3)], .9, (24, 90 + q.random() * 60, 38))
        for i in range(9):
            bulb(c, 17 + np.cos(i * .7) * 12, 12 + np.sin(i * .7) * 8, 2.2, LAMP[i % 5], True)
    o['MGUNA0'] = small(35, 25, f)
    o['LAUNA0'] = present(36, 24, R, Y, (255, 200, 196))

    def f(c):
        c.tube([(4, 10), (30, 13)], (6, 4), (238, 120, 24))
        c.ball(36, 14, 8, (238, 120, 24))
        c.ball(36, 14, 4, (50, 54, 66))
        c.tube([(29, 7), (35, 2.6), (41, 7)], 1.3, (40, 44, 54))
        c.ball(4.6, 10, 3.6, (40, 44, 60), ry=6)
    o['PLASA0'] = small(47, 25, f)

    def f(c):
        pts = [(18 + np.sin(i * np.pi / 5) * (15 if i % 2 == 0 else 8), 14 - np.cos(i * np.pi / 5) * (12.6 if i % 2 == 0 else 6.8)) for i in range(11)]
        c.tube([(x, y + 1.6) for x, y in pts], 1.7, (110, 118, 138))
        c.tube(pts, 1.6, (214, 222, 238))
        c.ball(18, 14, 3, (210, 30, 36))
        for i in range(0, 10, 2):
            c.tube([(18, 14), pts[i]], .7, (150, 158, 176))
        c.ball(18, 14, 3, (210, 30, 36))
    o['CSAWA0'] = small(37, 29, f)
    for i, k in enumerate('AB'):               # what the monsters throw
        o['MANF%s0' % k] = mid(snowball(3.8, 50 + i))
    o['STIMA0'] = mug(1.0, cream=True)
    o['MEDIA0'] = gingerbread(1.05)
    for i, k in enumerate('ABCD'):
        o['BON1%s0' % k] = mug(.78, shine=i + 1)
        o['BON2%s0' % k] = bell((-1.6, 0, 1.6, 0)[i])
        s = star(23, True, i % 2)
        o['SOUL%s0' % k] = (s, s.shape[1] // 2, s.shape[0] + 4 + (i % 2))
    for i, k in enumerate('AB'):
        o['ARM1%s0' % k] = jumper((30, 132, 50), (226, 40, 44), i)
        o['ARM2%s0' % k] = jumper((196, 24, 30), (40, 120, 230), i)
        o['BAR1%s0' % k] = barrel(i)
        o['BEXP%s0' % k] = barrel(2 + i)
        o['POL6%s0' % k] = cane_pole()
        o['TRE2%s0' % k] = pine(96, 122, 3, i + 1, True)
        o['BAL1%s0' % k] = mid(snowball(6.4, i))
        o['PLSS%s0' % k] = mid(flake(8, rot=i * .5))
    o['PSTRA0'] = fruitcake()
    o['BPAKA0'] = sack()
    a = stocking()
    o['GOR4A0'] = (a, a.shape[1] // 2, 84)
    o['TRE1A0'] = pine(44, 58, 5)
    o['SMITA0'] = pine(50, 66, 8, 1)
    a = snow_pile(48, 11, 1, 6)
    o['POL5A0'] = bottom(crop(a)[0])
    c = Canvas(44, 16)
    q = np.random.default_rng(2)
    for i in range(14):
        c.ball(6 + q.random() * 32, 10 + q.random() * 4, 2.6, [(220, 30, 34), (40, 170, 60), (250, 246, 246), (244, 196, 52), (90, 120, 240)][i % 5])
    c.tube([(8, 13), (30, 6), (34, 6), (36, 9)], 1.6, stripe=(*CANDY, 5))
    c.outline()
    o['POL5A0'] = bottom(crop(c.idx())[0])
    for i, k in enumerate('CDE'):
        o['BAL1%s0' % k] = mid(burst(26 + 9 * i, 26 + 9 * i, .1 + .42 * i, 20 + i, False))
        o['BAL7%s0' % k] = mid(splat(26 + 9 * i, .2 + .4 * i, 30 + i, [(96, 176, 60), (150, 210, 90), (60, 130, 40)]))
        o['BLUD%s0' % 'CBA'[i]] = mid(burst(7 + 4 * i, 7 + 4 * i, .4, 40 + i, i > 0))
    for rot, k in (('1', 0), ('2A8', 1), ('3A7', 1), ('4A6', 1), ('5', 2)):
        o['BAL7A' + rot] = mid(sprout(7.5, k))
        o['BAL7B' + rot.replace('A', 'B')] = mid(sprout(7.5, k + 2))
    for k in 'ABCDE':
        i = 'ABCDE'.index(k)
        o['PLSE%s0' % k] = mid(burst(18 + 5 * i, 18 + 5 * i, .15 + .2 * i, 60 + i, False))
        if k in 'ABCD':
            o['PUFF%s0' % k] = mid(burst(5 + 3 * i, 5 + 3 * i, .3 + .15 * i, 70 + i, False))
    for rot in ('1', '5', '6A4', '7A3', '8A2'):
        k = present(14, 12, (44, 84, 224), (250, 250, 252)) if rot in ('6A4', '7A3', '8A2') else present(14, 12, (210, 26, 30), (244, 196, 52))
        o['MISLA' + rot] = mid(k[0])
    for n in ('MISLB0', 'MISLC0', 'MISLD0', 'BEXPC0', 'BEXPD0', 'BEXPE0'):
        a, lo, to = w.pic(n)
        o[n] = (confetti(a, 9) if n[4] != 'B' else a, lo, to)
    # striped pillars
    for n in ('COL1A0', 'COL2A0', 'COL3A0'):
        a, lo, to = w.pic(n)
        y, x = np.mgrid[0:a.shape[0], 0:a.shape[1]]
        k = ((x + y) // 7) % 2 == 0
        o[n] = (tint(tint(a, (220, 26, 30), .2, k), (252, 248, 250), .2, ~k), lo, to)
    # the player seen from outside is never shown in this game
    pile = bottom(snow_pile(40, 12, 11, 4))
    for i in range(23):
        o['PLAY%c0' % (65 + i)] = pile
    return o


def torch(a, green):
    """The lamp holders were small demon heads: a bauble with a bow goes over them."""
    a = a.copy()
    c = Canvas(21, 19 if green else 13)
    if green:
        c.ball(10.5, 11, 7, (206, 28, 34))
    else:
        c.ball(10.5, 6.5, 5.4, (30, 136, 52))
    for d in (-1, 1):
        c.ball(10.5 + d * 6, 4.6, 4.2, (240, 190, 40), ry=3)
        c.put(c.disc(10.5 + d * 6.3, 4.8, 1.8, 1.1), (120, 80, 8))
    c.ball(10.5, 4.8, 2, (246, 196, 44))
    c.outline()
    b = c.idx()
    # the holder is widest where the face is, a little below the flame
    w = [(row >= 0).sum() for row in a]
    y = 50 if green else 34 + int(np.argmax(w[34:50]))
    x = int(round(np.where(a[y] >= 0)[0].mean()))
    over(a, b, x - 10, y - 6)
    return a


def barrel(k):
    """The exploding barrel is a big present that cannot wait."""
    c = Canvas(34, 42)
    s = (0, .8, 2.2, 3.4)[k]
    wrap_box(c, 5 - s, 9 - s, 29 + s, 40, (206, 26, 34), (246, 200, 56), (255, 180, 180), top=.2)
    if k >= 2:
        for i in range(9):
            a = i * .7 + k
            c.tube([(17, 22), (17 + np.cos(a) * (12 + 4 * k), 22 + np.sin(a) * (12 + 4 * k))], .9, (255, 236, 130))
        c.ball(17, 22, 4 * k, (255, 240, 150), amb=.8)
    c.outline()
    return bottom(crop(c.idx())[0])

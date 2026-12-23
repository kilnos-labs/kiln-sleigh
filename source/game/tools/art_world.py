"""Walls, floors, sky, title, menus and the status bar."""
import numpy as np
from artlib import *
from art_items import CANDY, wrap_box, pine, tint, star, bauble
from art_monsters import hat_for, is_red, sweater

rng = np.random.default_rng


def shade(base, L, lo=.45, hi=1.2):
    """Colour a pattern with the light and shade of an old texture."""
    k = np.clip(L / max(30., np.percentile(L, 80)), 0, 1.3)
    return np.asarray(base, float) * (lo + (hi - lo) * k / 1.3)[..., None]


# ---- floors ---------------------------------------------------------------

def snow_flat(seed, prints=0, ice=0):
    n = noise(64, 64, 16, seed) * .6 + noise(64, 64, 6, seed + 1) * .3 + rng(seed).random((64, 64)) * .1
    v = np.clip((n - .3) * 1.6, 0, 1)[..., None]
    c = np.array([176., 198, 232]) * (1 - v) + np.array([246., 250, 255]) * v
    if ice:
        c = np.array([120., 168, 226]) * (1 - v) + np.array([206., 232, 255]) * v
        r = rng(seed)
        for _ in range(7):
            x, y = r.integers(0, 64, 2)
            dx, dy = (1, 1) if r.random() < .5 else (1, -1)
            for i in range(r.integers(10, 26)):
                c[(y + i * dy) % 64, (x + i * dx + (i // 5) % 2) % 64] = (240, 250, 255)
    if prints:
        for i, (x, y) in enumerate(((14, 8), (24, 24), (14, 40), (24, 56))):
            yy, xx = np.mgrid[0:64, 0:64]
            for oy, rx, ry in ((0, 3, 4.4), (6.4, 2.3, 2)):
                q = ((xx - x) / rx) ** 2 + ((yy - y - oy) / ry) ** 2
                c[q < 1] = (150, 174, 214)
                c[(q >= 1) & (q < 1.7) & (yy < y + oy)] = (252, 254, 255)
    return quant(c)


def gift_top(paper, ribbon, dots):
    c = Canvas(64, 64)
    c.put(c.rect(0, 0, 64, 64), np.asarray(paper, float))
    u, v = c.x / 8, c.y / 8
    m = (((u + .5 * (np.floor(v) % 2)) % 1 - .5) ** 2 + (v % 1 - .5) ** 2) < .05
    c.put(m, dots)
    for a in (c.x, c.y):
        c.put(abs(a - 32) < 5, np.array(ribbon, float) * np.clip(1.15 - abs(a - 30) / 9, .5, 1.1)[..., None])
    for d, e in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        c.ball(32 + d * 7, 32 + e * 5, 7.5, ribbon, ry=5)
    c.ball(32, 32, 4.4, ribbon)
    return c.idx()


def knit_flat(A, B, C):
    y, x = np.mgrid[0:64, 0:64]
    c = np.broadcast_to(np.array(A, float), (64, 64, 3)).copy()
    r = y % 16
    c[(r >= 7) & (r < 10)] = B
    c[((r == 5) | (r == 11)) & (x % 4 < 2)] = C
    c[(r == 1) & (x % 8 < 2)] = C
    c *= (.86 + .14 * ((x + y) % 2))[..., None]
    return quant(c)


def cocoa(k):
    n = (noise(64, 64, 10, 5) + np.roll(noise(64, 64, 8, 6), k * 5, 0)) / 2
    c = np.array([70., 34, 14]) + np.clip(n - .3, 0, 1)[..., None] * np.array([110., 70, 40])
    yy, xx = np.mgrid[0:64, 0:64]
    for i, (x, y) in enumerate(((12, 14), (44, 10), (28, 36), (54, 44), (8, 52))):
        x, y = x + [0, 1, 0][k], y + [0, 0, 1][(k + i) % 3]
        a, b = abs(xx - x), abs(yy - y)
        m = (np.maximum(a, b) < 4.6) & (a + b < 7.6)
        c[m] = (250, 244, 238)
        c[m & (yy - y > 2)] = (206, 186, 172)
        c[~m & (np.maximum(a, b - .5) < 5.6) & (a + b < 9.4)] *= .7
    return quant(c)


# ---- walls ----------------------------------------------------------------

def snow_cap(a, depth=13, seed=1, icicles=True, dust=True):
    """Snow along the top edge, icicles under it, a little snow on ledges."""
    a = a.copy()
    h, w = a.shape
    r = rng(seed)
    n = noise(1, w, 9, seed)[0] * .7 + noise(1, w, 4, seed + 9)[0] * .3
    d = (depth * (.55 + .8 * n)).astype(int)
    y = np.arange(h)[:, None]
    m = (y < d[None]) & (a >= 0)
    t = np.clip(y / np.maximum(d, 1)[None], 0, 1)[..., None]
    c = np.array([252., 254, 255]) * (1 - t ** 2) + np.array([164., 190, 230]) * t ** 2
    a[m] = quant(np.broadcast_to(c, (h, w, 3)))[m]
    if icicles:
        for _ in range(max(2, w // 11)):
            x, L = int(r.integers(1, w - 1)), int(r.integers(5, 14))
            y0 = d[x]
            for i in range(L):
                if y0 + i >= h:
                    break
                a[y0 + i, x] = quant(np.array([[226., 240, 255]]) * (1 - i / L * .25))[0]
                if i < L * .45:
                    a[y0 + i, x - 1] = quant(np.array([[170., 200, 240]]))[0]
    if dust:
        L = lum(a)
        e = (L[1:] - L[:-1])                    # bright edge below a dark line: a ledge
        led = np.zeros((h, w), bool)
        led[1:] = (e > 22) & (r.random((h - 1, w)) < .55)
        led[:d.min() + 2] = False
        a[led & (a >= 0)] = quant(np.array([[232., 240, 252]]))[0]
        k = (r.random((h, w)) < .012) & (a >= 0)
        a[k] = quant(np.array([[240., 246, 255]]))[0]
    return a


LAMPS = [(255, 60, 50), (255, 214, 70), (70, 220, 90), (90, 140, 255), (255, 110, 220)]


def lights(a, phase, y0=16, sag=11, span=64):
    """String of lights; two pictures that blink."""
    h, w = a.shape
    c = Canvas(w, 48)
    n = max(1, w // span)
    s = w / n
    f = lambda x: 6 + 4 * sag / s ** 2 * ((x % s) * (s - x % s))
    X = np.linspace(0, w, w * 2 + 1)
    c.tube([(x, f(x) if x % s else 6) for x in X], .8, (24, 60, 30))
    k = max(4, int(s // 9))
    glow = []
    for i in range(n * k):
        x = (i + .5) * s / k
        y = f(x) + 3
        col = np.array(LAMPS[i % 5], float)
        on = i % 2 == phase
        c.put(c.rect(x - .8, y - 3, x + .8, y - 1), (20, 50, 26))
        if on:
            c.ball(x, y + .6, 2.3, np.minimum(col + 40, 255), ry=3.1, amb=.8)
            glow.append((x, y + .6 + y0 - 4, col))
        else:
            c.ball(x, y + .6, 2, col * .5, ry=2.8, shine=.3)
    b = rgb_of(a)
    yy, xx = np.mgrid[0:h, 0:w]
    for x, y, col in glow:
        dx = (xx - x + w / 2) % w - w / 2
        q = np.exp(-(dx ** 2 + (yy - y) ** 2) / 46)[..., None]
        b = b + col * q * .42
    o = a.copy()
    m = (np.abs(b - rgb_of(a)).sum(-1) > 16) & (a >= 0)
    o[m] = quant(b)[m]
    over(o, c.idx(), 0, y0 - 4)
    return o


def gifts(w, h, sizes, seed):
    """Crates become presents."""
    c = Canvas(w, h)
    pal = [((206, 26, 32), (248, 202, 60), (255, 196, 190)), ((30, 128, 52), (230, 36, 40), (150, 226, 160)), ((44, 84, 220), (250, 250, 252), (170, 200, 255)),
           ((246, 240, 244), (214, 28, 34), (240, 120, 120)), ((240, 190, 50), (30, 130, 56), (255, 236, 160)), ((150, 60, 200), (250, 220, 90), (220, 170, 255))]
    for i, (x0, y0, x1, y1) in enumerate(sizes):
        p, r, d = pal[(i + seed) % len(pal)]
        sh = (1.08 - .16 * (c.x - x0) / (x1 - x0) - .22 * (c.y - y0) / (y1 - y0))[..., None]
        m = c.rect(x0, y0, x1, y1)
        c.put(m, np.array(p, float) * sh)
        k = 9
        u, v = (c.x - x0) / k, (c.y - y0) / k
        if (i + seed) % 3 == 1:
            c.put(m & (((c.x - x0 + c.y - y0) / k) % 1 < .3), np.array(d, float) * sh)
        else:
            c.put(m & ((((u + .5 * (np.floor(v) % 2)) % 1 - .5) ** 2 + (v % 1 - .5) ** 2) < .055), np.array(d, float) * sh)
        cx, cy, rw = (x0 + x1) / 2, (y0 + y1) / 2, max(3, (x1 - x0) * .07)
        R = np.array(r, float)
        c.put(m & (abs(c.x - cx) < rw), R * np.clip(1.15 - abs(c.x - cx + 1) / rw * .5, .4, 1.1)[..., None])
        c.put(m & (abs(c.y - cy) < rw), R * np.clip(1.15 - abs(c.y - cy + 1) / rw * .5, .4, 1.1)[..., None])
        s = min(x1 - x0, y1 - y0) * .13
        for q in (-1, 1):
            c.ball(cx + q * s * 1.15, cy - s * .3, s * 1.15, r, ry=s * .8, mask=m)
            c.put(m & c.disc(cx + q * s * 1.2, cy - s * .3, s * .5, s * .3), R * .4)
            c.tube([(cx, cy), (cx + q * s, cy + s * 1.7)], s * .3, r)
        c.ball(cx, cy, s * .55, r, mask=m)
        e = m & ~c.rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1)
        c.put(e, np.array(p, float) * .35)
    return c.idx(0)


def ice_blocks(a):
    L = lum(a)
    k = np.clip(L / np.percentile(L, 92), 0, 1.15)[..., None]
    return quant_night(np.array([24., 40, 110]) * (1 - np.minimum(k, 1)) + np.array([205., 220, 255]) * k)


def snowman(a):
    """The face on the stone becomes a snowman."""
    c = Canvas(128, 128)
    snow(c, 64, 98, 34, 28)
    snow(c, 64, 56, 25)
    for d in (-1, 1):
        c.ball(64 + d * 9, 50, 3.4, (40, 36, 44))
        c.tube([(64 + d * 30, 88), (64 + d * 50, 70), (64 + d * 56, 72)], 1.6, (90, 56, 30))
    c.tube([(64, 56), (80, 60)], (3.6, .8), (250, 130, 30))
    for i in range(7):
        t = (i - 3) / 3
        c.ball(64 + t * 11, 68 - abs(t) ** 2 * 3.4, 1.7, (40, 36, 44))
    for y in (88, 99, 110):
        c.ball(64, y, 2.6, (40, 36, 44))
    c.tube([(42, 74), (64, 79), (86, 74)], 4.4, stripe=((210, 26, 32), (34, 140, 56), 12))
    c.tube([(82, 77), (88, 96)], 4, stripe=((210, 26, 32), (34, 140, 56), 12))
    c.outline((60, 84, 130), 1)
    a = a.copy()
    over(a, c.idx(), 0, 0)
    p, hx, hy = hat_for(40, 1)
    over(a, p, 64 - hx, 37 - hy)
    return a


def wreath(a, r=36):
    c = Canvas(128, 128)
    q = rng(3)
    for i in range(170):
        t = q.random() * 6.283
        d = r + q.normal() * 5
        x, y = 64 + np.cos(t) * d, 62 + np.sin(t) * d
        b = t + 1.2 + q.normal() * .6
        c.tube([(x, y), (x + np.cos(b) * 8, y + np.sin(b) * 8)], 1.6, (24 + q.random() * 24, 104 + q.random() * 60, 40))
    for i in range(11):
        t = i * 6.283 / 11
        c.ball(64 + np.cos(t) * r, 62 + np.sin(t) * r, 3.6, [(224, 28, 32), (246, 196, 50), (90, 130, 250)][i % 3])
    for d in (-1, 1):
        c.ball(64 + d * 11, 98, 11, (214, 24, 30), ry=7)
        c.tube([(64, 98), (64 + d * 12, 116)], 3.6, (200, 22, 28))
    c.ball(64, 98, 5, (224, 30, 34))
    c.outline()
    a = a.copy()
    over(a, c.idx(), 0, 0)
    return a


def paper(w, h, A, B, kind):
    y, x = np.mgrid[0:h, 0:w]
    c = np.broadcast_to(np.array(A, float), (h, w, 3)).copy()
    c *= (.9 + .1 * noise(h, w, 16, 4))[..., None]
    out = quant(c)
    if kind == 'flakes':
        from art_items import flake
        for i in range(2):
            for j in range(w // 32):
                over(out, flake(7 if (i + j) % 2 else 10, B, .3 * j), j * 32 + (16 if i % 2 else 2), 8 + i * 64)
                over(out, flake(10 if (i + j) % 2 else 6, B, .2), j * 32 + (2 if i % 2 else 14), 40 + i * 64)
    else:
        m = ((x + y) // 12) % 2 == 0
        out[m] = quant(np.broadcast_to(np.array(B, float), (h, w, 3)))[m]
    return out


def knit_wall(w, h):
    y, x = np.mgrid[0:h, 0:w]
    c = np.broadcast_to(np.array((190., 24, 30)), (h, w, 3)).copy()
    r = y % 32
    zig = abs((x % 16) - 8)
    c[(r >= 6 + zig // 2) & (r < 10 + zig // 2)] = (246, 246, 250)
    c[(r >= 20) & (r < 24)] = (28, 124, 48)
    c[((r == 18) | (r == 25)) & (x % 4 < 2)] = (246, 246, 250)
    c *= (.78 + .22 * (((x + y) % 3) > 0))[..., None]
    return quant(c)


def fall_of(col, hi, k):
    y, x = np.mgrid[0:128, 0:64]
    n = noise(128, 64, 7, 21)
    s = noise(1, 64, 3, 5)[0][None]
    v = np.clip(np.roll(n, k * 16, 0) * .6 + s * .6 - .2, 0, 1)[..., None]
    return quant(np.array(col, float) * (1 - v) + np.array(hi, float) * v)


def walls(name, a, tex):
    """The plain Christmas version of a wall texture."""
    h, w = a.shape
    if name in ('CRATE1', 'CRATE2', 'CRATE3'):
        i = int(name[5])
        return gifts(64, 128, [(0, 0, 64, 64), (0, 64, 64, 128)], i * 2 - 2)
    if name in ('CRATWIDE', 'CRAWHBP'):
        return gifts(128, 128, [(0, 0, 128, 64), (0, 64, 128, 128)], 1 if name == 'CRATWIDE' else 4)
    if name == 'CRATELIT':
        return gifts(64, 128, [(0, 0, 32, 32), (32, 0, 64, 32), (0, 32, 32, 64), (32, 32, 64, 64), (0, 64, 64, 128)], 2)
    if name == 'CRATINY':
        return gifts(64, 16, [(i * 16, 0, i * 16 + 16, 16) for i in range(4)], 1)
    if name in ('GSTONE1', 'GSTONE2', 'MARBLE1', 'MARBLE2'):
        return ice_blocks(tex('GSTONE1' if name == 'GSTONE2' else name))
    if name == 'MARBFAC3':
        return snowman(ice_blocks(tex('MARBLE1')))
    if name == 'MARBFAC2':
        return wreath(ice_blocks(tex('MARBLE1')))
    if name in ('SK_LEFT', 'SK_RIGHT', 'SLOPPY1', 'SLOPPY2'):
        return paper(64, 128, (30, 126, 50), (240, 244, 250), 'flakes')
    if name == 'SKIN2':
        return knit_wall(128, 128)
    if name == 'SKINTEK1':
        return paper(256, 128, (190, 24, 30), (250, 248, 250), 'flakes')
    if name == 'SP_HOT1':                      # chimney bricks with snow on the joints
        L = lum(a)
        o = quant(np.array([176., 60, 46]) * np.clip(L / 26, .3, 1.35)[..., None])
        d = L < 7
        o[d] = quant(np.broadcast_to(np.array([206., 214, 230]), a.shape + (3,)))[d]
        return o
    if name == 'WFALL1':
        return fall_of((90, 140, 210), (236, 246, 255), 0)
    if name == 'SFALL1':
        return fall_of((74, 36, 14), (170, 110, 66), 0)
    if name == 'NUKE24':
        return snow_cap(a[::-1], 9, 7, False, False)[::-1]
    if name == 'NUKEDGE1':
        return snow_cap(a[::-1], 16, 7, False, False)[::-1]
    if name in ('A-CAMO4', 'BROVINE', 'CEILVINE'):
        r = rng(8)
        o = a.copy()
        L = lum(a)
        g = (a >= 0) & (rgb_of(a)[..., 1] > rgb_of(a)[..., 0] * 1.05)
        o[g & (L > np.percentile(L[g], 78))] = quant(np.array([[236., 244, 255]]))[0]
        return o
    if name == 'FIREBLU1':
        return paper(128, 128, (30, 60, 170), (240, 246, 255), 'flakes')
    if name in ('BIGDOOR2', 'BIGDOOR4', 'BIGDOOR3', 'BIGDOOR6'):
        if name == 'BIGDOOR6':                 # there was a skull
            a = a.copy()
            b = bauble(12, (246, 196, 50))
            over(a, b, 64 - b.shape[1] // 2, 60 - b.shape[0] // 2)
        return wreath(a, 30) if h == 128 else np.asarray(wreath(np.pad(a, ((0, 128 - h), (0, 0)), constant_values=-1), 28))[:h]
    if name == 'DOOR3':
        o = a.copy()
        b = wreath(np.full((128, 128), -1, np.int16), 24)
        b, _, _ = crop_(b)
        over(o, b, 32 - b.shape[1] // 2, 6)
        return o
    if name == 'GRAYTALL':                     # the red streak becomes a candy stripe
        m = is_red(a) | ((rgb_of(a)[..., 0] > rgb_of(a)[..., 1] * 1.5) & (a >= 0))
        y, x = np.mgrid[0:h, 0:w]
        c = np.where((((x + y) // 5) % 2 == 0)[..., None], np.array([214., 26, 30]), np.array([246., 244, 248]))
        o = a.copy()
        k = np.zeros_like(m)
        k[:, np.where(m.mean(0) > .5)[0]] = True
        o[k] = quant(c)[k]
        return o
    if name in ('AQMETL14', 'SUPPORT3', 'LITERED'):
        y, x = np.mgrid[0:h, 0:w]
        k = ((x + y) // 8) % 2 == 0
        return tint(tint(a, (214, 26, 30), .3, k), (250, 248, 250), .3, ~k)
    return a


def crop_(a):
    from artlib import crop
    return crop(a)


# ---- sky ------------------------------------------------------------------

def sky():
    c = Canvas(256, 128)
    t = np.clip(c.y / 118, 0, 1)[..., None]
    col = np.array([8., 12, 44]) * (1 - t) + np.array([58., 84, 160]) * t
    c.put(c.rect(0, 0, 256, 128), col)
    # northern lights
    for k, (g, y0) in enumerate((((60, 220, 140), 34), ((70, 160, 230), 52))):
        yy = y0 + 9 * np.sin(c.x * 2 * np.pi / 128 + k) + 5 * np.sin(c.x * 2 * np.pi / 64 + 2 * k)
        d = c.y - yy
        v = np.where(d > 0, np.exp(-d / 5), np.exp(d / 17)) * (.55 + .45 * np.sin(c.x * 2 * np.pi / 8) ** 2) * .42
        c.px[..., :3] += np.array(g, float) * v[..., None] * (0 if k else 1)
        if k == 0:
            glow = v
    rgb, _ = c.down()
    a = quant_night(rgb)
    g = glow.reshape(128, SS, 256, SS).mean((1, 3))
    d = np.tile(np.array([[1, 9, 3, 11], [13, 5, 15, 7], [4, 12, 2, 10], [16, 8, 14, 6]]) / 17., (32, 64)) * .55
    gr = quant(np.stack([20 + 40 * g, 70 + 260 * g, 60 + 110 * g], -1))
    a = np.where(g > d, gr, a)
    r = rng(12)
    for _ in range(150):
        x, y = int(r.integers(0, 256)), int(r.integers(0, 92))
        a[y, x] = quant(np.array([[150., 170, 220]] if r.random() < .6 else [[250., 250, 255]]))[0]
    c = Canvas(256, 128)
    c.ball(188, 30, 13, (250, 244, 214), shine=.1, amb=.75)
    for x, y, q in ((184, 26, 2.6), (192, 33, 3.4), (187, 37, 1.6)):
        c.put(c.disc(x, y, q), (222, 212, 176))
    # snowy hills, they repeat every 256
    for k, (base, amp, col0) in enumerate(((92, 9, (120, 146, 200)), (104, 7, (176, 198, 236)))):
        y = base + amp * np.sin(c.x * 2 * np.pi / 128 + k * 2) + amp * .5 * np.sin(c.x * 2 * np.pi / 64 + k)
        d = np.clip((c.y - y) / 26, 0, 1)[..., None]
        c.put(c.y > y, np.array(col0, float) * (1.12 - .4 * d))
    over(a, c.idx(), 0, 0)
    for i in range(16):
        s = int(r.integers(14, 30))
        p, _, _ = pine(int(s * .62), s, i, 0)
        d = p.copy()
        m = d >= 0
        d[m] = quant(rgb_of(d) * .55 + np.array([14., 22, 52]))[m]
        x = int(i * 16 + r.integers(-5, 5))
        y = int(108 + 6 * np.sin(x * 2 * np.pi / 128 + 2)) - s
        for o in (0, 256, -256):
            over(a, d, x + o, y)
    return a


# ---- title, menus, status bar ---------------------------------------------

def scene(w=320, h=200, seed=5, dark=0):
    """Night in the snow: background of the title and the other pages."""
    c = Canvas(w, h)
    t = np.clip(c.y / (h * .8), 0, 1)[..., None]
    c.put(c.rect(0, 0, w, h), np.array([6., 10, 38]) * (1 - t) + np.array([52., 76, 150]) * t)
    q = np.hypot(c.x - 291, c.y - 32)
    c.px[..., :3] += np.array([90., 90, 100]) * np.exp(-q / 24)[..., None]
    rgb, _ = c.down()
    night = quant_night(rgb)
    c.px[:] = 0
    c.ball(291, 32, 21, (252, 246, 216), shine=.1, amb=.78)
    for x, y, r_ in ((284, 25, 4), (298, 38, 5.4), (287, 44, 2.6), (301, 24, 2)):
        c.put(c.disc(x, y, r_), (226, 216, 180))
    for k, (b, am, col) in enumerate(((140, 9, (96, 122, 184)), (156, 8, (160, 184, 228)), (174, 5, (226, 236, 252)))):
        y = b + am * np.sin(c.x / 46 + k * 2.2) + am * .4 * np.sin(c.x / 17 + k)
        d = np.clip((c.y - y) / 34, 0, 1)[..., None]
        c.put(c.y > y, np.array(col, float) * (1.08 - .42 * d))
    a = c.idx()
    a = np.where(a < 0, night, a)
    r = rng(seed)
    for _ in range(130):
        x, y = int(r.integers(0, w)), int(r.integers(0, 118))
        if np.hypot(x - 291, y - 32) > 24:
            a[y, x] = quant(np.array([[170., 186, 230]]))[0]
    for i, (x, y, s) in enumerate(((12, 150, 40), (40, 146, 30), (112, 152, 34), (178, 150, 28), (214, 152, 40), (298, 150, 44), (150, 148, 22))):
        p, px, py = pine(int(s * .64), s, i + 40)
        over(a, p, x - px, y - py)
    return a


def flakes(a, n, seed):
    r = rng(seed)
    h, w = a.shape
    white, pale = quant(np.array([[252., 252, 255], [196., 212, 240]]))
    for _ in range(n):
        x, y, s = int(r.integers(1, w - 2)), int(r.integers(1, h - 2)), r.random()
        a[y, x] = white
        if s > .5:
            a[y, x + 1] = a[y + 1, x] = pale if s < .8 else white
        if s > .8:
            a[y + 1, x + 1] = white
    return a


def sleigh(s=1.):
    """Small dark sleigh with two reindeer, for the moon."""
    c = Canvas(int(76 * s), int(26 * s))
    K = (22, 18, 40)
    t = lambda p, r: c.tube([(x * s, y * s) for x, y in p], r * s, K)
    t([(50, 20), (54, 23), (70, 23), (74, 20)], .8)
    c.put(c.poly([(52 * s, 11 * s), (56 * s, 14 * s), (64 * s, 13 * s), (71 * s, 7 * s), (73 * s, 9 * s), (70 * s, 20 * s), (54 * s, 20 * s)]), K)
    c.put(c.disc(61 * s, 8 * s, 3.4 * s, 4 * s) | c.disc(61 * s, 3.6 * s, 2.2 * s) | c.disc(68 * s, 7 * s, 4 * s, 4.4 * s), K)
    t([(52, 13), (20, 11), (6, 10)], .4)
    for x in (30, 8):
        c.put(c.disc((x + 4) * s, 13 * s, 6 * s, 2.8 * s), K)
        t([(x - 1, 12), (x - 4, 7)], 1.3)
        t([(x - 4, 7), (x - 7.4, 8.2)], 1.2)
        t([(x - 3.4, 6), (x - 2, 2), (x - 4, 0.6)], .5)
        t([(x - 2.4, 3), (x + .4, 1.4)], .5)
        for dx, e in ((0, -4), (2, -1), (7, 3), (9, 6)):
            t([(x + dx, 14), (x + dx + e * .7, 18), (x + dx + e, 21)], .7)
    return c.idx(.4)


def blit(a, src, x, y, k=1):
    """Scale up by whole numbers and lay on."""
    over(a, src.repeat(k, 0).repeat(k, 1), x, y)


def logo():
    a = lettering('SLEIGH', 40, 12.5, fill_candy, (60, 0, 8), snow=5.5, gap=2.4)
    b = lettering('THE', 13, 4.6, fill_flat((250, 210, 80)), (60, 26, 0), gap=1.6)
    d = lettering('DEMONS', 34, 10.6, fill_flat((34, 158, 62)), (0, 34, 12), snow=4.6, gap=2)
    return a.idx(), b.idx(), d.idx()


def title(sprites, with_logo=True):
    a = scene()
    over(a, sleigh(.68), 264, 24)
    p, px, py = pine(92, 126, 3, 1, True)
    over(a, p, 44 - px, 192 - py)
    from art_items import present
    for x, y, g in ((18, 194, present(24, 18, (206, 26, 32), (248, 202, 60), (255, 190, 190))), (70, 196, present(20, 15, (44, 84, 220), (250, 250, 252))), (46, 198, present(17, 13, (240, 190, 50), (200, 30, 34)))):
        over(a, g[0], x - g[1], y - g[2])
    for n, x, y, k in (('BOSSE1', 262, 198, 1), ('TROOE1', 214, 194, 1), ('POSSE1', 178, 196, 1), ('SARGF1', 300, 190, 1), ('SPOSE1', 142, 197, 1)):
        s, lo, to = sprites[n]
        over(a, s, x - lo, y - to)
    if not with_logo:
        return a
    s, t, d = logo()
    over(a, s, 160 - s.shape[1] // 2 - 16, 3)
    over(a, t, 160 - t.shape[1] // 2 - 14, 52)
    over(a, d, 160 - d.shape[1] // 2 - 6, 66)
    return a


def touch_map():
    """Small plan of the printer's touch screen."""
    c = Canvas(150, 74)
    G, R, B, D, W_ = (30, 120, 50), (196, 30, 34), (50, 84, 170), (70, 74, 90), (244, 246, 255)
    z = [((0, 0, 30, 14), D, 'MENU'), ((31, 0, 119, 32), G, 'WALK'), ((120, 0, 150, 14), R, 'EXIT'), ((0, 15, 30, 60), B, 'TURN'), ((120, 15, 150, 60), B, 'TURN'),
         ((31, 33, 119, 60), R, 'THROW'), ((0, 61, 74, 74), D, 'NEXT TOY'), ((75, 61, 150, 74), D, 'OPEN DOOR')]
    for (x0, y0, x1, y1), col, _ in z:
        c.put(c.rect(x0, y0, x1, y1), col)
    a = c.idx()
    for (x0, y0, x1, y1), _, s in z:
        ls = [small_letter(k, 4) for k in s]
        w = sum(q.shape[1] for q in ls)
        x = (x0 + x1 - w) // 2
        for q in ls:
            over(a, q, x, (y0 + y1) // 2 - 5)
            x += q.shape[1]
    return a


def lobby(sprites):
    """Around the QR code; the white square is drawn by the program."""
    b = scene(seed=33)
    for x, y, k in ((200, 172, 'TROOE1'), (296, 172, 'SARGF1'), (248, 172, 'POSSE1')):
        s, lo, to = sprites[k]
        over(b, s, x - lo, y - to)
    a = b
    y = 22
    for s, size, pen, f, sn in (('SCAN ME', 19, 6, fill_candy, 2.6), ('TO PLAY', 13, 4.2, fill_flat((40, 170, 70)), 1.6)):
        p = lettering(s, size, pen, f, (30, 0, 8), snow=sn, gap=1.2).idx()
        over(a, p, 241 - p.shape[1] // 2, y)
        y += p.shape[0] - 2
    for s in ('PHONE ON THE SAME', 'WI-FI AS THE PRINTER'):
        w = sum(small_letter(c).shape[1] for c in s)
        x = 241 - w // 2
        for c in s:
            q = small_letter(c, 4)
            over(a, q, x, y)
            x += q.shape[1]
        y += 11
    # darker below, for the address and the touch field
    d = rgb_of(a[157:])
    a[157:] = quant(d * .35)
    return a


def touch_field():
    c = Canvas(226, 30)
    c.put(c.rect(0, 0, 226, 30), (250, 250, 255))
    c.put(c.rect(1.5, 1.5, 224.5, 28.5), (30, 120, 50))
    a = c.idx()
    p = lettering('PLAY WITH THE TOUCH SCREEN', 8, 2.1, fill_flat((255, 255, 255)), (6, 40, 14), gap=.9, pad=1).idx(.45)
    over(a, p, 113 - p.shape[1] // 2, 15 - p.shape[0] // 2)
    return a


def small_logo():
    """Menu header, 2 lines, about 170 x 56."""
    s = lettering('SLEIGH', 22, 7, fill_candy, (60, 0, 8), snow=3.2, gap=1.6).idx()
    d = lettering('THE DEMONS', 14, 4.6, fill_flat((40, 170, 70)), (0, 34, 12), snow=2, gap=1.2).idx()
    w = max(s.shape[1], d.shape[1])
    a = np.full((s.shape[0] + d.shape[0] - 4, w), -1, np.int16)
    over(a, s, (w - s.shape[1]) // 2, 0)
    over(a, d, (w - d.shape[1]) // 2, s.shape[0] - 4)
    return a


def label(s, size=10, pen=3.1, col=(222, 26, 32), cap=1.2):
    return lettering(s, size, pen, fill_flat(col), (32, 4, 10), snow=cap, gap=1, pad=1).idx()


def page(lines, sprites=None, seed=9):
    """Full page of text over the night scene. lines: (y, text, size, colour)"""
    a = scene(seed=seed)
    d = rgb_of(a) * .42
    a = quant(d)
    for y, s, size, col in lines:
        p = lettering(s, size, max(1.25, size * .2), fill_flat(col), (4, 8, 24), gap=1, pad=2, snow=size * .12 if size > 11 else 0).idx(.42)
        over(a, p, 160 - p.shape[1] // 2, y)
    return a


def face(a, name):
    """Status bar face with a hat; the colder the worse."""
    a = a.copy()
    lvl = int(name[-2]) if name[-2:].isdigit() and name.startswith(('STFST', 'STFTL', 'STFTR')) else int(name[-1]) if name[-1].isdigit() and not name.startswith('STFGOD') else 0
    if name == 'STFDEAD0':
        lvl = 5
    m = is_red(a)
    c = rgb_of(a)
    c[m] = np.array([200., 222, 250]) * np.clip(lum(a)[m] / 50, .55, 1.05)[:, None]
    k = lvl * .10
    L = lum(a)[..., None]
    c = c * (1 - k) + (np.array([110., 160, 235]) * (L / 110)) * k
    o = a.copy()
    q = (a >= 0) & ((k > 0) | m)
    o[q] = quant(c)[q]
    ys, xs = np.where(a >= 0)
    top, cx = ys.min(), int(np.median(xs))
    p, hx, hy = hat_for(15.4, 1)
    # keep the height: the box in the bar is 32 high
    H = 31
    out = np.full((H, 35), -1, np.int16)
    dy = H - 1 - ys.max()
    over(out, o, 17 - cx, dy)
    over(out, p, 17 - hx, 8 - hy)
    if name == 'STFDEAD0':
        out = np.full((H, 35), -1, np.int16)
        from art_monsters import snow_pile
        s = snow_pile(32, 11, 14, 5)
        over(out, s, 2, H - s.shape[0])
    return out


def word(a, s, x, y, w, h=8):
    """New word on the status bar, on a patch of its own metal."""
    k = 58 + rng(x).integers(-5, 6, (h, w))
    a[y:y + h, x:x + w] = quant(np.stack([k, k, k], -1))
    p = lettering(s, 5, 1.5, fill_flat((206, 214, 230)), (30, 30, 36), gap=.8, pad=1).idx(.42)
    over(a, p, x + (w - p.shape[1]) // 2, y + (h - p.shape[0]) // 2)


def bar(a):
    """Snow on the status bar; being hurt means getting cold."""
    a = a.copy()
    h, w = a.shape
    word(a, 'SNOW', 3, 24, 41)
    word(a, 'WARMTH', 50, 24, 50)
    word(a, 'JUMPER', 184, 24, 46)
    from art_items import bulb, peppermint, flake, present, LAMP
    c = Canvas(12, 24)                         # small pictures of what there is to throw
    c.put(c.rect(0, 0, 12, 24), (44, 44, 50))
    bulb(c, 6, 3.6, 1.9, LAMP[1])
    peppermint(c, 6, 9, 2.5)
    c.put(c.rect(3, 13, 9, 17.6), (220, 30, 36))
    c.put(c.rect(5.3, 13, 6.7, 17.6), (250, 210, 80))
    for i in range(3):
        b = i * np.pi / 3
        c.tube([(6 - np.cos(b) * 2.6, 21 - np.sin(b) * 2.6), (6 + np.cos(b) * 2.6, 21 + np.sin(b) * 2.6)], .6, (200, 226, 255))
    over(a, c.idx(), 261, 4)
    n = noise(1, w, 10, 3)[0]
    for x in range(w):
        d = int(1 + 2.6 * n[x])
        a[:d, x] = quant(np.array([[246., 250, 255]]))[0]
        a[d, x] = quant(np.array([[158., 184, 226]]))[0]
    return a


def bauble_cursor(k):
    a = bauble(6.6, (226, 30, 36) if k == 0 else (246, 196, 50))
    return a

"""Drawing helpers. Art is drawn as shaded shapes four times larger, reduced,
and matched to the game palette, so it sits well next to the old sprites."""
import math
import numpy as np
from PIL import Image, ImageDraw

SS = 4
PAL = None                 # 256 x 3, set by init()
_LUT = None
# Colours 247 and up are game effects, and pink 249-254 looks wrong everywhere.
_ALLOWED = np.array([i for i in range(256) if not 249 <= i <= 255 and i != 247])


def init(pal):
    global PAL, _LUT
    PAL = pal.astype(np.int32)
    r, g, b = np.mgrid[0:32, 0:32, 0:32] * 8 + 4
    c = np.stack([r, g, b], -1).reshape(-1, 3)
    p = PAL[_ALLOWED]
    out = np.zeros(len(c), np.int16)
    w = np.array([3, 6, 2])
    for i in range(0, len(c), 2048):
        d = (((c[i:i + 2048, None] - p[None]) ** 2) * w).sum(-1)
        out[i:i + 2048] = _ALLOWED[d.argmin(1)]
    _LUT = out.reshape(32, 32, 32)


def quant(rgb):
    v = np.clip(rgb, 0, 255).astype(int) >> 3
    return _LUT[v[..., 0], v[..., 1], v[..., 2]]


def quant_night(rgb, seed=1, mix=1.):
    """Blue only, dithered: the palette has few dark blues and the nearest
    colour would often be a grey."""
    p = PAL
    b = [i for i in _ALLOWED if p[i][2] > 20 and p[i][2] > 1.25 * max(p[i][0], p[i][1])]
    b = sorted(set(b) | {0}, key=lambda i: p[i] @ np.array([.3, .59, .25]))
    L = np.array([p[i] @ np.array([.3, .59, .25]) for i in b])
    v = rgb @ np.array([.3, .59, .25])
    n = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 + .03
    h, w = v.shape
    n = np.tile(n, (h // 4 + 1, w // 4 + 1))[:h, :w]
    i = np.clip(np.searchsorted(L, v) - 1, 0, len(b) - 2)
    f = (v - L[i]) / np.maximum(L[i + 1] - L[i], 1e-6)
    return np.array(b)[i + (f > n)].astype(np.int16)


def rgb_of(a):
    return PAL[np.clip(a, 0, 255)].astype(float)


def lum(a):
    return rgb_of(a) @ np.array([.3, .59, .11])


class Canvas:
    """RGBA float picture at SS times the size; coordinates are in game pixels."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = np.zeros((h * SS, w * SS, 4))
        y, x = np.mgrid[0:h * SS, 0:w * SS]
        self.x, self.y = (x + .5) / SS, (y + .5) / SS

    def put(self, mask, color):
        """mask: bool or 0..1, color: (r,g,b) or array h x w x 3"""
        m = np.clip(mask.astype(float), 0, 1)[..., None]
        c = np.broadcast_to(np.asarray(color, float), self.px.shape[:2] + (3,))
        self.px[..., :3] = self.px[..., :3] * (1 - m) + c * m
        self.px[..., 3:] = np.maximum(self.px[..., 3:], m)

    def poly(self, pts):
        im = Image.new('L', (self.w * SS, self.h * SS))
        ImageDraw.Draw(im).polygon([(x * SS, y * SS) for x, y in pts], fill=255)
        return np.asarray(im) > 0

    def disc(self, cx, cy, rx, ry=None):
        ry = ry or rx
        return ((self.x - cx) / rx) ** 2 + ((self.y - cy) / ry) ** 2 <= 1

    def rect(self, x0, y0, x1, y1):
        return (self.x >= x0) & (self.x < x1) & (self.y >= y0) & (self.y < y1)

    def win(self, x0, y0, x1, y1):
        """The part of the canvas around a stroke; drawing there is much faster."""
        a, b = max(0, int(y0 * SS) - 2), max(0, int(x0 * SS) - 2)
        k = (slice(a, max(a, int(y1 * SS) + 3)), slice(b, max(b, int(x1 * SS) + 3)))
        o = object.__new__(Canvas)
        o.w, o.h, o.px, o.x, o.y, o.k = self.w, self.h, self.px[k], self.x[k], self.y[k], k
        return o

    def ball(self, cx, cy, r, col, ry=None, shine=.9, mask=None, amb=.32):
        """Sphere lit from the upper left."""
        ry = ry or r
        self = self.win(cx - r, cy - ry, cx + r, cy + ry)
        if mask is not None:
            mask = mask[self.k]
        u, v = (self.x - cx) / r, (self.y - cy) / ry
        m = u * u + v * v <= 1
        z = np.sqrt(np.clip(1 - u * u - v * v, 0, 1))
        l = np.clip(-.45 * u - .55 * v + .7 * z, 0, 1)
        c = np.asarray(col, float) * (amb + (1.1 - amb) * l)[..., None]
        s = np.clip(l * 1.02 - .1, 0, 1) ** 16 * shine
        c = c + (255 - c) * s[..., None]
        self.put(m if mask is None else m & mask, c)

    def tube(self, pts, r, col=None, stripe=None, light=(-.5, -.6)):
        """Round tube along points; r is a number or (start, end). stripe: (colour a, colour b, length)"""
        q = max(r) if isinstance(r, tuple) else r
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self = self.win(min(xs) - q, min(ys) - q, max(xs) + q, max(ys) + q)
        best = np.full(self.x.shape, 1e9)
        col3 = np.zeros(self.x.shape + (3,))
        r0, r1 = r if isinstance(r, tuple) else (r, r)
        segs = list(zip(pts, pts[1:]))
        total = sum(math.dist(a, b) for a, b in segs) or 1
        s0 = 0
        for (ax, ay), (bx, by) in segs:
            L = math.dist((ax, ay), (bx, by))
            if L == 0:
                continue
            dx, dy = (bx - ax) / L, (by - ay) / L
            t = np.clip((self.x - ax) * dx + (self.y - ay) * dy, 0, L)
            ox, oy = self.x - ax - t * dx, self.y - ay - t * dy
            rr = r0 + (r1 - r0) * (s0 + t) / total
            q = np.hypot(ox, oy) / rr
            side = (ox * -dy + oy * dx) / rr
            nz = np.sqrt(np.clip(1 - q * q, 0, 1))
            l = np.clip((ox * light[0] + oy * light[1]) / rr + .75 * nz, 0, 1)
            if stripe:
                a, b, n = stripe
                k = ((s0 + t + side * rr * .8) / n) % 1 < .5
                base = np.where(k[..., None], np.asarray(a, float), np.asarray(b, float))
            else:
                base = np.asarray(col, float)
            c = base * (.3 + .8 * l)[..., None]
            sp = np.clip(l, 0, 1) ** 14 * .75
            c = c + (255 - c) * sp[..., None]
            m = (q <= 1) & (q < best)
            best[m] = q[m]
            col3[m] = c[m]
            s0 += L
        self.put(best <= 1, col3)

    def outline(self, col=(20, 12, 16), n=.6):
        """Dark rim around what is drawn so far."""
        a = self.px[..., 3] > .5
        k = max(1, int(round(n * SS)))
        d = np.pad(a, k)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for i in range(1, k + 1):
                d |= np.roll(np.roll(np.pad(a, k), dx * i, 1), dy * i, 0)
        m = d[k:-k, k:-k] & ~a
        self.px[m] = [*col, 1]

    def down(self):
        """-> rgb float h x w x 3, alpha h x w"""
        p = self.px.reshape(self.h, SS, self.w, SS, 4)
        a = p[..., 3].mean((1, 3))
        c = (p[..., :3] * p[..., 3:]).sum((1, 3)) / np.maximum(p[..., 3].sum((1, 3)), 1e-6)[..., None]
        return c, a

    def idx(self, cut=.5):
        c, a = self.down()
        o = quant(c)
        o[a < cut] = -1
        return o


def over(dst, src, x, y):
    """Lay an indexed picture on another one (clipped)."""
    h, w = src.shape
    H, W = dst.shape
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]
    d = dst[y0:y1, x0:x1]
    d[s >= 0] = s[s >= 0]


def crop(a):
    ys, xs = np.where(a >= 0)
    if not len(ys):
        return a[:1, :1], 0, 0
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1], xs.min(), ys.min()


def grow(a, l, t, r, b):
    return np.pad(a, ((t, b), (l, r)), constant_values=-1)


def noise(h, w, cell, seed):
    """Smooth tiling noise, 0..1."""
    r = np.random.default_rng(seed)
    gh, gw = max(1, h // cell), max(1, w // cell)
    g = r.random((gh, gw))
    y = np.arange(h) * gh / h
    x = np.arange(w) * gw / w
    yi, xi = y.astype(int), x.astype(int)
    fy, fx = y - yi, x - xi
    fy, fx = (fy * fy * (3 - 2 * fy))[:, None], (fx * fx * (3 - 2 * fx))[None]
    a, b = g[yi][:, xi], g[yi][:, (xi + 1) % gw]
    c, d = g[(yi + 1) % gh][:, xi], g[(yi + 1) % gh][:, (xi + 1) % gw]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


RED, WHITE, GREEN, GOLD = (214, 24, 24), (250, 250, 255), (24, 140, 40), (240, 190, 40)
BLUE, ICE, BROWN, DARK = (40, 70, 220), (170, 205, 250), (120, 72, 36), (24, 16, 20)

def snow(c, cx, cy, r, ry=None, mask=None):
    """A lump of snow: bright, with a blue shade below."""
    ry = ry or r
    c = c.win(cx - r, cy - ry, cx + r, cy + ry)
    if mask is not None:
        mask = mask[c.k]
    v = np.clip((c.y - cy) / ry * .5 + .5 + (c.x - cx) / r * .18, 0, 1)[..., None]
    col = np.array([250., 252, 255]) * (1 - v ** 2) + np.array([150., 176, 222]) * v ** 2
    m = c.disc(cx, cy, r, ry)
    c.put(m if mask is None else m & mask, col)


# ---- lettering ------------------------------------------------------------
# Our own letters: strokes on a 4 x 6 grid, drawn with a round pen.
_L = {
    'A': '06 20 46|14 34', 'B': '00 06|00 30 41 42 33 03|33 44 45 36 06', 'C': '41 30 10 01 05 16 36 45', 'D': '00 06|00 20 41 45 26 06',
    'E': '40 00 06 46|03 33', 'F': '40 00 06|03 33', 'G': '41 30 10 01 05 16 36 45 43 23', 'H': '00 06|40 46|03 43', 'I': '20 26',
    'J': '40 45 36 16 05', 'K': '00 06|40 03 46', 'L': '00 06 46', 'M': '06 00 23 40 46', 'N': '06 00 46 40', 'O': '10 30 41 45 36 16 05 01 10',
    'P': '06 00 30 41 42 33 03', 'Q': '10 30 41 45 36 16 05 01 10|24 46', 'R': '06 00 30 41 42 33 03|23 46', 'S': '41 30 10 01 02 13 33 44 45 36 16 05',
    'T': '00 40|20 26', 'U': '00 05 16 36 45 40', 'V': '00 26 40', 'W': '00 16 22 36 40', 'X': '00 46|40 06', 'Y': '00 23 40|23 26', 'Z': '00 40 06 46',
    '0': '10 30 41 45 36 16 05 01 10', '1': '11 20 26', '2': '01 10 30 41 42 06 46', '3': '00 40 23 33 44 45 36 16 05', '4': '30 04 44|30 36',
    '5': '40 00 03 33 44 45 36 06', '6': '30 10 01 05 16 36 45 44 33 03', '7': '00 40 16', '8': '10 30 41 42 33 13 04 05 16 36 45 44 33|13 02 01 10',
    '9': '43 13 02 01 10 30 41 45 36 16', '!': '20 24|26 26', '?': '01 10 30 41 42 24|26 26', '.': '26 26', '-': '13 33', ':': '22 22|25 25',
    "'": '20 21', '%': '40 06|10 10|36 36', '/': '40 06', ',': '26 17', '+': '13 33|22 24', '>': '11 33 15'}


_L.update({'"': '10 11|30 31', '#': '10 16|30 36|02 42|04 44', '$': '41 30 10 01 02 13 33 44 45 36 16 05|20 26', '&': '45 12 11 20 31 04 05 16 26 44',
           '(': '20 11 15 26', ')': '10 21 25 16', '*': '11 33|31 13|21 23', ';': '22 22|25 16', '<': '31 13 35', '=': '12 32|14 34', '@': '33 23 24 44 41 30 10 01 05 16 46',
           '[': '20 10 16 26', ']': '10 20 26 16', '\\': '00 46', '^': '12 20 32', '_': '06 46'})


def small_letter(ch, col=4, rim=0):
    """5 x 7 letter with a dark rim, for messages. -> 7 x 10 picture (narrow ones less)"""
    a = np.full((10, 7), -1, np.int16)
    on = set()
    for st in _L.get(ch, '').split('|'):
        p = [(int(q[0]), int(q[1])) for q in st.split()]
        for (ax, ay), (bx, by) in zip(p, p[1:] or p):
            n = max(abs(bx - ax), abs(by - ay), 1)
            for i in range(n + 1):
                on.add((int(ax + (bx - ax) * i / n + .5), int(ay + (by - ay) * i / n + .5)))
    for x, y in on:
        for dx in (0, 1, 2):
            for dy in (0, 1, 2):
                a[y + dy, x + dx] = rim
    for x, y in on:
        a[y + 1, x + 1] = col
    xs = np.where((a >= 0).any(0))[0]
    return a[:, xs.min():xs.max() + 1] if len(xs) else a[:, :4]


def text_width(s, size, pen, gap=1.0):
    k = size / 6
    return sum((2.2 * k if c == ' ' else (pen if c in "I!.:'" else 4 * k + pen)) + gap for c in s) - gap


def lettering(s, size, pen, fill, rim=(30, 0, 0), snow=0., gap=1.0, pad=3, slant=0.):
    """size: letter height between stroke centres, pen: stroke width.
    fill(canvas, x, y) -> colours. snow: how deep the snow lies on the letters."""
    k = size / 6
    W = int(text_width(s, size, pen, gap) + 2 * pad + abs(slant) * size + 2)
    H = int(size + pen + 2 * pad + 1)
    c = Canvas(W, H)
    dist = np.full(c.x.shape, 1e9)
    x = pad + pen / 2
    top = pad + pen / 2
    sx = c.x + (c.y - H / 2) * slant
    for ch in s:
        if ch == ' ':
            x += 2.2 * k + gap
            continue
        thin = ch in "I!.:'"
        ox = x - (2 * k if thin else 0)
        for stroke in _L[ch].split('|'):
            p = [(ox + int(q[0]) * k, top + int(q[1]) * k) for q in stroke.split()]
            for (ax, ay), (bx, by) in zip(p, p[1:] if len(p) > 1 else p):
                L2 = (bx - ax) ** 2 + (by - ay) ** 2
                t = np.clip(((sx - ax) * (bx - ax) + (c.y - ay) * (by - ay)) / L2, 0, 1) if L2 else 0
                dist = np.minimum(dist, np.hypot(sx - ax - t * (bx - ax), c.y - ay - t * (by - ay)))
        x += (pen if thin else 4 * k + pen) + gap
    r = pen / 2
    m = dist <= r
    col = fill(c, c.x, c.y)
    # bevel from the slope of the distance field
    gy, gx = np.gradient(dist)
    l = np.clip(.62 + (-gx * -.5 + -gy * -.8) * -SS * .38 * np.clip(dist / r, 0, 1), .25, 1.25)
    c.put(dist <= r + 1.1, rim)
    c.put(m, np.asarray(col, float) * l[..., None])
    if snow:
        d = int(snow * SS)
        edge = np.zeros_like(m)
        wob = (np.sin(c.x * 1.3) + np.sin(c.x * .7 + 2)) * .22 + .75
        up = np.zeros(m.shape[1]) - 1e9
        for y in range(m.shape[0]):           # distance below an upper edge
            start = m[y] & (~m[y - 1] if y else True)
            up = np.where(start, y, up)
            edge[y] = m[y] & (y - up <= d * wob[y])
        cap = edge.copy()
        for i in range(1, int(SS * .8) + 1):
            cap |= np.roll(edge, -i, 0)
        c.put(cap, np.array([236, 244, 255.]))
        low = cap & ~np.roll(cap, -SS // 2, 0)
        c.put(low, np.array([150, 180, 220.]))
    return c


def fill_candy(c, x, y):
    k = ((x + y) / 7) % 1 < .5
    return np.where(k[..., None], np.array([225., 20, 20]), np.array([252., 248, 248]))


def fill_flat(col):
    return lambda c, x, y: np.broadcast_to(np.asarray(col, float), x.shape + (3,))

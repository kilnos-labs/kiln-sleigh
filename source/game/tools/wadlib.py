"""Reading and writing the game data format (WAD): lumps, pictures, maps."""
import os
import struct
import numpy as np

T = -1                     # transparent, in int16 pictures


class Wad:
    def __init__(self, path):
        self.d = open(path, 'rb').read()
        _, n, o = struct.unpack_from('<4sii', self.d, 0)
        self.dir = []
        for i in range(n):
            p, s, nm = struct.unpack_from('<ii8s', self.d, o + 16 * i)
            self.dir.append((nm.split(b'\0')[0].decode('latin-1').upper(), p, s))
        self.idx = {nm: i for i, (nm, _, _) in enumerate(self.dir)}

    def __contains__(self, n):
        return n.upper() in self.idx

    def get(self, n):
        i = self.idx[n.upper()] if isinstance(n, str) else n
        _, p, s = self.dir[i]
        return self.d[p:p + s]

    def between(self, a, b):
        return [nm for nm, _, s in self.dir[self.idx[a] + 1:self.idx[b]] if s]

    def pic(self, n):
        return unpatch(self.get(n))

    def map(self, name):
        i = self.idx[name]
        return {self.dir[i + k][0]: self.get(i + k) for k in range(1, 11)}


def unpatch(b):
    """-> (int16 array h x w with -1 for transparent, left offset, top offset)"""
    w, h, lo, to = struct.unpack_from('<HHhh', b, 0)
    a = np.full((h, w), T, np.int16)
    for x in range(w):
        p = struct.unpack_from('<I', b, 8 + 4 * x)[0]
        top = -1
        while b[p] != 255:
            t, n = b[p], b[p + 1]
            top = top + t if t <= top else t
            a[top:top + n, x] = np.frombuffer(b, np.uint8, n, p + 3)[:max(0, h - top)]
            p += n + 4
    return a, lo, to


def patch(a, lo=0, to=0):
    h, w = a.shape
    cols, data = [], bytearray()
    off = 8 + 4 * w
    seen = {}
    for x in range(w):
        c = a[:, x]
        out = bytearray()
        y = 0
        while y < h:
            if c[y] < 0:
                y += 1
                continue
            e = y
            while e < h and c[e] >= 0 and e - y < 128:
                e += 1
            run = bytes(c[y:e].astype(np.uint8))
            out += bytes([y, len(run), run[0]]) + run + bytes([run[-1]])
            y = e
        out.append(255)
        k = bytes(out)
        if k not in seen:
            seen[k] = off + len(data)
            data += k
        cols.append(seen[k])
    return struct.pack('<HHhh', w, h, lo, to) + struct.pack('<%dI' % w, *cols) + bytes(data)


def textures(w):
    pn = w.get('PNAMES')
    names = [pn[4 + 8 * i:12 + 8 * i].split(b'\0')[0].decode().upper() for i in range(struct.unpack_from('<I', pn)[0])]
    out = {}
    for lump in ('TEXTURE1', 'TEXTURE2'):
        if lump not in w:
            continue
        t = w.get(lump)
        n = struct.unpack_from('<I', t)[0]
        for i in range(n):
            o = struct.unpack_from('<I', t, 4 + 4 * i)[0]
            nm, _, tw, th, _, np_ = struct.unpack_from('<8sIHHIH', t, o)
            ps = [struct.unpack_from('<hhHHH', t, o + 22 + 10 * k) for k in range(np_)]
            out.setdefault(nm.split(b'\0')[0].decode().upper(), (tw, th, [(x, y, names[p]) for x, y, p, _, _ in ps]))
    return out


def compose(w, tex):
    tw, th, ps = tex
    a = np.full((th, tw), T, np.int16)
    for x, y, n in ps:
        p, _, _ = w.pic(n)
        h, pw = p.shape
        x0, y0, x1, y1 = max(0, x), max(0, y), min(tw, x + pw), min(th, y + h)
        if x1 <= x0 or y1 <= y0:
            continue
        s = p[y0 - y:y1 - y, x0 - x:x1 - x]
        d = a[y0:y1, x0:x1]
        d[s >= 0] = s[s >= 0]
    return a


def write_wad(path, lumps, kind=b'IWAD'):
    body, dirs = bytearray(), []
    seen = {}
    for n, b in lumps:
        b = bytes(b)
        while len(body) % 4:
            body.append(0)
        if b and b in seen:
            dirs.append((seen[b], len(b), n))
            continue
        seen[b] = 12 + len(body)
        dirs.append((12 + len(body), len(b), n))
        body += b
    while len(body) % 4:
        body.append(0)
    # A new file that takes the place of the old one: a running game keeps its own.
    tmp = str(path) + '.new'
    with open(tmp, 'wb') as f:
        f.write(struct.pack('<4sii', kind, len(dirs), 12 + len(body)) + body)
        for p, s, n in dirs:
            f.write(struct.pack('<ii8s', p, s, n.encode()))
    os.replace(tmp, path)

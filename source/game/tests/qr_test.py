"""Reads QR codes back, written from the format rules without looking at sl_qr.c.
First the encoder alone with texts of every length, then the real picture of the
screen for several addresses, light on dark or dark on light, quiet zone included."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import numpy as np

root = Path(__file__).resolve().parent.parent
EXP = [1] * 512
for i in range(1, 512):
    v = EXP[i - 1] * 2
    EXP[i] = v ^ 0x11d if v > 255 else v
LOG = {EXP[i]: i for i in range(255)}
# version: (number of blocks, data bytes, check bytes) for level M
BLOCKS = {1: (1, 16, 10), 2: (1, 28, 16), 3: (1, 44, 26), 4: (2, 32, 18)}
MASKS = [lambda r, c: (r + c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r + c) % 3, lambda r, c: (r // 2 + c // 3) % 2,
         lambda r, c: r * c % 2 + r * c % 3, lambda r, c: (r * c % 2 + r * c % 3) % 2, lambda r, c: ((r + c) % 2 + r * c % 3) % 2]


def finder(q, r, c):
    want = np.array([[1 if max(abs(y - 3), abs(x - 3)) in (0, 1, 3) else 0 for x in range(7)] for y in range(7)])
    assert (q[r:r + 7, c:c + 7] == want).all(), 'finder at %d %d' % (r, c)


def decode(q):
    n = len(q)
    ver = (n - 17) // 4
    assert n == 17 + 4 * ver and ver in BLOCKS
    finder(q, 0, 0); finder(q, 0, n - 7); finder(q, n - 7, 0)
    assert not q[7, :8].any() and not q[:8, 7].any() and not q[7, n - 8:].any() and not q[n - 8, :8].any(), 'light rims'
    assert all(q[6, i] == (i + 1) % 2 and q[i, 6] == (i + 1) % 2 for i in range(8, n - 8)), 'timing lines'
    assert q[n - 8, 8] == 1, 'dark module'
    # both copies of the format, most significant bit first
    a = [q[8, i] for i in (0, 1, 2, 3, 4, 5, 7, 8)] + [q[i, 8] for i in (7, 5, 4, 3, 2, 1, 0)]
    b = [q[n - 1 - i, 8] for i in range(7)] + [q[8, n - 8 + i] for i in range(8)]
    f = int(''.join(map(str, a)), 2)
    assert f == int(''.join(map(str, b)), 2), 'format copies differ'
    f ^= 0b101010000010010
    rem = f
    for i in range(14, 9, -1):
        if rem >> i & 1:
            rem ^= 0b10100110111 << (i - 10)
    assert rem == 0, 'format check'
    assert f >> 13 == 0, 'level M'
    mask = MASKS[f >> 10 & 7]
    used = np.zeros((n, n), bool)
    used[:9, :9] = used[:9, n - 8:] = used[n - 8:, :9] = True
    used[6, :] = used[:, 6] = True
    if ver > 1:
        c = n - 7
        used[c - 2:c + 3, c - 2:c + 3] = True
        assert q[c, c] and not q[c - 1:c + 2, c - 1:c + 2].sum() - 1 and q[c - 2:c + 3, c - 2:c + 3].sum() == 17, 'alignment'
    bits, col, up = [], n - 1, True
    while col > 0:
        if col == 6:
            col -= 1
        for r in (range(n - 1, -1, -1) if up else range(n)):
            for c in (col, col - 1):
                if not used[r, c]:
                    bits.append(int(q[r, c]) ^ (mask(r, c) == 0))
        up = not up
        col -= 2
    by = [int(''.join(map(str, map(int, bits[i:i + 8]))), 2) for i in range(0, len(bits) - 7, 8)]
    nb, nd, ne = BLOCKS[ver]
    data = []
    for k in range(nb):
        block = [by[i * nb + k] for i in range(nd)] + [by[nb * nd + i * nb + k] for i in range(ne)]
        for j in range(ne):                    # all syndromes zero: no error anywhere
            s = 0
            for x in block:
                s = (EXP[LOG[s] + j] if s else 0) ^ x
            assert s == 0, 'check bytes of block %d' % k
        data += block[:nd]
    s = ''.join('%08d' % int(bin(x)[2:]) for x in data)
    assert s[:4] == '0100'
    ln = int(s[4:12], 2)
    return bytes(int(s[12 + 8 * i:20 + 8 * i], 2) for i in range(ln)).decode(), ver


def from_screen(raw):
    a = np.frombuffer(raw, '<u2').reshape(480, 800)
    lum = (a >> 11) * 2.4 + (a >> 5 & 63) * 2.35 + (a & 31) * .9
    box = lum[15:380, 20:400]                  # the white square
    dark = box < 128
    ys, xs = np.where(dark)
    t, b, l, r = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    w = 0
    while dark[t + 3, l + w]:
        w += 1
    n = int(round((r - l) / (w / 7)))
    mx, my = (r - l) / n, (b - t) / n
    q = np.array([[int(dark[int(t + (y + .5) * my), int(l + (x + .5) * mx)]) for x in range(n)] for y in range(n)])
    quiet = min(t / my, l / mx, (box.shape[0] - b) / my, (box.shape[1] - r) / mx)
    assert quiet >= 3.9, 'quiet zone %.1f' % quiet
    # every pixel must agree with its module, or it is blurred
    ok = np.mean([[dark[int(t + (y + dy) * my), int(l + (x + dx) * mx)] == q[y, x] for x in range(n)] for y in range(n) for dy in (.2, .8) for dx in (.2, .8)])
    assert ok > .999, ok
    contrast = box[~dark].mean() - box[dark].mean()
    return q, mx, my, quiet, contrast


with tempfile.TemporaryDirectory() as d:
    Path(d, 't.c').write_text('''#include <stdio.h>
#include <stdint.h>
int sl_qr(const char *, uint8_t *);
int main(void) { static char s[300]; static uint8_t o[33 * 33]; while (fgets(s, 300, stdin)) { int n, i; for (i = 0; s[i] && s[i] != 10; i++) {} s[i] = 0;
 n = sl_qr(s, o); printf("%d ", n); for (i = 0; i < n * n; i++) putchar(48 + o[i]); putchar(10); } return 0; }''')
    subprocess.check_call(['gcc', '-g', '-fsanitize=address,undefined', '-I' + str(root / 'src'), '-o', d + '/t', d + '/t.c', root / 'src/sl_qr.c'])
    rng = np.random.default_rng(1)
    texts = [''.join(chr(c) for c in rng.integers(33, 127, k)) for k in range(1, 63) for _ in range(6)]
    texts += ['http://%s:%d/' % ('.'.join(map(str, rng.integers(1, 255, 4))), p) for p in (8495, 80, 65535) for _ in range(60)] + ['x' * 63]
    out = subprocess.run([d + '/t'], input='\n'.join(texts) + '\n', capture_output=True, text=True, check=True).stdout.splitlines()
    vers = {}
    for t, o in zip(texts, out):
        n, _, m = o.partition(' ')
        if len(t) == 63:
            assert n == '0'
            continue
        got, v = decode(np.array(list(map(int, m))).reshape(int(n), int(n)))
        assert got == t, (got, t)
        vers[v] = vers.get(v, 0) + 1
    print('encoder: %d codes read back, versions %s' % (len(texts) - 1, vers))
    for addr in ('192.0.2.56', '10.0.0.7', '192.168.178.123', '172.16.254.254'):
        h = Path(d, addr); h.mkdir()
        p = subprocess.Popen([root / 'build/sleigh', '-iwad', root / 'data/sleigh.wad', '-web', root / 'web', '-home', h, '-screen', h / 'screen', '-addr', addr, '-bind', '127.0.0.1', '-port', '18571'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.3)
        raw = Path(h, 'screen').read_bytes()
        p.terminate(); p.wait(3)
        q, mx, my, quiet, con = from_screen(raw)
        got, v = decode(q)
        assert got == 'http://%s:18571/' % addr, got
        print('screen: %-32s version %d, modules %.1f x %.1f pixels, quiet zone %.1f modules, dark on light, contrast %.0f of 255' % (got, v, mx, my, quiet, con))
        time.sleep(.2)
print('ok')

"""Contact sheet of sprites or other pictures: sheet.py WAD out.png PREFIX... (scale with SCALE=2)"""
import os
import sys
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wadlib import Wad  # noqa: E402


def sheet(items, pal, path, width=1800, s=2, bg=(96, 116, 140)):
    x = y = rh = 0
    pos = []
    for n, a in items:
        h, w = a.shape
        ww = max(w * s, len(n) * 6) + 4
        if x + ww > width:
            x, y, rh = 0, y + rh + 14, 0
        pos.append((x, y, n, a))
        x += ww
        rh = max(rh, h * s)
    o = Image.new('RGB', (width, y + rh + 14), (30, 30, 30))
    d = ImageDraw.Draw(o)
    for x, y, n, a in pos:
        c = pal[np.clip(a, 0, 255)].astype(np.uint8)
        c[a < 0] = bg
        o.paste(Image.fromarray(c).resize((a.shape[1] * s, a.shape[0] * s), 0), (x, y + 12))
        d.text((x, y), n, fill='white')
    o.save(path)


if __name__ == '__main__':
    w = Wad(sys.argv[1])
    pal = np.frombuffer(w.get('PLAYPAL')[:768], np.uint8).reshape(256, 3)
    its = [(n, w.pic(n)[0]) for n, _, s in w.dir if s > 8 and any(n.startswith(p) for p in sys.argv[3:])]
    sheet(its, pal, sys.argv[2], s=int(os.environ.get('SCALE', 2)))

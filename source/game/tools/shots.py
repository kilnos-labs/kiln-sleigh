"""Plays a script without a browser and turns the pictures into PNG.
shots.py OUTDIR 'engine options' 'frame command...' ... ; add "ppm" pictures with "shot NAME"."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from PIL import Image
root = Path(__file__).resolve().parent.parent
out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as d:
    lines = []
    for l in sys.argv[3:]:
        p = l.split()
        if p[1] == 'shot':
            p[2] = '%s/%s.ppm' % (d, p[2])
        lines.append(' '.join(p))
    Path(d, 's').write_text('\n'.join(lines) + '\n')
    wad = os.environ.get('WAD', root / 'data/sleigh.wad')
    r = subprocess.run(['nice', '-n', '19', root / 'build/sleigh', '-iwad', wad, *sys.argv[2].split(), '-script', d + '/s'], cwd=d, env={**os.environ, 'HOME': d}, capture_output=True, text=True)
    print('\n'.join((r.stdout + r.stderr).splitlines()[-2:]) if r.returncode or 'BENCH' in r.stdout else 'ok')
    for f in Path(d).glob('*.ppm'):
        im = Image.open(f)
        im.resize((960, 720), 0).save(out / (f.stem + '.png'))

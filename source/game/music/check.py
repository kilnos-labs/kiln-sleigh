#!/usr/bin/env python3
"""Compares the songs with a second, separate write-up of the melodies, and with what
can be heard in the rendered sound.
    python3 music/check.py [FOLDER with NAME.wav and NAME_solo.wav from render.mjs]

The write-up below is by scale degree with the words of the song: 1 to 7 are the
notes of the key, ' is an octave up, , an octave down, # and b as usual. The number
after a colon is the length in beats, 1 when left out. An x stands for no word. Both
write-ups come from memory: this finds slips of the pen, not a wrong memory."""
import array
import math
import re
import sys
import wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'tools'))
import music

REF = {
    # key note, scale, words
    'jb_verse': ('C5', 'major', '''
        Dash-5, ing3 through2 the1 | snow5,:3 in5,:.5 a5,:.5 | one-5, horse3 o-2 pen1 | sleigh6,:4 |
        O'er6, the4 fields3 we2 | go7,:4 | laugh-5 ing5 all4 the2 | way3:4 |
        Bells5, on3 bob-2 tails1 | ring5,:4 | mak-5, ing3 spi-2 rits1 | bright6,:3 what6, |
        fun6, it4 is3 to2 | ride5 and5 sing5 a5 | sleigh-6 ing5 song4 to-2 | night1:2 oh5:2 |'''),
    'jb_chorus': ('C5', 'major', '''
        Jin-3 gle3 bells3:2 | jin-3 gle3 bells3:2 | jin-3 gle5 all1:1.5 the2:.5 | way3:4 |
        Oh4 what4 fun4:1.5 it4:.5 | is4 to3 ride3 in3:.5 a3:.5 | one3 horse2 o-2 pen3 | sleigh2:2 hey5:2 |
        Jin-3 gle3 bells3:2 | jin-3 gle3 bells3:2 | jin-3 gle5 all1:1.5 the2:.5 | way3:4 |
        Oh4 what4 fun4:1.5 it4:.5 | is4 to3 ride3 in3:.5 a3:.5 | one5 horse5 o-4 pen2 | sleigh1:4 |'''),
    'deck': ('C5', 'major', '''
        Deck5:1.5 the4:.5 halls3 with2 | boughs1 of2 hol-3 ly1 | fa2:.5 la3:.5 la4:.5 la2:.5 la3:1.5 la2:.5 | la1 la7, la1:2 |
        'Tis5:1.5 the4:.5 sea-3 son2 | to1 be2 jol-3 ly1 | fa2:.5 la3:.5 la4:.5 la2:.5 la3:1.5 la2:.5 | la1 la7, la1:2 |
        Don2:1.5 we3:.5 now4 our2 | gay3:1.5 ap-4:.5 pa-5 rel2 | fa3:.5 la#4:.5 la5 la6:.5 la7:.5 la1' | la7 la6 la5:2 |
        Troll5:1.5 the4:.5 an-3 cient2 | yule-1 tide2 ca-3 rol1 | fa6:.5 la6:.5 la6:.5 la6:.5 la5:1.5 la4:.5 | la3 la2 la1:2 |'''),
    # E minor: G E G F#, D# E D D D, C# C# C# C C C, B E C E B; in eighths
    'plum': ('E5', 'minor', '- x3:.5 x1:.5 x3 x2 | x#7, x1 x7,:.5 x7,:.5 x7, | x#6,:.5 x#6,:.5 x#6, x6,:.5 x6,:.5 x6, | x5,:.5 x1:.5 x6,:.5 x1:.5 x5, - |'),
    'ww_up': ('C5', 'major', 'We5, |'),
    'ww_a': ('C5', 'major', '''
        wish1 you1:.5 a2:.5 mer-1:.5 ry7,:.5 | Christ-6, mas6, we6, | wish2 you2:.5 a3:.5 mer-2:.5 ry1:.5 | Christ-7, mas5, we5, |
        wish3 you3:.5 a4:.5 mer-3:.5 ry2:.5 | Christ-1 mas6, and5,:.5 a5,:.5 | hap-6, py2 new7, | year1:2'''),
    'ww_b': ('C5', 'major', '''
        ti-1 dings1 we1 | bring7,:2 to7, | you1 and7, your6, | kin5,:2 good2 |
        ti-3 dings2 for1 | Christ-5 mas5, and5,:.5 a5,:.5 | hap-6, py2 new7, | year1:2'''),
    # G minor: Bb A Bb G; Ukrainian words "Shchedryk, shchedryk, shchedrivochka"
    'sh': ('G4', 'minor', 'Shche-3 dryk2:.5 shche-3:.5 dryk1 |'),
    'sh_hi': ('G4', 'minor', 'x5 x4:.5 x5:.5 x3 |'),
    'sh_b': ('G4', 'minor', "x1' x1':.5 x7:.5 x6 | x5 x5:.5 x4:.5 x3 | x4 x4:.5 x5:.5 x4 | x1 x1:.5 x1:.5 x1 |"),
    'sh_c': ('G4', 'minor', 'x5,:.5 x#6,:.5 x#7,:.5 x1:.5 x2:.5 x3:.5 | x4 x3 x2 |'),
}
MAJOR, MINOR = (0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10)

# song: [(first beat, half tones up, write-up)...]
V, C = 'jb_verse', 'jb_chorus'
FORM = {
    'jingle_bells': [(16, 0, V), (80, 0, C), (144, 2, C)],
    'jingle_bells_dance': [(8, 0, C), (72, 0, V), (136, 0, C)],
    'deck_the_halls': [(16, 0, 'deck'), (96, 2, 'deck')],
    'sugar_plum': [(8 + 16 * i, 0, 'plum') for i in range(4)],
    'we_wish_you': [(5, 0, 'ww_up'), (6, 0, 'ww_a'), (29, 0, 'ww_up'), (30, 0, 'ww_b'), (53, 0, 'ww_up'), (54, 0, 'ww_a'),
                    (77, 2, 'ww_up'), (78, 2, 'ww_a'), (101, 2, 'ww_up'), (102, 2, 'ww_b'), (125, 2, 'ww_up'), (126, 2, 'ww_a')],
    'shchedryk': [(3 * i, 12, 'sh') for i in range(8)] + [(24 + 3 * i, 0, 'sh') for i in range(8)] + [(48 + 3 * i, 0, 'sh_hi') for i in range(8)] +
                 [(72, 0, 'sh_b'), (84, 0, 'sh_b'), (96, 0, 'sh_c'), (102, 0, 'sh_c')] + [(108 + 3 * i, 12, 'sh') for i in range(8)] +
                 [(132 + 3 * i, 0, 'sh_hi') for i in range(4)] + [(144, 0, 'sh_b')],
}
NAMES = 'C C# D D# E F F# G G# A Bb B'.split()
name = lambda n: NAMES[n % 12] + str(n // 12 - 1)


def written(key):
    root, scale, text = REF[key]
    t, out = 0., []
    for w in text.replace('|', ' ').split():
        if w == '-':
            t += 1
            continue
        m = re.fullmatch(r"(.*?)([#b]?)([1-7])([',]?)(?::([\d.]+))?", w)
        n = music.num(root) + (MINOR if scale == 'minor' else MAJOR)[int(m[3]) - 1] + {'#': 1, 'b': -1, '': 0}[m[2]] + {"'": 12, ',': -12, '': 0}[m[4]]
        d = float(m[5] or 1)
        out.append((t, d, n, m[1]))
        t += d
    return out


def strength(x, rate, f):
    """Goertzel, with a Hann window already on x"""
    c = 2 * math.cos(2 * math.pi * f / rate)
    a = b = 0.
    for v in x:
        a, b = v + c * a - b, a
    return math.sqrt(max(0, a * a + b * b - c * a * b))


def heard(path, notes, bpm):
    """-> for every note the 12 pitch classes, and all half tones, by strength"""
    w = wave.open(str(path))
    s = array.array('h', w.readframes(w.getnframes()))
    rate = w.getframerate() // 4
    s = [sum(s[i:i + 8]) / 8 for i in range(0, len(s) - 7, 8)]
    for t, d, n, _ in notes:
        a = int((.1 + t * 60 / bpm + .015) * rate)
        k = int(min(.4, max(.12, d * 60 / bpm * .9)) * rate)
        x = [v * (.5 - .5 * math.cos(2 * math.pi * i / k)) for i, v in enumerate(s[a:a + k])]
        m = {q: strength(x, rate, 440 * 2 ** ((q - 69) / 12)) for q in range(60, 98)}
        yield max(range(60, 98), key=m.get), sorted(range(12), key=lambda p: -sum(v for q, v in m.items() if q % 12 == p))


bad = 0
folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
for _, (song, make) in music.SONGS.items():
    s = make()
    want = [(b + t, d, n + up, w) for b, up, k in FORM[song] for t, d, n, w in written(k)]
    have = sorted(n for n in s.lead if song != 'deck_the_halls' or not 80 <= n[0] < 96)      # bells between the verses: ours
    wrong = [(a, b) for a, b in zip(want, have) if abs(a[0] - b[0]) > .01 or abs(a[1] - b[1]) > .01 or a[2] != b[2]]
    for a, b in wrong[:8]:
        print('  ', song, 'beat', a[0], a[3], name(a[2]), a[1], '<>', b[0], name(b[2]), b[1])
    bad += len(wrong) + abs(len(want) - len(have))
    line = f'{song}: {len(have)} notes, {len(wrong) + abs(len(want) - len(have))} differ from the write-up'
    if folder:
        for kind in ('_solo', ''):
            f = folder / (song + kind + '.wav')
            if not f.exists():
                continue
            part = [n for n in want if song != 'shchedryk' or n[0] >= 24 or not kind]
            h = list(heard(f, part, s.bpm))
            if kind:                                # exact note; the celesta sounds an octave above the write-up
                off = 12 if song == 'sugar_plum' else 0
                miss = [(n[0], name(n[2] + off), name(e)) for n, (e, _) in zip(part, h) if e != n[2] + off and not (song == 'sugar_plum' and 40 <= n[0] < 56)]
                line += f'; tune alone: {len(part) - len(miss)}/{len(part)} heard' + (f' {miss[:6]}' if miss else '')
            else:
                r = [c.index(n[2] % 12) for n, (_, c) in zip(part, h)]
                line += f'; full mix: strongest {sum(x == 0 for x in r)}, in the first three {sum(x < 3 for x in r)} of {len(r)}'
    print(line)
sys.exit(bool(bad))

#!/usr/bin/env python3
"""The songs. All melodies are in the public domain and written down here note by
note; the arrangements are ours. Makes MIDI files: music/NAME.mid for the page and
music/beeper/NAME.mid, one voice only, for a piezo beeper.

Notes: "C5" or "C5:1.5" (length in quarter notes, 1 when left out), "-" is a rest."""
import re
import struct
from pathlib import Path

STEP = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
DIV = 96
# General MIDI programs the page knows
CELESTA, GLOCK, MUSICBOX, BELLS, GUITAR, BASS, PIZZ, STRINGS, LEAD, REED = 8, 9, 10, 14, 30, 34, 45, 48, 80, 71


def num(n):
    m = re.fullmatch(r'([A-G])([#b]?)(-?\d)', n)
    return STEP[m[1]] + {'#': 1, 'b': -1, '': 0}[m[2]] + 12 * (int(m[3]) + 1)


def mel(s, up=0):
    """-> [(start, length, note)], total length"""
    t, out = 0., []
    for w in s.replace('|', ' ').split():
        n, _, d = w.partition(':')
        d = float(d or 1)
        if n != '-':
            out.append((t, d, num(n) + up))
        t += d
    return out, t


CHORD = {'': (0, 4, 7), 'm': (0, 3, 7), '7': (0, 4, 10)}


def chord(c, octave):
    m = re.fullmatch(r'([A-G][#b]?)(m|7|)(/.*)?', c)              # "Gm/F": F in the bass only
    r = num(m[1] + str(octave))
    return [r + i for i in CHORD[m[2]]]


class Song:
    def __init__(self, bpm):
        self.bpm = bpm
        self.ev = {}                       # channel: [(start, length, note, loudness)]
        self.prog = {}
        self.lead = []
        self.end = 0
        self.tr = 0                        # half tones up, for all notes added from now on

    def add(self, ch, prog, notes, vel=100, at=0., legato=.92):
        self.prog[ch] = prog
        for t, d, n in notes:
            self.ev.setdefault(ch, []).append((at + t, d * legato, n + self.tr, vel))
            self.end = max(self.end, at + t + d)

    def melody(self, ch, prog, s, at, vel=110, up=0, beep=True, legato=.92):
        n, L = mel(s, up)
        self.add(ch, prog, n, vel, at, legato)
        if beep:
            self.lead += [(at + t, d, x + self.tr) for t, d, x in n]
        return at + L

    def chords(self, bars, at, beats, style):
        """bars: list of chord names, a tuple shares the bar"""
        for i, b in enumerate(bars):
            b = b if isinstance(b, tuple) else (b,)
            L = beats / len(b)
            for k, c in enumerate(b):
                style(self, c, at + i * beats + k * L, L)

    def drums(self, pat, at, bars, beats):
        """pat: {drum: "x..x"} over one bar"""
        self.prog.setdefault(9, 0)
        for d, s in pat.items():
            s = s.replace(' ', '')
            st = beats / len(s)
            for b in range(bars):
                for i, c in enumerate(s):
                    if c != '.':
                        self.ev.setdefault(9, []).append((at + b * beats + i * st, .1, d, {'x': 100, 'X': 127, 'o': 60}[c]))
        self.end = max(self.end, at + bars * beats)

    def midi(self):
        trk = []
        for ch, ev in sorted(self.ev.items()):
            e = [(0, 0, bytes([0xC0 | ch, self.prog[ch]]))]
            for t, d, n, v in ev:
                e.append((round(t * DIV), 2, bytes([0x90 | ch, n, v])))
                e.append((round((t + d) * DIV), 1, bytes([0x80 | ch, n, 0])))
            trk.append(e)
        return smf(trk, self.bpm, self.end)

    def beeper(self):
        """One voice: a note ends where the next begins."""
        n = sorted(self.lead)
        e = [(0, 0, bytes([0xC0, LEAD]))]
        for i, (t, d, x) in enumerate(n):
            if i + 1 < len(n):
                d = min(d * .9, n[i + 1][0] - t - 1 / DIV)
            while x > 96:
                x -= 12
            while x < 60:
                x += 12
            if d > 0:
                e += [(round(t * DIV), 2, bytes([0x90, x, 100])), (round((t + d) * DIV), 1, bytes([0x80, x, 0]))]
        return smf([e], self.bpm, self.end)


def smf(tracks, bpm, end):
    def vlq(v):
        o = [v & 127]
        while v > 127:
            v >>= 7
            o.append(v & 127 | 128)
        return bytes(o[::-1])
    out = b''
    tracks[0].append((0, -1, b'\xff\x51\x03' + struct.pack('>I', round(60e6 / bpm))[1:]))
    for t in tracks:
        t.sort(key=lambda e: (e[0], e[1]))
        b, last = b'', 0
        for tick, _, d in t:
            b += vlq(tick - last) + d
            last = tick
        b += vlq(max(0, round(end * DIV) - last)) + b'\xff\x2f\0'
        out += b'MTrk' + struct.pack('>I', len(b)) + b
    return b'MThd' + struct.pack('>IHHH', 6, 1, len(tracks), DIV) + out


# ---- accompaniment --------------------------------------------------------

def low(c):
    """Lowest note of the chord, between F#1 and F2 + octave: where a guitar sits."""
    r = num(re.fullmatch(r'(?:.*/)?([A-G][#b]?).*', c)[1] + '2')
    return r - 12 if r > 45 else r


def bassline(s, c, t, L, vel=88):
    b = low(c) - 12
    b += 12 if b < 28 else 0
    s.add(2, BASS, [(i / 2, .5, b + (12 if i % 4 == 3 else 0)) for i in range(int(L * 2))], vel, t, .8)


def chug(s, c, t, L):
    """Palm muted power chords and a bass that follows."""
    r = low(c)
    s.add(1, GUITAR, [(i / 2, .5, r) for i in range(int(L * 2)) if i % 4 != 2], 84, t, .5)
    bassline(s, c, t, L)


def held(s, c, t, L):
    s.add(1, GUITAR, [(0, L, low(c))], 84, t, .97)
    bassline(s, c, t, L)


def oompah(s, c, t, L):
    n = chord(c, 4)
    s.add(2, BASS, [(i, .8, low(c) + (7 if i % 4 == 2 else 0)) for i in range(0, int(L), 2)], 80, t)
    for i in range(1, int(L), 2):
        s.add(3, PIZZ, [(i, .4, x) for x in n], 58, t)


def waltz(s, c, t, L):
    n = chord(c, 4)
    s.add(2, BASS, [(0, .9, low(c))], 84, t)
    for i in range(1, int(L)):
        s.add(3, PIZZ, [(i, .4, x) for x in n], 58, t)


def pads(s, c, t, L):
    s.add(4, STRINGS, [(0, L, x) for x in chord(c, 4)], 46, t, .98)


def sparkle(s, c, t, L):
    n = chord(c, 5)
    s.add(7, MUSICBOX, [(i / 2, .5, (n + [n[1]])[i % 4]) for i in range(int(L * 2))], 44, t)


def under(s, notes, bars, at, beats, vel=62):
    """Second voice: the next chord note at least a third below the melody."""
    out = []
    for t, d, n in notes:
        b = bars[int(t / beats)]
        b = b if isinstance(b, tuple) else (b,)
        c = b[int(t % beats / beats * len(b))]
        k = {x % 12 for x in chord(c, 4)}
        out.append((t, d, next(x for x in range(n - 3, n - 12, -1) if x % 12 in k)))
    s.add(6, LEAD, out, vel, at)


ROCK = {36: 'x...x...x.x.x...', 38: '....x.......x...', 42: 'x.x.x.x.x.x.x.x.', 83: 'x...o...x...o...'}
DRIVE = {36: 'x.x.x.x.x.x.x.x.', 38: '....x.......x...', 83: 'x.o.x.o.x.o.x.o.'}
FILL = {36: 'x...x...x...x...', 38: '....x...x.x.xxXX', 83: 'x...x...x...x...'}
JOLLY = {36: 'x.......x.......', 38: '....o.......o...', 83: 'x.o.x.o.x.o.x.o.'}
CRASH = {49: 'x...............'}

# James Pierpont, "One Horse Open Sleigh", 1857. The chorus as it is sung today.
JB_VERSE = ('G4 E5 D5 C5 | G4:3 G4:.5 G4:.5 | G4 E5 D5 C5 | A4:4 |'            # dashing through the snow in a one-horse open sleigh
            'A4 F5 E5 D5 | B4:4 | G5 G5 F5 D5 | E5:4 |'                        # o'er the fields we go, laughing all the way
            'G4 E5 D5 C5 | G4:4 | G4 E5 D5 C5 | A4:3 A4 |'                     # bells on bobtails ring, making spirits bright, what
            'A4 F5 E5 D5 | G5 G5 G5 G5 | A5 G5 F5 D5 | C5:2 G5:2')             # fun it is to ride and sing a sleighing song tonight, oh
JB_VC = ['C', 'C', 'C', 'F', 'F', 'G', 'G7', 'C', 'C', 'C', 'C', 'F', 'F', ('C/G', 'G'), 'G7', ('C', 'G')]
JB_CHOR = ('E5 E5 E5:2 | E5 E5 E5:2 | E5 G5 C5:1.5 D5:.5 | E5:4 |'             # jingle bells, jingle bells, jingle all the way
           'F5 F5 F5:1.5 F5:.5 | F5 E5 E5 E5:.5 E5:.5 | E5 D5 D5 E5 | D5:2 G5:2 |'    # oh what fun it is to ride in a one-horse open sleigh, hey
           'E5 E5 E5:2 | E5 E5 E5:2 | E5 G5 C5:1.5 D5:.5 | E5:4 |'
           'F5 F5 F5:1.5 F5:.5 | F5 E5 E5 E5:.5 E5:.5 | G5 G5 F5 D5 | C5:4')          # ... in a one-horse open sleigh
JB_CC = ['C', 'C', 'C', 'C', 'F', 'C', 'D7', 'G', 'C', 'C', 'C', 'C', 'F', 'C', 'G7', 'C']
# answers of the bells where the singer holds a note
JB_ANSW = ('-:4 | -:4 | -:4 | - G6:.5 E6:.5 G6:.5 A6:.5 B6:.5 C7:.5 | -:4 | -:4 | -:4 | -:2 G6:.5 F6:.5 E6:.5 D6:.5 |'
           '-:4 | -:4 | -:4 | - G6:.5 E6:.5 G6:.5 A6:.5 B6:.5 C7:.5 | -:4 | -:4 | -:4 | - G6:.5 E6:.5 C6 -')


def jingle_rock():
    """Level 1."""
    s = Song(184)
    s.chords(['C', 'C', 'F', 'G'], 0, 4, chug)
    s.drums(ROCK, 0, 3, 4)
    s.drums(FILL, 12, 1, 4)
    s.melody(5, GLOCK, 'E6 E6 E6:2 | E6 E6 E6:2 | F6 F6 F6:2 | G6:.5 F6:.5 E6:.5 D6:.5 G6:2', 0, vel=66, beep=False)
    t = 16
    s.chords(JB_VC, t, 4, chug)
    s.drums(ROCK, t, 15, 4)
    s.drums(FILL, t + 60, 1, 4)
    t = s.melody(0, LEAD, JB_VERSE, t, vel=104)
    for key in (0, 2):                              # the second time a tone higher
        s.tr = key
        s.drums(CRASH, t, 1, 4)
        s.chords(JB_CC, t, 4, held)
        s.drums(DRIVE, t, 15, 4)
        s.drums(FILL, t + 60, 1, 4)
        s.melody(5, GLOCK, JB_CHOR, t, up=12, vel=62, beep=False)
        s.melody(7, MUSICBOX, JB_ANSW, t, vel=60, beep=False)
        if key:
            under(s, mel(JB_CHOR)[0], JB_CC, t, 4)
        t = s.melody(0, LEAD, JB_CHOR, t, vel=108)
    s.tr = 0
    return s


def jingle_dance():
    """Title: light, with bells."""
    s = Song(196)
    s.chords(['C', 'G'], 0, 4, oompah)
    s.drums(JOLLY, 0, 2, 4)
    t = 8
    for i in range(3):
        words, ch = (JB_VERSE, JB_VC) if i == 1 else (JB_CHOR, JB_CC)
        s.chords(ch, t, 4, oompah)
        s.drums(JOLLY, t, 16, 4)
        if i == 1:
            s.chords(ch, t, 4, pads)
            t = s.melody(0, REED, words, t, vel=100)
            continue
        s.melody(7, MUSICBOX, JB_ANSW, t, vel=66, beep=False)
        s.melody(5, GLOCK, words, t, up=12, vel=74, beep=False)
        if i == 2:
            s.chords(ch, t, 4, pads)
            under(s, mel(words)[0], ch, t, 4, 50)
        t = s.melody(0, REED, words, t, vel=96)
    return s


# "Nos Galan", Welsh, 16th to 18th century
DH_A = ('G5:1.5 F5:.5 E5 D5 | C5 D5 E5 C5 |'                                   # deck the halls with boughs of holly
        'D5:.5 E5:.5 F5:.5 D5:.5 E5:1.5 D5:.5 | C5 B4 C5:2 |')                 # fa la la la la, la la la la
DH_B = ('D5:1.5 E5:.5 F5 D5 | E5:1.5 F5:.5 G5 D5 |'                            # don we now our gay apparel
        'E5:.5 F#5:.5 G5 A5:.5 B5:.5 C6 | B5 A5 G5:2 |')                       # fa la la, la la la, la la la
DH_C = ('G5:1.5 F5:.5 E5 D5 | C5 D5 E5 C5 |'                                   # troll the ancient yuletide carol
        'A5:.5 A5:.5 A5:.5 A5:.5 G5:1.5 F5:.5 | E5 D5 C5:2')                   # fa la la la la, la la la la
DH_ALL = DH_A + DH_A + DH_B + DH_C
DH_CH = ['C', 'C', ('G', 'C'), ('G', 'C')] * 2 + ['G7', ('C', 'G'), ('C', 'D7'), ('D7', 'G')] + ['C', 'C', ('F', 'C'), ('G', 'C')]


def deck_rock():
    """Level 2."""
    s = Song(180)
    riff = {36: 'x.xx..x.x.xx..x.', 38: '....X.......X...', 83: 'x...x...x...x...'}
    s.chords(['C', 'C', 'F', 'G'], 0, 4, chug)
    s.drums(riff, 0, 3, 4)
    s.drums(FILL, 12, 1, 4)
    t = 16
    s.chords(DH_CH, t, 4, chug)
    s.drums(ROCK, t, 15, 4)
    s.drums(FILL, t + 60, 1, 4)
    t = s.melody(0, LEAD, DH_ALL, t, vel=106)
    s.chords(['C', 'Bb', 'F', 'A7'], t, 4, chug)
    s.drums(riff, t, 3, 4)
    s.drums(FILL, t + 12, 1, 4)
    s.melody(5, GLOCK, 'G5:.5 C6:.5 E6:.5 C6:.5 G6 E6 | F5:.5 Bb5:.5 D6:.5 Bb5:.5 F6 D6 | A5:.5 C6:.5 F6:.5 C6:.5 A6 F6 | E6:.5 C#6:.5 A5:.5 C#6:.5 E6 G6', t, vel=76)
    t += 16
    s.tr = 2                                        # a tone higher, everything on
    s.drums(CRASH, t, 1, 4)
    s.chords(DH_CH, t, 4, held)
    s.chords(DH_CH, t, 4, sparkle)
    s.drums(DRIVE, t, 15, 4)
    s.drums(FILL, t + 60, 1, 4)
    s.melody(5, GLOCK, DH_ALL, t, up=12, vel=60, beep=False)
    under(s, mel(DH_ALL)[0], DH_CH, t, 4)
    s.melody(0, LEAD, DH_ALL, t, vel=108)
    s.tr = 0
    return s


# P. Tchaikovsky, "The Nutcracker", op. 71, 1892. Counted in eighths here. Only the
# first phrase of the celesta; the second one is not written down as long as nobody
# compared it with a score. The falling low answer is modelled on the bass clarinet's.
SP = '- G5:.5 E5:.5 G5 F#5 | D#5 E5 D5:.5 D5:.5 D5 | C#5:.5 C#5:.5 C#5 C5:.5 C5:.5 C5 | B4:.5 E5:.5 C5:.5 E5:.5 B4 - |'
SP_CH = ['Em', ('B7', 'G'), ('A7', 'Am'), ('Em', 'B7')]


def plum():
    """Between the levels: short."""
    s = Song(150)

    def tick(s_, c, t, L):
        n = chord(c, 4)
        for i in range(int(L)):
            s_.add(3, PIZZ, [(i, .4, x) for x in (n if i % 2 else [n[0] - 12])], 70, t)

    def answer(t, vel):
        s.add(6, REED, [(12.5 + i * .5, .5, 59 - i) for i in range(6)] + [(15.5, .5, 52)], vel, t)
    s.chords(['Em', 'Em'], 0, 4, tick)
    t = 8
    for i in range(4):
        s.chords(SP_CH, t, 4, tick)
        if i == 2:                                  # the low voice has the tune, the bells twinkle
            s.melody(6, REED, SP, t, vel=100)
            s.chords(SP_CH, t, 4, lambda s_, c, a, L: s_.add(0, CELESTA, [(j / 2, .5, (chord(c, 6) + [chord(c, 6)[1]])[j % 4]) for j in range(int(L * 2))], 50, a))
        else:
            n, L = mel(SP, 12)
            s.add(0, CELESTA, n, 112, t)
            s.lead += [(t + a, d, x - 12) for a, d, x in n]
            answer(t, 92)
        if i:
            s.chords(SP_CH, t, 4, pads)
            s.drums({83: 'o...'}, t, 4, 4)
        t += 16
    return s


# "We Wish You a Merry Christmas", traditional, West Country of England
WW_UP = 'D4 |'                                                                 # we
WW_A = ('G4 G4:.5 A4:.5 G4:.5 F#4:.5 | E4 E4 E4 |'                             # wish you a merry Christmas, we
        'A4 A4:.5 B4:.5 A4:.5 G4:.5 | F#4 D4 D4 |'                             # wish you a merry Christmas, we
        'B4 B4:.5 C5:.5 B4:.5 A4:.5 | G4 E4 D4:.5 D4:.5 |'                     # wish you a merry Christmas and a
        'E4 A4 F#4 | G4:2 D4 |')                                               # happy new year. Good
WW_B = ('G4 G4 G4 | F#4:2 F#4 | G4 F#4 E4 | D4:2 A4 |'                         # tidings we bring to you and your kin, good
        'B4 A4 G4 | D5 D4 D4:.5 D4:.5 | E4 A4 F#4 | G4:2 D4 |')                # tidings for Christmas and a happy new year. We
WW_CA = ['G', 'C', 'A7', 'D', 'B7', 'Em', ('Am', 'Am', 'D7'), 'G']
WW_CB = ['G', 'D', ('G', 'D', 'A7'), 'D', ('G', 'D', 'G'), 'G', ('Am', 'Am', 'D7'), 'G']


def wish():
    """The end."""
    s = Song(184)
    bells = {36: 'x...........', 38: '....o...o...', 83: 'x.o.x.o.x.o.'}
    s.tr = 5                                        # sounds in C, so that small speakers have it
    s.chords(['G', 'D7'], 0, 3, waltz)
    s.drums(bells, 0, 2, 3)
    s.melody(0, REED, WW_UP, 5, vel=100)
    t = 6
    for i, (words, ch) in enumerate(((WW_A, WW_CA), (WW_B, WW_CB), (WW_A, WW_CA)) * 2):
        s.tr = 5 if i < 3 else 7
        if i == 2 or i == 5:
            s.drums({49: 'x...'}, t, 1, 3)
        s.chords(ch, t, 3, waltz)
        s.drums(bells, t, 8, 3)
        if i:
            s.chords(ch, t, 3, pads)
        if i in (1, 4):
            s.chords(ch, t, 3, sparkle)
        else:
            s.melody(5, GLOCK, words, t, up=12, vel=58, beep=False)
        if i >= 2:
            s.melody(6, LEAD, words, t, vel=36, beep=False)
        end = t + 24
        if i % 3 == 2:                              # the upbeat belongs to the key that follows
            words = words.replace('G4:2 D4 |', 'G4:2 - |')
        s.melody(0, REED, words, t, vel=92)
        t = end
        if i == 2:
            s.tr = 7
            s.melody(0, REED, WW_UP, t - 1, vel=100)
    s.tr = 0
    return s


# Mykola Leontovych, "Shchedryk", 1916, after a folk chant. Three beats in a bar.
SH = 'Bb4 A4:.5 Bb4:.5 G4 |'
SH_HI = 'D5 C5:.5 D5:.5 Bb4 |'
SH_B = 'G5 G5:.5 F5:.5 Eb5 | D5 D5:.5 C5:.5 Bb4 | C5 C5:.5 D5:.5 C5 | G4 G4:.5 G4:.5 G4 |'
SH_C = 'D4:.5 E4:.5 F#4:.5 G4:.5 A4:.5 Bb4:.5 | C5 Bb4 A4 |'
SH_CH = ['Gm', 'Gm/F', 'Eb', 'Gm/D']                # the bass goes down under the motif that stays


def shchedryk():
    """The boss."""
    s = Song(180)

    def gallop(s_, c, t, L):
        r = low(c)
        s_.add(1, GUITAR, [(i + o, d, r) for i in range(int(L)) for o, d in ((0, .5), (.5, .25), (.75, .25))], 94, t, .7)
        bassline(s_, c, t, L, 92)

    def ring(s_, c, t, L):
        s_.add(1, GUITAR, [(0, L, low(c))], 94, t, .97)
        bassline(s_, c, t, L, 92)
    D1 = {36: 'x..xx..xx..x', 38: '....X.......', 42: 'x.x.x.x.x.x.', 83: 'x...o...o...'}
    D2 = {36: 'xxxxxxxxxxxx', 38: '....X...X...', 83: 'x.o.x.o.x.o.'}
    ROLL = {36: 'x...x...x...', 38: 'x.x.xxxxXXXX'}
    HI = ['Gm', 'Eb', 'Bb', 'Bb/F']
    CL = ['Eb', 'Gm', 'Cm', 'Gm']
    s.drums({83: 'x.o.o.'}, 0, 8, 3)
    t = s.melody(5, MUSICBOX, SH * 4, 0, up=12, vel=104)
    s.chords(SH_CH, t, 3, pads)
    s.chords(SH_CH, t, 3, lambda s_, c, a, L: s_.add(2, BASS, [(0, L, low(c))], 90, a))
    s.drums(ROLL, t + 9, 1, 3)
    t = s.melody(5, MUSICBOX, SH * 4, t, up=12, vel=108)
    for part, ch, style, dr, up in ((SH * 8, SH_CH * 2, gallop, D1, 0), (SH_HI * 8, HI * 2, gallop, D1, 0),
                                    (SH_B * 2, CL * 2, ring, D2, 0), (SH_C * 2, ['D7'] * 4, gallop, D2, 0),
                                    (SH * 8, SH_CH * 2, ring, D2, 12), (SH_HI * 4 + SH_B, HI + CL, gallop, D2, 0)):
        n = len(ch)
        s.drums({49: 'x...'}, t, 1, 3)
        s.chords(ch, t, 3, style)
        s.chords(ch, t, 3, pads)
        s.drums(dr, t, n - 1, 3)
        s.drums(ROLL, t + 3 * n - 3, 1, 3)
        s.melody(5, GLOCK, part, t, up=0 if up else 12, vel=70, beep=False)
        t = s.melody(0, LEAD, part, t, vel=112, up=up)
    s.drums({49: 'x...'}, t, 1, 3)
    s.add(1, GUITAR, [(0, 6, low('Gm'))], 90, t)    # rings out, the bells lead back to the start
    s.chords(['Gm'], t, 6, pads)
    s.drums({83: 'x.o.o.'}, t, 2, 3)
    s.melody(5, MUSICBOX, SH * 2, t, up=12, vel=96, beep=False)
    return s


SONGS = {'D_INTROA': ('jingle_bells_dance', jingle_dance), 'D_E1M1': ('jingle_bells', jingle_rock), 'D_E1M2': ('deck_the_halls', deck_rock),
         'D_E1M8': ('shchedryk', shchedryk), 'D_INTER': ('sugar_plum', plum), 'D_VICTOR': ('we_wish_you', wish)}


# short beeper tunes for things that happen
CUES = {'pickup': (300, 'E6:.5 A6:.5'), 'hurt': (300, 'E5:.5 Eb5:.5 D5:.5'), 'level': (220, 'G5:.5 C6:.5 E6:.5 G6'),
        'dead': (150, 'G5 F#5 F5 E5:2')}


def songs(folder):
    out, info = {}, ''
    (Path(folder) / 'beeper').mkdir(parents=True, exist_ok=True)
    for lump, (name, f) in SONGS.items():
        s = f()
        out[lump] = s.midi()
        info += '%s %s %d\n' % (lump, name, round(s.end * 60000 / s.bpm))
        (Path(folder) / (name + '.mid')).write_bytes(out[lump])
        (Path(folder) / 'beeper' / (name + '.mid')).write_bytes(s.beeper())
    for name, (bpm, notes) in CUES.items():
        s = Song(bpm)
        s.melody(0, LEAD, notes, 0)
        (Path(folder) / 'beeper' / (name + '.mid')).write_bytes(s.beeper())
    out['SONGS'] = info.encode() + b'\0'                      # names and lengths in ms, for the beeper
    return out


if __name__ == '__main__':
    for k, v in songs(Path(__file__).parent.parent / 'music').items():
        print(k, len(v))

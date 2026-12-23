#!/usr/bin/env python3
"""Builds data/sleigh.wad from Freedoom's freedoom1.wad.

    tools/build_wad.py ../upstream/freedoom/freedoom-0.13.0/freedoom1.wad data/sleigh.wad

Takes three levels and only what they use, and dresses everything for Christmas.
No picture or song comes from anywhere else than Freedoom and the art_*.py and
music.py files next to this script."""
import re
import struct
import sys
from pathlib import Path
import numpy as np
import artlib
from artlib import *
from wadlib import Wad, patch, unpatch, textures, compose, write_wad

HERE = Path(__file__).resolve().parent
LEVELS = [('E1M1', 'E1M1'), ('E1M5', 'E1M2'), ('E1M8', 'E1M8')]      # from, to


def level_names():
    """From src/level_names.h, which has the switch for the other names."""
    t = (HERE.parent / 'src/level_names.h').read_text()
    kind = re.search(r'NAMES_WITHOUT_HELL (\d)', t)[1] == '1'
    n = {k: re.findall(r'LEVEL_NAME_%s "(.*)"' % k, t) for k in '123'}
    return {'E1M1': n['1'][not kind].upper(), 'E1M2': n['2'][not kind].upper(), 'E1M8': n['3'][0].upper()}


NAMES = level_names()
STRINGS = ['STARTAN1', 'STARGR1', 'BROWN96', 'BROWN1', 'GRAY1', 'STONE3', 'GSTONE1', 'BASE2', 'METAL2', 'SHAWN2']  # get lights


def nm(b):
    return b.split(b'\0')[0].decode('latin-1').upper()


def pack8(s):
    return s.encode().ljust(8, b'\0')


class World:
    def __init__(self, w):
        import art_world
        self.aw = art_world
        self.w = w
        self.tx = textures(w)
        self.plain, self.out, self.order = {}, {}, []
        self.new = {}
        self.flats = {}
        self.stats = {}
        self.masked = set()         # hang between two rooms, may be seen through

    def tex(self, n):
        return compose(self.w, self.tx[n])

    def base(self, n):
        if n not in self.plain:
            self.plain[n] = self.aw.walls(n, self.tex(n), self.tex)
        return self.plain[n]

    def use(self, n, kind=''):
        """-> name of the texture in our file. kind: '' plain, 'S' snow on top, 'D' only dusted, 'L' lights"""
        if n in ('-', ''):
            return '-'
        if n == 'SKY1':
            return n
        k = (n, kind)
        if k in self.new:
            return self.new[k]
        a = self.base(n)
        if kind == '':
            name = 'WRAPBLUE' if n == 'FIREBLU1' else n
            self.out[name] = a
        elif kind in 'SD':
            name = kind + 'N%03d' % len(self.new)
            self.out[name] = self.aw.snow_cap(a, 13 if a.shape[0] > 40 else max(3, a.shape[0] // 4), len(self.new)) if kind == 'S' else self.aw.snow_cap(a, 0, len(self.new), False)
        else:
            i = STRINGS.index(n)
            name = 'XLIT%dA' % i
            self.out[name] = self.aw.lights(a, 0)
            self.out['XLIT%dB' % i] = self.aw.lights(a, 1)
        self.new[k] = name
        return name

    def level(self, src, num):
        m = self.w.map(src)
        S = [list(struct.unpack_from('<hh8s8shhh', m['SECTORS'], i)) for i in range(0, len(m['SECTORS']), 26)]
        D = [list(struct.unpack_from('<hh8s8s8sh', m['SIDEDEFS'], i)) for i in range(0, len(m['SIDEDEFS']), 30)]
        L = [struct.unpack_from('<7h', m['LINEDEFS'], i) for i in range(0, len(m['LINEDEFS']), 14)]
        V = [struct.unpack_from('<hh', m['VERTEXES'], i) for i in range(0, len(m['VERTEXES']), 4)]
        out = [nm(s[3]) == 'F_SKY1' for s in S]
        height = lambda n: self.tx[n][1] if n in self.tx else 128
        count = 0
        for li, (v1, v2, fl, sp, tag, *sd) in enumerate(L):
            length = np.hypot(V[v1][0] - V[v2][0], V[v1][1] - V[v2][1])
            for k in (0, 1):
                if sd[k] < 0:
                    continue
                d = D[sd[k]]
                me = S[d[5]]
                him = S[D[sd[1 - k]][5]] if sd[1 - k] >= 0 else None
                t = [nm(x) for x in d[2:5]]                       # upper, lower, middle
                o = out[d[5]]
                yo = d[1]
                new = []
                for part, n in zip(('up', 'lo', 'mid'), t):
                    if n in ('-', '') or n == 'SKY1':
                        new.append(n or '-')
                        continue
                    H = height(n)
                    if part == 'mid':
                        top = yo + ((H - (me[1] - me[0])) if (fl & 16 and him is None) else 0)
                    elif part == 'up':
                        top = yo if fl & 8 or him is None else yo + H - (me[1] - him[1])
                    else:
                        top = yo + ((me[1] - him[0]) if fl & 16 and him else 0)
                    # how high this piece of wall is; the snow must not repeat half way down
                    tall = {'mid': me[1] - me[0], 'up': me[1] - him[1] if him else 0, 'lo': him[0] - me[0] if him else 0}[part]
                    kind = ''
                    masked = part == 'mid' and him is not None
                    if o and not masked and 'SW1' not in n and 'SW2' not in n and 'CRAT' not in n and 'FALL' not in n and not n.startswith('NUK'):
                        kind = 'S' if min(top % H, H - top % H) <= 5 and H >= 16 and tall <= H + 8 else 'D'
                    elif n in STRINGS and part == 'mid' and him is None and length >= 64 and me[1] - me[0] >= 72 and min(top % H, H - top % H) <= 24 and not sp:
                        # not everywhere: about every second long wall
                        if (li * 7 + num) % 5 < 3:
                            kind = 'L'
                            count += 1
                    new.append(self.use(n, kind))
                    if masked:
                        self.masked.add(new[-1])
                d[2:5] = [pack8(x) for x in new]
        for i, s in enumerate(S):
            f, c = nm(s[2]), nm(s[3])
            if out[i] and not f.startswith(('CRAT', 'NUKAGE', 'FWATER', 'STEP')):
                f = ('SNOW1', 'SNOW2', 'SNOW1', 'SNOW3', 'SNOW1')[i % 5]
            s[4] = min(255, s[4] + (56 if src == 'E1M8' else 32))                       # a bit brighter than the original
            s[2], s[3] = pack8(self.flat(f)), pack8(self.flat(c))
        m = dict(m)
        m['SECTORS'] = b''.join(struct.pack('<hh8s8shhh', *s) for s in S)
        m['SIDEDEFS'] = b''.join(struct.pack('<hh8s8s8sh', *d) for d in D)
        m['REJECT'] = m['REJECT'] if any(m['REJECT']) else bytes((len(S) ** 2 + 7) // 8)
        self.stats[src] = {'light strings': count, 'outdoor sectors': sum(out)}
        return m

    def flat(self, f):
        aw = self.aw
        f = 'ICE1' if f == 'FWATER1' else f                 # frozen, so it does not flow
        if f in self.flats or f == 'F_SKY1':
            return f
        if f[:5] == 'SNOW1':
            a = aw.snow_flat(1)
        elif f == 'SNOW2':
            a = aw.snow_flat(1, prints=1)
        elif f == 'SNOW3':
            a = aw.snow_flat(4)
        elif f == 'CRATOP1':
            a = aw.gift_top((206, 26, 32), (248, 202, 60), (255, 190, 190))
        elif f == 'CRATOP2':
            a = aw.gift_top((30, 128, 52), (230, 36, 40), (150, 226, 160))
        elif f in ('FLAT5_3', 'SFLR6_4'):
            a = aw.knit_flat((190, 24, 30), (28, 124, 48), (246, 246, 250))
        elif f in ('NUKAGE1', 'SLIME01', 'LAVA1'):
            if f == 'NUKAGE1':
                for k in (1, 2):
                    self.flats['NUKAGE%d' % (k + 1)] = aw.cocoa(k)
                a = aw.cocoa(0)
            else:
                return self.flat('NUKAGE1')
        elif f == 'ICE1':
            a = aw.snow_flat(6, ice=1)
        elif f.startswith('DEM1'):
            a = aw.snow_flat(4)
        else:
            a = np.frombuffer(self.w.get(f), np.uint8).reshape(64, 64)
        self.flats[f] = a
        return f


def main(src, dst):
    w = Wad(src)
    base = np.frombuffer(w.get('PLAYPAL'), np.uint8).reshape(-1, 256, 3)
    artlib.init(base[0])
    import art_items
    import art_monsters
    import art_world as aw
    import music
    import sounds as snd

    # Being hurt feels cold: the red flashes become icy blue.
    pals = base.astype(float).copy()
    for i in range(1, 9):
        k = i / 11
        pals[i] = base[0] * (1 - k) + np.array([150., 196, 255]) * k
    lumps = [('SLEIGH', b'Sleigh the Demons'), ('PLAYPAL', pals.round().astype(np.uint8).tobytes()), ('COLORMAP', w.get('COLORMAP')), ('GENMIDI', b'')]
    P = lambda n, a, lo=0, to=0: lumps.append((n, patch(np.asarray(a, np.int16), lo, to)))

    # levels
    wo = World(w)
    for i, (a, b) in enumerate(LEVELS):
        m = wo.level(a, i)
        lumps.append((b, b''))
        for k in ('THINGS', 'LINEDEFS', 'SIDEDEFS', 'VERTEXES', 'SEGS', 'SSECTORS', 'NODES', 'SECTORS', 'REJECT', 'BLOCKMAP'):
            lumps.append((k, m[k]))
    # both states of the switches in use
    for n in [n for n in wo.out if re.match('SW[12]', n)]:
        wo.use(('SW2' if n[2] == '1' else 'SW1') + n[3:])
    if 'SFALL1' in wo.out:
        for k in (1, 2, 3):
            wo.out['SFALL%d' % (k + 1)] = aw.fall_of((74, 36, 14), (170, 110, 66), k)
    if 'WFALL1' in wo.out:
        for k in (1, 2, 3):
            wo.out['WFALL%d' % (k + 1)] = aw.fall_of((90, 140, 210), (236, 246, 255), k)
    wo.out['SKY1'] = aw.sky()

    # textures: each one is a single picture, so the engine needs no composites
    names = ['AASTINKY'] + sorted(wo.out)                         # number 0 is never drawn
    wo.out['AASTINKY'] = np.zeros((16, 16), np.int16)
    tex, ofs, pn = b'', [], []
    for i, n in enumerate(names):
        a = wo.out[n]
        ofs.append(4 + 4 * len(names) + len(tex))
        tex += struct.pack('<8sIHHIH', pack8(n), 0, a.shape[1], a.shape[0], 0, 1) + struct.pack('<hhHHH', 0, 0, i, 1, 0)
        pn.append(pack8('W%05d' % i))
    lumps.append(('TEXTURE1', struct.pack('<I', len(names)) + struct.pack('<%dI' % len(ofs), *ofs) + tex))
    lumps.append(('PNAMES', struct.pack('<I', len(pn)) + b''.join(pn)))

    # sprites
    spr = art_monsters.monsters(w, ['POSS', 'SPOS', 'TROO', 'SARG', 'BOSS'])
    spr.update(art_items.items(w))
    spr.update(art_items.weapons(w))
    for n in w.between('S_START', 'S_END'):
        if n[:4] in 'BKEY RKEY COLU CBRA TBLU TGRN TRED SMBT SMGT SMRT ELEC TFOG IFOG'.split() and n not in spr:
            spr[n] = w.pic(n)
            if n[:4] in ('SMRT', 'TRED', 'SMGT', 'TGRN'):
                spr[n] = (art_items.torch(spr[n][0], n[:4] in ('SMGT', 'TGRN')), *spr[n][1:])
    c = Canvas(46, 16)
    c.tube([(3, 11), (34, 9)], 3, stripe=(*art_items.CANDY, 7))
    c.tube([(34, 9), (39, 8), (42, 5), (41, 2.4), (38, 2.6)], 1.6, stripe=(*art_items.CANDY, 5))
    c.ball(17, 9.4, 3.6, (30, 140, 54), ry=2.4)
    c.ball(23, 9.4, 3.6, (30, 140, 54), ry=2.4)
    c.ball(20, 9.6, 2.2, GOLD)
    c.outline()
    spr['SHOTA0'] = art_items.bottom(crop(c.idx())[0])
    lumps.append(('S_START', b''))
    for n in sorted(spr):
        P(n, *spr[n])
    lumps.append(('S_END', b''))

    lumps.append(('P_START', b''))
    for i, n in enumerate(names):
        a = wo.out[n]
        if a.shape[0] < 128 and (a >= 0).all() and n not in wo.masked:
            # The engine always reads 128 rows of a wall: repeat short ones, or
            # it shows whatever comes next in the file.
            a = np.tile(a, (128 // a.shape[0] + 1, 1))[:128]
        P('W%05d' % i, a)
        lumps[-1] = (lumps[-1][0], lumps[-1][1] + (bytes(128) if (a < 0).any() or a.shape[0] < 128 else b''))
    lumps.append(('P_END', b''))
    wo.flats['F_SKY1'] = np.zeros((64, 64), np.uint8)
    wo.flat('SNOW1')
    lumps.append(('F_START', b''))
    for n in sorted(wo.flats):
        lumps.append((n, wo.flats[n].astype(np.uint8).tobytes()))
    lumps.append(('F_END', b''))

    # title, menus, texts
    P('TITLEPIC', aw.title(spr))
    P('TITLEBG', aw.title(spr, False))
    P('QRBACK', aw.lobby(spr))
    P('QRTOUCH', aw.touch_field())
    G, W_, R = (250, 210, 80), (240, 244, 255), (236, 60, 60)
    P('CREDIT', aw.page([(8, 'SLEIGH THE DEMONS', 14, G), (38, 'THEY STOLE CHRISTMAS.', 8, W_), (52, 'TAKE IT BACK.', 8, R),
                         (76, 'LEVELS, MONSTERS, SOUNDS:', 6, G), (88, 'THE FREEDOOM PROJECT', 7, W_),
                         (106, 'MUSIC: PIERPONT, TCHAIKOVSKY,', 6, W_), (117, 'LEONTOVYCH, TRADITIONAL', 6, W_),
                         (136, 'CHRISTMAS ART AND THE REST:', 6, G), (148, 'KILN OS', 7, W_), (174, 'LICENCES: SEE THE ABOUT PAGE', 6, (160, 186, 230))]))
    # two pages: the phone and the printer first, then the keyboard
    a = aw.page([(3, 'HOW TO PLAY', 13, G), (26, 'PHONE', 9, (120, 220, 140)), (41, 'STICK: WALK AND TURN', 8, W_), (55, 'SLIDE ON THE RIGHT: TURN', 8, W_),
                 (69, 'BUTTONS: THROW, OPEN, RUN', 8, W_), (87, "THE PRINTER'S TOUCH SCREEN", 9, (120, 220, 140)), (181, 'EXIT: HOLD 1 SECOND', 8, W_)])
    m = aw.touch_map()
    over(a, m, 160 - m.shape[1] // 2, 104)
    P('HELP2', a)
    P('HELP1', aw.page([(3, 'HOW TO PLAY', 13, G), (26, 'KEYBOARD', 9, (120, 220, 140)), (41, 'ARROWS OR W A S D: MOVE', 8, W_), (55, 'CTRL OR X: THROW', 8, W_),
                        (69, 'SPACE OR E: OPEN DOORS', 8, W_), (83, 'SHIFT: RUN   1-7: TOY', 8, W_), (97, 'TAB: MAP   ESC: MENU', 8, W_), (120, 'COCOA AND GINGERBREAD', 8, (120, 220, 140)),
                        (134, 'MAKE YOU WARM AGAIN.', 8, (120, 220, 140)), (155, 'BIG PRESENTS EXPLODE!', 8, R)]))
    b = aw.scene(seed=21)
    P('WIMAP0', quant(rgb_of(b) * .6))
    P('M_DOOM', aw.small_logo())
    L = aw.label
    for n, s in {'M_NGAME': 'NEW GAME', 'M_OPTION': 'OPTIONS', 'M_LOADG': 'LOAD GAME', 'M_SAVEG': 'SAVE GAME', 'M_RDTHIS': 'HOW TO PLAY', 'M_QUITG': 'QUIT',
                 'M_NEWG': 'NEW GAME', 'M_JKILL': 'SILENT NIGHT', 'M_ROUGH': 'NICE LIST', 'M_HURT': 'NAUGHTY LIST', 'M_ULTRA': 'LUMP OF COAL', 'M_NMARE': 'KRAMPUS!',
                 'M_ENDGAM': 'END GAME', 'M_MESSG': 'MESSAGES:', 'M_DETAIL': 'DETAIL:', 'M_SCRNSZ': 'SCREEN SIZE', 'M_MSENS': 'MOUSE SPEED', 'M_SVOL': 'SOUND',
                 'M_SFXVOL': 'EFFECTS', 'M_MUSVOL': 'MUSIC', 'M_PAUSE': 'PAUSE'}.items():
        P(n, L(s))
    for n, s in {'M_SKILL': 'HOW NAUGHTY?', 'M_OPTTTL': 'OPTIONS', 'M_EPISOD': 'CHOOSE'}.items():
        P(n, L(s, 11, 3.4, (40, 170, 70)))
    for n, s in {'M_GDHIGH': 'HIGH', 'M_GDLOW': 'LOW', 'M_MSGON': 'ON', 'M_MSGOFF': 'OFF'}.items():
        P(n, L(s, 10, 3.1, G))
    for k in (0, 1):
        P('M_SKULL%d' % (k + 1), aw.bauble_cursor(k), 0, 0)
    # intermission
    for k in range(9):
        t = {0: NAMES['E1M1'], 1: NAMES['E1M2'], 7: NAMES['E1M8']}.get(k)
        if t:
            P('WILV0%d' % k, aw.label(t, 13, 3.8, (250, 210, 80), 1.6))
    for n, s in {'WIF': 'FINISHED', 'WIENTER': 'NEXT:', 'WIOSTK': 'DEMONS', 'WIOSTI': 'PRESENTS', 'WIOSTS': 'SECRETS', 'WISCRT2': 'SECRETS', 'WITIME': 'TIME', 'WIPAR': 'PAR',
                 'WISUCKS': 'SLOW', 'WIKILRS': 'K', 'WIVCTMS': 'V', 'WIMSTT': 'TOTAL', 'WIFRGS': 'FRAGS'}.items():
        P(n, L(s, 11, 3.3))
    for i in range(10):
        a = lettering(str(i), 10, 3.2, fill_flat(W_), (30, 6, 12), pad=1).idx()
        P('WINUM%d' % i, a)
    P('WIPCNT', lettering('%', 10, 2.4, fill_flat(W_), (30, 6, 12), pad=1).idx())
    P('WICOLON', lettering(':', 10, 3.2, fill_flat(W_), (30, 6, 12), pad=1).idx())
    P('WIMINUS', lettering('-', 10, 3, fill_flat(W_), (30, 6, 12), pad=1).idx())
    dot = np.full((1, 1), -1, np.int16)
    for i in range(4):
        P('STPB%d' % i, dot)
        P('WIBP%d' % (i + 1), dot)
    for n in ('WIURH0', 'WIURH1', 'WISPLAT'):
        P(n, dot)

    # status bar
    for n, _, s in w.dir:
        if not s or any(n == x[0] for x in lumps):
            continue
        if n == 'STBAR':
            P(n, aw.bar(w.pic(n)[0]))
        elif n == 'STARMS':
            a = w.pic(n)[0]
            aw.word(a, 'TOYS', 2, a.shape[0] - 8, a.shape[1] - 4)
            P(n, a)
        elif n.startswith('STF') and not n.startswith('STFB'):
            P(n, aw.face(w.pic(n)[0], n), 5, 0)
        elif n.startswith(('STT', 'STG', 'STY', 'STKEYS', 'STARMS', 'STFB', 'AMMNUM', 'BRDR_', 'M_THERM', 'M_LS', 'M_CELL', 'STDISK', 'STCDROM')):
            lumps.append((n, w.get(n)))
    white = int(quant(np.array([[252., 252, 255]]))[0])
    for i in range(33, 96):
        P('STCFN%03d' % i, small_letter(chr(i), white))
    P('STCFN121', small_letter('|', white))
    # songs and sounds
    for n, b in music.songs(HERE.parent / 'music').items():
        lumps.append((n, b))
    lumps += list(snd.sounds(w, HERE.parent).items())
    lumps.append(('ENDOOM', bytes(4000)))
    Path(dst).parent.mkdir(exist_ok=True)
    write_wad(dst, lumps)
    tot = {}
    for n, b in lumps:
        k = 'walls' if re.match(r'W\d{5}', n) else 'sprites' if n in spr else 'flats' if n in wo.flats else 'sounds' if n[:2] == 'DS' else 'songs' if n[:2] == 'D_' else 'levels' if n in ('SEGS', 'NODES', 'THINGS', 'LINEDEFS', 'SIDEDEFS', 'VERTEXES', 'SSECTORS', 'SECTORS', 'REJECT', 'BLOCKMAP') else 'screens'
        tot[k] = tot.get(k, 0) + len(b)
    print('%s: %d lumps, %d KB' % (dst, len(lumps), Path(dst).stat().st_size // 1024), {k: '%d KB' % (v // 1024) for k, v in tot.items()}, wo.stats)


if __name__ == '__main__':
    main(*sys.argv[1:3])

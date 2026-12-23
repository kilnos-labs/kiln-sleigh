#!/usr/bin/env python3
"""The one-voice beeper files as square waves, like a piezo plays them.
    python3 music/beeper.py FOLDER_WITH_MID FOLDER_FOR_WAV"""
import array
import sys
import wave
from pathlib import Path

RATE = 44100
for f in sorted(Path(sys.argv[1]).glob('*.mid')):
    b, p, tick, us, ev = f.read_bytes(), 22, 0, 500000, []

    def vlq():
        global p
        v = 0
        while True:
            c = b[p]
            p += 1
            v = v << 7 | c & 127
            if c < 128:
                return v
    while p < len(b):
        tick += vlq()
        st = b[p]
        if st == 255:
            kind = b[p + 1]
            p += 2
            n = vlq()
            if kind == 0x51:
                us = int.from_bytes(b[p:p + n], 'big')
            p += n
        elif st >> 4 == 12:
            p += 2
        else:
            ev.append((tick, b[p + 1] if st >> 4 == 9 else 0))
            p += 3
    sec = us / 1e6 / int.from_bytes(b[12:14], 'big')
    out, phase = array.array('h', bytes(2 * int((tick * sec + .2) * RATE))), 0.
    for (a, n), (z, _) in zip(ev, ev[1:] + [(tick, 0)]):
        hz = 440 * 2 ** ((n - 69) / 12) if n else 0
        for i in range(int(a * sec * RATE), int(z * sec * RATE)):
            if n:
                phase = (phase + hz / RATE) % 1
                out[i] = 5000 if phase < .5 else -5000
    with wave.open(str(Path(sys.argv[2]) / f'beeper_{f.stem}.wav'), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(out.tobytes())

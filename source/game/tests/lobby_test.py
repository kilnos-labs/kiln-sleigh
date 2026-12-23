"""QR screen and toolhead switch, with a stand-in for the program that owns the printer."""
import json
import re
import socket
import sys
import tempfile
import time
import base64
import os
from pathlib import Path
import subprocess
import numpy as np
sys.argv = ['x']
src = (Path(__file__).resolve().parent / 'iface_test.py').read_text().split('\nwith tempfile')[0]
exec(compile(src.replace('Path(__file__)', 'Path(%r)' % str(Path(__file__).resolve())), 'iface', 'exec'))  # start, lines, finger


class Page:
    def __init__(self):
        c = self.c = socket.create_connection(('127.0.0.1', int(PORT)))
        c.sendall(b'GET /ws HTTP/1.1\r\nHost: x\r\nSec-WebSocket-Key: ' + base64.b64encode(os.urandom(16)) + b'\r\n\r\n')
        c.settimeout(.05)
        self.buf, self.w = b'', None
        self.pump(.3)

    def say(self, *b):
        self.c.sendall(bytes([0x82, 0x80 | len(b), 0, 0, 0, 0, *b]))

    def pump(self, s):
        t = time.time()
        while time.time() - t < s:
            try:
                self.buf += self.c.recv(65536)
            except TimeoutError:
                pass
        b = self.buf.split(b'\r\n\r\n', 1)[-1]
        while len(b) > 2:
            n, h = b[1] & 127, 2
            if n == 126:
                n, h = b[2] << 8 | b[3], 4
            if len(b) < h + n:
                break
            m = b[h:h + n]
            if m[:1] == b'W':
                self.w = (m[1], m[2], m[3], m[5:].decode())
            elif b[0] & 15 == 9:
                self.c.sendall(bytes([0x8a, 0x80, 0, 0, 0, 0]))
            b = b[h + n:]
        self.buf = b'\r\n\r\n' + b
        return self.w


white = lambda h: np.fromfile(h + '/screen', '<u2').reshape(480, 800)[25, 30:390]
qr = lambda h: bool((white(h) == 0xffff).all())
NA, OFF, HOMING, ON, FAIL = range(5)
D = ord('d')
with tempfile.TemporaryDirectory() as h:
    p, a, w = start(h)
    a.send(b'A 192.168.7.8\nS motion off\n'); time.sleep(1.2)
    assert qr(h), 'QR at the start'
    pic = Path(h, 'screen').read_bytes()
    a.send(b'A 127.0.0.1\nA 100.99.1.2\n'); time.sleep(3.6)
    a.send(b'A 192.168.7.9\n'); time.sleep(3.6)
    box = lambda b: np.frombuffer(b, '<u2').reshape(480, 800)[15:380, 20:400]
    assert not (box(pic) == box(Path(h, 'screen').read_bytes())).all(), 'follows a new address'
    a.send(b'A -\n'); time.sleep(3.6)
    no = box(Path(h, 'screen').read_bytes())
    assert (no[60:120] == 0xffff).all() or (no != box(pic)).any()
    a.send(b'A 192.168.7.8\n')
    lines(a, .1)
    # exit works here too, a stray tap does not
    finger(w, 760, 30); time.sleep(.3); finger(w, 0, 0, 0); time.sleep(.3)
    assert p.poll() is None
    # a phone comes
    g = Page(); time.sleep(.6)
    assert not qr(h), 'QR gone with a page'
    assert g.pump(.2)[0] == OFF
    # moves: nothing without the answered question, nothing in the first five seconds
    g.say(D, 100, 0); g.pump(.3)
    g.say(D, 100, 1); g.pump(.3)
    assert not any(x.startswith('W') for x in lines(a, .2)) and 'wait' in g.w[3], g.w
    for _ in range(3):                                      # into a level
        for k in (13, 13, 13):
            pass
    g.say(ord('k'), 1, 27); g.pump(.1); g.say(ord('k'), 0, 27); g.pump(.2)
    for _ in range(2):
        g.say(ord('k'), 1, 13); g.pump(.1); g.say(ord('k'), 0, 13); g.pump(.3)
    g.say(ord('k'), 1, 0xac)
    g.pump(4.8)
    l = lines(a, .1)
    assert not any(x[0] == 'M' for x in l), 'no moves while off'
    g.say(D, 100, 1); g.pump(.2)
    assert lines(a, .2).count('W motion 1') == 1
    a.send(b'S motion homing 40\n'); assert g.pump(.3)[:2] == (HOMING, 40)
    assert not any(x[0] == 'M' for x in lines(a, .6))
    a.send(b'S motion on\n'); assert g.pump(.3)[0] == ON
    l = lines(a, 1.5)
    m = [abs(float(x.split()[1])) for x in l if x[0] == 'M']
    assert m and max(m) > 10, l
    g.say(D, 40, 0); g.pump(1.5)                            # gentler, no new question
    assert g.w[2] == 40 and not any(x[0] == 'W' for x in lines(a, .1))
    # another device takes over: off, at once
    g.say(ord('k'), 0, 0xac)
    b = Page(); b.pump(8.6); lines(a, .05)
    b.say(ord('t')); b.pump(.4)
    l = lines(a, .4)
    assert 'W motion 0 takeover' in l and 'R' in l, l
    g.pump(.2); g.say(D, 100, 1); g.pump(.3)
    assert not any(x == 'W motion 1' for x in lines(a, .2)), 'only the player may ask'
    a.send(b'S motion off\n'); b.pump(5.3)
    b.say(D, 40, 1); b.pump(.2); assert 'W motion 1' in lines(a, .2)
    a.send(b'S motion fail The nozzle is still warm (62 C). <b>Try again</b> when it is below 50.\n')
    assert b.pump(.3) == (FAIL, 255, 0, 'The nozzle is still warm (62 C). <b>Try again</b> when it is below 50.'), b.w
    b.say(D, 40, 1); b.pump(.2); a.send(b'S motion on\n'); b.pump(.3); lines(a, .1)
    b.c.close(); time.sleep(.3)
    assert 'W hold' in lines(a, .5), 'player gone'
    g.c.close(); time.sleep(11)
    assert 'W motion 0 away' in lines(a, .3), 'gone for good'
    time.sleep(5.7)
    assert not qr(h); time.sleep(5)
    assert qr(h), 'QR again after 20 s'
    # play with the touch screen instead
    tap(w, 400, 440); time.sleep(.6)
    assert not qr(h), 'touch screen chosen'
    finger(w, 760, 30); assert p.wait(3) == 0
print('ok')

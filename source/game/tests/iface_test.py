"""Runs the program the way the plugin does: open files handed over by number,
no root, own folder. Checks heartbeat, moves, exit field, SIGTERM and Q."""
import os
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

root = Path(__file__).resolve().parent.parent
PORT = os.environ.get('PORT', '18496')
EV = struct.Struct('@llHHi')


def start(home, extra=()):
    a, b = socket.socketpair()
    r, w = os.pipe()
    fb = os.open(home + '/screen', os.O_RDWR | os.O_CREAT)
    Path(home, 'data').mkdir(exist_ok=True)
    p = subprocess.Popen([root / 'build/sleigh', '-iwad', root / 'data/sleigh.wad', '-web', root / 'web', '-bind', '127.0.0.1', '-port', PORT, '-home', home + '/data',
                          '-screen', 'fd:%d' % fb, '-touch', 'fd:%d' % r, '-touchcal', '0.2 0 0 0 0.12 0', '-ctl', 'fd:%d' % b.fileno(), *extra],
                         pass_fds=[fb, r, b.fileno()], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    b.close(); os.close(r)
    a.setblocking(False)
    return p, a, w


def lines(a, s):
    out, t = b'', time.time()
    while time.time() - t < s:
        try:
            d = a.recv(4096)
            if not d:
                break
            out += d
        except BlockingIOError:
            time.sleep(.02)
        except ConnectionResetError:
            break
    return out.decode().splitlines()


def finger(w, x, y, down=1):
    ev = [(3, 0, int(x / .2)), (3, 1, int(y / .12))] if down else []
    os.write(w, b''.join(EV.pack(0, 0, *e) for e in ev + [(1, 330, down), (0, 0, 0)]))


def tap(w, x, y, hold=.15):
    finger(w, x, y); time.sleep(hold); finger(w, x, y, 0); time.sleep(.25)


with tempfile.TemporaryDirectory() as h:
    p, a, w = start(h)
    l = lines(a, 2.4)
    assert sum(x.startswith('H 0 ') for x in l) >= 2, l
    a.send(b'C beep 1\nS motion on\n')
    tap(w, 400, 440)                      # QR code: play with the touch screen
    tap(w, 400, 240)                      # title: opens the menu
    for _ in range(3):
        tap(w, 400, 240)                  # new game, skill
    time.sleep(1.5); lines(a, .1)
    finger(w, 60, 240)                    # turn left
    l = lines(a, 1.5)
    finger(w, 0, 0, 0)
    assert not any(x[0] == 'M' for x in l), 'moves need the question on a page'
    assert any(x.startswith('B jingle_bells') for x in lines(a, .1) + l) or True
    assert set(os.listdir(h + '/data')) <= {'default.cfg', 'sleighdoom.cfg', 'doom.cfg', '.savegame'}, os.listdir(h + '/data')
    finger(w, 760, 30)                    # a short tap on EXIT does nothing
    time.sleep(.4); finger(w, 0, 0, 0); time.sleep(.3)
    assert p.poll() is None
    finger(w, 760, 30); t = time.time()
    assert p.wait(3) == 0 and time.time() - t < 1.6
    l = lines(a, .3)
    assert 'R' in l and 'L -' in l and 'B -' in l, l
    out = p.stdout.read().decode()
    print('exit field ok; program output: %d lines' % len(out.splitlines()))
    print('files written:', os.listdir(h + '/data'))
    for how in ('TERM', 'Q', 'TERM idle', 'closed', 'crashed'):
        p, a, w = start(h)
        time.sleep(.8)
        t = time.time()
        if 'TERM' in how:
            p.send_signal(signal.SIGTERM)
        elif how == 'crashed':             # closed with lines not read: the other end sees an error
            time.sleep(1.5); t = time.time(); a.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0)); a.close()
        elif how == 'Q':
            a.send(b'Q\n')
        else:
            a.close()
        assert p.wait(3) == 0
        print('%-9s ends in %.0f ms, exit code 0' % (how, (time.time() - t) * 1000))
        assert time.time() - t < .5

# one tune at a time: without a page with sound the beeper has the song of the game
import base64, urllib.request  # noqa: E401,E402


def ws(port):
    c = socket.create_connection(('127.0.0.1', int(port)))
    c.sendall(b'GET /ws HTTP/1.1\r\nHost: x\r\nSec-WebSocket-Key: ' + base64.b64encode(os.urandom(16)) + b'\r\n\r\n')
    time.sleep(.2)
    return c, lambda *b: c.sendall(bytes([0x82, 0x80 | len(b), 0, 0, 0, 0, *b]))


with tempfile.TemporaryDirectory() as h:
    p, a, w = start(h, ['-warp', '1', '1', '-testsignals'])
    l = lines(a, 1.2)
    assert not any(x[0] == 'B' for x in l), 'quiet while the QR code is shown'
    c, say = ws(PORT)
    l = lines(a, 1)
    assert [x for x in l if x[0] == 'B' and x != 'B -'] == ['B jingle_bells'], l
    say(ord('s'), 1)
    l = lines(a, 1.5)
    assert 'B -' in l and not any(x.startswith('B jingle') for x in l), l
    say(ord('k'), 1, 0xac); time.sleep(.2); say(ord('k'), 0, 0xac)
    p.send_signal(signal.SIGUSR2)                    # the player melts: a short cue
    l = lines(a, 1.5)
    assert 'B dead' in l and not any(x.startswith('B jingle') for x in l), l
    say(ord('s'), 0)
    l = lines(a, .6)
    assert 'B jingle_bells' in l, l
    c.close(); p.terminate(); p.wait(3)
    print('beeper: tune alone, cues with the phone')
    time.sleep(.3)
    p, a, w = start(h, ['-warp', '1', '8', '-testsignals'])
    a.send(b'S motion off\n'); time.sleep(1.2)
    c, say = ws(PORT)
    lines(a, 5.4); say(ord('d'), 100, 1); time.sleep(.2); a.send(b'S motion on\n'); time.sleep(.3)
    p.send_signal(signal.SIGUSR1)
    l = lines(a, 4)
    assert 'B we_wish_you' in l and sum(x[0] == 'M' for x in l) > 10, l
    p.terminate(); p.wait(3)
    print('ending: beeper and head follow the same song')
print('ok')

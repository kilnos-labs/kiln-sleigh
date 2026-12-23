"""Stands in for the program that owns the printer, to look at the pages:
   fake_owner.py PORT [game options]. The first request fails, later ones home and go on."""
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
root = Path(__file__).resolve().parent.parent
a, b = socket.socketpair()
h = tempfile.mkdtemp()
p = subprocess.Popen([root / 'build/sleigh', '-iwad', root / 'data/sleigh.wad', '-web', root / 'web', '-home', h, '-screen', h + '/screen', '-bind', '127.0.0.1', '-port', sys.argv[1],
                      '-ctl', 'fd:%d' % b.fileno(), *sys.argv[2:]], pass_fds=[b.fileno()], stdout=subprocess.DEVNULL)
b.close()
a.sendall(b'A 192.0.2.56\nS motion off\n')
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
asked, buf = 0, b''
try:
    while True:
        d = a.recv(4096)
        if not d:
            break
        buf += d
        *ls, buf = buf.split(b'\n')
        for x in ls:
            if x == b'W motion 1':
                asked += 1
                if asked == 1:
                    time.sleep(.5)
                    a.sendall(b'S motion fail The nozzle is still warm (62 C). Try again when it is below 50.\n')
                else:
                    a.sendall(b'S motion homing 35\n'); time.sleep(3); a.sendall(b'S motion on\n')
            elif x.startswith(b'W motion 0'):
                a.sendall(b'S motion off\n' if x.endswith(b'player') else b'S motion fail Off: the phone was away for more than 10 seconds.\n')
            elif x == b'W kill':
                pass
finally:
    p.terminate()

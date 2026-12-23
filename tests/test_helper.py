#!/usr/bin/env python3
"""The root helper (src/sleighd.c) with a stand-in touch screen, game and
framebuffer in a folder of its own, no root: HelixScreen must be back after
every way a game can end, also when the helper's processes are killed at
random moments.

usage: python3 tests/test_helper.py [ROUNDS]      (random kills, default 12)
"""
import os
import random
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "src", "sleighd.c")
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 12
fails = 0
CC = shutil.which("gcc") or shutil.which("cc")
if CC is None:
    print("test_helper: no C compiler here, not run")
    sys.exit(0)
R = tempfile.mkdtemp(prefix="slgh")
os.environ["SLEIGH_ROOT"] = R
DAEMON = os.path.join(R, "sleighd")
HPID = R + "/var/run/helixscreen.pid"
HEXE = R + "/usr/lib/helixscreen/bin/helix-screen"
GEXE = R + "/data/ad5x/plugins/sleigh/bin/sleigh"


def check(name, cond, extra=""):
    global fails
    print("%s %s%s" % ("ok  " if cond else "FAIL", name,
                       "" if cond else " " + str(extra)))
    fails += not cond


def build():
    for d in ("run", "var/run", "etc/init.d", "usr/lib/helixscreen/bin",
              "dev/input", "data/ad5x/plugins/sleigh/bin",
              "home/klipper/printer_data", "sys/class/backlight/bl"):
        os.makedirs(os.path.join(R, d))
    subprocess.check_call([CC, "-O1", "-w", "-DSLEIGH_TEST",
                           '-DPORT="%s"' % os.environ.get("SLEIGH_PORT",
                                                          "8495"),
                           "-o", DAEMON,
                           SRC, "-lm"])
    for s, o in (("fake_helix.c", HEXE), ("fake_game.c", GEXE)):
        subprocess.check_call([CC, "-O1", "-w", "-o", o,
                               os.path.join(HERE, s)])
    with open(R + "/dev/fb0", "wb") as f:
        f.write(b"\0" * (800 * 480 * 4))
    # as S70helixscreen: a pid file, stop doesn't wait
    with open(R + "/etc/init.d/S70helixscreen", "w") as f:
        f.write("""#!/bin/sh
R=$SLEIGH_ROOT; PID=$R/var/run/helixscreen.pid; X=$R/usr/lib/helixscreen/bin/helix-screen
echo "$1" >> $R/rc.log
case "$1" in
start) [ -e $R/disabled ] && exit 0
  p=$(cat $PID 2>/dev/null)
  [ -n "$p" ] && [ "$(readlink /proc/$p/exe)" = "$X" ] && exit 0
  [ -e $R/failstart ] && { rm $R/failstart; exit 1; }
  sleep 0.2
  setsid $X </dev/null >/dev/null 2>&1 & echo $! > $PID ;;
stop) kill $(cat $PID) 2>/dev/null; rm -f $PID ;;
esac
exit 0
""")


def put(path, text):
    with open(os.path.join(R, path), "w") as f:
        f.write(text)


def exe(pid):
    try:
        return os.readlink("/proc/%d/exe" % pid)
    except OSError:
        return ""


def pids(path):
    """PIDs of our own temporary folder's program (by exe, never by name)"""
    out = []
    for p in os.listdir("/proc"):
        if p.isdigit() and exe(int(p)) == path:
            try:
                with open("/proc/%s/stat" % p) as f:
                    if f.read().rsplit(")", 1)[1].split()[0] == "Z":
                        continue
            except OSError:
                continue
            out.append(int(p))
    return out


def helix_ok():
    try:
        with open(HPID) as f:
            p = int(f.read())
    except (OSError, ValueError):
        return False
    return exe(p) == HEXE and pids(HEXE) == [p]


def until(cond, secs):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(.02)
    return False


def rc(what):
    subprocess.call(["/bin/sh", R + "/etc/init.d/S70helixscreen", what])


def daemon(what):
    return subprocess.call([DAEMON, what], timeout=60)


class Conn:
    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(R + "/run/sleigh/sock")
        self.s.settimeout(.05)
        self.log = ""

    def send(self, t):
        try:
            self.s.sendall(t.encode() + b"\n")
        except OSError:
            pass

    def wait(self, text, secs=15):
        def got():
            try:
                d = self.s.recv(4096)
                self.log += d.decode()
            except socket.timeout:
                pass
            except OSError:
                pass
            return text in self.log
        return until(got, secs)


def fresh(mode="play"):
    put("mode", mode)
    for f in ("rc.log", "got", "args"):
        if os.path.exists(R + "/" + f):
            os.unlink(R + "/" + f)
    if not helix_ok():
        rc("stop")
        until(lambda: not pids(HEXE), 3)
        rc("start")
        until(helix_ok, 3)


def over(name, c=None, reason=None, secs=20):
    if c is not None and reason:
        check("%s: reason %s" % (name, reason),
              c.wait("end " + reason + "\n", secs), c.log[-80:])
    check("%s: touch screen back, no game" % name,
          until(lambda: helix_ok() and not pids(GEXE), secs),
          (pids(HEXE), pids(GEXE)))
    # and it stays: nothing starts or stops it again
    time.sleep(.6)
    check("%s: and it stays" % name, helix_ok() and not pids(GEXE))


def play(mode="play", cal="0.2 0 -10 0 -0.12 500.5"):
    fresh(mode)
    c = Conn()
    c.send("start " + cal)
    if mode in ("play", "deaf"):
        check("%s: running" % mode, c.wait("state running"), c.log)
    return c


try:
    build()
    put("sys/class/backlight/bl/brightness", "0")
    put("sys/class/backlight/bl/bl_power", "1")
    put("sys/class/backlight/bl/max_brightness", "1")
    rc("start")
    until(helix_ok, 3)
    check("helper starts", daemon("start") == 0)
    check("a second start changes nothing",
          daemon("start") == 0 and len(pids(DAEMON)) == 2, pids(DAEMON))
    check("waiting costs no game and no screen",
          helix_ok() and not pids(GEXE))

    c = play()
    check("the screen is the game's", not pids(HEXE) and len(pids(GEXE)) == 1)
    with open(R + "/args") as f:
        a = f.read()
    check("arguments", "-screen\nfd:3\n" in a and "-ctl\nfd:5\n" in a
          and int(re.search(r"nice=(\d+)", a)[1]) >= 15 and "/printer_data/sleigh" in a, a)
    check("only its own files are open",
          re.findall(r"fd=(\d+)", a) == ["0", "1", "2", "3", "5"],
          re.findall(r"fd=(\d+)", a))
    c.send("g C motion 1")
    check("lines to the game", until(lambda: os.path.exists(R + "/got") and
          "C motion 1\n" in open(R + "/got").read(), 3))
    check("lines from the game", c.wait("g M 3 0 100"))
    with open(R + "/run/sleigh/game.log") as f:
        check("the game's log", f.read() == "hello log\n")
    second = Conn()
    second.send("start")
    time.sleep(.5)
    check("one game at a time", len(pids(GEXE)) == 1)
    second.s.close()
    c.send("stop")
    over("stop", c, "stopped")

    c = play(); c.send("kill"); over("kill", c, "stopped")
    c = play("exit"); over("the player leaves", c, "exit")
    c = play("crash"); over("the game crashes at once", c, "crashed")
    c = play(); os.kill(pids(GEXE)[0], signal.SIGKILL)
    over("kill -9 of the game", c, "crashed")
    c = play(); os.kill(pids(GEXE)[0], signal.SIGSTOP)
    over("the game hangs", c, "hung")
    c = play("deaf"); c.send("stop"); over("the game ignores TERM", c, "stopped")
    c = play(); c.s.close(); over("the connection is lost")
    c = play(); rc("start"); over("somebody starts the touch screen", c,
                                  "screen_taken")
    for bad in ("1 2 3", "1 2 3 4 5 6 7", "nan 0 0 0 0 0", "1 2 3 4 5 $(id)"):
        fresh(); c = Conn(); c.send("start " + bad)
        check("bad calibration refused: %s" % bad,
              c.wait("end bad_calibration") and helix_ok())
    fresh(); c = Conn(); c.send("run /bin/sh")
    check("unknown command refused", c.wait("end bad_command") and helix_ok())
    fresh(); c = Conn(); c.send("x" * 5000)
    check("too long a line refused", c.wait("end gone") and helix_ok())
    fresh()
    os.rename(GEXE, GEXE + ".x")
    c = Conn(); c.send("start"); over("the game program is missing", c, "crashed")
    os.rename(GEXE + ".x", GEXE)
    fresh(); os.rename(R + "/dev/fb0", R + "/dev/x")
    c = Conn(); c.send("start"); c.wait("end no_screen")
    os.rename(R + "/dev/x", R + "/dev/fb0")
    fresh()
    c = play(); put("failstart", ""); c.send("stop")
    over("the touch screen fails its first start", c, "stopped")

    # switched off before the game: stays off
    fresh(); rc("stop"); until(lambda: not pids(HEXE), 3)
    c = Conn(); c.send("start"); c.wait("state running"); c.send("stop")
    c.wait("end stopped")
    check("a touch screen that was off stays off", not pids(HEXE))

    # the two processes of the helper
    def main():
        with open(R + "/run/sleigh/pid") as f:
            return int(f.read())
    fresh()
    m = main(); os.kill(m, signal.SIGKILL)
    check("kill -9 of the waiting helper: replaced",
          until(lambda: len(pids(DAEMON)) == 2 and main() != m, 5))
    c = play(); m = main(); os.kill(m, signal.SIGKILL)
    over("kill -9 of the helper in a game")
    check("and the helper is whole again",
          until(lambda: len(pids(DAEMON)) == 2 and main() != m, 5))
    c = play(); g = [p for p in pids(DAEMON) if p != main()]
    os.kill(g[0], signal.SIGKILL)
    check("kill -9 of the guard: replaced, the game goes on",
          until(lambda: len(pids(DAEMON)) == 2 and g[0] not in pids(DAEMON),
                5) and len(pids(GEXE)) == 1)
    os.kill(main(), signal.SIGKILL)
    over("then kill -9 of the helper")

    # any moment, any one process
    rng = random.Random(7)
    bad = []
    for i in range(ROUNDS):
        fresh(); until(lambda: len(pids(DAEMON)) == 2, 5)
        c = Conn(); c.send("start"); wait = rng.uniform(0, 1.6)
        time.sleep(wait)
        who = rng.choice(["main", "main", "guard", "game", "helix"])
        ps = {"main": [main()], "game": pids(GEXE), "helix": pids(HEXE),
              "guard": [p for p in pids(DAEMON) if p != main()]}[who]
        for p in ps[:1]:
            os.kill(p, signal.SIGKILL)
        time.sleep(rng.uniform(0, .8))
        c.send(rng.choice(["stop", "kill"]))
        c.s.close()
        if not until(lambda: helix_ok() and not pids(GEXE) and
                     len(pids(DAEMON)) == 2, 20):
            bad.append((i, who, round(wait, 2), pids(HEXE), pids(GEXE),
                        pids(DAEMON)))
    check("%d random kills at random moments" % ROUNDS, not bad, bad)

    c = play()
    check("sleighd stop in a game", daemon("stop") == 0)
    over("sleighd stop")
    check("nothing left running or lying about",
          not pids(DAEMON) and not os.path.exists(R + "/run/sleigh"),
          os.listdir(R + "/run"))
finally:
    for path in (DAEMON, GEXE, HEXE):
        for _ in range(3):
            for p in pids(path):
                try:
                    os.kill(p, signal.SIGKILL)
                except OSError:
                    pass
            time.sleep(.05)
    shutil.rmtree(R, ignore_errors=True)
print("test_helper: %s" % ("FAILED %d" % fails if fails else "all passed"))
sys.exit(1 if fails else 0)

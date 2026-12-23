#!/usr/bin/env python3
"""The Moonraker part with stand-in Moonraker and Klipper objects, the real
root helper (built for this computer, no root) and either a stand-in game or,
with SLEIGH_GAME=<x86 build of the game>, the real one: refusals, start, what
ends a game, and that nothing is left behind.

usage: python3 tests/test_component.py
"""
import asyncio
import importlib.util
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
spec = importlib.util.spec_from_file_location("sleigh", os.path.join(
    PLUGIN, "moonraker", "components", "sleigh.py"))
sys.dont_write_bytecode = True
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)
fails = 0


def check(name, cond, extra=""):
    global fails
    print("%s %s%s" % ("ok  " if cond else "FAIL", name,
                       "" if cond else " " + str(extra)))
    fails += not cond


READY = {"webhooks": {"state": "ready"}, "print_stats": {"state": "standby"},
         "pause_resume": {"is_paused": False}, "extruder": {"target": 0.},
         "heater_bed": {"target": 0.}, "idle_timeout": {"state": "Idle"},
         "ad5x_resume": {"available": False, "file": ""},
         "ad5x_setup": {"state": "idle"}, "ad5x_soak": {"running": False},
         "ifs": {"busy": False}, "ad5x_plugins": {
             "api_version": "1.28", "job": {"state": "idle"}}}

# refusal(): each reason on its own
check("an idle printer may start", sl.refusal(READY) is None)
for name, obj, vals in (
        ("printing", "print_stats", {"state": "printing"}),
        ("paused", "print_stats", {"state": "paused"}),
        ("paused flag", "pause_resume", {"is_paused": True}),
        ("nozzle heating", "extruder", {"target": 200.}),
        ("bed heating", "heater_bed", {"target": 60.}),
        ("interrupted print", "ad5x_resume", {"available": True, "file": "a"}),
        ("blocked interrupted print", "ad5x_resume",
         {"available": False, "file": "a"}),
        ("setup wizard", "ad5x_setup", {"state": "waiting_user"}),
        ("heat soak", "ad5x_soak", {"running": True}),
        ("IFS busy", "ifs", {"busy": True}),
        ("macro running", "idle_timeout", {"state": "Printing"}),
        ("plugin job", "ad5x_plugins", {"job": {"state": "running"}}),
        ("Klipper down", "webhooks", {"state": "shutdown"})):
    check("refused: " + name, sl.refusal(dict(READY, **{obj: vals})))
check("refused: no status at all", sl.refusal({}))

for api, ok in (("1.9", False), ("1.12", False), ("1.19", False),
                ("1.27", False), ("1.28", True), ("1.100", True),
                ("2.0", True), ("", False), (None, False), ("x.y", False)):
    check("moves with plugin API %s: %s" % (api, "yes" if ok else "no"),
          sl.moves_possible({"api_version": api}) == ok)
check("moves without the plugin manager's object: no",
      not sl.moves_possible(None) and not sl.moves_possible({}))

# the touch calibration: HelixScreen's two steps as one matrix
inp = {"touch_range": {"min_x": 300, "max_x": 3700, "min_y": 3500,
                       "max_y": 600, "valid": True},
       "calibration": {"a": 1.02, "b": .01, "c": -5, "d": -.02, "e": .98,
                       "f": 4, "valid": True}}
m = sl.touch_matrix({"input": inp})


def helix(rx, ry):
    u = (rx - 300) * 799 / 3400
    v = (ry - 3500) * 479 / -2900
    return 1.02 * u + .01 * v - 5, -.02 * u + .98 * v + 4


check("touch: both steps in one", all(
    abs(m[0] * x + m[1] * y + m[2] - helix(x, y)[0]) < .01 and
    abs(m[3] * x + m[4] * y + m[5] - helix(x, y)[1]) < .01
    for x, y in ((300, 3500), (2000, 1000), (3700, 600))))
check("touch: broken settings give none", all(
    sl.touch_matrix(s) is None for s in (
        {}, {"input": 3}, {"input": {"touch_range": {"min_x": 1}}},
        {"input": {"touch_range": {"min_x": 1, "max_x": 1, "min_y": 0,
                                   "max_y": 9}}})))


# the address for the QR code
def routes(*rows):
    p = tempfile.mktemp()
    with open(p, "w") as f:
        f.write("Iface Dest Gw Flags Ref Use Metric Mask M W I\n")
        for name, dest, flags, metric in rows:
            f.write("%s %s 0102A8C0 %s 0 0 %d 00000000 0 0 0\n"
                    % (name, dest, flags, metric))
    return p


NETS = {"eth0": "192.0.2.7", "wlan0": "192.0.2.8", "x0": "100.99.1.2",
        "y0": "169.254.3.4"}
D = "00000000"
for name, rows, want in (
        ("the default route", [("eth0", D, "0003", 0)], "192.0.2.7"),
        ("the lower metric", [("wlan0", D, "0003", 600),
                              ("eth0", D, "0003", 100)], "192.0.2.7"),
        ("no VPN or container", [("tailscale0", D, "0003", 0),
                                 ("docker0", D, "0003", 1),
                                 ("wlan0", D, "0003", 600)], "192.0.2.8"),
        ("no 100.64/10, no link-local", [("x0", D, "0003", 0),
                                         ("y0", D, "0003", 1)], ""),
        ("no default route", [("eth0", "0002A8C0", "0001", 0)], "")):
    f = routes(*rows)
    check("address: " + name, sl.lan_address(f, NETS.__getitem__) == want)
    os.unlink(f)
check("reasons are one short line", sl.plain_reason(
    "x Sleigh: A\nB") == "A" and len(sl.plain_reason("z" * 999)) == 120)


# Mainsail's side menu: only our own entry comes and goes
def menu_test():
    d = tempfile.mkdtemp()
    p = os.path.join(d, ".theme", "navi.json")
    try:
        nv = sl.navi
        check("menu: added to nothing", nv.add(d) == "added" and
              json.load(open(p)) == [nv.ENTRY])
        check("menu: not twice", nv.add(d) == "there already" and
              len(json.load(open(p))) == 1)
        check("menu: removed without a trace",
              nv.remove(d).startswith("removed") and
              not os.path.exists(os.path.dirname(p)))
        mine = [{"title": "Kamera \u00e4", "href": "/cam", "position": 5},
                {"title": "Mine", "href": "/server/sleigh/page2"}, "odd"]
        os.makedirs(os.path.dirname(p))
        with open(p, "w") as f:
            json.dump(mine, f)
        os.chmod(p, 0o640)
        nv.add(d)
        check("menu: others stay in front", json.load(open(p)) ==
              mine + [nv.ENTRY] and os.stat(p).st_mode & 0o777 == 0o640)
        nv.remove(d)
        check("menu: others stay after it", json.load(open(p)) == mine)
        check("menu: nothing of ours to remove",
              nv.remove(d) == "nothing of ours")
        for text in ("{\"a\": 1}", "not json", ""):
            with open(p, "w") as f:
                f.write(text)
            nv.add(d), nv.remove(d)
            check("menu: a strange file is left alone (%r)" % text,
                  open(p).read() == text)
        with open(d + "/plugins.cfg", "w") as f:
            f.write("[include /data/ad5x/plugins/sleigh/plugi[n].cfg]\n")
        on = nv.plugin_off(d)
        open(d + "/plugins.cfg", "w").close()
        check("menu: knows when the plugin is off",
              on is False and nv.plugin_off(d) is True)
    finally:
        shutil.rmtree(d)


menu_test()


class Kapis:
    def __init__(self):
        self.scripts, self.st, self.cb = [], dict(READY), None
        self.fail, self.why, self.armed = "", "no", 1
        self.still = self.slow = 0.

    async def query_objects(self, objs, default=None):
        st = dict(self.st)
        st["gcode_macro _SLEIGH"] = {"armed": self.armed, "moved": 100.}
        st["toolhead"] = {"estimated_print_time": 100. + self.still}
        return {k: st.get(k, {}) for k in objs}

    async def subscribe_objects(self, objs, cb=None, default=None):
        self.cb = cb
        return {k: self.st.get(k, {}) for k in objs}

    async def run_gcode(self, script, default=None):
        self.scripts.append(script)
        await asyncio.sleep(self.slow if "ENABLE=1" in script else .002)
        if self.fail and self.fail in script:
            raise RuntimeError(self.why)
        return "ok"

    def set(self, obj, **v):
        self.st[obj] = dict(self.st[obj], **v)
        if self.cb:
            self.cb({obj: v}, 0.)


class Helper:
    busy = False

    def is_update_busy(self):
        return self.busy


class Server:
    def __init__(self, d):
        self.kapis, self.um = Kapis(), type("U", (), {"cmd_helper": Helper()})
        self.dir, self.ev, self.remote, self.ep = d, {}, {}, {}

    def lookup_component(self, name, default=None):
        me = self
        if name == "file_manager":
            return type("F", (), {
                "get_directory": lambda s, r: me.dir + "/config"})()
        if name == "machine":
            return type("M", (), {"get_system_info": lambda s: {"network": {
                "eth0": {"ip_addresses": [{"family": "ipv4", "address":
                         "192.0.2.7", "is_link_local": False}]}}}})()
        return {"klippy_apis": self.kapis,
                "update_manager": self.um}.get(name, default)

    def register_endpoint(self, path, methods, cb, **kw):
        self.ep[path] = cb

    def register_remote_method(self, n, cb):
        self.remote[n] = cb

    def register_event_handler(self, n, cb):
        self.ev[n] = cb

    def error(self, msg, code=400):
        e = RuntimeError(msg)
        e.code = code
        return e


class Config:
    def __init__(self, s):
        self.s = s

    def get_server(self):
        return self.s

    def getint(self, n, d=None, minval=None):
        return d


class Req:
    def __init__(self, **a):
        self.a = a

    def get_boolean(self, n, d=None):
        return self.a.get(n, d)


CC = shutil.which("gcc") or shutil.which("cc")
REAL = os.environ.get("SLEIGH_GAME", "")
PORT = int(os.environ.get("SLEIGH_PORT", "8495"))
sl.GAME_PORT = PORT


def setup(R):
    import re
    src = open(os.path.join(HERE, "test_helper.py")).read()
    # the stand-in tree and programs of test_helper.py's build()
    ns = {"os": os, "subprocess": subprocess, "CC": CC, "R": R, "HERE": HERE,
          "SRC": os.path.join(PLUGIN, "src", "sleighd.c"),
          "DAEMON": R + "/sleighd",
          "HEXE": R + "/usr/lib/helixscreen/bin/helix-screen",
          "GEXE": R + "/data/ad5x/plugins/sleigh/bin/sleigh"}
    exec(re.search(r"^def build\(\):.*?(?=^def )", src, re.S | re.M)[0], ns)
    ns["build"]()
    os.makedirs(R + "/config")
    p = R + "/data/ad5x/plugins/sleigh"
    os.makedirs(p + "/data")
    if REAL:
        shutil.copy(REAL, p + "/bin/sleigh")
        shutil.copy(os.path.join(PLUGIN, "data", "sleigh.wad"), p + "/data/")
        shutil.copytree(os.path.join(PLUGIN, "web"), p + "/web")
        # a touch panel nobody touches: with one, as on the printer, the game
        # goes on for a while without a page
        os.mkfifo(R + "/dev/input/event0")
        global TOUCH
        TOUCH = os.open(R + "/dev/input/event0", os.O_RDWR)
    else:
        with open(R + "/mode", "w") as f:
            f.write("play")
    subprocess.call(["/bin/sh", R + "/etc/init.d/S70helixscreen", "start"])
    time.sleep(.3)
    assert subprocess.call([R + "/sleighd", "start"]) == 0


def helix_up(R):
    try:
        with open(R + "/var/run/helixscreen.pid") as f:
            return os.readlink("/proc/%d/exe" % int(f.read())).endswith(
                "helix-screen")
    except (OSError, ValueError):
        return False


async def wait(cond, secs=15):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        await asyncio.sleep(.02)
    return False


async def main(R):
    sl.SOCKET = R + "/run/sleigh/sock"
    sl.SCREEN_SETTINGS = R + "/settings.json"
    sl.AGENT_DIR = R + "/agent"
    sl.RECOVERY_WRITE = R + "/none"
    sl.lan_address = lambda *a: "192.0.2.7"
    sl.MEMINFO = R + "/meminfo"
    with open(R + "/settings.json", "w") as f:
        json.dump({"input": inp}, f)

    def mem(mb):
        with open(R + "/meminfo", "w") as f:
            f.write("MemTotal: 1 kB\nMemAvailable: %d kB\n" % (mb * 1024))
    mem(110)
    os.makedirs(R + "/agent")
    sv = Server(R)
    c = sl.load_component(Config(sv))
    k = sv.kapis
    await c.component_init()
    await sv.ev["server:klippy_ready"]()

    async def refused(name, text):
        n = len(k.scripts)
        try:
            await c._start_request(Req())
            check("start refused: " + name, False)
        except RuntimeError as e:
            check("start refused: " + name, text in str(e) and e.code == 409
                  and helix_up(R) and len(k.scripts) == n, e)

    async def start(**a):
        await c._start_request(Req(**a))
        return await wait(lambda: c.state == "running")

    async def over(name, why):
        check("%s: over, the touch screen is back" % name, await wait(
            lambda: c.state == "idle" and not c.busy and helix_up(R)),
            c.status())
        check("%s: says why" % name, why in c.last_end, c.last_end)
        check("%s: no tunes left" % name,
              not os.path.exists(R + "/config/midi"))

    page = await c._page(Req())
    check("the start page", "Start the game" in page)
    mem(20)
    await refused("too little memory", "20 MB")
    mem(110)
    sv.um.cmd_helper.busy = True
    await refused("an update runs", "update")
    sv.um.cmd_helper.busy = False
    open(R + "/agent/install", "w").close()
    await refused("the update agent has work", "update")
    os.unlink(R + "/agent/install")
    k.st["print_stats"] = {"state": "printing"}
    await refused("a print runs", "print is running")
    k.st["print_stats"] = {"state": "standby"}

    check("start", await start())
    check("tunes are there", sorted(os.listdir(R + "/config/midi")) ==
          sorted("sleigh-%s.mid" % t for t in c.tunes) and
          {"pickup", "hurt", "level", "dead", "jingle_bells_dance"} <=
          set(c.tunes))
    await refused_running(c)
    check("no move before it is switched on", await quiet(k, "_SLEIGH_MOVE "))
    sent = []
    real_send = c._send
    c._send = lambda t: (sent.append(t), real_send(t))
    check("no web request can switch moves on",
          "/server/sleigh/moves" not in sv.ep)
    k.fail = "ENABLE=1"
    k.why = ("Error evaluating 'gcode_macro _SLEIGH_MOVES:gcode': gcode."
             "CommandError: Sleigh: The nozzle is still warm (62 C). Try "
             "again when it is below 50.")
    c.clients = 1
    c._on_game("W motion 1")
    await wait(lambda: c.moves == "off", 3)
    check("Klipper's refusal in plain words", sent[-1] == "g S motion fail "
          "The nozzle is still warm (62 C). Try again when it is below 50.",
          sent)
    check("and the state is put back",
          k.scripts[-1] == "_SLEIGH_MOVES ENABLE=0")
    k.fail = ""
    c._on_game("W motion 1")
    check("not twice in 3 s", "One moment" in sent[-1] and c.moves == "off")
    c.asked = -9.
    c.clients = 0
    c._on_game("W motion 1")
    check("not without a page", "Nobody" in sent[-1] and c.moves == "off")
    c.asked, c.clients = -9., 1
    c._on_game("W motion 1")
    check("homing is said", sent[-1] == "g S motion homing")
    c._on_game("W motion 0")
    await wait(lambda: c.moves == "off", 3)
    check("switched off during the homing: stays off",
          sent[-1] == "g S motion off" and
          k.scripts[-1] == "_SLEIGH_MOVES ENABLE=0", sent[-3:])
    c.asked = -9.
    c.clients = 1
    c._on_game("W motion 1")
    await wait(lambda: c.moves == "on", 3)
    check("moves on", sent[-1] == "g S motion on" and
          "_SLEIGH_MOVES ENABLE=1 CONFIRM=1" in k.scripts)
    # The page's connection drops, in tenths of the time here: gaps of 1 s
    # and 9 s, and one where the game never says that it is over
    logged = []
    grab = logging.Handler()
    grab.emit = lambda rec: logged.append(rec.getMessage())
    logging.getLogger().addHandler(grab)
    logging.getLogger().setLevel(logging.INFO)
    grace, sl.GRACE = sl.GRACE, 1.
    check("the helper's own limit is 12 s, the game's 10", grace == 12.)

    async def on():
        c.asked, c.clients = -9., 1
        c._on_game("W motion 1")
        return await wait(lambda: c.moves == "on", 3)

    def homings():
        return k.scripts.count("_SLEIGH_MOVES ENABLE=1 CONFIRM=1")
    for gap in (.1, .9):
        n, sent[:], at = homings(), [], len(k.scripts)
        c._on_game("W hold")
        c._on_game("M 50 50 200 200")
        check("gap %.0f s: no move meanwhile" % (gap * 10), c.target is None)
        await asyncio.sleep(gap)
        c._on_game("W resume")
        await asyncio.sleep(.3)
        check("gap %.0f s: moves kept, no second homing" % (gap * 10),
              c.moves == "on" and homings() == n and not sent and
              "_SLEIGH_MOVES ENABLE=0" not in k.scripts[at:], sent)
    c._on_game("W hold")
    await asyncio.sleep(1.1)
    c._on_game("W resume")
    check("no word after the hold: off with the reason, too late to resume",
          c.moves == "off" and sent == ["g S motion fail " +
                                        sl.OFF_TEXT["away"]], sent)
    check("no word after the hold: Klipper is told", await wait(
        lambda: k.scripts[-1] == "_SLEIGH_MOVES ENABLE=0", 2))
    check("a new confirmation homes again", await on() and homings() == n + 1)
    c._on_game("H 0 1")
    await asyncio.sleep(1.1)
    check("no page and no word from the game: off after the same time",
          c.moves == "off")
    for word, text in (("away", "10 seconds"),
                       ("takeover", "another device"), ("newpage", "anew"),
                       ("player", ""), ("rm", "")):
        await on()
        sent.clear()
        if word in ("takeover", "away"):
            c._on_game("W hold")
        c._on_game("W motion 0 " + word)
        check("%s: off at once" % word, c.moves == "off" and c.hold is None and
              len(sent) == 1 and (text in sent[0] if text else
                                  sent[0] == "g S motion off"), sent)
    c.asked, c.clients = -9., 1
    k.slow = .5
    c._on_game("W motion 1")
    c._on_game("W hold")
    await asyncio.sleep(.2)
    c._on_game("W resume")
    check("a short gap during the homing", await wait(
        lambda: c.moves == "on", 3))
    c._on_game("W motion 0 player")
    await asyncio.sleep(.1)
    k.slow = 1.5
    c.asked = -9.
    sent.clear()
    c._on_game("W motion 1")
    c._on_game("W hold")
    await wait(lambda: c.moves == "off", 4)
    check("too long a gap during the homing: never on", sent[-1] ==
          "g S motion fail " + sl.OFF_TEXT["away"] and
          "g S motion on" not in sent, sent)
    k.slow = 0
    text = "\n".join(logged)
    check("moonraker.log has every switch with its reason", all(
        x in text for x in (
            "moves off -> preparing: confirmed by the player",
            "moves preparing -> on: homed and ready",
            "moves on hold: the player's page dropped", "moves go on: the same page is back",
            "moves on -> off: the page was away too long",
            "moves on -> off: the game asked (takeover)",
            "moves on -> off: the player switched them off")), text)
    logging.getLogger().removeHandler(grab)
    sl.GRACE = grace
    await on()
    if not REAL:
        t, n = time.time(), len(k.scripts)
        await asyncio.sleep(1.5)
        mv = [s for s in k.scripts[n:] if s.startswith("_SLEIGH_MOVE ")]
        rate = len(mv) / (time.time() - t)
        check("moves arrive, at most 10 a second", 2 < rate <= 10.5, rate)
    # Klipper switches moves off by itself: the page gets Off and the reason
    sl.KEEP_EVERY = .2
    keeper = asyncio.create_task(c._keeper())
    for ago, text in ((130., "two minutes"), (0., "The printer switched")):
        c.moves, c.target, k.armed = "on", None, 0
        k.still = ago
        await wait(lambda: c.moves == "off", 3)
        check("moves switched off by Klipper: %s" % text,
              c.moves == "off" and sent[-1].startswith("g S motion fail ")
              and text in sent[-1] and len(sent[-1]) < 137, sent[-1])
        k.armed = 1
    keeper.cancel()
    sl.KEEP_EVERY = 20.
    c.moves = "on"
    # directly: the messages a game may send, and rubbish
    k.scripts.clear()
    for line in ("M 60 60 200 200", "L 40", "B hurt", "M nan 1 2", "M", "",
                 "L", "H x y", "B ../../etc/passwd", "Z 1", "L 9999",
                 "M 1e400 0"):
        c._on_game(line)
        await asyncio.sleep(.12)
    await asyncio.sleep(.4)
    text = "\n".join(k.scripts)
    check("light and sound", "_SLEIGH_LIGHT WHITE=0.40" in text and
          "PLAY_MIDI FILE=sleigh-hurt.mid" in text and
          "WHITE=1.00" in text, text)
    check("nothing strange reaches Klipper", "passwd" not in text and
          "nan" not in text and "inf" not in text, text)
    k.scripts.clear()
    for line in ("B jingle_bells_dance", "B level", "B -"):
        c._on_game(line)
        await asyncio.sleep(.25)
    snd = [s for s in k.scripts if "MIDI" in s or "SOUND" in s]
    check("a new tune replaces the old one, B - stops it", snd == [
        "PLAY_MIDI FILE=sleigh-jingle_bells_dance.mid",
        "PLAY_MIDI FILE=sleigh-level.mid", "SOUND_STOP"], snd)
    k.scripts.clear()
    c._end("test")
    await over("stop", "test")
    check("Klipper gets its state back", "_SLEIGH_END" in k.scripts and
          "SOUND_STOP" in k.scripts, k.scripts)

    # what ends a game
    for name, act, why in (
            ("a print starts", lambda: k.set("print_stats",
             state="printing"), "print started"),
            ("the nozzle heats", lambda: k.set("extruder", target=200.),
             "heater"),
            ("a pause", lambda: k.set("pause_resume", is_paused=True),
             "print started"),
            ("an emergency stop", sv.ev["server:klippy_shutdown"],
             "Klipper stopped"),
            ("Klipper restarts", sv.ev["server:klippy_disconnect"],
             "Klipper stopped"),
            ("the phone is lost", lambda: c._on_game("H 0 121"), "nobody"),
            ("the game is killed", lambda: os.kill(game(R), signal.SIGKILL),
             "crashed")):
        check(name + ": started", await start(light=False), c.status())
        t = time.time()
        act()
        gone = await wait(lambda: game(R) == 0, 5)
        took = time.time() - t
        check("%s: the game is gone within a second" % name,
              gone and took < 1., took)
        await over(name, why)
        k.st = dict(READY)
        for o, v in READY.items():
            k.set(o, **v)
    # a print starts while the game starts
    await c._start_request(Req())
    k.set("print_stats", state="printing")
    await over("a print starts in the middle of the start", "print started")
    k.set("print_stats", state="standby")

    if REAL:
        check("real game: start", await start())
        if os.environ.get("SLEIGH_GAPS"):
            await real_gaps(c, k)
        await real_game(c, k)
        c._end("test")
        await over("real game", "test")

    # Kiln OS before v1.3.0: the game runs, moves don't
    k.st["ad5x_plugins"] = {"api_version": "1.19", "job": {"state": "idle"}}
    told, send = [], c._send
    c._send = lambda t: (told.append(t), send(t))
    k.scripts.clear()
    check("older Kiln OS: the game starts", await start())
    check("older Kiln OS: the page is told at once why there are no moves",
          "g S motion fail " + sl.MOVES_TEXT in told, told)
    c.asked, c.clients = -9., 1
    told.clear()
    c._on_game("W motion 1")
    await asyncio.sleep(.3)
    check("older Kiln OS: asking sends nothing to Klipper",
          told == ["g S motion fail " + sl.MOVES_TEXT] and c.moves == "off"
          and not [s for s in k.scripts if "_SLEIGH_MOVE" in s], k.scripts)
    check("the text fits a line", len(sl.MOVES_TEXT) <= 120)
    c._send = send
    c._on_game("B jingle_bells")
    await wait(lambda: c.used_beep, 2)
    k.scripts.clear()
    k.set("print_stats", state="printing")
    await over("older Kiln OS, a print starts", "print started")
    check("older Kiln OS: nothing waits for the speaker at a print start",
          "SOUND_STOP" not in k.scripts, k.scripts)
    k.set("print_stats", state="standby")
    k.st["ad5x_plugins"] = dict(READY["ad5x_plugins"])

    # Moonraker stops: close(), then the process is gone
    check("start again", await start())
    await c.close()
    c.writer.close()
    check("Moonraker stops: the touch screen is back", await wait(
        lambda: helix_up(R) and game(R) == 0))
    await wait(lambda: not c.busy)
    for state, error in (("printing", False), ("paused", False),
                         ("standby", True)):
        k.set("print_stats", state=state)
        mem(110 if state != "standby" else 20)
        await sv.remote["sleigh_start"]()
        check("SLEIGH_START refused (%s): %s line" % (
            state, "error" if error else "ordinary"),
            "not started" in k.scripts[-1] and
            ("TYPE=error" in k.scripts[-1]) == error, k.scripts[-1])
    mem(110)
    await sv.remote["sleigh_start"]()
    check("SLEIGH_START", await wait(lambda: c.state == "running") and
          await wait(lambda: "http://192.0.2.7:%d/" % PORT in k.scripts[-1], 3),
          k.scripts)
    await sv.remote["sleigh_stop"]()
    await over("SLEIGH_STOP", "stopped")
    check("printer addresses are not built in", "192.168." not in page)


class Page:
    """A phone's page: the game's WebSocket, only what the test needs"""
    async def open(self, ident=None):
        self.r, self.w = await asyncio.open_connection("127.0.0.1", PORT)
        self.w.write(b"GET /ws HTTP/1.1\r\nHost: x\r\nSec-WebSocket-Key: "
                     b"MTIzNDU2Nzg5MDEyMzQ1Ng==\r\n\r\n")
        await self.r.readuntil(b"\r\n\r\n")
        self.moves = None
        self.task = asyncio.create_task(self.read())
        if ident:
            self.say(105, *ident)       # the page's random number
        return self

    async def read(self):
        try:
            while True:
                h = await self.r.readexactly(2)
                n = h[1] & 127
                if n == 126:
                    n = int.from_bytes(await self.r.readexactly(2), "big")
                elif n == 127:
                    n = int.from_bytes(await self.r.readexactly(8), "big")
                b = await self.r.readexactly(n)
                if h[0] & 15 == 9:
                    self.w.write(bytes([0x8a, 0x80, 0, 0, 0, 0]))
                elif b[:1] == b"W":
                    self.moves = (b[1], b[5:].decode())
        except (asyncio.IncompleteReadError, OSError):
            pass

    def say(self, *b):
        self.w.write(bytes([0x82, 0x80 | len(b), 0, 0, 0, 0, *b]))

    async def key(self, code, secs=.1):
        self.say(107, 1, code)
        await asyncio.sleep(secs)
        self.say(107, 0, code)
        await asyncio.sleep(.3)


async def real_game(c, k):
    """The real game: QR code, a page, its question, moves, page gone"""
    await asyncio.sleep(5)      # the QR code follows the address
    shot = os.environ.get("SLEIGH_SHOT")
    if shot:
        shutil.copy(os.environ["SLEIGH_ROOT"] + "/dev/fb0", shot)
    # A website that points its own name at the printer (DNS rebinding) must
    # not get in; the printer's address and its names at home must
    for host, ok in (("evil.example:8495", False), ("a.b.example.com", False),
                     ("192.0.2.7.evil.example:8495", False),
                     ("evil.example.local.example:8495", False),
                     ("192.0.2.7:8495", True), ("localhost:8495", True),
                     ("ad5x:8495", True), ("ad5x.local:8495", True)):
        r, w = await asyncio.open_connection("127.0.0.1", PORT)
        w.write(("GET /ws HTTP/1.1\r\nHost: %s\r\nOrigin: http://%s\r\n"
                 "Sec-WebSocket-Key: MTIzNDU2Nzg5MDEyMzQ1Ng==\r\n\r\n"
                 % (host, host)).encode())
        line = await asyncio.wait_for(r.readline(), 5)
        w.close()
        check("real game: page name %s %s" % (host, "let in" if ok else
              "refused"), (b" 101 " in line) == ok, line)
    await asyncio.sleep(1)
    k.scripts.clear()
    pg = await Page().open()
    check("real game: the page hears that moves are off", await wait(
        lambda: pg.moves is not None and pg.moves[0] in (1, 4), 5), pg.moves)
    pg.say(100, 100, 1)
    await asyncio.sleep(.6)
    check("real game: no moves in the first five seconds", c.moves == "off"
          and "_SLEIGH_MOVES ENABLE=1 CONFIRM=1" not in k.scripts)
    await pg.key(27)
    for _ in range(3):
        await pg.key(13)
    await asyncio.sleep(5)
    pg.say(100, 100, 0)
    await asyncio.sleep(.5)
    check("real game: no moves without the confirmation", c.moves == "off")
    pg.say(100, 100, 1)
    check("real game: moves on after it", await wait(
        lambda: c.moves == "on" and pg.moves[0] == 3, 5), (c.moves, pg.moves))
    pg.say(107, 1, 0xac)
    check("real game: playing moves the head", await wait(lambda: len(
        [s for s in k.scripts if s.startswith("_SLEIGH_MOVE ")]) > 3, 8),
        k.scripts[-5:])
    if shot:
        await asyncio.sleep(1)
        shutil.copy(os.environ["SLEIGH_ROOT"] + "/dev/fb0", shot + ".play")
    tap = os.environ.get("SLEIGH_TAP")      # the game's tools/browser.mjs
    if tap:
        pg.w.close()
        await wait(lambda: c.moves == "off", 20)
        c.asked = -9.
        k.scripts.clear()
        p = await asyncio.create_subprocess_exec(
            "node", tap, "http://127.0.0.1:%d/" % PORT, "390x844t", "wait:6500",
            "tap:#welcome [data-level='40']", "wait:300", "tap:#ask-yes",
            "wait:2500", "eval:[moves.st,moves.level].join()",
            stdout=asyncio.subprocess.PIPE)
        ok = await wait(lambda: c.moves == "on", 40)
        out = (await asyncio.wait_for(p.communicate(), 40))[0].decode()
        check("real game: Confirm tapped on a phone page switches moves on",
              ok and "3,40" in out and
              "_SLEIGH_MOVES ENABLE=1 CONFIRM=1" in k.scripts, out)
        check("real game: that page closed, moves off", await wait(
            lambda: c.moves == "off", 20))
        return
    pg.w.close()
    check("real game: page gone, moves off", await wait(
        lambda: c.moves == "off", 20) and
        await wait(lambda: "_SLEIGH_MOVES ENABLE=0" in k.scripts, 2))


async def real_gaps(c, k):
    """The phone's connection drops, in real time, with the real game"""
    n = 0

    async def armed():
        nonlocal n
        n += 1
        me = [n] * 8
        c.asked = -9.
        pg = await Page().open(me)
        await asyncio.sleep(5.6)
        if c.clients > 1 or not pg.moves:
            await asyncio.sleep(1)
        pg.say(100, 100, 1)
        ok = await wait(lambda: c.moves == "on" and pg.moves[0] == 3, 5)
        check("real gaps: moves on (page %d)" % n, ok, (c.moves, pg.moves))
        k.scripts.clear()
        return me, pg
    in_level = False

    async def play(pg):
        """A new game the first time, out of the menu later"""
        nonlocal in_level
        await pg.key(27)
        for _ in range(0 if in_level else 3):
            await pg.key(13)
        in_level = True

    async def turns(pg):
        k.scripts.clear()
        pg.say(107, 1, 0xac)
        ok = await wait(lambda: len([s for s in k.scripts if s.startswith(
            "_SLEIGH_MOVE ")]) > 3, 6)
        pg.say(107, 0, 0xac)
        return ok
    for gap, kept in ((1, True), (9, True), (11, False)):
        me, pg = await armed()
        await play(pg)
        check("real gap of %d s: the head moves before it" % gap,
              await turns(pg))
        pg.w.close()
        await asyncio.sleep(gap)
        pg = await Page().open(me)
        await asyncio.sleep(1.5)
        homed = "_SLEIGH_MOVES ENABLE=1 CONFIRM=1" in k.scripts
        check("real gap of %d s: moves %s" % (gap, "kept, no homing" if kept
              else "off, the page knows why"),
              (c.moves == "on" and pg.moves[0] == 3 and not homed) if kept
              else (c.moves == "off" and "10 seconds" in pg.moves[1]),
              (c.moves, pg.moves, homed))
        if kept:
            # as a player: no menu, no key but the stick
            check("real gap of %d s: the head goes on by itself" % gap,
                  await turns(pg), k.scripts[-5:])
            pg.say(100, 0, 0)
            check("real gap of %d s: switched off by the player" % gap,
                  await wait(lambda: c.moves == "off", 3))
        pg.w.close()
        await asyncio.sleep(1)
    me, pg = await armed()
    pg.w.close()
    await asyncio.sleep(1)
    pg = await Page().open([99] * 8)
    check("real reload in the gap: off", await wait(
        lambda: c.moves == "off", 11.), c.moves)
    pg.w.close()
    await asyncio.sleep(1)


async def refused_running(c):
    try:
        await c._start_request(Req())
        check("a second start is refused", False)
    except RuntimeError as e:
        check("a second start is refused", "already" in str(e))


async def quiet(k, word):
    k.scripts.clear()
    await asyncio.sleep(.6)
    return not [s for s in k.scripts if s.startswith(word)]


def game(R):
    p = R + "/data/ad5x/plugins/sleigh/bin/sleigh"
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                if os.readlink("/proc/%s/exe" % d) == p:
                    return int(d)
            except OSError:
                pass
    return 0


if CC is None:
    print("no C compiler here: the parts that need the helper not run")
else:
    R = tempfile.mkdtemp(prefix="slgc")
    os.environ["SLEIGH_ROOT"] = R
    try:
        setup(R)
        asyncio.run(main(R))
        check("the helper ends", subprocess.call([R + "/sleighd", "stop"]) == 0)
    finally:
        subprocess.call([R + "/sleighd", "stop"])
        try:
            with open(R + "/var/run/helixscreen.pid") as f:
                pid = int(f.read())
            if os.readlink("/proc/%d/exe" % pid).startswith(R):
                os.kill(pid, signal.SIGKILL)
        except (OSError, ValueError):
            pass
        shutil.rmtree(R, ignore_errors=True)
print("test_component: %s" % ("FAILED %d" % fails if fails else "all passed"))
sys.exit(1 if fails else 0)

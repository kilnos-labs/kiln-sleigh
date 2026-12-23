# Sleigh the Demons on Kiln OS: starts and ends the game, and carries what
# the game wants from the printer (moves, light, beeper) to Klipper.
#
# The game itself is started by the plugin's root helper (src/sleighd.c),
# which lends it the touch screen and takes the screen back whatever
# happens. This component talks to the helper over /run/sleigh/sock; when
# this connection closes (Moonraker restarts, crashes or loads without the
# plugin) the helper ends the game.
#
# The limits for moves are in plugin.cfg's macros, not here.
#
# Endpoints:
#   GET  /server/sleigh/page      the start page
#   GET  /server/sleigh/status
#   POST /server/sleigh/start     beep, light (true, false)
#   POST /server/sleigh/stop
#   POST /server/sleigh/options   beep, light
# Remote methods: sleigh_start, sleigh_stop (the macros SLEIGH_START/STOP)
#
# This file may be distributed under the terms of the GNU GPLv3 license.
from __future__ import annotations
import asyncio
import fcntl
import importlib.util
import ipaddress
import json
import logging
import math
import os
import re
import shutil
import socket
import struct
import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    from ..confighelper import ConfigHelper
    from ..common import WebRequest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
_spec = importlib.util.spec_from_file_location(
    "sleigh_navi", os.path.join(PLUGIN_DIR, "root", "navi.py"))
navi: Any = importlib.util.module_from_spec(_spec)      # type: ignore
_spec.loader.exec_module(navi)                          # type: ignore
SOCKET = "/run/sleigh/sock"
SCREEN_SETTINGS = "/data/ad5x/helixscreen/config/settings.json"
AGENT_DIR = "/data/ad5x/kiln-update"
RECOVERY_WRITE = "/run/ad5x-recovery-write.pid"
MEMINFO = "/proc/meminfo"
GAME_PORT = 8495
ROUTES = "/proc/net/route"
MIN_MEMORY_MB = 50
SCREEN_W, SCREEN_H = 800, 480

NOBODY_AFTER = 120.     # s without a phone and without a touch
IDLE_AFTER = 900.       # s with a phone but no key or touch
REST_AFTER = 30         # s without input: no moves
KEEP_EVERY = 20.        # s, _SLEIGH_KEEP
PING_EVERY = 5.         # s, to the root helper
MOVE_EVERY = .1         # s between two moves, light levels or sounds
STEP = 25.              # mm, _SLEIGH_MOVE's longest move
GRACE = 12.             # s on hold. The game says "away" after 10, this is
                        # in case it doesn't
ASK_EVERY = 3.          # s between two requests to switch moves on

BUSY_PRINT = ("printing", "paused")
OBJECTS: Dict[str, Optional[List[str]]] = {
    "print_stats": ["state"], "pause_resume": ["is_paused"],
    "extruder": ["target"], "heater_bed": ["target"],
    "webhooks": ["state"]}
END_TEXT = {
    "exit": "you left the game",
    "crashed": "the game crashed",
    "hung": "the game stopped answering",
    "gone": "Moonraker went away",
    "no_answer": "Moonraker stopped answering",
    "screen_taken": "the touch screen was started by something else",
    "no_screen": "the printer's screen could not be used",
    "screen_busy": "the touch screen did not stop",
    "no_game": "the game program did not start",
    "stopped": "stopped"}


# Never the printer's address at home: loopback, link-local, VPN, containers
BAD_IFACE = ("lo", "tailscale", "docker", "br-", "veth", "tun", "tap", "wg")
SIOCGIFADDR = 0x8915


def iface_address(name: str) -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        r = fcntl.ioctl(s.fileno(), SIOCGIFADDR,
                        struct.pack("256s", name.encode()[:15]))
    return socket.inet_ntoa(r[20:24])


def lan_address(path: str = "", address: Any = None) -> str:
    """IPv4 of the interface with the default route, "" without one"""
    best: List[Any] = []
    try:
        with open(path or ROUTES) as f:
            for line in f.read().splitlines()[1:]:
                p = line.split()
                if len(p) > 7 and p[1] == "00000000" and \
                        p[7] == "00000000" and int(p[3], 16) & 1 and \
                        not p[0].startswith(BAD_IFACE):
                    best.append((int(p[6]), p[0]))
    except (OSError, ValueError):
        return ""
    for _, name in sorted(best):
        try:
            ip = (address or iface_address)(name)
            a = ipaddress.IPv4Address(ip)
        except (OSError, ValueError):
            continue
        if not (a.is_loopback or a.is_link_local or a.is_unspecified or
                a in ipaddress.IPv4Network("100.64.0.0/10")):
            return ip
    return ""


def plain_reason(e: object) -> str:
    """Klipper's error as one line for the player"""
    text = str(e)
    if "Sleigh: " in text:
        text = text.rsplit("Sleigh: ", 1)[1].splitlines()[0]
    else:
        text = "The printer said: " + text
    text = re.sub(r"[^ -~]+", " ", text)
    return re.sub(r"[\"'}\]]+$", "", text.strip())[:120]


class Refused(Exception):
    pass


# Moves from Kiln OS v1.3.0 (plugin.cfg, _SLEIGH_MOVES, says why)
MOVES_API = (1, 28)
MOVES_TEXT = ("Toolhead moves need Kiln OS v1.3.0 or newer. The game works "
              "without them.")


def moves_possible(plugins: Any) -> bool:
    """From printer.ad5x_plugins"""
    try:
        major, minor = str(plugins["api_version"]).split(".")[:2]
        return (int(major), int(minor)) >= MOVES_API
    except (KeyError, TypeError, ValueError):
        return False


# Why the game asks for "off": its word, then the line for the player
OFF_TEXT = {
    "player": "",
    "takeover": "Off: another device took over.",
    "newpage": "Off: the page was opened anew. Switch it on again if you like.",
    "end": "Off: the game ended.",
    "away": "Off: the phone was away for more than 10 seconds. Switch it on "
            "again if you like."}


def read_mem_available(path: str = "") -> int:
    """MB, or -1 when the kernel doesn't say"""
    try:
        with open(path or MEMINFO) as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    return -1


def touch_matrix(settings: Dict[str, Any]) -> Optional[List[float]]:
    """a..f from the touch panel's raw values to screen pixels:
    HelixScreen's own two steps (the range, then the affine) as one."""
    inp = settings.get("input")
    if not isinstance(inp, dict):
        return None
    rng = inp.get("touch_range")
    if not isinstance(rng, dict) or rng.get("valid") is False:
        return None
    try:
        x0, x1 = float(rng["min_x"]), float(rng["max_x"])
        y0, y1 = float(rng["min_y"]), float(rng["max_y"])
        if x0 == x1 or y0 == y1:
            return None
        sx, sy = (SCREEN_W - 1) / (x1 - x0), (SCREEN_H - 1) / (y1 - y0)
        # u = m0*rx + m1*ry + m2, v = m3*rx + m4*ry + m5
        if rng.get("swap_axes") is True:
            m = [0., sx, -x0 * sx, sy, 0., -y0 * sy]
        else:
            m = [sx, 0., -x0 * sx, 0., sy, -y0 * sy]
        cal = inp.get("calibration")
        if isinstance(cal, dict) and cal.get("valid") is True:
            a, b, c, d, e, f = (float(cal[k]) for k in "abcdef")
            m = [a * m[0] + b * m[3], a * m[1] + b * m[4],
                 a * m[2] + b * m[5] + c,
                 d * m[0] + e * m[3], d * m[1] + e * m[4],
                 d * m[2] + e * m[5] + f]
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) and abs(v) < 1e6 for v in m):
        return None
    return m


def refusal(st: Dict[str, Any]) -> Optional[str]:
    """Why the game can't start with this printer status, or None"""
    def get(obj: str, key: str, default: Any = None) -> Any:
        o = st.get(obj)
        return o.get(key, default) if isinstance(o, dict) else default
    if get("webhooks", "state") != "ready":
        return "Klipper is not ready"
    state = get("print_stats", "state")
    if state == "printing":
        return "a print is running"
    if state == "paused" or get("pause_resume", "is_paused"):
        return "a print is paused"
    if state is None:
        return "the print state is unknown"
    if (get("extruder", "target") or 0) > 0 or \
            (get("heater_bed", "target") or 0) > 0:
        return "a heater is on (cool down first)"
    if get("ad5x_resume", "file") or get("ad5x_resume", "available"):
        return ("an interrupted print is waiting (continue it, or "
                "CLEAR_INTERRUPTED)")
    if get("ad5x_setup", "state") in ("running", "waiting_user"):
        return "the setup wizard is running"
    if get("ad5x_soak", "running"):
        return "a heat soak calibration is running"
    if get("ifs", "busy"):
        return "the IFS is busy"
    if get("idle_timeout", "state") == "Printing":
        return "the printer is busy"
    job = get("ad5x_plugins", "job")
    if isinstance(job, dict) and job.get("state") == "running":
        return "a plugin is being installed or updated"
    return None


class Sleigh:
    def __init__(self, config: ConfigHelper) -> None:
        self.server = config.get_server()
        self.min_memory = config.getint("min_memory_mb", MIN_MEMORY_MB,
                                        minval=20)
        self.state = "idle"         # starting, running, restoring
        self.busy = False           # a start or its clean-up is under way
        self.last_end = ""
        self.writer: Optional[asyncio.StreamWriter] = None
        self.tasks: List[asyncio.Task] = []
        self.printer: Dict[str, Dict[str, Any]] = {}
        self.moves = "off"          # preparing, on
        self.asked = -ASK_EVERY     # last request to switch moves on
        self.moves_task: Optional[asyncio.Task] = None
        self.hold: Optional[asyncio.TimerHandle] = None
        self.off_text = ""
        self.can_move = False
        self.address = ""
        self.beep = False
        self.light = False
        self.used_light = False
        self.used_beep = False
        self.clients = 0
        self.idle = 0.
        self.started = 0.
        self.target: Optional[List[float]] = None   # x, y, speed
        self.at = [0., 0.]
        self.level: Optional[int] = None
        self.sound = ""
        self.wake = asyncio.Event()
        fm = self.server.lookup_component("file_manager")
        self.config_dir = fm.get_directory("config")
        self.midi_dir = os.path.join(self.config_dir, "midi")
        self.tunes = self._tunes()
        reg = self.server.register_endpoint
        reg("/server/sleigh/page", ["GET"], self._page, wrap_result=False,
            content_type="text/html; charset=UTF-8")
        reg("/server/sleigh/status", ["GET"], self._status)
        reg("/server/sleigh/start", ["POST"], self._start_request)
        reg("/server/sleigh/stop", ["POST"], self._stop_request)
        reg("/server/sleigh/options", ["POST"], self._options_request)
        self.server.register_remote_method("sleigh_start", self._macro_start)
        self.server.register_remote_method("sleigh_stop", self._macro_stop)
        ev = self.server.register_event_handler
        ev("server:klippy_ready", self._on_ready)
        ev("server:klippy_shutdown", self._on_lost)
        ev("server:klippy_disconnect", self._on_lost)

    async def component_init(self) -> None:
        # Left over after a crash or a power cut in the middle of a game
        self._remove_tunes()
        try:
            logging.info("sleigh: Mainsail menu: %s",
                         navi.add(self.config_dir))
        except OSError as e:
            logging.info("sleigh: Mainsail menu: %s", e)

    @property
    def kapis(self) -> Any:
        return self.server.lookup_component("klippy_apis")

    # Klipper's state: end the game on a print start, a heater, a stop
    async def _on_ready(self) -> None:
        self.printer = {}
        try:
            res = await self.kapis.subscribe_objects(
                OBJECTS, self._on_status, default={})
            self._on_status(res or {}, 0.)
        except Exception:
            logging.exception("sleigh: Klipper status")

    def _on_status(self, status: Dict[str, Any], eventtime: float) -> None:
        for obj, vals in status.items():
            if obj in OBJECTS and isinstance(vals, dict):
                self.printer.setdefault(obj, {}).update(vals)
        if self.state in ("idle", "restoring"):
            return
        p = self.printer
        if p.get("print_stats", {}).get("state") in BUSY_PRINT or \
                p.get("pause_resume", {}).get("is_paused"):
            self._end("a print started", now=True)
        elif (p.get("extruder", {}).get("target") or 0) > 0 or \
                (p.get("heater_bed", {}).get("target") or 0) > 0:
            self._end("a heater was switched on", now=True)
        elif p.get("webhooks", {}).get("state", "ready") != "ready":
            self._end("Klipper stopped", now=True)

    def _on_lost(self) -> None:
        self._set_moves("off", "Klipper stopped")
        self._end("Klipper stopped", now=True)

    def _end(self, why: str, now: bool = False) -> None:
        """Ask the helper to end the game (now: without a grace period)"""
        if self.writer is None or self.state == "restoring":
            return
        logging.info("sleigh: ending the game: %s", why)
        self.last_end = why
        self.target = None
        self._send("kill" if now else "stop")

    def _send(self, line: str) -> None:
        if self.writer is not None and not self.writer.is_closing():
            try:
                self.writer.write(line.encode() + b"\n")
            except Exception:
                pass

    # Start
    def _other_work(self) -> Optional[str]:
        try:
            um = self.server.lookup_component("update_manager", None)
            helper = getattr(um, "cmd_helper", None)
            if helper is not None and helper.is_update_busy():
                return "an update is running"
        except Exception:
            logging.exception("sleigh: update state")
            return "the update state is unknown"
        for name in ("install", "reboot", "shutdown", "boot-recovery",
                     "return-stock", "ifs-firmware", "plugin-request"):
            if os.path.lexists(os.path.join(AGENT_DIR, name)):
                return "an update is running"
        try:
            with open(RECOVERY_WRITE) as f:
                if os.path.isdir("/proc/%d" % int(f.read(20))):
                    return "the recovery system is being written"
        except (OSError, ValueError):
            pass
        return None

    async def check(self) -> None:
        if self.state != "idle" or self.busy:
            raise Refused("the game is running already")
        why = self._other_work()
        if why is None:
            objs: Dict[str, None] = {k: None for k in (
                "webhooks", "print_stats", "pause_resume", "extruder",
                "heater_bed", "ad5x_resume", "ad5x_setup", "ad5x_soak",
                "ifs", "idle_timeout", "ad5x_plugins")}
            try:
                st = await self.kapis.query_objects(objs)
            except Exception:
                raise Refused("Klipper is not ready")
            why = refusal(st)
            self.can_move = moves_possible(st.get("ad5x_plugins"))
        if why is None:
            mem = read_mem_available()
            if 0 <= mem < self.min_memory:
                why = "only %d MB of memory are free (%d needed)" % (
                    mem, self.min_memory)
        if why is None and not os.path.exists(SOCKET):
            why = ("the screen helper is not running: ENABLE_PLUGIN "
                   "NAME=sleigh ROOT=1 in the console")
        if why is not None:
            raise Refused(why)

    async def start(self, beep: bool, light: bool) -> None:
        await self.check()
        if self.busy:
            raise Refused("the game is running already")
        self.busy = True
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_unix_connection(SOCKET, limit=4096), 5.)
        except Exception as e:
            self.busy = False
            raise Refused("the screen helper does not answer (%s)" % (e,))
        self.writer = writer
        self.state = "starting"
        self.last_end = ""
        self.target, self.level = None, None
        self._set_moves("off", "a new game")
        self.beep, self.light, self.sound = beep, light, ""
        self.used_light = self.used_beep = False
        self.clients, self.idle = 0, 0.
        self.started = time.monotonic()
        # A print may have started while we connected
        self._on_status({}, 0.)
        self._send("start" + self._calibration())
        self.tasks = [asyncio.create_task(c) for c in (
            self._pinger(), self._keeper(), self._player())]
        self.reader_task = asyncio.create_task(self._reader(reader))

    def _calibration(self) -> str:
        try:
            with open(SCREEN_SETTINGS) as f:
                m = touch_matrix(json.load(f))
        except (OSError, ValueError, AttributeError):
            m = None
        return "" if m is None else " " + " ".join("%.6f" % v for v in m)

    # The helper and the game
    async def _reader(self, reader: asyncio.StreamReader) -> None:
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                text = line.decode("ascii", "replace").strip()
                word, _, rest = text.partition(" ")
                if word == "state":
                    self._on_state(rest)
                elif word == "g":
                    self._on_game(rest)
                elif word == "end":
                    if not self.last_end:
                        self.last_end = END_TEXT.get(rest, rest)
        except Exception as e:
            logging.info("sleigh: the helper's connection: %s", e)
        await self._finish()

    def _on_state(self, state: str) -> None:
        if state in ("running", "restoring"):
            self.state = state
        if state == "running":
            self._tell_options()
            self._tell_moves("" if self.can_move else MOVES_TEXT)
            self._tell_address(True)
            if self.beep:
                self._copy_tunes()
        elif state == "restoring":
            self.target = None

    async def _finish(self) -> None:
        for t in self.tasks:
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        self.tasks = []
        if self.writer is not None:
            self.writer.close()
            self.writer = None
        self.state = "idle"
        self.target, self.level = None, None
        script = []
        if self.moves != "off" or self.used_light:
            script.append("_SLEIGH_END")
        # Before Kiln OS v1.3.0 this can hold Klipper up for half a second:
        # not while a print homes. Kiln's own start sound ends the tune then.
        if self.used_beep and (self.can_move or self.printer.get(
                "print_stats", {}).get("state") not in BUSY_PRINT):
            script.append("SOUND_STOP")
        self._set_moves("off", "the game is over: %s" % (self.last_end,))
        if self.moves_task is not None:
            # homing can't be cut short: _SLEIGH_END below waits for its end
            await asyncio.gather(self.moves_task, return_exceptions=True)
            self.moves_task = None
        for s in script:
            await self._gcode(s)
        self._remove_tunes()
        self.busy = False
        if not self.last_end:
            self.last_end = "the screen helper went away"
        logging.info("sleigh: the game is over: %s", self.last_end)

    def _on_game(self, line: str) -> None:
        f = line.split()
        try:
            if f[0] == "H":
                self.clients, self.idle = int(f[1]), float(f[2])
                if self.clients == 0:
                    self._hold_moves("no page is connected")
                if self.clients == 0 and self.idle > NOBODY_AFTER:
                    self._end("nobody was playing")
                elif self.idle > IDLE_AFTER:
                    self._end("nobody was playing")
            elif f[0] == "M":
                v = [float(x) for x in f[1:4]]
                if len(v) == 2:
                    v.append(200.)
                if self.moves == "on" and self.hold is None and \
                        self.idle < REST_AFTER and \
                        len(v) == 3 and all(math.isfinite(x) for x in v):
                    self.target = v
                    self.wake.set()
            elif f[0] == "W" and f[1] == "motion":
                word = f[3] if len(f) > 3 and f[3] in OFF_TEXT else ""
                self._ask_moves(f[2] == "1", word)
            elif f[:2] == ["W", "hold"]:
                self._hold_moves("the player's page dropped")
            elif f[:2] == ["W", "resume"]:
                self._release_moves()
            elif f[0] == "R":
                self.target = None
            elif f[0] == "L" and self.light:
                self.level = -1 if f[1] == "-" else \
                    max(0, min(100, int(float(f[1]))))
                self.wake.set()
            elif f[0] == "B" and self.beep:
                self.sound = f[1]
                self.wake.set()
        except (IndexError, ValueError):
            pass

    async def _gcode(self, script: str) -> bool:
        try:
            await self.kapis.run_gcode(script)
            return True
        except Exception as e:
            logging.info("sleigh: %s: %s", script.split()[0], e)
            return False

    async def _pinger(self) -> None:
        while True:
            await asyncio.sleep(PING_EVERY)
            self._send("k")
            self._tell_address()
            if self._other_work() is not None:
                self._end("an update started")

    async def _keeper(self) -> None:
        while True:
            await asyncio.sleep(KEEP_EVERY)
            if self.moves != "on" and not self.used_light:
                continue
            await self._gcode("_SLEIGH_KEEP")
            if self.moves == "on":
                # Klipper switches the moves off by itself when it must
                try:
                    st = await self.kapis.query_objects(
                        {"gcode_macro _SLEIGH": ["armed", "moved"],
                         "toolhead": ["estimated_print_time"]})
                    macro = st["gcode_macro _SLEIGH"]
                    if not macro["armed"]:
                        still = st["toolhead"]["estimated_print_time"] - \
                            macro["moved"]
                        self.target = None
                        self._set_moves("off", "Klipper disarmed them, %.0f "
                                        "s after the last move" % still)
                        self._tell_moves(
                            "Off after two minutes without a move. Switch "
                            "it on again if you like."
                            if still > 120. else
                            "The printer switched the moves off.")
                except Exception:
                    pass

    async def _player(self) -> None:
        """One request to Klipper at a time; the newest wish wins"""
        while True:
            await self.wake.wait()
            self.wake.clear()
            t = time.monotonic()
            try:
                await self._play_once()
            except Exception:
                logging.exception("sleigh: moves, light, sound")
                self.target = None
            await asyncio.sleep(max(0., MOVE_EVERY - (time.monotonic() - t)))

    async def _play_once(self) -> None:
        if self.sound:
            name, self.sound = self.sound, ""
            self.used_beep = True
            await self._gcode(self._sound_script(name))
        if self.level is not None:
            level, self.level = self.level, None
            if level < 0:
                await self._gcode("_SLEIGH_LIGHT RESTORE=1")
            else:
                if not self.used_light:
                    self.used_light = True
                    await self._gcode("_SLEIGH_KEEP")
                await self._gcode("_SLEIGH_LIGHT WHITE=%.2f"
                                  % (level / 100.,))
        tgt = self.target
        if tgt is not None and self.moves == "on":
            dx, dy = tgt[0] - self.at[0], tgt[1] - self.at[1]
            d = math.hypot(dx, dy)
            k = STEP / d if d > STEP else 1.
            x, y = self.at[0] + dx * k, self.at[1] + dy * k
            if not await self._gcode("_SLEIGH_MOVE X=%.2f Y=%.2f S=%.0f"
                                     % (x, y, tgt[2])):
                self.target = None
                self._set_moves("off", "Klipper refused a move")
                self._tell_moves("The printer switched the moves off.")
            self.at = [x, y]
            if self.target is tgt:
                if k < 1.:
                    self.wake.set()     # the rest of the way
                else:
                    self.target = None
            elif self.target is not None:
                self.wake.set()

    # Beeper: Klipper's speaker module plays MIDI files from the config
    # folder's midi/, so the game's tunes are there while it runs
    def _tunes(self) -> Dict[str, str]:
        out = {}
        d = os.path.join(PLUGIN_DIR, "tunes")
        try:
            for n in os.listdir(d):
                if re.fullmatch(r"[a-z0-9_]{1,40}\.mid", n):
                    out[n[:-4]] = os.path.join(d, n)
        except OSError:
            pass
        return out

    def _copy_tunes(self) -> None:
        try:
            os.makedirs(self.midi_dir, exist_ok=True)
            for name, path in self.tunes.items():
                shutil.copyfile(path, os.path.join(
                    self.midi_dir, "sleigh-%s.mid" % name))
        except OSError as e:
            logging.info("sleigh: tunes: %s", e)

    def _remove_tunes(self) -> None:
        try:
            for n in os.listdir(self.midi_dir):
                if n.startswith("sleigh-") and n.endswith(".mid"):
                    os.unlink(os.path.join(self.midi_dir, n))
            os.rmdir(self.midi_dir)     # only when it is empty
        except OSError:
            pass

    def _sound_script(self, name: str) -> str:
        if name in self.tunes:
            return "PLAY_MIDI FILE=sleigh-%s.mid" % name
        return "SOUND_STOP"

    # Options and requests
    def _tell_options(self) -> None:
        for name, on in (("beep", self.beep), ("light", self.light)):
            self._send("g C %s %d" % (name, on))

    def _tell_address(self, always: bool = False) -> None:
        ip = lan_address()
        if always or ip != self.address:
            self.address = ip
            self._send("g A " + (ip or "-"))

    # Moves: asked for by the player on the game's page, who has confirmed the
    # safety question there. Whatever arrives here, _SLEIGH_MOVES in plugin.cfg
    # checks the printer and _SLEIGH_MOVE keeps the limits.
    def _tell_moves(self, fail: str = "") -> None:
        if fail:
            self._send("g S motion fail " + fail)
        else:
            self._send("g S motion " + {
                "preparing": "homing", "cancelled": "homing"}.get(
                self.moves, self.moves))

    def _set_moves(self, state: str, why: str) -> None:
        if state != self.moves:
            logging.info("sleigh: moves %s -> %s: %s", self.moves, state, why)
        self.moves = state
        if state in ("off", "cancelled") and self.hold is not None:
            self.hold.cancel()
            self.hold = None

    def _hold_moves(self, why: str) -> None:
        """The player's page is away: the head stands still, Klipper stays
        ready. Back in time, it goes on; else the moves are off."""
        if self.moves not in ("on", "preparing") or self.hold is not None:
            return
        self.target = None
        logging.info("sleigh: moves on hold: %s", why)
        self.hold = asyncio.get_running_loop().call_later(
            GRACE, self._ask_moves, False, "away")

    def _release_moves(self) -> None:
        if self.hold is not None:
            self.hold.cancel()
            self.hold = None
            logging.info("sleigh: moves go on: the same page is back")

    def _ask_moves(self, on: bool, word: str = "") -> None:
        if not on:
            self.target = None
            why = {"away": "the page was away too long",
                   "player": "the player switched them off"}.get(
                       word, "the game asked (%s)" % (word or "no reason"))
            if self.moves == "on":
                self._set_moves("off", why)
                self.moves_task = asyncio.create_task(
                    self._gcode("_SLEIGH_MOVES ENABLE=0"))
            elif self.moves == "preparing":
                self._set_moves("cancelled", why)   # off after the homing
                self.off_text = OFF_TEXT.get(word, "")
                return
            elif self.moves == "off":
                return
            self._tell_moves(OFF_TEXT.get(word, ""))
            return
        if self.moves in ("on", "preparing"):
            self._tell_moves()
            return
        if not self.can_move:
            self._tell_moves(MOVES_TEXT)
            return
        now = time.monotonic()
        wait, self.asked = now - self.asked < ASK_EVERY, now
        if self.state != "running" or self.clients < 1:
            self._tell_moves("Nobody is playing on a page.")
        elif self.moves == "cancelled" or wait:
            self._tell_moves("One moment, then try again.")
        else:
            self.off_text = ""
            self._set_moves("preparing", "confirmed by the player")
            self._tell_moves()
            self.moves_task = asyncio.create_task(self._moves_on())

    async def _moves_on(self) -> None:
        fail = ""
        try:
            await self.kapis.run_gcode("_SLEIGH_MOVES ENABLE=1 CONFIRM=1")
        except Exception as e:
            fail = plain_reason(e)
        if not fail and self.moves == "preparing" and self.state == "running":
            self.at, self.target = [0., 0.], None
            self._set_moves("on", "homed and ready")
        else:
            # refused, or no longer wanted
            fail = fail or self.off_text
            self._set_moves("off", fail or "no longer wanted")
            await self._gcode("_SLEIGH_MOVES ENABLE=0")
        self._tell_moves(fail)

    def status(self) -> Dict[str, Any]:
        return {"state": self.state, "moves": self.moves, "beep": self.beep,
                "light": self.light, "players": self.clients,
                "port": GAME_PORT, "last_end": self.last_end,
                "memory_mb": read_mem_available(),
                "uptime": round(time.monotonic() - self.started)
                if self.state != "idle" else 0}

    async def _page(self, web_request: WebRequest) -> str:
        with open(os.path.join(PLUGIN_DIR, "www", "start.html"),
                  encoding="utf-8") as f:
            return f.read()

    async def _status(self, web_request: WebRequest) -> Dict[str, Any]:
        res = self.status()
        res["refused"] = ""
        if self.state == "idle":
            try:
                await self.check()
            except Refused as e:
                res["refused"] = str(e)
        return res

    async def _start_request(self, web_request: WebRequest) -> Dict[str, Any]:
        try:
            await self.start(web_request.get_boolean("beep", True),
                             web_request.get_boolean("light", True))
        except Refused as e:
            raise self.server.error("The game can't start: %s" % (e,), 409)
        return self.status()

    async def _stop_request(self, web_request: WebRequest) -> Dict[str, Any]:
        self._end("stopped from the web page or console")
        return self.status()

    async def _options_request(self, web_request: WebRequest
                               ) -> Dict[str, Any]:
        self.beep = web_request.get_boolean("beep", self.beep)
        self.light = web_request.get_boolean("light", self.light)
        if self.state == "running":
            if self.beep:
                self._copy_tunes()
            elif self.used_beep:
                await self._gcode("SOUND_STOP")
            if not self.light and self.used_light:
                await self._gcode("_SLEIGH_LIGHT RESTORE=1")
            self._tell_options()
        return self.status()

    async def _respond(self, msg: str, error: bool = False) -> None:
        # one line, no quotes: it goes into a G-code string
        msg = re.sub(r"[\"\\\r\n;]", " ", msg)
        await self._gcode('RESPOND %sMSG="Sleigh the Demons: %s"'
                          % ("TYPE=error " if error else "", msg))

    async def _macro_start(self) -> None:
        # The macro is still running in Klipper: let it end first
        await asyncio.sleep(.5)
        ip = lan_address() or "<printer address>"
        try:
            await self.start(True, True)
        except Refused as e:
            # An error line: the touch screen shows it as a message. Not
            # during a print: there it becomes a blocking "Printer Error"
            printing = str(e).startswith("a print ") or self.printer.get(
                "print_stats", {}).get("state") in BUSY_PRINT
            await self._respond("not started, %s" % (e,), not printing)
            return
        await self._respond("starting on the printer's screen. On your phone "
                            "open http://%s:%d/" % (ip, GAME_PORT))

    async def _macro_stop(self) -> None:
        self._end("stopped from the web page or console")

    async def close(self) -> None:
        # Moonraker stops: the helper gives the screen back by itself
        self._end("Moonraker stopped")
        if self.writer is not None:
            try:
                await asyncio.wait_for(self.writer.drain(), 1.)
            except Exception:
                pass
        self._remove_tunes()
        try:
            if navi.plugin_off(self.config_dir):
                navi.remove(self.config_dir)
        except OSError:
            pass


def load_component(config: ConfigHelper) -> Sleigh:
    return Sleigh(config)

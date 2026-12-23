# Interfaces of the game program

One program, `build/sleigh`, one thread, no other processes. It needs its data
file `data/sleigh.wad` and the folder `web/`. Everything below is stable for 0.1.

## Command line

| Option | Meaning |
|---|---|
| `-iwad FILE` | data file, required |
| `-web DIR` | folder with the page, default `web` |
| `-home DIR` | the only folder that is written to: `sleigh.cfg` and `.savegame/`. Made the working folder. Without it: the current folder |
| `-bind IP`, `-port N` | default `0.0.0.0`, `8495` |
| `-screen fd:N`, `-screen /dev/fb0`, `-screen FILE` | picture on an 800x480 screen, 16 or 32 bits per pixel. `fd:N`: already open. A plain file is made the right size and can be shown with the page `/screen` |
| `-depth 16`, `-depth 32` | only for a plain file, default 16 |
| `-fit` | 768x480 with black bars instead of the full 800x480 |
| `-touch fd:N` | open evdev device (ABS_X, ABS_Y, BTN_TOUCH, SYN_REPORT) |
| `-touchcal "a b c d e f"` | x = a*rx + b*ry + c, y = d*rx + e*ry + f, in screen pixels |
| `-ctl fd:N` | stream socket to the program that owns the printer |
| `-addr IPV4` | address for the QR code; `A` on the control channel does the same |
| `-warp 1 N` | start in level N: 1, 2 or 8 |
| `-script FILE` | test runs without a browser, see `src/sl_dev.c` |

The program opens nothing else and never needs root when the files are handed
over open. About 30 lines go to stdout at the start, then nothing.

## Start and end

| Exit code | Reason |
|---|---|
| 0 | SIGTERM, SIGINT, `Q`, `-ctl` closed by the other side, EXIT field held for 1 s, "End the game" on the page |
| 1 | wrong option, port in use, bad folder |
| 2 | the screen cannot be used |
| 255 | the engine gave up, the reason is on stderr |

Settings are saved when a menu is closed and at a clean end. Then it sends `R`, `L -` and `B -`, and is gone
within a few milliseconds, also while idle (measured by `tests/iface_test.py`).

The game stands still, and uses no CPU to speak of, while no page is visible. With
`-touch` the screen stays alive for 60 s after the last touch or key.

## Control channel (`-ctl`)

Lines of ASCII ending in `\n`. The game never waits: a line that does not fit in
the socket is dropped whole.

From the game:

| Line | Meaning |
|---|---|
| `H <clients> <idle_s>` | once a second, always, also while idle. Pages connected, seconds since the last key or touch |
| `M <x> <y> <speed> <ms>` | go to x, y in mm from the middle of the bed. One decimal. `speed` in mm/s is the highest speed of the move, `ms` how long it takes |
| `R` | the head is at rest and nothing more will come until play goes on |
| `L <0-100>` | light level, at most 10 a second |
| `L -` | light back to what it was |
| `B <name>` | one-shot beeper cue |
| `B -` | silence |

| `W motion 1` | the player asks for toolhead moves |
| `W motion 0 <reason>` | they must stop now: `player` switched them off, `takeover` by another page, `newpage` (reload or a new page), `away` for more than 10 s, `end` of the game |
| `W hold` | the player's page is gone or hidden, moves are on or homing. The head stops, no `M` comes. Comes before the first `H 0` |
| `W resume` | the same page is back, `M` may follow. No new question |

To the game:

| Line | Meaning |
|---|---|
| `A <ipv4>`, `A -` | the printer's address in the home network, for the QR code; no network. Loopback, link-local and tailscale addresses are refused |
| `S motion na` | there are no toolhead moves; the page does not show them |
| `S motion off`, `S motion homing`, `S motion homing <0-100>`, `S motion on` | how it stands |
| `S motion fail <reason>` | it did not work, one line of plain text for the player, up to 120 characters |
| `C beep 0|1`, `C light 0|1` | what is switched on over there |
| `Q` | quit |

### Who may switch the moves on

They are off at every start. `W motion 1` is sent only when the page of the current
player answered the safety question, and that page has been the player for 5 s without
a break. The page never keeps the answer. `M` lines come only between `S motion on` and
the next other `S motion` line, and not between `W hold` and `W resume`.

A phone often loses its connection, or shows something else, for a second. The same page
may come back within 10 s and keeps the moves. It is the same page when it sends the same
random number, which it makes at every load and keeps in memory only (message `i`). After
10 s, or when another page comes first, `W motion 0` is sent.

When moves are off that were on, the page shows it with the reason and a button that
opens the question again, until the player decides.

The log says why the player's page was closed, for example
`player's page closed: the browser closed it, code 1001`.

Without `-ctl` the page draws the moves for show.

### Moves

Inside a box of 120 x 120 mm: -60..60 in both directions. Every move starts and
ends at rest and fits 200 mm/s and 3000 mm/s2. The shortest takes 100 ms, the
longest 200 ms, and never more than 300 ms are planned ahead, so at most 10 `M`
lines a second. X and Y only. No move comes in menus, pauses, between levels, with
no player, or after 30 s without input. After `R` the head stays where it is.
`tests/motion_test.c` checks all of this with random events over 200 minutes.

The receiver must still enforce its own limits.

### Beeper cues

`<name>` is the name of a file `music/beeper/<name>.mid`: a Standard MIDI file with
one track and one voice, notes 60 to 96, tempo in the file.

Never two tunes at once:

- **A page has its sound on:** only short cues are sent. `pickup` and `hurt` (at most
  two a second), `level` (a level starts or ends), `dead` (the player is out).
- **No such page** (touch screen only, or the phone is silent): the song of the game
  is sent instead, and again when it is over. Cues are left out then. Title
  `jingle_bells_dance`, level 1 `jingle_bells`, level 2 `deck_the_halls`, level 3
  `shchedryk`, between levels `sugar_plum`, ending `we_wish_you`.
- `B -` comes when a page with sound joins, when a song changes, when nobody is there
  any more, and at the end.

A new `B <name>` replaces what is playing. The toolhead's dance at the ending has the
beat of `we_wish_you`.

## Screen backend (`src/sl_screen.c`)

320x200 with 256 colours becomes 800x480: 2 pixels become 5 and 5 lines become 12
(`-fit`: 5 pixels become 12). Drawing is at offset 0. A line that did not change is
not written. Lines are made in normal memory and copied, the screen is never read.
Colour order: RGB565, or 0xFFRRGGBB.

## QR code

With `-screen`, a QR code with `http://<address>:<port>/` is shown from the start until a
page connects, and again 20 s after the last one is gone. "Play with the touch screen"
(needs `-touch`) hides it until nothing was touched for 60 s. The game stands still and
the beeper is quiet meanwhile. Without `A` or `-addr` the address is the one the default
route uses, never docker, tailscale or tunnels; it is looked up again every 3 s.

## Touch zones (800x480)

    x: 0      160                640      800
       +-------+-------------------+-------+
       | menu  |      walk         | EXIT  |  y 0..80
       +-------+  (160..640, 0..200)+------+
       | turn  +-------------------+ turn  |
       | left  |      throw        | right |  y 80..400
       +-------+-----+-------------+-------+
       |  next toy   |     open door       |  y 400..480, border at x 400
       +-------------+---------------------+

In menus: walk = up, the bottom row = down, throw = OK, left/right as they are,
menu = one step back. In a yes/no question: left = no, anything else = yes. EXIT is drawn on
the screen all the time with `-touch` and needs to be held for 1 s. A release
shorter than 70 ms counts as still pressed.

`sl_touch(pressed, x, y, state)` is the input function without a device.

## Web

| Path | What |
|---|---|
| `/` | the game page |
| `/screen` | stand-in for the printer screen, needs `-screen` |
| `/about` | about and licences |
| `/stats` | numbers as JSON: CPU time per frame, sizes, memory |
| `/lump/DS...`, `/lump/D_...` | sounds and songs out of the data file |
| `/ws`, `/ws-screen` | WebSocket; only pages from the same host may connect |

One page plays, the others watch. When the player has not touched anything for 8 s,
or is gone, the others get a "Take over" button. A phone that does not answer for
15 s is dropped.

### WebSocket messages

Binary, the first byte is the type. To the page: `F` picture (byte 1: key frame;
from byte 4: packed data, see `src/sl_codec.c`), `P` palette, `T` state, `R` role,
`S` `U` `X` sound start, change, stop, `M` `N` `V` `Z` song, stop, volume, pause,
`E` game event, `D` head move (x, y as int16 in 0.1 mm, speed, ms as uint16), `d`
rest, `G` light (255: as it was), `W` toolhead moves, `Y` press held keys again, `Q` beeper cue. From the page: `k` key (down,
code), `r` release all, `b` left the window, `m` mouse, `a` picture received, `v`
visible, `s` its sound is on or off, `p` wants pictures, `o` printer screen on or off, `t` take over, `w` next
toy, `d` toolhead moves (0, 40, 100; 1: question answered), `x` end the game, `i` number of the page, `h` keys or fingers are still down (every 0.5 s).

In printer mode no page asks for pictures, and then none are packed or sent.

## Memory

No writes besides `-home`. `/tmp` is not used. Peak memory: see `docs/measurements.md`.

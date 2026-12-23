# Sleigh the Demons (beta)

*It was a few nights before Christmas, and all through the shop,*  
*not a stepper was stirring, the fans had all stopped.*  
*The spools were all loaded in the IFS with care,*  
*in hopes that no tangles were hiding in there.*

*When up on the screen there arose such a clatter,*  
*I ran to my printer to see what was the matter.*  
*No failed first layer, no spaghetti in sight,*  
*but demons in Santa hats, spoiling for a fight!*

*I picked up my phone, scanned the code on the screen,*  
*and it turned to the best gamepad I'd ever seen.*  
*With snowballs to throw and a candy cane too,*  
*I chased ugly sweaters the whole dungeon through.*

*The beeper was singing, the toolhead was dancing,*  
*the chamber light flickered like reindeer were prancing.*  
*And it called, as I won, with a bright little glint:*  
***"Merry Christmas to all, and to all a good print!"***

<sub>With apologies to Clement Clarke Moore, who wrote the original in 1823.</sub>

![The title on the printer's screen](docs/images/title.png)

A Christmas snowball fight on the screen of a Flashforge AD5X with Kiln OS.
The picture is on the printer, your phone is the gamepad and plays the sound.

## How to start

Switching the plugin on doesn't start the game. You start it when you want to
play:

1. **On the printer's screen:** tap the **three dots** > **Macro Browser** >
   **Sleigh Start** > **Run**.
2. The game appears and shows a **QR code**. **Scan it with your phone.** The
   phone has to be in the same home network as the printer, usually your Wi-Fi.
3. Tap **Play on the printer screen**. Your phone is now the gamepad, and the
   music plays on it.

![The QR code on the printer's screen](docs/images/qr-screen.png)

**No printer screen nearby?** In Fluidd or Mainsail, press **SLEIGH_START** in
the macro list. In Mainsail you can also use **Sleigh the Demons** in the side
menu.

**To stop:** hold **EXIT** on the printer's screen for a second, or tap **End
the game** on your phone. Kiln's normal screen comes back.

**It doesn't start?** It won't run while something prints, is paused or waits
to be resumed, or while a heater is on. The printer tells you which one it is.

![A level on the printer's screen](docs/images/play.png)

## A button on your home screen

If you play more often, you can give the game its own tile:

1. In **Settings**, switch on **Advanced settings** (at the bottom). Then
   switch on **Allow Home Screen Editing** in **Settings > Touch & Input**.
2. On the home screen, swipe past the last page to **Add page**, tap **+** and
   choose **Empty**.
3. Hold a finger on the empty page. Tap **+** in the navigation bar, then
   **Controls > Macro Button**, then **Done**.
4. Tap the new tile and choose **Sleigh Start** under **Macro**. You can pick
   an icon and a colour under **Appearance**. To start with one tap, switch
   off **Require Confirmation** under **Options**.

You can switch both settings from step 1 off again.

## Install

It needs an AD5X with Kiln OS v1.0.0 or later. Toolhead moves need v1.3.0 or
later; on an older version the game's page says so and the game works without
them ("Tested on" below). In a root shell on the printer (SSH):

```
cd /data/ad5x/plugins
su klipper -s /bin/sh -c 'git clone https://github.com/kilnos-labs/kiln-sleigh.git sleigh'
```

Then in the console of Fluidd or Mainsail:

```
ENABLE_PLUGIN NAME=sleigh ROOT=1
```

`ROOT=1` is there because the plugin has a small helper that runs as root
("What runs as root" below).

## Moves

If you like, the toolhead moves with the game. On the game's page, choose
**Toolhead moves**: Off, Gentle or Full. A question about the print, the door
and your hands comes first, then the printer homes. You can play meanwhile.
Moves are off at the start of every game.

## Safety

The toolhead does not move unless the player switches it on, on the game's
page ("Toolhead moves": Off, Gentle or Full). It is off at the start of every
game, and again when another phone takes over, when the page is opened anew, or
when the phone is away for more than 10 seconds. If the phone only loses its
connection for a moment, the head stands still and goes on when the same page is
back, without a new question.

- Take the print off the plate, close the door and keep your hands out while
  it is on. The AD5X has no door switch the plugin could check, so this is up
  to you. Not a game for small children alone at the printer.
- Both heaters must be off and the nozzle below 50 °C.
- The printer homes first if it has to, which leaves the bed near the bottom.
  A bed that is higher than Z 150 is lowered to there. It never goes up for
  the game, and Z and the extruder don't move while you play.
- The head stays in a square of 120 x 120 mm around the middle, far from the
  purge box and the cutter, at most 200 mm/s and 3000 mm/s², with the normal
  motor currents.
- It stands still in menus, in a pause, without a player and after 30 seconds
  without input. After two minutes without a move the moves switch off, and
  you have to confirm again.
- When moves end, the head may finish what is already on its way, for up to
  about one and a half seconds. The emergency stop ends it at once.
- So far the moves were tried on one AD5X only, and briefly. That one runs
  Kiln's own Klipper host, as the AD5X does by default. They are untested on a
  real printer with the older Python Klipper.
- The limits are in the Klipper macros (`plugin.cfg`), not in the game. A bug
  in the game, or somebody on your network, can't get past them.
- The emergency stop in Fluidd and Mainsail and the power switch work as
  always. While the game has the screen, there is no emergency stop button on
  the printer's own screen. Keep Fluidd or Mainsail open when moves are on.

**There is no login.** The game's page is open to everyone on your home
network, like the rest of the printer's pages. So somebody else at home could
take over the game, answer the safety question and switch the moves on. The
page asks again after every takeover, and only the player of the moment can
answer. That keeps accidents away, not a person who wants to do it. If that
worries you, don't use the game while someone has their hands in the printer,
and don't leave it running. The limits above hold in any case.

If you had a bed mesh loaded, it is switched off while moves are on (it would
move Z) and loaded again afterwards. A mesh that has no name, such as the one
of your last print, is not loaded again; Kiln's print start makes a new one.

## Good to know

- Playing on a phone? Level 2 is harder with touch controls. Start with
  **Silent Night**, the easiest setting, and save often.
- You can also play on the phone alone (**Play here**), or with the printer's
  touch screen as a simple gamepad.
- The printer's beeper and the chamber light join in. The start page
  (`http://<printer-ip>/server/sleigh/page`) has switches for both.
- The game also doesn't start during an update or with little free memory. A
  print start, a heater that is switched on or an emergency stop ends a running
  game at once.
- The normal screen also comes back when nobody plays for a while, and when the
  game crashes.
- This is a first beta. I made it for fun, and it moves a real machine if you
  switch that on, so please read "Safety" before you do.

## Tested on

| Kiln OS | Game, screen, light, beeper | Toolhead moves |
|---|---|---|
| v1.3.1 test version | played on one AD5X | tried on the same AD5X, briefly |
| v1.3.0 | tested without a printer | tested without a printer |
| v1.0.0, v1.1.3, v1.2.2 | tested without a printer | not available |

"Without a printer" means: I ran the released system files of that version on a
computer, with its own touch screen program and Moonraker, and let the game
start, stop, crash and make way for a print. What the plugin asks of Klipper I
tried separately in that version's own Klipper. The real screen, touch panel and
speaker were not part of that. If you play on one of these versions, please tell
me how it went.

Why no moves before v1.3.0: there, Klipper itself may wait up to half a second
when a tune starts or stops. The head's next steps are only sent about a tenth
of a second ahead, so that could stop Klipper with an error.

## Known issues

- Loading a saved game failed once in a test: the menu stayed open and the old
  level went on. If that happens, load it again.
- I have not tried an iPhone. The sound with the ring switch off and keeping
  the screen awake may not work there.

If something breaks, please tell me what you did and which phone you use.
Two logs help me: `moonraker.log` (lines with `sleigh:`) and the game's own,
`/run/sleigh/game.log`. Copy the second one before you start the next game or
restart the printer, because it starts anew then.

## Save the page on your phone

Open `http://<printer-ip>/server/sleigh/page` once and add it to your home
screen or bookmarks. From there you can start the game and open the gamepad
without touching the printer.

## What runs as root

`sleighd` (source: `src/sleighd.c`). It sleeps until a game starts. Then it
stops HelixScreen, opens the screen and the touch panel, and starts the game
as the ordinary user `klipper`. When the game ends for any reason it starts
HelixScreen again. It is two processes that watch each other. If both are
killed at the same moment in a game, the screen stays black until the printer
restarts.

It takes a handful of fixed words from the plugin's Moonraker part, never a
path or a command. The game's web server does not run as root.

## Switch off or remove

`DISABLE_PLUGIN NAME=sleigh` or `REMOVE_PLUGIN NAME=sleigh`. Both end a
running game, stop the helper and delete the saved games. Nothing stays
behind.

## Settings

In `moonraker.conf`, optional:

```
[sleigh]
min_memory_mb: 50
```

The printer's sounds follow your sound settings (`SOUND_SETUP`). Beeper and
light can be switched off on the start page.

## Build it yourself

Everything is here: the game (`source/game`), the unchanged engine
(`source/upstream/doomgeneric`), the helper and the scripts.

```
tools/build_data.sh                          # levels, pictures, music
CC=.../mipsel-buildroot-linux-gnu-gcc tools/build_mipsel.sh
```

`SOURCES` has the exact versions and checksums. Tests: `python3
tests/test_helper.py`, `python3 tests/test_component.py`.

## Credits and licences

- The game and this plugin: GPL-2.0 (`LICENSE`). The Moonraker part: GPL-3.0,
  as Moonraker.
- Engine: [doomgeneric](https://github.com/ozkl/doomgeneric), based on
  Chocolate Doom and the source code released by id Software. GPL-2.0.
- Levels, monsters and most sounds: [Freedoom](https://freedoom.github.io)
  0.13.0, changed. BSD-style licence (`web/freedoom-copying.txt`), people in
  `web/freedoom-credits.txt`.
- Pictures, toys and the arrangements of the public domain songs are made for
  this game (`source/game/CREDITS.md`).

This plugin has nothing to do with id Software, Flashforge or Freedoom.

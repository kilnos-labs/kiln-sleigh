# Measurements, 0.1

On an Intel i9-9900K, `-O2`, one thread. Nothing here was measured on a printer.

| What | Value |
|---|---|
| Program, stripped | 513 KB (x86) |
| `data/sleigh.wad` | 5.9 MB, about 2.3 MB with gzip -6, 1.6 MB with xz |
| `web/` | 96 KB |
| `music/` | 82 KB, only `beeper/` is needed next to the program |
| Peak memory (VmHWM) | 12.3 MB after a while in level 2, of it 3.4 MB private; the rest is the mapped data file, which the kernel can drop when memory is short. Up to 7ef8273 the file was not mapped by mistake: 5.9 MB private |

CPU time per frame:

| Part | Average |
|---|---|
| Printer mode, everything: game, drawing, scaling to 800x480 at 16 bits, network | 0.17 ms |
| of it the scaling, 121 of 200 lines changed | 0.05 ms |
| Phone mode with the printer screen on as well, everything | 0.28 ms |
| of it packing the picture | 0.09 ms, most 0.33 ms |
| Game and drawing alone, all levels, throwing all the time (`tests/play_all.sh`) | 0.09 to 0.10 ms |
| With nobody connected | next to nothing: the clock stands still |

Picture stream in phone mode: 11 KB a frame in ordinary play (3 Mbit/s at 35 frames
a second), 13 to 17 KB in heavy play (up to 5 Mbit/s), the largest frame 43 KB. In
printer mode no picture is sent.

## What that means for an X2600

An estimate, not a measurement. The PC runs at about 4 times the clock and does
perhaps 3 to 5 times the work per clock, so the factor is 12 to 20, plus slow memory
for the screen: 770 KB for a full picture at 16 bits, twice that at 32 bits.

- printer mode: 2 to 4 ms of computing and 2 to 8 ms of writing to the screen, so
  35 frames a second would take 15 to 40 % of one core
- phone mode without the screen: 4 to 7 ms, 15 to 25 % of one core

Measure on the printer with `/stats`, or `tests/play_all.sh` without the screen.

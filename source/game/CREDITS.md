# Credits and licences

**Program.** Based on doomgeneric (commit e257a09527062bfb986b6e5e0780839b6cbd5b71),
which is based on Chocolate Doom and the source code released by id Software. GNU
General Public License version 2, see `LICENSE`. The files in `src/`, `web/`,
`tools/` and `tests/` are ours, under the same licence.

> **For the plugin:** the GPL asks that whoever gets the program can also get its
> complete source: this repository with its patches, and the unchanged engine source
> of that commit. Ship both with the plugin or offer them at the same place.

**Levels, monsters, most walls and sounds.** Freedoom 0.13.0 (`freedoom1.wad`),
changed by `tools/build_wad.py`. BSD-style licence, `web/freedoom-copying.txt`;
people, `web/freedoom-credits.txt`. Levels E1M1, E1M5 and E1M8.

**Pictures.** Hats, jumpers, toys, trees, presents, snow, title and lettering are
drawn by the scripts `tools/art_*.py`. No found pictures, no fonts, no brands.

**Music.** Public domain melodies, written down note by note in `tools/music.py`
and arranged there. No found MIDI files or recordings.

| Song | Source |
|---|---|
| Jingle Bells | James Pierpont, "One Horse Open Sleigh", 1857 |
| Deck the Halls | "Nos Galan", traditional Welsh melody |
| Dance of the Sugar Plum Fairy | Pyotr Tchaikovsky, The Nutcracker, op. 71, 1892; only the first phrase of the celesta is used; harmony and the low answer are ours |
| We Wish You a Merry Christmas | traditional, West Country of England |
| Shchedryk | Mykola Leontovych, 1916, after a folk chant. Melody only, no lyrics |

The melodies were written down from memory of these works, not copied from a printed
edition. `music/check.py` compares them with a second write-up by scale degree and with
the rendered sound, `music/listen.sh` makes sound files. Both write-ups come from memory,
so compare them by ear or with a score before a wide release.

**Sounds.** The toys, pickups and pops are made by `tools/sounds.py`.

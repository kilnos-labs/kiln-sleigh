#!/bin/sh
# Ends a running game (HelixScreen comes back) and removes what the game
# left: its saved games and tunes, and its entry in Mainsail's side menu.
# Root removes the boot script after this.
[ -x ./sleighd ] && ./sleighd stop
rm -rf /run/sleigh
# These two folders are user klipper's: as klipper, so a link planted there
# can't lead root anywhere
su klipper -s /bin/sh -c 'rm -rf /home/klipper/printer_data/sleigh; rm -f /home/klipper/printer_data/config/midi/sleigh-*.mid; rmdir /home/klipper/printer_data/config/midi 2>/dev/null'
# navi.py: root's copy, next to this script
su klipper -s /bin/sh -c '/usr/bin/python3 -B /data/ad5x/plugins-root/sleigh/navi.py remove /home/klipper/printer_data/config'
exit 0

#!/bin/sh
# Sleigh the Demons: the root helper that lends the touch screen to the game
# (sleighd, src/sleighd.c in the plugin). Runs from root's copy.
I=/data/ad5x/plugins-root/init.d
chmod 755 ./sleighd
./sleighd stop
mkdir -p $I
cp S80sleigh $I/S80sleigh && chmod 755 $I/S80sleigh || exit 1
$I/S80sleigh start

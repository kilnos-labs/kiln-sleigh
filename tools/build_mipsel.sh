#!/bin/sh
# Builds the two programs for Kiln OS on the AD5X (MIPS32r5, FP64, NaN2008,
# glibc) with Kiln OS's own Buildroot toolchain, and copies the page and the
# tunes next to them. bin/sleigh is the game, root/sleighd the root helper.
#
#   CC=/path/to/output/host/bin/mipsel-buildroot-linux-gnu-gcc tools/build_mipsel.sh
#
# Same source, same compiler: the same bytes. data/ is made by
# tools/build_data.sh.
set -eu
cd "$(dirname "$0")/.."
: "${CC:?set CC to the Kiln OS Buildroot mipsel gcc}"
STRIP=${STRIP:-$(dirname "$CC")/mipsel-buildroot-linux-gnu-strip}
export SOURCE_DATE_EPOCH=0
B=build/mipsel
rm -rf build/game "$B"
mkdir -p "$B" bin
cp -r source/game build/game
make -C build/game -j2 UPSTREAM="$PWD/source/upstream/doomgeneric/doomgeneric" B=out CC="$CC" CFLAGS="-O2" out/sleigh > build/game.log 2>&1 || { tail -20 build/game.log; exit 1; }
cp build/game/out/sleigh bin/sleigh
"$CC" -std=gnu11 -Wall -Wextra -Os -o root/sleighd src/sleighd.c
"$STRIP" bin/sleigh root/sleighd
chmod 755 bin/sleigh root/sleighd
rm -rf web tunes
cp -r source/game/web web
mkdir tunes
cp source/game/music/beeper/*.mid tunes/
{
	echo "Compiled files in this plugin and what they are built from. All of the"
	echo "source is in this repository."
	echo
	echo "bin/sleigh: the game"
	echo "  source: source/game (commit $(cat source/GAME_COMMIT)), its patches/ on"
	echo "          source/upstream/doomgeneric (https://github.com/ozkl/doomgeneric,"
	echo "          commit $(cat source/ENGINE_COMMIT), unchanged)"
	echo "  options: -O2, see source/game/Makefile"
	echo "  licence: GPL-2.0 (LICENSE)"
	echo "  sha256: $(sha256sum bin/sleigh | cut -d' ' -f1)"
	echo "root/sleighd: the root helper"
	echo "  source: src/sleighd.c"
	echo "  options: -std=gnu11 -Os"
	echo "  licence: GPL-2.0 (LICENSE)"
	echo "  sha256: $(sha256sum root/sleighd | cut -d' ' -f1)"
	echo "compiler: $("$CC" --version | head -1)"
	echo "build: tools/build_mipsel.sh"
	echo
	echo "data/sleigh.wad: levels, pictures, sounds and music (data, not a program)"
	echo "  source: Freedoom 0.13.0 (freedoom-0.13.0.zip, sha256"
	echo "          3f9b264f3e3ce503b4fb7f6bdcb1f419d93c7b546f4df3e874dd878db9688f59),"
	echo "          changed by source/game/tools/build_wad.py"
	echo "  licence: BSD style (web/freedoom-copying.txt, web/freedoom-credits.txt)"
	echo "  build: tools/build_data.sh"
	[ ! -f data/sleigh.wad ] || echo "  sha256: $(sha256sum data/sleigh.wad | cut -d' ' -f1)"
} > SOURCES
ls -l bin/sleigh root/sleighd

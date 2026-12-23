#!/bin/sh
# Plays all three levels with every toy, without a browser. With a build made by
#   make B=build/san CFLAGS="-O1 -g -fsanitize=address,undefined"
# it also finds memory and alignment mistakes: tests/play_all.sh build/san/sleigh
cd "$(dirname "$0")/.." || exit 1
BIN=$PWD/${1:-build/sleigh}; WAD=$PWD/data/sleigh.wad
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cat > "$T/s" <<'S'
60 give
60 god
61 key 51 2
70 bench
70 key 173 500
90 key 163 30
150 key 172 40
220 key 52 2
250 key 163 60
350 key 174 60
420 key 53 2
450 key 163 40
560 key 54 2
590 key 163 60
660 look 11 200
700 look 15 200
720 key 163 60
800 key 49 2
830 key 163 40
860 quit
S
for m in "1 1" "1 2" "1 8"; do
  (cd "$T" && ASAN_OPTIONS=detect_leaks=0 "$BIN" -iwad "$WAD" -warp $m -script s 2>&1) | grep -E 'BENCH|rror|SUMMARY' |
    sed 's/0x[0-9a-f]*//g' | cut -c1-190 | sort | uniq -c | sort -rn | head -12
done

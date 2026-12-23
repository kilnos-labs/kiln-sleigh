#!/bin/sh
# Looks for crashes: random play in all levels with a build that stops at the first
# wrong memory access.
#   tests/hunt.sh [frames per seed] [processes] first_seed last_seed
# Not checked, and why: shifts of negative numbers and signed overflow, the engine
# does fixed point with them all over and -fwrapv defines the result.
cd "$(dirname "$0")/.." || exit 1
FR=${1:-100000}; NP=${2:-4}; A=${3:-1}; Z=${4:-4}
nice -n 10 make -j4 HUNT=1 B=build/hunt CC=gcc CFLAGS="-O1 -g -DSL_HUNT -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize=shift,signed-integer-overflow -fno-sanitize-recover=all" >build/hunt.log 2>&1 || { grep -E 'error|undefined' build/hunt.log; exit 1; }
OUT=$PWD/build/hunt-out; mkdir -p "$OUT"; ROOT=$PWD; export FR OUT ROOT
seq "$A" "$Z" | xargs -P "$NP" -I{} sh -c '
  d=$(mktemp -d "$OUT/tmp.XXXXXX"); truncate -s 0 "$d/screen"
  cd "$d" && ASAN_OPTIONS=handle_abort=1:detect_leaks=0:detect_stack_use_after_return=1 UBSAN_OPTIONS=print_stacktrace=1 nice -n 10 "$ROOT/build/hunt/sleigh" -iwad "$ROOT/data/sleigh.wad" -screen "$d/screen" -storm {} "$FR" >"$OUT/{}.log" 2>&1
  rc=$?; rm -rf "$d"
  if [ $rc = 0 ]; then grep STORM "$OUT/{}.log" | sed "s/^/seed {}: /"; else
    echo "seed {}: exit $rc: $(grep -m1 -E "runtime error|ERROR: Addr" "$OUT/{}.log" | cut -c1-200) | $(grep -E "^ *#[0-9] " "$OUT/{}.log" | head -9 | sed "s/ *#. 0x[0-9a-f]* in //; s# .*/# #" | tr "\n" ";")"; fi'

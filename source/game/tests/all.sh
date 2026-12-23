#!/bin/sh
# Every test, about five minutes. The long crash hunt is separate: tests/hunt.sh
cd "$(dirname "$0")/.." || exit 1
PY="${PY:-.venv/bin/python}"; bad=0
t() { n=$1; shift; if o=$("$@" 2>&1); then echo "ok    $n: $(echo "$o" | tail -1 | cut -c1-150)"; else bad=1; echo "FAIL  $n"; echo "$o" | tail -12; fi; }
gcc -O1 -Wall -Wextra -fsanitize=address,undefined tests/motion_test.c src/sl_motion.c -lm -o build/motion_test
t motion build/motion_test
t interface $PY -I tests/iface_test.py
t taps node tests/tap_test.mjs
t qr $PY -I tests/qr_test.py
t again $PY -I tests/again_test.py
t drops $PY -I tests/drop_test.py
t phone node tests/out_phone_test.mjs 6
t lobby $PY -I tests/lobby_test.py
t hosts tests/host_test.sh
t confirm tests/confirm_test.sh
t levels tests/play_all.sh
t music node tests/music_test.mjs
exit $bad

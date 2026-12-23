#!/bin/sh
# Real touches on a phone-sized page: safety question, Confirm, refusal, homing, on, off.
cd "$(dirname "$0")/.." || exit 1
.venv/bin/python -I tests/fake_owner.py 18586 & O=$!; sleep 1.2
R=$(timeout 60 node tools/browser.mjs http://127.0.0.1:18586/ 390x844t wait:5300 "tap:#welcome [data-level='40']" wait:300 'eval:"ask "+!document.querySelector("#ask").hidden' tap:#ask-no wait:300 'eval:"cancelled "+[moves.st,moves.level]' \
  "tap:#welcome [data-level='40']" wait:200 tap:#ask-yes wait:1000 'eval:"refused "+moves.st+" "+moves.why.slice(0,24)' "tap:#welcome [data-level='100']" wait:200 tap:#ask-yes wait:700 'eval:"homing "+[moves.st,moves.pct,moves.level]' \
  tap:#w-ctl wait:3200 'eval:"on "+[moves.st,moves.level]' tap:#bset wait:300 "tap:#set [data-level='0']" wait:500 'eval:"off "+[moves.st,moves.level]')
kill $O; echo "$R"
W='"ask true"
"cancelled 1,0"
"refused 4 The nozzle is still warm"
"homing 2,35,100"
"on 3,100"
"off 1,0"'
[ "$R" = "$W" ] && echo ok

#!/bin/sh
# Who may open the game's socket: names of the home network only.
cd "$(dirname "$0")/.." || exit 1
P=18585; H=$(mktemp -d); bad=0
build/sleigh -iwad data/sleigh.wad -home "$H" -bind 127.0.0.1 -port $P >/dev/null 2>&1 & G=$!; sleep 1
c() { r=$(curl -s -o /dev/null -m 1 -w '%{http_code}' -H "Host: $1" -H "Origin: $2" -H 'Upgrade: websocket' -H 'Connection: Upgrade' -H 'Sec-WebSocket-Key: AAAAAAAAAAAAAAAAAAAAAA==' http://127.0.0.1:$P/$S)
  [ "$r" = "$3" ] || { bad=1; echo "FAIL $1 $2: $r, not $3"; }; }
for S in ws ws-screen; do
for h in 192.0.2.56:8495 localhost:8495 kiln ad5x:8495 kiln.local kiln.lan:8495 kiln.home Ad5x.LOCAL:8495 ad5x.local.:8495 192.0.2.7:8495; do c $h http://$h 101; done
for h in evil.example:8495 evil.example 192.0.2.56.evil.example local.evil.com .com '[::1]:8495' 192.0.2.7.evil.example:8495 evil.example.local.example:8495 192.0.2.7x.org 1.2.3 .:8495; do c "$h" "http://$h" 403; done
c 192.0.2.56:8495 http://evil.example 403; c 192.0.2.56:8495 null 403
done
r=$(curl -s -o /dev/null -m 1 -w '%{http_code}' -H 'Host:' -H 'Sec-WebSocket-Key: AAAAAAAAAAAAAAAAAAAAAA==' http://127.0.0.1:$P/ws)
[ "$r" = 403 ] || { bad=1; echo "FAIL no Host: $r"; }
kill $G; [ $bad = 0 ] && echo ok; exit $bad

#!/bin/sh
# Renders all songs for listening: music/listen.sh, files in listen/. Needs chromium and ffmpeg.
cd "$(dirname "$0")/.." || exit 1
python3 tools/music.py > /dev/null
rm -rf listen && mkdir -p listen/wav listen/beeper
S='jingle_bells_dance:63 jingle_bells:70 deck_the_halls:60 shchedryk:62 sugar_plum:60 we_wish_you:60'
nice -n 19 node music/render.mjs listen/wav $S
nice -n 19 node music/render.mjs listen/wav $(for s in $S; do echo "$s:solo"; done)
[ -f "${WAD:-data/sleigh.wad}" ] && nice -n 19 node music/render.mjs listen/wav jingle_bells:60:fx shchedryk:60:fx
nice -n 19 python3 music/beeper.py music/beeper listen/wav
for f in listen/wav/*.wav; do
  n=$(basename "$f" .wav)
  case $n in *_solo) continue;; beeper_*) o=listen/beeper/${n#beeper_}.mp3;; *) o=listen/$n.mp3;; esac
  nice -n 19 ffmpeg -v error -y -i "$f" -b:a 160k -map_metadata -1 "$o"
done

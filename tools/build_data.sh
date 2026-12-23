#!/bin/sh
# Builds data/sleigh.wad (levels, pictures, sounds, music) from Freedoom
# 0.13.0 and the scripts in source/game/tools.
#   tools/build_data.sh        needs python3, curl, unzip, network once
# FREEDOOM_ZIP=FILE takes a downloaded copy, PYTHON=... a Python that has
# numpy 2.5.5 and pillow 13.0.0 already.
set -eu
cd "$(dirname "$0")/.."
URL=https://github.com/freedoom/freedoom/releases/download/v0.13.0/freedoom-0.13.0.zip
SHA=3f9b264f3e3ce503b4fb7f6bdcb1f419d93c7b546f4df3e874dd878db9688f59
B=$PWD/build/data
mkdir -p "$B" data
ZIP=${FREEDOOM_ZIP:-$B/freedoom-0.13.0.zip}
[ -f "$ZIP" ] || curl -fsSL -o "$ZIP" "$URL"
echo "$SHA  $ZIP" | sha256sum -c -
rm -rf "$B/freedoom"; mkdir "$B/freedoom"
unzip -q "$ZIP" 'freedoom-0.13.0/freedoom1.wad' -d "$B/freedoom"
if [ -z "${PYTHON:-}" ]; then
	PYTHON=$B/venv/bin/python
	[ -x "$PYTHON" ] || { python3 -m venv "$B/venv"; "$B/venv/bin/pip" -q install numpy==2.5.5 pillow==13.0.0; }
fi
"$PYTHON" source/game/tools/build_wad.py "$B/freedoom/freedoom-0.13.0/freedoom1.wad" data/sleigh.wad
find source -name __pycache__ -type d -prune -exec rm -rf {} +
sha256sum data/sleigh.wad

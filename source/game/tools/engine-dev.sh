#!/bin/sh
# Work on the engine patches.
#   tools/engine-dev.sh open    make build/edev, a git tree with one commit per patch
#   tools/engine-dev.sh save    write the commits of build/edev back to patches/
set -e
cd "$(dirname "$0")/.."
UP=${UPSTREAM:-../upstream/doomgeneric/doomgeneric}
G="git -c user.name=djvalic -c user.email=djvalic@users.noreply.github.com -C build/edev"
case "$1" in
open)
  rm -rf build/edev; mkdir -p build/edev; cp "$UP"/*.[ch] build/edev/
  $G init -q -b main; $G add -A; $G commit -qm upstream
  [ -f patches/series ] && while read -r p; do
    [ -z "$p" ] || { patch -s -p1 -d build/edev < "patches/$p"; $G add -A; $G commit -qm "${p%.patch}"; }
  done < patches/series ;;
save)
  rm -f patches/*.patch; : > patches/series
  for c in $($G rev-list --reverse main | tail -n +2); do
    n=$($G log -1 --format=%s "$c")
    $G diff --no-color "$c^" "$c" > "patches/$n.patch"; echo "$n.patch" >> patches/series
  done; cat patches/series ;;
*) echo "open or save"; exit 1 ;;
esac

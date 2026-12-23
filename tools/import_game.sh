#!/bin/sh
# For the maintainer: copies the game's source at one commit, and the
# unchanged engine source it is built from, into source/.
#   tools/import_game.sh GAME_REPO [COMMIT]     ENGINE_REPO: doomgeneric clone
set -eu
cd "$(dirname "$0")/.."
GAME=$1 REV=$(git -C "$1" rev-parse "${2:-HEAD}")
ENGINE=${ENGINE_REPO:-$GAME/../upstream/doomgeneric}
ENGINE_REV=e257a09527062bfb986b6e5e0780839b6cbd5b71
rm -rf source
mkdir -p source/game source/upstream/doomgeneric
git -C "$GAME" archive "$REV" | tar -x -C source/game
git -C "$ENGINE" archive "$ENGINE_REV" LICENSE README.md doomgeneric | tar -x -C source/upstream/doomgeneric
rm -rf source/game/shots			# pictures of the game, not source
tools/check_public.sh source || { rm -rf source; echo "not imported"; exit 1; }
echo "$REV" > source/GAME_COMMIT
echo "$ENGINE_REV" > source/ENGINE_COMMIT
echo "game $REV, engine $ENGINE_REV"

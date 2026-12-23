#!/bin/sh
# Before anything is published: no private network address, no other author,
# in any commit of any branch. tools/import_game.sh runs the first part on
# what it imports.
#   tools/check_public.sh          the whole history
#   tools/check_public.sh DIR      the files in DIR
# Allowed: documentation addresses (192.0.2.x) and the made-up ones below.
cd "$(dirname "$0")/.." || exit 1
OK='^(10\.0\.0\.7|172\.16\.254\.254|192\.168\.178\.123|192\.168\.7\.[89]|192\.168\.0\.0|172\.16\.0\.0|10\.0\.0\.0)$'
IP='(10\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}|192\.168\.[0-9]{1,3}\.[0-9]{1,3}|172\.(1[6-9]|2[0-9]|3[01])\.[0-9]{1,3}\.[0-9]{1,3})'
bad() { grep -aoE "(^|[^0-9.])$IP" | sed 's/^[^0-9]//' | grep -vE "$OK" | sort | uniq -c; }
if [ $# = 1 ]; then
	found=$(find "$1" -type f -exec cat {} + | bad)
	[ -z "$found" ] || { echo "private addresses in $1:"; echo "$found"; exit 1; }
	exit 0
fi
rc=0
found=$(git log -p --all --text --no-color --format=%B | bad)
[ -z "$found" ] || { echo "private addresses in the history:"; echo "$found"; rc=1; }
who=$(git log --all --format='%an <%ae>%n%cn <%ce>' | sort -u | grep -vxF 'djvalic <djvalic@users.noreply.github.com>')
[ -z "$who" ] || { echo "other authors: $who"; rc=1; }
[ $rc = 0 ] && echo "check_public: OK, $(git rev-list --all --count) commits"
exit $rc

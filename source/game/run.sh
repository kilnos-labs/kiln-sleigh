#!/bin/sh
# Sleigh the Demons: start (default), stop, restart, status.
#   PORT=8495 BIND=0.0.0.0 WAD=data/sleigh.wad ./run.sh [start|stop|restart|status] [engine options]
set -u
cd "$(dirname "$0")" || exit 1
HERE=$PWD
PORT=${PORT:-8495}; BIND=${BIND:-0.0.0.0}
RUN=$HERE/run/$PORT; PIDFILE=$RUN/pid
WAD=${WAD:-$HERE/data/sleigh.wad}
cmd=${1:-start}; [ $# -gt 0 ] && shift

# Our process, and only ours: the PID from the file must run our program.
ours() {
  [ -s "$PIDFILE" ] || return 1
  pid=$(cat "$PIDFILE")
  case $(readlink "/proc/$pid/exe" 2>/dev/null) in "$HERE/build/sleigh"*) return 0 ;; esac
  return 1
}
stop() {
  if ours; then
    kill "$pid"
    i=0; while [ -d "/proc/$pid" ] && [ $i -lt 30 ]; do sleep 0.1; i=$((i + 1)); done
    [ -d "/proc/$pid" ] && kill -9 "$pid"
    echo "stopped $pid"
  fi
  rm -f "$PIDFILE"
}
start() {
  if ours; then echo "already running, pid $pid, port $PORT"; return 0; fi
  [ -x build/sleigh ] || { echo "build it first: make"; return 1; }
  [ -s "$WAD" ] || { echo "no $WAD: make"; return 1; }
  if ss -ltnH "sport = :$PORT" 2>/dev/null | grep -q .; then echo "port $PORT is used by another program"; return 1; fi
  mkdir -p "$RUN/home"
  cd "$RUN/home" || return 1
  HOME=$RUN/home setsid nice -n 19 "$HERE/build/sleigh" -iwad "$WAD" -bind "$BIND" -port "$PORT" -web "$HERE/web" -screen "$RUN/screen" "$@" \
    >"$RUN/log" 2>&1 </dev/null &
  echo $! > "$PIDFILE"
  cd "$HERE" || return 1
  sleep 1
  if ours; then echo "running, pid $pid, http://<this machine>:$PORT/"; else echo "did not start:"; tail -5 "$RUN/log"; return 1; fi
}
case "$cmd" in
  start) start "$@" ;;
  stop) stop ;;
  restart) stop; start "$@" ;;
  status) if ours; then echo "running, pid $pid, port $PORT"; else echo "not running"; fi ;;
  *) echo "start, stop, restart or status"; exit 1 ;;
esac

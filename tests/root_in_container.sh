#!/bin/bash
# The root scripts as root on the printer's real paths, in a THROWAWAY
# container (never on a computer you use, never on the printer): who the game
# runs as, who may use the socket, and what install.sh leaves after
# uninstall.sh. The screen is a plain file, the touch screen a stand-in.
#   docker run --rm -v PLUGIN:/plugin:ro IMAGE bash /plugin/tests/root_in_container.sh
# IMAGE needs gcc and python3.
[ "$(id -u)" = 0 ] && [ -f /.dockerenv ] || { echo "only as root in a container"; exit 1; }
set -u
fails=0
ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
groupadd -g 1103 klipper; useradd -u 1101 -g klipper -d /home/klipper -m klipper
D=/data/ad5x; R=$D/plugins-root/sleigh
mkdir -p $D/plugins $R /etc/init.d /usr/lib/helixscreen/bin /home/klipper/printer_data/config /var/run
cp -r /plugin $D/plugins/sleigh; cp -r /plugin/root/. $R/
export SLEIGH_ROOT=
gcc -w -O1 -DSLEIGH_TEST -o $R/sleighd /plugin/src/sleighd.c -lm
gcc -w -O1 -o $D/plugins/sleigh/bin/sleigh /plugin/tests/fake_game.c
gcc -w -O1 -o /usr/lib/helixscreen/bin/helix-screen /plugin/tests/fake_helix.c
chown -R klipper:klipper $D/plugins /home/klipper; chown -R root:root $R
truncate -s 1536000 /dev/fb0; chmod 600 /dev/fb0
echo play > /mode; touch /args /got; chmod 666 /args /got
cat > /etc/init.d/S70helixscreen <<'X'
#!/bin/sh
PID=/var/run/helixscreen.pid; X=/usr/lib/helixscreen/bin/helix-screen
case "$1" in
start) p=$(cat $PID 2>/dev/null); [ -n "$p" ] && [ "$(readlink /proc/$p/exe)" = $X ] && exit 0
  SLEIGH_ROOT= setsid $X </dev/null >/dev/null 2>&1 & echo $! > $PID ;;
stop) kill $(cat $PID); rm -f $PID ;;
esac
X
/bin/sh /etc/init.d/S70helixscreen start; sleep .3
files() { find / -xdev \( -path /proc -o -path /sys -o -path /tmp -o -path "$D/plugins" \) -prune -o \( -type f -o -type s -o -type d \) -print | sort; }
files > /tmp/before
cd $R
env -i PATH=$PATH SLEIGH_ROOT= PLUGIN=sleigh PLUGIN_DIR=$D/plugins/sleigh KILN_ACTION=install /bin/sh ./install.sh
ok "install.sh starts the helper" '[ -S /run/sleigh/sock ] && [ -s /run/sleigh/pid ]'
ok "socket: root and group klipper only" '[ "$(stat -c %U:%G:%a /run/sleigh/sock)" = root:klipper:660 ]'
ok "another user can't use it" '! setpriv --reuid 65534 --regid 65534 --clear-groups python3 -c "import socket; socket.socket(socket.AF_UNIX).connect(\"/run/sleigh/sock\")" 2>/dev/null'
setpriv --reuid klipper --regid klipper --clear-groups python3 - <<'X' &
import socket, time
s = socket.socket(socket.AF_UNIX); s.connect("/run/sleigh/sock"); s.sendall(b"start\n")
t = time.time()
while time.time() < t + 4: s.recv(4096)
s.sendall(b"stop\n")
while s.recv(4096): pass
X
sleep 2.5
g=$(ps -eo pid=,args= | awk '$2 == "sleigh" && $3 == "-iwad" { print $1 }')
ok "the game runs" '[ -n "$g" ]'
grep -E "^(Uid|Gid|Groups|NoNewPrivs|CapEff)" /proc/$g/status
ok "as user klipper, for good" 'grep -q "^Uid:.1101.1101.1101.1101" /proc/$g/status && grep -q "^NoNewPrivs:.1" /proc/$g/status && grep -q "^CapEff:.0*$" /proc/$g/status'
ok "in no other group" '[ -z "$(sed -n "s/^Groups:[[:space:]]*//p" /proc/$g/status | tr -d " ")" ]'
ok "can't open the screen again itself" '! setpriv --reuid klipper --regid klipper --clear-groups sh -c "< /dev/fb0" 2>/dev/null'
ok "below Klipper: nice 15, first for the memory killer" '[ "$(ps -o ni= -p $g | tr -d " ")" -ge 15 ] && [ "$(cat /proc/$g/oom_score_adj)" = 800 ]'
ionice -p $g
wait
ok "the touch screen is back" '[ "$(readlink /proc/$(cat /var/run/helixscreen.pid)/exe)" = /usr/lib/helixscreen/bin/helix-screen ]'
touch /home/klipper/printer_data/sleigh/save
setpriv --reuid klipper --regid klipper --clear-groups python3 -B -c 'import sys; sys.path.insert(0, "/plugin/root"); import navi; print(navi.add("/home/klipper/printer_data/config"))'
env -i PATH=$PATH SLEIGH_ROOT= PLUGIN=sleigh KILN_ACTION=uninstall /bin/sh ./uninstall.sh; echo "uninstall: $?"
rm -f $D/plugins-root/init.d/S80sleigh		# root's agent does this
rmdir $D/plugins-root/init.d
files > /tmp/after
ok "nothing left behind" 'diff /tmp/before /tmp/after'
echo "root_in_container: $fails failed"; exit $fails

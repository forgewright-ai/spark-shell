#!/bin/sh
# test/old_server_proof.sh -- a tree's shell against another release's notifications server, on a private bus: a notice
# up, then the shell's dismiss, as after an update with the session still running (the server is the old one until the
# next login). The proof v0.219.2 lacked: its shell sent the own steps where only a new server answers.
#   sh test/old_server_proof.sh SHELL_TREE SERVER_PY LABEL
# e.g. git show v0.219.1:lib/notifications.py > /var/tmp/old.py; sh test/old_server_proof.sh "$PWD" /var/tmp/old.py old
# says: whether the own name is held, the notice before, the dismiss's words, and after: [] when it went
T=$1; S=$2; L=$3
 D=${OLD_SERVER_DIR:-/var/tmp/old-server-proof}/$L; rm -rf "$D"; mkdir -p "$D/run" "$D/home"; chmod 700 "$D/run"
# a bus that starts nothing: the session's config reads your service files, and would start your installed server
printf '<busconfig><type>session</type><listen>unix:path=%s</listen><auth>EXTERNAL</auth><policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>\n' "$D/bus" > "$D/bus.conf"
dbus-daemon --config-file="$D/bus.conf" --nofork --print-address=1 > "$D/addr" 2>/dev/null & DP=$!
for i in 1 2 3 4 5 6 7 8 9 10; do [ -s "$D/addr" ] && break; sleep 0.2; done
export DBUS_SESSION_BUS_ADDRESS="unix:path=$D/bus" XDG_RUNTIME_DIR="$D/run" HOME="$D/home" SPARK_SHELL_FENCE=prove SPARK_SHELL_NO_APPLY=1
unset SWAYSOCK WAYLAND_DISPLAY DISPLAY
python3 -I "$S" "$D/run/spark-shell-notifications.state" "$D/run/spark-shell-notifications.look" sh -c "exec cat >/dev/null" > "$D/server.log" 2>&1 & SP=$!
for i in $(seq 1 30); do [ -s "$D/run/spark-shell-notifications.state" ] && break; sleep 0.2; done
gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications --method org.freedesktop.Notifications.Notify '"mail"' 0 '""' '"canary-notice"' '"body"' '[]' '{}' 'int32 -1' > "$D/notify.out" 2>&1
sleep 0.5; before=$(jq -c '[.shown[].summary]' "$D/run/spark-shell-notifications.state")
said=$(sh "$T/spark-shell" desktop notifications dismiss 2>&1); rc=$?
sleep 0.5; after=$(jq -c '[.shown[].summary]' "$D/run/spark-shell-notifications.state")
own=$(gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.NameHasOwner ai.forgewright.SparkShell.Notifications 2>&1)
echo "$L: own name held $own | before $before | dismiss rc=$rc \"$said\" | after $after"
kill $SP $DP 2>/dev/null; wait 2>/dev/null
[ "$before" = '["canary-notice"]' ] && [ "$after" = '[]' ]   # the notice was up, and the shell's dismiss took it away

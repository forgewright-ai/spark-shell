#!/bin/sh
# test/notify_update_proof.sh -- an update with the session running, for the notifications server: this tree's
# notify_renew (on desktop's notify row) against a running server, on a private bus that starts nothing, in three states:
#   old   a server from before EndIfIdle (v0.219.1): left running, the row says the next login; dismiss works
#   idle  a fixed server older than this tree, nothing on the screen: it ends, the new one is up, dismiss works
#   card  the same with a card up: it stays, the row says how many; dismiss works through it
#   sh test/notify_update_proof.sh TREE OLD_SERVER_PY      (OLD_SERVER_PY: git show v0.219.1:lib/notifications.py)
T=$1; OLD=$2; W=${NOTIFY_UPDATE_DIR:-/var/tmp/notify-update-proof}; fails=0
state() {   # state LABEL SERVER_PY NOTICE(yes|no)
    L=$1; S=$2; D=$W/$L; rm -rf "$D"; mkdir -p "$D/run" "$D/home"; chmod 700 "$D/run"
    printf '<busconfig><type>session</type><listen>unix:path=%s</listen><auth>EXTERNAL</auth><policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>\n' "$D/bus" > "$D/bus.conf"
    dbus-daemon --config-file="$D/bus.conf" --nofork --print-address=1 > "$D/addr" 2>/dev/null & DP=$!
    for i in 1 2 3 4 5 6 7 8 9 10; do [ -s "$D/addr" ] && break; sleep 0.2; done
    export DBUS_SESSION_BUS_ADDRESS="unix:path=$D/bus" XDG_RUNTIME_DIR="$D/run" HOME="$D/home" SPARK_SHELL_FENCE=prove SPARK_SHELL_NO_APPLY=1
    unset SWAYSOCK WAYLAND_DISPLAY DISPLAY
    st=$D/run/spark-shell-notifications.state
    python3 -I "$S" "$st" "$D/run/spark-shell-notifications.look" sh -c "exec cat >/dev/null" > "$D/server.log" 2>&1 & SP=$!
    for i in $(seq 1 30); do [ -s "$st" ] && break; sleep 0.2; done
    [ "$3" = no ] || gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications --method org.freedesktop.Notifications.Notify '"mail"' 0 '""' '"canary-notice"' '"body"' '[]' '{}' 'int32 -1' > "$D/notify.out" 2>&1
    sleep 0.5
    # on desktop's row, under a shell whose arguments name the entry, as spark-shell's own steps run; the start as sway runs it
    rows=$(sh -c 'REPO=$1; . "$REPO/src/core.sh"; for m in "$REPO"/src/*.sh; do . "$m"; done 2>/dev/null; MODE=apply
        wm_exec() { (setsid sh $1 </dev/null >/dev/null 2>&1 &); }
        notify_renew' "$T/spark-shell" "$T" 2>&1)
    sleep 1; np=$(jq -r '.pid // ""' "$st"); alive=no; [ -n "$np" ] && kill -0 "$np" 2>/dev/null && alive=yes
    oldgone=yes; kill -0 "$SP" 2>/dev/null && oldgone=no
    said=$(sh "$T/spark-shell" desktop notifications dismiss 2>&1); after=$(jq -c '[.shown[].summary]' "$st")
    echo "$L: rows [$rows] | old server ended=$oldgone | a server running=$alive | dismiss \"$said\" | after $after"
    kill "$SP" "$DP" 2>/dev/null; [ -z "$np" ] || kill "$np" 2>/dev/null; wait "$DP" 2>/dev/null
    case $L in
        old) case $rows in *'keeps running until your next login'*) [ "$oldgone" = no ] && [ "$after" = '[]' ] || fails=$((fails + 1)) ;; *) fails=$((fails + 1)) ;; esac ;;
        idle) case $rows in *'restarted with this update'*) [ "$oldgone" = yes ] && [ "$alive" = yes ] && [ "$said" = 'nothing to dismiss' ] || fails=$((fails + 1)) ;; *) fails=$((fails + 1)) ;; esac ;;
        card) case $rows in *'1 notice is showing'*) [ "$oldgone" = no ] && [ "$after" = '[]' ] || fails=$((fails + 1)) ;; *) fails=$((fails + 1)) ;; esac ;;
    esac
}
rm -rf "$W"; mkdir -p "$W"
# another code with EndIfIdle in it, beside the tree's own: a server finds spark-shell's entry by its own folder
older=$T/lib/notifications-older-proof.py; cp "$T/lib/notifications.py" "$older"; printf '\n# an older build of the same server\n' >> "$older"
state old "$OLD" yes
state idle "$older" no
state card "$older" yes
rm -f "$older"
[ "$fails" = 0 ]

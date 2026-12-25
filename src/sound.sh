# shellcheck extended-analysis=false
# the sound on the desktop: PipeWire, WirePlumber and its PulseAudio
# sets: BAR_ASOUNDRC LIGHT_GROUPS SOUND_ALSA SOUND_CONF SOUND_FILES SOUND_PW SOUND_PW_CONF SOUND_SHARE SOUND_SV
# reads: BAR_PROC BAR_SYS DISTRO MODE NL OS REPO ROOT SPARK_CONFIG_DIR STATE_DIR TAB TMP
BAR_ASOUNDRC=$HOME/.config/alsa/asoundrc   # ALSA reads it after ~/.asoundrc; ours only with the marker line
# server. Under systemd the packages' user units start them; on runit
# they run from boot under spark's supervisor, else beside sway. Void
# leaves the two ALSA files out of /etc/alsa/conf.d, so on desktop links
# them, and without logind adds you to the audio group; each root step
# is recorded and off desktop undoes only those
SOUND_ALSA='50-pipewire.conf 99-pipewire-default.conf'
SOUND_SHARE=usr/share/alsa/alsa.conf.d
SOUND_CONF=etc/alsa/conf.d
SOUND_SV=$SPARK_CONFIG_DIR/sv/spark-shell-sound   # the service, in the directory spark's runsvdir-USER runs from boot
SOUND_FILES='run finish log/run'                  # its files, from template/.config/spark/sv/spark-shell-sound
SOUND_PW='wireplumber=usr/share/examples/wireplumber/10-wireplumber.conf pipewire-pulse=usr/share/examples/pipewire/20-pipewire-pulse.conf'   # PROGRAM=the package's own example that has PipeWire start it
SOUND_PW_CONF=${XDG_CONFIG_HOME:-$HOME/.config}/pipewire/pipewire.conf.d   # the per-user place for their links
sound_links_missing() { for f in $SOUND_ALSA; do [ -f "$ROOT/$SOUND_SHARE/$f" ] && [ ! -e "$ROOT/$SOUND_CONF/$f" ] && [ ! -L "$ROOT/$SOUND_CONF/$f" ] && printf ' %s' "$f"; done; return 0; }   # -> the files PipeWire's package left out of /etc/alsa/conf.d
sound_group_needed() { [ "$(init_shape)" != systemd ] && grep -q '^audio:' "$ROOT/etc/group" 2>/dev/null; }   # no logind: the audio group opens the sound devices
sound_apply() {
    [ "$OS" != Darwin ] || return 0
    _miss=$(sound_links_missing)
    if [ "$MODE" = dry ] && [ "$(init_shape)" != systemd ] && ! command -v pipewire >/dev/null 2>&1; then   # no logind: PipeWire comes with this run's packages, its ALSA files with it (#514)
        need sound "$(tl 'ALSA programs play through PipeWire, once pipewire is installed (the packages, sudo)')" || :
    elif [ -n "$_miss" ] && need sound "ALSA programs play through PipeWire: link$_miss into /$SOUND_CONF (sudo)" && seat_root on "the sound"; then
        _ok=1; mkdir_private "$STATE_DIR"
        root_do mkdir -p "$ROOT/$SOUND_CONF" || _ok=0
        for f in $_miss; do   # the record names each link made, and only those
            if root_do ln -s "/$SOUND_SHARE/$f" "$ROOT/$SOUND_CONF/$f"; then root_wrote "$ROOT/$SOUND_CONF/$f"; echo "$f" >> "$STATE_DIR/sound.alsa"; else _ok=0; fi
        done
        if [ "$_ok" = 1 ]; then
            ok sound "ALSA programs play through PipeWire (/$SOUND_CONF)"
        else row todo sound "the links in /$SOUND_CONF failed -- spark-shell on desktop again"; acting=0; fi
    fi
    _me=$(id -un)
    if sound_group_needed && ! in_group audio "$_me" && need sound "add $_me to the audio group: the sound devices open to you (sudo)" && seat_root on "the sound"; then
        if root_do usermod -aG audio "$_me"; then
            root_joined audio "$_me"; mkdir_private "$STATE_DIR"; : > "$STATE_DIR/sound.group"
            ok sound "$_me is in the audio group now: it takes effect at your next login"
        else row todo sound "usermod could not add $_me to audio -- spark-shell on desktop again"; acting=0; fi
    fi
    if [ -f "$BAR_ASOUNDRC" ] && grep -q 'rendered by spark-shell' "$BAR_ASOUNDRC" && command -v pipewire >/dev/null 2>&1; then
        changes=$((changes + 1))
        if [ "$MODE" = dry ]; then row would sound "remove $BAR_ASOUNDRC: PipeWire picks the output now"
        else rm -f "$BAR_ASOUNDRC"; row ok sound "$BAR_ASOUNDRC removed: PipeWire picks the output now"; fi
    fi
    sound_svc_apply
}
sound_off() {   # by the records alone, as seat_off: the service and PipeWire's own links first (yours, no root), then the root steps
    sound_svc_off
    sound_pw_off
    [ -e "$STATE_DIR/sound.alsa" ] || [ -e "$STATE_DIR/sound.group" ] || return 0
    need sound "PipeWire's ALSA links and your audio membership removed, as spark-shell made them (sudo)" || return 0
    seat_root off "the sound" || return 0
    if [ -e "$STATE_DIR/sound.alsa" ]; then
        _ok=1
        for f in $(cat "$STATE_DIR/sound.alsa"); do
            case " $SOUND_ALSA " in *" $f "*) ;; *) continue ;; esac   # a name of ours, never a path read back
            [ "$(readlink "$ROOT/$SOUND_CONF/$f" 2>/dev/null)" = "/$SOUND_SHARE/$f" ] || continue
            root_do rm -f "$ROOT/$SOUND_CONF/$f" || _ok=0
        done
        if [ "$_ok" = 1 ]; then rm -f "$STATE_DIR/sound.alsa"; row ok sound "ALSA programs no longer play through PipeWire (the links spark-shell made are gone)"
        else row todo sound "the links in /$SOUND_CONF stay -- spark-shell off desktop again"; fi
    fi
    if [ -e "$STATE_DIR/sound.group" ]; then
        _me=$(id -un)
        if ! in_group audio "$_me" || root_do gpasswd -d "$_me" audio >/dev/null 2>&1; then
            rm -f "$STATE_DIR/sound.group"
            row ok sound "$_me is out of the audio group spark-shell added: it takes effect at your next login"
        else row todo sound "gpasswd could not take $_me out of audio -- spark-shell off desktop again"; fi
    fi
}
# the sound from boot (runit): spark-shell-sound, a service in the
# directory spark's runsvdir-USER runs. Its run takes the desktop's
# private runtime dir and runs PipeWire in its own process group; finish
# stops what it started. It is written whole under a dot name runsvdir
# skips, then renamed into place; off takes it down through its runsv
sound_rd() { _r=${TMPDIR:-/tmp}; printf '%s/%s-runtime-dir' "${_r%/}" "$(id -u)"; }   # -> the private runtime dir runtime_dir makes, the service's too
sound_svc_ours() { [ -d "$SOUND_SV" ] && [ ! -L "$SOUND_SV" ] && grep -qs 'rendered by spark-shell' "$SOUND_SV/run"; }   # the service is spark-shell's: the marker in its run
sound_svc_why() {   # -> why PipeWire does not run from boot on this runit machine, or nothing
    if [ ! -d "$SPARK_CONFIG_DIR/sv" ]; then echo "$(tl "spark's supervisor is not here (%s/sv)" "$SPARK_CONFIG_DIR")"
    elif [ -n "${XDG_RUNTIME_DIR:-}" ] && [ "$XDG_RUNTIME_DIR" != "$(sound_rd)" ]; then echo "$(tl 'a login manager set the runtime dir (%s)' "$XDG_RUNTIME_DIR")"; fi
}
sound_svc_render() {   # -> the service's files in $TMP/sound, from its templates
    _se="s|@SND_DIR@|$(esc "$ROOT/dev/snd")|g${NL}s|@SOUND_LOG@|$(esc "$STATE_DIR/log/sound")|g"
    mkdir -p "$TMP/sound/log"
    for f in $SOUND_FILES; do
        render_sed "$_se" "$REPO/template/.config/spark/sv/spark-shell-sound/$f" > "$TMP/sound/$f"
        ! grep -q '@[A-Z_0-9]*@' "$TMP/sound/$f" || { printf 'spark-shell: the sound service %s: unrendered placeholder\n' "$f" >&2; exit 1; }
    done
}
sound_svc_differ() { for f in $SOUND_FILES; do cmp -s "$TMP/sound/$f" "$SOUND_SV/$f" || printf ' %s' "$f"; done; }   # -> the service's files that differ from the render, by name
sound_svc_put() {   # sound_svc_put DIR -- the rendered files into DIR, 0755, each through a rename: a run that runs keeps its own file
    mkdir -p "$1/log" || return 1
    for f in $SOUND_FILES; do cp "$TMP/sound/$f" "$1/$f.new" && chmod 0755 "$1/$f.new" && mv -f "$1/$f.new" "$1/$f" || return 1; done
}
sound_svc_status() { sound_svc_ours && sv status "$SOUND_SV" 2>/dev/null; }   # -> runsv's own line for the service (run: DIR: (pid N) Ts;...), nothing when nothing supervises it
sound_svc_up() { case $(sound_svc_status || :) in run:*|finish:*) return 0 ;; esac; return 1; }   # its runsv keeps it up: running, or between two starts
sound_from() {   # -> boot | login | the desktop: where the PipeWire that answers runs from
    if [ "$(init_shape)" = systemd ]; then echo login; return 0; fi
    _p=$(sound_svc_status | sed -n 's/^run: [^(]*(pid \([0-9][0-9]*\)).*/\1/p')   # the service's pid is PipeWire's once it runs it, the run script's while it waits
    if [ -n "$_p" ] && [ "$(cat "$ROOT/proc/$_p/comm" 2>/dev/null)" = pipewire ]; then echo boot; else echo 'the desktop'; fi
}
sound_pw_links() {   # PipeWire starts WirePlumber and its PulseAudio server itself: its per-user links, recorded; false when it cannot
    _want=''; _who=''
    for _w in $SOUND_PW; do
        _p=${_w%%=*}; _e=${_w#*=}
        [ "$_p" != pipewire-pulse ] || command -v pipewire-pulse >/dev/null 2>&1 || continue
        ! sound_by_pipewire "$_p" || continue
        [ -f "$ROOT/$_e" ] || { skip sound "PipeWire cannot start $_p itself here (no /$_e): PipeWire starts with the desktop"; return 1; }
        _want="$_want ${_e##*/}"
        if [ "$_p" = wireplumber ]; then _who="${_who:+$_who and }WirePlumber"; else _who="${_who:+$_who and }its PulseAudio server"; fi
    done
    [ -n "$_want" ] || return 0
    need sound "PipeWire starts $_who itself: link$_want into $SOUND_PW_CONF" || return 0
    mkdir -p "$SOUND_PW_CONF" "$STATE_DIR" 2>/dev/null || :
    for _w in $SOUND_PW; do
        _e=${_w#*=}
        case "$_want " in *" ${_e##*/} "*) ;; *) continue ;; esac
        if ln -s "$ROOT/$_e" "$SOUND_PW_CONF/${_e##*/}"; then grep -qsx "${_e##*/}" "$STATE_DIR/sound.pipewire" || echo "${_e##*/}" >> "$STATE_DIR/sound.pipewire"
        else row todo sound "the link $SOUND_PW_CONF/${_e##*/} failed -- spark-shell on desktop again"; acting=0; return 1; fi
    done
    ok sound "PipeWire starts $_who itself ($SOUND_PW_CONF)"
}
sound_svc_apply() {   # the boot row of on desktop (runit): the service, after PipeWire's own links
    [ "$(init_shape)" = runit ] && command -v pipewire >/dev/null 2>&1 || return 0
    _why=$(sound_svc_why)
    if [ -n "$_why" ]; then skip sound "$_why: PipeWire starts with the desktop"; return 0; fi
    if { [ -e "$SOUND_SV" ] || [ -L "$SOUND_SV" ]; } && ! sound_svc_ours; then
        row todo sound "$SOUND_SV is not spark-shell's: left as it is, and PipeWire starts with the desktop"; acting=0; return 0
    fi
    sound_pw_links || return 0
    sound_svc_render
    if sound_svc_ours; then
        _f=$(sound_svc_differ)
        if [ -z "$_f" ]; then ok sound "PipeWire runs from boot ($SOUND_SV)"; return 0; fi
        need sound "PipeWire from boot: write$_f in $SOUND_SV" || return 0
        if sound_svc_put "$SOUND_SV"; then ok sound "PipeWire from boot: $SOUND_SV updated, in effect from its next start"
        else row todo sound "$SOUND_SV could not be written -- spark-shell on desktop again"; acting=0; fi
        return 0
    fi
    need sound "PipeWire from boot: $SOUND_SV, a service under spark's supervisor" || return 0
    _new=$SPARK_CONFIG_DIR/sv/.spark-shell-sound.new   # a dot name: runsvdir skips it until it is whole
    rm -rf "$_new"
    if sound_svc_put "$_new" && mv "$_new" "$SOUND_SV"; then
        if XDG_RUNTIME_DIR=$(sound_rd) wpctl status >/dev/null 2>&1; then ok sound "PipeWire runs from boot ($SOUND_SV); the one running now stays until it ends"
        else ok sound "PipeWire runs from boot ($SOUND_SV)"; fi
    else rm -rf "$_new"; row todo sound "$SOUND_SV could not be written -- spark-shell on desktop again"; acting=0; fi
}
sound_svc_off() {   # off: the service down through its runsv, then its directory gone
    sound_svc_ours || return 0
    if [ "$MODE" = dry ]; then row would sound "PipeWire no longer runs from boot: $SOUND_SV stopped and removed"; return 0; fi
    touch "$SOUND_SV/down" 2>/dev/null || :   # a runsv started for it again never starts PipeWire
    sv -w 10 force-stop "$SOUND_SV" >/dev/null 2>&1 || :
    _gone=$SPARK_CONFIG_DIR/sv/.spark-shell-sound.off   # a dot name: runsvdir lets go of it, and never starts a runsv for it again
    rm -rf "$_gone"
    if mv "$SOUND_SV" "$_gone"; then
        sv exit "$_gone" >/dev/null 2>&1 || :
        _i=0; while [ "$_i" -lt 10 ] && sv status "$_gone" >/dev/null 2>&1; do sleep 1; _i=$((_i + 1)); done   # its runsv gone first, then its files
        rm -rf "$_gone"
        row ok sound "PipeWire no longer runs from boot ($SOUND_SV is gone)"
    else row todo sound "$SOUND_SV stays -- spark-shell off desktop again"; fi
}
sound_pw_off() {   # off: PipeWire's own links, by the record alone
    [ -s "$STATE_DIR/sound.pipewire" ] || return 0
    if [ "$MODE" = dry ]; then row would sound "PipeWire's links in $SOUND_PW_CONF removed, as spark-shell made them"; return 0; fi
    for _n in $(cat "$STATE_DIR/sound.pipewire"); do
        for _w in $SOUND_PW; do
            _e=${_w#*=}; [ "${_e##*/}" = "$_n" ] || continue   # a name of ours, never a path read back
            [ "$(readlink "$SOUND_PW_CONF/$_n" 2>/dev/null)" != "$ROOT/$_e" ] || rm -f "$SOUND_PW_CONF/$_n"
        done
    done
    rm -f "$STATE_DIR/sound.pipewire"
    rmdir "$SOUND_PW_CONF" "${SOUND_PW_CONF%/*}" 2>/dev/null || :   # only when nothing else is in them
    row ok sound "PipeWire no longer starts WirePlumber or its PulseAudio server itself (the links spark-shell made are gone)"
}
# the brightness: brightnessctl needs the video group, ddcutil the i2c
# group and the i2c-dev module; on desktop adds you to each group that
# exists, recorded, and off desktop takes back only those
LIGHT_GROUPS='video i2c'
light_apply() {
    [ "$OS" != Darwin ] || return 0
    _me=$(id -un)
    for _g in $LIGHT_GROUPS; do
        grep -q "^$_g:" "$ROOT/etc/group" 2>/dev/null && ! in_group "$_g" "$_me" || continue
        need light "add $_me to the $_g group: the screen's brightness opens to you (sudo)" && seat_root on "the brightness" || continue
        if root_do usermod -aG "$_g" "$_me"; then
            root_joined "$_g" "$_me"; mkdir_private "$STATE_DIR"; echo "$_g" >> "$STATE_DIR/light.groups"
            ok light "$_me is in the $_g group now: it takes effect at your next login"
        else row todo light "usermod could not add $_me to $_g -- spark-shell on desktop again"; acting=0; fi
    done
    if command -v ddcutil >/dev/null 2>&1 && ! ls "$ROOT"/dev/i2c-* >/dev/null 2>&1 && [ -z "$ROOT" ]; then   # the module now; the package loads it at every boot
        need light "load i2c-dev now, for a screen's brightness over DDC/CI (sudo)" && seat_root on "the brightness" && { root_do modprobe i2c-dev 2>/dev/null && ok light "i2c-dev loaded"; } || :
    fi
}
light_off() {   # by the record alone
    [ -s "$STATE_DIR/light.groups" ] || return 0
    need light "your video and i2c memberships removed, as spark-shell added them (sudo)" || return 0
    seat_root off "the brightness" || return 0
    _me=$(id -un); _ok=1
    for _g in $(cat "$STATE_DIR/light.groups"); do
        case " $LIGHT_GROUPS " in *" $_g "*) ;; *) continue ;; esac
        if ! in_group "$_g" "$_me" || root_do gpasswd -d "$_me" "$_g" >/dev/null 2>&1; then row ok light "$_me is out of the $_g group spark-shell added: it takes effect at your next login"
        else _ok=0; row todo light "gpasswd could not take $_me out of $_g -- spark-shell off desktop again"; fi
    done
    [ "$_ok" = 0 ] || rm -f "$STATE_DIR/light.groups"   # the record stays while a group is left: off again finds it, as the row says (sound_off and seat_off keep theirs so)
}
sound_start() {   # PipeWire, WirePlumber and the PulseAudio server for the desktop about to start, where nothing else runs them; their pids in SOUND_PIDS
    SOUND_PIDS=''
    [ "$(init_shape)" != systemd ] || return 0   # the packages' user units
    command -v pipewire >/dev/null 2>&1 && command -v wireplumber >/dev/null 2>&1 || return 0
    ! wpctl status >/dev/null 2>&1 || return 0   # one answers already: yours
    apart --here pipewire >"$1" 2>&1 </dev/null & SOUND_PIDS=$!
    for _i in 1 2 3 4 5; do [ ! -S "$XDG_RUNTIME_DIR/pipewire-0" ] || break; sleep 1; done
    sound_by_pipewire wireplumber || { apart --here wireplumber >>"$1" 2>&1 </dev/null & SOUND_PIDS="$SOUND_PIDS $!"; }
    if command -v pipewire-pulse >/dev/null 2>&1 && ! sound_by_pipewire pipewire-pulse; then apart --here pipewire-pulse >>"$1" 2>&1 </dev/null & SOUND_PIDS="$SOUND_PIDS $!"; fi
}
sound_by_pipewire() {   # sound_by_pipewire NAME -- PipeWire starts NAME itself: a pipewire.conf.d file runs it
    for _d in "$ROOT/etc/pipewire/pipewire.conf.d" "${XDG_CONFIG_HOME:-$HOME/.config}/pipewire/pipewire.conf.d"; do
        grep -qs "$1" "$_d"/*.conf && return 0
    done
    return 1
}
# shellcheck disable=SC2086   # the pids, split on purpose
sound_stop() { [ -z "${SOUND_PIDS:-}" ] || { kill $SOUND_PIDS 2>/dev/null; wait $SOUND_PIDS 2>/dev/null; } || :; }   # wait: gone before the next desktop asks wpctl

# Runtime audio operations are shared by keys, CLI and MCP. Native adapter
# details stay in this domain; the bar only renders state and dispatches input.
# --- sound
snd_tool() {   # -> wpctl | pactl | alsa | nothing
    if command -v wpctl >/dev/null 2>&1 && read_once wpctl.status wpctl status >/dev/null 2>&1; then echo wpctl   # the rows ask the same once a read
    elif command -v pactl >/dev/null 2>&1 && pactl info >/dev/null 2>&1; then echo pactl
    elif command -v amixer >/dev/null 2>&1 && grep -q '^ *[0-9]' "$BAR_PROC/asound/cards" 2>/dev/null; then echo alsa
    fi
}
# wpctl status rows: "N. Description [vol:...]", the default starred. A node a card's port makes is named as that port
# is (wp_routes), and PipeWire's stand-in where no device is (Dummy Output, in the session's language) is none
wp_rows() { read_once "wp.rows$1" wp_rows_now "$1"; }   # wp_rows Sinks|Sources -> STAR<tab>ID<tab>NAME, a device's own words with no escape in them
wp_rows_now() {
    _wrf=$TMP/wp.named.$1; _wrd=Output; [ "$1" = Sinks ] || _wrd=Input
    read_once wp.graph wp_graph | awk -F '\t' -v d="$_wrd" '$1 == d && $8 != "" && $9 == 1 { print $8 "\t" $10 } $1 == "None" { print $2 "\t" }' > "$_wrf"
    read_once wpctl.status wpctl status 2>/dev/null | awk -v sec="$1:" -v named="$_wrf" '
        BEGIN { while ((getline l < named) > 0) { t = index(l, "\t"); name[substr(l, 1, t - 1)] = substr(l, t + 1) } }
        index($0, sec) {on = 1; next} on && !/[0-9]+\. / {exit}
        on { star = index($0, "*") ? 1 : 0; id = $0; sub(/^[^0-9]*/, "", id); sub(/\..*$/, "", id); d = $0; sub(/^.*[0-9]+\. /, "", d); sub(/[ \t]+\[vol:.*$/, "", d); sub(/[ \t]+$/, "", d)
             if (id in name) { if (name[id] == "") next; d = name[id] }
             print star "\t" id "\t" d }' | tr -d '\000-\010\013-\037\177'
}
wp_default() { wp_rows "$1" | awk -F '\t' '$1 == 1 {print $3; exit}'; }
wp_level() { read_once "wpctl.volume$1" wpctl get-volume "$1" 2>/dev/null | LC_ALL=C awk '{printf "%d", $2 * 100 + 0.5}'; }   # wp_level @DEFAULT_AUDIO_SINK@|SOURCE@
wp_muted() { _wm=$(read_once "wpctl.volume$1" wpctl get-volume "$1" 2>/dev/null) || return 1; case $_wm in 'Volume: '*) case $_wm in *MUTED*) echo 1 ;; *) echo 0 ;; esac ;; *) return 1 ;; esac; }
wp_live() { read_once wp.graph wp_graph | awk '$0 == "Live" { f = 1 } END { print f ? 1 : 0 }'; }   # 1 while a program records, else 0
# wp_routes Output|Input -> DEV<tab>SERIAL<tab>ROUTE<tab>PROFILE<tab>NOW<tab>CARD<tab>NODE<tab>SET<tab>NAME, a line a port
# of a sound card plays or listens through: speakers, headphones, a screen's over HDMI or DisplayPort, a headset's mic.
# A card plays through the ports of one profile at a time, so a port another profile has is no node until that profile
# is picked, as GNOME's sound settings pick it. PROFILE: the profile in use where it has the port, else the best one the
# card offers that does; NOW the one in use; CARD the port's device in PROFILE; NODE its node while PROFILE is in use;
# SET 1 when the port is the one its device plays through; NAME the screen's or the card's name, then the port's. A
# port the card says is unplugged is left out, and so is Bluetooth: WirePlumber moves a headset to its call profile
# while a program records from it, and back after
wp_routes() { read_once wp.graph wp_graph | awk -F '\t' -v d="$1" '$1 == d { sub(/^[^\t]*\t/, ""); print }'; }
# wp_graph -> what the sound section reads of PipeWire's objects, in one pass: the dump is too long to keep for another.
# Output or Input<tab>, then a wp_routes line, a port either way; None<tab>ID for the stand-in; Live while a program records
wp_graph() {
    command -v pw-dump >/dev/null 2>&1 && command -v jq >/dev/null 2>&1 || return 0
    pw-dump 2>/dev/null | jq -r '
        def kv: (.info // [])[1:] | [range(0; length; 2) as $i | {key: (.[$i] | tostring), value: (.[$i + 1] | tostring)}] | from_entries;
        def text: tostring | explode | map(select(. > 31 and . != 127)) | implode;
        [.[] | select(.type == "PipeWire:Interface:Node")] as $nodes
        | (if any(.[]; .info.props["media.class"]? == "Stream/Input/Audio" and .info.state? == "running") then "Live" else empty end),
          ($nodes[] | select(.info.props["node.name"]? == "auto_null") | ["None", .id] | @tsv),
          (.[] | select(.type == "PipeWire:Interface:Device" and .info.props["media.class"]? == "Audio/Device" and .info.props["device.api"]? != "bluez5") | . as $d
           | ($d.info.params.Profile[0].index // -1) as $now | ($d.info.params.EnumProfile // []) as $offered | ($d.info.params.Route // []) as $set
           | $d.info.params.EnumRoute[]? | select(.available != "no") | . as $r
           | (if ($r.profiles | index($now)) != null then $now
              else [$offered[] | select(.index as $i | ($r.profiles | index($i)) != null and .available != "no" and .name != "off" and .name != "pro-audio")] | max_by(.priority) | .index end) as $p
           | select($p != null)
           | $r.devices[$r.profiles | index($p)] as $cd | select($cd != null)
           | (if $p == $now then [$nodes[] | select(.info.props["device.id"] == $d.id and (.info.props["card.profile.device"] | tostring) == ($cd | tostring))][0].id else null end) as $node
           | (if any($set[]; .index == $r.index and .device == $cd) then 1 else 0 end) as $on
           | (($r | kv)["device.product.name"] // $d.info.props["device.description"] // $d.info.props["device.nick"] // $d.info.props["device.name"] // "") as $who
           | [$r.direction, $d.id, ($d.info.props["object.serial"] // ""), $r.index, $p, $now, $cd, ($node // ""), $on,
              (($who | text) + " (" + ($r.description // $r.name // "" | text) + ")")] | @tsv)' 2>/dev/null || :
}
wp_route() { if [ "$1" = output ]; then wp_routes Output; else wp_routes Input; fi | awk -F '\t' -v r="$2" '$1 ":" $3 == r { print; exit }'; }   # wp_route output|microphone DEV:ROUTE -> its wp_routes line, fresh
wp_route_moves() { wp_route "$1" "$2" | awk -F '\t' '$4 != $5 { print $1 "\t" $2 "\t" $5 }'; }   # wp_route_moves output|microphone DEV:ROUTE -> DEV<tab>SERIAL<tab>PROFILE, the card's profile now, where picking the port moves it
wp_card() { read_once wp.graph wp_graph | awk -F '\t' -v d="$1" '($1 == "Output" || $1 == "Input") && $2 == d { print $3 "\t" $6; exit }'; }   # wp_card DEV -> SERIAL<tab>PROFILE, the card's profile now
# wp_card_back DEV<tab>SERIAL<tab>PROFILE LEFT -- the card on PROFILE again, if it is still that card and still on LEFT,
# the profile the pick left it on: one picked since is the person's, and kept
wp_card_back() {
    _wcv=$(printf '%s' "$1" | cut -f1); _wcp=$(printf '%s' "$1" | cut -f3)
    case $_wcv in ''|*[!0-9]*) _wcp='' ;; esac
    case $_wcp in ''|*[!0-9]*) echo "$(tl 'not a spark-shell record, nothing changed')"; return 1 ;; esac
    _wcb=$(wp_card "$_wcv")
    [ "${_wcb%%"$TAB"*}" = "$(printf '%s' "$1" | cut -f2)" ] && [ "${_wcb#*"$TAB"}" != "$_wcp" ] || return 0   # gone, another card under its number, or on it
    [ -n "$2" ] && [ "${_wcb#*"$TAB"}" = "$2" ] || { echo "$(tl "the card's profile changed, that change kept")"; return 1; }
    printf unconfirmed > "$TMP/action.status" || return 1
    pw-cli set-param "$_wcv" Profile "{ index: $_wcp, save: true }" >/dev/null 2>&1 || { echo "$(tl 'the card kept its profile, nothing changed')"; return 1; }
}
# wp_route_use output|microphone DEV:ROUTE -- the card's profile that has the port, then the port, then its node the default; each
# set as GNOME sets it, kept by WirePlumber for the next start (save). A profile's nodes come a moment after it is set.
# Where it does not come, the card goes back to the profile it had, and its old node back to the default
wp_route_use() {
    _wru=$(wp_route "$1" "$2"); [ -n "$_wru" ] || { if [ "$1" = output ]; then echo "$(tl 'that output device is gone -- select one in the list')"; else echo "$(tl 'that microphone is gone -- select one in the list')"; fi; return 1; }
    _wrv=${2%%:*}; _wri=${2#*:}; _wrp=$(printf '%s' "$_wru" | cut -f4); _wrb=$(printf '%s' "$_wru" | cut -f5); _wrc=$(printf '%s' "$_wru" | cut -f6); _wrw=$(printf '%s' "$_wru" | cut -f9)
    if [ "$_wrp" = "$_wrb" ]; then _wrb=''
    else pw-cli set-param "$_wrv" Profile "{ index: $_wrp, save: true }" >/dev/null 2>&1 || { echo "$(tl 'its card did not take the profile %s needs; nothing changed' "$_wrw")"; return 1; }; fi
    _wrt=0; _wrs=''
    while :; do
        _wrn=$(printf '%s' "$_wru" | cut -f7)
        if [ -n "$_wrn" ]; then
            [ "$(printf '%s' "$_wru" | cut -f8)" != 1 ] || break
            # its node there, on another port of its device: the port set, and again a second on, should WirePlumber
            # have put back the port it kept for that profile
            if [ -z "$_wrs" ] || [ "$_wrs" -ge 10 ]; then
                pw-cli set-param "$_wrv" Route "{ index: $_wri, device: $_wrc, save: true }" >/dev/null 2>&1 || { wp_route_undo "its card did not take the port $_wrw is"; return 1; }
                _wrs=0
            fi
            _wrs=$((_wrs + 1))
        fi
        [ "$_wrt" -lt 50 ] || { wp_route_undo "$_wrw did not come up"; return 1; }
        sleep 0.1; _wrt=$((_wrt + 1)); read_once_end
        _wru=$(wp_route "$1" "$2"); [ -n "$_wru" ] || { wp_route_undo "$_wrw is gone; pick one in the list"; return 1; }
    done
    wpctl set-default "$_wrn" >/dev/null 2>&1
}
wp_route_undo() {   # wp_route_undo WHY -- wp_route_use's card on its old profile again, then WHY said
    if [ -z "$_wrb" ]; then echo "$(tl '%s; nothing changed' "$1")"
    elif pw-cli set-param "$_wrv" Profile "{ index: $_wrb, save: true }" >/dev/null 2>&1; then echo "$(tl '%s; its card is back as it was' "$1")"
    else echo "$(tl '%s; its card did not take its old profile back' "$1")"; fi
}
# pactl
pa_desc() { LC_ALL=C pactl list "$1" 2>/dev/null | awk -v n="$2" '/^\tName: / {cur = $2} /^\tDescription: / && cur == n {sub(/^\tDescription: /, ""); print; exit}' | tr -d '\000-\010\013-\037\177'; }   # pa_desc sinks|sources NAME
pa_level() { pactl "get-$1-volume" "$2" 2>/dev/null | grep -o '[0-9]*%' | head -1 | tr -d %; }   # pa_level sink|source @DEFAULT_SINK@|@DEFAULT_SOURCE@
pa_muted() { _pm=$(LC_ALL=C pactl "get-$1-mute" "$2" 2>/dev/null) || return 1; case $_pm in 'Mute: yes') echo 1 ;; 'Mute: no') echo 0 ;; *) return 1 ;; esac; }
pa_live() { [ -n "$(pactl list short source-outputs 2>/dev/null)" ] && echo 1 || echo 0; }
# plain ALSA
al_cards() { awk '/^ *[0-9]+ \[/ { n = $1; id = $0; sub(/^[^[]*\[/, "", id); sub(/ *\].*$/, "", id); long = $0; sub(/^[^:]*: [^ ]* - /, "", long); print n "\t" id "\t" long }' "$BAR_PROC/asound/cards" 2>/dev/null; }   # -> N<tab>ID<tab>LONG NAME; USB-Audio's hyphen is not the dash
al_name() { al_cards | awk -F '\t' -v n="$1" '$1 == n { if ($2 ~ /^(Device|USB|Generic|PCH|Intel|SB|NVidia|Audio)$/) print $3; else print $2; exit }'; }   # al_name N -> a name
al_with() { for c in $(al_cards | cut -f1); do ls -d "$BAR_PROC/asound/card$c/pcm"*"$1" >/dev/null 2>&1 && echo "$c"; done 2>/dev/null; return 0; }   # al_with p|c -> the cards that play | capture
al_first() { al_with "$1" | sed -n 1p; }   # al_first p|c; sed, not head: no broken pipe
al_running() { for c in $(al_with "$1"); do grep -qs 'state: RUNNING' "$BAR_PROC/asound/card$c/pcm"*"$1"/sub*/status && { echo "$c"; return 0; }; done; return 0; }   # al_running p|c -> the card in use
al_default() {   # -> the card ALSA's default resolves to
    # the default may be a sound server's plugin, which waits for good where no server answers: a limit, then the file and the first card
    d=$(bar_timeout amixer -D default info 2>/dev/null | sed -n "s/^Card default '\([^']*\)'.*/\1/p" | head -1)
    [ -z "$d" ] || { al_cards | awk -F '\t' -v id="$d" '$2 == id {print $1; exit}'; return; }
    [ ! -f "$BAR_ASOUNDRC" ] || { d=$(sed -n 's/^defaults\.pcm\.!*card //p' "$BAR_ASOUNDRC" | head -1); [ -z "$d" ] || { al_cards | awk -F '\t' -v id="$d" '$2 == id || $1 == id {print $1; exit}'; return; }; }
    al_first p
}
al_out() { c=$(al_running p); [ -n "$c" ] || c=$(al_default); [ -n "$c" ] && al_with p | grep -qx "$c" || c=$(al_first p); printf '%s' "$c"; }
al_mic() { c=$(al_running c); [ -n "$c" ] || { c=$(al_default); al_with c | grep -qx "${c:-x}" || c=$(al_first c); }; printf '%s' "$c"; }
al_control() {   # al_control N p|c -> the mixer control
    want='Master PCM Speaker Headphone'; [ "$2" = p ] || want='Capture Mic'
    have=$(amixer -c "$1" scontrols 2>/dev/null | sed -n "s/^Simple mixer control '\([^']*\)',0$/\1/p")
    for w in $want; do printf '%s\n' "$have" | grep -qx "$w" && { echo "$w"; return; }; done
    return 1
}
al_level() { amixer -c "$1" sget "$2" 2>/dev/null | grep -o '\[[0-9]*%\]' | head -1 | tr -d '[]%'; }   # al_level N CONTROL -> 0..100 or nothing
al_muted() { amixer -c "$1" sget "$2" 2>/dev/null | grep -o '\[\(on\|off\)\]' | head -1 | grep -q off && echo 1 || echo 0; }
al_write() (   # al_write N [PLAYDEV] [CAPDEV] -- atomic persistence under the sound lock
    id=$(al_cards | awk -F '\t' -v n="$1" '$1 == n {print $2; exit}')
    if [ -f "$BAR_ASOUNDRC" ] && ! grep -q 'rendered by spark-shell' "$BAR_ASOUNDRC"; then echo "$(tl 'asoundrc is yours')"; return 1; fi
    if _tf=$(al_theirs); then echo "$(tl '%s: spark-shell leaves it to that file' "$(al_theirs_said "$_tf")")"; return 1; fi
    [ ! -L "$BAR_ASOUNDRC" ] || { echo "$(tl 'asoundrc is yours')"; exit 1; }
    mkdir -p "$(dirname "$BAR_ASOUNDRC")" || exit 1
    _al_before=absent
    if [ -e "$BAR_ASOUNDRC" ]; then
        cp "$BAR_ASOUNDRC" "$TMP/alsa.before" || exit 1
        _al_before=$(cksum < "$TMP/alsa.before") || exit 1
    fi
    # without the ! ALSA drops its whole configuration
    {   printf '# rendered by spark-shell (bar): the sound card for programs started from now -- spark-shell off removes it\ndefaults.pcm.!card %s\ndefaults.ctl.!card %s\n' "$id" "$id"
        if [ -n "${2:-}${3:-}" ]; then   # sysdefault: it follows defaults.pcm.card
            [ -z "${2:-}" ] || printf '# bluetooth out: %s\n' "$(al_bt_name p "$2")"
            [ -z "${3:-}" ] || printf '# bluetooth mic: %s\n' "$(al_bt_name c "$3")"
            printf 'pcm.!default {\n    type asym\n'
            if [ -n "${2:-}" ]; then printf '    playback.pcm { type plug slave.pcm "bluealsa:DEV=%s,PROFILE=a2dp" }\n' "$2"; else printf '    playback.pcm "sysdefault"\n'; fi
            if [ -n "${3:-}" ]; then printf '    capture.pcm { type plug slave.pcm "bluealsa:DEV=%s,PROFILE=sco" }\n' "$3"; else printf '    capture.pcm "sysdefault"\n'; fi
            printf '}\n'
        fi
    } > "$TMP/alsa.next" || exit 1
    file_stage "$BAR_ASOUNDRC" cat "$TMP/alsa.next" || exit 1
    _al_now=absent
    [ ! -e "$BAR_ASOUNDRC" ] || _al_now=$(cksum < "$BAR_ASOUNDRC") || exit 1
    if [ -L "$BAR_ASOUNDRC" ] || [ "$_al_now" != "$_al_before" ]; then
        file_unstage "$BAR_ASOUNDRC"; echo "$(tl 'the audio configuration changed; those changes are preserved')"; exit 1
    fi
    file_commit "$BAR_ASOUNDRC" || exit 1
    _al_after=$(cksum < "$TMP/alsa.next") || exit 1
    [ "$(cksum < "$BAR_ASOUNDRC")" = "$_al_after" ] || exit 1
    if amixer -c "$1" scontrols >/dev/null 2>&1; then exit 0; fi
    # A rejected new file must never delete an existing configuration. Undo
    # only our bytes; a concurrent external write is left for inspection.
    if [ ! -L "$BAR_ASOUNDRC" ] && [ "$(cksum < "$BAR_ASOUNDRC")" = "$_al_after" ]; then
        if [ "$_al_before" = absent ]; then
            rm -f "$BAR_ASOUNDRC" && [ ! -e "$BAR_ASOUNDRC" ] || exit 1
        else
            write_whole "$BAR_ASOUNDRC" cat "$TMP/alsa.before" && [ "$(cksum < "$BAR_ASOUNDRC")" = "$_al_before" ] || exit 1
        fi
        echo "$(tl 'ALSA refused the file')"
    else echo "$(tl 'ALSA refused the file; recovery could not be confirmed')"; fi
    exit 1
)
al_theirs() {   # -> the user's file that sets pcm.!default
    [ -f "$HOME/.asoundrc" ] || return 1
    { echo "$HOME/.asoundrc"; sed -n 's/^ *<\([~/][^>]*\)>.*$/\1/p' "$HOME/.asoundrc" | sed "s|^~/|$HOME/|"; } | while IFS= read -r f; do if grep -qs '^ *pcm\.!default' "$f"; then printf '%s\n' "$f"; exit 0; fi; done | grep .   # grep .: the loop alone exits 0 when none
}
al_theirs_said() {   # al_theirs_said FILE -> the sentence naming it
    case $1 in "$HOME/.asoundrc") echo "$(tl 'your ~/.asoundrc picks the device')" ;; *) echo "$(tl '%s picks the device, through your ~/.asoundrc' "$(printf '%s' "${1#"$HOME/"}" | sed 's|^\([^/~]\)|~/\1|')")" ;; esac
}
# bluez-alsa: A2DP plays, SCO listens
al_bt() {   # al_bt p|c -> NAME<tab>DEV per device that plays | listens
    command -v bluealsa-aplay >/dev/null 2>&1 || return 0
    _pr=a2dp; _dir=playback; [ "$1" = p ] || { _pr=sco; _dir=capture; }
    bar_timeout bluealsa-aplay -L 2>/dev/null | awk -v pr="PROFILE=$_pr" -v dir="$_dir" '
        /^bluealsa:/ { dev = ""; if (index($0, pr)) { d = $0; sub(/.*DEV=/, "", d); sub(/,.*$/, "", d); if (d ~ /^[0-9A-F][0-9A-F](:[0-9A-F][0-9A-F])(:[0-9A-F][0-9A-F])(:[0-9A-F][0-9A-F])(:[0-9A-F][0-9A-F])(:[0-9A-F][0-9A-F])$/) dev = d }; next }
        dev != "" { l = $0; sub(/^[ \t]+/, "", l); n = split(l, f, ", "); if (f[n] == dir) { name = l; sub(/, .*$/, "", name); gsub(/[^ -~]/, "", name); if (name != "" && !seen[dev]++) print name "\t" dev }; dev = "" }'
}
al_bt_name() { al_bt "$1" | awk -F '\t' -v d="$2" '$2 == d {print $1; exit}'; }   # al_bt_name p|c DEV -> its name while offered
al_bt_routed() {   # al_bt_routed p|c -> the DEV the file routes to
    [ -f "$BAR_ASOUNDRC" ] && grep -q 'rendered by spark-shell' "$BAR_ASOUNDRC" || return 0
    _w=playback; _pr=a2dp; [ "$1" = p ] || { _w=capture; _pr=sco; }
    sed -n "s/^ *$_w\.pcm { type plug slave\.pcm \"bluealsa:DEV=\([0-9A-F:]*\),PROFILE=$_pr\" }\$/\1/p" "$BAR_ASOUNDRC" | head -1
}
al_bt_said() {   # al_bt_said p|c -> the name the file wrote
    _w=out; [ "$1" = p ] || _w=mic
    [ -n "$(al_bt_routed "$1")" ] && sed -n "s/^# bluetooth $_w: //p" "$BAR_ASOUNDRC" | head -1
}
al_bt_ctl() {   # al_bt_ctl p|c -> the routed device's mixer control
    _d=$(al_bt_routed "$1"); [ -n "$_d" ] || return 1
    _n=$(al_bt_name "$1" "$_d"); [ -n "$_n" ] || return 1
    if [ "$1" = p ]; then echo "$_n - A2DP"; else echo "$_n - SCO"; fi
}
al_bt_level() { if [ "$1" = p ]; then bar_timeout amixer -D bluealsa sget "$2" 2>/dev/null | sed -n 's/.*Playback [0-9]* \[\([0-9]*\)%\].*/\1/p' | head -1; else bar_timeout amixer -D bluealsa sget "$2" 2>/dev/null | sed -n 's/.*Capture [0-9]* \[\([0-9]*\)%\].*/\1/p' | head -1; fi; }   # al_bt_level p|c CONTROL
al_bt_muted() { if [ "$1" = p ]; then _s=$(bar_timeout amixer -D bluealsa sget "$2" 2>/dev/null | grep 'Playback [0-9]' | grep -o '\[o[nf]*\]' | head -1); else _s=$(bar_timeout amixer -D bluealsa sget "$2" 2>/dev/null | sed -n 's/.*Capture [0-9]//p' | grep -o '\[o[nf]*\]' | head -1); fi; [ "$_s" = '[off]' ] && echo 1 || echo 0; }   # al_bt_muted p|c CONTROL -> 1 when off
al_mend_file() {   # our file's `defaults.pcm.card` takes the ! form
    [ -f "$BAR_ASOUNDRC" ] && grep -q 'rendered by spark-shell' "$BAR_ASOUNDRC" && grep -q '^defaults\.pcm\.card ' "$BAR_ASOUNDRC" || return 0
    t=$(sed -e 's/^defaults\.pcm\.card /defaults.pcm.!card /' -e 's/^defaults\.ctl\.card /defaults.ctl.!card /' "$BAR_ASOUNDRC") && printf '%s\n' "$t" > "$BAR_ASOUNDRC"
}
snd_out() { read_once snd.out snd_out_now; }   # -> three lines: NAME, LEVEL (or -), MUTED; or nothing
snd_out_now() {
    case $SND in
        wpctl) n=$(wp_default Sinks); [ -n "$n" ] || return 0; printf '%s\n%s\n%s\n' "$n" "$(wp_level @DEFAULT_AUDIO_SINK@)" "$(wp_muted @DEFAULT_AUDIO_SINK@)" ;;
        pactl) s=$(pactl get-default-sink 2>/dev/null); [ -n "$s" ] || return 0; n=$(pa_desc sinks "$s"); printf '%s\n%s\n%s\n' "${n:-$s}" "$(pa_level sink @DEFAULT_SINK@)" "$(pa_muted sink @DEFAULT_SINK@)" ;;
        alsa) if [ -n "$(al_bt_routed p)" ]; then
                if ctl=$(al_bt_ctl p); then printf '%s\n%s\n%s\n' "${ctl% - A2DP}" "$(al_bt_level p "$ctl")" "$(al_bt_muted p "$ctl")"; else printf '%s\n-\n0\n' "$(al_bt_said p)"; fi; return 0
            fi
            c=$(al_out); [ -n "$c" ] || return 0
            if ctl=$(al_control "$c" p); then printf '%s\n%s\n%s\n' "$(al_name "$c")" "$(al_level "$c" "$ctl")" "$(al_muted "$c" "$ctl")"; else printf '%s\n-\n0\n' "$(al_name "$c")"; fi ;;
    esac
}
snd_mic() { read_once snd.mic snd_mic_now; }   # -> four lines: NAME, LIVE, MUTED, LEVEL (or -); or nothing
snd_mic_now() {
    case $SND in
        wpctl) n=$(wp_default Sources); [ -n "$n" ] || return 0; printf '%s\n%s\n%s\n%s\n' "$n" "$(wp_live)" "$(wp_muted @DEFAULT_AUDIO_SOURCE@)" "$(wp_level @DEFAULT_AUDIO_SOURCE@)" ;;
        pactl) s=$(pactl get-default-source 2>/dev/null); [ -n "$s" ] || return 0; case $s in *.monitor) return 0 ;; esac
            n=$(pa_desc sources "$s"); printf '%s\n%s\n%s\n%s\n' "${n:-$s}" "$(pa_live)" "$(pa_muted source @DEFAULT_SOURCE@)" "$(pa_level source @DEFAULT_SOURCE@)" ;;
        alsa) if [ -n "$(al_bt_routed c)" ]; then
                if ctl=$(al_bt_ctl c); then printf '%s\n0\n%s\n%s\n' "${ctl% - SCO}" "$(al_bt_muted c "$ctl")" "$(al_bt_level c "$ctl")"; else printf '%s\n0\n0\n-\n' "$(al_bt_said c)"; fi; return 0
            fi
            c=$(al_mic); [ -n "$c" ] || return 0; live=0; [ -z "$(al_running c)" ] || live=1
            if ctl=$(al_control "$c" c); then printf '%s\n%s\n%s\n%s\n' "$(al_name "$c")" "$live" "$(al_muted "$c" "$ctl")" "$(al_level "$c" "$ctl")"; else printf '%s\n%s\n0\n-\n' "$(al_name "$c")" "$live"; fi ;;
    esac
}
snd_set() {   # snd_set output|microphone LEVEL|+5|-5|mute|muted|unmuted (mute toggles)
    SND=${SND:-$(snd_tool)}
    t=$1; shift
    case $SND in
        wpctl) n=@DEFAULT_AUDIO_SINK@; [ "$t" = output ] || n=@DEFAULT_AUDIO_SOURCE@
            n=${SND_TARGET_ID:-$n}
            case $1 in
                mute) wpctl set-mute "$n" toggle ;; muted) wpctl set-mute "$n" 1 ;; unmuted) wpctl set-mute "$n" 0 ;;
                +*|-*) wpctl set-volume -l 1.0 "$n" "${1#[+-]}%${1%"${1#?}"}" ;;
                *) wpctl set-volume -l "$(LC_ALL=C awk -v v="$1" 'BEGIN { if (v > 100) printf "%.2f", v / 100; else printf "1.0" }')" "$n" "$1%" ;;   # above 100 only to keep a level another mixer set
            esac ;;
        pactl) k=sink; n=@DEFAULT_SINK@; [ "$t" = output ] || { k=source; n=@DEFAULT_SOURCE@; }
            n=${SND_TARGET_ID:-$n}
            case $1 in
                mute) pactl "set-$k-mute" "$n" toggle ;; muted) pactl "set-$k-mute" "$n" 1 ;; unmuted) pactl "set-$k-mute" "$n" 0 ;;
                +*|-*) pactl "set-$k-volume" "$n" "${1#[+-]}%${1%"${1#?}"}" ;;   # 5%+ / 5%-
                *) pactl "set-$k-volume" "$n" "$1%" ;;
            esac ;;
        alsa) k=p; [ "$t" = output ] || k=c
            if [ -n "$(al_bt_routed "$k")" ]; then
                ctl=$(al_bt_ctl "$k") || return 1
                off=mute; on=unmute; [ "$k" = p ] || { off=nocap; on=cap; }
                case $1 in
                    mute) amixer -q -D bluealsa sset "$ctl" toggle ;; muted) amixer -q -D bluealsa sset "$ctl" "$off" ;; unmuted) amixer -q -D bluealsa sset "$ctl" "$on" ;;
                    +*|-*) amixer -q -D bluealsa sset "$ctl" "${1#[+-]}%${1%"${1#?}"}" ;;
                    *) amixer -q -D bluealsa sset "$ctl" "$1%" ;;
                esac
                return $?
            fi
            if [ "$t" = output ]; then c=$(al_out); else c=$(al_mic); fi
            c=${SND_TARGET_ID:-$c}
            [ -n "$c" ] && ctl=$(al_control "$c" "$k") || return 1
            off=mute; on=unmute; [ "$k" = p ] || { off=nocap; on=cap; }   # capture: amixer says cap and nocap, not mute
            case $1 in
                mute) amixer -q -c "$c" sset "$ctl" toggle ;; muted) amixer -q -c "$c" sset "$ctl" "$off" ;; unmuted) amixer -q -c "$c" sset "$ctl" "$on" ;;
                +*|-*) amixer -q -c "$c" sset "$ctl" "${1#[+-]}%${1%"${1#?}"}" ;;
                *) amixer -q -c "$c" sset "$ctl" "$1%" ;;
            esac ;;
        *) return 1 ;;
    esac >/dev/null 2>&1
}
snd_why() {   # snd_why output|microphone LINES -> why it cannot be muted or set, from snd_out's or snd_mic's LINES; nothing when it can
    [ -n "${SND:-}" ] || { echo "$(tl 'no audio system')"; return 0; }
    [ -n "$2" ] || { if [ "$1" = output ]; then echo "$(tl 'no output device')"; else echo "$(tl 'no microphone')"; fi; return 0; }
    if [ "$1" = output ]; then _sl=$(printf '%s\n' "$2" | sed -n 2p); else _sl=$(printf '%s\n' "$2" | sed -n 4p); fi
    [ "$_sl" != - ] && [ -n "$_sl" ] || echo "$(tl '%s has no volume control here' "$(printf '%s\n' "$2" | sed -n 1p)")"
}
# Intel's laptops since about 2019 play through a signal processor in the chip, whose firmware (Sound Open Firmware) is a
# package of its own. A chip newer than that package, or no package, makes no sound card and nothing says why: Debian 13's
# of January 2025 knows no chip of 2026. It is named here, never fetched
snd_chip_silent() {   # -> 0 when an Intel sound chip is on the PCI bus and the kernel made no card but a USB one's
    for _scp in "$BAR_SYS"/bus/pci/devices/*; do
        _scv=''; _scc=''
        { IFS= read -r _scv < "$_scp/vendor" && IFS= read -r _scc < "$_scp/class"; } 2>/dev/null || continue
        case $_scv:$_scc in 0x8086:0x0401*|0x8086:0x0403*) ;; *) continue ;; esac
        ! grep '^ *[0-9][0-9]* \[' "$BAR_PROC/asound/cards" 2>/dev/null | grep -qv 'USB-Audio'
        return
    done
    return 1
}
snd_firmware_pkg() {   # -> the family's package of that firmware, or nothing (after pm_detect)
    case ${DISTRO:-} in debian) echo firmware-sof-signed ;; fedora) echo alsa-sof-firmware ;; arch|void|opensuse) echo sof-firmware ;; esac
}
snd_firmware_why() (   # -> the likely cause, a line; then what to do, a line. Its own shell: the family read here stays here
    [ -n "${DISTRO:-}" ] || pm_detect
    _sfp=$(snd_firmware_pkg)
    if [ -n "$_sfp" ] && pkg_installed "$_sfp"; then
        echo "$(tl 'no sound card: Intel chip firmware likely too old')"
        if [ "$DISTRO" = debian ]; then echo "$(tl 'install a newer %s than your release has, then restart' "$_sfp")"
        else echo "$(tl 'update the system, %s and the kernel, then restart' "$_sfp")"; fi
    else
        echo "$(tl 'no sound card: Intel chip firmware likely missing')"
        if [ -n "$_sfp" ]; then echo "$(tl 'install %s, then restart' "$_sfp")"; else echo "$(tl 'install Sound Open Firmware, then restart')"; fi
    fi
)
snd_settable() {   # snd_settable output|microphone -> 0, or why not and exit 1
    SND=${SND:-$(snd_tool)}
    if [ "$1" = output ]; then _so=$(snd_out); else _so=$(snd_mic); fi
    _sw=$(snd_why "$1" "$_so"); [ -n "$_sw" ] || return 0
    echo "$_sw"; return 1
}
snd_apply_raw() {   # snd_apply output|microphone LEVEL|muted|unmuted -> the state read back
    printf unconfirmed > "$TMP/action.status" || return 1
    snd_set "$1" "$2" || { if [ "$1" = output ]; then echo "$(tl 'output not changed -- check it')"; else echo "$(tl 'microphone not changed -- check it')"; fi; return 1; }
    read_once_end
    if [ "$1" = output ]; then _sa=$(snd_out); _sl=$(printf '%s\n' "$_sa" | sed -n 2p)
    else _sa=$(snd_mic); _sl=$(printf '%s\n' "$_sa" | sed -n 4p); fi
    _sn=$(printf '%s\n' "$_sa" | sed -n 1p); _sm=$(printf '%s\n' "$_sa" | sed -n 3p)
    case $_sl:$_sm in *:0|*:1) ;; *) if [ "$1" = output ]; then echo "$(tl 'output changed, not confirmed')"; else echo "$(tl 'microphone changed, not confirmed')"; fi; return 1 ;; esac
    case $_sl in ''|*[!0-9]*) if [ "$1" = output ]; then echo "$(tl 'output changed, volume not confirmed')"; else echo "$(tl 'microphone changed, volume not confirmed')"; fi; return 1 ;; esac
    case $1:$2:$_sm in
        output:muted:0) echo "$(tl 'output still not muted')"; return 1 ;; output:unmuted:1) echo "$(tl 'output still muted')"; return 1 ;;
        microphone:muted:0) echo "$(tl 'microphone still not muted')"; return 1 ;; microphone:unmuted:1) echo "$(tl 'microphone still muted')"; return 1 ;;
    esac
    case $2 in muted|unmuted) ;; *)
        # mixers quantize: one point of slack
        _sd=$((_sl - $2)); [ "$_sd" -ge -1 ] && [ "$_sd" -le 1 ] || {
            if [ "$1" = output ]; then echo "$(tl 'output volume is %d%%, not %d%% -- the audio system kept it' "$_sl" "$2")"
            else echo "$(tl 'microphone volume is %d%%, not %d%% -- the audio system kept it' "$_sl" "$2")"; fi; return 1;
        } ;;
    esac
    case $1:$2 in
        output:muted) echo "$(tl 'output muted')" ;; output:unmuted) echo "$(tl 'output unmuted')" ;; output:*) echo "$(tl 'output volume %d%%' "$_sl")" ;;
        microphone:muted) echo "$(tl 'microphone muted')" ;; microphone:unmuted) echo "$(tl 'microphone unmuted')" ;; *) echo "$(tl 'microphone volume %d%%' "$_sl")" ;;
    esac
    [ -z "${PROVIDE_EFFECT:-}" ] || jq -cn --arg id "$1" --arg title "$_sn" --arg operation "$2" --argjson level "$_sl" --argjson muted "$_sm" \
        '{kind:"sound", id:$id, title:$title, operation:$operation, level:$level, muted:($muted == 1)}' > "$TMP/action.effect"
}
snd_apply() {   # the shared operation used by keys, pointer, CLI and MCP
    mkdir_private "$STATE_DIR" || return 1
    locked "$STATE_DIR/sound.lock" sound 5 snd_change "$@"
}
snd_adjust() { snd_apply "$1" "adjust:$2"; }
snd_identity() {   # the current native target, never a display label alone
    SND=${SND:-$(snd_tool)}
    case $SND in
        wpctl) _sis=Sinks; [ "$1" = output ] || _sis=Sources
            _sir=$(wp_rows "$_sis" | awk -F '\t' '$1 == 1 {row=$0; count++} END {if (count == 1) print row}')
            _sid=$(printf '%s' "$_sir" | cut -f2); _sin=$(printf '%s' "$_sir" | cut -f3)
            # PipeWire IDs can be recycled. The object serial distinguishes a replacement.
            _siserial=$(wpctl inspect "$_sid" 2>/dev/null | sed -n 's/^[ *]*object.serial = "\([0-9]*\)".*/\1/p')
            case $_siserial in ''|*[!0-9]*) return 1 ;; esac ;;
        pactl) _sik=sink; [ "$1" = output ] || _sik=source
            _sid=$(pactl "get-default-$_sik" 2>/dev/null); _sin=$(pa_desc "${_sik}s" "$_sid"); _siserial='' ;;
        alsa) _sik=p; [ "$1" = output ] || _sik=c
            _sid=$(al_bt_routed "$_sik"); _siserial=''
            if [ -n "$_sid" ]; then _sin=$(al_bt_ctl "$_sik") || return 1
            else
                if [ "$1" = output ]; then _sid=$(al_out); else _sid=$(al_mic); fi
                _sin=$(al_cards | awk -F '\t' -v n="$_sid" '$1 == n {print $2}')
            fi ;;
        *) return 1 ;;
    esac
    [ -n "$_sid" ] && [ -n "$_sin" ] || return 1
    jq -cn --arg backend "$SND" --arg id "$_sid" --arg name "$_sin" --arg serial "$_siserial" '{backend:$backend,id:$id,name:$name,serial:$serial}'
}
snd_state() {   # only fields audio operations own
    if [ "$1" = output ]; then _sso=$(snd_out); _ssl=$(printf '%s' "$_sso" | sed -n 2p)
    else _sso=$(snd_mic); _ssl=$(printf '%s' "$_sso" | sed -n 4p); fi
    _ssm=$(printf '%s' "$_sso" | sed -n 3p)
    case $_ssl in ''|*[!0-9]*) return 1 ;; esac
    case $_ssm in 0|1) ;; *) return 1 ;; esac
    jq -cn --argjson level "$_ssl" --argjson muted "$_ssm" '{level:$level,muted:$muted}'
}
snd_change() (   # under sound.lock; child-local variables and caches
    ROWS_READ=$TMP/snd-once; read_once_end   # each probe asked once until the next change
    SND=${SND:-$(snd_tool)}
    case $2 in restore:*)
        if receipt_get "${2#restore:}" "sound-route:$1" >/dev/null; then snd_switch "$@"; exit $?; fi ;;
    esac
    _sound_target=$(snd_identity "$1") && _sound_before=$(snd_state "$1") || { if [ "$1" = output ]; then echo "$(tl 'output not read, nothing changed')"; else echo "$(tl 'microphone not read, nothing changed')"; fi; exit 1; }
    _sound_value=$2
    case $2 in
        restore:*)
            _sound_record=$(receipt_get "${2#restore:}" "sound:$1") || { echo "$(tl 'no such undo')"; exit 1; }
            _sound_field=$(printf '%s' "$_sound_record" | jq -r '.after | keys[0]')
            case $_sound_field in level|muted) ;; *) exit 1 ;; esac
            printf '%s' "$_sound_record" | jq -e --argjson target "$_sound_target" --argjson now "$_sound_before" '.target == $target and (.after | to_entries | all(.[]; .value == $now[.key]))' >/dev/null \
                || { echo "$(tl 'sound changed since, that change kept')"; exit 1; }
            _sound_value=$(printf '%s' "$_sound_record" | jq -r --arg field "$_sound_field" '.before[$field]')
            if [ "$_sound_field" = muted ]; then if [ "$_sound_value" = 1 ]; then _sound_value=muted; else _sound_value=unmuted; fi; fi ;;
        mute) if [ "$(printf '%s' "$_sound_before" | jq -r .muted)" = 1 ]; then _sound_value=unmuted; else _sound_value=muted; fi ;;
        # a level above 100, set by another mixer, stays until a step down: a step up never lowers it
        adjust:*|+*|-*) _sound_delta=${2#adjust:}; _sound_delta=${_sound_delta#+}; _sound_value=$(printf '%s' "$_sound_before" | jq -r --argjson d "$_sound_delta" '([100, .level] | max) as $top | [0, ([$top, (.level + $d)] | min)] | max') ;;
    esac
    case $_sound_value in
        muted) _sound_field=muted; _sound_expected='{"muted":1}' ;;
        unmuted) _sound_field=muted; _sound_expected='{"muted":0}' ;;
        *) case $_sound_value in ''|*[!0-9]*) echo "$(tl 'invalid sound level')"; exit 1 ;; esac
            case $2 in restore:*) _sound_top=$_sound_value ;; *) _sound_top=$(printf '%s' "$_sound_before" | jq -r '[100, .level] | max') ;; esac   # a receipt's level was the native one
            [ "$_sound_value" -le "$_sound_top" ] || { echo "$(tl '%s: level takes 0 to 100' "$1")"; exit 1; }
            _sound_field=level; _sound_expected=$(jq -cn --argjson level "$_sound_value" '{level:$level}') ;;
    esac
    _sound_prior=$(printf '%s' "$_sound_before" | jq -c --arg f "$_sound_field" '{($f):.[$f]}')
    _sound_token=$(receipt_begin "sound:$1" "$_sound_target" "$_sound_prior" "$_sound_expected") || { echo "$(tl 'undo record not written, nothing changed')"; exit 1; }
    read_once_end
    [ "$(snd_identity "$1")" = "$_sound_target" ] && [ "$(snd_state "$1")" = "$_sound_before" ] || { echo "$(tl 'sound changed meanwhile -- try again')"; exit 1; }
    SND_TARGET_ID=$(printf '%s' "$_sound_target" | jq -r .id)
    snd_apply_raw "$1" "$_sound_value" > "$TMP/sound.said" || { cat "$TMP/sound.said"; exit 1; }   # it reads the state again after the change
    [ "$(snd_identity "$1")" = "$_sound_target" ] || { echo "$(tl 'device changed meanwhile, not confirmed')"; exit 1; }
    _sound_after=$(snd_state "$1" | jq -ce --arg f "$_sound_field" '{($f):.[$f]}') || exit 1
    receipt_finish "$_sound_token" "$_sound_after" || { echo "$(tl 'sound changed, undo record not complete')"; exit 1; }
    if [ "$_sound_prior" != "$_sound_after" ]; then printf '%s' "$_sound_token" > "$TMP/sound.undo"
    else : > "$TMP/no-undo"; fi
    cat "$TMP/sound.said"
)


# --- sound
snd_devices() { read_once "snd.devices.$1" snd_devices_now "$1"; }   # snd_devices output|microphone -> NAME<tab>DEFAULT(1/0) per device
snd_devices_now() { snd_choices "$1" | cut -f1,2; }
snd_choices() {   # NAME DEFAULT REFERENCE; references are native identifiers, names need not be unique
    case $SND in
        wpctl) _s=Sinks; _sd=Output; [ "$1" = output ] || { _s=Sources; _sd=Input; }
            # a node a card's port makes is chosen by its port; the ports after the other nodes, in the card's order, so a
            # pick moves the dot and no row
            wp_routes "$_sd" > "$TMP/wp.ports" || :
            wp_rows "$_s" | awk -F '\t' -v ports="$TMP/wp.ports" '
                BEGIN { while ((getline l < ports) > 0) { split(l, f, "\t"); port[++n] = l; if (f[7] != "" && f[8] == 1) at[f[7]] = n } }
                $2 in at { star[at[$2]] = $1; next }
                { print $3 "\t" $1 "\tid:" $2 }
                END { for (i = 1; i <= n; i++) { split(port[i], f, "\t"); print f[9] "\t" (i in star ? star[i] : 0) "\troute:" f[1] ":" f[3] } }' ;;
        pactl) _k=sinks; _d=$(pactl get-default-sink 2>/dev/null); [ "$1" = output ] || { _k=sources; _d=$(pactl get-default-source 2>/dev/null); }
            pactl list short "$_k" 2>/dev/null | cut -f2 | while IFS= read -r s; do
                case $s in *.monitor) continue ;; esac
                n=$(pa_desc "$_k" "$s"); d=0; [ "$s" != "$_d" ] || d=1; printf '%s\t%s\tid:%s\n' "${n:-$s}" "$d" "$s"
            done ;;
        alsa) _k=p; _d=$(al_default); [ -n "$_d" ] || _d=$(al_out); [ "$1" = output ] || _k=c
            _b=$(al_bt_routed "$_k"); [ -z "$_b" ] || _d=''
            for c in $(al_with "$_k"); do d=0; [ "$c" != "$_d" ] || d=1; printf '%s\t%s\tid:card:%s\n' "$(al_name "$c")" "$d" "$c"; done
            al_bt "$_k" | while IFS="$TAB" read -r n v; do d=0; [ "$v" != "$_b" ] || d=1; printf '%s\t%s\tid:bt:%s\n' "$n" "$d" "$v"; done ;;
    esac
}
# snd_bt_silent -> the connected Bluetooth speakers and headphones that give no output now, a name a line. Connected
# is the radio link: one that came back by itself may have no sound link, and the sound then goes elsewhere unsaid
snd_bt_silent() {
    case ${SND:-} in wpctl|pactl) ;; *) return 0 ;; esac
    command -v bluetoothctl >/dev/null 2>&1 && bt_running || return 0
    if [ "$SND" = wpctl ]; then _sbo=$(wp_rows Sinks | cut -f3); else _sbo=$(snd_devices output | cut -f1); fi   # what gives sound now, not a port a profile would
    bt_list | awk -F '\t' '$4 == 1 { print $1 "\t" $2 }' | while IFS="$TAB" read -r _sbm _sbn; do
        case $(machine_bt_kind "$_sbm") in speaker|headphones|headset) ;; *) continue ;; esac
        printf '%s\n' "$_sbo" | grep -qF -- "${_sbn% (??:??)}" || printf '%s\n' "$_sbn"
    done
}
snd_use() {
    mkdir_private "$STATE_DIR" || return 1
    locked "$STATE_DIR/sound.lock" sound 5 snd_switch "$@"
}
snd_choice() {   # output|microphone NAME|id:N|@default -> one revalidated native identity
    _sch=$(snd_choices "$1" | LOWER=$(panel_lower "$2") PICK="$2" awk -F '\t' '
        ENVIRON["PICK"] == "@default" {if ($2 == 1) {row=$0; n++}; next}
        $3 == ENVIRON["PICK"] {exact=$0; ne++}
        tolower($1) == ENVIRON["LOWER"] {row=$0; n++; next}
        index(tolower($1), ENVIRON["LOWER"] " (") == 1 {part=$0; np++}   # a port by its device alone: MB16FC for MB16FC (HDMI / DisplayPort 4)
        END {if (ne == 1) print exact; else if (ne == 0 && n == 1) print row; else if (ne + n == 0 && np == 1) print part; else exit 1}') || return 1
    _schref=$(printf '%s' "$_sch" | cut -f3); _schserial=''
    case $SND in
        wpctl) case $_schref in
                route:*) _schserial=$(wp_route "$1" "${_schref#route:}" | cut -f2) ;;   # a card's port: the card's serial
                *) _schserial=$(wpctl inspect "${_schref#id:}" 2>/dev/null | sed -n 's/^[ *]*object.serial = "\([0-9]*\)".*/\1/p') ;;
            esac
            case $_schserial in ''|*[!0-9]*) return 1 ;; esac ;;
        alsa) case $_schref in id:card:*) _schserial=$(al_cards | awk -F '\t' -v id="${_schref#id:card:}" '$1 == id {print $2}') ;; esac ;;
    esac
    jq -cn --arg ref "$_schref" --arg name "$(printf '%s' "$_sch" | cut -f1)" --arg backend "$SND" --arg serial "$_schserial" '{ref:$ref,name:$name,backend:$backend,serial:$serial}'
}
snd_select() {   # output|microphone resolved-reference -- called only after identity revalidation
    case $SND in
        wpctl) case $2 in route:*) wp_route_use "$1" "${2#route:}" ;; *) wpctl set-default "${2#id:}" >/dev/null 2>&1 ;; esac ;;
        pactl) _ssv=set-default-sink; [ "$1" = output ] || _ssv=set-default-source
            pactl "$_ssv" "${2#id:}" >/dev/null 2>&1 ;;
        alsa) _ssc=$(al_default); [ -n "$_ssc" ] || _ssc=$(al_first p)
            _ssp=$(al_bt_routed p); _ssm=$(al_bt_routed c)
            case $1:$2 in
                output:id:card:*) _ssc=${2#id:card:}; _ssp='' ;;
                microphone:id:card:*) [ "${2#id:card:}" = "$_ssc" ] || { echo "$(tl "on plain ALSA the microphone follows the output's card")"; return 1; }; _ssm='' ;;
                output:id:bt:*) _ssp=${2#id:bt:} ;;
                microphone:id:bt:*) _ssm=${2#id:bt:} ;;
                *) return 1 ;;
            esac
            al_write "$_ssc" "$_ssp" "$_ssm" ;;
        *) return 1 ;;
    esac
}
snd_switch() (
    ROWS_READ=$TMP/snd-once; read_once_end   # each probe asked once until the next change
    SND=${SND:-$(snd_tool)}
    _switch_before=$(snd_choice "$1" @default) || { echo "$(tl 'device not available now')"; exit 1; }
    _switch_card=''; _switch_left=''
    case $2 in
        restore:*)
            _switch_record=$(receipt_get "${2#restore:}" "sound-route:$1") || exit 1
            [ "$(printf '%s' "$_switch_record" | jq -c .after.selection)" = "$_switch_before" ] || { echo "$(tl 'device changed, its change kept')"; exit 1; }
            _switch_target=$(printf '%s' "$_switch_record" | jq -c .before.selection)
            _switch_card=$(printf '%s' "$_switch_record" | jq -r '.before.card // empty | [.dev, .serial, .profile] | @tsv')   # the profile the pick moved its card off
            _switch_left=$(printf '%s' "$_switch_record" | jq -r '.after.card.profile // empty') ;;   # and the one it left the card on
        *) _switch_target=$(snd_choice "$1" "$2") || { if [ "$1" = output ]; then echo "$(tl 'no single output device named %s -- select it in the list' "$2")"; else echo "$(tl 'no single microphone named %s -- select it in the list' "$2")"; fi; exit 1; } ;;
    esac
    _switch_ref=$(printf '%s' "$_switch_target" | jq -r .ref)
    # a port of another profile moves its card off the one it has: the receipt keeps that one, for the undo
    _switch_moves=''; case $SND:$_switch_ref in wpctl:route:*) _switch_moves=$(wp_route_moves "$1" "${_switch_ref#route:}") ;; esac
    _switch_old=$(jq -cn --argjson s "$_switch_before" --arg m "$_switch_moves" '{selection:$s} + if $m == "" then {} else ($m | split("\t") | {card: {dev: .[0], serial: .[1], profile: .[2]}}) end')
    _switch_new=$(jq -cn --argjson s "$_switch_target" '{selection:$s}')
    _switch_token=$(receipt_begin "sound-route:$1" '{}' "$_switch_old" "$_switch_new") || exit 1
    read_once_end
    [ "$(snd_choice "$1" "$_switch_ref")" = "$_switch_target" ] && [ "$(snd_choice "$1" @default)" = "$_switch_before" ] || { echo "$(tl 'devices changed -- try again')"; exit 1; }
    [ -z "$_switch_card" ] || { wp_card_back "$_switch_card" "$_switch_left" || exit 1; read_once_end; }
    printf unconfirmed > "$TMP/action.status" || exit 1
    snd_select "$1" "$_switch_ref" || exit 1
    read_once_end
    [ "$(snd_choice "$1" @default)" = "$_switch_target" ] || { echo "$(tl 'device not confirmed')"; exit 1; }
    [ -z "$_switch_moves" ] || _switch_new=$(jq -cn --argjson s "$_switch_target" --arg d "${_switch_moves%%"$TAB"*}" --arg c "$(wp_card "${_switch_moves%%"$TAB"*}")" \
        '{selection:$s, card: ($c | split("\t") | {dev: $d, serial: .[0], profile: .[1]})}')
    receipt_finish "$_switch_token" "$_switch_new" || exit 1
    printf '%s' "$_switch_token" > "$TMP/sound.undo"
    _switch_name=$(printf '%s' "$_switch_target" | jq -r .name)
    case $1:$SND in
        output:alsa) tl 'output %s, for apps opened from now' "$_switch_name" ;; output:*) tl 'output %s' "$_switch_name" ;;
        microphone:alsa) tl 'microphone %s, for apps opened from now' "$_switch_name" ;; *) tl 'microphone %s' "$_switch_name" ;;
    esac
    echo
)

# shellcheck extended-analysis=false
# --- undo: the step and its journal
# reads: ANIMATION_NAMES BAR_FULL BAR_SYS CONFIG FONT_FACES GLYPH_FAMILIES KB_RE KEPT_LAYOUTS LAYOUTS_DIR LAYOUT_LAST MODE NL OS REPO ROOT STATE_DIR TAB THEME_COLOR_WORDS TMP US WALL_NAMES WORDS_TAKE YES
pair_row() { printf '%s\t%s\n' "$1" "$2"; }   # pair_row COMMAND WORDS -> one receipt line: the command, then what the person reads
panel_inverse() {   # panel_inverse SECTION ACTION [ARG] -> "ACTION ARG<tab>WORDS" that takes the step back, or nothing
    _p=$1; _a=$2; shift 2; _arg=$*
    case $_p:$_a in
        display:scale|display:mode|display:position|display:place|display:transform|display:screen-on|display:screen-off)
            _name=${_arg%% *}; _row=$(screen_find "$_name"); [ -n "$_row" ] || return 0
            _name=$(printf '%s' "$_row" | cut -f1)
            case $_a in
                scale) _back="scale $_name scale=$(printf '%s' "$_row" | cut -f5)" ;;
                transform) _back="transform $_name transform=$(printf '%s' "$_row" | cut -f11)"; [ -n "${_back##* transform=}" ] || _back="transform $_name transform=normal" ;;
                mode) _mode=$(printf '%s' "$_row" | cut -f4); [ -n "$_mode" ] || return 0; _back="mode $_name mode=$_mode" ;;
                position|place) _back="position $_name x=$(printf '%s' "$_row" | cut -f6) y=$(printf '%s' "$_row" | cut -f7)" ;;
                *) _back="screen-$(printf '%s' "$_row" | cut -f3) $_name" ;;
            esac
            pair_row "$(printf '%s' "$_back")" "$(tl '%s restored' "$_name")" ;;
        layout:save) _n=$(layout_name_of "$_arg"); [ -z "$_n" ] || [ -e "$LAYOUTS_DIR/$_n" ] || pair_row "$(printf 'delete %s' "$_n")" "$(tl '%s deleted again' "$_n")" ;;
        layout:delete) [ ! -f "$LAYOUTS_DIR/$_arg" ] && [ ! -f "$KEPT_LAYOUTS/$_arg" ] || pair_row "$(printf 'restore %s' "$_arg")" "$(tl '%s is back' "$_arg")" ;;
        layout:rename) _n=$(layout_name_of "${_arg#* to=}"); [ -z "$_n" ] || pair_row "$(printf 'rename %s to=%s' "$_n" "${_arg%% *}")" "$(tl '%s has its name again' "${_arg%% *}")" ;;
        display:touch) _tcd=${_arg%% *}; [ -z "$(touch_mapped "$_tcd")" ] || return 0   # back to automatic; from a screen, the step's receipt takes it back (none for one off or unplugged)
            _tcn=$(touch_devices | awk -F '\t' -v d="$_tcd" '$1 == d { print $2; exit }'); [ -z "$_tcn" ] || pair_row "$(printf 'touch %s screen=auto' "$_tcd")" "$(tl '%s automatic' "$_tcn")" ;;
        clock:format) pair_row "$(printf 'format %s' "$(time_pref CLOCK_FORMAT 24)")" "$(tl 'time format restored')" ;;
        clock:week) pair_row "$(printf 'week %s' "$(time_pref WEEK_START sunday)")" "$(tl 'first day of week restored')" ;;
        clock:zone) _z=$(time_zone); time_zone_valid "$_z" && pair_row "$(printf 'zone %s' "$_z")" "$(tl 'time zone restored')" ;;
        clock:auto) case $(time_auto_now) in on) pair_row 'auto on' "$(time_auto_said on)" ;; off) pair_row 'auto off' "$(time_auto_said off)" ;; esac ;;
        clock:date|clock:time) [ "$(time_auto_now)" != off ] || pair_row 'auto on' "$(time_auto_said on)" ;;   # the time before is gone: undo sets it automatically again
        clock:timer-stop) timer_file "$_arg" >/dev/null && [ -z "$(timer_value "$_tf" RUNG)" ] && pair_row "$(printf 'timer-restore %s' "$_arg")" "$(tl 'the timer is back')" ;;   # an ended one's done has none
        mouse:*|touchpad:*|keyboard:repeat-delay|keyboard:repeat-rate|keyboard:caps|keyboard:compose)
            input_spec "$_p" "$_a" || return 0
            eval "_old=\$$input_key"
            pair_row "$(printf '%s %s' "$_a" "$_old")" "$(tl '%s: %s' "$(input_label "$_p" "$_a")" "$(input_word "$input_key" "$_old")")" ;;
        output:mute|microphone:mute|output:unmute|microphone:unmute) SND=${SND:-$(snd_tool)}; if [ "$_p" = output ]; then _mu=$(snd_out | sed -n 3p); else _mu=$(snd_mic | sed -n 3p); fi
            case $_p:$_a:$_mu in output:mute:0) pair_row "unmute" "$(tl 'output unmuted')" ;; output:unmute:1) pair_row "mute" "$(tl 'output muted')" ;;
                microphone:mute:0) pair_row "unmute" "$(tl 'microphone unmuted')" ;; microphone:unmute:1) pair_row "mute" "$(tl 'microphone muted')" ;; esac ;;   # already as asked: no inverse, so the undo before it stays
        output:volume|microphone:volume|output:adjust|microphone:adjust) if [ "$_p" = output ]; then _lv=$(snd_out | sed -n 2p); else _lv=$(snd_mic | sed -n 4p); fi
            case $_p:$_lv in *:|*:-) ;; output:*) pair_row "$(printf 'volume %s' "$_lv")" "$(tl 'output volume %d%%' "$_lv")" ;; *) pair_row "$(printf 'volume %s' "$_lv")" "$(tl 'microphone volume %d%%' "$_lv")" ;; esac ;;
        output:use|microphone:use) _cur=$(snd_devices "$_p" | awk -F '\t' '$2 == 1 && !d {print $1; d = 1}'); [ -z "$_cur" ] || if [ "$_p" = output ]; then pair_row "$(printf 'use %s' "$_cur")" "$(tl 'output %s' "$_cur")"; else pair_row "$(printf 'use %s' "$_cur")" "$(tl 'microphone %s' "$_cur")"; fi ;;   # the whole list read: no broken pipe
        theme:text|theme:font) case $_arg in bigger) pair_row "text smaller" "$(tl 'text smaller')" ;; smaller) pair_row "text bigger" "$(tl 'text bigger')" ;; *) pair_row "$(printf 'text %s' "$(look_font_size)")" "$(tl 'text %s' "$(look_font_size)")" ;; esac ;;
        theme:alpha|theme:transparency|theme:see-through) pair_row "$(printf 'alpha %s' "$ALPHA")" "$(tl 'transparency %s%%' "$(transparency_of "$ALPHA")")" ;;
        theme:animation) pair_row "$(printf 'animation %s' "$(anim_now)")" "$(tl 'animation %s' "$(anim_now)")" ;;
        theme:saver|display:saver) pair_row "$(printf 'saver %s' "${DISPLAY_SAVER:-clock}")" "$(tl 'screensaver %s' "${DISPLAY_SAVER:-clock}")" ;;
        theme:family) pair_row "$(printf 'family %s' "$GLYPH_FAMILY")" "$(tl 'icon set %s' "$GLYPH_FAMILY")" ;;
        theme:face) _fw=$(face_word "${FONT%%:*}") && pair_row "$(printf 'face %s' "$_fw")" "$(tl 'font %s' "$_fw")" ;;   # a face of your own: no inverse
        theme:online) pair_row "$(printf 'online %s' "$GALLERY_ONLINE")" "$(tl 'the gallery online %s' "$GALLERY_ONLINE")" ;;
        theme:motion) pair_row "$(printf 'motion %s' "$WALLPAPER_MOTION")" "$(tl 'wallpaper motion %s' "$WALLPAPER_MOTION")" ;;
        window:close|window:focus|window:capture|window:restore) ;;   # no inverse
        window:move) _n=$(win_facts | jq -r --argjson i "${_arg%% *}" '.windows[] | select(.id == $i) | .ws'); [ -z "$_n" ] || [ "$_n" -lt 1 ] || pair_row "$(printf 'move %s to=%s' "${_arg%% *}" "$_n")" "$(tl 'back on workspace %s' "$_n")" ;;
        window:place) _n=$(win_facts | jq -r --argjson i "${_arg%% *}" '.windows[] | select(.id == $i) | .placed | if . == "full screen" then "full" else . end'); [ -z "$_n" ] || pair_row "$(printf 'place %s how=%s' "${_arg%% *}" "$_n")" "$(tl 'as it was')" ;;
        window:*) _n=$(win_now); pair_row "$(printf 'restore %s now=%s' "${WINDOWS:-split}" "$_n")" "$(tl 'windows %s' "$(win_said "$_n")")" ;;
        bar:module|bar:move|bar:restore) pair_row "$(printf 'restore %s' "$(arrange_kept)")" "$(tl 'the bar as it was')" ;;   # the whole arrangement, as it is before the step
        bar:off) pair_row "on" "$(tl 'bar shown')" ;;
        bar:on) pair_row "off" "$(tl 'bar hidden')" ;;
        bar:top|bar:bottom|bar:left|bar:right) case $(bar_place) in hidden) pair_row "off" "$(tl 'bar hidden')" ;; *) pair_row "$(printf '%s' "$BAR_POSITION")" "$(tl 'bar %s' "$(bar_place_words "$BAR_POSITION")")" ;; esac ;;
        home:size) pair_row "$(printf 'size %s' "$HOME_TEXT")" "$(tl 'home size %s' "$HOME_TEXT")" ;;
        bar:size) pair_row "$(printf 'size %s' "$BAR_TEXT")" "$(tl 'bar size %s' "$BAR_TEXT")" ;;
        bar:view) pair_row "$(printf 'view %s' "$BAR_SHOW")" "$(tl 'the bar shows %s' "$(tl "$BAR_SHOW")")" ;;
        bar:motion) _bmo=on; [ "$BAR_MOTION" != no ] || _bmo=off; pair_row "$(printf 'motion %s' "$_bmo")" "$(tl 'bar motion %s' "$(tl "$_bmo")")" ;;
        bar:pad-place) pair_row "$(printf 'pad-place %s width=%s side=%s height=%s' "${WINPAD_PLACE:-bar}" "${WINPAD_WIDTH:-0}" "${WINPAD_SIDE_WIDTH:-36}" "${WINPAD_HEIGHT:-0}")" "$(tl 'minimized windows as they were')" ;;
        bar:pad-show) pair_row "$(printf 'pad-show %s' "${PAD_SHOW:-icons}")" "$(tl 'minimized windows show %s' "$(tl "${PAD_SHOW:-icons}")")" ;;
        keyboard:header) pair_row "header $KEYBOARD_BAND" "$(tl '%s: %s' "$(tl 'keyboard header')" "$(tl "$KEYBOARD_BAND")")" ;;
        bar:pad-header) pair_row "$(printf 'pad-header %s' "${WINPAD_BAND:-off}")" "$(tl 'header %s' "${WINPAD_BAND:-off}")" ;;
        home:view) pair_row "$(printf 'view %s' "$HOME_SHOW")" "$(tl 'home shows %s' "$(tl "$HOME_SHOW")")" ;;
        home:spacing) pair_row "$(printf 'spacing %s' "$DIALOG_SPACING")" "$(tl 'app spacing %s' "$DIALOG_SPACING")" ;;
        home:semantic|home:attach|home:model) case $_a in semantic) _hv=$DIALOG_SEMANTIC; _hw='search by meaning' ;; attach) _hv=$DIALOG_ATTACH; _hw=attach ;; *) _hv=$DIALOG_MODEL; _hw=model ;; esac
            _hv=$(home_onoff "$_hv"); pair_row "$(printf '%s %s' "$_a" "$_hv")" "$(tl '%s %s' "$(tl "$_hw")" "$(tl "$_hv")")" ;;
        system:memory-guard) pair_row "$(printf 'memory-guard %s' "$(memory_state)")" "$(tl 'memory guard %s' "$(tl "$(memory_state)")")" ;;
        home:types) pair_row "$(printf 'types %s' "$DIALOG_ATTACH_TYPES")" "$(tl 'attach takes %s' "$DIALOG_ATTACH_TYPES")" ;;
        bar:workspaces) pair_row "$(printf 'workspaces %s' "$BAR_WORKSPACES")" "$(tl 'bar workspaces %s' "$BAR_WORKSPACES")" ;;
        bar:tray) if [ "$BAR_TRAY" = yes ]; then pair_row "tray on" "$(tl 'tray on')"; else pair_row "tray off" "$(tl 'tray off')"; fi ;;
        theme:wallpaper|theme:wallpaper-picture|theme:wallpaper-color) _cur=$(wall_name); if [ -n "$_cur" ]; then pair_row "$(printf 'wallpaper %s' "$_cur")" "$(tl 'wallpaper %s' "$_cur")"; else pair_row "$(printf 'wallpaper-picture %s' "$WALLPAPER")" "$(tl 'wallpaper %s' "${WALLPAPER##*/}")"; fi ;;
        theme:theme) pair_row "$(printf '%s' "${THEME:-none}")" "$(tl 'theme %s' "${THEME:-none}")" ;;
        theme:delete) [ "$(theme_kind "$_arg")" != saved ] || pair_row "$(printf 'restore %s' "$_arg")" "$(tl '%s is back' "$_arg")" ;;
        theme:rename) _n=$(layout_name_of "${_arg#* to=}"); [ -z "$_n" ] || [ "$(layout_name_of "${_arg%% *}")" != "${_arg%% *}" ] || pair_row "$(printf 'rename %s to=%s' "$_n" "${_arg%% *}")" "$(tl '%s has its name again' "${_arg%% *}")" ;;
        theme:duplicate) _n=$(layout_name_of "${_arg#* to=}"); [ -z "$_n" ] || pair_row "$(printf 'delete %s' "$_n")" "$(tl '%s deleted again' "$_n")" ;;
        theme:restore|theme:colors|theme:pair|theme:portrait|theme:panel|theme:loop|theme:reel) ;;   # no inverse: the look before is theme back's
        theme:export|theme:install) ;;   # a file kept in Downloads; a theme of yours, which Your themes deletes
        theme:color) _cw=${_arg%% *}; _ck=''; for _e in $THEME_COLOR_WORDS; do [ "${_e%%:*}" != "$_cw" ] || _ck=THEME_${_e#*:}; done
            _cp=$(palette_file "${THEME:-none}") && [ -n "$_ck" ] && _co=$(palette_get "$_cp" "$_ck") && [ -n "$_co" ] && pair_row "$(printf 'color %s color=%s' "$_cw" "$_co")" "$(printf '%s %s' "$_cw" "$_co")" ;;
        theme:clock) _cl=$(art_of "${THEME:-none}" | jq -r 'if .clock then "on" else "off" end'); pair_row "$(printf 'clock %s' "$_cl")" "$(tl 'the clock over the art %s' "$_cl")" ;;
        theme:pointer) pair_row "$(printf 'pointer %s' "${POINTER:-default}")" "$(tl 'pointer %s' "${POINTER:-default}")" ;;
        theme:*) pair_row "$(printf '%s' "${THEME:-none}")" "$(tl 'theme %s' "${THEME:-none}")" ;;
        wifi:connect|wifi:hidden) _c=$(wifi_profiles | jq -r 'if type == "array" then .[] | select(.connected and .mutable) | .id else empty end') || _c=''
            if [ -n "$_c" ]; then pair_row "$(printf 'connect %s' "$_c")" "$(tl 'wifi connection restored')"
            elif wifi_is_ref "$_arg"; then pair_row "$(printf 'disconnect %s' "$_arg")" "$(tl 'wifi disconnected')"; fi ;;
        wifi:disconnect) pair_row "$(printf 'connect %s' "$_arg")" "$(tl 'wifi connection restored')" ;;
        wifi:power) case $(wifi_radio) in on) pair_row 'power on' "$(tl 'wi-fi on')" ;; off) pair_row 'power off' "$(tl 'wi-fi off')" ;; esac ;;
        printers:default) _pd=$(printer_status_now | jq -r '.default // empty'); [ -z "$_pd" ] || [ "$_pd" = "$_arg" ] || pair_row "$(printf 'default %s' "$_pd")" "$(tl 'previous default printer restored')" ;;
        printers:pause|printers:resume)
            _pe=$(printer_status_now | jq -r --arg n "$_arg" '.queues[] | select(.name == $n) | .enabled')
            case $_a:$_pe in pause:true) pair_row "$(printf 'resume %s' "$_arg")" "$(tl 'printer enabled')" ;; resume:false) pair_row "$(printf 'pause %s' "$_arg")" "$(tl 'printer paused')" ;; esac ;;
        printers:option)   # the preference it had, as CUPS keeps it for this account
            _ps=${_arg#* setting=}; _ps=${_ps%% *}
            printer_py options "${_arg%% *}" 2>/dev/null | jq -r --arg again "$(tl 'again')" --arg n "${_arg%% *}" --arg s "$_ps" --arg v "${_arg##* value=}" \
                '.settings[] | select(.setting == $s and .now != $v and .now != "") | .now as $now
                 | "option \($n) setting=\($s) value=\($now)\t\(.label) \((.values | map(select(.sent == $now))[0].shown) // $now) \($again)"' 2>/dev/null || : ;;
        bluetooth:connect|bluetooth:disconnect)   # the row says the device's name, never its id
            bt_targets > "$TMP/bt.undo" 2>/dev/null || echo '{}' > "$TMP/bt.undo"
            _btn=$(jq -r --arg id "$_arg" '[.devices[]? | select(.id == $id) | .name | gsub("[\u0000-\u001f\u007f]"; " ")][0] // empty' "$TMP/bt.undo" 2>/dev/null) || _btn=''
            [ -n "$_btn" ] || _btn=$(tl 'a bluetooth device')
            if [ "$_a" = disconnect ]; then pair_row "$(printf 'connect %s' "$_arg")" "$(tl '%s connected' "$_btn")"
            else jq -e --arg id "$_arg" 'any(.devices[]?; .id == $id and .connected)' "$TMP/bt.undo" >/dev/null 2>&1 \
                || pair_row "$(printf 'disconnect %s' "$_arg")" "$(tl '%s disconnected' "$_btn")"; fi ;;   # connected already: no inverse
        bluetooth:power) if [ "${_arg%% *}" = off ]; then pair_row "$(printf 'power on adapter=%s' "${_arg##* adapter=}")" "$(tl 'bluetooth on')"; else pair_row "$(printf 'power off adapter=%s' "${_arg##* adapter=}")" "$(tl 'bluetooth off')"; fi ;;
        power:battery-warning|power:battery-shutdown) _bk=${_a#battery-}; _bn=$(bat_state "$_bk"); [ "$_bn" = "$_arg" ] || pair_row "$(printf '%s %s' "$_a" "$_bn")" "$(bat_said "$_bk" "$_bn")" ;;   # already as asked: no inverse
        notifications:do-not-disturb) _nd=off; ! notify_dnd || _nd=on; [ "$_nd" = "$_arg" ] || pair_row "$(printf 'do-not-disturb %s' "$_nd")" "$(tl 'do not disturb %s' "$_nd")" ;;   # already as asked: no inverse
        storage:connect|storage:disconnect|storage:forget|storage:login|storage:restore)   # the share put back whole: saved or not, at login or not, connected or not
            netdrive_parse "${_arg%% *}" > "$TMP/netdrive.inv" || return 0   # the gate's address: one word, its user inside
            _ir=$(netdrive_find "$(jq -r .key "$TMP/netdrive.inv")"); _ip=''; _iu=''; _il=''
            if [ -n "$_ir" ]; then printf '%s\n' "$_ir" > "$TMP/netdrive.irow"; IFS="$US" read -r _iad _in _ip _iu _il _ < "$TMP/netdrive.irow" || :
            else _iad=$(jq -r .address "$TMP/netdrive.inv"); _in=$(jq -r .name "$TMP/netdrive.inv"); fi
            case $_il in login) _is=login ;; -) _is=yes ;; *) _is=no ;; esac
            _ic=no; [ -z "$_ip" ] || _ic=yes
            _if=''; [ "$_a" != forget ] || _if=' record=forget'   # a forget's undo reads the record it wrote
            pair_row "$(printf 'restore %s saved=%s connected=%s%s' "$(netdrive_target "$_iad" "$_iu")" "$_is" "$_ic" "$_if")" "$(tl '%s as it was' "$_in")" ;;
        storage:unlock) pair_row "$(printf 'lock %s' "$_arg")" "$(tl 'the volume locked')" ;;
        storage:mount|storage:unmount) storage_list > "$TMP/storage.l"; _im=$(storage_find fs "$_arg" | cut -d "$US" -f5)
            case $_a:$_im in mount:) pair_row "$(printf 'unmount %s' "$_arg")" "$(tl '%s unmounted' "$_arg")" ;; unmount:?*) pair_row "$(printf 'mount %s' "$_arg")" "$(tl '%s mounted' "$_arg")" ;; esac ;;
        reminders:done|reminders:delete) _rl=$(rem_find "$_arg"); [ -z "$_rl" ] || pair_row "$(printf 'restore %s' "$(printf '%s' "$_rl" | cut -f2)")" "$(tl 'reminder %s' "$(printf '%s' "$_rl" | cut -f3)")" ;;   # by its uid, not by name
    esac
}
panel_step() {   # panel_step SECTION ACTION [ARG] -> panel_act's line; a step done is remembered as recent, its inverse kept for undo
    if [ -n "${PANEL_INV_READ:-}" ]; then _inv=$PANEL_INV; else _inv=$(panel_inverse "$@"); fi   # read once by a host's call
    rm -f "$TMP/no-undo" "$TMP/network.undo" "$TMP/sound.undo" "$TMP/screen.undo" "$TMP/screen.trial"
    if panel_act "$@"; then
        [ "$1" != undo ] || return 0
        if [ -s "$TMP/network.undo" ]; then _inv="restore $(cat "$TMP/network.undo")$TAB network settings restored"; fi
        if [ -s "$TMP/sound.undo" ]; then _inv="restore $(cat "$TMP/sound.undo")$TAB$1 restored"; fi
        if [ -s "$TMP/screen.undo" ]; then _inv="restore $(jq -r '.arguments.receipt // empty' "$TMP/screen.undo")$TAB display restored"; fi
        [ ! -e "$TMP/no-undo" ] || _inv=''
        [ "${PANEL_JOURNAL:-}" != off ] || return 0   # a host's step: no recent pick, no journal
        case $2 in show|all|pick|chat|more|save|close|focus) ;; *) panel_recent_add "$1" "$(printf '%s' "$2${3:+ $3}${4:+ $4}${5:+ $5}" | sed 's/ *$//')" ;; esac
        [ -z "$_inv" ] || { printf '%s\t%s\n' "$1" "$_inv" >> "$TMP/group"; } 2>/dev/null || {
            echo "$(tl 'the action completed, but its undo could not be recorded')" >&2; return 1;
        }
        return 0
    fi
    return 1
}
bat_dir() { for b in "$BAR_SYS"/class/power_supply/*; do [ -f "$b/capacity" ] && bat_own "$b" && { echo "$b"; return; }; done; }
bat_num() { cat "$(bat_dir)/$1" 2>/dev/null || :; }
bat_left() {   # -> "H:MM left" or "H:MM to full"; nothing when it cannot tell
    if [ "$OS" = Darwin ]; then
        mac_battery | awk -F '\t' -v f="$(tl '%s to full' '#')" -v l="$(tl '%s left' '#')" '$3 != "" {x = ($2 == "charging") ? f : ($2 == "discharging") ? l : ""; if (x != "") {sub("#", $3, x); print x}}'
        return
    fi
    _d=$(bat_dir); [ -n "$_d" ] || return 0
    _now=$(bat_num energy_now); _full=$(bat_num energy_full); _rate=$(bat_num power_now)
    [ -n "$_now" ] || { _now=$(bat_num charge_now); _full=$(bat_num charge_full); _rate=$(bat_num current_now); }
    [ -n "$_now" ] && [ -n "$_rate" ] && [ "$_rate" -gt 0 ] 2>/dev/null || return 0
    case $(bat_num status) in
        Discharging) _m=$(( _now * 60 / _rate )); echo "$(tl '%d:%02d left' $((_m / 60)) $((_m % 60)))" ;;
        Charging) [ -n "$_full" ] && [ "$_full" -gt "$_now" ] || return 0; _m=$(( (_full - _now) * 60 / _rate )); echo "$(tl '%d:%02d to full' $((_m / 60)) $((_m % 60)))" ;;
    esac
}
time_pref() {   # KEY DEFAULT -> the config value, never sourced
    _pref=$(awk -F= -v k="$1" '$1 == k {v=substr($0,index($0,"=")+1)} END {print v}' "$CONFIG" 2>/dev/null) || _pref=''
    case $1:$_pref in CLOCK_FORMAT:12|CLOCK_FORMAT:24|WEEK_START:sunday|WEEK_START:monday) printf '%s' "$_pref" ;; *) printf '%s' "$2" ;; esac
}
clock_text() { if [ "$(time_pref CLOCK_FORMAT "${CLOCK_FORMAT:-24}")" = 12 ]; then date '+%I:%M %p' | sed 's/^0//'; else date '+%H:%M'; fi; }
time_zone() {
    _zone=$(readlink "$ROOT/etc/localtime" 2>/dev/null || :)
    case $_zone in */zoneinfo/*) printf '%s\n' "${_zone#*/zoneinfo/}" ;; *) if command -v timedatectl >/dev/null 2>&1; then timedatectl show -p Timezone --value 2>/dev/null || date +%Z; else date +%Z; fi ;; esac
}
time_zone_valid() {
    case $1 in ''|/*|*..*|*[!A-Za-z0-9_+/-]*) return 1 ;; esac
    [ -f "$ROOT/usr/share/zoneinfo/$1" ] && [ "$(head -c 4 "$ROOT/usr/share/zoneinfo/$1")" = TZif ]
}
time_valid() {
    case $1:$2 in format:12|format:24|week:sunday|week:monday) return 0 ;; zone:*) [ "$OS" != Darwin ] && time_zone_valid "$2" ;; auto:on|auto:off) [ "$OS" != Darwin ] ;;
        date:*|time:*) [ "$OS" != Darwin ] && time_when "$1" "$2" >/dev/null ;; *) return 1 ;; esac
}
time_when() {   # time_when date|time VALUE -> the stamp a setter takes, or why not (exit 1): the time in the clock's 12 or 24 hours
    _twf=$(time_pref CLOCK_FORMAT 24); _tws=0
    _tw=$(python3 -I "$REPO/lib/clock.py" when "$1" "$2" "$_twf" 2>/dev/null) || _tws=$?
    [ -n "$_tw" ] || [ "$_tws" != 0 ] || _tws=2   # no stamp is no time to set: the clock is never set to nothing
    case $_tws:$1:$_twf in
        0:*) printf '%s\n' "$_tw" ;;
        3:date:*) echo "$(tl 'no such date: %s' "$2")"; return 1 ;;
        3:time:*) echo "$(tl 'no such time: %s' "$2")"; return 1 ;;
        *:date:*) echo "$(tl 'type the date as %s' "$(date +%Y-%m-%d)")"; return 1 ;;
        *:time:12) echo "$(tl 'type the time as %s' '2:05 pm')"; return 1 ;;
        *) echo "$(tl 'type the time as %s' '14:05')"; return 1 ;;
    esac
}
time_auto_services='chronyd ntpd openntpd isc-ntpd'   # the runit services that keep the clock synced, as Void names them
time_auto_now() {   # -> on | off | none: the machine sets its own time (timedatectl's NTP, or a sync service runit runs), or has no way to
    if [ "$(init_shape)" = systemd ] && command -v timedatectl >/dev/null 2>&1; then
        case $(timedatectl show -p CanNTP --value 2>/dev/null):$(timedatectl show -p NTP --value 2>/dev/null) in
            yes:yes) echo on ;; yes:*) echo off ;; *) echo none ;;   # CanNTP no: no sync service is installed
        esac; return
    fi
    if [ "$(init_shape)" = runit ]; then
        _tan=none
        for _tas in $time_auto_services; do
            [ ! -e "$ROOT/var/service/$_tas" ] || { echo on; return; }
            [ ! -d "$ROOT/etc/sv/$_tas" ] || _tan=off
        done
        echo "$_tan"; return
    fi
    echo none
}
time_auto_set() {   # time_auto_set on|off -- the native sync turned on (it syncs again as it starts) or off, as root
    if [ "$(init_shape)" = systemd ] && command -v timedatectl >/dev/null 2>&1; then
        if [ "$1" = on ]; then root_do timedatectl set-ntp true; else root_do timedatectl set-ntp false; fi; return
    fi
    # runit: off keeps the name of each service it takes down, so on brings back those and no other, each linked to its
    # own folder (a link off found relative, ../../etc/sv/NAME, is kept by its name all the same)
    _tar=$STATE_DIR/time-services
    if [ "$1" = on ]; then
        _tad=''
        [ ! -f "$_tar" ] || while IFS=$TAB read -r _tas _; do   # beside the name, what an older off wrote: not read
            case " $time_auto_services " in *" $_tas "*) ;; *) continue ;; esac
            [ -d "$ROOT/etc/sv/$_tas" ] || continue
            time_auto_link "$_tas" "$ROOT/etc/sv/$_tas" || return 1; _tad=1
        done < "$_tar"
        rm -f "$_tar"
        [ -z "$_tad" ] || return 0
        for _tas in $time_auto_services; do   # nothing kept: the first one installed
            [ -d "$ROOT/etc/sv/$_tas" ] || continue
            time_auto_link "$_tas" "$ROOT/etc/sv/$_tas"; return
        done
        return 1
    fi
    _tak=''
    for _tas in $time_auto_services; do
        [ -e "$ROOT/var/service/$_tas" ] || [ -L "$ROOT/var/service/$_tas" ] || continue
        _tak="$_tak$_tas$TAB$ROOT/etc/sv/$_tas$NL"
        root_do sv down "$ROOT/var/service/$_tas" >/dev/null 2>&1 || :
        root_do rm -f "$ROOT/var/service/$_tas" || return 1
    done
    [ -z "$_tak" ] || { mkdir_private "$STATE_DIR" && printf '%s' "$_tak" > "$_tar.new" && mv -f "$_tar.new" "$_tar"; } || :
}
time_auto_link() {   # time_auto_link NAME TARGET -- the runit service NAME on, its link to TARGET, as root
    root_do mkdir -p "$ROOT/var/service" || return 1
    [ -e "$ROOT/var/service/$1" ] || root_do ln -s "$2" "$ROOT/var/service/$1" || return 1
    root_do sv up "$ROOT/var/service/$1" >/dev/null 2>&1 || :   # runit starts a new link by itself too
}
time_set_now() {   # time_set_now STAMP -- the system clock and the hardware clock set to STAMP (YYYY-MM-DD HH:MM:SS), as root
    if [ "$(init_shape)" = systemd ] && command -v timedatectl >/dev/null 2>&1; then root_do timedatectl set-time "$1"; return; fi   # it writes the hardware clock too
    root_do date -s "$1" >/dev/null || return 1
    ! command -v hwclock >/dev/null 2>&1 || root_do hwclock -w >/dev/null 2>&1 || :   # the next boot keeps it; a machine with no RTC has none
}
time_auto_said() { case $1 in on) tl 'the time is set automatically' ;; *) tl 'the time is set by hand' ;; esac; echo; }
clock_set_rows() {   # the time rows: automatic time, a switch; the date and the time, typed where it is off or cannot sync, shown while it is on
    _csa=$(time_auto_now)
    case $_csa in
        on) printf -- '-\t%s\tauto off\t||||auto\n' "$(tl 'automatic time')" ;;
        off) printf -- '-\t%s\tauto on\t||||auto\n' "$(tl 'automatic time')" ;;
        *) printf -- '-\t%s\tshow\t|%s|||auto\n' "$(tl 'automatic time')" "$(tl 'no time sync here')" ;;
    esac
    if [ "$_csa" = on ]; then printf -- '-\t%s\tshow\t|%s|||date\n-\t%s\tshow\t|%s|||time\n' "$(tl 'date')" "$(date +%Y-%m-%d)" "$(tl 'time')" "$(clock_text)"
    else printf -- '-\t%s\tdate\t|%s|||date\n-\t%s\ttime\t|%s|||time\n' "$(tl 'date')" "$(date +%Y-%m-%d)" "$(tl 'time')" "$(clock_text)"; fi
}
time_sync_state() { panel_cache time_sync 60 time_sync_probe; }   # once a minute: a probe can wait on the network
time_sync() {   # -> the clock's sync in words, in the language now: the cache keeps a code, so a language change never reads another's words
    case $(time_sync_state) in
        synced) tl 'clock synced' ;;
        unsynced) tl 'clock not synced' ;;
        synced-chrony) tl 'clock synced by chrony' ;;
        unsynced-chrony) tl 'clock not synced by chrony' ;;
        synced-ntpd) tl 'clock synced by ntpd' ;;
        unsynced-ntpd) tl 'clock not synced by ntpd' ;;
        *) tl 'clock sync is not reported' ;;
    esac
    echo
}
time_sync_probe() {   # -> synced, unsynced, synced-chrony, unsynced-chrony, synced-ntpd, unsynced-ntpd or unknown
    if command -v timedatectl >/dev/null 2>&1; then
        _sync=$(timedatectl show -p NTPSynchronized --value 2>/dev/null || :)
        case $_sync in yes) echo synced; return ;; no) echo unsynced; return ;; esac
    fi
    if command -v chronyc >/dev/null 2>&1; then
        _sync=$(LC_ALL=C chronyc -n tracking 2>/dev/null || :)   # -n: no name lookup of the reference server, which can hang 5 s
        if printf '%s\n' "$_sync" | grep -q '^Leap status'; then
            if printf '%s\n' "$_sync" | grep -qE '^Leap status *: Normal'; then echo synced-chrony; else echo unsynced-chrony; fi; return
        fi
    fi
    if command -v ntpctl >/dev/null 2>&1; then
        _sync=$(LC_ALL=C ntpctl -s status 2>/dev/null || :)
        case $_sync in *'clock synced'*) echo synced-ntpd; return ;; *'clock unsynced'*) echo unsynced-ntpd; return ;; esac
    fi
    if command -v ntpq >/dev/null 2>&1; then
        _sync=$(LC_ALL=C ntpq -pn 2>/dev/null || :)
        if printf '%s\n' "$_sync" | grep -q '^\*'; then echo synced-ntpd; return; fi
        [ -z "$_sync" ] || { echo unsynced-ntpd; return; }
    fi
    echo unknown
}
time_sync_short() {   # -> "synced", "not synced", or nothing where no clock service says: the clock page's state in a word
    case $(time_sync_state) in
        unknown) ;;
        synced*) tl synced; echo ;;
        *) tl 'not synced'; echo ;;
    esac
}
time_setting() {
    case $1 in date|time) [ "$OS" = Darwin ] || { _tst=$(time_when "$1" "$2") || { echo "$_tst"; return 1; }; } ;; esac   # a typed date or time: why not, in words
    time_valid "$1" "$2" || { echo "$(tl 'invalid time %s: %s' "$1" "$2")"; return 1; }
    if [ "$MODE" = dry ]; then echo "$(tl 'would set time %s %s' "$1" "$2")"; return; fi
    case $1 in
        format) config_set CLOCK_FORMAT "$2" ;;
        week) config_set WEEK_START "$2" ;;
        zone)
            root_can || { echo "$(tl 'changing the time zone needs system permission: run spark-shell desktop time zone at a terminal')"; return 1; }
            if [ "$(init_shape)" = systemd ] && command -v timedatectl >/dev/null 2>&1; then
                root_do timedatectl set-timezone "$2" || return 1
            else root_do ln -sfn "$ROOT/usr/share/zoneinfo/$2" "$ROOT/etc/localtime" || return 1; fi ;;
        auto)
            [ "$(time_auto_now)" != none ] || { echo "$(tl 'this machine has no way to sync its clock')"; return 1; }
            root_can || { echo "$(tl 'setting the time needs system permission: run spark-shell desktop time at a terminal')"; return 1; }
            time_auto_set "$2" || return 1
            panel_forget time_sync; bar_redraw; time_auto_said "$2"; return 0 ;;
        date|time)
            [ "$(time_auto_now)" != on ] || { echo "$(tl 'turn off "set automatically" first')"; return 1; }
            root_can || { echo "$(tl 'setting the time needs system permission: run spark-shell desktop time at a terminal')"; return 1; }
            time_set_now "$_tst" || return 1
            bar_redraw; echo "$(tl 'time set to %s' "$_tst")"; return 0 ;;
    esac
    bar_redraw
    echo "time $1 $2"
}
layout_time() {
    case ${1:-} in
        '') printf 'zone %s\nformat %s\nweek %s\n%s\n' "$(time_zone)" "$(time_pref CLOCK_FORMAT 24)" "$(time_pref WEEK_START sunday)" "$(time_sync)"
            [ "$OS" = Darwin ] || printf 'auto %s\n' "$(time_auto_now)" ;;
        format|week|zone|auto|date|time)
            [ "$#" = 2 ] || refuse "$(tl 'time %s takes one value' "$1")"
            case $1 in date|time) [ "$OS" = Darwin ] || { _ltw=$(time_when "$1" "$2") || refuse "$_ltw"; } ;; esac
            time_valid "$1" "$2" || refuse "$(tl 'invalid time %s: %s' "$1" "$2")"
            if [ "$MODE" != dry ] && [ "$YES" != 1 ]; then case $1 in
                zone) step_yes "change the system time zone to $2" || refuse "time zone unchanged (use --yes to confirm)" ;;
                auto|date|time) step_yes "set the system clock: $1 $2" || refuse "time unchanged (use --yes to confirm)" ;;
            esac; fi
            time_setting "$1" "$2" ;;
        *) refuse "$(tl 'time takes format, week, zone, auto, date or time')" ;;
    esac
}

cal_rows() {   # cal_rows [MARK UNMARK] -> this month, 28 cells wide, today between MARK and UNMARK (awk: no cal, no GNU date needed)
    date '+%Y %m %d' | awk -v start="$(time_pref WEEK_START sunday)" -v mark="${1:-}" -v unmark="${2:-}" '{
        y = $1; m = $2 + 0; d = $3 + 0
        split("31 28 31 30 31 30 31 31 30 31 30 31", dim, " "); if ((y % 4 == 0 && y % 100 != 0) || y % 400 == 0) dim[2] = 29
        mm = m; yy = y; if (mm < 3) { mm += 12; yy-- }; k = yy % 100; j = int(yy / 100)
        h = (1 + int(13 * (mm + 1) / 5) + k + int(k / 4) + int(j / 4) + 5 * j) % 7; w = (h + 6) % 7
        split("January February March April May June July August September October November December", mon, " ")
        title = mon[m] " " y; pad = ""; for (i = 0; i < int((28 - length(title)) / 2); i++) pad = pad " "
        print pad title; if (start == "monday") {print " Mo  Tu  We  Th  Fr  Sa  Su"; w = (w + 6) % 7} else print " Su  Mo  Tu  We  Th  Fr  Sa"
        line = ""; for (i = 0; i < w; i++) line = line "    "
        for (day = 1; day <= dim[m]; day++) {
            cell = sprintf(" %2d ", day); if (day == d) cell = mark cell unmark
            line = line cell; w++; if (w == 7) { print line; line = ""; w = 0 } }
        if (line != "") print line }'
}
clock_digit() {   # clock_digit D -> five rows of a figure six cells wide in full blocks (D is 0-9; : is two cells wide)
    case $1 in
        0) printf '%s\n' '###' '# #' '# #' '# #' '###' ;;
        1) printf '%s\n' '  #' ' ##' '  #' '  #' '  #' ;;
        2) printf '%s\n' '###' '  #' '###' '#  ' '###' ;;
        3) printf '%s\n' '###' '  #' '###' '  #' '###' ;;
        4) printf '%s\n' '# #' '# #' '###' '  #' '  #' ;;
        5) printf '%s\n' '###' '#  ' '###' '  #' '###' ;;
        6) printf '%s\n' '###' '#  ' '###' '# #' '###' ;;
        7) printf '%s\n' '###' '  #' '  #' '  #' '  #' ;;
        8) printf '%s\n' '###' '# #' '###' '# #' '###' ;;
        9) printf '%s\n' '###' '# #' '###' '  #' '###' ;;
        :) printf '%s\n' ' ' '#' ' ' '#' ' ' ;;
    esac | sed "s/ /  /g; s/#/$BAR_FULL$BAR_FULL/g"
}
clock_rows() {   # -> the time, five rows tall and 34 cells wide, the figures two cells apart
    _t=$(clock_text | cut -d' ' -f1)
    for _r in 1 2 3 4 5; do
        _line=''; _k=0
        while [ "$_k" -lt ${#_t} ]; do
            _c=$(printf '%s' "$_t" | cut -c$((_k + 1))); _line="$_line${_line:+  }$(clock_digit "$_c" | sed -n "${_r}p")"; _k=$((_k + 1))
        done
        [ "$_r" != 5 ] || [ "$(time_pref CLOCK_FORMAT 24)" != 12 ] || _line="$_line $(date +%p)"
        printf '%s\n' "$_line"
    done
}
clock_view() {   # clock_view [MARK UNMARK] -> the time large on the left, this month on the right: one block, as tall as the month
    clock_rows > "$TMP/clock.time"; cal_rows "${1:-}${1:+$(printf '\033[7m')}" "${2:-}" > "$TMP/clock.month"
    _i=0
    while IFS= read -r _m; do
        _i=$((_i + 1)); _l=''
        [ "$_i" -lt 2 ] || [ "$_i" -gt 6 ] || _l=$(sed -n "$((_i - 1))p" "$TMP/clock.time")   # the time beside the week's names and the first four weeks
        if [ -n "$_l" ]; then printf '%s%s%s      %s\n' "${1:-}" "$_l" "${2:-}" "$_m"; else printf '%34s      %s\n' '' "$_m"; fi
    done < "$TMP/clock.month"
}
look_font_size() { case $FONT in *size=[0-9]*) _lfs=${FONT##*size=}; printf '%s' "${_lfs%%[!0-9]*}" ;; esac; }   # -> the size in FONT

# --- the gate
panel_gate() {   # panel_gate SECTION ACTION [ARG] -> the row's own ARG (exit 0), or why not (exit 1)
    [ "$1:$2" != theme:see-through ] || set -- theme transparency "${3:-}"   # synonym
    case $1:$2 in output:use|microphone:use) SND=${SND:-$(snd_tool)}; if [ "$SND" = alsa ] && _tf=$(al_theirs); then echo "$(tl '%s: spark-shell leaves it to that file' "$(al_theirs_said "$_tf")")"; return 1; fi ;; esac   # your own ALSA file picks the device
    if ! panel_section_ok "$1" || [ "$1" = glance ] || [ "$1" = chat ]; then if [ -n "$1" ]; then echo "$(tl 'no %s here' "$1")"; else echo "$(tl 'a step with no section')"; fi; return 1; fi
    case $1:$2 in
        display:scale|display:mode|display:position|display:place|display:transform|display:screen-on|display:screen-off|display:main|display:vrr|display:hdr|display:mirror)
            screen_action "$2" "${3:-}" check || return 1
            printf '%s\n' "$3"; return 0 ;;
        display:touch)   # DEVICE screen=PORT|auto: its exact id, a connected screen or the compositor's own choice
            _tcd=${3%% *}; _tcs=${3##* screen=}
            touch_id_ok "$_tcd" && [ "$3" = "$_tcd screen=$_tcs" ] || { echo 'display touch takes a device id and screen=PORT or auto'; return 1; }
            touch_devices | cut -f1 | grep -qxF -- "$_tcd" || { echo "$(tl 'no touchscreen or pen has the id %s' "$_tcd")"; return 1; }   # its exact id: a name is the device's own words
            [ "$_tcs" = auto ] || { screen_port_ok "$_tcs" && screen_is_port "$_tcs"; } || { echo "$(tl 'no connected screen on port %s' "$_tcs")"; return 1; }
            printf '%s\n' "$3"; return 0 ;;
        output:restore|microphone:restore|display:restore)
            case ${3:-} in ''|*[!0-9a-f]*) echo "$(tl 'choose an operation receipt')"; return 1 ;; esac
            [ "${#3}" = 64 ] || { echo "$(tl 'choose an operation receipt')"; return 1; }
            echo "$3"; return 0 ;;
        display:keep|display:back)
            provide_person_ok || { echo "$(tl 'display %s needs the person who sees the screen' "$2")"; return 1; }
            _trial_port=${3%% *}; _trial_token=${3#* trial=}
            screen_port_ok "$_trial_port" && [ "${#_trial_token}" = 16 ] || { echo "$(tl 'display %s takes a connected screen and its trial token' "$2")"; return 1; }
            case $_trial_token in *[!0-9a-f]*) echo "$(tl 'invalid display trial token')"; return 1 ;; esac
            printf '%s\n' "$3"; return 0 ;;
        clock:format|clock:week|clock:zone|clock:auto)
            time_valid "$2" "${3:-}" || { echo "$(tl 'invalid time %s' "$2")"; return 1; }
            echo "$3"; return 0 ;;
        clock:date|clock:time)
            [ "$OS" != Darwin ] || { echo "$(tl 'invalid time %s' "$2")"; return 1; }
            time_when "$2" "${3:-}" >/dev/null || { time_when "$2" "${3:-}"; return 1; }
            echo "$3"; return 0 ;;
        mouse:*|touchpad:*|keyboard:repeat-delay|keyboard:repeat-rate|keyboard:caps|keyboard:compose)
            if input_spec "$1" "$2" && input_valid "$input_key" "${3:-}"; then echo "$3"; return 0; fi
            echo "$(tl '%s %s takes %s' "$1" "$2" "$(input_takes "$1" "$2")")"; return 1 ;;
        keyboard:add) case ${3:-} in *' '*|'') ;; *) if printf '%s\n' "$3" | grep -qE "$KB_RE" && kb_known "$3"; then echo "$3"; return 0; fi ;; esac
            echo "$(tl 'keyboard add takes one layout xkb knows: us, br, de, us+intl')"; return 1 ;;
        keyboard:use) case ${3:-} in *' '*|'') ;; *) if printf '%s\n' "$3" | grep -qE "$KB_RE" && kb_known "$3"; then echo "$3"; return 0; fi ;; esac   # the layout pick: any layout xkb lists, one not yours added first
            echo "$(tl '%s %s takes %s' keyboard use LAYOUT)"; return 1 ;;
        keyboard:next) echo ''; return 0 ;;   # the layout after the one in use, of yours
        language:use) echo "${3:-}"; return 0 ;;   # the language pick of time & language; lang_setting names what it refuses
        keyboard:osk) case ${3:-} in on|off) echo "$3"; return 0 ;; *) echo "$(tl 'keyboard osk takes on or off')"; return 1 ;; esac ;;
        keyboard:remove) case " $KEYBOARD " in *" ${3:-?} "*) echo "$3"; return 0 ;; esac; echo "$(tl 'no layout %s to remove' "${3:-?}")"; return 1 ;;
        wired:address|wired:auto|wired:method|wired:dns|wired:restore|wifi:address|wifi:auto|wifi:method|wifi:dns|wifi:restore)
            case $2:${3:-} in restore:wifi-join:*) ;; *)   # network_action holds a join receipt to wifi
                case $1 in wired) _ifs=$(bar_wired) ;; wifi) _ifs=$(bar_wireless) ;; esac
                if [ "$2" = restore ]; then   # the receipt's own interface: a grant for one section never restores another's
                    case ${3:-} in ''|*[!0-9a-f]*) _interface='' ;; *) _interface=$(jq -r '.device // empty' "$STATE_DIR/network/$3.json" 2>/dev/null) || _interface='' ;; esac
                else _selected=${3%% *}; _interface=${_selected#*:}; _interface=${_interface%:*}; fi
                [ -n "$_interface" ] && printf '%s\n' "$_ifs" | grep -qxF -- "$_interface" || {
                    if [ "$2" = restore ]; then echo "$(tl "that receipt's interface is not a %s interface here" "$1")"; else echo "$(tl 'that interface is not here')"; fi; return 1; } ;;
            esac
            network_action "$2" "${3:-}" check "$1" || return 1
            echo "$3"; return 0 ;;
        wifi:power) case ${3:-} in on|off) echo "$3"; return 0 ;; *) echo "$(tl 'wifi power: on or off')"; return 1 ;; esac ;;
        wifi:connect|wifi:forget|wifi:disconnect)
            if wifi_is_ref "${3:-}"; then
                if wifi_profile_selected "$3" | jq -e --arg id "$3" --arg action "$2" '.id == $id and .kind != "interface" and ($action == "connect" or .kind != "access-point")' >/dev/null; then printf '%s\n' "$3"; return 0; fi
                echo "$(tl 'the selected Wi-Fi profile changed; refresh the networks')"; return 1
            fi
            echo "$(tl 'select the exact network or saved profile from the current networks')"; return 1 ;;
        wifi:hidden)
            printf '%s' "${3:-}" | jq -e 'keys == ["device","name","security"]
                and (.device | type == "string" and test("^wifi-device:[0-9a-f]{32}:[0-9a-f]{64}$"))
                and (.name | type == "string" and utf8bytelength > 0 and utf8bytelength <= 32 and (test("[\u0000-\u001f\u007f]") | not))
                and (.security == "open" or .security == "wpa2" or .security == "wpa3")' >/dev/null 2>&1 \
                || { echo "$(tl 'a hidden network needs an exact interface, a 1 to 32 byte name and explicit open, WPA2 or WPA3 security')"; return 1; }
            _device=$(printf '%s' "$3" | jq -r .device)
            wifi_profile_selected "$_device" | jq -e '.mutable and .kind == "interface"' >/dev/null \
                || { echo "$(tl 'the selected Wi-Fi interface changed; refresh the networks')"; return 1; }
            echo "$3"; return 0 ;;
        spark:chat|undo:all|about:open|about:site) echo ''; return 0 ;;
        media:player) printf '%s\n' "${3:-}"; return 0 ;;   # a player by its name (v0.176): media_act holds it to the players that run
        system:*) system_gate "$2" "${3:-}"; return ;;
        layout:save) [ -n "$3" ] && { echo "$3"; return 0; }; echo "$(tl 'layout: save takes a name')"; return 1 ;;
        layout:add) _n=$(jq -r '.suggested // [] | .[]' "$LAYOUT_LAST" 2>/dev/null | awk -v w="$(panel_lower "$3")" 'tolower($0) == w && !d {print; d = 1}'); [ -n "$_n" ] && { echo "$_n"; return 0; }; echo "$(tl 'layout: %s was not suggested for the last layout' "$3")"; return 1 ;;
        apps:open) panel_apps_read "$TMP/apps.gate"   # the step opens from this list too: one read
            _n=$(panel_apps_names < "$TMP/apps.gate" | awk -v w="$(panel_lower "$3")" 'tolower($0) == w && !d {print; d = 1}'); [ -n "$_n" ] && { echo "$_n"; return 0; }
            rm -f "$TMP/apps.gate"; echo "$(tl 'apps: no app named %s here' "$3")"; return 1 ;;
        layout:open) _n=$(layout_name_of "$3"); if [ -n "$_n" ] && layout_kept_file "$_n" >/dev/null; then echo "$_n"; return 0; fi; echo "$(tl 'layout: no saved layout named %s' "$3")"; return 1 ;;
        layout:new) [ -n "$3" ] && { echo "$3"; return 0; }; echo "$(tl 'layout: new takes the words for it')"; return 1 ;;
        apps:pick|apps:terminal) echo ''; return 0 ;;
        window:move) _n=$(win_named "${3%% *}") || { echo "$(tl 'that window is no longer open')"; return 1; }; case ${3##* to=} in [1-9]|[1-9][0-9]) ;; *) echo "$(tl 'a workspace is a number, 1 to 99')"; return 1 ;; esac; echo "$_n to=${3##* to=}"; return 0 ;;
        window:place) _n=$(win_named "${3%% *}") || { echo "$(tl 'that window is no longer open')"; return 1; }; case ${3##* how=} in tiled|floating|full|left|right|up|down|min) ;; *) echo "$(tl 'place takes tiled, floating, full, left, right, up, down or min')"; return 1 ;; esac; echo "$_n how=${3##* how=}"; return 0 ;;
        window:restore) case ${3%% *}:${3##* now=} in split:split|split:tabs|split:stacked|tabs:split|tabs:tabs|tabs:stacked|stacked:split|stacked:tabs|stacked:stacked) echo "$3"; return 0 ;; esac; echo "$(tl 'restore takes split, tabs or stacked')"; return 1 ;;
        scanners:photo) case ${3:-} in *' format='*)   # the photo's row, and its format: lib/scanners.py takes jpeg or png alone
            _scg=$(panel_gate scanners photo "${3% format=*}") || { echo "$_scg"; return 1; }; echo "$_scg format=${3##* format=}"; return 0 ;; esac ;;
        window:capture) case ${3%% *} in screen|area|window) ;; *) echo "$(tl 'capture takes screen, area or window')"; return 1 ;; esac
            case $3 in *' name='*) _n=$(win_named "${3##* name=}") || { echo "$(tl 'that window is no longer open')"; return 1; }; echo "${3%% *} name=$_n" ;; *) echo "${3%% *}" ;; esac; return 0 ;;
        layout:restore) _n=$(layout_name_of "${3:-}"); [ -n "$_n" ] && { echo "$_n"; return 0; }; echo "$(tl 'layout: restore takes the name')"; return 1 ;;
        window:end|window:force) _n=$(win_named "${3:-}") || { echo "$(tl 'that window is no longer open')"; return 1; }; win_end_gate "$2" "$_n"; return ;;
        window:close|window:focus|apps:close|apps:focus) if _n=$(win_named "${3:-}"); then echo "$_n"; return 0; fi; echo "$(tl 'window: no unique window named %s is open; select it in Workspace' "${3:-?}")"; return 1 ;;
        output:volume|microphone:volume) case $3 in [0-9]|[1-9][0-9]|100) snd_settable "$1" || return 1; echo "$3"; return 0 ;; *) echo "$(tl '%s: level takes 0 to 100' "$1")"; return 1 ;; esac ;;
        output:adjust|microphone:adjust) case $3 in [0-9]|[1-9][0-9]|100|-[0-9]|-[1-9][0-9]|-100) snd_settable "$1" || return 1; echo "$3"; return 0 ;; *) echo "$(tl '%s: adjust takes a whole number of percentage points, -100 to 100' "$1")"; return 1 ;; esac ;;
        output:mute|output:unmute|microphone:mute|microphone:unmute) snd_settable "$1" || return 1; echo ''; return 0 ;;   # the step sets, never toggles: mute when muted is a receipt
        theme:picture) _lpy=$(look_picks "${3:-}") || { echo "theme: $_lpy"; return 1; }; look_picks "${3:-}"   # the picture's path, then the picks the words asked for
            _pp=$(wall_picture_ok "$_lpr") || { echo "$_pp"; return 1; }
            echo "$_pp${_lp_face:+ face=$_lp_face}${_lp_family:+ family=$_lp_family}${_lp_animation:+ animation=$_lp_animation}"; return 0 ;;
        theme:wallpaper-picture) _pp=$(wall_picture_ok "${3:-}") && { echo "$_pp"; return 0; }; echo "$_pp"; return 1 ;;
        theme:wallpaper) case ${3:-} in default) echo default; return 0 ;; esac; ! wall_shipped "${3:-}" || { echo "$3"; return 0; } ;;   # else the wallpaper list below
        theme:wallpaper-color) wall_hex "${3:-}" >/dev/null && { echo "$3"; return 0; }; echo "theme: a color is a name ($(printf '%s' "$WALL_NAMES" | sed 's/ /, /g')) or #rrggbb"; return 1 ;;
        theme:text|theme:font) case ${3:-} in bigger|smaller|theme|[6-9]|[1-3][0-9]|40) echo "$3"; return 0 ;; *) echo "$(tl 'theme: text takes bigger or smaller, or a size from 6 to 40')"; return 1 ;; esac ;;
        theme:transparency) case ${3%\%} in more|less|[0-9]|[1-4][0-9]|50) echo "${3%\%}"; return 0 ;; *) echo "$(tl 'theme: transparency takes more or less, or a percent from 0 to 50')"; return 1 ;; esac ;;
        theme:preview) case "|$(theme_enum)|off|" in *"|${3:-}|"*) echo "$3"; return 0 ;; esac; echo "$(tl "theme: preview takes a palette's name, or off")"; return 1 ;;
        theme:saver|display:saver) _p=$(saver_problem "${3:-}"); [ -z "$_p" ] && { echo "$3"; return 0; }; echo "$1: $_p"; return 1 ;;
        theme:family) case " $GLYPH_FAMILIES " in *" ${3:-none} "*) echo "$3"; return 0 ;; *) echo "$(tl 'theme: family takes stone, star or banner')"; return 1 ;; esac ;;
        theme:face) case " $FONT_FACES " in *" ${3:-none} "*) echo "$3"; return 0 ;; *) echo "$(tl 'theme: face takes neon, argon, xenon, radon or krypton')"; return 1 ;; esac ;;
        theme:online) case ${3:-} in on|off) echo "$3"; return 0 ;; *) echo "$(tl 'theme: online takes on or off')"; return 1 ;; esac ;;
        theme:motion) case ${3:-} in on|off) echo "$3"; return 0 ;; *) echo "$(tl 'theme: motion takes on or off')"; return 1 ;; esac ;;
        theme:animation) case " next back none theme $ANIMATION_NAMES " in *" ${3:-} "*) echo "$3"; return 0 ;; *) echo "$(tl 'theme: animation takes none, %s, next or back' "$(printf '%s' "$ANIMATION_NAMES" | sed 's/ /, /g')")"; return 1 ;; esac ;;
        theme:save) [ -n "$3" ] && { echo "$3"; return 0; }; echo "$(tl 'theme: save takes a name')"; return 1 ;;
        theme:delete) case $(theme_kind "${3:-}") in saved|look) [ "$3" != "${THEME:-}" ] && { echo "$3"; return 0; }; echo "$(tl 'theme: %s is the theme in use' "$3")"; return 1 ;; *) echo "$(tl 'theme: no saved theme named %s' "${3:-?}")"; return 1 ;; esac ;;
        theme:restore) [ -n "${3:-}" ] && { echo "$3"; return 0; }; echo "$(tl 'theme: restore takes the name')"; return 1 ;;
        theme:color|theme:colors|theme:pointer|theme:clock|theme:pair|theme:portrait|theme:panel|theme:loop|theme:reel|theme:export|theme:install) [ -n "${3:-}" ] && { echo "$3"; return 0; }; echo "$(tl 'theme: %s takes a word' "$2")"; return 1 ;;
        theme:rename) [ "$(theme_kind "${3%% *}")" = saved ] && { echo "$3"; return 0; }; echo "$(tl 'theme: no theme of yours named %s' "${3%% *}")"; return 1 ;;
        theme:duplicate) case $(theme_kind "${3%% *}") in ''|none) echo "$(tl 'theme: no theme named %s' "${3%% *}")"; return 1 ;; *) echo "$3"; return 0 ;; esac ;;
        theme:back) [ -s "$(kept_hist theme)" ] && { echo ''; return 0; }; echo "$(tl 'theme: no look before this one')"; return 1 ;;
        theme:words) case $3 in *[!a-z0-9=\ -]*) echo "$WORDS_TAKE"; return 1 ;; [a-z]*' accent='[a-z]*' warmth='[a-z]*' contrast='[a-z]*' light='[a-z]*|[a-z]*' accent='[a-z]*' warmth='[a-z]*' contrast='[a-z]*' light='[a-z]*' name='*) echo "$3"; return 0 ;; *) echo "$(tl 'theme: words take a hue, then accent, warmth, contrast and light')"; return 1 ;; esac ;;
        layout:delete) { layout_kept_file "${3:-}" >/dev/null || kept_names layout | grep -qxF -- "${3:-}"; } && { echo "$3"; return 0; }; echo "$(tl 'layout: no saved or recent layout named %s' "${3:-?}")"; return 1 ;;
        layout:rename) _ro=${3%% *}; layout_kept_file "$_ro" >/dev/null && { echo "$3"; return 0; }; echo "$(tl 'layout: no saved or recent layout named %s' "${_ro:-?}")"; return 1 ;;
        layout:back) [ -s "$(kept_hist layout)" ] && { echo ''; return 0; }; echo "$(tl 'layout: no layout before this one')"; return 1 ;;
        theme:alpha) case $3 in 1|1.0|0|0.[0-9]|0.[0-9][0-9]) echo "$3"; return 0 ;; *) echo "$(tl 'theme: alpha takes 0 to 1')"; return 1 ;; esac ;;
        output:use|microphone:use)
            _choice=$(snd_choice "$1" "${3:-}") && { printf '%s' "$_choice" | jq -r .ref; return 0; }
            if [ "$1" = output ]; then echo "$(tl 'no single output device named %s -- select it in the list' "${3:-}")"; else echo "$(tl 'no single microphone named %s -- select it in the list' "${3:-}")"; fi; return 1 ;;
        notes:new) echo ''; return 0 ;;
        notes:open|notes:append) notes_note "${3:-}" >/dev/null && { printf '%s\n' "$3"; return 0; }; echo "notes: $(tl 'no note is called %s in ~/notes' "${3:-?}")"; return 1 ;;
        reminders:done|reminders:snooze|reminders:delete) _n=$(rem_find "${3:-}" | cut -f2); [ -n "$_n" ] && { echo "$_n"; return 0; }; echo "$(tl 'reminders: no unique reminder named %s; select it in Calendar' "${3:-?}")"; return 1 ;;
        reminders:restore) [ -n "${3:-}" ] && { echo "$3"; return 0; }; echo "$(tl "reminders: restore takes the reminder's name")"; return 1 ;;
        clock:timer-start|clock:timer-restore) printf '%s\n' "${3:-}"; return 0 ;;   # a new timer and a stop's undo: timer_act says what it does not take (#a5-timer)
        notes:add|notes:find|reminders:add)[ -n "${3:-}" ] && { echo "$3"; return 0; }; echo "$(tl '%s: %s takes the words' "$1" "$2")"; return 1 ;;
        display:brightness) case ${3%% screen=*} in up|down|[1-9]|[1-9][0-9]|100) ;; *) echo "$(tl 'display: brightness takes 1 to 100, up or down')"; return 1 ;; esac
            case $3 in *' screen='*) screen_port_ok "${3##* screen=}" || { echo "$(tl 'display: brightness takes a screen by its port')"; return 1; } ;; esac
            echo "$3"; return 0 ;;
        bar:on|bar:off|bar:top|bar:bottom|bar:left|bar:right) echo ''; return 0 ;;   # set, never toggled
        media:play|media:pause|media:toggle|media:next|media:previous|media:stop) echo ''; return 0 ;;   # the player says what it takes
        home:size) case ${3:-} in auto|bigger|smaller|[6-9]|[1-3][0-9]|40) echo "$3"; return 0 ;; *) echo "$(tl 'home: size takes auto, a size from 6 to 40, bigger or smaller')"; return 1 ;; esac ;;
        bar:size) case ${3:-} in auto|bigger|smaller|[6-9]|[1-3][0-9]|40) echo "$3"; return 0 ;; *) echo "$(tl 'bar: size takes auto, a size from 6 to 40, bigger or smaller')"; return 1 ;; esac ;;
        keyboard:header|bar:motion|bar:pad-header|home:semantic|home:attach|home:model) case ${3:-} in on|off) echo "$3"; return 0 ;; *) echo "$(tl '%s: %s takes on or off' "$1" "$2")"; return 1 ;; esac ;;
        bar:pad-show) case ${3:-} in icons|names|theme) echo "$3"; return 0 ;; *) echo "$(tl 'bar: pad show takes icons, names or theme')"; return 1 ;; esac ;;
        bar:view|home:view) case ${3:-} in icons|names|theme) echo "$3"; return 0 ;; *) echo "$(tl '%s: show takes icons, names or theme' "$1")"; return 1 ;; esac ;;
        bar:pad-place) winpad_place_ok "${3%% width=*}" && { echo "$3"; return 0; }; echo "$(tl 'pad place: bar, or top, bottom, left or right and center, start, end or pixels along that edge, or free X Y')"; return 1 ;;
        home:spacing) case ${3:-} in none|groups|rows|theme) echo "$3"; return 0 ;; *) echo "$(tl 'home: spacing takes none, groups or rows')"; return 1 ;; esac ;;
        home:calc) [ -n "${3:-}" ] && { echo "$3"; return 0; }; echo "$(tl 'home: calc takes a sum')"; return 1 ;;
        home:types) [ -n "${3:-}" ] && { echo "$3"; return 0; }; echo "$(tl 'home: types takes file endings: txt md')"; return 1 ;;
        bar:tray) case ${3:-} in on|off) echo "$3"; return 0 ;; *) echo "$(tl 'bar: tray takes on or off')"; return 1 ;; esac ;;
        bar:workspaces) case ${3:-} in [1-9]|10) echo "$3"; return 0 ;; *) echo "$(tl 'bar: workspaces takes a count from 1 to 10')"; return 1 ;; esac ;;
        bar:module|bar:move|bar:restore) printf '%s\n' "${3:-}"; return 0 ;;   # the step's own function says what it does not take
        power:battery-warning|power:battery-shutdown) case ${3:-} in on|off) echo "$3"; return 0 ;; *) echo "$(tl '%s takes on or off' "$2")"; return 1 ;; esac ;;
        notifications:do-not-disturb) case ${3:-} in on|off) echo "$3"; return 0 ;; *) echo "$(tl 'notifications: do-not-disturb takes on or off')"; return 1 ;; esac ;;
        storage:open) case ${3:-} in smb://*|nfs://*) netdrive_gate "${3:-}" known; return ;; esac
            storage_list > "$TMP/storage.l"; [ -n "$(storage_find fs "${3:-}")" ] && { echo "$3"; return 0; }; echo "$(tl 'storage: no drive named %s is plugged in' "${3:-?}")"; return 1 ;;   # an unmounted drive mounts first
        storage:connect) netdrive_gate "${3:-}" any; return ;;
        storage:disconnect|storage:forget|storage:login|storage:restore) netdrive_gate "${3:-}" "$2"; return ;;
        printers:add|printers:option|printers:find) printer_gate "$2" "${3:-}"; return ;;   # lib/printers.py holds each to what CUPS lists now
        display:idle|display:lock) case $3 in 0|[1-9]|[1-9][0-9]|[1-9][0-9][0-9]) echo "$3"; return 0 ;; *) echo "$(tl 'display: %s takes minutes, 0 to 999' "$2")"; return 1 ;; esac ;;
    esac
    if [ "$1" = theme ] && [ -z "${3:-}" ]; then   # a palette's step is its name alone
        case $(theme_kind "$2") in shipped|bundled|yours|saved|none) echo ''; return 0 ;; look) [ "$2" != "${THEME:-}" ] || { echo ''; return 0; } ;; esac
    fi
    [ -z "${PANEL_ROW_MATCHED:-}" ] || { printf '%s\n' "${3:-}"; return 0; }   # a host's call matched a row it was sent, exactly
    _want=$(panel_lower "$2 $3" | sed 's/ *$//')
    _m=$(panel_rows "$1" full | cut -f3 | LOWER=$_want awk 'tolower($0) == ENVIRON["LOWER"] { print; exit }')
    [ "$1" != theme ] || [ -n "$_m" ] || _m=$(panel_rows wallpapers full | cut -f3 | LOWER=$_want awk 'tolower($0) == ENVIRON["LOWER"] { print; exit }')   # the wallpaper list is the theme's too
    if [ -z "$_m" ]; then   # a step naming what is in use (a show row) is a receipt, not a refusal
        _tx=$(panel_lower "${3:-$2}")
        { panel_rows "$1" full; [ "$1" != theme ] || panel_rows wallpapers full; } | awk -F '\t' -v t="$_tx" '$3 == "show" && tolower($2) == t { f = 1; exit } END { exit !f }' && { echo "${3:-}"; return 0; }
    fi
    [ -n "$_m" ] && [ "$_m" != show ] || { echo "$(tl '%s is not in the list now' "${3:-$2}")"; return 1; }
    printf '%s\n' "${_m#* }" | awk -v a="$2" '$0 == a { print ""; exit } { print }'
}
panel_list() {   # panel_list [SECTION] -> the glance, then the one list as text
    SND=${SND:-$(snd_tool)}
    panel_title "$1"
    [ "$1" != clock ] || { echo; clock_view; }
    panel_stream "$1"
}


# Receipts contain observed state, never secrets or shell commands. Domain adapters
# hold their mutation lock through before, apply, readback and receipt commit.
receipt_begin() (   # KIND TARGET-JSON BEFORE-JSON EXPECTED-JSON -> token, durable intent before mutation
    umask 077
    mkdir_private "$STATE_DIR/operations" || exit 1
    _rbt=$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')
    write_whole "$STATE_DIR/operations/$_rbt.json" jq -cn --arg kind "$1" --argjson target "$2" --argjson before "$3" --argjson after "$4" \
        '{kind:$kind,target:$target,before:$before,after:$after,status:"unconfirmed"}' || exit 1
    printf '%s' "$_rbt"
)
receipt_finish() {   # TOKEN ACTUAL-JSON -- success only after the adapter verified it
    write_whole "$STATE_DIR/operations/$1.json" jq -c --argjson after "$2" '.after=$after | .status="succeeded"' "$STATE_DIR/operations/$1.json"
}
receipt_get() {   # TOKEN KIND -> its record, only our format and expected domain
    case $1 in ''|*[!0-9a-f]*) return 1 ;; esac
    [ "${#1}" = 64 ] || return 1
    jq -ce --arg kind "$2" 'select(.kind == $kind and (.target|type)=="object" and (.before|type)=="object" and (.after|type)=="object")' "$STATE_DIR/operations/$1.json" 2>/dev/null
}

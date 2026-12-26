# shellcheck extended-analysis=false
# --- the sections: a title, the rows and the act each
# reads: APPS BAR_SYS FILES_FOUND_MAX LANG_NOW LAYOUTS_DIR LAYOUT_LAST OS PANEL_CACHE PANEL_DOT PANEL_GO PANEL_MARK PANEL_RING PANEL_SEP PANEL_TICK PANEL_WARN SCRUB_JQ TAB TMP US WALL_GROUND_SAID
# a row is MARK<tab>TEXT<tab>ACTION [ARG]: the mark a sign or -, a
# look-only row carries `show`
panel_title() {   # panel_title SECTION -> the lines that say what opened the panel; glance: the date, the facts, an alarm line
    case $1 in
        vpn) echo "$(panel_col vpn)$(tl 'WireGuard and OpenVPN profiles')" ;;
        firewall) if [ -n "$(firewall_setup_need)" ]; then echo "$(panel_col firewall)$(tl 'not set up')"; else echo "$(panel_col firewall)$(tl 'set up')"; fi ;;   # a state, as every row says one; its rules need the helper's read
        printers) echo "$(panel_col printers)$(printer_summary)" ;;
        scanners) if _ss=$(scanner_status 2>/dev/null); then
                _n=$(printf '%s' "$_ss" | jq '.scanners | length')
                case $_n in 0) echo "$(panel_col scanners)$(tl 'no scanner found')" ;; *) echo "$(panel_col scanners)$(tln "$_n" '%d scanner' '%d scanners')" ;; esac
            else echo "$(panel_col scanners)$(tl 'no scanner answers')"; fi ;;
        wired) _l=$(bar_lan detail); case $_l in unknown) echo "$(panel_col wired)$(tl 'not available now')" ;; up*) _l=${_l#up }; echo "$(panel_col wired)$(tl 'connected')${_l:+ $PANEL_SEP $_l}" ;; down) echo "$(panel_col wired)$PANEL_WARN $(tl 'cable unplugged')" ;; *) echo "$(panel_col wired)$(tl 'no wired adapter')" ;; esac ;;
        wifi) _t=$(wifi_tool); _c=$(wifi_connected); _w=$(bar_wifi_pct)
            if [ -z "$_t" ]; then echo "$(panel_col wifi)$(tl 'not available')"
            elif [ -z "$_c" ]; then echo "$(panel_col wifi)$(tl 'not connected')"
            else case $_w in *' '*) _a=${_w#* } ;; *) _a='' ;; esac
                [ -z "${_w%% *}" ] || [ "${PANEL_FACTS:-}" = 1 ] || _c="${_w%% *}% $_c"   # the signal in words; home's page draws the bar's icon from the rows' signal
                echo "$(panel_col wifi)$_c${_a:+ $PANEL_SEP $_a}"; fi ;;
        bluetooth) _b=$(bar_bt); case $_b in name*) echo "$(panel_col bluetooth)$PANEL_DOT ${_b#name }" ;; on) echo "$(panel_col bluetooth)$(tl on) $PANEL_SEP $(tl 'nothing connected')" ;; off) echo "$(panel_col bluetooth)$(tl off)" ;; *) echo "$(panel_col bluetooth)$(tl 'no adapter')" ;; esac ;;
        output|microphone) if [ "$1" = output ]; then _o=$(snd_out); else _o=$(snd_mic); fi
            [ -n "$_o" ] || { echo "$(panel_col "$1")$(tl 'no device')"; return 0; }
            _n=$(printf '%s\n' "$_o" | sed -n 1p); _lv=$(printf '%s\n' "$_o" | sed -n 2p); _m=$(printf '%s\n' "$_o" | sed -n 3p); _live=0
            if [ "$1" = microphone ]; then _lv=$(printf '%s\n' "$_o" | sed -n 4p); _live=$(printf '%s\n' "$_o" | sed -n 2p); fi
            _s="$(panel_col "$1")$_n"; [ "$_lv" = - ] || [ -z "$_lv" ] || _s="$_s $PANEL_SEP $_lv%"; [ "$_m" != 1 ] || _s="$_s $PANEL_SEP $(tl muted)"; [ "${_live:-0}" != 1 ] || _s="$_s $PANEL_SEP $PANEL_DOT $(tl recording)"
            echo "$_s" ;;
        bat) _b=$(bar_power); [ -n "$_b" ] || { echo "$(panel_col bat)$(tl 'no battery')"; return 0; }
            _cap=${_b%% *}; _st=$(panel_lower "${_b#* }"); _w=''; [ "$_cap" -ge 15 ] 2>/dev/null || [ "$_st" = charging ] || _w="$PANEL_WARN "
            _s="$(panel_col bat)$_w$_cap% $PANEL_SEP $_st"; _left=$(bat_left); [ -z "$_left" ] || _s="$_s $PANEL_SEP $_left"; echo "$_s" ;;
        clock) lang_date '%A %d %B %Y' ;;   # the time and the month are drawn under it (clock_view)
        language) echo "$(panel_col language)$(lang_name "$LANG_NOW")" ;;
        theme) case ${THEME:-none} in none) echo "$(panel_col theme)$(tl 'no theme')" ;; *) echo "$(panel_col theme)$(theme_words_of "$THEME")" ;; esac ;;   # the palette or the theme alone
        window) echo "$(panel_col window)$(win_words "$WINDOWS")" ;;
        notes) _n=$(notes_newest | grep -c . || :); case ${_n:-0} in 0) echo "$(panel_col notes)$(tl 'no notes yet')" ;; *) echo "$(panel_col notes)$(tln "$_n" '%s note' '%s notes')" ;; esac ;;
        reminders) _now=$(date +%Y%m%d%H%M); rem_list > "$TMP/rem.t"; _d=$(awk -F '\t' -v n="$_now" '$1 <= n {t = $3} END {print t}' "$TMP/rem.t")
            if [ -n "$_d" ]; then echo "$(panel_col reminders)$(tl 'due now: %s' "$_d")"
            else _td=$(awk -F '\t' -v n="$_now" -v d="$(date +%Y%m%d)" '$1 > n && substr($1, 1, 8) == d' "$TMP/rem.t" | grep -c . || :); _all=$(grep -c . "$TMP/rem.t" || :)
                if [ "${_all:-0}" -eq 0 ]; then echo "$(panel_col reminders)$(tl 'none ahead')"; else echo "$(panel_col reminders)$(tl '%s today, %s after' "${_td:-0}" "$((_all - ${_td:-0}))")"; fi; fi ;;
        display) _b=$(light_get); if [ -n "$_b" ]; then echo "$(panel_col display)$(tl 'brightness %s%%' "$_b")"; else echo "$(panel_col display)$(tl 'idle %s' "$(idle_words "$DISPLAY_IDLE")")"; fi ;;   # short: the rows say the minutes
        mouse) echo "$(panel_col mouse)$(tl 'speed %s' "$(tl "$(pointer_speed_word "$MOUSE_SPEED")")") $PANEL_SEP $(tl 'natural scroll %s' "$(tl "$MOUSE_SCROLL")")" ;;
        touchpad) echo "$(panel_col touchpad)$(tl 'tap to click %s' "$(tl "$TOUCHPAD_TAP")") $PANEL_SEP $(tl 'natural scroll %s' "$(tl "$TOUCHPAD_SCROLL")")" ;;
        keyboard) _k=$(kb_active); if [ -n "$_k" ]; then echo "$(panel_col keyboard)$_k $PANEL_SEP $(tln "$(printf '%s\n' $KEYBOARD | grep -c .)" '%s layout' '%s layouts')"; elif [ -n "$KEYBOARD" ]; then echo "$(panel_col keyboard)$KEYBOARD"; else echo "$(panel_col keyboard)$(tl '%s (default)' "${XKB_DEFAULT_LAYOUT:-us}")"; fi ;;
        bar) if [ "$DESKTOP_BAR" != yes ]; then echo "$(panel_col bar)$(tl hidden)"
            else case $BAR_POSITION in left|right) echo "$(panel_col bar)$(tl "$BAR_POSITION")" ;; bottom) echo "$(panel_col bar)$(tl 'at the bottom')" ;; *) echo "$(panel_col bar)$(tl 'at the top')" ;; esac; fi ;;
        home) echo "$(panel_col home)$(tl 'apps, search and ask')" ;;
        media) media_title ;;
        notifications) if ! notify_up || [ -n "$(notify_other)" ]; then echo "$(panel_col notifications)$(notify_why_short)"
            elif notify_dnd; then echo "$(panel_col notifications)$(tl 'do not disturb')"
            else _nn=$(notify_list list | grep -c . || :); if [ "${_nn:-0}" -gt 0 ]; then echo "$(panel_col notifications)$(tl '%d on the screen' "$_nn")"; else echo "$(panel_col notifications)$(tl 'on')"; fi; fi ;;   # short
        storage) _sn=$(storage_drives | grep -c . || :)   # the drives alone: free space is a row
            _snn=$(netdrive_rows | awk -F '\037' '$3 != ""' | grep -c . || :)   # and the network drives connected
            case ${_sn:-0} in 0) _sw=$(tl 'no drive plugged in') ;; *) _sw=$(tln "$_sn" '%d drive' '%d drives') ;; esac
            [ "${_snn:-0}" = 0 ] || _sw="$_sw, $(tln "$_snn" '%d network drive' '%d network drives')"
            echo "$(panel_col storage)$_sw" ;;
        power) _pu=$(power_up); echo "$(panel_col power)${_pu:-$(tl 'lock, log out, shut down')}" ;;
        about) echo "$(panel_col about)spark-shell $(panel_version) $PANEL_SEP $(tl 'license, credits, keys')" ;;
        system) echo "$(panel_col system)$(system_check_state)" ;;
        layout) _n=$(ls -A "$LAYOUTS_DIR" 2>/dev/null | wc -l | tr -d ' '); _last=''; [ ! -f "$LAYOUT_LAST" ] || _last=$(layout_words "$LAYOUT_LAST")
            if [ "$_n" -eq 0 ]; then echo "$(panel_col layout)$(tl 'none saved')"
            else echo "$(panel_col layout)$(tl '%s saved' "$_n")${_last:+ $PANEL_SEP $(tl 'last: %s' "$_last")}"; fi ;;
        apps) if apps_marked; then echo "$(panel_col apps)$(tl '%s allowed' "$(grep -c '^[A-Za-z0-9]' "$APPS")")"; else echo "$(panel_col apps)$(tl 'every app allowed')"; fi ;;
        spark) echo "$(panel_col spark)$(tl 'a conversation, in this window')" ;;
        undo) if [ -s "$PANEL_CACHE/undo" ]; then echo "$(panel_col undo)$(tl 'the last thing done, taken back')"; else echo "$(panel_col undo)$(tl 'nothing to undo')"; fi ;;
        glance) panel_glance_line
            _f=$(panel_facts_short); [ -z "$_f" ] || echo "$_f"
            _a=$(panel_alarms); [ -z "$_a" ] || echo "$_a" ;;
    esac
}
panel_glance_line() { echo "$(lang_date '%A %d %B') $PANEL_SEP $(clock_text)"; }   # -> the date and the time on a pipe (the window draws the clock instead)
panel_glance() {   # panel_glance WIDTH -> the lines over the list: the date, the clock, an alarm in red when there is one
    lang_date '%A %d %B'; echo
    clock_view "$PANEL_MARK" "$PANEL_UNMARK"
    _a=$(panel_alarms); [ -z "$_a" ] || { echo; printf '%s\n' "$_a" | wrap_text "$1" | sed "s/.*/$PANEL_RED&$PANEL_UNMARK/"; }
}
panel_facts_short() {   # -> the bar's facts in a few words each, one line
    _s=''
    for p in $(panel_blocks_here); do
        case $p in
            wired) _l=$(bar_lan); case $_l in up*) continue ;; down) _w=$(tl 'lan down') ;; *) continue ;; esac ;;   # a wire that is up says nothing
            wifi) _c=$(wifi_connected); [ -n "$_c" ] || continue; _w="$(tl wifi) $_c" ;;
            bluetooth) _b=$(bar_bt); case $_b in name*) _w="$(tl bt) $PANEL_DOT ${_b#name }" ;; on|off) _w="$(tl bt) $(tl "$_b")" ;; *) continue ;; esac ;;
            output|microphone) if [ "$p" = output ]; then _o=$(snd_out); _lv=$(printf '%s\n' "$_o" | sed -n 2p); else _o=$(snd_mic); _lv=$(printf '%s\n' "$_o" | sed -n 4p); fi
                [ -n "$_o" ] || continue
                if [ "$(printf '%s\n' "$_o" | sed -n 3p)" = 1 ]; then _w="$(tl "$p") $(tl muted)"; elif [ "$_lv" = - ] || [ -z "$_lv" ]; then _w="$(tl "$p") $(tl on)"; else _w="$(tl "$p") $_lv%"; fi ;;
            bat) _b=$(bar_power); _w="$(tl bat) ${_b%% *}%" ;;
            clock) continue ;;
            theme) case ${THEME:-none} in none) _w=$(tl 'no theme') ;; *) _w="$(tl theme) $THEME" ;; esac ;;
        esac
        _s="${_s:+$_s $PANEL_SEP }$_w"
    done
    printf '%s\n' "$_s"
}
panel_alarms() {   # -> the alarms the bar shows in red, on one line with the warning sign; nothing when all is well
    _a=''
    for p in $(panel_blocks_here); do
        case $p in
            wired) case $(bar_lan) in down) _a="${_a:+$_a $PANEL_SEP }$PANEL_WARN $(tl 'lan down')" ;; esac ;;
            bat) _b=$(bar_power); [ "${_b%% *}" -ge 15 ] 2>/dev/null || [ "$(panel_lower "${_b#* }")" = charging ] || _a="${_a:+$_a $PANEL_SEP }$PANEL_WARN $(tl 'battery %s%%' "${_b%% *}")" ;;
            microphone) [ "$(snd_mic | sed -n 2p)" != 1 ] || _a="${_a:+$_a $PANEL_SEP }$PANEL_DOT $(tl 'mic recording')" ;;
        esac
    done
    printf '%s\n' "$_a"
}
panel_facts() {   # -> what the bar shows now, one title per block, for a question at the prompt
    for p in $(panel_blocks_here); do [ "$p" = clock ] || printf '%s; ' "$(panel_title "$p")"; done | sed 's/; $//' | tr -s ' '
}
panel_rows() {   # panel_rows SECTION [full] -> the rows; without `full` a long section shows what matters and a `more` row
    case $1 in
        vpn|firewall) printf '%s\t%s\topen\n' "$PANEL_GO" "$(tl 'open %s settings' "$1")" ;;
        printers) panel_rows_printers "$@" ;;
        scanners) panel_rows_scanners ;;
        wired) panel_rows_wired "$@" ;;
        wifi) panel_rows_wifi "$@" ;;
        bluetooth) panel_rows_bluetooth "$@" ;;
        output|microphone) panel_rows_sound "$@" ;;
        bat) panel_rows_bat "$@" ;;
        clock) timer_rows   # the timers and the stopwatch first, under their heading (#a5-timer)
            [ "$OS" = Darwin ] || printf -- '-\t%s\tzone\t||||zone\n' "$(tl 'time zone %s' "$(time_zone)")"
            [ "$OS" = Darwin ] || clock_set_rows
            for _v in 12 24; do printf -- '-\t%s\tformat %s\n' "$(tl '%s-hour clock' "$_v")" "$_v"; done
            for _v in sunday monday; do printf -- '-\t%s\tweek %s\n' "$(tl 'week starts on %s' "$(tl "$_v")")" "$_v"; done ;;
        theme) panel_rows_theme "$@" ;;
        wallpapers) panel_rows_wallpapers "$@" ;;
        about) printf '%s\t%s\topen\n' "$PANEL_GO" "$(tl 'spark-shell %s' "$(panel_version)")" ;;   # the splash, in this window
        system) system_menu | while IFS="$TAB" read -r _tmn _tms _tml; do printf -- '-\t%s  %s\tshow\n' "$_tmn" "$_tms"; done ;;   # the six, as text: the dialog opens their pages
        window) panel_rows_window "$@" ;;
        display) panel_rows_display "$@" ;;
        keyboard) panel_rows_keyboard "$@" ;;
        mouse) panel_rows_mouse ;;
        touchpad) panel_rows_touchpad ;;
        notifications) panel_rows_notifications "$@" ;;
        media) panel_rows_media ;;
        storage) panel_rows_storage "$@" ;;
        power) panel_rows_power "$@" ;;
        passwords) panel_rows_passwords ;;
        accounts) panel_rows_accounts ;;
        notes) panel_rows_notes "$@" ;;
        reminders) panel_rows_reminders "$@" ;;
        bar) panel_rows_bar "$@" ;;
        home) panel_rows_home "$@" ;;
        layout) panel_rows_layout "$@" ;;
        apps) panel_rows_apps "$@" ;;
        spark) printf '%s\t%s\tchat\n' "$PANEL_GO" "$(tl 'chat')" ;;
        undo) [ -s "$PANEL_CACHE/undo" ] || { printf -- '-\t%s\tshow\t||||none\n' "$(tl 'nothing to undo')"; return 0; }
            printf -- '-\t%s\tall\n' "$(cut -f3 "$PANEL_CACHE/undo" | paste -sd '|' - | sed "s/|/ $PANEL_SEP /g")" ;;
    esac
}
panel_rows_scanners() {   # each scanner's two scans, a document and a photo, the document being scanned under its scanner, then the row that looks for them again
    command -v scanimage >/dev/null 2>&1 || {   # no scanner tool: printing's step, which installs it, else one fact (src/printers.sh)
        # with no CUPS either, the printers' row already holds that step or fact: nothing here, so printing's page is
        # that one row, which the settings list carries (cyan's ruling, 2026-12-25: no page of one row)
        command -v lpstat >/dev/null 2>&1 || return 0
        case $(printers_step_state) in
            step) printf -- '-\t%s\tshow\t||||setup\n' "$(tl 'set up printing')" ;;
            admin) net_fact scanners 'needs an administrator' why ;;
            *) net_fact scanners 'no scanner tool' why ;;
        esac
        return 0
    }
    if scanner_status > "$TMP/scanners.json" 2> "$TMP/scanners.error"; then
        if [ "$(jq '.scanners | length' "$TMP/scanners.json")" = 0 ]; then
            if [ "${PANEL_FACTS:-}" = 1 ]; then printf -- '-\t%s\tshow\t||||none\n' "$(tl 'no scanners yet')"; else printf -- '-\t%s\tshow\t||||none\n' "$(tl 'no scanner found')"; fi
        else
            IFS="$TAB" read -r _bs _bp <<EOF || :
$(scanner_batch)
EOF
            jq -r '.scanners[] | [.id, (.name | '"$SCRUB_JQ"'), (if .kept then "kept" else "" end)] | @tsv' "$TMP/scanners.json" | while IFS="$TAB" read -r _sid _sn _sk; do
                if [ "${PANEL_FACTS:-}" = 1 ]; then   # home's page (group four): a row a scanner, its page asks what to scan; a document being scanned under it
                    printf -- '-\t%s\tshow\t||||scanner-%s\n' "$_sn" "$(printf '%s' "$_sid" | base64 | tr -d '\n=' | tr '+/' '-_')"
                    [ "$_bs" = "$_sid" ] || continue
                    printf -- '-\t%s\tpage %s\t|%s|\n-\t%s\tsave\n-\t%s\tdiscard\n' "$(tl 'add a page')" "$_sid" "$_bp" "$(tl 'save the document')" "$(tl 'move to trash')"
                    continue
                fi
                printf -- '-\t%s\tdocument %s\n' "$(tl 'scan a document with %s' "$_sn")" "$_sid"
                printf -- '-\t%s\tphoto %s\n' "$(tl 'scan a photo with %s' "$_sn")" "$_sid"
                [ "$_sk" != kept ] || printf -- '-\t%s\tremove %s\n' "$(tl 'remove scanner')" "$_sid"   # one added by address
                [ "$_bs" = "$_sid" ] || continue
                printf -- '-\t%s\tpage %s\n' "$(tl 'add a page, %d so far' "$_bp")" "$_sid"
                printf -- '-\t%s\tsave\n' "$(tl 'save the document')"
                printf -- '-\t%s\tdiscard\n' "$(tl 'move the document to the trash')"
            done
        fi
    else printf -- '-\t%s\tshow\n' "$(scrub_text < "$TMP/scanners.error")"; fi
    # home's page: add a device, last on printing, for both kinds (the add page finds and adds); no find of its own
    if [ "${PANEL_FACTS:-}" = 1 ]; then printf -- '-\t%s\tshow\t||||add\n' "$(tl 'add a device')"; else printf -- '-\t%s\tfind\n' "$(tl 'look for scanners again')"; fi
}
panel_rows_wired() {   # the first wired adapter: its ip address, which opens its page, then its link speed; gateway and dns are on that page
    [ "$OS" = Linux ] || { printf -- '-\t%s\tshow\t||||unsupported\n' "$(tl 'not on macOS')"; return 0; }
    [ -n "$(bar_wired)" ] || { printf -- '-\t%s\tshow\t||||none\n' "$(tl 'no wired adapter')"; return 0; }   # why the page is empty (line 162)
    for i in $(bar_wired); do
        case $(cat "$BAR_SYS/class/net/$i/carrier" 2>/dev/null) in
            1) ;;
            0) lan_fact carrier 'cable unplugged' "$i" "$(tl 'cable unplugged') $PANEL_SEP $i"; continue ;;
            *) lan_fact unavailable 'status not available' "$i" "$(tl 'status not available') $PANEL_SEP $i"; continue ;;
        esac
        _ad=$(bar_addr "$i")
        if [ "${PANEL_FACTS:-}" = 1 ]; then printf -- '-\t%s\tnetwork-settings %s\t|%s|||\n' "$(tl 'ip address')" "$i" "$_ad"
        else printf -- '-\t%s\tnetwork-settings %s\n' "$(tl 'ip address')${_ad:+ $_ad}" "$i"; fi
        _sp=$(cat "$BAR_SYS/class/net/$i/speed" 2>/dev/null); [ -z "$_sp" ] || [ "$_sp" -le 0 ] 2>/dev/null || lan_fact speed 'link speed' "$_sp mbit/s" "$(tl 'link speed %s mbit/s' "$_sp")"
        break
    done
}
lan_fact() {   # lan_fact KEY NAME VALUE LINE -- on home's page (PANEL_FACTS) a fact, its name and its value (line 154); else the panel's LINE
    if [ "${PANEL_FACTS:-}" = 1 ]; then printf -- '-\t%s\tshow\t|%s|||%s\n' "$(tl "$2")" "$3" "$1"; else printf -- '-\t%s\tshow\t||||%s\n' "$4" "$1"; fi
}
panel_rows_wifi() {   # the radio first, a switch; then one row a network: the one in use, the saved ones in range, the strongest others (three unless full), the saved ones out of range; then join a hidden network and the ip address
    # a radio off says so and nothing else: no network joins while it is off. Where nothing here turns it without
    # root (wifi_radio_way), its state is a fact, never a switch that does nothing
    # no radio yet: home starts wi-fi's page with no radio, so one that comes later (a driver, a dongle) is found here
    [ -n "$(bar_wireless)" ] || { net_fact wi-fi 'no adapter' none; return 0; }
    _wrs=$(wifi_radio); _wrw=$(wifi_radio_way)
    case $_wrs in
        key) net_fact wi-fi 'off by hardware switch' power; return 0 ;;
        off) if [ -n "$_wrw" ]; then printf -- '-\t%s\tpower on\n' "$(tl 'turn on')"; else net_fact wi-fi off power; fi; return 0 ;;
    esac
    [ -n "$(wifi_tool)" ] || {
        # one row: the step "set up wi-fi", or a fact (src/devices.sh wifi_step_state): never a line that names a command
        if wifi_may_not; then net_fact wi-fi 'needs an administrator' power   # this user may not: one fact
        else _wst=$(wifi_step_state); case $_wst in
            step) printf -- '-\t%s\tsetup\t||||setup\n' "$(tl 'set up wi-fi')" ;;
            admin) net_fact wi-fi 'needs an administrator' power ;;
            'held unknown') net_fact wi-fi 'managed by another program' service ;;
            held\ *) _wsh=${_wst#held }
                if [ "${PANEL_FACTS:-}" = 1 ]; then printf -- '-\t%s\tshow\t|%s|||service\n' "$(tl wi-fi)" "$(tl 'managed by %s' "$(wifi_holder_short "$_wsh")")"
                else printf -- '-\t%s\tshow\t||||service\n' "$(tl 'managed by %s' "$(wifi_holder_short "$_wsh")")"; fi ;;
            setting) net_fact wi-fi 'excluded by a setting' service ;;
            *) net_fact wi-fi 'no wi-fi service is running' service ;;
        esac; fi
        return 0
    }
    if [ "$_wrs" = on ]; then
        if [ -n "$_wrw" ]; then printf -- '-\t%s\tpower off\n' "$(tl 'turn off')"; else net_fact wi-fi on power; fi
    fi
    # NetworkManager runs but has no wi-fi device it can use (the step's own check failed, firmware is missing, or the
    # radio was just turned on and the supplicant has not answered yet): the fact under the radio's switch, never the
    # step again; its cause is not said, as it is not known
    if [ "$(wifi_tool)" = nmcli ] && LC_ALL=C nmcli -t -f DEVICE,STATE device 2>/dev/null | awk -F: -v d="$(wifi_if)" '$1 == d && $2 == "unavailable" { y = 1 } END { exit !y }'; then
        net_fact wi-fi 'not available' service; return 0
    fi
    _device=$(wifi_interface | jq -er 'select(.mutable and .kind == "interface") | .id' 2>/dev/null) || _device=''
    wifi_networks "$@" || :
    [ -z "$_device" ] || printf -- '-\t%s\thidden %s\n' "$(tl 'join a hidden network')" "$_device"
    [ -n "$(wifi_if)" ] || return 0
    _wad=$(bar_addr "$(wifi_if)")
    if [ "${PANEL_FACTS:-}" = 1 ]; then printf -- '-\t%s\tnetwork-settings %s\t|%s|||\n' "$(tl 'ip address')" "$(wifi_if)" "$_wad"
    else printf -- '-\t%s\tnetwork-settings %s\n' "$(tl 'ip address')${_wad:+ $_wad}" "$(wifi_if)"; fi
}
wifi_networks() {   # wifi_networks [full] -> the networks' rows; 1 where the saved ones could not be read (their reason the row)
    if ! wifi_profiles > "$TMP/wifi.profiles"; then   # its own words; a read that ended without any (a crash) still gets a name, never a blank row
        _wpe=$(jq -rs '.[0].receipt // empty' "$TMP/wifi.profiles" 2>/dev/null | scrub_text) || _wpe=''
        printf -- '-\t%s\tshow\n' "${_wpe:-$(tl 'saved networks could not be read')}"; return 0
    fi
    _wpe=''
    wifi_access_points > "$TMP/wifi.points" || {   # the saved ones still act; the reason is the last row
        _wpe=$(jq -rs '.[0].receipt // empty' "$TMP/wifi.points" 2>/dev/null | scrub_text) || _wpe=''
        [ -n "$_wpe" ] || _wpe=$(tl 'networks in range could not be read'); echo '[]' > "$TMP/wifi.points"
    }
    # A network is its name and security, as a person sees it: its strongest access point stands for it, and a saved one is
    # its profile, never a second row to join it again. An access point is a saved profile's when it has its name and offers
    # its kind of security (.modes; any, where the manager does not tell): the open "Cafe" beside a saved protected one is
    # another network. One that tells no name is joined by name, from the row above, and is no row here.
    # A network's signal is a plain value: words after its name ("Cafe 80%") for the panel's list and the model's brief; on
    # home's page (PANEL_FACTS) a sixth field after the row's KEY, the rows' "signal", which the dialog draws as the bar's icon
    jq -r --slurpfile points "$TMP/wifi.points" --arg dot "$PANEL_DOT" --arg ring "$PANEL_RING" --arg tick "$PANEL_TICK" \
        --arg full "${2:-}" --arg failed "$_wpe" --arg facts "${PANEL_FACTS:-}" --slurpfile T "$(lang_json)" \
        --arg unnamed "$(tl 'unnamed network')" --arg looking "$(tl 'looking for networks')" '
        def clean: '"$SCRUB_JQ"' | gsub("[\t\n\r]"; " ");
        def tr: ($T[0][.] // .);
        def step: ((. + 12) / 25) | floor | if . > 4 then 4 elif . < 0 then 0 else . end;   # a signal that wavers inside a step moves no row
        def said: if $facts == "1" then "" else " " + (round | tostring) + "%" end;
        def signal($e; $v): if $facts == "1" then $e + ("|" * (4 - ([($e | split("|") | length) - 1, 0] | max)) // "") + "|" + ($v | round | tostring) else $e end;
        def locked($e; $v; $lock): if $facts == "1" and $lock then signal($e; $v) + "|lock" else signal($e; $v) end;   # a network that asks a password: the lock after its signal, a seventh field
        def key: .id[-12:];
        def fits($p): .ssid_hex == $p.ssid_hex and ($p.modes == null or .security == "unsupported"
            or any(((.security_modes // []) + [.security])[]; . as $m | $p.modes | index($m) != null));
        def asks($p; $ar): if ($p.modes // null) != null then ($p.modes | any(. != "open")) else ($ar | any(fits($p) and .security != "open")) end;
        . as $saved | ($points[0] | map(select(.kind == "access-point" and (.ssid_hex | test("^(00)*$") | not)))) as $around
        | [$saved[] | . as $p | (.name | clean | if . == "" then $unnamed else . end) as $n
            | ($around | map(select(fits($p)) | .strength) | max) as $level
            | {rank: (if $p.connected then 0 elif $level != null or $failed != "" then 1 else 3 end), level: ($level // 0), name: $n,
               lines: (if ($p.mutable | not) then [[(if $p.connected then $dot else "-" end), $n + (if $p.connected then "" else " " + $tick + " saved" end), "show", "||||saved-" + ($p | key)]]
                       elif $p.connected then [[$dot, $n, "disconnect " + $p.id] + (if $level != null then [locked(""; $level; asks($p; $around))] else [] end), ["-", "forget " + $n, "forget " + $p.id]]
                       elif $level != null then [[$ring, $n + ($level | said) + " " + $tick + " saved", "connect " + $p.id, locked(""; $level; asks($p; $around))], ["-", "forget " + $n, "forget " + $p.id]]
                       elif $failed != "" then [[$ring, $n + " " + $tick + " saved", "connect " + $p.id], ["-", "forget " + $n, "forget " + $p.id]]
                       else [["-", $n + " " + $tick + " saved", "connect " + $p.id, "|not in reach"], ["-", "forget " + $n, "forget " + $p.id]] end)}] as $known
        | ($around | map(select((.connected | not) and (. as $a | any($saved[]; . as $p | $a | fits($p)) | not)))
            | group_by([.ssid_hex, .security]) | map(sort_by(-(.strength | step), .native) | first) | sort_by(-(.strength | step), .name, .security)) as $near
        | (if $full == "full" then $near else $near[:3] end) as $shown
        | ($known | map(select(.rank < 3)) | sort_by(.rank, -(.level | step), .name) | .[].lines[]),
          ($shown[] | (.name | clean) as $n
            | if .mutable then [$ring, $n + (.strength | said), "connect " + .id, locked(""; .strength; .security != "open")]
              else ["-", $n + (.strength | said), "show", signal("|" + ((if (.why // "") != "" then .why elif .security == "enterprise" then "wpa enterprise" elif .security == "unsupported" then "security not supported" else "" end) | tr) + "|||near-" + key; .strength)] end),
          (if ($near | length) == 0 and ($points[0] | any(.kind == "looking")) then ["-", $looking, "show", "||||looking"] else empty end),
          (if ($near | length) > ($shown | length) then ["-", "@more " + ((($near | length) - ($shown | length)) | tostring), "more"] else empty end),
          ($known | map(select(.rank == 3)) | sort_by(.name) | .[].lines[]),
          (if $failed != "" then ["-", $failed, "show"] else empty end)
        | join("\t")' "$TMP/wifi.profiles" > "$TMP/wifi.lines" || return 1
    # the more row's count said as the language counts it, which jq cannot (a plural is no entry of $T)
    _wmn=$(awk -F '\t' '$3 == "more" && $2 ~ /^@more [0-9]+$/ { print substr($2, 7) }' "$TMP/wifi.lines")
    awk -F '\t' -v OFS='\t' -v said="$([ -z "$_wmn" ] || tln "$_wmn" '%d more' '%d more')" '$3 == "more" && $2 ~ /^@more [0-9]+$/ { $2 = said } { print }' "$TMP/wifi.lines"
}
panel_rows_bluetooth() {   # the switch first, then the devices, then find new devices; a page that cannot list says why in one fact
    # Four states say only themselves (the owner, 2026-12-24): bluetooth's service did not start, a switch of the
    # machine holds its radio off (rfkill's hard block: no program turns it), no adapter, every adapter off (the switch)
    bt_running || { net_fact bluetooth 'service stopped' service; return 0; }
    for _brf in "$BAR_SYS"/class/rfkill/rfkill*; do
        [ "$(cat "$_brf/type" 2>/dev/null)" = bluetooth ] && [ "$(cat "$_brf/hard" 2>/dev/null)" = 1 ] && { net_fact bluetooth 'off by hardware switch' power; return 0; }
    done
    if ! bt_targets > "$TMP/bt.targets"; then
        printf -- '-\t%s\tshow\n' "$(jq -r '.receipt // empty' "$TMP/bt.targets" 2>/dev/null | scrub_text | grep . || tl 'bluetooth devices could not be read')"; return 0
    fi
    [ "$(jq '.adapters | length' "$TMP/bt.targets")" -gt 0 ] || { net_fact bluetooth 'no adapter' adapter; return 0; }
    # one adapter: no heading; two or more: each under its name and address, the machine's own words
    jq -r --arg dot "$PANEL_DOT" --arg ring "$PANEL_RING" --arg on "$(tl 'turn off')" --arg off "$(tl 'turn on')" --arg paired "$(tl 'paired')" '
        def c: gsub("[\u0000-\u001f\u007f|]"; " ");   # a name keeps out of the line'"'"'s fields
        . as $all | (.adapters | length > 1) as $many | .adapters[] | . as $adapter
        | (if $many then ($adapter.name + " (" + $adapter.address + ")" | c) else "" end) as $group
        | (["-", (if .powered then $on else $off end), ("power " + (if .powered then "off" else "on" end) + " adapter=" + .id), $group]),
          (if $adapter.powered then ($all.devices[] | select(.adapter == $adapter.id) | . as $d
            | (.name + (if ([$all.devices[] | select(.name == $d.name and .adapter == $adapter.id)] | length) > 1 then " (" + .address + ")" else "" end) | c) as $name
            | ([ (if .connected then $dot else $ring end), $name, ((if .connected then "disconnect " elif .paired then "connect " else "pair " end) + (.id | c)),
                 $group + (if .paired and (.connected | not) then "|" + $paired else "" end) ]),
              (if .paired then ["-", "forget " + $name, "forget " + .id, $group] else empty end)) else empty end)
        | map(gsub("[\u0000-\u001f\u007f]"; " ")) | @tsv' "$TMP/bt.targets"
    jq -e 'any(.adapters[]; .powered)' "$TMP/bt.targets" >/dev/null || return 0   # all off: the switch alone
    printf -- '-\t%s\tscan\n' "$(tl 'find new devices')"
}
net_fact() {   # net_fact NAME VALUE KEY -- a page that says one state: on home's page a fact, its name and its value; else the panel's line
    if [ "${PANEL_FACTS:-}" = 1 ]; then printf -- '-\t%s\tshow\t|%s|||%s\n' "$(tl "$1")" "$(tl "$2")" "$3"; else printf -- '-\t%s\tshow\t||||%s\n' "$(tl "$2")" "$3"; fi
}
panel_rows_sound() {   # panel_rows_sound output|microphone -- the devices, the one in use marked, then mute or unmute
    [ -n "${SND:-}" ] || { printf -- '-\t%s\tshow\t||||fault\n-\t%s\tshow\t||||why\n' "$(tl 'no audio system')" "$(tl 'finish setup installs PipeWire')"; return 0; }
    _tf=''; [ "$SND" != alsa ] || _tf=$(al_theirs) || _tf=''
    if [ -n "$_tf" ]; then   # your own file picks the device: shown, no pick, the file named
        snd_devices "$1" | while IFS="$TAB" read -r n d; do if [ "$d" = 1 ]; then printf '%s\t%s\tshow\n' "$PANEL_DOT" "$n"; else printf '%s\t%s\tshow\n' "$PANEL_RING" "$n"; fi; done
        printf -- '-\t%s\tshow\t||||own-file\n' "$(al_theirs_said "$_tf")"
    else
        snd_choices "$1" > "$TMP/snd.rows" || :
        if [ ! -s "$TMP/snd.rows" ] && snd_chip_silent; then   # a chip with no card: the likely reason under it, in place of nothing
            if [ "$1" = output ]; then printf -- '-\t%s\tshow\t||||fault\n' "$(tl 'no output device')"; else printf -- '-\t%s\tshow\t||||fault\n' "$(tl 'no microphone')"; fi
            snd_firmware_why | while IFS= read -r _w; do printf -- '-\t%s\tshow\t||||why\n' "$_w"; done
        elif [ ! -s "$TMP/snd.rows" ]; then if [ "$1" = output ]; then printf -- '-\t%s\tshow\t||||none\n' "$(tl 'no output device')"; else printf -- '-\t%s\tshow\t||||none\n' "$(tl 'no microphone')"; fi; fi
        while IFS="$TAB" read -r n d ref; do if [ "$d" = 1 ]; then printf '%s\t%s\tshow\n' "$PANEL_DOT" "$n"; else printf '%s\t%s\tuse %s\n' "$PANEL_RING" "$n" "$ref"; fi; done < "$TMP/snd.rows"
    fi
    [ "$1" != output ] || snd_bt_silent | while IFS= read -r n; do printf -- '%s\t%s\tshow\n' "$PANEL_WARN" "$(tl '%s is connected and gives no sound: disconnect it and connect it again' "$n")"; done
    if [ "$1" = output ]; then _o=$(snd_out); _m=$(printf '%s\n' "$_o" | sed -n 3p); _lv=$(printf '%s\n' "$_o" | sed -n 2p)
    else _o=$(snd_mic); _m=$(printf '%s\n' "$_o" | sed -n 3p); _lv=$(printf '%s\n' "$_o" | sed -n 4p); fi
    [ "$_lv" = - ] || [ -z "$_lv" ] || { if [ "$_m" = 1 ]; then printf -- '-\t%s\tunmute\n' "$(tl 'unmute')"; else printf -- '-\t%s\tmute\n' "$(tl 'mute')"; fi
        [ "${2:-}" != full ] || printf -- '-\t%s\tadjust 5\n-\t%s\tadjust -5\n' "$(tl 'louder')" "$(tl 'quieter')"; }   # the volume keys' steps, on the page: a keyboard with no volume keys has them too
}
panel_rows_bat() {   # the charge and its state, the time left, then health, cycles and power on Linux; on home's page each is a fact, a name and its value (line 154)
    if [ "$OS" = Darwin ]; then
        _b=$(bar_power); [ -n "$_b" ] || { printf -- '-\t%s\tshow\t||||none\n' "$(tl 'no battery')"; return 0; }
        bat_charge_rows "${_b%% *}" "${_b#* }"
        return 0
    fi
    _d=$(bat_dir); [ -n "$_d" ] || { printf -- '-\t%s\tshow\t||||none\n' "$(tl 'no battery')"; return 0; }
    bat_charge_rows "$(bat_num capacity)" "$(panel_lower "$(bat_num status)")"
    _f=$(bat_num energy_full); _fd=$(bat_num energy_full_design); [ -n "$_f" ] || { _f=$(bat_num charge_full); _fd=$(bat_num charge_full_design); }
    [ -z "$_f" ] || [ -z "$_fd" ] || [ "$_fd" -le 0 ] 2>/dev/null || bat_fact capacity "$(( _f * 100 / _fd ))%" 'maximum capacity'
    _cy=$(bat_num cycle_count); [ -z "$_cy" ] || bat_fact cycles "$_cy" 'charge cycles'
    _r=$(bat_num power_now); [ -z "$_r" ] || [ "$_r" -le 0 ] 2>/dev/null || bat_fact power "$(lang_num "$(LC_ALL=C awk -v r="$_r" 'BEGIN { printf "%.1f", r / 1000000 }')") w" 'power draw'
}
bat_charge_rows() {   # bat_charge_rows PERCENT STATE -- the charge, its state, then the time left
    _left=$(bat_left)
    if [ "${PANEL_FACTS:-}" = 1 ]; then   # one row on power: "80% . discharging . 2:00", the time with no word (group four)
        case $2 in charging|discharging|full|'not charging') _bst=$(tl "$2") ;; charged) _bst=$(tl full) ;; *) _bst=$(tl unknown) ;; esac
        _left=$(printf '%s' "$_left" | sed -n 's/.*\([0-9][0-9]*:[0-9][0-9]\).*/\1/p')   # the time alone, wherever the language puts its word
        bat_fact charge "$1% $PANEL_SEP $_bst${_left:+ $PANEL_SEP $_left}"; return 0
    fi
    printf -- '-\tcharge %s%% %s %s\tshow\t||||charge\n' "$1" "$PANEL_SEP" "$2"
    [ -z "$_left" ] || printf -- '-\t%s\tshow\t||||left\n' "$_left"
}
bat_fact() {   # bat_fact KEY VALUE [NAME] -- on home's page (PANEL_FACTS) a fact, its name and its value; else the panel's line, the name before the value
    if [ "${PANEL_FACTS:-}" = 1 ]; then printf -- '-\t%s\tshow\t%s|%s|||%s\n' "$(tl "${3:-$1}")" "${BAT_GROUP:-}" "$2" "$1"
    else printf -- '-\t%s %s\tshow\t||||%s\n' "$1" "$2" "$1"; fi
}
panel_rows_theme() {   # the look: the palettes, the saved themes, the custom rows, then the settings; one `more` row unless full
    _sz=$(look_font_size)
    [ "${2:-}" = full ] || { printf -- '-\t%s\tmore\n' "$(tl '%s %s more' "$(panel_title theme | sed "s/^theme *//")" "$PANEL_SEP")"; return 0; }   # one row in the list; typing finds every row below
    # in one pass over every theme: the palettes first, dark beside light, each its own step, the one in use too; the
    # bundled themes; then custom, the themes kept as folders, the one in use a check
    { theme_facts; palette_names | sed 's/^/ palette /'; core_theme_ids | sed 's/^/ core /'; } | awk -F '\t' -v now="${THEME:-}" -v tick="$PANEL_TICK" -v sep="$PANEL_SEP" '
        NF > 1 { kind[$1] = $2; label[$1] = $3; ground[$1] = $5; from[$1] = $6 == "words" ? $7 : $6 == "picture" ? $9 : $6; wall[$1] = $8 == "picture" ? $9 : $8; moves[$1] = $10; if ($2 == "saved") saved[++ns] = $1; next }
        sub(/^ palette /, "") { if ($0 in kind) pal[++np] = $0; next }
        sub(/^ core /, "") { if (kind[$0] == "bundled") core[++nc] = $0 }
        function mark(n) { return n == now ? tick : "-" }
        END {
            for (i = 1; i <= np; i++) if (ground[pal[i]] == "dark") print mark(pal[i]) "\t" pal[i] "\t" pal[i] "\tdark"
            for (i = 1; i <= np; i++) if (ground[pal[i]] != "dark") print mark(pal[i]) "\t" pal[i] "\t" pal[i] "\tlight"
            for (i = 1; i <= nc; i++) { n = core[i]; print "-\t" label[n] "\t" n "\tthemes" (n ~ /^core-/ ? "|" (moves[n] == "-" ? "" : moves[n]) : "") }
            for (i = 1; i <= ns; i++) { n = saved[i]; print mark(n) "\t" n "\t" (n == now ? "show" : n) "\tcustom|" (from[n] == "-" ? "palette" : from[n]) " " sep " " (wall[n] == "-" ? "default" : wall[n]) }
        }'
    [ "$(theme_kind "${THEME:-}")" != look ] || printf '%s\t%s\tshow\tcustom|not saved\n' "$PANEL_TICK" "$(theme_words_of "$THEME")"   # a look from words or a picture stays here until it is saved
    printf -- '-\tsave this look as\tsave\tcustom\n'
    [ "$OS" = Darwin ] || [ "$DESKTOP" != sway ] || printf -- '-\t%s\tpicture\tcustom\n' "$(tl 'a theme from a picture')"   # the files, to pick a picture from (the dialog's)
    if [ "${THEME:-none}" = none ]; then printf '%s\t%s\tshow\tcustom\n' "$PANEL_TICK" "$PALETTE_NONE"; else printf -- '-\t%s\tnone\tcustom\n' "$PALETTE_NONE"; fi
    # then the settings, in three groups: the screen, the text and the bar, the dialog
    _de=''; [ "$OS" = Darwin ] || [ "$DESKTOP" != sway ] || _de=1
    # a setting's row has an id of its own, its key the last field: its words change, its id stays (v0.176)
    [ -z "$_de" ] || printf -- '-\twallpaper\twallpaper\tscreen|%s\n' "$(wall_now)"   # opens the wallpaper list
    [ -z "$_de" ] || printf -- '-\twallpaper motion\tshow\tscreen||||wallpaper-motion\n'   # a switch
    printf -- '-\ttransparency\tshow\tscreen||||transparency\n'   # a value left and right change
    [ -z "$_de" ] || printf -- '-\tpointer\tshow\tscreen||||pointer\n'   # its list: default and the cursor themes here
    [ -z "$_sz" ] || printf -- '-\ttext size\tshow\ttext and bar||||text-size\n'
    printf -- '-\ticon set\tshow\ttext and bar||||icon-set\n'   # a value left and right change: the dialog's signs, and the bar's on the desktop
    [ "$OS" = Darwin ] || printf -- '-\tfont\tshow\ttext and bar||||font\n'   # a value left and right change: Monaspace's five; a Mac's text is Terminal.app's
    [ -z "$_de" ] || printf -- '-\tdialog motion\tshow\tdialog||||dialog-motion\n'   # the dialog's transitions, opening their list
    [ "$GALLERY_ONLINE" != on ] || printf -- '-\tread it from github.com\tshow\tgallery||||gallery-online\n'   # a switch, to turn off what a person said open to
    # the screensaver: the savers that run here, the one in use checked, its check moving in place; then the clock over
    # the art while the art is in use, the one saver it acts on (v0.193: on display before, the clock on wallpaper)
    [ -n "$_de" ] || return 0   # the idle screen is the desktop's
    for _sv in $(saver_list); do
        _svm=-; [ "$_sv" != "$DISPLAY_SAVER" ] || _svm=$PANEL_TICK
        printf '%s\t%s\tsaver %s\tscreensaver||||saver-%s\n' "$_svm" "$_sv" "$_sv" "$_sv"
    done
    [ "$DISPLAY_SAVER" != art ] || printf -- '-\tclock over the art\tshow\tscreensaver||||clock\n'   # a switch
}
panel_rows_wallpapers() {   # the theme's wallpaper list: the drawings, each with its palette; then custom: a picture, a color, the ground
    _cur=$(wall_name); _cwp=$(wall_path)
    art_stills | while IFS= read -r _asf; do   # the theme's own pictures first, by their role: the one chosen leads the screens
        _asl=$(art_label "$_asf")
        if [ "$_asf" = "$_cwp" ]; then printf '%s\t%s\tshow\tthis theme|its own picture\n' "$PANEL_TICK" "$_asl"; else printf -- '-\t%s\twallpaper %s\tthis theme|its own picture\n' "$_asl" "$(art_role "$_asf")"; fi
    done
    for w in $(wall_shipped_names); do
        _pw=$(wall_palette_of "$w"); case $_pw in any) _pw='for any dark palette' ;; every) _pw='moves, in any palette' ;; *) theme_title_of "$_pw"; _pw="for $_tit" ;; esac   # the palette it was drawn for, by its title: for Catppuccin Mocha
        if [ "$w" = "$_cur" ]; then printf '%s\t%s\twallpaper %s\tillustrations|%s\n' "$PANEL_TICK" "$w" "$w" "$_pw"; else printf -- '-\t%s\twallpaper %s\tillustrations|%s\n' "$w" "$w" "$_pw"; fi
    done
    _cwn="picture $(basename "$_cwp")"; ! wall_video "${WALLPAPER:-}" || _cwn="video $(file_named "$WALLPAPER")"   # a video by its own name, not its frame's
    [ -n "$_cur" ] || art_stills | grep -qxF -- "$_cwp" || printf '%s\t%s\tshow\tcustom\n' "$PANEL_TICK" "$_cwn"
    printf -- '-\t%s\twallpaper-picture\tcustom\n' "$(tl 'a picture or video')"   # the files, to pick a picture or an MP4 from (the dialog's)
    ! wall_color || printf '%s\t%s\tshow\tcustom|a color\n' "$PANEL_TICK" "$_cur"
    printf -- '-\ta color\twallpaper-color\tcustom|a name or #rrggbb\n'   # it asks for one (provide_wall_rows)
    if [ "$_cur" = default ]; then _gm=$PANEL_TICK; else _gm=-; fi
    printf '%s\tbackground\twallpaper default\tcustom|%s\n' "$_gm" "$WALL_GROUND_SAID"   # in use or not, its own step: the check moves in place
}
panel_rows_window() {   # the arrangement, the captures, and (full) one row a window: the app, its title a column; the close row is for spark's list and --list
    for _w in split tabs stacked; do
        if [ "$_w" = "${WINDOWS:-split}" ]; then printf '%s\t%s\tshow\n' "$PANEL_TICK" "$(win_words "$_w")"; else printf -- '-\t%s\t%s\n' "$(win_words "$_w")" "$_w"; fi
    done
    printf '%s\t%s\tcapture screen\n%s\t%s\tcapture area\n%s\t%s\tcapture window\n' "$PANEL_GO" "$(tl 'capture the screen')" "$PANEL_GO" "$(tl 'capture an area')" "$PANEL_GO" "$(tl 'capture a window')"   # a picture, the dialog closed first; the keys beside them
    [ "${2:-}" != full ] || win_read | win_rows | while IFS="$TAB" read -r _l _i _g _t; do printf '%s\t%s\tfocus %s\t%s|%s\n-\tclose %s\tclose %s\n' "$PANEL_GO" "$_l" "$_i" "$_g" "$_t" "$_l" "$_i"; done
}
panel_rows_display() {   # the idle and lock minutes (the other picks in a full list), the brightness, then the screens; the screensaver is theme's (v0.193)
    for _k in idle lock; do   # the minutes now, then the other picks in a full list
        if [ "$_k" = idle ]; then _v=$DISPLAY_IDLE; _w='idle screen %s'; else _v=$DISPLAY_LOCK; _w='lock screen %s'; fi
        printf '%s\t%s\tshow\n' "$PANEL_TICK" "$(tl "$_w" "$(idle_words "$_v")")"
        [ "${2:-}" = full ] || continue
        for _m in 5 10 15 30 60 0; do [ "$_m" = "$_v" ] || printf -- '-\t%s\t%s %s\n' "$(tl "$_w" "$(idle_words "$_m")")" "$_k" "$_m"; done
    done
    _b=$(light_get); [ -z "$_b" ] || printf -- '-\t%s\tshow\n-\t%s\tbrightness up\n-\t%s\tbrightness down\n' "$(tl 'brightness %s%%' "$_b")" "$(tl 'brighter')" "$(tl 'dimmer')"
    ! wm_session || screen_rows | while IFS="$TAB" read -r _n _id _on _md _sc _x _y _w _h _mo _; do   # short, for the dialog's width: the port, the model, the mode, the scale
        if [ "$_on" = on ]; then printf -- '-\t%s\tshow\n' "$(tl 'screen %s %s %s%s %s scale %s' "$_n" "$PANEL_SEP" "${_mo:+$_mo $PANEL_SEP }" "$_md" "$PANEL_SEP" "$_sc")"; else printf -- '-\t%s\tshow\n' "$(tl 'screen %s %s off' "$_n" "$PANEL_SEP")"; fi
    done
    ! wm_session || touch_devices | while IFS="$TAB" read -r _ti _tn _; do printf -- '-\t%s\tshow\n' "$(tl 'touch %s %s %s' "$_tn" "$PANEL_SEP" "$(touch_words "$_ti")")"; done   # each touchscreen and pen, and its screen
}
panel_rows_keyboard() {   # the layout in use, a pick of every layout here (provide_rows); then typing, each setting a row that changes in place; the on-screen keyboard
    _a=$(kb_active); [ -n "$_a" ] || _a=${KEYBOARD%% *}; [ -n "$_a" ] || _a=${XKB_DEFAULT_LAYOUT:-us}
    printf -- '-\t%s\tshow\t|%s|||layout\n' "$(tl layout)" "$_a"
    printf -- '-\trepeat delay\tshow\t||||repeat-delay\n-\trepeat rate\tshow\t||||repeat-rate\n-\tcaps lock key\tshow\t||||caps-lock\n-\tcompose key\tshow\t||||compose-key\n'
    [ "$OS" = Darwin ] || if [ "$(screen_keyboard_state)" = on ]; then printf '%s\t%s\tosk off\ton-screen keyboard\n' "$PANEL_DOT" "$(tl 'on-screen keyboard')"
    else printf -- '-\t%s\tosk on\ton-screen keyboard\n' "$(tl 'on-screen keyboard')"; fi
    [ "$OS" = Darwin ] || if [ "$KEYBOARD_BAND" = on ]; then printf '%s\t%s\theader off\ton-screen keyboard\n' "$PANEL_DOT" "$(tl 'keyboard header')"
    else printf -- '-\t%s\theader on\ton-screen keyboard\n' "$(tl 'keyboard header')"; fi
}
input_here() { wm_session || return 0; wm_inputs | jq -e --arg t "$1" 'any(.[]?; .type == $t)' >/dev/null 2>&1; }   # input_here pointer|touchpad -> 0 when one is plugged in, or no desktop says
panel_rows_mouse() {   # each setting a row that changes in place (v0.169); the fact when none is plugged in, the settings kept for one
    input_here pointer || printf -- '-\t%s\tshow\t||||none\n' "$(tl 'not connected')"
    printf -- '-\tspeed\tshow\t||||speed\n-\tacceleration\tshow\t||||acceleration\n-\tnatural scroll\tshow\t||||natural-scroll\n-\tscroll speed\tshow\t||||scroll-speed\n-\tprimary button\tshow\t||||primary-button\n'
}
panel_rows_touchpad() {
    input_here touchpad || printf -- '-\t%s\tshow\t||||none\n' "$(tl 'not connected')"
    printf -- '-\tspeed\tshow\t||||speed\n-\ttap to click\tshow\t||||tap-to-click\n-\tnatural scroll\tshow\t||||natural-scroll\n-\tscroll speed\tshow\t||||scroll-speed\n-\tright click\tshow\t||||right-click\n-\tpause while typing\tshow\t||||off-while-typing\n-\tpause with a mouse\tshow\t||||off-with-mouse\n'
}
panel_rows_notifications() {   # do not disturb, clear all, then the history, newest first: what each said, its app at the row's end; Enter shows one again; five unless full
    if ! notify_up || [ -n "$(notify_other)" ]; then if notify_here; then _nk=none; else _nk=fault; fi; if [ "${PANEL_FACTS:-}" = 1 ]; then _nw=$(notify_why_short); else _nw=$(notify_why); fi; printf -- '-\t%s\tshow\t||||%s\n' "$_nw" "$_nk"; return 0; fi
    if notify_dnd; then printf '%s\t%s\tdo-not-disturb off\n' "$PANEL_DOT" "$(tl 'turn off do not disturb')"; else printf -- '-\t%s\tdo-not-disturb on\n' "$(tl 'turn on do not disturb')"; fi
    _nn=$(notify_list list | grep -c . || :)
    if [ "${_nn:-0}" -gt 0 ]; then _nc=dismiss; else _nc=show; fi   # nothing on the screen: the row stays, dimmed in place
    printf -- '-\t%s\t%s\t||||clear-all\n' "$(tl 'clear all')" "$_nc"
    notify_list history > "$TMP/notify.rows"
    _n=0
    while IFS="$US" read -r _ni _na _ns; do
        _n=$((_n + 1)); if [ "${2:-}" != full ] && [ "$_n" -gt 5 ]; then continue; fi
        printf -- '-\t%s\trestore %s\thistory|%s|\n' "$(printf '%s' "${_ns:-$_na}" | cut_chars 44)" "$_ni" "$(printf '%s' "$_na" | cut_chars 14)"
    done < "$TMP/notify.rows"
    [ "${2:-}" = full ] || [ "$_n" -le 5 ] || printf -- '-\t%s\tmore\thistory||\n' "$(tl '%s more' $((_n - 5)))"
}
panel_rows_storage() {   # each row keeps the native volume and parent drive identities
    [ "${PANEL_FACTS:-}" != 1 ] || { storage_page_rows; return 0; }   # home's page (group four)
    udisks_here || printf -- '-\tudisks is not installed -- run spark-shell on desktop\tshow\t||||no-udisks\n'
    storage_list > "$TMP/storage.l" || { printf -- '-\t%s\tshow\n' "$(tl 'the drives could not be read')"; return 0; }
    [ -s "$TMP/storage.l" ] || printf -- '-\tno drive plugged in\tshow\t||||none\n'
    awk -F '\037' '$1 == "drive" { print $2 "\t" $8 }' "$TMP/storage.l" > "$TMP/storage.d"
    while IFS="$TAB" read -r _sdn _sdi; do
        awk -F '\037' -v d="$_sdi" '$1 == "fs" && $9 == d' "$TMP/storage.l" | while IFS="$US" read -r _sk _sn _sd _ss _sm _sdr _sf _sid _sparent _slk; do
            if [ "$_sf" = crypto_LUKS ] && [ "$_slk" = unlocked ]; then printf -- '-\t%s\tlock %s\t%s||\n' "$(tl 'lock %s' "$_sn")" "$_sid" "$_sdr"
            elif [ "$_sf" = crypto_LUKS ]; then printf '%s\t%s\tunlock %s\t%s|%s|\n' "$PANEL_RING" "$(tl 'unlock %s' "$_sn")" "$_sid" "$_sdr" "$(tl 'encrypted, %s' "$(files_size "$_ss")")"
            elif [ -n "$_sm" ]; then printf '%s\t%s\topen %s\t%s|%s free|\n-\tunmount %s\tunmount %s\t%s||\n' "$PANEL_DOT" "$_sn" "$_sid" "$_sdr" "$(storage_kb "$(read_once "free.${_sd##*/}" storage_free "$_sm")")" "$_sn" "$_sid" "$_sdr"
            else printf '%s\t%s\tmount %s\t%s|%s|\n' "$PANEL_RING" "$_sn" "$_sid" "$_sdr" "$(files_size "$_ss")"; fi
        done
        printf -- '-\teject %s\teject %s\t%s||\n' "$_sdn" "$_sdi" "$_sdn"
    done < "$TMP/storage.d"
    netdrive_rows > "$TMP/netdrive.r"   # each share by its address; its other steps follow it, for the dialog to fold
    while IFS="$US" read -r _na _nn _np _nu _nl _; do
        case $_np:$_nl in ?*:login) _nw=$(tl 'connected, connects at login') ;; ?*:*) _nw=$(tl connected) ;; :login) _nw=$(tl 'not connected, connects at login') ;; *) _nw=$(tl 'not connected') ;; esac
        if [ -n "$_np" ]; then printf '%s\t%s\topen %s\tnetwork drives|%s|\n-\tdisconnect %s\tdisconnect %s\tnetwork drives||\n' "$PANEL_DOT" "$_nn" "$_na" "$_nw" "$_nn" "$_na"
        else printf '%s\t%s\tconnect %s\tnetwork drives|%s|\n' "$PANEL_RING" "$_nn" "$_na" "$_nw"; fi
        case $_nl in
            login) printf -- '-\tstop connecting %s at login\tlogin %s state=off\tnetwork drives||\n' "$_nn" "$_na" ;;
            -) printf -- '-\tconnect %s at login\tlogin %s state=on\tnetwork drives||\n' "$_nn" "$_na" ;;
        esac
        [ -z "$_nl" ] || printf -- '-\tforget %s\tforget %s\tnetwork drives||\n' "$_nn" "$_na"
    done < "$TMP/netdrive.r"
    ! netdrive_here || printf -- '-\tconnect to server\tconnect\tnetwork drives||\n'
    _sh=$(storage_here)   # on home's page a fact, its name and its value (line 154); else the panel's line
    if [ -z "$_sh" ]; then :; elif [ "${PANEL_FACTS:-}" = 1 ]; then printf -- '-\t%s\tshow\tthis computer|%s|||here\n' "$(tl space)" "$(storage_space)"
    else printf -- '-\t%s\tshow\tthis computer||||here\n' "$_sh"; fi
    storage_disks | while IFS="$US" read -r _kk _kn _kd _ks _kf _km; do   # the disks inside: to look at, no step
        _kkey=$(printf '%s' "${_kd#/dev/}" | tr -c 'A-Za-z0-9_-' '-')
        _kw=$(storage_part_words "$_ks" "$_kf" "$_km"); [ "$_kn" = "${_kd##*/}" ] || _kw="$_kn, $_kw"   # the model or label is the device's own words: a column, never the row's text
        printf -- '-\t%s\tshow\tinternal disks|%s|||%s-%s\n' "${_kd##*/}" "$_kw" "$_kk" "$_kkey"
    done
}
panel_rows_power() {   # two groups as KDE Plasma's Leave menu names them (v0.182): session (lock, log out) and system
    # (suspend, restart, shut down); log out, restart and shut down say the windows they close. The uptime is the section's state
    _pt=$(power_tool); _pc=$(power_closes)
    [ -z "${WAYLAND_DISPLAY:-}" ] || printf -- '-\t%s\tlock\tsession|\n' "$(tl lock)"
    ! wm_session || printf -- '-\t%s\tlogout\tsession|%s\n' "$(tl 'log out')" "$_pc"
    if [ -n "$_pt" ] && power_sleeps; then printf -- '-\t%s\tsuspend\tsystem|\n' "$(tl suspend)"
    elif [ -n "$_pt" ]; then printf -- '-\t%s\tshow\tsystem||||no-suspend\n' "$(tl 'this computer cannot suspend')"; fi
    if [ -n "$_pt" ]; then printf -- '-\t%s\trestart\tsystem|%s\n-\t%s\tshutdown\tsystem|%s\n' "$(tl restart)" "$_pc" "$(tl 'shut down')" "$_pc"; else printf -- '-\t%s\tshow\tsystem||||none\n' "$(power_why)"; fi   # what the machine's buttons do is no step here
    [ "${PANEL_FACTS:-}" != 1 ] || [ -z "$(bar_power)" ] || BAT_GROUP=battery panel_rows_bat   # home's page: the battery a group at the end, where there is one (group four)
    panel_rows_battery
}
panel_rows_notes() {   # a new note, the newest five notes (.md, from any folder) and a more row; a search from Home: the notes whose name or text holds every word
    printf '%s\t%s\tnew\n' "$PANEL_GO" "$(tl 'new note')"
    _nrf=$(notes_floor) || return 0
    if [ -n "${NOTES_WORDS:-}" ]; then notes_found "$NOTES_WORDS" | tr '\n' '\000' | files_stats; else notes_newest; fi \
        | awk -F "$US" -v OFS="$TAB" '{ p = substr($0, length($1 $2 $3 $4 $5) + 6); if (p !~ /[\001-\037\177]/) print $3, p }' > "$TMP/notes.l"
    _n=$(grep -c . "$TMP/notes.l" || :); _nrm=5; [ -z "${NOTES_WORDS:-}" ] || _nrm=$FILES_FOUND_MAX
    head -n "$_nrm" "$TMP/notes.l" | while IFS="$TAB" read -r _nre _nrp; do
        printf -- '-\t%s\topen %s\t|%s|\n' "${_nrp##*/}" "${_nrp#"$_nrf"/}" "$(files_when "$_nre")"   # its file name, its path under the notes folder, its day
    done
    [ -n "${NOTES_WORDS:-}" ] || [ "${_n:-0}" -le 5 ] || printf -- '-\t%s\tmore\t||\n' "$(tl '%s more' $((_n - 5)))"
}
panel_rows_reminders() {   # the ones due (the first with done and a snooze), then the ones ahead: all when full, else the next one; a muted line when none is; then a new reminder (v0.169)
    _first=1; _next=1
    rem_rows > "$TMP/rem.rows"
    while IFS="$TAB" read -r _s _u _t _f _x _o; do
        if [ "${_x%%|*}" = due ]; then
            if [ "$_o" = 1 ]; then
                printf '%s\t%s\tdone %s\t%s\n' "$PANEL_DOT" "$_t" "$_u" "$_x"
                [ -z "$_first" ] || printf -- '-\t%s\tdone %s\tdue||\n-\t%s\tsnooze %s\tdue||\n' "$(tl done)" "$_u" "$(tl 'again in 10 minutes')" "$_u"
                _first=''
            else printf '%s\t%s\tshow\t%s\n' "$PANEL_DOT" "$_t" "$_x"; fi
        elif [ "${2:-}" = full ]; then   # one ahead: done on Enter when spark-shell wrote it; another calendar's is shown alone
            if [ "$_o" = 1 ]; then printf '%s\t%s\tdone %s\t%s\n' "$PANEL_RING" "$_t" "$_u" "$_x"; else printf '%s\t%s\tshow\t%s\n' "$PANEL_RING" "$_t" "$_x"; fi
        elif [ -n "$_next" ]; then printf '%s\t%s\tmore\t|%s|\n' "$PANEL_RING" "$_t" "$(rem_said "$_s")"; _next=''; fi   # short: the next one ahead; Enter opens the rest
    done < "$TMP/rem.rows"
    [ -s "$TMP/rem.rows" ] || printf -- '-\t%s\tshow\t||||none\n' "$(tl 'no reminders ahead')"
    printf '%s\t%s\tadd\n' "$PANEL_GO" "$(tl 'new reminder')"
}
panel_rows_bar() {   # the place, a check; then the size, the workspaces, the text labels, the tray and the motion, under no heading
    # (v0.193). A place is one word under its group, which the page's rows make one pick (rows.sh, B); the state line
    # keeps the words of a sentence. Then the pad's own group, the modules, and reset last
    _bpn=$(bar_place)
    for _bp in top bottom left right hidden; do
        _bpa=$_bp; [ "$_bp" != hidden ] || _bpa=off
        if [ "$_bp" = "$_bpn" ]; then printf '%s\t%s\tshow\tplace\n' "$PANEL_TICK" "$_bp"; else printf -- '-\t%s\t%s\tplace\n' "$_bp" "$_bpa"; fi
    done
    printf -- '-\tsize\tshow\t||||size\n-\tworkspaces\tshow\t||||workspaces\n'
    [ "$OS" = Darwin ] || [ "$DESKTOP" != sway ] || printf -- '-\tshow\tshow\t||||show\n'   # icons or names, the same row on three pages (#a5-cascade; text labels before)
    printf -- '-\tsystem tray\tshow\t||||tray\n-\tmotion\tshow\t||||motion\n'   # switches: the apps' icons at the bar's end; a number flowing to its new level
    # the pad, where minimized windows wait (v0.193), under that name (B): its place and size, as a drag sets them, its view and its header
    [ "$OS" = Darwin ] || printf -- '-\tplace\tshow\tminimized windows||||pad-place\n-\twidth\tshow\tminimized windows||||pad-width\n-\twidth at a side\tshow\tminimized windows||||pad-side\n-\theight\tshow\tminimized windows||||pad-height\n-\tshow\tshow\tminimized windows||||pad-show\n-\theader\tshow\tminimized windows||||pad-band\n'
    # the status's modules this machine has, a group's under its words, in the bar's order (v0.171): left and right
    # change how much of one the bar shows, Ctrl+Up and Ctrl+Down move it. Where sway's bar draws, it shows every one
    if [ -z "$(sparkbar_no_pins number)" ]; then
        arrange_rows | while IFS="$TAB" read -r _brn _brt _brg _brr; do printf -- '-\t%s\tshow\t%s||||module-%s\n' "$_brt" "$_brg" "$_brn"; done   # a module's row by its name
        printf -- '-\t%s\tmove default\n' "$(tl 'reset bar order')"   # the page's own action, its last row (#a6-home-redesign, line 132)
    fi
}
panel_rows_home() {   # home's settings (v0.193): its apps, its search, and what the composer offers; talk opens its own page in the dialog
    printf -- '-\tsize\tshow\t||||size\n'   # Home's own text size, under no heading as the bar's (#a5-cascade part b)
    printf -- '-\tshow\tshow\tapps||||show\n-\tapp spacing\tshow\tapps||||app-spacing\n'
    printf -- '-\tsearch by meaning\tshow\tsearch||||semantic\n'
    printf -- '-\tshow previews\tshow\tsearch||||previews\n'   # what a row shows, by itself, or on Space (#a6-home-redesign)
    printf -- '-\tclipboard history\tshow\tclipboard||||clipboard\n'
    printf -- '-\tattach\tshow\task||||attach\n-\tfile types\tshow\task||||types\n-\tmodel\tshow\task||||model\n'
    [ "$DIALOG_TALK" != yes ] || [ "$(accounts_ai)" = off ] || printf -- '-\ttalk\tshow\task||||talk\n'   # as the composer offers it: its page is the dialog's own
    [ -n "$(spark_bin)" ] || printf -- '-\t%s\tshow\task||||no-spark\n' "$(tl 'search by meaning, attach, model and talk need spark, which is not here')"
}
panel_rows_layout() {   # the saved layouts with a rename each, what spark also suggested last, the recent ones not saved, then save
    if [ -d "$LAYOUTS_DIR" ] && [ -n "$(ls -A "$LAYOUTS_DIR" 2>/dev/null)" ]; then
        for f in "$LAYOUTS_DIR"/*; do _w=$(layout_label "$f"); printf '%s\t%s\topen %s\tlayouts\n-\t%s\trename %s\n' "$PANEL_GO" "$_w" "${f##*/}" "$(tl 'rename %s' "$_w")" "${f##*/}"; done   # by the name it was saved under, and a new name for it
    else printf -- '-\tnone saved: save this workspace to keep one\tshow\t||||none-saved\n'; fi
    [ ! -f "$LAYOUT_LAST" ] || jq -r '.suggested // [] | .[]' "$LAYOUT_LAST" 2>/dev/null | while IFS= read -r a; do printf '%s\t%s\tadd %s\n' "$PANEL_GO" "$(tl 'also open %s' "$a")" "$a"; done   # what spark also suggested for the last layout, one Enter away
    # recent: the layouts opened lately and not saved, five at most
    kept_history layout | while IFS="$TAB" read -r _e _n; do
        [ ! -f "$LAYOUTS_DIR/$_n" ] || continue
        case $_n in layout-delete*|layout-rename*|layout-save*|layout-back*|layout-help*|-*|help) continue ;; esac
        _f=$(layout_kept_file "$_n") || continue
        printf '%s\t%s\topen %s\trecent|%s||%s\n' "$PANEL_GO" "$(layout_label "$_f")" "$_n" "$(kept_when "$_e")" "$_e"
    done | head -5
    ! wm_session || printf '%s\t%s\tsave\n' "$PANEL_GO" "$(tl 'save this workspace')"
}
panel_apps_grouped() {   # one catalog snapshot for a read's short and full rows
    panel_apps_known > "$TMP/apps.known"
    while IFS= read -r a; do
        _ag=$(app_group "$(awk -F '\t' -v n="$a" '$1 == n { print $5; exit }' "$TMP/entries" 2>/dev/null)")
        printf '%s\t%s\t%s\n' "$(app_group_order "$_ag")" "$_ag" "$a"
    done < "$TMP/apps.known" | sort -t "$TAB" -k1,1n -k3,3
}
panel_rows_apps() {   # a terminal window (as Super+Return), the apps a layout may open under their desktop entry's group (three unless full), then the pick
    printf '%s\tterminal\tterminal\n' "$PANEL_GO"
    read_once apps.grouped panel_apps_grouped | { _n=0; while IFS="$TAB" read -r _ao o a; do
            _n=$((_n + 1)); if [ "${2:-}" != full ] && [ "$_n" -gt 3 ]; then continue; fi
            printf '%s\t%s\topen %s\t%s\n' "$PANEL_GO" "$a" "$a" "$o"
        done; [ "${2:-}" = full ] || [ "$_n" -le 3 ] || printf -- '-\t%s\tmore\n' "$(tl '%s more' $((_n - 3)))"; }
    printf '%s\tchoose the allowed apps\tpick\n' "$PANEL_GO"
}

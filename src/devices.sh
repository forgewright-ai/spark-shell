# shellcheck extended-analysis=false
# --- devices: wifi, bluetooth and sound, as their tools answer
# sets: FIREWALL_RULE
# reads: BAR_SHADE BAR_STEPS DISTRO MODE OS REPO ROOT STATE_DIR TAB TMP YES
panel_lower() { printf '%s\n' "$*" | awk '{ print tolower($0) }'; }   # as awk lowers a list's names, so a name outside ASCII matches its own row
network_permission_files() {   # fixed source/destination pairs; receipts never supply a root path
    printf '%s\n' \
        'lib/dhcp.py usr/libexec/spark-shell/network/dhcp.py' \
        'lib/network.py usr/libexec/spark-shell/network/network.py' \
        'lib/network_root.py usr/libexec/spark-shell/network/network_root.py' \
        'template/usr/share/polkit-1/actions/ai.forgewright.spark-shell.network.policy usr/share/polkit-1/actions/ai.forgewright.spark-shell.network.policy'
}
network_permission_safe() {   # inspect metadata as the caller before any root write
    python3 -I -c 'import sys; sys.path.append(sys.argv[1]); from network_root import destination; destination(sys.argv[2])' "$REPO/lib" "$1" >/dev/null 2>&1
}
network_permission_owned() {   # an absent destination or exactly the installed bytes, on a safe native path
    network_permission_safe "$ROOT/$1" || return 1
    _npo=$(cat "$STATE_DIR/${2:-network}.helper/${1##*/}" 2>/dev/null) || _npo=absent
    _npo_native=absent
    [ -e "$ROOT/$1" ] || return 0
    _npo_native=$(sha256_of "$ROOT/$1") || return 1
    [ "$_npo_native" != "$_npo" ] || return 0
    # An intent precedes the root write. Retry/removal may recognize only its
    # exact before/after bytes, with the original or completed receipt intact.
    _npo_intent=$STATE_DIR/${2:-network}.helper/${1##*/}.intent
    [ -f "$_npo_intent" ] && [ "$(wc -l < "$_npo_intent" | tr -d ' ')" = 1 ] || return 1
    read -r _npo_old _npo_before _npo_after _npo_extra < "$_npo_intent" || return 1
    [ -z "$_npo_extra" ] || return 1
    for _npo_hash in "$_npo_old" "$_npo_before" "$_npo_after"; do
        [ "$_npo_hash" != absent ] || continue
        case $_npo_hash in ''|*[!0-9a-f]*) return 1 ;; esac
        [ "${#_npo_hash}" = 64 ] || return 1
    done
    [ "$_npo_after" != absent ] || return 1
    { [ "$_npo" = "$_npo_old" ] || [ "$_npo" = "$_npo_after" ]; } &&
        { [ "$_npo_native" = "$_npo_before" ] || [ "$_npo_native" = "$_npo_after" ]; }
}
network_permission_directories() {   # explicit modes for new fixed paths; never chmod a native directory
    case ${1:-network} in network) _np_dirs='' ;; firewall) _np_dirs='var var/lib var/lib/spark-shell' ;; *) return 1 ;; esac
    for _np_dir in '' usr usr/libexec usr/libexec/spark-shell usr/libexec/spark-shell/${1:-network} usr/share usr/share/polkit-1 usr/share/polkit-1/actions $_np_dirs; do
        network_permission_safe "$ROOT/$_np_dir/.spark-shell-network-directory" || return 1
        [ -d "$ROOT/$_np_dir" ] || root_do mkdir -m 0755 "$ROOT/$_np_dir" || return 1
        network_permission_safe "$ROOT/$_np_dir/.spark-shell-network-directory" || return 1
    done
}
native_permission_files() {
    case $1 in
        network) network_permission_files ;;
        firewall) firewall_permission_files ;;
        *) return 1 ;;
    esac
}
native_permissions_apply() {   # install one of the two fixed native helper sets
    case $1 in network|firewall) _np_domain=$1 ;; *) return 1 ;; esac
    command -v pkexec >/dev/null 2>&1 || { row todo "$_np_domain" "native $_np_domain operations need polkit and pkexec"; return 0; }
    native_permission_files "$_np_domain" > "$TMP/$_np_domain.permissions"
    _np_change=''
    while read -r _np_src _np_dst; do
        if ! network_permission_owned "$_np_dst" "$_np_domain"; then
            row todo "$_np_domain" "the native helper or policy changed; it is preserved (/$_np_dst)"; return 0
        fi
        [ -e "$ROOT/$_np_dst" ] && [ "$(sha256_of "$ROOT/$_np_dst")" = "$(sha256_of "$REPO/$_np_src")" ] || _np_change=1
        [ ! -f "$STATE_DIR/$_np_domain.helper/${_np_dst##*/}.intent" ] || _np_change=1
    done < "$TMP/$_np_domain.permissions"
    [ -n "$_np_change" ] || { ok "$_np_domain" "native $_np_domain changes use administrator authentication"; return 0; }
    need "$_np_domain" "install the fixed native $_np_domain helper and polkit policy (sudo)" && seat_root on "the $_np_domain helper" || return 0
    network_permission_directories "$_np_domain" || { row todo "$_np_domain" 'the native helper directories need administrator review; existing permissions are preserved'; return 1; }
    mkdir_private "$STATE_DIR/$_np_domain.helper"
    while read -r _np_src _np_dst; do
        network_permission_owned "$_np_dst" "$_np_domain" || { row todo "$_np_domain" "the native helper or policy changed during installation; it is preserved (/$_np_dst)"; return 0; }
        _np_before=$_npo_native; _np_old=$_npo
        _np_sha=$(sha256_of "$REPO/$_np_src"); _np_mode=0644
        case $_np_dst in */network/network_root.py|*/firewall/firewall_root.py) _np_mode=0755 ;; esac
        _np_record=$STATE_DIR/$_np_domain.helper/${_np_dst##*/}
        # Bind the intent to the bytes and receipt already proved owned.
        # A later arbitrary hash must never become an accepted "before".
        network_permission_owned "$_np_dst" "$_np_domain" && [ "$_npo_native" = "$_np_before" ] && [ "$_npo" = "$_np_old" ] \
            || { row todo "$_np_domain" "the native helper changed before installation; it is preserved (/$_np_dst)"; return 0; }
        printf '%s %s %s\n' "$_np_old" "$_np_before" "$_np_sha" > "$_np_record.intent.new"
        mv "$_np_record.intent.new" "$_np_record.intent"
        network_permission_owned "$_np_dst" "$_np_domain" && [ "$_npo_native" = "$_np_before" ] \
            || { row todo "$_np_domain" "the native helper changed before installation; it is preserved (/$_np_dst)"; return 0; }
        root_swap "$REPO/$_np_src" "$ROOT/$_np_dst" "$_np_mode" "$_np_sha" || return 1
        printf '%s\n' "$_np_sha" > "$STATE_DIR/$_np_domain.helper/${_np_dst##*/}.new"
        mv "$STATE_DIR/$_np_domain.helper/${_np_dst##*/}.new" "$STATE_DIR/$_np_domain.helper/${_np_dst##*/}"
        rm -f "$_np_record.intent"
    done < "$TMP/$_np_domain.permissions"
    ok "$_np_domain" "native $_np_domain changes require a fresh administrator authorization"
}
native_permissions_off() {   # remove only recorded files whose native contents still match
    case $1 in network|firewall) _np_domain=$1 ;; *) return 1 ;; esac
    [ -d "$STATE_DIR/$_np_domain.helper" ] || return 0
    need "$_np_domain" "remove the native $_np_domain helper and policy as installed (sudo)" && seat_root off "the $_np_domain helper" || return 0
    native_permission_files "$_np_domain" > "$TMP/$_np_domain.permissions"
    while read -r _np_src _np_dst; do
        [ -f "$STATE_DIR/$_np_domain.helper/${_np_dst##*/}" ] || [ -f "$STATE_DIR/$_np_domain.helper/${_np_dst##*/}.intent" ] || continue
        if ! network_permission_owned "$_np_dst" "$_np_domain"; then
            row todo "$_np_domain" "the native helper or policy changed; it is preserved (/$_np_dst)"; continue
        fi
        if root_do rm -f "$ROOT/$_np_dst"; then rm -f "$STATE_DIR/$_np_domain.helper/${_np_dst##*/}" "$STATE_DIR/$_np_domain.helper/${_np_dst##*/}.intent"
        else row todo "$_np_domain" "/$_np_dst stays -- spark-shell off desktop again"; fi
    done < "$TMP/$_np_domain.permissions"
}
network_permissions_apply() {
    [ "$OS" = Linux ] && command -v dhcpcd >/dev/null 2>&1 || return 0
    native_permissions_apply network
}
network_permissions_off() { native_permissions_off network; }
firewall_permission_files() {
    for _fp_name in firewall_root network_root firewall_nft firewall_readback firewall firewall_owners firewall_identity firewall_journal firewall_transaction firewall_state; do
        printf 'lib/%s.py usr/libexec/spark-shell/firewall/%s.py\n' "$_fp_name" "$_fp_name"
    done
    printf '%s\n' 'template/usr/share/polkit-1/actions/ai.forgewright.spark-shell.firewall.policy usr/share/polkit-1/actions/ai.forgewright.spark-shell.firewall.policy'
}
FIREWALL_RULE=etc/polkit-1/rules.d/50-spark-shell-firewall.rules
firewall_permissions_apply() {
    [ "$OS" = Linux ] || return 0
    command -v nft >/dev/null 2>&1 || { row todo firewall 'the firewall needs the nftables package, which is not installed'; return 0; }
    native_permissions_apply firewall || return 1
    firewall_rule_apply
}
firewall_permissions_off() {
    if [ -d "$ROOT/var/lib/spark-shell/firewall" ]; then
        row todo firewall 'native firewall state and its permission helper are preserved for authorized recovery'
        return 0
    fi
    firewall_rule_off
    native_permissions_off firewall
}
native_permissions_current() {   # native_permissions_current DOMAIN -> 0 when every helper file is in place as this release has it
    native_permission_files "$1" | while read -r _nc_src _nc_dst; do
        [ -f "$ROOT/$_nc_dst" ] && [ "$(sha256_of "$ROOT/$_nc_dst")" = "$(sha256_of "$REPO/$_nc_src")" ] || exit 1
    done
}
firewall_setup_need() {   # -> what the firewall still needs from spark-shell on desktop, in a few words; nothing when it is set up
    command -v nft >/dev/null 2>&1 || { echo 'the nftables package is not installed'; return 0; }
    command -v pkexec >/dev/null 2>&1 || { echo 'polkit is not installed'; return 0; }
    native_permissions_current firewall || { echo 'its helper is missing or out of date'; return 0; }
    ! firewall_rule_needed || [ -s "$STATE_DIR/firewall.polkit" ] || echo 'its status needs a polkit rule here'
}
firewall_check() {   # the firewall row of check
    _fcn=$(firewall_setup_need)
    if [ -n "$_fcn" ]; then chk firewall warn "the firewall is not set up: $_fcn" "spark-shell on desktop"
    else chk firewall ok "the firewall is read and changed through its helper"; fi
}
firewall_rule_needed() { [ ! -d "$ROOT/run/systemd/seats" ]; }   # no logind here (elogind makes the folder too): polkit sees no active session
firewall_rule_apply() {   # the status read's rule where no logind says who sits at the screen; as storage_apply writes the drives' rule
    firewall_rule_needed || { firewall_rule_off; return 0; }
    [ -d "$STATE_DIR/firewall.helper" ] || return 0   # the helper it lets you ask is not here
    render_sed "s|@USER@|$(esc "$(id -un)")|g" "$REPO/template/$FIREWALL_RULE" > "$TMP/firewall.rules"; _fr=$(cksum < "$TMP/firewall.rules")
    _recorded=$(cat "$STATE_DIR/firewall.polkit" 2>/dev/null) || _recorded=''
    if [ -e "$ROOT/$FIREWALL_RULE" ] || [ -L "$ROOT/$FIREWALL_RULE" ]; then
        if [ -L "$ROOT/$FIREWALL_RULE" ] || [ -z "$_recorded" ] || [ "$(cksum < "$ROOT/$FIREWALL_RULE" 2>/dev/null)" != "$_recorded" ]; then
            row todo firewall "the native firewall policy rule changed; it is preserved (/$FIREWALL_RULE)"; return 0
        fi
        if [ "$_recorded" = "$_fr" ]; then ok firewall "you read the firewall's status without a password (/$FIREWALL_RULE)"; return 0; fi
    fi
    need firewall "let $(id -un) read the firewall's status: /$FIREWALL_RULE (polkit, sudo)" && seat_root on "the firewall's status" || return 0
    if root_try "$TMP/firewall.rules" "$ROOT/$FIREWALL_RULE" 0644; then
        mkdir_private "$STATE_DIR"; printf '%s\n' "$_fr" > "$STATE_DIR/firewall.polkit"
        ok firewall "you read the firewall's status without a password (/$FIREWALL_RULE)"
    else row todo firewall "the polkit rule could not be written${root_why:+: $root_why} -- spark-shell on desktop again"; acting=0; fi
}
firewall_rule_off() {   # by the record only
    [ -e "$STATE_DIR/firewall.polkit" ] || return 0
    if [ ! -e "$ROOT/$FIREWALL_RULE" ] && [ ! -L "$ROOT/$FIREWALL_RULE" ]; then rm -f "$STATE_DIR/firewall.polkit"; return 0; fi
    if [ -L "$ROOT/$FIREWALL_RULE" ] || [ "$(cksum < "$ROOT/$FIREWALL_RULE" 2>/dev/null)" != "$(cat "$STATE_DIR/firewall.polkit")" ]; then
        row todo firewall "the native firewall policy rule changed; it is preserved (/$FIREWALL_RULE)"; return 0
    fi
    need firewall "the polkit rule for the firewall's status removed, as spark-shell wrote it (sudo)" || return 0
    seat_root off "the firewall's status" || return 0
    if root_do rm -f "$ROOT/$FIREWALL_RULE"; then rm -f "$STATE_DIR/firewall.polkit"; row ok firewall "the polkit rule for the firewall's status is gone"
    else row todo firewall "/$FIREWALL_RULE stays -- spark-shell off desktop again"; fi
}
panel_bars() { bar_bars_plain "$1"; }
bar_bars_plain() {   # bar_bars_plain LEVEL (0-4) -> the four rising bars as text, the unlit ones as a light shade
    i=1; out=''
    for s in $BAR_STEPS; do
        if [ "$i" -gt "$1" ]; then out="$out$BAR_SHADE"; else out="$out$(printf "$s")"; fi
        i=$((i + 1))
    done
    printf '%s' "$out"
}
panel_secret() {   # panel_secret PROMPT -> what was typed, unseen; nothing when there is no terminal
    [ -t 0 ] || return 0
    printf '%s' "$1" > /dev/tty
    stty -echo 2>/dev/null; IFS= read -r _s </dev/tty || _s=''; stty echo 2>/dev/null; echo >/dev/tty
    printf '%s' "$_s"
}

# --- wifi
wifi_if() { bar_wireless | sed -n 1p; }
wifi_iwd_running() {   # iwctl itself can activate iwd and take the radio
    if command -v dbus-send >/dev/null 2>&1; then
        dbus-send --system --print-reply --reply-timeout=2000 --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:net.connman.iwd 2>/dev/null | grep -q 'boolean true'
    else pgrep -x iwd >/dev/null 2>&1; fi
}
wifi_tool() {   # -> nmcli | iwctl | wpa_cli | nothing; asked once a rows read
    [ -z "${WIFI_TOOL_READ:-}" ] || { [ -z "$WIFI_TOOL_NOW" ] || echo "$WIFI_TOOL_NOW"; return 0; }
    _i=$(wifi_if); [ -n "$_i" ] || return 0
    if command -v nmcli >/dev/null 2>&1 && nmcli -t -f RUNNING general 2>/dev/null | grep -qx running && [ "$(nmcli -g GENERAL.NM-MANAGED device show "$_i" 2>/dev/null)" = yes ]; then echo nmcli
    elif command -v iwctl >/dev/null 2>&1 && wifi_iwd_running && iwctl station "$_i" show 2>/dev/null | wifi_strip | grep -q '^State[[:space:]]'; then echo iwctl
    elif command -v wpa_cli >/dev/null 2>&1 && wpa_cli -i "$_i" status >/dev/null 2>&1; then echo wpa_cli
    fi
}
wifi_owner() {   # -> the network manager here, or nothing
    for _cmd in nmcli iwctl wpa_cli NetworkManager iwd wpa_supplicant dhcpcd connmand wicked; do
        if command -v "$_cmd" >/dev/null 2>&1; then echo "$_cmd"; return; fi
    done
    for _file in "$ROOT"/etc/systemd/network/*.network "$ROOT"/usr/lib/systemd/network/*.network; do
        [ ! -f "$_file" ] || { echo systemd-networkd; return; }
    done
    if grep -Eq '^iface[[:space:]]+[^[:space:]]+[[:space:]]+inet[[:space:]]+(dhcp|static)' "$ROOT/etc/network/interfaces" 2>/dev/null; then echo ifupdown; fi
}
wifi_offer() {
    [ "$OS" != Darwin ] && [ -z "$(wifi_owner)" ] || return 1
    case $DISTRO in
        debian) echo network-manager ;; arch) echo networkmanager ;;
        void|fedora|opensuse) echo NetworkManager ;; *) return 1 ;;
    esac
}
wifi_setup() {
    _package=$(wifi_offer) || { echo 'a network manager already runs this machine; another is not installed over it'; return 1; }
    if [ "$MODE" = dry ]; then echo "would install $_package and start its service"; return; fi
    root_can || { echo 'network setup needs system permission: run spark-shell desktop network setup at a terminal'; return 1; }
    pkg_install "$_package" || { echo "$_package could not be installed"; return 1; }
    case $(init_shape) in
        systemd) root_do systemctl enable --now NetworkManager || return 1 ;;
        runit)
            for _service in dbus NetworkManager; do
                [ -d "$ROOT/etc/sv/$_service" ] || { echo "the $_service service is missing"; return 1; }
                root_do mkdir -p "$ROOT/var/service" || return 1
                [ -e "$ROOT/var/service/$_service" ] || root_do ln -s "$ROOT/etc/sv/$_service" "$ROOT/var/service/$_service" || return 1
                root_do sv up "$ROOT/var/service/$_service" || return 1
            done
            if grep -q '^network:' "$ROOT/etc/group" 2>/dev/null && ! in_group network "$(id -un)"; then
                root_do usermod -aG network "$(id -un)" || return 1
                echo 'network group membership takes effect at the next login'
            fi ;;
        *) echo 'installed; enable NetworkManager with the native service manager'; return 1 ;;
    esac
    echo 'the native network manager is installed and running'
}
wifi_level() { case $1 in ''|-|*[!0-9-]*|?*-*) echo 0; return ;; esac; _l=$(( ($1 + 100) * 2 )); [ "$_l" -ge 0 ] || _l=0; [ "$_l" -le 100 ] || _l=100; echo $(( (_l + 12) / 25 )); }   # wifi_level DBM -> 0..4
wifi_strip() { sed 's/\x1b\[[0-9;]*m//g; s/^[ >]*//; s/ *$//'; }   # iwctl's colors and marks off
wifi_connected() {   # -> the network in use, or nothing
    case $(wifi_tool) in
        nmcli) nmcli -t -e yes -f IN-USE,SSID dev wifi list 2>/dev/null | awk -F: '$1 == "*" { sub(/^[^:]*:/, ""); gsub(/\\:/, ":"); print; exit }' ;;
        iwctl) iwctl station "$(wifi_if)" show 2>/dev/null | wifi_strip | awk '$1 == "Connected" && $2 == "network" { $1 = ""; $2 = ""; sub(/^ +/, ""); print; exit }' ;;
        wpa_cli) wpa_cli -i "$(wifi_if)" status 2>/dev/null | sed -n 's/^ssid=//p' | sed -n 1p ;;
    esac | scrub_text   # a network's name is anyone's words: no escape reaches a screen
}
wifi_scan() {   # -> NAME<tab>LEVEL<tab>SECURED per network around, strongest first; kept for a minute, a thin scan for ten seconds
    panel_cache wifi.scan 60 wifi_scan_now | tee "$TMP/wifi.last"
    [ "$(grep -c '' "$TMP/wifi.last")" -ge 2 ] || panel_age wifi.scan 50
}
wifi_scan_now() {
    case $(wifi_tool) in
        nmcli) nmcli -t -e yes -f SIGNAL,SECURITY,SSID dev wifi list --rescan auto 2>/dev/null \
            | awk -F: -v OFS=: '{ sig = $1; sec = ($2 == "" || $2 == "--") ? 0 : 1; $1 = ""; $2 = ""; sub(/^::/, ""); gsub(/\\:/, ":"); if ($0 != "") print $0 "\t" int((sig + 12) / 25) "\t" sec }' ;;   # OFS=:: the two fields cleared leave::NAME, never two spaces before it
        iwctl) iwctl station "$(wifi_if)" scan >/dev/null 2>&1; sleep 2
            iwctl station "$(wifi_if)" get-networks 2>/dev/null | wifi_strip | awk 'NR > 4 && NF >= 3 { s = $NF; l = gsub(/\*/, "*", s); sec = ($(NF - 1) == "open") ? 0 : 1; n = ""; for (i = 1; i <= NF - 2; i++) n = n (n == "" ? "" : " ") $i; if (n != "") print n "\t" l "\t" sec }' ;;
        wpa_cli) wpa_cli -i "$(wifi_if)" scan >/dev/null 2>&1; sleep 2
            wpa_cli -i "$(wifi_if)" scan_results 2>/dev/null | awk -F '\t' 'NR > 1 && $5 != "" { sec = ($4 ~ /WPA|WEP|PSK|SAE/) ? 1 : 0; print $5 "\t" $3 "\t" sec }' \
            | while IFS="$TAB" read -r n dbm sec; do printf '%s\t%s\t%s\n' "$n" "$(wifi_level "$dbm")" "$sec"; done ;;
    esac | awk -F '\t' '!seen[$1]++ || $2 > best[$1] { best[$1] = $2; sec[$1] = $3 } END { for (n in best) print n "\t" best[n] "\t" sec[n] }' | scrub_text | sort -t "$TAB" -k2,2nr -k1,1
}
wifi_session_start() {   # one observer per Wi-Fi provider, before its first discovery
    WIFI_SESSION_PID=''; SPARK_SHELL_WIFI_SESSION=''
    rm -f "$TMP/wifi.session"
    _wsm=$(wifi_tool); _wsi=$(wifi_if)
    [ -n "$_wsm" ] && [ -n "$_wsi" ] || return 0
    _wsp=$(exec sh -c 'echo "$PPID"')   # this shell's pid, the observer's parent: in a subshell $$ names another
    ( provide_close_authority; exec python3 "$REPO/lib/wifi_session.py" "$_wsm" "$_wsi" "$TMP" "$_wsp" ) </dev/null >/dev/null 2>&1 3>&- 4<&- 5>&- 6<&- 7<&- 8>&- & WIFI_SESSION_PID=$!
    _wst=0
    while [ ! -f "$TMP/wifi.session" ] && kill -0 "$WIFI_SESSION_PID" 2>/dev/null && [ "$_wst" -lt 50 ]; do sleep .1; _wst=$((_wst + 1)); done
    if [ -f "$TMP/wifi.session" ]; then
        IFS= read -r SPARK_SHELL_WIFI_SESSION < "$TMP/wifi.session"
        export SPARK_SHELL_WIFI_SESSION
    else wifi_session_stop; fi
}
wifi_session_stop() {
    [ -z "${WIFI_SESSION_PID:-}" ] || { kill "$WIFI_SESSION_PID" 2>/dev/null || :; wait "$WIFI_SESSION_PID" 2>/dev/null || :; }
    WIFI_SESSION_PID=''; unset SPARK_SHELL_WIFI_SESSION
}
wifi_session_refresh() {
    if [ -n "${WIFI_SESSION_PID:-}" ] && ! proc_ended "$WIFI_SESSION_PID"; then return 0; fi
    wifi_session_stop; wifi_session_start
}
wifi_session_read() {
    # Watchers have their own TMP; the provider owns this shared locator file.
    if [ -n "${WIFI_SESSION_FILE:-}" ] && [ -f "$WIFI_SESSION_FILE" ]; then
        IFS= read -r SPARK_SHELL_WIFI_SESSION < "$WIFI_SESSION_FILE"; export SPARK_SHELL_WIFI_SESSION
    fi
}
wifi_profiles() { read_once wifi.profiles wifi_profiles_now; }
wifi_profiles_now() { wifi_session_read; python3 "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" list; }
wifi_access_points() { read_once wifi.points wifi_access_points_now; }
wifi_access_points_now() { wifi_session_read; python3 "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" around; }
wifi_interface() { wifi_session_read; python3 "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" interface; }
wifi_profile_selected() { python3 "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" show "$1"; }
wifi_is_ref() {   # profile references cannot be confused with a valid 32-byte SSID
    case $1 in
        wifi:*:*|wifi-ap:*:*|wifi-device:*:*) _wl=${1#*:}; _wr=${_wl#*:}; _wl=${_wl%%:*}; [ "${#_wl}" = 32 ] && [ "${#_wr}" = 64 ] || return 1; case $_wl$_wr in *[!a-f0-9]*) return 1 ;; esac ;;
        wifi:*) _wr=${1#wifi:}; [ "${#_wr}" = 64 ] || return 1; case $_wr in *[!a-f0-9]*) return 1 ;; esac ;;
        *) return 1 ;;
    esac
}
wifi_profile_act() {   # ACTION EXACT-REF -- native public profile identity, never its label
    [ "$MODE" != dry ] || { echo "would $1 the selected native Wi-Fi target"; return 0; }
    _wpr=0
    if [ "$1" = hidden ]; then
        printf '%s\n' "${3:-}" | python3 "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" hidden "$2" "--ssid=$4" --security "$5" > "$TMP/wifi.result" || _wpr=$?
    elif [ "$1" = join ]; then
        printf '%s\n' "${3:-}" | python3 "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" join "$2" > "$TMP/wifi.result" || _wpr=$?
    else
        wifi_session_read
        python3 "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" "$1" "$2" > "$TMP/wifi.result" || _wpr=$?
    fi
    jq -r '.undo // empty' "$TMP/wifi.result" > "$TMP/network.undo"
    jq -r '.status // "unconfirmed"' "$TMP/wifi.result" > "$TMP/action.status"
    jq -r '.receipt // "the Wi-Fi result could not be confirmed"' "$TMP/wifi.result"
    panel_forget wifi.scan
    return "$_wpr"
}
wifi_connect() {   # an exact native profile or access point; credentials arrive on stdin
    wifi_is_ref "$1" || { echo 'select an exact native access point or saved profile from the current networks'; return 1; }
    case $1 in
        wifi-ap:*) wifi_profile_act join "$1" "${2:-}" ;;
        *) wifi_profile_act connect "$1" ;;
    esac
}
wifi_disconnect() {   # -> one line
    if [ -n "${1:-}" ]; then wifi_profile_act disconnect "$1"; return; fi
    _i=$(wifi_if); _c=$(wifi_connected)
    case $(wifi_tool) in
        nmcli) nmcli dev disconnect "$_i" >/dev/null 2>&1 ;;
        iwctl) iwctl station "$_i" disconnect >/dev/null 2>&1 ;;
        wpa_cli) wpa_cli -i "$_i" disconnect >/dev/null 2>&1 ;;
        *) echo "no tool answers for wifi (nmcli, iwctl or wpa_cli)"; return 1 ;;
    esac || { echo "could not disconnect"; return 1; }
    [ -z "$(wifi_connected)" ] || { echo 'the wifi disconnect could not be confirmed'; return 1; }
    echo "disconnected${_c:+ from $_c}"
}
wifi_forget() {   # an exact native profile from discovery, never a label
    wifi_is_ref "$1" || { echo 'select the exact saved Wi-Fi profile from the current networks'; return 1; }
    wifi_profile_act forget "$1"
}

# --- the network settings
network_action() (   # ACTION "DEVICE key=value..." [check] [SECTION]
    _action=$1; _value=$2; _check=${3:-}
    case $_action:$_value in
        restore:wifi-join:*)
            [ "${4:-}" = wifi ] || { echo 'a Wi-Fi join receipt belongs to Wi-Fi recovery'; return 1; }
            wifi_session_read
            if [ "$_check" = check ]; then
                python3 "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" show-recovery "$_value" >/dev/null
            elif [ "$MODE" = dry ]; then echo 'would recover the selected native Wi-Fi connection'
            else wifi_profile_act restore "$_value"; fi
            return ;;
    esac
    set -f
    # shellcheck disable=SC2086   # validated tokens; never evaluated as shell
    set -- $_value
    [ "$#" -ge 1 ] || { echo 'choose a native network interface'; return 1; }
    _device=$1; shift
    case $_action in
        address) [ "$#" = 2 ] && case $1:$2 in address=*:gateway=*) true ;; *) false ;; esac || { echo 'address takes a prefix and gateway'; return 1; }; set -- "${1#address=}" "${2#gateway=}" ;;
        dns) [ "$#" = 1 ] && case $1 in servers=*) true ;; *) false ;; esac || { echo 'dns takes servers'; return 1; }; set -- "${1#servers=}" ;;
        auto|restore) [ "$#" = 0 ] || return 1 ;;
        *) return 1 ;;
    esac
    if [ "$_check" = check ]; then python3 "$REPO/lib/network.py" --state "$STATE_DIR/network" --check "$_action" "$_device" "$@"; return; fi
    if [ "$MODE" = dry ]; then echo "would change native network settings for $_device"; return; fi
    python3 "$REPO/lib/network.py" --state "$STATE_DIR/network" "$_action" "$_device" "$@" > "$TMP/network.result" 2> "$TMP/network.error" || {
        jq -r '.status // "unconfirmed"' "$TMP/network.result" > "$TMP/action.status"
        cat "$TMP/network.error"; return 1;
    }
    jq -r .receipt "$TMP/network.result"
    jq -r '.undo // empty' "$TMP/network.result" > "$TMP/network.undo"
)
network_live() {   # IF -> what the interface holds now, JSON: {up, ipv4: {addresses, dynamic, local, gateway}, ipv6: {...}, dns: {ipv4, ipv6}}
    # The kernel's own answer, so the page reads the same whoever runs the network. A local resolver in
    # resolv.conf (systemd-resolved) is asked which servers it uses for this link.
    _nld=$(awk '$1 == "nameserver" { print $2 }' "$ROOT/etc/resolv.conf" 2>/dev/null | paste -sd ' ' -)
    case " $_nld" in
        *' 127.'*|*' ::1'*) ! command -v resolvectl >/dev/null 2>&1 || _nld=$(resolvectl dns "$1" 2>/dev/null | sed 's/^[^:]*: *//' | paste -sd ' ' -) ;;
    esac
    { ip -j addr show dev "$1" 2>/dev/null || echo '[]'; ip -j -4 route show default dev "$1" 2>/dev/null || echo '[]'; ip -j -6 route show default dev "$1" 2>/dev/null || echo '[]'; } |
        jq -cs --arg dns "$_nld" '
            (.[0][0] // {}) as $link |
            def held($family; $routes):
                [($link.addr_info // [])[] | select(.family == $family and (.deprecated | not))] as $all |
                ([$all[] | select(.scope == "global" or .scope == "site")] | if length > 0 or $family == "inet" then . else [$all[] | select(.scope == "link")] end) as $shown |
                {addresses: [$shown[] | "\(.local)/\(.prefixlen)"], dynamic: any($shown[]; .dynamic == true), local: (($shown | length) > 0 and all($shown[]; .scope == "link")),
                 gateway: (($routes // [])[0].gateway // "")};
            ($dns | split(" ") | map(select(length > 0) | sub("%.*$"; ""))) as $servers |
            {up: ($link.operstate == "UP"), ipv4: held("inet"; .[1]), ipv6: held("inet6"; .[2]),
             dns: {ipv4: [$servers[] | select(test(":") | not)], ipv6: [$servers[] | select(test(":"))]}}' 2>/dev/null ||
        echo '{"up":false,"ipv4":{"addresses":[],"dynamic":false,"local":false,"gateway":""},"ipv6":{"addresses":[],"dynamic":false,"local":false,"gateway":""},"dns":{"ipv4":[],"ipv6":[]}}'
}
provide_network_rows() {   # SECTION DEVICE -> one connection's page, JSON: what it holds now, then the changes this machine's manager takes
    _ns=$1; _ni=$2
    case $_ns in lan) _interfaces=$(bar_wired) ;; wifi) _interfaces=$(bar_wireless) ;; *) return 1 ;; esac
    printf '%s\n' "$_interfaces" | grep -qxF -- "$_ni" || return 1
    network_live "$_ni" > "$TMP/network.live"
    : > "$TMP/network.families"
    for _nf in ipv4 ipv6; do
        _show=show; [ "$_nf" != ipv6 ] || _show=show6; _nw=''
        if ! python3 "$REPO/lib/network.py" --state "$STATE_DIR/network" "$_show" "$_ni" > "$TMP/network.show" 2> "$TMP/network.error"; then
            # where nothing takes this family's settings (absent) the page is what the interface holds; any other refusal is said
            [ "$(jq -r '.status // empty' "$TMP/network.show" 2>/dev/null)" = absent ] || _nw=$(cat "$TMP/network.error" | scrub_text)
            echo null > "$TMP/network.show"
        fi
        jq -c --arg s "$_ns" --arg f "$_nf" --arg why "$_nw" --slurpfile live "$TMP/network.live" '
            . as $shown | $live[0] as $live | $live[$f] as $now |
            (if $shown then $shown.settings else null end) as $v |
            (if $shown then $shown.target else null end) as $target |
            (if $v == null then (if ($now.addresses | length) == 0 then "no address" elif $now.local then "link-local only" elif $now.dynamic then "automatic" else "fixed" end)
             else ({auto: "automatic", dhcp: "automatic", manual: "fixed", disabled: "off", ignore: "off", "link-local": "link-local only"}[$v[$f + ".method"]] // $v[$f + ".method"]) end) as $method |
            (if ($now.addresses | length) > 0 then $now.addresses
             elif $v != null then [($v[$f + ".addresses"] // "") | split(",")[] | gsub("^ +| +$"; "") | select(length > 0)] else [] end) as $addresses |
            (if $now.gateway != "" then $now.gateway elif $v != null then ($v[$f + ".gateway"] // "") else "" end) as $gateway |
            ([{id: "method", text: ($f + " " + $method)}]
             + [$addresses | to_entries[] | {id: (if .key == 0 then "address" else "address-" + (.key + 1 | tostring) end), text: ("address " + .value)}]
             + (if $gateway != "" then [{id: "gateway", text: ("gateway " + $gateway)}] else [] end)
             + ((if ($live.dns[$f] | length) > 0 then $live.dns[$f]
                 elif $v != null then [($v[$f + ".dns"] // "") | split(",")[] | gsub("^ +| +$"; "") | select(length > 0)] else [] end) as $servers
                | (if ($live.dns[$f] | length) > 0 and $v != null and $v[$f + ".ignore-auto-dns"] != "yes" then {columns: ["automatic"]} else {} end) as $how
                | [$servers | to_entries[] | {id: (if .key == 0 then "dns" else "dns-" + (.key + 1 | tostring) end), text: ("DNS " + .value)} + $how])
             + (if $v != null and $shown.mutable != false then
                    [{id: "set-address", text: ("set a fixed " + $f + " address"), tool: {name: ($s + "_address"), arguments: {device: $target, address: "", gateway: "none"}, ask: ["address", "gateway"]}},
                     {id: "automatic", text: ("use automatic " + $f + " address"), tool: {name: ($s + "_auto"), arguments: {device: $target}}},
                     {id: "set-dns", text: ("set " + $f + " DNS servers"), tool: {name: ($s + "_dns"), arguments: {device: $target, servers: "auto"}, ask: ["servers"]}}]
                else [] end)
             + (if $v != null and $shown.mutable == false then   # the reason in its two halves, since a row is cut at the width of the window
                    [($shown.why // "its settings are not changed from here") | split(": ") | to_entries[]
                     | {id: (if .key == 0 then "held" else "held-" + (.key + 1 | tostring) end), text: .value, muted: true}]
                elif $why != "" then [{id: "held", text: $why, muted: true}] else [] end))
            | map(.group = $f | .id = ((if $f == "ipv4" then "" else "ipv6:" end) + .id) | if .tool then .tool.said = .text else . end)' "$TMP/network.show" >> "$TMP/network.families"
    done
    jq -cs --arg i "$_ni" --slurpfile live "$TMP/network.live" \
        '{title: ("network " + $i), state: (if $live[0].up then "connected" else "not connected" end), rows: add} | .short = [.rows[].id]' "$TMP/network.families"
}
layout_network() {
    [ "$OS" != Darwin ] || refuse 'macOS owns its network settings'
    _network_family=''; _network_show=show
    case ${1:-} in ipv4|ipv6) _network_family=$1; [ "$1" != ipv6 ] || _network_show=show6; shift ;; esac
    case ${1:-} in
        setup)
            if [ "$MODE" != dry ] && [ "$YES" != 1 ]; then step_yes "install NetworkManager" || refuse 'network setup unchanged (use --yes to confirm)'; fi
            wifi_setup; return ;;
        show) [ "$#" = 2 ] || refuse 'network show takes an interface'; python3 "$REPO/lib/network.py" --state "$STATE_DIR/network" "$_network_show" "$2"; return ;;
        address) [ "$#" = 4 ] || refuse 'network address takes an interface, address with prefix and gateway (or none)'; _nv="$2 address=$3 gateway=$4" ;;
        dns) [ "$#" = 3 ] || refuse 'network dns takes an interface and servers (comma separated, or auto)'; _nv="$2 servers=$3" ;;
        auto|restore) [ "$#" = 2 ] || refuse "network $1 takes one value"; _nv=$2 ;;
        *) refuse 'network takes setup, show, address, auto, dns or restore' ;;
    esac
    if [ "$1" != restore ]; then
        _nd=${_nv%% *}
        case $_network_family:$_nd in ipv6:net:*|ipv4:net6:*) refuse 'the selected native connection belongs to a different IP family' ;; esac
        case $_nd in net:*:*|net6:*:*) ;; *)
            _nt=$(python3 "$REPO/lib/network.py" --state "$STATE_DIR/network" "$_network_show" "$_nd" | jq -er .target) || return 1
            _nv=$_nt${_nv#"$_nd"} ;;
        esac
        _ni=${_nv%% *}; _ni=${_ni#*:}; _ni=${_ni%:*}
    else case $_nv in *[!0-9a-f]*) _ni='' ;; *) _ni=$(jq -r '.device // empty' "$STATE_DIR/network/$_nv.json" 2>/dev/null) || _ni='' ;; esac; fi
    # the undo is replayed through the gate of the section journaled, which holds a receipt to its own interfaces
    _nsec=lan; if [ -n "$_ni" ] && bar_wireless | grep -qxF -- "$_ni"; then _nsec=wifi; fi
    network_action "$1" "$_nv" check || return 1
    if [ "$MODE" != dry ] && [ "$YES" != 1 ]; then step_yes "change native network settings (the connection may drop)" || refuse 'network settings unchanged (use --yes to confirm)'; fi
    panel_group_begin; panel_step "$_nsec" "$1" "$_nv"; _rc=$?; panel_group_end; return "$_rc"
}

# --- bluetooth
bt_running() { read_once bt.running bt_running_now; }   # bluez answers on the system bus
bt_running_now() {
    if command -v dbus-send >/dev/null 2>&1; then
        dbus-send --system --print-reply --reply-timeout=2000 --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:org.bluez 2>/dev/null | grep -q 'boolean true'
    else pgrep -x bluetoothd >/dev/null 2>&1; fi
}
bt_check() {
    if ! command -v bluetoothctl >/dev/null 2>&1; then chk bluetooth warn "bluez is not installed" "spark-shell on desktop"
    elif ! bt_running; then chk bluetooth warn "bluetoothd is not running" "spark-shell on desktop"
    elif ! python3 -c 'import dbus; from gi.repository import GLib' >/dev/null 2>&1; then chk bluetooth warn "pairing needs the native Python D-Bus bindings" "spark-shell on desktop"
    else chk bluetooth ok "bluetoothd runs; native pairing questions are available"; fi
}
bt_apply() {   # the distribution's bluetooth service enabled and started
    command -v bluetoothctl >/dev/null 2>&1 || { skip bluetooth "bluez is not installed yet"; return; }
    if [ "$(init_shape)" = systemd ]; then
        if systemctl is-enabled bluetooth >/dev/null 2>&1 && systemctl is-active bluetooth >/dev/null 2>&1; then ok bluetooth "the native service is enabled and running"; return; fi
        need bluetooth "enable and start the native bluetooth service (sudo)" && seat_root on bluetooth || return 0
        root_do systemctl enable --now bluetooth || { row todo bluetooth "the native service could not start"; acting=0; return; }
    elif [ "$(init_shape)" = runit ]; then
        for _svc in dbus bluetoothd; do
            [ -d "$ROOT/etc/sv/$_svc" ] || { row todo bluetooth "the native $_svc service is missing"; continue; }
            # a service already enabled is left as it is: started on every on, it asked for root each time, and a
            # refusal ended on there with no row. One enabled here is started once; runit starts it by itself too
            if [ ! -e "$ROOT/var/service/$_svc" ]; then
                need bluetooth "enable the native $_svc service (sudo)" && seat_root on bluetooth || continue
                root_do mkdir -p "$ROOT/var/service" && root_do ln -s "$ROOT/etc/sv/$_svc" "$ROOT/var/service/$_svc" \
                    || { row todo bluetooth "the native $_svc service could not be enabled"; acting=0; return 0; }
                root_do sv up "$ROOT/var/service/$_svc" >/dev/null 2>&1 || :
            fi
        done
        if grep -q '^bluetooth:' "$ROOT/etc/group" 2>/dev/null && ! in_group bluetooth "$(id -un)"; then
            need bluetooth "add $(id -un) to the native bluetooth group (sudo; next login)" && seat_root on bluetooth || return 0
            root_do usermod -aG bluetooth "$(id -un)" || { row todo bluetooth "$(id -un) could not be added to the native bluetooth group"; acting=0; return 0; }
        fi
    else skip bluetooth "enable bluetoothd with the system service manager"; return; fi
    ok bluetooth "the native services are enabled; shared services stay when the desktop is off"
}

bt_powered() { read_once bt.powered bt_powered_now; }
bt_powered_now() { bar_timeout bluetoothctl show 2>/dev/null | grep -q 'Powered: yes'; }
bt_connected() { read_once bt.connected bar_timeout bluetoothctl devices Connected 2>/dev/null; }   # -> bluetoothctl's lines of the devices connected now
bt_list() { read_once bt.list panel_cache bt.list 30 bt_list_now; }   # -> MAC<tab>NAME<tab>PAIRED<tab>CONNECTED per device bluez knows; kept 30 s
bt_list_now() {
    _p=$(bar_timeout bluetoothctl devices Paired 2>/dev/null | awk '$1 == "Device" {print $2}')
    _c=$(bt_connected | awk '$1 == "Device" {print $2}')
    bar_timeout bluetoothctl devices 2>/dev/null | scrub_text | awk '$1 == "Device" { mac = $2; $1 = ""; $2 = ""; sub(/^ +/, ""); print mac "\t" $0 }' \
        | awk -F '\t' '{ m[NR] = $1; n[NR] = $2; c[$2]++ } END { for (i = 1; i <= NR; i++) print m[i] "\t" (c[n[i]] > 1 ? n[i] " (" substr(m[i], length(m[i]) - 4) ")" : n[i]) }' \
        | while IFS="$TAB" read -r mac name; do
        p=0; c=0
        printf '%s\n' "$_p" | grep -qx "$mac" && p=1
        printf '%s\n' "$_c" | grep -qx "$mac" && c=1
        printf '%s\t%s\t%s\t%s\n' "$mac" "$name" "$p" "$c"
    done
}
bt_targets() { python3 "$REPO/lib/bluetooth.py" devices list; }
bt_target_act() {   # ACTION EXACT-REF [VALUE] -- BlueZ revalidates adapter and device
    _btr=0
    python3 "$REPO/lib/bluetooth.py" devices "$@" --bridge "${BT_BRIDGE:-}" > "$TMP/bt.result" || _btr=$?
    jq -r '.status // "unconfirmed"' "$TMP/bt.result" > "$TMP/action.status"
    jq -r '.receipt // "the Bluetooth result could not be confirmed"' "$TMP/bt.result"
    panel_forget bt.list
    return "$_btr"
}
bt_act() {
    case $1 in
        connect|disconnect|pair|remove)
            case $2 in bt:*) ;; *) echo 'select one exact Bluetooth device and adapter from the current list'; return 1 ;; esac
            bt_target_act "$1" "$2" ;;
        power) case $2 in *' adapter='*) bt_target_act power "${2##* adapter=}" "${2%% *}" ;;
                *) echo 'select the Bluetooth adapter from the current list'; return 1 ;; esac ;;
        scan) bt_target_act scan ;;
        *) echo "$1 is not something bt does"; return 1 ;;
    esac
}

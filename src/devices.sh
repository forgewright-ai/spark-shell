# shellcheck extended-analysis=false
# --- devices: wifi, bluetooth and sound, as their tools answer
# sets: FIREWALL_RULE WIFI_KEYS_ACL WIFI_KEYS_FOLDER
# reads: BAR_SYS MODE OS PM REPO ROOT STATE_DIR TAB TMP YES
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
polkit_here() {   # polkitd installed: its tools, or its daemon where the families put it
    command -v pkaction >/dev/null 2>&1 && return 0
    for _pkd in usr/lib/polkit-1/polkitd usr/libexec/polkitd usr/libexec/polkit-1/polkitd; do [ -x "$ROOT/$_pkd" ] && return 0; done
    return 1
}
pkexec_lack() {   # -> what the native helpers lack: polkit, or pkexec alone (a package of its own on openSUSE and Debian); nothing with pkexec there
    command -v pkexec >/dev/null 2>&1 && return 0
    if polkit_here; then echo pkexec; else echo polkit; fi
}
native_permissions_apply() {   # install one of the two fixed native helper sets
    case $1 in network|firewall) _np_domain=$1 ;; *) return 1 ;; esac
    _np_would=''   # the domain whose helper this run puts in place: a dry run says the rule that follows it (#514)
    case ${MODE:-}:$_np_domain:$(pkexec_lack) in   # a dry run: the package this run installs brings it, so the step follows it (#514)
        dry:network:polkit) need network "$(tl 'the native network helper and polkit policy, once polkit is installed (the packages, sudo)')" || :; return 0 ;;
        dry:network:pkexec) need network "$(tl 'the native network helper and polkit policy, once pkexec is installed (the packages, sudo)')" || :; return 0 ;;
        dry:firewall:polkit) need firewall "$(tl 'the native firewall helper and polkit policy, once polkit is installed (the packages, sudo)')" || :; _np_would=firewall; return 0 ;;   # its rule follows, named by its path
        dry:firewall:pkexec) need firewall "$(tl 'the native firewall helper and polkit policy, once pkexec is installed (the packages, sudo)')" || :; _np_would=firewall; return 0 ;;   # its rule follows, named by its path
    esac
    case $_np_domain:$(pkexec_lack) in
        network:polkit) row todo network "$(tl 'native network operations need polkit')"; return 0 ;;
        network:pkexec) row todo network "$(tl 'native network operations need pkexec')"; return 0 ;;
        firewall:polkit) row todo firewall "$(tl 'native firewall operations need polkit')"; return 0 ;;
        firewall:pkexec) row todo firewall "$(tl 'native firewall operations need pkexec')"; return 0 ;;
    esac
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
    _np_would=$_np_domain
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
    [ -n "$(ls -A "$STATE_DIR/$_np_domain.helper" 2>/dev/null)" ] || return 0   # no folder, or one an earlier off emptied: nothing to ask root for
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
    rmdir "$STATE_DIR/$_np_domain.helper" 2>/dev/null || :   # gone with its last record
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
# wpa_supplicant writes its file again under its own umask, and a stock service's makes a file every account reads:
# the file its admin closed comes back open, with the Wi-Fi keys in it. Such a save is not made (lib/wifi_live.py), so
# a joined network would last only until the service restarts. A default ACL on the service's own folder makes every
# file made there its owner's alone, whatever the maker's umask: the save is made, and the keys stay closed. It is set
# as the kernel keeps it (u::rwx,g::---,o::---), since setfacl is not on every machine.
WIFI_KEYS_FOLDER=etc/wpa_supplicant
wifi_keys_state() {   # -> closed | ours | closable | noacl | open | unknown | fixed | unseen, or "exposed" or "left", a tab and the file (none where it is not named for a command); nothing where no wpa_supplicant runs this machine's radio from a file
    [ "$OS" = Linux ] || return 0
    _wki=$(wifi_if)   # the radio the Wi-Fi page runs: its service's file, as a session there sees it
    python3 -B -I "$REPO/lib/wifi_live.py" keys "$ROOT/proc" "$ROOT/$WIFI_KEYS_FOLDER" ${_wki:+"$_wki"} 2>/dev/null || :
}
WIFI_KEYS_ACL=0200000001000700ffffffff04000000ffffffff20000000ffffffff   # u::rwx,g::---,o::---, as the kernel keeps it (lib/wifi_live.py OWNER_ONLY)
wifi_keys_apply() {   # on desktop: the folder's default ACL, where a save would open the file of keys
    case $(wifi_keys_state) in
        ours) ok wifi "a Wi-Fi network you join is saved, its key closed to other accounts (/$WIFI_KEYS_FOLDER)"; return 0 ;;
        closable) ;;
        *) return 0 ;;
    esac
    need wifi "save the Wi-Fi networks you join with their keys closed to other accounts: a default ACL on /$WIFI_KEYS_FOLDER (sudo)" \
        && seat_root on "saved Wi-Fi networks" || return 0
    # XATTR_CREATE: never over an ACL set meanwhile
    if root_do python3 -I -c 'import os, sys; os.setxattr(sys.argv[1], "system.posix_acl_default", bytes.fromhex(sys.argv[2]), os.XATTR_CREATE)' \
        "$ROOT/$WIFI_KEYS_FOLDER" "$WIFI_KEYS_ACL" 2>/dev/null; then
        root_wrote "$ROOT/$WIFI_KEYS_FOLDER"; mkdir_private "$STATE_DIR"; : > "$STATE_DIR/wifi.keys"
        ok wifi "a Wi-Fi network you join is saved, its key closed to other accounts (/$WIFI_KEYS_FOLDER)"
    else row todo wifi "/$WIFI_KEYS_FOLDER takes no default ACL here: a Wi-Fi network you join lasts until wpa_supplicant restarts"; acting=0; fi
}
wifi_keys_off() {   # by the record only, and only the ACL as on set it: one changed since is its admin's
    [ -e "$STATE_DIR/wifi.keys" ] || return 0
    case $(python3 -B -I "$REPO/lib/wifi_live.py" acl "$ROOT/$WIFI_KEYS_FOLDER" 2>/dev/null) in
        ours) ;;
        none|other) [ "$MODE" = dry ] || rm -f "$STATE_DIR/wifi.keys"; return 0 ;;   # gone, or its admin's now: nothing of this code's is left there
        *) return 0 ;;   # not looked at (no python3 here now): the record stays for an off that can look
    esac
    need wifi "the default ACL of /$WIFI_KEYS_FOLDER removed, as spark-shell set it (sudo)" || return 0
    seat_root off "saved Wi-Fi networks" || return 0
    # one root step: the ACL taken away is the one it looks at, and only where that is still the one on set
    case $(root_do python3 -I -c 'import os, sys
try: now = os.getxattr(sys.argv[1], "system.posix_acl_default")
except OSError: now = None
if now == bytes.fromhex(sys.argv[2]): os.removexattr(sys.argv[1], "system.posix_acl_default"); print("gone")
else: print("changed")' "$ROOT/$WIFI_KEYS_FOLDER" "$WIFI_KEYS_ACL" 2>/dev/null) in
        gone) rm -f "$STATE_DIR/wifi.keys"; row ok wifi "files made in /$WIFI_KEYS_FOLDER take their maker's umask again" ;;
        changed) rm -f "$STATE_DIR/wifi.keys" ;;   # set anew between the two looks: its admin's
        *) row todo wifi "the default ACL of /$WIFI_KEYS_FOLDER stays -- spark-shell off desktop again" ;;
    esac
}
wifi_keys_check() {   # the wifi row of check, where wpa_supplicant runs the radio from a file
    _wkc=$(wifi_keys_state)
    case $_wkc in
        closed|ours) chk wifi ok "a Wi-Fi network you join is saved, its key closed to other accounts" ;;
        fixed) chk wifi ok "a Wi-Fi network you join lasts until wpa_supplicant restarts: its file takes no changes (update_config)" ;;
        exposed"$TAB") chk wifi warn "every account on this machine can read wpa_supplicant's file of Wi-Fi keys" "close it to other accounts (chmod 600, as root), then spark-shell on desktop" ;;
        exposed*) chk wifi warn "every account on this machine can read wpa_supplicant's file of Wi-Fi keys" "close it (sudo chmod 600 ${_wkc#*"$TAB"}), then spark-shell on desktop" ;;
        left"$TAB") chk wifi warn "a file left beside wpa_supplicant's file of Wi-Fi keys would open the keys to other accounts at the next save" "remove the .tmp beside it (as root), then spark-shell on desktop" ;;
        left*) chk wifi warn "a file left beside wpa_supplicant's file of Wi-Fi keys would open the keys to other accounts at the next save" "remove it (sudo rm ${_wkc#*"$TAB"}), then spark-shell on desktop" ;;
        unseen) chk wifi warn "a Wi-Fi network you join lasts until wpa_supplicant restarts: this account is not shown its process, so a save is not known to keep the keys closed" "let this account see other accounts' processes (the gid option of /proc's hidepid)" ;;
        closable) chk wifi warn "a Wi-Fi network you join lasts until wpa_supplicant restarts: saving it would open the file of keys to other accounts" "spark-shell on desktop" ;;
        noacl) chk wifi warn "a Wi-Fi network you join lasts until wpa_supplicant restarts: saving it would open the file of keys to other accounts, and /$WIFI_KEYS_FOLDER takes no default ACL" "start wpa_supplicant with umask 077" ;;
        open|unknown) chk wifi warn "a Wi-Fi network you join lasts until wpa_supplicant restarts: saving it could open the file of keys to other accounts" "keep its one file in /$WIFI_KEYS_FOLDER, then spark-shell on desktop" ;;
    esac
}
FIREWALL_RULE=etc/polkit-1/rules.d/50-spark-shell-firewall.rules
firewall_permissions_apply() {
    [ "$OS" = Linux ] || return 0
    if ! command -v nft >/dev/null 2>&1; then   # a dry run: nftables comes with this run's packages, and the step follows it (#514)
        if [ "$MODE" = dry ]; then   # the helper's rule, which lets you read the firewall's status, is named by its path (#514)
            need firewall "$(tl 'the native firewall helper and polkit policy, once nftables is installed (the packages, sudo)')" || :
            _np_would=firewall; firewall_rule_apply
        else row todo firewall 'the firewall needs the nftables package, which is not installed'; fi
        return 0
    fi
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
    command -v nft >/dev/null 2>&1 || { echo "$(tl 'nftables is not installed')"; return 0; }
    case $(pkexec_lack) in
        polkit) echo "$(tl 'polkit is not installed')"; return 0 ;;
        pkexec) echo "$(tl 'pkexec is not installed')"; return 0 ;;
    esac
    native_permissions_current firewall || { echo "$(tl 'the firewall helper is missing or old')"; return 0; }
    ! firewall_rule_needed || [ -s "$STATE_DIR/firewall.polkit" ] || echo "$(tl 'reading it needs a polkit rule')"
}
firewall_check() {   # the firewall row of check
    _fcn=$(in_english firewall_setup_need)   # check's record is English (#514)
    if [ -n "$_fcn" ]; then chk firewall warn "the firewall is not set up: $_fcn" "spark-shell on desktop"
    else chk firewall ok "the firewall is read and changed through its helper"; fi
}
announce_check() {   # a row of check, only when avahi-daemon runs here: it is information and fails nothing. On by
    # network discovery, it finds devices and hides the name; on from before, it shows it
    case $(discovery_state) in
        on) chk -t discovery ok "finds devices, hides this computer's name" ;;
        before) chk -t discovery ok "shows this computer's name on the network" ;;
    esac
}
firewall_rule_needed() { [ ! -d "$ROOT/run/systemd/seats" ]; }   # no logind here (elogind makes the folder too): polkit sees no active session
firewall_rule_apply() {   # the status read's rule where no logind says who sits at the screen; as storage_apply writes the drives' rule
    firewall_rule_needed || { firewall_rule_off on; return 0; }   # a logind is here now: the rule this code wrote goes, and its rows name on
    if [ ! -d "$STATE_DIR/firewall.helper" ]; then   # the helper it lets you ask is not here: a dry run that puts it in place says the rule too, unlooked at (#514)
        [ "$MODE:${_np_would:-}" != dry:firewall ] || need firewall "let $(id -un) read the firewall's status: /$FIREWALL_RULE (polkit, sudo)" || :
        return 0
    fi
    render_sed "s|@USER@|$(esc "$(id -un)")|g" "$REPO/template/$FIREWALL_RULE" > "$TMP/firewall.rules"; _fr=$(cksum < "$TMP/firewall.rules")
    _recorded=$(cat "$STATE_DIR/firewall.polkit" 2>/dev/null) || _recorded=''
    _frs=$(rule_standing "$ROOT/$FIREWALL_RULE" "$_recorded" "$_fr")
    [ "$_frs" = write ] || [ "$_frs" = look ] || { firewall_rule_said "$_frs" "$_fr"; return 0; }
    need firewall "let $(id -un) read the firewall's status: /$FIREWALL_RULE (polkit, sudo)" && seat_root on "the firewall's status" || return 0
    if [ "$_frs" = look ]; then   # its folder is closed to you: looked at with the root you just gave, before a write
        _frs=$(rule_standing "$ROOT/$FIREWALL_RULE" "$_recorded" "$_fr" ask)
        [ "$_frs" = write ] || { firewall_rule_said "$_frs" "$_fr"; return 0; }
    fi
    if root_try "$TMP/firewall.rules" "$ROOT/$FIREWALL_RULE" 0644; then
        mkdir_private "$STATE_DIR"; printf '%s\n' "$_fr" > "$STATE_DIR/firewall.polkit"
        ok firewall "you read the firewall's status without a password (/$FIREWALL_RULE)"
    else row todo firewall "the polkit rule could not be written${root_why:+: $root_why} -- spark-shell on desktop again"; acting=0; fi
}
firewall_rule_said() {   # firewall_rule_said keep|adopt|preserved|look [CKSUM] -- the row of a rule left as it is. One that is this code's with no record (adopt) gets its record, so off takes it back
    case $1 in
        adopt) [ "$MODE" = dry ] || { mkdir_private "$STATE_DIR"; printf '%s\n' "$2" > "$STATE_DIR/firewall.polkit"; }
            ok firewall "you read the firewall's status without a password (/$FIREWALL_RULE)" ;;
        keep) ok firewall "you read the firewall's status without a password (/$FIREWALL_RULE)" ;;
        look) row todo firewall "/$FIREWALL_RULE could not be looked at -- spark-shell on desktop again"; acting=0 ;;
        *) row todo firewall "the native firewall policy rule changed; it is preserved (/$FIREWALL_RULE)"; acting=0 ;;
    esac
}
firewall_rule_off() {   # firewall_rule_off [VERB] -- by the record only. VERB: the spark-shell verb its rows name to run again (off)
    [ -e "$STATE_DIR/firewall.polkit" ] || return 0
    _recorded=$(cat "$STATE_DIR/firewall.polkit")
    case $(root_rule_state "$ROOT/$FIREWALL_RULE") in   # what can be told before a password is asked for
        none) [ "$MODE" = dry ] || rm -f "$STATE_DIR/firewall.polkit"; return 0 ;;
        hidden|"$_recorded") ;;   # closed to you: looked at below, with the root you give; or there, as this code wrote it
        *) firewall_rule_said preserved; return 0 ;;
    esac
    need firewall "the polkit rule for the firewall's status removed, as spark-shell wrote it (sudo)" || return 0
    seat_root "${1:-off}" "the firewall's status" || return 0
    case $(rule_take "$ROOT/$FIREWALL_RULE" "$_recorded") in
        gone) rm -f "$STATE_DIR/firewall.polkit"; row ok firewall "the polkit rule for the firewall's status is gone" ;;
        none) rm -f "$STATE_DIR/firewall.polkit" ;;
        changed) firewall_rule_said preserved ;;
        *) row todo firewall "/$FIREWALL_RULE stays -- spark-shell ${1:-off} desktop again" ;;
    esac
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
wifi_may_not() {   # -> 0 where wpa_supplicant runs the radio for a group this user is not in (the page's "needs an administrator")
    for _wyd in "$ROOT/run/wpa_supplicant" "$ROOT/var/run/wpa_supplicant"; do
        [ -d "$_wyd" ] || continue
        if [ ! -x "$_wyd" ] || { [ -S "$_wyd/$(wifi_if)" ] && [ ! -w "$_wyd/$(wifi_if)" ]; }; then _wyg=$(ls -ld "$_wyd" 2>/dev/null | awk '{ print $4 }'); return 0; fi
    done
    return 1
}
wifi_why() {   # -> two lines: why no Wi-Fi service answers this account, and whose it is
    if wifi_may_not; then
        echo "$(tl 'this user cannot manage wi-fi')"
        case $_wyg in root|'') echo "$(tl 'only root can')" ;; *) echo "$(tl 'only the group %s can' "$_wyg")" ;; esac
        return 0
    fi
    echo "$(tl 'no wi-fi service is running')"
    echo "$(tl 'start NetworkManager, iwd or wpa_supplicant')"
}
# Where no wi-fi service answers, the page's one row (the security reviewer's terms, 2026-12-25): what holds the wi-fi
# interface now decides it, never what is only installed (lib/netowner.py says what holds means). Held by something
# that is not NetworkManager or iwd: the fact, that manager's name its value. Nothing holds it: the step "set up
# wi-fi", where the family's file names its package (PKG_WIFI: Debian alone for now, a list later proofs extend), no
# NetworkManager setting already keeps devices from it, and this account administers the machine; else the fact.
wifi_holder() { python3 -I "$REPO/lib/netowner.py" wifi "$1" 2>/dev/null || echo unknown; }   # wifi_holder IFACE -> what holds it, or nothing; unknown where it cannot tell
step_admin() { { [ "$(id -u)" = 0 ] || command -v sudo >/dev/null 2>&1; } && device_admin; }   # this account may ask sudo, said without running it
wifi_step_state() {   # -> step | admin | family | setting | held NAME
    _wss=$(wifi_holder "$(wifi_if)")
    [ -z "$_wss" ] || { echo "held $_wss"; return 0; }
    [ -n "${PKG_WIFI:-}" ] && [ "$OS" = Linux ] || { echo family; return 0; }
    [ -z "$(python3 -I "$REPO/lib/netowner.py" unmanaged 2>/dev/null || echo unread)" ] || { echo setting; return 0; }
    step_admin || { echo admin; return 0; }
    echo step
}
wifi_holder_short() {   # wifi_holder_short NAME -> NAME as "managed by NAME" says it within 30 letters: a known long name by its short form, else 15 letters
    case $1 in systemd-networkd) echo networkd ;; *) printf '%s\n' "$1" | cut -c1-15 ;; esac
}
wifi_wired_file() {   # -> yes where anything holds a wired link: the step first keeps NetworkManager off them, never trusting the package's own managed=false
    python3 -I "$REPO/lib/netowner.py" wired 2>/dev/null | awk -F '\t' '$2 != "" { y = 1 } END { print (y ? "yes" : "no") }'
}
wifi_step() {   # the step "set up wi-fi" in its terminal window: a person's, from its row or at a terminal, never a model's or on --yes
    [ "$(wifi_step_state)" = step ] || { echo "$(tl 'wi-fi is not set up from here on this computer')"; return 1; }
    _wsw=$(wifi_wired_file); _wsi=$(init_shape)
    case $_wsi in systemd|runit) ;; *) echo "$(tl 'wi-fi is not set up from here on this computer')"; return 1 ;; esac
    {
        printf 'say\t%s\n' "$(tl 'set up wi-fi')" "$(tl 'installs %s' "$PKG_WIFI")" "$(tl 'starts %s now and with the computer' NetworkManager)"
        [ "$_wsw" != yes ] || printf 'say\t%s\n' "$(tl 'keeps NetworkManager off the wired connections: writes %s' /etc/NetworkManager/conf.d/spark-shell-wired.conf)"
        # Void's NetworkManager is run by the group network: the step adds you to it (Void is not on the list yet)
        ! grep -q '^network:' "$ROOT/etc/group" 2>/dev/null || in_group network "$(id -un)" || printf 'say\t%s\n' "$(tl 'adds you to the network group')"
        printf 'say\t%s\n' "$(tl 'if the wired connection or name lookup is lost, it turns NetworkManager off again')"
        printf 'arg\t%s\n' "$PM" "$_wsi" "$_wsw" "${NAME_CHECK:-localhost}" $PKG_WIFI   # the packages last, a word each
        printf 'ask\t%s\n' "$(tl 'wi-fi is not set up without a typed yes')"
    } > "$TMP/step.plan"
    system_step wifi "$TMP/step.plan"
}
wifi_level() { case $1 in ''|-|*[!0-9-]*|?*-*) echo 0; return ;; esac; _l=$(( ($1 + 100) * 2 )); [ "$_l" -ge 0 ] || _l=0; [ "$_l" -le 100 ] || _l=100; echo $(( (_l + 12) / 25 )); }   # wifi_level DBM -> 0..4
wifi_strip() { sed 's/\x1b\[[0-9;]*m//g; s/^[ >]*//; s/ *$//'; }   # iwctl's colors and marks off
wifi_connected() {   # -> the network in use, or nothing
    case $(wifi_tool) in
        nmcli) nmcli -t -e yes -f IN-USE,SSID dev wifi list --rescan no 2>/dev/null | awk -F: '$1 == "*" { sub(/^[^:]*:/, ""); gsub(/\\:/, ":"); print; exit }' ;;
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
    ( provide_close_authority; exec python3 -I "$REPO/lib/wifi_session.py" "$_wsm" "$_wsi" "$TMP" "$_wsp" ) </dev/null >/dev/null 2>&1 3>&- 4<&- 5>&- 6<&- 7<&- 8>&- & WIFI_SESSION_PID=$!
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
wifi_profiles_now() { wifi_session_read; python3 -I "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" list; }
wifi_access_points() { read_once wifi.points wifi_access_points_now; }
wifi_access_points_now() { wifi_session_read; python3 -I "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" around; }
wifi_interface() { read_once wifi.interface wifi_interface_now; }   # the rows are built twice a read: asked once
wifi_interface_now() { wifi_session_read; python3 -I "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" interface; }
wifi_profile_selected() { python3 -I "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" show "$1"; }
wifi_is_ref() {   # profile references cannot be confused with a valid 32-byte SSID
    case $1 in
        wifi:*:*|wifi-ap:*:*|wifi-device:*:*) _wl=${1#*:}; _wr=${_wl#*:}; _wl=${_wl%%:*}; [ "${#_wl}" = 32 ] && [ "${#_wr}" = 64 ] || return 1; case $_wl$_wr in *[!a-f0-9]*) return 1 ;; esac ;;
        wifi:*) _wr=${1#wifi:}; [ "${#_wr}" = 64 ] || return 1; case $_wr in *[!a-f0-9]*) return 1 ;; esac ;;
        *) return 1 ;;
    esac
}
wifi_profile_act() {   # ACTION EXACT-REF -- native public profile identity, never its label
    [ "$MODE" != dry ] || { echo "$(tl 'would %s the selected native Wi-Fi target' "$1")"; return 0; }
    _wpr=0
    if [ "$1" = hidden ]; then
        printf '%s\n' "${3:-}" | python3 -I "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" hidden "$2" "--ssid=$4" --security "$5" > "$TMP/wifi.result" || _wpr=$?
    elif [ "$1" = join ]; then
        printf '%s\n' "${3:-}" | python3 -I "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" join "$2" > "$TMP/wifi.result" || _wpr=$?
    else
        wifi_session_read
        python3 -I "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" "$1" "$2" > "$TMP/wifi.result" || _wpr=$?
    fi
    jq -r '.undo // empty' "$TMP/wifi.result" > "$TMP/network.undo"
    jq -r '.status // "unconfirmed"' "$TMP/wifi.result" > "$TMP/action.status"
    jq -r '.receipt // "the Wi-Fi result could not be confirmed"' "$TMP/wifi.result"
    panel_forget wifi.scan
    return "$_wpr"
}
wifi_connect() {   # an exact native profile or access point; credentials arrive on stdin
    wifi_is_ref "$1" || { echo "$(tl 'select an exact native access point or saved profile from the current networks')"; return 1; }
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
        *) wifi_why | sed -n 1p; return 1 ;;
    esac || { echo "$(tl 'could not disconnect')"; return 1; }
    [ -z "$(wifi_connected)" ] || { echo "$(tl 'disconnect not confirmed')"; return 1; }
    if [ -n "$_c" ]; then echo "$(tl 'disconnected from %s' "$_c")"; else echo "$(tl 'disconnected')"; fi
}
wifi_forget() {   # an exact native profile from discovery, never a label
    wifi_is_ref "$1" || { echo "$(tl 'select a wi-fi network from the list')"; return 1; }
    wifi_profile_act forget "$1"
}

# the wi-fi radio, as the page's first row reads it: on, off, key where a switch of the machine blocks it (rfkill's hard
# block: no program turns it), or none where nothing here says. wifi_radio_way names what turns it without root:
# NetworkManager, iwd's device, or rfkill where /dev/rfkill is this user's; nothing there, and the row is a fact
wifi_radio_way() {   # -> nmcli | iwd | rfkill | nothing
    [ "$(wifi_tool)" != nmcli ] || { echo nmcli; return 0; }
    if command -v iwctl >/dev/null 2>&1 && wifi_iwd_running && [ -n "$(wifi_iwd_powered)" ]; then echo iwd; return 0; fi
    if command -v rfkill >/dev/null 2>&1 && [ -w "$ROOT/dev/rfkill" ] && [ -n "$(wifi_rfkill_soft)" ]; then echo rfkill; fi
}
wifi_iwd_powered() {   # -> on | off: iwd's device of the wi-fi interface, powered or not
    _wip=$(iwctl device "$(wifi_if)" show 2>/dev/null | wifi_strip | awk '$1 == "Powered" { print $2; exit }') || _wip=''
    case $_wip in on|off) echo "$_wip" ;; esac
}
wifi_rfkill_soft() {   # -> on | off: the wi-fi radio's soft block in rfkill, read; nothing where rfkill has no wi-fi radio
    _wrs=''
    for _wrf in "$BAR_SYS"/class/rfkill/rfkill*; do
        [ "$(cat "$_wrf/type" 2>/dev/null)" = wlan ] || continue
        case $(cat "$_wrf/soft" 2>/dev/null) in 1) echo off; return 0 ;; 0) _wrs=on ;; esac
    done
    [ -z "$_wrs" ] || echo "$_wrs"
}
wifi_radio() {
    for _wrf in "$BAR_SYS"/class/rfkill/rfkill*; do
        [ "$(cat "$_wrf/type" 2>/dev/null)" = wlan ] && [ "$(cat "$_wrf/hard" 2>/dev/null)" = 1 ] && { echo key; return 0; }
    done
    case $(wifi_radio_way) in
        nmcli) case $(nmcli radio wifi 2>/dev/null) in enabled) echo on ;; disabled) echo off ;; *) echo none ;; esac ;;
        iwd) wifi_iwd_powered ;;
        *) _wro=$(wifi_rfkill_soft); echo "${_wro:-none}" ;;
    esac
}
wifi_power() {   # on|off -- the radio turned, read back
    case $1 in on|off) ;; *) echo "$(tl 'wifi power: on or off')"; return 1 ;; esac
    _wpw=$(wifi_radio_way)
    case $(wifi_radio) in
        key) echo "$(tl 'wi-fi is off by hardware switch')"; return 1 ;;
        none) echo "$(tl 'no wi-fi service is running')"; return 1 ;;
    esac
    [ -n "$_wpw" ] || { echo "$(tl 'needs an administrator')"; return 1; }
    if [ "$MODE" = dry ]; then
        if [ "$1" = on ]; then echo "$(tl 'would turn on wi-fi')"; else echo "$(tl 'would turn off wi-fi')"; fi
        return 0
    fi
    case $_wpw:$1 in
        nmcli:*) nmcli radio wifi "$1" >/dev/null 2>&1 ;;
        iwd:*) iwctl device "$(wifi_if)" set-property Powered "$1" >/dev/null 2>&1 ;;
        rfkill:on) rfkill unblock wlan >/dev/null 2>&1 ;;
        rfkill:off) rfkill block wlan >/dev/null 2>&1 ;;
    esac || { wifi_power_failed "$1"; return 1; }
    panel_forget wifi.scan; WIFI_TOOL_READ=''
    case $1:$(wifi_radio) in on:on) echo "$(tl 'wi-fi on')" ;; off:off) echo "$(tl 'wi-fi off')" ;; *) wifi_power_failed "$1"; return 1 ;; esac
}
wifi_power_failed() { if [ "$1" = on ]; then echo "$(tl 'wi-fi could not be turned on')"; else echo "$(tl 'wi-fi could not be turned off')"; fi; }

# --- the network settings
network_action() (   # ACTION "DEVICE key=value..." [check] [SECTION]
    _action=$1; _value=$2; _check=${3:-}
    case $_action:$_value in
        restore:wifi-join:*)
            [ "${4:-}" = wifi ] || { echo "$(tl 'a Wi-Fi join receipt belongs to Wi-Fi recovery')"; return 1; }
            wifi_session_read
            if [ "$_check" = check ]; then
                python3 -I "$REPO/lib/wifi_profiles.py" "$(wifi_tool)" "$(wifi_if)" show-recovery "$_value" >/dev/null
            elif [ "$MODE" = dry ]; then echo "$(tl 'would recover the selected native Wi-Fi connection')"
            else wifi_profile_act restore "$_value"; fi
            return ;;
    esac
    set -f
    # shellcheck disable=SC2086   # validated tokens; never evaluated as shell
    set -- $_value
    [ "$#" -ge 1 ] || { echo "$(tl 'choose a native network interface')"; return 1; }
    _device=$1; shift
    case $_action in
        address) [ "$#" = 2 ] && case $1:$2 in address=*:gateway=*) true ;; *) false ;; esac || { echo "$(tl 'address takes a prefix and gateway')"; return 1; }; set -- "${1#address=}" "${2#gateway=}" ;;
        dns) [ "$#" = 1 ] && case $1 in servers=*) true ;; *) false ;; esac || { echo "$(tl 'dns takes servers')"; return 1; }; set -- "${1#servers=}" ;;
        method) [ "$#" = 1 ] && case $1 in method=off|method=link-local) true ;; *) false ;; esac || return 1; set -- "${1#method=}" ;;
        auto|restore) [ "$#" = 0 ] || return 1 ;;
        *) return 1 ;;
    esac
    if [ "$_check" = check ]; then python3 -I "$REPO/lib/network.py" --state "$STATE_DIR/network" --check "$_action" "$_device" "$@"; return; fi
    if [ "$MODE" = dry ]; then echo "$(tl 'would change native network settings for %s' "$_device")"; return; fi
    python3 -I "$REPO/lib/network.py" --state "$STATE_DIR/network" "$_action" "$_device" "$@" > "$TMP/network.result" 2> "$TMP/network.error" || {
        jq -r '.status // "unconfirmed"' "$TMP/network.result" > "$TMP/action.status"
        cat "$TMP/network.error"; return 1;
    }
    jq -r .receipt "$TMP/network.result"
    jq -r '.undo // empty' "$TMP/network.result" > "$TMP/network.undo"
)
network_live() {   # IF -> what the interface holds now, JSON: {up, ipv4: {addresses, dynamic, local, gateway}, ipv6: {...}, dns: {ipv4, ipv6}}
    # The kernel's own answer, so the page reads the same whoever runs the network. A local resolver in
    # resolv.conf (systemd-resolved) is asked which servers it uses for this link. It wraps a long list onto lines
    # that do not start with the link's name; where it answers nothing (another local resolver) the file's line stands.
    _nld=$(awk '$1 == "nameserver" { print $2 }' "$ROOT/etc/resolv.conf" 2>/dev/null | paste -sd ' ' -)
    case " $_nld" in
        *' 127.'*|*' ::1'*)
            if command -v resolvectl >/dev/null 2>&1; then
                _nlr=$(resolvectl dns "$1" 2>/dev/null | sed 's/^Link [0-9]* ([^)]*)://' | paste -sd ' ' -) || _nlr=''
                case $_nlr in *[!\ ]*) _nld=$_nlr ;; esac
            fi ;;
    esac
    # Each answer in a file of its own, never three down one pipe: jq leaves at an answer that is not JSON, and the
    # next write into its pipe is an error on stderr wherever SIGPIPE is ignored (under a service manager).
    ip -j addr show dev "$1" > "$TMP/network.link" 2>/dev/null || echo '[]' > "$TMP/network.link"
    ip -j -4 route show default dev "$1" > "$TMP/network.route4" 2>/dev/null || echo '[]' > "$TMP/network.route4"
    ip -j -6 route show default dev "$1" > "$TMP/network.route6" 2>/dev/null || echo '[]' > "$TMP/network.route6"
    jq -cn --arg dns "$_nld" --slurpfile links "$TMP/network.link" --slurpfile route4 "$TMP/network.route4" --slurpfile route6 "$TMP/network.route6" '
            ($links[0][0] // {}) as $link |
            def held($family; $routes):
                [($link.addr_info // [])[] | select(.family == $family and (.deprecated | not))] as $all |
                ([$all[] | select(.scope == "global" or .scope == "site")] | if length > 0 or $family == "inet" then . else [$all[] | select(.scope == "link")] end) as $shown |
                {addresses: [$shown[] | "\(.local)/\(.prefixlen)"], dynamic: any($shown[]; .dynamic == true), local: (($shown | length) > 0 and all($shown[]; .scope == "link")),
                 gateway: (($routes // [])[0].gateway // "")};
            ($dns | split(" ") | map(select(length > 0) | sub("%.*$"; ""))) as $servers |
            # a driver that never tells its state (USB tethering) says UNKNOWN: its carrier is the answer then
            {up: ($link.operstate == "UP" or ($link.operstate == "UNKNOWN" and (($link.flags // []) | index("LOWER_UP")) != null)),
             ipv4: held("inet"; $route4[0]), ipv6: held("inet6"; $route6[0]),
             dns: {ipv4: [$servers[] | select(test(":") | not)], ipv6: [$servers[] | select(test(":"))]}}' 2>/dev/null ||
        echo '{"up":false,"ipv4":{"addresses":[],"dynamic":false,"local":false,"gateway":""},"ipv6":{"addresses":[],"dynamic":false,"local":false,"gateway":""},"dns":{"ipv4":[],"ipv6":[]}}'
}
provide_network_rows() {   # SECTION DEVICE -> one connection's page, JSON: what it holds now, then the changes this machine's manager takes
    _ns=$1; _ni=$2
    case $_ns in wired) _interfaces=$(bar_wired) ;; wifi) _interfaces=$(bar_wireless) ;; *) return 1 ;; esac
    printf '%s\n' "$_interfaces" | grep -qxF -- "$_ni" || return 1
    network_live "$_ni" > "$TMP/network.live"
    : > "$TMP/network.families"
    for _nf in ipv4 ipv6; do
        _show=show; [ "$_nf" != ipv6 ] || _show=show6; _nw=''; _nidle=''
        if ! python3 -I "$REPO/lib/network.py" --state "$STATE_DIR/network" "$_show" "$_ni" > "$TMP/network.show" 2> "$TMP/network.error"; then
            # The page is what the interface holds where nothing takes this family's settings (absent), and where
            # NetworkManager does and no connection is in use (idle). Any other refusal is said in its own words.
            case $(jq -r '.status // empty' "$TMP/network.show" 2>/dev/null) in
                absent) ;;
                idle) _nidle=$(tl 'no connection in use') ;;
                *) _nw=$(cat "$TMP/network.error" | scrub_text) ;;
            esac
            echo null > "$TMP/network.show"
        fi
        jq -c --arg s "$_ns" --arg f "$_nf" --arg why "$_nw" --arg idle "$_nidle" --slurpfile T "$(lang_json)" --slurpfile live "$TMP/network.live" '
            def tr: ($T[0][.] // .);
            . as $shown | $live[0] as $live | $live[$f] as $now |
            (if $shown then $shown.settings else null end) as $v |
            (if $shown then $shown.target else null end) as $target |
            (if $v == null then (if ($now.addresses | length) == 0 then "no address" elif $now.local then "link-local only" elif $now.dynamic then "automatic" else "manual" end)
             else ({auto: "automatic", dhcp: "automatic", manual: "manual", disabled: "off", ignore: "off", "link-local": "link-local only"}[$v[$f + ".method"]] // $v[$f + ".method"]) end) as $method |
            (if ($now.addresses | length) > 0 then $now.addresses
             elif $v != null then [($v[$f + ".addresses"] // "") | split(",")[] | gsub("^ +| +$"; "") | select(length > 0)] else [] end) as $addresses |
            (if $now.gateway != "" then $now.gateway elif $v != null then ($v[$f + ".gateway"] // "") else "" end) as $gateway |
            # the page of an ip family (decisions 9 and 13): the method a pick of the values this machine sets here, the one in
            # use among them; the address, the gateway and the dns typed rows, the value at the stop. A row that cannot be set in
            # this state is dimmed in place: the address and the gateway while the method is automatic, the gateway while
            # no address is set
            ($v != null and $shown.mutable != false) as $sets |
            ($addresses[0] // "") as $first |
            $method as $use |
            # off and link-local only where NetworkManager holds the connection; dhcpcd here sets neither (decision 13)
            (($shown.profile // "") | startswith("dhcpcd:")) as $dhcpcd |
            ([{sent: "automatic", tool: {name: ($s + "_auto"), arguments: {device: $target}}}]
             + (if $first != "" and $use != "link-local only" then [{sent: "manual", tool: {name: ($s + "_address"), arguments: {device: $target, address: $first, gateway: (if $gateway == "" then "none" else $gateway end)}}}] else [] end)
             + (if $dhcpcd then [] else [{sent: "off", tool: {name: ($s + "_method"), arguments: {device: $target, method: "off"}}},
                                         {sent: "link-local only", tool: {name: ($s + "_method"), arguments: {device: $target, method: "link-local"}}}] end)) as $set |
            (if ($set | map(.sent) | index($use)) == null then $set + [{sent: $use}] else $set end) as $values |
            ($use == "automatic" and $first != "") as $auto |
            ($sets and ($auto | not) and $first != "" and $use != "link-local only") as $typed |
            ([(if $sets then {id: "method", text: ("method" | tr), columns: [], row_kind: "choice",
                    step: {values: [$values[] | {shown: (("ip|" + .sent) | tr | if startswith("ip|") then (.[3:] | tr) else . end), sent: .sent} + (if .tool then {tool: (.tool + {said: .sent})} else {} end)],
                           at: ($values | map(.sent) | index($use)), kind: "pick"}}
               else {id: "method", text: ("method" | tr), columns: [("ip|" + $use) | tr | if startswith("ip|") then (.[3:] | tr) else . end]} end)]
             + [$addresses | to_entries[] | {id: (if .key == 0 then "address" else "address-" + (.key + 1 | tostring) end), text: ("address" | tr), columns: [.value]}
                 + (if .key == 0 and $sets and ($auto | not) then {tool: {name: ($s + "_address"), arguments: {device: $target, gateway: (if $gateway == "" then "none" else $gateway end)}, ask: ["address"]}, row_kind: "text"}
                    elif .key == 0 and $sets then {muted: true} else {} end)]
             # no address held: the address is still typed where a change is taken, the way to a manual one
             + (if ($addresses | length) == 0 and $sets then [{id: "address", text: ("address" | tr), columns: [], row_kind: "text",
                   tool: {name: ($s + "_address"), arguments: {device: $target, gateway: (if $gateway == "" then "none" else $gateway end)}, ask: ["address"]}}] else [] end)
             # the gateway goes with an address set here, typed on manual; else a fact with its value, and no row when none
             # is known: a row never shows dimmed and empty (the UI/UX manager, 2026-12-25)
             + (if $gateway != "" or $typed then [{id: "gateway", text: ("gateway" | tr), columns: (if $gateway != "" then [$gateway] else [] end)}
                 + (if $typed then {tool: {name: ($s + "_address"), arguments: {device: $target, address: $first}, ask: ["gateway"]}, row_kind: "text"}
                    elif $sets then {muted: true} else {} end)] else [] end)
             + ((if ($live.dns[$f] | length) > 0 then $live.dns[$f]
                 elif $v != null then [($v[$f + ".dns"] // "") | split(",")[] | gsub("^ +| +$"; "") | select(length > 0)] else [] end) as $servers
                | (($live.dns[$f] | length) > 0 and $v != null and $v[$f + ".ignore-auto-dns"] != "yes") as $from
                | (if ($servers | length) == 0 or $from then ("ip|automatic" | tr | if startswith("ip|") then ("automatic" | tr) else . end) else ($servers | join(", ")) end) as $said
                | if ($servers | length) == 0 and ($sets | not) then []
                  else [{id: "dns", text: ("dns" | tr), columns: [(if ($servers | length) > 0 and ($from | not) then ($servers | join(", ")) elif $sets then $said else ($servers | join(", ")) end)]}
                     + (if $sets then {tool: {name: ($s + "_dns"), arguments: {device: $target}, ask: ["servers"]}, row_kind: "text"} else {} end)] end)
             + (if $v == null and $why != "" then [{id: "unread", text: $why, muted: true}] else [] end)   # a read that was refused, in its own words
             # what nothing here sets is a fact, its name full and its value muted, as the other pages say one; a typed row
             # with no value yet that cannot be set is dimmed in place
             | map(if .tool != null or .step != null or .id == "unread" then .
                   elif ((.columns // []) | length) > 0 then .muted = true | .row_kind = "fact" else .muted = true | .row_kind = "text" end)
             | map(.group = $f | .id = ((if $f == "ipv4" then "" else "ipv6:" end) + .id) | if .tool then .tool.said = .text else . end)) as $rows
            # held: its manager is known and takes no change here, for the cause its reason names after the colon
            | {family: $f, rows: $rows,
               takes: (if $v != null and $shown.mutable != false then "changes" elif $v != null then "none" elif $why != "" then "unread" else "nothing" end),
               cause: (if $v != null and $shown.mutable == false then (($shown.why // "") | split(": ") | last) else $idle end)}' "$TMP/network.show" >> "$TMP/network.families"
    done
    # The page ends in the changes it takes. Where it takes none, one muted phrase says why (the designer, 2026-12-25:
    # "not set from here | no network manager here" said one thing twice): the dialog sets a page's last plain row
    # apart as its summary, and a DNS server is no summary.
    jq -cs --arg i "$_ni" --slurpfile live "$TMP/network.live" --slurpfile T "$(lang_json)" '
        def tr: ($T[0][.] // .);
        def why: if .cause != "" then .cause else ("no network manager here" | tr) end;
        (map(.takes == "changes") | any) as $some
        | {title: ("ip address" | tr), state: ($i + " \u00b7 " + ((if $live[0].up then "connected" else "not connected" end) | tr)),
           rows: ((map(.rows + (if $some and (.takes == "none" or .takes == "nothing") then
                        [{id: ((if .family == "ipv4" then "" else "ipv6:" end) + "held"), group: .family, text: why, muted: true}]
                    else [] end)) | add)
                  + (if $some or all(.[]; .takes == "unread") then [] else
                        [{id: "held", group: null, text: ((map(select(.takes == "none")) + map(select(.takes == "nothing"))) | first | why), muted: true}] end))}
        | .short = [.rows[].id]' "$TMP/network.families"
}
layout_network() {
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS -- use System Settings')"
    _network_family=''; _network_show=show
    case ${1:-} in ipv4|ipv6) _network_family=$1; [ "$1" != ipv6 ] || _network_show=show6; shift ;; esac
    case ${1:-} in
        setup)   # the step's own window: its words, a typed yes there, then the password; --yes never stands for it
            [ "$MODE" != dry ] || { echo "$(tl 'would set up wi-fi in a terminal window')"; return 0; }
            wifi_step; return ;;
        show) [ "$#" = 2 ] || refuse "$(tl 'network show takes an interface')"; python3 -I "$REPO/lib/network.py" --state "$STATE_DIR/network" "$_network_show" "$2"; return ;;
        address) [ "$#" = 4 ] || refuse "$(tl 'network address: an interface, address/prefix and a gateway or none')"; _nv="$2 address=$3 gateway=$4" ;;
        dns) [ "$#" = 3 ] || refuse "$(tl 'network dns: an interface and servers, comma separated, or auto')"; _nv="$2 servers=$3" ;;
        auto|restore) [ "$#" = 2 ] || refuse "$(tl 'network %s takes one value' "$1")"; _nv=$2 ;;
        *) refuse "$(tl 'network takes setup, show, address, auto, dns or restore')" ;;
    esac
    if [ "$1" != restore ]; then
        _nd=${_nv%% *}
        case $_network_family:$_nd in ipv6:net:*|ipv4:net6:*) refuse "$(tl 'that connection is of the other ip family')" ;; esac
        case $_nd in net:*:*|net6:*:*) ;; *)
            _nt=$(python3 -I "$REPO/lib/network.py" --state "$STATE_DIR/network" "$_network_show" "$_nd" | jq -er .target) || return 1
            _nv=$_nt${_nv#"$_nd"} ;;
        esac
        _ni=${_nv%% *}; _ni=${_ni#*:}; _ni=${_ni%:*}
    else case $_nv in *[!0-9a-f]*) _ni='' ;; *) _ni=$(jq -r '.device // empty' "$STATE_DIR/network/$_nv.json" 2>/dev/null) || _ni='' ;; esac; fi
    # the undo is replayed through the gate of the section journaled, which holds a receipt to its own interfaces
    _nsec=wired; if [ -n "$_ni" ] && bar_wireless | grep -qxF -- "$_ni"; then _nsec=wifi; fi
    network_action "$1" "$_nv" check || return 1
    if [ "$MODE" != dry ] && [ "$YES" != 1 ]; then step_yes "$(tl 'change the ip address, the connection may drop')" || refuse "$(tl 'ip address unchanged -- run it again with --yes')"; fi
    panel_group_begin; panel_step "$_nsec" "$1" "$_nv"; _rc=$?; panel_group_end; return "$_rc"
}

# --- bluetooth
bt_running() { read_once bt.running bt_running_now; }   # bluez answers on the system bus
bt_running_now() {
    if command -v dbus-send >/dev/null 2>&1; then
        dbus-send --system --print-reply --reply-timeout=2000 --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:org.bluez 2>/dev/null | grep -q 'boolean true'
    else pgrep -x bluetoothd >/dev/null 2>&1; fi
}
bt_check() {   # no adapter: nothing to check, and nothing on desktop could change
    if ! bar_here_bt; then chk -t bluetooth ok 'na (no Bluetooth adapter)'
    elif ! command -v bluetoothctl >/dev/null 2>&1; then chk bluetooth warn "bluez is not installed" "spark-shell on desktop"
    elif ! bt_running; then chk bluetooth warn "bluetoothd is not running" "spark-shell on desktop"
    elif ! python3 -I -c 'import dbus; from gi.repository import GLib' >/dev/null 2>&1; then chk bluetooth warn "pairing needs the native Python D-Bus bindings" "spark-shell on desktop"
    else chk bluetooth ok "bluetoothd runs; native pairing questions are available"; fi
}
bt_apply() {   # the distribution's bluetooth service enabled and started
    if ! command -v bluetoothctl >/dev/null 2>&1; then   # a dry run: bluez comes with this run's packages, and the step follows it (#514)
        if [ "$MODE" = dry ]; then need bluetooth "$(tl 'the native bluetooth service, once bluez is installed (the packages, sudo)')" || :
        else skip bluetooth "bluez is not installed yet"; fi
        return
    fi
    if [ "$(init_shape)" = systemd ]; then
        if systemctl is-enabled bluetooth >/dev/null 2>&1 && systemctl is-active bluetooth >/dev/null 2>&1; then ok bluetooth "the native service is enabled and running"; return; fi
        need bluetooth "enable and start the native bluetooth service (sudo)" && seat_root on bluetooth || return 0
        root_do systemctl enable --now bluetooth || { row todo bluetooth "the native service could not start"; acting=0; return; }
        root_turned bluetooth.service on
    elif [ "$(init_shape)" = runit ]; then
        for _svc in dbus bluetoothd; do
            [ -d "$ROOT/etc/sv/$_svc" ] || { row todo bluetooth "the native $_svc service is missing"; continue; }
            # a service already enabled is left as it is: started on every on, it asked for root each time, and a
            # refusal ended on there with no row. One enabled here is started once; runit starts it by itself too
            if [ ! -e "$ROOT/var/service/$_svc" ]; then
                need bluetooth "enable the native $_svc service (sudo)" && seat_root on bluetooth || continue
                root_do mkdir -p "$ROOT/var/service" && root_do ln -s "$ROOT/etc/sv/$_svc" "$ROOT/var/service/$_svc" \
                    || { row todo bluetooth "the native $_svc service could not be enabled"; acting=0; return 0; }
                root_wrote "$ROOT/var/service/$_svc"
                root_do sv up "$ROOT/var/service/$_svc" >/dev/null 2>&1 || :
            fi
        done
        if grep -q '^bluetooth:' "$ROOT/etc/group" 2>/dev/null && ! in_group bluetooth "$(id -un)"; then
            need bluetooth "add $(id -un) to the native bluetooth group (sudo; next login)" && seat_root on bluetooth || return 0
            root_do usermod -aG bluetooth "$(id -un)" || { row todo bluetooth "$(id -un) could not be added to the native bluetooth group"; acting=0; return 0; }
            root_joined bluetooth "$(id -un)"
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
bt_targets() { python3 -I "$REPO/lib/bluetooth.py" devices list; }
bt_target_act() {   # ACTION EXACT-REF [VALUE] -- BlueZ revalidates adapter and device
    _btr=0
    python3 -I "$REPO/lib/bluetooth.py" devices "$@" --bridge "${BT_BRIDGE:-}" > "$TMP/bt.result" || _btr=$?
    jq -r '.status // "unconfirmed"' "$TMP/bt.result" > "$TMP/action.status"
    jq -r --arg unsure "$(tl 'not confirmed -- reopen bluetooth')" '.receipt // $unsure' "$TMP/bt.result"
    panel_forget bt.list
    return "$_btr"
}
bt_act() {
    case $1 in
        connect|disconnect|pair|forget)
            case $2 in bt:*) ;; *) echo "$(tl 'select a bluetooth device from the list')"; return 1 ;; esac
            case $1 in forget) bt_target_act remove "$2" ;; *) bt_target_act "$1" "$2" ;; esac ;;
        power) case $2 in *' adapter='*) bt_target_act power "${2##* adapter=}" "${2%% *}" ;;
                *) echo "$(tl 'select a bluetooth adapter from the list')"; return 1 ;; esac ;;
        scan) bt_target_act scan ;;
        *) echo "$(tl '%s is not a bluetooth command: connect, disconnect, pair, forget, power, scan' "$1")"; return 1 ;;
    esac
}

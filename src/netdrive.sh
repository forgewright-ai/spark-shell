# shellcheck extended-analysis=false
# --- network drives: SMB shares and NFS exports, mounted by gvfs as GNOME Files mounts them
# sets: NETDRIVES NETDRIVES_FORGOTTEN
# reads: CONFIG_DIR OS REPO ROOT STATE_DIR TAB TMP US
# A saved share keeps public settings alone, written by lib/netdrive.py: its address, its user, whether it connects at
# login. Its password is the keyring's: gvfs keeps it there, the way GNOME Files does, and spark-shell never sees it
# again. A share is found by its key: gvfs casefolds an SMB server and share, and so does the key
NETDRIVES=$CONFIG_DIR/netdrives
# the drives forgotten, the newest last, ten at most: KEY, ADDRESS, USER, SAVED (login or -) and CONNECTED (yes or no) by
# US, never a password. The undo of a forget connects to the address and the user here and to no other
NETDRIVES_FORGOTTEN=$STATE_DIR/netdrives.forgotten
netdrive_forgotten() { [ ! -f "$NETDRIVES_FORGOTTEN" ] || KEY=$1 awk -F '\037' '$1 == ENVIRON["KEY"] { l = $0 } END { if (l != "") print l }' "$NETDRIVES_FORGOTTEN"; }   # netdrive_forgotten KEY -> its newest line
netdrive_forgotten_set() {   # netdrive_forgotten_set KEY [LINE] -- LINE in place of KEY's; with none, KEY's gone
    mkdir_private "$STATE_DIR"
    { [ ! -f "$NETDRIVES_FORGOTTEN" ] || KEY=$1 awk -F '\037' '$1 != ENVIRON["KEY"]' "$NETDRIVES_FORGOTTEN" | tail -n 9; [ -z "${2:-}" ] || printf '%s\n' "$2"; } > "$TMP/netdrives.forgotten" || return 1
    ( umask 077; write_whole "$NETDRIVES_FORGOTTEN" cat "$TMP/netdrives.forgotten" ) && chmod 600 "$NETDRIVES_FORGOTTEN"
}
netdrive_py() { python3 -I "$REPO/lib/netdrive.py" "$@"; }
netdrive_here() { [ "$OS" != Darwin ] && command -v python3 >/dev/null 2>&1 && { [ -f "$ROOT/usr/share/gvfs/mounts/smb.mount" ] || [ -f "$ROOT/usr/share/gvfs/mounts/nfs.mount" ]; }; }   # gvfs with its SMB or NFS part
netdrive_rows() { read_once netdrive.rows netdrive_rows_now; }   # -> ADDRESS NAME PATH USER LOGIN KEY a share, by US, saved or connected; PATH empty when not connected and - with no folder, LOGIN empty when not saved
netdrive_rows_now() { netdrive_here || return 0; netdrive_py rows "$NETDRIVES" > "$TMP/netdrive.rows" 2>/dev/null && cat "$TMP/netdrive.rows"; return 0; }   # a failure's answer is no row
netdrive_due() { [ -f "$NETDRIVES" ] && grep -q "${TAB}login${TAB}" "$NETDRIVES"; }   # a share saved to connect at login: else gvfs is not woken at the desktop's start
netdrive_page() {   # netdrive_page ADDRESS -> a share's page
    _ngr=$(netdrive_rows | ADDR=$1 awk -F '\037' '$1 == ENVIRON["ADDR"] { print; exit }'); [ -n "$_ngr" ] || return 1
    printf '%s\n' "$_ngr" > "$TMP/netdrive.page"; IFS="$US" read -r _nga _ngn _ngp _ngu _ngl _ < "$TMP/netdrive.page" || :
    case $_ngp in '') _ngc=no ;; -) _ngc='yes, with no folder on this computer' ;; *) _ngc="yes, at $(files_home "$_ngp")" ;; esac
    case $_ngl in login) _ngs='yes, connects at login' ;; -) _ngs=yes ;; *) _ngs=no ;; esac
    printf '%s\t%s\nuser\t%s\n%s\t%s\n%s\t%s\n' "$(tl 'address')" "$_nga" "${_ngu:-none}" "$(tl 'connected')" "$_ngc" "$(tl 'saved')" "$_ngs" | page_of "$_ngn" "$(tl 'a network drive')"
}
netdrive_find() { netdrive_rows | KEY=$1 awk -F '\037' '$6 == ENVIRON["KEY"] { print; exit }'; }   # netdrive_find KEY -> its row
netdrive_parse() { printf '%s\n' "$1" | netdrive_py parse --user="${2:-}" 2>/dev/null; }   # netdrive_parse ADDRESS [USER] -> it as JSON (address, key, target, user, name), or the refusal and false; the address on stdin, never an argument
netdrive_target() { [ -n "$2" ] || { printf '%s' "$1"; return 0; }; printf '%s://%s@%s' "${1%%://*}" "$(jq -rn --arg u "$2" '$u | @uri')" "${1#*://}"; }   # netdrive_target ADDRESS USER -> the address that carries its user
netdrive_status() { jq -r '.status // "unconfirmed"' "$TMP/netdrive.result" > "$TMP/action.status" 2>/dev/null || printf 'unconfirmed\n' > "$TMP/action.status"; }   # a share maybe mounted is said so, never as nothing done
netdrive_mount() {   # netdrive_mount ADDRESS USER -> mounted, gvfs's answer in $TMP/netdrive.result; else why not, false
    printf 'unconfirmed\n' > "$TMP/action.status"
    _nmr=0; printf '%s\n' "${PANEL_PASS:-}" | netdrive_py connect "$1" --user="$2" > "$TMP/netdrive.result" 2>/dev/null || _nmr=$?
    netdrive_status
    [ "$_nmr" -ne 0 ] || [ "$(cat "$TMP/action.status")" != done ] || return 0
    jq -r '.receipt // "the network drive could not be connected"' "$TMP/netdrive.result" 2>/dev/null || echo "$(tl 'the network drive could not be connected')"
    return 1
}
netdrive_unmount() {   # netdrive_unmount ADDRESS -> let go; else why not, false
    printf 'unconfirmed\n' > "$TMP/action.status"
    _nmr=0; netdrive_py disconnect "$1" > "$TMP/netdrive.result" 2>/dev/null || _nmr=$?
    netdrive_status
    [ "$_nmr" -ne 0 ] || return 0
    jq -r '.receipt // "the network drive could not be disconnected"' "$TMP/netdrive.result" 2>/dev/null || echo "$(tl 'the network drive could not be disconnected')"
    return 1
}
netdrive_keep() {   # netdrive_keep ADDRESS USER login|-|no -> its saved line set, or gone (no)
    mkdir_private "$CONFIG_DIR"
    if [ "$3" = no ]; then netdrive_py drop "$NETDRIVES" "$1" > /dev/null 2>&1
    else netdrive_py save "$NETDRIVES" "$1" --user="$2" --login="$3" > /dev/null 2>&1; fi
}
netdrive_act() {   # netdrive_act connect|disconnect|forget|login|restore|open STEP -> one line; false when not done
    netdrive_here || { echo "$(tl 'network drives need gvfs (spark-shell on desktop installs it)')"; return 1; }
    _na=$1; shift; _narg=$*; _nl=''; _nsv=''; _ncn=''; _nfg=''
    case $_na in   # the address, then the settings the gate put at its end
        connect) case $_narg in *' login=on'|*' login=off') _nl=${_narg##* login=}; _narg=${_narg% login=*} ;; esac ;;
        login) case $_narg in *' state=on'|*' state=off') _nl=${_narg##* state=}; _narg=${_narg% state=*} ;; *) echo "$(tl 'login takes on or off')"; return 1 ;; esac ;;
        restore) case $_narg in *' record=forget') _nfg=1; _narg=${_narg% record=forget} ;; esac
            _ncn=${_narg##* connected=}; _narg=${_narg% connected=*}; _nsv=${_narg##* saved=}; _narg=${_narg% saved=*}
            case $_nsv:$_ncn in login:yes|login:no|yes:yes|yes:no|no:yes|no:no) ;; *) echo "$(tl 'restore takes saved login, yes or no and connected yes or no')"; return 1 ;; esac ;;
    esac
    netdrive_parse "$_narg" > "$TMP/netdrive.item" || { jq -r '.receipt // "that is not a share'"'"'s address"' "$TMP/netdrive.item" 2>/dev/null; return 1; }
    jq -r '[.key, .address, .name, .user] | join("\u001f")' "$TMP/netdrive.item" > "$TMP/netdrive.it"
    IFS="$US" read -r _nkey _nad _nname _nu < "$TMP/netdrive.it" || :
    _nrow=$(netdrive_find "$_nkey"); _np=''; _nsu=''; _nsl=''
    if [ -n "$_nrow" ]; then   # the share as it is saved or mounted, in its own spelling
        printf '%s\n' "$_nrow" > "$TMP/netdrive.row"
        IFS="$US" read -r _nad _nname _np _nsu _nsl _nkey < "$TMP/netdrive.row" || :
    fi
    case $_na in
        connect|open)
            if [ "$_na" = open ] && [ -n "$_np" ]; then   # connected already
                [ "$_np" != - ] || { echo "$(tl '%s is connected; it has no folder on this computer (gvfs-fuse)' "$_nname")"; return 1; }
                storage_open "$_np" "$_nname"; return
            fi
            [ "$_na" != open ] || [ -n "$_nrow" ] || { echo "$(tl '%s is neither saved nor connected: connect to it first' "$_nname")"; return 1; }   # open saves nothing new
            [ -n "$_nu" ] || _nu=$_nsu
            case ${_nl:-$_nsl} in on|login) _nl=login ;; *) _nl=- ;; esac   # a share saved keeps its login unless the step says
            netdrive_mount "$_nad" "$_nu" || return 1
            jq -r '[.address, .name, (.path // "")] | join("\u001f")' "$TMP/netdrive.result" > "$TMP/netdrive.it"
            IFS="$US" read -r _nad _nname _np < "$TMP/netdrive.it" || :   # a folder inside an NFS export: the export, as gvfs mounts it
            netdrive_keep "$_nad" "$_nu" "$_nl" || { printf 'partial\n' > "$TMP/action.status"; echo "$(tl 'connected %s, but it could not be saved' "$_nname")"; return 1; }
            if [ "$_na" = open ]; then
                printf 'partial\n' > "$TMP/action.status"   # connected and saved; a window that does not come is half the step
                [ -n "$_np" ] || { echo "$(tl 'connected %s; it has no folder on this computer (gvfs-fuse)' "$_nname")"; return 1; }
                storage_open "$_np" "$_nname"; return
            fi
            echo "connected $_nname" ;;
        disconnect|forget)
            [ -n "$_nrow" ] || { echo "$(tl '%s is neither connected nor saved' "$_nname")"; return 1; }
            if [ "$_na" = forget ]; then   # its undo first: with none kept, it is not forgotten
                _ncn=no; [ -z "$_np" ] || _ncn=yes
                netdrive_forgotten_set "$_nkey" "$_nkey$US$_nad$US$_nsu$US${_nsl:-no}$US$_ncn" 2>/dev/null || { echo "$(tl 'not removed: its undo could not be kept')"; return 1; }
            fi
            [ -z "$_np" ] || netdrive_unmount "$_nad" || { [ "$_na" != forget ] || netdrive_forgotten_set "$_nkey" || :; return 1; }
            if [ "$_na" = disconnect ]; then echo "disconnected $_nname"; return 0; fi
            [ -z "$_nsl" ] || netdrive_keep "$_nad" '' no || { printf 'partial\n' > "$TMP/action.status"; echo "$(tl '%s could not be forgotten' "$_nname")"; return 1; }
            echo "forgot $_nname" ;;
        login)
            [ -n "$_nsl" ] || { echo "$(tl '%s is not saved: connect to it first' "$_nname")"; return 1; }
            case $_nl in on) _nl=login ;; *) _nl=- ;; esac
            netdrive_keep "$_nad" "$_nsu" "$_nl" || { echo "$(tl '%s could not be saved' "$_nname")"; return 1; }
            if [ "$_nl" = login ]; then echo "$(tl '%s connects at login' "$_nname")"; else echo "$(tl '%s no longer connects at login' "$_nname")"; fi ;;
        restore)   # an undo: the saved line first, which holds whatever the server says, then the connection
            if [ -n "$_nfg" ]; then   # of a forget: what its record says, whatever the call does
                _nrec=$(netdrive_forgotten "$_nkey"); [ -n "$_nrec" ] || { echo "$(tl '%s can no longer come back' "$_nname")"; return 1; }
                printf '%s\n' "$_nrec" > "$TMP/netdrive.rec"; IFS="$US" read -r _ _nad _nu _nsv _ncn < "$TMP/netdrive.rec" || :
                netdrive_forgotten_set "$_nkey" || :
            fi
            case $_nsv in yes) _nsv=- ;; esac
            netdrive_keep "$_nad" "$_nu" "$_nsv" || { echo "$(tl '%s could not be saved' "$_nname")"; return 1; }
            _nwhy=''
            case $_ncn:$_np in
                yes:) _nwhy=$(netdrive_mount "$_nad" "$_nu") || : ;;
                no:?*) _nwhy=$(netdrive_unmount "$_nad") || : ;;
            esac
            [ -n "$_nwhy" ] || { echo "$(tl '%s is as it was' "$_nname")"; return 0; }
            printf 'partial\n' > "$TMP/action.status"
            if [ "$_nsv" = no ]; then echo "$_nwhy"; else echo "$(tl '%s is saved again; %s' "$_nname" "$_nwhy")"; fi
            return 1 ;;
        *) echo "$(tl 'network drives take connect, disconnect, forget, login, restore or open')"; return 1 ;;
    esac
}
netdrive_gate() {   # netdrive_gate STEP any|known|disconnect|forget|login|restore -> the canonical step (exit 0), or why not
    netdrive_here || { echo "$(tl 'network drives need gvfs (spark-shell on desktop installs it)')"; return 1; }
    _gt=$1; _gu=''; _gx=''   # the settings a call puts at the end of its step, in its order: their own words alone
    case $2 in
        any) case $_gt in *' login=on'|*' login=off') _gx=" login=${_gt##* login=}"; _gt=${_gt% login=*} ;; esac
            case $_gt in *' user='*) _gu=${_gt##* user=}; _gt=${_gt% user=*} ;; esac ;;
        login) case $_gt in *' state=on'|*' state=off') _gx=" state=${_gt##* state=}"; _gt=${_gt% state=*} ;; *) echo "$(tl "storage: login takes a share's address and state on or off")"; return 1 ;; esac ;;
        restore) _gf=''; case $_gt in *' record=forget') _gf=' record=forget'; _gt=${_gt% record=forget} ;; esac
            case $_gt in *' saved='*' connected='*) _gx=" saved=${_gt##* saved=}"; _gt=${_gt% saved=*} ;; esac
            case $_gx in ' saved=login connected=yes'|' saved=login connected=no'|' saved=yes connected=yes'|' saved=yes connected=no'|' saved=no connected=yes'|' saved=no connected=no') ;;
                *) echo "$(tl "storage: restore takes a share's address, saved login, yes or no and connected yes or no")"; return 1 ;; esac
            _gx=$_gx$_gf ;;
    esac
    case $_gt in *=*) echo "storage: a share's address has no ="; return 1 ;; esac   # no setting hides in it
    netdrive_parse "$_gt" "$_gu" > "$TMP/netdrive.gate" || { jq -r '"storage: " + (.receipt // "that is not a share'"'"'s address")' "$TMP/netdrive.gate" 2>/dev/null; return 1; }
    case $2 in
        any|restore) printf '%s%s\n' "$(jq -r .target "$TMP/netdrive.gate")" "$_gx" ;;   # the user, if any, in the address: one word
        *) _gr=$(netdrive_find "$(jq -r .key "$TMP/netdrive.gate")")
            [ -n "$_gr" ] || { echo "$(tl 'storage: no network drive %s is saved or connected' "$(jq -r .address "$TMP/netdrive.gate")")"; return 1; }
            [ "$2" != login ] || [ -n "$(printf '%s' "$_gr" | cut -d "$US" -f5)" ] || { echo "$(tl 'storage: %s is not saved: connect to it first' "$(printf '%s' "$_gr" | cut -d "$US" -f2)")"; return 1; }
            printf '%s%s\n' "$(printf '%s' "$_gr" | cut -d "$US" -f1)" "$_gx" ;;
    esac
}
netdrive_login() {   # at the desktop's start: each share saved to connect at login, its password from the keyring; the network may come up late
    netdrive_here && netdrive_due || return 0
    netdrive_rows_now | awk -F '\037' '$5 == "login" && $3 == "" { print $1 "\037" $4 "\037" $2 "\037" }' > "$TMP/netdrive.login"
    _ntry=0
    while [ "$_ntry" -lt 6 ] && [ -s "$TMP/netdrive.login" ]; do
        [ "$_ntry" -eq 0 ] || sleep "${SPARK_SHELL_NETDRIVE_WAIT:-10}"   # SPARK_SHELL_NETDRIVE_WAIT: for the tests
        : > "$TMP/netdrive.again"
        while IFS="$US" read -r _nad _nu _nname _nwhy; do
            _nrc=0; printf '\n' | netdrive_py connect "$_nad" --user="$_nu" > "$TMP/netdrive.result" 2>/dev/null || _nrc=$?
            _nwhy=$(jq -r '.receipt // ""' "$TMP/netdrive.result" 2>/dev/null) || _nwhy=''
            case $_nrc:$(jq -r .status "$TMP/netdrive.result" 2>/dev/null) in
                0:done) ;;
                *:refused) notify_send device.error "$_nname did not connect" "$_nwhy" storage "$(tl 'open storage')" ;;   # asked again, the server says the same
                *) printf '%s\037%s\037%s\037%s\n' "$_nad" "$_nu" "$_nname" "$_nwhy" >> "$TMP/netdrive.again" ;;   # no network or no name yet while Wi-Fi comes up, the keyring not yet open: again
            esac
        done < "$TMP/netdrive.login"
        mv "$TMP/netdrive.again" "$TMP/netdrive.login"
        _ntry=$((_ntry + 1))
    done
    while IFS="$US" read -r _nad _nu _nname _nwhy; do
        notify_send device.error "$_nname did not connect" "${_nwhy:-its server did not answer in a minute}" storage "$(tl 'open storage')"
    done < "$TMP/netdrive.login"
}
netdrive_password() {   # netdrive_password NAME -> PANEL_PASS, read from the terminal without echo; false when there is none
    [ -t 0 ] && [ -t 2 ] || return 1
    tl 'password for %s: ' "$1" >&2
    _nstty=$(stty -g 2>/dev/null) || _nstty=''
    # read in a shell of its own whose traps give the terminal its echo back, Ctrl-C too; the password comes back through the shell, never a file
    PANEL_PASS=$(trap '[ -z "$_nstty" ] || stty "$_nstty" 2>/dev/null' EXIT; trap 'exit 130' INT TERM HUP
        stty -echo 2>/dev/null || :; IFS= read -r _npw || :; printf '%s' "$_npw") || PANEL_PASS=''
    printf '\n' >&2
    [ -n "$PANEL_PASS" ]
}

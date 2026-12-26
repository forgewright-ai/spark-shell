# shellcheck extended-analysis=false
# --- the storage
# sets: STORAGE_RULE STORAGE_SEEN
# reads: BAR_SYS MODE NL PANEL_DOT PANEL_RING REPO ROOT STATE_DIR TAB TMP US
STORAGE_SEEN=$STATE_DIR/storage.seen   # a new drive is said once
STORAGE_RULE=etc/polkit-1/rules.d/50-spark-shell-storage.rules
storage_native() { read_once storage.native storage_native_now; }   # -> lib/storage.py's list, read once a rows read
storage_native_now() { command -v lsblk >/dev/null 2>&1 && command -v jq >/dev/null 2>&1 || return 0; python3 -I "$REPO/lib/storage.py" list; }
storage_list() { read_once storage.list storage_list_now; }   # -> "drive NAME DEV SIZE" and "fs NAME DEV SIZE MOUNT DRIVE FSTYPE ID DRIVE LOCK" lines, by US; LOCK locked or unlocked for an encrypted volume
storage_list_now() {
    storage_native > "$TMP/storage.native" || return 1
    [ -s "$TMP/storage.native" ] || return 0
    jq -r '
        . as $all | .[] | select(.removable) | . as $v
        | ($all[] | select(.id == $v.drive)) as $d
        | ($d.label + " (" + ($d.path | split("/") | last) + ")") as $group
        | (if .filesystem == "crypto_LUKS" then (if any($all[]; .parent == $v.id) then "unlocked" else "locked" end) else "" end) as $lock
        | (if .kind == "drive" then ["drive", $group, .path, (.size | tostring), "", "", "", .id, .drive, ""] else empty end),
          (if .filesystem != "" then ["fs", .label, .path, (.size | tostring), (.mounts[0] // ""), $group, .filesystem, .id, .drive, $lock] else empty end)
        | map(gsub("[\u0000-\u001f\u007f|]"; " ")) | join("\u001f")' "$TMP/storage.native"
}
storage_disks() { read_once storage.disks storage_disks_now; }   # -> "disk NAME DEV SIZE" and "part NAME DEV SIZE FSTYPE MOUNT" lines, by US: the disks inside the machine, to look at only
storage_disks_now() {
    storage_native > "$TMP/storage.inside" || return 1
    [ -s "$TMP/storage.inside" ] || return 0
    jq -r '.[] | select(.removable | not)
        | [(if .kind == "drive" then "disk" else "part" end), .label, .path, (.size | tostring), .filesystem, (.mounts[0] // "")]
        | map(gsub("[\u0000-\u001f\u007f|]"; " ")) | join("\u001f")' "$TMP/storage.inside"
}
storage_part_words() {   # storage_part_words SIZE FSTYPE MOUNT -> "12 GB, ext4, mounted at /, 3.1 GB free"
    _pw=$(files_size "$1")
    case $2 in '') ;; crypto_LUKS) _pw="$_pw, $(tl encrypted)" ;; *) _pw="$_pw, $2" ;; esac
    case $3 in ''|'[SWAP]') ;; *) _pw="$_pw, $(tl 'mounted at %s, %s free' "$3" "$(storage_kb "$(storage_free "$3")")")" ;; esac
    printf '%s\n' "$_pw"
}
udisks_here() { [ -z "${SPARK_SHELL_NO_UDISKS:-}" ] && command -v udisksctl >/dev/null 2>&1; }   # SPARK_SHELL_NO_UDISKS: for the tests
storage_free() { df -Pk "$1" 2>/dev/null | awk 'NR == 2 { printf "%s", $4 }'; }   # storage_free MOUNT -> KB free
storage_kb() { case ${1:-0} in *[!0-9]*) return 0 ;; esac; files_size $(( ${1:-0} * 1024 )); }   # storage_kb KB -> 3.1 GB; nothing for a word that is no number (df gives a column of another where a source has a space)
storage_gb() { storage_kb "$1" | tr 'GMKB' 'gmkb'; }   # storage_gb KB -> 3.1 gb: a size as a page says it, its unit lowercase (decision 5 of group four)
storage_here() { read_once storage.here storage_here_now; }   # -> "476.9 GB, 120.3 GB free"
storage_here_now() {
    storage_df > "$TMP/df.here"
    read -r _st _sf 2>/dev/null < "$TMP/df.here" && [ -n "${_sf:-}" ] || return 0
    printf '%s, %s\n' "$(storage_kb "$_st")" "$(tl '%s free' "$(storage_kb "$_sf")")"
}
storage_df() { read_once storage.df storage_df_now; }   # -> the system disk's KB in all and KB free, df asked once a rows read
storage_df_now() { df -Pk / 2>/dev/null | awk 'NR == 2 { print $2, $4 }'; }
storage_space() {   # -> "120.3 GB free of 476.9 GB": the system disk's free space as a fact's value (line 154)
    storage_df > "$TMP/df.space"
    read -r _sst _ssf 2>/dev/null < "$TMP/df.space" && [ -n "${_ssf:-}" ] || return 0
    tl '%s free of %s' "$(storage_kb "$_ssf")" "$(storage_kb "$_sst")"; echo
}
storage_space_gb() {   # -> "190.7 gb free of 476.8 gb": the system disk, the filesystem's sizes, as a page says them
    storage_df > "$TMP/df.space"
    read -r _sst _ssf 2>/dev/null < "$TMP/df.space" && [ -n "${_ssf:-}" ] || return 0
    tl '%s free of %s' "$(storage_gb "$_ssf")" "$(storage_gb "$_sst")"; echo
}
storage_page_rows() {   # home's page of storage (group four): the system disk first, a row a disk inside, a row a drive's
    # volume (a drive of one volume has no heading, of more its name), eject its one action; then the network drives
    udisks_here || printf -- '-\t%s\tshow\t||||no-udisks\n' "$(tl 'udisks is not installed -- finish setup')"
    _ssp=$(storage_space_gb); [ -z "$_ssp" ] || printf -- '-\t%s\tshow\t|%s|||system-disk\n' "$(tl 'system disk')" "$_ssp"
    storage_disks > "$TMP/storage.k" || :
    _sroot=$(awk -F '\037' '$1 == "part" && $6 == "/" { print $3; exit }' "$TMP/storage.k")
    # another disk inside is one row by its label or model; one of more partitions with a file system has them apart,
    # under its name (page-changes, storage 1): DISK<tab>DEV<tab>SIZE<tab>PART<tab>PDEV<tab>PSIZE<tab>MOUNT a line
    awk -F '\037' -v r="$_sroot" '$1 == "disk" { d = $3; n[d] = $2; s[d] = $4; o[++k] = d; next }
        $1 == "part" && index($3, d) == 1 { if (r != "" && $3 == r) sys[d] = 1; if ($5 != "" && $5 != "swap") { c[d]++; p[d, c[d]] = $2 "\t" $3 "\t" $4 "\t" $6 } }
        END { for (i = 1; i <= k; i++) { x = o[i]; if (sys[x]) continue
            if (c[x] > 1) for (j = 1; j <= c[x]; j++) print n[x] "\t" x "\t" s[x] "\t" p[x, j]; else print n[x] "\t" x "\t" s[x] } }' "$TMP/storage.k" |
        while IFS="$TAB" read -r _kn _kd _ks _kpn _kpd _kps _kpm; do
            if [ -z "$_kpd" ]; then printf -- '-\t%s\tshow\t|%s|||disk-%s\n' "$_kn" "$(files_size "$_ks" | tr 'GMKTB' 'gmktb')" "$(printf '%s' "${_kd#/dev/}" | tr -c 'A-Za-z0-9_-' '-')"
            else
                if [ -n "$_kpm" ]; then _kpv=$(tl '%s free' "$(storage_gb "$(read_once "free.${_kpd##*/}" storage_free "$_kpm")")"); else _kpv=$(files_size "$_kps" | tr 'GMKTB' 'gmktb'); fi
                printf -- '-\t%s\tshow\t%s|%s|||disk-%s\n' "${_kpn:-${_kpd#/dev/}}" "$_kn" "$_kpv" "$(printf '%s' "${_kpd#/dev/}" | tr -c 'A-Za-z0-9_-' '-')"
            fi
        done
    # an encrypted volume that is unlocked is locked from the volume it opened: "lock" is among that volume's actions,
    # never a row (page-changes, storage); its row here says which volume, and rows.sh folds it in
    storage_native 2>/dev/null | jq -r '.[] | select((.parent // "") != "") | .id + "\t" + .parent' > "$TMP/storage.p" 2>/dev/null || : > "$TMP/storage.p"
    storage_list > "$TMP/storage.l" || { printf -- '-\t%s\tshow\n' "$(tl 'the drives could not be read')"; return 0; }
    awk -F '\037' '$1 == "drive" { print $2 "\t" $8 }' "$TMP/storage.l" > "$TMP/storage.d"
    while IFS="$TAB" read -r _sdn _sdi; do
        awk -F '\037' -v d="$_sdi" '$1 == "fs" && $9 == d' "$TMP/storage.l" | while IFS="$US" read -r _sk _sn _sd _ss _sm _sdr _sf _sid _sparent _slk; do
            if [ "$_sf" = crypto_LUKS ] && [ "$_slk" = unlocked ]; then
                _sch=$(awk -F '\t' -v c="$_sid" '$2 == c { print $1; exit }' "$TMP/storage.p")
                [ -z "$_sch" ] || awk -F '\037' -v c="$_sch" '$1 == "fs" && $8 == c { f = 1 } END { exit !f }' "$TMP/storage.l" || _sch=''   # listed, or no row takes lock
                printf -- '-\t%s\tlock %s\t%s||\n' "${_sch:-$_sn}" "$_sid" "$_sdr"   # the text: the volume it opened, whose row takes lock; else its own name, a row with lock and eject
            elif [ "$_sf" = crypto_LUKS ]; then printf '%s\t%s\tunlock %s\t%s|%s|\n' "$PANEL_RING" "$(tl 'unlock %s' "$_sn")" "$_sid" "$_sdr" "$(tl 'encrypted, %s' "$(files_size "$_ss" | tr 'GMKTB' 'gmktb')")"
            elif [ -n "$_sm" ]; then printf '%s\t%s\topen %s\t%s|%s|\n' "$PANEL_DOT" "$_sn" "$_sid" "$_sdr" "$(tl '%s free' "$(storage_gb "$(read_once "free.${_sd##*/}" storage_free "$_sm")")")"
            else printf -- '-\t%s\tmount %s\t%s|%s|\n' "$_sn" "$_sid" "$_sdr" "$(files_size "$_ss" | tr 'GMKTB' 'gmktb')"; fi
        done
        printf -- '-\teject %s\teject %s\t%s||\n' "$_sdn" "$_sdi" "$_sdn"
    done < "$TMP/storage.d"
    netdrive_rows > "$TMP/netdrive.r"   # a connected one carries the dot and no words, one not connected says so; its page holds the rest
    # a drive is named by its share alone ("media"), its address on its page; where two saved drives share a name, the
    # host tells them apart ("media on nas.local"), as partitions are (page-changes, storage 4a)
    _ntw=$(while IFS="$US" read -r _ _nn _; do printf '%s\n' "${_nn% on *}"; done < "$TMP/netdrive.r" | sort | uniq -d)
    while IFS="$US" read -r _na _nn _np _nu _nl _; do
        printf '%s\n' "$_ntw" | grep -qxF -- "${_nn% on *}" || _nn=${_nn% on *}
        if [ -n "$_np" ]; then printf '%s\t%s\topen %s\tnetwork drives||\n-\tdisconnect %s\tdisconnect %s\tnetwork drives||\n' "$PANEL_DOT" "$_nn" "$_na" "$_nn" "$_na"
        else printf -- '-\t%s\tconnect %s\tnetwork drives|%s|\n' "$_nn" "$_na" "$(tl 'not connected')"; fi
    done < "$TMP/netdrive.r"
    ! netdrive_here || printf -- '-\t%s\tconnect\tnetwork drives||\n' "$(tl 'connect to server')"
}
provide_netdrive_page() {   # provide_netdrive_page ADDRESS -> a network drive's page: its address and user; a saved one connect at login as a switch, and forget
    netdrive_rows > "$TMP/netdrive.p"
    _ngr=$(ADDR=$1 awk -F '\037' '$1 == ENVIRON["ADDR"] { print; exit }' "$TMP/netdrive.p"); [ -n "$_ngr" ] || return 1
    # its title is its row's name: the share alone ("media"), the host only where two saved drives share it; the
    # address fact says the server (the coordinator, 2026-12-25)
    _ngn=$(printf '%s\n' "$_ngr" | awk -F '\037' '{ print $2 }')
    _ngs=${_ngn% on *}
    [ "$(S=$_ngs awk -F '\037' '$2 == ENVIRON["S"] || index($2, ENVIRON["S"] " on ") == 1 { c++ } END { print c + 0 }' "$TMP/netdrive.p")" -gt 1 ] || _ngn=$_ngs
    printf '%s\n' "$_ngr" | jq -Rc --arg name "$_ngn" --slurpfile T "$(lang_json)" '
        def tr: ($T[0][.] // .);
        split("\u001f") | . as [$a, $n, $p, $u, $l]
        | def row: {sign: "blank", tool: null, more: [], columns: [], children: null, group: null} + .;
          def t($x; $s): {name: $x, arguments: ({address: $a} + $s)};
        {title: $name, rows: ([{id: "storage:drive:address", text: ("address" | tr), columns: [$a], row_kind: "fact"} | row]
            + (if $u != "" then [{id: "storage:drive:user", text: ("user" | tr), columns: [$u], row_kind: "fact"} | row] else [] end)
            + (if $l != "" then [{id: "storage:drive:login", text: ("connect at login" | tr), row_kind: "switch",
                switch: {on: ($l == "login"), turn_on: t("storage_login"; {state: "on"}), turn_off: t("storage_login"; {state: "off"})}} | row,
                {id: "storage:drive:forget", text: ("forget" | tr), tool: t("storage_forget"; {})} | row] else [] end))}'
}
storage_find() { TARGET=$2 awk -F '\037' -v k="$1" '$1 == k && $8 == ENVIRON["TARGET"] { print }' "$TMP/storage.l"; }   # only an exact native selection, never a label
storage_act() {   # storage_act mount|unmount|open|eject|unlock|lock ID -> verified native result (unlock reads PANEL_PASS); connect|disconnect|forget|login|restore ADDRESS and open ADDRESS: a network drive
    case $1:$2 in connect:*|disconnect:*|forget:*|login:*|restore:*|open:smb://*|open:nfs://*) netdrive_act "$@"; return ;; esac
    udisks_here || { echo "$(tl 'udisks is not installed -- run spark-shell on desktop')"; return 1; }
    _sr=0
    if [ "$1" = unlock ]; then printf '%s\n' "${PANEL_PASS:-}" | python3 -I "$REPO/lib/storage.py" unlock "$2" > "$TMP/storage.result" || _sr=$?   # the passphrase on stdin: never an argument, never a file
    else python3 -I "$REPO/lib/storage.py" "$1" "$2" > "$TMP/storage.result" || _sr=$?; fi
    jq -r '.status // "unconfirmed"' "$TMP/storage.result" > "$TMP/action.status"
    if [ "$_sr" != 0 ]; then jq -r '.receipt // "the storage operation could not be confirmed"' "$TMP/storage.result"; return 1; fi
    if [ "$1" = open ]; then
        _sm=$(jq -r '.mount // empty' "$TMP/storage.result")
        [ -n "$_sm" ] || { echo "$(tl 'the mount point could not be confirmed')"; return 1; }
        storage_open "$_sm" 'the selected volume'
    else jq -r .receipt "$TMP/storage.result"; fi
}
storage_open() {   # storage_open DIR NAME -> a file manager or terminal
    wm_up || { echo "$(tl '%s is at %s' "$2" "$1")"; return 0; }
    case $1 in *"$NL"*|*\\*) echo "$(tl '%s is at %s' "$2" "$1")"; return 0 ;; esac   # sway ends its command at a line break and reads a backslash as an escape inside quotes, sh does not: a drive's label never reaches sway with either. A comma, a semicolon or a quote is safe in sh's quotes (gvfs-fuse names a share's folder with a comma)
    _so=$(term_in_dir "$1")
    if command -v xdg-open >/dev/null 2>&1 && [ -n "$(xdg-mime query default inode/directory 2>/dev/null)" ]; then _so="xdg-open $(sh_q "$1")"; fi
    _wr=0; win_exec "$_so" || _wr=$?
    [ "$_wr" -ne 2 ] || { echo "$(tl 'could not open %s' "$2")"; return 1; }
    [ "$_wr" -eq 0 ] || { echo "$(tl '%s is at %s' "$2" "$1")"; return 0; }
    : > "$TMP/opened"; echo "opened $2"
}
storage_drives() { storage_list | awk -F '\037' '$1 == "drive" { print $3 "\t" $4 "\t" $2 }'; }   # -> DEV<tab>SIZE<tab>NAME per drive
storage_sig() { _bsg=''; for _b in "$BAR_SYS"/block/sd* "$BAR_SYS"/block/mmcblk* "$BAR_SYS"/block/nvme*; do [ ! -e "$_b" ] || _bsg="$_bsg ${_b##*/}"; done; }   # _bsg: the disks; no process, the bar asks every second
storage_notice() {   # a new drive, said once
    command -v lsblk >/dev/null 2>&1 || return 0
    # The look runs in a shell of its own that always ends well. The bar's loop asks for it, and that loop traps the bar's
    # redraw signal: bash ends a shell under set -e when a trapped signal comes while it waits on a command that failed, the
    # first of a pipeline too, whatever follows it (`|| :` does not help), and grep says 1 at every look that finds no new
    # drive. The loop ended there and was started again, its failed change's sign lost. In here no signal is trapped, and
    # the loop waits on nothing that fails; a look that cannot be kept is taken again
    (
        set +e
        storage_drives > "$TMP/drives.now"
        if [ -n "${_storage_seen:-}" ] && [ -f "$STORAGE_SEEN" ]; then
            grep -vxF -f "$STORAGE_SEEN" "$TMP/drives.now" | while IFS="$TAB" read -r _d _s _n; do
                notify_send device.added "$(tl '%s plugged in' "$_n")" "$(tl '%s, not mounted' "$(files_size "$_s")")" storage "$(tl 'open storage')"
            done
        fi
        mkdir_private "$STATE_DIR" && cp "$TMP/drives.now" "$STORAGE_SEEN"
        exit 0
    )
    _storage_seen=1
}
# the drives' rule: a local, active session where logind (elogind on runit) tells polkit who sits at the screen; with no
# logind polkit sees no session, so v0.178's rule, the desktop's user, byte for byte: a machine that has it keeps it as written
storage_rule() {
    _sr=50-spark-shell-storage; [ -d "$ROOT/run/systemd/seats" ] || _sr=$_sr-nologind
    render_sed "s|@USER@|$(esc "$(id -un)")|g" "$REPO/template/etc/polkit-1/rules.d/$_sr.rules"
}
storage_apply() {   # on desktop's storage row: the polkit rule
    [ "$(init_shape)" = runit ] || return 0
    storage_rule > "$TMP/storage.rules"; _rs=$(cksum < "$TMP/storage.rules")
    _recorded=$(cat "$STATE_DIR/storage.polkit" 2>/dev/null) || _recorded=''
    _srs=$(rule_standing "$ROOT/$STORAGE_RULE" "$_recorded" "$_rs")
    [ "$_srs" = write ] || [ "$_srs" = look ] || { storage_rule_said "$_srs" "$_rs"; return 0; }
    need storage "let $(id -un) mount and eject USB drives: /$STORAGE_RULE (polkit, sudo)" && seat_root on "the drives" || return 0
    if [ "$_srs" = look ]; then   # its folder is closed to you: looked at with the root you just gave, before a write
        _srs=$(rule_standing "$ROOT/$STORAGE_RULE" "$_recorded" "$_rs" ask)
        [ "$_srs" = write ] || { storage_rule_said "$_srs" "$_rs"; return 0; }
    fi
    if root_try "$TMP/storage.rules" "$ROOT/$STORAGE_RULE" 0644; then   # it makes the folder too
        mkdir_private "$STATE_DIR"; printf '%s\n' "$_rs" > "$STATE_DIR/storage.polkit"
        ok storage "you mount and eject drives (/$STORAGE_RULE)"
    else row todo storage "the polkit rule could not be written${root_why:+: $root_why} -- spark-shell on desktop again"; acting=0; fi
}
storage_rule_said() {   # storage_rule_said keep|adopt|preserved|look [CKSUM] -- the row of a rule left as it is. One that is this code's with no record (adopt: as an off before v0.184 left it where the folder is closed to you) gets its record, so off takes it back
    case $1 in
        adopt) [ "$MODE" = dry ] || { mkdir_private "$STATE_DIR"; printf '%s\n' "$2" > "$STATE_DIR/storage.polkit"; }
            ok storage "you mount and eject drives (/$STORAGE_RULE)" ;;
        keep) ok storage "you mount and eject drives (/$STORAGE_RULE)" ;;
        look) row todo storage "/$STORAGE_RULE could not be looked at -- spark-shell on desktop again"; acting=0 ;;
        *) row todo storage "the native storage policy changed; it is preserved (/$STORAGE_RULE)"; acting=0 ;;
    esac
}
storage_off() {   # by the record only
    [ -e "$STATE_DIR/storage.polkit" ] || return 0
    _recorded=$(cat "$STATE_DIR/storage.polkit")
    case $(root_rule_state "$ROOT/$STORAGE_RULE") in   # what can be told before a password is asked for
        none) [ "$MODE" = dry ] || rm -f "$STATE_DIR/storage.polkit"; return 0 ;;
        hidden|"$_recorded") ;;   # closed to you: looked at below, with the root you give; or there, as this code wrote it
        *) storage_rule_said preserved; return 0 ;;
    esac
    need storage "the polkit rule for your drives removed, as spark-shell wrote it (sudo)" || return 0
    seat_root off "the drives" || return 0
    case $(rule_take "$ROOT/$STORAGE_RULE" "$_recorded") in
        gone) rm -f "$STATE_DIR/storage.polkit"; row ok storage "the polkit rule for your drives is gone" ;;
        none) rm -f "$STATE_DIR/storage.polkit" ;;
        changed) storage_rule_said preserved ;;
        *) row todo storage "/$STORAGE_RULE stays -- spark-shell off desktop again" ;;
    esac
}


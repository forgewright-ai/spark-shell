# shellcheck extended-analysis=false
# --- vault: the person's saved passwords, in the standard Secret Service (gnome-keyring's login keyring). The login
# password opens it at sign-in (greetd's PAM, login.sh), the desktop's lock closes it and the lock's PAM opens it again.
# A password moves on stdin and stdout alone: never an argument, a log line, a receipt or a row. A model sees whether
# the keyring is locked, nothing more: no entry's name, user or site, and no step of the section.
# sets: VAULT_COPY_SECONDS VAULT_PY
# reads: DIALOG_BIN PANEL_SEP REPO TMP
VAULT_PY=$REPO/lib/vault.py
VAULT_COPY_SECONDS=30
vault_py() { python3 -I "$VAULT_PY" "$@"; }
vault_state() { _vs=$(vault_py state 2>/dev/null) || _vs=none; case $_vs in locked|unlocked) printf '%s\n' "$_vs" ;; *) echo none ;; esac; }   # -> locked | unlocked | none
vault_session() {   # at the desktop's start: the keyring PAM started at sign-in (or a new one) answers on this session's bus
    command -v gnome-keyring-daemon >/dev/null 2>&1 || return 0
    gnome-keyring-daemon --start --components=secrets >/dev/null 2>&1 || :
}
vault_close() {   # the desktop locked: the keyring with it, its PAM opens it again with the password
    [ "$(vault_state)" = unlocked ] || return 0
    vault_py lock >/dev/null 2>&1 || :
}
panel_rows_passwords() {   # the terminal's panel: the keyring's state alone; the entries are the dialog's
    case $(vault_state) in
        none) printf -- '-\tno keyring here\tshow\t||||fault\n-\tfinish setup to install gnome-keyring\tshow\t||||why\n' ;;
        *) printf -- '-\t%s\tshow\n' "$(tl 'the keyring is %s' "$(vault_state)")" ;;
    esac
}
vault_words() { case $1 in locked) echo "locked" ;; unlocked) echo "unlocked" ;; *) echo "no keyring" ;; esac; }   # vault_words STATE -> the state as the row says it
provide_vault_rows() {   # -> the passwords section's rows resource: the keyring's state, then for the person alone a new
    # password and the saved ones, each copied with Enter, renamed, changed or removed among its steps
    _vst=$(vault_state); : > "$TMP/vault.list"; _vot=0
    if provide_person_ok && [ "$_vst" = unlocked ]; then
        vault_py list > "$TMP/vault.all" 2>/dev/null || :
        grep -v '^others	' "$TMP/vault.all" > "$TMP/vault.list" || :
        _vot=$(sed -n 's/^others	//p' "$TMP/vault.all"); case $_vot in ''|*[!0-9]*) _vot=0 ;; esac
    fi
    _vp=''; ! provide_person_ok || _vp=1
    jq -Rn --arg st "$_vst" --arg said "$(vault_words "$_vst")" --arg person "$_vp" --arg sep "$PANEL_SEP" --argjson others "$_vot" '
        [inputs | split("\t") | select(length >= 2)] as $e
        | ([if $st == "none" then {id: "passwords:fault", sign: "blank", text: "no keyring here", tool: null, more: [], columns: []},
                {id: "passwords:why", sign: "blank", text: "finish setup to install gnome-keyring", tool: null, more: [], columns: [], muted: true}
            elif $person == "" then {id: "passwords:keyring", sign: "blank", text: "keyring", columns: [$said], more: [], tool: null}
            else {id: "passwords:keyring", sign: "blank", text: "keyring", columns: [], more: [], tool: null, row_kind: "switch",   # on when unlocked; the passwords show while it is (group four)
                switch: {on: ($st == "unlocked"), turn_on: {name: "passwords_unlock", arguments: {}, ask: ["password"]}, turn_off: {name: "passwords_lock", arguments: {}}}} end]
          + (if $person == "" or $st != "unlocked" then [] else
              [{id: "passwords:new", sign: "blank", text: "add a password", columns: [], more: [],
                tool: {name: "passwords_add", arguments: {}, ask: ["name", "password"]}}]
              + [$e[] | {id: ("passwords:entry:" + .[0]), sign: "blank", text: .[1],
                  columns: [[.[2], .[3]] | map(select(. != "")) | join(" " + $sep + " ")] | map(select(. != "")),
                  tool: {name: "passwords_copy", arguments: {id: .[0]}},
                  more: [{name: "passwords_rename", arguments: {id: .[0]}, ask: ["name"], said: "rename"},
                         {name: "passwords_change", arguments: {id: .[0]}, ask: ["password"], said: "change password"},
                         {name: "passwords_remove", arguments: {id: .[0]}, said: "remove"}]}]
              + (if $others > 0 then [{id: "passwords:apps", sign: "blank", text: "\($others) saved by apps, not listed", tool: null, more: [], columns: [], muted: true}] else [] end)
            end)) as $rows
        | {title: "passwords", state: $said, rows: $rows, short: [$rows[].id], private: true}' < "$TMP/vault.list"
    rm -f "$TMP/vault.list" "$TMP/vault.all"
}
vault_copy() {   # vault_copy ID -- the password on the clipboard for VAULT_COPY_SECONDS, marked so no history keeps it, then cleared
    [ -x "$DIALOG_BIN" ] || { echo "$(tl 'home is not installed, so nothing can hold the copy')"; return 1; }
    # the password goes from the keyring to the clipboard's holder through one pipe; the holder outlives this step
    vault_py list 2>/dev/null | cut -f1 | grep -qx "$1" || { echo "$(tl 'no such entry, or the keyring is locked')"; return 1; }
    # the holder says held once the clipboard holds it, and lets the pipe go: copied is said only then
    _vcs=$(vault_py secret "$1" 2>/dev/null | apart "$DIALOG_BIN" clip --for "$VAULT_COPY_SECONDS" 2>/dev/null) || :
    case $_vcs in
        held) echo "$(tln "$VAULT_COPY_SECONDS" 'copied, the clipboard clears in %d second' 'copied, the clipboard clears in %d seconds')" ;;
        'no: '*) printf '%s\n' "$(tl 'not copied: %s' "${_vcs#no: }")"; return 1 ;;
        *) echo "$(tl 'not copied: the clipboard holder did not start')"; return 1 ;;
    esac
}
provide_vault_call() {   # provide_vault_call ID TOOL ARGUMENTS -- a step on the keyring; the answer carries the rows as they are now
    _vid=$(printf '%s' "$3" | jq -r '.id // ""'); _vnm=$(printf '%s' "$3" | jq -r '.name // ""')
    _vpw=$(printf '%s' "$3" | jq -r '.password // ""')   # a shell variable alone: never a file, an argument or a line out
    _vrc=0
    case $2 in
        passwords_unlock) _vo=$(printf '%s\n' "$_vpw" | vault_py unlock 2>&1) && _vo="the keyring is unlocked" || _vrc=1 ;;
        passwords_lock) _vo=$(vault_py lock 2>&1) && _vo="the keyring is locked" || _vrc=1 ;;
        passwords_add) _vo=$({ jq -cn --arg n "$_vnm" '{name: $n}'; printf '%s\n' "$_vpw"; } | vault_py add 2>&1) && { _vn=$(printf '%s' "$_vo" | cut -f2); if [ -n "$_vpw" ]; then _vo="saved $_vn"; else _vo=$(tl 'saved %s with a generated password' "$_vn"); fi; } || _vrc=1 ;;
        passwords_copy) _vo=$(vault_copy "$_vid" 2>&1) || _vrc=1 ;;
        passwords_rename) _vo=$(printf '%s\n' "$_vnm" | vault_py rename "$_vid" 2>&1) && _vo="renamed to $_vo" || _vrc=1 ;;   # the name on stdin: never in a process list
        passwords_change) _vo=$(printf '%s\n' "$_vpw" | vault_py change "$_vid" 2>&1) && { if [ -n "$_vpw" ]; then _vo=$(tl 'password changed'); else _vo=$(tl 'password changed to a generated one'); fi; } || _vrc=1 ;;
        passwords_remove) _vo=$(vault_py remove "$_vid" 2>&1) && _vo="removed" || _vrc=1 ;;
        *) _vo="no step $2 here"; _vrc=1 ;;
    esac
    _vpw=''
    _vo=$(printf '%s' "$_vo" | head -1 | scrub_text)
    if [ "$_vrc" -ne 0 ]; then provide_refuse "$1" "passwords: ${_vo:-the keyring refused}"; return 0; fi
    provide_vault_rows > "$TMP/vault.rows" || echo '{}' > "$TMP/vault.rows"
    rpc_result "$1" "$(jq -cn --arg r "$_vo" --slurpfile rows "$TMP/vault.rows" '{receipt: $r, status: "succeeded", rows: $rows[0]} | {content: [{type: "text", text: .receipt}], structuredContent: ., isError: false}')"
}

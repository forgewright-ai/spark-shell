# shellcheck extended-analysis=false
# --- accounts: the people who use this machine, their roles (administrator or standard), their groups, and how far
# the AI may act for each. The people's accounts are read as anyone may read them; a change runs as root through
# spark-shell's helper alone (template/usr/local/lib/spark-shell/accounts), allowed by sudo to administrators, with
# the administrator's password where sudo asks for one. Every change is a person's step, never a model's: a model
# reads the accounts' names and roles, nothing more, and only where the account's AI setting lets it read.
# sets: ACCOUNTS_DOWNLOADS ACCOUNTS_GROUPS ACCOUNTS_HELPER ACCOUNTS_MARK ACCOUNTS_SUDOERS
# reads: DIALOG_BIN DISTRO OS PANEL_SEP REPO ROOT STATE_DIR TAB TMP
ACCOUNTS_HELPER=usr/local/lib/spark-shell/accounts
ACCOUNTS_SUDOERS=etc/sudoers.d/spark-shell-accounts
ACCOUNTS_GROUPS=var/lib/spark-shell-accounts/groups   # the groups the helper made
# The switch "run downloaded programs" (the security reviewer's terms A): the accounts it is on for, NAME:UID a line, in
# root's list beside the groups. Only the helper writes it, and only sudo's administrators run the helper, so a standard
# account cannot turn it on for itself. Absent: off for every account, as on every install
ACCOUNTS_DOWNLOADS=var/lib/spark-shell-accounts/downloads
downloads_on() {   # downloads_on NAME -> 0 when the switch is on for NAME: its line in the list, the list and its folder
    # root's and written by root alone, no link; anything else is off. ROOT, the tests' root, stands for / and its owner for root
    [ "$OS" = Linux ] || return 1
    _dof=$ROOT/$ACCOUNTS_DOWNLOADS; _doo=0; [ -z "$ROOT" ] || _doo=$(ls -nd "$ROOT" 2>/dev/null | awk '{ print $3 }')
    for _dop in "$_dof" "${_dof%/*}"; do
        [ ! -L "$_dop" ] && [ -n "$(find "$_dop" -prune -user "${_doo:-0}" ! -perm -0002 ! -perm -0020 2>/dev/null)" ] || return 1
    done
    # the name and its number both: an account removed outside home and made again under its name starts off
    _dou=$(getent passwd "$1" 2>/dev/null | awk -F: -v n="$1" '$1 == n { print $3; exit }')
    case $_dou in ''|*[!0-9]*) return 1 ;; esac
    [ -f "$_dof" ] && grep -qxF -- "$1:$_dou" "$_dof" 2>/dev/null
}
accounts_admin_group() { if [ "$DISTRO" = debian ]; then echo sudo; else echo wheel; fi; }   # -> the group whose members administer: Debian's and Ubuntu's sudo, the others' wheel
accounts_def() { _ad=$(awk -v k="$1" '$1 == k { print $2; exit }' "$ROOT/etc/login.defs" 2>/dev/null) || _ad=''; case $_ad in ''|*[!0-9]*) printf '%s\n' "$2" ;; *) printf '%s\n' "$_ad" ;; esac; }   # accounts_def KEY DEFAULT -> login.defs' number
accounts_people() {   # -> NAME<tab>FULL NAME<tab>ROLE<tab>STATE<tab>SIGNED-IN<tab>GROUPS for each person's account, by name
    _alo=$(accounts_def UID_MIN 1000); _ahi=$(accounts_def UID_MAX 60000); _aag=$(accounts_admin_group)
    # colons between, as passwd has them: an empty full name stays a field (a tab between would fold into the next)
    getent passwd 2>/dev/null | awk -F: -v lo="$_alo" -v hi="$_ahi" '$3 >= lo && $3 <= hi { print $1 ":" $5 ":" $7 }' | sort | while IFS=: read -r _an _af _as; do
        case $_an in ''|*[!a-z0-9_-]*) continue ;; esac
        _ag=$(id -nG "$_an" 2>/dev/null | tr ' ' ','); _ar=standard
        case ",$_ag," in *",$_aag,"*) _ar=admin ;; esac
        _ast=active; case $_as in */nologin|*/false) _ast=disabled ;; esac
        _ai=no; ! pgrep -u "$_an" >/dev/null 2>&1 || _ai=yes
        printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$_an" "${_af%%,*}" "$_ar" "$_ast" "$_ai" "$_ag"
    done
}
# -> GROUP<tab>MEMBERS<tab>MADE for the people's own groups (GID_MIN to GID_MAX) that are no account's own; MADE is yes
# for a group the helper made (its list, NAME:GID a line), the only ones whose members change here
accounts_own_groups() {
    _aglo=$(accounts_def GID_MIN 1000); _aghi=$(accounts_def GID_MAX 60000)
    getent passwd 2>/dev/null | cut -d: -f4 | sort -u > "$TMP/accounts.primary"
    getent group 2>/dev/null | awk -F: -v lo="$_aglo" -v hi="$_aghi" '$3 >= lo && $3 <= hi { print $3 "\t" $1 "\t" $4 }' | while IFS="$TAB" read -r _agi _agn _agm; do
        grep -qx "$_agi" "$TMP/accounts.primary" && continue
        _agd=no; ! grep -qxF "$_agn:$_agi" "$ROOT/$ACCOUNTS_GROUPS" 2>/dev/null || _agd=yes
        printf '%s\t%s\t%s\n' "$_agn" "$_agm" "$_agd"
    done
}
# -> 0 when sudo asks this administrator's password for the helper: a real run of its step that does nothing, not
# sudo -l, whose own rule (listpw) says nothing about the helper's
accounts_sudo_asks() { ! sudo -n "/$ACCOUNTS_HELPER" check </dev/null >/dev/null 2>&1; }
ACCOUNTS_MARK='spark-shell accounts'   # the helper's stdin begins with it: what sudo did not take is never a step's
accounts_ready() { [ -x "$ROOT/$ACCOUNTS_HELPER" ]; }   # the sudo rule beside it is root's alone to read: sudo itself says when it is missing
accounts_root() {   # accounts_root PASSWORD VERB ARG... -- the helper as root; the password, where sudo asks one, then what the verb reads, on stdin. Its last line out, and its status
    _arp=$1; shift
    accounts_ready || { echo "$(tl 'no accounts helper -- run spark-shell on desktop')"; return 1; }
    if accounts_sudo_asks; then
        [ -n "$_arp" ] || { echo "$(tl 'your password is needed for this change')"; return 1; }
        _ars=0; { printf '%s\n%s\n' "$_arp" "$ACCOUNTS_MARK"; cat; } | sudo -S -k -p '' "/$ACCOUNTS_HELPER" "$@" > "$TMP/accounts.out" 2>&1 || _ars=$?   # under set -e: the status kept, never an exit
    else
        _ars=0; { printf '%s\n' "$ACCOUNTS_MARK"; cat; } | sudo -n "/$ACCOUNTS_HELPER" "$@" > "$TMP/accounts.out" 2>&1 || _ars=$?
    fi
    _arp=''
    sed 's/^accounts: //;/^sudo: .*incorrect password/s/.*/the password is wrong/;/^Sorry, try again/d;/^sudo: a password is required/s/.*/the password is wrong/' "$TMP/accounts.out" | grep . | tail -1
    rm -f "$TMP/accounts.out"
    return "$_ars"
}
accounts_ai() { _aa=${AI_ACCESS:-act}; case $_aa in off|read|act) printf '%s\n' "$_aa" ;; *) echo act ;; esac; }   # -> this account's AI setting: off, read or act
accounts_ai_words() { case $1 in off) echo "off" ;; read) echo "$(tl 'read only')" ;; *) echo "$(tl 'acts after you approve')" ;; esac; }
accounts_ai_set() {   # accounts_ai_set off|read|act -- this account's own, in its config: a model never changes it
    case $1 in off|read|act) ;; *) echo "$(tl 'ai access: off, read or act')"; return 1 ;; esac
    config_set AI_ACCESS "$1" >/dev/null && echo "$(tl 'ai access: %s' "$(accounts_ai_words "$1")")"
}
panel_rows_accounts() {   # the terminal's panel: the people's accounts, each with its role
    accounts_people | cut -f1,3 | while IFS="$TAB" read -r _an _ar; do
        printf -- '-\t%s %s %s\tshow\n' "$_an" "$PANEL_SEP" "$_ar"
    done
}
provide_accounts_rows() {   # -> the accounts section's rows resource: the AI setting of this account, the people's accounts
    # with their steps, a new account, the people's own groups; a model reads the names and roles alone
    accounts_people > "$TMP/accounts.people"; accounts_own_groups > "$TMP/accounts.groups"
    _ap=''; ! provide_person_ok || _ap=1
    _aask='[]'; [ -z "$_ap" ] || ! accounts_sudo_asks || _aask='["password"]'
    _aok=''; ! accounts_ready || _aok=1
    jq -Rn --slurpfile T "$(lang_json)" --arg me "$(id -un)" --arg ai "$(accounts_ai)" --arg person "$_ap" --argjson auth "$_aask" --arg ready "$_aok" --arg sep "$PANEL_SEP" --arg count "$(tln "$(grep -c . "$TMP/accounts.people" || :)" '%d user' '%d users')" \
        --rawfile groups "$TMP/accounts.groups" '
        def tr: ($T[0][.] // .);
        def b64: @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_");
        def step($n; $a; $ask; $w): {name: $n, arguments: $a, ask: ($ask + $auth), said: ($w | tr)};
        [inputs | split("\t") | select(length >= 6)] as $p
        | ($groups | split("\n") | map(select(. != "") | split("\t"))) as $g
        | (if $person == "" then
            [$p[] | {id: ("accounts:" + .[0]), sign: "blank", text: .[0], columns: [.[2] | tr], tool: null, more: []}]
          else   # group four: the users first under no heading, then your account, groups; a user opens its page and nothing else
            [$p[] | . as $a | {id: ("accounts:" + $a[0]), sign: "opens", group: "", text: $a[0],
                columns: [([(if $a[2] == "admin" then "administrator" | tr else "standard" | tr end)] + (if $a[3] == "disabled" then ["disabled" | tr] else [] end)) | join(", ")
                    | if $a[4] == "yes" then . as $r | ("%s, logged in" | tr | sub("%s"; $r)) else . end],
                tool: null, more: [], children: ("spark-shell://accounts/rows/user/" + ($a[0] | b64))}]
            + (if $ready == "" then [{id: "accounts:helper", sign: "blank", text: ("no accounts helper -- finish setup" | tr), group: "", tool: null, more: [], columns: [], muted: true}]
               else [{id: "accounts:new", sign: "blank", text: ("add a user" | tr), group: "", columns: [], more: [],
                      tool: {name: "accounts_add", arguments: {}, ask: (["name", "new_password"] + $auth)}}] end)
            + [{id: "accounts:ai", sign: "blank", text: ("ai access" | tr), group: "your account", more: [], tool: null, columns: [], row_kind: "choice",
              step: {values: [{shown: "off", sent: "off"}, {shown: "read only", sent: "read"}, {shown: "acts after you approve", sent: "act"}],
                     at: (["off", "read", "act"] | index($ai)), set: {name: "accounts_ai", arguments: {}}, key: "level", words: ["back", "next"], kind: "pick"}},
             {id: "accounts:password", sign: "blank", text: ("change password" | tr), group: "your account", columns: [], more: [], tool: {name: "accounts_own_password", arguments: {}}}]
            + [$g[] | {id: ("accounts:group:" + .[0]), sign: "blank", text: .[0], group: "groups", columns: [(.[1] // "") | if . == "" then "no members" | tr else gsub(","; ", ") end],
                tool: null, more: (if $ready == "" or .[2] != "yes" then [] else
                    [step("accounts_member_add"; {group: .[0]}; ["name"]; "add a member")]
                    + [(.[0]) as $gn | (.[1] // "") | split(",")[] | select(. != "") | . as $m | step("accounts_member_remove"; {group: $gn, name: .}; []; "remove %s") | .said |= sub("%s"; $m)]
                    + [step("accounts_group_remove"; {name: .[0]}; []; "remove group")] end)}]
            + (if $ready == "" then [] else [{id: "accounts:group-new", sign: "blank", text: ("add a group" | tr), group: "groups", columns: [], more: [],
                tool: {name: "accounts_group_add", arguments: {}, ask: (["name"] + $auth)}}] end)
          end) as $rows
        | {title: "accounts", state: $count, rows: $rows, short: [$rows[].id], private: true}' < "$TMP/accounts.people"
}
provide_accounts_user_page() {   # provide_accounts_user_page NAME -> a user's page (group four): name, full name, account type a pick,
    # log in a switch, run downloaded programs a switch, set password, groups, remove; your own holds facts alone and, for an
    # administrator, the switch after account type (the helper refuses your own role, and you
    # cannot disable or remove yourself)
    accounts_people | awk -F '\t' -v n="$1" '$1 == n' > "$TMP/accounts.one"
    [ -s "$TMP/accounts.one" ] || return 1
    _aask='[]'; ! accounts_sudo_asks || _aask='["password"]'
    _aok=''; ! accounts_ready || _aok=1
    _adl=off; ! downloads_on "$1" || _adl=on
    jq -Rn --slurpfile T "$(lang_json)" --arg me "$(id -un)" --argjson auth "$_aask" --arg ready "$_aok" --arg dl "$_adl" '
        def tr: ($T[0][.] // .);
        def row: {sign: "blank", tool: null, more: [], columns: [], children: null, group: null} + .;
        def call($n; $a; $ask): {name: $n, arguments: $a, ask: ($ask + $auth)};
        # run downloaded programs (the security reviewer terms A): a switch an administrator sets with the password,
        # as account type asks it; on the own page of a standard account a fact, its value muted
        def downloads($id; $a; $fact): if $fact then {id: ($id + "downloads"), text: ("run downloaded programs" | tr), columns: [$dl | tr], row_kind: "fact"} | row
            else {id: ($id + "downloads"), text: ("run downloaded programs" | tr), row_kind: "switch",
                  switch: {on: ($dl == "on"), turn_on: call("accounts_downloads"; {name: $a[0], to: "on"}; []), turn_off: call("accounts_downloads"; {name: $a[0], to: "off"}; [])}} | row end;
        [inputs | split("\t")][0] as $a | ($a[0] == $me or $ready == "") as $facts | ("accounts:user:" + $a[0] + ":") as $id
        | {title: $a[0], rows: ([{id: ($id + "name"), text: ("name" | tr), columns: [$a[0]], row_kind: "fact"} | row]
            + (if $a[1] != "" then [{id: ($id + "full-name"), text: ("full name" | tr), columns: [$a[1]], row_kind: "fact"} | row] else [] end)
            + [if $facts then {id: ($id + "type"), text: ("account type" | tr), columns: [if $a[2] == "admin" then "administrator" | tr else "standard" | tr end], row_kind: "fact"} | row
               else {id: ($id + "type"), text: ("account type" | tr), row_kind: "choice",
                     step: {values: [{shown: "administrator", sent: "admin"}, {shown: "standard", sent: "standard"}], at: (if $a[2] == "admin" then 0 else 1 end),
                            set: call("accounts_role"; {name: $a[0]}; []), key: "role", kind: "pick"}} | row end]
            + (if $facts then [downloads($id; $a; $ready == "" or $a[2] != "admin")] else
                [{id: ($id + "login"), text: ("log in" | tr), row_kind: "switch",
                  switch: {on: ($a[3] != "disabled"), turn_on: call("accounts_enable"; {name: $a[0]}; []), turn_off: call("accounts_disable"; {name: $a[0]}; [])}} | row,
                 downloads($id; $a; false),
                 {id: ($id + "password"), text: ("set password" | tr), row_kind: "does", tool: call("accounts_password"; {name: $a[0]}; ["new_password"])} | row] end)
            + [{id: ($id + "groups"), text: ("groups" | tr), columns: [($a[5] // "") | gsub(","; ", ")], row_kind: "fact"} | row]
            + (if $facts then [] else
                [{id: ($id + "remove"), text: ("remove" | tr), group: "", row_kind: "does", tool: call("accounts_remove"; {name: $a[0], home: "keep"}; [])} | row] end)),   # one remove: its question asks keep or delete, kept first
           private: true}' < "$TMP/accounts.one"
}
accounts_own_password() {   # your own password, changed through the system's passwd in a terminal: it asks the one you have first
    term_here || { echo "$(tl 'no terminal to run passwd')"; return 1; }
    term_window_cmd spark-passwd "" "" "" "" "passwd" > "$TMP/passwd.cmd" 2>/dev/null || { echo "$(tl 'no terminal to run passwd')"; return 1; }
    wm_exec "$(cat "$TMP/passwd.cmd")" >/dev/null 2>&1 || { echo "$(tl 'could not open a terminal')"; return 1; }
    echo "$(tl 'passwd asks for your password, then the new one')"
}
provide_accounts_call() {   # provide_accounts_call ID TOOL ARGUMENTS -- one change through the helper, or your own setting; the answer carries the rows as they are now
    _acn=$(printf '%s' "$3" | jq -r '.name // ""'); _acr=$(printf '%s' "$3" | jq -r '.role // ""'); _ach=$(printf '%s' "$3" | jq -r '.home // ""')
    _acl=$(printf '%s' "$3" | jq -r '.level // ""'); _acg=$(printf '%s' "$3" | jq -r '.group // ""')
    _acp=$(printf '%s' "$3" | jq -r '.password // ""'); _acs=$(printf '%s' "$3" | jq -r '.new_password // ""')   # shell variables alone: never a file, an argument or a line out
    _acrc=0
    case $2 in
        accounts_ai) _aco=$(accounts_ai_set "$_acl" 2>&1) || _acrc=1 ;;
        accounts_own_password) _aco=$(accounts_own_password 2>&1) || _acrc=1 ;;
        accounts_add) _aco=$(printf '%s\n' "$_acs" | accounts_root "$_acp" add "$_acn" standard) || _acrc=1 ;;
        accounts_role) _aco=$(accounts_root "$_acp" role "$_acn" "$_acr" </dev/null) || _acrc=1 ;;
        accounts_disable) _aco=$(accounts_root "$_acp" disable "$_acn" </dev/null) || _acrc=1 ;;
        accounts_enable) _aco=$(accounts_root "$_acp" enable "$_acn" </dev/null) || _acrc=1 ;;
        accounts_remove) _aco=$(accounts_root "$_acp" remove "$_acn" "$_ach" </dev/null) || _acrc=1 ;;
        accounts_password) _aco=$(printf '%s\n' "$_acs" | accounts_root "$_acp" password "$_acn") || _acrc=1 ;;
        accounts_group_add) _aco=$(accounts_root "$_acp" group-add "$_acn" </dev/null) || _acrc=1 ;;
        accounts_group_remove) _aco=$(accounts_root "$_acp" group-remove "$_acn" </dev/null) || _acrc=1 ;;
        accounts_member_add) _aco=$(accounts_root "$_acp" member-add "$_acg" "$_acn" </dev/null) || _acrc=1 ;;
        accounts_member_remove) _aco=$(accounts_root "$_acp" member-remove "$_acg" "$_acn" </dev/null) || _acrc=1 ;;
        accounts_downloads) _acd=$(printf '%s' "$3" | jq -r '.to // ""')
            case $_acd in on|off) _aco=$(accounts_root "$_acp" downloads "$_acn" "$_acd" </dev/null) || _acrc=1 ;; *) _aco='downloads is on or off'; _acrc=1 ;; esac ;;
        *) _aco="no step $2 here"; _acrc=1 ;;
    esac
    _acp=''; _acs=''
    _aco=$(printf '%s' "$_aco" | tail -1 | scrub_text)
    if [ "$_acrc" -ne 0 ]; then provide_refuse "$1" "accounts: ${_aco:-nothing changed}"; return 0; fi
    provide_accounts_rows > "$TMP/accounts.rows" || echo '{}' > "$TMP/accounts.rows"
    rpc_result "$1" "$(jq -cn --arg r "$_aco" --slurpfile rows "$TMP/accounts.rows" '{receipt: $r, status: "succeeded", rows: $rows[0]} | {content: [{type: "text", text: .receipt}], structuredContent: ., isError: false}')"
}
accounts_rule() {   # accounts_rule TEMPLATE -> rendered for this family and this install, a new account's start
    _arw=$(id -un); _arr=$REPO; _ard=${DIALOG_BIN%/*}
    # the install's owner and paths go into root's script: never root, and plain path characters alone, else no start
    if [ "$(id -u)" = 0 ] || ! accounts_plain "$_arw" "$_arr" "$_ard"; then _arw=''; _arr=''; _ard=''; fi
    render_sed "s|@ADMIN_GROUP@|$(accounts_admin_group)|g; s|@SPARK_SHELL_OWNER@|$_arw|g; s|@SPARK_SHELL_REPO@|$_arr|g; s|@SPARK_SHELL_DATA@|$_ard|g" "$REPO/template/$1"
}
accounts_plain() { for _apw in "$@"; do case $_apw in ''|*[!A-Za-z0-9/._-]*) return 1 ;; esac; done; }   # accounts_plain WORD... -- letters, digits and / . _ - alone
accounts_apply() {   # on desktop's accounts row: the helper and the sudo rule that lets administrators run it
    [ "$OS" != Darwin ] && [ -d "$ROOT/etc/sudoers.d" ] && command -v sudo >/dev/null 2>&1 || return 0
    accounts_rule "$ACCOUNTS_HELPER" > "$TMP/accounts.helper"; accounts_rule "$ACCOUNTS_SUDOERS" > "$TMP/accounts.sudoers"
    _aac=$(cat "$TMP/accounts.helper" "$TMP/accounts.sudoers" | cksum)
    if [ "$(cat "$STATE_DIR/accounts.root" 2>/dev/null)" = "$_aac" ] && accounts_ready; then ok accounts "administrators change accounts from the dialog (/$ACCOUNTS_HELPER)"; return 0; fi
    need accounts "let administrators ($(accounts_admin_group)) change accounts from the dialog: /$ACCOUNTS_HELPER and /$ACCOUNTS_SUDOERS (sudo)" && seat_root on "the accounts" || return 0
    root_do visudo -cf "$TMP/accounts.sudoers" >/dev/null 2>&1 || { row todo accounts "visudo refused the sudoers file -- nothing written"; acting=0; return 0; }
    if root_try "$TMP/accounts.helper" "$ROOT/$ACCOUNTS_HELPER" 0755 && root_do chmod 0755 "$ROOT/$ACCOUNTS_HELPER" && root_sudoers "$TMP/accounts.sudoers" "$ROOT/$ACCOUNTS_SUDOERS"; then
        mkdir_private "$STATE_DIR"; printf '%s\n' "$_aac" > "$STATE_DIR/accounts.root"
        ok accounts "administrators change accounts from the dialog (/$ACCOUNTS_HELPER)"
    else row todo accounts "the accounts helper could not be written${root_why:+: $root_why} -- spark-shell on desktop again"; acting=0; fi
}
accounts_off() {   # by the record only
    [ -e "$STATE_DIR/accounts.root" ] || return 0
    need accounts "the accounts helper and its sudo rule removed, as spark-shell wrote them (sudo)" || return 0
    seat_root off "the accounts" || return 0
    if root_do rm -f "$ROOT/$ACCOUNTS_SUDOERS" "$ROOT/$ACCOUNTS_HELPER"; then rm -f "$STATE_DIR/accounts.root"; row ok accounts "the accounts helper and its sudo rule are gone"
    else row todo accounts "/$ACCOUNTS_HELPER stays -- spark-shell off desktop again"; fi
}

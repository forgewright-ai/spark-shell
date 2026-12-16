# shellcheck extended-analysis=false
# --- the layouts
# sets: KEPT LAYOUTS_DIR LAYOUT_LAST LAYOUT_NAMED LAYOUT_PENDING LAYOUT_SMALL_WORDS LAYOUT_VERBS LAYOUT_WAIT REFUSE_AS
# reads: APPS CONFIG_DIR DIALOG_BIN KEPT_LAYOUTS LAYOUT_NOT_APPS LAYOUT_ON LAYOUT_SHELLS OS PANEL_APP REPO SCRUB_JQ STATE_DIR TAB TERM_NAME TERM_OWN TMP US VERBOSE WM_NAME WM_OWN
# every rendered line passes the gate before sway sees it
LAYOUTS_DIR=$CONFIG_DIR/layouts
LAYOUT_LAST=$STATE_DIR/layout.last
LAYOUT_PENDING=$STATE_DIR/layout.pending
layout_state_names() {   # the state files were desk.last and desk.pending through v0.137: each moved to its name, once
    for _f in last pending; do
        [ ! -e "$STATE_DIR/desk.$_f" ] || [ -e "$STATE_DIR/layout.$_f" ] || mv "$STATE_DIR/desk.$_f" "$STATE_DIR/layout.$_f" 2>/dev/null || :
    done
}
layout_state_names
LAYOUT_VERBS="workspace rename splith splitv layout resize focus move floating fullscreen exec session window window-rule"   # session and window: the tmux lines
LAYOUT_NAMED='named in the need, terminal'                        # the words of a program the list lacks and the need names
KEPT=''                                                           # 1 while a layout of yours opens, never from the environment
LAYOUT_WAIT=30                                                    # seconds for a window to map


apps_marked() { [ -f "$APPS" ] && grep -q '^[A-Za-z0-9]' "$APPS"; }
layout_need_words() { printf '%s\n' "$1" | tr 'A-Z\t' 'a-z ' | tr -cd 'a-z0-9_. \n-'; }   # layout_need_words WORDS -> them lowercase, in the characters of a program name: no glob is left to expand
layout_not_app() {   # layout_not_app NAME -> 0 for a name of LAYOUT_NOT_APPS, with its version or without (python3.12)
    case " $LAYOUT_NOT_APPS " in *" $1 "*|*" ${1%"${1##*[!0-9.-]}"} "*) return 0 ;; *) return 1 ;; esac
}
layout_apps() {   # layout_apps NEED -> the lines
    sbom_entries
    awk -F'\t' '{print $1 "\t" $6}' "$TMP/entries" > "$TMP/exec"
    {
        if apps_marked; then
            [ -s "$TMP/sbom" ] || sbom_collect
            grep '^[A-Za-z0-9]' "$APPS" | while IFS= read -r m; do
                n=${m%%:*}; n=$(printf '%s' "$n" | tr -d ' '); note=''; case $m in *:*) note=$(printf '%s' "${m#*:}" | sed 's/^ *//') ;; esac
                e=$(awk -F'\t' -v n="$n" '$1 == n {print $3 "\t" $4}' "$TMP/entries" | head -1)
                if [ -n "$e" ]; then what=${e%	*}; term=${e#*	}
                else
                    what=$(awk -F'\t' -v n="$n" '$2 == n || (" " $7 " ") ~ (" " n " ") {print $6; exit}' "$TMP/sbom"); term=yes
                    if ! layout_on_path "$n"; then   # a package name: its first command here
                        for cmd in $(awk -F'\t' -v n="$n" '$2 == n {print $7; exit}' "$TMP/sbom"); do
                            layout_on_path "$cmd" && { n=$cmd; break; }
                        done
                    fi
                fi
                [ -n "$e" ] || { layout_on_path "$n" && ! layout_not_app "$n"; } || continue
                [ -z "$note" ] || what=$note
                [ "$term" = yes ] && printf '%s: %s, terminal\n' "$n" "${what:-$n}" || printf '%s: %s\n' "$n" "${what:-$n}"
            done
        else
            awk -F'\t' '{printf "%s: %s%s\n", $1, $3, ($4 == "yes" ? ", terminal" : "")}' "$TMP/entries"
        fi
        [ -z "$1" ] || for w in $(layout_need_words "$1"); do   # no need, as the list of apps asks: no process for it
            ! layout_on_path "$w" || layout_not_app "$w" || printf '%s: %s\n' "$w" "$LAYOUT_NAMED"
        done
        echo "$(tl 'shell: a terminal with a prompt, terminal')"   # a layout word, not an app
    } | grep -v "^\\($(printf '%s' "$WM_OWN $TERM_OWN xdg-open $LAYOUT_SHELLS" | sed 's/ /\\|/g')\\):" \
      | sort -t: -s -u -k1,1   # the desktop itself: not apps
}
REFUSE_AS=desktop   # the verb a refusal names
refuse() { echo "spark-shell $REFUSE_AS: $1"; exit 1; }
cmd_apps() {   # the picker: fzf over the apps and tools
    command -v fzf >/dev/null 2>&1 || refuse "$(tl 'fzf is not installed (spark-shell on)')"
    [ -t 0 ] || refuse "the picker needs a terminal -- the file is $APPS (name[: your words], one per line)"
    sbom_collect
    # apps, chosen tools, dependency tools; an allowed row wears a *
    marks=$(apps_marked && grep '^[A-Za-z0-9]' "$APPS" | sed 's/[: ].*//' | paste -sd' ' - || true)
    picked=$(awk -F'\t' -v marks=" $marks " '
        FILENAME == ARGV[1] { ent[$1] = $3; next }
        function star(n) { return (index(marks, " " n " ") > 0) ? "* " : "  " }
        $1 == "app" {   # its entries are the apps; its other commands are part of them
            m = split($8, es, " ")
            for (j = 1; j <= m; j++) { split(es[j], kv, "="); if (kv[1] != "") printf "0\t%s\t%s%s: %s  [app]\n", kv[1], star(kv[1]), kv[1], ent[kv[1]] } }
        $1 == "tool" {
            n = split($7, c, " "); first = ""
            for (i = 1; i <= n; i++) if (c[i] ~ /^[A-Za-z]/) { first = c[i]; break }
            if (first == "") next
            name = ($2 ~ /^[A-Za-z]/) ? $2 : first
            shown = (index(" " $7 " ", " " name " ") > 0) ? name : name " (" first ")"
            printf "%d\t%s\t%s%s: %s  [tool]\n", ($5 == "chosen" ? 1 : 2), name, star(name), shown, $6 }' "$TMP/entries" "$TMP/sbom" \
             | sort -t'	' -k1,1n -k2,2f -u | cut -f3 \
             | grep -v "^..\\($(printf '%s' "$WM_OWN $TERM_OWN xdg-open $LAYOUT_NOT_APPS" | sed 's/ /\\|/g')\\)[ :(]" \
             | fzf --multi --prompt "apps> " --layout=reverse --no-info --color=16 --no-unicode \
                   --header "The allowed apps: what a layout may open. A tool opens in a terminal window.
Tab flips a row, Enter saves, Esc leaves the list as it was. A * row is allowed.
Allowed now: ${marks:-no list, so every app with a desktop entry}") || { echo "$(tl 'nothing changed')"; return 0; }
    [ -n "$picked" ] || { echo "$(tl 'nothing changed')"; return 0; }
    flipped=$(printf '%s\n' "$picked" | sed 's/^..//; s/[:(].*//; s/ *$//')
    mkdir -p "$CONFIG_DIR"
    {
        printf '# the allowed apps, what a layout may open, one per line: name[: your words] -- yours to edit\n'
        for n in $marks; do   # the allowed minus the flipped
            printf '%s\n' "$flipped" | grep -qx "$n" && continue
            grep "^$n *\(:.*\)\{0,1\}$" "$APPS" 2>/dev/null | head -1 || printf '%s\n' "$n"
        done
        printf '%s\n' "$flipped" | while IFS= read -r n; do
            if [ -n "$n" ] && ! printf ' %s ' "$marks" | grep -q " $n "; then printf '%s\n' "$n"; fi
        done
        :
    } > "$TMP/apps.new"
    cp "$TMP/apps.new" "$APPS"
    if apps_marked; then echo "$(tl 'allowed apps: %s (%s)' "$(grep '^[A-Za-z0-9]' "$APPS" | sed 's/[: ].*//' | paste -sd' ' -)" "$APPS")"
    else echo "$(tl 'allowed apps: no list, so every app with a desktop entry (%s)' "$APPS")"; fi
}
cmd_notes() {   # spark-shell notes [new | NAME | open NAME | add WORDS | find WORDS]
    config_load
    case ${1:-} in
        '') _nlf=$(notes_floor) && notes_newest > "$TMP/notes.l" && [ -s "$TMP/notes.l" ] || { echo "no notes yet in ~/notes (spark-shell notes new writes one)"; return 0; }
            awk -F "$US" -v OFS="$TAB" '{ print $3, substr($0, length($1 $2 $3 $4 $5) + 6) }' "$TMP/notes.l" \
                | while IFS="$TAB" read -r _e _f; do printf '  %-14s %s\n' "$(files_when "$_e")" "${_f#"$_nlf"/}"; done ;;   # by path under the notes folder, the newest first
        new) [ $# -eq 1 ] || refuse_in notes "new takes no words (spark-shell notes add WORDS writes them)"
            if [ -t 0 ] && [ -t 1 ]; then editor_pick >/dev/null || refuse_in notes "$(editor_none_said)"; fi   # no editor: no empty file
            _f=$(notes_new_file '' "$(date '+%Y-%m-%d %H%M').md") || refuse_in notes "$_f"
            note_here "$_f" "a new note" ;;
        add|find) _a=$1; shift; [ $# -gt 0 ] || refuse_in notes "$_a takes the words"
            _l=$(notes_act "$_a" "$*") || refuse_in notes "$_l"; echo "$_l" ;;
        -*) refuse_in notes "$1 is not an option here: new, a note's name, add WORDS or find WORDS" ;;
        *) [ "$1" != open ] || shift; [ $# -gt 0 ] || refuse_in notes "open takes a note's name"
            _f=$(notes_note "$*") || _f=$(notes_note "$*.md") || refuse_in notes "no note is called $* in ~/notes (spark-shell notes lists them)"
            note_here "$_f" "${_f##*/}" ;;
    esac
}
note_here() {   # note_here FILE NAME
    if [ -t 0 ] && [ -t 1 ]; then
        _ed=$(editor_pick) || refuse_in notes "$(editor_none_said)"
        # shellcheck disable=SC2086   # EDITOR may carry its flags
        $_ed "$1"
        [ "$2" != "a new note" ] || [ -s "$1" ] || { rm -f "$1"; echo "$(tl 'nothing written, so no new note')"; }
    else _l=$(note_open_file "$1" "$2") || refuse_in notes "$_l"; echo "$_l"; fi
}
cmd_reminders() {   # spark-shell reminders [add DAY TIME WORDS | done NAME | snooze NAME | delete NAME|UID | restore NAME]
    config_load
    case ${1:-} in
        '') _now=$(date +%Y%m%d%H%M); rem_list > "$TMP/rem.l"
            [ -s "$TMP/rem.l" ] || { echo "$(tl 'no reminders ahead (spark-shell reminders add tomorrow 9:00 call the dentist sets one)')"; return 0; }
            _gp=''
            while IFS="$TAB" read -r _s _u _t _f; do   # a shared name carries its UID
                _g=$(rem_group "$_s" "$_now")
                [ "$_g" = "$_gp" ] || { [ -z "$_gp" ] || echo; if [ "$_g" = due ]; then echo "$(tl 'due now')"; else echo "$_g"; fi; _gp=$_g; }
                _tw=''; [ "$(awk -F '\t' -v t="$(panel_lower "$_t")" 'tolower($3) == t' "$TMP/rem.l" | grep -c .)" -le 1 ] || _tw="  $_u"
                printf '  %-16s %s%s\n' "$(rem_column "$_s" "$_g")" "$_t" "$_tw"
            done < "$TMP/rem.l" ;;
        add|done|snooze|delete|restore) _a=$1; shift
            [ $# -gt 0 ] || [ "$_a" = add ] || refuse_in reminders "$_a takes the reminder's name (spark-shell reminders lists them)"
            _l=$(rem_act "$_a" "$*") || refuse_in reminders "$_l"; echo "$_l" ;;
        *) refuse_in reminders "$1 is not something reminders does: add, done, snooze, delete or restore" ;;
    esac
}
cmd_apps_verb() {   # spark-shell apps: the picker
    config_load
    [ "$OS" = Darwin ] || pm_detect
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which has its own desktop')"
    cmd_apps
}
layout_on_path() { case $(command -v "$1" 2>/dev/null) in /*) return 0 ;; *) return 1 ;; esac; }   # a program, not a keyword or builtin
layout_app_line() { N="$1: " awk 'index($0, ENVIRON["N"]) == 1 { print; exit }' "$TMP/apps"; }   # layout_app_line NAME -> its line, by the whole name
layout_app_known() { [ -n "$(layout_app_line "$1")" ]; }
layout_app_term() { case $(layout_app_line "$1") in *', terminal') return 0 ;; *) return 1 ;; esac; }
layout_app_exec() { [ ! -f "$TMP/exec" ] || N=$1 awk -F '\t' '$1 == ENVIRON["N"] { print substr($0, length($1) + 2); exit }' "$TMP/exec"; }   # layout_app_exec NAME -> its desktop entry's launch line
layout_launch() {   # layout_launch NAME ARGS -> the command line
    _l=$(layout_app_exec "$1")
    [ -n "$_l" ] || _l="$1 %U"
    case $_l in *%[fFuU]*) _l="${_l%%"%"[fFuU]*}$2${_l#*"%"[fFuU]}" ;; *) _l="$_l $2" ;; esac
    printf '%s' "$_l" | sed 's/  */ /g; s/ *$//'
}
# $TMP/screens: a line per active output, `NAME WxH left|middle|right`;
# never make, model or serial
layout_screens() {
    [ ! -f "$TMP/screens" ] || return 0
    wm_outputs | jq -r '[.[] | select(.active != false)] | sort_by(.rect.x) | length as $n | to_entries[]
        | "\(.value.name) \(.value.rect.width // .value.current_mode.width)x\(.value.rect.height // .value.current_mode.height) \(if .key == 0 then "left" elif .key == $n - 1 then "right" else "middle" end)"' > "$TMP/screens" 2>/dev/null || true
    [ -s "$TMP/screens" ] || echo "- 1920x1080 left" > "$TMP/screens"
}
layout_said() { paste -sd, - | sed "s/,\([^,]*\)\$/ $1 \1/; s/,/, /g"; }   # layout_said and|or, stdin lines -> "a, b and c"
layout_screens_say() {   # -> the brief's words
    if [ "$(wc -l < "$TMP/screens")" -le 1 ]; then echo "$(tl 'one screen, %s' "$(cut -d' ' -f2 "$TMP/screens")")"
    else echo "$(tl 'screens: %s' "$(awk '{print $3, $2}' "$TMP/screens" | paste -sd, - | sed 's/,/, /g')")"; fi
}
layout_ws_said() { sed -n 's/^workspace number //p' "$1" | layout_said and; }   # layout_ws_said FILE -> "3" or "3 and 4"
layout_next_ws() {   # layout_next_ws [SKIP...] -> the lowest free workspace not in SKIP
    used="$(wm_workspaces | jq -r '.[].num' 2>/dev/null) $*"
    n=1; while printf '%s\n' $used | grep -qx "$n"; do n=$((n + 1)); done
    echo "$n"
}
layout_windows() {   # layout_windows N -> its window count
    wm_tree | jq "[.. | objects | select(.type? == \"workspace\" and .num? == $1) | .. | objects | select(.pid? != null)] | length" 2>/dev/null || echo 0
}

layout_gate() {   # the gate: layout_gate LINE -> '' or why not
    verb=${1%% *}
    if [ "$verb" = window-rule ]; then
        case $1 in 'window-rule floating enable'|'window-rule floating disable'|'window-rule border normal'|'window-rule border none'|'window-rule border pixel') return ;; *) echo "$(tl 'invalid window rule')"; return ;; esac
    fi
    case " $LAYOUT_VERBS " in *" $verb "*) ;; *) echo "$(tl '%s is not a layout command' "$verb")"; return ;; esac
    bad=$(printf '%s' "$1" | LC_ALL=C tr -d 'A-Za-z0-9 _.:/=,%~@#+?[]"-' | head -c 1)   # what a sway line may hold; the rest is sh's
    [ -z "$bad" ] || { echo "$(tl 'shell syntax or a control character')"; return; }
    # sway splits at a comma too: the rest of an exec would go unchecked
    case $verb in exec|window) case $1 in *,*) echo "$(tl 'a comma starts a second sway command')"; return ;; esac ;; esac
    case $1 in 'focus output '*) grep -q "^${1#focus output } " "$TMP/screens" 2>/dev/null || echo "$(tl '%s is not a screen here' "${1#focus output }")"; return ;; esac
    [ "$verb" = exec ] || [ "$verb" = window ] || return 0
    set -f; set -- $1; set +f; shift   # its words, never the files of the folder
    if [ "$verb" = window ]; then   # window NAME [CMD ARGS]: bare is a shell
        [ $# -gt 0 ] || { echo "$(tl 'window with no name')"; return; }
        shift; [ $# -gt 0 ] || return 0
    elif [ "${1:-}" = "$TERM_NAME" ]; then   # foot -e CMD is judged as CMD
        [ $# -gt 1 ] || return 0
        [ "${2:-}" != -e ] || shift 2
    fi
    if [ "${1:-}" = python3 ] && [ "${2:-}" = "$REPO/lib/layout.py" ]; then
        [ "$#" -ge 6 ] || { echo "$(tl 'invalid terminal launch')"; return; }
        case $3 in "$TMP"/term.*) ;; *) echo "$(tl 'invalid terminal lease')"; return ;; esac
        case $4:$5 in *[!0-9:]*) echo "$(tl 'invalid terminal size')"; return ;; esac
        [ "$4" -ge 20 ] && [ "$4" -le 240 ] && [ "$5" -ge 5 ] && [ "$5" -le 100 ] || { echo "$(tl 'invalid terminal size')"; return; }
        shift 5
    fi
    # a = makes the word a variable, not the program
    case ${1:-} in *=*) echo "$(tl 'a variable before a program is shell syntax')"; return ;; esac
    [ -n "${KEPT:-}" ] || case ${1:-} in */*) echo "$(tl 'an app is named, not a path')"; return ;; esac
    app=${1:-}; app=${app##*/}
    [ -n "$app" ] || { echo "$(tl 'exec of nothing')"; return; }
    case " $LAYOUT_SHELLS " in *" $app "*) echo "$(tl '%s is not an app' "$app")"; return ;; esac
    if [ -z "${KEPT:-}" ]; then layout_gate_model "$@"
    else layout_on_path "$app" || layout_app_known "$app" || echo "$(tl '%s is not on this machine' "$app")"; fi
}
layout_gate_model() {   # layout_gate_model APP WORD... -> '' when a window of the model's may open so, else why not
    if ! layout_app_known "$1"; then
        if layout_not_app "$1"; then echo "$(tl '%s is not an app' "$1")"
        elif layout_on_path "$1"; then echo "$(tl '%s is not one of the allowed apps (spark-shell apps adds it)' "$1")"
        else echo "$(tl '%s is not on this machine' "$1")"; fi
        return
    fi
    [ "$*" != "$(layout_launch "$1" '')" ] || return 0
    _gmw=$(layout_bare_why "$1"); [ -z "$_gmw" ] || { echo "$_gmw"; return; }
    _gmo=" $(layout_app_exec "$1") ${ED:-} "; shift
    for _gm in "$@"; do   # a flag, a command of an editor's (+, :, term://) or of the app's own address, a word sh could make one of
        case $_gm in
            *\"*|[-+?:[]*|term:*|exec:*|javascript:*|data:*) ;;
            http://*|https://*|file://*|ftp://*|gemini://*|gopher://*) continue ;;
            *://*) ;;
            *) continue ;;
        esac
        case $_gmo in *" $_gm "*) ;; *) echo "$(tl 'a page or a file, not a flag')"; return ;; esac
    done
}
layout_bare_why() {   # layout_bare_why APP -> why a model's window of it takes nothing after its name; nothing when it takes a page or a file
    _lbx=$(layout_app_exec "$1"); _lbe=${ED:-}
    if layout_not_app "$1" || [ "$1" = tmux ]; then echo "$(tl '%s opens with nothing after its name' "$1")"   # tmux runs what follows its name
    elif [ "$1" = "${_lbe%% *}" ]; then :
    elif [ -n "$_lbx" ]; then case $_lbx in *%[fFuU]*) ;; *) echo "$(tl '%s opens with nothing after its name' "$1")" ;; esac
    elif [ "$(layout_app_line "$1")" = "$1: $LAYOUT_NAMED" ]; then echo "$(tl '%s is not one of the allowed apps, so it opens bare (spark-shell apps adds it)' "$1")"; fi
}

# `workspace number N`, never `workspace N output`, which would pin
layout_windows_of() {   # layout_windows_of JSONFILE -> $TMP/windows: SCREEN<tab>APP<tab>INDEX<tab>ARGS, the main first
    jq -r --rawfile s "$TMP/screens" '
        ($s | split("\n") | map(select(. != "") | split(" "))) as $scr
        | def out(w; dflt): (w.screen // "") as $n | ([$scr[] | select(.[0] == $n or .[2] == $n)] | first // [dflt]) | .[0];
        out(.main; $scr[0][0]) as $mo | ([.main] + (.side // [])) as $all
        | ([$all[] | (.screen // "") | select(. != "" and (. as $n | [$scr[] | .[0], .[2]] | index($n)) == null)] | first // "") as $miss
        | $mo, $miss, ($all | to_entries[] | "\(out(.value; $mo))\t\(.value.app)\t\(.key)\t\(.value.args // "")")' "$1" > "$TMP/windows.all"
    # a tab-split read would drop an empty field
    mo=$(sed -n 1p "$TMP/windows.all"); miss=$(sed -n 2p "$TMP/windows.all")
    sed 1,2d "$TMP/windows.all" > "$TMP/windows"
    [ -z "$miss" ] || echo "  the $miss screen is not here -- all on $mo"
}
layout_words_full() { case " $(panel_lower "$1") " in *' fullscreen '*|*' full screen '*|*' full-screen '*) echo true ;; *) echo false ;; esac; }   # layout_words_full WORDS
layout_words_ws() { printf '%s' "$1" | tr 'A-Z' 'a-z' | sed -n 's/.*workspace \([1-9][0-9]*\).*/\1/p' | sed -n 1p; }   # layout_words_ws WORDS -> the workspace named
layout_term_line() {   # layout_term_line JSON INDEX APP ARGS -> the exec foot line; its minimum size from JSON, none without it
    _min=''; [ -z "$1" ] || _min=$(jq -r --argjson n "$2" --arg app "$3" '[.main] + (.side // []) | .[$n] |
        [(.min_columns // (if $app == "btop" then 80 else 0 end)), (.min_rows // 24)] |
        if all(.[]; type == "number" and . == floor) and .[0] >= 20 and .[0] <= 240 and .[1] >= 5 and .[1] <= 100 then "\(.[0]) \(.[1])" else empty end' "$1")
    if [ -n "$_min" ]; then
        _lease=$(mktemp "$TMP/term.XXXXXX"); echo wait > "$_lease"
        printf 'exec %s\n' "$(term_run "python3 -I $REPO/lib/layout.py $_lease $_min $(layout_launch "$3" "$4")")"
    else printf 'exec %s\n' "$(term_run "$(layout_launch "$3" "$4")")"; fi
}
layout_terminal_ready() {   # false when a lease did not confirm
    _dtr_failed=0
    for _lease in "$TMP"/term.*; do
        [ -f "$_lease" ] || continue
        case $_lease in *.result) continue ;; esac
        echo ready > "$_lease"
    done
    for _lease in "$TMP"/term.*; do
        [ -f "$_lease" ] || continue
        case $_lease in *.result) continue ;; esac
        _wait=0
        while [ ! -s "$_lease.result" ] && [ "$_wait" -lt 100 ]; do sleep 0.05; _wait=$((_wait + 1)); done
        if [ ! -s "$_lease.result" ]; then echo "$(tl '  terminal app did not confirm its minimum size')"; _dtr_failed=1
        elif [ "$(cat "$_lease.result")" != ready ]; then printf '  %s\n' "$(cat "$_lease.result" | scrub_text)"; _dtr_failed=1; fi
    done
    [ "$_dtr_failed" = 0 ]
}
layout_window_line() {   # layout_window_line JSON INDEX APP ARGS -> the window's exec line; nothing for an editor this machine lacks
    case $3 in
        shell) echo "exec $TERM_NAME" ;;
        editor) [ -n "$ED" ] || return 0
            if editor_windowed; then printf 'exec %s\n' "$(layout_launch "$ED" "$4")"; else layout_term_line "$1" "$2" "$ED" "$4"; fi ;;
        *) if layout_app_term "$3" || { ! layout_app_known "$3" && layout_on_path "$3"; }; then layout_term_line "$@"; else printf 'exec %s\n' "$(layout_launch "$3" "$4")"; fi ;;
    esac
}
layout_lines() {   # layout_lines WS JSONFILE -> the sway lines
    w=$1; used=''; main=1; many=$(wc -l < "$TMP/screens" | tr -d ' ')
    for scr in $(cut -f1 "$TMP/windows" | awk '!seen[$0]++'); do
        [ "$many" -le 1 ] || printf 'focus output %s\n' "$scr"
        [ -z "$used" ] || w=$(layout_next_ws $used)
        used="$used $w"
        printf 'workspace number %s\n' "$w"
        [ -z "${LAYOUT_LABEL:-}" ] || printf 'rename workspace to "%s %s"\n' "$w" "$LAYOUT_LABEL"   # the bar reads "3 writing"
        grep "^$scr	" "$TMP/windows" | {
            i=0
            while IFS='	' read -r _ app index args; do
                [ "$app" != editor ] || [ -n "$ED" ] || continue
                case $i in 1) echo splith ;; 2) echo splitv ;; esac   # the next window's split
                layout_window_line "$2" "$index" "$app" "$args"
                jq -r --argjson n "$index" '[.main] + (.side // []) | .[$n] |
                    (if (.floating | type) == "boolean" then "window-rule floating " + (if .floating then "enable" else "disable" end) else empty end),
                    (if (.border as $b | ["normal", "none", "pixel"] | index($b)) != null then "window-rule border " + .border else empty end)' "$2"
                [ "$i" -ne 0 ] || [ -z "$main" ] || [ "$(jq -r '.main.fullscreen // false' "$2")" != true ] || echo 'fullscreen enable'
                i=$((i + 1))
            done
            if [ -n "$main" ] && [ "$i" -gt 1 ]; then
                echo 'focus left'
                printf 'resize set width %s ppt\n' "$(jq -r '.main.width // 70 | if . < 20 then 20 elif . > 90 then 90 else floor end' "$2")"
            fi
            [ -z "$main" ] || case $(jq -r '.arrange // ""' "$2") in tabs) echo 'layout tabbed' ;; stacked) echo 'layout stacking' ;; esac
        }
        main=''
    done
}
layout_room_line() {   # layout_room_line "APP ARGS" -> the tmux window's line; nothing for an editor this machine lacks
    _rla=${1%% *}; _rlw=''; case $1 in *' '*) _rlw=${1#* } ;; esac
    case $_rla in
        shell) echo 'window shell' ;;
        editor) [ -z "$ED" ] || printf 'window editor %s\n' "$(layout_launch "$ED" "$_rlw")" ;;
        *) printf 'window %s %s\n' "$_rla" "$(layout_launch "$_rla" "$_rlw")" ;;
    esac
}
layout_rooms() {   # layout_rooms NAME JSONFILE -> the lines
    printf 'session %s\n' "$1"
    jq -r '[.main] + (.side // []) | .[] | "\(.app) \(.args // "")"' "$2" | sed 's/ *$//' | while IFS= read -r line; do layout_room_line "$line"; done
}
layout_refuse_windows() {   # layout_refuse_windows JSONFILE -> JSONFILE without the windows the gate refuses, each said; false when none is left
    : > "$TMP/refused"; _rwi=0; _rwn=$(jq '[.main] + .side | length' "$1")
    while [ "$_rwi" -lt "$_rwn" ]; do
        _rwa=$(jq -r --argjson i "$_rwi" '[.main] + .side | .[$i].app' "$1"); _rwg=$(jq -r --argjson i "$_rwi" '[.main] + .side | .[$i].args // ""' "$1")
        if [ "$LAYOUT_ON" = terminal ]; then _rwl=$(layout_room_line "$(printf '%s %s' "$_rwa" "$_rwg" | sed 's/ *$//')"); else _rwl=$(layout_window_line '' 0 "$_rwa" "$_rwg"); fi
        why=''; [ -z "$_rwl" ] || why=$(layout_gate "$_rwl")
        [ -z "$why" ] || { printf '  refused  %s  (%s)\n' "$_rwl" "$why"; echo "$_rwi" >> "$TMP/refused"; }
        _rwi=$((_rwi + 1))
    done
    [ -s "$TMP/refused" ] || return 0
    jq --slurpfile no "$TMP/refused" '([.main] + .side) as $all | .main.width as $wd
        | [$all | to_entries[] | .key as $i | select(any($no[]; . == $i) | not) | .value] as $k
        | .side = $k[1:] | .main = ($k[0] | if . != null and .width == null and $wd != null then .width = $wd else . end)' "$1" > "$TMP/allowed.json" && mv "$TMP/allowed.json" "$1"
    jq -e .main "$1" >/dev/null
}
layout_play_rooms() {   # layout_play_rooms FILE -> true when a room ran
    name=$(sed -n 's/^session //p' "$1" | head -1)
    if tmux has-session -t "=$name" 2>/dev/null; then echo "$(tl '  the tmux session %s is open already' "$name")"; return 0; fi
    ran=0
    while IFS= read -r line || [ -n "$line" ]; do
        case $line in ''|'#'*) continue ;; esac
        why=$(layout_gate "$line")
        if [ -n "$why" ]; then printf '  refused  %s  (%s)\n' "$line" "$why"; continue; fi
        [ "$VERBOSE" != 1 ] || echo "  $line"
        case $line in 'session '*) continue ;; esac
        set -f; set -- $line; set +f   # its words, never the files of the folder: tmux hands them to sh -c
        shift; room=$1; shift; cmd=$*; prog=${1:-}; prog=${prog##*/}
        if [ "$prog" = "$room" ]; then shown=$cmd; else shown="$room $cmd"; fi; shown=${shown% }
        # the model's answer keeps to the terminal apps offered
        if [ -z "${KEPT:-}" ] && [ -n "$prog" ] && layout_app_known "$prog" && ! layout_app_term "$prog"; then echo "  $shown -- needs the desktop"; continue; fi
        if [ "$ran" -eq 0 ]; then set -- new-session -d -s "$name" -n "$room"; else set -- new-window -t "=$name" -n "$room"; fi
        [ -z "$cmd" ] || set -- "$@" "$cmd"   # one argument: tmux hands it to sh -c
        tmux "$@" || { echo "$(tl '  tmux refused: %s' "$line")"; continue; }
        ran=$((ran + 1)); echo "  $shown"
    done < "$1"
    [ "$ran" -gt 0 ]
}
layout_join() {   # layout_join NAME
    if [ -n "${TMUX:-}" ]; then tmux switch-client -t "=$1"
    elif [ -t 0 ] && [ -t 1 ]; then tmux attach-session -t "=$1"
    else echo "tmux session $1 -- tmux attach-session -t $1 joins it"; fi
}
layout_editor() {   # -> what the `editor` word opens
    if [ -n "${EDITOR:-}" ]; then printf '%s\n' "${EDITOR##*/}"
    elif _de=$(editor_entry); then printf '%s\n' "$_de" | cut -f1
    elif layout_on_path vi; then echo vi
    else return 1; fi
}
LAYOUT_SMALL_WORDS='["and","or","with","the","a","an","in","on","for","to","my","of","at","plus","also","then","now","please","open","window","windows","layout","desktop","terminal","workspace","fullscreen","full","screen","it","them","me","i","some"]'   # words that ground nothing
layout_named() {   # layout_named JSONFILE NEED -> JSONFILE narrowed to what the need names
    # a window stays when the need quotes or names it; the rest is suggested
    _w=" $(printf '%s' "$2" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9_.+-' ' ' | sed 's/[.-]*  */ /g; s/[.-]*$//; s/  */ /g') "
    _ed=$(printf '%s' "$ED" | tr 'A-Z' 'a-z'); _names=''
    for _x in $_w; do
        if [ "$_x" = editor ]; then [ -z "$ED" ] || _names="$_names$_x
"; continue; fi
        _n=$(awk -F': ' -v w="$_x" 'tolower($1) == w {print $1; exit}' "$TMP/apps")
        [ -z "$_n" ] || _names="$_names$_n
"
    done
    jq --arg w "$_w" --arg ed "$_ed" --arg names "$_names" --argjson small "$LAYOUT_SMALL_WORDS" '
        def key: ascii_downcase as $a | if $a == "editor" or ($ed != "" and $a == $ed) then "editor" else $a end;
        def named: (.app | ascii_downcase) as $a
            | ($w | contains(" " + $a + " "))
              or ($a == "editor" and $ed != "" and ($w | contains(" " + $ed + " ")))
              or ($ed != "" and $a == $ed and ($w | contains(" editor ")));
        def grounded: ((.app // "") | ascii_downcase) as $app
            | ((.quote // "") | ascii_downcase | gsub("[^a-z0-9_.+-]+"; " ") | split(" ")
               | map(select(. != "" and (. as $x | ($small | index($x) | not) or ($app == "shell" and (["terminal", "shell", "console"] | index($x)))))) ) as $fw
            | ($fw | length) > 0 and all($fw[]; . as $x | $w | contains(" " + $x + " "));   # a shell is grounded by the words that name a terminal, which ground no other window
        ([.main] + (.side // [])) as $all
        | (any($all[]; has("quote"))) as $tied
        | ([$all[] | select(named or ($tied and grounded))] | reduce .[] as $x ([]; if any(.[]; (.app | ascii_downcase) == ($x.app | ascii_downcase) and (.args // "") == ($x.args // "")) then . else . + [$x] end)) as $k
        | ($names | split("\n") | map(select(. != ""))
           | reduce .[] as $n ([]; if (map(key) | index([$n | key])) then . else . + [$n] end)) as $nm
        | ($k | map(.app | key)) as $have
        | [$nm[] | select((key) as $x | $have | index([$x]) | not) | {app: ., args: ""}] as $add
        | ($k + $add) as $open
        | if ($open | length) == 0 then .
          else .main.width as $wd
            | .main = ($open[0] + (if $open[0].width == null and $wd != null then {width: $wd} else {} end))
            | .side = $open[1:] | .suggested = ([$all[] | select((named or ($tied and grounded)) | not) | .app] | reduce .[] as $x ([]; if index([$x]) then . else . + [$x] end))
          end' "$1" > "$TMP/named.json" 2>/dev/null || return 0
    _s=''
    for a in $(jq -r '.suggested // [] | .[]' "$TMP/named.json"); do   # only an app on the list
        case $a in shell|editor) ;; *) layout_app_known "$a" || continue ;; esac
        _s="$_s$a
"
    done
    jq --arg s "$(printf '%s' "$_s" | paste -sd, -)" '.suggested = ($s | split(",") | map(select(. != "")))' "$TMP/named.json" > "$1"   # the panel's rows read it
    [ -n "$_s" ] || return 0
    if [ "$(printf '%s' "$_s" | wc -l)" -gt 1 ]; then _it=them; else _it=it; fi
    echo "  also suggested: $(printf '%s' "$_s" | layout_said and) -- add $_it to your words to open $_it"
}
layout_set() { jq -c '[.main] + (.side // []) | map([.app, (.args // "")])' "$1" 2>/dev/null; }   # layout_set JSONFILE -> its windows
layout_has() { jq -e --arg a "$2" '[.main] + (.side // []) | any(.app == $a)' "$1" >/dev/null 2>&1; }   # layout_has JSONFILE APP
layout_on() {   # -> desktop or terminal; LAYOUT_ON forces one
    if [ -n "${LAYOUT_ON:-}" ]; then echo "$LAYOUT_ON"; elif wm_up; then echo desktop; else echo terminal; fi
}
layout_render() {   # layout_render JSONFILE -> $TMP/layout.lines; ws the main's workspace
    ED=$(layout_editor) || ED=''
    : "${LAYOUT_LABEL:=$(layout_ws_label "$(layout_words "$1")")}"
    [ -n "$ED" ] || ! layout_has "$1" editor || echo "  editor -- no editor on this machine: set EDITOR in ~/.config/spark-shell/rc"
    if [ "$LAYOUT_ON" = terminal ]; then layout_rooms "$(layout_name_of "$(layout_words "$1")")" "$1" > "$TMP/layout.lines"; return; fi
    layout_screens
    layout_windows_of "$1"
    ws=$(layout_words_ws "$(layout_words "$1")"); [ -n "$ws" ] || ws=$(layout_next_ws)
    layout_lines "$ws" "$1" > "$TMP/layout.lines"
}
layout_show() {   # layout_show WHOSE -- KEPT=1 for a kept one
    if [ "$LAYOUT_ON" = terminal ]; then
        name=$(sed -n 's/^session //p' "$TMP/layout.lines" | head -1)
        layout_play_rooms "$TMP/layout.lines" || refuse "$(tl 'nothing ran')"
        echo "tmux session $name -- $1"
        if wm_up; then   # a foot window of its own
            _w=$(layout_next_ws); printf 'workspace number %s\nrename workspace to "%s %s"\nexec %s\n' "$_w" "$_w" "$(layout_ws_label "$name")" "$(term_run "tmux attach-session -t =$name")" > "$TMP/layout.win"
            KEPT=1 LAYOUT_REFUSED=0 layout_play "$TMP/layout.win" >/dev/null || refuse "$(tl 'the layout workspace could not be opened')"; : > "$TMP/opened"
        else layout_join "$name"; fi
        return
    fi
    # the panel's window goes with the layout
    [ -z "${ASKED:-}" ] || wm_on "app_id=$PANEL_APP" "move container to workspace number $ws" >/dev/null 2>&1 || true
    layout_play "$TMP/layout.lines" || refuse "$(tl 'the layout did not finish; some windows may already be open')"
    : > "$TMP/opened"   # the panel's window closes on it
    echo "$(tl 'on workspace %s%s' "$(layout_ws_said "$TMP/layout.lines")" "${1:+ -- $1}")"
    [ -z "${ASKED:-}" ] || wm_on "app_id=$PANEL_APP" "focus" >/dev/null 2>&1 || true   # the keys stay the panel's
}

layout_play() {   # layout_play FILE -> the lines sent to sway
    sent=0; nowin=0; _ws=''; _new_id=''; _dp_failed=${LAYOUT_REFUSED:-0}
    while IFS= read -r line || [ -n "$line" ]; do
        case $line in ''|'#'*) continue ;; exec*) _new_id='' ;; esac
        why=$(layout_gate "$line")
        if [ -n "$why" ]; then printf '  refused  %s  (%s)\n' "$line" "$why"; _dp_failed=1; case $line in exec*) nowin=1 ;; esac; continue; fi
        # a split with no window would cut the one before it
        case $line in split*) [ "$nowin" = 0 ] || { [ "$VERBOSE" != 1 ] || echo "$(tl '  skipped  %s  (no window to split)' "$line")"; nowin=0; continue; } ;; esac
        [ "$VERBOSE" != 1 ] || echo "  $line"
        case $line in 'workspace number '*) _ws=${line#workspace number } ;; esac
        case $line in 'window-rule '*)
            if [ -n "$_new_id" ]; then wm_on "con_id=$_new_id" "${line#window-rule }" >/dev/null || { echo "$(tl '  window rule refused')"; _dp_failed=1; }
            else echo "$(tl '  window rule skipped: no single new window')"; _dp_failed=1; fi
            continue ;;
        esac
        case $line in exec*) wm_tree | jq '[.. | objects | select(.pid? != null) | .id]' > "$TMP/old.windows" ;; esac
        before=$(layout_windows "$_ws")
        wm_send "$line" >/dev/null || { echo "  $WM_NAME refused: $line"; _dp_failed=1; continue; }
        sent=$((sent + 1))
        case $line in exec*)
            # until its window maps; 3 s grace for a program that ended
            set -f; set -- $line; set +f; shift; term_runs "${1:-}" "${2:-}" && shift 2
            if [ "${1:-}" = python3 ] && [ "${2:-}" = "$REPO/lib/layout.py" ]; then shift 5; fi
            prog=${1##*/}; shown=$*; t=0
            layout_pulse
            while [ "$(layout_windows "$_ws")" -le "$before" ] && [ "$t" -lt $((LAYOUT_WAIT * 4)) ]; do
                [ "$t" -lt 12 ] || pgrep -u "$(id -u)" -x "$prog" >/dev/null 2>&1 || break
                sleep 0.25; t=$((t + 1))
            done
            layout_pulse_stop
            _new_id=$(wm_tree | jq -r --slurpfile old "$TMP/old.windows" --argjson ws "$_ws" '
                [.. | objects | select(.type? == "workspace" and .num? == $ws) | .. | objects | select(.pid? != null) | .id | select(. as $id | $old[0] | index($id) | not)] |
                if length == 1 and (.[0] | type) == "number" then .[0] else empty end' 2>/dev/null)
            if [ "$(layout_windows "$_ws")" -gt "$before" ]; then nowin=0; echo "  $shown"; else nowin=1; _dp_failed=1; echo "  $shown -- no window"; fi ;;
        esac
    done < "$1"
    layout_terminal_ready || _dp_failed=1
    [ "$sent" -gt 0 ] && [ "$_dp_failed" = 0 ]
}

layout_make() {   # layout_make NEED -> the layout laid out
    command -v jq >/dev/null 2>&1 || refuse "$(tl 'jq is not installed (spark-shell on)')"
    spark=$(spark_bin)
    [ -n "$spark" ] || refuse "spark is not installed -- spark picks the apps for a layout (github.com/forgewright-ai/spark)"
    [ "$LAYOUT_ON" != terminal ] || command -v tmux >/dev/null 2>&1 || refuse "$(tl 'tmux is not installed (spark-shell on)')"
    layout_apps "$1" > "$TMP/apps"
    [ -s "$TMP/apps" ] || refuse "$(tl 'no apps found on this machine (no desktop entries, no chosen packages)')"
    [ "$LAYOUT_ON" = terminal ] || layout_screens
    about=$(layout_brief)
    [ -n "${ASKED:-}" ] || printf 'layout> %s\n' "$1"
    layout_pulse
    st=0; "$spark" edit --type json --name layout.json --about "$about" -- "write the layout for this need: $1" </dev/null > "$TMP/layout.json" 2>"$TMP/layout.err" || st=$?
    layout_pulse_stop
    [ "$st" -eq 0 ] || refuse "$(tl 'spark did not answer: %s' "$(head -1 "$TMP/layout.err")")"
    jq -e '.main.app | strings' "$TMP/layout.json" >/dev/null 2>&1 || refuse "$(tl 'the answer was not a layout (spark-shell layout -v shows it)')"
    # never the model's: the need's words, the mark, what was suggested, window rules and minimum sizes; each of its texts is one plain line
    jq 'def window: del(.floating, .border, .min_columns, .min_rows);
        (.. | strings) |= (gsub("[\t\n]"; " ") | '"$SCRUB_JQ"') | del(.words, .by, .suggested) | .main |= window | .side = [.side[]? | objects | window]' "$TMP/layout.json" > "$TMP/layout.clean"
    mv "$TMP/layout.clean" "$TMP/layout.json"
    ED=$(layout_editor) || ED=''
    answer=$(layout_set "$TMP/layout.json")
    layout_named "$TMP/layout.json" "$1" > "$TMP/named.say"
    changed=''; [ "$(layout_set "$TMP/layout.json")" = "$answer" ] || changed=1
    why=$(layout_why "$TMP/layout.json")
    [ -n "$changed" ] || [ -z "$why" ] || printf '  %s\n' "$why"
    for a in $(jq -r '[.main] + (.side // []) | .[].app' "$TMP/layout.json"); do
        [ "$a" != editor ] || continue   # a layout word, not an app
        layout_app_known "$a" && continue
        if layout_on_path "$a"; then printf '  %s is not one of the allowed apps -- laid out without it (spark-shell apps adds it)\n' "$a"
        else printf '  %s is not on this machine -- laid out without it\n' "$a"; fi
    done
    cat "$TMP/named.say"
    layout_refuse_windows "$TMP/layout.json" || refuse "$(tl 'no window of the answer may open')"   # before a file holds it
    LAYOUT_REFUSED=0; [ ! -s "$TMP/refused" ] || LAYOUT_REFUSED=1
    mkdir_private "$(dirname "$LAYOUT_LAST")"
    write_whole "$LAYOUT_LAST" jq --arg w "$1" --arg ch "$changed" --argjson full "$(layout_words_full "$1")" '{words: $w, by: "spark"} + . | if $ch == "" then . else del(.why) end | if $full then .main.fullscreen = true else . end' "$TMP/layout.json" \
        || refuse "$(tl 'could not save %s' "$LAYOUT_LAST")"   # never on with the layout before, shown as if new
    layout_render "$LAYOUT_LAST"
    layout_keep "$1"
    if [ -n "${ASKED:-}" ]; then layout_show ''; else layout_show "spark-shell layout save NAME saves it"; fi   # the panel has its save row
}
layout_keep() {   # layout_keep WORDS
    _kn=$(layout_name_of "$1"); [ -n "$_kn" ] || return 0
    mkdir_state "$KEPT_LAYOUTS"; layout_copy "$LAYOUT_LAST" "$KEPT_LAYOUTS/$_kn" || return 0
    kept_note layout "$_kn"
}
# by spark: a layout of the model's, held to the model's gate wherever it is copied; one you saved from your windows, or
# wrote, has no such mark and is yours
layout_copy() { write_whole "$2" jq 'del(.suggested) | .by = "spark"' "$1" 2>/dev/null; }   # layout_copy FILE TO -- the last layout or a kept one: what opened, not what was suggested
layout_yours() { case $1 in "$LAYOUTS_DIR"/*) jq -e '.by != "spark"' "$1" >/dev/null 2>&1 ;; *) return 1 ;; esac; }   # layout_yours FILE -> 0 for a saved one with no mark
layout_kept_file() {   # layout_kept_file NAME -> its saved or kept file
    case $1 in ''|.*|*/*) return 1 ;; esac
    if [ -f "$LAYOUTS_DIR/$1" ]; then printf '%s' "$LAYOUTS_DIR/$1"; elif [ -f "$KEPT_LAYOUTS/$1" ]; then printf '%s' "$KEPT_LAYOUTS/$1"; else return 1; fi
}
layout_replay() {   # layout_replay NAME -- no model call
    _rf=$(layout_kept_file "$1") || refuse "$(tl 'no saved layout named %s' "$1")"
    LAYOUT_LABEL=$(layout_ws_label "$1")
    why=$(layout_open "$_rf"); [ -z "$why" ] || refuse "$why"
    layout_apps "$(layout_words "$_rf")" > "$TMP/apps"   # its words, not its name
    [ -n "${ASKED:-}" ] || printf 'layout> %s\n' "$(layout_words "$_rf")"
    why=$(layout_why "$_rf"); [ -z "$why" ] || printf '  %s\n' "$why"
    layout_render "$_rf"
    if [ -f "$LAYOUTS_DIR/$1" ]; then _rs="the saved layout $1"; else _rs="the layout $1 again"; fi
    if layout_yours "$_rf"; then KEPT=1 layout_show "$_rs"; else layout_show "$_rs"; fi
    [ -n "${KEPT_BACK:-}" ] || kept_note layout "$1"
}
layout_back() {   # one step back each time
    while :; do
        _n=$(kept_back layout) || refuse "$(tl 'no layout before this one in the last ten')"
        ! layout_kept_file "$_n" >/dev/null || break
    done
    echo "$(tl 'back to %s' "$_n")"
    KEPT_BACK=1 KEPT_ALSO=1 layout_need "$_n"
}
# the brief for the model
layout_brief() {
    ex='{"why": "one sentence, from the need to the apps chosen", "main": {"app": "NAME", "quote": "the words of the need this window is for", "args": "", "width": 70, "fullscreen": false}, "side": [{"app": "NAME", "quote": "the words of the need this window is for", "args": ""}]}'
    rule=' The need is read part by part: each thing it names, split at and or a comma, is one window of its own, with quote: the words of that part as they are in the need (two things named, two windows, each with the words of its own part). A window the need has no words for is not in the layout, and one window never answers two parts. main fullscreen is true only when the need says fullscreen or full screen: that window alone fills the screen, and side is then empty.'
    if [ "$LAYOUT_ON" = terminal ]; then
        opening="A layout of tmux windows: the apps for one need, each in a terminal window, on a $(tput cols 2>/dev/null || echo 80)x$(tput lines 2>/dev/null || echo 24) terminal."
        apps=$(grep ', terminal$' "$TMP/apps")
    else
        opening="A layout: the windows for one need, on $(layout_screens_say)."
        apps=$(cat "$TMP/apps")
        if [ "$(wc -l < "$TMP/screens")" -gt 1 ]; then
            ex='{"why": "one sentence, from the need to the apps chosen", "main": {"app": "NAME", "quote": "the words of the need this window is for", "args": "", "width": 70, "fullscreen": false, "screen": "left"}, "side": [{"app": "NAME", "quote": "the words of the need this window is for", "args": "", "screen": "right"}]}'
            rule="$rule A window is on one screen; screen is $(cut -d' ' -f3 "$TMP/screens" | layout_said or); one screen unless the need names two or the work needs two."
        fi
    fi
    opening="$opening$(lang_ask)"   # in another language, one more line: answer the person in it
    echo "$opening Apps on this machine (name: what it does): $(printf '%s\n' "$apps" | sed 's/, terminal$//' | paste -sd ';' - | sed 's/;/; /g'). Rules: an app the need names by name is in the layout; otherwise only the apps the work itself needs, as few windows as that takes (one to four), never an app the need does not call for (no helper, no shell, no monitor the need did not ask for); an app may appear twice with different args (a browser on two pages: one window per page, args is that page's URL).$rule Answer with one JSON object and nothing else: $ex -- main is the big window at the left, width its percent of the screen; side is the windows stacked at the right, top to bottom."
}

layout_pulse() { [ ! -t 1 ] || { panel_colors; pulse_start think; }; }   # at a tty only
layout_pulse_stop() { pulse_stop; }
# the old shape (sway lines) is refused
layout_json_ok() { jq -e '(.words | strings) and (.main.app | strings)' "$1" >/dev/null 2>&1; }
layout_old_shape() { head -1 "$1" 2>/dev/null | grep -q '^# desk: '; }
layout_words() { jq -r '.words // ""' "$1" 2>/dev/null; }   # layout_words FILE
layout_why() { jq -r '.why // "" | gsub("[\\n\\r]"; " ")' "$1" 2>/dev/null; }
layout_open() {   # layout_open FILE -> '' or why not
    if layout_old_shape "$1"; then
        echo "$1 is a layout of the old shape (sway lines). spark-shell layout \"$(sed -n 's/^# desk: \(.*\) -- rendered by spark-shell.*/\1/p' "$1" | head -1)\" makes it again, then spark-shell layout save saves it."
    elif ! layout_json_ok "$1"; then echo "$1 is not a layout spark-shell made (one JSON object: words, why, main, side) -- left alone."; fi
}
layout_name_of() {   # layout_name_of WORDS... -> a file name, 40 at most
    printf '%s' "$*" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9' '-' | sed 's/--*/-/g; s/^-//; s/-$//' | cut -c1-40
}
layout_ws_label() {   # layout_ws_label WORDS... -> whole words up to 24
    printf '%s' "$*" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9\n' ' ' | awk '{ s = ""; for (i = 1; i <= NF; i++) { t = (s == "" ? $i : s " " $i); if (length(t) > 24 && s != "") break; s = t } print s }' | cut -c1-24
}
layout_list() {
    [ -d "$LAYOUTS_DIR" ] && [ -n "$(ls -A "$LAYOUTS_DIR" 2>/dev/null)" ] || { echo "no saved layouts yet -- try: spark-shell layout \"focused news reading and music\""; return 0; }
    for f in "$LAYOUTS_DIR"/*; do
        printf '  %-24s %s\n' "${f##*/}" "$(layout_words "$f")"
    done
    echo "spark-shell layout NAME opens one -- layout save [NAME] saves the last layout, layout delete NAME deletes one"
}
layout_save() {   # layout_save [NAME...] -- under its words by default
    [ -f "$LAYOUT_LAST" ] || refuse "no layout to save yet -- spark-shell layout \"WORDS\" makes one"
    why=$(layout_open "$LAYOUT_LAST"); [ -z "$why" ] || refuse "$why"
    name=$(layout_name_of "$*")
    [ -n "$name" ] || name=$(layout_name_of "$(layout_words "$LAYOUT_LAST")")
    [ -n "$name" ] || refuse "save NAME -- a name for it"
    mkdir -p "$LAYOUTS_DIR"; layout_copy "$LAYOUT_LAST" "$LAYOUTS_DIR/$name" || refuse "$(tl 'could not save %s' "$name")"
    kept_note layout "$name"
    echo "saved $name -- spark-shell layout $name opens it ($LAYOUTS_DIR/$name)"
}
layout_delete() {   # layout_delete NAME...
    name=$(layout_name_of "$*"); [ -n "$name" ] || refuse "delete NAME -- which layout?"
    if [ ! -f "$LAYOUTS_DIR/$name" ] && kept_names layout | grep -qxF -- "$name"; then   # a recent one forgotten
        if [ -n "${LAYOUT_DELETED:-}" ]; then   # the dialog's undo brings it back, at its time in the history
            mkdir -p "$LAYOUT_DELETED/recent" && kept_history layout | awk -F '\t' -v n="$name" '$2 == n { print $1 }' > "$LAYOUT_DELETED/recent/$name.at" \
                && mv "$KEPT_LAYOUTS/$name" "$LAYOUT_DELETED/recent/$name" || refuse "$(tl 'could not forget %s' "$name")"
        fi
        kept_drop layout "$name" && kept_gone layout "$name"
        echo "$(tl 'forgot %s' "$name")"; return 0
    fi
    [ -f "$LAYOUTS_DIR/$name" ] || refuse "$(tl 'no saved layout named %s' "$name")"
    why=$(layout_open "$LAYOUTS_DIR/$name"); [ -z "$why" ] || refuse "$why"
    kept_delete_ok layout "$name" || return 0
    if [ -n "${LAYOUT_DELETED:-}" ]; then mkdir -p "$LAYOUT_DELETED" && mv "$LAYOUTS_DIR/$name" "$LAYOUT_DELETED/$name" || refuse "$(tl 'could not delete %s' "$name")"   # the dialog's undo brings it back
    else rm -f "${LAYOUTS_DIR:?}/${name:?}"; fi
    kept_drop layout "$name" || :; kept_gone layout "$name"
    echo "$(tl 'removed %s' "$name")"
}
layout_restore() {   # layout_restore NAME -- a layout deleted from the dialog, back: its undo
    _lrn=$(layout_name_of "$1")
    if [ -n "$_lrn" ] && [ -f "${LAYOUT_DELETED:-}/recent/$_lrn" ]; then   # a recent one, among the recent again
        mkdir_state "$KEPT_LAYOUTS"; mv "$LAYOUT_DELETED/recent/$_lrn" "$KEPT_LAYOUTS/$_lrn" && kept_put layout "$_lrn" "$(cat "$LAYOUT_DELETED/recent/$_lrn.at")" \
            || { echo "$(tl 'could not bring %s back' "$_lrn")"; return 1; }
        echo "$(tl '%s is back' "$_lrn")"; return 0
    fi
    [ -n "$_lrn" ] && [ -n "${LAYOUT_DELETED:-}" ] && [ -f "$LAYOUT_DELETED/$_lrn" ] || { echo "$(tl '%s can no longer come back' "$1")"; return 1; }
    [ ! -e "$LAYOUTS_DIR/$_lrn" ] || { echo "$(tl '%s is a layout already: rename it, or delete it first' "$_lrn")"; return 1; }
    mkdir -p "$LAYOUTS_DIR" && mv "$LAYOUT_DELETED/$_lrn" "$LAYOUTS_DIR/$_lrn" || { echo "$(tl 'could not bring %s back' "$_lrn")"; return 1; }
    echo "$(tl '%s is back' "$_lrn")"
}
layout_rename() {   # layout_rename NAME NEW... -- its history lines follow
    _ro=$(layout_name_of "${1:-}"); [ $# -eq 0 ] || shift
    _rn=$(layout_name_of "$*")
    [ -n "$_ro" ] && [ -n "$_rn" ] || refuse "rename NAME NEW -- the layout and its new name"
    if [ ! -f "$LAYOUTS_DIR/$_ro" ] && [ -f "$KEPT_LAYOUTS/$_ro" ]; then   # a recent one saved under a name
        [ ! -e "$LAYOUTS_DIR/$_rn" ] || refuse "$(tl '%s is a layout already: pick another name' "$_rn")"
        mkdir -p "$LAYOUTS_DIR"; layout_copy "$KEPT_LAYOUTS/$_ro" "$LAYOUTS_DIR/$_rn" || refuse "$(tl 'could not save %s' "$_rn")"
        kept_note layout "$_rn"
        echo "$(tl 'saved as %s' "$_rn")"; return 0
    fi
    [ -f "$LAYOUTS_DIR/$_ro" ] || refuse "$(tl 'no saved layout named %s' "$_ro")"
    [ "$_rn" != "$_ro" ] || refuse "$(tl '%s is its name already' "$_ro")"
    [ ! -e "$LAYOUTS_DIR/$_rn" ] || refuse "$(tl '%s is a layout already: pick another name' "$_rn")"
    mv "$LAYOUTS_DIR/$_ro" "$LAYOUTS_DIR/$_rn"
    kept_rename layout "$_ro" "$_rn" || :
    echo "$(tl '%s renamed to %s' "$_ro" "$_rn")"
}
layout_label() {   # layout_label FILE -> its words when the name is only those
    _dw=$(layout_words "$1"); _dn=${1##*/}
    if [ -n "$_dw" ] && [ "$(layout_name_of "$_dw")" = "$_dn" ]; then printf '%s' "$_dw"; else printf '%s' "$_dn"; fi
}
layout_need() {   # layout_need WORDS... -- a saved layout first, else the model
    command -v jq >/dev/null 2>&1 || refuse "$(tl 'jq is not installed (spark-shell on)')"
    case " $* " in *" -"*|" layout "*|" help "|" save "*|" delete "*|" rename "*|" back "*) refuse "\"$*\" is a command, not what a layout is for (spark-shell layout save|delete|rename|back)" ;; esac
    LAYOUT_ON=$(layout_on)
    if [ "$LAYOUT_ON" = desktop ] && ! wm_up; then layout_start "$*"; return; fi
    [ "$LAYOUT_ON" = terminal ] || [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which has its own desktop')"
    [ "$LAYOUT_ON" = terminal ] || [ "$DESKTOP" = sway ] || refuse "DESKTOP=$DESKTOP -- spark-shell on desktop first"
    kept=$(layout_name_of "$*")
    if [ -n "$kept" ] && [ -f "$LAYOUTS_DIR/$kept" ]; then layout_replay "$kept"
    elif [ -n "$kept" ] && [ -f "$KEPT_LAYOUTS/$kept" ] && { [ -n "${KEPT_ALSO:-}" ] || [ "$kept" = "$*" ]; }; then layout_replay "$kept"   # by its name alone, or from back
    else layout_make "$*"; fi
}

cmd_layout() {   # cmd_layout [save [NAME] | delete NAME | rename NAME NEW | NAME | WORDS | --ask | --pending]
    config_load
    [ "$OS" = Darwin ] || pm_detect
    REFUSE_AS=layout
    case ${1:-} in
        '') layout_list ;;
        save) shift; layout_save "$@" ;;
        delete) shift; layout_delete "$@" ;;
        rename) shift; layout_rename "$@" ;;
        back) [ $# -le 1 ] || refuse "$(tl 'back takes no word')"; layout_back ;;
        --ask) cmd_panel layout ;;
        --pending) layout_pending ;;
        -*) refuse "$(tl '%s is not an option here (spark-shell -h)' "$1")" ;;
        *) layout_need "$@" ;;
    esac
}
layout_pending() {   # at the desktop's start
    # the dialog opens warm
    ( _dw=$(dialog_transitions); cat "$REPO/spark-shell" "$DIALOG_BIN" ${_dw:+"$_dw"/*.gif} ) </dev/null >/dev/null 2>&1 &
    # search ranks by meaning
    ( semantic_start ) </dev/null >/dev/null 2>&1 &
    # a command's words out of the history
    kept_names layout | grep -E '^(layout-(delete|rename|save|back|help)(-|$)|-|help$)' | while IFS= read -r _lpn; do kept_drop layout "$_lpn" && kept_gone layout "$_lpn"; done || :
    # for spark's prompt line and spark mcp
    if machine_live; then machine_start </dev/null >/dev/null 2>&1 & fi
    [ -f "$LAYOUT_PENDING" ] || return 0
    need=$(head -1 "$LAYOUT_PENDING"); rm -f "$LAYOUT_PENDING"
    [ -z "$need" ] || layout_need "$need"
}


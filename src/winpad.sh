# shellcheck extended-analysis=false
# --- winpad
# sets: WINPAD_BIN WINPAD_KEEP WINPAD_LOOK_KEYS WINPAD_PINS_MOST
# reads: BAR_PID CONFIG DIALOG_URL LANG_FN OS PANEL_SEP REPO STATE_DIR TERM_APP_PREFIX TERM_NAME TMP WM_CONFIG_REL WM_NAME WM_OVER
WINPAD_BIN=${XDG_DATA_HOME:-$HOME/.local/share}/spark-shell/spark-winpad
winpad_lock() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-winpad.pid"; }   # the pad's lock, its pid inside
winpad_state() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-winpad.state"; }   # what the pad says of itself: hidden 0|1, count N
winpad_release_tag() {   # -> clone_tag when it pins a pad and its sources, including the shared theme, match; false otherwise
    _pdr=$(clone_tag) || return 1
    git -C "$REPO" cat-file -e "$_pdr:component/winpad/winpad.env" 2>/dev/null || return 1
    git -C "$REPO" diff --quiet "$_pdr" -- component/winpad component/theme component/Cargo.toml component/Cargo.lock 2>/dev/null || return 1
    printf '%s\n' "$_pdr"
}
winpad_want_sha() {   # -> the sha256 the release tag's tree pins for this machine, or nothing
    _pdk=WINPAD_SHA256_$(wallpaper_target | tr 'a-z-' 'A-Z_'); _pdr=$(winpad_release_tag) || return 0
    git -C "$REPO" show "$_pdr:component/winpad/winpad.env" 2>/dev/null | sed -n "s/^$_pdk=\([0-9a-f]\{64\}\)$/\1/p"
}
winpad_ok() { [ -x "$WINPAD_BIN" ] && _pdw=$(winpad_want_sha) && [ -n "$_pdw" ] && [ "$(sha256_of "$WINPAD_BIN")" = "$_pdw" ]; }   # the binary in place is the one the tree pins
winpad_cmd() { if [ -n "${SPARK_SHELL_WINPAD:-}" ]; then [ -x "$SPARK_SHELL_WINPAD" ] && printf '%s' "$SPARK_SHELL_WINPAD"; elif winpad_ok; then printf '%s' "$WINPAD_BIN"; else return 1; fi; }   # -> SPARK_SHELL_WINPAD (another build, as it is), else the pinned pad; false when none
winpad_here() { winpad_cmd >/dev/null 2>&1; }   # a winpad can run on this machine
winpad_mic() { ! winpad_here || ! voice_here || printf '%s' ' &#x25CB; '; }   # -> the mic at rest on a band, in the title's color as the buttons are; the pad takes the title over from here, with the meter at its right end
winpad_buttons() { ! winpad_here || printf '%s' ' &#x2715;  &#x25B3;  &#x25A1; '; }   # -> close, minimize and fill, the start of every title, as pango character references so the render stays ASCII (the component's GLYPH_REFS); tile-or-float is the pad's, at the right end, so the title does not move when the pad starts (v0.176.3); nothing where no winpad can run: no button is drawn that does not click
winpad_install() {   # the pad's row of on desktop: in place as pinned, or fetched for the signed tag and checked
    _pdt=$(wallpaper_target) || { skip pad "no spark-winpad built for $(uname -m) yet: Super+minus brings back the window minimized last"; return 0; }
    _pdr=$(winpad_release_tag) || { row todo pad "this clone is past its release: spark-winpad comes with the next tag"; return 0; }
    _pdw=$(winpad_want_sha); [ -n "$_pdw" ] || { skip pad "$_pdr pins no spark-winpad: Super+minus brings back the window minimized last"; return 0; }
    if winpad_ok; then ok pad "$WINPAD_BIN, the sha256 $_pdr pins"; return 0; fi
    [ "$DIALOG_URL" != none ] || { skip pad "no release to fetch it from (SPARK_SHELL_DIALOG_URL=none)"; return 0; }
    tag_signed "$_pdr" || { row todo pad "$_pdr is not signed by a key in allowed-signers: spark-winpad not installed"; return 0; }
    command -v curl >/dev/null 2>&1 || { row todo pad "curl is not installed: spark-winpad cannot be fetched (spark-shell on installs it)"; return 0; }
    need pad "fetch spark-winpad for $_pdr and check its sha256" || return 0
    _pdf=$TMP/spark-winpad
    fetching pad "spark-winpad for $_pdr"
    curl -fsSL --proto '=https,file' --proto-redir '=https' -o "$_pdf" "$DIALOG_URL/$_pdr/spark-winpad-$_pdt" 2>/dev/null || { rm -f "$_pdf"; row todo pad "could not fetch spark-winpad for $_pdr -- spark-shell on desktop again"; return 0; }
    [ "$(sha256_of "$_pdf")" = "$_pdw" ] || { rm -f "$_pdf"; row todo pad "the spark-winpad fetched for $_pdr is not the one the tree pins: not installed"; return 0; }
    mkdir -p "$(dirname "$WINPAD_BIN")" && cp "$_pdf" "$WINPAD_BIN.new" && chmod 755 "$WINPAD_BIN.new" && mv "$WINPAD_BIN.new" "$WINPAD_BIN" \
        || { rm -f "$WINPAD_BIN.new"; row todo pad "could not write $WINPAD_BIN -- spark-shell on again"; acting=0; return 0; }
    rm -f "${WINPAD_BIN%/*}/spark-pad"   # the binary under its name through v0.141
    row ok pad "spark-winpad installed for $_pdr ($WINPAD_BIN), sha256 checked"
    _winpad_again=''; winpad_again   # a pad running the build before takes the new one
    for _pdx in pid state log; do rm -f "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-pad.$_pdx"; done   # spark-pad's, through v0.141
}
winpad_session() {   # on desktop's last pad row: the pad runs for the session (v0.140), and sway starts it at login alone, so a session that began before, as an update's, has none until this starts it, through sway, as login does
    wm_up && winpad_cmd >/dev/null || return 0
    if _wsp=$(winpad_pid); then
        winpad_blind "$_wsp" || return 0
        need pad "start the pad again: it was started before the bar, and knows nothing of it" || return 0
        _winpad_again=''; winpad_again
        row ok pad "the pad started again, after the bar: it stands on it and takes a drop there"; acting=0
        return 0
    fi
    [ -z "${_winpad_started:-}" ] || return 0   # this run started one already (winpad_again), its lock not taken yet
    need pad "start the pad for this session, through sway as at login" || return 0
    wm_exec "$REPO/spark-shell desktop pad start" >/dev/null 2>&1 || { row todo pad "sway did not start the pad -- it starts at the next login"; return 0; }
    ok pad "the pad runs for this session now"
}
# winpad_blind PID -> 0 for a pad that was started with no word of the bar while spark's bar draws now. winpad_again
# runs once a run, and an update that brings a new spark-bar ran it before that bar was installed, when the one in
# place was no longer the pinned one: the pad stood off the bar, and took no drop on it, until the next login (v0.170.2)
winpad_blind() {
    sparkbar_draws && [ -r "/proc/$1/environ" ] || return 1
    ! tr '\0' '\n' 2>/dev/null < "/proc/$1/environ" | grep -qxF "WINPAD_BAR_STATE=$(sparkbar_file state)"
}
winpad_pid_in() {   # winpad_pid_in LOCK -> the pid in LOCK when it runs; false otherwise
    _pdl=$1; [ -s "$_pdl" ] || return 1
    _pdp=''; read -r _pdp 2>/dev/null < "$_pdl" || [ -n "$_pdp" ] || return 1   # a pid with no new line after it is read too
    case $_pdp in ''|*[!0-9]*) return 1 ;; esac
    kill -0 "$_pdp" 2>/dev/null || return 1
    _pdcm=''; { read -r _pdcm < "/proc/$_pdp/comm"; } 2>/dev/null || :
    case $_pdcm in spark-winpad|spark-pad) ;; *)   # the name the kernel keeps, read with no program run; else its command line, a build under another name
        [ ! -r "/proc/$_pdp/cmdline" ] || tr '\0' ' ' < "/proc/$_pdp/cmdline" | grep -q 'spark-\(win\)\{0,1\}pad' || return 1 ;;
    esac
    printf '%s\n' "$_pdp"
}
winpad_pid() { winpad_pid_in "$(winpad_lock)" || winpad_pid_in "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-pad.pid"; }   # -> the running winpad's pid; the second lock is spark-pad's, its name through v0.141
winpad_between_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-winpad.again"; }   # written while a pad is started again: the second it began
winpad_between() {   # 0 while a pad is being started again, five seconds at most: none runs for that moment, and the bar's line does not say so
    _pdb=$(cat "$(winpad_between_file)" 2>/dev/null) || return 1
    case $_pdb in ''|*[!0-9]*) return 1 ;; esac
    [ $(( $(date +%s) - _pdb )) -lt 5 ]
}
winpad_hidden() { winpad_pid >/dev/null || { ! winpad_between; return; }; grep -qx 'hidden 1' "$(winpad_state)" 2>/dev/null; }   # 0 when the pad is hidden, or none runs and none is on its way
winpad_list() {   # winpad_list TREEFILE -> the windows on the pad, oldest first: ID<tab>APP<tab>TITLE
    jq -r '.. | objects | select(.type == "workspace" and .name == "__i3_scratch") | .floating_nodes[]? | .. | objects
        | select((.marks? | type) == "array" and any(.marks[]; startswith("_spark-shell.min.")))
        | "\(.id)\t\(.app_id // .window_properties.class // "a window")\t\(.name // "")"' "$1" 2>/dev/null || :
}
# a minimized window is marked wherever it stands in the scratchpad: by itself, or inside the floating container that went with it
winpad_count() { wm_session || { echo 0; return; }; wm_tree | jq '[.. | objects | select(.type == "workspace" and .name == "__i3_scratch") | .floating_nodes[]? | .. | objects | select((.marks? | type) == "array" and any(.marks[]; startswith("_spark-shell.min.")))] | length' 2>/dev/null || echo 0; }   # -> how many windows wait on the pad
# the keeper: winpad again when it ends by itself, a crash; a stop on purpose (0) stays a stop, and so does a session
# that is gone or a winpad that ends five times within a minute of its start
WINPAD_KEEP='n=0; while :; do t=$(date +%s); "$0" "$@"; rc=$?; case $rc in 0|2) break ;; esac; if { '"$WM_OVER"'; }; then break; fi; [ $(( $(date +%s) - t )) -lt 60 ] || n=0; n=$((n + 1)); [ "$n" -le 5 ] || break; echo "spark-winpad ended ($rc): started again" >&2; sleep 1; done'
winpad_run() {   # winpad_run [--keys] -- spark-winpad started in its own session, under its keeper; false when none can run here
    window_keys_rest   # a window key that starts the pad has the whole program first
    _pdc=$(winpad_cmd) || return 1
    theme_load 2>/dev/null || :
    _pdlog=${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-winpad.log
    mkdir_private "$STATE_DIR"
    (
        # WINPAD_BAND on|off, WINPAD_BAND_HEX its color; WINPAD_GAP the outer gap; PAD_SHOW icons|names (WINPAD_VIEW before #a5-cascade part b); WINPAD_HEIGHT 0 as many as needed
        SPARK_SHELL=$REPO/spark-shell; winpad_look_vars
        WINPAD_LOOK_FILE=$(winpad_look_file); write_whole "$WINPAD_LOOK_FILE" winpad_look_lines 2>/dev/null || :   # the look of now, for a pad its keeper starts again
        WINPAD_REST=idle   # the idle screen's workspaces (layout_idle): the pad is off a screen that shows one
        WINPAD_PLACE=$WINPAD_PLACE WINPAD_WIDTH=$WINPAD_WIDTH WINPAD_SIDE_WIDTH=$WINPAD_SIDE_WIDTH WINPAD_HEIGHT=${WINPAD_HEIGHT:-0} WINPAD_BAR=$(bar_place)
        WINPAD_BAR_STATE=''; ! sparkbar_draws || WINPAD_BAR_STATE=$(sparkbar_file state)   # where spark's bar draws, its state file says the room it keeps for a pad whose place is the bar; with no such bar that pad stands at the bottom's middle
        WINPAD_VOICE=$(voice_here && echo yes || echo no) WINPAD_VOICE_STATE=$(voice_state)
        WINPAD_TERM=$TERM_NAME WINPAD_TERM_ALSO=$TERM_APP_PREFIX WINPAD_TITLE=$BAND_TITLE WINPAD_TERM_TITLE=$BAND_TERM_TITLE WINPAD_BAND=${WINPAD_BAND:-off} PAD_SHOW=${PAD_SHOW:-icons} WINPAD_PINS=$(winpad_pins) WINPAD_GAP=${GAPS_OUTER:-} WINPAD_LOCK=$(winpad_lock) WINPAD_STATE=$(winpad_state) WINPAD_BAR_PID=$BAR_PID
        export WINPAD_PINS WINPAD_LOOK_FILE WINPAD_DIM WINPAD_BAR_STATE WINPAD_URGENT_LIT WINPAD_CLOSE_INK WINPAD_REST SPARK_SHELL WINPAD_VOICE WINPAD_VOICE_STATE WINPAD_TERM_ALSO WINPAD_FG WINPAD_ACCENT WINPAD_MUTED WINPAD_GROUND WINPAD_CLOSE WINPAD_MIN WINPAD_FILL WINPAD_TERM WINPAD_TITLE WINPAD_TERM_TITLE WINPAD_SURFACE WINPAD_LIT WINPAD_BAND_HEX WINPAD_ALPHA WINPAD_FONT WINPAD_PLACE WINPAD_WIDTH WINPAD_SIDE_WIDTH WINPAD_HEIGHT WINPAD_BAR WINPAD_BAND PAD_SHOW WINPAD_GAP WINPAD_LOCK WINPAD_STATE WINPAD_BAR_PID
        # the words the pad shows, in the person's language (the pad has no catalog: the bar's way, #240)
        WINPAD_WORD_PAD=$(tl pad) WINPAD_WORD_HOME=$(tl home); winpad_count_words
        export WINPAD_WORD_PAD WINPAD_WORD_WINDOW WINPAD_WORD_WINDOWS WINPAD_WORD_HOME
        apart sh -c "$WINPAD_KEEP" "$_pdc" "$@" </dev/null >/dev/null 2>"$_pdlog" &
    )
}
winpad_count_words() {   # -> WINPAD_WORD_WINDOW and _WINDOWS, the catalog's two forms of "%s window" as formats (the pad puts the
    # count in): the one for one and the one for more, as Spanish and Portuguese count; English where none
    WINPAD_WORD_WINDOW='%s window'; WINPAD_WORD_WINDOWS='%s windows'
    if [ -n "${LANG_FN:-}" ] && _trn '%s window'; then WINPAD_WORD_WINDOW=$_lgp0; WINPAD_WORD_WINDOWS=${_lgp1:-$_lgp0}; fi
}
winpad_look_vars() {   # the pad's look from the theme loaded: winpad_run's environment and the lines of its look file
    WINPAD_FG=$HEX_FG WINPAD_ACCENT=$HEX_ACCENT WINPAD_MUTED=$PANEL_MUTED WINPAD_GROUND=$HEX_BG WINPAD_CLOSE=$HEX_ANSI_1 WINPAD_MIN=$HEX_ANSI_3 WINPAD_FILL=$HEX_ANSI_2 WINPAD_SURFACE=$PANEL_BG WINPAD_LIT=$PANEL_HI WINPAD_BAND_HEX=$PANEL_BAND WINPAD_URGENT_LIT=$(hex_lit "$HEX_ANSI_1" "$PANEL_INK_URGENT") WINPAD_CLOSE_INK=$PANEL_INK_URGENT
    WINPAD_ALPHA=$ALPHA WINPAD_FONT=$(winpad_font)
    WINPAD_DIM=$HEX_MUTED   # the palette's own dim tone, the bar's: the grip's line is the bar's hairline's color
}
winpad_font() { if [ "${WINPAD_PLACE:-bar}" = bar ]; then bar_line_font; else text_line_font; fi; }   # on the bar the pad is a piece of it, at the bar's size; at an edge of its own or placed freely, at the windows' titles' size. A pad that moves itself keeps its size until it starts again
WINPAD_LOOK_KEYS='WINPAD_FG WINPAD_ACCENT WINPAD_MUTED WINPAD_GROUND WINPAD_CLOSE WINPAD_MIN WINPAD_FILL WINPAD_SURFACE WINPAD_LIT WINPAD_BAND_HEX WINPAD_URGENT_LIT WINPAD_CLOSE_INK WINPAD_ALPHA WINPAD_FONT WINPAD_DIM'
winpad_look_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-winpad.look"; }   # KEY=VALUE a line: the pad reads it at its start and on SIGHUP
winpad_look_lines() { for _wlk in $WINPAD_LOOK_KEYS; do eval "printf '%s=%s\n' \"\$_wlk\" \"\${$_wlk:-}\""; done; }
winpad_relook() {   # a new look worn by the running pad in place: its file written, then SIGHUP. A pad ended for the bar's move, or one that would die of SIGHUP or has no look file, starts again, as winpad_again has it
    [ -z "${_winpad_paused:-}" ] || { winpad_again; return 0; }
    _wrp=$(winpad_pid) || return 0
    if tr '\0' '\n' 2>/dev/null < "/proc/$_wrp/environ" | grep -qx "WINPAD_LOOK_FILE=$(winpad_look_file)" && winpad_hears_hup "$_wrp" \
        && ( theme_load 2>/dev/null || :; winpad_look_vars; write_whole "$(winpad_look_file)" winpad_look_lines ) 2>/dev/null; then
        kill -HUP "$_wrp" 2>/dev/null || :
    else winpad_again; fi
}
# winpad_hears_hup PID -- the pad blocks, catches or ignores SIGHUP (bit 0 of a mask in its status), so one sent is read,
# not its end: a build before v0.171, or one not yet past its start, has none set and dies of it. Three reads 20 ms apart:
# a process blocks every signal for a moment around a fork or a spawn, and one read can land there (1 in 1000, dash)
winpad_hears_hup() {
    _whh=0
    while :; do
        awk '/^Sig(Blk|Cgt|Ign):/ && index("13579bdf", tolower(substr($2, length($2)))) { f = 1 } END { exit !f }' "/proc/$1/status" 2>/dev/null || return 1
        _whh=$((_whh + 1)); [ "$_whh" -lt 3 ] || return 0
        sleep 0.02
    done
}
winpad_wake() { winpad_pid >/dev/null || winpad_run 2>/dev/null || :; }   # the pad up when it is not; never waited for
winpad_look() { winpad_pid >/dev/null 2>&1 || return 0; wm_tick spark-winpad.look >/dev/null 2>&1 || :; }   # the pad reads the tree now: a window a command moved, which sway tells no one
# The window keys and the pad (v0.175). The pad's state file says, besides hidden and count, the edge it stands at on
# each screen (edge SCREEN top|bottom|left|right|none), the keyboard while it has it (keys SCREEN ID EDGE, the window
# its picked entry stands for), and the last order it carried out (done TOKEN)
winpad_edge_on() {   # winpad_edge_on SCREEN -> the edge the pad stands at there, as the running pad says, else as the config has it; none for a pad set free
    _wed=''; ! winpad_pid >/dev/null || _wed=$(awk -v o="$1" '$1 == "edge" && $2 == o { print $3; exit }' "$(winpad_state)" 2>/dev/null) || _wed=''
    case $_wed in top|bottom|left|right|none) printf '%s\n' "$_wed"; return 0 ;; esac
    case $WINPAD_PLACE in
        bar) _wed=bottom; ! sparkbar_draws || _wed=$(bar_place); case $_wed in top|bottom|left|right) ;; *) _wed=bottom ;; esac ;;   # with no bar of spark's the pad stands at the bottom's middle
        free\ *) _wed=none ;;
        *) _wed=${WINPAD_PLACE%% *} ;;
    esac
    printf '%s\n' "$_wed"
}
winpad_owns() { winpad_pid >/dev/null || return 1; _wow=$(awk '$1 == "keys" && NF == 4 { print $2, $3, $4; exit }' "$(winpad_state)" 2>/dev/null) || _wow=''; [ -n "$_wow" ] && printf '%s\n' "$_wow"; }   # -> "SCREEN ID EDGE" while the pad has the keyboard; false when it has not
winpad_order() {   # winpad_order WORDS -- the running pad told (keys.ID, step.DIR, release) and waited for until it says it did, a second at most; false when none runs or it did not answer
    winpad_pid >/dev/null || return 1
    _wot=$$x$(LC_ALL=C awk '{ printf "%d", $1 * 100 }' /proc/uptime 2>/dev/null || echo 0)
    wm_tick "spark-winpad.$1.$_wot" >/dev/null 2>&1 || return 1
    _woi=0; until grep -qx "done $_wot" "$(winpad_state)" 2>/dev/null; do _woi=$((_woi + 1)); [ "$_woi" -lt 50 ] || return 1; sleep 0.02; done
}
winpad_keys_to() {   # winpad_keys_to ID -- the keyboard on the pad, at the entry of the window just minimized: the running pad told, else one started with it, waited for a second and a half at most
    winpad_order "keys.$1" && return 0
    ! winpad_pid >/dev/null || return 0
    winpad_run --keys-to "$1" 2>/dev/null || return 0
    _wki=0; until awk -v i="$1" '$1 == "keys" && $3 == i { f = 1 } END { exit !f }' "$(winpad_state)" 2>/dev/null; do _wki=$((_wki + 1)); [ "$_wki" -lt 75 ] || return 0; sleep 0.02; done
}
# winpad_arrow place|focus|move DIR -- a Super arrow while the pad has the keyboard. Along its edge the next entry is
# picked, as a plain arrow picks; with Ctrl, away from the edge the picked window comes back on that screen, its
# keyboard with it; toward the edge, nothing. A pad set free has no way away: Enter brings a window back there
winpad_arrow() {
    _wao=$(winpad_owns) || return 1
    # shellcheck disable=SC2086   # SCREEN ID EDGE, split on purpose
    set -- "$1" "$2" $_wao
    case "$5 $2" in
        'top down'|'bottom up'|'left right'|'right left') _wad=away ;;
        'top left'|'top right'|'bottom left'|'bottom right'|'left up'|'left down'|'right up'|'right down'|'none left'|'none right') _wad=along ;;
        *) _wad=toward ;;
    esac
    case $_wad/$1 in
        along/*) winpad_order "step.$2" || refuse "$(tl 'the pad did not answer')"; echo "$(tl 'the pad picks the window %s of it' "$2")" ;;
        away/place) layout_window_restore "$4" "$3"; winpad_order release || : ;;
        *) echo "$(tl 'the pad keeps the keyboard: Enter brings the picked window back, Esc leaves')" ;;
    esac
}
winpad_end() {   # winpad_end PID -- that pad ended, waited for two seconds at most; the between file says another is on its way
    date +%s > "$(winpad_between_file)" 2>/dev/null || :
    kill "$1" 2>/dev/null || :
    _pdi=0; while [ "$_pdi" -lt 20 ] && kill -0 "$1" 2>/dev/null; do sleep 0.1; _pdi=$((_pdi + 1)); done
}
winpad_pause() {   # a running pad ended before the bar moves, for winpad_again to start once the bar stands: it never lands on a bar that is going
    [ -z "${_winpad_again:-}" ] || return 0
    _pdo=$(winpad_pid) || return 0
    winpad_end "$_pdo"; _winpad_paused=1
}
winpad_again() {   # a running pad restarted, so it takes a new look or bar place; once a run
    [ -z "${_winpad_again:-}" ] || return 0; _winpad_again=1
    [ -n "${_winpad_paused:-}" ] || winpad_pid >/dev/null || return 0
    wm_with winpad_restart || [ -z "${_winpad_paused:-}" ] || winpad_restart   # no sway to start it in: the running one stays
}
winpad_restart() {   # winpad_again's, where sway answers. In a shell apart sway starts it, as at login: its display and the rest are the session's
    if [ -z "${_winpad_paused:-}" ]; then _pdo=$(winpad_pid) || return 0; winpad_end "$_pdo"; fi
    _pdg=0
    if [ -n "${WM_APART:-}" ]; then wm_exec "$REPO/spark-shell desktop pad start" >/dev/null 2>&1 || _pdg=1; else winpad_run 2>/dev/null || _pdg=1; fi
    if [ "$_pdg" = 0 ]; then
        _winpad_started=1   # winpad_session asks for no second one before this one takes its lock
        _pdi=0; while [ "$_pdi" -lt 30 ] && ! winpad_pid >/dev/null; do sleep 0.1; _pdi=$((_pdi + 1)); done   # its lock, within a moment
    fi
    rm -f "$(winpad_between_file)"
}
winpad_place_words() {   # winpad_place_words PLACE -> where it sits, in words
    case $1 in
        bar) echo "$(tl 'on the bar, after the workspaces')" ;;
        free\ *) echo "$(tl 'where you left it')" ;;
        *\ center) echo "$(tl 'at the %s edge, in the middle' "${1% *}")" ;;
        top\ start|bottom\ start) echo "$(tl 'at the %s edge, at its left end' "${1% *}")" ;;
        top\ end|bottom\ end) echo "$(tl 'at the %s edge, at its right end' "${1% *}")" ;;
        *\ start) echo "$(tl 'at the %s edge, at its top' "${1% *}")" ;;
        *\ end) echo "$(tl 'at the %s edge, at its bottom' "${1% *}")" ;;
        *) echo "$(tl 'at the %s edge' "${1% *}")" ;;
    esac
}
# Pins (#a4-pad-arrange): apps kept on the pad with no window waiting, in the order set, WINPAD_PINS in the config. An
# id is a string from anyone: one the pad may hold is letters, digits, ".", "_", "+" and "-", 1 to 255 of them, not
# starting with "-" or "." (no space: a space parts them); anything else is refused before a byte is written
WINPAD_PINS_MOST=20
winpad_id_ok() {   # winpad_id_ok ID -- an app id the pad may pin
    case $1 in ''|-*|.*|*[!A-Za-z0-9._+-]*) return 1 ;; esac
    [ "${#1}" -le 255 ]
}
first_desktop_pins() {
    # Only before the first desktop render. Even an empty saved list is a choice.
    desktop_wanted && [ ! -e "$HOME/$WM_CONFIG_REL" ] && [ ! -L "$HOME/$WM_CONFIG_REL" ] || return 0
    [ -z "$WINPAD_PINS" ] && ! grep -q '^WINPAD_PINS=' "$CONFIG" 2>/dev/null || return 0
    _first=$(jq -cn --arg browser "$DESKTOP_BROWSER" --arg mail "$DESKTOP_MAIL" \
        '{op:"first_pins",browser:$browser,mail:$mail}' | python3 -I "$REPO/lib/apps.py" 2>/dev/null |
        jq -er 'select(type == "array") | join(" ")' 2>/dev/null) || return 0
    [ -n "$_first" ] || return 0
    _pins=$(WINPAD_PINS=$_first winpad_pins)
    [ "$_pins" = "$_first" ] || return 0
    config_set WINPAD_PINS "$_pins"
    WINPAD_PINS=$_pins; export WINPAD_PINS
}
winpad_pins_said() {   # -> the ids WINPAD_PINS holds that may be ids, one a line, in order, each once: what the setting says
    printf '%s\n' "${WINPAD_PINS:-}" | tr -s ' \t' '\n\n' | while IFS= read -r _wpi; do winpad_id_ok "$_wpi" && printf '%s\n' "$_wpi"; done | awk '!seen[$0]++'
}
winpad_pins() {   # -> the pins the pad takes: the said ids, 20 at most, a space between; the pad leaves out one no app answers to
    winpad_pins_said | head -n "$WINPAD_PINS_MOST" | tr '\n' ' ' | sed 's/ $//'
}
winpad_pin() {   # winpad_pin pin|unpin ID -- the setting changed, with its receipt, and the pad drawn again with it
    winpad_id_ok "$2" || refuse "$(tl 'pad %s: an app id is letters, digits, dots, _, + and -, 1 to 255, not starting with - or .' "$1")"
    _wpn=$(winpad_pins_said | grep -vxF -- "$2" || :)   # none left is no error
    if [ "$1" = pin ]; then
        ! winpad_pins_said | grep -qxF -- "$2" || refuse "$(tl '%s is pinned to the pad already' "$2")"
        [ "$(printf '%s' "$_wpn" | grep -c . || :)" -lt "$WINPAD_PINS_MOST" ] || refuse "$(tl 'the pad holds %s pins at most' "$WINPAD_PINS_MOST")"
        _wpn=$(printf '%s\n%s' "$_wpn" "$2")
    else
        winpad_pins_said | grep -qxF -- "$2" || refuse "$(tl '%s is not pinned to the pad' "$2")"
    fi
    _wpn=$(printf '%s' "$_wpn" | grep . | tr '\n' ' ' | sed 's/ $//' || :)
    config_set WINPAD_PINS "$_wpn" >/dev/null; WINPAD_PINS=$_wpn; export WINPAD_PINS
    winpad_again   # the pad reads its pins again, as it takes a new look
    if [ "$1" = pin ]; then echo "$(tl '%s pinned to the pad' "$2")"; else echo "$(tl '%s unpinned from the pad' "$2")"; fi
}
winpad_kept() { [ "$WINPAD_PLACE" != bar ] || ! sparkbar_draws || printf '; kept for a place off the bar'; }   # what a band or a view is while the pad is on the bar, which shows neither
winpad_band_words() { if [ "$1" = on ]; then echo "$(tl 'its band says pad and how many wait')"; else echo "$(tl 'no band, its grip and its icons alone')"; fi; }   # winpad_band_words on|off -> what the pad shows, in words
pad_show_step() {   # pad_show_step icons|names|theme -> the receipt; 1 when refused: the pad's windows by their apps' icons, or their names (#a5-cascade)
    case $1 in icons|names) ;; theme) own_follow PAD_SHOW || return 1; winpad_again; own_said PAD_SHOW; return 0 ;; *) echo "$(tl 'pad show takes icons, names or theme')"; return 1 ;; esac
    ! config_is PAD_SHOW "$1" || ! own_is PAD_SHOW || { echo "$(tl 'the pad shows %s already' "$(tl "$1")")"; return 1; }   # the same value chosen while it followed the theme: made yours
    own_keep PAD_SHOW PAD_SHOW "$1" || return 1; PAD_SHOW=$1; export PAD_SHOW   # yours now: a theme leaves it
    winpad_again   # drawn again that way
    echo "$(tl 'the pad shows %s %s %s%s' "$(tl "$1")" "$PANEL_SEP" "$(winpad_view_words "$1")" "$(winpad_kept)")"
}
winpad_view_words() { if [ "$1" = names ]; then echo "$(tl 'a slot a window, its icon, its app and its title')"; else echo "$(tl 'one icon a window, its title beside it on hover')"; fi; }   # winpad_view_words icons|titles -> how the pad shows its windows, in words
layout_pad() {   # layout_pad [keys|toggle|place PLACE WIDTH SIDE [HEIGHT]|band [on|off]|view [icons|titles]|pin ID|unpin ID|start|again] -- the pad
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which has its own Dock')"
    case ${1:-} in
        pin|unpin) [ "$#" = 2 ] || refuse "$(tl 'pad %s takes one app id' "$1")"
            winpad_pin "$1" "$2"; return ;;
        place) shift
            # a pad sends three; the height in the config stays then
            case $# in 3|4) ;; *) refuse "$(tl 'pad place takes PLACE WIDTH SIDE [HEIGHT]: %s' '"bottom center" 0 36 0')" ;; esac
            winpad_place_ok "$1" || refuse "$(tl 'pad place: bar, or top, bottom, left or right and center, start, end or pixels along that edge, or free X Y')"
            winpad_width_ok "$2" 0 || refuse "$(tl 'pad place: the width is pixels, 0 to 9999 (0: as wide as the screen allows)')"
            winpad_width_ok "$3" 36 || refuse "$(tl 'pad place: the width at a side is pixels, 36 to 9999')"
            [ "$#" = 3 ] || winpad_width_ok "$4" 0 || refuse "$(tl 'pad place: the height is pixels, 0 to 9999 (0: as many rows as needed)')"
            config_set WINPAD_PLACE "$1" >/dev/null; config_set WINPAD_WIDTH "$2" >/dev/null; config_set WINPAD_SIDE_WIDTH "$3" >/dev/null
            [ "$#" = 3 ] || config_set WINPAD_HEIGHT "$4" >/dev/null
            WINPAD_PLACE=$1; WINPAD_WIDTH=$2; WINPAD_SIDE_WIDTH=$3; [ "$#" = 3 ] || WINPAD_HEIGHT=$4; export WINPAD_PLACE WINPAD_WIDTH WINPAD_SIDE_WIDTH WINPAD_HEIGHT
            [ -n "${WINPAD_LOCK:-}" ] || winpad_again   # drawn again at its place; the pad's own save after a drag keeps it as it is
            bar_redraw   # the bar's line says the pad while it is off the bar, and not while it is on it
            echo "$(tl 'the pad sits %s' "$(winpad_place_words "$1")")"; return ;;
        band) [ "$#" -le 2 ] || refuse "$(tl 'pad band takes on or off')"
            case ${2:-} in
                '') echo "$(tl 'pad band %s %s %s%s' "$WINPAD_BAND" "$PANEL_SEP" "$(winpad_band_words "$WINPAD_BAND")" "$(winpad_kept)")"; return ;;
                on|off) ;;
                *) refuse "$(tl 'pad band takes on or off')" ;;
            esac
            [ "$2" != "$WINPAD_BAND" ] || refuse "$(tl "the pad's band is %s already" "$2")"
            config_set WINPAD_BAND "$2" >/dev/null; WINPAD_BAND=$2; export WINPAD_BAND
            winpad_again   # drawn again, with the band or without it
            echo "$(tl 'pad band %s %s %s%s' "$2" "$PANEL_SEP" "$(winpad_band_words "$2")" "$(winpad_kept)")"; return ;;
        show) [ "$#" -le 2 ] || refuse "$(tl 'pad show takes icons, names or theme')"   # PAD_SHOW (#a5-cascade)
            [ -n "${2:-}" ] || { echo "$(tl 'the pad shows %s %s %s%s' "$(tl "$PAD_SHOW")" "$PANEL_SEP" "$(winpad_view_words "$PAD_SHOW")" "$(winpad_kept)")"; return; }
            pad_show_step "$2" || exit 1; return ;;
        view) verb_moved 'desktop pad view' 'desktop pad show'; [ "$#" -le 2 ] || refuse "$(tl 'pad view takes icons or titles')"   # before pad show: titles is names
            case ${2:-} in '') layout_pad show ;; icons) layout_pad show icons ;; titles) layout_pad show names ;; *) refuse "$(tl 'pad view takes icons or titles')" ;; esac
            return ;;
        ''|keys|toggle|start|again) ;;
        *) refuse "$(tl 'pad takes keys, toggle, place PLACE WIDTH SIDE [HEIGHT], band on|off or show icons|names|theme')" ;;
    esac
    [ "${1:-}" != again ] || { winpad_again; return 0; }
    wm_up || { [ "${1:-}" != start ] || return 0; refuse "$(tl "the pad is the desktop's: run it inside it")"; }
    wm_tree > "$TMP/tree" || refuse "$(tl '%s did not answer' "$WM_NAME")"
    winpad_list "$TMP/tree" > "$TMP/pad"
    _pdn=$(grep -c '' "$TMP/pad" || :)
    case ${1:-} in
        '') if [ "$_pdn" = 0 ]; then echo "$(tl 'no window is on the pad')"
            else _pdw=window; [ "$_pdn" = 1 ] || _pdw=windows
                echo "$(tl 'the pad has %s %s: %s' "$_pdn" "$_pdw" "$(cut -f2 "$TMP/pad" | paste -sd, - | sed 's/,/, /g')")"; fi ;;
        start) winpad_pid >/dev/null || ! winpad_here || ! sparkbar_draws || sparkbar_wait   # sway starts the bar and the pad at once at login: where spark's bar draws, its lock first, two seconds at most, so a pad keeping its strip starts after the bar
            winpad_wake ;;   # resident: it sets the buttons on each title and keeps the focus order
        keys) [ "$_pdn" != 0 ] || [ -n "$(winpad_pins)" ] || refuse "$(tl 'no window is on the pad')"   # a pinned app stays on the pad with no window (#a4-pad-arrange)
            if _pdp=$(winpad_pid); then kill -USR1 "$_pdp" 2>/dev/null || :
            elif ! winpad_run --keys; then layout_window restore; return; fi   # no pad here: the window minimized last comes back
            echo "$(tl 'the pad has the keys: Enter brings the window back, Esc leaves')" ;;
        toggle) [ "$_pdn" != 0 ] || [ -n "$(winpad_pins)" ] || refuse "$(tl 'no window is on the pad')"
            if _pdp=$(winpad_pid); then
                if winpad_hidden; then _pds='back in sight'; else _pds=hidden; fi
                kill -USR2 "$_pdp" 2>/dev/null || :
            else winpad_run || refuse "$(tl 'spark-winpad is not installed -- spark-shell on desktop')"; _pds='back in sight'; fi
            echo "$(tl 'the pad is %s' "$_pds")" ;;
    esac
}

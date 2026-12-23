# shellcheck extended-analysis=false
# --- the editor: which one opens a text file, and the line sway runs to open it (files and notes call it); mousepad,
# the one the desktop installs (src/default_apps.sh), in the theme's colors and spark-shell's language
# sets: EDITORS_PLAIN MOUSEPAD_ENTRY_ID MOUSEPAD_PY MOUSEPAD_SCHEME_REL
# reads: LANG_NOW MODE REPO ROOT STATE_DIR TAB TMP
editor_entry() {   # -> PROGRAM<tab>EXEC<tab>yes|no (runs in a terminal) for the text/plain desktop entry, read once; false without one
    if [ -z "${_EDITOR_ENTRY_SEEN:-}" ]; then
        _EDITOR_ENTRY_SEEN=yes; _EDITOR_ENTRY=''
        if command -v xdg-mime >/dev/null 2>&1 && _ee_d=$(xdg-mime query default text/plain 2>/dev/null) && [ -n "$_ee_d" ]; then
            for _ee_p in "${XDG_DATA_HOME:-$HOME/.local/share}" $(printf '%s' "${XDG_DATA_DIRS:-/usr/local/share:/usr/share}" | tr ':' ' '); do
                _ee_f=$_ee_p/applications/$_ee_d; [ -f "$_ee_f" ] || continue
                _ee_x=$(sed -n '/^Exec=/{s/^Exec=//p;q;}' "$_ee_f" | sed 's/ *%[a-zA-Z]//g; s/  */ /g; s/^ *//; s/ *$//')
                [ -n "$_ee_x" ] || break
                _ee_n=$(printf '%s\n' "$_ee_x" | sed 's/^env //; s/^\([^ =]*=[^ ]* \)*//; s/ .*//'); _ee_t=no; ! grep -q '^Terminal=true' "$_ee_f" || _ee_t=yes   # the program after env's words, which the exec keeps (mousepad's language)
                _EDITOR_ENTRY=$(printf '%s\t%s\t%s' "${_ee_n##*/}" "$_ee_x" "$_ee_t")
                break
            done
        fi
    fi
    [ -n "$_EDITOR_ENTRY" ] && printf '%s\n' "$_EDITOR_ENTRY"
}
# the terminal editors a file falls back to where no application opens text: spark-shell installs neither, a system
# has one or both
EDITORS_PLAIN='nano vi'
editor_pick() {   # -> EDITOR when its program is here, else the text/plain entry's Exec, else the first of EDITORS_PLAIN here; false with none
    if [ -n "${EDITOR:-}" ] && command -v "${EDITOR%% *}" >/dev/null 2>&1; then printf '%s\n' "$EDITOR"; return 0; fi
    if _ep=$(editor_entry); then printf '%s\n' "$_ep" | cut -f2; return 0; fi
    for _epn in $EDITORS_PLAIN; do command -v "$_epn" >/dev/null 2>&1 && { echo "$_epn"; return 0; }; done
    return 1
}
editor_none_said() { tl 'no editor here: spark-shell on desktop installs mousepad, or set EDITOR in ~/.config/spark-shell/rc'; }
editor_windowed() {   # -> 0 when the editor is a windowed application: no terminal wraps it
    [ -z "${EDITOR:-}" ] || ! command -v "${EDITOR%% *}" >/dev/null 2>&1 || return 1
    [ "$(editor_entry | cut -f3)" = no ]
}
editor_exec() {   # editor_exec FILE -> the exec line sway runs to open FILE in the editor; false with no editor
    _ex=$(editor_pick) || return 1
    if editor_windowed; then printf "%s '%s'\n" "$_ex" "$1"; else printf '%s\n' "$(term_run "$_ex '$1'")"; fi
}
editor_is_mousepad() { [ -z "${EDITOR:-}" ] && editor_windowed && [ "$(editor_entry | cut -f1)" = mousepad ]; }   # -> 0 when text opens in mousepad: it opens a path not made yet as an empty draft, made at the first save

# mousepad wears the theme: a GtkSourceView style scheme from the palette, chosen in its settings. It reads the scheme
# when it starts, and one mousepad serves every window, so an open one takes new colors when it starts again. Its words
# follow LANGUAGE, and GTK's dark variant GTK_THEME: a desktop entry of ours starts it with both
MOUSEPAD_PY=$REPO/lib/mousepad_look.py
MOUSEPAD_SCHEME_REL=gtksourceview-4/styles/spark-shell.xml
MOUSEPAD_ENTRY_ID=org.xfce.mousepad.desktop
mousepad_data() { printf '%s' "${XDG_DATA_HOME:-$HOME/.local/share}"; }
mousepad_system_entry() {   # -> the system's desktop entry of mousepad; false where it is not installed
    for _mse in "${ROOT:-}"/usr/local/share/applications "${ROOT:-}"/usr/share/applications; do
        [ ! -f "$_mse/$MOUSEPAD_ENTRY_ID" ] || { printf '%s\n' "$_mse/$MOUSEPAD_ENTRY_ID"; return 0; }
    done
    return 1
}
mousepad_ours() { [ ! -L "$1" ] && { [ ! -e "$1" ] || { [ -f "$1" ] && grep -q 'rendered by spark-shell' "$1"; }; }; }   # mousepad_ours FILE -> 0 when FILE is none or ours to write
mousepad_put() {   # mousepad_put FILE -- $TMP/mousepad.new in FILE's place, in one step; 1 when it was the same
    [ ! -f "$1" ] || ! cmp -s "$TMP/mousepad.new" "$1" || return 1
    if [ "$MODE" = dry ]; then row would look "$1"; return 0; fi
    { mkdir -p "${1%/*}" && cp "$TMP/mousepad.new" "$1.new" && chmod 0644 "$1.new" && mv -f "$1.new" "$1"; } || { write_failed look "$1 could not be written"; return 1; }
    row render look "$1"
}
mousepad_look() {   # on desktop and a theme change: the scheme, the entry, the settings; an open mousepad named, as it takes the new colors when it starts again
    mousepad_system_entry >/dev/null && command -v python3 >/dev/null 2>&1 || return 0
    _mpc=''; _mps=$(mousepad_data)/$MOUSEPAD_SCHEME_REL
    if ! mousepad_ours "$_mps"; then ok look "$_mps is yours: kept as it is"
    elif python3 -I "$MOUSEPAD_PY" scheme --bg="#${HEX_BG:-}" --fg="#${HEX_FG:-}" --accent="#${HEX_ACCENT:-}" --muted="#${HEX_MUTED:-}" \
        --ansi="$(for _mpi in 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do eval "printf '#%s,' \"\${HEX_ANSI_$_mpi:-}\""; done)" > "$TMP/mousepad.new" 2>/dev/null; then
        ! mousepad_put "$_mps" || _mpc=1
    else write_failed look "mousepad: $(tl 'the theme has a color that is not #rrggbb')"; fi
    mousepad_entry
    mousepad_settings on
    [ -z "$_mpc" ] || [ "$MODE" = dry ] || ! python3 -I "$MOUSEPAD_PY" running || row ok look "$(tl '%s: the new colors from the next time it opens' mousepad)"
}
mousepad_entry() {   # our desktop entry of mousepad: started in spark-shell's language, dark under a dark theme; the system's own where neither is asked
    _mpe=$(mousepad_data)/applications/$MOUSEPAD_ENTRY_ID
    mousepad_ours "$_mpe" || { ok look "$_mpe is yours: kept as it is"; return 0; }
    _mpl=''; [ "${LANG_UI:-auto}" = auto ] || _mpl=${LANG_NOW:-en}
    _mpd=light; ! theme_is_dark 2>/dev/null || _mpd=dark
    _mpf=$(mousepad_system_entry) && python3 -I "$MOUSEPAD_PY" entry "$_mpf" "$_mpl" "$_mpd" > "$TMP/mousepad.new" 2>/dev/null || return 0
    if [ -s "$TMP/mousepad.new" ]; then mousepad_put "$_mpe" || :
    elif [ ! -f "$_mpe" ]; then :
    elif [ "$MODE" = dry ]; then row would restore "$_mpe"
    else rm -f "$_mpe"; row ok restore "$_mpe -- removed: mousepad follows the system"; fi
}
mousepad_settings() {   # mousepad_settings on|off -- its settings through gsettings on the session's bus: the scheme, word wrap, spelling in the language, the desktop's font; off puts back what on changed
    command -v python3 >/dev/null 2>&1 && command -v gsettings >/dev/null 2>&1 && notify_bus || return 0
    _mpv=$1
    if [ "$1" = off ]; then [ -f "$STATE_DIR/mousepad.gsettings" ] || return 0
        if [ "$MODE" = dry ]; then row would restore "mousepad's settings"; return 0; fi
    else gsettings list-schemas 2>/dev/null | grep -qx org.xfce.mousepad.preferences.view || return 0   # mousepad's own schema installed, by name
        [ "$MODE" != dry ] || _mpv=dry
    fi
    mkdir_private "$STATE_DIR"
    python3 -I "$MOUSEPAD_PY" settings "$_mpv" "$STATE_DIR/mousepad.gsettings" "${LANG_NOW:-en}" "$(font_spec 2>/dev/null)" > "$TMP/mousepad.set" 2>/dev/null \
        || { write_failed look "$(tl "could not change mousepad's settings")"; return 0; }
    while IFS=$TAB read -r _mpk _mpw; do
        case $_mpv in dry) row would look "mousepad: $_mpk $_mpw" ;; on) row ok look "mousepad: $_mpk $_mpw" ;; *) row ok restore "mousepad: $_mpk as before" ;; esac
    done < "$TMP/mousepad.set"
}
mousepad_off() {   # off desktop: the scheme, the entry and the settings on made handed back; mousepad and your own files of it stay
    for _mpo in "$(mousepad_data)/$MOUSEPAD_SCHEME_REL" "$(mousepad_data)/applications/$MOUSEPAD_ENTRY_ID"; do
        [ -f "$_mpo" ] && mousepad_ours "$_mpo" || continue
        if [ "$MODE" = dry ]; then row would restore "$_mpo"; else rm -f "$_mpo"; row ok restore "$_mpo -- removed (spark-shell made it)"; fi
    done
    mousepad_settings off
}
mousepad_links() {   # -> the lines of mimeapps.list that open text and markdown in mousepad, where it is installed
    mousepad_system_entry >/dev/null || return 0
    printf 'text/plain=%s\ntext/markdown=%s\n' "$MOUSEPAD_ENTRY_ID" "$MOUSEPAD_ENTRY_ID"
}

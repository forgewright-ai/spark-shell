# shellcheck extended-analysis=false
# --- the editor: which one opens a text file, and the line sway runs to open it (files and notes call it)
# sets: EDITORS_PLAIN
# reads: NOTES_DIR
editor_entry() {   # -> PROGRAM<tab>EXEC<tab>yes|no (runs in a terminal) for the text/plain desktop entry, read once; false without one
    if [ -z "${_EDITOR_ENTRY_SEEN:-}" ]; then
        _EDITOR_ENTRY_SEEN=yes; _EDITOR_ENTRY=''
        if command -v xdg-mime >/dev/null 2>&1 && _ee_d=$(xdg-mime query default text/plain 2>/dev/null) && [ -n "$_ee_d" ]; then
            for _ee_p in "${XDG_DATA_HOME:-$HOME/.local/share}" $(printf '%s' "${XDG_DATA_DIRS:-/usr/local/share:/usr/share}" | tr ':' ' '); do
                _ee_f=$_ee_p/applications/$_ee_d; [ -f "$_ee_f" ] || continue
                _ee_x=$(sed -n '/^Exec=/{s/^Exec=//p;q;}' "$_ee_f" | sed 's/^env [^ ]* //; s/ *%[a-zA-Z]//g; s/  */ /g; s/^ *//; s/ *$//')
                [ -n "$_ee_x" ] || break
                _ee_n=${_ee_x%% *}; _ee_t=no; ! grep -q '^Terminal=true' "$_ee_f" || _ee_t=yes
                _EDITOR_ENTRY=$(printf '%s\t%s\t%s' "${_ee_n##*/}" "$_ee_x" "$_ee_t")
                break
            done
        fi
    fi
    [ -n "$_EDITOR_ENTRY" ] && printf '%s\n' "$_EDITOR_ENTRY"
}
# the terminal editors a file falls back to, in order: micro is the one the families install (PKG_CLI, the brewfile), the
# editor spark makes smart; a default apps choice changes this one line
EDITORS_PLAIN='micro nano vi'
editor_pick() {   # -> EDITOR when its program is here, else the text/plain entry's Exec, else the first of EDITORS_PLAIN here; false with none
    if [ -n "${EDITOR:-}" ] && command -v "${EDITOR%% *}" >/dev/null 2>&1; then printf '%s\n' "$EDITOR"; return 0; fi
    if _ep=$(editor_entry); then printf '%s\n' "$_ep" | cut -f2; return 0; fi
    for _epn in $EDITORS_PLAIN; do command -v "$_epn" >/dev/null 2>&1 && { echo "$_epn"; return 0; }; done
    return 1
}
editor_none_said() { tl 'no editor here: spark-shell on installs micro, or set EDITOR in ~/.config/spark-shell/rc'; }
editor_windowed() {   # -> 0 when the editor is a windowed application: no terminal wraps it
    [ -z "${EDITOR:-}" ] || ! command -v "${EDITOR%% *}" >/dev/null 2>&1 || return 1
    [ "$(editor_entry | cut -f3)" = no ]
}
editor_exec() {   # editor_exec FILE -> the exec line sway runs to open FILE in the editor; false with no editor
    _ex=$(editor_pick) || return 1
    if [ "$_ex" = micro ] && [ -z "${EDITOR:-}" ] && [ -n "${NOTES_DIR:-}" ]; then
        case $1 in "$NOTES_DIR"/*.md) _ex="env SPARK_NOTES_FILE='$1' micro" ;; esac
    fi
    if editor_windowed; then printf "%s '%s'\n" "$_ex" "$1"; else printf '%s\n' "$(term_run "$_ex '$1'")"; fi
}

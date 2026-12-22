# shellcheck extended-analysis=false
# --- notes: the notes page is files' own view of the notes folder, with a floor (#a5-notes-on-files). Files owns the
# folders and the files; notes keeps the floor and its check, a new note, the short form, the search group and the
# four tools. A note is named by its path under the notes folder, its title is its file name
# sets: NOTES_DIR
# reads: NL PANEL_SEP REPO TMP
NOTES_DIR=$HOME/notes
notes_floor_make() {   # -> the notes folder there: made 0700 when missing, never changed when it is; false with the line when its name is taken by no folder
    [ ! -d "$NOTES_DIR" ] || return 0   # a link to a folder is one too
    [ ! -e "$NOTES_DIR" ] && [ ! -L "$NOTES_DIR" ] || { echo "$(tl '~/notes is there and is no folder: notes keeps its notes in a folder of that name')"; return 1; }
    mkdir_private "$NOTES_DIR" 2>/dev/null && [ -d "$NOTES_DIR" ] || { echo "$(tl 'could not make ~/notes')"; return 1; }
}
notes_floor() { read_once notes.floor realpath "$NOTES_DIR" 2>/dev/null; }   # -> the notes folder's own path, links followed, asked once a read; false when it is not there
notes_floor_ok() {   # notes_floor_ok PATH -> PATH's realpath, links followed, when it is the notes folder or lies in it, no part of it hidden (as files
    # shows it); false otherwise. PATH is under the notes folder, or absolute
    _nfl=$(notes_floor) || return 1
    case $1 in /*) _nfp=$1 ;; *) _nfp=$_nfl/$1 ;; esac
    _nfp=$(realpath "$_nfp" 2>/dev/null) || return 1
    case $_nfp in "$_nfl"|"$_nfl"/*) ;; *) return 1 ;; esac
    case /${_nfp#"$_nfl"}/ in */.*/*) return 1 ;; esac
    printf '%s\n' "$_nfp"
}
notes_note() {   # notes_note NAME -> the note NAME names: a file under the notes folder whose own name is no link (a write never goes through one); false otherwise
    case $1 in /*) _nnl=$1 ;; *) _nnl=$(notes_floor)/$1 || return 1 ;; esac
    [ ! -L "$_nnl" ] && _nnp=$(notes_floor_ok "$_nnl") && [ -f "$_nnp" ] || return 1
    printf '%s\n' "$_nnp"
}
notes_new_file() {   # notes_new_file FOLDER NAME [TEXT] -> the path of a new note NAME holding TEXT in FOLDER (under the notes folder, the notes folder itself when empty): NAME 2.md and on when NAME is taken; false with the line
    notes_floor_make || return 1
    _nnd=$(notes_floor_ok "${1:-.}") && [ -d "$_nnd" ] || { echo "$(tl 'that is no folder in ~/notes')"; return 1; }
    files_name_ok "$2" || { echo "$(tl 'a name is one plain name: no slash, not hidden, 255 characters at most')"; return 1; }
    _nnn=$2; [ ! -e "$_nnd/$_nnn" ] && [ ! -L "$_nnd/$_nnn" ] || _nnn=$(files_free "$_nnd" "$_nnn" file)
    ( set -C; umask 077; if [ -n "${3:-}" ]; then printf '%s\n' "$3"; fi > "$_nnd/$_nnn" ) 2>/dev/null || { echo "$(tl 'could not write the note')"; return 1; }   # O_EXCL: never over a file or through a link made meanwhile
    printf '%s\n' "$_nnd/$_nnn"
}
notes_newest() { read_once notes.newest notes_newest_now; }   # -> files_stats' lines of the notes (.md) under the notes folder, the newest first: one walk a read
notes_newest_now() { _nnw=$(notes_floor) && files_newest "$_nnw" -name '*.md'; }
notes_found() {   # notes_found WORDS -> the files under the notes folder whose name or text holds every word, in any order, a path a line
    _nfd=$(notes_floor) || return 0
    { files_found find "$1" "$_nfd"; files_found say "$1" "$_nfd"; } | sort -u | while IFS= read -r _nff; do [ ! -f "$_nff" ] || printf '%s\n' "$_nff"; done
}
note_open_file() {   # note_open_file FILE NAME -> one line; the note opens in the editor
    wm_up || { echo "$(tl "a note opens in the desktop's terminal: %s is the file" "${1#"$HOME"/}")"; return 1; }
    case $1 in *[,\;\'\"]*) echo "$(tl "the file's name holds a comma, a quote or a semicolon, which sway would split: %s" "${1##*/}")"; return 1 ;; esac
    _ed=$(editor_exec "$1") || { editor_none_said; echo; return 1; }
    wm_exec "$_ed" >/dev/null 2>&1 || { echo "$(tl 'could not open %s' "$2")"; return 1; }
    : > "$TMP/opened"; echo "opened $2"
}
notes_act() {   # notes_act new|open|add|find [ARG] -- a note's step, from a row, a tool or the terminal; new makes it in NOTES_FOLDER when set
    case $1 in
        new) wm_up && ! editor_pick >/dev/null && { editor_none_said; echo; return 1; }   # no editor: no empty file left behind
            # The managed editor owns its draft until the session ends. An explicit editor keeps its own workflow.
            if wm_up && [ -z "${EDITOR:-}" ] && [ "$(editor_pick)" = micro ] && command -v python3 >/dev/null 2>&1; then
                notes_floor_make || return 1
                _nd=$(notes_floor_ok "${NOTES_FOLDER:-.}") && [ -d "$_nd" ] || return 1
                case $_nd$REPO in *[,\;\'\"]*) echo "$(tl 'the folder name cannot be passed to the terminal')"; return 1 ;; esac
                wm_exec "$(term_run "python3 -I '$REPO/lib/micro_notes.py' blank '$_nd'")" >/dev/null 2>&1 || { echo "$(tl 'could not open %s' 'micro')"; return 1; }
                : > "$TMP/opened"; echo "$(tl 'new note')"; return 0
            fi
            _f=$(notes_new_file "${NOTES_FOLDER:-}" "$(date '+%Y-%m-%d %H%M').md") || { echo "$_f"; return 1; }
            note_open_file "$_f" "${_f##*/}" ;;
        open) _f=$(notes_note "$2") || { echo "$(tl 'no note is called %s in ~/notes' "$2")"; return 1; }; note_open_file "$_f" "${_f##*/}" ;;
        add) [ -n "$2" ] || { echo "$(tl 'add takes the words of the note')"; return 1; }
            # TITLE: WORDS adds WORDS to the note TITLE names (.md optional), and makes it when there is none
            _nt=''; _nw=$2; case $2 in *": "*) _nt=${2%%: *}; _nw=${2#*: } ;; esac
            case $_nt in *"$NL"*) _nt=''; _nw=$2 ;; esac   # a title is on the first line
            if [ -n "$_nt" ] && { _f=$(notes_note "$_nt") || _f=$(notes_note "$_nt.md"); }; then
                printf '%s' "$_nw" > "$TMP/note.add" || return 1
                note_append "${_f#"$(notes_floor)"/}" "$TMP/note.add" >/dev/null || { echo "$(tl 'could not write the note')"; return 1; }
                echo "$(tl 'added to %s: %s' "${_f##*/}" "$_nw")"; return 0
            fi
            _nn=${_nt:-$(printf '%s\n' "$2" | sed -n 1p)}; case $_nn in *.md) ;; *) _nn=$_nn.md ;; esac   # its file name: the title, else the first line
            _f=$(notes_new_file '' "$_nn" "$_nw") || { echo "$_f"; return 1; }
            note_effect "$_f" created
            echo "$(tl 'new note: %s' "${_f##*/}")" ;;
        find) [ -n "$2" ] || { echo "$(tl 'find takes the words to look for')"; return 1; }
            notes_found "$2" > "$TMP/notes.found"
            _c=$(grep -c . "$TMP/notes.found" || :)
            if [ "${_c:-0}" -eq 0 ]; then echo "$(tl 'no note says %s' "$2")"; return 0; fi
            _w='notes say'; [ "$_c" != 1 ] || _w='note says'; _f=$(sed -n 1p "$TMP/notes.found")
            _l=$(grep -i -m1 -F -- "${2%% *}" "$_f" 2>/dev/null | sed 's/^[#*-]*[[:space:]]*//' | scrub_text | cut_chars 120) || _l=''
            echo "$_c $_w $2 $PANEL_SEP ${_f##*/}${_l:+: $_l}" ;;
        *) echo "$(tl '%s is not something notes does' "$1")"; return 1 ;;
    esac
}
note_effect() {   # note_effect FILE OPERATION -- the effect record for the provider: the note's path under the notes folder and its file name
    [ -n "${PROVIDE_EFFECT:-}" ] || return 0
    jq -cn --arg id "${1#"$(notes_floor)"/}" --arg title "${1##*/}" --arg operation "$2" \
        '{kind: "note", id: $id, title: $title, operation: $operation}' > "$TMP/action.effect"
}
note_append() {   # NAME PAYLOAD -- preserve the exact payload, commit it whole
    _nap=$(notes_note "$1") || { echo "$(tl 'select an existing note by its path in ~/notes')"; return 1; }
    locked "$NOTES_DIR/.edit.lock" notes 5 note_edit "$_nap" note_append_lines "$2" || return 1
    note_effect "$_nap" appended
    printf '%s\n' "$(tl 'added to %s' "$1")"
}
note_append_lines() { cat "$1" && printf '%s' '- ' && cat "$2" && printf '\n'; }
note_edit() (   # FILE WRITER ARGS -- serialize our editors, detect external edits, and verify the atomic commit
    _nef=$1; shift
    [ -f "$_nef" ] && [ ! -L "$_nef" ] || { echo "$(tl 'the note is no longer a regular file')"; exit 1; }
    _neb=$(cksum < "$_nef") || exit 1
    _new=$1; shift
    file_stage "$_nef" "$_new" "$_nef" "$@" || { echo "$(tl 'could not prepare the note; nothing was written')"; exit 1; }
    _nea=$(cksum < "$_sgn") || { file_unstage "$_nef"; exit 1; }
    [ ! -L "$_nef" ] && [ "$(cksum < "$_nef")" = "$_neb" ] || { file_unstage "$_nef"; echo "$(tl 'the note changed during editing; those changes are preserved')"; exit 1; }
    printf unconfirmed > "$TMP/action.status" || { file_unstage "$_nef"; exit 1; }
    file_commit "$_nef" || { echo "$(tl 'could not commit the note')"; exit 1; }
    [ "$(cksum < "$_nef")" = "$_nea" ] || { echo "$(tl 'the note changed before readback; the result is unconfirmed')"; exit 1; }
)

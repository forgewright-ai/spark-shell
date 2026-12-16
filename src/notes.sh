# shellcheck extended-analysis=false
# --- notes
# sets: EDITORS_PLAIN NOTES_DIR
# reads: CONFIG_DIR PANEL_SEP TAB THEME_ENV TMP
NOTES_DIR=$HOME/notes
when_said() { lang_date "$2" -d "@$1" 2>/dev/null || lang_date "$2" -r "$1" 2>/dev/null; }   # when_said EPOCH FORMAT -> the date in the person's words (lang_date)
when_of() { date -d "@$1" "+$2" 2>/dev/null || date -r "$1" "+$2" 2>/dev/null; }   # when_of EPOCH FORMAT (GNU date, else BSD's)
mtime_of() { stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null || echo 0; }
note_name() {   # note_name FILE -> its first non-empty line, the heading's hashes off; else the file's name
    _nn=$(awk 'NF { sub(/^#+[ \t]*/, ""); sub(/[ \t]+$/, ""); print; exit }' "$1" 2>/dev/null | scrub_text | cut_chars 80)
    [ -n "$_nn" ] || { _nn=${1##*/}; _nn=${_nn%.md}; }
    printf '%s\n' "$_nn"
}
# a note is NOTES_DIR/FILE.md or, in a category, NOTES_DIR/CATEGORY/FILE.md (#a5-notes): one level, a category a plain folder
note_part_ok() {   # note_part_ok NAME -> 0 when NAME is a plain folder or file name: no slash, NUL, newline or other control, no |
    # (the rows' field mark), not . or .., no leading dot, 60 characters at most
    case $1 in ''|.*|*/*|*'|'*|*[[:cntrl:]]*) return 1 ;; esac   # patterns, no process: a read checks every folder's name
    [ ${#1} -le 60 ] || [ "$(printf '%s' "$1" | wc -m | tr -d ' ')" -le 60 ]   # letters, not bytes, counted only past 60 bytes
}
note_id_ok() {   # note_id_ok ID -> 0 for FILE.md or CATEGORY/FILE.md, each part a plain name: "a/../b", "/x" and "a//b" refused
    case $1 in *.md) ;; *) return 1 ;; esac
    case $1 in */*/*) return 1 ;; */*) note_part_ok "${1%%/*}" && note_part_ok "${1#*/}" ;; *) note_part_ok "$1" ;; esac
}
notes_category_clash() {   # notes_category_clash NAME -> 0 unless another category differs from NAME only by case; that one said
    [ -n "$1" ] && [ -d "$NOTES_DIR" ] || return 0
    for _ncd in "$NOTES_DIR"/*/; do _ncd=${_ncd%/}; _ncd=${_ncd##*/}; [ "$_ncd" != "$1" ] || return 0; done
    for _ncd in "$NOTES_DIR"/*/; do _ncd=${_ncd%/}; _ncd=${_ncd##*/}
        [ "$(printf '%s' "$_ncd" | tr '[:upper:]' '[:lower:]')" != "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" ] || { printf '%s' "$_ncd"; return 1; }
    done; return 0
}
note_move() {   # note_move ID CATEGORY -- under notes' lock: the note into CATEGORY (empty: out of one), a new category made private;
    # refused over a note of that name, and when the note is gone; the category it left goes when nothing is left in it
    _nmf=$NOTES_DIR/$1; [ -f "$_nmf" ] && [ ! -L "$_nmf" ] || { echo "$(tl 'no note is called %s now' "$1")"; return 1; }
    _nmd=$NOTES_DIR; [ -z "$2" ] || _nmd=$NOTES_DIR/$2
    [ ! -L "$_nmd" ] || { echo "$(tl '%s is a link, which notes never follow' "$2")"; return 1; }
    [ -d "$_nmd" ] || { [ ! -e "$_nmd" ] && mkdir_private "$_nmd"; } || { echo "$(tl 'could not make the category %s' "$2")"; return 1; }
    _nmt=$_nmd/${1##*/}
    [ ! -e "$_nmt" ] && [ ! -L "$_nmt" ] || { echo "$(tl '%s holds a note of that file name already: nothing moved' "${2:-the notes folder}")"; return 1; }
    ln "$_nmf" "$_nmt" 2>/dev/null && rm -f "$_nmf" || { [ ! -e "$_nmt" ] && mv -n "$_nmf" "$_nmt" && [ ! -e "$_nmf" ]; } || { echo "$(tl 'could not move %s' "${1##*/}")"; return 1; }   # a link then an unlink: never over a file made meanwhile
    case $1 in */*) rmdir "$NOTES_DIR/${1%%/*}" 2>/dev/null || : ;; esac   # an emptied category goes; one holding anything stays
}
notes_colors_file() { printf '%s' "$CONFIG_DIR/notes-colors"; }   # one line a category: N<tab>NAME, N a palette number 1 to 6
notes_color_of() {   # notes_color_of CATEGORY -> its palette number, 1 to 6, empty for none; a line with a name that is no plain name, or no number, is skipped
    [ -f "$(notes_colors_file)" ] || return 0
    while IFS="$TAB" read -r _nco _ncn; do
        case $_nco in [1-6]) ;; *) continue ;; esac
        note_part_ok "$_ncn" && [ "$_ncn" = "$1" ] || continue
        printf '%s' "$_nco"; return 0
    done < "$(notes_colors_file)"
}
notes_color_set() {   # notes_color_set CATEGORY N -- CATEGORY's line written with N (empty: none), the others kept, one write
    note_part_ok "$1" || return 1
    _ncsf=$(notes_colors_file); mkdir_private "${_ncsf%/*}" || return 1
    { [ ! -f "$_ncsf" ] || N=$1 awk -F '\t' '$2 != ENVIRON["N"]' "$_ncsf"; [ -z "$2" ] || printf '%s\t%s\n' "$2" "$1"; } > "$_ncsf.new" && mv -f "$_ncsf.new" "$_ncsf"   # the name from the environment: -v reads a backslash as an escape (red, #225)
}
note_category_rename() {   # note_category_rename NAME TO -- under notes' lock: the folder renamed, its color with it; never onto another
    _ncr=$NOTES_DIR/$1; [ -d "$_ncr" ] && [ ! -L "$_ncr" ] || { echo "$(tl 'no category is called %s now' "$1")"; return 1; }
    if [ "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" = "$(printf '%s' "$2" | tr '[:upper:]' '[:lower:]')" ]; then
        # a change of case alone: through a name of its own, as a disk that ignores case sees the new name as the old (red, #225)
        _ncv=$NOTES_DIR/.rename.$$
        mv -n "$_ncr" "$_ncv" && [ ! -e "$_ncr" ] || { echo "$(tl 'could not rename %s' "$1")"; return 1; }
        # a disk that keeps case can hold both names: the new one there already is taken (red, #225)
        [ ! -e "$NOTES_DIR/$2" ] && [ ! -L "$NOTES_DIR/$2" ] || { mv -n "$_ncv" "$_ncr"; echo "$(tl '%s is taken: nothing renamed' "$2")"; return 1; }
        mv -n "$_ncv" "$NOTES_DIR/$2" && [ ! -e "$_ncv" ] || { [ ! -d "$_ncv" ] || mv -n "$_ncv" "$_ncr"; echo "$(tl 'could not rename %s' "$1")"; return 1; }
    else
        [ ! -e "$NOTES_DIR/$2" ] && [ ! -L "$NOTES_DIR/$2" ] || { echo "$(tl '%s is taken: nothing renamed' "$2")"; return 1; }
        mv -n "$_ncr" "$NOTES_DIR/$2" && [ ! -e "$_ncr" ] || { echo "$(tl 'could not rename %s' "$1")"; return 1; }
    fi
    _ncc=$(notes_color_of "$1"); [ -z "$_ncc" ] || { notes_color_set "$1" '' && notes_color_set "$2" "$_ncc"; } || :
}
notes_color_word() { case $1 in 1) tl red ;; 2) tl green ;; 3) tl yellow ;; 4) tl blue ;; 5) tl magenta ;; 6) tl cyan ;; *) tl 'no color' ;; esac; }   # the palette color's word
notes_color_hex() {   # notes_color_hex N -> the theme's palette color N as #rrggbb, else a plain one
    _nch=$(sed -n "s/^HEX_ANSI_$1=\"\{0,1\}\([0-9a-fA-F]\{6\}\)\"\{0,1\}$/\1/p" "${THEME_ENV:-/nonexistent}" 2>/dev/null | head -1)
    [ -n "$_nch" ] || case $1 in 1) _nch=cc6666 ;; 2) _nch=88aa66 ;; 3) _nch=ccaa55 ;; 4) _nch=6688cc ;; 5) _nch=aa77bb ;; 6) _nch=66aaaa ;; esac
    printf '#%s' "$(printf '%s' "$_nch" | tr 'A-F' 'a-f')"
}
notes_colors_json() {   # -> {"CATEGORY": "#rrggbb"} for every category that has a color
    _ncj='{}'; [ -d "$NOTES_DIR" ] || { printf '%s' "$_ncj"; return 0; }
    [ -s "$(notes_colors_file)" ] || { printf '%s' "$_ncj"; return 0; }   # no color kept: nothing to read
    for _ncd in "$NOTES_DIR"/*/; do [ -d "$_ncd" ] || continue; _ncd=${_ncd%/}; _ncd=${_ncd##*/}; note_part_ok "$_ncd" || continue
        _ncc=$(notes_color_of "$_ncd"); [ -n "$_ncc" ] || continue
        _ncj=$(printf '%s' "$_ncj" | jq -c --arg k "$_ncd" --arg v "$(notes_color_hex "$_ncc")" '. + {($k): $v}')
    done; printf '%s' "$_ncj"
}
notes_with_tags() {   # notes_with_tags LIST [COUNTS] -> each line of LIST as EPOCH<tab>NAME<tab>FILE<tab>|TAGS<tab>CATEGORY: its tags, #words after a
    # space or at a line's start, once each, five at most, read by one awk for the whole list (#a5-notes); |TAGS is never empty, so
    # an empty category, last, cannot close the fields up; with COUNTS, each category's count of notes there as NAME<tab>N, in the same pass
    awk -F '\t' -v OFS='\t' -v counts="${2:-}" '{
        if ($4 != "") per[$4]++
        f = $3; tags = ""; n = 0; split("", seen)
        while ((getline l < f) > 0) {
            s = " " l
            while (n < 5 && match(s, /[[:space:]]#[[:alnum:]_][[:alnum:]_-]*/)) {
                t = substr(s, RSTART + 1, RLENGTH - 1); k = tolower(t)
                if (!(k in seen) && length(tags) + length(t) < 80) { seen[k] = 1; tags = tags (n ? " " : "") t; n++ }
                s = substr(s, RSTART + RLENGTH)
            }
        }
        close(f); print $1, $2, $3, "|" tags, $4 }
        END { if (counts != "") { printf "" > counts; for (c in per) print c, per[c] > counts } }' "$1"
}
note_id_of() { printf '%s' "${1#"$NOTES_DIR"/}"; }   # note_id_of FILE -> its id: FILE.md, or CATEGORY/FILE.md
note_category_of() { case $1 in */*) printf '%s' "${1%%/*}" ;; esac; }   # note_category_of ID -> its category, empty for none
notes_list() { read_once notes.list notes_list_now; }   # -> EPOCH<tab>NAME<tab>FILE<tab>CATEGORY per note, the newest first
notes_list_now() {
    [ -d "$NOTES_DIR" ] || return 0
    { for _f in "$NOTES_DIR"/*.md; do [ -f "$_f" ] && [ ! -L "$_f" ] || continue; printf '%s\t%s\t%s\t\n' "$(mtime_of "$_f")" "$(note_name "$_f")" "$_f"; done
      for _d in "$NOTES_DIR"/*/; do   # a category: a folder, never a link, never a dot folder; another program's Markdown folder shows as one
          _d=${_d%/}; [ -d "$_d" ] && [ ! -L "$_d" ] || continue; note_part_ok "${_d##*/}" || continue
          for _f in "$_d"/*.md; do [ -f "$_f" ] && [ ! -L "$_f" ] || continue; printf '%s\t%s\t%s\t%s\n' "$(mtime_of "$_f")" "$(note_name "$_f")" "$_f" "${_d##*/}"; done
      done; } | sort -t "$TAB" -k1,1nr
}
note_file() {   # note_file ID -> the note's path; a title must name exactly one note
    # Stable filenames need no title scan. Check the file now, even if a
    # previous read cached a list; a missing file never falls back to a title.
    case $1 in
        *.md)
            note_id_ok "$1" || return 1
            case $1 in */*) [ -d "$NOTES_DIR/${1%%/*}" ] && [ ! -L "$NOTES_DIR/${1%%/*}" ] || return 1 ;; esac   # a category is a folder, never a link
            [ -f "$NOTES_DIR/$1" ] && [ ! -L "$NOTES_DIR/$1" ] || return 1
            printf '%s\n' "$NOTES_DIR/$1"; return 0 ;;
    esac
    notes_list | awk -F '\t' -v n="$(panel_lower "$1")" -v id="$1" '
        { f=$3; sub(/^.*\//,"",f); if (f == id) { exact=$3; ne++ }; if (tolower($2) == n) { title=$3; nt++ } }
        END { if (ne == 1) print exact; else if (ne > 1) exit 2;
              else if (id ~ /[.]md$/) exit 1; else if (nt == 1) print title; else if (nt > 1) exit 2; else exit 1 }'
}
note_when() {   # note_when EPOCH -> today 09:12, yesterday, Oct 17, or the year
    _d=$(when_of "$1" %Y%m%d); _now=$(date +%s)
    if [ "$_d" = "$(date +%Y%m%d)" ]; then echo "$(tl 'today %s' "$(when_of "$1" %H:%M)")"
    elif [ "$_d" = "$(when_of "$((_now - 86400))" %Y%m%d)" ]; then echo "$(tl 'yesterday')"
    elif [ "${_d%????}" = "$(date +%Y)" ]; then when_said "$1" '%b %d' | sed 's/ 0/ /'
    else echo "${_d%????}"; fi
}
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
# the terminal editors a note falls back to, in order: micro is the one the families install (PKG_CLI, the brewfile), the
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
    if editor_windowed; then printf "%s '%s'\n" "$_ex" "$1"; else printf '%s\n' "$(term_run "$_ex '$1'")"; fi
}
note_slug() { printf '%s' "$1" | tr 'A-Z' 'a-z' | tr -cs 'a-z0-9' '-' | sed 's/^-*//; s/-*$//' | cut -c1-40; }   # note_slug WORDS -> a file name
note_open_file() {   # note_open_file FILE NAME -> one line; the note opens in the editor
    wm_up || { echo "$(tl "a note opens in the desktop's terminal: %s is the file" "${1#"$HOME"/}")"; return 1; }
    case $1 in *[,\;\'\"]*) echo "$(tl "the file's name holds a comma, a quote or a semicolon, which sway would split: %s" "${1##*/}")"; return 1 ;; esac
    _ed=$(editor_exec "$1") || { editor_none_said; echo; return 1; }
    wm_exec "$_ed" >/dev/null 2>&1 || { echo "$(tl 'could not open %s' "$2")"; return 1; }
    : > "$TMP/opened"; echo "opened $2"
}
notes_act() {   # notes_act new|open|add|find [ARG]
    case $1 in
        new) wm_up && ! editor_pick >/dev/null && { editor_none_said; echo; return 1; }   # no editor: no empty file left behind
            _f=$(note_create '' "$(date +%Y-%m-%d-%H%M%S)") || return 1
            note_open_file "$_f" "a new note" ;;
        open) _f=$(note_file "$2") || { echo "$(tl 'no unique note named %s; select its file in Notes' "$2")"; return 1; }; note_open_file "$_f" "$(note_name "$_f")" ;;
        add) [ -n "$2" ] || { echo "$(tl 'add takes the words of the note')"; return 1; }
            mkdir_private "$NOTES_DIR"
            case $2 in *": "*) _f=$(note_file "${2%%: *}") || {
                    _nf=$?; [ "$_nf" -ne 2 ] || { echo "$(tl 'more than one note has that title; use its filename before the colon')"; return 1; }
                    case ${2%%: *} in *.md) echo "$(tl 'that note file is no longer available')"; return 1 ;; esac
                } ;; *) _f='' ;; esac
            if [ -n "$_f" ]; then
                printf '%s' "${2#*: }" > "$TMP/note.add" || return 1
                note_append "$(note_id_of "$_f")" "$TMP/note.add" >/dev/null || { echo "$(tl 'could not write the note')"; return 1; }
                echo "$(tl 'added to %s: %s' "${2%%: *}" "${2#*: }")"; return 0
            fi
            _s=$(note_slug "$2"); [ -n "$_s" ] || _s=$(date +%Y-%m-%d-%H%M%S)
            _f=$(note_create "$2" "$_s") || { echo "$(tl 'could not write the note')"; return 1; }
            note_effect "$_f" created
            echo "$(tl 'new note: %s' "$2")" ;;
        find) [ -n "$2" ] || { echo "$(tl 'find takes the words to look for')"; return 1; }
            notes_list | while IFS="$TAB" read -r _e _n _f _c; do
                _l=$({ tail -n +2 "$_f" | grep -i -m1 -F -- "$2" || head -1 "$_f" | grep -i -F -- "$2"; } 2>/dev/null | sed 's/^[#*-]*[[:space:]]*//' | scrub_text | cut_chars 120) || continue
                [ -z "$_l" ] || printf '%s\t%s\n' "$_n" "$_l"   # not false at the end: a last note with no match is no failure
            done > "$TMP/notes.found"
            _c=$(grep -c . "$TMP/notes.found" || :)
            if [ "${_c:-0}" -eq 0 ]; then echo "$(tl 'no note says %s' "$2")"
            else _w='notes say'; [ "$_c" != 1 ] || _w='note says'; IFS="$TAB" read -r _n _l < "$TMP/notes.found"; echo "$_c $_w $2 $PANEL_SEP $_n: $_l"; fi ;;
        *) echo "$(tl '%s is not something notes does' "$1")"; return 1 ;;
    esac
}
note_create() (   # TITLE SLUG -- publish a complete new file without replacing any existing name; in NOTES_CATEGORY when set (#a5-notes)
    mkdir_private "$NOTES_DIR" || exit 1
    _ncd=$NOTES_DIR
    if [ -n "${NOTES_CATEGORY:-}" ]; then   # a category: a plain name, never a link, made when new
        note_part_ok "$NOTES_CATEGORY" || exit 1
        _ncd=$NOTES_DIR/$NOTES_CATEGORY; [ ! -L "$_ncd" ] || exit 1
        [ -d "$_ncd" ] || mkdir_private "$_ncd" || exit 1
    fi
    umask 077
    _nct=$(mktemp "$_ncd/.new.XXXXXX") || exit 1
    trap 'rm -f "$_nct"' EXIT
    printf '# %s\n' "$1" > "$_nct" || exit 1
    _ncf=$_ncd/$2.md; _ncn=2
    while ! ln "$_nct" "$_ncf" 2>/dev/null; do
        [ -e "$_ncf" ] || [ -L "$_ncf" ] || exit 1
        _ncf=$_ncd/$2-$_ncn.md; _ncn=$((_ncn + 1))
    done
    printf '%s\n' "$_ncf"
)
note_says() {   # note_says FILE WORDS -> 0 when the note holds every word, in any case
    printf '%s\n' "$2" | tr -s '[:space:]' '\n' | while IFS= read -r _nw; do
        [ -z "$_nw" ] || grep -qiF -- "$_nw" "$1" 2>/dev/null || exit 1
    done
}
note_effect() {   # note_effect FILE OPERATION -- the effect record for the provider
    [ -n "${PROVIDE_EFFECT:-}" ] || return 0
    jq -cn --arg id "$(note_id_of "$1")" --arg title "$(note_name "$1")" --arg operation "$2" \
        '{kind: "note", id: $id, title: $title, operation: $operation}' > "$TMP/action.effect"
}
note_append() {   # FILENAME PAYLOAD -- preserve the exact payload, commit it whole
    _nap=$(note_file "$1") || { echo "$(tl 'select an existing note by its exact filename')"; return 1; }
    [ "$(note_id_of "$_nap")" = "$1" ] || return 1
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
note_retitle() {   # FILE TITLE [EXPECTED-TITLE] -- rename and guarded undo share this operation
    locked "$NOTES_DIR/.edit.lock" notes 5 note_edit "$1" note_retitle_lines "$2" "${3:-}"
}
note_retitle_lines() {
    if [ -n "${3:-}" ]; then
        _nro=$(awk 'NF {sub(/^#+[ \t]*/, ""); print; exit}' "$1")
        [ "$_nro" = "$3" ] || { echo "$(tl 'the note title changed since this receipt')" >&2; return 1; }
    fi
    T=$2 awk 'BEGIN { t = ENVIRON["T"] } !done && NF { if (match($0, /^#+[ \t]*/)) print substr($0, 1, RLENGTH) t; else print t; done = 1; next } { print } END { if (!done) print "# " t }' "$1"
}

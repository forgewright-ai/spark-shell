# shellcheck extended-analysis=false
# --- the files provider: the rows, the trash, opening, the calls
# reads: LANG_POINT FILES_RECENT_DAYS FILES_RECENT_MAX FILES_SHOW_LINES FILES_SHOW_MAX FILES_THUMB_DIR OS PANEL_SEP PICTURES_APP REPO SCRUB_AWK SCRUB_JQ TAB TMP US
files_home_state() {   # -> "11 items in ~": what your home holds at its top, one read of the folder, for home's line
    _fhn=0; for _fhe in "$(files_home_root)"/*; do { [ -e "$_fhe" ] || [ -L "$_fhe" ]; } || continue; _fhn=$((_fhn + 1)); done
    case $_fhn in 0) tl 'nothing in ~ yet' ;; 1) tl '1 item in ~' ;; *) tl '%s items in ~' "$_fhn" ;; esac; echo
}
provide_files_rows() {   # provide_files_rows [URI] -> the rows the uri names: the roots', a folder's, the trash's, a search's; false when it names no folder files_ok allows
    _fu=${1:-spark-shell://files/rows}; _fhere=''; _fmtime=''; _fst=''; FILES_N=0; FILES_B=0; FILES_D=0
    [ ! -d "$FILES_THUMB_DIR" ] || rm -rf "$FILES_THUMB_DIR"   # an old cache, removed
    _ffm=''; ! files_manager_ok || _ffm=1   # browse and reveal only where a system file manager is configured
    echo '[]' > "$TMP/jobs.rows"; echo '[]' > "$TMP/jobs.told"
    case $_fu in
        spark-shell://files/rows)
            files_roots | while IFS= read -r _fr; do [ -n "$_fr" ] && printf 'files:root:%s\037opens\037%s\037%s\037\037\037\037\037\037root\037\n' "$(files_b64 "$_fr")" "$(files_home "$_fr" | scrub_text)" "$(files_uri "$_fr")"; done > "$TMP/files.rows"
            _ft='files'; _fst=$(files_home_state) ;;   # what home's line says of it, read again with the rows: a new file, a language chosen
        spark-shell://files/rows/trash)   # the trash, opened as a folder
            files_trash_rows > "$TMP/files.rows"; _ft='trash' ;;
        spark-shell://files/rows/recent)   # the recent files, newest first, each with its folder: rows a selection takes (#a4-recent-folder)
            files_recent > "$TMP/files.rows"; _ft='recent'
            [ -s "$TMP/files.rows" ] || printf 'files:total\037blank\037%s\037\037\037\037\037\037\037total\037\n' "$(tl 'nothing recent yet')" > "$TMP/files.rows" ;;
        spark-shell://files/rows/find/?*|spark-shell://files/rows/say/?*|spark-shell://files/rows/match/?*)
            _fk=${_fu#spark-shell://files/rows/}; _fk=${_fk%%/*}; _fw=$(files_unb64 "${_fu##*/}") || return 1
            files_search "$_fk" "$_fw" > "$TMP/files.rows" || return 1
            _ft="$_fk $(printf '%s' "$_fw" | scrub_text)" ;;
        *)
            _fq=${_fu#spark-shell://files/rows/}; _ffrom=0   # a page of a large folder: ?from=N
            case $_fq in *'?from='*) _ffrom=${_fq##*'?from='}; _fq=${_fq%%'?'*}; case $_ffrom in ''|*[!0-9]*) return 1 ;; esac ;; esac
            _fp=$(files_unb64 "$_fq") && _fp=$(files_ok "$_fp" dir) || return 1
            _ft=$(files_home "$_fp" | scrub_text); _fhere=$_fp; _fg=''; : > "$TMP/files.rows"; _fst=$(files_order_words "$(files_order "$_fp")")
            if [ "$_ffrom" = 0 ]; then FILES_JOB_FOLDER=$_fp; files_job_rows > "$TMP/jobs.rows"; [ -z "${PROVIDE_TOLD:-}" ] || files_job_told_in > "$TMP/jobs.told"; fi
            files_is_root "$_fp" || printf 'files:up\037opens\037..\037%s\037\037\037\037\037\037up\037\n' "$(files_uri "$(dirname "$_fp")")" >> "$TMP/files.rows"
            # your home's recent files: one row, first among its folders, opening them (#a4-recent-folder)
            [ "$_fp" != "$(files_home_root)" ] || [ "$_ffrom" != 0 ] || printf 'files:recent\037opens\037%s\037spark-shell://files/rows/recent\037\037%s\037\037\037\037recentdir\037\n' "$(tl recent)" "$(files_recent_count)" >> "$TMP/files.rows"
            # Sample before enumeration so a change during the listing still triggers a refresh.
            # Keep nanoseconds as text through jq. A missing timestamp never blocks the listing.
            _fmtime=$(python3 -I -c 'import os, sys; print(os.stat(sys.argv[1]).st_mtime_ns)' "$_fp" 2>/dev/null) || _fmtime=''
            files_list "$_fp" "$_fg" "$_ffrom" >> "$TMP/files.rows"
            [ "${FILES_LEFT:-0}" -eq 0 ] || printf 'files:more\037opens\037the next page\037%s?from=%s\037\037%s more\037\037%s\037\037more\037\n' "$(files_uri "$_fp")" "$FILES_NEXT" "$(files_num "$FILES_LEFT")" "$_fg" >> "$TMP/files.rows"
            [ "$_fp" != "$(files_home_root)" ] || [ "$_ffrom" != 0 ] || printf 'files:trash\037opens\037%s\037spark-shell://files/rows/trash\037\037%s\037\037%s\037\037trashdir\037\n' "$(tl trash)" "$(files_trash_count)" "$_fg" >> "$TMP/files.rows"   # the trash's row
            [ "$_fp" != "$(files_home_root)" ] || files_drives | while IFS="$TAB" read -r _fdn _fdm _fdf; do printf 'files:drive:%s\037opens\037%s\037%s\037\037%s\037\037drives\037\037drive\037\n' "$(files_b64 "$_fdm")" "$(printf '%s' "$_fdn" | scrub_text)" "$(files_uri "$_fdm")" "$_fdf"; done >> "$TMP/files.rows"
            # this folder's own row at the end
            _fw=''
            if [ "$FILES_D" -gt 0 ]; then
                _fx=$(tln "$FILES_D" '%s folder' '%s folders')
                _fw="$(files_num "$FILES_D")${_fx#"$FILES_D"}"
            fi
            if [ "$FILES_N" -gt 0 ]; then
                _fx=$(tln "$FILES_N" '%s file' '%s files')
                _fw="${_fw:+$_fw $PANEL_SEP }$(files_num "$FILES_N")${_fx#"$FILES_N"} $PANEL_SEP $(files_size "$FILES_B")"
            fi
            printf 'files:here\037opens\037%s %s %s\037\037%s\037\037\037\037\037here\037\n' "$(tl 'this folder')" "$PANEL_SEP" "${_fw:-$(tl empty)}" "$_fp" >> "$TMP/files.rows" ;;
    esac
    # a package or program file in a folder (never search, a match or recent): Enter is files_install, a person's step
    # that says install for a package of this system while the switch is on, and open where the fix opens (src/install.sh)
    _fin=''; [ -z "$_fhere" ] || _fin="$(install_said x.deb) $(install_said x.rpm)"
    jq -Rn --arg t "$_ft" --arg here "$_fhere" --arg mtime "$_fmtime" --arg fm "$_ffm" --arg st "${_fst:-}" --arg ax "$(files_archive_suffixes)" --arg inst "$_fin" --slurpfile jobs "$TMP/jobs.rows" --slurpfile told "$TMP/jobs.told" '
        def steps: (if $fm != "" then [{name: "files_reveal", said: "reveal in the system file manager"}] else [] end) + [{name: "files_rename", ask: ["name"], said: "rename"},
            {name: "files_move", pick: "to", said: "move to a folder"}, {name: "files_copy", pick: "to", said: "copy to a folder"}, {name: "files_trash", said: "trash"}];
        def opens: [{name: "files_app", said: "open in app"}, {name: "files_preview", said: "view"}, {name: "files_attach", said: "attach"}];
        # the steps once a list, by kind: a row of a kind takes them with its own path, so a page of a thousand stays small.
        # An archive this computer can read extracts on Enter (v0.194) and has no compress
        {file: {tool: {name: "files_open", said: "open"}, more: (opens + steps + [{name: "files_compress", said: "compress"}])},
         archive: {tool: {name: "files_extract", said: "extract"}, more: (opens + steps)},
         dir: ({more: ((if $fm != "" then [{name: "files_app", said: "open in app"}] else [] end) + steps + [{name: "files_compress", said: "compress"}])} + (if $fm != "" then {tool: {name: "files_browse", said: "open in the system file manager"}} else {} end)),
         trashed: {tool: {name: "files_restore", said: "restore"}, more: [{name: "files_purge", said: "delete for good"}]}} as $kinds
        | ($ax | split(" ") | map(select(. != ""))) as $axs |
        [inputs | split("\u001f") | {id: .[0], sign: .[1], text: .[2], children: (if .[3] == "" then null else .[3] end), path: .[4], c1: .[5], c2: .[6], group: (if .[7] == "" then null else .[7] end), c3: .[8], kind: .[9], preview: .[10], kw: .[11], stamp: .[12]}
            | (.path | ascii_downcase) as $lp | if .kind == "file" and any($axs[]; . as $s | $lp | endswith($s)) then .kind = "archive" else . end
            | {path: .path} as $a
            | ($inst | split(" ")) as $in
            | (if .kind != "file" or $here == "" then null
               elif ($lp | endswith(".deb")) and $in[0] == "install" or ($lp | endswith(".rpm")) and $in[1] == "install" then {name: "files_install", arguments: $a, said: "install"}
               elif ($lp | test("[.](deb|rpm|xbps|run|appimage|jar|desktop|exe|msi|bat)$")) then {name: "files_install", arguments: $a, said: "open"} else null end) as $own   # its own tool carries its path: home fills a path only into the tool of a kind
            | {id, sign, text: (.text | '"$SCRUB_JQ"'), children, group, tool: $own, columns: ([.c1, .c2, .c3] | if (.[2] // "") != "" and (.[0] // "") != "" then map((. // "") | '"$SCRUB_JQ"') else map(select(. != null and . != "") | '"$SCRUB_JQ"') end),   # a folder found keeps its empty date column, its folder under the folders of the files found
               wide: (if (.kind == "file" or .kind == "archive" or .kind == "dir") and (.kw // "") != "" then ([.kw, .c1, .stamp, .c3] | map((. // "") | '"$SCRUB_JQ"'))
                      elif .kind == "trashdir" or .kind == "recentdir" or .kind == "drive" then (["", .c1, "", ""] | map((. // "") | '"$SCRUB_JQ"')) else null end),
               page: (if .kind == "file" or .kind == "archive" then "spark-shell://files/preview/" + (.id | ltrimstr("files:file:")) elif .kind == "dir" then "spark-shell://files/preview/" + (.id | ltrimstr("files:dir:")) else null end),
               kind: (if .kind == "file" or .kind == "archive" or .kind == "dir" or .kind == "trashed" then .kind else null end), args: (if .kind == "file" or .kind == "archive" or .kind == "dir" then $a elif .kind == "trashed" then $a + {item: .kw} else null end),
               more: (if .kind == "here" then [{name: "files_new_folder", arguments: $a, ask: ["name"], said: "new folder"}, {name: "files_new_text", arguments: $a, ask: ["name"], said: "new file"}]
                          + (if $fm != "" then [{name: "files_browse", arguments: $a, said: "open in the system file manager"}] else [] end)
                      elif .kind == "trash-here" then [{name: "files_empty", arguments: {}, said: "empty the trash"}] else null end),
               preview: (if .preview != "" then .preview else null end),
               object: (if .kind == "file" or .kind == "archive" or .kind == "dir" or .kind == "link" or .kind == "trashed" then true else null end)}   # a file or a folder: a click lights it (the click rule); a place, a job, this folder act on one
              | with_entries(select(.value != null))] as $rows0
        | (if ($rows0[0].id // "") == "files:up" then [$rows0[0]] + $jobs[0] + $rows0[1:] else $jobs[0] + $rows0 end) as $rows
        | {title: $t, kinds: $kinds, rows: $rows, short: [$rows[] | select(.id | startswith("files:root:")) | .id]} + (if $here == "" then {} else {here: $here} end)
          + (if $mtime == "" then {} else {mtime_ns: $mtime} end)
          + (if $st == "" then {} else {state: $st} end) + (if ($told[0] | length) > 0 then {told: $told[0][0]} else {} end)' "$TMP/files.rows"
}
files_urlenc() { printf '%s' "$1" | od -An -tx1 -v | tr -s ' \n' ' ' | awk '{ o = ""; for (i = 1; i <= NF; i++) { h = tolower($i); d = (index("0123456789abcdef", substr(h, 1, 1)) - 1) * 16 + index("0123456789abcdef", substr(h, 2, 1)) - 1; if ((d >= 48 && d <= 57) || (d >= 65 && d <= 90) || (d >= 97 && d <= 122) || d == 45 || d == 46 || d == 95 || d == 126 || d == 47) o = o sprintf("%c", d); else o = o "%" toupper(h) } printf "%s", o }'; }   # files_urlenc PATH -> the path as a.trashinfo writes it (RFC 2396: the unreserved and the slash as they are, every other byte %XX)
files_urldec() {   # files_urldec TEXT -> the path a .trashinfo holds: its %XX bytes back, through octal escapes (awk's %c is a character, not a byte, under gawk); a backslash of its own is one too
    printf '%s' "$1" | awk 'function hex(i) { return index("0123456789abcdef", tolower(substr(s, i, 1))) - 1 }
        { o = ""; s = $0
          while (match(s, /%[0-9A-Fa-f][0-9A-Fa-f]|\\/)) { o = o substr(s, 1, RSTART - 1) "\\0" (RLENGTH == 1 ? "134" : sprintf("%03o", hex(RSTART + 1) * 16 + hex(RSTART + 2))); s = substr(s, RSTART + RLENGTH) }
          printf "%s", o s }' | { IFS= read -r _fud || :; printf '%b' "$_fud"; }
}
files_trash_safe() {   # files_trash_safe DIR -> true when DIR is a folder of yours alone: no link, yours, no write for the others
    [ ! -L "$1" ] && [ -d "$1" ] && [ -O "$1" ] && [ -z "$(find "$1" -prune -perm -002 2>/dev/null)" ]
}
# The trash is used only when it is yours (#27): a trash that came with a drive, its files a link to a folder outside,
# once sent "delete for good" to that folder. Its top, its files and its info are each made one at a time, never
# through a link, and checked; what is then moved or deleted is named from inside the checked folder (files_trash_in)
files_trash_dir() {   # files_trash_dir PATH -> the spec's trash for PATH: XDG_DATA_HOME/Trash under your home, .Trash-UID at a drive's top; false when it cannot be made or is not yours alone
    _ftr=$(files_root_of "$1") || return 1
    if [ "$_ftr" = "$(files_home_root)" ]; then
        _ftd=${XDG_DATA_HOME:-$HOME/.local/share}/Trash
        mkdir -p "${_ftd%/*}" 2>/dev/null || return 1
    else
        _ftd=$_ftr/.Trash-$(id -u)
    fi
    for _ftc in "$_ftd" "$_ftd/files" "$_ftd/info"; do
        [ ! -L "$_ftc" ] || return 1
        [ -d "$_ftc" ] || (umask 077 && mkdir "$_ftc") 2>/dev/null || return 1
        files_trash_safe "$_ftc" || return 1
    done
    printf '%s\n' "$_ftd"
}
files_trash_in() {   # files_trash_in files|info -- the shell stands in that folder of the trash $_ftd, the checked one, or false. For a subshell: a path changed after the check leads nowhere else, and what the folder holds is named ./NAME
    _fti=$(cd -P -- "${_ftd%/*}" 2>/dev/null && pwd -P) || return 1
    cd -P -- "$_ftd/$1" 2>/dev/null && [ "$(pwd -P)" = "${_fti%/}/${_ftd##*/}/$1" ] && files_trash_safe .
}
files_trash() {   # files_trash PATH [exact] -> choose the item ourselves for replace: gio does not return its name
    _ftn=''; rm -f "$TMP/trash.item"
    _ftd=$(files_trash_dir "$1") || { echo "$(tl 'no trash can be made for %s' "${1##*/}")"; return 1; }
    if [ "${2:-}" != exact ] && [ -z "${SPARK_SHELL_NO_GIO:-}" ] && command -v gio >/dev/null 2>&1; then
        gio trash -- "$1" >/dev/null 2>&1 || { echo "$(tl 'could not trash %s' "${1##*/}")"; return 1; }
    else
        # The item and its .trashinfo must both fit, even after numbering a collision.
        # The original name, including every byte of a long one, stays in Path below.
        _ftn=${1##*/}; _ftk=1
        while :; do
            files_name_ok "$_ftn.trashinfo" || _ftn="file-$$-$_ftk"
            [ -e "$_ftd/files/$_ftn" ] || [ -L "$_ftd/files/$_ftn" ] || [ -e "$_ftd/info/$_ftn.trashinfo" ] || [ -L "$_ftd/info/$_ftn.trashinfo" ] || break
            _ftk=$((_ftk + 1)); _ftn="${1##*/}.$_ftk"
        done
        _ftp=$1; [ "$_ftd" = "${XDG_DATA_HOME:-$HOME/.local/share}/Trash" ] || _ftp=${1#"${_ftd%/.Trash-*}"/}   # on a drive the spec keeps the path from the drive's top
        ( files_trash_in info && printf '[Trash Info]\nPath=%s\nDeletionDate=%s\n' "$(files_urlenc "$_ftp")" "$(date +%Y-%m-%dT%H:%M:%S)" > "./$_ftn.trashinfo" ) && ( files_trash_in files && mv -- "$1" "./$_ftn" ) \
            || { ( files_trash_in info && rm -f -- "./$_ftn.trashinfo" ) 2>/dev/null || :; echo "$(tl 'could not trash %s' "${1##*/}")"; return 1; }
    fi
    [ ! -e "$1" ] && [ ! -L "$1" ] || { echo "$(tl 'could not confirm the trash operation')"; return 1; }
    _ftn=$(files_trashed "$1" "${_ftn:-}")
    [ -n "$_ftn" ] || { echo "$(tl 'the file was moved, but its trash entry could not be confirmed')"; return 1; }
    printf '%s\n' "$_ftn" > "$TMP/trash.item" || return 1
    echo "$(tl '%s is in the trash' "${1##*/}")"
}
files_trash_holds() {   # files_trash_holds RECORD PATH -> true when RECORD (NAME.trashinfo) is the trash's own, with its file, and says PATH
    _frp=$(files_urldec "$(sed -n 's/^Path=//p' "$_ftd/info/$1" 2>/dev/null | head -1)")
    case $_frp in /*) ;; *) _frp=${_ftd%/.Trash-*}/$_frp ;; esac
    [ "$_frp" = "$2" ] && { [ -e "$_ftd/files/${1%.trashinfo}" ] || [ -L "$_ftd/files/${1%.trashinfo}" ]; }
}
files_trashed() {   # files_trashed PATH [ITEM] -> the name under files/ the trash holds from PATH: ITEM when it is one, else the newest; nothing when none
    if [ -n "${2:-}" ]; then
        case $2 in .|..|*/*) return 0 ;; esac
        if files_trash_holds "$2.trashinfo" "$1"; then printf '%s\n' "$2"; fi
        return 0
    fi
    ls -t "$_ftd/info" 2>/dev/null | while IFS= read -r _fri; do
        case $_fri in *.trashinfo) ;; *) continue ;; esac
        files_trash_holds "$_fri" "$1" || continue
        printf '%s\n' "${_fri%.trashinfo}"; break
    done
}
files_restore() {   # files_restore PATH [ITEM] -> one line: ITEM, else the newest file the trash holds from PATH, put back where it was
    _ftd=$(files_trash_dir "$1") || { echo "$(tl 'no trash holds %s' "${1##*/}")"; return 1; }
    [ ! -e "$1" ] && [ ! -L "$1" ] || { echo "$(tl '%s already exists' "${1##*/}")"; return 1; }
    _frn=$(files_trashed "$1" "${2:-}"); [ -n "$_frn" ] || { echo "$(tl 'the trash holds nothing from %s' "${1##*/}")"; return 2; }
    ( files_trash_in files && mv -- "./$_frn" "$1" ) || { echo "$(tl 'could not bring %s back' "${1##*/}")"; return 1; }
    ( files_trash_in info && rm -f -- "./$_frn.trashinfo" ) || :
    echo "$(tl '%s is back' "${1##*/}")"
}
files_purge() {   # files_purge PATH [ITEM] -> one line: ITEM, else the newest file the trash holds from PATH, deleted for good, its record with it
    _ftd=$(files_trash_dir "$1") || { echo "$(tl 'no trash holds %s' "${1##*/}")"; return 1; }
    _frn=$(files_trashed "$1" "${2:-}"); [ -n "$_frn" ] || { echo "$(tl 'the trash holds nothing from %s' "${1##*/}")"; return 2; }
    ( files_trash_in files && rm -rf -- "./$_frn" ) && ( files_trash_in info && rm -f -- "./$_frn.trashinfo" ) || { echo "$(tl 'could not delete %s' "${1##*/}")"; return 1; }
    echo "$(tl '%s is deleted for good' "${1##*/}")"
}
files_empty() {   # -> one line: your home's trash emptied; a drive's own stays
    _ftd=${XDG_DATA_HOME:-$HOME/.local/share}/Trash
    _fen=$(find "$_ftd/files" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l | tr -d ' ')
    [ "${_fen:-0}" -gt 0 ] || { echo "$(tl 'the trash is empty already')"; return 0; }
    ( files_trash_safe "$_ftd" && files_trash_in files && find . -mindepth 1 -maxdepth 1 -exec rm -rf -- {} + ) 2>/dev/null || { echo "$(tl 'could not empty the trash')"; return 1; }
    [ ! -e "$_ftd/info" ] && [ ! -L "$_ftd/info" ] || ( files_trash_in info && find . -mindepth 1 -maxdepth 1 -exec rm -rf -- {} + ) 2>/dev/null || { echo "$(tl 'could not empty the trash')"; return 1; }
    rm -f -- "$_ftd/directorysizes"
    echo "$(tl 'the trash is empty: %s deleted for good' "$(files_num "$_fen")")"
}
files_recent_count() {   # -> how many recent files your home holds, in words: 0 files, 1 file, 8 files
    # The badge needs only the capped count. Leave stat, sorting and row formatting until Recent opens.
    _frk=$(files_walk "$(files_home_root)" f -mtime "-$FILES_RECENT_DAYS" 2>/dev/null | head -n "$FILES_RECENT_MAX" | grep -c . || :)
    tln "${_frk:-0}" '%s file' '%s files' | sed "s/^${_frk:-0}/$(files_num "${_frk:-0}")/"; echo   # in the language (group six: "7 files" in pt_BR)
}
files_trash_count() {   # -> the things in your home's trash, in words: 2 files, empty
    _ftc=$(find "${XDG_DATA_HOME:-$HOME/.local/share}/Trash/files" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l | tr -d ' ')
    case $_ftc in 0|'') tl empty; echo ;; *) tln "$_ftc" '%s item' '%s items' | sed "s/^$_ftc/$(files_num "$_ftc")/"; echo ;; esac
}
files_trash_rows() {   # -> the rows of your home's trash, the newest first, then the trash's own row
    _ftd=${XDG_DATA_HOME:-$HOME/.local/share}/Trash
    find "$_ftd/info" -mindepth 1 -maxdepth 1 -name '*.trashinfo' -print0 2>/dev/null | files_nul > "$TMP/trash.infos"
    # each record: when, its name under files/, the path it had
    xargs -0 awk -F= '/^Path=/ && !p[FILENAME] { p[FILENAME] = substr($0, 6) } /^DeletionDate=/ && !d[FILENAME] { d[FILENAME] = substr($0, 14) }
        END { for (f in p) { n = f; sub(/.*\//, "", n); sub(/\.trashinfo$/, "", n); print d[f] "\t" n "\t" p[f] } }' 2>/dev/null < "$TMP/trash.infos" | sort -t "$TAB" -k1,1r -k2,2 > "$TMP/trash.list"
    lang_names   # the month names the rows say
    cut -f2 "$TMP/trash.list" | while IFS= read -r _ftn; do printf '%s/files/%s\0' "$_ftd" "$_ftn"; done | files_stats > "$TMP/trash.stats"
    LC_ALL=C awk -F '\t' -v dp="${LANG_POINT:-.}" -v us="$US" -v sep="$PANEL_SEP" -v home="$(files_home_root)" -v stats="$TMP/trash.stats" -v sum="$TMP/files.sum" \
        -v M="$LANG_MON" -v today="$(date +%Y%m%d)" -v yday="$(date -d "@$(( $(date +%s) - 86400 ))" +%Y%m%d 2>/dev/null || date -r "$(( $(date +%s) - 86400 ))" +%Y%m%d)" -v year="$(date +%Y)" '
        function hex(c) { return index("0123456789abcdef", tolower(c)) - 1 }
        function dec(s,   r, i) { r = ""; for (i = 1; i <= length(s); i++) if (substr(s, i, 1) == "%" && i + 2 <= length(s)) { r = r sprintf("%c", hex(substr(s, i + 1, 1)) * 16 + hex(substr(s, i + 2, 1))); i += 2 } else r = r substr(s, i, 1); return r }
        '"$SCRUB_AWK"'
        function size(n) { if (n < 1024) return sprintf("%d B", n); if (n < 1048576) return sprintf("%d KB", n / 1024); if (n < 1073741824) return pt(sprintf("%.1f MB", n / 1048576)); return pt(sprintf("%.1f GB", n / 1073741824)) }
        function pt(s) { sub(/\./, dp, s); return s }   # the decimal mark of the language
        function when(d) { if (d == today) return "today"; if (d == yday) return "yesterday"; if (substr(d, 1, 4) == year) return substr(d, 7, 2) " " mon[substr(d, 5, 2) + 0]; return substr(d, 1, 4) }
        BEGIN {
            split(tolower(M), mon, " ")   # months lower case, as every word of a row (group six)
            while ((getline l < stats) > 0) { split(l, sf, us); q = substr(l, length(sf[1] sf[2] sf[3] sf[4] sf[5]) + 6); k = q; sub(/.*\//, "", k); t[k] = tolower(sf[1]); z[k] = sf[2] }
        }
        {
            if (!($2 in t)) next   # a record with nothing under files/: not listed
            p = dec($3); if (p !~ /^\//) next; if (p ~ /[\001-\037\177]/ || $2 ~ /[\001-\037\177]/) next
            name = p; sub(/.*\//, "", name); d = p; sub(/\/[^\/]*$/, "", d); f = d; sub(/.*\//, "", f); if (d == home) f = "~"
            day = substr($1, 1, 4) substr($1, 6, 2) substr($1, 9, 2)
            n++; if (t[$2] !~ /^dir/) b += z[$2]
            print "files:trashed:" clean($2) us "blank" us clean(name) us "" us p us (t[$2] ~ /^dir/ ? "folder" : size(z[$2])) us when(day) us "" us clean(f) us "trashed" us "" us $2
        }
        END { printf "%d 0 %.0f\n", n, b > sum }' "$TMP/trash.list"
    read -r _ftn _ftx _ftb < "$TMP/files.sum"
    _ftw=$(tl "nothing in it"); [ "$_ftn" -eq 0 ] || _ftw="$(tln "$_ftn" '%s item' '%s items' | sed "s/^$_ftn/$(files_num "$_ftn")/") $PANEL_SEP $(files_size "$_ftb")"
    printf 'files:here\037opens\037%s %s %s\037\037\037\037\037\037\037trash-here\037\n' "$(tl 'the trash')" "$PANEL_SEP" "$_ftw"
}
files_version() {   # files_version PATH [ITEM] -- a replace binds both trees to the same undo receipt
    if [ -n "${2:-}" ]; then
        _ftd=$(files_trash_dir "$1") || return 1
        [ "$(files_trashed "$1" "$2")" = "$2" ] || return 1
        set -- "$1" "$_ftd/files/$2"
    else
        set -- "$1"
    fi
    python3 -I "$REPO/lib/file_state.py" "$@"
}
files_undo_replace() {   # ID [MOVED-BACK-PATH] -- the original returns only after the replacement has made way
    if _fo=$(files_restore "$_ff" "$_freplaced"); then
        files_result "$1" "$_fo"
    else
        # If still free, put the replacement back. The original remains in its own Trash entry.
        if [ -n "${2:-}" ]; then
            [ -e "$_ff" ] || [ -L "$_ff" ] || mv -n "$2" "$_ff" 2>/dev/null || :
        elif _fback=$(cat "$TMP/trash.item") && [ -n "$_fback" ]; then
            files_restore "$_ff" "$_fback" >/dev/null 2>&1 || :
        fi
        provide_refuse "$1" "$(tl files): $_fo"
    fi
}
files_unreplace() { [ -z "$_fprior" ] || files_restore "$_fone" "$_fprior" >/dev/null 2>&1 || :; }   # a replace whose move or copy failed: the one there comes back from the trash
files_call_sort() {   # files_call_sort ID TOOL ARGUMENTS -- the folder's order kept, said as the location line says it; the list read again in it
    _fsp=$(printf '%s' "$3" | jq -r '.path // ""'); _fsb=$(printf '%s' "$3" | jq -r '.by // ""')
    case $_fsb in name|kind|date|size) ;; *) provide_refuse "$1" "files: sort by name, kind, date or size"; return 0 ;; esac
    _fsf=$(files_ok "$_fsp" dir) || { provide_refuse "$1" "files: that is not a folder in the folders given"; return 0; }
    files_result "$1" "$(files_order_words "$(files_order_set "$_fsf" "$_fsb")")"
}
files_result() {   # files_result ID RECEIPT [UNDO-TOOL UNDO-ARGS-JSON] [open=URI|lit=ROW-ID|view=PATH] [REPLACED-ITEM] -- a step's result: the receipt, its undo, the uri to open or the row to light
    _fr=$(jq -cn --arg r "$2" '{receipt: $r}')
    case ${3:-} in files_restore)
        _fvi=$(cat "$TMP/trash.item" 2>/dev/null)
        [ -n "$_fvi" ] || { provide_refuse "$1" "$(tl 'the change completed, but its trash entry could not be confirmed')" unconfirmed; return; }
        set -- "$1" "$2" "$3" "$(printf '%s' "$4" | jq -c --arg item "$_fvi" '. + {item:$item}')" "${5:-}" ;;
    esac
    case ${3:-} in files_rename|files_move|files_trash)
        _fvp=$(printf '%s' "$4" | jq -r .path)
        _fvs=$(files_version "$_fvp" "${6:-}") || { provide_refuse "$1" "$(tl 'the change completed, but its undo target could not be confirmed')" unconfirmed; return; }
        set -- "$1" "$2" "$3" "$(printf '%s' "$4" | jq -c --arg v "$_fvs" --arg r "${6:-}" '. + {expected:$v} + (if $r == "" then {} else {replaced:$r} end)')" "${5:-}" ;;
    esac
    [ -z "${3:-}" ] || _fr=$(printf '%s' "$_fr" | jq -c --arg n "$3" --argjson a "$4" '. + {undo: {name: $n, arguments: $a}}')
    case ${5:-} in
        open=*) _fr=$(printf '%s' "$_fr" | jq -c --arg u "${5#open=}" '. + {open: $u}') ;;
        lit=files:?*) _fr=$(printf '%s' "$_fr" | jq -c --arg l "${5#lit=}" '. + {lit: $l}') ;;   # the row of what was made, lit once the folder is read again (v0.194)
        view=/?*) _fr=$(printf '%s' "$_fr" | jq -c --arg v "${5#view=}" '. + {view: $v}') ;;   # what was made, in home's view
    esac
    rpc_result "$1" "$(printf '%s' "$_fr" | jq -c '{content: [{type: "text", text: tojson}], structuredContent: ., isError: false}')"
    [ -z "$SUBSCRIBED" ] || rpc_note notifications/resources/updated "{\"uri\":\"spark-shell://${sec:-files}/rows\"}"
}
files_opened() {   # files_opened ID BEFORE RECEIPT-FILE -- opened, so the dialog closes; a short wait for a new window so a fresh app takes the focus (a browser open already shows none)
    if wm_session; then
        _ow=0; while [ "$(layout_windows_all)" -le "$2" ] && [ "$_ow" -lt 4 ]; do sleep 0.25; _ow=$((_ow + 1)); done
        rpc_result "$1" "$(jq -cn '{opened: true} | {content: [{type: "text", text: tojson}], structuredContent: ., isError: false}')"
    else rpc_result "$1" "$(jq -c '{content: [{type: "text", text: tojson}], structuredContent: ., isError: false}' "$3")"; fi
}
files_view_ours() {   # files_view_ours PATH -> 0 when the system's app for this picture is home's own view (spark-shell-pictures.desktop): xdg-open would start a home that closes this one
    [ "$OS" != Darwin ] && [ "$(files_kind "$1")" = picture ] && command -v xdg-mime >/dev/null 2>&1 || return 1
    _fvm=$(xdg-mime query filetype "$1" 2>/dev/null) && [ "$(xdg-mime query default "$_fvm" 2>/dev/null)" = "$PICTURES_APP" ]
}
files_view_here() { rpc_result "$1" "$(jq -cn --arg p "$2" --arg r "$(tl '%s shown here' "$(printf '%s' "${2##*/}" | scrub_text)")" '{view: $p, receipt: $r} | {content: [{type: "text", text: tojson}], structuredContent: ., isError: false}')"; }   # files_view_here ID PATH -- the dialog shows the file in its view
files_manager_ok() { [ "$OS" = Darwin ] || { command -v xdg-open >/dev/null 2>&1 && [ -n "$(xdg-mime query default inode/directory 2>/dev/null)" ]; }; }   # a system file manager is configured (Finder on macOS)
files_open_with() {   # files_open_with ID PATH [--reveal] -- the path through the system's opener (xdg-open, open; a reveal selects it in the file manager); a file is decided first (files_launch): refused, shown here or opened
    if [ "$OS" != Darwin ] && { [ -d "$2" ] || [ "${3:-}" = --reveal ]; }; then   # a file's own checks are launch.py's
        command -v xdg-open >/dev/null 2>&1 || { provide_refuse "$1" "$(tl 'nothing on this computer opens that kind of file')"; return 0; }
        [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ] || { provide_refuse "$1" "$(tl 'files: opening a file needs the desktop')"; return 0; }
        if [ -z "$(xdg-mime query default inode/directory 2>/dev/null)" ]; then provide_refuse "$1" "files: no system file manager is configured; folders can still be browsed here"; return 0; fi
    fi
    _before=''; ! wm_session || _before=$(layout_windows_all)
    files_launch "$2" ${3:-} || { provide_refuse "$1" "$(scrub_text < "$TMP/open.error")"; return 0; }
    if _fvw=$(files_launched_view); then files_view_here "$1" "$_fvw"; return 0; fi   # a script, or text with no app of its own
    files_opened "$1" "$_before" "$TMP/open.result"
}
provide_files_call() {   # provide_files_call ID TOOL ARGUMENTS -- a step over a path files_ok allows; a write answers with its undo
    _fa=$(printf '%s' "$3" | jq -r '.path // ""'); _fto=$(printf '%s' "$3" | jq -r '.to // ""'); _fnm=$(printf '%s' "$3" | jq -r '.name // ""'); _fws=$(printf '%s' "$3" | jq -r '.words // ""')
    case $2 in
        files_stop) files_stop; files_result "$1" "$(tl stopped)"; return 0 ;;
        files_job|files_job_stop) files_call_job "$@"; return 0 ;;
        files_empty) _fo=$(files_empty) || { provide_refuse "$1" "$(tl files): $_fo"; return 0; }; files_result "$1" "$_fo"; return 0 ;;   # for good: no undo
        files_find|files_say) files_call_search "$@"; return 0 ;;
        files_restore|files_purge) files_call_trashed "$@"; return 0 ;;
        files_new_folder|files_new_text) files_call_new "$@"; return 0 ;;
        files_sort) files_call_sort "$@"; return 0 ;;
        files_browse) _ff=$(files_ok "$_fa" dir) || { provide_refuse "$1" "$(tl files): $(tl 'that is not a folder in the folders given')"; return 0; } ;;
        files_install) _ff=$(files_ok "$_fa" file) || { provide_refuse "$1" "$(tl files): $(tl 'that is not a file in the folders given')"; return 0; }
            install_enter "$1" "$_ff"; return 0 ;;   # a person's Enter on the row alone (src/install.sh)
        files_open|files_show|files_attach|files_play|files_extract) _ff=$(files_ok "$_fa" file) || { provide_refuse "$1" "$(tl files): $(tl 'that is not a file in the folders given')"; return 0; } ;;
        *) _ff=$(files_ok "$_fa" any) || { provide_refuse "$1" "$(tl files): $(tl 'that is not a file or a folder in the folders given')"; return 0; } ;;
    esac
    _fve=$(printf '%s' "$3" | jq -r '.expected // ""')
    _freplaced=''
    if [ -n "$_fve" ]; then
        _freplaced=$(printf '%s' "$3" | jq -r '.replaced // ""')
        _fvs=$(files_version "$_ff" "$_freplaced") || _fvs=''
        [ "$_fvs" = "$_fve" ] || { provide_refuse "$1" "$(tl 'the file changed since this undo receipt: those changes are left alone')"; return; }
    fi
    _fname=$(printf '%s' "${_ff##*/}" | scrub_text)
    case $2 in files_rename|files_move|files_copy|files_trash|files_compress)
        ! files_is_root "$_ff" || { provide_refuse "$1" "$(tl files): $(tl 'your home and a drive stay as they are')"; return 0; }
        files_public_tree "$_ff" || { provide_refuse "$1" "$(tl files): $(tl 'that folder contains private application state or host code')"; return 0; } ;;
    esac
    case $2 in
        files_open|files_app) if files_view_ours "$_ff"; then files_view_here "$1" "$_ff"; return 0; fi ;;   # a picture whose app is home's view: shown in place
    esac
    case $2 in
        files_open|files_app) files_open_with "$1" "$_ff" ;;   # the app the system assigns, whatever the kind: home names none
        files_play) files_call_play "$@" ;;
        files_browse) files_open_with "$1" "$_ff" ;;
        files_reveal) files_open_with "$1" "$_ff" --reveal ;;
        files_show|files_attach) files_call_show "$@" ;;
        files_rename)
            _fn=$(files_new_ok "${_ff%/*}" "$_fnm") || { provide_refuse "$1" "$(tl files): $_fn"; return 0; }
            mv "$_ff" "$_fn" 2>/dev/null || { provide_refuse "$1" "$(tl files): $(tl 'could not rename %s' "$_fname")"; return 0; }
            files_result "$1" "$(tl '%s renamed to %s' "$_fname" "$_fnm")" files_rename "$(jq -cn --arg p "$_fn" --arg n "${_ff##*/}" '{path: $p, name: $n}')" ;;
        files_move|files_copy) files_call_put "$@" ;;
        files_extract) files_call_extract "$@" ;;
        files_compress) files_call_compress "$@" ;;
        files_trash)
            _fo=$(files_trash "$_ff" "${_freplaced:+exact}") || { provide_refuse "$1" "$(tl files): $_fo"; return 0; }
            if [ -n "$_freplaced" ]; then files_undo_replace "$1"; return 0; fi
            files_result "$1" "$_fo" files_restore "$(jq -cn --arg p "$_ff" '{path: $p}')" ;;
    esac
}
files_call_search() {   # files_call_search ID TOOL ARGUMENTS -- find (names) or say (text): the count, and the list to open
    _fk=${2#files_}; _fsw=$(printf '%s' "$_fws" | tr -s '[:space:]' ' ' | sed 's/^ //; s/ $//')
    [ -n "$_fsw" ] || { provide_refuse "$1" "files: $_fk takes the words to look for"; return 0; }
    _fsu="spark-shell://files/rows/$_fk/$(files_b64 "$_fsw")"
    provide_files_rows "$_fsu" > "$TMP/files.search" || { provide_refuse "$1" "files: $_fk takes plain words, 256 characters at most"; return 0; }
    _fsc=$(jq '[.rows[] | select(.id != "files:total")] | length' "$TMP/files.search")
    if [ "$_fsc" -eq 0 ]; then if [ "$_fk" = find ]; then files_result "$1" "nothing under your home is named $_fsw"; else files_result "$1" "no text file under your home says $_fsw"; fi; return 0; fi
    if [ "$_fk" = find ]; then files_result "$1" "$_fsc named $_fsw" '' '' "open=$_fsu"; else files_result "$1" "$_fsc say $_fsw" '' '' "open=$_fsu"; fi
}
files_call_trashed() {   # files_call_trashed ID TOOL ARGUMENTS -- restore brings one back from the trash to the path it had; purge deletes it for good (no undo). A file the trash no longer holds is cancelled, not failed: nothing was done, and a selection counts it as skipped (#a4-trash-select)
    _ff=$_fa; case $_ff in /*) ;; *) provide_refuse "$1" "$(tl files): $(tl 'that is not a path in the folders given')"; return 0 ;; esac
    _ffd=$(files_ok "$(dirname "$_ff")" dir) || { provide_refuse "$1" "$(tl files): $(tl 'that is not a folder in the folders given')"; return 0; }
    files_name_ok "${_ff##*/}" || { provide_refuse "$1" "$(tl files): $(tl 'that is not a name in the folders given')"; return 0; }
    _fit=$(printf '%s' "$3" | jq -r '.item // ""')
    if [ "$2" = files_restore ]; then
        _fo=$(files_restore "$_ffd/${_ff##*/}" "$_fit") || { files_trashed_refuse "$1" $? "$_fo"; return 0; }
        files_result "$1" "$_fo" files_trash "$(jq -cn --arg p "$_ffd/${_ff##*/}" '{path: $p}')"
    else
        _fo=$(files_purge "$_ffd/${_ff##*/}" "$_fit") || { files_trashed_refuse "$1" $? "$_fo"; return 0; }
        files_result "$1" "$_fo"
    fi
}
files_trashed_refuse() {   # files_trashed_refuse ID CODE WORDS -- code 2: the trash holds it no longer, so nothing was done
    if [ "$2" -eq 2 ]; then provide_refuse "$1" "$(tl files): $3" cancelled; else provide_refuse "$1" "$(tl files): $3"; fi
}
files_call_new() {   # files_call_new ID TOOL ARGUMENTS -- a folder, or an empty text file opened in the app the system assigns
    _fn=$(files_new_ok "$_fa" "$_fnm") || { provide_refuse "$1" "$(tl files): $_fn"; return 0; }
    if [ "$2" = files_new_folder ]; then mkdir "$_fn" 2>/dev/null || { provide_refuse "$1" "$(tl files): $(tl 'could not make %s' "$_fnm")"; return 0; }
        files_result "$1" "$(tl 'folder %s made in %s' "$_fnm" "$(files_home "${_fn%/*}")")" files_trash "$(jq -cn --arg p "$_fn" '{path: $p}')"; return 0; fi
    : > "$_fn" 2>/dev/null || { provide_refuse "$1" "$(tl files): $(tl 'could not make %s' "$_fnm")"; return 0; }
    _fno=''; _fnv=''
    if [ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" ] || [ "$OS" = Darwin ]; then   # in the app the system assigns: its window is the receipt
        _before=''; ! wm_session || _before=$(layout_windows_all)
        _fnr=0; files_launch "$_fn" || _fnr=$?
        if [ "$_fnr" -eq 0 ]; then
            if _fvw=$(files_launched_view); then _fnv="view=$_fvw"   # empty, so text: home's view when its type has no app
            else files_opened "$1" "$_before" "$TMP/open.result"; return 0; fi
        elif [ "$_fnr" -eq 2 ]; then _fnv="lit=files:file:$(files_b64 "$_fn")"   # a program's or a package's name: the making alone is the receipt, its row lit
        else _fno="; $(scrub_text < "$TMP/open.error")"; fi
    fi
    files_result "$1" "$(tl '%s made in %s' "$_fnm" "$(files_home "${_fn%/*}")")$_fno" files_trash "$(jq -cn --arg p "$_fn" '{path: $p}')" "$_fnv"
}
files_call_play() {   # files_call_play ID TOOL ARGUMENTS -- a video over the box the dialog gives, or a sound with no window
    _fat=$(printf '%s' "$3" | jq -r '.at // 0 | if type == "number" and . >= 0 and . < 86400 then (. * 10 | floor) / 10 else 0 end')
    if [ "$(files_kind "$_ff")" = video ] && command -v mpv >/dev/null 2>&1 && files_video_here; then   # over its frame
        _fbx=$(printf '%s' "$3" | jq -r '[.x, .y, .w, .h] | if all(type == "number" and . >= 0 and . <= 65535) then map(floor | tostring) | join(" ") else "" end')
        [ -n "$_fbx" ] || { provide_refuse "$1" "files: a video plays over its view: the dialog gives the box"; return 0; }
        # shellcheck disable=SC2086   # four numbers, split on purpose
        _fpv=$(files_play_video "$_ff" "$_fat" $_fbx) || { provide_refuse "$1" "files: ${_fpv:-$_fname could not be played here}"; return 0; }
        files_result "$1" "playing $_fname"; return 0
    fi
    [ "$(files_kind "$_ff")" = sound ] && command -v mpv >/dev/null 2>&1 || { provide_refuse "$1" "files: $_fname is no sound mpv plays here"; return 0; }
    files_play "$_ff" "$_fat"; files_result "$1" "playing $_fname"
}
files_call_show() {   # files_call_show ID TOOL ARGUMENTS -- show: the first lines of a text file; attach: the file for spark, when its type plus attaches
    set -- "$1" "$2" "$(files_stat "$_ff" | cut -d' ' -f1)"
    [ "$3" -le "$FILES_SHOW_MAX" ] || { provide_refuse "$1" "files: $_fname is larger than $((FILES_SHOW_MAX / 1024)) kB"; return 0; }
    [ "$(tr -d '\000' < "$_ff" | wc -c | tr -d ' ')" = "$3" ] || { provide_refuse "$1" "files: $_fname is not text"; return 0; }
    if [ "$2" = files_show ]; then
        rpc_result "$1" "$(head -n "$FILES_SHOW_LINES" "$_ff" | scrub_text | jq -Rs --arg n "$_fname" '{receipt: ($n + "\n" + (. | rtrimstr("\n")))} | {content: [{type: "text", text: tojson}], structuredContent: ., isError: false}')"
    else
        _fx=$(printf '%s' "${_ff##*/}" | sed -n 's/.*\.\([A-Za-z0-9]*\)$/\1/p' | tr 'A-Z' 'a-z')
        case " $DIALOG_ATTACH_TYPES " in *" ${_fx:-.} "*) ;; *) provide_refuse "$1" "files: $_fname is not a type plus attaches ($DIALOG_ATTACH_TYPES)"; return 0 ;; esac
        rpc_result "$1" "$(jq -cn --arg r "attached $_fname" --arg p "$_ff" '{receipt: $r, attach: $p} | {content: [{type: "text", text: tojson}], structuredContent: ., isError: false}')"
    fi
}
files_call_put() {   # files_call_put ID TOOL ARGUMENTS -- move or copy into another folder, under the name given or its own; a name there already is refused unless there says keep or replace
    _fd=$(files_ok "$_fto" dir) || { provide_refuse "$1" "$(tl files): $(tl 'that is not a folder in the folders given')"; return 0; }
    [ "$_fd" != "${_ff%/*}" ] || { provide_refuse "$1" "$(tl files): $(tl '%s is in %s already' "$_fname" "$(files_home "$_fd")")"; return 0; }
    case $_fd in "$_ff"|"$_ff"/*) provide_refuse "$1" "$(tl files): $(tl 'a folder does not go inside itself')"; return 0 ;; esac
    # the name it takes there: the one given, else its own. One there already is refused unless there says
    # keep (NAME 2.EXT, the first free) or replace (the one there to the trash first)
    _fnn=${_fnm:-${_ff##*/}}; _fth=$(printf '%s' "$3" | jq -r '.there // ""'); _fend=''; _fprior=''
    files_name_ok "$_fnn" || { provide_refuse "$1" "$(tl files): $(tl 'a name is one plain name: no slash, not hidden, 255 characters at most')"; return 0; }
    if [ -e "$_fd/$_fnn" ] || [ -L "$_fd/$_fnn" ]; then
        case $_fth in
            keep) _fnk='file'; [ ! -d "$_ff" ] || _fnk=dir; _fnn=$(files_free "$_fd" "$_fnn" "$_fnk") ;;
            replace) _fone=$(files_ok "$_fd/$_fnn" any) || { provide_refuse "$1" "$(tl files): $(tl '%s there is not a file or a folder: it stays' "$_fnn")"; return 0; }
                files_public_tree "$_fone" || { provide_refuse "$1" "$(tl files): $(tl 'that folder contains private application state or host code')"; return 0; }
                _fo=$(files_trash "$_fone" exact) || { provide_refuse "$1" "$(tl files): $_fo"; return 0; }
                _fprior=$(cat "$TMP/trash.item") && [ -n "$_fprior" ] || { provide_refuse "$1" "$(tl 'the change completed, but its trash entry could not be confirmed')" unconfirmed; return 0; }
                _fend=", $(tl 'the one there is in the trash')" ;;
            *) provide_refuse "$1" "$(tl files): $(tl '%s already exists' "$_fnn")"; return 0 ;;
        esac
    fi
    _fn=$(files_new_ok "$_fd" "$_fnn") || { files_unreplace; provide_refuse "$1" "$(tl files): $_fn"; return 0; }
    _fas=''; [ "$_fnn" = "${_ff##*/}" ] || _fas=" $(tl 'as %s' "$(printf '%s' "$_fnn" | scrub_text)")"   # the receipt names the name it took when that is not its own
    if [ "$2" = files_move ]; then
        mv "$_ff" "$_fn" 2>/dev/null || { files_unreplace; provide_refuse "$1" "$(tl files): $(tl 'could not move %s' "$_fname")"; return 0; }
        if [ -n "$_freplaced" ]; then files_undo_replace "$1" "$_fn"; return 0; fi
        _fub=$(jq -cn --arg p "$_fn" --arg t "${_ff%/*}" --arg n "${_ff##*/}" --arg k "$_fnn" '{path: $p, to: $t} + (if $n == $k then {} else {name: $n} end)')   # back, under its old name
        files_result "$1" "$(tl '%s moved to %s' "$_fname" "$(files_home "$_fd")")$_fas$_fend" files_move "$_fub" '' "$_fprior"
    else
        cp -Rp "$_ff" "$_fn" 2>/dev/null || { rm -rf "$_fn"; files_unreplace; provide_refuse "$1" "$(tl files): $(tl 'could not copy %s' "$_fname")"; return 0; }
        files_result "$1" "$(tl '%s copied to %s' "$_fname" "$(files_home "$_fd")")$_fas$_fend" files_trash "$(jq -cn --arg p "$_fn" '{path: $p}')" '' "$_fprior"
    fi
}
files_archive_suffixes() {   # -> the archive suffixes this computer extracts (lib/archive.py formats), asked once for the provider's life
    [ -s "$TMP/archive.formats" ] || python3 -I "$REPO/lib/archive.py" formats > "$TMP/archive.formats" 2>/dev/null || :
    cat "$TMP/archive.formats" 2>/dev/null || :
}
files_is_archive() {   # files_is_archive PATH -> 0 for a name that ends in a suffix this computer extracts
    _fia=$(printf '%s' "${1##*/}" | tr 'A-Z' 'a-z')
    for _fis in $(files_archive_suffixes); do case $_fia in ?*"$_fis") return 0 ;; esac; done
    return 1
}
files_archive_why() {   # -> lib/archive.py's refusal in the person's language: a format, then the values it names (a size in the language's numbers)
    _faw=''; _fa1=''; _fa2=''
    IFS="$TAB" read -r _faw _fa1 _fa2 < "$TMP/archive.err" || :
    _faw=$(printf '%s' "$_faw" | scrub_text); [ -n "$_faw" ] || { tl 'it could not be read'; return 0; }
    case $_faw in *%[!s]*) _fa1=$_faw; _faw='%s' ;; esac   # only %s is ever written: anything else is said as it is
    for _fax in 1 2; do eval "_fav=\$_fa$_fax"; _fav=$(printf '%s' "$_fav" | scrub_text)
        case $_fav in *[0-9]' B'|*[0-9]' KB'|*[0-9]' MB'|*[0-9]' GB') _fav=$(lang_num "$_fav") ;; esac; eval "_fa$_fax=\$_fav"; done
    case $_faw in *%s*%s*) tl "$_faw" "$_fa1" "$_fa2" ;; *%s*) tl "$_faw" "$_fa1" ;; *) tl "$_faw" ;; esac
}
files_call_extract() {   # files_call_extract ID TOOL ARGUMENTS -- an archive unpacked beside it, or in to: a new folder named after it, one item at its top as it is (lib/archive.py checks every member); undo trashes what was made
    _fd=${_ff%/*}
    if [ -n "$_fto" ]; then _fd=$(files_ok "$_fto" dir) || { provide_refuse "$1" "files: $(tl 'that is not a folder in the folders given')"; return 0; }; fi
    files_job_start "$1" "$(tl '%s is being extracted' "$_fname")" extract "${_ff##*/}" "$_fd" "$_ff" "$_fd"
}
files_call_compress() {   # files_call_compress ID TOOL ARGUMENTS -- path and with, items of one folder, in a zip beside them or in to: one makes NAME.zip, several FOLDER.zip (lib/archive.py); undo trashes the zip
    _fid=$1; _fd=${_ff%/*}; _fdest=$_fd
    if [ -n "$_fto" ]; then _fdest=$(files_ok "$_fto" dir) || { provide_refuse "$_fid" "files: $(tl 'that is not a folder in the folders given')"; return 0; }; fi
    printf '%s' "$3" | jq -r '.with // [] | if type == "array" and length <= 1000 and all(.[]; type == "string" and (test("[\u0000-\u001f\u007f]") | not)) then .[] else error("with") end' > "$TMP/compress.with" 2>/dev/null \
        || { provide_refuse "$_fid" "files: $(tl 'with is a list of paths, 1000 at most')"; return 0; }
    printf '%s\n' "$_ff" > "$TMP/compress.paths"
    while IFS= read -r _fw; do
        _fwp=$(files_ok "$_fw" any) || { provide_refuse "$_fid" "files: $(tl 'that is not a file or a folder in the folders given')"; return 0; }
        [ "${_fwp%/*}" = "$_fd" ] || { provide_refuse "$_fid" "files: $(tl 'compress takes the items of one folder')"; return 0; }
        ! files_is_root "$_fwp" || { provide_refuse "$_fid" "files: your home and a drive stay as they are"; return 0; }
        files_public_tree "$_fwp" || { provide_refuse "$_fid" 'files: that folder contains private application state or host code'; return 0; }
        grep -qxF -- "$_fwp" "$TMP/compress.paths" || printf '%s\n' "$_fwp" >> "$TMP/compress.paths"
    done < "$TMP/compress.with"
    while IFS= read -r _fw; do case $_fdest in "$_fw"|"$_fw"/*) provide_refuse "$_fid" "files: a folder does not go inside itself"; return 0 ;; esac; done < "$TMP/compress.paths"
    _fcn=$(grep -c . "$TMP/compress.paths")
    if [ "$_fcn" = 1 ]; then _fzn="${_ff##*/}.zip"; else _fzn="${_fd##*/}.zip"; fi
    set --; while IFS= read -r _fw; do set -- "$@" "$_fw"; done < "$TMP/compress.paths"
    files_job_start "$_fid" "$(tl '%s is being compressed' "$_fzn")" compress "$_fzn" "$_fdest" "$_fdest" "$_fzn" "$@"
}
# An extract or a compress is a job (src/jobs.sh), and these say it as files' own; finished, its receipt carries the undo
files_job_start() {   # files_job_start ID RECEIPT KIND NAME WHERE ARGS... -- the job started, and its row the one to light; WHERE the folder it writes to
    _fjs=$1; _fjr=$2; shift 2
    job_start "$@" || { provide_refuse "$_fjs" "files: $(tl 'the job could not start')"; return 0; }
    files_result "$_fjs" "$_fjr" '' '' "lit=files:job:$JOB"
}
files_call_job() {   # files_call_job ID TOOL ARGUMENTS -- a job's state (a person looking: its receipt once it ended), or its stop
    _fji=$(printf '%s' "$3" | jq -r '.id // ""')
    if [ "$2" = files_job_stop ]; then
        if _fjr=$(job_ask stop "$_fji"); then files_result "$1" "$(tl 'stopped')"; else provide_refuse "$1" "files: $_fjr"; fi; return 0
    fi
    _fjr=$(job_ask status "$_fji") || { provide_refuse "$1" "files: $_fjr"; return 0; }
    # it ended: claimed here, once, and said as copy and move say theirs; another that took it first leaves nothing to say
    if job_claimed "$_fji" && files_job_told "$TMP/job.out" > "$TMP/job.said"; then
        rpc_result "$1" "$(jq -c '{content: [{type: "text", text: tojson}], structuredContent: ., isError: false}' "$TMP/job.said")"
    else files_result "$1" ""; fi
}
files_job_told() {   # files_job_told RECORD -> an ended job's receipt, as copy and move say theirs: the words, done's undo (what was made, to the trash), failed when it failed
    jq -r '[.state, .kind, .name, (.made // ""), (.why // "")] | map(gsub("[\u0000-\u001f]"; "\u001e")) | join("\u001f")' "$1" 2>/dev/null \
        | { IFS="$(printf '\037')" read -r _fts _ftk _ftn _ftm _ftw || return 1
            _ftn=$(printf '%s' "$_ftn" | scrub_text); _ftf=''; _ftu=''
            case $_fts in
                done) _ftmw=$(printf '%s' "${_ftm##*/}" | scrub_text)
                    if [ "$_ftk" = extract ]; then _ftr=$(tl '%s extracted to %s' "$_ftn" "$_ftmw"); else _ftr=$(tl '%s compressed to %s' "$_ftn" "$_ftmw"); fi
                    _ftv=$(python3 -I "$REPO/lib/file_state.py" "$_ftm" 2>/dev/null) && _ftu=$(jq -cn --arg p "$_ftm" --arg v "$_ftv" '{name: "files_trash", arguments: {path: $p, expected: $v}}') ;;
                failed) printf '%s' "$_ftw" | tr '\036' "$TAB" > "$TMP/archive.err"; _ftf=1
                    if [ "$_ftk" = extract ]; then _ftr=$(tl '%s cannot be extracted: %s' "$_ftn" "$(files_archive_why)"); else _ftr=$(tl '%s cannot be compressed: %s' "$_ftn" "$(files_archive_why)"); fi ;;
                stopped) _ftr=$(tl '%s was stopped' "$_ftn") ;;
                *) _ftr=$(tl '%s did not finish' "$_ftn"); _ftf=1 ;;
            esac
            jq -cn --arg r "$(printf '%s' "$_ftr" | scrub_text)" --arg f "$_ftf" --argjson u "${_ftu:-null}" \
                '{receipt: $r} + (if $u != null then {undo: $u} else {} end) + (if $f != "" then {failed: true} else {} end)'; }
}
files_job_rows() {   # files_job_rows FOLDER -> the jobs writing to FOLDER that wait or run, as its page's first rows, a JSON array: the name, how far, and stop
    jobs_list || { echo '[]'; return 0; }
    _fjf=$FILES_JOB_FOLDER
    jq -r --arg f "$_fjf" '.[] | select(.where == $f and (.state == "waiting" or .state == "running")) | [.id, .state, .name, (.done | tostring), (.total | tostring)] | map(gsub("[\u0000-\u001f]"; "\u001e")) | join("\u001f")' "$TMP/jobs.list" 2>/dev/null \
        | while IFS="$(printf '\037')" read -r _fji _fjs _fjn _fjo _fjt; do
            _fjc=$(job_far "$_fjs" "$_fjo" "$_fjt")
            jq -cn --arg i "$_fji" --arg n "$(printf '%s' "$_fjn" | scrub_text)" --arg c "$(printf '%s' "$_fjc" | scrub_text)" --arg stop "$(tl 'stop')" '
                {id: ("files:job:" + $i), text: $n, kind: "job", group: "jobs", columns: [$c], tool: {name: "files_job_stop", arguments: {id: $i}, said: $stop},
                 watch: {name: "files_job", arguments: {id: $i}}}'
        done | jq -cs . 2>/dev/null || echo '[]'
}
files_job_told_in() {   # files_job_told_in FOLDER -> the receipt of a job that ended writing to FOLDER, taken once, as a JSON array of one; [] for none
    _fjd=$(jobs_where); set -- "$_fjd"/*.json
    [ -e "$1" ] && python3 -I "$REPO/lib/archive_job.py" claim-in "$_fjd" "$FILES_JOB_FOLDER" > "$TMP/jobs.claimed" 2>/dev/null \
        && [ "$(jq -r '.state // ""' "$TMP/jobs.claimed" 2>/dev/null)" != "" ] && files_job_told "$TMP/jobs.claimed" | jq -cs . 2>/dev/null || echo '[]'
}
provide_roots() {   # provide_roots RESULT -- the host's roots kept in PROOTS, each a folder's realpath, never /
    printf '%s' "$1" | jq -r '.roots // [] | .[] | .uri // "" | select(startswith("file://")) | ltrimstr("file://")
        | [match("%[0-9A-Fa-f]{2}|[^%]+|%"; "g").string | if (startswith("%") and length == 3) then ([.[1:] | ascii_downcase | explode | map(if . >= 97 then . - 87 else . - 48 end) | .[0] * 16 + .[1]] | implode) else . end] | add // ""' 2>/dev/null \
        | while IFS= read -r _fr; do _fr=$(realpath "$_fr" 2>/dev/null) && [ "$_fr" != / ] && [ -d "$_fr" ] && printf '%s\n' "$_fr"; done > "$PROOTS.new" || :
    mv "$PROOTS.new" "$PROOTS"
    rpc_note notifications/resources/updated '{"uri":"spark-shell://files/rows"}'   # a read that came before the roots answered with none: the host reads again now
}


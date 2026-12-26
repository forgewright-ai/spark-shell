# shellcheck extended-analysis=false
# --- the preview: a page for each kind of file, a sound and a video played
# sets: FILES_FULL_PX FILES_KINDS FILES_PAGE_PX FILES_SOUND_T FILES_TEXT_MAX FILES_TOOL_T FILES_WAVE_PX MPV_SAFE
# reads: OS PANEL_SEP REPO TMP US WM_NAME
FILES_TEXT_MAX=131072    # a text preview's bytes at most
FILES_PAGE_PX=1600       # a picture's long side at most
FILES_FULL_PX=4096       # a zoom's; the dialog decodes 4096 at most
FILES_TOOL_T=10          # a tool's seconds: the file is untrusted
FILES_SOUND_T=300        # seconds the waveform drawing gets
# a line each: the kind, its extensions
FILES_KINDS='markdown md markdown
json json
code sh bash zsh fish py rb pl lua js mjs cjs ts tsx jsx c h cc cpp hpp cs java kt go rs swift sql html htm css scss xml yaml yml toml ini cfg conf env diff patch
text txt text log csv tsv jsonl ndjson rst org tex srt vtt
picture png jpg jpeg webp gif svg bmp tif tiff
pdf pdf
sound mp3 wav flac ogg oga opus m4a aac aif aiff aifc ac3 eac3 dts caf mka wv
video mp4 m4v mov webm mkv avi mpg mpeg mts m2ts wmv ogv mxf 3gp
office docx pptx xlsx odt odp ods'
FILES_WAVE_PX=160        # the waveform's height over the spectrogram (512)
# the file is untrusted: no config, no scripts, files alone for ffmpeg, and ffmpeg alone to read one (mpv's own readers take a
# playlist or an edit list under any name and open what it lists)
MPV_SAFE='--no-config --no-ytdl --load-scripts=no --demuxer=+lavf --sub-demuxer=+lavf --cover-art-auto=no --demuxer-lavf-o=protocol_whitelist=file --stream-lavf-o=protocol_whitelist=file'
files_kind() {   # files_kind PATH -> its kind, text or other
    _fke=$(printf '%s' "${1##*/}" | sed -n 's/.*\.\([A-Za-z0-9]*\)$/\1/p' | tr 'A-Z' 'a-z')
    _fkk=$(printf '%s\n' "$FILES_KINDS" | awk -v e="$_fke" 'e != "" { for (i = 2; i <= NF; i++) if ($i == e) { print $1; exit } }')
    if [ -n "$_fkk" ]; then echo "$_fkk"
    elif command -v file >/dev/null 2>&1 && file -b --mime-type -- "$1" 2>/dev/null | grep -q '^text/'; then echo text
    else echo other; fi
}
files_launch() {   # files_launch PATH [--reveal] -- lib/launch.py, the one way home opens a file: what it is decided first (a program or a package refused, a script or text with no app in home's view), the opener only for an app that is here. Its answer in $TMP/open.result, its line in $TMP/open.error; 0 opened or {view}, 2 refused for what it is, 1 nothing opened it
    rm -f "$TMP/call.aside"
    _flk=''; [ -n "${2:-}" ] || [ -d "$1" ] || _flk=$(files_kind "$1") || _flk=''   # read on Enter alone
    python3 -I "$REPO/lib/launch.py" "$OS" "$1" ${2:-} --kind "$_flk" --aside "$TMP/call.aside" > "$TMP/open.result" 2> "$TMP/open.error"
}
files_named_kind() {   # files_named_kind NAME -> program or package by the ending (lib/launch.py's lists, files.sh's kindof), else nothing
    case $(printf '%s' "$1" | tr 'A-Z' 'a-z') in
        *.run|*.appimage|*.jar|*.desktop|*.exe|*.msi|*.bat|*.lnk|*.com|*.scr|*.cmd|*.pif|*.vbs|*.hta|*.ps1) echo program ;;
        *.command|*.terminal|*.tool|*.fileloc|*.inetloc|*.scptd) [ "$OS" != Darwin ] || echo program ;;
        *.deb|*.rpm|*.xbps) echo package ;;
        *.pkg|*.mpkg) [ "$OS" != Darwin ] || echo package ;;
    esac
}
files_launched_view() { jq -er '.view // empty' "$TMP/open.result" 2>/dev/null; }   # -> the path launch.py gave home's view, false when it opened or said no
files_tool() { ( files_tool_be here "$@" ); }   # files_tool CMD... -- CMD as files_tool_be starts it, its status and its output this call's
files_tool_be() {   # files_tool_be here|apart CMD... -- this shell becomes CMD: timed out, idle under FILES_IDLE, and a reader of a file
    # that is anyone's holds nothing of a dialog's: not its two endpoints, not its lifetime descriptor past 9, which sh
    # cannot name and which went through to it (v0.203), nor their names. apart: at the head of a group of its own, so
    # the one who started it can end it and all it started
    _ftw=$1; shift
    if [ -n "${FILES_IDLE:-}" ]; then set -- nice -n 19 "$@"; ! command -v ionice >/dev/null 2>&1 || set -- ionice -c 3 "$@"; fi
    if command -v timeout >/dev/null 2>&1; then set -- timeout "$FILES_TOOL_T" "$@"; fi
    if [ -r "${REPO:-}/lib/apart.py" ] && command -v python3 >/dev/null 2>&1; then exec python3 -I "$REPO/lib/apart.py" "$_ftw" "$@"; fi
    unset SPARK_SHELL_AUTH_FD SPARK_SHELL_AUTH_AGENT_FD SPARK_SHELL_LIFETIME_FD
    exec "$@" 8>&- 9>&-
}
files_tool_end() {   # files_tool_end PID -- the tool files_tool_be started under PID ended, with all it started where it leads a group
    case $1 in ''|*[!0-9]*) return 0 ;; esac
    kill -- "-$1" 2>/dev/null || kill "$1" 2>/dev/null || :
}
files_say() { jq -cn --arg s "$1" '{say: $s}' > "$TMP/page.json"; }   # files_say WHY -- page.json: no preview
provide_page() {   # provide_page SECTION ROW-ID -> the row's page
    case $1:$2 in
        apps:'apps:open '?*) app_page "${2#apps:open }" ;;
        reminders:reminders:*) rem_page "$(printf '%s' "$2" | sed -n 's/.*:[0-9]\{4\}-[0-9][0-9]-[0-9][0-9]://p')" ;;   # the uid, after the date
        window:'window:focus '?*) win_page "${2#window:focus }" ;;
        layout:'layout:open '?*) layout_page "${2#layout:open }" ;;
        wifi:wifi:*) wifi_page "$2" ;;
        bluetooth:'bluetooth:'*' '?*) bt_page "${2#bluetooth:* }" ;;
        storage:'storage:'*' '?*) storage_page "${2#storage:* }" ;;
        printers:printers:printer:?*) printer_page "${2#printers:printer:}" ;;
        system:system:check|system:system:updates|system:system:space|system:system:running|system:system:software|system:system:about) system_glance "${2#system:}" ;;
        system:system:package:?*) system_package_page "${2#system:package:}" ;;
        system:system:download:?*) install_record_page "${2#system:download:}" ;;
        system:system:program:?*) system_program_page "${2#system:program:}" ;;
        system:system:space:caches) system_space_view caches ;;
        system:system:folder:?*) system_space_view "folder:${2#system:folder:}" ;;
        system:system:license) scrub_text < "$REPO/LICENSE" | jq -Rn '{title: "license", lines: [inputs], bold: []}' ;;
        system:system:credits) scrub_text < "$REPO/CREDITS.md" | jq -Rn '[inputs] as $l | {title: "credits", lines: ($l | map(sub("^#+ *"; ""))), bold: [range($l | length) | select($l[.] | startswith("#"))]}' ;;
        *) return 1 ;;
    esac
}
page_blocks() {   # page_blocks TITLE WHAT -- stdin "fact|pair<tab>LABEL<tab>VALUE", "head<tab>TEXT", "text<tab>TEXT", "gap" -> a page: page_of's shape, its facts first, then groups each a bold line over its pairs
    scrub_text | awk -F '\t' '
        $1 == "fact" || $1 == "pair" { if ($3 == "") next; if (length($2) > w) w = length($2) }
        { k[NR] = $1; a[NR] = $2; b[NR] = $3; n = NR }
        END { for (i = 1; i <= n; i++) {
                if (k[i] == "fact" || k[i] == "pair") { if (b[i] != "") printf "p\t%-" (w + 3) "s%s\n", a[i], b[i] }
                else if (k[i] == "head") printf "h\t%s\n", a[i]
                else if (k[i] == "text") printf "p\t%s\n", a[i]
                else if (k[i] == "gap") print "p\t" } }' > "$TMP/page.blocks"
    jq -Rn --arg t "$(printf '%s' "$1" | scrub_text)" --arg w "$(printf '%s' "$2" | scrub_text)" '
        [inputs | split("\t") | {head: (.[0] == "h"), line: (.[1] // "")}] as $b
        | ([$t] + (if $w == "" or $w == $t then [] else [$w] end) + [""]) as $lead
        | {title: $t, lines: ($lead + ($b | map(.line))), bold: ([0] + [range($b | length) as $i | select($b[$i].head) | $i + ($lead | length)])}' < "$TMP/page.blocks"
}
page_of() {   # page_of TITLE WHAT -- stdin LABEL<tab>VALUE -> a page
    scrub_text | awk -F '\t' '$2 != "" { n++; l[n] = $1; v[n] = $2; if (length($1) > w) w = length($1) } END { for (i = 1; i <= n; i++) printf "%-" (w + 3) "s%s\n", l[i], v[i] }' > "$TMP/page.pairs"
    jq -n --arg t "$(printf '%s' "$1" | scrub_text)" --arg w "$(printf '%s' "$2" | scrub_text)" --rawfile p "$TMP/page.pairs" \
        '{title: $t, lines: ([$t] + (if $w == "" or $w == $t then [] else [$w] end) + [""] + ($p | split("\n") | map(select(. != "")))), bold: [0]}'
}
app_page() {   # app_page NAME -> an app's page
    sbom_entries
    _apl=$(awk -F '\t' -v n="$1" '$1 == n { print; exit }' "$TMP/entries")
    if [ -z "$_apl" ]; then
        command -v "$1" >/dev/null 2>&1 || return 1
        printf '%s\t%s\ncommand\t%s\n' "$(tl 'runs in')" "$(tl 'a terminal')" "$1" | page_of "$1" "$(tl 'a command on this computer')"; return
    fi
    _apf=$(printf '%s' "$_apl" | cut -f2); _apw=$(printf '%s' "$_apl" | cut -f3); _apx=$(printf '%s' "$_apl" | cut -f6 | sed 's/ *%[a-zA-Z]//g')   # field codes out
    _apn=$(sed -n 's/^Name=//p' "$_apf" | head -1); [ -n "$_apn" ] || _apn=$1
    case $_apf in */flatpak/*) _api='as a Flatpak' ;; */snapd/*) _api='as a Snap' ;; "${XDG_DATA_HOME:-$HOME/.local/share}"/*) _api='in your own apps folder' ;; /usr/local/*) _api='by hand, in /usr/local' ;; *) _api="with the system's packages" ;; esac
    _apr='its own window'; [ "$(printf '%s' "$_apl" | cut -f4)" != yes ] || _apr='a terminal'
    printf '%s\t%s\n%s\t%s\ncommand\t%s\ninstalled\t%s\n' "$(tl 'group')" "$(tl "$(tl "$(app_group "$(printf '%s' "$_apl" | cut -f5)")")")" "$(tl 'runs in')" "$_apr" "$_apx" "$_api" | page_of "$_apn" "$_apw"
}
rem_page() {   # rem_page UID -> a reminder's page
    [ -n "$1" ] || return 1
    _rpl=$(rem_list | awk -F '\t' -v u="$1" '$2 == u { print; exit }'); [ -n "$_rpl" ] || return 1
    _rps=$(printf '%s' "$_rpl" | cut -f1); _rpf=$(printf '%s' "$_rpl" | cut -f4)
    if rem_ours "$_rpl"; then _rpc='spark-shell'; else _rpc=${_rpf%/*}; _rpc=${_rpc##*/}; fi
    _rpw=$(rem_said "$_rps"); [ "$(rem_group "$_rps" "$(date +%Y%m%d%H%M)")" != due ] || _rpw="$_rpw, due now"
    printf '%s\t%s\ncalendar\t%s\n' "$(tl 'when')" "$_rpw" "$_rpc" | page_of "$(printf '%s' "$_rpl" | cut -f3)" "$(tl 'a reminder')"
}
win_page() {   # win_page ID -> a window's page
    case $1 in ''|*[!0-9]*) return 1 ;; esac
    wm_tree | jq -r --argjson i "$1" --arg aside "$(win_aside)" '
        [.nodes[] | select(.type == "output") as $o | $o.nodes[] | select(.type == "workspace") as $w | $w | .. | objects | select(.id? == $i and (.type == "con" or .type == "floating_con")) | {o: $o.name, w: $w.name, n: .}] | .[0] // empty
        | (.n.app_id // .n.window_properties.class // "a window"), (.n.name // ""),
          "workspace\t" + (.w | split(":") | .[0] + (if (.[1] // "") != "" and .[1] != .[0] then " " + .[1] else "" end)), "screen\t" + .o, "size\t" + (.n.rect.width | tostring) + " by " + (.n.rect.height | tostring) + " pixels",
          "placed\t" + (if .n.fullscreen_mode == 1 or (.n.id | tostring) == $aside then "full screen" elif .n.type == "floating_con" then "floating" else "tiled" end)' > "$TMP/win.page" 2>/dev/null
    [ -s "$TMP/win.page" ] || return 1
    sed -n '3,$p' "$TMP/win.page" | page_of "$(sed -n 1p "$TMP/win.page")" "$(sed -n 2p "$TMP/win.page")"
}
layout_page() {   # layout_page NAME -> a layout's page
    _lpf=$(layout_kept_file "$1") || return 1
    layout_json_ok "$_lpf" || return 1
    jq -r '"in front\t" + .main.app + (if .main.fullscreen == true then ", full screen" elif (.main.width | type) == "number" then ", " + (.main.width | tostring) + "% wide" else "" end),
        (if ((.side // []) | length) > 0 then "beside\t" + ([.side[] | .app // empty] | join(", ")) else empty end),
        (if (.main.screen // "") != "" then "screen\t" + .main.screen else empty end)' "$_lpf" 2>/dev/null | page_of "$(layout_label "$_lpf")" "$(layout_why "$_lpf")"
}
wifi_page() {   # wifi_page ROW-ID -> a network's page
    case $1 in 'wifi:disconnect '?*) _wpn=${1#wifi:disconnect }; _wpu=yes ;; 'wifi:connect '?*) _wpn=${1#wifi:connect }; _wpu='' ;; 'wifi:saved '?*) _wpn=${1#wifi:saved }; _wpu='' ;; *) return 1 ;; esac
    wifi_is_ref "$_wpn" || return 1
    _wpp=$(wifi_profile_selected "$_wpn") || return 1
    _wpt=$(printf '%s' "$_wpp" | jq -r .name | scrub_text)
    printf '%s' "$_wpp" | jq -r '
        "in use\t" + (if .connected then "yes" else "no" end),
        "id\t" + .native, "security\t" + .security,
        (if .kind == "access-point" then "signal\t" + (.strength | tostring) + "%", "saved\tno"
         else "saved\tyes", "name\t" + .ssid end)' | scrub_text | page_of "$_wpt" "$(tl 'a wi-fi network')"

}
bt_page() {   # an exact native reference, including its adapter
    _bpp=$(bt_targets | jq -ce --arg id "$1" '.devices[] | select(.id == $id)') || return 1
    printf '%s' "$_bpp" | jq -r '"connected\t" + (if .connected then "yes" else "no" end),
        "paired\t" + (if .paired then "yes" else "no" end), "address\t" + .address,
        "battery\t" + (if .battery == null then "" else (.battery | tostring) + "%" end)' \
        | page_of "$(printf '%s' "$_bpp" | jq -r .name)" 'a bluetooth device'
}
storage_page() {   # storage_page ID -> a drive's page; a network drive's by its address
    case $1 in smb://*|nfs://*) netdrive_page "$1"; return ;; esac
    storage_list > "$TMP/storage.p"
    _spl=$(awk -F "$US" -v n="$1" '$1 == "fs" && $8 == n { print; exit }' "$TMP/storage.p"); [ -n "$_spl" ] || return 1
    _spm=$(printf '%s' "$_spl" | cut -d "$US" -f5)
    _spf=''; [ -z "$_spm" ] || _spf=$(storage_kb "$(storage_free "$_spm")")
    _spo='not mounted'; [ -z "$_spm" ] || _spo=$(files_home "$_spm")
    printf '%s\t%s\n%s\t%s\nfree\t%s\n%s\t%s\n%s\t%s\n' "$(tl 'drive')" "$(printf '%s' "$_spl" | cut -d "$US" -f6)" "$(tl 'size')" "$(files_size "$(printf '%s' "$_spl" | cut -d "$US" -f4)")" "$_spf" "$(tl 'mounted at')" "$_spo" "$(tl 'format')" "$(printf '%s' "$_spl" | cut -d "$US" -f7)" | page_of "$(printf '%s' "$_spl" | cut -d "$US" -f2)" 'a drive'
}
files_count() {   # files_count N ONE MANY -> ONE or MANY as the language counts, the number written with its thousands
    if [ "$1" = 1 ]; then tl "$2"; else tl "$3" "$(files_num "$1")"; fi
}
files_folder_page() {   # files_folder_page PATH -> a folder's page: what it holds, then (v0.174) its files by kind with their sizes, the newest and the largest, from it and its folders a level down
    find "$1" -mindepth 1 -maxdepth 1 ! -name '.*' -type d 2>/dev/null | wc -l | tr -d ' ' > "$TMP/fold.d"
    find "$1" -mindepth 1 -maxdepth 1 ! -name '.*' ! -type d 2>/dev/null | wc -l | tr -d ' ' > "$TMP/fold.f"
    read -r _fpd < "$TMP/fold.d"; read -r _fpf < "$TMP/fold.f"
    _fph=''; [ "$_fpd" -eq 0 ] || _fph=$(files_count "$_fpd" '1 folder' '%s folders')
    [ "$_fpf" -eq 0 ] || { _fpx=$(files_count "$_fpf" '1 file' '%s files'); _fph="${_fph:+$_fph, }$_fpx"; }
    # the files in it and a level down, as many as a moment finds: each one's kind, size, day and place
    rm -f "$TMP/walk.stopped"
    files_timed 2 find "$1" -mindepth 1 -maxdepth 2 ! -path '*/.*' -type f -print0 2>/dev/null | files_nul | tr '\000' '\n' | head -n 4000 | tr '\n' '\000' | files_stats \
        | awk -F "$US" -v root="$1" -v us="$US" '
            { p = substr($0, length($1 $2 $3 $4 $5) + 6); name = p; sub(/.*\//, "", name)
              d = p; sub(/\/[^\/]*$/, "", d); if (d == root) d = ""; else sub(/.*\//, "", d)
              print $2 us $3 us name us d }' | files_kinds_of > "$TMP/fold.all"
    {   files_groups "$TMP/fold.all"
        [ ! -e "$TMP/walk.stopped" ] || printf 'gap\ntext\t%s\n' "$(tl 'a large folder: these are the files a moment found')"
    } | page_blocks "${1##*/}" "${_fph:-empty}" | jq -c --arg w "$(files_home "$1" | scrub_text)" '. + {facts: [$w]}'
}
files_kinds_of() {   # stdin "SIZE US TIME US NAME US FOLDER" a file -> the same, the group its kind is in first (documents, pictures, code, ...)
    KINDS=$FILES_KINDS awk -F "$US" -v us="$US" '
        BEGIN { n = split(ENVIRON["KINDS"], l, "\n"); for (i = 1; i <= n; i++) { m = split(l[i], w, " "); for (k = 2; k <= m; k++) kind[w[k]] = w[1] } }
        { e = tolower($3); if (e ~ /\./) sub(/.*\./, "", e); else e = ""
          k = (e in kind) ? kind[e] : "other"
          if (k == "markdown" || k == "text" || k == "pdf" || k == "office") k = "documents"; else if (k == "code" || k == "json") k = "code"
          else if (k == "picture") k = "pictures"; else if (k == "sound") k = "sounds"; else if (k == "video") k = "videos"
          print k us $0 }'
}
files_groups() {   # files_groups FILE -- FILE's files ("KIND US SIZE US TIME US NAME US FOLDER" each) as a page's groups: by kind with their sizes, the newest, the largest (v0.174)
    awk -F "$US" -v us="$US" '{ n[$1]++; b[$1] += $2 } END { for (k in n) print n[k] us b[k] us k }' "$1" | sort -t "$US" -k1,1nr > "$TMP/fold.kinds"
    [ ! -s "$TMP/fold.kinds" ] || printf 'head\t%s\n' "$(tl 'by kind')"
    while IFS="$US" read -r _n _b _k; do printf 'pair\t%s\t%s, %s\n' "$(tl "$_k")" "$(files_count "$_n" '1 file' '%s files')" "$(files_size "$_b")"; done < "$TMP/fold.kinds"
    awk -F "$US" '$3 > 0' "$1" > "$TMP/fold.dated"   # a file with no day (an archive's, at 1970) is not among the newest
    [ ! -s "$TMP/fold.dated" ] || printf 'head\t%s\n' "$(tl 'newest')"
    sort -t "$US" -k3,3nr "$TMP/fold.dated" | head -n 6 | while IFS="$US" read -r _k _b _t _n _d; do printf 'pair\t%s\t%s%s\n' "$(files_when "${_t%.*}")" "$_n" "${_d:+ $(tl 'in %s' "$_d")}"; done
    [ "$(grep -c . "$1" || :)" -lt 4 ] || { printf 'head\t%s\n' "$(tl 'largest')"
        sort -t "$US" -k2,2nr "$1" | head -n 4 | while IFS="$US" read -r _k _b _t _n _d; do printf 'pair\t%s\t%s%s\n' "$(files_size "$_b")" "$_n" "${_d:+ $(tl 'in %s' "$_d")}"; done; }
}
files_archive_page() {   # files_archive_page PATH -> an archive's page (v0.194), read only: what it holds on its kind line, then its files as a folder's page groups them
    if files_tool python3 -I "$REPO/lib/archive.py" list "$1" > "$TMP/archive.json" 2> "$TMP/archive.err"; then
        jq -r --arg us "$US" '.members[] | select(length == 4) | [(.[2] | tostring), (.[3] | tostring), .[0], .[1]] | join($us)' "$TMP/archive.json" | files_kinds_of > "$TMP/fold.all"
        _apf=$(files_count "$(jq -r '.files' "$TMP/archive.json")" '1 file' '%s files'); _apu=$(tl '%s unpacked' "$(files_size "$(jq -r '.size' "$TMP/archive.json")")")
        # its row says archive, its size and its day; the page adds what it holds, which the full screen's kind line says
        files_groups "$TMP/fold.all" | page_blocks "${1##*/}" "$(tl 'archive') $PANEL_SEP $_apf $PANEL_SEP $_apu" | jq -c --arg f "$_apf" --arg u "$_apu" '. + {facts: [$f, $u]}'
    else
        printf 'text\t%s\n' "$(tl 'this archive cannot be read: %s' "$(files_archive_why)")" | page_blocks "${1##*/}" "$(tl 'archive')"
    fi
}
files_page() {   # files_page PATH PAGE [full] -> its page
    if _fp=$(files_ok "$1" dir); then files_folder_page "$_fp"; return; fi
    _fp=$(files_ok "$1" file) || return 1
    if files_is_archive "$_fp"; then files_archive_page "$_fp"; return; fi   # what an archive holds (v0.194)
    _fpg=${2:-1}; case $_fpg in ''|*[!0-9]*) _fpg=1 ;; esac; [ "$_fpg" -ge 1 ] || _fpg=1
    _fpx=$FILES_PAGE_PX; [ "${3:-}" != full ] || _fpx=$FILES_FULL_PX
    # shellcheck disable=SC2046   # two numbers, split on purpose
    set -- "$_fp" "$_fpg" $(files_stat "$_fp")
    mkdir -p "$TMP/pages" || return 1
    _fpb=$TMP/pages/$(printf '%s %s' "$1" "$4" | cksum | cut -d' ' -f1)   # cached by path and time
    : > "$TMP/page.lead"; : > "$TMP/page.json"
    _fpk=$(files_kind "$1") || _fpk=other
    [ -z "$(files_named_kind "${1##*/}")" ] || _fpk=other   # a program or a package by its name: never a text to read
    case $_fpk in
        markdown) files_page_text "$1" markdown "$3" "$_fpb" ;;
        json) files_page_text "$1" json "$3" "$_fpb" ;;
        code) files_page_text "$1" code "$3" "$_fpb" ;;
        text) files_page_text "$1" text "$3" "$_fpb" ;;
        picture) files_page_picture "$1" "$_fpb-$_fpx" "$_fpx" ;;
        pdf) files_page_pdf "$1" "$2" "$_fpb-$_fpx" "$_fpx" ;;
        sound) files_page_media "$1" sound "$_fpb" ;;
        video) files_page_media "$1" video "$_fpb-$_fpx" "$_fpx" ;;
        office) files_page_office "$1" "$_fpb" ;;
        *) _fpw=$(file -b -- "$1" 2>/dev/null | cut -d, -f1 | scrub_text | cut -c1-40) || _fpw=''
           printf '%s\n' "$_fpw" >> "$TMP/page.lead"
           # a program or a package: Enter does not open it (lib/launch.py), so the view says no more. By the name and
           # the words file(1) gave already: nothing new is read
           case $(files_named_kind "${1##*/}"):$_fpw in program:*|package:*|*:ELF*|*:PE32*|*:MS-DOS\ executable*|*:Mach-O*|*:Debian\ binary\ package*|*:RPM*) files_say "$(tl 'this kind of file cannot be viewed')" ;;
               *) files_say "$(tl 'this kind of file cannot be viewed: Enter opens it')" ;; esac ;;
    esac
    printf '%s\n%s\n' "$(files_size "$3")" "$(files_when "$4")" >> "$TMP/page.lead"
    jq -n --arg t "$(printf '%s' "${1##*/}" | scrub_text)" --rawfile f "$TMP/page.lead" --slurpfile k "$TMP/page.json" \
        '{title: $t, facts: ($f | split("\n") | map(select(. != "")))} + ($k[0] // {})'
}
files_page_text() {   # files_page_text PATH KIND SIZE BASE -- page.json; BASE.txt for spark
    head -c "$FILES_TEXT_MAX" "$1" > "$TMP/page.raw" 2>/dev/null || :
    [ "$(LC_ALL=C tr -d '\000' < "$TMP/page.raw" | wc -c | tr -d ' ')" = "$(wc -c < "$TMP/page.raw" | tr -d ' ')" ] || { files_say "cannot view: this file is not text, Enter opens it"; return 0; }
    if [ "$2" = json ] && [ "$3" -le "$FILES_TEXT_MAX" ] && jq . "$1" > "$TMP/page.pretty" 2>/dev/null; then mv "$TMP/page.pretty" "$TMP/page.raw"; fi
    cp "$TMP/page.raw" "$4.txt"
    expand -t 4 2>/dev/null < "$TMP/page.raw" > "$TMP/page.txt" || cp "$TMP/page.raw" "$TMP/page.txt"
    [ "$3" -le "$FILES_TEXT_MAX" ] || printf '\n\n%s\n' "$(tl 'the view ends here, at %s of %s: Enter opens the whole file' "$(files_size "$FILES_TEXT_MAX")" "$(files_size "$3")")" >> "$TMP/page.txt"
    jq -Rn --arg k "$2" --arg a "$4.txt" '[inputs] as $l
        | (if $k == "markdown" then {lines: ($l | map(sub("^#{1,6}[ \t]+"; ""))), bold: [range(0; $l | length) as $i | select($l[$i] | test("^#{1,6}[ \t]")) | $i]}
           else {lines: $l, numbered: ($k == "code")} end) + {attach: $a}' < "$TMP/page.txt" > "$TMP/page.json"
}
files_page_picture() {   # files_page_picture PATH BASE PX -- page.json, BASE.png
    _fpd=$(png_size "$1")
    [ -n "$_fpd" ] || _fpd=$(file -b -- "$1" 2>/dev/null | sed -n 's/.*[ ,]\([0-9][0-9]*\) *x *\([0-9][0-9]*\).*/\1 \2/p' | head -1)
    case $1 in *.svg|*.SVG) ;; *) if [ -z "$_fpd" ] && command -v mpv >/dev/null 2>&1; then   # file(1) gives a TIFF no size
        # shellcheck disable=SC2086   # MPV_SAFE is options, split on purpose
        _fpd=$(files_tool mpv $MPV_SAFE --untimed --vo=null --ao=null --length=0.05 --msg-level=all=no,term-msg=info --term-playing-msg='${width:} ${height:}' -- "$1" </dev/null 2>/dev/null | head -1 | grep -x '[0-9][0-9]* [0-9][0-9]*' || :)
    fi ;; esac
    _fps=$3; _fpz=null; _fpw=false; [ "$3" != "$FILES_FULL_PX" ] || _fpw=true
    if [ -n "$_fpd" ]; then
        # shellcheck disable=SC2086   # two numbers, split on purpose
        set -- "$1" "$2" "$3" $_fpd
        printf '%s \303\227 %s\n' "$4" "$5" >> "$TMP/page.lead"; _fpz="[$4,$5]"
        [ "$4" -ge "$5" ] && _fpl=$4 || _fpl=$5; [ "$_fpl" -gt "$_fps" ] || { _fps=$_fpl; _fpw=true; }
    fi
    case $1 in
        *.svg|*.SVG) command -v rsvg-convert >/dev/null 2>&1 && files_tool rsvg-convert -a -w "$_fps" -h "$_fps" -o "$2.png" "$1" 2>/dev/null ;;
        *) pic_png "$1" "$2.png" "$_fps" ;;
    esac || { files_say "cannot view: nothing here draws this picture, Enter opens it"; return 0; }
    if [ "$_fpz" != null ]; then   # EXIF orientation turns the size
        # shellcheck disable=SC2046   # four numbers, split on purpose
        set -- "$1" "$2" "$3" $_fpd $(png_size "$2.png")
        if [ $# -eq 7 ] && { { [ "$4" -gt "$5" ] && [ "$7" -gt "$6" ]; } || { [ "$5" -gt "$4" ] && [ "$6" -gt "$7" ]; }; }; then
            printf '%s \303\227 %s\n' "$5" "$4" > "$TMP/page.lead"; _fpz="[$5,$4]"
        fi
    fi
    jq -cn --arg p "$2.png" --argjson z "$_fpz" --argjson f "$_fpw" '{picture: $p, full: $f} + (if $z == null then {} else {size: $z} end)' > "$TMP/page.json"
}
files_page_pdf() {   # files_page_pdf PATH PAGE BASE PX -- page.json, BASE-PAGE.png
    command -v pdftoppm >/dev/null 2>&1 || { files_say "cannot view: pdftoppm (poppler) is not installed, Enter opens it"; return 0; }
    _fpn=$(files_tool pdfinfo "$1" 2>"$TMP/pdf.err" | sed -n 's/^Pages: *\([0-9][0-9]*\).*/\1/p')
    if [ -z "$_fpn" ] && grep -qi 'password' "$TMP/pdf.err"; then files_say "cannot view: this PDF is locked by a password, Enter opens it"; return 0; fi
    [ -n "$_fpn" ] && [ "$_fpn" -gt 0 ] || { files_say "cannot view: this PDF could not be read, Enter opens it"; return 0; }
    [ "$2" -le "$_fpn" ] || set -- "$1" "$_fpn" "$3" "$4"
    _fpz=$(files_tool pdfinfo -f "$2" -l "$2" "$1" 2>/dev/null | LC_ALL=C awk '/^Page +[0-9]+ size:/ { printf "[%d,%d]", $4 * 96 / 72 + 0.5, $6 * 96 / 72 + 0.5; exit }')
    [ -f "$3-$2.png" ] || files_tool pdftoppm -f "$2" -l "$2" -png -scale-to "$4" -singlefile "$1" "$3-$2" >/dev/null 2>&1 \
        || { files_say "cannot view: this page could not be drawn, Enter opens it"; return 0; }
    [ -f "$3-$2.txt" ] || files_tool pdftotext -f "$2" -l "$2" -enc UTF-8 "$1" "$3-$2.txt" >/dev/null 2>&1 || rm -f "$3-$2.txt"
    _fpa=''; [ ! -s "$3-$2.txt" ] || _fpa=$3-$2.txt
    jq -cn --arg p "$3-$2.png" --argjson n "$2" --argjson m "$_fpn" --arg a "$_fpa" --argjson z "${_fpz:-null}" --argjson f "$([ "$4" = "$FILES_FULL_PX" ] && echo true || echo false)" \
        '{picture: $p, page: $n, pages: $m, full: $f} + (if $a == "" then {} else {attach: $a} end) + (if $z == null then {} else {size: $z} end)' > "$TMP/page.json"
}
audio_bits() {   # audio_bits FILE -> the header's sample bits; mpv says 32 for 24
    od -An -v -tu1 -N 65536 2>/dev/null < "$1" | awk '
        { for (i = 1; i <= NF; i++) b[n++] = $i }
        function id(o,   r, j) { r = ""; for (j = 0; j < 4; j++) r = r sprintf("%c", b[o + j]); return r }
        function le(o, k,   r, j) { r = 0; for (j = k - 1; j >= 0; j--) r = r * 256 + b[o + j]; return r }
        function be(o, k,   r, j) { r = 0; for (j = 0; j < k; j++) r = r * 256 + b[o + j]; return r }
        END {
            if (id(0) == "fLaC") { print (b[20] % 2) * 16 + int(b[21] / 16) + 1; exit }
            if (id(0) == "RIFF" && id(8) == "WAVE")
                for (o = 12; o + 28 <= n; o += 8 + z + z % 2) { z = le(o + 4, 4)
                    if (id(o) == "fmt ") { f = le(o + 8, 2); v = le(o + 22, 2); if (f == 65534 && z >= 40) { f = le(o + 32, 2); if (le(o + 26, 2) > 0) v = le(o + 26, 2) } if (f == 1) print v; exit } }
            if (id(0) == "FORM" && (id(8) == "AIFF" || id(8) == "AIFC"))
                for (o = 12; o + 16 <= n; o += 8 + z + z % 2) { z = be(o + 4, 4)
                    if (id(o) == "COMM") { print be(o + 14, 2); exit } }
        }'
}
files_sound_draw() {   # files_sound_draw PATH BASE -- BASE-sound.png, drawn aside by lib/sound_job.py; none without python3
    command -v python3 >/dev/null 2>&1 || return 0
    if [ -f "$TMP/sound.job" ]; then
        read -r _fsj _fsb < "$TMP/sound.job"
        if [ "$_fsb" = "$2" ] && kill -0 "$_fsj" 2>/dev/null; then files_sound_wait "$2"; return 0; fi
        files_sound_stop
    fi
    # the job is a program of its own, in its own session: it draws on after the call that started it has answered,
    # and a part of this provider left to do that held the provider's open files for as long as it drew
    ( FILES_IDLE=1; FILES_TOOL_T=$FILES_SOUND_T
      # shellcheck disable=SC2086   # MPV_SAFE is options, split on purpose
      files_tool_be apart python3 -I "$REPO/lib/sound_job.py" "$2-sound.png" "$1" mpv $MPV_SAFE --untimed --really-quiet --ao=null --vo=image --vo-image-format=png \
          --lavfi-complex="[aid1]asplit[a][b];[a]showwavespic=s=1600x${FILES_WAVE_PX}:split_channels=0:colors=white:scale=sqrt[w];[b]showspectrumpic=s=1600x512:legend=0:fscale=log:scale=log[s];[w][s]vstack=inputs=2[vo]"
    ) </dev/null >/dev/null 2>&1 &
    echo "$! $2" > "$TMP/sound.job"
    files_sound_wait "$2"
}
files_sound_wait() { _fsw=0; while [ "$_fsw" -lt 15 ] && [ ! -f "$1-sound.png" ]; do sleep 0.1; _fsw=$((_fsw + 1)); done; }   # files_sound_wait BASE -- 1.5 s at most
files_sound_stop() {
    [ -f "$TMP/sound.job" ] || return 0
    read -r _fsj _fsb < "$TMP/sound.job"
    files_tool_end "$_fsj"; rm -f "$TMP/sound.job"
}
files_time() { LC_ALL=C awk -v s="$1" 'BEGIN { s = int(s + 0.5); h = int(s / 3600); m = int(s % 3600 / 60); if (h > 0) printf "%d:%02d:%02d", h, m, s % 60; else printf "%d:%02d", m, s % 60 }'; }   # files_time SECONDS -> 3:45, 1:02:03
files_page_media() {   # files_page_media PATH sound|video BASE [PX] -- page.json
    command -v mpv >/dev/null 2>&1 || { files_say "cannot view: mpv is not installed, Enter opens it"; return 0; }
    # a field a line, the tags last: mpv 0.42 prints a control character as a question mark, so no separator but its own
    # line break comes through, and a tag that holds one moves the tags alone
    # shellcheck disable=SC2086   # MPV_SAFE is options, split on purpose
    _fmf=$(files_tool mpv $MPV_SAFE --untimed --vo=null --ao=null --length=0.05 --msg-level=all=no,term-msg=info \
        --term-playing-msg="\${=duration:0}\\n\${width:}\\n\${height:}\\n\${audio-params/samplerate:}\\n\${audio-params/channel-count:}\\n\${audio-params/format:}\\n\${audio-codec-name:}\\n\${video-params/rotate:}\\n\${metadata/by-key/title:}\\n\${metadata/by-key/artist:}\\n\${metadata/by-key/album:}" -- "$1" </dev/null 2>/dev/null | head -11)
    [ -n "$_fmf" ] || { files_say "cannot view: mpv could not read this file, Enter opens it"; return 0; }
    printf '%s\n' "$_fmf" > "$TMP/page.media"
    { read -r _fms; read -r _fmw; read -r _fmh; read -r _fmr; read -r _fmc; read -r _fmb; read -r _fmk; } < "$TMP/page.media"
    _fma=$(jq -cn --arg p "$1" '{path: $p}')
    if [ "$2" = video ]; then
        files_time "${_fms:-0}" >> "$TMP/page.lead"; echo >> "$TMP/page.lead"
        _fmx=${4:-$FILES_PAGE_PX}; _fmz=null; _fmu=true
        # the size shown, turned by rotation
        _fmv=''; _fmo=$(sed -n 8p "$TMP/page.media")
        if [ -n "$_fmw" ] && [ -n "$_fmh" ]; then
            if [ "$_fmw" -ge "$_fmh" ]; then _fml=$_fmw; [ "$_fmw" -le "$_fmx" ] || _fmv=--vf=scale=w=$_fmx:h=-2
            else _fml=$_fmh; [ "$_fmh" -le "$_fmx" ] || _fmv=--vf=scale=w=-2:h=$_fmx; fi
            case $_fmo in 90|270) set -- "$1" "$2" "$3" "${4:-}" "$_fmh" "$_fmw" ;; *) set -- "$1" "$2" "$3" "${4:-}" "$_fmw" "$_fmh" ;; esac
            printf '%s \303\227 %s\n' "$5" "$6" >> "$TMP/page.lead"; _fmz="[$5,$6]"
            [ "$_fml" -le "$_fmx" ] || _fmu=false; [ "$_fmx" != "$FILES_FULL_PX" ] || _fmu=true
        fi
        rm -rf "$TMP/frame"; mkdir -p "$TMP/frame"
        [ -f "$3.png" ] || {
            # shellcheck disable=SC2086
            files_tool mpv $MPV_SAFE --untimed --really-quiet --no-audio --vo=image --vo-image-format=png --vo-image-outdir="$TMP/frame" \
                --start=10% --frames=1 $_fmv -- "$1" </dev/null >/dev/null 2>&1
            mv "$TMP/frame/00000001.png" "$3.png" 2>/dev/null
        } || { files_say "cannot view: no frame of this video could be drawn, Enter opens it"; return 0; }
        _fmh=''; ! files_video_here || _fmh=1
        jq -cn --arg p "$3.png" --argjson a "$_fma" --argjson z "$_fmz" --argjson f "$_fmu" --arg h "$_fmh" --argjson n "${_fms:-0}" \
            '{picture: $p, full: $f} + (if $h != "" then {play: {name: "files_play", arguments: $a, said: "play"}, stop: {name: "files_stop", arguments: {}, said: "stop"}, seconds: $n}
               else {play: {name: "files_open", arguments: $a, said: "play"}} end) + (if $z == null then {} else {size: $z} end)' > "$TMP/page.json"
        return 0
    fi
    [ -z "$_fmr" ] || { _fmq=$(LC_ALL=C awk -v r="$_fmr" 'BEGIN { k = r / 1000; if (k == int(k)) printf "%d kHz", k; else printf "%.1f kHz", k }'); lang_num "$_fmq" >> "$TMP/page.lead"; echo >> "$TMP/page.lead"; }
    case $_fmk in mp3|mp2|aac|opus|vorbis|wmav2|ac3|eac3|dca) _fml=lossy ;; *) _fml='' ;; esac
    [ -n "$_fml" ] || case $_fmb in u8*) echo '8 bit' ;; s16*) echo '16 bit' ;; s24*) echo '24 bit' ;;
        s32*) _fmn=$(audio_bits "$1"); if [ -n "$_fmn" ]; then echo "$_fmn bit"; elif [ "$_fmk" != alac ]; then echo '32 bit'; fi ;; float*) echo '32-bit float' ;; double*) echo '64-bit float' ;; esac >> "$TMP/page.lead"
    case $_fmc in 1) echo mono ;; 2) echo stereo ;; ''|0) ;; *) echo "$_fmc channels" ;; esac >> "$TMP/page.lead"
    case $_fmk in pcm_*) echo PCM ;; '') ;; *) printf '%s\n' "$_fmk" | tr 'a-z' 'A-Z' ;; esac >> "$TMP/page.lead"
    [ -z "$_fml" ] || LC_ALL=C awk -v b="$(wc -c < "$1")" -v s="${_fms:-0}" 'BEGIN { if (s > 0) printf "%d kbps\n", b * 8 / s / 1000 + 0.5 }' >> "$TMP/page.lead"
    # the dialog polls for it
    [ -f "$3-sound.png" ] || files_sound_draw "$1" "$3"
    _fmp=$3-sound.png
    sed -n '9p' "$TMP/page.media" > "$TMP/page.tags"; sed -n '10,11p' "$TMP/page.media" | awk 'NF { s = s (s == "" ? "" : " \302\267 ") $0 } END { if (s != "") print s }' >> "$TMP/page.tags"
    jq -Rn --argjson a "$_fma" --argjson n "${_fms:-0}" --arg p "$_fmp" --argjson h "$FILES_WAVE_PX" '[inputs | select(. != "")] as $l
        | {lines: $l, bold: (if ($l | length) > 0 then [0] else [] end), seconds: $n,
           play: {name: "files_play", arguments: $a, said: "play"}, stop: {name: "files_stop", arguments: {}, said: "stop"}}
          + (if $p == "" then {} else {sound: {picture: $p, wave: $h}} end)' < "$TMP/page.tags" > "$TMP/page.json"
}
files_page_office() {   # files_page_office PATH BASE -- page.json; BASE.txt for spark
    command -v python3 >/dev/null 2>&1 || { files_say "cannot view: python3 is not installed, Enter opens it"; return 0; }
    files_tool python3 -I "$REPO/lib/office.py" "$1" > "$TMP/page.office" 2>/dev/null && jq -e '.lines | length > 0' "$TMP/page.office" >/dev/null 2>&1 \
        || { files_say "cannot view: this document could not be read, Enter opens it"; return 0; }
    jq -r '.lines[]' "$TMP/page.office" > "$2.txt"
    jq -c --arg a "$2.txt" '. + {attach: $a}' "$TMP/page.office" > "$TMP/page.json"
}
files_play() {   # files_play PATH [AT] -- a sound from AT seconds
    files_stop
    # shellcheck disable=SC2086
    apart --here mpv $MPV_SAFE --no-video --no-terminal --really-quiet --start="+${2:-0}" -- "$1" </dev/null >/dev/null 2>&1 &
    echo "$!" > "$TMP/play.pid"
}
files_video_here() { wm_session && wm_here && wm_version >/dev/null; }   # files_video_here -- sway answers
files_play_video() {   # files_play_video PATH AT X Y W H -- X Y W H in terminal pixels, or in sway's units
    _fvt=$(wm_tree) || { echo "$(tl '%s does not answer' "$WM_NAME")"; return 1; }
    _fvd=$(printf '%s' "$_fvt" | jq -r 'first(.. | objects | select(.app_id? == "spark-dialog" and .focused? == true) | "\(.rect.x + .window_rect.x) \(.rect.y + .window_rect.y) \(.fullscreen_mode // 0)") // empty')
    [ -n "$_fvd" ] || { echo "$(tl "the dialog's window is not found")"; return 1; }
    _fvo=$(printf '%s' "$_fvt" | jq -r 'first(.nodes[] | select(.type == "output") | select(any(.. | objects; .app_id? == "spark-dialog" and .focused? == true)) | .name) // empty')
    _fvs=$(wm_outputs | jq -r --arg o "$_fvo" 'first(.[] | select(.name == $o) | .scale) // 1')
    case ${SPARK_DIALOG_OWN_WINDOW:-} in 1) _fvs=1 ;; esac   # a window the dialog draws itself says its box in sway's units
    # sway stacks full screen over floating: the dialog goes floating for the play, with no band and no border. With
    # them its content would be smaller than the screen, and the dialog stops a video when its size changes
    _fvsw=''
    if [ -f "$TMP/play.swap" ]; then _fvsw=$(cat "$TMP/play.swap")
    else
        case $_fvd in *' 0') ;; *)
            _fvsw=$(printf '%s' "$_fvt" | jq -r 'first(.. | objects | select(.app_id? == "spark-dialog" and .focused? == true) | "\(.id) \(.geometry.width // 0) \(.geometry.height // 0) \(.border // "none") \(.current_border_width // 0)") // empty')
            _fvr=$(wm_outputs | jq -r --arg o "$_fvo" 'first(.[] | select(.name == $o) | "\(.rect.width) \(.rect.height) \(.rect.x) \(.rect.y)") // empty')
            [ -n "$_fvsw" ] && [ -n "$_fvr" ] || { echo "$(tl "the dialog's window is not found")"; return 1; }
            # the height of a band, for the way back: full screen wears none, so any window that wears one says it
            _fvsw="$_fvsw $(printf '%s' "$_fvt" | jq -r '[.. | objects | .deco_rect?.height // 0] | max // 0')"
            # shellcheck disable=SC2086   # four numbers
            set -- "$1" "$2" "$3" "$4" "$5" "$6" $_fvr
            wm_bars_mode invisible >/dev/null 2>&1 || :
            wm_act "con_id=${_fvsw%% *}" "fullscreen disable, border none, resize set $7 $8, move absolute position $9 ${10}" >/dev/null 2>&1 \
                || { wm_bars_mode "$(bar_mode)" >/dev/null 2>&1 || :; echo "$(tl 'full screen could not make room for the video')"; return 1; }
            printf '%s\n' "$_fvsw" > "$TMP/play.swap" ;;
        esac
    fi
    _fvp=$(term_dialog_pad)
    # sway's units: the corner, foot's padding, the frame scaled
    # shellcheck disable=SC2086   # numbers, split on purpose
    _fvg=$(printf '%s %s %s %s %s %s\n' "$3 $4 $5 $6" ${_fvd% *} ${_fvp:-0 0} | LC_ALL=C awk -v s="${_fvs:-1}" '{ if (s <= 0) s = 1; printf "%d %d %d %d", $5 + $7 + $1 / s, $6 + $8 + $2 / s, $3 / s, $4 / s }')
    files_stop
    # shellcheck disable=SC2086   # MPV_SAFE is options, split on purpose
    # mpv left to itself fits the screen's width
    apart --here mpv $MPV_SAFE --wayland-app-id=spark-preview --no-border --osc=no --osd-level=0 --no-terminal --really-quiet --keep-open=no \
        --geometry="$(printf '%s' "$_fvg" | awk '{ printf "%dx%d", $3, $4 }')" --start="+$2" -- "$1" </dev/null >/dev/null 2>&1 &
    _fvm=$!; echo "$_fvm" > "$TMP/play.pid"
    # never a background and-or list: bash holds the step's answer pipe open
    if [ -n "$_fvsw" ]; then
        # the wait for the play's end is a program of its own, in its own session: it lasts as long as the video,
        # and a part of this provider left to wait held the provider's open files all that time
        apart sh "$REPO/spark-shell" desktop --full-back "$_fvm" "$_fvsw" "$TMP" </dev/null >/dev/null 2>&1 &
    fi
    # shellcheck disable=SC2086   # four numbers
    set -- $_fvg
    _fvi=0; while [ "$_fvi" -lt 30 ] && ! wm_tree | jq -e 'any(.. | objects; .app_id? == "spark-preview")' >/dev/null 2>&1; do sleep 0.1; _fvi=$((_fvi + 1)); done
    # mapped unseen; placed and shown in one command
    wm_act "app_id=\"spark-preview\"" "floating enable, border none, resize set $3 $4, move absolute position $1 $2, opacity 1" >/dev/null 2>&1 || :
}
pid_running() { kill -0 "$1" 2>/dev/null && ! grep -qs '^State:[[:space:]]*Z' "/proc/$1/status"; }   # pid_running PID -- a zombie is ended; a container may never reap
files_full_watch() {   # files_full_watch PID "ID W H BORDER WIDTH BAND" DIR -- desktop --full-back: when the player PID has ended and DIR holds no newer one, full screen again
    case ${1:-} in ''|*[!0-9]*) return 1 ;; esac
    _ffd=${TMPDIR:-/tmp}; _ffd=${_ffd%/}   # DIR is a provider's own folder: where mktemp makes one
    _ffm=$(mktemp -u 2>/dev/null) || _ffm=''; _ffm=${_ffm%/*}   # macOS's mktemp makes it in the user's temp folder, whatever TMPDIR says (#292)
    case ${3:-} in */../*|*/..) return 1 ;; "$_ffd"/?*|"${_ffm:-/tmp}"/?*|/tmp/?*|"${XDG_RUNTIME_DIR:-/tmp}"/?*) ;; *) return 1 ;; esac
    case ${2:-} in ''|*[!0-9a-z\ ]*) return 1 ;; esac   # digits, a border's word and spaces: nothing the split below would read as a pattern
    # shellcheck disable=SC2086   # the six words
    set -- "$1" "$3" $2
    [ $# -eq 8 ] || return 1
    case $3$4$5$7$8 in *[!0-9]*) return 1 ;; esac
    case $6 in none|normal|pixel|csd) ;; *) return 1 ;; esac
    trap '' HUP
    while pid_running "$1"; do sleep 0.2; done; sleep 0.3
    if [ -f "$2/play.pid" ] && pid_running "$(cat "$2/play.pid")"; then return 0; fi
    rm -f "$2/play.swap"; files_full_back "$3 $4 $5 $6 $7 $8"
}
files_full_back() {   # files_full_back "ID W H BORDER WIDTH BAND" -- full screen again, its border back and sized first for leaving
    # W and H are the window's content as it was before full screen; sway sizes a window's whole box, its band and
    # its border with it, so they are added: a box of the content's size alone came back a band shorter
    # shellcheck disable=SC2086   # the six words
    set -- $1
    set -- "$1" "${2:-0}" "${3:-0}" "${4:-none}" "${5:-0}" "${6:-0}"
    _ffb=''
    case $4 in
        normal)
            if [ "$6" -le 0 ]; then   # no window wore a band to measure: its own, once it wears it again
                wm_act "con_id=$1" "border normal $5" >/dev/null 2>&1 || :
                set -- "$1" "$2" "$3" "$4" "$5" "$(wm_tree | jq -r --argjson id "$1" 'first(.. | objects | select(.id? == $id) | .deco_rect.height // 0) // 0' 2>/dev/null || echo 0)"
            fi
            [ "$2" -gt 0 ] && [ "$3" -gt 0 ] && _ffb="resize set $(($2 + 2 * $5)) $(($3 + ${6:-0} + $5)), move position center, "
            _ffb="border normal $5, $_ffb" ;;
        pixel)
            [ "$2" -gt 0 ] && [ "$3" -gt 0 ] && _ffb="resize set $(($2 + 2 * $5)) $(($3 + 2 * $5)), move position center, "
            _ffb="border pixel $5, $_ffb" ;;
        *)
            [ "$2" -gt 0 ] && [ "$3" -gt 0 ] && _ffb="resize set $2 $3, move position center, "
            [ "$4" != csd ] || _ffb="border csd, $_ffb" ;;
    esac
    wm_act "con_id=$1" "${_ffb}fullscreen enable" >/dev/null 2>&1 || :
    wm_bars_mode "$(bar_mode)" >/dev/null 2>&1 || :
}
files_stop() { [ ! -f "$TMP/play.pid" ] || { kill "$(cat "$TMP/play.pid")" 2>/dev/null || :; rm -f "$TMP/play.pid"; }; }

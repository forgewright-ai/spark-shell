# shellcheck extended-analysis=false
# --- the system provider: the machine as the system place shows it (named tools through v0.152)
# sets: SYSTEM_CHECK SYSTEM_CHECK_FRESH SYSTEM_CHECK_LONGEST SYSTEM_KEEP SYSTEM_SBOM SYSTEM_SPACE SYSTEM_SPACE_FRESH SYSTEM_SPACE_SHOWN SYSTEM_SPACE_WAIT
# reads: BAR_PROC BAR_SYS LANG_POINT NL PANEL_SEP PM REPO SBOM_JSON SBOM_SECONDS STATE_DIR TAB TERM_OWN TMP WM_OWN
system_state_names() {   # the section opens (provide, panel): what it kept under tools, its name through v0.152, moves to its name, once; its kept package count goes, a new one is read
    [ ! -d "$STATE_DIR/tools" ] || [ -e "$STATE_DIR/system" ] || mv "$STATE_DIR/tools" "$STATE_DIR/system" 2>/dev/null || :
    [ ! -e "$STATE_DIR/panel/tools.packages" ] || rm -f "$STATE_DIR/panel/tools.packages" 2>/dev/null || :
}
SYSTEM_CHECK=$STATE_DIR/check.last   # the epoch, then spark-shell check's own lines
SYSTEM_CHECK_FRESH=10                # a check younger than this many seconds is read, not run again
system_label() {   # system_label NAME -> the plain name of a check row
    case $1 in
        rc) echo "$(tl 'shell startup')" ;; tools) echo "$(tl 'programs')" ;; terminfo) echo "$(tl 'terminal')" ;; look) echo "$(tl 'config files')" ;;
        font) echo "$(tl 'console font')" ;; quiet) echo "$(tl 'boot messages')" ;; saver) echo "$(tl 'screensaver')" ;; mcp) echo "$(tl 'spark tools')" ;;
        login) echo "$(tl 'login screen')" ;; bar) echo "$(tl 'status line')" ;; top) echo "$(tl 'bar')" ;; storage) echo "$(tl 'drives')" ;; notify) echo "$(tl 'notifications')" ;;
        semantic) echo "$(tl 'semantic search')" ;; memory) echo "$(tl 'memory guard')" ;; discovery) echo "$(tl 'network discovery')" ;;
        *) printf '%s\n' "$1" ;;
    esac
}
system_check_keep() {   # system_check_keep FILE -- a check's lines kept with the time it ran
    mkdir_private "$STATE_DIR"
    { date +%s; cat "$1"; } > "$SYSTEM_CHECK.$$" 2>/dev/null && mv "$SYSTEM_CHECK.$$" "$SYSTEM_CHECK" || rm -f "$SYSTEM_CHECK.$$"
}
# The check page answers at once (cyan's walk of v0.224.5: its body stood blank some 20 seconds): a check older than
# SYSTEM_CHECK_FRESH is started apart, the page says it is checking, and the watcher's next read, which starts nothing,
# brings the rows once the record is new
SYSTEM_CHECK_LONGEST=120             # a mark older than this many seconds is a check that died before it could take it away
system_check_running() {   # true while a check started here runs: its mark, the start's epoch, which the check takes away as it ends
    _tcr=$(sed -n 1p "$SYSTEM_CHECK.run" 2>/dev/null); case $_tcr in ''|*[!0-9]*) return 1 ;; esac
    [ $(( $(date +%s) - _tcr )) -lt "$SYSTEM_CHECK_LONGEST" ]
}
system_check_start() {   # 0 when the kept check is fresh; 1 when one runs now, started here or before
    _tct=$(sed -n 1p "$SYSTEM_CHECK" 2>/dev/null); case $_tct in ''|*[!0-9]*) _tct=0 ;; esac
    [ $(( $(date +%s) - _tct )) -ge "$SYSTEM_CHECK_FRESH" ] || return 0
    system_check_running && return 1
    mkdir_private "$STATE_DIR"
    date +%s > "$SYSTEM_CHECK.run"
    # apart: none of the provider's pipes held open by it; the mark goes once the check ends, its record kept first
    apart sh -c '"$1" check; rm -f "$2"' sh "$REPO/spark-shell" "$SYSTEM_CHECK.run" </dev/null >/dev/null 2>&1 &
    return 1
}
system_check_waiting() {   # -> the check's page while it runs: one muted line, as wi-fi's looking for networks
    jq -cn --slurpfile T "$(lang_json)" 'def tr: ($T[0][.] // .);
        {title: "check", state: ("checking" | tr), short: [],
         rows: [{id: "system:row:checking", sign: "blank", text: ("checking this computer" | tr), tool: null, more: [], columns: [], children: null, group: null, muted: true}]}'
}
system_check_rows() {   # -> STATUS<tab>NAME<tab>LABEL<tab>DETAIL<tab>FIX, a row each of the kept check
    sed 1d "$SYSTEM_CHECK" 2>/dev/null | awk '
        /^(ok|warn|FAIL) / { st = $1; nm = $2; d = $0; sub(/^[^ ]+ +[^ ]+ +/, "", d); fx = ""
            if (st != "ok") { i = index(d, " -- "); if (i > 0) { fx = substr(d, i + 4); d = substr(d, 1, i - 1) } }
            printf "%s\t%s\t%s\t%s\n", st, nm, d, fx }' | while IFS="$TAB" read -r _tst _tnm _tdt _tfx; do
        printf '%s\t%s\t%s\t%s\t%s\n' "$_tst" "$_tnm" "$(system_label "$_tnm")" "$_tdt" "$_tfx"
    done
}
system_fix_command() {   # system_fix_command FIX -> the spark-shell command a remedy names, its words in parentheses left out; false for an instruction
    _tfc=$(printf '%s' "$1" | sed 's/ *([^)]*)$//')
    printf '%s' "$_tfc" | grep -qE '^spark-shell( [a-z0-9][a-z0-9-]*)+$' || return 1
    printf '%s\n' "$_tfc"
}
system_check_state() {   # -> "2 problems", "1 problem", "no problems", "not checked yet"
    [ -s "$SYSTEM_CHECK" ] || { tl 'not checked yet'; echo; return; }
    _tcn=$(sed 1d "$SYSTEM_CHECK" | grep -cE '^(warn|FAIL) ' || :)
    case $_tcn in 0) tl 'no problems' ;; *) tln "$_tcn" '%d problem' '%d problems' ;; esac; echo
}
system_menu() {   # -> NAME<tab>STATE, by what needs you first (v0.169): its health, then what it runs; disk usage is storage's system disk's
    printf 'check\t%s\n' "$(system_check_state)"
    printf 'updates\t%s\n' "$(system_updates_state)"
    printf 'running\t%s\n' "$(system_running_state)"
    printf 'software\t%s\n' "$(system_software_state)"
}
system_updates_state() {   # -> "up to date", "up to date, 3 days ago" past a day since the last fetch, or "0.232 available": from the release tags this clone has fetched; the version itself is about's
    _tuv=$(panel_version); [ -n "$_tuv" ] || { tl 'no release named'; echo; return 0; }
    _tun=$(release_fetched); _tun=${_tun#v}
    if [ -n "$_tun" ] && [ "$_tun" != "$_tuv" ] && [ "$(printf '%s\n%s\n' "$_tuv" "$_tun" | sort -t. -k1,1n -k2,2n -k3,3n | tail -1)" = "$_tun" ]; then tl '%s available' "$_tun"; echo; return 0; fi
    _tud=$(( ($(date +%s) - $(release_fetch_time)) / 86400 ))   # known only as of the last fetch: past a day, how long ago, as the firewall's last state says it
    if [ "$_tud" -ge 1 ]; then printf '%s, %s\n' "$(tl 'up to date')" "$(tln "$_tud" '%s day ago' '%s days ago')"; else tl 'up to date'; echo; fi
}
system_os() { sed -n "s/^$1=//p" "${SPARK_OS_RELEASE:-/etc/os-release}" 2>/dev/null | head -1 | tr -d '"'; }   # system_os KEY -> os-release's value
system_space_state() { _tsh=$(storage_here); case $_tsh in *', '*) printf '%s\n' "${_tsh#*, }" ;; *) tl 'the system disk'; echo ;; esac; }   # -> "120.3 GB free"
system_running_state() {   # -> "3.1 of 15 GB in use": the memory the running programs hold; the processes where no meminfo says it
    _trt=$(system_mem_kb MemTotal); _tra=$(system_mem_kb MemAvailable)
    if [ -n "$_trt" ] && [ -n "$_tra" ]; then _trv=$(LC_ALL=C awk -v t="$_trt" -v a="$_tra" 'BEGIN { printf "%.1f %d", (t - a) / 1048576, t / 1048576 + 0.5 }'); tl '%s of %s gb memory in use' "$(lang_num "${_trv% *}")" "${_trv#* }"; echo; return 0; fi
    _trn=0; for _trp in "$BAR_PROC"/[0-9]*; do [ ! -d "$_trp" ] || _trn=$((_trn + 1)); done; tln "$_trn" '%s process' '%s processes'; echo
}
system_mem_kb() { awk -v k="$1" '$1 == k ":" { print $2; exit }' "$BAR_PROC/meminfo" 2>/dev/null || :; }   # system_mem_kb MemTotal -> kB
system_vram_kb() {   # -> the graphics' own memory in kB, the largest a card says (amdgpu's mem_info_vram_total); nothing under 1 GB
    _tvk=0
    for _tvf in "$BAR_SYS"/class/drm/card[0-9]*/device/mem_info_vram_total; do
        [ -r "$_tvf" ] || continue; read -r _tvb 2>/dev/null < "$_tvf" || continue
        case $_tvb in ''|*[!0-9]*) continue ;; esac
        _tvb=$((_tvb / 1024)); [ "$_tvb" -le "$_tvk" ] || _tvk=$_tvb
    done
    [ "$_tvk" -lt 1048576 ] || printf '%s\n' "$_tvk"
}
system_blocks_kb() {   # -> the memory the kernel manages, in kB: its memory blocks present and online times their size; nothing where it does not say
    _tbs=$(cat "$BAR_SYS/devices/system/memory/block_size_bytes" 2>/dev/null) || return 0
    case $_tbs in ''|*[!0-9a-fA-F]*) return 0 ;; esac
    _tbn=0
    for _tbd in "$BAR_SYS"/devices/system/memory/memory[0-9]*; do
        [ -d "$_tbd" ] || continue
        [ ! -r "$_tbd/online" ] || [ "$(cat "$_tbd/online" 2>/dev/null)" = 1 ] || continue
        _tbn=$((_tbn + 1))
    done
    [ "$_tbn" -gt 0 ] || return 0
    printf '%s\n' "$(( _tbn * (0x$_tbs / 1024) ))"
}
system_memmap_kb() {   # TYPE -> the firmware's memory map in kB: the sum of its regions of TYPE, or the largest with "largest TYPE"; nothing where it cannot be read
    _tml=''; [ "$1" != largest ] || { _tml=1; shift; }
    _tmt=0; _tmr=''
    for _tmd in "$BAR_SYS"/firmware/memmap/[0-9]*; do
        [ -r "$_tmd/type" ] || continue; _tmr=1
        [ "$(cat "$_tmd/type" 2>/dev/null)" = "$1" ] || continue
        _tms=$(cat "$_tmd/start" 2>/dev/null); _tme=$(cat "$_tmd/end" 2>/dev/null)
        case $_tms$_tme in 0x*0x*) ;; *) continue ;; esac
        _tmk=$(( (_tme - _tms + 1) / 1024 ))
        if [ -n "$_tml" ]; then [ "$_tmk" -le "$_tmt" ] || _tmt=$_tmk; else _tmt=$((_tmt + _tmk)); fi
    done
    [ -z "$_tmr" ] || printf '%s\n' "$_tmt"
}
system_set_aside() {   # VRAM_KB -> 0 when the graphics' memory is a share the firmware set aside of the machine's: the firmware's
    # map holds a reserved region of that size, the share and a little of the firmware's own (16910 MiB for 16384 on the
    # box), under 2 GiB more. A card with memory of its own, a reserved region of another size, or a map not read: no.
    # Never claimed where it is not there (purple's line 102); a fit of blocks and share in the map's sum told nothing
    # more, as the blocks are the map's RAM (red on #241)
    _tsr=$(system_memmap_kb largest Reserved); [ -n "$_tsr" ] || return 1
    [ "$_tsr" -ge "$1" ] && [ "$_tsr" -lt $(( $1 + 2097152 )) ]
}
system_details_state() {   # -> "Void Linux, 16 GB memory"; where the firmware sets a share of the machine's memory aside for an
    # integrated GPU, the machine's total first and the share after (the owner's laptop: "128 GB memory, 32 GB of it set
    # aside for the GPU", where MemTotal read 94): the kernel's memory blocks and the share, or "about" where the blocks
    # cannot be read. A card with memory of its own leaves the row as it was
    _tsn=$(system_os NAME); _tsm=$(system_mem_kb MemTotal); _tsv=$(system_vram_kb); _tsk=$(system_blocks_kb)
    _gb() { awk -v k="$1" 'BEGIN { printf "%d", k / 1048576 + 0.5 }'; }
    _tsg=''
    if [ -n "$_tsm" ] && [ -n "$_tsv" ] && system_set_aside "$_tsv"; then
        if [ -n "$_tsk" ]; then _tsg=$(tl '%s gb memory, %s gb of it set aside for the gpu' "$(_gb $((_tsk + _tsv)))" "$(_gb "$_tsv")")
        else _tsg=$(tl 'about %s gb memory, %s gb of it set aside for the gpu' "$(_gb $((_tsm + _tsv)))" "$(_gb "$_tsv")"); fi
    elif [ -n "$_tsm" ]; then _tsg=$(tl '%s gb memory' "$(_gb "$_tsm")"); fi
    printf '%s\n' "${_tsn:-Linux}${_tsg:+, $_tsg}"
}
system_package_count() {   # -> how many packages the package manager has installed, or nothing
    case $PM in
        xbps) xbps-query -l 2>/dev/null | grep -c . ;; apt) dpkg-query -f '.\n' -W 2>/dev/null | grep -c . ;;
        pacman) pacman -Qq 2>/dev/null | grep -c . ;; dnf|zypper) rpm -qa 2>/dev/null | grep -c . ;;
    esac
}
system_software_state() { _tpc=$(panel_cache system.packages 3600 system_package_count); case $_tpc in ''|0|*[!0-9]*) tl 'no package list'; echo ;; *) tln "$_tpc" '%s package' '%s packages'; echo ;; esac; }
provide_system_rows() {   # -> the system section's rows resource: the four, each with its page as children, then about, whose page is the machine's and spark-shell's facts; each with a glance of what it holds (v0.174). No line under a row: its name and state say it
    { system_menu; printf 'about\t%s\n' "$(system_details_state)"; } | jq -Rn '
        def b64: @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_");
        [inputs | split("\t") | {id: ("system:" + .[0]), sign: "blank", text: (if .[0] == "running" then "processes" else .[0] end), tool: null, more: [], columns: [.[1]],
            children: (if .[0] == "about" then "spark-shell://system/rows/details" else "spark-shell://system/rows/" + .[0] end), group: null}
            | .page = ("spark-shell://system/page/" + (.id | b64))]
        | {title: "system", state: "", rows: ., short: [.[].id]}'
}
system_glance() {   # system_glance check|updates|space|running|software|about -> a page of what the row holds now, from what is kept: no check run, no measure made, no license read
    case $1 in
        check) system_glance_check | page_blocks check "$(system_check_state)" ;;
        updates) system_glance_updates | page_blocks updates "$(system_updates_state)" ;;
        space) system_glance_space | page_blocks space "$(system_space_state)" ;;
        running) system_glance_running | page_blocks processes "$(system_running_state)" ;;
        software) system_glance_software | page_blocks software "$(system_software_state)" ;;
        about) system_details_facts | scrub_text | awk -F '\t' '$3 != "" { if ($1 != g) { print "head\t" $1; g = $1 } printf "pair\t%s\t%s\n", $2, $3 }' | page_blocks about "$(system_details_state)" ;;
        *) return 1 ;;
    esac
}
system_glance_check() {   # -> the last check's blocks: when, its problems each with what it says, its fix, what passed
    [ -s "$SYSTEM_CHECK" ] || { printf 'text\t%s\n' "$(tl 'Enter tests the shell, the config files, the desktop and the login')"; return 0; }
    system_check_rows > "$TMP/glance.check"
    _tga=$(sed -n 1p "$SYSTEM_CHECK"); _tgw=''
    case $_tga in ''|*[!0-9]*) ;; *) _tgw=$(date -d "@$_tga" '+%H:%M' 2>/dev/null || date -r "$_tga" '+%H:%M' 2>/dev/null || :) ;; esac
    printf 'fact\t%s\t%s\n' "$(tl 'checked')" "$_tgw"
    printf 'fact\tproblems\t%s\n' "$(grep -cv '^ok	' "$TMP/glance.check" || :)"
    printf 'fact\t%s\t%s\n' "$(tl 'passed')" "$(awk -F '\t' '$1 == "ok" && $4 !~ /^na( |$)/' "$TMP/glance.check" | grep -c . || :)"
    if grep -qv '^ok	' "$TMP/glance.check"; then
        printf 'head\tproblems\n'
        awk -F '\t' '$1 != "ok" { printf "pair\t%s\t%s\n", $3, $4 }' "$TMP/glance.check"
        _tgf=$(awk -F '\t' '$1 != "ok" && $5 != "" { print $5 }' "$TMP/glance.check" | while IFS= read -r _x; do system_fix_command "$_x" || :; done | sort -u | paste -sd, - | sed 's/,/, /g')
        [ -z "$_tgf" ] || printf 'gap\ntext\t%s\n' "$(tl 'the fix: %s' "$_tgf")"
    fi
    printf 'head\t%s\n' "$(tl 'passed')"
    awk -F '\t' '$1 == "ok" && $4 !~ /^na( |$)/ { printf "pair\t%s\t%s\n", $3, $4 }' "$TMP/glance.check" | head -n 12
}
system_glance_updates() {   # -> the releases in use, then what the one in use brought, as its CHANGELOG entry says it
    _tgv=$(panel_version)
    printf 'fact\tspark-shell\tv%s\n' "$_tgv"
    printf 'fact\t%s\t%s\n' "$(tl 'dialog')" "$(system_dialog_version)"
    printf 'fact\tsystem\t%s\n' "$(system_os PRETTY_NAME | scrub_text)"
    [ -n "$_tgv" ] || return 0
    awk -v v="## v$_tgv" '$0 == v { on = 1; next } on && /^## / { exit } on { print }' "$REPO/CHANGELOG.md" 2>/dev/null         | awk 'BEGIN { p = "" } /^- / { if (p != "") print p; p = substr($0, 3); next } /^  / { sub(/^ +/, ""); p = p " " $0; next } END { if (p != "") print p }'         | head -n 6 > "$TMP/glance.notes"
    [ -s "$TMP/glance.notes" ] || return 0
    printf 'head\t%s\n' "$(tl 'what v%s brought' "$_tgv")"
    _tgn=0
    while IFS= read -r _l; do
        [ "$_tgn" = 0 ] || printf 'gap\n'
        printf '%s\n' "$_l" | sed 's/`//g' | wrap_text 64 | sed 's/ *$//; s/^/text\t/'
        _tgn=$((_tgn + 1))
    done < "$TMP/glance.notes"
}
system_glance_space() {   # -> the disk, and the last measure of home's folders and what can be cleaned; never a measure made here
    printf 'fact\tsystem disk\t%s\n' "$(storage_here | sed 's/,.*//')"
    printf 'fact\t%s\t%s\n' "$(tl 'free')" "$(system_space_state | sed 's/ free$//')"
    if [ ! -s "$SYSTEM_SPACE/at" ]; then printf 'text\t%s\n' "$(tl 'not measured yet: Enter measures what uses the disk, your home folder by folder, and what can be cleaned.')"; return 0; fi
    printf 'fact\t%s\t%s\n' "$(tl 'measured')" "$(_t=$(cut -d' ' -f1 "$SYSTEM_SPACE/at"); date -d "@$_t" +%H:%M 2>/dev/null || date -r "$_t" +%H:%M 2>/dev/null || :)"
    printf 'head\t%s\n' "$(tl 'your home')"
    system_space_folders | head -n 8 | while IFS="$TAB" read -r _k _n _p; do printf 'pair\t%s\t%s\n' "$_n" "$(files_size $((_k * 1024)))"; done
    printf 'head\tcleanup\n'
    _k=$(cat "$SYSTEM_SPACE/trash" 2>/dev/null); printf 'pair\ttrash\t%s\n' "$([ -z "$_k" ] || files_size $((_k * 1024)))"
    _k=$(cat "$SYSTEM_SPACE/packages" 2>/dev/null); printf 'pair\tpackage cache\t%s\n' "$([ -z "$_k" ] || files_size $((_k * 1024)))"
}
system_glance_running() {   # -> the memory in use, then the programs that hold the most of it
    system_running_read
    _trt=$(system_mem_kb MemTotal); _tra=$(system_mem_kb MemAvailable)
    [ -z "$_trt" ] || [ -z "$_tra" ] || printf 'fact\tin use\t%s\nfact\t%s\t%s\n' "$(storage_kb $((_trt - _tra)))" "$(tl 'of')" "$(storage_kb "$_trt")"
    printf 'fact\t%s\t%s\n' "$(tl 'programs')" "$(grep -c . "$TMP/running.tsv" || :)"
    printf 'head\t%s\n' "$(tl 'by memory')"
    sort -t "$TAB" -k3,3nr "$TMP/running.tsv" | head -n 12 | while IFS="$TAB" read -r _n _c _p _; do printf 'pair\t%s\t%s\n' "$_n" "$(tl '%s, %s%% cpu' "$(files_size "$_p")" "$_c")"; done
}
system_glance_software() {   # -> the packages' count and manager; the apps, tools and parts where the list is kept fresh, else what Enter reads
    printf 'fact\tpackages\t%s\n' "$(system_software_state | sed 's/ packages$//')"
    printf 'fact\t%s\t%s\n' "$(tl 'manager')" "${PM:-none}"
    if system_sbom_fresh; then
        for _k in app tool part; do printf 'fact\t%ss\t%s\n' "$_k" "$(grep -c "^$_k	" "$SYSTEM_SBOM" || :)"; done
        printf 'head\tapps\n'
        awk -F '\t' '$1 == "app" { printf "pair\t%s\t%s\n", $2, $3 }' "$SYSTEM_SBOM" | head -n 12
    else
        printf 'text\t%s\n' "$(tl 'Enter reads every package and its license: apps, tools and parts, each a list, and an export as CycloneDX.')"
    fi
}
provide_system_page() {   # provide_system_page PATH -> a row's page, a rows resource: check, check/passed
    case $1 in
        check) if [ -n "${SYSTEM_CHECK_WATCHING:-}" ]; then   # the watcher reads and starts nothing
                   if system_check_running; then system_check_waiting; else system_check_page; fi
               elif system_check_start; then system_check_page; else system_check_waiting; fi ;;
        check/passed) system_check_passed ;;
        running) system_running_page ;;
        space) system_space_run; system_space_page ;;
        details) system_details_page ;;
        updates) system_updates_page ;;
        software) system_software_page ;;
        software/apps|software/tools|software/parts) system_software_list "${1#software/}" ;;
        software/downloads) install_record_rows ;;
        *) return 1 ;;
    esac
}
system_check_page() {   # -> the check's page: problems, fixes, passed, check again
    system_check_rows > "$TMP/check.rows"
    _tca=$(sed -n 1p "$SYSTEM_CHECK" 2>/dev/null); _tcw=''
    case $_tca in ''|*[!0-9]*) ;; *) _tcw=$(date -d "@$_tca" '+%H:%M' 2>/dev/null || date -r "$_tca" '+%H:%M' 2>/dev/null || :) ;; esac
    while IFS="$TAB" read -r _tst _tnm _tlb _tdt _tfx; do
        [ "$_tst" != ok ] || continue
        _tfcm=''; _tfcm=$(system_fix_command "$_tfx") || _tfcm=''
        printf '%s\t%s\t%s\t%s\t%s\n' "$_tnm" "$_tlb" "$_tdt" "$_tfx" "$_tfcm"
    done < "$TMP/check.rows" > "$TMP/check.problems"
    _tcp=$(awk -F '\t' '$1 == "ok" && $4 !~ /^na( |$)/' "$TMP/check.rows" | grep -c . || :)
    _tcna=$(awk -F '\t' '$1 == "ok" && $4 ~ /^na( |$)/' "$TMP/check.rows" | grep -c . || :)
    jq -Rn --arg sep "$PANEL_SEP" --arg passed "$_tcp" --arg na "$_tcna" --arg when "$_tcw" --arg state "$(system_check_state)" --slurpfile T "$(lang_json)" \
        --arg passedw "$(tln "$_tcp" '%d passed' '%d passed')" --arg naw "$(tln "$_tcna" '%d not applicable' '%d not applicable')" '
        def tr: ($T[0][.] // .);
        def row($id; $text): {id: $id, sign: "blank", text: $text, tool: null, more: [], columns: [], children: null, group: null};
        def gap($n): row("system:gap:" + $n; "") | .muted = true;
        [inputs | split("\t") | {name: .[0], label: .[1], detail: .[2], fix: .[3], command: .[4]}] as $p
        | [$p[] | . as $x | row("system:problem:" + $x.name; $x.label) | .group = "problems"
            | .columns = [$x.detail + (if $x.command == "" and $x.fix != "" then ": " + $x.fix else "" end)]] as $problems
        | ($p | map(select(.command != "") | .command) | reduce .[] as $c ([]; if index([$c]) then . else . + [$c] end)) as $order
        | [$order[] as $c
            | row("system:fix:" + $c; "fix") | .columns = [$c] | .tool = {name: "system_fix", arguments: {command: $c}}
            | .line = (("fix" | tr) + " " + $sep + " " + ("in a terminal: %s" | tr | sub("%s"; $c)))] as $fixes
        | ($problems
           + (if ($fixes | length) > 0 then [gap("1")] + $fixes else [] end)
           + (if ($problems | length) > 0 then [gap("2")] else [] end)
           + (if $passed != "0" then [row("system:passed"; $passedw) | .children = "spark-shell://system/rows/check/passed"
                | .line = ($passedw + " " + $sep + " " + ("the checks with no problem" | tr))] else [] end)
           + (if $na != "0" then [row("system:na"; $naw) | .muted = true] else [] end)
           + [gap("3"), (row("system:check-again"; "check again") | .columns = (if $when == "" then [] else [("checked at %s" | tr | sub("%s"; $when))] end)
                | .tool = {name: "system_check", arguments: {}} | .line = (("check again" | tr) + " " + $sep + " " + ("runs every test again" | tr)))]) as $rows
        | {title: "check", state: $state, rows: $rows, short: []}' < "$TMP/check.problems"
}
system_check_passed() {   # -> the passed checks as a rows resource
    system_check_rows | awk -F '\t' '$1 == "ok" && $4 !~ /^na( |$)/ { printf "%s\t%s\t%s\n", $2, $3, $4 }' | jq -Rn '
        [inputs | split("\t") | {id: ("system:ok:" + .[0]), sign: "blank", text: .[1], tool: null, more: [], columns: [.[2]], children: null, group: null}]
        | {title: "passed", state: "", rows: ., short: []}'
}
system_rows_of() {   # stdin GROUP<tab>LABEL<tab>VALUE -> rows; an empty VALUE is left out
    jq -Rn '[inputs | split("\t") | select(.[2] != "") | {id: ("system:fact:" + .[1]), sign: "blank", text: .[1], tool: null, more: [],
        columns: [.[2]], children: null, group: (if .[0] == "" then null else .[0] end)}]'
}
system_details_facts() {   # -> GROUP<tab>LABEL<tab>VALUE: the machine, the operating system, the desktop; copy details takes them all, about's page all but battery, screens, spark-shell and spark-dialog (power, display and the spark-shell group say them)
    _tsd=$BAR_SYS/class/dmi/id; _tsv=$(cat "$_tsd/sys_vendor" 2>/dev/null); _tsp=$(cat "$_tsd/product_name" 2>/dev/null)
    case $_tsv in LENOVO) _tsp=$(cat "$_tsd/product_version" 2>/dev/null) ;; ''|'System manufacturer'|'To Be Filled By O.E.M.') ;; *) _tsp="$_tsv $_tsp" ;; esac
    _tsc=$(awk -F ': *' '$1 ~ /^model name/ { print $2; exit }' "$BAR_PROC/cpuinfo" 2>/dev/null | sed 's/([RTMrtm]*)//g; s/ CPU//; s/ @ .*//; s/ with .*//; s/  */ /g; s/ *$//')
    _tsco=$(awk -F ': *' '$1 ~ /^cpu cores/ { print $2; exit }' "$BAR_PROC/cpuinfo" 2>/dev/null || :); _tsth=$(grep -c '^processor' "$BAR_PROC/cpuinfo" 2>/dev/null || :)   # cores where the processor says them, else its threads
    [ -n "$_tsc" ] || _tsc=$(uname -m)
    [ -n "$_tsco" ] || _tsco=$_tsth; [ -z "$_tsco" ] || [ "$_tsco" = 0 ] || _tsc="$_tsc, $(tl '%s cores' "$_tsco")"
    _tst=$(system_mem_kb MemTotal); _tsm=''
    [ -z "$_tst" ] || _tsm=$(tl '%s gb' "$(awk -v k="$_tst" 'BEGIN { printf "%d", k / 1048576 + 0.5 }')")   # the total processes says too
    _tsg=$(for _d in "$BAR_SYS"/class/drm/card[0-9]*; do [ -L "$_d/device/driver" ] && basename "$(readlink "$_d/device/driver")"; done 2>/dev/null | sort -u | paste -sd, - | sed 's/,/, /g')
    _tsv=$(system_vram_kb); [ -z "$_tsv" ] || _tsg="${_tsg:+$_tsg, }$(tl '%s memory' "$(storage_gb "$_tsv")")"
    _tsb=''; for _b in "$BAR_SYS"/class/power_supply/BAT*; do
        [ -r "$_b/capacity" ] || continue; _tsb="$(cat "$_b/capacity")%"
        _tsf=$(cat "$_b/energy_full" 2>/dev/null || cat "$_b/charge_full" 2>/dev/null); _tsfd=$(cat "$_b/energy_full_design" 2>/dev/null || cat "$_b/charge_full_design" 2>/dev/null)
        [ -z "$_tsf" ] || [ -z "$_tsfd" ] || [ "$_tsfd" -le 0 ] 2>/dev/null || _tsb="$_tsb, $(tl 'maximum capacity %s%%' "$(( _tsf * 100 / _tsfd ))")"
        break
    done
    _tsdk=''; storage_df > "$TMP/df.about"; read -r _tsdt _ 2>/dev/null < "$TMP/df.about" && _tsdk=$(storage_gb "$_tsdt")   # the filesystem's size, as storage's system disk says it
    printf 'hardware\tmodel\t%s\nhardware\tprocessor\t%s\nhardware\tmemory\t%s\nhardware\tdisk\t%s\nhardware\tgraphics\t%s\nhardware\tbattery\t%s\n' \
        "$_tsp" "$_tsc" "$_tsm" "$_tsdk" "$_tsg" "$_tsb"
    printf 'operating system\tname\t%s\noperating system\tkernel\t%s\noperating system\tinit\t%s\noperating system\tpackage manager\t%s\noperating system\tuptime\t%s\n' \
        "$(system_os PRETTY_NAME)" "$(uname -r)" "$(init_shape)" "$PM" "$(power_span)"
    _tss=''; _tso=''
    if wm_up; then
        _tss=$(wm_version | jq -r '.human_readable // empty' | awk '{ print $1 }')
        _tso=$(wm_outputs | jq -r '[.[] | select(.active) | .name + " " + (.current_mode.width | tostring) + "x" + (.current_mode.height | tostring)] | join(", ")')
    fi
    _tsk=$(spark_bin); _tskv=''; [ -z "$_tsk" ] || _tskv=$("$_tsk" --version 2>/dev/null | sed -n 's/.*spark \([0-9][0-9.]*\).*/\1/p' | head -1)
    printf 'desktop\t%s\t%s\ndesktop\tscreens\t%s\ndesktop\tspark-shell\t%s\ndesktop\tspark-dialog\t%s\ndesktop\tspark\t%s\n' "$(tl 'sway')" "$_tss" "$_tso" "$(system_release)" "$(system_dialog_version)" "$_tskv"
}
system_release() { _srl=$(panel_version); if [ -n "$_srl" ]; then printf '%s\n' "$_srl"; else tl 'no release named'; echo; fi; }   # -> X.Y.Z as about says it, or no release named (v0.182 to v0.235.1 printed the number twice)
system_dialog_version() { _tdv=$(sed -n 's/^version = "\(.*\)"$/\1/p' "$REPO/component/dialog/Cargo.toml" 2>/dev/null | head -1); printf '%s\n' "$_tdv"; }   # -> the dialog's version as Cargo.toml pins it
system_project_facts() {   # -> GROUP<tab>LABEL<tab>VALUE: spark-shell's own, the release first (spark-shell's, never the dialog's crate)
    _tpv=$(system_release); _tpd=''; _tpr=$(panel_version); [ -z "$_tpr" ] || _tpd=$(release_day "$_tpr")
    _tpp=$REPO; case $_tpp in "$HOME"/*) _tpp="~${_tpp#"$HOME"}" ;; esac
    printf 'spark-shell\tversion\t%s\nspark-shell\treleased\t%s\nspark-shell\tinstall folder\t%s\n' "$_tpv" "$_tpd" "$_tpp"
}
system_details_page() {   # -> about's page, one page that scrolls: spark-shell (version, released, install folder, project, license, credits), the machine's facts in three groups, then copy details
    _tdn=$(grep -c '^- ' "$REPO/CREDITS.md" 2>/dev/null || echo 0)
    { system_project_facts; system_details_facts | awk -F '\t' '!($2 == "battery" || $2 == "screens" || $2 == "spark-shell" || $2 == "spark-dialog")'; } \
        | scrub_text | system_rows_of | jq -c --arg credits "$(tln "$_tdn" '%d project' '%d projects')" '
        def b64: @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_");
        def row($id; $text): {id: $id, sign: "blank", text: $text, tool: null, more: [], columns: [], children: null, group: "spark-shell"};
        (map(select(.group == "spark-shell"))) as $own | (map(select(.group != "spark-shell"))) as $machine
        | $own
          + [(row("system:project"; "project") | .columns = ["github.com/forgewright-ai/spark-shell"] | .tool = {name: "about_site", arguments: {}, said: "open"}),
             (row("system:license"; "license") | .columns = ["GPL-3.0-only"] | .page = ("spark-shell://system/page/" + ("system:license" | b64))),
             (row("system:credits"; "credits") | .columns = [$credits] | .page = ("spark-shell://system/page/" + ("system:credits" | b64)))]
          + $machine
          + [{id: "system:gap:1", sign: "blank", text: "", tool: null, more: [], columns: [], children: null, group: null, muted: true},
             {id: "system:copy-details", sign: "blank", text: "copy details", tool: {name: "system_copy_details", arguments: {}}, more: [], columns: [], children: null, group: null}]
        | {title: "about", state: "", rows: ., short: []}'
}
system_details_text() {   # -> the system's facts as text, a group under its heading, for a bug report: spark-shell's, then the machine's, every one
    { system_project_facts; system_details_facts; } | scrub_text | awk -F '\t' '$3 != "" { if ($1 != g) { if (g != "") print ""; print $1; g = $1 } printf "  %-16s %s\n", $2, $3 }'
}
system_updates_page() {   # -> the updates page: the releases in use as facts, then update spark-shell and update system (v0.182)
    _tuv=$(panel_version); _tud=''
    [ -z "$_tuv" ] || _tud=$(release_day "$_tuv")
    jq -n --arg sep "$PANEL_SEP" --arg v "$(system_release)${_tud:+, released $_tud}" --arg dv "$(system_dialog_version)" \
        --arg sys "$(system_os PRETTY_NAME | scrub_text)${PM:+, $PM}" --arg up "$(pkg_upgrade_said)" --slurpfile T "$(lang_json)" '
        def tr: ($T[0][.] // .);
        def row($id; $text): {id: $id, sign: "blank", text: $text, tool: null, more: [], columns: [], children: null, group: null};
        [(row("system:fact:spark-shell"; "spark-shell") | .columns = [$v]),
         (if $dv == "" then empty else (row("system:fact:spark-dialog"; "spark-dialog") | .columns = [$dv]) end),
         (row("system:fact:system"; "system") | .columns = [if $up == "" then $sys + " " + $sep + ("no supported package manager here" | tr) else $sys end]),
         (row("system:gap:1"; "") | .muted = true),
         (row("system:update"; "update spark-shell") | .tool = {name: "system_update", arguments: {}} | .line = (("update spark-shell" | tr) + " " + $sep + " " + ("in a terminal: %s" | tr | sub("%s"; "spark-shell update")))),
         (if $up == "" then empty else (row("system:update-system"; "update system") | .tool = {name: "system_update_system", arguments: {}}
             | .line = (("update system" | tr) + " " + $sep + " " + ("in a terminal: %s" | tr | sub("%s"; $up)))) end)]
        | {title: "updates", state: "", rows: ., short: []}'
}
SYSTEM_SBOM=$STATE_DIR/system/sbom   # the installed list, kept for an hour: reading every license takes seconds
system_sbom_fresh() { _tsbt=$(stat -c %Y "$SYSTEM_SBOM" 2>/dev/null || echo 0); [ -s "$SYSTEM_SBOM" ] && [ $(( $(date +%s) - _tsbt )) -lt 3600 ]; }
system_sbom_warm() {   # the list built ahead in the background when the kept one is old; its own TMP
    system_sbom_fresh && return 0
    mkdir_private "$STATE_DIR/system"; lock_take "$SYSTEM_SBOM.lock" || return 0
    ( TMP=$(mktemp -d) && { sbom_collect >/dev/null 2>&1 || :; [ ! -s "$TMP/sbom" ] || mv "$TMP/sbom" "$SYSTEM_SBOM"; rm -rf "$TMP"; }; lock_drop "$SYSTEM_SBOM.lock" ) </dev/null >/dev/null 2>&1 3>&- 4<&- 5>&- &
}
system_sbom() {   # -> $TMP/sbom, the kept list; one being built ahead is waited for, 9 seconds at most, else built now; 1 when
    # there is none, $TMP/late naming a manager that did not answer in time
    _tsbw=0; while [ -e "$SYSTEM_SBOM.lock" ] && [ "$_tsbw" -lt 45 ]; do sleep 0.2; _tsbw=$((_tsbw + 1)); done
    if system_sbom_fresh; then cp "$SYSTEM_SBOM" "$TMP/sbom"; return 0; fi
    sbom_collect 2>/dev/null || :
    [ -s "$TMP/sbom" ] || return 1
    mkdir_private "$STATE_DIR/system"; cp "$TMP/sbom" "$SYSTEM_SBOM"
}
system_software_page() {   # -> apps, tools and parts, each its count and its list; export
    system_sbom || {
        if [ -s "$TMP/late" ]; then _tsw=$(tl '%s did not answer in %s seconds; open the page again to try once more' "$(cat "$TMP/late")" "$SBOM_SECONDS")
        else _tsw=$(tl 'no supported package manager here'); fi
        jq -n --arg w "$_tsw" '{title: "software", state: "", rows: [{id: "system:fact:none", sign: "blank", text: $w, tool: null, more: [], columns: [], children: null, group: null, muted: true}], short: []}'; return 0; }
    jq -n --arg sep "$PANEL_SEP" --argjson dl "$(install_record_count)" --arg a "$(grep -c '^app	' "$TMP/sbom" || :)" --arg t "$(grep -c '^tool	' "$TMP/sbom" || :)" --arg p "$(grep -c '^part	' "$TMP/sbom" || :)" --slurpfile T "$(lang_json)" '
        def tr: ($T[0][.] // .);
        def row($id; $text): {id: $id, sign: "blank", text: $text, tool: null, more: [], columns: [], children: null, group: null};
        def kind($k; $n; $what): row("system:software:" + $k; $k) | .columns = [$n] | .children = ("spark-shell://system/rows/software/" + $k) | .line = (($k | tr) + " " + $sep + " " + ($what | tr));
        [kind("apps"; $a; "packages with a desktop entry"), kind("tools"; $t; "packages with commands"), kind("parts"; $p; "libraries and data"),
         (row("system:gap:1"; "") | .muted = true),
         (row("system:export"; "export") | .columns = ["CycloneDX 1.5"] | .tool = {name: "system_export", arguments: {}} | .line = (("export" | tr) + " " + $sep + " " + ("save the list as a CycloneDX file" | tr)))]
        + (if $dl > 0 then [row("system:gap:2"; "") | .muted = true, (row("system:software:downloads"; "downloaded programs") | .columns = [$dl | tostring] | .children = "spark-shell://system/rows/software/downloads")] else [] end)   # the record, the person alone (src/install.sh)
        | {title: "software", state: "", rows: ., short: []}'
}
system_software_list() {   # system_software_list apps|tools|parts -> the packages of that kind, a row each
    system_sbom || return 1
    _tsk=${1%s}
    awk -F '\t' -v k="$_tsk" '$1 == k { printf "%s\t%s\t%s\n", $2, $3, $4 }' "$TMP/sbom" | scrub_text | jq -Rn --arg k "$_tsk" --arg l "$1" --arg sep "$PANEL_SEP" --arg none "$(case $1 in apps) tl 'no apps here' ;; tools) tl 'no tools here' ;; *) tl 'no parts here' ;; esac)" '
        def b64: @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_");
        [inputs | split("\t") | ("system:package:" + $k + ":" + .[0]) as $id
            | {id: $id, sign: "blank", text: .[0], tool: null, more: [], columns: [.[1]], children: null, group: null, object: true,
               line: ([.[0], .[1], .[2]] | map(select(. != "" and . != "?")) | join(" " + $sep + " ")), page: ("spark-shell://system/page/" + ($id | b64))}]
        | if length == 0 then [{id: "system:fact:none", sign: "blank", text: $none, tool: null, more: [], columns: [], children: null, group: null, muted: true}] else . end   # none of a kind says so (line 163)
        | {title: $l, state: "", rows: ., short: []}'
}
system_package_page() {   # system_package_page KIND:NAME -> a package's page
    system_sbom || return 1
    _tpk=${1%%:*}; _tpn=${1#*:}
    awk -F '\t' -v k="$_tpk" -v n="$_tpn" '$1 == k && $2 == n { print; exit }' "$TMP/sbom" > "$TMP/package.one"
    [ -s "$TMP/package.one" ] || return 1
    IFS="$TAB" read -r _ _ _tpv _tpl _ _tpd _tpc _ < "$TMP/package.one"
    case $_tpk in app) _tpt=app ;; tool) _tpt=tool ;; *) _tpt=part ;; esac
    printf '%s\t%s\n%s\t%s\nlicense\t%s\n%s\t%s\n%s\t%s\n%s\t%s\n' "$(tl 'description')" "$_tpd" "$(tl 'version')" "$_tpv" "$(printf '%s' "$_tpl" | sed 's/^?$//')" "$(tl 'commands')" "$(printf '%s' "$_tpc" | tr ' ' '\n' | sed 's|.*/||' | paste -sd' ' -)" "$(tl 'type')" "$_tpt" "$(tl 'source')" "$PM" | page_of "$_tpn" ''
}
SYSTEM_SPACE=$STATE_DIR/system/space   # the last measure: at (the epoch, then done or part), home, cache (du's KB<tab>PATH lines), trash, packages (KB)
SYSTEM_SPACE_FRESH=60                 # a measure younger than this many seconds is read, not made again
SYSTEM_SPACE_WAIT=8                   # seconds a measure may take: the page's read is answered within the dialog's 10
system_package_cache() {   # -> the package manager's download cache, or nothing
    case $PM in
        xbps) echo /var/cache/xbps ;; apt) echo /var/cache/apt/archives ;; pacman) echo /var/cache/pacman/pkg ;;
        dnf) if [ -d /var/cache/libdnf5 ]; then echo /var/cache/libdnf5; else echo /var/cache/dnf; fi ;; zypper) echo /var/cache/zypp/packages ;;
    esac
}
system_cache_dir() { printf '%s\n' "${XDG_CACHE_HOME:-$HOME/.cache}"; }
system_trash_dir() { printf '%s\n' "${XDG_DATA_HOME:-$HOME/.local/share}/Trash"; }
system_tilde() {   # system_tilde PATH -> the path with your home as ~
    _ttr=$(files_home_root)
    case $1 in "$HOME"|"$_ttr") echo '~' ;; "$HOME"/*) printf '%s/%s\n' '~' "${1#"$HOME"/}" ;; "$_ttr"/*) printf '%s/%s\n' '~' "${1#"$_ttr"/}" ;; *) printf '%s\n' "$1" ;; esac
}
system_space_measure() {   # the measure made now, SYSTEM_SPACE_WAIT seconds at most, the four du side by side
    mkdir -p "$SYSTEM_SPACE"
    _tsk=$(system_package_cache)
    { timeout "$SYSTEM_SPACE_WAIT" du -x -d1 -k "$(files_home_root)" > "$SYSTEM_SPACE/home.new" 2>/dev/null; echo $? > "$SYSTEM_SPACE/home.rc"; } & _tm1=$!
    { timeout "$SYSTEM_SPACE_WAIT" du -x -d1 -k "$(system_cache_dir)" > "$SYSTEM_SPACE/cache.new" 2>/dev/null || :; } & _tm2=$!
    { timeout "$SYSTEM_SPACE_WAIT" du -sk "$(system_trash_dir)" 2>/dev/null | cut -f1 > "$SYSTEM_SPACE/trash.new" || :; } & _tm3=$!
    { [ -z "$_tsk" ] || timeout "$SYSTEM_SPACE_WAIT" du -sk "$_tsk" 2>/dev/null | cut -f1 > "$SYSTEM_SPACE/packages.new" || :; } & _tm4=$!
    wait "$_tm1" "$_tm2" "$_tm3" "$_tm4" 2>/dev/null || :   # these four alone: a provider may have a watcher in the background
    for _f in home cache trash packages; do
        if [ -f "$SYSTEM_SPACE/$_f.new" ]; then mv -f "$SYSTEM_SPACE/$_f.new" "$SYSTEM_SPACE/$_f"; else : > "$SYSTEM_SPACE/$_f"; fi
    done
    _tmd='done'; [ "$(cat "$SYSTEM_SPACE/home.rc" 2>/dev/null)" != 124 ] || _tmd='part'   # 124 is timeout's own exit: du was stopped
    printf '%s %s\n' "$(date +%s)" "$_tmd" > "$SYSTEM_SPACE/at"
}
system_space_run() {   # the measure made now, unless the kept one is fresh
    _tsa=$(cut -d' ' -f1 "$SYSTEM_SPACE/at" 2>/dev/null)
    case $_tsa in ''|*[!0-9]*) _tsa=0 ;; esac
    [ $(( $(date +%s) - _tsa )) -lt "$SYSTEM_SPACE_FRESH" ] || system_space_measure
}
system_space_folders() {   # -> KB<tab>NAME<tab>PATH, home's folders, the largest first; the app caches left out, the trash taken out of its folder
    _tfr=$(files_home_root); _tfc=$(realpath "$(system_cache_dir)" 2>/dev/null || system_cache_dir); _tft=$(realpath "$(system_trash_dir)" 2>/dev/null || system_trash_dir)
    awk -F '\t' -v root="$_tfr" -v cache="$_tfc" -v trash="$_tft" -v tk="$(cat "$SYSTEM_SPACE/trash" 2>/dev/null)" '
        $2 == root || $2 == cache { next }
        { k = $1; if (tk != "" && index(trash "/", $2 "/") == 1) k -= tk; if (k < 0) k = 0; n = $2; sub(/.*\//, "", n); printf "%d\t%s\t%s\n", k, n, $2 }' "$SYSTEM_SPACE/home" 2>/dev/null | sort -t "$TAB" -k1,1nr
}
system_space_loose() {   # -> the KB of the files directly in home: the whole, less its folders; nothing when the measure did not end
    [ "$(cut -d' ' -f2 "$SYSTEM_SPACE/at" 2>/dev/null)" = 'done' ] || return 0
    awk -F '\t' -v root="$(files_home_root)" '$2 == root { t = $1; next } { s += $1 } END { if (t != "") { d = t - s; print (d < 0 ? 0 : d) } }' "$SYSTEM_SPACE/home" 2>/dev/null
}
SYSTEM_SPACE_SHOWN=6   # home's folders listed by name; the rest are one row
system_space_page() {   # -> the space page: the disk, cleanup, home's folders, measure again
    _tsp=$(cut -d' ' -f2 "$SYSTEM_SPACE/at" 2>/dev/null); _tsw=$(cut -d' ' -f1 "$SYSTEM_SPACE/at" 2>/dev/null)
    system_space_folders > "$TMP/space.folders"
    _tsc=$(awk -F '\t' -v c="$(realpath "$(system_cache_dir)" 2>/dev/null || system_cache_dir)" '$2 == c { print $1 }' "$SYSTEM_SPACE/cache" 2>/dev/null)
    while IFS="$TAB" read -r _k _n _p; do
        _h=''; case $_n in .*) _h=1 ;; esac
        printf '%s\t%s\t%s\t%s\t%s\n' "$_n" "$(files_size $((_k * 1024)))" "$_h" "$(files_uri "$_p")" "$(system_tilde "$_p")"
    done < "$TMP/space.folders" > "$TMP/space.rows"
    _tsl=$(system_space_loose)
    jq -Rn --arg sep "$PANEL_SEP" --arg disk "$(storage_here)" --arg shown "$SYSTEM_SPACE_SHOWN" \
        --arg trash "$(_k=$(cat "$SYSTEM_SPACE/trash" 2>/dev/null); [ -z "$_k" ] || files_size $((_k * 1024)))" \
        --arg pkg "$(_k=$(cat "$SYSTEM_SPACE/packages" 2>/dev/null); [ -z "$_k" ] || files_size $((_k * 1024)))" --arg clean "$(pkg_clean_said)" \
        --arg cache "$([ -z "$_tsc" ] || files_size $((_tsc * 1024)))" --arg cached "$(system_tilde "$(system_cache_dir)")" \
        --arg loose "$([ -z "$_tsl" ] || files_size $((_tsl * 1024)))" --arg home "$(files_uri "$(files_home_root)")" \
        --arg rest "$(awk -F '\t' -v n="$SYSTEM_SPACE_SHOWN" 'NR > n { c++; k += $1 } END { if (c) printf "%d\t%d\n", c, k }' "$TMP/space.folders")" \
        --arg restsize "$(awk -F '\t' -v n="$SYSTEM_SPACE_SHOWN" 'NR > n { k += $1 } END { print k * 1024 }' "$TMP/space.folders" | { read -r _b; files_size "${_b:-0}"; })" \
        --arg part "$_tsp" --arg more1 "$(tl '1 more folder')" --arg moren "$(tl '%s more folders')" --slurpfile T "$(lang_json)" --arg at "$([ -z "$_tsw" ] || date -d "@$_tsw" +%H:%M 2>/dev/null || date -r "$_tsw" +%H:%M 2>/dev/null)" '
        def tr: ($T[0][.] // .);
        def b64: @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_");
        def row($id; $text): {id: $id, sign: "blank", text: $text, tool: null, more: [], columns: [], children: null, group: null};
        [inputs | split("\t") | {name: .[0], size: .[1], hidden: (.[2] == "1"), uri: .[3], path: .[4]}] as $f
        | ($shown | tonumber) as $n
        | [(row("system:fact:system disk"; "system disk") | .columns = [if $disk == "" then "?" else $disk end]),
           (row("system:trash"; "trash") | .group = "cleanup" | .columns = [$trash] | .children = "spark-shell://files/rows/trash"
               | .line = (("trash" | tr) + " " + $sep + " " + ("open in files to restore or empty" | tr))),
           (if $clean == "" then empty else (row("system:clean-packages"; "package cache") | .group = "cleanup" | .columns = [$pkg]
               | .tool = {name: "system_clean_packages", arguments: {}} | .line = (("package cache" | tr) + " " + $sep + " " + ("clean: %s" | tr | sub("%s"; $clean)))) end),
           (row("system:caches"; "app caches") | .group = "cleanup" | .columns = [$cache] | .page = ("spark-shell://system/page/" + ("system:space:caches" | b64))
               | .line = (("app caches" | tr) + " " + $sep + " " + ("%s by folder" | tr | sub("%s"; $cached)))),
           ($f[:$n][] | . as $d | ("system:folder:" + $d.name) as $id
               | row($id; $d.name) | .group = "home" | .columns = [$d.size] | .object = true
               | .line = ([$d.name, $d.size, (if $d.hidden then ("hidden folder" | tr) else ("folder" | tr) end)] | join(" " + $sep + " "))
               | .page = ("spark-shell://system/page/" + ($id | b64))
               | (if $d.hidden then . else .children = $d.uri end)),
           (if $loose == "" then empty else (row("system:folder:~"; ("files in home" | tr)) | .group = "home" | .columns = [$loose] | .children = $home | .object = true
               | .line = (("files in home" | tr) + " " + $sep + " " + $loose + " " + $sep + " " + ("files directly in ~" | tr))) end),
           (if $rest == "" then empty else ($rest | split("\t")) as $r | (row("system:space:more"; (if $r[0] == "1" then $more1 else ($moren | sub("%s"; $r[0])) end)) | .group = "home" | .columns = [$restsize]) end),
           (if $part == "part" then (row("system:space:part"; "some folders took too long to measure") | .group = "home" | .muted = true) else empty end),
           (row("system:gap:1"; "") | .muted = true),
           (row("system:measure"; "measure again") | .columns = [if $at == "" then ("not measured yet" | tr) else ("measured at %s" | tr | sub("%s"; $at)) end]
               | .tool = {name: "system_measure", arguments: {}} | .line = (("measure again" | tr) + " " + $sep + " " + ("what uses the disk now" | tr)))]
        | {title: "space", state: (if $disk == "" then "" else ($disk | sub("^[^,]*, "; "")) end), rows: ., short: []}' < "$TMP/space.rows"
}
system_space_view() {   # system_space_view caches|folder:NAME -> a page of its largest folders; a home folder is measured now
    case $1 in
        caches) _tvp=$(realpath "$(system_cache_dir)" 2>/dev/null || system_cache_dir); cp "$SYSTEM_SPACE/cache" "$TMP/view.du" 2>/dev/null || : > "$TMP/view.du"; _tvt='app caches' ;;
        folder:?*) _tvn=${1#folder:}; case $_tvn in */*|.|..) return 1 ;; esac
            _tvp=$(files_home_root)/$_tvn; [ -d "$_tvp" ] || return 1; _tvt=$_tvn
            timeout 5 du -x -d1 -k "$_tvp" > "$TMP/view.du" 2>/dev/null || : ;;   # stopped at 5 seconds, the folder's own total is missing: said below
        *) return 1 ;;
    esac
    _tvk=$(awk -F '\t' -v p="$_tvp" '$2 == p { print $1 }' "$TMP/view.du")
    _tvw="$([ -z "$_tvk" ] || files_size $((_tvk * 1024))) in $(system_tilde "$_tvp")"; [ -n "$_tvk" ] || _tvw="$(system_tilde "$_tvp"), measured in part"
    awk -F '\t' -v p="$_tvp" '$2 != p { n = $2; sub(/.*\//, "", n); printf "%d\t%s\n", $1, n }' "$TMP/view.du" | sort -t "$TAB" -k1,1nr | head -12 \
        | while IFS="$TAB" read -r _k _n; do printf '%s\t%s\n' "$_n" "$(files_size $((_k * 1024)))"; done | page_of "$_tvt" "$_tvw"
}
system_running_read() {   # -> $TMP/running.tsv, the programs now, sway's windows by process id
    : > "$TMP/running.windows"
    ! wm_up || wm_tree | jq -r '.. | objects | select((.type == "con" or .type == "floating_con") and (.pid // 0) > 0) | "\(.pid)\t\(.id)"' > "$TMP/running.windows" 2>/dev/null || :
    python3 -I "$REPO/lib/running.py" list "$BAR_PROC" "$TMP/running.state" "$TMP/running.windows" > "$TMP/running.tsv" 2>/dev/null
}
system_users() { awk -F: '{ printf "%s\t%s\n", $3, $1 }' /etc/passwd 2>/dev/null | jq -Rn '[inputs | split("\t") | {(.[0]): .[1]}] | add // {}'; }   # -> {"0": "root",...}
SYSTEM_KEEP="$WM_OWN $TERM_OWN spark-shell spark-dialog spark-bar spark-winpad spark-wallpaper spark-guard spark-notify spark-notices spark-hold dbus-daemon dbus-run-session pipewire pipewire-pulse wireplumber Xwayland xdg-desktop-portal xdg-desktop-portal-wlr xdg-desktop-portal-gtk gnome-keyring-daemon"   # never ended from here, and never stopped by the memory guard: the desktop's own parts and the dialog
system_running_page() {   # -> every program, the busiest first, with put in front and end; then the memory guard, on or off, with its floor
    system_end_left_mend
    system_running_read
    jq -Rn --arg sep "$PANEL_SEP" --arg me "$(id -u)" --argjson users "$(system_users)" --arg keep " $SYSTEM_KEEP " --arg left "$(cat "$(system_kept end.left.name)" 2>/dev/null)" --arg state "$(system_running_state)" --slurpfile T "$(lang_json)" --arg p1 "$(tl '1 process')" --arg pn "$(tl '%s processes')" --arg pt "${LANG_POINT:-.}" --arg guard "$(memory_state)" --arg floor "$(memory_floor_said)" '
        def tr: ($T[0][.] // .);
        def procs($n): if $n == "1" then $p1 else ($pn | sub("%s"; $n)) end;
        def b64: @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_");
        def one: (. * 10 | round) as $t | "\($t / 10 | floor)\($pt)\($t % 10)";
        def size: if . < 1024 then "\(.) B" elif . < 1048576 then "\(. / 1024 | floor) KB" elif . < 1073741824 then "\(. / 1048576 | one) MB" else "\(. / 1073741824 | one) GB" end;
        [inputs | split("\t") | {name: .[0], cpu: (.[1] | tonumber), private: (.[2] | tonumber), count: .[4], uids: (.[5] | split(",")), window: .[9]}
            | . as $g | ($g.uids == [$me]) as $mine | ("system:program:" + $g.name) as $id
            | ($g.uids | map($users[.] // .) | join(", ")) as $who
            | {id: $id, sign: "blank", text: $g.name, more: [], children: null, group: null, object: true,
               columns: ["\($g.cpu)%", ($g.private | size)],
               wide: ["\($g.cpu)% cpu", ($g.private | size), procs($g.count)],
               line: ([$g.name, "\($g.cpu)% cpu", ($g.private | size), procs($g.count)]
                   + (if $mine then [] else [("user %s" | tr | sub("%s"; $who))] end) | join(" " + $sep + " ")),
               page: ("spark-shell://system/page/" + ($id | b64)),
               tool: (if $g.window != "" then {name: "system_front", arguments: {name: $g.name}, said: ("put in front" | tr)} else null end)}
            | .more = (if $mine and ($keep | contains(" " + $g.name + " ") | not) then [{name: "system_end", arguments: {name: $g.name}, said: ("end" | tr)}]
                       + (if $left == $g.name then [{name: "system_force", arguments: {name: $g.name}, said: ("force" | tr)}] else [] end) else [] end)]
        + [{id: "system:gap:1", sign: "blank", text: "", tool: null, more: [], columns: [], children: null, group: null, muted: true},
           {id: "system:memory-guard", sign: "blank", text: ("memory guard" | tr), more: [], children: null, group: null,
            columns: [($guard | tr)], wide: ([($guard | tr)] + (if $guard == "on" and $floor != "" then [$floor] else [] end)),
            line: ([("memory guard" | tr), ($guard | tr)] + (if $guard == "on" and $floor != "" then [$floor] else [] end) | join(" " + $sep + " ")),
            tool: null, row_kind: "switch", switch: {on: ($guard == "on"), turn_on: {name: "system_memory_guard", arguments: {state: "on"}}, turn_off: {name: "system_memory_guard", arguments: {state: "off"}}}}]
        | {title: "processes", state: $state, rows: ., short: []}' < "$TMP/running.tsv"
}
system_program() {   # system_program NAME -> its line of the last read (read now when there is none)
    [ -s "$TMP/running.tsv" ] || system_running_read
    awk -F '\t' -v n="$1" '$1 == n { print; exit }' "$TMP/running.tsv"
}
system_program_page() {   # system_program_page NAME -> a program's page
    _tpl=$(system_program "$1"); [ -n "$_tpl" ] || return 1
    printf '%s\n' "$_tpl" > "$TMP/program.one"
    IFS="$TAB" read -r _tpn _tpc _tpp _tpr _tpk _tpu _tps _tpi _tpm _ < "$TMP/program.one"
    _tpw=$(printf '%s\n' "$_tpu" | tr ',' '\n' | while read -r _u; do if [ "$_u" = "$(id -u)" ]; then echo you; else awk -F: -v u="$_u" '$3 == u { print $1; f = 1 } END { if (!f) print "user " u }' /etc/passwd; fi; done | paste -sd, - | sed 's/,/, /g')
    _tpd=$(printf '%s' "$_tpi" | awk -v mw="$(tl 'and %s more' '%d')" '{ s = ""; for (i = 1; i <= NF && i <= 4; i++) s = s (i > 1 ? ", " : "") $i; if (NF > 4) s = s " " sprintf(mw, NF - 4); print s }')
    _tpt=$(date -d "@$_tps" '+%H:%M' 2>/dev/null || date -r "$_tps" '+%H:%M' 2>/dev/null || :)
    [ "$(date -d "@$_tps" +%F 2>/dev/null)" = "$(date +%F)" ] || _tpt=$(when_said "$_tps" '%e %b %H:%M' | sed 's/^ *//' || :)
    printf '%s\t%s\n%s\t%s\n%s\t%s\n%s\t%s\ncpu\t%s%%\nmemory\t%s\n%s\t%s\n' "$(tl 'processes')" "$_tpk" "$(tl 'ids')" "$_tpd" "$(tl 'user')" "$_tpw" "$(tl 'started')" "$_tpt" "$_tpc" "$(tl '%s private, %s resident' "$(files_size "$_tpp")" "$(files_size "$_tpr")")" "$(tl 'command')" "$_tpm" | page_of "$_tpn" ''
}
system_dialog_tree() {   # -> the pids never ended from here: this provider's ancestors, and everything under the dialog
    _tdp=$$; _tdd=''
    while [ -n "$_tdp" ] && [ "$_tdp" != 0 ] && [ "$_tdp" != 1 ]; do
        echo "$_tdp"
        [ "$(cat "$BAR_PROC/$_tdp/comm" 2>/dev/null)" != spark-dialog ] || _tdd=$_tdp
        _tdp=$(awk '{ sub(/^.*\) /, ""); print $2 }' "$BAR_PROC/$_tdp/stat" 2>/dev/null)
    done
    [ -z "$_tdd" ] || python3 -I "$REPO/lib/running.py" tree "$BAR_PROC" "$_tdd" 2>/dev/null
}
# ending a program: its processes of yours and everything they started, as lib/running.py plans it. A tree that holds
# another person's process or one of the kept names is refused whole; the dialog's own processes are left out. The
# plan is a file of PID<tab>START<tab>NAME lines: before each signal a pid's start time is read again, and one that
# changed, or whose name or person changed (a pid lives on through an exec), is another process now, skipped and said. Nothing of it is kept beyond the provider's own folder
system_kept() { printf '%s/spark-shell-%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}" "$1"; }   # system_kept NAME -> a step's record the rows
# read again: the session's runtime folder, as the pid files are. A step's own folder goes with its process, and the
# dialog's steps, its rows and the watcher that keeps them fresh are not one process (the force quit proof, #279)
system_end_plan() {   # system_end_plan NAME -> $TMP/end.plan; else why not, one line, and 1
    system_dialog_tree | sort -u > "$TMP/end.spared"
    printf '%s\n' $SYSTEM_KEEP > "$TMP/end.kept"
    if _tep=$(python3 -I "$REPO/lib/running.py" plan "$BAR_PROC" "$1" "$(id -u)" "$TMP/end.kept" "$TMP/end.spared" 2>/dev/null); then printf '%s\n' "$_tep" > "$TMP/end.plan"; return 0; fi
    case $_tep in
        spared) echo "$(tl '%s is part of the dialog: Esc closes it' "$1")" ;;
        init) echo "$(tl '%s is the system itself and is never ended here' "$1")" ;;
        other"$TAB"*) echo "$(tl '%s runs a process of another user (%s) and cannot be ended here' "$1" "$(awk -F: -v u="${_tep#*"$TAB"}" '$3 == u { print $1; f = 1 } END { if (!f) print "user " u }' /etc/passwd)")" ;;
        kept"$TAB"*) echo "$(tl '%s runs %s, which is part of the desktop: it cannot be ended here' "$1" "${_tep#*"$TAB"}")" ;;
        *) echo "$(tl '%s is not running' "$1")" ;;
    esac
    return 1
}
system_end_signal() { python3 -I "$REPO/lib/running.py" signal "$BAR_PROC" "$1" "$(id -u)" 2>/dev/null < "$2" || printf '0\t0\tnone\n'; }   # system_end_signal TERM|KILL PLAN -> SENT<tab>SKIPPED<tab>HOW
system_end_wait() {   # system_end_wait PLAN TICKS -- until nothing of PLAN runs, a fifth of a second a tick; else what is left in end.left (system_kept), and 1;
    # 2 when it could not be read or written, end.left as it was. Its file is its own, beside end.left so the mv is
    # one rename, private as mktemp makes it (it names your processes): the rows' read and their watcher run this at
    # once, and with one shared file one emptied the other's, which then dropped the record while the program ran,
    # and force was refused (#369's release run). The file is named by the process that writes it (not $$: a
    # subshell's is its parent's), and one whose process is gone, stopped mid-read, is removed here
    _tewp=$(exec sh -c 'echo "$PPID"')
    for _tewf in "$(system_kept end.left)".*.*; do
        _tewo=${_tewf#"$(system_kept end.left)".}; _tewo=${_tewo%%.*}
        case $_tewo in ''|*[!0-9]*) continue ;; esac
        kill -0 "$_tewo" 2>/dev/null || rm -f "$_tewf"
    done
    _tww=0; _tewf=$(mktemp "$(system_kept "end.left.$_tewp.XXXXXX")") || return 2
    while :; do
        python3 -I "$REPO/lib/running.py" left "$BAR_PROC" 2>/dev/null < "$1" > "$_tewf" || { rm -f "$_tewf"; return 2; }
        [ -s "$_tewf" ] || break   # running.py read every pid of the plan as ended
        [ "$_tww" -lt "$2" ] || { mv "$_tewf" "$(system_kept end.left)" || { rm -f "$_tewf"; return 2; }; return 1; }
        sleep 0.2; _tww=$((_tww + 1))
    done
    rm -f "$_tewf"
}
system_end_left_mend() {   # what an end left has ended since: the record goes, and no force is offered
    [ ! -s "$(system_kept end.left)" ] || ! system_end_wait "$(system_kept end.left)" 0 || rm -f "$(system_kept end.left)" "$(system_kept end.left.name)"
}
system_end_also() {   # system_end_also NAME SENT<tab>SKIPPED -> what more the receipt says: a pid that was another process by then, and what of the name runs outside what was ended
    _tak=$(printf '%s\n' "$2" | cut -f2); [ "${_tak:-0}" = 0 ] || printf '; %s' "$(tln "$_tak" '%s id was another process by then and was left alone' '%s ids were other processes by then and were left alone')"
    _tas=$(python3 -I "$REPO/lib/running.py" strays "$BAR_PROC" "$1" "$(id -u)" 2>/dev/null < "$TMP/end.plan") || _tas=0
    [ "${_tas:-0}" = 0 ] || printf '; %s' "$(tln "$_tas" '%s more of it is still running, started outside what was ended' '%s more of it are still running, started outside what was ended')"
}
system_gate() {   # system_gate ACTION [ARG] -> ARG as the step takes it (exit 0), or why not (exit 1)
    case $1 in
        check|copy-details|update|export|measure) echo ''; return 0 ;;
        clean-packages) [ -n "$(pkg_clean_said)" ] || { echo "$(tl 'no supported package manager here')"; return 1; }; echo ''; return 0 ;;
        update-system) [ -n "$(pkg_upgrade_said)" ] || { echo "$(tl 'no supported package manager here')"; return 1; }; echo ''; return 0 ;;
        front) _tgl=$(system_program "$2"); [ -n "$_tgl" ] || { echo "$(tl '%s is not running' "$2")"; return 1; }
            [ -n "$(printf '%s' "$_tgl" | cut -f10)" ] || { echo "$(tl '%s has no window' "$2")"; return 1; }
            printf '%s\n' "$2"; return 0 ;;
        end) case " $SYSTEM_KEEP " in *" $2 "*) case $2 in sway) echo "$(tl 'sway is the desktop: use log out in power')" ;; spark-dialog) echo "$(tl 'the dialog closes with Esc')" ;; ${TERM_OWN% *}|${TERM_OWN#* }) echo "$(tl '%s is the terminal, every window of it: close the window instead' "$2")" ;; *) echo "$(tl '%s is part of the desktop: use log out in power' "$2")" ;; esac; return 1 ;; esac
            system_running_read; _tgl=$(system_program "$2"); [ -n "$_tgl" ] || { echo "$(tl '%s is not running' "$2")"; return 1; }
            _tgu=$(printf '%s' "$_tgl" | cut -f6)
            [ "$_tgu" = "$(id -u)" ] || { echo "$2 belongs to $(printf '%s\n' "$_tgu" | tr ',' '\n' | grep -vx "$(id -u)" | head -1 | while read -r _u; do awk -F: -v u="$_u" '$3 == u { print $1; f = 1 } END { if (!f) print "user " u }' /etc/passwd; done) and cannot be ended here"; return 1; }
            system_end_plan "$2" || return 1   # every refusal before the yes
            printf '%s\n' "$2"; return 0 ;;
        force) [ -s "$(system_kept end.left)" ] && [ "$(cat "$(system_kept end.left.name)" 2>/dev/null)" = "$2" ] || { echo "$(tl 'nothing of %s is left to force: end it first' "$2")"; return 1; }
            printf '%s\n' "$2"; return 0 ;;
        memory-guard) case ${2:-} in on|off) printf '%s\n' "$2"; return 0 ;; esac; echo "$(tl 'memory guard takes on or off')"; return 1 ;;
        fix) _tgc=$(system_fix_command "$2") || { echo "$(tl '%s is not a fix the last check gave' "$2")"; return 1; }
            system_check_rows | while IFS="$TAB" read -r _tst _tnm _tlb _tdt _tfx; do [ "$_tst" = ok ] || system_fix_command "$_tfx" 2>/dev/null || :; done | grep -qxF -- "$_tgc" \
                || { echo "$(tl '%s is not a fix the last check gave' "$2")"; return 1; }
            printf '%s\n' "$_tgc"; return 0 ;;
    esac
    echo "$(tl '%s is not something system does' "$1")"; return 1
}
system_act() {   # system_act ACTION [ARG] -> one line; exit 1 when it was not done
    case $1 in
        check) "$REPO/spark-shell" check > /dev/null 2>&1 || :
            [ -s "$SYSTEM_CHECK" ] || { echo "$(tl 'the check printed nothing')"; return 1; }
            echo "checked: $(system_check_state)" ;;
        fix) system_terminal "$2" 'spark-shell check' ;;   # the check runs again when the fix ends: the menu's count is the fix's result
        update) system_terminal 'spark-shell update' ;;
        measure) system_space_measure; echo "measured: $(system_space_state)" ;;
        memory-guard) memory_switch "$2" ;;
        clean-packages) system_terminal "$(pkg_clean_said)" ;;
        front) _tfc=$(system_program "$2" | cut -f10)
            wm_act "con_id=$_tfc" "focus" >/dev/null 2>&1 || { echo "$(tl '%s did not come to front' "$2")"; return 1; }
            : > "$TMP/opened"; echo "$(tl '%s in front' "$2")" ;;
        end) system_end_plan "$2" || return 1
            _ten=$(grep -c '' "$TMP/end.plan")
            _tes=$(system_end_signal TERM "$TMP/end.plan")
            _tewr=0; system_end_wait "$TMP/end.plan" 25 || _tewr=$?   # 5 seconds
            # not read: no record at all, for end.left may still hold an earlier end's pids, and force by this name would
            # send them KILL
            [ "$_tewr" != 2 ] || { rm -f "$(system_kept end.left)" "$(system_kept end.left.name)"; echo "$(tl 'what is left of %s could not be read' "$2")"; return 1; }
            [ "$_tewr" = 0 ] || {
                (umask 077; printf '%s\n' "$2" > "$(system_kept end.left.name)")
                echo "$(tl '%s is still running after 5 seconds, %s of %s: force ends what is left' "$2" "$(grep -c '' "$(system_kept end.left)")" "$_ten")"; return 1; }
            rm -f "$(system_kept end.left)" "$(system_kept end.left.name)"
            echo "$(tl '%s ended' "$2"): $(tln "$_ten" '%s process' '%s processes')$(system_end_also "$2" "$_tes")" ;;
        force) cp "$(system_kept end.left)" "$TMP/end.forced" 2>/dev/null || { echo "$(tl 'nothing of %s is left to force: end it first' "$2")"; return 1; }   # its own copy first: once the KILL lands, a row's read may find all ended and take the record away
            _tfn=$(grep -c '' "$TMP/end.forced")
            _tes=$(system_end_signal KILL "$TMP/end.forced")
            _tewr=0; system_end_wait "$TMP/end.forced" 10 || _tewr=$?
            [ "$_tewr" != 2 ] || { rm -f "$(system_kept end.left)" "$(system_kept end.left.name)"; echo "$(tl 'what is left of %s could not be read' "$2")"; return 1; }
            [ "$_tewr" = 0 ] || { echo "$(tl '%s could not be forced: %s still running' "$2" "$(grep -c '' "$(system_kept end.left)")")"; return 1; }
            rm -f "$(system_kept end.left)" "$(system_kept end.left.name)"
            echo "$(tl '%s forced to end' "$2"): $(tln "$_tfn" '%s process' '%s processes')$(system_end_also "$2" "$_tes")" ;;
        update-system) system_terminal "$(pkg_upgrade_said)" ;;
        copy-details) wm_copy_here || { echo "$(wm_missing copy)"; return 1; }
            system_details_text | wm_copy 2>/dev/null || { echo "$(tl 'cannot copy: the clipboard did not take it')"; return 1; }
            echo "$(tl 'details copied')" ;;
        export) _tex=$("$REPO/spark-shell" sbom --json 2>&1) || { printf '%s
' "$_tex" | tail -1; return 1; }
            _tep=${SBOM_JSON#"$HOME"}; [ "$_tep" = "$SBOM_JSON" ] || _tep="~$_tep"; echo "saved $_tep" ;;
        *) echo "$(tl '%s is not something system does' "$1")"; return 1 ;;
    esac
}
system_terminal() {   # system_terminal LINE [THEN] -- LINE in a terminal window that waits for Enter; THEN a spark-shell command run after it
    wm_up || { echo "$(tl 'a terminal window needs the desktop')"; return 1; }
    mkdir_private "$STATE_DIR/system"
    _tts=$(mktemp "$STATE_DIR/system/run.XXXXXX") || { echo "$(tl 'could not open a terminal')"; return 1; }
    case $1 in spark-shell|'spark-shell '*) _ttc="$REPO/$1" ;; *) _ttc=$1 ;; esac
    {
        printf '#!/bin/sh\nrm -f "$0"\nprintf %s\n%s\n' "'%s\\n\\n' '$1'" "$_ttc"
        case ${2:-} in spark-shell|'spark-shell '*) printf 'printf %s\n%s\n' "'\\n%s\\n\\n' '$2'" "$REPO/$2" ;; esac
        printf 'printf %s\nread _\n' "'\\npress Enter to close\\n'"
    } > "$_tts"
    _wr=0; win_exec "$(term_run_bare "sh $_tts")" || _wr=$?
    [ "$_wr" -ne 2 ] || { rm -f "$_tts"; echo "$(tl 'could not open a terminal')"; return 1; }
    [ "$_wr" -eq 0 ] || { echo "$(tl 'the terminal opened no window')"; return 1; }
    : > "$TMP/opened"; echo "$(tl 'opened a terminal: %s' "$1")"
}
# A root step a person started from its row (wifi_setup, printers_setup): one tool each, no argument, the step's name a
# literal of its caller. Its terminal window says what is installed and which service starts, then sudo asks the
# password; sudo is never run to find something out. The work runs as root in lib/step_root.sh apart from the window:
# a window closed after the password cuts nothing in half, and one closed before it changes nothing. The window closes
# by itself when the step ends well, and the page reads the new state; it stays open with the error when not, and the
# step is kept as failed for its page (step.STEP.failed). A refused password changes nothing and records nothing.
system_step() {   # system_step STEP PLAN -> one line; PLAN: say<tab>LINE, the words before the password, the first the
    # step's name; arg<tab>WORD, the root half's arguments; ask<tab>LINE, the line said when no yes is typed: the window
    # then asks a typed yes after the words, before the password (wi-fi's, the security reviewer's terms); forget<tab>PATH,
    # a file of this account's the window removes when the step ends well (printing's kept no from CUPS)
    case $1 in wifi|printing|discovery) ;; *) echo "$(tl '%s is not a step' "$1")"; return 1 ;; esac
    wm_up || { echo "$(tl 'a terminal window needs the desktop')"; return 1; }
    _tsn=''; _tsa=''; _tsw=''; _tsy=''; _tsf=''
    while IFS="$TAB" read -r _tsk _tsv; do
        case $_tsk in
            ask) _tsy=$_tsv ;;
            forget) _tsf=$_tsv ;;
            say) [ -n "$_tsn" ] || _tsn=$_tsv; _tsw="$_tsw${_tsw:+$NL}$_tsv" ;;
            arg) case $_tsv in ''|-*|*[!A-Za-z0-9._+-]*) echo "$(tl 'could not open a terminal')"; return 1 ;; esac; _tsa="$_tsa $_tsv" ;;
        esac
    done < "$2"
    [ -n "$_tsn" ] || { echo "$(tl 'could not open a terminal')"; return 1; }
    mkdir_private "$STATE_DIR/system"
    _tts=$(mktemp "$STATE_DIR/system/run.XXXXXX") || { echo "$(tl 'could not open a terminal')"; return 1; }
    {
        printf '#!/bin/sh\nrm -f "$0"\n'
        printf 'said=%s\n' "$(sh_word "$_tsw")"
        printf '%s=%s\n' ask "$(sh_word "${_tsy:+$(tl 'type yes to %s: ' "$_tsn")}")" no "$(sh_word "$_tsy")"
        printf '%s=%s\n' press "$(sh_word "$(tl 'press Enter to close')")" refused "$(sh_word "$(tl 'sudo refused: nothing was changed')")" \
            stopped "$(sh_word "$(tl 'the step stopped: earlier changes stay')")" root "$(sh_word "$REPO/lib/step_root.sh")" \
            step "$1" args "$(sh_word "${_tsa# }")" failed "$(sh_word "$STATE_DIR/system/step.$1.failed")" forget "$(sh_word "$_tsf")" logs "$(sh_word "$STATE_DIR/system/step.$1.XXXXXX")"
        printf 'shown() { while IFS= read -r l; do case $l in\n'
        step_said "$1" | while IFS="$TAB" read -r _tsk _tsv; do
            _tsp=${_tsv%%@@*}; _tsq=${_tsv#*@@}; [ "$_tsq" != "$_tsv" ] || _tsq=''
            printf '%s\n' "    '@$_tsk'|'@$_tsk '*) a=\${l#@$_tsk}; printf '%s%s%s\\n' $(sh_word "$_tsp") \"\${a# }\" $(sh_word "$_tsq") ;;"
        done
        cat <<'EOF'
    @keep) : > "$log.keep" ;;
    @*) ;;
    *) printf '%s\n' "$l" ;;
esac; done; }
end() { printf '\n%s\n' "$press"; read -r _; exit 1; }
printf '%s\n\n' "$said"
if [ -n "$ask" ]; then   # typed on this window's own terminal, before sudo (which may ask nothing): a pipe, --yes or a variable never stands for it
    [ -t 0 ] || { printf '%s\n' "$no"; end; }
    printf '%s' "$ask"; IFS= read -r y || y=''   # yes, si with its accent or sim: a person answers in the language they read (src/ask.sh step_yes)
    case $y in yes|si|sim|"$(printf 's\303\255')") ;; *) printf '\n%s\n' "$no"; end ;; esac
fi
s=; [ "$(id -u)" -eq 0 ] || s="sudo -n"
[ -z "$s" ] || sudo -v || { printf '\n%s\n' "$refused"; end; }
log=$(mktemp "$logs") || exit 1
( $s sh "$root" "$step" $args </dev/null >>"$log" 2>&1; echo "$?" > "$log.rc" ) &
w=$!; n=0
while :; do
    e=; kill -0 "$w" 2>/dev/null || e=1
    m=$(wc -l < "$log"); m=$((m + 0))
    [ "$m" -le "$n" ] || { sed -n "$((n + 1)),${m}p" "$log" | shown; n=$m; }
    [ -z "$e" ] || break
    sleep 0.5
done
rc=$(cat "$log.rc" 2>/dev/null) || rc=1
rm -f "$log" "$log.rc"   # $log.keep: a line the person must read before the window closes (@keep)
[ "$rc" != 0 ] || { rm -f "$failed" ${forget:+"$forget"}; [ ! -e "$log.keep" ] || { rm -f "$log.keep"; printf '\n%s\n' "$press"; read -r _; }; exit 0; }
echo "$rc" > "$failed"
printf '\n%s\n' "$stopped"; end
EOF
    } > "$_tts"
    _wr=0; win_exec "$(term_run_bare "sh $_tts")" || _wr=$?
    [ "$_wr" -ne 2 ] || { rm -f "$_tts"; echo "$(tl 'could not open a terminal')"; return 1; }
    [ "$_wr" -eq 0 ] || { echo "$(tl 'the terminal opened no window')"; return 1; }
    : > "$TMP/opened"; echo "$(tl 'opened a terminal: %s' "$_tsn")"
}
sh_word() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"; }   # sh_word TEXT -> TEXT as one shell word
step_said() {   # step_said STEP -> KEY<tab>WORDS per key lib/step_root.sh says, @@ where its value goes
    printf '%s\t%s\n' \
        bad-argument "$(tl 'the step was given something it does not take: nothing was changed')" \
        installing "$(tl 'installing %s' @@)" \
        starting "$(tl 'starting %s' @@)" \
        no-service "$(tl 'the %s service is missing' @@)" \
        setting "$(tl '%s already sets unmanaged devices: nothing was changed' @@)" \
        wired "$(tl 'writing %s: NetworkManager does not manage the wired connections' @@)" \
        group "$(tl 'the %s group applies at your next login' @@)" \
        checking "$(tl 'checking the wired connection and name lookup')" \
        lost-address "$(tl 'lost: the wired address %s' @@)" \
        lost-route "$(tl 'lost: the default route through %s' @@)" \
        lost-names "$(tl 'lost: name lookup (%s)' @@)" \
        undoing "$(tl 'turning NetworkManager off and removing its wired setting')" \
        back "$(tl 'the network is back as it was: NetworkManager is installed and off')" \
        back-only "$(tl 'the network is back as it was')" \
        not-back "$(tl 'the network is not back as it was: check the wired connection')" \
        checking-wifi "$(tl 'checking that wi-fi is available')" \
        wifi-unavailable "$(tl 'NetworkManager runs, but wi-fi is not available')" \
        cups-network "$(tl 'CUPS is set to listen on the network: it is not started')" \
        checking-cups "$(tl 'checking that CUPS answers')" \
        cups-silent "$(tl 'CUPS does not answer')" \
        lpadmin-joined "$(tl 'you are in the lpadmin group: you can add and remove printers without a password')" \
        lpadmin-failed "$(tl 'you could not be added to the lpadmin group: CUPS stays set up')" \
        printing-admin-only "$(tl 'CUPS is set up, but only an administrator can add printers on this computer')"
    printf '%s\t%s\n' \
        discovery-helper-old "$(tl 'firewall helper out of date: nothing was changed')" \
        discovery-run-desktop "$(tl 'run spark-shell on desktop')" \
        discovery-pending "$(tl 'a firewall change is pending: nothing was changed')" \
        discovery-finish "$(tl 'finish it on network')" \
        discovery-rule-left "$(tl 'network discovery stopped: the firewall rule stays')" \
        discovery-back "$(tl 'network discovery is off again')" \
        discovery-kept "$(tl '%s was changed' @@)" \
        discovery-kept-as "$(tl 'kept as %s' @@)" \
        discovery-theirs "$(tl 'a discovery service already runs: nothing was changed')" \
        discovery-silent "$(tl '%s did not start' @@)" \
        discovery-stuck "$(tl '%s did not stop' @@)" \
        discovery-still-on "$(tl 'network discovery is still on')"
}
help_keys() {   # -> SUBJECT<tab>WHAT<tab>ACTIONS[<tab>WORDS], a desktop key a row by its actions' names in the sway config (# action:); home.py help says the keys they have now
    printf '%s\n' \
        "windows	open a terminal	terminal.open" \
        "windows	close the window	window.close" \
        "windows	focus a window	default.focus-left.left default.focus-right.right default.focus-up.up default.focus-down.down" \
        "windows	place the window at a half, then a quarter, then minimize it	desktop.desktop-window-left desktop.desktop-window-right desktop.desktop-window-up desktop.desktop-window-down" \
        "windows	send the window to the next screen	desktop.desktop-window-left desktop.desktop-window-right desktop.desktop-window-up desktop.desktop-window-down	twice" \
        "windows	move the window	desktop.desktop-window-move-left desktop.desktop-window-move-right desktop.desktop-window-move-up desktop.desktop-window-move-down" \
        "windows	maximize or restore the window	desktop.desktop-window-max" \
        "windows	minimize the window	desktop.desktop-window-min" \
        "windows	restore a minimized window	desktop.desktop-pad-keys" \
        "windows	float or tile the window	desktop.desktop-window-float" \
        "windows	make the window full screen	window.fullscreen" \
        "windows	tabbed layout	layout.tabs" \
        "windows	stacked layout	layout.stack" \
        "windows	side-by-side layout	layout.toggle-split" \
        "workspaces	go to a workspace	$(for _hk in 1 2 3 4 5 6 7 8 9 10; do printf 'default.workspace-number-%s ' "$_hk"; done)" \
        "workspaces	move the window to a workspace	$(for _hk in 1 2 3 4 5 6 7 8 9 10; do printf 'default.move-container-to-workspace-number-%s ' "$_hk"; done)" \
        "workspaces	previous or next workspace	default.workspace-prev default.workspace-next" \
        "desktop	open home	home.open" \
        "desktop	lock the screen	desktop.desktop-lock" \
        "desktop	capture the screen	desktop.desktop-capture-screen" \
        "desktop	capture an area	desktop.desktop-capture-area" \
        "desktop	capture the window	desktop.desktop-capture-window" \
        "desktop	next keyboard layout	desktop.desktop-keyboard-next" \
        "desktop	put the keyboard on the bar	desktop.bar-keys" \
        "voice	hold to talk	home.open"
}
provide_about_rows() {   # -> the about section's rows resource: the row that opens about (system's about page since group four), then help's keys
    _av=$(panel_version)
    # the keys as sway loaded its config and the files it includes, else as the config file or the template binds them
    # voice's row carries the key that talks only where voice is set up here (help's voice part, #a4-help)
    _avo=no; ! voice_here 2>/dev/null || _avo=yes
    help_keys | python3 -I "$REPO/lib/home.py" help "$(wm_config_template)" "$(wm_config_file)" 2>/dev/null \
        | scrub_text | jq -Rn --arg v "$_av" --arg voice "$_avo" --slurpfile T "$(lang_json)" '
        def tr: ($T[0][.] // .);
        def row(id; text; tool; cols): {id: id, sign: "blank", text: text, tool: tool, more: [], columns: cols, children: null, group: null};
        [inputs | split("\t") | select(length == 3)] as $all
        | ([$all[] | select(.[0] != "voice")] | to_entries | map(.key as $i | .value as $r
            | row("about:key:" + ($i | tostring); $r[1]; null; []) | .group = $r[0] | .key = $r[2])) as $keys
        | ([$all[] | select(.[0] == "voice")][0] as $t | [row("about:voice"; "voice"; null; []) | .key = (if $voice == "yes" and $t != null then $t[2] else "" end)]) as $voice_row
        | (if $v == "" then ("release unknown here" | tr) else $v end) as $release
        | [(row("about:open"; ("about" | tr); {name: "about_open", arguments: {}, said: "open"}; [$release]) | .sign = "opens")]
          + $keys + $voice_row
        | {title: "about", rows: ., short: ["about:open"]}'
}

# shellcheck extended-analysis=false
# --- the exhibitions in Home: the page exhibitions, what is kept, and the jobs that keep
# reads: EXHIBITION_DIR EXHIBITION_GIT REPO TAB THUMB_DIR TMP
# a page is read again whenever something changes, and each read must not ask the gallery again: it is asked when the
# page opens and the last answer is over ten minutes old, never while a job keeps, and never before the person said open
exhibition_seen() {   # exhibition_seen [KEEPING] -> the exhibitions to show, read as exhibition_read leaves them; $TMP/exhibition.why why they are the last ones seen and not the newest, empty when they are; false for none
    : > "$TMP/exhibition.why"
    ! { [ -n "${1:-}" ] || [ -n "$(find "$EXHIBITION_GIT" -maxdepth 0 -mmin -10 2>/dev/null)" ]; } || ! exhibition_last || return 0
    _xy=${EXHIBITION_GIT%.git}.tried   # a look that failed, and why: the page is read again each second, the Gallery asked once a minute
    if [ -n "$(find "$_xy" -maxdepth 0 -mmin -1 2>/dev/null)" ]; then cat "$_xy" > "$TMP/exhibition.why"; exhibition_last; return; fi
    _xc=0; exhibition_look 4 > "$TMP/gallery.why" || _xc=$?   # a page waits ten seconds, and a look asks twice
    case $_xc in 0) rm -f "$_xy"; return 0 ;; 2) tl 'the Gallery could not be reached' ;; *) gallery_why ;; esac > "$TMP/exhibition.why"
    cp "$TMP/exhibition.why" "$_xy"
    exhibition_last
}
exhibition_last() { _xg=$(exhibition_tag_in "$EXHIBITION_GIT") && exhibition_read "$EXHIBITION_GIT" "$_xg" >/dev/null; }   # the last one looked at, read again; false for none
exhibition_missing() {   # exhibition_missing WORK... -> the ones a keep would fetch
    for _xo in "$@"; do exhibition_ships "$_xo" || exhibition_whole "$_xo" || printf '%s\n' "$_xo"; done
}
exhibition_online_rows() {   # -> exhibitions online: the question, or the exhibitions that are open, each with its works
    if [ "$GALLERY_ONLINE" != on ]; then
        jq -cn '{title: "exhibitions online", state: "", short: [], rows: [{id: "theme:online:open", text: "open", line: "this reads the Gallery from github.com", sign: "opens",
            tool: {name: "theme_online", arguments: {to: "on"}}}]}'
        return 0
    fi
    exhibition_jobs > "$TMP/exhibition.jobs"
    _xj=''; [ "$(cat "$TMP/exhibition.jobs")" = '[]' ] || _xj=1
    : > "$TMP/exhibition.rows"
    if exhibition_seen "$_xj"; then
        for _xe in $(jq -r '.exhibitions[] | select(.status == "open") | .id' "$TMP/exhibition.json"); do exhibition_show_lines "$_xe"; done > "$TMP/exhibition.rows"
    fi
    jq -Rnc --arg why "$(cat "$TMP/exhibition.why")" --slurpfile T "$(lang_json)" --slurpfile jobs "$TMP/exhibition.jobs" '
        def tr: ($T[0][.] // .);
        def wrap($n): split(" ") | reduce .[] as $w ([""]; if .[-1] == "" then .[-1] = $w elif (.[-1] | length) + 1 + ($w | length) > $n then . + [$w] else .[-1] += " " + $w end);   # a reason whole, in rows a list shows uncut
        def keeps($name): {name: "theme_keep", arguments: {name: $name}, said: "keep"};
        def goes($name): {name: "theme_let_go", arguments: {name: $name}, said: "let go"};
        [inputs | split("\t")] as $in | $jobs[0] as $jobs
        | ($why == "" and ($jobs | length) == 0) as $open   # what stands here can be kept: the newest seen, and no keep under way
        | def work($show): {id: ("theme:online:" + .[2]), group: $show, text: .[3], chip: (.[4] | split(" ")), page: ("spark-shell://theme/preview/exhibition/" + .[2])}
              + (if .[6] != "" then {columns: [.[6]], end: true, sign: "opens", children: ("spark-shell://theme/rows/gallery/" + .[2])} + (if .[7] == "kept" then {more: [goes(.[2])]} else {} end)
                 elif $open then {columns: [.[5]], end: true, tool: keeps(.[2])}
                 else {columns: [.[5]], end: true} end);
          def show: {id: ("theme:online:show:" + .[1]), group: .[2], line: .[3]}
              + (if .[4] != "" then {text: "keep the exhibition", columns: [.[4]], end: true} + (if $open then {tool: keeps(.[1])} else {muted: true} end)
                 elif .[5] == "kept" then {text: "let the exhibition go", tool: goes(.[1])}
                 else {text: "comes with spark-shell", muted: true} end);
        {title: "exhibitions online", state: (if $why != "" and ($in | length) > 0 then "the last ones seen" else "" end), short: [],
         rows: ((if $why != "" then [$why | wrap(44) | to_entries[] | {id: ("theme:online:why:" + (.key | tostring)), text: .value, muted: true}] else [] end) + $jobs
                + [$in[] | select(.[0] == "show") | . as $s | ($s | show), ($in[] | select(.[0] == "work" and .[1] == $s[1]) | work($s[2]))])}' "$TMP/exhibition.rows"
}
exhibition_show_lines() {   # exhibition_show_lines ID -> "show ID TITLE NOTE SIZE|'' kept|''", then "work ID NAME TITLE COLORS SIZE STATE|'' kept|''" for each of its works, a tab apart; SIZE what a keep would fetch
    _xk=$(exhibition_works "$1" | tr '\n' ' ')
    _xm=''; _xz=''; _xa=''   # what is here is read by its name: a keep reads its files, 106 MB of them, and a page is read each second
    for _xo in $_xk; do [ -n "$(exhibition_state "$_xo")" ] || _xm="$_xm $_xo"; done
    # shellcheck disable=SC2086   # names alone, checked
    [ -z "$_xm" ] || _xz=$(files_size "$(exhibition_bytes $_xm)")
    for _xo in $_xk; do ! [ -d "$EXHIBITION_DIR/works/$_xo" ] || _xa=kept; done
    printf 'show\t%s\t%s\t%s\t%s\t%s\n' "$1" "$(exhibition_title "$1")" "$(jq -r --arg n "$1" '.exhibitions[] | select(.id == $n) | .note' "$TMP/exhibition.json")" "$_xz" "$_xa"
    for _xo in $_xk; do
        _xh=$(exhibition_state "$_xo"); _xa=''; exhibition_ships "$_xo" || [ -z "$_xh" ] || _xa=kept
        printf 'work\t%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$_xo" "$(exhibition_work_said "$_xo")" "$(files_size "$(exhibition_bytes "$_xo")")" "$_xh" "$_xa"
    done
}
exhibition_work_said() (   # exhibition_work_said WORK -> TITLE<tab>COLORS, by the rules of a kept work, from the small files of the release read
    _xw=$TMP/exhibition.said; mkdir -p "$_xw/works/$1"
    for _xp in look.env palette.env family.json; do
        ! grep -qF "${TAB}works/$1/$_xp$TAB" "$TMP/exhibition.list" || gallery_blob "$EXHIBITION_GIT" "works/$1/$_xp" 102400 "$_xw/works/$1/$_xp" >/dev/null || return 1
    done
    work_said_in "$_xw" "$1"
)
exhibition_rooms() {   # -> ID<tab>TITLE<tab>WORK of every work kept here, as the signed releases beside them say; the newest release's word first, a work once
    for _xg in $(for _xr in "$EXHIBITION_DIR"/releases/*.git; do _xr=${_xr##*/}; release_num exhibition "${_xr%.git}" && echo || :; done | sort -rn); do
        exhibition_release_read "$EXHIBITION_DIR/releases/exhibition-v$_xg.git" || continue
        jq -r '.exhibitions[] | .id as $i | .title as $t | .works[] | $i + "\t" + $t + "\t" + .' "$TMP/exhibition.json"
    done | awk -F '\t' '!seen[$3]++' | while IFS="$TAB" read -r _xe _xt _xo; do [ ! -f "$EXHIBITION_DIR/works/$_xo/look.env" ] || printf '%s\t%s\t%s\n' "$_xe" "$_xt" "$_xo"; done
}
exhibition_poster() {   # exhibition_poster WORK [full] -> the small picture of a work that is online, as the last look brought it; false when it names none
    case $1 in ''|*[!a-z0-9-]*) return 1 ;; esac
    exhibition_last || return 1
    _xl=$(awk -F '\t' -v n="$1" '$2 == n && $3 == "posters/" n ".jpg" { print $4 " " $5 }' "$TMP/exhibition.list"); [ -n "$_xl" ] || return 1
    _xv=$THUMB_DIR/themes/exhibition-${_xl%% *}.png
    if [ ! -s "$_xv" ]; then
        gallery_blob "$EXHIBITION_GIT" "posters/$1.jpg" 102400 "$TMP/poster.jpg" >/dev/null && exhibition_file_ok "$TMP/poster.jpg" "${_xl%% *}" "${_xl#* }" || return 1
        mkdir_state "$THUMB_DIR/themes"; pic_png "$TMP/poster.jpg" "$TMP/poster.png" 960 && mv "$TMP/poster.png" "$_xv" || _xv=''
    fi
    jq -cn --arg title "$(exhibition_work_said "$1" | cut -f1)" --arg size "$(files_size "$(exhibition_bytes "$1")")" --arg picture "$_xv" --argjson full "$([ "${2:-}" = full ] && echo true || echo false)" \
        '{title: $title, facts: [$size], full: $full} + (if $picture != "" then {picture: $picture} else {say: "preview unavailable"} end)'
}
exhibition_jobs() {   # -> the keeps that wait or run, as rows, a JSON array: what is kept, how far, and stop
    jobs_list || { echo '[]'; return 0; }
    jq -r '.[] | select(.kind == "keep" and (.state == "waiting" or .state == "running")) | [.id, .state, (.done | tostring), (.total | tostring), .name] | join("\t")' "$TMP/jobs.list" | while IFS="$TAB" read -r _xi _xs _xd _xz _xn; do
        jq -cn --arg i "$_xi" --arg n "$_xn" --arg far "$(job_far "$_xs" "$_xd" "$_xz")" '{id: ("theme:job:" + $i), text: $n, kind: "job", group: "keeping", columns: [$far], end: true,
            tool: {name: "theme_job_stop", arguments: {id: $i}, said: "stop"}, watch: {name: "theme_job", arguments: {id: $i}}}'
    done | jq -cs .
}
provide_exhibition_call() {   # provide_exhibition_call ID TOOL ARGUMENTS -- a person keeps, lets go, looks at a keep or stops it
    _xn=$(printf '%s' "$3" | jq -r '.name // .id // ""')
    case $2 in
        theme_keep) exhibition_job_start "$1" "$_xn" ;;
        theme_let_go) if _xs=$(theme_let_go "$_xn" 2>&1); then exhibition_said "$1" "$_xs"; else provide_refuse "$1" "${_xs#spark-shell }"; fi ;;
        theme_job_stop) if _xs=$(job_ask stop "$_xn"); then exhibition_said "$1" "$(tl 'stopped')"; else provide_refuse "$1" "theme: $_xs"; fi ;;
        theme_job) _xs=$(job_ask status "$_xn") || { provide_refuse "$1" "theme: $_xs"; return 0; }
            if job_claimed "$_xn"; then exhibition_job_told "$1"; else exhibition_said "$1" ""; fi ;;
    esac
}
exhibition_said() { rpc_result "$1" "$(jq -cn --arg r "$2" --argjson more "${3:-"{}"}" '{receipt: $r} + $more | {content: [{type: "text", text: tojson}], structuredContent: ., isError: false}')"; }   # exhibition_said ID RECEIPT [JSON] -- a step's answer
exhibition_job_start() {   # exhibition_job_start ID NAME -- what the page shows, kept by a job: the command a person types, which looks again and checks every file
    case $2 in ''|*[!a-z0-9-]*) provide_refuse "$1" "theme: $(tl '%s takes a name: lowercase letters, digits and -' keep)"; return 0 ;; esac
    [ "$GALLERY_ONLINE" = on ] && exhibition_last && _xk=$(exhibition_works "$2") && [ -n "$_xk" ] || { provide_refuse "$1" "theme: $(tl 'no exhibition or work named %s is on the page now' "$2")"; return 0; }
    _xt=$(exhibition_title "$2"); [ "$_xt" != "$2" ] || _xt=$(exhibition_work_said "$2" | cut -f1)
    # shellcheck disable=SC2086   # names alone, checked
    set -- "$1" "$2" $(exhibition_missing $_xk); _xs=$1; _xn=$2; shift 2
    [ $# -gt 0 ] || { exhibition_said "$_xs" "$(tl '%s is here already: nothing was fetched' "$_xt")"; return 0; }
    for _xo in "$@"; do shift; set -- "$@" "$_xo:$(exhibition_bytes "$_xo")"; done
    job_start keep "$_xt" "$EXHIBITION_DIR" "$EXHIBITION_DIR" "$_xn" "$REPO/spark-shell" "$@" || { provide_refuse "$_xs" "theme: $(tl 'the job could not start')"; return 0; }
    exhibition_said "$_xs" "$(tl 'keeping %s, the look as it was' "$_xt")" "$(jq -cn --arg l "theme:job:$JOB" '{lit: $l}')"
}
exhibition_job_told() {   # exhibition_job_told ID -- a keep that ended, its record just taken: its receipt, and let go as its undo when nothing of it was here before
    _xt=$(jq -r .name "$TMP/job.out"); _xn=$(jq -r '.part // ""' "$TMP/job.out")
    case $(jq -r .state "$TMP/job.out") in
        done) _xu='{}'
            if exhibition_last; then
                _xk=0; for _xo in $(exhibition_works "$_xn"); do exhibition_ships "$_xo" || _xk=$((_xk + 1)); done
                [ "$_xk" != "$(jq -r .files "$TMP/job.out")" ] || _xu=$(jq -cn --arg n "$_xn" '{undo: {name: "theme_let_go", arguments: {name: $n}}}')
            fi
            exhibition_said "$1" "$(tl '%s is kept, the look as it was' "$_xt")" "$_xu" ;;
        stopped) exhibition_said "$1" "$(tl '%s was stopped' "$_xt")" ;;
        failed) exhibition_said "$1" "$(jq -r '.why | split("\t") | last' "$TMP/job.out" | scrub_text)" '{"failed":true}' ;;
        *) exhibition_said "$1" "$(tl '%s did not finish' "$_xt")" '{"failed":true}' ;;
    esac
}
theme_online() {   # theme_online [on|off] -- whether Home reads the Gallery from github.com when exhibitions opens; a word typed in the terminal asks for itself
    [ -n "${1:-}" ] || { if [ "$GALLERY_ONLINE" = on ]; then echo "$(tl 'Home reads the Gallery from github.com when exhibitions opens')"; else echo "$(tl 'Home asks before it reads the Gallery from github.com')"; fi; return 0; }
    [ $# -eq 1 ] || refuse_in theme "$(tl 'online takes on or off')"
    case $1 in on|off) ;; *) refuse_in theme "$(tl 'online takes on or off')" ;; esac
    config_set GALLERY_ONLINE "$1" >/dev/null; GALLERY_ONLINE=$1; export GALLERY_ONLINE
    theme_online
}

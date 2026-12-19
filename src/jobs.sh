# shellcheck extended-analysis=false
# --- jobs: work that runs apart from a page
# reads: REPO STATE_DIR TMP
# an archive packed or unpacked, an exhibition kept (lib/archive_job.py, #a4-archive-jobs): one at a time, and the page
# answers at once. A job's row says how far it is and stops it. The page asks for its state while the row shows (the
# row's watch): a provider never pushes. What a job is called and what it said is its page's own
jobs_where() {   # -> the jobs' folder: the runtime folder's, or the state folder's where there is none (the Mac)
    if [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -d "$XDG_RUNTIME_DIR" ]; then printf '%s\n' "$XDG_RUNTIME_DIR/spark-shell/jobs"; else printf '%s\n' "$STATE_DIR/jobs"; fi
}
jobs_dir() {   # -> the jobs' folder, made mode 700
    _jd=$(jobs_where); mkdir_private "${_jd%/*}" && mkdir_private "$_jd" && printf '%s\n' "$_jd"
}
jobs_end() {   # every live job stopped, its partial removed: the desktop's end
    _jd=$(jobs_where); [ -d "$_jd" ] || return 0
    python3 -I "$REPO/lib/archive_job.py" end "$_jd" >/dev/null 2>&1 || :
}
jobs_list() {   # -> every job's record in $TMP/jobs.list; false for none, and then no program ran for it
    _jd=$(jobs_where); set -- "$_jd"/*.json
    [ -e "$1" ] && python3 -I "$REPO/lib/archive_job.py" list "$_jd" > "$TMP/jobs.list" 2>/dev/null
}
job_start() {   # job_start KIND NAME WHERE ARGS... -- JOB its id: made and started apart, with none of this page's descriptors, in its own session; WHERE the folder it writes to; false when it could not be made
    _jk=$1; _jn=$2; _jw=$3; shift 3
    _jd=$(jobs_dir) && JOB=$(python3 -I "$REPO/lib/archive_job.py" new "$_jd" "$_jk" "$_jn" "$_jw" 2>/dev/null) || return 1
    apart nice -n 10 python3 -I "$REPO/lib/archive_job.py" run "$_jd" "$JOB" "$_jk" "$@" </dev/null >/dev/null 2>&1 &
}
job_ask() {   # job_ask status|stop|claim ID -> its record in $TMP/job.out; false, and why in the person's words, when there is none
    _jd=$(jobs_dir) && python3 -I "$REPO/lib/archive_job.py" "$1" "$_jd" "$2" > "$TMP/job.out" 2> "$TMP/job.err" && return 0
    case $(head -n 1 "$TMP/job.err" 2>/dev/null) in   # the engine's own refusals; anything else is no such job
        'could not stop it, try again') tl 'could not stop it, try again' ;;
        'the job is still running') tl 'the job is still running' ;;
        *) tl 'no such job' ;;
    esac
    return 1
}
job_claimed() {   # job_claimed ID -> 0 when that job ended and its record, taken here and once, is in $TMP/job.out
    case $(jq -r '.state // ""' "$TMP/job.out" 2>/dev/null) in waiting|running) return 1 ;; esac
    job_ask claim "$1" >/dev/null
}
job_far() {   # job_far STATE DONE TOTAL -> how far a job that waits or runs is
    if [ "$1" = waiting ]; then tl 'waiting'
    elif [ "${3:-0}" -gt 0 ] 2>/dev/null; then tl '%s of %s' "$(files_size "$2")" "$(files_size "$3")"
    else tl '%s so far' "$(files_size "$2")"; fi
}

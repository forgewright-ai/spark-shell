# shellcheck extended-analysis=false
# --- the wire: the MCP server on stdio, one process on fd 3
# sets: PROVIDE_POLL PROVIDE_WATCHED WANT_UNDO
# reads: ANIMATION_NAMES CONFIG FONT_FACES GLYPH_FAMILIES LOGIN_ETC NL OS PROVIDE_DIALOG_SECTIONS PROVIDE_LINE_MAX PROVIDE_PROTOCOL PROVIDE_SECTIONS REPO ROOT ROW_KINDS ROW_SAID SYSTEM_CHECK TAB THEME_ENV THEME_KEYS THUMB_DIR TMP US
# only MCP on the wire: fd 1 goes to stderr; the loop alone writes fd 3
rpc_send() { ( printf '%s\n' "$1" >&3 ) 2>/dev/null || :; }   # a subshell: a closed wire ends it, never the provider
rpc_result_file() {   # ID [FILE] -- a result from a file or stdin, without copying it through a shell argument
    [ -z "${PROVIDE_RESULT_FILE:-}" ] || { cat "${2:--}" > "$PROVIDE_RESULT_FILE"; return; }
    jq -c --argjson id "$1" '{jsonrpc: "2.0", id: $id, result: .}' "${2:--}" >&3
}
rpc_result() { [ -z "${PROVIDE_RESULT_FILE:-}" ] || { printf '%s\n' "$2" > "$PROVIDE_RESULT_FILE"; return; }; printf '%s' "$2" | rpc_result_file "$1"; }   # rpc_result ID JSON -- by stdin: no argument limit
rpc_error() { [ -z "${PROVIDE_ERROR_FILE:-}" ] || { jq -cn --argjson c "$2" --arg m "$3" '{code:$c,message:$m}' > "$PROVIDE_ERROR_FILE"; return; }; [ -z "${PROVIDE_RESULT_FILE:-}" ] || { jq -cn --arg t "$3" '{isError:true,structuredContent:{status:"failed",receipt:$t},content:[{type:"text",text:$t}]}' > "$PROVIDE_RESULT_FILE"; return; }; rpc_send "$(jq -cn --argjson id "$1" --argjson c "$2" --arg m "$3" '{jsonrpc: "2.0", id: $id, error: {code: $c, message: $m}}')"; }   # rpc_error ID CODE MESSAGE
rpc_note() { [ -z "${PROVIDE_RESULT_FILE:-}" ] || return 0; rpc_send "$(jq -cn --arg m "$1" --argjson p "$2" '{jsonrpc: "2.0", method: $m, params: $p}')"; }   # rpc_note METHOD PARAMS
fifo_put() {
    # Watchers coalesce while a request runs, leaving space for the reader's
    # single short wakeup. Their payloads never fill the shared FIFO.
    _poke_marker=''; _poke_stamp=''
    case $1 in
        "rows "*) _poke_keys=${1#rows }; _poke_keys=${_poke_keys% *}; _poke_marker=$PLOCK.rows.${1##*/}; _poke_stamp=${_poke_keys% *}.${_poke_keys#* } ;;
        "poke "*) _poke_marker=$PLOCK.poke.${1##*/} ;;
        poke) _poke_marker=$PLOCK.poke.rows ;;
    esac
    if [ -n "$_poke_marker" ] && ! mkdir "$_poke_marker" 2>/dev/null; then
        # One queued wake per URI, even across many delivered requests. A
        # different generation must retry its sample after this wake drains.
        [ -z "$_poke_stamp" ] || [ -f "$_poke_marker/$_poke_stamp" ]
        return $?
    fi
    if [ -n "$_poke_stamp" ] && ! { : > "$_poke_marker/$_poke_stamp"; }; then
        rmdir "$_poke_marker" 2>/dev/null || :
        return 1
    fi
    locked "$PLOCK" input 5 fifo_write "$1" && return 0
    [ -z "$_poke_stamp" ] || rm -f "$_poke_marker/$_poke_stamp"
    [ -z "$_poke_marker" ] || rmdir "$_poke_marker" 2>/dev/null || :
    return 1
}
fifo_write() { printf '%s\n' "$1" >&5; }
PROVIDE_POLL=${SPARK_SHELL_PROVIDE_POLL:-}   # the watcher's poll seconds; the tests set it
# Only subscribed resources are watched. Every section can change through
# another interface or program while the native page is open.
PROVIDE_WATCHED=${SPARK_SHELL_PROVIDE_WATCHED:-$PROVIDE_SECTIONS}
provide_seen() {   # [FILE [PAGE]] -- a checksum and delivery key; cancelled workers publish neither
    _seen_file=$TMP/rows.seen${2:+.$2}
    # a worker's .next goes in only after its result (provide_special), so it is written in place: one process less a read
    if [ -n "${PROVIDE_RESULT_FILE:-}" ]; then
        { cksum < "${1:-$TMP/rows.last}" && printf '%s\n' "${_call_key:-none}"; } > "$_seen_file.next" || { rm -f "$_seen_file.next"; return 1; }
    else
        { cksum < "${1:-$TMP/rows.last}" && printf '%s\n' "${_call_key:-none}"; } > "$_seen_file.writing" \
            && mv -f "$_seen_file.writing" "$_seen_file"
    fi
}
provide_thumb_revision() {   # cache contents are external input; read only a bounded regular file
    [ -f "$THUMB_DIR/.revision" ] && [ ! -L "$THUMB_DIR/.revision" ] || return 0
    { head -c 128 "$THUMB_DIR/.revision" | cksum; } 2>/dev/null
}
provide_thumb_seen() {   # capture BEFORE rendering; a later completion must still refresh the delivered view
    [ "$sec" = theme ] || return 0
    _thumb_seen=$TMP/thumbs.seen
    if [ -n "${PROVIDE_RESULT_FILE:-}" ]; then   # as provide_seen: a worker's .next is written in place
        printf '%s\n%s\n' "$(provide_thumb_revision)" "${_call_key:-none}" > "$_thumb_seen.next" || { rm -f "$_thumb_seen.next"; return 1; }
    else
        printf '%s\n%s\n' "$(provide_thumb_revision)" "${_call_key:-none}" > "$_thumb_seen.writing" \
            && mv -f "$_thumb_seen.writing" "$_thumb_seen"
    fi
}
provide_wait() {   # provide_wait SECTION SECONDS -- the watcher's pause before its next look
    case $1 in keyboard|mouse|touchpad|display) provide_wait_devices "$2"; return 0 ;; esac
    # Wi-Fi's read asks for a scan and never waits on one. While one is under way the pause ends after a second, so the
    # networks show as the scan ends: a page that waited its whole pause listed them up to five seconds late.
    if [ "$1" != wifi ] || [ -n "$PROVIDE_POLL" ]; then sleep "$2"; return 0; fi
    _pw=0
    while [ "$_pw" -lt "$2" ]; do
        sleep 1; _pw=$((_pw + 1))
        _pwf=$TMP/wifi.points; [ -f "$_pwf" ] || _pwf=${TMP%/watch}/wifi.points   # this watcher's last look, or before its first the provider's read
        ! grep -qs '"kind": *"looking"' "$_pwf" || return 0
    done
}
provide_watch() {   # SECTION PAGE CHECKSUM DELIVERY THUMB_REVISION THUMB_DELIVERY -- before the subscribe answer
    provide_close_authority
    _seen=$TMP/rows.seen${2:+.$2}; _wpage=${2:-}; _last=${3:-}; _delivered=${4:-}
    _thumb_seen=$TMP/thumbs.seen; _thumb_last=${5:-}; _thumb_delivered=${6:-}
    TMP=$TMP/watch${2:+.$2}; mkdir -p "$TMP"
    _every=$PROVIDE_POLL; [ -n "$_every" ] || case $(panel_cost "$1") in slow|fast) _every=5 ;; *) _every=3 ;; esac
    while :; do
        provide_wait "$1" "$_every"
        ! proc_ended "$READER" || return 0
        lang_follow || :   # a language chosen since: the rows summed in it, as the next answer says them
        _had=''; _delivery=''
        [ ! -f "$_seen" ] || { IFS= read -r _had; IFS= read -r _delivery; } < "$_seen" || :
        # Even an equal-content delivery resets what the client knows. A
        # later external return to an earlier poll's value must still notify.
        [ "$_delivery" = "$_delivered" ] || { _last=$_had; _delivered=$_delivery; }
        if [ "$1" = theme ]; then
            _thumb_had=''; _thumb_delivery=''
            [ ! -f "$_thumb_seen" ] || { IFS= read -r _thumb_had; IFS= read -r _thumb_delivery; } < "$_thumb_seen" || :
            [ "$_thumb_delivery" = "$_thumb_delivered" ] || { _thumb_last=$_thumb_had; _thumb_delivered=$_thumb_delivery; }
            _thumb_now=$(provide_thumb_revision)
            [ "$_thumb_now" = "$_thumb_last" ] || { fifo_put "poke ${WATCH_URI:-spark-shell://$sec/rows}" && _thumb_last=$_thumb_now; }
        fi
        if [ -n "$_wpage" ]; then _now=$(SYSTEM_CHECK_WATCHING=1 provide_system_page "$_wpage" 2>/dev/null | cksum)
        else config_load; theme_load; _now=$(provide_rows "$1" 2>/dev/null | cksum); fi
        # No delivered baseline means one conservative refresh on the first
        # poll. Sampling after the acknowledgement cannot establish a baseline.
        # A render or queued wake can outlive the baseline it sampled. Keep
        # that delivery and subscription attached until the dispatcher checks
        # them; a later poll resets _last against any newer delivery above.
        [ "$_now" = "$_last" ] || { if [ "$_now" = "$_had" ] || fifo_put "rows $WATCH_KEY ${_delivery:-none} ${WATCH_URI:-spark-shell://$sec/rows}"; then _last=$_now; fi; }
    done
}
provide_wait_devices() {   # SECONDS -- the pause, ended within half a second when a device comes or goes: the screen watcher's stamp moved
    case $1 in ''|*[!0-9]*) sleep "$1"; return 0 ;; esac
    _pwd=$(screen_session_file devices) || { sleep "$1"; return 0; }
    [ -n "${_pwd_seen+x}" ] || _pwd_seen=$(cat "$_pwd" 2>/dev/null || :)   # no stamp before the first device event
    _pw=0
    while [ "$_pw" -lt $(($1 * 2)) ]; do
        sleep 0.5; _pw=$((_pw + 1))
        _pwd_now=$(cat "$_pwd" 2>/dev/null || :)
        [ "$_pwd_now" = "$_pwd_seen" ] || { _pwd_seen=$_pwd_now; return 0; }
    done
}
provide_watch_check() {   # provide_watch_check SUM -- polls the check's record; SUM predates the answer so a quick end is not missed
    provide_close_authority
    _every=${PROVIDE_POLL:-3}; _last=$1
    while :; do
        sleep "$_every"
        ! proc_ended "$READER" || return 0
        _now=$({ cksum < "$SYSTEM_CHECK"; } 2>/dev/null) || _now=''   # no record before the first check: under set -e this ended the watcher
        [ "$_now" = "$_last" ] || { fifo_put "poke ${WATCH_URI:-spark-shell://$sec/rows}" && _last=$_now; }
    done
}
provide_input() {
    provide_close_authority
    if provide_python_ok; then exec python3 -I -S "$REPO/lib/mcp_input.py" "$TMP" "$PROVIDE_LINE_MAX"; fi
    provide_input_portable
}

WANT_UNDO=''   # set around an undo's inverses alone (want_undo_call), never taken from the environment
want_undo_call() { WANT_UNDO=1; want_call "$@"; }   # want_undo_call SECTION TOOL ARGUMENTS -- an inverse of an undo, in a subshell of its own
provide_main() {   # provide_main SECTION
    sec=$1
    provide_person_init
    case " $PROVIDE_SECTIONS $PROVIDE_DIALOG_SECTIONS " in *" $sec "*) ;; *) refuse_in provide "${sec:-a section} is not one: $(printf '%s' "$PROVIDE_SECTIONS $PROVIDE_DIALOG_SECTIONS" | sed 's/ /, /g')" >&2 ;; esac   # stdout is the wire
    [ "$sec" != clipboard ] || clipboard_private_tmp
    command -v jq >/dev/null 2>&1 || refuse_in provide "jq is not installed (spark-shell on)" >&2
    command -v mkfifo >/dev/null 2>&1 || refuse_in provide "mkfifo is not installed" >&2
    case $sec in theme|bar|home) config_mend ;; esac   # pages that set a look's key again: a bad value of one is its default there (v0.193: home and bar hold the icons, spacing and labels)
    : > "$TMP/config.mark"   # before the settings are read: one written while they are is read again (provide_fresh)
    config_load; [ "$OS" = Darwin ] || pm_detect; theme_load; SND=''; [ "$OS" = Darwin ] || SND=$(snd_tool)
    PANEL_VERSION_HEAD=$(clone_commit); PANEL_VERSION_NOW=$(panel_version); PANEL_VERSION_READ=1   # pinned while the clone stays at that commit
    case $sec in display|theme) ;; *) false ;; esac && { if saver_can; then SAVER_CAN_NOW=1; else SAVER_CAN_NOW=0; fi; } || :   # python3 asked once, not per read (theme shows the savers since v0.193)
    [ "$sec" != system ] || system_sbom_warm
    exec 3>&1 1>&2 6<&0   # fd 3 the wire out, fd 6 the wire in
    # read -t where a timeout says so with a status over 128: bash from 4 on. bash 3.2 (macOS's sh) answers 1, as the
    # clock's end does, and dash has no -t; both read as before
    PROVIDE_TICK_WAIT=''; [ "${BASH_VERSINFO:-0}" -lt 4 ] || PROVIDE_TICK_WAIT='-t 1'
    PROVIDE_INITIALIZED=''; PROVIDE_READY=''; CLIENT_ELICITATION=''; WATCH=''; READER=''; CALL_WORKER=''; CALL_TICKER=''; SUBSCRIBED=''; POKE_HELD=''; PLOCK=$TMP/in.lock; FIREWALL_TMP=$TMP; PROOTS=$TMP/roots; CLIENT_ROOTS=''; CLIENT_PAIRING=''; : > "$PROOTS"; : > "$TMP/subscriptions"
    _subscription_index=0
    REM_DELETED=$TMP/deleted   # kept for undo until the provider ends
    LAYOUT_DELETED=$TMP/deleted-layouts
    trap '{ provide_stop_ticks; [ -z "$CALL_WORKER" ] || { provide_stop_worker "$CALL_WORKER"; wait "$CALL_WORKER" 2>/dev/null || :; }; provide_unwatch_all; [ -z "$READER" ] || { provide_stop_worker "$READER"; wait "$READER" 2>/dev/null || :; }; wifi_session_stop; vpn_session_stop; firewall_session_stop; files_stop; files_sound_stop; } 2>/dev/null || :; rm -rf "$TMP"' EXIT
    trap 'exit 129' HUP; trap 'exit 130' INT; trap 'exit 143' TERM   # so the EXIT trap runs
    # the observers start at the first read, call or subscribe (provide_dispatch's refresh), never before initialize is
    # answered: the dialog gives initialize 5 s, and an observer's start alone may wait that long at a cold login
    [ "$sec" != wifi ] || { WIFI_SESSION_FILE=$TMP/wifi.session; export WIFI_SESSION_FILE; }
    [ "$sec" != vpn ] || { VPN_SESSION_FILE=$TMP/vpn.session; export VPN_SESSION_FILE; }
    mkfifo "$TMP/in"
    ( provide_input ) <&6 5>"$TMP/in" 3>&- & READER=$!
    # the FIFO's open waits for the reader's end, and a signal meanwhile (a child that ends) fails it with EINTR on macOS's bash;
    # a failed exec would end the provider with no answer (#102): `command` keeps the shell, and the open is tried again
    _fifo_try=0
    until { command exec 4<"$TMP/in"; } 2>/dev/null; do
        _fifo_try=$((_fifo_try + 1)); [ "$_fifo_try" -lt 5 ] || exec 4<"$TMP/in"   # the fifth: as before, the shell's own error
    done
    exec 6<&-
    _input_index=1; _input_used=0; INPUT_ENDED=''
    while IFS= read -r _msg <&4; do
        lang_follow || :   # a language chosen while the page stands open: this answer says it
        case $_msg in
            input) rmdir "$TMP/input.wake" 2>/dev/null || :; provide_queued ;;
            "rows "*) _poke_keys=${_msg#rows }; _poke_keys=${_poke_keys% *}; rm -f "$PLOCK.rows.${_msg##*/}/${_poke_keys% *}.${_poke_keys#* }"; rmdir "$PLOCK.rows.${_msg##*/}" 2>/dev/null || :; provide_dispatch "$_msg" ;;
            "poke "*) rmdir "$PLOCK.poke.${_msg##*/}" 2>/dev/null || :; provide_dispatch "$_msg" ;;
            poke) rmdir "$PLOCK.poke.rows" 2>/dev/null || :; provide_dispatch "$_msg" ;;
            *) provide_dispatch "$_msg" ;;
        esac
        [ -z "$INPUT_ENDED" ] || break
    done
}
provide_queued() {
    while [ -f "$TMP/input.queue.$_input_index" ]; do
        { IFS= read -r _charge; IFS= read -r _queued; } < "$TMP/input.queue.$_input_index"
        rm -f "$TMP/input.queue.$_input_index"
        _input_index=$((_input_index + 1)); _input_used=$((_input_used + _charge))
        printf '%s\n' "$_input_used" > "$TMP/input.ack.new" && mv "$TMP/input.ack.new" "$TMP/input.ack"
        provide_dispatch "$_queued"
        [ -z "$INPUT_ENDED" ] || break
    done
}
provide_dispatch() {
        _msg=$1
        case $_msg in
            eof) INPUT_ENDED=1 ;;
            "rows "*) _row_wake=${_msg#rows }; _row_keys=${_row_wake% *}; provide_rows_poked "${_row_wake##* }" "${_row_keys% *}" "${_row_keys#* }" ;;
            "duplicate "*) rpc_error "${_msg#duplicate }" -32600 "request IDs cannot be reused within a session" ;;
            "credentials "*) rpc_error "${_msg#credentials }" -32602 'credentials require the native authorization runtime' ;;
            oversize) rpc_error null -32600 "a message is $PROVIDE_LINE_MAX bytes at most" ;;
            "poke "*) provide_poked "${_msg#poke }" ;;
            poke) if [ -n "$SUBSCRIBED" ]; then provide_poked; else POKE_HELD=1; fi ;;   # nobody listens: held, and said when the host subscribes (a picture made while the place was not in view was never shown)
            "call "*) _msg=${_msg#call }; provide_one "${_msg#* }" "${_msg%% *}" || : ;;
            "in "*) provide_one "${_msg#in }" || : ;;
        esac
}
provide_rows_poked() {   # URI SUBSCRIPTION DELIVERY -- only the baseline actually sampled
    awk -F '\t' -v u="$1" -v k="$2" '$1 == u && $3 == k {found=1} END {exit !found}' "$TMP/subscriptions" 2>/dev/null || return 0
    _row_seen=$TMP/rows.seen; [ "$1" != spark-shell://system/rows/running ] || _row_seen=$TMP/rows.seen.running
    _row_sum=''; _row_delivery=''
    [ ! -f "$_row_seen" ] || { IFS= read -r _row_sum; IFS= read -r _row_delivery; } < "$_row_seen" || :
    [ "${_row_delivery:-none}" = "$3" ] || return 0
    provide_poked "$1"
}
provide_poked() {   # a queued notification is delivered only to a still-subscribed URI
    _pku=${1:-spark-shell://$sec/rows}
    awk -F '\t' -v u="$_pku" '$1 == u {found=1} END {exit !found}' "$TMP/subscriptions" 2>/dev/null || return 0
    rpc_note notifications/resources/updated "$(jq -cn --arg u "$_pku" '{uri: $u}')"
}   # the host told that the section's rows changed
provide_fresh() {   # the settings read again once another process wrote them: a section is a process of its own that read them at its start, so display's map kept the old wallpaper's pictures after a theme change made in the theme section, at the prompt or by a key
    [ -n "$(find "$CONFIG" "$THEME_ENV" -newer "$TMP/config.mark" 2>/dev/null)" ] || return 0
    : > "$TMP/config.mark"
    for _k in $THEME_KEYS; do unset "$_k"; done; config_load; theme_load
}
provide_fields() {   # COUNT: split jq's dot-prefixed, newline-free fields in memory
    _fields_count=$1; _fields_ifs=${IFS-}; _fields_isset=${IFS+x}; _fields_glob=''
    case $- in *f*) ;; *) _fields_glob=1; set -f ;; esac
    IFS=$NL
    # The prefix keeps empty fields; disabled globbing keeps native JSON
    # literal. Repeated longest-pattern removal is quadratic on Apple's sh.
    # shellcheck disable=SC2086
    set -- $_parts
    if [ -n "$_fields_isset" ]; then IFS=$_fields_ifs; else unset IFS; fi
    [ -z "$_fields_glob" ] || set +f
    [ "$#" = "$_fields_count" ] || return 1
    _field1=${1#.}; _field2=${2#.}; _field3=${3#.}
    _field4=${4-}; _field4=${_field4#.}; _field5=${5-}; _field5=${_field5#.}
    _parts=''
}
provide_one() {   # provide_one LINE -- one JSON-RPC message
    _call_key=${2:-none}
    [ "${#1}" -le "$PROVIDE_LINE_MAX" ] || { rpc_error null -32600 "a message is $PROVIDE_LINE_MAX bytes at most"; return 0; }
    # a line each: compact JSON holds no newline, controls become spaces
    _parts=$(printf '%s' "$1" | jq -r '(if type != "object" or .jsonrpc != "2.0" or (has("method") and (.method | type) != "string") or (has("params") and (.params | type) != "object") or (has("id") and (.id | if type == "string" then false elif type == "number" then (. != floor or . > 9007199254740991 or . < -9007199254740991) else true end)) then "bad", "null", "", "{}", "{}"
        else (if (has("method") | not) then "answer" elif has("id") then "request" else "note" end),
            (.id | if type == "number" then floor else . end | tojson), (.method // "" | tostring | gsub("[\u0000-\u001f]"; " ")), (.params // {} | tojson), (.result // {} | tojson) end) | "." + .' 2>/dev/null) \
        || { rpc_error null -32700 "not JSON"; return 0; }
    # Some supported shells back here-documents with unlinked disk files.
    # Split these compact JSON fields in memory, including private forms.
    provide_fields 5 || { rpc_error null -32600 'the request fields are incomplete'; return 0; }
    _kind=$_field1; _id=$_field2; _method=$_field3; _params=$_field4; _result=$_field5
    unset _field1 _field2 _field3 _field4 _field5
    case $_kind in
        request) ;;
        answer)   # the one question asked: roots
            [ "$_id" = '"roots"' ] && provide_roots "$_result"; return 0 ;;
        note)
            case $_method in
                notifications/initialized)
                    [ -n "$PROVIDE_INITIALIZED" ] && [ -z "$PROVIDE_READY" ] || return 0
                    PROVIDE_READY=1
                    [ -z "$CLIENT_ROOTS" ] || rpc_send '{"jsonrpc":"2.0","id":"roots","method":"roots/list"}' ;;
                notifications/roots/list_changed)
                    [ -z "$PROVIDE_READY" ] || [ -z "$CLIENT_ROOTS" ] || rpc_send '{"jsonrpc":"2.0","id":"roots","method":"roots/list"}' ;;
            esac
            return 0 ;;
        *) rpc_error null -32600 "one JSON-RPC 2.0 object a line"; return 0 ;;
    esac
    case $_id in '"'*|[0-9]*|-[0-9]*) ;; *) rpc_error null -32600 "an id is a string or a number"; return 0 ;; esac
    case $_method in
        tools/*|resources/*|logging/*) [ -n "${PROVIDE_READY:-}" ] || { rpc_error "$_id" -32002 'initialize and send notifications/initialized first'; return 0; } ;;
    esac
    provide_fresh
    case $_method in tools/call|resources/read|resources/subscribe)   # what uses the live observation; where it cannot start
        [ "$sec" != wifi ] || wifi_session_refresh                     # (no NetworkManager) a ping or a list tried a python3 each
        [ "$sec" != vpn ] || vpn_session_refresh ;;
    esac
    [ "$sec" != theme ] || themes_settle
    case $_method in
        initialize) provide_initialize "$_id" "$_params" ;;
        ping) rpc_result "$_id" '{}' ;;
        tools/list) rpc_result "$_id" "$(provide_tools "$sec" | jq -c --arg ai "$(provide_ai)" '{tools: (if $ai == "off" then [] elif $ai == "read" then map(select(.annotations.readOnlyHint)) else . end)}')" ;;
        tools/call)
            if [ ! -f "$TMP/cancel.$_call_key" ]; then provide_call "$_id" "$_params"; fi
            rm -f "$TMP/pending.$_call_key" "$TMP/cancel.$_call_key" ;;
        resources/list) rpc_result "$_id" "$(jq -cn --arg u "spark-shell://$sec/rows" --arg s "$sec" '{resources: [{uri: $u, name: "rows", title: ($s + " rows"), mimeType: "application/json"}]}')" ;;
        resources/templates/list) provide_templates "$_id" ;;
        resources/read|resources/subscribe|resources/unsubscribe)
            if [ "$(provide_ai)" = off ]; then rpc_error "$_id" -32002 'the AI is off on this account: it reads nothing here'
            elif _uri=$(printf '%s' "$_params" | jq -er '.uri | select(type == "string" and length > 0 and (test("[\u0000-\u0020\u007f]") | not))' 2>/dev/null); then
                if [ "$_method" = resources/read ]; then
                    _tok=''
                    # a read that takes what it shows (a job's receipt, once) says so in _meta.told; any other read is a read.
                    # Read with no process, as a read's budget is counted (#196): a quote inside a uri comes escaped, so only
                    # the field itself matches; params come as compact JSON (tojson above)
                    case $_params in *'"_meta":{"told":true}'*) PROVIDE_TOLD=1 ;; *) PROVIDE_TOLD='' ;; esac
                    [ -f "$TMP/cancel.$_call_key" ] || provide_special "$_id" provide_resource "$_id" "$_method" "$_uri"
                else provide_resource "$_id" "$_method" "$_uri"; fi
            else rpc_error "$_id" -32602 'a resource uri must be a nonempty string without spaces or control characters'; fi
            rm -f "$TMP/pending.$_call_key" "$TMP/cancel.$_call_key" ;;
        *) rpc_error "$_id" -32601 "no method $_method here" ;;
    esac
}
provide_initialize() {   # provide_initialize ID PARAMS -- the client's name and what it supports kept; the server named back
    [ -z "${PROVIDE_INITIALIZED:-}" ] || { rpc_error "$1" -32600 'already initialized'; return 0; }
    printf '%s' "$2" | jq -e 'type == "object" and (.protocolVersion | type == "string" and length > 0) and (.capabilities | type == "object") and (.clientInfo.name | type == "string") and (.clientInfo.version | type == "string")' >/dev/null 2>&1 \
        || { rpc_error "$1" -32602 'initialize needs protocolVersion, capabilities and clientInfo'; return 0; }
    PROVIDE_INITIALIZED=1
    PROVIDE_CLIENT=$(printf '%s' "$2" | jq -r '.clientInfo.name // "" | tostring | gsub("[^A-Za-z0-9._-]"; "")')
    [ "$(printf '%s' "$2" | jq -r '.capabilities.experimental["spark-shell/pairing"] == true')" != true ] || CLIENT_PAIRING=1
    [ "$(printf '%s' "$2" | jq -r '.capabilities.roots != null')" != true ] || CLIENT_ROOTS=1
    CLIENT_ELICITATION=''
    [ "$(printf '%s' "$2" | jq -r '.capabilities.elicitation | type == "object"')" != true ] || CLIENT_ELICITATION=1
    # a title that asks the system (the scanners' SANE, 8 s on the box; Wi-Fi's and the VPN's network manager) waits for the
    # rows, which bring it, unless a fresh list is kept: the dialog gives initialize 5 s
    _ititle=''; case $sec in scanners|wifi|vpn) ! panel_slow_fresh "$sec" ;; *) false ;; esac || _ititle=$(PANEL_FACTS=1; provide_title "$sec")   # as home's page says it
    rpc_result "$1" "$(jq -cn --arg v "$PROVIDE_PROTOCOL" --arg n "$sec" --arg t "$_ititle" --arg ver "$(panel_version)" \
        '{protocolVersion: $v, capabilities: {tools: {}, resources: {subscribe: true}}, serverInfo: {name: $n, title: $t, version: $ver}}')"
}
provide_templates() {   # provide_templates ID -- the resource templates: a row as a page; files its folders, matches and previews; notes its find
    if [ "$sec" = vpn ]; then
        _vprivate=false; provide_person_ok && _vprivate=true
        rpc_result "$1" "$(jq -cn --argjson private "$_vprivate" '{resourceTemplates:(
            [{uriTemplate:"spark-shell://vpn/rows/recoveries/{after}",name:"recoveries",title:"next page of guarded native recovery history",mimeType:"application/json"}]
            + (if $private then [{uriTemplate:"spark-shell://vpn/rows/prepared/{reference}",name:"prepared",title:"private prepared VPN review",mimeType:"application/json"}] else [] end))}')"
        return
    fi
    if [ "$sec" = files ]; then rpc_result "$1" '{"resourceTemplates":[{"uriTemplate":"spark-shell://files/rows/{folder}{?from}","name":"folder","title":"a folder under the roots, a page of it from an entry","mimeType":"application/json"},{"uriTemplate":"spark-shell://files/rows/match/{words}","name":"match","title":"the names under your home that hold the words","mimeType":"application/json"},{"uriTemplate":"spark-shell://files/preview/{file}{?page}","name":"preview","title":"a file shown as a page","mimeType":"application/json"}]}'
    else rpc_result "$1" "$(jq -cn --arg s "$sec" '{resourceTemplates: ([{uriTemplate: ("spark-shell://" + $s + "/page/{row}"), name: "page", title: "a row shown as a page", mimeType: "application/json"}] + (if $s == "notes" then [{uriTemplate: "spark-shell://notes/rows/find/{words}", name: "find", title: "the notes whose text holds the words", mimeType: "application/json"}] else [] end))}')"; fi
}
provide_resource() {   # provide_resource ID METHOD URI -- a read, a subscription or its end: the section's own resources first, then its rows
    case $2 in resources/subscribe|resources/unsubscribe) provide_subscription "$@"; return ;; esac
    provide_resource_files "$@" && return 0
    provide_resource_special "$@" && return 0
    [ "$3" = "spark-shell://$sec/rows" ] || { rpc_error "$1" -32002 "no resource at that uri"; return 0; }
    case $2 in
        resources/read) provide_thumb_seen; provide_rows "$sec" > "$TMP/rows.last"; provide_seen   # the gate's and the watcher's
            rpc_result "$1" "$(jq -c --arg u "$3" --slurpfile T "$(lang_json)" "$ROW_KINDS$ROW_SAID"' kinded | sentenced($T[0]) | {contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/rows.last")" ;;

    esac
}
provide_resource_files() {   # provide_resource_files ID METHOD URI -- the files section's folders and previews, read; false when the uri is not one
    [ "$sec" = files ] && [ "$2" = resources/read ] || return 1
    case $3 in
        spark-shell://files/rows/?*)
            if provide_files_rows "$3" > "$TMP/folder.json"; then rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/folder.json")"
            else rpc_error "$1" -32002 "no folder at that uri"; fi ;;
        spark-shell://files/preview/?*)
            _pu=${3#spark-shell://files/preview/}; _ppg=1; _ppf=''
            case $_pu in *'?'*) _pq=${_pu#*'?'}; _pu=${_pu%%'?'*}
                case "&$_pq&" in *'&page='*) _ppg=${_pq#*page=}; _ppg=${_ppg%%'&'*} ;; esac
                case "&$_pq&" in *'&full=1&'*) _ppf=full ;; esac ;;
            esac
            if _pp=$(files_unb64 "$_pu") && files_page "$_pp" "$_ppg" "$_ppf" > "$TMP/page.out"; then rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/page.out")"
            elif [ -n "${_pp:-}" ]; then rpc_error "$1" -32002 "$(files_why "$_pp")"   # a file handed to home from outside: the view says why
            else rpc_error "$1" -32002 "no file at that uri"; fi ;;
        *) return 1 ;;
    esac
    return 0
}
provide_resource_special() {   # provide_resource_special ID METHOD URI -- one section's own resources: a read of them, or system's running list watched; false when the uri is not one
    case $sec:$2:$3 in
        vpn:resources/read:spark-shell://vpn/rows/profiles)
            provide_vpn_rows > "$TMP/vpn.page"
            rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/vpn.page")" ;;
        vpn:resources/read:spark-shell://vpn/rows/prepared/?*)
            provide_person_ok || { rpc_error "$1" -32002 'prepared VPN reviews are human-only'; return 0; }
            if provide_vpn_prepared "${3#spark-shell://vpn/rows/prepared/}" > "$TMP/vpn.page"; then
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/vpn.page")"
            else rpc_error "$1" -32002 'this VPN draft is unavailable or changed; prepare it again'; fi ;;
        vpn:resources/read:spark-shell://vpn/rows/recoveries/?*)
            _vpage=${3#spark-shell://vpn/rows/recoveries/}
            if printf '%s\n' "$_vpage" | grep -qxE '[0-9a-f]{32}'; then
                provide_vpn_recoveries "$_vpage" > "$TMP/vpn.page"
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/vpn.page")"
            else rpc_error "$1" -32002 'no VPN recovery page at that uri'; fi ;;
        theme:resources/read:spark-shell://theme/rows/device|theme:resources/read:spark-shell://theme/rows/device/*|theme:resources/read:spark-shell://theme/device/*)
            _apr=appearance_device; _apt=${3#spark-shell://theme/rows/}
            case $3 in spark-shell://theme/device/*) _apr=appearance_device_preview; _apt=${3#spark-shell://theme/device/}; _apt=${_apt%'?full=1'} ;; esac
            if provide_person_ok && "$_apr" "$_apt" > "$TMP/device.rows"; then
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/device.rows")"
            else rpc_error "$1" -32002 "system appearance unavailable"; fi ;;
        theme:resources/read:spark-shell://theme/rows/settings/?*)
            if provide_rows theme | appearance_section "${3#spark-shell://theme/rows/settings/}" > "$TMP/theme.section"; then
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/theme.section")"
            else rpc_error "$1" -32002 "no theme settings at that uri"; fi ;;
        theme:resources/read:spark-shell://theme/current-wallpaper|theme:resources/read:spark-shell://theme/current-wallpaper'?full=1')
            _af=''; case $3 in *'?full=1') _af=full ;; esac
            if appearance_preview "${THEME:-none}" "$_af" current > "$TMP/theme.preview"; then
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/theme.preview")"
            else rpc_error "$1" -32002 "no active theme wallpaper"; fi ;;
        theme:resources/read:spark-shell://theme/preview/?*)
            _ap=${3#spark-shell://theme/preview/}; _af=''
            case $_ap in *'?full=1') _ap=${_ap%'?full=1'}; _af=full ;; esac
            if case $_ap in exhibition/*) exhibition_poster "${_ap#*/}" "$_af" ;; */*) appearance_preview_art "${_ap%%/*}" "${_ap#*/}" "$_af" ;; *) appearance_preview "$_ap" "$_af" ;; esac > "$TMP/theme.preview"; then
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/theme.preview")"
            else rpc_error "$1" -32002 "no wallpaper at that uri"; fi ;;
        theme:resources/read:spark-shell://theme/rows/palette/?*|theme:resources/read:spark-shell://theme/rows/exports/?*|theme:resources/read:spark-shell://theme/rows/publish/?*)
            _path=${3#spark-shell://theme/rows/}
            case ${_path%%/*} in palette) _read=appearance_palette ;; exports) _read=appearance_exports ;; publish) _read=appearance_publish ;; esac
            if "$_read" "${_path#*/}" > "$TMP/terminal.rows"; then
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/terminal.rows")"
            else rpc_error "$1" -32002 "no palette at that uri"; fi ;;
        theme:resources/read:spark-shell://theme/rows/colors|theme:resources/read:spark-shell://theme/rows/colors/from|theme:resources/read:spark-shell://theme/rows/colors/pair|theme:resources/read:spark-shell://theme/rows/pointers)
            case ${3#spark-shell://theme/rows/} in colors) _apr=appearance_colors ;; colors/from) _apr=appearance_colors_from ;; colors/pair) _apr=appearance_pairs ;; pointers) _apr=appearance_pointers ;; esac
            if "$_apr" > "$TMP/theme.part"; then rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/theme.part")"
            else rpc_error "$1" -32002 "nothing at that uri: no theme in use"; fi ;;
        theme:resources/read:spark-shell://theme/rows/yours)
            rpc_result "$1" "$(appearance_yours | jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}')" ;;
        theme:resources/read:spark-shell://theme/rows/gallery)
            rpc_result "$1" "$(appearance_gallery | jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}')" ;;
        theme:resources/read:spark-shell://theme/rows/gallery/collection/online)
            rpc_result "$1" "$(exhibition_online_rows | jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}')" ;;
        theme:resources/read:spark-shell://theme/rows/gallery/collection/*)
            if appearance_gallery_collection "${3#spark-shell://theme/rows/gallery/collection/}" > "$TMP/theme.room"; then
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/theme.room")"
            else rpc_error "$1" -32002 "no collection at that uri"; fi ;;
        theme:resources/read:spark-shell://theme/rows/gallery/*/art)
            _ak=${3#spark-shell://theme/rows/gallery/}
            if appearance_art "${_ak%/art}" > "$TMP/theme.art"; then
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/theme.art")"
            else rpc_error "$1" -32002 "no compositions at that uri"; fi ;;
        theme:resources/read:spark-shell://theme/rows/gallery/*)
            if appearance_detail "${3#spark-shell://theme/rows/gallery/}" > "$TMP/theme.detail"; then
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents:[{uri:$u,mimeType:"application/json",text:tojson}]}' "$TMP/theme.detail")"
            else rpc_error "$1" -32002 "no theme at that uri"; fi ;;
        theme:resources/read:spark-shell://theme/rows/wallpapers)
            provide_thumb_seen; provide_wall_rows > "$TMP/wall.last"   # for the gate
            rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/wall.last")" ;;
        theme:resources/read:spark-shell://theme/rows/animations)
            rpc_result "$1" "$(provide_anim_rows | jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}')" ;;
        display:resources/read:spark-shell://display/rows/screen/?*)
            _psn=${3#spark-shell://display/rows/screen/}
            if case $_psn in */modes) provide_screen_modes "${_psn%/modes}" ;; *) provide_screen_rows "$_psn" ;; esac > "$TMP/screen.json"; then rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/screen.json")"
            else rpc_error "$1" -32002 "no screen at that uri"; fi ;;
        wired:resources/read:spark-shell://wired/rows/network/?*|wifi:resources/read:spark-shell://wifi/rows/network/?*)
            if provide_network_rows "$sec" "${3##*/}" > "$TMP/network.rows"; then rpc_result "$1" "$(jq -c --arg u "$3" "$ROW_KINDS"' kinded | {contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/network.rows")"
            else rpc_error "$1" -32002 "$(tl "no network interface at that uri")"; fi ;;
        printers:resources/read:spark-shell://printers/rows/add)
            provide_printers_add > "$TMP/printers.page"; rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/printers.page")" ;;
        scanners:resources/read:spark-shell://scanners/rows/scanner/?*)   # a scanner's page (group four)
            if _sci=$(files_unb64 "${3#spark-shell://scanners/rows/scanner/}") && provide_scanner_page "$_sci" > "$TMP/scanners.page"; then rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/scanners.page")"
            else rpc_error "$1" -32002 "no scanner at that uri"; fi ;;
        storage:resources/read:spark-shell://storage/rows/drive/?*)   # a network drive's page (group four)
            if _nda=$(files_unb64 "${3#spark-shell://storage/rows/drive/}") && provide_netdrive_page "$_nda" > "$TMP/storage.page"; then rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/storage.page")"
            else rpc_error "$1" -32002 "no network drive at that uri"; fi ;;
        printers:resources/read:spark-shell://printers/rows/printer/?*)
            if provide_printers_page "${3#spark-shell://printers/rows/printer/}" > "$TMP/printers.page"; then rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/printers.page")"
            else rpc_error "$1" -32002 "no printer at that uri"; fi ;;
        layout:resources/read:spark-shell://layout/rows/layout/?*)   # a saved layout's page (group five)
            if _lyn=$(files_unb64 "${3#spark-shell://layout/rows/layout/}") && provide_layout_page "$_lyn" > "$TMP/layout.page"; then rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/layout.page")"
            else rpc_error "$1" -32002 "no layout at that uri"; fi ;;
        window:resources/read:spark-shell://window/rows/?*)
            rpc_result "$1" "$(provide_window_rows "$3" | jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}')" ;;
        accounts:resources/read:spark-shell://accounts/rows/user/?*)   # a user's page (group four)
            provide_person_ok || { rpc_error "$1" -32002 "an account's page is the person's"; return 0; }
            _apn=$(files_unb64 "${3#spark-shell://accounts/rows/user/}") || _apn=''
            case $_apn in ''|*[!a-z0-9_-]*) rpc_error "$1" -32002 "no account at that uri"; return 0 ;; esac
            if provide_accounts_user_page "$_apn" > "$TMP/accounts.page"; then rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/accounts.page")"
            else rpc_error "$1" -32002 "no account at that uri"; fi ;;
        system:resources/read:spark-shell://system/rows/?*)
            if provide_system_page "${3#spark-shell://system/rows/}" > "$TMP/system.page" 2>/dev/null && [ -s "$TMP/system.page" ]; then
                [ "$3" != spark-shell://system/rows/running ] || provide_seen "$TMP/system.page" running
                rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/system.page")"
            else rpc_error "$1" -32002 "no tool page at that uri"; fi ;;
        bar:resources/read:spark-shell://bar/rows/pad)   # the minimized windows, the bar page's subpage
            provide_rows bar pad > "$TMP/rows.last"
            rpc_result "$1" "$(jq -c --arg u "$3" --slurpfile T "$(lang_json)" "$ROW_KINDS$ROW_SAID"' kinded | sentenced($T[0]) | {contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/rows.last")" ;;
        clock:resources/read:spark-shell://clock/rows/settings)   # time & language: the timers after the settings, apart, under no heading; no title of its own, so the path says settings / time & language
            provide_rows clock settings > "$TMP/rows.last"
            rpc_result "$1" "$(jq -c --arg u "$3" --slurpfile T "$(lang_json)" "$ROW_KINDS$ROW_SAID"' .rows |= map(if (.id | startswith("clock:row:timer-")) then .group = "" else . end) | .title = "" | kinded | sentenced($T[0]) | {contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/rows.last")" ;;
        *:resources/read:"spark-shell://$sec/page/"?*)
            if _pid=$(files_unb64 "${3#"spark-shell://$sec/page/"}") && provide_page "$sec" "$_pid" > "$TMP/rowpage.json" 2>/dev/null && [ -s "$TMP/rowpage.json" ]; then rpc_result "$1" "$(jq -c --arg u "$3" '{contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/rowpage.json")"
            else rpc_error "$1" -32002 "no page at that uri"; fi ;;
        notes:resources/read:spark-shell://notes/rows/folder)   # the notes page opens: the notes folder, made when missing, for files' view of it (#a5-notes-on-files)
            if _nfo=$(notes_floor_make) && _nfo=$(notes_floor); then
                rpc_result "$1" "$(jq -cn --arg u "$3" --arg here "$_nfo" '{title: "notes", here: $here, rows: [], short: []} | {contents: [{uri: $u, mimeType: "application/json", text: tojson}]}')"
            else rpc_error "$1" -32002 "${_nfo:-$(tl 'could not make ~/notes')}"; fi ;;
        notes:resources/read:spark-shell://notes/rows/find/?*)
            if NOTES_WORDS=$(files_unb64 "${3##*/}") && [ -n "$NOTES_WORDS" ] && provide_rows notes > "$TMP/notes.found.json"; then
                rpc_result "$1" "$(jq -c --arg u "$3" '.rows |= map(select(.tool.name == "notes_open")) | .short = [] | {contents: [{uri: $u, mimeType: "application/json", text: tojson}]}' "$TMP/notes.found.json")"
            else rpc_error "$1" -32002 "no search at that uri"; fi
            NOTES_WORDS='' ;;
        *) return 1 ;;
    esac
    return 0
}
provide_notes_append() {   # provide_notes_append ID ARGS -- the text skips the token grammar
    printf '%s' "$2" | jq -e 'type == "object" and keys == ["name","text"]
        and (.name | type == "string" and length > 0 and length <= 4096 and (test("[\u0000-\u001f\u007f-\u009f]") | not))   # a path under the notes folder: notes_note holds it there
        and (.text | type == "string" and length > 0 and length <= 16384 and (test("[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f]") | not))' >/dev/null 2>&1 \
        || { rpc_error "$1" -32602 'notes_append takes a note by its path in ~/notes and text of 1 to 16384 characters; only tabs and line breaks are allowed controls'; return 0; }
    _pna_name=$(printf '%s' "$2" | jq -r .name)
    printf '%s' "$2" | jq -j .text > "$TMP/note.append" || { provide_refuse "$1" 'the text could not be prepared; nothing appended'; return 0; }
    rm -f "$TMP/action.effect"
    if _pna_out=$(PROVIDE_EFFECT=1 note_append "$_pna_name" "$TMP/note.append" 2>/dev/null); then
        rm -f "$TMP/note.append"
        [ -s "$TMP/action.effect" ] || { provide_refuse "$1" 'the text may have been appended, but the note could not be read back; check it before trying again'; return 0; }
        rpc_result "$1" "$(jq -cn --arg r "$_pna_out" --slurpfile e "$TMP/action.effect" '{receipt:$r,effect:$e[0]}' | jq -c '{content:[{type:"text",text:tojson}],structuredContent:.,isError:false}')"
        [ -z "$SUBSCRIBED" ] || rpc_note notifications/resources/updated '{"uri":"spark-shell://notes/rows"}'
    else
        rm -f "$TMP/note.append"
        provide_refuse "$1" "${_pna_out:-could not append the text; check the note before trying again}"
    fi
}
provide_ask() {   # worker question: the parent relays it; the reader delivers its exact answer
    [ -n "${CLIENT_ELICITATION:-}" ] || return 1
    _aid="ask-$1"
    rm -f "$TMP/call.answer"
    printf '%s' "$_aid" | jq -Rs . | tr -d '\n' > "$TMP/call.ask-id"
    jq -cn --arg i "$_aid" --arg m "$2" --arg f "$3" --arg t "$4" '{jsonrpc:"2.0",id:$i,method:"elicitation/create",params:{message:$m,requestedSchema:{type:"object",properties:{($f):{type:"string",title:$t,maxLength:256}},required:[$f]}}}' > "$TMP/call.ask.new"
    mv "$TMP/call.ask.new" "$TMP/call.ask"
    while [ ! -f "$TMP/call.answer" ]; do sleep 0.1; done
    rm -f "$TMP/call.ask-id"
    _ans=$(jq -r --arg f "$3" 'select(.result.action == "accept") | .result.content[$f] // "" | tostring' "$TMP/call.answer" | scrub_text | tr -d '\n' | cut -c1-256)
    [ -n "$_ans" ] || return 1
    printf '%s' "$_ans"
}

provide_call() {   # provide_call ID PARAMS -- a tool call: the arguments checked, the row, the gate, the step, the answer
    # The terminal shares execution, but does not request a presentation refresh.
    PROVIDE_INLINE_ROWS=''; [ -n "${PROVIDE_RESULT_FILE:-}" ] || PROVIDE_INLINE_ROWS=1
    rm -f "$TMP/no-undo" "$TMP/action.status" "$TMP/call.view"
    # a line each: compact JSON holds no newline
    _parts=$(printf '%s' "$2" | jq -er 'select(type == "object" and (.name | type == "string") and ((if has("arguments") then .arguments else {} end) | type == "object")
        and (._meta.progressToken == null or (._meta.progressToken | type == "string" or type == "number")))
        | ((.name | gsub("[\u0000-\u001f]"; " ")), (.arguments // {} | tojson), (._meta.progressToken // "" | if . == "" then "" else tojson end)) | "." + .' 2>/dev/null) \
        || { rpc_error "$1" -32602 'tools/call needs a name, object arguments and a string or number progress token'; return 0; }
    provide_fields 3 || { rpc_error "$1" -32602 'the tool fields are incomplete'; return 0; }
    _name=$_field1; _args=$_field2; _tok=$_field3
    unset _field1 _field2 _field3 _field4 _field5
    case $_name in *[!a-z0-9_]*|[!a-z]*|'') rpc_error "$1" -32602 "no tool by that name"; return 0 ;; esac
    WIN_LABELS_READ=''   # each call reads the windows anew
    { tool_spec "$_name" && { [ "$_ts" = "$sec" ] || provide_borrowed "$_name"; }; } || { rpc_error "$1" -32602 "no tool $_name in $sec"; return 0; }
    case $(provide_ai):$_th in
        off:*) rpc_error "$1" -32602 "the AI is off on this account: $_name is not run"; return 0 ;;
        read:*r*|act:*) ;;
        read:*) rpc_error "$1" -32602 "the AI only reads on this account: $_name changes something"; return 0 ;;
    esac
    _title=$_tt   # saved: the undo's tool_spec below resets _tt
    _bad=$(tool_args_bad "$_args") || _bad='invalid arguments'
    [ -z "$_bad" ] || { rpc_error "$1" -32602 "$_name: $_bad"; return 0; }
    _protected=''
    case $_th in *p*|*a*) _protected=1 ;; esac
    if [ -n "$_tq" ] && printf '%s' "$_args" | jq -e --arg k "$_tq" 'type == "object" and has($k)' >/dev/null; then _protected=1; fi
    [ -z "$_protected" ] || provide_authorize "$1" "$_name" "$_args" || { rpc_error "$1" -32602 "$_name requires local human authorization for this call"; return 0; }
    [ "$_name" != notes_append ] || { provide_special "$1" provide_notes_append "$1" "$_args"; return 0; }
    if [ "$_name" = theme_device ]; then provide_special "$1" provide_device "$1" "$_args"; return 0; fi
    case $_name in theme_copy_color|theme_export_palette) provide_special "$1" provide_palette_call "$1" "$_name" "$_args"; return 0 ;; esac
    case $_name in theme_keep|theme_let_go|theme_job|theme_job_stop) provide_special "$1" provide_exhibition_call "$1" "$_name" "$_args"; return 0 ;; esac
    [ "$sec" != files ] || { provide_special "$1" provide_files_call "$1" "$_name" "$_args"; return 0; }   # files: not the panel's gate
    [ "$sec" != clipboard ] || { provide_special "$1" provide_clipboard_call "$1" "$_name" "$_args"; return 0; }   # the history: its own steps, a person's alone
    [ "$sec" != passwords ] || { provide_special "$1" provide_vault_call "$1" "$_name" "$_args"; return 0; }   # the keyring: its own steps, a person's alone
    [ "$sec" != accounts ] || { provide_special "$1" provide_accounts_call "$1" "$_name" "$_args"; return 0; }   # the accounts: the root helper's steps, a person's alone
    [ "$sec" != vpn ] || { provide_special "$1" provide_vpn_call "$1" "$_name" "$_args"; return 0; }
    [ "$sec:$_name" != firewall:firewall_read ] || firewall_read_start   # here, not in the call's own process: the helper outlives it
    { [ "$sec" != firewall ] || [ "$_ts" != firewall ]; } || { provide_special "$1" provide_firewall_call "$1" "$_name" "$_args"; return 0; }   # network discovery's switch runs as printing's
    # a tool another section owns, on this page (provide_borrowed): it runs as its own section's, and the answer is this
    # page's rows
    PROVIDE_PAGE=$sec; sec=$_ts
    provide_special "$1" provide_call_run "$1"
    sec=$PROVIDE_PAGE
}
provide_borrowed() {   # provide_borrowed TOOL -- whether this page shows a row of another section's that runs TOOL: the language
    # on time & language's; about's project row stands on system's about page (group four)
    case $sec:$1 in clock:language_use|system:about_site|scanners:printers_setup|firewall:printers_discovery_on|firewall:printers_discovery_off) return 0 ;; esac   # printing's step: scanners with no scanner tool
    return 1
}
provide_call_run() {   # native preflight, execution and readback share one monitored lifetime
    provide_call_value "$1" || return 0
    provide_call_listed "$1" || return 0
    _g=$(panel_gate "$sec" "$_act" "$_arg") || { PANEL_ROW_MATCHED=''; provide_refuse "$1" "$(printf '%s' "$_g" | scrub_text)"; return 0; }
    PANEL_ROW_MATCHED=''
    # read before the step: undo puts back the state now
    _undo='null'; PANEL_INV=$(panel_inverse "$sec" "$_act" "$_g"); PANEL_INV_READ=1; _inv=${PANEL_INV%%"$TAB"*}
    if [ -n "$_inv" ] && action_tool "$sec" "$_inv"; then _undo=$(tool_call_json "$_tool" "$_tv") || _undo='null'; fi
    # a removal that asks nothing is one that can be taken back: with no undo to hand over, nothing is removed
    case $_name in theme_delete|storage_forget|layout_delete|reminders_delete)
        [ "$_undo" != null ] || { provide_refuse "$1" "$(tl 'not removed: its undo could not be kept')"; return 0; } ;;
    esac
    provide_call_step "$1" || return 0
    if [ "$_rc" -ne 0 ]; then provide_refuse "$1" "${_out:-$sec: $_title did not work}"; return 0; fi
    case $_name in notes_add|reminders_*|output_volume|output_adjust|output_mute|output_unmute|microphone_volume|microphone_adjust|microphone_mute|microphone_unmute|window_focus|window_close)
        [ -s "$TMP/action.effect" ] || { provide_refuse "$1" 'the action may have happened, but its result could not be read back; check the current state before trying again' unconfirmed; return 0; } ;;
    esac
    provide_call_answer "$1"
}
provide_call_value() {   # provide_call_value ID -- _v the value, _plain the arguments less the secret, _act and _arg the step; a name resolved to its file, UID or window; false after a refusal
    # the value (text extras slugged) and the arguments less the secret
    _parts=$(printf '%s' "$_args" | jq -r --arg p "$_tp" --arg x "$_te" --arg q "$_tq" '. as $a
        | (if $p == "" then "" else [$a[$p] | tostring] + [$x | split(" ")[] | select(. != "") | split(":") | [(.[0] | rtrimstr("?")), .[1]] | . as $e | select($a[$e[0]] != null) | $e[0] + "=" + (($a[$e[0]] | tostring) | if $e[1] == "text" or $e[1] == "name" then ascii_downcase | gsub("[^a-z0-9]+"; "-") | gsub("^-+|-+$"; "") | .[0:40] else . end)] | join(" ") end),
          (if $q == "" then . else del(.[$q]) end | tojson)')
    _v=${_parts%%"$NL"*}; _parts=${_parts#*"$NL"}
    _plain=${_parts%%"$NL"*}; _parts=''
    PANEL_PASS=''; [ -z "$_tq" ] || PANEL_PASS=$(printf '%s' "$_args" | jq -r --arg q "$_tq" '.[$q] // ""')   # a password: never a file, never a line out
    case $_name in
        wifi_hidden) _v=$_plain ;;
        notes_new)   # the folder a new note goes in (F7: the one on screen), read from the call itself, held under the notes folder
            NOTES_FOLDER=$(printf '%s' "$_args" | jq -r '.folder // ""'); export NOTES_FOLDER; _v=''
            [ -z "$NOTES_FOLDER" ] || { _nfd=$(notes_floor_ok "$NOTES_FOLDER") && [ -d "$_nfd" ]; } || { provide_refuse "$1" "notes: $(tl 'that is no folder in ~/notes')"; return 1; } ;;
        notes_add) _v=$(printf '%s' "$_args" | jq -r '.text // ""') ;;
        notes_open) _resolved=$(notes_note "$_v") || { provide_refuse "$1" "notes: $(tl 'no note is called %s in ~/notes' "$_v")"; return 1; }; _v=${_resolved#"$(notes_floor)"/} ;;
        reminders_done|reminders_snooze|reminders_delete) _resolved=$(rem_find "$_v") || { provide_refuse "$1" 'select one reminder by its UID; that name is missing or ambiguous'; return 1; }; _v=$(printf '%s' "$_resolved" | cut -f2) ;;
        window_focus|window_close) win_label > "$TMP/win.labels"; WIN_LABELS_READ=1   # read once for check, name and step
            _v=$(win_named "$_v") || { provide_refuse "$1" 'select one open window by its ID; that name is missing or ambiguous'; return 1; } ;;
    esac
    case $_name in notes_open|reminders_done|reminders_snooze|reminders_delete|window_focus|window_close) _plain=$(jq -cn --arg n "$_v" '{name:$n}') ;; esac
    _act=$_ta; _arg=$_v; [ "$_ta" != '=' ] || { _act=$_v; _arg=''; }   # a palette's step is its name alone
    if [ "$_name" = reminders_add ] && ! rem_parse "$_v" >/dev/null 2>&1; then   # no time in the words: one question first
        case $(printf '%s' "$_v" | tr 'A-Z' 'a-z') in "remind me to "*) _v=$(printf '%s' "$_v" | cut -c14-) ;; "remind me "*) _v=$(printf '%s' "$_v" | cut -c11-) ;; esac
        _when=$(provide_ask "$1" "When" when "5pm, tomorrow 9:00, in 20 min") || {
            [ -f "$TMP/cancel.${_call_key:-none}" ] || provide_refuse "$1" "not done: no time given"; return 1;
        }
        _v="$_when $_v"; _arg=$_v
    fi
    return 0
}
provide_call_listed() {   # provide_call_listed ID -- the rows the host has are the allowlist, unless the tool is free; false after a refusal.
    # A pick's value is its own tool where it has one (the bar's place, output, input, language), else the step's setter;
    # its own other steps count too (a chosen layout's remove).
    # A typed row's tool (one that asks its fields) takes what is typed in them: its other arguments as the row has them,
    # the asked fields left out on both sides, so a default the row holds for one never refuses what is typed (home's
    # file types, group six). An asked field is only the value typed; each typed tool checks it in its own step. A muted row offers only its more and its moves: its tool, step, switch and look do nothing now (the minimized
    # windows' sizes on the bar, what needs spark where spark is not)
    PANEL_ROW_MATCHED=''
    case $_th in *f*) return 0 ;; esac
    provide_quick "$sec" "$_name" "$_v" && _quick=1 || _quick=''
    if [ -z "$_quick" ]; then
        [ -s "$TMP/rows.last" ] || provide_rows "$PROVIDE_PAGE" > "$TMP/rows.last"
        cat "$TMP/rows.last" > "$TMP/rows.json"
        [ "$sec" != bar ] || provide_rows bar pad >> "$TMP/rows.json"   # the minimized windows' page counts too
        [ "$PROVIDE_PAGE:$_name" != system:about_site ] || provide_system_page details >> "$TMP/rows.json"   # about's page: its project row
        case $PROVIDE_PAGE:$_name in printers:printers_test|printers:printers_pause|printers:printers_resume|printers:printers_remove)   # a printer's page
            printer_status 2>/dev/null | jq -r '.queues[]?.name' 2>/dev/null | while IFS= read -r _pqn; do provide_printers_page "$_pqn"; done >> "$TMP/rows.json" ;; esac
        case $PROVIDE_PAGE:$_name in printers:printers_discovery_on|printers:printers_discovery_off|printers:printers_look) provide_printers_add >> "$TMP/rows.json" ;; esac   # the add page's switch and its find
        case $PROVIDE_PAGE:$_name in scanners:scanners_document|scanners:scanners_photo|scanners:scanners_remove)   # a scanner's page
            scanner_status 2>/dev/null | jq -r '.scanners[]?.id' 2>/dev/null | while IFS= read -r _sci; do provide_scanner_page "$_sci"; done >> "$TMP/rows.json" ;; esac
        case $PROVIDE_PAGE:$_name in storage:storage_login|storage:storage_forget) netdrive_rows | cut -d "$US" -f1 | while IFS= read -r _nda; do provide_netdrive_page "$_nda"; done >> "$TMP/rows.json" ;; esac   # a network drive's page
        if [ "$sec" = theme ]; then   # the wallpaper rows count too
            [ -s "$TMP/wall.last" ] || provide_wall_rows > "$TMP/wall.last"
            cat "$TMP/wall.last" >> "$TMP/rows.json"
        fi
        jq -e -s --arg n "$_name" --argjson a "$_plain" 'any(.[] | ((.rows // [])[] | (if .muted then {more, place} else . end) | .tool, (.more // [])[], (.step // empty | . as $s | $s.values[] | . as $v | if $v.tool != null then $v.tool elif $s.set != null then ($s.set | .arguments[$s.key] = $v.sent) else empty end, ($v.more // [])[]), .switch.turn_on, .switch.turn_off, .place.up, .place.down, .look), .look_back | select(. != null); . as $t | $t.name == $n and ($t.arguments == $a or ((($t.ask // []) | length) > 0 and ($a | with_entries(select(.key as $k | ($t.ask | index([$k])) == null))) == (($t.arguments // {}) | with_entries(select(.key as $k | ($t.ask | index([$k])) == null))))))' "$TMP/rows.json" >/dev/null 2>&1 \
            && PANEL_ROW_MATCHED=1
    fi
    [ -n "$_quick$PANEL_ROW_MATCHED" ] || provide_in_use "$sec" "$_name" "${_arg:-$_act}" \
        || { provide_refuse "$1" "${_arg:-$_act} is not in the list now"; return 1; }
}
provide_device() {
    _dc=$(printf '%s' "$2" | jq -er '.name')
    _rev=$(printf '%s' "$2" | jq -er '.expected')
    if ! provide_person_ok || ! (device_stage "$_dc") || [ "$(device_revision)" != "$_rev" ]; then
        provide_refuse "$1" "$(tl 'appearance changed or unavailable; reopen and try again')"; return
    fi
    if ! greetd_ours || [ ! -f "$ROOT/$LOGIN_ETC/apply.py" ]; then
        provide_refuse "$1" "$(tl 'run spark-shell on login before changing system appearance')"; return
    fi
    device_admin || { provide_refuse "$1" "$(tl 'only an administrator can change the login screen')"; return; }
    if term_device_sudo "$_dc" "$_rev" </dev/null >/dev/null 2>&1 && (device_read "$ROOT/$LOGIN_ETC"; [ "$DEVICE_CHOICE" = "$_dc" ]); then
        rpc_result "$1" "$(jq -cn --arg r "$(tl 'updated for everyone. desktop themes unchanged')" '{status:"succeeded",receipt:$r}|{content:[{type:"text",text:tojson}],structuredContent:.,isError:false}')"
    else provide_refuse "$1" "$(tl 'change not confirmed; check the selection and retry')"; fi
}
provide_palette_call() {
    _theme=$(printf '%s' "$3" | jq -r .name)
    if [ "$2" = theme_copy_color ]; then set -- "$1" appearance_copy_color "$(printf '%s' "$3" | jq -r .key)"
    else set -- "$1" appearance_save_palette "$(printf '%s' "$3" | jq -r .format)"; fi
    if _answer=$("$2" "$_theme" "$3" 2>&1); then
        rpc_result "$1" "$(jq -cn --arg r "$_answer" '{receipt:$r}|{content:[{type:"text",text:tojson}],structuredContent:.,isError:false}')"
    else provide_refuse "$1" "${_answer:-palette unavailable}"; fi
}
provide_special() {   # ID OPERATION ARGS -- the same cancellation and deadline for structured operations
    _special_id=$1; shift
    if provide_python_ok && { [ ! -p "$TMP/call.ticks" ] || [ -L "$TMP/call.ticks" ]; }; then
        # CLI recovery creates a nested scratch directory too. Set up its
        # clock before any domain work, without following an existing link.
        if ! mkfifo "$TMP/call.ticks"; then
            if [ "${_method:-}" = resources/read ]; then rpc_error "$_special_id" -32000 'the resource monitor could not start'
            else provide_refuse "$_special_id" 'the operation monitor could not start'; fi
            return 0
        fi
    fi
    rm -f "$TMP/special.result" "$TMP/special.error" "$TMP/call.rc" "$TMP/call.ask" "$TMP/call.aside" "$TMP/call.ask-id" "$TMP/call.answer" "$TMP/rows.seen.next" "$TMP/rows.seen.running.next" "$TMP/thumbs.seen.next"
    ( provide_close_authority; PROVIDE_RESULT_FILE=$TMP/special.result; PROVIDE_ERROR_FILE=$TMP/special.error; "$@"; echo $? > "$TMP/call.rc" ) 3>&- 4<&- 5>&- 7<&- & _w=$!
    provide_wait_call "$_special_id" || return 0
    if [ -s "$TMP/special.error" ]; then rpc_error "$_special_id" "$(jq -r .code "$TMP/special.error")" "$(jq -r .message "$TMP/special.error")"
    elif [ -s "$TMP/special.result" ]; then
        rpc_result_file "$_special_id" "$TMP/special.result"
        for _seen_name in rows.seen rows.seen.running thumbs.seen; do
            [ ! -f "$TMP/$_seen_name.next" ] || mv -f "$TMP/$_seen_name.next" "$TMP/$_seen_name"
        done
    elif [ "${_method:-}" = resources/read ]; then rpc_error "$_special_id" -32000 'the resource read ended without a result'
    else provide_refuse "$_special_id" 'the operation ended without a result; inspect its state before retrying' unconfirmed; fi
    [ "${_method:-}" = resources/read ] || [ -z "$SUBSCRIBED" ] || {
        jq -e '.structuredContent.rows != null' "$TMP/special.result" >/dev/null 2>&1 || provide_poked
    }
}
provide_seconds() {   # PROVIDE_SECONDS: monotonic on Linux, without a process or subshell per poll
    if { IFS='. ' read -r _seconds _ < /proc/uptime; } 2>/dev/null; then
        case $_seconds in ''|*[!0-9]*) ;; *) PROVIDE_SECONDS=$_seconds; return ;; esac
    fi
    PROVIDE_SECONDS=$(date +%s)
}
provide_stop_ticks() {   # the call's clock has no descendants and never outlives its provider
    # No state needs flushing. Reap even if TERM is ignored or arrives while
    # the async shell is still starting, before it has exec'd the clock.
    [ -z "${CALL_TICKER:-}" ] || { kill -KILL "$CALL_TICKER" 2>/dev/null || :; wait "$CALL_TICKER" 2>/dev/null || :; CALL_TICKER=''; }
    exec 7<&-
}
# a question of the step's, taken aside before it is read: one published while the last is on its way keeps its name and
# goes with the next look. Read and then removed, it was removed unread, and its step waited two minutes for an answer
provide_send_ask() {   # provide_send_ask FILE -- no process where there is none: it is asked ten times a second
    [ -f "$1" ] && mv "$1" "$1.sent" 2>/dev/null || return 0
    rpc_send "$(cat "$1.sent")"; rm -f "$1.sent"
}
provide_wait_call() {   # ID -- monitor the existing worker; no reply after a cancellation
    CALL_WORKER=$_w
    _timeout=${SPARK_SHELL_CALL_TIMEOUT:-120}
    case $_timeout in ''|*[!0-9]*) _timeout=120 ;; esac
    [ "$_timeout" -ge 1 ] && [ "$_timeout" -le 120 ] || _timeout=120
    provide_seconds
    _deadline=$(( PROVIDE_SECONDS + _timeout )); _i=0; _stopped=''; _monitor_failed=''; CALL_TICKER=''
    if provide_python_ok; then
        # A slow worker must not spawn a new sleep process every poll. Only
        # ticks cross this private pipe; authority and protocol descriptors do not.
        _tick_python=$(command -v python3)
        ( provide_close_authority; exec "$_tick_python" -I -S "$REPO/lib/mcp_input.py" --ticks ) </dev/null >"$TMP/call.ticks" 3>&- 4<&- 5>&- 6<&- 7<&- 8>&- & CALL_TICKER=$!
        exec 7<"$TMP/call.ticks"
    fi
    while kill -0 "$_w" 2>/dev/null && [ ! -f "$TMP/call.rc" ]; do
        if [ -f "$TMP/cancel.${_call_key:-none}" ]; then
            _stopped=cancelled; provide_stop_worker "$_w"; break
        fi
        provide_seconds
        if [ "$PROVIDE_SECONDS" -ge "$_deadline" ]; then
            _stopped=unconfirmed; provide_stop_worker "$_w"; break
        fi
        provide_send_ask "$TMP/call.ask"; provide_send_ask "$TMP/bt.ask"
        if [ -f "$TMP/call.aside" ]; then   # the opener is starting (files_launch): the dialog steps aside now, not at the call
            rm -f "$TMP/call.aside"
            [ -z "$_tok" ] || rpc_note notifications/progress "$(jq -cn --argjson t "$_tok" --argjson p "$_i" '{progressToken:$t,progress:$p,message:"opening"}')"
        fi
        if [ -n "$_tok" ] && [ $((_i % 5)) -eq 0 ]; then rpc_note notifications/progress "$(jq -cn --argjson t "$_tok" --argjson p "$_i" --arg s "$sec" '{progressToken:$t,progress:$p,message:($s + ": working")}')"
        fi
        _i=$((_i + 1))
        if [ -n "$CALL_TICKER" ]; then
            # The wait for a tick ends by itself where the shell can do that: bash runs a trap only between
            # commands, so a TERM that lands as this read starts waits for the read to return, and a clock that was
            # suspended never lets it (a provider's shutdown passed five seconds on Arch and Fedora, four times in
            # four days). A status over 128 is that wait's end or a signal, not the clock's end.
            _tick_rc=0
            # shellcheck disable=SC2086,SC3045   # one option and its value, or nothing; -t only under bash 4 and later
            IFS= read -r ${PROVIDE_TICK_WAIT:-} _tick <&7 || _tick_rc=$?
            if [ "$_tick_rc" -ne 0 ] && [ "$_tick_rc" -le 128 ]; then
                _stopped=unconfirmed; _monitor_failed=1; provide_stop_worker "$_w"; break
            fi
        else sleep 0.1; fi
    done
    provide_stop_ticks
    wait "$_w" 2>/dev/null || :
    CALL_WORKER=''
    if [ -n "$_stopped" ]; then
        PANEL_PASS=''; BT_BRIDGE=''; PANEL_INV=''; PANEL_INV_READ=''; PANEL_JOURNAL=''
        if [ "$_stopped" != cancelled ]; then
            if [ -n "$_monitor_failed" ] && [ "${_method:-}" = resources/read ]; then rpc_error "$1" -32000 'the resource monitor stopped unexpectedly'
            elif [ -n "$_monitor_failed" ]; then provide_refuse "$1" 'the operation monitor stopped; it may have changed state, so inspect it before retrying' unconfirmed
            elif [ "${_method:-}" = resources/read ]; then rpc_error "$1" -32000 'the resource read timed out'
            else provide_refuse "$1" 'the operation timed out; it may have changed state, so inspect it before retrying' unconfirmed; fi
        fi
        return 1
    fi
    return 0
}
provide_call_step() {   # provide_call_step ID -- the step in a child, progress and pairing questions relayed meanwhile; _rc and _out its result; false after a refusal
    BT_BRIDGE=''
    if [ "$_name" = bluetooth_pair ]; then
        [ -n "$CLIENT_PAIRING" ] || { provide_refuse "$1" "pairing needs a client that supports native pairing questions"; return 1; }
        BT_BRIDGE=$TMP
        rm -f "$TMP/bt.cancel" "$TMP/bt.ask"
        printf '%s\n' "$1" > "$TMP/bt.call-id"
    fi
    export BT_BRIDGE
    rm -f "$TMP/opened" "$TMP/action.effect" "$TMP/call.rc" "$TMP/step.open" "$TMP/step.lit" "$TMP/step.discovery"   # a step that ends early leaves no status: never the last call's
    : > "$TMP/step.mark"   # reread settings only when the step wrote them
    PROVIDE_EFFECT=1; PANEL_JOURNAL=off   # the panel's recent picks and undo journal are its own
    if panel_step "$sec" "$_act" "$_g" > "$TMP/call.out" 2>&1; then _rc=0; else _rc=$?; fi
    PANEL_PASS=''; BT_BRIDGE=''; PANEL_INV=''; PANEL_INV_READ=''; PANEL_JOURNAL=''; WIN_LABELS_READ=''; rm -f "$TMP/bt.call-id" "$TMP/bt.ask"
    _out=$(scrub_text < "$TMP/call.out")
    if [ -n "$(find "$CONFIG" "$THEME_ENV" -newer "$TMP/step.mark" 2>/dev/null)" ]; then
        # This worker reloads its own values; the parent must retain its old
        # mark so the next request also reloads the changed configuration.
        for _k in $THEME_KEYS; do unset "$_k"; done; config_load; theme_load
    fi
    return 0
}
provide_call_answer() {   # provide_call_answer ID -- the result: the receipt, the undo, the palette and animation for the dialog to repaint, the effect, the rows
    if [ "$_name" = theme_palette ] && provide_person_ok; then
        _out=$(tl 'desktop updated. system unchanged')
    fi
    _pal='null'; _trn='null'   # the palette now, for the dialog to repaint
    [ "$sec" != theme ] || { _trn=$(dialog_transitions); _trn=$(jq -cn --arg t "$_trn" '$t'); }   # and the animation: "" plays none
    if [ "$_name" = theme_preview ]; then   # a look: nothing to undo
        _trn=null; _undo=null; _pal=$(cat "$TMP/preview.palette" 2>/dev/null || :); [ -n "$_pal" ] || _pal=null; rm -f "$TMP/preview.palette"
    fi
    [ "$sec" != theme ] || [ "$_name" = theme_preview ] || { panel_load; _pal=$(jq -cn --arg f "$HEX_FG" --arg a "$HEX_ACCENT" --arg m "$PANEL_MUTED" --arg b "$PANEL_BG" --arg h "$PANEL_HI" --arg r "${HEX_ANSI_1:-}" --arg g "${HEX_ANSI_2:-}" --arg y "$(bar_style GLYPH_FAMILY stone)" '{HEX_FG: $f, HEX_ACCENT: $a, PANEL_MUTED: $m, PANEL_BG: $b, PANEL_HI: $h, HEX_ANSI_1: $r, HEX_ANSI_2: $g, GLYPH_FAMILY: $y}
        + ($ENV | with_entries(select(.key | test("^HEX_ANSI_([0-9]|1[0-5])$"))))'); }   # for the pieces the dialog draws
    if [ -s "$TMP/network.undo" ]; then _undo=$(tool_call_json "${sec}_restore" "$(cat "$TMP/network.undo")"); fi
    if [ -s "$TMP/sound.undo" ]; then _undo=$(tool_call_json "${sec}_restore" "$(cat "$TMP/sound.undo")"); fi
    if [ -s "$TMP/screen.undo" ]; then _undo=$(cat "$TMP/screen.undo"); fi   # kept now: the one the change would have had; in use already: none
    [ ! -e "$TMP/no-undo" ] || _undo='null'
    _try='null'; if [ -s "$TMP/screen.trial" ]; then _try=$(cat "$TMP/screen.trial"); _undo='null'; fi   # a trial takes itself back
    # the rows go with the answer; gate and watcher take them as seen
    [ -s "$TMP/action.effect" ] || printf 'null' > "$TMP/action.effect"
    if [ -z "$PROVIDE_INLINE_ROWS" ] || [ -f "$TMP/opened" ] || [ "$sec" = system ]; then printf 'null' > "$TMP/rows.last.new"   # system: no rows; the host reads again
    else provide_thumb_seen; provide_rows "$PROVIDE_PAGE" > "$TMP/rows.last.new" && cp "$TMP/rows.last.new" "$TMP/rows.last" && provide_seen; fi
    # where the step lands (printing's add: the printer's page, or printing with the scanner lit): its own section's alone
    _sop=''; [ ! -s "$TMP/step.open" ] || _sop=$(sed -n 1p "$TMP/step.open"); _slt=''; [ ! -s "$TMP/step.lit" ] || _slt=$(sed -n 1p "$TMP/step.lit")
    case $_sop in "spark-shell://$sec/rows"|"spark-shell://$sec/rows/"*) ;; *) _sop='' ;; esac
    _sdi=''; [ ! -s "$TMP/step.discovery" ] || _sdi=off   # a find with network discovery off: it looked for nothing
    rm -f "$TMP/step.open" "$TMP/step.lit" "$TMP/step.discovery"
    rpc_result "$1" "$(jq -cn --arg r "$_out" --argjson u "$_undo" --argjson p "$_pal" --argjson t "$_trn" --argjson trial "$_try" --argjson o "$([ -f "$TMP/opened" ] && echo true || echo false)" --arg v "$(cat "$TMP/call.view" 2>/dev/null || :)" --arg open "$_sop" --arg lit "$_slt" --arg discovery "$_sdi" \
        --slurpfile e "$TMP/action.effect" --slurpfile rows "$TMP/rows.last.new" --slurpfile words "$(lang_json)" "$ROW_KINDS$ROW_SAID"'
        (if $o then {opened: true}
         else {receipt: $r} + (if $v == "" then {} else {view: $v} end) + (if $u == null then {} else {undo: $u} end) + (if $p == null then {} else {palette: $p} end)
            + (if $t == null then {} else {transitions: $t} end) + (if $trial == null then {} else {trial: $trial} end) + (if $rows[0] == null then {} else {rows: ($rows[0] | kinded | sentenced($words[0]))} end)
            + (if $open == "" then {} else {open: $open} end) + (if $lit == "" then {} else {lit: $lit} end)
            + (if $discovery == "" then {} else {discovery: $discovery} end) end)
        + (if $e[0] == null then {} else {effect: $e[0]} end)
        | . + {status:"succeeded"}
        | {content: [{type: "text", text: (del(.rows) | tojson)}], structuredContent: ., isError: false}')"
    rm -f "$TMP/action.effect" "$TMP/rows.last.new"
}
provide_quick() {   # provide_quick SECTION TOOL VALUE -> 0 when the rows always list it
    case $1:$2 in
        wifi:wifi_connect|wifi:wifi_disconnect|wifi:wifi_forget)
            wifi_is_ref "$3" || return 1
            wifi_profile_selected "$3" | jq -e --arg tool "$2" '.mutable and .kind != "interface" and ($tool == "wifi_connect" or .kind != "access-point") and ($tool != "wifi_disconnect" or .connected)' >/dev/null
            return ;;
    esac
    [ "$1" = theme ] || return 1
    case $2 in
        theme_palette) case $(theme_kind "$3") in shipped|bundled|yours|saved|none) return 0 ;; look) [ "$3" = "${THEME:-}" ] ;; *) return 1 ;; esac ;;
        theme_wallpaper) [ "$OS" != Darwin ] && [ "$DESKTOP" = sway ] && { wall_shipped "$3" || [ "$3" = default ] || art_still "$3" >/dev/null; } ;;
        theme_text) case $3 in bigger|smaller|[6-9]|[1-3][0-9]|40) [ -n "$(look_font_size)" ] ;; *) return 1 ;; esac ;;
        theme_transparency) case ${3%\%} in more|less|[0-9]|[1-4][0-9]|50) return 0 ;; *) return 1 ;; esac ;;
        theme_preview) [ "$3" = off ] || case $(theme_kind "$3") in shipped|yours) return 0 ;; *) return 1 ;; esac ;;
        theme_animation) case " next back none own $ANIMATION_NAMES " in *" $3 "*) return 0 ;; *) return 1 ;; esac ;;
        theme_family) case " $GLYPH_FAMILIES " in *" ${3:-none} "*) return 0 ;; *) return 1 ;; esac ;;
        theme_face) case " $FONT_FACES " in *" ${3:-none} "*) return 0 ;; *) return 1 ;; esac ;;
        theme_motion|theme_online) case $3 in on|off) return 0 ;; *) return 1 ;; esac ;;
        *) return 1 ;;
    esac
}
provide_ai() {   # -> the AI setting that holds on this channel: the person's own channel is no model's (act), any other the account's AI_ACCESS
    # an undo's inverses run as the undo itself was let run: the gate already held for the call that began it. WANT_UNDO
    # is this process's own, set around them alone, never exported
    if [ "${SPARK_SHELL_MODEL_CALL:-}" = 1 ]; then accounts_ai
    elif provide_person_ok || [ "${WANT_UNDO:-}" = 1 ]; then echo act; else accounts_ai; fi
}
provide_refuse() {   # ID SENTENCE [STATUS] -- uncertain mutations are distinct from refusals
    _refused_status=${3:-failed}
    if [ -z "${3:-}" ] && [ -f "$TMP/action.status" ]; then
        _operation_status=$(cat "$TMP/action.status")
        case $_operation_status in failed|cancelled|partial|unconfirmed) _refused_status=$_operation_status ;; esac
    fi
    rpc_result "$1" "$(jq -cn --arg t "$2" --arg s "$_refused_status" '{content: [{type: "text", text: $t}], structuredContent:{status:$s,receipt:$t}, isError: true}')"
}
cmd_provide() {   # cmd_provide SECTION
    [ $# -eq 1 ] || refuse_in provide "one section: $(printf '%s' "$PROVIDE_SECTIONS" | sed 's/ /, /g')" >&2
    [ "$1" != system ] || system_state_names
    provide_main "$1"
}


provide_stop_worker() (   # PID -- stop descendants before their parent; the owning caller waits to reap it
    proc_ended "$1" && exit 0   # a zombie has no work to stop; avoid probing its former descendants
    kill -STOP "$1" 2>/dev/null || exit 0
    _group=$(proc_group "$1")
    for _child in $(proc_children "$1"); do
        # A display recovery timer owns another session and must outlive this call.
        if [ -n "$_group" ] && [ "$(proc_group "$_child")" = "$_group" ]; then provide_stop_worker "$_child"; fi
    done
    kill -TERM "$1" 2>/dev/null || :
    kill -CONT "$1" 2>/dev/null || :
    sleep 0.05
    kill -KILL "$1" 2>/dev/null || :
)

provide_subscription() {   # one watcher per URI; duplicate subscribe is idempotent
    _thumb_notify=''
    case $3 in "spark-shell://$sec/rows") ;; spark-shell://system/rows/running) [ "$sec" = system ] || { rpc_error "$1" -32002 'no resource at that uri'; return; } ;; *) rpc_error "$1" -32002 'that resource does not support subscriptions'; return ;; esac
    _subpid=$(awk -F '\t' -v u="$3" '$1 == u {print $2}' "$TMP/subscriptions")
    if [ "$2" = resources/unsubscribe ]; then
        [ -z "$_subpid" ] || [ "$_subpid" = - ] || { provide_stop_worker "$_subpid"; wait "$_subpid" 2>/dev/null || :; }
        rm -rf "$PLOCK.rows.${3##*/}"   # the stopped watcher may have died before writing its wake
        [ "$sec" != firewall ] || firewall_session_stop
        awk -F '\t' -v u="$3" '$1 != u' "$TMP/subscriptions" > "$TMP/subscriptions.new"
        mv "$TMP/subscriptions.new" "$TMP/subscriptions"
    elif [ -z "$_subpid" ]; then
        [ "$sec" != firewall ] || firewall_session_start
        _subscription_index=$((_subscription_index + 1))
        WATCH_URI=$3; WATCH_KEY=$_subscription_index; _subpid=-
        _subseen=$TMP/rows.seen; [ "$3" != spark-shell://system/rows/running ] || _subseen=$TMP/rows.seen.running
        _subsum=''; _subdelivery=''
        [ ! -f "$_subseen" ] || { IFS= read -r _subsum; IFS= read -r _subdelivery; } < "$_subseen" || :
        _subthumb=''; _subthumb_delivery=''
        if [ "$sec" = theme ]; then
            [ ! -f "$TMP/thumbs.seen" ] || { IFS= read -r _subthumb; IFS= read -r _subthumb_delivery; } < "$TMP/thumbs.seen" || :
            _thumb_now=$(provide_thumb_revision)
            [ "$_thumb_now" = "$_subthumb" ] || { _subthumb=$_thumb_now; _thumb_notify=1; }
        fi
        if [ "$3" = spark-shell://system/rows/running ]; then
            provide_watch system running "$_subsum" "$_subdelivery" 5>"$TMP/in" 3>&- 4<&- & _subpid=$!
        elif [ "$sec" = system ]; then
            _sum=$({ cksum < "$SYSTEM_CHECK"; } 2>/dev/null) || _sum=''
            provide_watch_check "$_sum" 5>"$TMP/in" 3>&- 4<&- & _subpid=$!
        else
            case " $PROVIDE_WATCHED " in *" $sec "*) provide_watch "$sec" '' "$_subsum" "$_subdelivery" "$_subthumb" "$_subthumb_delivery" 5>"$TMP/in" 3>&- 4<&- & _subpid=$! ;; esac
        fi
        printf '%s\t%s\t%s\n' "$3" "$_subpid" "$WATCH_KEY" >> "$TMP/subscriptions"
    fi
    SUBSCRIBED=''; [ ! -s "$TMP/subscriptions" ] || SUBSCRIBED=1
    rpc_result "$1" '{}'
    [ -z "$_thumb_notify" ] || provide_poked "$3"
    [ "$2" != resources/subscribe ] || [ -z "$POKE_HELD" ] || { POKE_HELD=''; provide_poked "$3"; }
}
provide_unwatch_all() {
    while IFS="$TAB" read -r _uri _pid _subkey; do
        [ "$_pid" = - ] || { provide_stop_worker "$_pid"; wait "$_pid" 2>/dev/null || :; }
    done < "$TMP/subscriptions"
}

provide_input_put() {   # bounded spool; at most one short FIFO wakeup is outstanding
    _acked=0; [ ! -f "$TMP/input.ack" ] || IFS= read -r _acked < "$TMP/input.ack"
    _charge=$((${#1} + 1)); [ "$_charge" -ge 4096 ] || _charge=4096
    _queued_bytes=$((${_queued_bytes:-0} + _charge)); _queued_sequence=$((${_queued_sequence:-0} + 1))
    [ $((_queued_bytes - _acked)) -le 2097152 ] || { kill -TERM "$$"; exit 1; }
    printf '%s\n%s\n' "$_charge" "$1" > "$TMP/input.queue.$_queued_sequence.new" && mv "$TMP/input.queue.$_queued_sequence.new" "$TMP/input.queue.$_queued_sequence" || { kill -TERM "$$"; exit 1; }
    if mkdir "$TMP/input.wake" 2>/dev/null; then fifo_put input || { kill -TERM "$$"; exit 1; }; fi
}
provide_input_portable() {   # recovery installations without Python: bounded POSIX framing, no extra resident process
    LC_ALL=C; export LC_ALL
    _buffer=''; _discard=''; _queued_sequence=0; _queued_bytes=0
    while :; do
        dd bs=4096 count=1 of="$TMP/input.chunk" 2>/dev/null || break
        [ -s "$TMP/input.chunk" ] || break
        # Shell variables cannot retain NUL. Replace it with an invalid JSON
        # control byte, rather than silently changing a request into valid JSON.
        _chunk=$(tr '\000' '\001' < "$TMP/input.chunk"; printf '.')
        _chunk=${_chunk%.}
        while [ -n "$_chunk" ]; do
            case $_chunk in
                *"$NL"*) _piece=${_chunk%%"$NL"*}; _chunk=${_chunk#*"$NL"}; _complete=1 ;;
                *) _piece=$_chunk; _chunk=''; _complete='' ;;
            esac
            if [ -z "$_discard" ]; then
                _buffer=$_buffer$_piece
                if [ "${#_buffer}" -gt "$PROVIDE_LINE_MAX" ]; then _buffer=''; _discard=1; fi
            fi
            if [ -n "$_complete" ]; then
                if [ -n "$_discard" ]; then provide_input_put oversize; else provide_input_portable_line "$_buffer"; fi
                _buffer=''; _discard=''
            fi
        done
    done
    if [ -n "$_discard" ]; then provide_input_put oversize; elif [ -n "$_buffer" ]; then provide_input_portable_line "$_buffer"; fi
    provide_input_put eof
}
provide_input_portable_line() {
    if [ -f "$TMP/call.ask-id" ] && printf '%s' "$1" | jq -e --slurpfile id "$TMP/call.ask-id" '(.method == null) and .id == $id[0]' >/dev/null 2>&1; then
        printf '%s' "$1" > "$TMP/call.answer.new" && mv "$TMP/call.answer.new" "$TMP/call.answer"
        return
    fi
    _pi=$(printf '%s' "$1" | jq -c 'select(type=="object" and .jsonrpc=="2.0" and (.method|type)=="string" and has("id")) | .id | select(type=="string" or (type=="number" and .==floor and .>=-9007199254740991 and .<=9007199254740991)) | if type=="number" then floor else . end' 2>/dev/null) || _pi=''
    if [ -n "$_pi" ]; then
        _pk=$(printf '%s' "$_pi" | sha256_of /dev/stdin)
        if grep -qxF "$_pk" "$TMP/input.seen" 2>/dev/null; then provide_input_put "duplicate $_pi"; return; fi
        printf '%s\n' "$_pk" >> "$TMP/input.seen"
    fi
    if printf '%s' "$1" | jq -e '(.params.arguments | type) == "object" and (.params.arguments | has("password"))' >/dev/null 2>&1; then
        provide_input_put "credentials ${_pi:-null}"; return
    fi
    _in=$(printf '%s' "$1" | jq -c 'select(type=="object" and .jsonrpc=="2.0") | (if (.method=="tools/call" or .method=="resources/read") and has("id") then {call:.id} elif .method=="notifications/cancelled" and (has("id") | not) then {cancel:.params.requestId} else empty end)
        | select((if has("call") then .call else .cancel end) | type=="string" or (type=="number" and .==floor and .>=-9007199254740991 and .<=9007199254740991))' 2>/dev/null) || _in=''
    if [ -n "$_in" ]; then
        _ci=$(printf '%s' "$_in" | jq -c 'if has("call") then .call else .cancel end | if type=="number" then floor else . end')
        _ck=$(printf '%s' "$_ci" | sha256_of /dev/stdin)
        if printf '%s' "$_in" | jq -e 'has("call")' >/dev/null; then printf '%s' "$_ci" > "$TMP/pending.$_ck"; provide_input_put "call $_ck $1"; return
        elif [ "$(cat "$TMP/pending.$_ck" 2>/dev/null)" = "$_ci" ]; then : > "$TMP/cancel.$_ck"; provide_input_put "cancel $_ck"; return; fi
    fi
    provide_input_put "in $1"
}

provide_close_authority() {   # the native host's reserved endpoint is never inherited by domain children
    exec 9>&-
    unset SPARK_SHELL_AUTH_FD
}

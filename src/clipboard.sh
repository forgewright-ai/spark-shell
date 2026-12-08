# shellcheck extended-analysis=false
# --- clipboard: the history of the text copied (A4), the person's alone. Off until turned on (CLIPBOARD_HISTORY). A
# watcher, wl-paste --watch under a keeper that starts it again if it dies, hands each copy to lib/clipboard.py, which
# keeps it in $STATE_DIR/clipboard unless it is marked sensitive or is over 64 KB. Its page is the dialog's alone: never
# on spark's MCP list, its rows private, its steps a person's. Turned off, and at off desktop, the watcher ends and the
# file goes.
# sets: CLIPBOARD_KEEP CLIPBOARD_PY
# reads: CONFIG MODE REPO SCRUB_JQ STATE_DIR TMP
CLIPBOARD_PY=$REPO/lib/clipboard.py
# the keeper: the watcher again when it ends by itself; never once the session is gone, nor after five ends within a
# minute of their start
CLIPBOARD_KEEP='n=0; while :; do t=$(date +%s); "$@"; [ -S "${XDG_RUNTIME_DIR:-/nonexistent}/${WAYLAND_DISPLAY:-none}" ] || break; [ $(( $(date +%s) - t )) -lt 60 ] || n=0; n=$((n + 1)); [ "$n" -le 5 ] || break; sleep 1; done'
clipboard_py() { python3 -I "$CLIPBOARD_PY" "$@"; }
clipboard_file() { printf '%s' "$STATE_DIR/clipboard"; }
clipboard_pid_file() { printf '%s' "$STATE_DIR/clipboard.pid"; }   # one place, whatever session asks: off from a console finds the watcher
clipboard_tick() { sed 's/.*) //' "/proc/$1/stat" 2>/dev/null | cut -d ' ' -f 20; }   # clipboard_tick PID -> the clock tick it started at: with its pid, that process and no later one
clipboard_watcher() {   # -> the keeper's pid, its process group's; false when none runs
    read -r _cwp _cwt 2>/dev/null < "$(clipboard_pid_file)" || return 1
    case $_cwp in ''|*[!0-9]*) return 1 ;; esac
    [ -n "$_cwt" ] && [ "$(clipboard_tick "$_cwp")" = "$_cwt" ] || return 1
    printf '%s\n' "$_cwp"
}
clipboard_start() {   # the watcher, once, while the history is on in a Wayland session
    [ "$CLIPBOARD_HISTORY" = yes ] && [ -n "${WAYLAND_DISPLAY:-}" ] && wm_paste_here || return 0
    ! clipboard_watcher >/dev/null || return 0
    mkdir_private "$STATE_DIR"
    (   # a watcher started by a page holds none of its host's endpoints: the consent socket, the agent's, the lifetime pipe
        provide_close_authority
        case ${SPARK_SHELL_LIFETIME_FD:-} in ''|*[!0-9]*) ;; *) eval "exec $SPARK_SHELL_LIFETIME_FD<&-" ;; esac
        unset SPARK_SHELL_AUTH_AGENT_FD SPARK_SHELL_LIFETIME_FD
        wm_paste_watch "$CLIPBOARD_KEEP" python3 -I "$CLIPBOARD_PY" keep "$(clipboard_file)" "$CONFIG"
        printf '%s %s\n' "$!" "$(clipboard_tick "$!")" > "$(clipboard_pid_file)"
    ) 3>&- 4<&- 5>&- 6<&- 7<&- 8>&-
}
clipboard_stop() {   # the keeper, wl-paste and a reader end together, three seconds at most
    if _csp=$(clipboard_watcher); then
        kill -s TERM -- "-$_csp" 2>/dev/null || :
        _csn=0; while kill -0 "$_csp" 2>/dev/null && [ "$_csn" -lt 30 ]; do sleep 0.1; _csn=$((_csn + 1)); done
    fi
    rm -f "$(clipboard_pid_file)"
}
clipboard_follow() {   # the watcher and the file as CLIPBOARD_HISTORY says: on starts it, off ends it and deletes the history
    if [ "$CLIPBOARD_HISTORY" = yes ]; then clipboard_start; else clipboard_stop; clipboard_py forget "$(clipboard_file)"; fi
}
clipboard_off() {   # off, off desktop: the watcher ends and the history is deleted
    clipboard_watcher >/dev/null || [ -e "$(clipboard_file)" ] || return 0
    if [ "$MODE" = dry ]; then row would clipboard "the clipboard's history ended and deleted"; return 0; fi
    clipboard_stop; clipboard_py forget "$(clipboard_file)"
    row ok clipboard "the clipboard's history ended and deleted"
}
cmd_clipboard() {   # desktop clipboard start -- sway's: the watcher up when the history is on
    case ${1:-} in
        start) config_load; clipboard_start ;;
        *) refuse_in clipboard "start is its one word: spark-shell home clipboard on|off turns the history on or off" ;;
    esac
}

# --- its page, the dialog's alone
tool_spec_clipboard() {   # the page's steps: a person's alone (p), so no model's list ever holds one
    case $1 in
        clipboard_copy)    _ts=clipboard _ta=copy _tp=id _tk=string _th=p _tt='clipboard copy ID' _td='Put an entry of the history back on the clipboard, and close.' ;;
        clipboard_remove)  _ts=clipboard _ta=remove _tp=id _tk=string _th=p _tt='clipboard remove ID' _td='Remove an entry from the history; undo puts it back while the dialog stays open.' ;;
        clipboard_clear)   _ts=clipboard _ta=clear _th=p _tt='clipboard clear' _td='Empty the history; undo puts it back while the dialog stays open.' ;;
        clipboard_restore) _ts=clipboard _ta=restore _tp=receipt _tk=string _th=p _tt='clipboard restore RECEIPT' _td='Put back what a remove or a clear took.' ;;
        *) return 1 ;;
    esac
}
clipboard_private_tmp() {   # the page's working files in the session's runtime folder, gone with the dialog: its rows and undo hold entries
    [ -n "${XDG_RUNTIME_DIR:-}" ] || refuse_in provide "the clipboard's page needs the session's runtime folder (XDG_RUNTIME_DIR)" >&2
    clipboard_tmp_left
    _cpt=$(mktemp -d "$XDG_RUNTIME_DIR/spark-shell-clipboard.$$-$(clipboard_tick $$).XXXXXX") || refuse_in provide "no folder for the clipboard's page in $XDG_RUNTIME_DIR" >&2
    rm -rf "$TMP"; TMP=$_cpt
}
clipboard_tmp_left() {   # the folders of pages whose provider ended without its cleanup (killed): their receipts hold entries
    for _ctl in "$XDG_RUNTIME_DIR"/spark-shell-clipboard.*; do
        [ -d "$_ctl" ] || continue
        _ctp=${_ctl##*/spark-shell-clipboard.}; _ctp=${_ctp%.*}
        case $_ctp in [0-9]*-*) ;; *) rm -rf "$_ctl"; continue ;; esac   # one named before a page's pid and tick were
        [ "$(clipboard_tick "${_ctp%%-*}")" = "${_ctp#*-}" ] || rm -rf "$_ctl"
    done
}
provide_clipboard_rows() {   # -> the page's rows resource: the entries for the person alone, each string scrubbed
    if ! provide_person_ok; then
        jq -cn '{title: "clipboard", state: "", rows: [{id: "clipboard:person", sign: "blank", text: "the clipboard'"'"'s history shows in the dialog alone", tool: null, more: [], columns: [], muted: true}], short: ["clipboard:person"], private: true}'
        return 0
    fi
    _cro=off; [ "$CLIPBOARD_HISTORY" != yes ] || _cro=on
    clipboard_py rows "$(clipboard_file)" "$_cro" | jq -c "walk(if type == \"string\" then $SCRUB_JQ else . end)"
}
provide_clipboard_call() {   # provide_clipboard_call ID TOOL ARGUMENTS -- a step on the history; the answer carries the rows as they are now
    _cid=$(printf '%s' "$3" | jq -r '.id // ""'); _crn=$(printf '%s' "$3" | jq -r '.receipt // ""')
    _cf=$(clipboard_file); _cundo=null
    case $2 in
        clipboard_copy)
            clipboard_py copy "$_cf" "$_cid" || { provide_refuse "$1" "$(tl 'not copied: the entry is gone, or the clipboard did not take it')"; return 0; }
            rpc_result "$1" '{"content":[{"type":"text","text":"copied"}],"structuredContent":{"opened":true,"status":"succeeded"},"isError":false}'
            return 0 ;;
        clipboard_remove|clipboard_clear)
            # the receipts counted 1, 2, 3 in the page's own folder: an undo names its one
            _crc=$(( $(cat "$TMP/receipts" 2>/dev/null || echo 0) + 1 )); echo "$_crc" > "$TMP/receipts"; _crf=$TMP/receipt.$_crc
            if [ "$2" = clipboard_remove ]; then
                clipboard_py remove "$_cf" "$_cid" "$_crf" || { rm -f "$_crf"; provide_refuse "$1" "$(tl 'that entry is gone already')"; return 0; }
                _cr=$(tl 'removed')
            else
                clipboard_py clear "$_cf" "$_crf"; _cr=$(tl 'the history is clear')
            fi
            _cundo=$(jq -cn --arg r "$_crc" '{name: "clipboard_restore", arguments: {receipt: $r}}') ;;
        clipboard_restore)
            case $_crn in ''|*[!0-9]*) provide_refuse "$1" "$(tl 'nothing to undo')"; return 0 ;; esac
            [ -f "$TMP/receipt.$_crn" ] || { provide_refuse "$1" "$(tl 'nothing to undo')"; return 0; }
            clipboard_py restore "$_cf" "$TMP/receipt.$_crn"; _cr=$(tl 'put back') ;;
        *) provide_refuse "$1" "no step $2 here"; return 0 ;;
    esac
    provide_clipboard_rows > "$TMP/clipboard.rows"
    rpc_result "$1" "$(jq -cn --arg r "$_cr" --argjson u "$_cundo" --slurpfile rows "$TMP/clipboard.rows" '
        {receipt: $r, status: "succeeded", rows: $rows[0]} + (if $u == null then {} else {undo: $u} end)
        | {content: [{type: "text", text: .receipt}], structuredContent: ., isError: false}')"
    rm -f "$TMP/clipboard.rows"
}

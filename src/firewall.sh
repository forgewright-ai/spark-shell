# shellcheck extended-analysis=false
# --- fixed firewall domain operations and exact MCP selections
# reads: REPO SCRUB_JQ STATE_DIR TMP
# The firewall's read on network (the security ruling of 2026-12-25): a read nobody asked for never asks for a
# password. Before it, pkcheck asks polkit, with no prompt, whether this provider may read the firewall's status; only
# its 0 starts the read. A read the person's Enter started may ask; one that was refused, cancelled or ended stays so
# (firewall.held) until the next Enter. Its files are in the provider's own folder (FIREWALL_TMP), which its watcher's
# reads share. The observing helper lives while network is on screen, one at a time.
firewall_may_read() {   # whether polkit lets this provider read the status with no prompt: pkcheck answers 0 in 3 seconds
    command -v pkcheck >/dev/null 2>&1 || return 1
    _fmr=$(sed 's/.*) //' "/proc/$$/stat" 2>/dev/null | cut -d' ' -f20) || _fmr=''
    case $_fmr in ''|*[!0-9]*) return 1 ;; esac
    pkcheck --action-id ai.forgewright.spark-shell.firewall.status --process "$$,$_fmr,$(id -u)" </dev/null >/dev/null 2>&1 3>&- 4<&- 5>&- 6<&- 7<&- 8>&- & _fmp=$!
    _fmt=0
    while ! proc_ended "$_fmp" && [ "$_fmt" -lt 30 ]; do sleep .1; _fmt=$((_fmt + 1)); done
    if ! proc_ended "$_fmp"; then kill -KILL "$_fmp" 2>/dev/null || :; wait "$_fmp" 2>/dev/null || :; return 1; fi
    if wait "$_fmp"; then return 0; else return 1; fi
}
firewall_session_start() {   # [asked] -- the observing helper, when the read may start (asked: the person's Enter)
    firewall_session_stop
    [ ! -f "${FIREWALL_TMP:-$TMP}/firewall.held" ] || return 0
    [ "${1:-}" = asked ] || firewall_may_read || return 0
    : > "${FIREWALL_TMP:-$TMP}/firewall.open"
    # a read polkit allowed with no prompt is loading, never waiting for authorization (a Debian install, 2026-12-25)
    [ "${1:-}" != asked ] || : > "${FIREWALL_TMP:-$TMP}/firewall.asked"
    ( provide_close_authority; exec python3 -B -I "$REPO/lib/firewall_session.py" serve "${FIREWALL_TMP:-$TMP}" "$$" ) </dev/null >/dev/null 2>&1 3>&- 4<&- 5>&- 6<&- 7<&- 8>&- & FIREWALL_SESSION_PID=$!
    _fst=0
    while [ ! -f "${FIREWALL_TMP:-$TMP}/firewall.session" ] && kill -0 "$FIREWALL_SESSION_PID" 2>/dev/null && [ "$_fst" -lt 50 ]; do sleep .1; _fst=$((_fst + 1)); done
    # Failed startup stays failed until unsubscribe. Never fall back to a
    # separately authorized status call from a background poll.
}
firewall_session_stop() {
    if [ -n "${FIREWALL_SESSION_PID:-}" ]; then
        kill "$FIREWALL_SESSION_PID" 2>/dev/null || :
        _fse=0
        while ! proc_ended "$FIREWALL_SESSION_PID" && [ "$_fse" -lt 40 ]; do sleep .1; _fse=$((_fse + 1)); done
        kill -KILL "$FIREWALL_SESSION_PID" 2>/dev/null || :
        wait "$FIREWALL_SESSION_PID" 2>/dev/null || :
    fi
    FIREWALL_SESSION_PID=''
    rm -f "${FIREWALL_TMP:-$TMP}/firewall.open" "${FIREWALL_TMP:-$TMP}/firewall.session" "${FIREWALL_TMP:-$TMP}/firewall.asked"
}
firewall_read_start() {   # the person's Enter on the firewall row: a new read, which may ask, on the helper while network is on screen
    rm -f "${FIREWALL_TMP:-$TMP}/firewall.held"
    awk -F '\t' '$1 == "spark-shell://firewall/rows" {f = 1} END {exit !f}' "$TMP/subscriptions" 2>/dev/null || return 0
    firewall_session_start asked
}
firewall_status() {   # the state now: the observing helper's while it runs, else one read (the caller judged it may start)
    if [ -f "${FIREWALL_TMP:-$TMP}/firewall.open" ]; then
        _fss=''; [ ! -f "${FIREWALL_TMP:-$TMP}/firewall.session" ] || IFS= read -r _fss < "${FIREWALL_TMP:-$TMP}/firewall.session" || :
        # after a change, the helper's snapshot may still be the one before it (it samples, it is not told): read again
        # until its snapshot carries the change's own receipt (a keep on a trial changes no policy), for 3 seconds by
        # the clock after the first read, then say whatever it read (a CI runner, 2026-12-25, read inbound "drop" just
        # after it was set to "accept")
        _fwxe=''; [ ! -f "${FIREWALL_TMP:-$TMP}/firewall.expect" ] || IFS= read -r _fwxe < "${FIREWALL_TMP:-$TMP}/firewall.expect" || :
        rm -f "${FIREWALL_TMP:-$TMP}/firewall.expect"
        _fwxd=$(($(date +%s) + 3))
        while :; do
            _fwxo=$(SPARK_SHELL_FIREWALL_SESSION=$_fss python3 -B -I "$REPO/lib/firewall_session.py" read) && _fwxr=0 || _fwxr=$?
            [ -n "$_fwxe" ] && [ "$_fwxr" = 0 ] && [ "$(date +%s)" -lt "$_fwxd" ] || break
            [ "$(printf '%s' "$_fwxo" | jq -r '.receipt // empty' 2>/dev/null)" != "$_fwxe" ] || break
            sleep .1
        done
        printf '%s\n' "$_fwxo"
        return "$_fwxr"
    else python3 -B -I "$REPO/lib/firewall_service.py" status; fi
}
cmd_firewall() {
    # This command owns no background work. Preserve the caller's PID so its
    # death also closes the authorization host's lifetime channel.
    rm -rf "$TMP"
    exec python3 -B -I "$REPO/lib/firewall_cli.py" "$@"
}
firewall_rows() {   # STATE_FILE -- project verified public state, retaining exact policy and rule identities
    # The firewall on network (the owner, 2026-12-24): its switch first under no heading, then inbound and outbound,
    # two picks dimmed while it is off, their values kept, then its rules and "add a rule". What else filters traffic
    # here is one quiet row, said only when something is there. A change under trial or one that was cut short keeps
    # its own steps on the switch's row.
    _fw_person=false; provide_person_ok && _fw_person=true
    jq -c --argjson person "$_fw_person" --slurpfile T "$(lang_json)" 'def clean: '"$SCRUB_JQ"';
        def tr: ($T[0][.] // .);
        def said: if .=="drop" then "blocked" elif .=="accept" then "allowed" else . end;   # in words; the stored value stays (#395)
        . as $state | .reference as $target |
        (if (.status=="unmanaged" or .status=="unresolved") and .saved_policy!=null then .saved_policy + {enabled:false} else .policy end) as $policy |
        ((.status|IN("trial","unresolved","adoptable"))|not) as $normal |
        ([(.native_owners.firewalld | select(type=="object" and (.service=="present" or .nft_table=="observed")) | "firewalld"),
          (.native_owners.ufw | select(type=="object" and (.configured_enabled=="yes" or .ipv4_chains!="not-observed" or .ipv6_chains!="not-observed")) | "UFW"),
          (.native_owners.legacy | select(type=="object" and (.ipv4_filter_table=="observed" or .ipv6_filter_table=="observed")) | "iptables")]
         | if length==0 and ($state.other_tables>0 or $state.other_filter_hooks>0) then ["other nftables rules"] else . end) as $others |
        # a default as a pick: blocked or allowed, the other default kept as it is; dimmed while the firewall is off
        def default($way; $other):
            {id:($target+":"+$way),text:($way|tr),columns:[],tool:null,more:[],row_kind:"choice",
             step:{values:[["drop","accept"][] as $v | {shown:($v|said|tr),sent:$v,
                     tool:{name:"firewall_defaults",arguments:({target:$target} + {($way):$v, ($other):$policy[$other]})}}],
                   at:(["drop","accept"] | index($policy[$way])),kind:"pick"}}
            + (if $policy.enabled then {} else {muted:true} end);
        {title:("firewall"|tr),state:((if .status=="unresolved" then "change cut short, no rules active" elif .status=="adoptable" then "change cut short -- take it as it is"
               elif .status=="trial" then "trial -- keep it or it goes back" elif .status=="adopted" and .policy.enabled then "on, earlier change not confirmed" elif .policy.enabled then "on" else "off" end)|tr),
         rows:([{id:$target,sign:"blank",text:("firewall"|tr),columns:[],tool:null,
            switch:(if $normal then {on:.policy.enabled,turn_on:{name:"firewall_enable",arguments:{target:$target}},turn_off:{name:"firewall_disable",arguments:{target:$target}}} else null end),
            more:(if .status=="unresolved" then
                (if $person then [{name:"firewall_reconcile",arguments:{target:$target},said:("take it as it is"|tr)}] else [] end)
                elif .status=="adoptable" then
                (if $person then [{name:"firewall_adopt",arguments:{target:$target},said:("take it as it is"|tr)}] else [] end)
                elif .status=="trial" then
                (if $person then [{name:"firewall_confirm",arguments:{target:$target},said:("keep the change"|tr)}] else [] end)
                + [{name:"firewall_cancel",arguments:{target:$target},said:("go back"|tr)}]
                else (if .undo_policy!=null then [{name:"firewall_undo",arguments:{target:$target},said:("go back to the previous rules"|tr)}] else [] end) end)} + (if $normal then {row_kind:"switch"} else {} end)]
            + (if .status=="trial" then [((.trial_remaining_ms/1000|ceil) as $n | {id:($target+":lease"),text:("goes back in"|tr),
                columns:[(if $n==1 then "%d second" else "%d seconds" end | tr | sub("%d"; $n|tostring)),("unless you keep the change"|tr)],tool:null,more:[],muted:true})] else [] end)
            + (if .saved_policy!=null then [{id:($target+":saved"),text:("rules removed from the system"|tr),columns:[("saved rules stay off until you turn it on"|tr)],tool:null,more:[],muted:true}] else [] end)
            + (if .unresolved!=null then [{id:($target+":unresolved"),text:("change cut short"|tr),columns:[.unresolved,("its result is not confirmed, nothing replays"|tr)],tool:null,more:[],muted:true}] else [] end)
            + (if .interrupted!=null then [{id:($target+":interrupted"),text:("change cut short"|tr),columns:[.interrupted,("the next change records it"|tr)],tool:null,more:[],muted:true}] else [] end)
            + (if $normal then [default("inbound"; "outbound"), default("outbound"; "inbound")]
               else [{id:($target+":inbound"),text:("inbound"|tr),columns:[$policy.inbound|said|tr],tool:null,more:[],row_kind:"fact"},
                     {id:($target+":outbound"),text:("outbound"|tr),columns:[$policy.outbound|said|tr],tool:null,more:[],row_kind:"fact"}] end)
            # a rule as a name and its value (#395): "tcp 22", then "inbound, allowed, eth0" joined by a middle dot, in the language in use;
            # the stored direction and verdict go to its change as they are
            + [$policy.rules[] | . as $rule | {id:($target+":"+.id),text:(.protocol+" "+(if .port==null then ("all ports"|tr) else (.port|tostring) end)),
                columns:[[(if .direction=="input" then "inbound" elif .direction=="output" then "outbound" else .direction end | tr),
                          (.verdict | said | tr)] + (if .interface==null then [] else [.interface] end) | join(" \u00b7 ")],
                tool:(if $normal then {name:"firewall_rule",arguments:{target:$target,rule:.id,direction:.direction,verdict:.verdict,protocol:.protocol,port:(.port // 0),interface:(.interface // "")},
                    ask:["direction","verdict","protocol","port","interface"]} else null end),
                more:(if $normal then [{name:"firewall_remove_rule",arguments:{target:$target,rule:$rule.id},said:("remove"|tr)}] else [] end)}]
            + (if $normal then [{id:($target+":add"),text:("add a rule"|tr),columns:[],
                tool:{name:"firewall_rule",arguments:{target:$target,rule:"new",direction:"input",verdict:"accept",protocol:"tcp",port:0,interface:""},
                      ask:["direction","verdict","protocol","port","interface"]},more:[]}] else [] end)
            + (if ($others|length)>0 then [{id:($target+":others"),text:("also active: %s"|tr|sub("%s"; $others|join(", "))),
                columns:[],tool:null,more:[],muted:true}] else [] end))} |
        .short=[.rows[].id] | walk(if type=="string" then clean else . end)' "$1"
}
provide_firewall_rows() {   # the firewall's rows; read only as firewall_may_read allows or the person's Enter asked (FIREWALL_ASKED)
    if [ -f "${FIREWALL_TMP:-$TMP}/firewall.held" ]; then firewall_unread; return; fi
    if [ -f "${FIREWALL_TMP:-$TMP}/firewall.open" ] || [ -n "${FIREWALL_ASKED:-}" ] || firewall_may_read; then
        if firewall_status > "$TMP/firewall.state"; then
            firewall_rows "$TMP/firewall.state"
            firewall_last "$TMP/firewall.state"
            return
        fi
        # waiting for the person's answer, or a refusal with something to set up: the page says so; a cancelled or
        # ended read, and any other refusal, holds until Enter
        case $(jq -r '.status // empty' "$TMP/firewall.state" 2>/dev/null) in
            pending) firewall_unavailable "$TMP/firewall.state"; return ;;
            failed) [ -z "$(firewall_setup_need)" ] || { firewall_unavailable "$TMP/firewall.state"; return; } ;;
        esac
        : > "${FIREWALL_TMP:-$TMP}/firewall.held"
        firewall_unread
    else
        firewall_unread
    fi
}
firewall_last_said() {   # the last known state and its age as network's row says it ("on, 2 h ago"), or "not read"
    # firewall.last is any of the person's programs' to write: a fixed word and a past time are taken, nothing else,
    # and they only say; nothing that acts is drawn from them
    _fl=''; { IFS= read -r _fl < "$STATE_DIR/firewall.last"; } 2>/dev/null || :
    _flw=${_fl%% *}; _fla=${_fl#* }
    case $_flw in on|off|interrupted) ;; *) tl 'not read'; return ;; esac
    case $_fla in ''|*[!0-9]*|????????????*) tl 'not read'; return ;; esac
    _fln=$(date +%s)
    [ "$_fla" -le "$_fln" ] || { tl 'not read'; return; }
    _flg=$((_fln - _fla))
    if [ "$_flg" -lt 60 ]; then _fly=$(tl 'just now')
    elif [ "$_flg" -lt 3600 ]; then _fly=$(tl '%s min ago' "$((_flg / 60))")
    elif [ "$_flg" -lt 86400 ]; then _fly=$(tl '%s h ago' "$((_flg / 3600))")
    else _fly=$(tln "$((_flg / 86400))" '%s day ago' '%s days ago'); fi
    tl '%s, %s' "$(tl "$_flw")" "$_fly"
}
firewall_unread() {   # the firewall not read: one row, no switch and no picks; the person's Enter reads it
    _fus=$(firewall_last_said)
    _fu_person=false; provide_person_ok && _fu_person=true
    jq -cn --arg said "$_fus" --argjson person "$_fu_person" --slurpfile T "$(lang_json)" 'def tr: ($T[0][.] // .);
        {title:("firewall"|tr),state:$said,
         rows:[{id:"firewall:unread",sign:"blank",text:("firewall"|tr),columns:[$said],row_kind:"fact",
                tool:(if $person then {name:"firewall_read",arguments:{}} else null end),more:[]}],
         short:["firewall:unread"]}'
}
firewall_last() {   # STATE_FILE -- keep what the page just read as one word and the time, for network's firewall row
    # (#a6-home-redesign, line 138): on, off or interrupted; a trial keeps the last one. Display only: nothing acts on it.
    _flw=$(jq -r 'if .status=="unresolved" or .status=="adoptable" then "interrupted" elif .status=="trial" then empty
        elif .policy.enabled == true then "on" elif .policy.enabled == false then "off" else empty end' "$1" 2>/dev/null) || return 0
    [ -n "$_flw" ] || return 0
    mkdir -p "$STATE_DIR" 2>/dev/null && printf '%s %s\n' "$_flw" "$(date +%s)" > "$STATE_DIR/firewall.last.$$" \
        && mv -f "$STATE_DIR/firewall.last.$$" "$STATE_DIR/firewall.last" 2>/dev/null || rm -f "$STATE_DIR/firewall.last.$$"
}
firewall_unavailable() {   # A failed call cannot trigger another native authentication prompt.
    # What spark-shell on desktop still has to set up is said whole, with the way there: system's check runs the fix
    # in a terminal window. Any other reason is the row's own words, never a column cut short.
    case $(jq -r '.status // empty' "$1" 2>/dev/null) in
        pending|unconfirmed) _fun='' ;;   # its helper answered: what it waits for is the page
        *) _fun=$(firewall_setup_need) ;;   # the row above it, set up the firewall, is the fix
    esac
    _fua=false; [ ! -f "${FIREWALL_TMP:-$TMP}/firewall.asked" ] || _fua=true
    jq -c --arg need "$_fun" --argjson asked "$_fua" --slurpfile T "$(lang_json)" 'def clean: '"$SCRUB_JQ"'; def tr: ($T[0][.] // .);
        (if (.receipt|type)=="string" then .receipt[:400]|clean else ("the firewall did not answer"|tr) end) as $why |
        (if $asked then "waiting for authorization" else "loading\u2026" end) as $wait |
        {title:("firewall"|tr),state:((if $need!="" then "not set up" elif .status=="pending" then $wait elif .status=="unconfirmed" then "going back not confirmed" else "not available" end)|tr),
         rows:(if $need!="" then
                [{id:"firewall:setup",sign:"opens",text:("set up the firewall"|tr),columns:[],tool:null,more:[],children:"spark-shell://system/rows/check",group:null},
                 {id:"firewall:unavailable",text:$need,columns:[],tool:null,more:[],muted:true}]
               else [{id:"firewall:unavailable",text:(if .status=="pending" then ($wait|tr) else $why end),columns:[],tool:null,more:[],muted:true}] end)} |
        .short=[.rows[].id]' "$1" 2>/dev/null ||
        printf '%s\n' '{"title":"firewall","state":"unavailable","rows":[],"short":[]}'
}
provide_firewall_call() {   # ID TOOL ARGUMENTS -- the host already consumed the exact single-use grant
    if [ "$2" = firewall_read ]; then   # the person's Enter: the read, which may ask (firewall_read_start began it)
        FIREWALL_ASKED=1
        provide_firewall_rows > "$TMP/firewall.rows"
        rpc_result "$1" "$(jq -c '{content:[{type:"text",text:.state}],structuredContent:{status:"succeeded",receipt:.state,rows:.},isError:false}' "$TMP/firewall.rows")"
        return 0
    fi
    # the defaults, dimmed while off: judged by a fresh read, before any password. A rule is added, changed and removed
    # while off too, the safe order (allow ssh, then turn the firewall on; the product manager, 2026-12-25)
    if [ "$2" = firewall_defaults ]; then
        if [ -f "${FIREWALL_TMP:-$TMP}/firewall.held" ] || ! { [ -f "${FIREWALL_TMP:-$TMP}/firewall.open" ] || firewall_may_read; } || ! firewall_status > "$TMP/firewall.state"; then
            provide_refuse "$1" "$(tl 'not read')"; return 0
        fi
        case $(jq -r 'if .status == "trial" then "trial" elif .policy.enabled == true then "on" else "off" end' "$TMP/firewall.state" 2>/dev/null) in
            on) ;;
            trial) provide_refuse "$1" "$(tl 'trial -- keep it or it goes back')"; return 0 ;;
            *) provide_refuse "$1" "$(tl 'turn on the firewall first')"; return 0 ;;
        esac
    fi
    printf '%s' "$3" | python3 -B -I "$REPO/lib/firewall_service.py" call "$2" > "$TMP/firewall.result" || :
    if ! jq -e 'type=="object" and (.status|IN("succeeded","failed","cancelled","unconfirmed")) and (.receipt|type=="string")' "$TMP/firewall.result" >/dev/null 2>&1; then
        provide_refuse "$1" 'the native firewall result could not be verified; refresh before retrying' unconfirmed
        return 0
    fi
    if jq -e '.status=="succeeded" and .state!=null' "$TMP/firewall.result" >/dev/null; then
        jq .state "$TMP/firewall.result" > "$TMP/firewall.state"
        jq -r '.state.receipt // empty | select(type == "string" and test("^[0-9a-f]{1,128}$"))' "$TMP/firewall.result" > "${FIREWALL_TMP:-$TMP}/firewall.expect" 2>/dev/null || :   # the next read waits for it, 3 s at most
        firewall_rows "$TMP/firewall.state" > "$TMP/firewall.rows"
    else
        firewall_unavailable "$TMP/firewall.result" > "$TMP/firewall.rows"
    fi
    rpc_result "$1" "$(jq -c --slurpfile rows "$TMP/firewall.rows" '
        {status,receipt,rows:$rows[0]} + (if .operation!=null then {operation,phase} else {} end)
        + (if .recovery!=null then {recovery} else {} end) + (if .undo!=null then {undo} else {} end) |
        {content:[{type:"text",text:.receipt}],structuredContent:.,isError:(.status!="succeeded")}' "$TMP/firewall.result")"
}

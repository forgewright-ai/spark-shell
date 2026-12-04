# shellcheck extended-analysis=false
# --- fixed firewall domain operations and exact MCP selections
# reads: REPO SCRUB_JQ TMP
firewall_session_start() {   # only the first explicit subscription opens native authentication
    firewall_session_stop
    FIREWALL_SESSION_OPEN=1; export FIREWALL_SESSION_OPEN
    rm -f "$TMP/firewall.session"
    ( provide_close_authority; exec python3 -B -I "$REPO/lib/firewall_session.py" serve "$TMP" "$$" ) </dev/null >/dev/null 2>&1 3>&- 4<&- 5>&- 6<&- 7<&- 8>&- & FIREWALL_SESSION_PID=$!
    _fst=0
    while [ ! -f "$TMP/firewall.session" ] && kill -0 "$FIREWALL_SESSION_PID" 2>/dev/null && [ "$_fst" -lt 50 ]; do sleep .1; _fst=$((_fst + 1)); done
    if [ -f "$TMP/firewall.session" ]; then
        IFS= read -r SPARK_SHELL_FIREWALL_SESSION < "$TMP/firewall.session"; export SPARK_SHELL_FIREWALL_SESSION
    fi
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
    FIREWALL_SESSION_PID=''; unset SPARK_SHELL_FIREWALL_SESSION FIREWALL_SESSION_OPEN
}
firewall_status() {
    if [ -n "${FIREWALL_SESSION_OPEN:-}" ]; then python3 -B -I "$REPO/lib/firewall_session.py" read
    else python3 -B -I "$REPO/lib/firewall_service.py" status; fi
}
cmd_firewall() {
    # This command owns no background work. Preserve the caller's PID so its
    # death also closes the authorization host's lifetime channel.
    rm -rf "$TMP"
    exec python3 -B -I "$REPO/lib/firewall_cli.py" "$@"
}
firewall_rows() {   # STATE_FILE -- project verified public state, retaining exact policy and rule identities
    _fw_person=false; provide_person_ok && _fw_person=true
    jq -c --argjson person "$_fw_person" 'def clean: '"$SCRUB_JQ"';
        def shown: if .=="not-observed" then "not observed" else . // "unknown" end;
        . as $state | .reference as $target |
        (if (.status=="unmanaged" or .status=="unresolved") and .saved_policy!=null then .saved_policy + {enabled:false} else .policy end) as $policy |
        {title:"firewall",state:(if .status=="unresolved" then "interrupted intent; native policy absent" elif .status=="adoptable" then "interrupted intent; managed policy " + (if .policy.enabled then "enabled" else "disabled" end) + "; fresh adoption required" elif .status=="trial" then "trial; confirmation required" elif .status=="unmanaged" then "managed policy inactive" elif .status=="adopted" then "adopted policy " + (if .policy.enabled then "enabled" else "disabled" end) + "; historical outcome unconfirmed" elif .policy.enabled then "managed policy enabled" else "managed policy disabled" end),
         rows:([{id:$target,text:"managed firewall",columns:[.scope,(.other_tables|tostring) + " other nftables tables",(.other_filter_hooks|tostring) + " other nftables filter hooks"],tool:null,
            more:(if .status=="unresolved" then
                (if $person then [{name:"firewall_reconcile",arguments:{target:$target},said:"acknowledge native absence; retain unresolved receipt"}] else [] end)
                elif .status=="adoptable" then
                (if $person then [{name:"firewall_adopt",arguments:{target:$target},said:"adopt verified current policy; no native change or historical undo"}] else [] end)
                elif .status=="trial" then
                (if $person then [{name:"firewall_confirm",arguments:{target:$target},said:"keep after checking connectivity"}] else [] end)
                + [{name:"firewall_cancel",arguments:{target:$target},said:"return to previous policy"}]
                else [{name:(if .policy.enabled then "firewall_disable" else "firewall_enable" end),arguments:{target:$target}},
                      {name:"firewall_defaults",arguments:{target:$target,inbound:$policy.inbound,outbound:$policy.outbound},ask:["inbound","outbound"],said:"inbound and outbound defaults"},
                      {name:"firewall_rule",arguments:{target:$target,rule:"new",direction:"input",verdict:"accept",protocol:"tcp",port:0,interface:""},
                       ask:["direction","verdict","protocol","port","interface"],said:"add rule"}]
                + (if .undo_policy!=null then [{name:"firewall_undo",arguments:{target:$target},said:"trial previous policy"}] else [] end) end)}]
            + (if .status=="trial" then [{id:($target+":lease"),text:"automatic recovery",columns:[((.trial_remaining_ms/1000|ceil|tostring)+" seconds remaining"),"previous policy returns unless confirmed"],tool:null,more:[],muted:true}] else [] end)
            + (if .saved_policy!=null then [{id:($target+":saved"),text:"native policy was removed",columns:["saved rules stay inactive until explicitly enabled"],tool:null,more:[],muted:true}] else [] end)
            + (if .unresolved!=null then [{id:($target+":unresolved"),text:"interrupted operation",columns:[.unresolved,"historical outcome unconfirmed; no policy will be replayed"],tool:null,more:[],muted:true}] else [] end)
            + (if .interrupted!=null then [{id:($target+":interrupted"),text:"interrupted change",columns:[.interrupted,"its outcome is shown; the next change records it"],tool:null,more:[],muted:true}] else [] end)
            + [{id:($target+":firewalld"),text:"firewalld",columns:[
                    "service " + (.native_owners.firewalld.service|shown),
                    "configured backend " + (.native_owners.firewalld.configured_backend|shown),
                    "named nftables table " + (.native_owners.firewalld.nft_table|shown)],tool:null,more:[]},
               {id:($target+":ufw"),text:"UFW",columns:[
                    "configured enabled " + (.native_owners.ufw.configured_enabled|shown),
                    "IPv4 named nftables chains " + (.native_owners.ufw.ipv4_chains|shown),
                    "IPv6 named nftables chains " + (.native_owners.ufw.ipv6_chains|shown)],tool:null,more:[]},
               {id:($target+":legacy"),text:"legacy filter tables",columns:[
                    "IPv4 " + (.native_owners.legacy.ipv4_filter_table|shown),
                    "IPv6 " + (.native_owners.legacy.ipv6_filter_table|shown),
                    "table presence does not verify its rules"],tool:null,more:[]}]
            + [{id:($target+":defaults"),text:"default traffic",columns:["inbound " + $policy.inbound,"outbound " + $policy.outbound],tool:null,more:[]}]
            + [$policy.rules[] | . as $rule | {id:($target+":"+.id),text:(.direction+" "+.verdict+" "+.protocol),
                columns:[(if .port==null then "all ports" else "port "+(.port|tostring) end),(.interface // "all interfaces")],
                tool:(if ($state.status|IN("trial","unresolved","adoptable")) then null else {name:"firewall_rule",arguments:{target:$target,rule:.id,direction:.direction,verdict:.verdict,protocol:.protocol,port:(.port // 0),interface:(.interface // "")},
                    ask:["direction","verdict","protocol","port","interface"]} end),
                more:(if ($state.status|IN("trial","unresolved","adoptable")) then [] else [{name:"firewall_remove_rule",arguments:{target:$target,rule:$rule.id},said:"remove rule"}] end)}])} |
        .short=[.rows[].id] | walk(if type=="string" then clean else . end)' "$1"
}
provide_firewall_rows() {
    if firewall_status > "$TMP/firewall.state"; then
        firewall_rows "$TMP/firewall.state"
    else
        firewall_unavailable "$TMP/firewall.state"
    fi
}
firewall_unavailable() {   # A failed call cannot trigger another native authentication prompt.
    jq -c 'def clean: '"$SCRUB_JQ"';
        {title:"firewall",state:(if .status=="pending" then "native firewall authorization pending" elif .status=="unconfirmed" then "firewall recovery unconfirmed" else "native firewall unavailable" end),
         rows:[{id:"firewall:unavailable",text:(if .status=="pending" then "waiting for native authorization" else "refresh native firewall status" end),columns:[
            (if (.receipt|type)=="string" then .receipt[:400]|clean else "the native firewall result could not be verified" end)],
            tool:null,more:[],muted:true}],short:["firewall:unavailable"]}' "$1" 2>/dev/null ||
        printf '%s\n' '{"title":"firewall","state":"native firewall unavailable","rows":[],"short":[]}'
}
provide_firewall_call() {   # ID TOOL ARGUMENTS -- the host already consumed the exact single-use grant
    printf '%s' "$3" | python3 -B -I "$REPO/lib/firewall_service.py" call "$2" > "$TMP/firewall.result" || :
    if ! jq -e 'type=="object" and (.status|IN("succeeded","failed","cancelled","unconfirmed")) and (.receipt|type=="string")' "$TMP/firewall.result" >/dev/null 2>&1; then
        provide_refuse "$1" 'the native firewall result could not be verified; refresh before retrying' unconfirmed
        return 0
    fi
    if jq -e '.status=="succeeded" and .state!=null' "$TMP/firewall.result" >/dev/null; then
        jq .state "$TMP/firewall.result" > "$TMP/firewall.state"
        firewall_rows "$TMP/firewall.state" > "$TMP/firewall.rows"
    else
        firewall_unavailable "$TMP/firewall.result" > "$TMP/firewall.rows"
    fi
    rpc_result "$1" "$(jq -c --slurpfile rows "$TMP/firewall.rows" '
        {status,receipt,rows:$rows[0]} + (if .operation!=null then {operation,phase} else {} end)
        + (if .recovery!=null then {recovery} else {} end) + (if .undo!=null then {undo} else {} end) |
        {content:[{type:"text",text:.receipt}],structuredContent:.,isError:(.status!="succeeded")}' "$TMP/firewall.result")"
}

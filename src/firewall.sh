# shellcheck extended-analysis=false
# --- fixed firewall domain operations and exact MCP selections
# reads: REPO SCRUB_JQ STATE_DIR TMP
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
    # The page in a person's words: the firewall on or off, its default traffic, its rules, and a way to add one. What
    # else filters traffic here is one quiet row, said only when something is there. A change under trial or one that
    # was interrupted keeps its own exact steps.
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
        {title:"firewall",state:(if .status=="unresolved" then "interrupted intent; native policy absent" elif .status=="adoptable" then "interrupted intent; managed policy " + (if .policy.enabled then "enabled" else "disabled" end) + "; fresh adoption required" elif .status=="trial" then "trial; confirmation required" elif .status=="adopted" then "adopted policy " + (if .policy.enabled then "enabled" else "disabled" end) + "; historical outcome unconfirmed" elif .policy.enabled then "on" else "off" end),
         rows:([{id:$target,sign:"blank",text:"firewall",columns:[],tool:null,
            switch:(if $normal then {on:.policy.enabled,turn_on:{name:"firewall_enable",arguments:{target:$target}},turn_off:{name:"firewall_disable",arguments:{target:$target}}} else null end),
            more:(if .status=="unresolved" then
                (if $person then [{name:"firewall_reconcile",arguments:{target:$target},said:"acknowledge native absence; retain unresolved receipt"}] else [] end)
                elif .status=="adoptable" then
                (if $person then [{name:"firewall_adopt",arguments:{target:$target},said:"adopt verified current policy; no native change or historical undo"}] else [] end)
                elif .status=="trial" then
                (if $person then [{name:"firewall_confirm",arguments:{target:$target},said:"keep after checking connectivity"}] else [] end)
                + [{name:"firewall_cancel",arguments:{target:$target},said:"return to previous policy"}]
                else [{name:(if .policy.enabled then "firewall_disable" else "firewall_enable" end),arguments:{target:$target},said:(if .policy.enabled then "turn off" else "turn on" end)},
                      {name:"firewall_defaults",arguments:{target:$target,inbound:$policy.inbound,outbound:$policy.outbound},ask:["inbound","outbound"],said:"inbound and outbound defaults"},
                      {name:"firewall_rule",arguments:{target:$target,rule:"new",direction:"input",verdict:"accept",protocol:"tcp",port:0,interface:""},
                       ask:["direction","verdict","protocol","port","interface"],said:"add rule"}]
                + (if .undo_policy!=null then [{name:"firewall_undo",arguments:{target:$target},said:"trial previous policy"}] else [] end) end)} + (if $normal then {row_kind:"switch"} else {} end)]
            + (if .status=="trial" then [{id:($target+":lease"),text:"automatic recovery",columns:[((.trial_remaining_ms/1000|ceil|tostring)+" seconds remaining"),"previous policy returns unless confirmed"],tool:null,more:[],muted:true}] else [] end)
            + (if .saved_policy!=null then [{id:($target+":saved"),text:"native policy was removed",columns:["saved rules stay inactive until explicitly enabled"],tool:null,more:[],muted:true}] else [] end)
            + (if .unresolved!=null then [{id:($target+":unresolved"),text:"interrupted operation",columns:[.unresolved,"historical outcome unconfirmed; no policy will be replayed"],tool:null,more:[],muted:true}] else [] end)
            + (if .interrupted!=null then [{id:($target+":interrupted"),text:"interrupted change",columns:[.interrupted,"its outcome is shown; the next change records it"],tool:null,more:[],muted:true}] else [] end)
            + [{id:($target+":inbound"),text:"inbound",columns:[$policy.inbound|said],tool:null,more:[],row_kind:"fact"},
               {id:($target+":outbound"),text:"outbound",columns:[$policy.outbound|said],tool:null,more:[],row_kind:"fact"}]   # two facts (line 075); the actions of the firewall row change them
            # a rule as a name and its value (#395): "tcp 22", then "inbound, allowed, eth0" joined by a middle dot, in the language in use;
            # the stored direction and verdict go to its change as they are
            + [$policy.rules[] | . as $rule | {id:($target+":"+.id),text:(.protocol+" "+(if .port==null then ("all ports"|tr) else (.port|tostring) end)),group:"rules",
                columns:[[(if .direction=="input" then "inbound" elif .direction=="output" then "outbound" else .direction end | tr),
                          (.verdict | said | tr)] + (if .interface==null then [] else [.interface] end) | join(" \u00b7 ")],
                tool:(if $normal then {name:"firewall_rule",arguments:{target:$target,rule:.id,direction:.direction,verdict:.verdict,protocol:.protocol,port:(.port // 0),interface:(.interface // "")},
                    ask:["direction","verdict","protocol","port","interface"]} else null end),
                more:(if $normal then [{name:"firewall_remove_rule",arguments:{target:$target,rule:$rule.id},said:"remove rule"}] else [] end)}]
            + (if $normal then [{id:($target+":add"),text:"add a rule",columns:[],group:"rules",
                tool:{name:"firewall_rule",arguments:{target:$target,rule:"new",direction:"input",verdict:"accept",protocol:"tcp",port:0,interface:""},
                      ask:["direction","verdict","protocol","port","interface"]},more:[]}] else [] end)
            + (if ($others|length)>0 then [{id:($target+":others"),text:("also in force here: " + ($others|join(", "))),
                columns:[],tool:null,more:[],muted:true}] else [] end))} |
        .short=[.rows[].id] | walk(if type=="string" then clean else . end)' "$1"
}
provide_firewall_rows() {
    if firewall_status > "$TMP/firewall.state"; then
        firewall_rows "$TMP/firewall.state"
        firewall_last "$TMP/firewall.state"
    else
        firewall_unavailable "$TMP/firewall.state"
    fi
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
        *) _fun=$(firewall_setup_need); [ -z "$_fun" ] || _fun=$(tl '%s: spark-shell on desktop sets it up' "$_fun") ;;
    esac
    jq -c --arg need "$_fun" 'def clean: '"$SCRUB_JQ"';
        (if (.receipt|type)=="string" then .receipt[:400]|clean else "the firewall did not answer" end) as $why |
        {title:"firewall",state:(if $need!="" then "not set up" elif .status=="pending" then "waiting for your authorization" elif .status=="unconfirmed" then "recovery unconfirmed" else "unavailable" end),
         rows:(if $need!="" then
                [{id:"firewall:setup",sign:"opens",text:"set up the firewall",columns:[],tool:null,more:[],children:"spark-shell://system/rows/check",group:null},
                 {id:"firewall:unavailable",text:$need,columns:[],tool:null,more:[],muted:true}]
               else [{id:"firewall:unavailable",text:(if .status=="pending" then "waiting for your authorization" else $why end),columns:[],tool:null,more:[],muted:true}] end)} |
        .short=[.rows[].id]' "$1" 2>/dev/null ||
        printf '%s\n' '{"title":"firewall","state":"unavailable","rows":[],"short":[]}'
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

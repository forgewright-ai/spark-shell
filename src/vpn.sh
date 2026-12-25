# shellcheck extended-analysis=false
# --- native VPN operations, shared by the provider and human clients
# reads: OS REPO SCRUB_JQ TMP
vpn_session_start() {
    VPN_SESSION_PID=''
    # An authorized terminal call borrows its planner's live observation.
    # Replacing it here would invalidate the exact profile just approved.
    if [ -n "${SPARK_SHELL_VPN_SESSION:-}" ] && vpn_session_alive; then
        printf '%s\n' "$SPARK_SHELL_VPN_SESSION" > "$TMP/vpn.session"
        return 0
    fi
    unset SPARK_SHELL_VPN_SESSION
    rm -f "$TMP/vpn.session"
    [ "$OS" != Darwin ] || return 0
    _vsr=$(exec sh -c 'echo "$PPID"')   # this shell's pid, not $$: the observer checks its parent, and a subshell may fork it
    ( provide_close_authority; exec python3 -I "$REPO/lib/vpn_session.py" serve "$TMP" "$_vsr" ) </dev/null >/dev/null 2>&1 3>&- 4<&- 5>&- 6<&- 7<&- & VPN_SESSION_PID=$!
    _vst=0
    while [ ! -f "$TMP/vpn.session" ] && kill -0 "$VPN_SESSION_PID" 2>/dev/null && [ "$_vst" -lt 50 ]; do sleep .1; _vst=$((_vst + 1)); done
    if [ -f "$TMP/vpn.session" ]; then
        IFS= read -r SPARK_SHELL_VPN_SESSION < "$TMP/vpn.session"; export SPARK_SHELL_VPN_SESSION
    else vpn_session_stop; fi
}
vpn_session_stop() {
    [ -z "${VPN_SESSION_PID:-}" ] || { kill "$VPN_SESSION_PID" 2>/dev/null || :; wait "$VPN_SESSION_PID" 2>/dev/null || :; }
    VPN_SESSION_PID=''; unset SPARK_SHELL_VPN_SESSION
}
vpn_session_refresh() {
    if [ -n "${VPN_SESSION_PID:-}" ] && ! proc_ended "$VPN_SESSION_PID"; then return 0; fi
    if [ -z "${VPN_SESSION_PID:-}" ] && [ -n "${SPARK_SHELL_VPN_SESSION:-}" ] && vpn_session_alive; then return 0; fi
    vpn_session_stop; vpn_session_start
}
vpn_session_alive() {
    printf '%s\n' '{"action":"list","target":null,"value":null}' | vpn_request | jq -e 'type=="array"' >/dev/null
}
vpn_request() {
    if [ -n "${VPN_SESSION_FILE:-}" ] && [ -f "$VPN_SESSION_FILE" ]; then
        IFS= read -r SPARK_SHELL_VPN_SESSION < "$VPN_SESSION_FILE"; export SPARK_SHELL_VPN_SESSION
    fi
    python3 -I "$REPO/lib/vpn_session.py" call
}
provide_vpn_rows() {
    if printf '%s\n' '{"action":"list","target":null,"value":null}' | vpn_request > "$TMP/vpn.profiles"; then
        provide_vpn_recoveries > "$TMP/vpn.recoveries"
        provide_vpn_drafts > "$TMP/vpn.drafts"
        jq -c --arg person "${PROVIDE_PERSON:-}" --slurpfile recovery "$TMP/vpn.recoveries" --slurpfile drafts "$TMP/vpn.drafts" --slurpfile T "$(lang_json)" 'def clean: '"$SCRUB_JQ"'; def tr: ($T[0][.] // .);
            def fam($w; $f): ($f + " " + $w | tr);   # one msgid a family: "ipv4 dns servers", "ipv6 dns servers"
            {title:"vpn", state:((if any(.[]; .connected) then "connected" elif length==0 then "no profiles" else "not connected" end) | tr), rows:[.[] | . as $profile | {
            id:.id, text:.name, sign:(if .connected then "on" else "blank" end),
            columns:[({wireguard:"WireGuard",openvpn:"OpenVPN"}[.type] // .type), ((if .connected then "connected" elif (.active|length)>0 then "changing" else "not connected" end) | tr)],
            uuid:.uuid,   # for a proof to find the row by; a person reads the name, the kind and the state
            tool:(if .mutable then {name:(if (.active|length)>0 then "vpn_disconnect" else "vpn_connect" end), arguments:{profile:.id}} else null end),
            more:(if .mutable and (.active|length)==0 then
                [{name:"vpn_remove", arguments:{profile:.id}, said:("remove" | tr)}]
                + (if .type=="openvpn" and $person=="1" then
                    [{name:"vpn_authenticate",arguments:{profile:.id},ask:["password","certificate_password"],said:("connect with a password" | tr)},
                     {name:"vpn_connect_saved",arguments:{profile:.id},said:("connect with the saved password" | tr)}] else [] end)
                + (if .type=="wireguard" then [.peers[] | select(.public_key!="unavailable") |
                    {name:"vpn_wireguard_endpoint", arguments:{profile:$profile.id,peer:.public_key}, ask:["host","port"], said:(.endpoint as $e | "endpoint %s" | tr | sub("%s"; $e))}]
                   else [{name:"vpn_openvpn_endpoint", arguments:{profile:.id,transport:.transport}, ask:["host","port"], said:(.endpoint as $e | "server %s" | tr | sub("%s"; $e))}] end)
                + ["ipv4","ipv6" | {name:"vpn_dns", arguments:{profile:$profile.id,family:.,servers:"auto"},ask:["servers"],said:fam("dns servers"; .)}]
                + ["ipv4","ipv6" | . as $family |
                    {name:"vpn_address",arguments:{profile:$profile.id,family:$family},ask:["method","addresses","gateway"],said:fam("addresses"; $family)},
                    {name:"vpn_route",arguments:{profile:$profile.id,family:$family},ask:["destination","gateway","metric","present"],said:fam("routes"; $family)},
                    {name:"vpn_routing",arguments:{profile:$profile.id,family:$family},ask:["automatic","default_route"],said:fam("routing"; $family)}]
                + (if .type=="wireguard" then [.peers[] | select(.public_key!="unavailable") |
                    {name:"vpn_wireguard_routes",arguments:{profile:$profile.id,peer:.public_key,networks:(if (.allowed_ips|length)==0 then "none" else .allowed_ips|join(",") end)},ask:["networks"],said:("allowed ips" | tr)}] else [] end)
                else [] end)
        }]} | .rows += $recovery[0].rows + $drafts[0].rows |
        .short=[.rows[].id] | walk(if type=="string" then clean else . end)' "$TMP/vpn.profiles"
    elif vpn_here; then   # NetworkManager is here and did not answer this read
        provide_vpn_unavailable "$(tl 'not read')" "$(tl 'vpn profiles could not be read')"
    else   # a direct provider read, or the manager stopped after discovery
        provide_vpn_unavailable "$(tl 'not available')" "$(tl 'needs NetworkManager')"
    fi
}
provide_vpn_unavailable() {   # STATE TEXT -- the one quiet row, in the person's language; jq quotes the words
    jq -cn --arg state "$1" --arg text "$2" '{title:"vpn",state:$state,rows:[{id:"vpn:unavailable",text:$text,muted:true,tool:null,more:[],columns:[]}],short:["vpn:unavailable"]}'
}
provide_vpn_drafts() {
    if ! provide_person_ok; then printf '%s\n' '{"rows":[]}'; return; fi
    if ! printf '%s\n' '{"action":"prepared-list","target":null,"value":null}' | vpn_request > "$TMP/vpn.pending"; then
        jq -cn --arg t "$(tl 'drafts could not be read')" '{rows:[{id:"vpn:drafts-unavailable",text:$t,columns:[],tool:null,more:[],muted:true}]}'
        return
    fi
    jq -c --slurpfile T "$(lang_json)" 'def clean: '"$SCRUB_JQ"'; def tr: ($T[0][.] // .); {rows:([.[] | {id:.prepared,text:(.name as $n | "review %s" | tr | sub("%s"; $n)),columns:[({wireguard:"WireGuard",openvpn:"OpenVPN"}[.type] // .type),("not saved" | tr)],
        tool:null,more:[{name:"vpn_import_cancel",arguments:{prepared:.prepared},said:("discard" | tr)}],
        children:("spark-shell://vpn/rows/prepared/" + .prepared),sign:"opens"}]
        + [{id:"vpn:import",text:("import a vpn profile" | tr),columns:[],more:[],tool:{name:"vpn_prepare_import",arguments:{},ask:["protocol","source","name"]}},
           {id:"vpn:create-wireguard",text:("add a WireGuard profile" | tr),columns:[],more:[],tool:{name:"vpn_prepare_wireguard",arguments:{},
            ask:["name","host","port","address","allowed_ips","peer","private_key","preshared_key"]}},
           {id:"vpn:create-openvpn",text:("add an OpenVPN profile" | tr),columns:[],more:[],tool:{name:"vpn_prepare_openvpn",arguments:{},
            ask:["name","host","port","transport","authentication","username","ca","certificate","private_key_file"]}}])} |
        walk(if type=="string" then clean else . end)' "$TMP/vpn.pending"
}
provide_vpn_recoveries() {   # [CURSOR] -- bounded history pages, including unconfirmed operations
    if ! jq -cn --arg after "${1:-}" '{action:"recoveries",target:(if $after=="" then null else $after end),value:null}' |
        vpn_request > "$TMP/vpn.history"; then
        printf '%s\n' '{"rows":[],"unreadable":true,"next":null}' > "$TMP/vpn.history"
    fi
    jq -c --slurpfile T "$(lang_json)" 'def clean: '"$SCRUB_JQ"'; def tr: ($T[0][.] // .);
        # each change says which it was, in the words its step has on the profile (v0.238.1 said its action in English)
        def change: (if (.family == 4 or .family == 6) then "ipv" + (.family | tostring) + " " else "" end) as $f
            | if .action == "address" and $f != "" then $f + "addresses" elif .action == "route" and $f != "" then $f + "routes"
              elif .action == "routing" and $f != "" then $f + "routing" elif .action == "dns" and $f != "" then $f + "dns servers"
              else ({create:"add", connect:"connect", "connect-saved":"connect", authenticate:"connect", disconnect:"disconnect",
                     remove:"remove", endpoint:"server", "allowed-ips":"allowed ips", address:"address", dns:"dns"}[.action // ""] // "") end | tr;
        {title:("vpn changes" | tr),state:("changes you can undo" | tr),rows:
        ([.rows[] | {id:.id, text:.name,
            columns:([change | select(. != "")] + [((if .available then "can be undone" else "not confirmed -- reopen" end) | tr)]), uuid:.uuid,
            tool:(if .available then {name:"vpn_restore",arguments:{receipt:.id}} else null end),more:[]}]
        + (if .next!=null then [{id:("vpn:recovery-page:" + .next),text:("more" | tr),tool:null,more:[],columns:[],children:("spark-shell://vpn/rows/recoveries/" + .next)}] else [] end)
        + (if .unreadable then [{id:"vpn:recovery-unavailable",text:("some changes could not be read" | tr),tool:null,more:[],columns:[],muted:true}] else [] end))} |
        .short=[.rows[].id] | walk(if type=="string" then clean else . end)' "$TMP/vpn.history"
}
provide_vpn_prepared() {   # REFERENCE -- private draft, revalidated before every review
    provide_person_ok || return 1
    jq -cn --arg reference "$1" '{action:"prepared-show",target:$reference,value:null}' |
        vpn_request > "$TMP/vpn.review" || return 1
    jq -c --arg reference "$1" --slurpfile T "$(lang_json)" 'def clean: '"$SCRUB_JQ"'; def tr: ($T[0][.] // .);
        def detail($name; $values): {text:($name | tr),columns:$values,tool:null,more:[],muted:true};
        {title:("review vpn profile" | tr),state:("not saved, not connected" | tr),rows:
            ([detail("name";[.name]),detail("type";[.type])]
            + (if .interface!="" then [detail("interface";[.interface])] else [] end)
            + (if .type=="openvpn" then [detail("server";[.endpoint,.transport]),detail("authentication";[.authentication])]
                + (if .proxy then [detail("proxy";[.proxy])] else [] end) + [detail("credential files";[(.files // 0)|tostring])]
               else [detail("public key";[.public_key // "unavailable"])] + [.peers[] | detail("peer";[.public_key,.endpoint] + .allowed_ips)] end)
            + (. as $review | ["ipv4","ipv6" | . as $family | $review[$family] |
                if (has("addresses") and has("routes") and has("dns") and has("gateway") and has("allow_default_route") and has("automatic_routes")) then
                detail($family + " addressing";[.method] + .addresses + (if .gateway!="" then ["gateway " + .gateway] else [] end)),
                detail($family + " dns";[((if .automatic_dns then "automatic dns" else "listed dns only" end) | tr)] + .dns),
                detail($family + " routes";[((if .allow_default_route then "default route" else "no default route" end) | tr),
                    ((if .automatic_routes then "automatic routes" else "listed routes only" end) | tr)] + .routes)
                else detail($family;["not available" | tr]) end])
            + [{text:("save" | tr),columns:[],tool:{name:"vpn_import_create",arguments:{prepared:$reference}},more:[]},
               {text:("discard" | tr),columns:[],tool:{name:"vpn_import_cancel",arguments:{prepared:$reference}},more:[]}])} |
        .rows |= to_entries | .rows |= map(.value + {id:($reference + ":" + (.key|tostring))}) |
        .short=[.rows[].id] | walk(if type=="string" then clean else . end)' "$TMP/vpn.review"
}
provide_vpn_call() {   # ID TOOL ARGUMENTS; the caller already consumed one exact human grant
    # Private form values stay in memory and pipes throughout normalization.
    # A request file would retain credentials if this worker were interrupted.
    if ! _vpn_input=$(printf '%s' "$3" | python3 -I "$REPO/lib/vpn_contract.py" call "$2"); then
        provide_refuse "$1" 'the complete VPN request was refused'; return 0
    fi
    printf '%s' "$_vpn_input" | vpn_request > "$TMP/vpn.result" || :
    _vpn_input=''
    if ! jq -e 'type=="object" and (.status|IN("succeeded","failed","cancelled","partial","unconfirmed")) and (.receipt|type=="string")' "$TMP/vpn.result" >/dev/null 2>&1; then
        provide_refuse "$1" 'the native VPN result could not be confirmed; refresh its state' unconfirmed; return 0
    fi
    provide_vpn_rows > "$TMP/vpn.rows"
    rpc_result "$1" "$(jq -c --arg tool "$2" --slurpfile rows "$TMP/vpn.rows" '
        (.undo // .recovery // null) as $recovery |
        {status,receipt,rows:$rows[0]} + (if .prepared!=null then {prepared,review,open:("spark-shell://vpn/rows/prepared/" + .prepared)}
            elif .status=="succeeded" and ($tool=="vpn_import_create" or $tool=="vpn_import_cancel") then {open:"spark-shell://vpn/rows/profiles"} else {} end) + (if $recovery!=null and $tool!="vpn_remove" then
            {undo:{name:"vpn_restore", arguments:{receipt:$recovery}}} else {} end) |
        {content:[{type:"text",text:.receipt}], structuredContent:.,isError:(.status!="succeeded")}' "$TMP/vpn.result")"
}

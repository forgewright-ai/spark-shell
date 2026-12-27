# shellcheck extended-analysis=false
# --- printers: CUPS's queues and jobs, the printers its backends find, and each queue's page
# sets: PRINTERS_JQ
# reads: OS PANEL_CACHE PANEL_DOT PANEL_RING PM REPO ROOT SCRUB_JQ STATE_DIR TAB TMP
# lib/printers.py reads CUPS each time and decides nothing CUPS does not: CUPS's own
# authorization says who may add, remove, pause or resume a queue. A preference is the
# account's own (lpoptions), and a printer added is never shared on the network
PRINTERS_JQ='
def row: {sign: "blank", tool: null, more: [], columns: [], children: null, group: null} + .;
def tool($n; $a): {name: $n, arguments: $a};
def step($n; $a; $w): {name: $n, arguments: $a, said: $w};
def b64: @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_");
def tr: ($T[0][.] // .);
def fill($a): reduce (split("%%")[] | split("%d") | join("%s") | split("%s")) as $p ({o: "", i: 0, n: 0}; (if .n > 0 then .o += "%" else . end) | .o += $p[0] | reduce $p[1:][] as $q (.; .o += (($a[.i] // "%s") | tostring) + $q | .i += 1) | .n += 1) | .o;
def trf($a): tr | fill([$a]);
def called: if (.description // "") != "" then .description else .name end;
def said($d): ((if .state == "printing" then ["printing" | tr] elif (.enabled | not) then ["paused" | tr] elif .fault then [] else ["ready" | tr] end) + ((.alerts // []) | map(tr))) | join(", ");   # the state alone: the default is the pick (decision 3a); an alert kept from a read in another language is said in this one
def place: "spark-shell://printers/rows/printer/" + .name;
def jobrows($queues): [.jobs[]? as $j | select($queues | any(.name == $j.queue)) | ($queues | map(select(.name == $j.queue))[0]) as $q
    | {id: ("printers:job:" + $j.id), text: ("cancel job %s on %s" | tr | fill([$j.number, ($q | called)])), group: "print jobs",
       tool: tool("printers_cancel"; {job: $j.id})} | row];
'
printer_py() { python3 -I "$REPO/lib/printers.py" "$@"; }
printer_status_now() { printer_py status; }
printer_status() { panel_cache printers.status 10 printer_status_now; }   # ten seconds: CUPS is slow to ask, and a step forgets it
printer_found_now() { printer_py find; }
printer_look_now() { printer_py look; }   # an explicit find also checks raw entries for IPP
printer_found() { panel_kept printers.found 300 printer_found_now; }   # five minutes: CUPS's backends look about six seconds. Looking again forgets it
# with network discovery off nothing is looked up by itself: a page shows what a person's find left, else nothing
printer_found_seen() { if discovery_looks || panel_fresh printers.found 300; then printer_found; else echo '{"printers": []}'; fi; }
printer_find_said() {   # printer_find_said SCANNERS -> what a find found: $TMP/printers.found's printers and the scanners counted
    _pfn=$(jq '.printers | length' "$TMP/printers.found")
    if [ "$_pfn" = 0 ] && [ "$1" = 0 ]; then echo "$(tl 'no printer or scanner found')"
    elif [ "$1" = 0 ]; then echo "$(tln "$_pfn" '%d printer found' '%d printers found')"
    elif [ "$_pfn" = 0 ]; then echo "$(tln "$1" '%d scanner found' '%d scanners found')"
    else echo "$(tln "$_pfn" '%d printer found' '%d printers found'), $(tln "$1" '%d scanner found' '%d scanners found')"; fi
}
printer_act() {   # the panel's printers step: _a and _arg -> its receipt; 1 when not done
    case $_a in
        setup) printers_step ;;
        discovery-on) discovery_step on ;;
        discovery-off) discovery_step off ;;
        look) panel_forget printers.found; panel_forget scanners.status   # a person's Enter: the one lookup made with discovery off
            panel_kept printers.found 300 printer_look_now > "$TMP/printers.found" 2> "$TMP/printers.error" || { scrub_text < "$TMP/printers.error"; return 1; }
            _pfs=0; ! command -v scanimage >/dev/null 2>&1 || ! scanner_found > "$TMP/scanners.json" 2>/dev/null || _pfs=$(jq '[.scanners[] | select(.kept | not)] | length' "$TMP/scanners.json")
            printer_find_said "$_pfs" ;;
        find) if discovery_looks; then _a=look; printer_act; return; fi   # a model's find: it only looks, and
            # with network discovery off it looks for nothing: what a person's find left, and the answer says discovery is off
            echo off > "$TMP/step.discovery"
            printer_found_seen > "$TMP/printers.found" 2>/dev/null || echo '{"printers": []}' > "$TMP/printers.found"
            _pfs=0; ! command -v scanimage >/dev/null 2>&1 || ! scanner_status > "$TMP/scanners.json" 2>/dev/null || _pfs=$(jq '[.scanners[] | select(.kept | not)] | length' "$TMP/scanners.json")
            printer_find_said "$_pfs" ;;
        add) printer_add ;;
        *) panel_forget printers.status
            if PRINTERS_FOUND=$PANEL_CACHE/printers.found printer_py "$_a" "$_arg" > "$TMP/printers.result" 2> "$TMP/printers.error"; then
                case $_a in add|remove) panel_forget printers.found ;; esac   # a found printer's added mark
                rm -f "$(printers_admin_kept)"; jq -r .receipt "$TMP/printers.result"
            else   # CUPS's own no to this account: kept for the session, and the page says needs an administrator
                ! grep -qxF -- "$(tl 'needs an administrator')" "$TMP/printers.error" || ( : > "$(printers_admin_kept)" ) 2>/dev/null || :
                scrub_text < "$TMP/printers.error"; return 1; fi ;;
    esac
}
printer_add() {   # _arg -> the receipt: a printer from the list, or what answers at a typed address, a printer, a scanner or both
    panel_forget printers.status
    _pal=''; [ ! -f "$PANEL_CACHE/printers.found" ] || _pal=$(sed 1d "$PANEL_CACHE/printers.found" | jq -r --arg u "$_arg" 'first(.printers[]? | select(.uri == $u) | .uri) // empty' 2>/dev/null)
    _pap=''; _pas=''
    if PRINTERS_FOUND=$PANEL_CACHE/printers.found printer_py add "$_arg" > "$TMP/printers.result" 2> "$TMP/printers.error"; then
        panel_forget printers.found; rm -f "$(printers_admin_kept)"; _pap=$(jq -r .name "$TMP/printers.result")
    else
        ! grep -qxF -- "$(tl 'needs an administrator')" "$TMP/printers.error" || ( : > "$(printers_admin_kept)" ) 2>/dev/null || :
    fi
    # a typed address is a scanner's too: tried over eSCL, kept for this account alone (a found printer's is not)
    if [ -z "$_pal" ] && command -v scanimage >/dev/null 2>&1 && python3 -I "$REPO/lib/scanners.py" add "${_arg%% *}" > "$TMP/scanners.result" 2>/dev/null; then
        panel_forget scanners.status; _pas=$(jq -r .id "$TMP/scanners.result")
    fi
    if [ -n "$_pap" ]; then   # a printer: its page, its test page first
        printf '%s
' "spark-shell://printers/rows/printer/$_pap" > "$TMP/step.open"
        jq -r .receipt "$TMP/printers.result"
    elif [ -n "$_pas" ]; then   # a scanner alone: printing, with it lit
        printf '%s
' "spark-shell://printers/rows" > "$TMP/step.open"
        printf 'scanners:row:scanner-%s
' "$(printf '%s' "$_pas" | base64 | tr -d '\n=' | tr '+/' '-_')" > "$TMP/step.lit"
        # one added before at this address: printing with it lit and no line, never that nothing answered (the designer)
        [ "$(jq -r .status "$TMP/scanners.result")" = there ] || echo "$(tl 'added %s' "$(jq -r .name "$TMP/scanners.result")")" | scrub_text
    elif [ -n "$_pal" ] || grep -qxF -e "$(tl 'needs an administrator')" -e "$(tl 'address: an ip address such as 192.0.2.20, or a uri')" "$TMP/printers.error"; then
        scrub_text < "$TMP/printers.error"; return 1   # CUPS's own no, an address it cannot read, or a printer of the list
    else echo "$(tl 'no printer or scanner answered at %s' "${_arg%% *}")" | scrub_text; return 1; fi
}
printer_gate() {   # printer_gate ACTION ARG -> ARG when its shape is a printers step the rows cannot list (exit 0), else why not
    case $1 in
        find|setup|discovery-on|discovery-off) echo ''; return 0 ;;
        add) case ${2%% *} in ''|*[[:space:][:cntrl:]]*) echo "$(tl 'printers add takes an address or a URI, no space')"; return 1 ;; esac
            [ -z "$(printf '%s' "${2#"${2%% *}"}" | tr ' ' '\n' | grep -v -e '^$' -e '^name=.' -e '^driver=.')" ] || { echo "$(tl 'printers add takes an address, then name= or driver=')"; return 1; } ;;
        option) case $2 in ?*' setting='?*' value='?*) ;; *) echo "$(tl 'printers option takes a printer, setting= and value=')"; return 1 ;; esac ;;
    esac
    printf '%s\n' "$2"
}
panel_rows_printers() {   # the queues, each with its steps, the jobs, then the printers found the last five minutes
    if printer_status > "$TMP/printers.json" 2> "$TMP/printers.error"; then
        jq -r --slurpfile T "$(lang_json)" --arg dot "$PANEL_DOT" --arg ring "$PANEL_RING" "$PRINTERS_JQ"'
            .default as $d | .queues as $qs
            | if ($qs | length) == 0 then ["-", ("no printers added yet" | tr), "show"] | @tsv else
              ($qs[] | .name as $n |
                ([(if $n == $d then $dot else $ring end), called, "show", ("printers|" + said($d))] | @tsv),
                (if $n == $d then empty else ["-", ("use %s as default" | trf($n)), "default " + $n, "printers||"] | @tsv end),
                (["-", ("print a test page on %s" | trf($n)), "test " + $n, "printers||"] | @tsv),
                (if .enabled then ["-", ("pause %s" | trf($n)), "pause " + $n, "printers||"] else ["-", ("resume %s" | trf($n)), "resume " + $n, "printers||"] end | @tsv),
                (["-", ("remove %s" | trf($n)), "remove " + $n, "printers||"] | @tsv)) end,
            (jobrows($qs)[] | ["-", .text, "cancel " + .tool.arguments.job, "jobs||"] | @tsv)' "$TMP/printers.json" | scrub_text
    else printf -- '-\t%s\tshow\n' "$(scrub_text < "$TMP/printers.error")"; return 0; fi
    [ "${1:-}" = full ] && panel_fresh printers.found 300 && printer_found > "$TMP/printers.found" 2>/dev/null || return 0   # never a six-second look from a list read
    jq -r '.printers[] | select(.added == "" and (.needs_driver | not)) | ["-", (.name as $x | "add %s" | trf($x)), "add " + .uri, "found||"] | @tsv' "$TMP/printers.found" | scrub_text
}
printer_summary() {   # -> the section's line: one printer by its name and state, else how many
    command -v lpstat >/dev/null 2>&1 || { tl "CUPS client missing"; echo; return 0; }
    printer_status > "$TMP/printers.json" 2>/dev/null || { echo "$(tl "CUPS does not answer")"; return 0; }
    _ppn=$(jq '.queues // [] | length' "$TMP/printers.json")
    jq -r --slurpfile T "$(lang_json)" --arg many "$(tln "${_ppn:-0}" '%d printer' '%d printers')" "$PRINTERS_JQ"'.default as $d | if (.queues | length) == 0 then "no printers" | tr
        elif (.queues | length) == 1 then .queues[0] | called + ", " + said($d) else $many end' "$TMP/printers.json" | scrub_text
}
provide_printers_rows() {   # -> the printers section as the dialog shows it: a row a printer that opens its page, add a printer, the jobs
    _ppe=''
    if ! command -v lpstat >/dev/null 2>&1; then
        _ppe=$(tl 'cups client missing')
    elif ! printer_status > "$TMP/printers.json" 2> "$TMP/printers.error"; then
        _ppe=$(scrub_text < "$TMP/printers.error" | tr 'A-Z' 'a-z')   # a row of the page: lowercase, cups too, as the terminal's line is not
        [ -n "$_ppe" ] || _ppe=$(tl 'cups does not answer')
    fi
    # what is missing is a step where this computer can take it (set up printing), else one fact; a step that ran and
    # left CUPS silent is the fact from then on, until CUPS answers
    _pps=fact
    if [ -n "$_ppe" ]; then printers_failed || _pps=$(printers_step_state)
    else rm -f "$STATE_DIR/system/step.printing.failed"; fi
    [ -z "$_ppe" ] || echo '{}' > "$TMP/printers.json"
    _ppk=false; ! command -v scanimage >/dev/null 2>&1 || _ppk=true   # scanners' rows stand under these: the link is theirs
    _ppz=true; [ "$_ppk" = false ] || [ "$(python3 -I "$REPO/lib/scanners.py" status added 2>/dev/null | jq '.scanners | length')" = 0 ] || _ppz=false
    _ppn=$(jq '.queues // [] | length' "$TMP/printers.json")
    jq -c --slurpfile T "$(lang_json)" --arg error "$_ppe" --arg step "$_pps" --argjson scanners "$_ppk" --argjson none "$_ppz" --arg count "$(tln "${_ppn:-0}" '%d printer' '%d printers')" "$PRINTERS_JQ"'
        def scrub: '"$SCRUB_JQ"';
        .default as $d | (.queues // []) as $qs
        | {title: ("printers" | tr),
           state: (if $error != "" then "" elif ($qs | length) == 0 then "no printers" | tr else $count end),
           # what is missing is one fact: printers at full strength, the cause its muted value, no Enter (the security
           # reviewer, 2026-12-25: no row offers a step that is not there yet)
           rows: (if $error != "" and $step == "step" then [{id: "printers:setup", text: ("set up printing" | tr), tool: {name: "printers_setup", arguments: {}, said: "set up"}, row_kind: "does"} | row]
                  elif $error != "" and $step == "admin" then [{id: "printers:why", text: ("printers" | tr), columns: ["needs an administrator" | tr], muted: true, row_kind: "fact"} | row]
                  elif $error != "" and $step == "root" then [{id: "printers:why", text: ("printers" | tr), columns: ["not set up from here" | tr], muted: true, row_kind: "fact"} | row]
                  elif $error != "" then [{id: "printers:why", text: ("printers" | tr), columns: [$error], muted: true, row_kind: "fact"} | row]
                  # group four: the default printer a pick first, its list the printers; a printer row opens its page and nothing else
                  else (if ($qs | length) > 0 then [{id: "printers:default", text: ("default printer" | tr), row_kind: "choice",
                          step: {values: [$qs[] | {shown: (called | scrub), sent: .name, tool: tool("printers_default"; {name: .name})}],
                                 at: ([$qs[].name] | index($d)), none: ($T[0]["printer|none"] // "none"), kind: "pick"}} | row] else [] end)   # none set: null, the value "none" (the printer context: es ninguna, pt_BR nenhuma)
                       + [$qs[] | .name as $n
                        | {id: ("printers:printer:" + $n), text: (called | scrub), sign: "opens", children: place, columns: [said("") | scrub]} | row]
                       + (if ($qs | length) == 0 then [{id: "printers:none", text: ("no printers added yet" | tr), muted: true} | row] else [] end)
                       + (jobrows($qs) | map(.text |= scrub))
                       # add a device: last on printing, under scanners; here only where scanners has no rows of its own
                       + (if $scanners then [] else [{id: "printers:add", text: ("add a device" | tr), sign: "opens", group: "", children: "spark-shell://printers/rows/add"} | row] end) end)}
        # printing opens on add a device while nothing is added
        | if $error == "" and ($qs | length) == 0 and $none then .opens_on = (if $scanners then "scanners:row:add" else "printers:add" end) else . end' "$TMP/printers.json"
}
provide_scanner_page() {   # provide_scanner_page ID -> a scanner's page: what to scan, a document or a photo (group four); false for none
    scanner_status > "$TMP/scanners.json" 2>/dev/null || return 1
    jq -ce --slurpfile T "$(lang_json)" --arg id "$1" "$PRINTERS_JQ"'
        def scrub: '"$SCRUB_JQ"';
        (.scanners[]? | select(.id == $id)) as $s | ($s.name | scrub) as $n
        | {title: $n, rows: [({id: ("scanners:scan:document"), text: ("scan a document with %s" | trf($n)), tool: tool("scanners_document"; {scanner: $id})} | row),
            ({id: ("scanners:scan:photo"), text: ("scan a photo with %s" | trf($n)), tool: tool("scanners_photo"; {scanner: $id}),
              more: [step("scanners_photo"; {scanner: $id, format: "png"}; "scan as png")]} | row)]
            # the address it answers at, shown before it is used: any machine on the network can take any name
            + (if ($s.address // "") != "" then [{id: "scanners:address", text: ("address" | tr), columns: [$s.address | scrub], muted: true, row_kind: "fact", group: ""} | row] else [] end)
            # one added by address is removed here, last, as a printer is; one found on the network lists itself
            + (if $s.kept then [{id: "scanners:remove", text: ("remove scanner" | tr), group: "", row_kind: "does", tool: tool("scanners_remove"; {scanner: $id})} | row] else [] end)}' "$TMP/scanners.json"
}
provide_printers_page() {   # provide_printers_page NAME -> one printer's page: test page, print (on or off), its preferences, its jobs, remove; false for no such printer
    printer_status > "$TMP/printers.json" 2>/dev/null || return 1
    jq -e --arg n "$1" 'any(.queues[]?; .name == $n)' "$TMP/printers.json" >/dev/null || return 1
    printer_py options "$1" > "$TMP/printers.options" 2>/dev/null || echo '{"settings": []}' > "$TMP/printers.options"
    jq -c --slurpfile T "$(lang_json)" --arg n "$1" --slurpfile options "$TMP/printers.options" "$PRINTERS_JQ"'
        def scrub: '"$SCRUB_JQ"';
        .default as $d | (.queues | map(select(.name == $n))[0]) as $q | ("printers:" + $n + ":") as $id
        | {title: ($q | called | scrub), state: ($q | said($d) | scrub),
           rows: ([({id: ($id + "test"), text: ("print a test page" | tr), row_kind: "does", tool: (tool("printers_test"; {name: $n}) + {said: "print"})} | row),
                   ({id: ($id + "enabled"), text: ("print" | tr), row_kind: "switch", switch: {on: $q.enabled, turn_on: tool("printers_resume"; {name: $n}), turn_off: tool("printers_pause"; {name: $n})}} | row)]
                  + [$options[0].settings[]? | . as $s
                     | {id: ($id + "setting:" + .setting), text: .label, group: ("preferences" | tr)}
                       # color or black and white, two-sided or not: a switch, on its own words; more than two, a pick
                       + ((.values | map(.sent)) as $v
                          | (if ($v | length) != 2 or ($v | index([$s.now])) == null then null
                             elif .setting == "color" then ([$v[] | select(. == "RGB" or . == "DeviceRGB" or . == "AdobeRGB" or . == "CMYK" or . == "DeviceCMYK")]
                                 | if length == 1 then first else null end)   # a switch only where off is gray: RGB and CMYK are two colors, a pick
                             elif .setting == "sides" and ($v | index(["None"])) != null then ([$v[] | select(. != "None")] | first)
                             else null end) as $on
                          | if $on != null then ([$v[] | select(. != $on)] | first) as $off
                              | {row_kind: "switch", switch: {on: ($s.now == $on), turn_on: tool("printers_option"; {name: $n, setting: .setting, value: $on}),
                                                              turn_off: tool("printers_option"; {name: $n, setting: .setting, value: $off})}}
                            elif (.values | length) > 1 and (.values | map(.sent) | index([$s.now])) != null
                          then {row_kind: "choice", step: {values: (.values | map(.shown |= scrub)), at: (.values | map(.sent) | index([$s.now])), set: tool("printers_option"; {name: $n, setting: .setting}), key: "value", words: ["back" | tr, "next" | tr], kind: "pick"}}
                          else {columns: [(.values | map(select(.sent == $s.now))[0].shown // $s.now) | scrub], muted: true} end) | row]
                  + (jobrows([$q]) | map(.text |= scrub))
                  # where it prints: the last fact before remove, as on a network drive page
                  + (if ($q.address // "") != "" then [{id: ($id + "address"), text: ("address" | tr), columns: [$q.address | scrub], muted: true, row_kind: "fact", group: ""} | row] else [] end)
                  + [{id: ($id + "remove"), text: ("remove printer" | tr), group: "", row_kind: "does", tool: tool("printers_remove"; {name: $n})} | row])}' "$TMP/printers.json"   # a gap before remove, as on a user page
}
provide_printers_add() {   # -> add a device: the printers found, the scanners found under their heading, then the switch, add by address and find
    # (the design's states: what stands on the page and where the light is). With discovery off nothing is looked up
    # here: only what a person's find left
    _ppe=''; printer_found_seen > "$TMP/printers.found" 2> "$TMP/printers.error" || { _ppe=$(scrub_text < "$TMP/printers.error"); echo '{"printers": []}' > "$TMP/printers.found"; }
    echo '{"scanners": []}' > "$TMP/scanners.found"
    ! command -v scanimage >/dev/null 2>&1 || scanner_status > "$TMP/scanners.found" 2>/dev/null || echo '{"scanners": []}' > "$TMP/scanners.found"
    _ppn=$(jq '.printers // [] | length' "$TMP/printers.found")
    _pps=$(jq '[.scanners[]? | select(.kept | not)] | length' "$TMP/scanners.found")
    _ppc=''   # the title's line at full screen: what was found
    if [ "$_ppn" != 0 ]; then _ppc=$(tln "$_ppn" '%d printer found' '%d printers found'); elif [ "$_pps" != 0 ]; then _ppc=$(tln "$_pps" '%d scanner found' '%d scanners found'); fi
    _ppa=false; [ ! -f "$(printers_admin_kept)" ] || _ppa=true
    jq -c --slurpfile T "$(lang_json)" --slurpfile S "$TMP/scanners.found" --argjson discovery "$(discovery_row printers)" --arg state "$(discovery_state)" \
        --arg error "$_ppe" --arg count "$_ppc" --argjson admin "$_ppa" "$PRINTERS_JQ"'
        def scrub: '"$SCRUB_JQ"';
        def kind: (if .kind == "usb" then "usb" elif .driverless then "network, driverless" | tr else "network" end) + (if .like != "" then (.like as $x | ", may be %s" | trf($x)) else "" end);
        (.printers // []) as $ps | [$S[0].scanners[]? | select(.kept | not)] as $ss
        | ($ps | map(select(.added == "")) | length) as $new
        | (if $admin then [{id: "printers:admin", text: ("printers" | tr), columns: ["needs an administrator" | tr], muted: true, row_kind: "fact"} | row]
           else (if $error != "" then [{id: "printers:found:why", text: $error, muted: true} | row] else [] end)
                + (if $error == "" and ($ps | length) == 0 and ($ss | length) == 0 and ($state == "on" or $state == "before") then [{id: "printers:found:none", text: ("no printer or scanner found" | tr), muted: true} | row] else [] end)
                + [$ps[] | {id: ("printers:found:" + .uri), text: (.name | scrub)}
                   + (if .added != "" then {columns: [(.added as $x | "added as %s" | trf($x)) | scrub], muted: true}
                      elif .needs_driver then {columns: ["needs a driver" | tr], muted: true, row_kind: "fact"}
                      else {columns: [kind | scrub], tool: tool("printers_add"; {address: .uri})} end) + {end: true}
                   + (if (.at // "") != "" then {at: .at} else {} end) | row]   # at: where it answers, numeric, for its question   # its kind at the end of the row: a long name stays whole (group four)
                + [$ss[] | (.id | b64) as $b | {id: ("printers:scanner:" + $b), text: (.name | scrub), sign: "opens", group: ("scanners" | tr),
                           children: ("spark-shell://scanners/rows/scanner/" + $b)} | row] end) as $found
        | {title: ("add a device" | tr), state: $count,
           rows: ($found + $discovery
                  + [({id: "printers:address", text: ("add by address" | tr), group: "", tool: {name: "printers_add", arguments: {}, ask: ["address"]}} | row),
                     ({id: "printers:find", text: ("find printers and scanners" | tr), group: "", tool: (tool("printers_look"; {}) + {said: "find"})} | row)])}
        # the light: the first found, else the switch while discovery is off, else find; add by address where this
        # account may not add a printer (a scanner by address needs no administrator) or the switch is a fact
        | .opens_on = (if $admin then "printers:address"
                       else (first($found[] | select(.tool != null or .sign == "opens") | .id) // (if $state == "off" and ($discovery[0].row_kind // "") == "switch" then "printers:discovery"
                             elif $state == "off" or $state == "unread" then "printers:address" else "printers:find" end)) end)' "$TMP/printers.found"
}
printer_page() {   # printer_page NAME -> the printer's facts beside its row: model, state, supplies, where it is, jobs
    printer_status > "$TMP/printers.json" 2>/dev/null || return 1
    jq -er --slurpfile T "$(lang_json)" --arg n "$1" "$PRINTERS_JQ"'.default as $d | (.queues | map(select(.name == $n))[0]) as $q | select($q != null)
        | ([("model" | tr), $q.model], [("state" | tr), ($q | said($d))], [("location" | tr), $q.location], [("queue" | tr), $n]),
          ($q.levels[] | [.name, (if .level == null then ("unknown" | tr) else "\(.level)%" end)]),
          ([("jobs" | tr), ([.jobs[] | select(.queue == $n)] | length | if . == 0 then "" else tostring end)])
        | @tsv' "$TMP/printers.json" > "$TMP/printer.facts" || return 1
    page_of "$(jq -r --slurpfile T "$(lang_json)" --arg n "$1" "$PRINTERS_JQ"'.queues | map(select(.name == $n))[0] | called' "$TMP/printers.json")" "printer" < "$TMP/printer.facts"
}
# Printing's step (the spec's R5): CUPS and the scanner tool by the family's package (PKG_PRINTING), CUPS started under
# systemd or runit; the person joins lpadmin where it is the family's printing group (PRINT_GROUP), no other group
# changes, cups-browsed is left out or off, and CUPS listens on this computer alone
# (lib/step_root.sh step_printing). Offered where the family's file names the packages and this account administers the
# machine; the step's failure is kept (step.printing.failed) so a CUPS that still does not answer is a fact, and Enter
# never loops on it
printers_step_state() {   # -> step | admin | family | root
    [ -n "${PKG_PRINTING:-}" ] && [ "$OS" = Linux ] || { echo family; return 0; }
    # no group to give a person (PRINT_GROUP) and a SystemGroup of root alone (openSUSE's): nobody but root could add a
    # printer after it, so there is no step (the security reviewer, 2026-12-25)
    [ -n "${PRINT_GROUP:-}" ] || [ -n "$(printf '%s\n' ${PRINT_SYSTEM_GROUP:-root} | grep -vx root)" ] || { echo root; return 0; }
    case $(init_shape) in systemd|runit) ;; *) echo family; return 0 ;; esac
    step_admin || { echo admin; return 0; }
    echo step
}
printers_step() {   # the step "set up printing" in its terminal window, a person's alone
    [ "$(printers_step_state)" = step ] || { echo "$(tl 'printing is not set up from here on this computer')"; return 1; }
    _pss=cups; [ "$(init_shape)" = systemd ] || _pss=cupsd
    {
        printf 'say\t%s\n' "$(tl 'set up printing')" "$(tl 'installs %s' "$PKG_PRINTING")" "$(tl 'starts %s now and with the computer' "$_pss")" \
            "$(tl 'printers are not shared on the network')"
        [ "$PRINT_GROUP" != lpadmin ] || in_group lpadmin "$(id -un)" \
            || printf 'say\t%s\n' "$(tl 'adds you to the lpadmin group: you can add and remove printers without a password')"
        printf 'arg\t%s\n' "$PM" "$(init_shape)" $PKG_PRINTING
        printf 'ask\t%s\n' "$(tl 'printing is not set up without a typed yes')"   # a typed yes, as wi-fi's: what it joins is read first
        printf 'forget\t%s\n' "$(printers_admin_kept)"   # CUPS's no kept for this session: asked again once the step ends well
    } > "$TMP/step.plan"
    system_step printing "$TMP/step.plan"
}
# Network discovery (the design's switch, on printing's add page and on network): avahi-daemon looks for printers and
# scanners and announces nothing of this computer (lib/step_root.sh step_discovery). Off on a new install; a person turns
# it on and off, each a step in its terminal window with a typed yes; a model never does. The switch reads the service,
# never what was pressed: on and ours, on from before (the service runs and is not ours), or off
discovery_unit() {   # discovery_unit UNIT -> up | down | unread: systemd's own word for it, never a guess from its exit
    case $(LC_ALL=C systemctl is-active "$1" 2>/dev/null) in
        active|activating|reloading|refreshing) echo up ;;
        inactive|failed|deactivating|maintenance|unknown) echo down ;;
        *) echo unread ;;   # no systemctl, or no answer from it
    esac
}
discovery_looks() { case $(discovery_state) in on|before) return 0 ;; esac; return 1; }   # the network is looked at by itself: avahi-daemon runs
discovery_state() {   # -> on | before | off | unread: from avahi-daemon's own units and our own files, never from the firewall
    case $(init_shape) in
        systemd) _dsv=$(discovery_unit avahi-daemon.service); _dsk=$(discovery_unit avahi-daemon.socket)
            case $_dsv$_dsk in *up*) ;; *unread*) echo unread; return 0 ;; *) echo off; return 0 ;; esac
            if [ -f "$ROOT/etc/systemd/system/avahi-daemon.service.d/spark-shell.conf" ]; then echo on; else echo before; fi ;;
        runit) if [ -L "$ROOT/var/service/spark-shell-avahi" ] && [ ! -L "$ROOT/var/service/avahi-daemon" ]; then echo on
            elif [ -L "$ROOT/var/service/avahi-daemon" ] || pgrep -x avahi-daemon >/dev/null 2>&1; then echo before
            else echo off; fi ;;
        *) echo off ;;
    esac
}
discovery_step_state() {   # -> step | admin | family
    [ -n "${PKG_DISCOVERY:-}" ] && [ "$OS" = Linux ] || { echo family; return 0; }
    case $(init_shape) in systemd|runit) ;; *) echo family; return 0 ;; esac
    step_admin || { echo admin; return 0; }
    echo step
}
discovery_row() {   # discovery_row SECTION -> the switch as a list of rows: on, off, on from before (its fact line under it), or a fact
    _drs=$(discovery_step_state); _drv=$(discovery_state)
    jq -cn --slurpfile T "$(lang_json)" --arg step "$_drs" --arg state "$_drv" --arg s "$1" "$PRINTERS_JQ"'
        ($s + ":discovery") as $id
        | if $step == "admin" then [{id: $id, text: ("network discovery" | tr), columns: ["needs an administrator" | tr], muted: true, row_kind: "fact", group: ""} | row]
        elif $step != "step" then [{id: $id, text: ("network discovery" | tr), columns: ["not set up from here" | tr], muted: true, row_kind: "fact", group: ""} | row]
        elif $state == "unread" then [{id: $id, text: ("network discovery" | tr), columns: ["not read" | tr], muted: true, row_kind: "fact", group: ""} | row]   # its own state unknown: no switch
        else [{id: $id, text: ("network discovery" | tr), row_kind: "switch", group: "",
               switch: {on: ($state != "off"), turn_on: tool("printers_discovery_on"; {}), turn_off: tool("printers_discovery_off"; {})}} | row]
             + (if $state == "before" then [{id: ($id + ":before"), text: ("this computer'"'"'s name is shown on the network" | tr), muted: true, group: ""} | row] else [] end) end'
}
discovery_lost() {   # -> the printers added from the network's list, a name a line: a dnssd or .local device, never a usb one
    command -v lpstat >/dev/null 2>&1 || return 0
    LC_ALL=C lpstat -v 2>/dev/null | sed -n 's/^device for \([^:]*\): \(.*\)$/\1	\2/p' | while IFS="$TAB" read -r _dln _dlu; do
        case $_dlu in dnssd://*|*.local/*|*.local:*) printf '%s\n' "$_dln" ;; esac
    done | scrub_text
}
discovery_step() {   # discovery_step on|off -- the step in its terminal window, a person's alone
    case $(discovery_step_state) in step) ;; admin) echo "$(tl 'needs an administrator')"; return 1 ;; *) echo "$(tl 'not set up from here')"; return 1 ;; esac
    case $1:$(discovery_state) in   # a stale page or a direct call: what is so, and no window
        on:off|off:on|off:before|off:unread) ;;   # off whatever can be read: its root half stops the service all the same
        on:unread) echo "$(tl 'not read')"; return 1 ;;
        on:*) echo "$(tl 'network discovery is already on')"; return 1 ;;
        *) echo "$(tl 'network discovery is already off')"; return 1 ;;
    esac
    if [ "$1" = on ]; then
        {
            printf 'say\t%s\n' "$(tl 'turn on network discovery')"
            [ -x "$ROOT/usr/sbin/avahi-daemon" ] || [ -x "$ROOT/usr/bin/avahi-daemon" ] || printf 'say\t%s\n' "$(tl 'installs %s' "$PKG_DISCOVERY")"
            printf 'say\t%s\n' "$(tl 'starts %s now and with the computer' avahi-daemon)" "$(tl 'looks for printers and scanners on the network')" \
                "$(tl "this computer's name is not shown on the network")" "$(tl 'while on, listens on every network this computer joins')"
            printf 'arg\t%s\n' on "$PM" "$(init_shape)" $PKG_DISCOVERY
            printf 'ask\t%s\n' "$(tl 'network discovery is not turned on without a typed yes')"
        } > "$TMP/step.plan"
    else
        {
            printf 'say\t%s\n' "$(tl 'turn off network discovery')" "$(tl 'stops %s, also after a restart' avahi-daemon)"
            discovery_lost | while IFS= read -r _dsl; do printf 'say\t%s\n' "$(tl '%s stops printing: it was added from the list' "$_dsl")"; done
            printf 'say\t%s\n' "$(tl 'scanners on the network are no longer listed')" "$(tl 'what was added by address keeps working')"
            printf 'arg\t%s\n' off "$(init_shape)"
            printf 'ask\t%s\n' "$(tl 'network discovery is not turned off without a typed yes')"
        } > "$TMP/step.plan"
    fi
    panel_forget printers.found; panel_forget scanners.status   # the page reads again when the window closes: no old empty list
    system_step discovery "$TMP/step.plan"
}
printers_admin_kept() { printf '%s\n' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-printers.admin"; }   # CUPS said no to this account: kept for the session, forgotten when a step of printing ends well (CUPS reads the group on every request)
printers_failed() { [ -f "$STATE_DIR/system/step.printing.failed" ]; }   # the step ran and CUPS still does not answer

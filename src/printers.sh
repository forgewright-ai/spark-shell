# shellcheck extended-analysis=false
# --- printers: CUPS's queues and jobs, the printers its backends find, and each queue's page
# sets: PRINTERS_JQ
# reads: PANEL_CACHE PANEL_DOT PANEL_RING REPO SCRUB_JQ TMP
# lib/printers.py reads CUPS each time and decides nothing CUPS does not: CUPS's own
# authorization says who may add, remove, pause or resume a queue. A preference is the
# account's own (lpoptions), and a printer added is never shared on the network
PRINTERS_JQ='
def row: {sign: "blank", tool: null, more: [], columns: [], children: null, group: null} + .;
def tool($n; $a): {name: $n, arguments: $a};
def step($n; $a; $w): {name: $n, arguments: $a, said: $w};
def b64: @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_");
def called: if (.description // "") != "" then .description else .name end;
def said($d): ([if .name == $d then "default" else empty end]
    + (if .state == "printing" then ["printing"] elif (.enabled | not) then ["paused"] elif .fault then [] else ["ready"] end) + (.alerts // [])) | join(", ");
def place: "spark-shell://printers/rows/printer/" + .name;
def jobrows($queues): [.jobs[]? as $j | select($queues | any(.name == $j.queue)) | ($queues | map(select(.name == $j.queue))[0]) as $q
    | {id: ("printers:job:" + $j.id), text: ("cancel job " + $j.number + " on " + ($q | called)), group: "jobs",
       tool: tool("printers_cancel"; {job: $j.id})} | row];
'
printer_py() { python3 -I "$REPO/lib/printers.py" "$@"; }
printer_status_now() { printer_py status; }
printer_status() { panel_cache printers.status 10 printer_status_now; }   # ten seconds: CUPS is slow to ask, and a step forgets it
printer_found_now() { printer_py find; }
printer_found() { panel_kept printers.found 300 printer_found_now; }   # five minutes: CUPS's backends look about six seconds. Looking again forgets it
printer_act() {   # the panel's printers step: _a and _arg -> its receipt; 1 when not done
    case $_a in
        find) panel_forget printers.found
            printer_found > "$TMP/printers.found" 2> "$TMP/printers.error" || { scrub_text < "$TMP/printers.error"; return 1; }
            case $(jq '.printers | length' "$TMP/printers.found") in 0) echo "no printer found" ;; 1) echo "1 printer found" ;; *) echo "$(jq '.printers | length' "$TMP/printers.found") printers found" ;; esac ;;
        *) panel_forget printers.status
            if PRINTERS_FOUND=$PANEL_CACHE/printers.found printer_py "$_a" "$_arg" > "$TMP/printers.result" 2> "$TMP/printers.error"; then
                case $_a in add|remove) panel_forget printers.found ;; esac   # a found printer's added mark
                jq -r .receipt "$TMP/printers.result"
            else scrub_text < "$TMP/printers.error"; return 1; fi ;;
    esac
}
printer_gate() {   # printer_gate ACTION ARG -> ARG when its shape is a printers step the rows cannot list (exit 0), else why not
    case $1 in
        find) echo ''; return 0 ;;
        add) case ${2%% *} in ''|*[[:space:][:cntrl:]]*) echo 'printers: add takes an address, a name or a URI with no space'; return 1 ;; esac
            [ -z "$(printf '%s' "${2#"${2%% *}"}" | tr ' ' '\n' | grep -v -e '^$' -e '^name=.' -e '^driver=.')" ] || { echo 'printers: add takes an address, then name= or driver='; return 1; } ;;
        option) case $2 in ?*' setting='?*' value='?*) ;; *) echo 'printers: option takes a printer, setting= and value='; return 1 ;; esac ;;
    esac
    printf '%s\n' "$2"
}
panel_rows_printers() {   # the queues, each with its steps, the jobs, then the printers found the last five minutes
    if printer_status > "$TMP/printers.json" 2> "$TMP/printers.error"; then
        jq -r --arg dot "$PANEL_DOT" --arg ring "$PANEL_RING" "$PRINTERS_JQ"'
            .default as $d | .queues as $qs
            | if ($qs | length) == 0 then ["-", "no printers added yet", "show"] | @tsv else
              ($qs[] | .name as $n |
                ([(if $n == $d then $dot else $ring end), called, "show", ("printers|" + said($d))] | @tsv),
                (if $n == $d then empty else ["-", "use " + $n + " as default", "default " + $n, "printers||"] | @tsv end),
                (["-", "print a test page on " + $n, "test " + $n, "printers||"] | @tsv),
                (if .enabled then ["-", "pause " + $n, "pause " + $n, "printers||"] else ["-", "resume " + $n, "resume " + $n, "printers||"] end | @tsv),
                (["-", "remove " + $n, "remove " + $n, "printers||"] | @tsv)) end,
            (jobrows($qs)[] | ["-", .text, "cancel " + .tool.arguments.job, "jobs||"] | @tsv)' "$TMP/printers.json" | scrub_text
    else printf -- '-\t%s\tshow\n' "$(scrub_text < "$TMP/printers.error")"; return 0; fi
    [ "${1:-}" = full ] && panel_fresh printers.found 300 && printer_found > "$TMP/printers.found" 2>/dev/null || return 0   # never a six-second look from a list read
    jq -r '.printers[] | select(.added == "") | ["-", "add " + .name, "add " + .uri, "found||"] | @tsv' "$TMP/printers.found" | scrub_text
}
printer_summary() {   # -> the section's line: one printer by its name and state, else how many
    printer_status > "$TMP/printers.json" 2>/dev/null || { echo "no print service answers"; return 0; }
    jq -r "$PRINTERS_JQ"'.default as $d | if (.queues | length) == 0 then "no printers"
        elif (.queues | length) == 1 then .queues[0] | called + ", " + said($d) else "\(.queues | length) printers" end' "$TMP/printers.json" | scrub_text
}
provide_printers_rows() {   # -> the printers section as the dialog shows it: a row a printer that opens its page, add a printer, the jobs
    _ppe=''; printer_status > "$TMP/printers.json" 2> "$TMP/printers.error" || { _ppe=$(scrub_text < "$TMP/printers.error"); echo '{}' > "$TMP/printers.json"; }
    jq -c --arg error "$_ppe" "$PRINTERS_JQ"'
        def scrub: '"$SCRUB_JQ"';
        .default as $d | (.queues // []) as $qs
        | {title: "printers",
           state: (if $error != "" then "" elif ($qs | length) == 0 then "no printers" elif ($qs | length) == 1 then "1 printer" else "\($qs | length) printers" end),
           rows: (if $error != "" then [{id: "printers:why", text: $error, muted: true} | row]
                  else [$qs[] | .name as $n
                        | {id: ("printers:printer:" + $n), text: (called | scrub), sign: "opens", children: place, columns: [said($d) | scrub],
                           page: ("spark-shell://printers/page/" + ("printers:printer:" + $n | b64)),
                           more: ((if $n == $d then [] else [step("printers_default"; {name: $n}; "use as default")] end)
                                  + [step("printers_test"; {name: $n}; "print a test page"),
                                     (if .enabled then step("printers_pause"; {name: $n}; "pause") else step("printers_resume"; {name: $n}; "resume") end),
                                     step("printers_remove"; {name: $n}; "remove")])} | row]
                       + (if ($qs | length) == 0 then [{id: "printers:none", text: "no printers added yet", muted: true} | row] else [] end)
                       + [{id: "printers:add", text: "add a printer", sign: "opens", children: "spark-shell://printers/rows/add"} | row]
                       + (jobrows($qs) | map(.text |= scrub)) end)}' "$TMP/printers.json"
}
provide_printers_page() {   # provide_printers_page NAME -> one printer's page: default, test page, enabled, its preferences, its jobs, remove; false for no such printer
    printer_status > "$TMP/printers.json" 2>/dev/null || return 1
    jq -e --arg n "$1" 'any(.queues[]?; .name == $n)' "$TMP/printers.json" >/dev/null || return 1
    printer_py options "$1" > "$TMP/printers.options" 2>/dev/null || echo '{"settings": []}' > "$TMP/printers.options"
    jq -c --arg n "$1" --slurpfile options "$TMP/printers.options" "$PRINTERS_JQ"'
        def scrub: '"$SCRUB_JQ"';
        .default as $d | (.queues | map(select(.name == $n))[0]) as $q | ("printers:" + $n + ":") as $id
        | {title: ($q | called | scrub), state: ($q | said($d) | scrub),
           rows: ([(if $n == $d then {id: ($id + "default"), text: "default printer", columns: ["this one"], muted: true}
                    else {id: ($id + "default"), text: "use as default", tool: tool("printers_default"; {name: $n})} end | row),
                   ({id: ($id + "test"), text: "print a test page", tool: tool("printers_test"; {name: $n})} | row),
                   ({id: ($id + "enabled"), text: "enabled", switch: {on: $q.enabled, turn_on: tool("printers_resume"; {name: $n}), turn_off: tool("printers_pause"; {name: $n})}} | row)]
                  + [$options[0].settings[]? | . as $s
                     | {id: ($id + "setting:" + .setting), text: .label, group: "preferences"}
                       + (if (.values | length) > 1 and (.values | map(.sent) | index([$s.now])) != null
                          then {step: {values: (.values | map(.shown |= scrub)), at: (.values | map(.sent) | index([$s.now])), set: tool("printers_option"; {name: $n, setting: .setting}), key: "value", words: ["back", "next"]}}
                          else {columns: [(.values | map(select(.sent == $s.now))[0].shown // $s.now) | scrub], muted: true} end) | row]
                  + (jobrows([$q]) | map(.text |= scrub))
                  + [{id: ($id + "remove"), text: "remove printer", tool: tool("printers_remove"; {name: $n})} | row])}' "$TMP/printers.json"
}
provide_printers_add() {   # -> add a printer: each printer found, add by address, look again
    _ppe=''; printer_found > "$TMP/printers.found" 2> "$TMP/printers.error" || { _ppe=$(scrub_text < "$TMP/printers.error"); echo '{"printers": []}' > "$TMP/printers.found"; }
    jq -c --arg error "$_ppe" "$PRINTERS_JQ"'
        def scrub: '"$SCRUB_JQ"';
        def kind: (if .kind == "usb" then "USB" elif .driverless then "network, driverless" else "network" end) + (if .like != "" then ", may be " + .like else "" end);
        (.printers // []) as $ps | ($ps | length) as $n
        | {title: "add a printer",
           state: (if $error != "" then "" elif $n == 0 then "no printer found" elif $n == 1 then "1 printer found" else "\($n) printers found" end),
           rows: ((if $error != "" then [{id: "printers:found:why", text: $error, muted: true} | row] else [] end)
                  + [$ps[] | {id: ("printers:found:" + .uri), text: (.name | scrub)}
                     + (if .added != "" then {columns: ["added as " + .added | scrub], muted: true}
                        else {columns: [kind | scrub], tool: tool("printers_add"; {address: .uri})} end) | row]
                  + (if $error == "" and ($ps | length) == 0 then [{id: "printers:found:none", text: "no printer found on the network or USB", muted: true} | row] else [] end)
                  + [({id: "printers:address", text: "add by address", tool: {name: "printers_add", arguments: {}, ask: ["address"]}} | row),
                     ({id: "printers:find", text: "look for printers again", tool: tool("printers_find"; {})} | row)])}' "$TMP/printers.found"
}
printer_page() {   # printer_page NAME -> the printer's facts beside its row: model, state, supplies, where it is, jobs
    printer_status > "$TMP/printers.json" 2>/dev/null || return 1
    jq -er --arg n "$1" "$PRINTERS_JQ"'.default as $d | (.queues | map(select(.name == $n))[0]) as $q | select($q != null)
        | (["model", $q.model], ["state", ($q | said($d))], ["location", $q.location], ["queue", $n]),
          ($q.levels[] | [.name, (if .level == null then "unknown" else "\(.level)%" end)]),
          (["jobs", ([.jobs[] | select(.queue == $n)] | length | if . == 0 then "" else tostring end)])
        | @tsv' "$TMP/printers.json" > "$TMP/printer.facts" || return 1
    page_of "$(jq -r --arg n "$1" "$PRINTERS_JQ"'.queues | map(select(.name == $n))[0] | called' "$TMP/printers.json")" "printer" < "$TMP/printer.facts"
}

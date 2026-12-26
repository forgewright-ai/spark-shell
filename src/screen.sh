# shellcheck extended-analysis=false
# Screens: each by its make, model and serial (its place on any port), in screens.conf
# sets: SCREENS_CONF SCREEN_CALLED_JQ SCREEN_ARRANGE_JQ SCREEN_ID_CHARS SCREEN_MAIN_MARK SCREEN_PAGE_JQ
# reads: BAR_DEV BAR_SYS STATE_DIR CONFIG_DIR OS PANEL_SEP REPO TAB THUMB_DIR TMP US
SCREENS_CONF=$CONFIG_DIR/screens.conf
# a monitor says its own make, model and serial: a quote, a $( ) or a ; in one would be read by the compositor's config and
# by the sh it starts. An id with any other character is never written and never sent: the screen goes by its port
SCREEN_ID_CHARS='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 ._:()+/,-'
screen_id_ok() {   # screen_id_ok ID -> 0 for 1 to 120 of those characters
    # shellcheck disable=SC2254   # the list is the pattern
    case $1 in ''|*[!$SCREEN_ID_CHARS]*) return 1 ;; esac
    [ "${#1}" -le 120 ]
}
screen_port_ok() { case $1 in *[\ \(\)+/,]*) return 1 ;; esac; [ "${#1}" -le 80 ] && screen_id_ok "$1"; }   # screen_port_ok NAME -> 0 for a port's name
screen_ref() {   # screen_ref ID PORT -> the word a screen's lines go by: its id, or its port where two share the id or a character in it is refused; false for neither
    if screen_id_ok "$1" && [ "$(screen_rows | awk -F '\t' -v i="$1" '$2 == i' | grep -c .)" -eq 1 ]; then printf '%s' "$1"
    elif screen_port_ok "$2"; then printf '%s' "$2"
    else return 1; fi
}
screen_send() { printf unconfirmed > "$TMP/action.status" || return 1; wm_output "\"$1\"" "$3" >/dev/null 2>&1 || { screen_port_ok "$2" && wm_output "$2" "$3" >/dev/null 2>&1; }; }   # screen_send REF PORT WORDS
screen_scale_valid() { [ "${#1}" -le 16 ] && printf '%s\n' "$1" | LC_ALL=C awk '/^[0-9]+([.][0-9]+)?$/ && $0 + 0 > 0 {ok=1} END {exit !ok}'; }
screen_setting() {   # screen_setting PORT scale|mode|transform VALUE -- _cmd what the compositor is told, _said the receipt; refused when that screen cannot
    case $2 in
        scale) screen_scale_valid "$3" || refuse "$(tl 'scale takes a positive decimal')"
            _cmd="scale $3"; _said="$1 scale $3" ;;
        mode) screens_json | jq -e --arg n "$1" --arg m "$3" '.[] | select(.name == $n) | .modes[] | select("\(.width)x\(.height)" == $m or ("\(.width)x\(.height)@\((.refresh // 0) / 1000)Hz" == $m))' >/dev/null 2>&1 || refuse "$1 has no mode $3: $(screens_json | jq -r --arg n "$1" '[.[] | select(.name == $n) | .modes[] | "\(.width)x\(.height)"] | unique | join(", ")')"
            _cmd="mode $3"; _said="$1 $3" ;;
        transform) case $3 in normal|90|180|270) ;; *) refuse "$(tl 'transform takes normal, 90, 180 or 270 (clockwise); no mirrored orientation')" ;; esac
            _cmd="transform $3"; if [ "$3" = normal ]; then _said="$1 upright"; else _said="$1 turned $3"; fi ;;
    esac
}
screen_action() (   # screen_action ACTION ARGS [check|try] -- check: the arguments alone; try: a trial (src/trial.sh)
    action=$1; value=$2; check=${3:-}
    set -f; set -- $value; set +f   # its words, never the files of the folder
    [ "$#" -ge 1 ] || { echo "$(tl 'a screen is required')"; exit 1; }
    name=$1; shift
    screen_port_ok "$name" && screen_is_port "$name" || { echo "$(tl 'no connected screen on port %s' "$name")"; exit 1; }
    case $action in
        scale) [ "$#" = 1 ] && [ "${1%%=*}" = scale ] && screen_scale_valid "${1#*=}" || exit 1; set -- scale "${1#*=}" ;;
        mode) [ "$#" = 1 ] && printf '%s\n' "$1" | grep -qE '^mode=[0-9]{2,5}x[0-9]{2,5}(@[0-9]{1,4}([.][0-9]{1,3})?Hz)?$' || exit 1; set -- mode "${1#*=}" ;;
        position) [ "$#" = 2 ] && printf '%s\n' "$1 $2" | grep -qE '^x=-?[0-9]{1,5} y=-?[0-9]{1,5}$' || exit 1; set -- position "${1#*=}" "${2#*=}" ;;
        place) [ "$#" = 2 ] && printf '%s\n' "$1 $2" | grep -qE '^side=(left-of|right-of|above|below) other=[A-Za-z0-9_.:-]{1,80}$' || exit 1; set -- "${1#*=}" "${2#*=}" ;;
        transform) [ "$#" = 1 ] && printf '%s\n' "$1" | grep -qE '^transform=(normal|90|180|270)$' || exit 1; set -- transform "${1#*=}" ;;
        screen-on|screen-off) [ "$#" = 0 ] || exit 1; set -- "${action#screen-}" ;;
        main) [ "$#" = 0 ] || exit 1; set -- main ;;
        vrr|hdr) [ "$#" = 1 ] && printf '%s\n' "$1" | grep -qE '^state=(on|off)$' || exit 1; set -- "$action" "${1#*=}" ;;
        mirror) [ "$#" = 1 ] && printf '%s\n' "$1" | grep -qE '^source=[A-Za-z0-9_.:-]{1,80}$' || exit 1; set -- mirror "${1#*=}" ;;
        *) exit 1 ;;
    esac
    case $action in place|mirror) [ "$action:$2" = mirror:none ] || screen_is_port "$2" || { echo "$(tl 'no connected screen on port %s' "$2")"; exit 1; } ;; esac
    case $check in check) exit 0 ;; try) trial_start "$name" "$@"; exit ;; esac
    layout_screen "$name" "$@"
)

# the pages' jq: a screen is called by its maker's short name and its model (ASUS MB16FC), as macOS and GNOME name one; a
# number tells two alike apart (Lenovo T24i-30 (2)), in get_outputs' order; a laptop's own is the built-in screen; one that
# says no model goes by its port; outs is get_outputs' list
SCREEN_CALLED_JQ='
def tr: ($T[0][.] // .);
def own: (.model // "") as $d | if ($d | type) != "string" or $d == "" or $d == "Unknown" or ($d | test("^0x[0-9A-Fa-f]+$")) then "" else $d | gsub("[|]"; "/") end;
def brand: (.make // "") as $m | if ($m | type) != "string" or $m == "" then "" else ($m | split(" ") | .[0] // "" | gsub("[,.]+$"; "")) as $w
    | ({ASUSTek: "ASUS", Ancor: "ASUS", AUS: "ASUS", Goldstar: "LG", GSM: "LG", Microstep: "MSI", Hewlett: "HP", HWP: "HP", "GIGA-BYTE": "Gigabyte",
        DEL: "Dell", SAM: "Samsung", LEN: "Lenovo", ACR: "Acer", BNQ: "BenQ", PHL: "Philips", VSC: "ViewSonic", APP: "Apple", Unknown: ""}[$w] // $w)
    | gsub("[|]"; "/") end;
def named: own as $d | brand as $b | if $d == "" then "" elif $b == "" or ($d | ascii_downcase | startswith($b | ascii_downcase)) then $d else $b + " " + $d end;
def builtin: .name | test("^(eDP|LVDS|DSI)-");
def called: named as $d | .name as $n | if builtin and ([outs[] | select(builtin)] | length) == 1 then ("built-in screen" | tr)
    elif $d == "" then $n
    else [outs[] | select(named == $d) | .name] as $alike | if ($alike | length) < 2 then $d else $d + " (" + ($alike | index($n) + 1 | tostring) + ")" end end;
'
SCREEN_PAGE_JQ='
def tr: ($T[0][.] // .);
def trf($a): tr | sub("%s"; $a);
def outs: ($screens[0] // []) | if type == "array" then . else [] end
    | map(select(type == "object" and (.name | type) == "string" and (.name | test("^[A-Za-z0-9_.:-]{1,80}$"))));
'"$SCREEN_CALLED_JQ"'
def id: [.make, .model, .serial] | map(if type != "string" or . == "" then "Unknown" else . end) | join(" ");
def is_main: $main != "" and ($main == .name or $main == id);
def on: .active == true;
def sent: "\(.width)x\(.height)" + (if (.refresh // 0) > 0 then "@\(.refresh / 1000)Hz" else "" end);
def said: "\(.width)x\(.height)" + (if (.refresh // 0) > 0 then " \(.refresh / 10 | round / 100) Hz" else "" end);
def turn: .transform // "normal";
def turned: turn as $t | if $t == "normal" then [] elif $t == "90" or $t == "270" then ["portrait" | tr] elif $t == "180" then ["upside down" | tr] else ["mirrored" | tr] end;
def row: {sign: "blank", tool: null, more: [], columns: [], children: null, group: null} + .;
def step($values; $now; $tool; $args; $key; $words):
    {values: $values, at: ($values | map(.sent) | index([$now])), set: {name: $tool, arguments: $args}, key: $key, words: $words}
    + {kind: (if $words == ["back", "next"] then "pick" else "amount" end)};   # the kind the dialog reads (rule B 6): a pick where the steps are back and next
def place($a): "spark-shell://display/rows/screen/" + $a;
def shows: ($mirror[.name] // null) as $m | [outs[] | select(.name == $m) | called as $c | ("shows %s" | trf($c))];
'
display_state() {   # -> "2 screens", "1 screen", nothing with no desktop
    wm_session || return 0
    _dsn=$(screens_json | jq -r 'if type == "array" then length else 0 end' 2>/dev/null) || _dsn=0
    case ${_dsn:-0} in 0|'') ;; 1) tl '1 screen'; echo ;; *) tl '%s screens' "$_dsn"; echo ;; esac
}
provide_display_rows() {   # -> the display section as the dialog shows it: the map and a row a screen, the brightness, then idle and lock (the screensaver theme's since v0.193)
    ROWS_READ=$TMP/once; read_once_end
    if wm_session; then screens_json; fi > "$TMP/display.screens" 2>/dev/null || :
    jq -e 'type == "array"' "$TMP/display.screens" >/dev/null 2>&1 || echo '[]' > "$TMP/display.screens"
    screen_pictures "$TMP/display.screens" > "$TMP/display.pictures" 2>/dev/null || :
    if wm_session; then _pdl=$(light_levels); else _pdl=$(light_get | jq -R 'select(test("^[0-9]+$")) | {"": tonumber}' 2>/dev/null); fi   # off the desktop, the backlight alone
    [ -n "$_pdl" ] || _pdl='{}'
    _pdm=$(screen_mirrors_json)
    _pdt='[]'; ! wm_session || _pdt=$(touch_json) || _pdt='[]'
    _pdo='[]'   # one screen: its own rows in place of the picture and its row (group five)
    if [ "$(jq -r '[.[] | select(.active != false)] | length' "$TMP/display.screens" 2>/dev/null)" = 1 ] && [ "$(jq -r 'length' "$TMP/display.screens")" = 1 ]; then
        _pdo=$(provide_screen_rows "$(jq -r '.[0].name' "$TMP/display.screens")" | jq -c '[.rows[] | select(.switch.turn_off.name != "display_off")]') || _pdo='[]'
    fi
    jq -cn --slurpfile T "$(lang_json)" --slurpfile screens "$TMP/display.screens" --rawfile pictures "$TMP/display.pictures" --arg main "$(screen_main || :)" --arg sep "$PANEL_SEP" \
        --argjson trial "$(trial_controls)" --argjson light "$_pdl" --argjson mirror "$_pdm" --argjson touch "$_pdt" --argjson one "$_pdo" --arg idle "${DISPLAY_IDLE:-10}" --arg lock "${DISPLAY_LOCK:-15}" "$SCREEN_PAGE_JQ"'
        def minutes($id; $text; $now; $tool): ($now | tonumber) as $n
            | (([5, 10, 15, 30, 60] + [$n | select(. > 0)] | unique) + [0]) as $v
            | {id: ("display:" + $id), text: $text, group: "idle and lock",
               row_kind: "amount", step: (step([$v[] | {shown: (if . == 0 then ("never" | tr) else (tostring as $t | "%s min" | trf($t)) end), sent: tostring}]; ($n | tostring); $tool; {}; "minutes"; ["sooner", "later"]) + {number: true})} | row;   # minutes is an integer: home sends a number
        ($pictures | split("\n") | map(select(. != "") | split("\t") | {(.[0]): .[1]}) | add // {}) as $pic
        | ([outs[] | select(on)] | sort_by(.rect.x, .rect.y)) as $on
        | ($on + ([outs[] | select(on | not)] | sort_by(.name))) as $all
        | {title: "display", state: (if ($all | length) == 0 then "" elif ($all | length) == 1 then ("1 screen" | tr) else ("%s screens" | trf($all | length | tostring)) end),
           rows: ((if ($all | length) == 0 then [] elif ($all | length) == 1 and ($one | length) > 0 then $one else
              [{id: "display:map", text: "screens", group: "screens", object: true, move: {name: "display_position", arguments: {}},
                screens: [$all[] | {name, text: called, x: (.rect.x // 0), y: (.rect.y // 0), w: (.rect.width // 0), h: (.rect.height // 0), on: on, main: is_main}
                                   + (if $pic[.name] then {picture: $pic[.name]} else {} end) + {children: place(.name)}]} | row]
              + (if ($on | length) > 1 then [{id: "display:main", text: "main screen", group: "screens", row_kind: "choice",   # a pick of the screens on, as default printer is (group five)
                  step: (step([$on[] | {shown: called, sent: .name}]; ([$on[] | select(is_main) | .name][0] // $on[0].name); "display_main"; {}; "screen"; ["back", "next"]) + {kind: "pick"})} | row] else [] end)
              + [$all[] | {id: ("display:screen:" + .name), text: called, sign: "opens", children: place(.name), group: "screens",
                  columns: [if on then (.current_mode | if . == null then empty else "\(.width)x\(.height)" end) else ("off" | tr) end]} | row] end)
            + (if $trial == null then [] else [{id:"display:trial",text:($trial.screen + " trial awaiting an answer or recovery"),group:"screens",
                tool:{name:"display_back",arguments:$trial,said:"back"},more:[{name:"display_keep",arguments:$trial,said:"keep"}]} | row] end)
            + [($on | if length > 0 then .[] | {name, text: called} else {name: "", text: "brightness"} end) | select($light[.name] != null) | $light[.name] as $n | ([range(5; 101; 5), $n] | unique) as $v
                | {id: ("display:brightness" + (if .name == "" then "" else ":" + .name end)), text: (if ($light | length) == 1 then "brightness" else .text end), group: (if ($light | length) == 1 then "" else "brightness" end),
                   row_kind: "amount", step: step([$v[] | {shown: "\(.)%", sent: tostring}]; ($n | tostring); "display_brightness"; (if .name == "" then {} else {screen: .name} end); "level"; ["dimmer", "brighter"])} | row]
            + [$touch[] | . as $d | {id: ("display:touch:" + .id), text: .name, group: "touch"}   # a touchscreen or pen: automatic, or the screen it is on; a step label of 12 bytes, so a long name goes by its port
                + (if (.ok | not) or .shared then {columns: [if .shared then "two share its id" else "an id sway cannot be told" end | tr], muted: true}
                   elif .screen != "auto" and ([$on[].name] | index([$d.screen])) == null then {columns: ["its screen is off or unplugged" | tr],
                     more: ([{name: "display_touch", arguments: {device: .id, screen: "auto"}, said: "automatic"}] + [$on[] | {name: "display_touch", arguments: {device: $d.id, screen: .name}, said: (called as $c | "on %s" | trf($c))}])}
                   else {row_kind: "choice", step: step([{shown: (if .auto == "*" then "all screens" else "automatic" end), sent: "auto"}] + [$on[] | .name as $p | {shown: (own as $d | called | if utf8bytelength <= 12 then . elif $d != "" and ($d | utf8bytelength) <= 12 and ([outs[] | select(own == $d)] | length) == 1 then $d else $p[0:12] end), sent: $p}];
                                    .screen; "display_touch"; {device: .id}; "screen"; ["back", "next"])} end) | row]
            + [minutes("idle"; "idle screen"; $idle; "display_idle"),
               minutes("lock"; "screen lock"; $lock; "display_lock")])}
        | .short = [.rows[].id]' && _pdr=0 || _pdr=$?
    read_once_end; ROWS_READ=''
    return "$_pdr"
}
provide_screen_rows() {   # provide_screen_rows NAME -> one screen's settings as rows; false for no screen of that name
    screen_port_ok "$1" || return 1
    screens_json > "$TMP/display.screens" 2>/dev/null || :
    _psm=''; ! command -v wl-mirror >/dev/null 2>&1 || _psm=1
    jq -cen --slurpfile T "$(lang_json)" --arg n "$1" --slurpfile screens "$TMP/display.screens" --arg main "$(screen_main || :)" --argjson mirror "$(screen_mirrors_json)" --arg canmirror "$_psm" "$SCREEN_PAGE_JQ"'
        def side($a; $b): if $a.x + $a.width <= $b.x then "left-of" elif $b.x + $b.width <= $a.x then "right-of"
            elif $a.y + $a.height <= $b.y then "above" elif $b.y + $b.height <= $a.y then "below"
            else ($b.x + $b.width / 2 - $a.x - $a.width / 2) as $dx | ($b.y + $b.height / 2 - $a.y - $a.height / 2) as $dy   # one over the other: the way their middles lie
                | if ([$dx, -$dx] | max) >= ([$dy, -$dy] | max) then (if $dx >= 0 then "left-of" else "right-of" end) elif $dy > 0 then "above" else "below" end end;
        outs as $all | ([$all[] | select(.name == $n)][0] | select(. != null)) as $s | ("display:" + $n + ":") as $id
        | ([$all[] | select(on)] | length) as $lit | ($s | on) as $live
        | ($s.current_mode | if . == null then "" else said end) as $res
        | (if $live then [
             ({id: ($id + "resolution"), text: "resolution", columns: [$s.current_mode | select(. != null) | "\(.width)x\(.height)"]}
                + (if ($s.modes // [] | length) > 0 then
                     (($s.current_mode // {}) as $cm   # its sizes come with it, as the modes page lists them, so its pane holds them (group five)
                        | ([$s.modes[] | select((.width | type) == "number" and (.height | type) == "number")] | group_by([.width, .height])
                           | map(([.[] | select(((.refresh // 0) - ($cm.refresh // 0)) | fabs < 10)][0] // max_by(.refresh // 0)) | {size: "\(.width)x\(.height)", sent: sent, area: [(.width * .height), .width]})
                           | sort_by(.area) | reverse) as $sizes
                        | ([$sizes[] | select(.size == "\($cm.width)x\($cm.height)") | .sent][0]) as $now
                        | if ($sizes | length) < 2 then {muted: true, row_kind: "fact"}   # one size: a fact, no list of one (group five)
                          elif $now == null then {sign: "opens", choice: true, row_kind: "choice", children: (place($n) + "/modes")}
                          else {sign: "opens", choice: true, row_kind: "choice", children: (place($n) + "/modes"), step: (step([$sizes[] | {shown: .size, sent}]; $now; "display_mode"; {screen: $n}; "mode"; ["back", "next"]) + {kind: "pick"})} end)
                   else {muted: true} end) | row),
             ($s.current_mode | select(. != null and (.refresh // 0) > 0) | . as $cm | sent as $now   # the rates of the size in use, two a hundredth of a Hz apart one
                | ([$s.modes // [] | .[] | select(.width == $cm.width and .height == $cm.height and (.refresh // 0) > 0) | {hz: (.refresh / 10 | round / 100), sent: sent}]
                   | group_by(.hz) | map((map(select(.sent == $now)) + .)[0]) | sort_by(.hz)) as $rates
                | {id: ($id + "refresh"), text: "refresh rate"}
                  + (if ($rates | length) > 1 and ($rates | map(.sent) | index([$now])) != null then {row_kind: "amount", step: step([$rates[] | {shown: "\(.hz) Hz", sent}]; $now; "display_mode"; {screen: $n}; "mode"; ["slower", "faster"])}
                     else {columns: ["\($cm.refresh / 10 | round / 100) Hz"], muted: true, row_kind: "fact"} end) | row),   # one rate: a fact
             ((($s.scale // 1) * 10000 | round / 10000) as $c | [0.75, 1, 1.25, 1.5, 2] as $usual
                | ([$usual[] | select(([. - $c, $c - .] | max) < 0.005)][0] // $c) as $c   # the compositor rounds a scale to a 120th
                | {id: ($id + "scale"), text: "scale",
                   row_kind: "amount", step: step([$usual + [$c] | unique[] | {shown: "\(. * 100 | round)%", sent: tostring}]; ($c | tostring); "display_scale"; {screen: $n}; "scale"; ["smaller", "larger"])} | row),
             ($s | turn as $t | [{shown: "left", sent: "270"}, {shown: "upright", sent: "normal"}, {shown: "right", sent: "90"}, {shown: "upside down", sent: "180"}] as $v   # sway turns the picture clockwise: 90 is a quarter to the right. Each turn beside the one it is reached from: a step shows the screen so, and keeps what it passes
                | {id: ($id + "orientation"), text: "orientation"}
                  + (if ($v | map(.sent) | index([$t])) == null then {columns: ["mirrored" | tr], muted: true}   # the tool makes no mirrored one to go back to
                     else {row_kind: "choice", step: (step($v; $t; "display_transform"; {screen: $n}; "transform"; ["turn left", "turn right"]) + {kind: "pick"})} end) | row)]
             + [if $s.features.adaptive_sync == true then {id: ($id + "vrr"), text: "variable refresh rate", row_kind: "switch", switch: {on: ($s.adaptive_sync_status == "enabled"),
                   turn_on: {name: "display_vrr", arguments: {screen: $n, state: "on"}}, turn_off: {name: "display_vrr", arguments: {screen: $n, state: "off"}}}} | row else empty end]
             + [if $s.features.hdr == true then {id: ($id + "hdr"), text: "HDR", row_kind: "switch", switch: {on: ($s.hdr == true),
                   turn_on: {name: "display_hdr", arguments: {screen: $n, state: "on"}}, turn_off: {name: "display_hdr", arguments: {screen: $n, state: "off"}}}} | row else empty end]
             + [$all[] | select(on and .name != $n) | .name as $o | called as $c   # the rows about another screen under its name (group five)
                | ({id: ($id + "beside:" + $o), text: "this screen", group: $c,
                   row_kind: "choice", step: step([{shown: "left of it", sent: "left-of"}, {shown: "right of it", sent: "right-of"}, {shown: "above it", sent: "above"}, {shown: "below it", sent: "below"}];
                              side($s.rect; .rect); "display_place"; {screen: $n, other: $o}; "side"; ["back", "next"])} | row),
                  (select($canmirror != "" and $mirror[$o] == null)   # a screen that shows another is shown by none
                   | {id: ($id + "mirror:" + $o), text: "mirror", group: $c, row_kind: "switch", switch: {on: ($mirror[$n] == $o),
                      turn_on: {name: "display_mirror", arguments: {screen: $n, source: $o}}, turn_off: {name: "display_mirror", arguments: {screen: $n, source: "none"}}}} | row)]
           else [] end) as $rows
        | {title: ($s | called), state: (if $live then $res else "off" end),
           rows: ($rows + (if $live and $lit == 1 then [] else
                    [{id: ($id + "on"), text: "use this screen", group: (if $live then "" else null end), row_kind: "switch", switch: {on: $live, turn_on: {name: "display_on", arguments: {screen: $n}}, turn_off: {name: "display_off", arguments: {screen: $n}}}} | row] end))}
        | .short = [.rows[].id]'
}
provide_screen_modes() {   # provide_screen_modes NAME -> the resolutions it offers as rows, the largest first, the one in use checked
    screen_port_ok "$1" || return 1
    screens_json > "$TMP/display.screens" 2>/dev/null || :
    jq -cen --slurpfile T "$(lang_json)" --arg n "$1" --slurpfile screens "$TMP/display.screens" --arg main '' --argjson mirror '{}' "$SCREEN_PAGE_JQ"'
        ([outs[] | select(.name == $n)][0] | select(. != null)) as $s | ($s.current_mode // {}) as $cm
        | ([$s.modes // [] | .[] | select((.width | type) == "number" and (.height | type) == "number")] | group_by([.width, .height])
           | map(([.[] | select(((.refresh // 0) - ($cm.refresh // 0)) | fabs < 10)][0] // max_by(.refresh // 0)) | {size: "\(.width)x\(.height)", sent: sent, area: [(.width * .height), .width]})
           | sort_by(.area) | reverse) as $sizes   # a size at the rate in use where it has it, else its fastest
        | {title: "resolution", state: ($s | called),
           rows: [$sizes[] | (.size == "\($cm.width)x\($cm.height)") as $at | {id: ("display:" + $n + ":mode:" + .size), text: .size, sign: (if $at then "check" else "blank" end), back: true,
               tool: (if $at then null else {name: "display_mode", arguments: {screen: $n, mode: .sent}} end)} | row]}
        | .short = [.rows[].id]'
}

# the map's pictures: what each screen shows, small, kept by the picture and its time. Made apart: a page never waits for one
screen_pictures() {   # screen_pictures OUTPUTS-FILE -> NAME<tab>PNG for each screen whose picture is made; the missing are made in the background
    [ "$OS" != Darwin ] && wall_there || return 0
    _spt=''; ! art_wall_theirs || _spt=1   # a picture of yours: on every screen as you set it
    _spd=$THUMB_DIR/screens; : > "$TMP/pictures.make"
    art_screens "$1" 2>/dev/null | while IFS="$TAB" read -r _spn _ _ _ _sps _spr _spx _spm; do
        screen_port_ok "$_spn" || continue
        _spf=''; [ -n "$_spt" ] || [ "$_spr" = landscape ] || _spf=$(art_screen_file "$_spx" "$_spm" "$_sps") || _spf=''
        [ -n "$_spf" ] || _spf=$(wall_path)
        [ -f "$_spf" ] || continue
        _spw=${_sps%x*}; _sph=${_sps#*x}
        case $_spw$_sph in ''|*[!0-9]*) continue ;; esac
        [ "$_spw" -gt 0 ] && [ "$_sph" -gt 0 ] || continue
        if [ "$_spw" -ge "$_sph" ]; then _spz=360x$((360 * _sph / _spw)); else _spz=$((360 * _spw / _sph))x360; fi
        case $_spz in 0x*|*x0) continue ;; esac
        _spo=$_spd/$({ printf '%s %s ' "$_spf" "$_spz"; stat -c '%Y %s' "$_spf" 2>/dev/null || stat -f '%m %z' "$_spf" 2>/dev/null; } | cksum | tr ' ' '-').png
        if [ -s "$_spo" ]; then printf '%s\t%s\n' "$_spn" "$_spo"
        else printf '%s\t%s\t%s\n' "$_spf" "$_spz" "$_spo" >> "$TMP/pictures.make"; fi
    done
    [ ! -s "$TMP/pictures.make" ] || { mkdir_state "$_spd" && screen_pictures_make "$_spd" "$(cat "$TMP/pictures.make")"; }
}
screen_pictures_make() {   # screen_pictures_make DIR "PICTURE<tab>WxH<tab>PNG..." -- apart, one maker at a time; a provider's host reads the rows again once they are made
    [ -z "$(find "$1/.making" -mmin +1 2>/dev/null)" ] || lock_drop "$1/.making"   # a maker that died left its lock
    _spi=/dev/null; [ ! -p "$TMP/in" ] || _spi=$TMP/in
    ( lock_take "$1/.making" || exit 0
      _spq=$TMP/in; TMP=$(mktemp -d) || { lock_drop "$1/.making"; exit 0; }   # the read's TMP is gone before the pictures are made
      trap 'lock_drop "$1/.making"; rm -rf "$TMP"' EXIT; trap 'exit 143' INT TERM HUP
      find "$1" -type f -name '*.png' -mtime +30 -exec rm -f {} + || :
      printf '%s\n' "$2" | while IFS="$TAB" read -r _spf _spz _spo; do [ -s "$_spo" ] || screen_picture "$_spf" "$_spz" "$_spo" || :; done
      [ ! -p "$_spq" ] || fifo_put poke
    ) >/dev/null 2>&1 </dev/null 3>&- 4<&- 5>"$_spi" &
}
screen_picture() {   # screen_picture PICTURE WxH OUT -- the picture as a screen of that shape shows it, filled, a small PNG; whole or not there
    _sqt=$(mktemp "${3%/*}/.picture.XXXXXX") || return 1
    _sqs=1; case $1 in *.[jJ][pP][gG]|*.[jJ][pP][eE][gG]|*.[pP][nN][gG]) ;; *) _sqs='' ;; esac
    if [ -n "$_sqs" ] && [ -z "${SPARK_SHELL_NO_SVG:-}" ] && pic_magic "$1" && command -v rsvg-convert >/dev/null 2>&1 && command -v base64 >/dev/null 2>&1; then
        { printf '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="%s" height="%s"><image width="%s" height="%s" preserveAspectRatio="xMidYMid slice" xlink:href="data:%s;base64,' "${2%x*}" "${2#*x}" "${2%x*}" "${2#*x}" "$(art_mime "$1")"
          base64 < "$1" | tr -d '\n'; printf '"/></svg>\n'; } > "$TMP/screen.svg" && files_tool rsvg-convert -w "${2%x*}" -h "${2#*x}" -o "$_sqt" "$TMP/screen.svg" 2>/dev/null
    else pic_png "$1" "$_sqt" 360; fi && [ -s "$_sqt" ] && mv "$_sqt" "$3" || { rm -f "$_sqt"; return 1; }
}

screens_json() { read_once outputs screens_json_now; }   # asked once a rows read
screens_json_now() { wm_outputs || echo '[]'; }
screen_rows() { read_once screens screen_rows_now; }   # -> NAME<tab>ID<tab>ON<tab>MODE<tab>SCALE<tab>X<tab>Y<tab>W<tab>H<tab>MODEL<tab>TRANSFORM<tab>VRR<tab>HDR per screen (W, H: its place in layout pixels; TRANSFORM normal, 90, 180 or 270; VRR, HDR on, off, or nothing where the screen has none)
screen_rows_now() {
    screens_json | jq -r 'def can($f; $on): if .features[$f] == true then (if $on then "on" else "off" end) else "" end;
        .[] | [.name, ([.make, .model, .serial] | map(if . == null or . == "" then "Unknown" else . end) | join(" ")), (if .active then "on" else "off" end),
        (if .current_mode then "\(.current_mode.width)x\(.current_mode.height)" + (if (.current_mode.refresh // 0) > 0 then "@\(.current_mode.refresh / 1000)Hz" else "" end) else "" end), ((.scale // 1) * 10000 | round / 10000 | tostring), (.rect.x | tostring), (.rect.y | tostring), (.rect.width | tostring), (.rect.height | tostring), (.model // ""), (.transform // "normal"),
        can("adaptive_sync"; .adaptive_sync_status == "enabled"), can("hdr"; .hdr == true)] | @tsv' 2>/dev/null || :
}
screen_find() {   # prefer an exact port; a descriptive reference must identify exactly one screen
    screen_rows | awk -F '\t' -v n="$(panel_lower "$1")" '
        tolower($1) == n {exact=$0; ne++}
        n != "" && index(tolower($2),n) > 0 {candidate=$0; nc++}
        END {if (ne == 1) print exact; else if (ne == 0 && nc == 1) print candidate; else exit 1}'
}
screen_is_port() { screen_rows | awk -F '\t' -v n="$1" '$1 == n { f = 1 } END { exit !f }'; }   # screen_is_port NAME -> 0 for a connected screen's exact port
screen_target_sum() { printf '%s\n' "$1" | cut -f1,2 | cksum; }   # raw identity, even when compositor commands must use its port
screen_id_refused() {   # screen_id_refused PORT -> the id that port's screen has, where it is refused: a line by it, from before, would win over the port's at the next login
    _sir=$(screen_rows | awk -F '\t' -v n="$1" '$1 == n { print $2; exit }')
    [ -z "$_sir" ] || screen_id_ok "$_sir" || printf '%s' "$_sir"
}
screen_config_sum() { if [ -e "$SCREENS_CONF" ]; then cksum < "$SCREENS_CONF"; else printf missing; fi; }
screen_config_read() {   # retain an immutable input and refuse an unreadable or changing original
    _screen_config_before=$(screen_config_sum) || return 1
    if [ -e "$SCREENS_CONF" ]; then cat "$SCREENS_CONF" > "$TMP/screens.source" || return 1
    else : > "$TMP/screens.source" || return 1; fi
    [ "$(screen_config_sum)" = "$_screen_config_before" ]
}
screen_config_commit() {
    [ "$(screen_config_sum)" = "$_screen_config_before" ] || { echo "$(tl 'display configuration changed during apply; those changes are preserved')"; return 1; }
    _screen_config_next=$(cksum < "$TMP/screens.next") || return 1
    write_whole "$SCREENS_CONF" cat "$TMP/screens.next" || return 1
    [ "$(screen_config_sum)" = "$_screen_config_next" ] || { echo "$(tl 'display configuration could not be confirmed')"; return 1; }
}
# screens.conf, its one writer: an edit a line, REF US WORDS, puts REF's line of that kind in place of the one before (enable and
# disable one kind; mirror SOURCE a comment, mirror none none); main US REF names the main screen; ID US touch REF|auto puts a
# touchscreen or pen on a screen, or back to sway's own choice. The rest is kept
screen_conf_save() {   # screen_conf_save EDITS-FILE -- all of them in one write, or none
    mkdir -p "$CONFIG_DIR" || return 1
    locked "$SCREENS_CONF.lock" screens 5 screen_conf_save_locked "$1"
}
screen_conf_save_locked() {
    screen_config_read || return 1
    grep -v -e '^# rendered' -e '^# beside "' "$TMP/screens.source" > "$TMP/screens" || :   # beside: the places of before v0.179, which the arrangement replaced
    : > "$TMP/screens.add"
    while IFS="$US" read -r _scr _scw; do
        if [ "$_scr" = main ]; then
            screen_id_ok "$_scw" || continue
            grep -v -e "^$SCREEN_MAIN_MARK" "$TMP/screens" | wm_main_screen_strip > "$TMP/screens.drop" || :
            { printf '%s\n' "$SCREEN_MAIN_MARK"; wm_main_screen_lines "$_scw"; } >> "$TMP/screens.add" || return 1
        elif [ "${_scw%% *}" = touch ]; then   # touch REF|auto: a touchscreen or pen, by its id, on that screen; auto, sway's own choice
            touch_id_ok "$_scr" || continue
            _sct=${_scw#touch }; case $_sct in auto) _sct='' ;; *) screen_id_ok "$_sct" || return 1; _sct="input \"$_scr\" map_to_output \"$_sct\"" ;; esac
            touch_conf "$_scr" "$_sct" < "$TMP/screens" > "$TMP/screens.drop" || return 1   # in place of its line before, so a change and its undo leave the file as it was
        elif [ "${_scw%% *}" = layout ]; then   # layout KEY X Y: this screen's place in that set's layout
            screen_id_ok "$_scr" && printf '%s\n' "$_scw" | grep -qE '^layout [0-9]{1,10} -?[0-9]{1,5} -?[0-9]{1,5}$' || continue
            _scl=${_scw#layout }; _scl="# layout ${_scl%% *} \"$_scr\" "
            awk -v p="$_scl" 'index($0, p) != 1' "$TMP/screens" > "$TMP/screens.drop" || return 1
            printf '%s%s\n' "$_scl" "${_scw#layout * }" >> "$TMP/screens.add"
        else
            screen_id_ok "$_scr" || continue
            _sck=${_scw%% *}; case $_sck in enable|disable) _sck='enable disable' ;; esac
            _sco=$(screen_id_refused "$_scr")   # a line by its refused id, from before, would win over the port's
            screen_conf_drop "$_scr" "$_sck" < "$TMP/screens" | screen_conf_drop "${_sco:-$_scr}" "$_sck" > "$TMP/screens.drop" || return 1
            case $_scw in
                'mirror none') ;;
                mirror\ *) screen_id_ok "${_scw#mirror }" || return 1; printf '# mirror "%s" "%s"\n' "$_scr" "${_scw#mirror }" >> "$TMP/screens.add" ;;
                *) printf 'output "%s" %s\n' "$_scr" "$_scw" >> "$TMP/screens.add" ;;
            esac
        fi
        mv "$TMP/screens.drop" "$TMP/screens" || return 1
    done < "$1"
    { echo '# rendered by spark-shell: the screens, as spark-shell desktop screen set them'; grep . "$TMP/screens" || :; cat "$TMP/screens.add"; } | screen_layouts_kept > "$TMP/screens.next" || return 1
    screen_config_commit
}
screen_layouts_kept() {   # < LINES -> the lines less the layouts of all but the 8 sets of screens used last
    awk '{ l[NR] = $0; if ($1 == "#" && $2 == "layout") last[$3] = NR }
        END { for (k in last) { n = 0; for (j in last) if (last[j] > last[k]) n++; keep[k] = n < 8 }
              for (i = 1; i <= NR; i++) { split(l[i], f, " "); if (f[1] == "#" && f[2] == "layout" && !keep[f[3]]) continue; print l[i] } }'
}
screen_conf_drop() {   # screen_conf_drop REF KINDS < LINES -> the lines less REF's of those kinds
    awk -v r="$1" -v k="$2" 'BEGIN { n = split(k, ks, " ") }
        { for (i = 1; i <= n; i++) { p = (ks[i] == "mirror") ? "# mirror \"" r "\"" : "output \"" r "\" " ks[i]; if ($0 == p || index($0, p " ") == 1) next } print }'
}
SCREEN_MAIN_MARK='# the main screen (#135): workspace 1 and the focus at the start'
screen_main() { [ -f "$SCREENS_CONF" ] && wm_main_screen_of "$SCREENS_CONF"; }   # -> the main screen's id, as screens.conf names it; nothing when none is set (sway's order decides)
screen_mirror_of() {   # screen_mirror_of PORT -> the port of the screen PORT shows, from screens.conf; nothing for none or one not on
    screen_mirrors_now | awk -F '\t' -v n="$1" '$1 == n { print $2; exit }'
}
screen_mirrors_json() { screen_mirrors_now | jq -Rn '[inputs | split("\t") | {(.[0]): .[1]}] | add // {}'; }   # -> {TARGET: SOURCE}
screen_mirrors_now() {   # -> TARGET<tab>SOURCE, the ports of each mirror screens.conf names whose two screens are on
    [ -f "$SCREENS_CONF" ] || return 0
    screen_rows | awk -F '\t' -v OFS='\t' '$3 == "on" { print $1, $2 }' > "$TMP/mirror.on"
    sed -n 's/^# mirror "\([^"]*\)" "\([^"]*\)"$/\1\t\2/p' "$SCREENS_CONF" | while IFS="$TAB" read -r _smt _sms; do
        _smt=$(awk -F '\t' -v r="$_smt" '$1 == r || $2 == r { print $1; exit }' "$TMP/mirror.on"); _sms=$(awk -F '\t' -v r="$_sms" '$1 == r || $2 == r { print $1; exit }' "$TMP/mirror.on")
        [ -n "$_smt" ] && [ -n "$_sms" ] && [ "$_smt" != "$_sms" ] && printf '%s\t%s\n' "$_smt" "$_sms" || :
    done
}

# the arrangement: the places screens.conf keeps are what the person set, the screens' sizes what they are now. From both
# the screens on are placed edge to edge, none over another, no gap a pointer cannot cross, the top left at 0,0 (X11 takes
# no click left of or above it, #171). A screen off or unplugged leaves no hole; back, it finds its place again
SCREEN_ARRANGE_JQ='
def ov($a; $al; $b; $bl): $a < $b + $bl and $b < $a + $al;
def touch($a; $b): (($a.x + $a.w == $b.x or $b.x + $b.w == $a.x) and ov($a.y; $a.h; $b.y; $b.h))
    or (($a.y + $a.h == $b.y or $b.y + $b.h == $a.y) and ov($a.x; $a.w; $b.x; $b.w));
def leftward: reduce .[] as $s ([]; . as $p | . + [$s | .x = ([$p[] | select(ov(.y; .h; $s.y; $s.h)) | .x + .w] | max // $s.x)]);   # from the left, each against the ones before it in its rows: no gap, none over another; one alone in its rows keeps its x (a laptop centered below)
def left: (map(.x) | min) as $m | map(.x -= $m);
def closed($k; $l): sort_by(.[$k]) | reduce .[] as $s ({end: null, by: 0, out: []};   # a band no screen covers taken out, the first at 0
    (if .end == null then .by = $s[$k] elif $s[$k] > .end then .by += $s[$k] - .end else . end)
    | .end = ([.end // ($s[$k] + $s[$l]), $s[$k] + $s[$l]] | max) | .by as $d | .out += [$s | .[$k] -= $d]) | .out;
def whole: . as $all | length < 2 or (([.[0]] | until(. as $in | [$all[] | select(. as $s | ($in | index([$s])) == null and any($in[]; touch(.; $s)))] | length == 0;
    . as $in | . + [$all[] | select(. as $s | ($in | index([$s])) == null and any($in[]; touch(.; $s)))])) | length) == ($all | length);
def row: sort_by(.x, .y) | reduce .[] as $s ({at: 0, out: []}; .at as $a | .out += [$s | .x = $a | .y = 0] | .at += $s.w) | .out;   # touching at a corner alone: in a row
($refs | split("\n") | map(select(. != "") | split("\t") | {(.[0]): .[1]}) | add // {}) as $ref
| ([$conf | split("\n")[] | capture("^output \"(?<r>[^\"]+)\" position (?<x>-?[0-9]+) (?<y>-?[0-9]+)$")? | {(.r): [(.x | tonumber), (.y | tonumber)]}] | add // {}) as $saved
| ([$conf | split("\n")[] | select(startswith("# layout " + $key + " ")) | capture("^# layout [0-9]+ \"(?<r>[^\"]+)\" (?<x>-?[0-9]+) (?<y>-?[0-9]+)$")? | {(.r): [(.x | tonumber), (.y | tonumber)]}] | add // {}) as $layout
| [.[] | select(.active == true and $ref[.name] != null and (.rect.width // 0) > 0 and (.rect.height // 0) > 0)
    | {name, ref: $ref[.name], now: [.rect.x, .rect.y], w: .rect.width, h: .rect.height, first: (.name == $first)}
    | (if .first and $x != "" then [($x | tonumber), ($y | tonumber)] else ($layout[.ref] // $saved[.ref] // .now) end) as $at | .x = $at[0] | .y = $at[1]]
| sort_by(.x, .y, (if .first then 0 else 1 end), .name) | leftward | left | closed("y"; "h") | if whole then . else row end
| .[] | [.name, .ref, .x, .y, (if [.x, .y] == .now then "kept" else "moved" end)] | @tsv
'
screen_arrange() {   # screen_arrange [PORT [X Y]] -- the screens on arranged, PORT first where two want one place (X Y the place it is given); sent and read back. $TMP/arranged: each one's position line, an edit for screen_conf_save
    read_once_end; rm -f "$TMP/arranged"
    screens_json > "$TMP/arrange.outputs" || return 1
    screen_on_refs > "$TMP/arrange.refs"; _sak=$(screen_set_key < "$TMP/arrange.refs")
    if [ -f "$SCREENS_CONF" ]; then cat "$SCREENS_CONF"; fi > "$TMP/arrange.conf"
    jq -r --rawfile refs "$TMP/arrange.refs" --rawfile conf "$TMP/arrange.conf" --arg key "$_sak" --arg first "${1:-}" --arg x "${2:-}" --arg y "${3:-}" "$SCREEN_ARRANGE_JQ" "$TMP/arrange.outputs" > "$TMP/arrange" || return 1
    # one moved, each is told its place: sway puts a screen it was never told a place for after the others at each change
    if grep -q 'moved$' "$TMP/arrange"; then
        while IFS="$TAB" read -r _san _sar _sax _say _; do screen_send "$_sar" "$_san" "position $_sax $_say" || return 1; done < "$TMP/arrange"
    fi
    read_once_end
    screen_rows > "$TMP/arrange.now"
    awk -F '\t' 'NR == FNR { at[$1] = $6 " " $7; next } at[$1] != $3 " " $4 { bad = 1 } END { exit bad }' "$TMP/arrange.now" "$TMP/arrange" || return 1
    awk -F '\t' -v us="$US" -v k="$_sak" '{ print $2 us "position " $3 " " $4; print $2 us "layout " k " " $3 " " $4 }' "$TMP/arrange" > "$TMP/arranged"
}
screen_on_refs() {   # -> PORT<tab>REF<tab>X<tab>Y for each screen on that has a name the compositor can be told
    screen_rows | while IFS="$TAB" read -r _sor _soi _soo _ _ _sox _soy _; do
        [ "$_soo" = on ] || continue
        _sof=$(screen_ref "$_soi" "$_sor") && printf '%s\t%s\t%s\t%s\n' "$_sor" "$_sof" "$_sox" "$_soy" || :
    done
}
screen_set_key() { cut -f2 | sort | cksum | cut -d' ' -f1; }   # < screen_on_refs -> the number its set of screens goes by: a layout each set
screen_settle() { display_locked screen_settle_now; }   # the screens as their settings want them, at the start and at each change of theirs: sent, never written
screen_settle_now() {
    read_once_end
    _ssf=$(screens_json | jq -r -f "$REPO/template/login/recover.jq" 2>/dev/null) || _ssf=''
    if [ -n "$_ssf" ]; then
        wm_output "$_ssf" enable >/dev/null 2>&1 || :
        read_once_end
    fi
    ! screen_conf_adopt || login_screens_follow || :
    screen_arrange >/dev/null 2>&1 || :
    screen_mirrors || :
    light_ddc_forget || :
}
screen_conf_adopt() {   # the places the screens on have now, kept before a change moves them: as this set's layout where it has none, and as a screen's place where it has none. 0 when one was written
    { [ ! -f "$SCREENS_CONF" ] || cat "$SCREENS_CONF"; } > "$TMP/adopt.conf"
    screen_on_refs > "$TMP/adopt.refs"; _sak=$(screen_set_key < "$TMP/adopt.refs")
    grep -q "^# layout $_sak " "$TMP/adopt.conf" && _sal='' || _sal=$_sak
    while IFS="$TAB" read -r _ _sar _sax _say; do
        grep -qF "output \"$_sar\" position " "$TMP/adopt.conf" || printf '%s\n' "$_sar${US}position $_sax $_say"
        [ -z "$_sal" ] || printf '%s\n' "$_sar${US}layout $_sal $_sax $_say"
    done < "$TMP/adopt.refs" > "$TMP/adopt"
    [ -s "$TMP/adopt" ] && screen_conf_save "$TMP/adopt" >/dev/null
}
screen_session_file() {   # screen_session_file NAME -> NAME's file of this session in the runtime folder; false with none
    [ -n "${XDG_RUNTIME_DIR:-}" ] || return 1
    eval "_ssn=\${$(wm_env_name):-}"
    printf '%s/spark-shell/%s.%s' "$XDG_RUNTIME_DIR" "$1" "$(printf '%s' "$_ssn" | cksum | cut -d' ' -f1)"
}
screen_watch() {   # one a session, from the compositor's config: the screens settled at the start and at each change of theirs (a screen plugged, unplugged, turned)
    _swf=$(screen_session_file screens) || { screen_settle; return; }
    ( umask 077; mkdir -p "${_swf%/*}" ) 2>/dev/null || return 1
    case $(lock_state "$_swf") in held|blank) return 0 ;; gone) lock_drop "$_swf" ;; esac   # a reload starts another: the first stays
    lock_make "$_swf" "$$" || return 0
    trap 'lock_drop "$_swf"; screen_mirrors_stop; core_stop_call; rm -rf "$TMP"' EXIT; trap 'exit 143' TERM INT HUP
    screen_settle; kb_restore
    wm_events '["output","input"]' | while IFS= read -r _swe; do
        if wm_event_input "$_swe"; then input_event "$_swe"; else devices_seen; screen_settle; fi
    done
}

# mirroring: a screen shows another's picture through wl-mirror, full screen on it; screens.conf keeps the pair, the
# watcher starts and ends wl-mirror as the two come and go
screen_mirrors() {   # each mirror screens.conf names running where its two screens are on, every other ended
    command -v wl-mirror >/dev/null 2>&1 || return 0
    _smd=$(screen_session_file mirror) || return 0   # its lock a screen: .PORT
    screen_mirrors_now > "$TMP/mirrors"
    for _smf in "$_smd".*; do
        [ -e "$_smf" ] || continue
        _smp=${_smf#"$_smd."}; _sms=$(sed -n 3p "$_smf" 2>/dev/null)
        awk -F '\t' -v t="$_smp" -v s="$_sms" '$1 == t && $2 == s { found = 1 } END { exit !found }' "$TMP/mirrors" && [ "$(lock_state "$_smf")" = held ] || screen_mirror_end "$_smf"
    done
    while IFS="$TAB" read -r _smt _sms; do
        _smf=$_smd.$_smt; [ ! -e "$_smf" ] || continue
        ( umask 077; mkdir -p "${_smf%/*}" ) 2>/dev/null || return 1
        apart wl-mirror --fullscreen-output "$_smt" "$_sms" </dev/null >/dev/null 2>&1 &
        lock_make "$_smf" "$!" && printf '%s\n' "$_sms" >> "$_smf" || kill "$!" 2>/dev/null || :
    done < "$TMP/mirrors"
}
screen_mirror_seen() {   # screen_mirror_seen TARGET [SOURCE] -- a moment on, wl-mirror runs on TARGET showing SOURCE; with no SOURCE, none runs there
    _smd=$(screen_session_file mirror) || return 1
    [ -n "${2:-}" ] || { [ "$(lock_state "$_smd.$1")" != held ]; return; }
    sleep 0.5   # one that cannot show it ends at once
    [ "$(lock_state "$_smd.$1")" = held ] && [ "$(sed -n 3p "$_smd.$1" 2>/dev/null)" = "$2" ]
}
screen_mirror_end() {   # screen_mirror_end LOCK -- its wl-mirror ended, by its pid and when it began, and the lock gone
    [ "$(lock_state "$1")" != held ] || kill "$(sed -n 1p "$1")" 2>/dev/null || :
    lock_drop "$1"
}
screen_mirrors_stop() { _smd=$(screen_session_file mirror) || return 0; for _smf in "$_smd".*; do [ ! -e "$_smf" ] || screen_mirror_end "$_smf"; done; }

screen_confirm() {   # PORT COMMAND -- native readback of the field we changed
    _scr=$(screen_find "$1")
    [ -n "$_scr" ] || return 1
    case ${2%% *} in
        scale|mode|transform) trial_in_use "$_scr" "${2%% *}" "${2#* }" ;;
        enable) [ "$(printf '%s' "$_scr" | cut -f3)" = on ] ;;
        disable) [ "$(printf '%s' "$_scr" | cut -f3)" = off ] ;;
        adaptive_sync) [ "$(printf '%s' "$_scr" | cut -f12)" = "${2#* }" ] ;;
        hdr) [ "$(printf '%s' "$_scr" | cut -f13)" = "${2#* }" ] ;;
        position) printf '%s\n' "$_scr" | awk -F '\t' -v xy="${2#* }" 'BEGIN {split(xy,a," ")} {exit !($6 == a[1]+0 && $7 == a[2]+0)}' ;;
        *) return 1 ;;
    esac
}

screen_guard() {   # conservative compare-and-restore guard: native state and the persisted display settings
    read_once_end
    screen_rows > "$TMP/screen.guard" && [ -s "$TMP/screen.guard" ] || return 1
    [ ! -e "$SCREENS_CONF" ] || cat "$SCREENS_CONF" >> "$TMP/screen.guard" || return 1
    cksum < "$TMP/screen.guard"
}
screen_before_command() {   # KIND ROW -> a native inverse of the single primary field
    case $1 in
        scale) printf 'scale %s' "$(printf '%s' "$2" | cut -f5)" ;;
        mode) printf 'mode %s' "$(printf '%s' "$2" | cut -f4)" ;;
        transform) printf 'transform %s' "$(printf '%s' "$2" | cut -f11)" ;;
        position|left-of|right-of|above|below) printf 'position %s' "$(printf '%s' "$2" | cut -f6,7 | tr '\t' ' ')" ;;
        on|off) if [ "$(printf '%s' "$2" | cut -f3)" = on ]; then printf enable; else printf disable; fi ;;
        vrr) printf 'vrr %s' "$(printf '%s' "$2" | cut -f12)" ;;
        hdr) printf 'hdr %s' "$(printf '%s' "$2" | cut -f13)" ;;
        mirror) _sbm=$(screen_mirror_of "$(printf '%s' "$2" | cut -f1)"); printf 'mirror %s' "${_sbm:-none}" ;;
        *) return 1 ;;
    esac
}
screen_operation() (   # the domain transaction surrounding direct CLI, MCP and native changes
    if [ "${DISPLAY_RECORDING:-}" = 1 ]; then layout_screen_now "$@"; exit; fi
    DISPLAY_RECORDING=1
    read_once_end
    _dor=$(screen_find "${1:-}") || _dor=''
    _doc=$(screen_before_command "${2:-}" "$_dor") || { layout_screen_now "$@"; exit; }
    [ -n "$_dor" ] || { layout_screen_now "$@"; exit; }
    _don=$(printf '%s' "$_dor" | cut -f1); _doi=$(printf '%s' "$_dor" | cut -f2)
    _dot=$(receipt_begin display "$(jq -cn --arg port "$_don" --arg identity "$_doi" '{port:$port,identity:$identity}')" "$(jq -cn --arg command "$_doc" '{command:$command}')" '{}') || { echo "$(tl 'display recovery record could not be written; nothing changed')"; exit 1; }
    layout_screen_now "$@" || exit 1
    _dog=$(screen_guard) || { echo "$(tl 'display readback failed; the result is unconfirmed')"; exit 1; }
    receipt_finish "$_dot" "$(jq -cn --arg guard "$_dog" '{guard:$guard}')" || { echo "$(tl 'display changed, but its recovery record is unconfirmed')"; exit 1; }
    tool_call_json display_restore "$_dot" > "$TMP/screen.undo"
)
screen_restore() (   # TOKEN -- preserve every later display edit, including configuration edits
    if receipt_get "$1" display-light >/dev/null; then light_set "restore:$1"; exit $?; fi
    _drr=$(receipt_get "$1" display) || { echo "$(tl 'that display receipt is not available')"; exit 1; }
    [ "$(printf '%s' "$_drr" | jq -r .after.guard)" = "$(screen_guard)" ] || { echo "$(tl 'display settings changed since this receipt; those changes are preserved')"; exit 1; }
    _drp=$(printf '%s' "$_drr" | jq -r .target.port)
    [ "$(screen_find "$_drp" | cut -f2)" = "$(printf '%s' "$_drr" | jq -r .target.identity)" ] || { echo "$(tl 'the display target changed; recovery is unconfirmed')"; exit 1; }
    _drc=$(printf '%s' "$_drr" | jq -r .before.command)
    set -f; set -- $_drc; set +f
    case ${1:-}:$# in
        scale:2|mode:2|transform:2)
            if provide_person_ok; then trial_start "$_drp" "$@"; else layout_screen "$_drp" "$@"; fi ;;
        position:3) layout_screen "$_drp" "$@" ;;
        enable:1) layout_screen "$_drp" on ;;
        disable:1) layout_screen "$_drp" off ;;
        vrr:2|hdr:2|mirror:2) layout_screen "$_drp" "$@" ;;
        touch:2) layout_touch "$2" "$_drp" ;;   # a touchscreen or pen back on the screen it was on
        *) echo "$(tl 'invalid display recovery record')"; exit 1 ;;
    esac
)

# --- brightness: each screen its own, a laptop's backlight through brightnessctl or a monitor's DDC/CI through ddcutil, by
# its port. With no screen named, the focused one; off the desktop, the backlight, else the first monitor that answers
light_port() {   # light_port [PORT] -> PORT, else the focused screen's where its brightness can be set, else the first on whose can; nothing off the desktop
    if [ -n "${1:-}" ]; then printf '%s' "$1"; return; fi
    wm_session || return 0
    screens_json | jq -r '[.[] | select(.active == true)] | sort_by(if .focused == true then 0 else 1 end) | .[].name' 2>/dev/null | while IFS= read -r _lpp; do
        if light_backlit "$_lpp" || [ -n "$(light_ddc_bus "$_lpp")" ]; then printf '%s' "$_lpp"; break; fi
    done
}
light_backlit() {   # light_backlit PORT -> 0 where it is the laptop's own screen and a backlight is there to set (no port: off the desktop)
    case $1 in ''|eDP-*|LVDS-*|DSI-*) ;; *) return 1 ;; esac
    ls "$BAR_SYS"/class/backlight/* >/dev/null 2>&1 && command -v brightnessctl >/dev/null 2>&1
}
light_i2c() {   # -> 0 where ddcutil is there and an i2c device is open to you; nothing is asked of a monitor otherwise
    command -v ddcutil >/dev/null 2>&1 || return 1
    for _d in "$BAR_DEV"/i2c-*; do [ ! -r "$_d" ] || [ ! -w "$_d" ] || return 0; done
    return 1
}
light_ddc_parse() {   # ddcutil detect --terse -> CONNECTOR<tab>BUS<tab>MONITOR for each display that answers (CONNECTOR its port, or nothing where ddcutil says none)
    awk -v OFS='\t' 'function emit() { if (bus != "") print port, bus, mon; bus = ""; port = ""; mon = "" }
        /^Display [0-9]+/ { emit(); on = 1; next } /^[A-Z]/ { emit(); on = 0; next }
        on && /I2C bus:/ { sub(/.*i2c-/, ""); bus = $0 } on && /DRM connector:/ { sub(/.*DRM connector:[[:space:]]*/, ""); sub(/^card[0-9]+-/, ""); port = $0 }
        on && /Monitor:/ { sub(/.*Monitor:[[:space:]]*/, ""); mon = $0 } END { emit() }'
}
light_ddc_pick() {   # light_ddc_pick PORT < MAP -> PORT's line: by its connector, else by the serial its monitor says; the first line with no port
    if [ -z "$1" ]; then head -1; return; fi
    _lps=$(screens_json | jq -r --arg n "$1" 'first(.[] | select(.name == $n) | .serial) // "" | tostring' 2>/dev/null)
    awk -F '\t' -v n="$1" -v s="$_lps" '$1 == n { print; found = 1; exit } $1 == "" && s != "" && s != "Unknown" && split($3, m, ":") >= 3 && m[3] == s && !alt { alt = $0 } END { if (!found && alt != "") print alt; else if (!found) exit 1 }'
}
light_ddc_file() { _cd=${XDG_RUNTIME_DIR:+$XDG_RUNTIME_DIR/spark-shell}; printf '%s/ddc.map' "${_cd:-$STATE_DIR}"; }   # the monitors' map, in the runtime folder a reboot clears
light_ddc_detect() {   # -> the monitors' map, asked afresh and kept: CONNECTOR<tab>BUS<tab>MONITOR a line, or none, or asleep (DPMS)
    _f=$(light_ddc_file); mkdir -p "${_f%/*}" || return 1
    { if command -v timeout >/dev/null 2>&1; then timeout 10 ddcutil detect --terse; else ddcutil detect --terse; fi; } > "$_f.out" 2>/dev/null || :
    light_ddc_parse < "$_f.out" > "$_f.new"
    if [ ! -s "$_f.new" ]; then if grep -q DPMS "$_f.out"; then echo asleep; else echo none; fi > "$_f.new"; fi
    rm -f "$_f.out"; mv "$_f.new" "$_f" && cat "$_f"
}
light_ddc_forget() {   # the map dropped once the screens plugged in change, so the next read asks afresh
    _f=$(light_ddc_file); _ldn=$(screens_json | jq -c '[.[] | [.name, .serial]]' 2>/dev/null) || return 0
    [ "$_ldn" != "$(cat "$_f.screens" 2>/dev/null)" ] || return 0
    mkdir -p "${_f%/*}" && rm -f "$_f" && printf '%s\n' "$_ldn" > "$_f.screens"
}
light_ddc_bus() {   # light_ddc_bus PORT -> the i2c bus of its monitor, or nothing. The map is kept 10 minutes, 1 while a screen sleeps
    light_i2c || return 0
    _f=$(light_ddc_file)
    _age=$(( $(date +%s) - $(stat -c %Y "$_f" 2>/dev/null || stat -f %m "$_f" 2>/dev/null || echo 0) ))
    if [ -f "$_f" ] && { [ "$_age" -lt 60 ] || { [ "$_age" -lt 600 ] && ! grep -qx asleep "$_f"; }; }; then
        cat "$_f"
    else light_ddc_detect; fi | grep -vx 'none\|asleep' | light_ddc_pick "$1" | cut -f2 || :
}
light_ddc() {   # light_ddc BUS ARGS... -- ddcutil on that bus, locked: a held key would race
    _lb=$1; shift
    if command -v flock >/dev/null 2>&1; then mkdir_private "$STATE_DIR"; flock -w 3 "$STATE_DIR/ddc.lock" ddcutil --bus "$_lb" "$@"; else ddcutil --bus "$_lb" "$@"; fi
}
light_get() { _lgp=$(light_port "${1:-}"); read_once "light.$_lgp" light_get_now "$_lgp"; }   # light_get [PORT] -> PERCENT, or nothing
light_get_now() {
    if light_backlit "$1"; then brightnessctl -m -c backlight info 2>/dev/null | awk -F, '{gsub(/%/, "", $4); print $4; exit}'; return 0; fi
    _lgb=$(light_ddc_bus "$1"); case $_lgb in ''|*[!0-9]*) return 0 ;; esac
    _f=$STATE_DIR/light.ddc-$_lgb
    if [ -f "$_f" ] && [ $(( $(date +%s) - $(stat -c %Y "$_f" 2>/dev/null || stat -f %m "$_f" 2>/dev/null || echo 0) )) -lt 60 ]; then cat "$_f"; return 0; fi
    mkdir_private "$STATE_DIR"
    light_ddc "$_lgb" getvcp 10 --terse 2>/dev/null | awk '$1 == "VCP" && $2 == "10" && $5 > 0 {printf "%d\n", $4 * 100 / $5 + 0.5}' > "$_f.new" && [ -s "$_f.new" ] && mv "$_f.new" "$_f" || rm -f "$_f.new"
    cat "$_f" 2>/dev/null || :
}
light_levels() {   # -> {PORT: PERCENT} for each screen on whose brightness can be set
    screen_rows | awk -F '\t' '$3 == "on" { print $1 }' | while IFS= read -r _llp; do
        _lll=$(light_get "$_llp"); case $_lll in ''|*[!0-9]*) ;; *) printf '%s\t%s\n' "$_llp" "$_lll" ;; esac
    done | jq -Rn '[inputs | split("\t") | {(.[0]): (.[1] | tonumber)}] | add // {}'
}
light_target() {   # light_target PORT -> backlight:DEVICE or ddc:BUS:SUM, read afresh (a bus may now hold another monitor); false for none
    if light_backlit "$1"; then
        _lt=$(bar_timeout brightnessctl -m -c backlight info 2>/dev/null | cut -d, -f1 | head -1)
        case $_lt in ''|*[!A-Za-z0-9_.:-]*) return 1 ;; esac
        printf 'backlight:%s' "$_lt"; return 0
    fi
    light_i2c || return 1
    _ltl=$(light_ddc_detect | grep -vx 'none\|asleep' | light_ddc_pick "$1") || return 1
    _lt=$(printf '%s' "$_ltl" | cut -f2); _ltn=$(printf '%s' "$_ltl" | cut -f3)
    case $_lt in ''|*[!0-9]*) return 1 ;; esac
    [ -n "$_ltn" ] || return 1
    printf 'ddc:%s:%s' "$_lt" "$(printf '%s' "$_ltn" | cksum | tr ' ' ':')"
}
light_read() {   # TARGET -- a fresh value from the pinned endpoint, never the cache
    case $1 in
        backlight:*) _light_raw=$(bar_timeout brightnessctl -m -c backlight --device "${1#*:}" info 2>/dev/null) || return 1
            printf '%s\n' "$_light_raw" | awk -F, '{gsub(/%/, "", $4); print $4; exit}' ;;
        ddc:*) _lrb=${1#*:}; _light_raw=$(bar_timeout ddcutil --bus "${_lrb%%:*}" getvcp 10 --terse 2>/dev/null) || return 1
            printf '%s\n' "$_light_raw" | awk '$1 == "VCP" && $2 == "10" && $5 > 0 {printf "%d\n", $4 * 100 / $5 + 0.5}' ;;
        *) return 1 ;;
    esac
}
light_set() {   # light_set N|up|down|+5|-5|restore:TOKEN [PORT], shared by CLI, MCP and native keys
    mkdir_private "$STATE_DIR" || return 1
    locked "$STATE_DIR/light.lock" brightness 5 light_change "$@"
}
light_change() (
    case ${1:-} in
        restore:*) _light_record=$(receipt_get "${1#restore:}" display-light) || exit 1
            _light_port=$(printf '%s' "$_light_record" | jq -r '.target.port // ""') ;;
        *) _light_port=$(light_port "${2:-}")
            [ -z "${2:-}" ] || screen_port_ok "$2" || { echo "$(tl 'brightness takes a screen by its port')"; exit 1; } ;;
    esac
    _light_target=$(light_target "$_light_port") || { echo "$(tl "no brightness to set%s (a laptop's backlight, or a screen that speaks DDC/CI)" "${_light_port:+ on $_light_port}")"; exit 1; }
    _light_now=$(light_read "$_light_target")
    bar_whole "$_light_now" && [ "$_light_now" -le 100 ] || { echo "$(tl 'brightness could not be read; nothing changed')"; exit 1; }
    case ${1:-} in
        restore:*)
            printf '%s' "$_light_record" | jq -e --arg id "$_light_target" --argjson level "$_light_now" '.target.id == $id and .after.level == $level' >/dev/null \
                || { echo "$(tl 'brightness changed since this receipt; those changes are preserved')"; exit 1; }
            _light_to=$(printf '%s' "$_light_record" | jq -r .before.level) ;;
        up|+5) _light_to=$((_light_now + 5)) ;; down|-5) _light_to=$((_light_now - 5)) ;;
        [1-9]|[1-9][0-9]|100) _light_to=$1 ;;
        *) echo "$(tl 'brightness takes 1 to 100, up or down')"; exit 1 ;;
    esac
    [ "$_light_to" -le 100 ] || _light_to=100
    [ "$_light_to" -ge 1 ] || _light_to=1
    _light_token=$(receipt_begin display-light "$(jq -cn --arg id "$_light_target" --arg port "$_light_port" '{id:$id,port:$port}')" "$(jq -cn --argjson n "$_light_now" '{level:$n}')" "$(jq -cn --argjson n "$_light_to" '{level:$n}')") || exit 1
    [ "$(light_target "$_light_port")" = "$_light_target" ] && [ "$(light_read "$_light_target")" = "$_light_now" ] || { echo "$(tl 'brightness changed before apply; inspect it again')"; exit 1; }
    printf unconfirmed > "$TMP/action.status" || exit 1
    case $_light_target in
        backlight:*) bar_timeout brightnessctl -q -c backlight --device "${_light_target#*:}" set "$_light_to%" >/dev/null 2>&1 ;;
        ddc:*) _light_bus=${_light_target#*:}; _light_bus=${_light_bus%%:*}
            _light_raw=$(bar_timeout ddcutil --bus "$_light_bus" getvcp 10 --terse 2>/dev/null) || exit 1
            _light_max=$(printf '%s\n' "$_light_raw" | awk '$1 == "VCP" && $2 == "10" {print $5}')
            bar_whole "$_light_max" && [ "$_light_max" -gt 0 ] && [ "$_light_max" -le 65535 ] || exit 1
            bar_timeout ddcutil --bus "$_light_bus" setvcp 10 "$(((_light_to * _light_max + 50) / 100))" >/dev/null 2>&1 ;;
    esac || { echo "$(tl 'brightness could not be set; inspect its current value')"; exit 1; }
    _light_after=$(light_read "$_light_target")
    [ "$(light_target "$_light_port")" = "$_light_target" ] && bar_whole "$_light_after" && [ "$_light_after" -le 100 ] || { echo "$(tl 'brightness readback failed; the result is unconfirmed')"; exit 1; }
    _light_diff=$((_light_after - _light_to))
    [ "$_light_diff" -ge -1 ] && [ "$_light_diff" -le 1 ] || { echo "$(tl 'the display did not confirm the requested brightness')"; exit 1; }
    receipt_finish "$_light_token" "$(jq -cn --argjson n "$_light_after" '{level:$n}')" || exit 1
    jq -cn --arg receipt "$_light_token" '{name:"display_restore",arguments:{receipt:$receipt}}' > "$TMP/screen.undo" || exit 1
    case $_light_target in ddc:*) write_whole "$STATE_DIR/light.ddc-$_light_bus" printf '%s\n' "$_light_after" || exit 1 ;; esac
    read_once_end
    bar_redraw
    printf '%s\n' "$(tl '%sbrightness at %s%%' "${_light_port:+$_light_port }" "$_light_after")"
)

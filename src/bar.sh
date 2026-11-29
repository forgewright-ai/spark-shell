# shellcheck extended-analysis=false
# ---------------------------------------------------------------- the bar
# sets: BAR_BT BAR_BT_OFF BAR_CPU BAR_DEGREES BAR_DEV BAR_DISK BAR_DND BAR_DND_PLAIN BAR_DUE BAR_DUE_PLAIN BAR_FULL BAR_GAP BAR_GROUP_GAP BAR_KB BAR_KB_PLAIN BAR_LAN BAR_LIGHT BAR_MEMORY BAR_MIC BAR_MIC_OFF BAR_NOTE BAR_OUT BAR_OUT_OFF BAR_PAD BAR_PALETTE BAR_PID BAR_PLAY BAR_PLAY_OFF BAR_PROC BAR_SHADE BAR_STEPS BAR_SYS BAR_TEMP BAR_VITALS BAR_WIFI BAR_WS_ORDER
# reads: BAR_ASOUNDRC BAR_GROUPS BAR_MODULES BAR_TOGGLES CONFIG GLYPH_FAMILIES LAYOUT_ON OS PANEL_DOT PANEL_PROMPT PANEL_SEP PANEL_WARN REPO STATE_DIR TAB THEME_KEYS TMP WM_TRAY
# spark's bar, or sway's own where it cannot run, reads `spark-shell bar status`:
# i3bar JSON every 15 s and on SIGUSR1 to the pid in STATE_DIR/bar.pid
BAR_SYS=${SPARK_SHELL_SYS:-/sys}      # tests: a fixture /sys and /proc
BAR_PROC=${SPARK_SHELL_PROC:-/proc}
BAR_DEV=${SPARK_SHELL_DEV:-/dev}      # tests: the i2c devices
BAR_PID=$STATE_DIR/bar.pid
BAR_GAP=14                            # px between blocks
BAR_GROUP_GAP=28                      # px between groups
BAR_FULL=$(printf '\342\226\210')     # U+2588 full block
BAR_SHADE=$(printf '\342\226\221')    # U+2591 light shade
BAR_LAN=$(printf '\342\207\205')      # U+21C5 up and down arrows
BAR_WIFI=$(printf '\342\227\240')     # U+25E0 upper half circle
BAR_BT=$(printf '\342\234\246')       # U+2726 black four-pointed star
BAR_BT_OFF=$(printf '\342\234\247')   # U+2727 white four-pointed star
BAR_OUT=$(printf '\342\227\200')      # U+25C0 black left-pointing triangle
BAR_OUT_OFF=$(printf '\342\227\201')  # U+25C1 white left-pointing triangle
BAR_MIC=$(printf '\342\227\211')      # U+25C9 fisheye
BAR_MIC_OFF=$(printf '\342\227\213')  # U+25CB white circle
BAR_LIGHT=$(printf '\342\230\274')    # U+263C white sun with rays
BAR_KB=$(printf '\342\214\227')       # U+2317 viewdata square
BAR_DUE=$(printf '\342\247\227')      # U+29D7 black hourglass
BAR_DND=$(printf '\342\217\276')      # U+23FE power sleep symbol
BAR_NOTE=$(printf '\342\232\221')     # U+2691 black flag
BAR_PAD=$(printf '\342\212\237')      # U+229F squared minus
BAR_PLAY=$(printf '\342\226\266')     # U+25B6 black right-pointing triangle
BAR_PLAY_OFF=$(printf '\342\226\267') # U+25B7 white right-pointing triangle
# the vitals' signs on sway's own bar (spark's draws their icons), and the degrees after the temperature, in one printf:
# U+25A3 a square in a square, a chip; U+25A4 a square of rows, memory; U+224B triple tilde, heat; U+25D4 a quarter
# filled circle, a disk's share; U+00B0 and C
BAR_VITALS=$(printf '\342\226\243 \342\226\244 \342\211\213 \342\227\224 \302\260C')
BAR_DEGREES=${BAR_VITALS##* }
BAR_CPU=${BAR_VITALS%% *}
BAR_MEMORY=${BAR_VITALS#* }
BAR_MEMORY=${BAR_MEMORY%% *}
BAR_TEMP=${BAR_VITALS#* * }
BAR_TEMP=${BAR_TEMP%% *}
BAR_DISK=${BAR_VITALS%"$BAR_DEGREES"}
BAR_DISK=${BAR_DISK% }
BAR_DISK=${BAR_DISK##* }
# the three signs above that only the Monaspace faces draw (keyboard, reminder, do not disturb), as every family's DejaVu Sans Mono has them
BAR_KB_PLAIN=$(printf '\342\214\250')    # U+2328 keyboard
BAR_DUE_PLAIN=$(printf '\342\227\267')   # U+25F7 white circle with upper right quadrant
BAR_DND_PLAIN=$(printf '\342\230\276')   # U+263E last quarter moon
bar_signs() { case $(font_spec) in 'Monaspace '*) ;; *) BAR_KB=$BAR_KB_PLAIN; BAR_DUE=$BAR_DUE_PLAIN; BAR_DND=$BAR_DND_PLAIN ;; esac; }   # a bar whose face is no Monaspace takes them; a line runs in a subshell, so the next one starts from Monaspace's again
# a test holds every glyph to one cell
family_set() {   # family_set FAMILY -- sets FAM_NOW and the FAM_ glyphs
    case $1 in star|banner) ;; *) set -- stone ;; esac
    [ "${FAM_NOW:-}" != "$1" ] || return 0
    case $1 in   # on, off, think, key open, key close
        star) _fe='\342\224\201 \342\224\200 \342\234\246 { }' ;;   # U+2501 U+2500 horizontals; U+2726 star; braces
        banner) _fe='\342\226\256 \342\226\257 \342\236\244 [ ]' ;;   # U+25AE U+25AF rectangles; U+27A4 arrowhead; square brackets
        *) _fe='\342\226\260 \342\226\261 \342\226\260 \342\237\250 \342\237\251' ;;   # U+25B0 U+25B1 parallelograms; U+27E8 U+27E9 angle brackets
    esac
    # shellcheck disable=SC2059   # the escapes are the format
    _fb=$(printf "$_fe \302\267")   # U+00B7 middle dot
    FAM_ON=${_fb%% *}; _fb=${_fb#* }; FAM_OFF=${_fb%% *}; _fb=${_fb#* }; FAM_THINK=${_fb%% *}; _fb=${_fb#* }
    FAM_KEY_OPEN=${_fb%% *}; _fb=${_fb#* }; FAM_KEY_CLOSE=${_fb%% *}; FAM_DOT=${_fb#* }
    FAM_NOW=$1
}
family_key() { printf '%s%s%s' "${FAM_KEY_OPEN:-}" "$1" "${FAM_KEY_CLOSE:-}"; }   # family_key TEXT -> TEXT in the family's key frame: a workspace's number
roman() {   # roman N -> Roman numerals; N itself past 3999: banner's workspace labels through v0.146
    [ "$1" -ge 1 ] 2>/dev/null && [ "$1" -le 3999 ] || { printf '%s' "$1"; return 0; }
    _rn=$1; _ro=''
    for _rp in 1000:M 900:CM 500:D 400:CD 100:C 90:XC 50:L 40:XL 10:X 9:IX 5:V 4:IV 1:I; do
        while [ "$_rn" -ge "${_rp%%:*}" ]; do _ro=$_ro${_rp#*:}; _rn=$((_rn - ${_rp%%:*})); done
    done
    printf '%s' "$_ro"
}
# an earlier bar's workspace glyphs; still ours
BAR_WS_ORDER=${XDG_RUNTIME_DIR:+$XDG_RUNTIME_DIR/spark-shell}; BAR_WS_ORDER=${BAR_WS_ORDER:-$STATE_DIR}/ws-order
BAR_STEPS='\342\226\202 \342\226\204 \342\226\206 \342\226\210'   # U+2582 2584 2586 2588

bar_esc() { printf '%s' "$1" | sed 's/&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g; s/\\/\\\\/g; s/"/\\"/g'; }   # pango, then JSON
bar_span() { printf "<span foreground='#%s'>%s</span>" "$1" "$2"; }   # bar_span RRGGBB MARKUP
bar_json() { printf '%s' "$1" | tr -d '\000-\037' | sed 's/\\/\\\\/g; s/"/\\"/g'; }   # bar_json TEXT -> TEXT as it goes inside a JSON string
bar_str() { _bs=$1; case $_bs in *[\\\"]*|*[[:cntrl:]]*) _bs=$(bar_json "$_bs") ;; esac; }   # bar_str TEXT -> _bs, the same as bar_json; a plain TEXT costs no other program
bar_cells() { _bc=$(printf '%s' "$1" | LC_ALL=C tr -d '\200-\277' | wc -c); _bc=$((_bc)); }   # bar_cells TEXT -> _bc, its characters, a cell each
# a block of sway's bar, which draws full_text. CELLS is the widest the block gets, in cells of the bar's font; LABEL names
# the control and its state in plain text; MORE is words: control=toggle|level (open when none), state=unavailable (ok
# when none)
bar_block() {   # bar_block NAME INSTANCE MARKUP CELLS LABEL [GAP] [MORE]
    bar_str "$5"; _bbc=open; _bbs=ok
    for _bbw in ${7:-}; do
        case $_bbw in
            control=*) _bbc=${_bbw#control=} ;;
            state=*) _bbs=${_bbw#state=} ;;
        esac
    done
    printf '{"name":"%s","instance":"%s","full_text":"%s","cells":%s,"label":"%s","control":"%s","state":"%s","markup":"pango","separator":false,"separator_block_width":%s}' \
        "$1" "$2" "$3" "$4" "$_bs" "$_bbc" "$_bbs" "${6:-$BAR_GAP}"
}
bar_gauge() {   # bar_gauge LEVEL MUTED [CELLS] [COLOR] -> CELLS (5) cells
    cells=${3:-5}; n=$(( ($1 * cells + 50) / 100 )); [ "$1" -le 0 ] || [ "$n" -gt 0 ] || n=1; [ "$n" -le "$cells" ] || n=$cells
    [ -n "${FAM_NOW:-}" ] || family_set stone
    full=''; i=0; while [ "$i" -lt "$n" ]; do full="$full$FAM_ON"; i=$((i + 1)); done
    rest=''; while [ "$i" -lt "$cells" ]; do rest="$rest$FAM_OFF"; i=$((i + 1)); done
    c=${4:-$HEX_ACCENT}; [ "$2" != 1 ] || c=$HEX_MUTED
    printf '%s%s' "$(bar_span "$c" "$full")" "$(bar_span "$HEX_MUTED" "$rest")"
}
bar_ws_label() {   # bar_ws_label N -> the label in the family set
    [ "$1" -ge 1 ] 2>/dev/null || return 1
    family_key "$1"
}
bar_ws_ours() {   # bar_ws_ours N MARK -> 0 when MARK is ours for N
    [ "$2" != "$1" ] || return 0
    for _wf in $GLYPH_FAMILIES; do [ "$2" != "$(family_set "$_wf"; bar_ws_label "$1")" ] || return 0; done
    [ "$2" != "$(printf '\342\227\202%s\342\226\270' "$1")" ] && [ "$2" != "$(roman "$1")" ] || return 0   # through v0.146: star's U+25C2 U+25B8 triangles, banner's Roman number
    [ -s "$BAR_WS_ORDER" ] || return 1
    _wg=$(sed -n "${1}p" "$BAR_WS_ORDER" 2>/dev/null); [ -n "$_wg" ] || return 1
    # shellcheck disable=SC2059   # the line is the octal escapes
    [ "$2" = "$(printf "$_wg")" ]
}
bar_ws_names() {   # renames "3" or "3 writing" to "3:LABEL" or "3:LABEL writing"
    command -v jq >/dev/null 2>&1 || return 0
    family_set "$(bar_style GLYPH_FAMILY stone)"
    wm_workspaces | jq -r '.[] | select(.name | test("^[0-9]+([: ]|$)")) | "\(.num)\t\(.name)"' 2>/dev/null |
        while IFS="$TAB" read -r n name; do
            g=$(bar_ws_label "$n") || continue
            _wr=${name#"$n"}
            case $_wr in
                :*) _wr=${_wr#:}; _wx=${_wr%% *}; case $_wr in *' '*) _wr=" ${_wr#* }" ;; *) _wr='' ;; esac
                    [ "$_wx" = "$g" ] || bar_ws_ours "$n" "$_wx" || continue ;;   # never a name the user gave
            esac
            [ "$name" = "$n:$g$_wr" ] || wm_send "rename workspace \"$name\" to \"$n:$g$_wr\"" >/dev/null 2>&1 || :
        done
}
bar_ws_watch() {   # on sway's workspace events: the labels again; on its output events, each screen's still
    bar_ws_names
    wm_events '["workspace","output"]' | while IFS= read -r _e; do   # -r: one event a line
        bar_lives || break   # the loop that started this, or its bar, is gone, its group not ended (its bar crashed): the reader leaves, and the subscriber ends at its next write
        case $_e in *'"change": "init"'*|*'"change":"init"'*|*'"change": "rename"'*|*'"change":"rename"'*) bar_ws_names ;; esac   # sway spaces its JSON; a rename drops the label
        case $_e in *'"change": "unspecified"'*|*'"change":"unspecified"'*) "$REPO/spark-shell" desktop --screens </dev/null >/dev/null 2>&1 & ;; esac   # an output event: drawn again only when the screens changed
    done
}
# a player's change is a line asked for. playerctl follows until it writes to no reader, which may be hours on: its pid
# is kept in a file, and the loop's end ends it (bar_status_end). Its own end, with no bus to ask, ends this
bar_media_watch() {
    { media_follow & printf '%s\n' "$!" > "$TMP/bar.media"; wait "$!" 2>/dev/null || :; } | while IFS= read -r _mwl; do
        bar_lives || break   # the loop that started this, or its bar, is gone
        kill -USR1 "$$" 2>/dev/null || :
    done
}
bar_lives() { kill -0 "$$" 2>/dev/null && { [ -z "${_bar_of:-}" ] || ! proc_ended "$_bar_of"; }; }   # -> 0 while the status loop's first process and its bar both run
# the parts of a status loop apart from its lines: the clicks' reader, the workspaces' watcher with its subscriber and
# its reader, the players' watcher with its reader and playerctl. Each waits on a read, so none sees its bar's end by
# itself: whichever of the loop's processes sees it first ends them all (v0.176)
bar_parts() {   # -> _parts, their pids: the two watchers two levels down, a pipeline's subshells and what they run; no substitution: a trap runs it
    _bpm=''; read -r _bpm 2>/dev/null < "$TMP/bar.media" || :
    _parts="${reader:-} ${watcher:-} ${follower:-} $_bpm"; _bpd=''
    for _bpw in ${watcher:-} ${follower:-}; do bar_kids "$_bpw"; _bpd="$_bpd $_bks"; done
    for _bpw in $_bpd; do bar_kids "$_bpw"; _parts="$_parts $_bpw $_bks"; done
}
bar_kids() { _bks=''; { read -r _bks < "/proc/$1/task/$1/children"; } 2>/dev/null || :; }   # bar_kids PID -> _bks, its children's pids as the kernel lists them; nothing where it lists none
bar_timeout() { if command -v timeout >/dev/null 2>&1; then timeout 3 "$@"; else "$@"; fi; }

# --- the hardware
# what another program says, a network's name in it, reaches no arithmetic before this: bash runs a command written in an operand, as a[$(command)]
bar_whole() { [ "${#1}" -le 10 ] && case ${1#-} in ''|0?*|*[!0-9]*) return 1 ;; esac; }   # bar_whole VALUE -> 0 for a whole number, a minus before it or none
bar_addr() { ip -4 -o addr show dev "$1" scope global 2>/dev/null | awk '{print $4; exit}' | cut -d/ -f1; }   # bar_addr IFACE -> a.b.c.d or nothing
on_battery() {   # -> 0 when a battery runs the machine: one discharging, no mains or USB power online
    _obt=1
    for _obp in "$BAR_SYS"/class/power_supply/*; do
        [ -r "$_obp/type" ] || continue
        case $(cat "$_obp/type" 2>/dev/null) in
            Mains|USB|USB_*) [ "$(cat "$_obp/online" 2>/dev/null)" != 1 ] || return 1 ;;
            Battery) [ "$(cat "$_obp/status" 2>/dev/null)" != Discharging ] || _obt=0 ;;
        esac
    done
    return "$_obt"
}
bar_wired() {   # -> the wired interfaces; type 1 is ethernet
    for d in "$BAR_SYS"/class/net/*; do
        [ -e "$d/device" ] && [ ! -d "$d/wireless" ] && [ "$(cat "$d/type" 2>/dev/null)" = 1 ] || continue
        basename "$d"
    done
    return 0
}
bar_wireless() { for d in "$BAR_SYS"/class/net/*/wireless; do [ -d "$d" ] && basename "$(dirname "$d")"; done; return 0; }
bar_lan() {   # -> "up ADDR", "down", or nothing
    any=''; up=''
    for i in $(bar_wired); do
        any=1
        [ "$(cat "$BAR_SYS/class/net/$i/carrier" 2>/dev/null)" = 1 ] || continue
        up="up $(bar_addr "$i")"; break
    done
    [ -n "$any" ] || return 0
    if [ -n "$up" ]; then printf '%s\n' "$up"; else echo down; fi
}
bar_wifi_pct() {   # -> "PERCENT ADDR", else nothing
    for i in $(bar_wireless); do
        [ "$(cat "$BAR_SYS/class/net/$i/operstate" 2>/dev/null)" = up ] || continue
        lvl=''
        if command -v iw >/dev/null 2>&1; then   # -100 dBm 0, -50 dBm 100
            dbm=$(iw dev "$i" link 2>/dev/null | awk '$1 == "signal:" {print $2; exit}')   # the line's first word: a network's name may hold it
            ! bar_whole "$dbm" || lvl=$(( (dbm + 100) * 2 ))
        fi
        if [ -z "$lvl" ]; then   # link quality, out of 70
            q=$(awk -v i="$i:" '$1 == i {gsub(/\./, "", $3); print $3; exit}' "$BAR_PROC/net/wireless" 2>/dev/null)
            ! bar_whole "$q" || lvl=$(( q * 100 / 70 ))
        fi
        [ -n "$lvl" ] || lvl=0; [ "$lvl" -ge 0 ] || lvl=0; [ "$lvl" -le 100 ] || lvl=100
        printf '%s %s\n' "$lvl" "$(bar_addr "$i")"
        return
    done
    return 0
}
bar_wifi() { _wp=$(bar_wifi_pct); [ -z "$_wp" ] || printf '%s %s\n' "$(( (${_wp%% *} + 12) / 25 ))" "${_wp#* }"; }   # -> "LEVEL ADDR" (0-4), else nothing
bar_bt() {   # -> "name NAME", "on", "off", or nothing
    ls -d "$BAR_SYS"/class/bluetooth/hci* >/dev/null 2>&1 || return 0
    command -v bluetoothctl >/dev/null 2>&1 || { echo on; return; }
    bt_running || { echo off; return; }   # with bluetoothd down bluetoothctl waits for it, three seconds at every line
    bt_powered || { echo off; return; }
    dev=$(bt_connected | awk '$1 == "Device" { $1 = ""; $2 = ""; sub(/^ +/, ""); print; exit }' | tr -d '\000-\010\013-\037\177')   # a device's own name: no escape of it reaches a terminal
    if [ -n "$dev" ]; then printf 'name %s\n' "$dev"; else echo on; fi
}
mac_battery() {   # -> CAPACITY<tab>STATE<tab>LEFT from pmset
    LC_ALL=C pmset -g batt 2>/dev/null | awk -F ';' '
        /[0-9]+%/ {
            n=$1; sub(/^.*[[:space:]]/, "", n); sub(/%$/, "", n)
            if (n !~ /^[0-9]+$/ || (n + 0) > 100) next
            state=$2; sub(/^[[:space:]]*/, "", state); sub(/[[:space:]]*$/, "", state)
            left=$3; sub(/^[[:space:]]*/, "", left); sub(/ remaining.*$/, "", left)
            if (left !~ /^[0-9]+:[0-9][0-9]$/ || left == "0:00") left=""
            printf "%s\t%s\t%s\n", n, state, left; exit
        }'
}
bar_power() {   # -> "CAPACITY STATUS", or nothing
    if [ "$OS" = Darwin ]; then mac_battery | awk -F '\t' '{print $1 " " $2}'; return; fi
    for b in "$BAR_SYS"/class/power_supply/*; do
        [ -f "$b/capacity" ] || continue
        [ ! -f "$b/type" ] || [ "$(cat "$b/type")" = Battery ] || continue
        _bcp=$(cat "$b/capacity" 2>/dev/null); bar_whole "$_bcp" || continue
        printf '%s %s\n' "$_bcp" "$(cat "$b/status" 2>/dev/null || echo Unknown)"; return
    done
    return 0
}

# --- the vitals (v0.176): how busy the processor is, the memory in use, the processor's heat and how full the disk that
# holds HOME is. Each sets _vl, 0 to 100, or returns 1 where it cannot be read. A line reads them with the shell's own
# read and starts no program, but for the disk's df at most every 30 s; what one line keeps for the next is in TMP, the
# status loop's own folder
bar_count() { [ "${#1}" -le 18 ] && case $1 in ''|*[!0-9]*) return 1 ;; esac; }   # bar_count VALUE -> 0 for a count the kernel keeps: digits alone, 18 at most
bar_cpu() {   # the share busy since the last line, idle and waiting on a disk counted as not; at a loop's first, since the machine started
    [ -r "$BAR_PROC/stat" ] || return 1
    _vc=''; read -r _vc _vu _vn _vs _vi _vw _vq _vf _vt _vr < "$BAR_PROC/stat" || [ -n "$_vc" ] || return 1
    [ "$_vc" = cpu ] || return 1
    for _vx in "$_vu" "$_vn" "$_vs" "$_vi" "$_vw" "$_vq" "$_vf" "${_vt:-0}"; do bar_count "$_vx" || return 1; done
    _vtot=$((_vu + _vn + _vs + _vi + _vw + _vq + _vf + ${_vt:-0})); _vidl=$((_vi + _vw))
    _vpt=''; _vpi=''; [ ! -r "$TMP/bar.cpu" ] || read -r _vpt _vpi < "$TMP/bar.cpu" || :
    printf '%s %s\n' "$_vtot" "$_vidl" > "$TMP/bar.cpu" 2>/dev/null || :
    _vdt=$_vtot; _vdi=$_vidl
    if bar_count "$_vpt" && bar_count "$_vpi" && [ "$_vtot" -gt "$_vpt" ] && [ "$_vidl" -ge "$_vpi" ]; then _vdt=$((_vtot - _vpt)); _vdi=$((_vidl - _vpi)); fi
    [ "$_vdt" -gt 0 ] || return 1
    _vl=$(( ((_vdt - _vdi) * 100 + _vdt / 2) / _vdt )); [ "$_vl" -ge 0 ] || _vl=0; [ "$_vl" -le 100 ] || _vl=100
}
bar_memory() {   # the share in use: the total less what is available, as meminfo's first and third lines say them
    [ -r "$BAR_PROC/meminfo" ] || return 1
    _vmt=''; _vma=''
    while read -r _vk _vv _vr; do
        case $_vk in MemTotal:) _vmt=$_vv ;; MemAvailable:) _vma=$_vv; break ;; esac
    done < "$BAR_PROC/meminfo"
    bar_count "$_vmt" && bar_count "$_vma" && [ "$_vmt" -gt 0 ] && [ "$_vma" -le "$_vmt" ] || return 1
    _vl=$(( ((_vmt - _vma) * 100 + _vmt / 2) / _vmt ))
}
# the processor's sensor: a CPU's own driver (AMD's k10temp, zenpower and k8temp, Intel's coretemp, an ARM board's
# cpu_thermal), else a thermal zone, the processor's first, then the board's (acpitz), then any but a wifi card's. Found
# once a loop: its file, or none, is kept in TMP
bar_temp_file() {   # -> _vtf, the file that says the temperature in thousandths of a degree; 1 where the machine has none
    _vtf=''; [ ! -r "$TMP/bar.temp" ] || read -r _vtf < "$TMP/bar.temp" || :
    case $_vtf in none) _vtf=''; return 1 ;; "$BAR_SYS"/*) [ ! -r "$_vtf" ] || return 0 ;; esac
    _vtf=''
    for _vh in "$BAR_SYS"/class/hwmon/hwmon*; do
        [ -r "$_vh/name" ] && [ -r "$_vh/temp1_input" ] || continue
        _vhn=''; read -r _vhn < "$_vh/name" || :
        case $_vhn in k10temp|coretemp|zenpower|k8temp|cpu_thermal) _vtf=$_vh/temp1_input; break ;; esac
    done
    if [ -z "$_vtf" ]; then
        _vtb=''; _vta=''
        for _vz in "$BAR_SYS"/class/thermal/thermal_zone*; do
            [ -r "$_vz/temp" ] || continue
            _vzt=''; [ ! -r "$_vz/type" ] || read -r _vzt < "$_vz/type" || :
            case $_vzt in
                x86_pkg_temp|cpu*|CPU*|soc*|TCPU) _vtf=$_vz/temp; break ;;
                acpitz) [ -n "$_vtb" ] || _vtb=$_vz/temp ;;
                iwlwifi*) ;;
                *) [ -n "$_vta" ] || _vta=$_vz/temp ;;
            esac
        done
        [ -n "$_vtf" ] || _vtf=${_vtb:-$_vta}
    fi
    printf '%s\n' "${_vtf:-none}" > "$TMP/bar.temp" 2>/dev/null || :
    [ -n "$_vtf" ]
}
bar_temp() {   # degrees Celsius, the nearest whole one
    bar_temp_file || return 1
    _vtv=''; read -r _vtv < "$_vtf" || [ -n "$_vtv" ] || return 1
    bar_count "$_vtv" || return 1
    _vl=$(( (_vtv + 500) / 1000 )); [ "$_vl" -le 100 ] || _vl=100
}
bar_disk() {   # the share used of the drive that holds HOME, as df says it; read again after 30 s by the machine's uptime, no clock program
    _vup=''; [ ! -r "$BAR_PROC/uptime" ] || read -r _vup _vr < "$BAR_PROC/uptime" || :; _vup=${_vup%%.*}
    if bar_count "$_vup" && [ -r "$TMP/bar.disk" ]; then
        _vat=''; _vl=''; read -r _vat _vl < "$TMP/bar.disk" || :
        if bar_count "$_vat" && bar_count "$_vl" && [ "$_vup" -ge "$_vat" ] && [ $((_vup - _vat)) -lt 30 ]; then return 0; fi
    fi
    _vdf=$(LC_ALL=C df -P -- "$HOME" 2>/dev/null) || :
    _vl=''
    while read -r _vd1 _vd2 _vd3 _vd4 _vcap _vr; do _vl=${_vcap%\%}; done <<EOF
$_vdf
EOF
    bar_count "$_vl" && [ "$_vl" -le 100 ] || return 1
    ! bar_count "$_vup" || printf '%s %s\n' "$_vup" "$_vl" > "$TMP/bar.disk" 2>/dev/null || :
}

# --- sound
snd_tool() {   # -> wpctl | pactl | alsa | nothing
    if command -v wpctl >/dev/null 2>&1 && wpctl status >/dev/null 2>&1; then echo wpctl
    elif command -v pactl >/dev/null 2>&1 && pactl info >/dev/null 2>&1; then echo pactl
    elif command -v amixer >/dev/null 2>&1 && grep -q '^ *[0-9]' "$BAR_PROC/asound/cards" 2>/dev/null; then echo alsa
    fi
}
# wpctl status rows: "N. Description [vol:...]", the default starred
wp_rows() { read_once wpctl.status wpctl status 2>/dev/null | awk -v sec="$1:" 'index($0, sec) {on = 1; next} on && !/[0-9]+\. / {exit} on { star = index($0, "*") ? 1 : 0; id = $0; sub(/^[^0-9]*/, "", id); sub(/\..*$/, "", id); d = $0; sub(/^.*[0-9]+\. /, "", d); sub(/[ \t]+\[vol:.*$/, "", d); sub(/[ \t]+$/, "", d); print star "\t" id "\t" d }' | tr -d '\000-\010\013-\037\177'; }   # wp_rows Sinks|Sources -> STAR<tab>ID<tab>DESCRIPTION, a device's own words with no escape in them
wp_default() { wp_rows "$1" | awk -F '\t' '$1 == 1 {print $3; exit}'; }
wp_level() { read_once "wpctl.volume$1" wpctl get-volume "$1" 2>/dev/null | awk '{printf "%d", $2 * 100 + 0.5}'; }   # wp_level @DEFAULT_AUDIO_SINK@|SOURCE@
wp_muted() { _wm=$(read_once "wpctl.volume$1" wpctl get-volume "$1" 2>/dev/null) || return 1; case $_wm in 'Volume: '*) case $_wm in *MUTED*) echo 1 ;; *) echo 0 ;; esac ;; *) return 1 ;; esac; }
wp_live() { command -v pw-dump >/dev/null 2>&1 && command -v jq >/dev/null 2>&1 && pw-dump 2>/dev/null | jq -e 'any(.[]; .info.props["media.class"]? == "Stream/Input/Audio" and .info.state? == "running")' >/dev/null 2>&1 && echo 1 || echo 0; }
# pactl
pa_desc() { LC_ALL=C pactl list "$1" 2>/dev/null | awk -v n="$2" '/^\tName: / {cur = $2} /^\tDescription: / && cur == n {sub(/^\tDescription: /, ""); print; exit}' | tr -d '\000-\010\013-\037\177'; }   # pa_desc sinks|sources NAME
pa_level() { pactl "get-$1-volume" "$2" 2>/dev/null | grep -o '[0-9]*%' | head -1 | tr -d %; }   # pa_level sink|source @DEFAULT_SINK@|@DEFAULT_SOURCE@
pa_muted() { _pm=$(LC_ALL=C pactl "get-$1-mute" "$2" 2>/dev/null) || return 1; case $_pm in 'Mute: yes') echo 1 ;; 'Mute: no') echo 0 ;; *) return 1 ;; esac; }
pa_live() { [ -n "$(pactl list short source-outputs 2>/dev/null)" ] && echo 1 || echo 0; }
# plain ALSA
al_cards() { awk '/^ *[0-9]+ \[/ { n = $1; id = $0; sub(/^[^[]*\[/, "", id); sub(/ *\].*$/, "", id); long = $0; sub(/^[^:]*: [^ ]* - /, "", long); print n "\t" id "\t" long }' "$BAR_PROC/asound/cards" 2>/dev/null; }   # -> N<tab>ID<tab>LONG NAME; USB-Audio's hyphen is not the dash
al_name() { al_cards | awk -F '\t' -v n="$1" '$1 == n { if ($2 ~ /^(Device|USB|Generic|PCH|Intel|SB|NVidia|Audio)$/) print $3; else print $2; exit }'; }   # al_name N -> a name
al_with() { for c in $(al_cards | cut -f1); do ls -d "$BAR_PROC/asound/card$c/pcm"*"$1" >/dev/null 2>&1 && echo "$c"; done 2>/dev/null; return 0; }   # al_with p|c -> the cards that play | capture
al_first() { al_with "$1" | sed -n 1p; }   # al_first p|c; sed, not head: no broken pipe
al_running() { for c in $(al_with "$1"); do grep -qs 'state: RUNNING' "$BAR_PROC/asound/card$c/pcm"*"$1"/sub*/status && { echo "$c"; return 0; }; done; return 0; }   # al_running p|c -> the card in use
al_default() {   # -> the card ALSA's default resolves to
    # the default may be a sound server's plugin, which waits for good where no server answers: a limit, then the file and the first card
    d=$(bar_timeout amixer -D default info 2>/dev/null | sed -n "s/^Card default '\([^']*\)'.*/\1/p" | head -1)
    [ -z "$d" ] || { al_cards | awk -F '\t' -v id="$d" '$2 == id {print $1; exit}'; return; }
    [ ! -f "$BAR_ASOUNDRC" ] || { d=$(sed -n 's/^defaults\.pcm\.!*card //p' "$BAR_ASOUNDRC" | head -1); [ -z "$d" ] || { al_cards | awk -F '\t' -v id="$d" '$2 == id || $1 == id {print $1; exit}'; return; }; }
    al_first p
}
al_out() { c=$(al_running p); [ -n "$c" ] || c=$(al_default); [ -n "$c" ] && al_with p | grep -qx "$c" || c=$(al_first p); printf '%s' "$c"; }
al_mic() { c=$(al_running c); [ -n "$c" ] || { c=$(al_default); al_with c | grep -qx "${c:-x}" || c=$(al_first c); }; printf '%s' "$c"; }
al_control() {   # al_control N p|c -> the mixer control
    want='Master PCM Speaker Headphone'; [ "$2" = p ] || want='Capture Mic'
    have=$(amixer -c "$1" scontrols 2>/dev/null | sed -n "s/^Simple mixer control '\([^']*\)',0$/\1/p")
    for w in $want; do printf '%s\n' "$have" | grep -qx "$w" && { echo "$w"; return; }; done
    return 1
}
al_level() { amixer -c "$1" sget "$2" 2>/dev/null | grep -o '\[[0-9]*%\]' | head -1 | tr -d '[]%'; }   # al_level N CONTROL -> 0..100 or nothing
al_muted() { amixer -c "$1" sget "$2" 2>/dev/null | grep -o '\[\(on\|off\)\]' | head -1 | grep -q off && echo 1 || echo 0; }
al_write() {   # al_write N [PLAYDEV] [CAPDEV] -- our asoundrc
    id=$(al_cards | awk -F '\t' -v n="$1" '$1 == n {print $2; exit}')
    if [ -f "$BAR_ASOUNDRC" ] && ! grep -q 'rendered by spark-shell' "$BAR_ASOUNDRC"; then echo "asoundrc is yours"; return 1; fi
    if _tf=$(al_theirs); then echo "$(al_theirs_said "$_tf"): spark-shell leaves it to that file"; return 1; fi
    mkdir -p "$(dirname "$BAR_ASOUNDRC")"
    # without the ! ALSA drops its whole configuration
    {   printf '# rendered by spark-shell (bar): the sound card for programs started from now -- spark-shell off removes it\ndefaults.pcm.!card %s\ndefaults.ctl.!card %s\n' "$id" "$id"
        if [ -n "${2:-}${3:-}" ]; then   # sysdefault: it follows defaults.pcm.card
            [ -z "${2:-}" ] || printf '# bluetooth out: %s\n' "$(al_bt_name p "$2")"
            [ -z "${3:-}" ] || printf '# bluetooth mic: %s\n' "$(al_bt_name c "$3")"
            printf 'pcm.!default {\n    type asym\n'
            if [ -n "${2:-}" ]; then printf '    playback.pcm { type plug slave.pcm "bluealsa:DEV=%s,PROFILE=a2dp" }\n' "$2"; else printf '    playback.pcm "sysdefault"\n'; fi
            if [ -n "${3:-}" ]; then printf '    capture.pcm { type plug slave.pcm "bluealsa:DEV=%s,PROFILE=sco" }\n' "$3"; else printf '    capture.pcm "sysdefault"\n'; fi
            printf '}\n'
        fi
    } > "$BAR_ASOUNDRC"
    amixer -c "$1" scontrols >/dev/null 2>&1 || { rm -f "$BAR_ASOUNDRC"; echo "ALSA refused the file"; return 1; }   # a refused file would take every program's sound
}
al_theirs() {   # -> the user's file that sets pcm.!default
    [ -f "$HOME/.asoundrc" ] || return 1
    { echo "$HOME/.asoundrc"; sed -n 's/^ *<\([~/][^>]*\)>.*$/\1/p' "$HOME/.asoundrc" | sed "s|^~/|$HOME/|"; } | while IFS= read -r f; do if grep -qs '^ *pcm\.!default' "$f"; then printf '%s\n' "$f"; exit 0; fi; done | grep .   # grep .: the loop alone exits 0 when none
}
al_theirs_said() {   # al_theirs_said FILE -> the sentence naming it
    case $1 in "$HOME/.asoundrc") echo "your ~/.asoundrc picks the sound device" ;; *) echo "${1#"$HOME/"} picks the sound device, read by your ~/.asoundrc" | sed 's|^\([^/~]\)|~/\1|' ;; esac
}
# bluez-alsa: A2DP plays, SCO listens
al_bt() {   # al_bt p|c -> NAME<tab>DEV per device that plays | listens
    command -v bluealsa-aplay >/dev/null 2>&1 || return 0
    _pr=a2dp; _dir=playback; [ "$1" = p ] || { _pr=sco; _dir=capture; }
    bar_timeout bluealsa-aplay -L 2>/dev/null | awk -v pr="PROFILE=$_pr" -v dir="$_dir" '
        /^bluealsa:/ { dev = ""; if (index($0, pr)) { d = $0; sub(/.*DEV=/, "", d); sub(/,.*$/, "", d); if (d ~ /^[0-9A-F][0-9A-F](:[0-9A-F][0-9A-F])(:[0-9A-F][0-9A-F])(:[0-9A-F][0-9A-F])(:[0-9A-F][0-9A-F])(:[0-9A-F][0-9A-F])$/) dev = d }; next }
        dev != "" { l = $0; sub(/^[ \t]+/, "", l); n = split(l, f, ", "); if (f[n] == dir) { name = l; sub(/, .*$/, "", name); gsub(/[^ -~]/, "", name); if (name != "" && !seen[dev]++) print name "\t" dev }; dev = "" }'
}
al_bt_name() { al_bt "$1" | awk -F '\t' -v d="$2" '$2 == d {print $1; exit}'; }   # al_bt_name p|c DEV -> its name while offered
al_bt_routed() {   # al_bt_routed p|c -> the DEV the file routes to
    [ -f "$BAR_ASOUNDRC" ] && grep -q 'rendered by spark-shell' "$BAR_ASOUNDRC" || return 0
    _w=playback; _pr=a2dp; [ "$1" = p ] || { _w=capture; _pr=sco; }
    sed -n "s/^ *$_w\.pcm { type plug slave\.pcm \"bluealsa:DEV=\([0-9A-F:]*\),PROFILE=$_pr\" }\$/\1/p" "$BAR_ASOUNDRC" | head -1
}
al_bt_said() {   # al_bt_said p|c -> the name the file wrote
    _w=out; [ "$1" = p ] || _w=mic
    [ -n "$(al_bt_routed "$1")" ] && sed -n "s/^# bluetooth $_w: //p" "$BAR_ASOUNDRC" | head -1
}
al_bt_ctl() {   # al_bt_ctl p|c -> the routed device's mixer control
    _d=$(al_bt_routed "$1"); [ -n "$_d" ] || return 1
    _n=$(al_bt_name "$1" "$_d"); [ -n "$_n" ] || return 1
    if [ "$1" = p ]; then echo "$_n - A2DP"; else echo "$_n - SCO"; fi
}
al_bt_level() { if [ "$1" = p ]; then bar_timeout amixer -D bluealsa sget "$2" 2>/dev/null | sed -n 's/.*Playback [0-9]* \[\([0-9]*\)%\].*/\1/p' | head -1; else bar_timeout amixer -D bluealsa sget "$2" 2>/dev/null | sed -n 's/.*Capture [0-9]* \[\([0-9]*\)%\].*/\1/p' | head -1; fi; }   # al_bt_level p|c CONTROL
al_bt_muted() { if [ "$1" = p ]; then _s=$(bar_timeout amixer -D bluealsa sget "$2" 2>/dev/null | grep 'Playback [0-9]' | grep -o '\[o[nf]*\]' | head -1); else _s=$(bar_timeout amixer -D bluealsa sget "$2" 2>/dev/null | sed -n 's/.*Capture [0-9]//p' | grep -o '\[o[nf]*\]' | head -1); fi; [ "$_s" = '[off]' ] && echo 1 || echo 0; }   # al_bt_muted p|c CONTROL -> 1 when off
al_mend_file() {   # our file's `defaults.pcm.card` takes the ! form
    [ -f "$BAR_ASOUNDRC" ] && grep -q 'rendered by spark-shell' "$BAR_ASOUNDRC" && grep -q '^defaults\.pcm\.card ' "$BAR_ASOUNDRC" || return 0
    t=$(sed -e 's/^defaults\.pcm\.card /defaults.pcm.!card /' -e 's/^defaults\.ctl\.card /defaults.ctl.!card /' "$BAR_ASOUNDRC") && printf '%s\n' "$t" > "$BAR_ASOUNDRC"
}
snd_out() { read_once snd.out snd_out_now; }   # -> three lines: NAME, LEVEL (or -), MUTED; or nothing
snd_out_now() {
    case $SND in
        wpctl) n=$(wp_default Sinks); [ -n "$n" ] || return 0; printf '%s\n%s\n%s\n' "$n" "$(wp_level @DEFAULT_AUDIO_SINK@)" "$(wp_muted @DEFAULT_AUDIO_SINK@)" ;;
        pactl) s=$(pactl get-default-sink 2>/dev/null); [ -n "$s" ] || return 0; n=$(pa_desc sinks "$s"); printf '%s\n%s\n%s\n' "${n:-$s}" "$(pa_level sink @DEFAULT_SINK@)" "$(pa_muted sink @DEFAULT_SINK@)" ;;
        alsa) if [ -n "$(al_bt_routed p)" ]; then
                if ctl=$(al_bt_ctl p); then printf '%s\n%s\n%s\n' "${ctl% - A2DP}" "$(al_bt_level p "$ctl")" "$(al_bt_muted p "$ctl")"; else printf '%s\n-\n0\n' "$(al_bt_said p)"; fi; return 0
            fi
            c=$(al_out); [ -n "$c" ] || return 0
            if ctl=$(al_control "$c" p); then printf '%s\n%s\n%s\n' "$(al_name "$c")" "$(al_level "$c" "$ctl")" "$(al_muted "$c" "$ctl")"; else printf '%s\n-\n0\n' "$(al_name "$c")"; fi ;;
    esac
}
snd_mic() { read_once snd.mic snd_mic_now; }   # -> four lines: NAME, LIVE, MUTED, LEVEL (or -); or nothing
snd_mic_now() {
    case $SND in
        wpctl) n=$(wp_default Sources); [ -n "$n" ] || return 0; printf '%s\n%s\n%s\n%s\n' "$n" "$(wp_live)" "$(wp_muted @DEFAULT_AUDIO_SOURCE@)" "$(wp_level @DEFAULT_AUDIO_SOURCE@)" ;;
        pactl) s=$(pactl get-default-source 2>/dev/null); [ -n "$s" ] || return 0; case $s in *.monitor) return 0 ;; esac
            n=$(pa_desc sources "$s"); printf '%s\n%s\n%s\n%s\n' "${n:-$s}" "$(pa_live)" "$(pa_muted source @DEFAULT_SOURCE@)" "$(pa_level source @DEFAULT_SOURCE@)" ;;
        alsa) if [ -n "$(al_bt_routed c)" ]; then
                if ctl=$(al_bt_ctl c); then printf '%s\n0\n%s\n%s\n' "${ctl% - SCO}" "$(al_bt_muted c "$ctl")" "$(al_bt_level c "$ctl")"; else printf '%s\n0\n0\n-\n' "$(al_bt_said c)"; fi; return 0
            fi
            c=$(al_mic); [ -n "$c" ] || return 0; live=0; [ -z "$(al_running c)" ] || live=1
            if ctl=$(al_control "$c" c); then printf '%s\n%s\n%s\n%s\n' "$(al_name "$c")" "$live" "$(al_muted "$c" "$ctl")" "$(al_level "$c" "$ctl")"; else printf '%s\n%s\n0\n-\n' "$(al_name "$c")" "$live"; fi ;;
    esac
}
snd_set() {   # snd_set out|mic LEVEL|+5|-5|mute|muted|unmuted (mute toggles)
    SND=${SND:-$(snd_tool)}
    t=$1; shift
    case $SND in
        wpctl) n=@DEFAULT_AUDIO_SINK@; [ "$t" = out ] || n=@DEFAULT_AUDIO_SOURCE@
            case $1 in
                mute) wpctl set-mute "$n" toggle ;; muted) wpctl set-mute "$n" 1 ;; unmuted) wpctl set-mute "$n" 0 ;;
                +*|-*) wpctl set-volume -l 1.0 "$n" "${1#[+-]}%${1%"${1#?}"}" ;;
                *) wpctl set-volume -l 1.0 "$n" "$1%" ;;
            esac ;;
        pactl) k=sink; n=@DEFAULT_SINK@; [ "$t" = out ] || { k=source; n=@DEFAULT_SOURCE@; }
            case $1 in
                mute) pactl "set-$k-mute" "$n" toggle ;; muted) pactl "set-$k-mute" "$n" 1 ;; unmuted) pactl "set-$k-mute" "$n" 0 ;;
                +*|-*) pactl "set-$k-volume" "$n" "${1#[+-]}%${1%"${1#?}"}" ;;   # 5%+ / 5%-
                *) pactl "set-$k-volume" "$n" "$1%" ;;
            esac ;;
        alsa) k=p; [ "$t" = out ] || k=c
            if [ -n "$(al_bt_routed "$k")" ]; then
                ctl=$(al_bt_ctl "$k") || return 1
                off=mute; on=unmute; [ "$k" = p ] || { off=nocap; on=cap; }
                case $1 in
                    mute) amixer -q -D bluealsa sset "$ctl" toggle ;; muted) amixer -q -D bluealsa sset "$ctl" "$off" ;; unmuted) amixer -q -D bluealsa sset "$ctl" "$on" ;;
                    +*|-*) amixer -q -D bluealsa sset "$ctl" "${1#[+-]}%${1%"${1#?}"}" ;;
                    *) amixer -q -D bluealsa sset "$ctl" "$1%" ;;
                esac
                return $?
            fi
            if [ "$t" = out ]; then c=$(al_out); else c=$(al_mic); fi
            [ -n "$c" ] && ctl=$(al_control "$c" "$k") || return 1
            off=mute; on=unmute; [ "$k" = p ] || { off=nocap; on=cap; }   # capture: amixer says cap and nocap, not mute
            case $1 in
                mute) amixer -q -c "$c" sset "$ctl" toggle ;; muted) amixer -q -c "$c" sset "$ctl" "$off" ;; unmuted) amixer -q -c "$c" sset "$ctl" "$on" ;;
                +*|-*) amixer -q -c "$c" sset "$ctl" "${1#[+-]}%${1%"${1#?}"}" ;;
                *) amixer -q -c "$c" sset "$ctl" "$1%" ;;
            esac ;;
        *) return 1 ;;
    esac >/dev/null 2>&1
}
snd_why() {   # snd_why out|mic LINES -> why it cannot be muted or set, from snd_out's or snd_mic's LINES; nothing when it can
    [ -n "${SND:-}" ] || { echo "no audio system found"; return 0; }
    [ -n "$2" ] || { if [ "$1" = out ]; then echo "no output found"; else echo "no microphone found"; fi; return 0; }
    if [ "$1" = out ]; then _sl=$(printf '%s\n' "$2" | sed -n 2p); else _sl=$(printf '%s\n' "$2" | sed -n 4p); fi
    [ "$_sl" != - ] && [ -n "$_sl" ] || echo "$(printf '%s\n' "$2" | sed -n 1p) has no volume control here, so it cannot be muted or set"
}
snd_settable() {   # snd_settable out|mic -> 0, or why not and exit 1
    SND=${SND:-$(snd_tool)}
    if [ "$1" = out ]; then _so=$(snd_out); else _so=$(snd_mic); fi
    _sw=$(snd_why "$1" "$_so"); [ -n "$_sw" ] || return 0
    echo "$1: $_sw"; return 1
}
snd_apply() {   # snd_apply out|mic LEVEL|muted|unmuted -> the state read back
    snd_set "$1" "$2" || { echo "$1 could not be changed; check its current state"; return 1; }
    if [ "$1" = out ]; then _sa=$(snd_out); _sl=$(printf '%s\n' "$_sa" | sed -n 2p)
    else _sa=$(snd_mic); _sl=$(printf '%s\n' "$_sa" | sed -n 4p); fi
    _sn=$(printf '%s\n' "$_sa" | sed -n 1p); _sm=$(printf '%s\n' "$_sa" | sed -n 3p)
    case $_sl:$_sm in *:0|*:1) ;; *) echo "$1 changed, but its current state could not be verified"; return 1 ;; esac
    case $_sl in ''|*[!0-9]*) echo "$1 changed, but its level could not be read back"; return 1 ;; esac
    case $2:$_sm in muted:0|unmuted:1) echo "$1 is not $2: the audio system did not take it"; return 1 ;; esac
    case $2 in muted|unmuted) ;; *)
        # mixers quantize: one point of slack
        _sd=$((_sl - $2)); [ "$_sd" -ge -1 ] && [ "$_sd" -le 1 ] || {
            echo "$1 is at $_sl%, not the requested $2%; the audio system did not take that level"; return 1;
        } ;;
    esac
    case $2 in muted|unmuted) echo "$1 $2" ;; *) echo "$1 at $_sl%" ;; esac
    [ -z "${PROVIDE_EFFECT:-}" ] || jq -cn --arg id "$1" --arg title "$_sn" --arg operation "$2" --argjson level "$_sl" --argjson muted "$_sm" \
        '{kind:"sound", id:$id, title:$title, operation:$operation, level:$level, muted:($muted == 1)}' > "$TMP/action.effect"
}
snd_adjust() {   # snd_adjust out|mic DELTA -- the level moved by DELTA
    if [ "$1" = out ]; then _sad_now=$(snd_out | sed -n 2p); else _sad_now=$(snd_mic | sed -n 4p); fi
    case $_sad_now in ''|*[!0-9]*) echo "$1: the current level could not be read; nothing changed"; return 1 ;; esac
    _sad_target=$((_sad_now + $2))
    [ "$_sad_target" -ge 0 ] || _sad_target=0
    [ "$_sad_target" -le 100 ] || _sad_target=100
    snd_apply "$1" "$_sad_target" || return 1
    printf '%s\n' "$_sad_now" > "$TMP/sound.undo"
}

# --- brightness
light_tool() {   # -> backlight | ddc | nothing
    if ls "$BAR_SYS"/class/backlight/* >/dev/null 2>&1 && command -v brightnessctl >/dev/null 2>&1; then echo backlight
    elif command -v ddcutil >/dev/null 2>&1 && [ -n "$(light_ddc_bus)" ]; then echo ddc; fi
}
light_ddc() {   # light_ddc ARGS... -- ddcutil, locked: a held key would race
    _b=$(light_ddc_bus); [ -n "$_b" ] || return 1
    if command -v flock >/dev/null 2>&1; then mkdir_private "$STATE_DIR"; flock -w 3 "$STATE_DIR/ddc.lock" ddcutil --bus "$_b" "$@"; else ddcutil --bus "$_b" "$@"; fi
}
light_ddc_bus() {   # -> the first screen's i2c bus, or nothing
    _rw=''; for _d in "$BAR_DEV"/i2c-*; do [ ! -r "$_d" ] || [ ! -w "$_d" ] || { _rw=1; break; }; done
    [ -n "$_rw" ] || return 0   # no i2c access: nothing asked
    # cached 10 minutes, 1 while a screen sleeps (DPMS)
    _cd=${XDG_RUNTIME_DIR:+$XDG_RUNTIME_DIR/spark-shell}; _cd=${_cd:-$STATE_DIR}; _f=$_cd/ddc.bus
    _ttl=600; ! grep -qx asleep "$_f" 2>/dev/null || _ttl=60
    if [ -f "$_f" ] && [ $(( $(date +%s) - $(stat -c %Y "$_f" 2>/dev/null || stat -f %m "$_f" 2>/dev/null || echo 0) )) -lt "$_ttl" ]; then grep -vx 'none\|asleep' "$_f" || :; return 0; fi
    mkdir -p "$_cd"
    { if command -v timeout >/dev/null 2>&1; then timeout 10 ddcutil detect --terse; else ddcutil detect --terse; fi; } > "$_f.out" 2>/dev/null || :
    awk '/^Display [0-9]+/ {on = 1; next} /^[A-Z]/ {on = 0} on && /I2C bus:/ {sub(/.*i2c-/, ""); print; exit}' "$_f.out" > "$_f.new"
    if [ ! -s "$_f.new" ]; then if grep -q DPMS "$_f.out"; then echo asleep; else echo none; fi > "$_f.new"; fi
    rm -f "$_f.out"; mv "$_f.new" "$_f"
    grep -vx 'none\|asleep' "$_f" || :
}
light_get() { read_once light light_get_now; }   # -> PERCENT, or nothing
light_get_now() {
    case $(light_tool) in
        backlight) brightnessctl -m -c backlight info 2>/dev/null | awk -F, '{gsub(/%/, "", $4); print $4; exit}' ;;
        ddc) _f=$STATE_DIR/light
            if [ -f "$_f" ] && [ $(( $(date +%s) - $(stat -c %Y "$_f" 2>/dev/null || stat -f %m "$_f" 2>/dev/null || echo 0) )) -lt 60 ]; then cat "$_f"; return 0; fi
            light_ddc getvcp 10 --terse 2>/dev/null | awk '$1 == "VCP" && $2 == "10" && $5 > 0 {printf "%d\n", $4 * 100 / $5 + 0.5}' > "$_f.new" && [ -s "$_f.new" ] && mv "$_f.new" "$_f" || rm -f "$_f.new"
            cat "$_f" 2>/dev/null || : ;;
    esac
}
light_set() {   # light_set N|up|down|+5|-5 -> one line
    _t=$(light_tool); [ -n "$_t" ] || { echo "no brightness to set here (a laptop's backlight, or a screen that speaks DDC/CI)"; return 1; }
    _now=$(light_get); bar_whole "$_now" || _now=50
    case ${1:-} in
        up|+5) _to=$((_now + 5)) ;; down|-5) _to=$((_now - 5)) ;;
        [0-9]|[0-9][0-9]|100) _to=$1 ;;
        *) echo "brightness takes 1 to 100, up or down"; return 1 ;;
    esac
    [ "$_to" -le 100 ] || _to=100; [ "$_to" -ge 1 ] || _to=1   # a screen at 0 looks off
    case $_t in
        backlight) brightnessctl -q -c backlight set "$_to%" >/dev/null 2>&1 || { echo "brightnessctl could not set it (the video group, a login again)"; return 1; } ;;
        ddc) light_ddc setvcp 10 "$_to" --noverify >/dev/null 2>&1 || { echo "the screen took no brightness over DDC/CI"; return 1; }
            mkdir_private "$STATE_DIR"; echo "$_to" > "$STATE_DIR/light" ;;
    esac
    bar_redraw
    echo "brightness at $_to%"
}
kb_active() { read_once kb.active kb_active_now; }   # -> the layout in use, by its KEYBOARD word
kb_active_now() {
    [ "$(printf '%s\n' $KEYBOARD | grep -c .)" -gt 1 ] || return 0
    _i=$(kb_names | cut -f1); bar_whole "$_i" || _i=0
    printf '%s\n' $KEYBOARD | sed -n "$((_i + 1))p"
}

# --- the line
bar_kw() { _kw=1; [ -z "$_bw" ] || _kw=${#1}; }   # bar_kw SIGN -> _kw, its cells: one for a sign, its letters for a word
bar_failed() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-bar.failed.$1"; }   # bar_failed out|mic -> the mark that its last direct change failed; the next line says so, on spark's bar
bar_snd() { if snd_set "$@"; then rm -f "$(bar_failed "$1")"; else mkdir_private "${XDG_RUNTIME_DIR:-$STATE_DIR}"; : > "$(bar_failed "$1")"; fi; }   # bar_snd out|mic CHANGE -- a click's or a key's change; one that failed is marked, the next that works clears it
# sound, read for either bar: _au its lines (nothing: no device), _aul the level (nothing: none to read), m 1 when
# muted, live 1 while something records, _auy why it cannot be muted or set (nothing: it can), _aut its label
bar_audio_read() {   # bar_audio_read out|mic
    if [ "$1" = out ]; then _aun=output; _au=$(snd_out); _aul=$(printf '%s\n' "$_au" | sed -n 2p); m=$(printf '%s\n' "$_au" | sed -n 3p); live=0
    else _aun=microphone; _au=$(snd_mic); live=$(printf '%s\n' "$_au" | sed -n 2p); m=$(printf '%s\n' "$_au" | sed -n 3p); _aul=$(printf '%s\n' "$_au" | sed -n 4p); fi
    case $_aul in ''|-|*[!0-9]*) _aul='' ;; esac
    _aut="$_aun $_aul%"; [ "$m" != 1 ] || _aut="$_aun muted"
    _auy=$(snd_why "$1" "$_au"); [ -z "$_auy" ] || _aut="$_aun not available: $_auy"
    [ "$live" != 1 ] || _aut="$_aut, recording"
}
bar_audio() {   # bar_audio out|mic -- its blocks on sway's bar: the sign when there is a device, the gauge when it has a level
    bar_audio_read "$1"; [ -n "$_au" ] || return 0
    if [ "$1" = out ]; then k=$k_out; _auo=$k_out_off; else k=$k_mic; _auo=$k_mic_off; fi
    bar_kw "$k"; _auw=$_kw; [ "$1" != mic ] || [ -z "$_bw" ] || _auw=$((_kw + 2))   # mic in words: the dot beside it while it records
    c=$HEX_ACCENT; [ "$m" != 1 ] || { k=$_auo; c=$HEX_MUTED; }
    _aus=ok; [ -z "$_auy" ] || _aus=unavailable
    [ "$live" != 1 ] || { c=$HEX_ANSI_1; k=$PANEL_DOT; [ -z "$_bw" ] || k="mic $PANEL_DOT"; }   # recording: a red dot
    gap=$BAR_GAP; [ -z "$_aul" ] || gap=6   # the gauge close to its sign
    bar_add "$(bar_block "$1" name "$(bar_span "$c" "$k")" "$_auw" "$_aut" "$gap" "state=$_aus")"
    [ -z "$_aul" ] || bar_add "$(bar_block "$1" gauge "$(bar_gauge "$_aul" "$m")" 5 "$_aut" '' "control=level state=$_aus")"
}

# --- the facts: the line for spark's bar (SPARK_BAR), no markup and no color in it: what each module is, for the bar to
# draw in its own look. Sway's bar, where spark's cannot run, has bar_line's blocks as before

# the look, the line's first object: the colors as they are now, so a theme change and a preview show with no start, the
# glyph family's gauge pair and the motion. Each value a string, a color its six hex digits; the muted is the palette's
# own, the dim tone, and the alert its red
bar_look() {
    _blm=yes; [ "$(bar_style BAR_MOTION yes | tr -d '"')" != no ] || _blm=no
    _blo=$(printf '%s' "${_blw:-${BAR_FONT:-}}" | tr -d '"\\'); [ -z "$_blo" ] || _blo=",\"font\":\"$_blo\""   # spark's bar's font too: it wears a new one at once (bar_font_follow)
    printf '{"name":"look","fg":"%s","accent":"%s","muted":"%s","ground":"%s","lit":"%s","attention":"%s","alert":"%s","alpha":"%s","full":"%s","light":"%s","motion":"%s","ink":"%s"%s}' \
        "$HEX_FG" "$HEX_ACCENT" "$HEX_MUTED" "$HEX_BG" "$PANEL_HI" "${PANEL_ATTENTION:-$HEX_ANSI_3}" "$HEX_ANSI_1" "$ALPHA" "$FAM_ON" "$FAM_OFF" "$_blm" "${PANEL_INK:-$HEX_BG}" "$_blo"
}
# bar_sign GLYPH WORD [ICON] -> _bg, a module's sign: its glyph, or its word where the bar is in words; and _bi, its
# icon's name, which spark's bar draws in the glyph's place (component/bar/icons.py has the drawings); none in words
bar_sign() { _bg=$1; _bi=${3:-}; [ -z "$_bw" ] || { _bg=$2; _bi=''; }; }
# a fact, one module's object: SIGN and the icon bar_sign named last, then TEXT in the CELLS kept for it, its widest;
# STATE is ok, muted, off, missing, wrong, asks or records; LEVEL, 0 to 100, where the module has one, and SET, true where the bar can set it; LABEL is
# the module and its state in words. Its group and its toggle are the table's (src/arrange.sh): a toggle is true where
# a click on the sign or the text changes the module in place and opens nothing. Pinned and gauge are the config's
# words: a pinned level's number is on the bar, and its gauge too where gauge says so. UNIT follows the number where it
# is not the percent sign (v0.176): the temperature's degrees
bar_fact() {   # bar_fact NAME SIGN TEXT CELLS STATE LABEL [LEVEL [SET [UNIT]]] -- added to the line, unless the module is hidden
    _bfi=${_bi:-}; _bi=''   # the icon is this fact's alone: the next one names its own, or has none
    case " $_hidden " in *" $1 "*) return 0 ;; esac
    arrange_group "$1" || _ag=pad   # the pad's room is no module of the table
    _bfl=''; [ -z "${7:-}" ] || { _bfl=$7; [ "$_bfl" -le 100 ] || _bfl=100; _bfl=",\"level\":$_bfl"; }
    _bfb=false; [ "$1" != clock ] || _bfb=true   # the time alone is bold
    _bfp=false; case " $_pinned " in *" $1 "*) _bfp=true ;; esac
    _bfq=false; case " $_gauged " in *" $1 "*) _bfq=true ;; esac
    _bfg=false; case " $BAR_TOGGLES " in *" $1 "*) _bfg=true ;; esac
    _bfu=''; [ -z "${9:-}" ] || _bfu=",\"unit\":\"$9\""   # the table's own sign, never a program's words
    bar_str "$2"; _bfs=$_bs; bar_str "$3"; _bft=$_bs; bar_str "$6"
    line="$line,{\"name\":\"$1\",\"group\":\"$_ag\",\"sign\":\"$_bfs\",\"icon\":\"$_bfi\",\"text\":\"$_bft\",\"cells\":$4,\"bold\":$_bfb,\"state\":\"$5\"$_bfl,\"set\":${8:-false},\"pinned\":$_bfp,\"gauge\":$_bfq$_bfu,\"label\":\"$_bs\",\"toggle\":$_bfg}"
}
# here: 0 where this machine has the module, whether or not it has something to say now (the table's third function)
bar_here_always() { :; }
bar_here_media() { media_here; }
bar_here_lan() { [ -n "$(bar_wired)" ]; }
bar_here_bt() { ls -d "$BAR_SYS"/class/bluetooth/hci* >/dev/null 2>&1; }
bar_here_wifi() { [ -n "$(bar_wireless)" ]; }
bar_here_light() { case $(light_get) in ''|*[!0-9]*) return 1 ;; esac; }
bar_here_kb() { [ -n "$(kb_active)" ]; }
bar_here_bat() { [ -n "$(bar_power)" ]; }
bar_here_cpu() { bar_cpu; }
bar_here_memory() { bar_memory; }
bar_here_temp() { bar_temp; }   # a machine with no sensor has none, in home as on the bar
bar_here_disk() { bar_disk; }
bar_here_notifications() { notify_up; }
bar_fact_pad() {   # the windows that wait on the pad, and how many; off while the pad is hidden. While the pad is on the bar and in sight it says itself there, and spark's bar is told to keep its room (v0.166)
    _pdn=$(winpad_count); [ "${_pdn:-0}" -gt 0 ] 2>/dev/null || return 0
    if [ "$(bar_style WINPAD_PLACE bar)" = bar ] && ! winpad_hidden; then   # the place as the config has it now: a drag changes it while this loop runs
        [ -z "${SPARK_BAR:-}" ] || bar_fact room '' '' "$_pdn" ok "the pad on the bar, $_pdn windows"   # drawn as nothing: its grip and one cell kept before the bar's own modules; its cells say the windows, for the room what plays leaves them
        return 0
    fi
    bar_sign "$BAR_PAD" pad pad; _pdw=2; [ "${#_pdn}" -le 2 ] || _pdw=${#_pdn}
    if winpad_hidden; then bar_fact pad "$_bg" "$_pdn" "$_pdw" off "pad hidden, $_pdn windows"
    else bar_fact pad "$_bg" "$_pdn" "$_pdw" ok "pad, $_pdn windows"; fi
}
bar_fact_lan() {   # the wire: wrong when it is down
    bar_sign "$BAR_LAN" lan lan
    case $(bar_lan) in
        up*) bar_fact lan "$_bg" '' 0 ok 'lan connected' ;;
        down) bar_fact lan "$_bg" '' 0 wrong 'lan not connected' ;;
    esac
}
# bluetooth: ok with a device connected, its icon with a dot at each side; on with none, the same sign and the icon with
# no dots, missing; off, the hollow star and the icon drawn thin
bar_fact_bt() {
    bt=$(bar_bt)
    case $bt in
        name*) bar_sign "$BAR_BT" bt bt; bar_fact bt "$_bg" '' 0 ok "bluetooth ${bt#name } connected" ;;
        on) bar_sign "$BAR_BT" bt bt-idle; bar_fact bt "$_bg" '' 0 missing 'bluetooth on' ;;
        off) bar_sign "$BAR_BT_OFF" bt bt-off; bar_fact bt "$_bg" '' 0 off 'bluetooth off' ;;
    esac
}
bar_fact_wifi() {   # wifi: its signal a level the bar reads and cannot set, and its icon's bands lit by it; off, with no level, while it is not connected
    wifi=$(bar_wifi_pct)
    if [ -n "$wifi" ]; then
        _wfi=wifi; [ "${wifi%% *}" -ge 67 ] 2>/dev/null || _wfi=wifi-fair; [ "${wifi%% *}" -ge 34 ] 2>/dev/null || _wfi=wifi-weak
        bar_sign "$BAR_WIFI" wifi "$_wfi"; bar_fact wifi "$_bg" '' 0 ok "wifi ${wifi%% *}%" "${wifi%% *}"
    elif [ -n "$(bar_wireless)" ]; then bar_sign "$BAR_WIFI" wifi wifi-off; bar_fact wifi "$_bg" '' 0 off 'wifi not connected'; fi
}
# what plays, on spark's bar alone: the sign, hollow while it is paused, then the artist and the title in a window of
# 24 cells whatever their length, so the sign and what stands beside it never move with a title. The line says the
# whole title, 100 characters at most, and the bar rolls a longer one through the window (v0.171). No module with no
# player. Its tone is the muted one while paused
bar_fact_media() {
    _mdl=$(media_now); [ -n "$_mdl" ] || return 0
    _mdt=$(printf '%s' "$_mdl" | cut -f3 | cut_chars 100); _mdw=$(printf '%s' "$_mdt" | cut_chars 60)
    case $_mdl in
        *"${TAB}Paused${TAB}"*) bar_sign "$BAR_PLAY_OFF" media media-paused; bar_fact media "$_bg" "$_mdt" 24 muted "paused: $_mdw" ;;
        *) bar_sign "$BAR_PLAY" media media; bar_fact media "$_bg" "$_mdt" 24 ok "playing: $_mdw" ;;
    esac
}
# sound's two are always on the line, with a level, 0 where none is read, so a pinned control keeps its cells: the hollow
# sign while muted, and in words, where no word is hollow, off, so the tone says it; missing with no device or no level
# to set; the dot while something records; wrong after a change that failed
bar_fact_audio() {   # bar_fact_audio out|mic
    bar_audio_read "$1"
    if [ "$1" = out ]; then _aug=$BAR_OUT; _auo=$BAR_OUT_OFF; else _aug=$BAR_MIC; _auo=$BAR_MIC_OFF; fi
    _aus=ok; _auc=true; _aui=$1
    [ "$m" != 1 ] || { _aus=muted; _aug=$_auo; _aui=$1-muted; [ -z "$_bw" ] || _aus=off; }
    [ -z "$_auy" ] || { _aus=missing; _aug=$_auo; _aui=$1-muted; _auc=false; }
    [ "$live" != 1 ] || { _aus=records; _aug=$PANEL_DOT; _aui=$1; }   # the icon stays the microphone, in red
    [ ! -e "$(bar_failed "$1")" ] || { _aus=wrong; _aut="$_aun could not be changed"; }
    bar_sign "$_aug" "$1" "$_aui"
    bar_fact "$1" "$_bg" '' 0 "$_aus" "$_aut" "${_aul:-0}" "$_auc"
}
bar_fact_out() { bar_fact_audio out; }
bar_fact_mic() { bar_fact_audio mic; }
bar_fact_due() {   # a reminder due: its sign alone, asking
    due=$(rem_due 2>/dev/null || :); [ -n "$due" ] || return 0
    bar_sign "$BAR_DUE" due due
    bar_fact due "$_bg" '' 0 asks "reminder due: $(printf '%s' "${due#*"$TAB"}" | cut_chars 28)"
}
bar_fact_light() {   # the screen's brightness, a level the bar sets
    lt=$(light_get); case $lt in ''|*[!0-9]*) return 0 ;; esac
    bar_sign "$BAR_LIGHT" light light
    bar_fact light "$_bg" '' 0 ok "brightness $lt%" "$lt" true
}
bar_fact_kb() {   # the keyboard's layout in use, where there is more than one
    kb=$(kb_active); [ -n "$kb" ] || return 0
    bar_sign "$BAR_KB" kb kb; _kbw=0; for _kbl in $KEYBOARD; do [ "${#_kbl}" -le "$_kbw" ] || _kbw=${#_kbl}; done   # the widest layout's name
    bar_fact kb "$_bg" "$kb" "$_kbw" ok "keyboard $kb"
}
# the battery: its icon, full from 75, low under 15, a bolt while it charges, and its number; wrong when low. In words
# no icon says it charges: a plus after the number does
bar_fact_bat() {
    bat=$(bar_power); [ -n "$bat" ] || return 0
    cap=${bat%% *}; stt=${bat#* }; _bts=ok; _btt="$cap%"; _btl="battery $cap%"; _btc=4; _bti=battery-half
    [ "$cap" -lt 75 ] || _bti=battery-full
    [ "$stt" != Charging ] || { _bti=battery-charging; _btl="$_btl charging"; }
    [ "$cap" -ge 15 ] || [ "$stt" = Charging ] || { _bts=wrong; _bti=battery-low; _btl="$_btl low"; }
    [ -z "$_bw" ] || { _btc=5; [ "$stt" != Charging ] || _btt="$_btt+"; }
    bar_sign '' bat "$_bti"
    bar_fact bat "$_bg" "$_btt" "$_btc" "$_bts" "$_btl"
}
# the vitals: each its icon, and its number a level the bar reads and cannot set; wrong from its limit on, the processor
# and the memory at 90 in a hundred, the disk at 90, the heat at 85 degrees. A hidden one is not read at all, and one
# that cannot be read says nothing: a machine with no sensor has no temperature
bar_vital() {   # bar_vital NAME GLYPH WORD LABEL LIMIT [UNIT] -- the fact of _vl
    bar_sign "$2" "$3" "$1"; _vs=ok; [ "$_vl" -lt "$5" ] || _vs=wrong
    bar_fact "$1" "$_bg" '' 0 "$_vs" "$4" "$_vl" false "${6:-}"
}
bar_fact_cpu() { case " $_hidden " in *' cpu '*) return 0 ;; esac; bar_cpu || return 0; bar_vital cpu "$BAR_CPU" cpu "cpu $_vl%" 90; }
bar_fact_memory() { case " $_hidden " in *' memory '*) return 0 ;; esac; bar_memory || return 0; bar_vital memory "$BAR_MEMORY" memory "memory $_vl% in use" 90; }
bar_fact_temp() { case " $_hidden " in *' temp '*) return 0 ;; esac; bar_temp || return 0; bar_vital temp "$BAR_TEMP" temp "temperature $_vl$BAR_DEGREES" 85 "$BAR_DEGREES"; }
bar_fact_disk() { case " $_hidden " in *' disk '*) return 0 ;; esac; bar_disk || return 0; bar_vital disk "$BAR_DISK" disk "disk $_vl% full" 90; }
bar_fact_clock() {   # the time alone: 21:41 in five cells, 12:41 PM in eight
    _ct=$(clock_text); bar_cells "$_ct"; [ "$_bc" -ge 5 ] || _bc=5; [ "$_bc" -le 5 ] || [ "$_bc" -ge 8 ] || _bc=8
    bar_fact clock '' "$_ct" "$_bc" ok "time $_ct"
}
# always there where the notifications can show, a session bus and what the server takes: the flag, solid while some
# wait and hollow with none, or the sign of do not disturb, and how many nobody looked at
bar_fact_notifications() {
    notify_up || return 0
    _nu=$(notify_unseen); [ "${_nu:-0}" -le 9 ] || _nu='9+'; [ "${_nu:-0}" != 0 ] || _nu=''
    if notify_dnd; then bar_sign "$BAR_DND" quiet quiet; _nl='do not disturb'
    else _nfi=flag-none; [ -z "$_nu" ] || _nfi=flag; bar_sign "$BAR_NOTE" notes "$_nfi"; _nl=notifications; fi
    bar_fact notifications "$_bg" "$_nu" 2 ok "$_nl${_nu:+, $_nu not seen}"
}
bar_facts() {   # -> the line for spark's bar: the look, then a fact a module, in the arrangement's order
    SND=$(snd_tool)
    # read each line: a change in Settings, a move, a pin or a hide shows at the next
    _bw=''; [ "$(bar_style BAR_GLYPHS signs)" != words ] || _bw=1
    family_set "$(bar_style GLYPH_FAMILY stone)"
    bar_signs
    arrange_read
    line=$(bar_look)
    for _bfm in $_order; do arrange_says "$_bfm"; "$_as"; done   # each module says itself, by the function its row names
    printf '[%s],\n' "$line"
}
bar_line() {   # -> a refresh's JSON array: the facts for spark's bar, the blocks sway's bar draws otherwise. Run in a subshell: what it sets ends with it
    [ -z "${SPARK_BAR:-}" ] || { bar_facts; return; }
    line=''; group=''
    bar_add() { group="${group:+$group,}$1"; }
    bar_group() { [ -z "$group" ] || { line="${line:+$line,}${group%\"separator_block_width\":*}\"separator_block_width\":$BAR_GROUP_GAP}"; group=''; }; }   # the last block takes BAR_GROUP_GAP
    SND=$(snd_tool)
    # read each line: a Settings change shows at once
    _bw=''; [ "$(bar_style BAR_GLYPHS signs)" != words ] || _bw=1
    family_set "$(bar_style GLYPH_FAMILY stone)"
    bar_signs
    if [ -n "$_bw" ]; then
        k_lan=lan k_bt=bt k_bt_off='bt off' k_wifi=wifi k_out=out k_out_off=out k_mic=mic k_mic_off=mic k_light=light k_kb=kb k_due=due k_dnd='do not disturb' k_note=new k_pad=pad
    else
        k_lan=$BAR_LAN k_bt=$BAR_BT k_bt_off=$BAR_BT_OFF k_wifi=$BAR_WIFI k_out=$BAR_OUT k_out_off=$BAR_OUT_OFF k_mic=$BAR_MIC k_mic_off=$BAR_MIC_OFF k_light=$BAR_LIGHT k_kb=$BAR_KB k_due=$BAR_DUE k_dnd=$BAR_DND k_note=$BAR_NOTE k_pad=$BAR_PAD
    fi
    # the pad
    _pdn=$(winpad_count)
    if [ "${_pdn:-0}" -gt 0 ] 2>/dev/null; then
        _pdc=$HEX_MUTED; _pdl="pad, $_pdn windows"; ! winpad_hidden || { _pdc=$HEX_ACCENT; _pdl="pad hidden, $_pdn windows"; }
        bar_kw "$k_pad"; _pdw=2; [ "${#_pdn}" -le 2 ] || _pdw=${#_pdn}
        bar_add "$(bar_block pad '' "$(bar_span "$_pdc" "$k_pad") $_pdn" "$((_kw + 1 + _pdw))" "$_pdl" '' control=toggle)"; bar_group
    fi
    # connections
    lan=$(bar_lan); bar_kw "$k_lan"
    case $lan in
        up*) bar_add "$(bar_block lan '' "$(bar_span "$HEX_ACCENT" "$k_lan")" "$((_kw + 2))" 'lan connected')" ;;
        down) bar_add "$(bar_block lan '' "$(bar_span "$HEX_ANSI_1" "$k_lan $PANEL_WARN")" "$((_kw + 2))" 'lan not connected')" ;;
    esac
    bt=$(bar_bt); bar_kw "$k_bt_off"
    case $bt in
        name*) bar_add "$(bar_block bt '' "$(bar_span "$HEX_ACCENT" "$k_bt")" "$_kw" "bluetooth ${bt#name } connected")" ;;
        on) bar_add "$(bar_block bt '' "$(bar_span "$HEX_MUTED" "$k_bt")" "$_kw" 'bluetooth on')" ;;
        off) bar_add "$(bar_block bt '' "$(bar_span "$HEX_MUTED" "$k_bt_off")" "$_kw" 'bluetooth off')" ;;
    esac
    wifi=$(bar_wifi_pct); bar_kw "$k_wifi"
    if [ -n "$wifi" ]; then
        bar_add "$(bar_block wifi name "$(bar_span "$HEX_ACCENT" "$k_wifi")" "$_kw" "wifi ${wifi%% *}%" 6)"
        bar_add "$(bar_block wifi gauge "$(bar_gauge "${wifi%% *}" 0)" 5 "wifi ${wifi%% *}%")"
    elif [ -n "$(bar_wireless)" ]; then bar_add "$(bar_block wifi name "$(bar_span "$HEX_MUTED" "$k_wifi")" "$_kw" 'wifi not connected')"; fi
    bar_group
    # sound
    bar_audio out
    bar_audio mic
    bar_group
    # a reminder due
    due=$(rem_due 2>/dev/null || :)
    if [ -n "$due" ]; then
        due=$(printf '%s' "${due#*"$TAB"}" | cut_chars 28); bar_kw "$k_due"
        bar_add "$(bar_block due '' "$(bar_span "$HEX_ACCENT" "$k_due") $(bar_esc "$due")" "$((_kw + 29))" "reminder due: $due")"; bar_group
    fi
    # notifications
    if notify_up; then
        _nu=$(notify_unseen); [ "${_nu:-0}" -le 9 ] || _nu='9+'
        if notify_dnd; then
            bar_kw "$k_dnd"
            if [ "${_nu:-0}" = 0 ]; then bar_add "$(bar_block notifications dnd "$(bar_span "$HEX_MUTED" "$k_dnd")" "$_kw" 'do not disturb')"
            else bar_add "$(bar_block notifications dnd "$(bar_span "$HEX_MUTED" "$k_dnd")" "$_kw" 'do not disturb' 6)"; fi
        fi
        bar_kw "$k_note"
        [ "${_nu:-0}" = 0 ] || bar_add "$(bar_block notifications count "$(bar_span "$HEX_ACCENT" "$k_note $_nu")" "$((_kw + 3))" "notifications, $_nu not seen")"
        bar_group
    fi
    # the seat
    lt=$(light_get)
    if bar_whole "$lt"; then
        bar_kw "$k_light"
        bar_add "$(bar_block light name "$(bar_span "$HEX_ACCENT" "$k_light")" "$_kw" "brightness $lt%" 6)"
        bar_add "$(bar_block light gauge "$(bar_gauge "$lt" 0)" 5 "brightness $lt%" '' control=level)"
    fi
    kb=$(kb_active)
    if [ -n "$kb" ]; then
        bar_kw "$k_kb"; _kbw=0; for _kbl in $KEYBOARD; do [ "${#_kbl}" -le "$_kbw" ] || _kbw=${#_kbl}; done   # the widest layout's name
        bar_add "$(bar_block kb '' "$(bar_span "$HEX_MUTED" "$k_kb") $(bar_esc "$kb")" "$((_kw + 1 + _kbw))" "keyboard $kb" '' control=toggle)"
    fi
    bar_group
    # power
    bat=$(bar_power)
    if [ -n "$bat" ]; then
        cap=${bat%% *}; stt=${bat#* }; plus=''; c=$HEX_FG; _btl="battery $cap%"
        [ "$stt" != Charging ] || { plus=$(bar_span "$HEX_ACCENT" +); _btl="$_btl charging"; }
        [ "$cap" -ge 15 ] || [ "$stt" = Charging ] || { c=$HEX_ANSI_1; _btl="$_btl low"; }
        if [ -n "$_bw" ]; then bar_add "$(bar_block bat '' "$(bar_span "$HEX_MUTED" bat) $(bar_span "$c" "$cap")$plus" 8 "$_btl")"
        else bar_add "$(bar_block bat '' "$(bar_gauge "$cap" 0 4 "$c") $(bar_span "$c" "$cap")$plus" 9 "$_btl")"; fi
    fi
    # the vitals spark's bar was set to show (sway's bar sets none): the sign muted, the number, red from its limit on
    _hidden=''; arrange_read
    for _bvm in cpu memory temp disk; do
        case " $_hidden " in *" $_bvm "*) continue ;; esac
        "bar_$_bvm" || continue
        _bvu=%; _bvc=1; _bvh=90; _bvl="$_bvm $_vl%"
        case $_bvm in
            cpu) _bvk=$BAR_CPU ;; memory) _bvk=$BAR_MEMORY; _bvl="memory $_vl% in use" ;; disk) _bvk=$BAR_DISK; _bvl="disk $_vl% full" ;;
            temp) _bvk=$BAR_TEMP; _bvu=$BAR_DEGREES; _bvc=2; _bvh=85; _bvl="temperature $_vl$BAR_DEGREES" ;;
        esac
        [ -z "$_bw" ] || _bvk=$_bvm
        c=$HEX_FG; [ "$_vl" -lt "$_bvh" ] || c=$HEX_ANSI_1; bar_kw "$_bvk"
        bar_add "$(bar_block "$_bvm" '' "$(bar_span "$HEX_MUTED" "$_bvk") $(bar_span "$c" "$_vl$_bvu")" "$((_kw + 4 + _bvc))" "$_bvl")"   # the sign, a cell, three digits and the unit
    done
    bar_group
    # the date and the time, one block
    _cd=$(date '+%a %d %b'); _ct=$(clock_text); bar_cells "$_cd $_ct"
    bar_add "$(bar_block clock '' "$(bar_span "$HEX_MUTED" "$_cd") $_ct" "$_bc" "date $_cd, time $_ct")"
    bar_add "$(bar_block logo '' "$(bar_span "$HEX_ANSI_3" "$PANEL_PROMPT")" 1 home)"
    bar_group
    printf '[%s],\n' "$line"
}
# a click, from either bar. INSTANCE is the part: on spark's bar name (the sign), gauge, pct (the number) or text. A
# module's click is its own function, the one its row names (src/arrange.sh): bar_click_X NAME INSTANCE BUTTON RELX WIDTH
bar_click_level() {   # bar_click_level RELX WIDTH -> l, the level a click there on a gauge asks for, a step of five; 1 on a gauge of no width
    [ "$2" -gt 0 ] || return 1
    l=$(( ($1 * 100 / $2 + 2) / 5 * 5 )); [ "$l" -le 100 ] || l=100; [ "$l" -ge 0 ] || l=0
}
bar_click_open() { [ "$3" != 1 ] || bar_panel_open "$1"; }   # a module with nothing to set on the bar: its section
bar_click_pad() { [ "$3" != 1 ] || sh "$REPO/spark-shell" desktop pad toggle >/dev/null 2>&1 || :; }
bar_click_due() { [ "$3" != 1 ] || bar_panel_open reminders; }
bar_click_media() {   # the sign and the text play or pause; the wheel skips, up to the next track and down to the one before
    case $3 in 1) media_act toggle >/dev/null 2>&1 || : ;; 4) media_act next >/dev/null 2>&1 || : ;; 5) media_act previous >/dev/null 2>&1 || : ;; esac
}
bar_click_sound() {   # out and mic: a gauge sets the level, the wheel takes five, the middle button mutes; the right one too on sway's bar, where it opens nothing (bar_click)
    case $2:$3 in
        gauge:1) bar_click_level "$4" "$5" || return 0; bar_snd "$1" "$l" ;;
        name:1) if [ "$1" = out ] && [ -n "${SPARK_BAR:-}" ]; then bar_snd out mute; else bar_panel_open "$1"; fi ;;   # on spark's bar out's sign mutes and its number opens the section
        *:4) bar_snd "$1" +5 ;;
        *:5) bar_snd "$1" -5 ;;
        *:2|*:3) bar_snd "$1" mute ;;
        *:1) bar_panel_open "$1" ;;
    esac
}
bar_click_light() {   # a gauge sets the brightness, the wheel steps it; its sign and its number open the display section
    case $2:$3 in
        gauge:1) bar_click_level "$4" "$5" || return 0; light_set "$l" >/dev/null || : ;;
        *:4) light_set up >/dev/null || : ;;
        *:5) light_set down >/dev/null || : ;;
        *:1) bar_panel_open display ;;
    esac
}
bar_click_kb() { [ "$3" != 1 ] || wm_kb_layout next >/dev/null 2>&1 || :; }
bar_click_vital() { [ "$3" != 1 ] || bar_panel_open system; }   # a vital, any part of it: home's system place, what uses the processor, the memory and the disk
bar_click_notifications() { [ "$3" != 1 ] || { notify_seen; bar_panel_open notifications; }; }
# a module or its group let go at another place on spark's bar, or stepped there by a key: the move in the verb's own
# words, a colon between, made by the verb's own function. The bar drew the new order at the drop; one that cannot be
# made says why in a notification, and the bar's next line puts the module back
bar_moved() {   # bar_moved WHAT:before|after:OTHER
    _bmw=${1%%:*}; _bmr=${1#*:}; _bms=${_bmr%%:*}; _bmo=${_bmr#*:}
    case $_bms in before|after) ;; *) return 0 ;; esac
    _bmx=$(arrange_move "$_bmw" "$_bms" "$_bmo" 2>&1) || notify_send bar 'Bar: the move was not made' "${_bmx#spark-shell bar: }"
}
bar_click() {   # bar_click NAME INSTANCE BUTTON RELX WIDTH X; 4 and 5 are the wheel
    bar_whole "$4" && bar_whole "$5" || return 0
    case $1:$2:$3 in
        div:*) ;;
        move:*:1) bar_moved "$2" ;;
        move:*) ;;
        # the bar dragged to its screen's other half and let go: it stands there, kept in the config. Run in a session
        # of its own: the bar it moves is this loop's own, and ends it
        bar:top:1|bar:bottom:1) if command -v setsid >/dev/null 2>&1; then setsid sh "$REPO/spark-shell" bar "$2" </dev/null >/dev/null 2>&1 &
            else ( trap '' HUP; sh "$REPO/spark-shell" bar "$2" </dev/null >/dev/null 2>&1 & ); fi ;;
        bar:*) ;;
        logo:*:1) bar_panel_open '' ;;
        # the right button on a module of spark's bar, and F9 with the keys on it: home's bar section, where its row
        # is. Sway's own bar keeps what the button did: it has no arrangement
        *:*:3) if ! arrange_row "$1"; then :; elif [ -n "${SPARK_BAR:-}" ]; then bar_panel_open bar; else "$_ac" "$1" "$2" "$3" "$4" "$5"; fi ;;
        *) if arrange_row "$1"; then "$_ac" "$1" "$2" "$3" "$4" "$5"; elif [ "$3" = 1 ]; then bar_panel_open "$1"; fi ;;
    esac
}
bar_clicks() {   # the bar's clicks on stdin, as sway's bar writes them: `[` then one `,{...}` a line
    while IFS= read -r c; do
        c=${c#,}; [ -n "$c" ] && [ "$c" != '[' ] || continue
        # shellcheck disable=SC2046   # the six fields, split on purpose
        set -- $(printf '%s' "$c" | jq -r 'def w: if . == null or . == "" then "-" else . end; [(.name | w), (.instance | w), .button // 0, .relative_x // 0, .width // 0, .x // 0] | @tsv' 2>/dev/null) || continue
        [ $# -ge 6 ] || continue
        bar_click "$1" "$2" "$3" "$4" "$5" "$6"
        kill -USR1 "$$" 2>/dev/null || :
    done
    # the pipe's end: the bar that held it is gone, whatever its name, and the loop ends now (v0.176). A file or
    # /dev/null read to its end is no bar
    [ -z "${_bar_pipe:-}" ] || kill -TERM "$$" 2>/dev/null || :
}
bar_status() {   # bar_status [--once]
    [ "$OS" != Darwin ] || refuse_in bar "not on macOS, which has its own desktop"
    # spark-bar's word stays this loop's, a variable not exported: what the loop starts (home at a click, the pad, bar
    # again) is no bar's line. Nor does it carry the arrangement as this loop started with it: each line reads the
    # config's, and so does what it starts
    _bsb=${SPARK_BAR:-}; unset SPARK_BAR BAR_PINS BAR_HIDE BAR_ORDER BAR_GAUGES; SPARK_BAR=$_bsb
    # the bar that started this, which its lines and every part go with: spark's, or sway's own above a shell or more,
    # else whatever started it. A loop whose bar had another name (v0.175) watched none, and outlived a bar that ended
    # without telling its group (CI's Fedora row)
    _bar_of=$PPID
    [ -n "$SPARK_BAR" ] || { _bsp=$PPID; for _bsi in 1 2 3 4; do
        if [ "$(cat "/proc/$_bsp/comm" 2>/dev/null)" = swaybar ]; then _bar_of=$_bsp; break; fi
        _bsp=$(sed 's/.*) //' "/proc/$_bsp/stat" 2>/dev/null | cut -d' ' -f2); [ "${_bsp:-1}" -gt 1 ] 2>/dev/null || break
    done; }
    _bar_pipe=''; [ ! -p /dev/stdin ] || _bar_pipe=1   # the clicks come on a pipe from the bar: its end is the bar's
    theme_load; al_mend_file
    if [ "${1:-}" = --once ]; then bar_line | sed 's/,$//'; return 0; fi
    command -v jq >/dev/null 2>&1 || echo "spark-shell bar status: jq is not installed, so the bar takes no clicks (spark-shell on)" >&2
    # This process takes the signals and, from its first trap on, expands no command substitution: the lines are a
    # child's work, and the child holds no trap. bash 5.2 runs a pending trap inside the parse of a command substitution,
    # the trap's text fails to parse there and the shell ends (5.3 does not): a loop that took its redraw as a trap
    # ended by itself where sh is bash 5.2, at a click or a turn of the wheel. A redraw asked for is a file the child
    # looks for, and its one-second sleep ended. The signal is caught, never ignored: what is ignored here stays
    # ignored in every program a click starts, and a status loop among them could not take its redraw
    mkdir_private "$STATE_DIR"
    reader=''; watcher=''; follower=''; loop=''
    _bsw=0; wm_session || _bsw=1
    : > "$TMP/bar.sleeper"
    trap 'bar_ask' USR1
    trap 'bar_status_end; exit 0' INT TERM HUP PIPE
    printf '%s\n' "$$" > "$BAR_PID"   # after the traps: a redraw may be asked for at once
    printf '{"version":1,"click_events":true}\n[\n' || { bar_pid_drop; return 0; }   # no bar reads: a write that fails ends it here
    exec 3<&0; bar_clicks <&3 &   # a background job's stdin is /dev/null in dash
    reader=$!
    [ "$_bsw" = 1 ] || { bar_ws_watch </dev/null & watcher=$!; }
    : > "$TMP/bar.media"
    [ -z "$SPARK_BAR" ] || ! media_here || { bar_media_watch </dev/null & follower=$!; }   # sway's own bar shows no media
    bar_status_lines &
    loop=$!
    while :; do   # a redraw asked for ends the wait with a status past 128, and so does a loop a signal ended: the second is gone
        _bsl=0; wait "$loop" 2>/dev/null || _bsl=$?
        [ "$_bsl" -gt 128 ] && kill -0 "$loop" 2>/dev/null || break
    done
    bar_status_end
}
bar_ask() {   # SIGUSR1: a redraw asked for. The file says so to a line being drawn; the sleep ended wakes a loop that waits. No program run, no substitution
    : > "$TMP/bar.asked"
    _bas=''; read -r _bas 2>/dev/null < "$TMP/bar.sleeper" || :
    [ -z "$_bas" ] || kill "$_bas" 2>/dev/null || :
}
bar_status_end() {   # the lines, their sleep, and every part (bar_parts) ended; the pid file dropped
    trap '' USR1 INT TERM HUP PIPE
    _bse=''; read -r _bse 2>/dev/null < "$TMP/bar.sleeper" || :
    bar_parts
    # shellcheck disable=SC2086   # each a pid or nothing
    kill ${loop:-} ${_bse:-} $_parts 2>/dev/null || :
    bar_pid_drop
}
bar_lines_end() {   # the lines' own end where the first process or the bar is gone: every part with them, within a second of it
    bar_parts
    # shellcheck disable=SC2086   # each a pid or nothing
    kill $_parts 2>/dev/null || :
    exit 0
}
bar_status_lines() {   # the lines, one every 15 s and one when asked, in a process of its own: it holds no trap (bar_status says why)
    sleeper=''
    _ts=$(theme_sum); _bp=$({ cksum < "$BAR_PALETTE"; } 2>/dev/null || :); _line=''
    storage_sig; _bseen=$_bsg
    MACHINE_AT_FACTS=$(( $(date +%s) - MACHINE_FACTS_EVERY + 60 ))   # .facts a minute in: the devices are up
    while :; do
        _mts=${redraw:-0}   # 1 after a click, a key, a drive
        redraw=0
        storage_notice
        if [ -n "$_line" ] && [ "$({ cksum < "$BAR_PALETTE"; } 2>/dev/null || :)" != "$_bp" ]; then   # a new look: the last line recolored; on spark's bar the line that follows at once says it
            _bp=$({ cksum < "$BAR_PALETTE"; } 2>/dev/null || :); _old="$HEX_FG $HEX_ACCENT $HEX_MUTED $HEX_ANSI_1 $HEX_ANSI_3"
            if load_env "$BAR_PALETTE" 2>/dev/null && [ -z "${SPARK_BAR:-}" ]; then bar_recolor "$_line" || break; fi
        fi
        [ "$(theme_sum)" = "$_ts" ] || { _ts=$(theme_sum); config_load; for _k in $THEME_KEYS; do unset "$_k"; done; theme_load; }   # the theme changed elsewhere: read again
        [ "$_mts" = 1 ] || rm -f "$(bar_failed out)" "$(bar_failed mic)"   # a failed change is said until the next timed line
        _line=$(bar_line) || break
        printf '%s\n' "$_line" || break
        bar_font_follow
        [ -z "${SPARK_BAR:-}" ] || sparkbar_tray_follow
        machine_tick "$_mts"   # for spark's prompt line
        t=0   # one-second sleeps: a signal ends one
        while [ "$t" -lt 15 ] && [ "$redraw" = 0 ]; do
            sleep 1 & sleeper=$!
            printf '%s\n' "$sleeper" > "$TMP/bar.sleeper"   # the pid first, the look after: whoever asks now either finds the pid or is found here
            [ ! -e "$TMP/bar.asked" ] || kill "$sleeper" 2>/dev/null || :   # asked for while the line was drawn: draw again
            wait "$sleeper" 2>/dev/null || :
            : > "$TMP/bar.sleeper"
            bar_lives || bar_lines_end   # the process that takes the signals is gone, killed outright, or the bar is, without a word (it crashed): the lines and every part go within a second, read by a bar or by no one
            if [ -e "$TMP/bar.asked" ]; then rm -f "$TMP/bar.asked"; redraw=1; fi
            t=$((t + 1))
            storage_sig; [ "$_bsg" = "$_bseen" ] || { _bseen=$_bsg; redraw=1; }   # a disk came or went
        done
    done
    kill ${sleeper:-} 2>/dev/null || :
}
bar_pid_drop() { _bpd=''; read -r _bpd 2>/dev/null < "$BAR_PID" || :; [ "$_bpd" != "$$" ] || rm -f "$BAR_PID"; }   # the pid file goes with the loop that wrote it: a loop started since has its own pid in it. No substitution: a trap runs it
bar_font_follow() {   # BAR_TEXT=auto: the font follows the screen; _bff is the last sent
    wm_live && wm_here || return 0
    BAR_TEXT=$(bar_style BAR_TEXT auto | tr -d '"'); [ "$BAR_TEXT" = auto ] || [ -n "${SPARK_BAR:-}" ] || { _bff=''; return 0; }   # a fixed size: already rendered; spark's bar takes a new face too
    FONT=$(bar_style FONT "$FONT"); case $FONT in \"*\") FONT=${FONT#\"}; FONT=${FONT%\"} ;; esac   # quoted as load_env takes it
    _bfn=$(bar_line_font "$(font_spec)")
    if [ -n "${SPARK_BAR:-}" ]; then   # spark's bar wears the font each line's look says: a new one goes in the next line, at once; it was started again for it
        [ "$_bfn" = "${_blw:-${BAR_FONT:-}}" ] || { _blw=$_bfn; redraw=1; }
        return 0
    fi
    [ "$_bfn" != "${_bff:-}" ] || return 0
    _bfb=$(wm_bar_id); [ -n "$_bfb" ] || return 0
    if [ -z "${_bff:-}" ] && [ "$(wm_bar_config "$_bfb" | jq -r '.font // empty' 2>/dev/null)" = "pango:$_bfn" ]; then _bff=$_bfn; return 0; fi   # the first pass: the font sway has
    wm_send "bar $_bfb font pango:$_bfn" >/dev/null 2>&1 && { _bff=$_bfn; layout_refit_soon; } || :
}
bar_style() { _bv=$(sed -n "s/^$1=//p" "$CONFIG" 2>/dev/null | tail -1); printf '%s' "${_bv:-$2}"; }   # bar_style KEY DEFAULT -> the config's value now
bar_loop_pid() {   # -> the status loop's pid, from its file; false when none runs. The file outlives a crash and a restart of the machine, and by then its pid is another program's: SIGUSR1 would end that program
    [ -s "$BAR_PID" ] || return 1
    _blp=''; read -r _blp 2>/dev/null < "$BAR_PID" || [ -n "$_blp" ] || return 1   # a pid with no new line after it is read too
    case $_blp in ''|*[!0-9]*) return 1 ;; esac
    kill -0 "$_blp" 2>/dev/null || return 1
    [ ! -r "/proc/$_blp/cmdline" ] || tr '\0' ' ' < "/proc/$_blp/cmdline" | grep -q ' bar status' || return 1
    printf '%s\n' "$_blp"
}
bar_redraw() { _brp=$(bar_loop_pid) && kill -USR1 "$_brp" 2>/dev/null || :; }   # a line now: the signal goes to the status loop alone, as the bar's and the pad's go to theirs (sparkbar_pid, winpad_pid_in)
bar_stale() { [ -f "$BAR_PID" ] && [ -n "$(find "$REPO/spark-shell" "$REPO/src" -newer "$BAR_PID" 2>/dev/null)" ] && read -r _bsp < "$BAR_PID" && kill -0 "$_bsp" 2>/dev/null; }   # -> 0 when the bar predates a change to spark-shell or to a module it reads (src/, since v0.136)
BAR_PALETTE=$STATE_DIR/bar.palette   # written by a look change, a preview too: the five colors a line is drawn in, then what spark's bar wears beyond them, the ground, the lit shade and the alpha
bar_palette() { mkdir_private "$STATE_DIR" && write_whole "$BAR_PALETTE" printf 'HEX_FG=%s\nHEX_ACCENT=%s\nHEX_MUTED=%s\nHEX_ANSI_1=%s\nHEX_ANSI_3=%s\nHEX_BG=%s\nPANEL_HI=%s\nALPHA=%s\nPANEL_INK=%s\nPANEL_ATTENTION=%s\n' "$HEX_FG" "$HEX_ACCENT" "$HEX_MUTED" "$HEX_ANSI_1" "$HEX_ANSI_3" "$HEX_BG" "$PANEL_HI" "$ALPHA" "$PANEL_INK" "$PANEL_ATTENTION"; }
bar_recolor() {   # bar_recolor LINE -> _old's colors swapped for the palette's
    _e=''; _i=0
    for _h in $_old; do _e="${_e}s/#$_h'/#@$_i@'/g;"; _i=$((_i + 1)); done
    _i=0
    for _h in "$HEX_FG" "$HEX_ACCENT" "$HEX_MUTED" "$HEX_ANSI_1" "$HEX_ANSI_3"; do _e="${_e}s/#@$_i@'/#$_h'/g;"; _i=$((_i + 1)); done
    printf '%s\n' "$1" | sed -e "$_e"
}
bar_volume_key() {   # bar_volume_key up|down|mute|mic
    case $1 in up) bar_snd out +5 ;; down) bar_snd out -5 ;; mute) bar_snd out mute ;; mic) bar_snd mic mute ;;
        *) refuse_in bar "volume takes up, down, mute or mic" ;; esac
    bar_redraw
}
bar_names() {   # -> the block names present, without the ones hidden on spark's bar
    _hidden=''; ! sparkbar_draws || arrange_read
    REM_LOOK=1 bar_status --once 2>/dev/null | jq -r --arg h " div logo $_hidden " '[.[].name | select(. as $n | $h | contains(" \($n) ") | not)] | unique | join(", ")' 2>/dev/null || :
}
bar_tmux() {   # bar_tmux [on|off] WHICH
    if ! command -v tmux >/dev/null 2>&1; then [ "$2" = both ] || refuse_in bar "no tmux here (spark-shell on installs it)"; return 0; fi
    if ! tmux list-sessions >/dev/null 2>&1; then
        if [ "$2" = both ]; then echo "status line: tmux is not running (it shows inside tmux)"; else refuse_in bar "tmux is not running -- start tmux first"; fi; return 0
    fi
    case $1 in
        on) tmux set -g status on; echo "status line: shown in tmux (spark-shell bar off --terminal hides it)" ;;
        off) tmux set -g status off; echo "status line: hidden in tmux (spark-shell bar on --terminal brings it back)" ;;
        *) s=$(tmux show -gv status 2>/dev/null || echo on)
           if [ "$s" != off ]; then echo "status line: shown in tmux (spark-shell bar off --terminal hides it)"; else echo "status line: hidden in tmux (spark-shell bar on --terminal brings it back)"; fi ;;
    esac
}
bar_desktop() {   # bar_desktop [on|off] WHICH
    if [ "$OS" = Darwin ] || [ "$DESKTOP" != sway ]; then [ "$2" = both ] || refuse_in bar "no desktop here (spark-shell on desktop)"; return 0; fi
    case $1 in
        on|off) want=yes; [ "$1" = on ] || want=no
            _bdb=$(bar_shape)
            config_set DESKTOP_BAR "$want"; DESKTOP_BAR=$want; export DESKTOP_BAR
            bar_follow "$_bdb"
            if [ "$want" = yes ]; then echo "bar: shown $(bar_place_words "$BAR_POSITION") (spark-shell bar off --desktop hides it)"; else echo "bar: hidden (spark-shell bar on --desktop shows it)"; fi ;;
        *) if [ "$DESKTOP_BAR" = yes ]; then echo "bar: shown $(bar_place_words "$BAR_POSITION") -- $(bar_names) (spark-shell bar off --desktop hides it)"; else echo "bar: hidden (spark-shell bar on --desktop shows it)"; fi ;;
    esac
}
bar_desktop_here() { [ "$OS" != Darwin ] && [ "$DESKTOP" = sway ] || refuse_in bar "no desktop here (spark-shell on desktop)"; }
bar_shape() { printf '%s %s' "$(bar_place)" "$BAR_TRAY"; }   # -> the bar's place and its tray, what bar_follow brings the session to
# off, on, top, bottom and tray never reload sway: a reload draws every wallpaper again, runs each window's rules again
# and starts the bar and the pad again. The files are written for the next start, and the running session is brought to them
bar_follow() {   # bar_follow BEFORE -- the files, and the running session, as the config has the bar now; BEFORE is bar_shape before the change
    theme_load; EXPR=$(render_expr); desktop_files
    [ "$1" != "$(bar_shape)" ] || ! sparkbar_stands || return 0   # as it stands
    wm_up || return 0   # a shell that cannot reach the session: its next start has it
    case $1:$(bar_place) in 'hidden '*:hidden) ! sparkbar_stands || { wm_bar_follow || :; return 0; } ;; esac   # the tray of a hidden bar: nothing on the screen changes
    _winpad_again=''; winpad_pause   # the pad ended before the bar goes and started after the bar: it never stands on a bar that is going
    wm_bar_end "$WM_TRAY" || :   # the tray's host goes with the bar and comes with it
    wm_bar_follow || :
    sparkbar_follow
    sparkbar_tray_place || :
    winpad_again
    layout_refit_soon   # the windows the keys placed take their places on the area the bar leaves them, once it stands
}
bar_where() {   # bar_where top|bottom
    bar_desktop_here; _bwo=$(bar_shape)
    config_set BAR_POSITION "$1"; BAR_POSITION=$1; config_set DESKTOP_BAR yes; DESKTOP_BAR=yes; export BAR_POSITION DESKTOP_BAR
    bar_follow "$_bwo"
    echo "bar: shown $(bar_place_words "$1") (spark-shell bar off --desktop hides it)"
}
bar_text() {   # bar_text [auto|N|bigger|smaller]
    bar_desktop_here
    _bts=$(bar_line_font "$(font_spec)"); _bts=${_bts##* }
    if [ -z "${1:-}" ]; then
        if [ "$BAR_TEXT" = auto ]; then echo "bar text auto, $_bts now $PANEL_SEP the text size, larger on a screen of many pixels"; else echo "bar text $BAR_TEXT $PANEL_SEP auto follows the screen"; fi
        return 0
    fi
    bar_text_step "$1" || exit 1
}
bar_text_step() {   # bar_text_step auto|N|bigger|smaller -> the receipt, or exit 1
    _bts=$(bar_line_font "$(font_spec)"); _bts=${_bts##* }; _bts=${_bts%px}; _bts=${_bts%%.*}
    case $1 in
        auto) _btn=auto ;;
        bigger) _btn=$((_bts + 1)) ;;
        smaller) _btn=$((_bts - 1)) ;;
        [6-9]|[1-3][0-9]|40) _btn=$1 ;;
        *) echo "bar text takes auto, a size from 6 to 40, bigger or smaller"; return 1 ;;
    esac
    [ "$_btn" = auto ] || { [ "$_btn" -ge 6 ] && [ "$_btn" -le 40 ]; } || { echo "bar text $_bts stays (6 to 40)"; return 1; }
    BAR_TEXT=$_btn; export BAR_TEXT
    ! sparkbar_draws || bar_line_font > "$(sparkbar_file font)" 2>/dev/null || :   # first: the running bar's loop, which follows the config, asks for no bar of its own
    config_set BAR_TEXT "$_btn" >/dev/null
    theme_load; EXPR=$(render_expr); desktop_files >/dev/null
    _btb=$(wm_bar_id) || _btb=''; _btf=$(bar_line_font "$(font_spec)")
    [ -z "$_btb" ] || ! wm_session || wm_send "bar $_btb font pango:$_btf" >/dev/null 2>&1 || :
    ! wm_session || wm_send "font pango:$_btf" >/dev/null 2>&1 || :   # the windows' titles wear the bar's font (desktop_live_cmd): the pad started again measures them at it
    sparkbar_again   # spark's bar takes its text at its start
    winpad_again   # the pad's text follows
    layout_refit_soon   # the bar's height changed
    _bts=$(bar_line_font "$(font_spec)"); _bts=${_bts##* }
    if [ "$_btn" = auto ]; then echo "bar text auto, $_bts now $PANEL_SEP it follows the screen"; else echo "bar text $_btn"; fi
}
bar_tray() {   # bar_tray [on|off]
    bar_desktop_here
    case ${1:-} in
        '') if [ "$BAR_TRAY" = yes ]; then echo "tray: the apps' icons show at the bar's end (spark-shell bar tray off hides them)"; else echo "tray: off, the bar wears its own glyphs alone (spark-shell bar tray on shows the apps' icons)"; fi ;;
        on|off) bar_tray_step "$1" ;;
        --place) sparkbar_tray_place || : ;;   # sway's, at login and at each reload
        *) refuse_in bar "tray takes on or off" ;;
    esac
}
bar_tray_step() {   # bar_tray_step on|off -> the receipt
    _btw=no; [ "$1" != on ] || _btw=yes
    _bto=$(bar_shape)
    config_set BAR_TRAY "$_btw" >/dev/null; BAR_TRAY=$_btw; export BAR_TRAY
    bar_follow "$_bto" >/dev/null
    if [ "$_btw" = yes ]; then echo "tray on $PANEL_SEP the apps' icons show at the bar's end"; else echo "tray off $PANEL_SEP the apps keep running; their icons stay off the bar"; fi
}
bar_gauge_verb() {   # bar_gauge_verb WORD... -> _bgv gauge or ungauge and _bgn the modules, where the words are levels' names and at most a last on or off; 1 for a sentence
    _bgv=gauge; _bgn=''; _bgl=''
    for _bga in "$@"; do
        [ -z "$_bgl" ] || return 1   # a word after on or off
        case $_bga in on) _bgl=1 ;; off) _bgl=1; _bgv=ungauge ;; *) case " $BAR_MODULES " in *" $_bga "*) _bgn="${_bgn:+$_bgn }$_bga" ;; *) return 1 ;; esac ;; esac
    done
    [ -n "$_bgn" ]
}
bar_move_verb() {   # bar_move_verb WORD... -> 0 where the words are a move's: default, or a module or a group and where it goes; 1 for a sentence
    case $#:${1:-} in 1:default) return 0 ;; esac
    case ${1:-} in ''|*[!a-z]*) return 1 ;; esac   # a name is one word
    case " $BAR_MODULES $BAR_GROUPS " in *" $1 "*) ;; *) return 1 ;; esac
    case $#:${2:-} in
        2:first|2:last|2:left|2:right) ;;
        3:before|3:after) case $3 in ''|*[!a-z]*) return 1 ;; esac; case " $BAR_MODULES $BAR_GROUPS " in *" $3 "*) ;; *) return 1 ;; esac ;;
        *) return 1 ;;
    esac
}
cmd_bar() {   # cmd_bar [on|off] [--terminal|--desktop] | top|bottom | text [auto|N|bigger|smaller] | tray [on|off] | pin [MODULE...] | unpin|hide|show MODULE... | gauge MODULE... [on|off] | move NAME WHERE [OTHER] | keys | start | again | status [--once] | due | volume up|down|mute|mic | panel [PAGE] ... | WORDS
    config_load
    # pin, unpin, hide, show, gauge and move are verbs before their own words alone: modules' names, a gauge's on or
    # off, a move's place. A sentence that begins with one (show the clock, move the bar down) is words, below
    # shellcheck disable=SC2086   # a gauge's names, split on purpose: each one is the table's own word
    case ${1:-} in
        pin|unpin|hide|show) _cbv=$1; shift; if arrange_names_only "$@"; then bar_desktop_here; arrange_set "$_cbv" "$@"; return; fi; set -- "$_cbv" "$@" ;;
        gauge) shift; _bgv=gauge; _bgn=''; if [ "$#" = 0 ] || bar_gauge_verb "$@"; then bar_desktop_here; arrange_set "$_bgv" $_bgn; return; fi; set -- gauge "$@" ;;
        move) shift; if [ "$#" = 0 ] || bar_move_verb "$@"; then bar_desktop_here; arrange_move "$@"; return; fi; set -- move "$@" ;;
    esac
    case ${1:-} in
        status) shift; bar_status "$@"; return ;;
        due) rem_due_line; return ;;   # tmux's status line
        volume) shift; bar_volume_key "${1:-}"; return ;;
        light) shift; case ${1:-} in up|down) light_set "$1" >/dev/null || :; return ;; *) refuse_in bar "light takes up or down" ;; esac ;;
        panel) shift; cmd_panel "$@"; return ;;
        top|bottom) bar_where "$1"; return ;;
        text) shift; bar_text "$@"; return ;;
        tray) shift; bar_tray "$@"; return ;;
        keys) bar_desktop_here; sparkbar_keys; return ;;   # Super+equal
        start) [ "$OS" = Darwin ] || sparkbar_wake; return ;;   # sway's, at login: resident
        fallback) [ "$OS" = Darwin ] || sparkbar_fallback; return ;;   # the keeper's, when it gives up
        seen) return 0 ;;   # v0.169's mako config says it at each one it shows, until that mako ends: the server counts them now
        again) [ "$OS" = Darwin ] || { [ "${2:-}" = font ] && sparkbar_has_font; } || { sparkbar_again; layout_refit_soon; }; return 0 ;;   # the status loop's, apart from it: a new font, which a verb may have given the bar already
        on|off|'') ;;
        -*) refuse_in bar "$1 is not a bar command: on, off, top, bottom, text, tray, pin, unpin, hide, show, gauge, move, keys, status, volume, panel, or words for what you want" ;;
        *) [ "$OS" != Darwin ] || refuse_in bar "not on macOS, which has its own desktop"; bar_want "$*"; return ;;
    esac
    which=both; case ${LAYOUT_ON:-} in terminal) which=rooms ;; desktop) which=windows ;; esac
    [ "$which" = windows ] || bar_tmux "${1:-}" "$which"
    [ "$which" = rooms ] || bar_desktop "${1:-}" "$which"
}


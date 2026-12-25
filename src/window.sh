# shellcheck extended-analysis=false
# The window keys: a place is a half or a quarter of the workspace's area, a two by two grid;
# sets: LAYOUT_CLOSE_CS LAYOUT_PLACE_ROUND LAYOUT_PLACE_SLACK LAYOUT_TAP_CS
# reads: NL OS REPO STATE_DIR TMP WM_NAME
# Super+Ctrl+arrow walks the table below, by the edge the pad stands at: toward the pad a half or
# its quarters go to the pad, and the window's entry there takes the keyboard
# layout_key_place PAD_EDGE MODE SHAPE ARROW -> stay, min, or a floating placement
# MODE is float or tile. SHAPE is free or a placement for floats, full or a half for tiles.
# The two letters encode the column (L/F/R) and row (T/F/B). F spans that axis.
layout_key_place() (
    edge=$1 mode=$2 shape=$3 arrow=$4
    case $edge in top|bottom|left|right) ;; *) return 2 ;; esac
    case $arrow in up|down|left|right) ;; *) return 2 ;; esac
    case "$mode/$shape" in
        float/free|float/FF|float/LF|float/RF|float/FT|float/FB|float/LT|float/RT|float/LB|float/RB) ;;
        tile/full|tile/LF|tile/RF|tile/FT|tile/FB) ;;
        *) return 2 ;;
    esac

    # Only the pad-facing half and its two adjacent quarters park on this press.
    case "$edge/$arrow/$shape" in
        top/up/?T|bottom/down/?B|left/left/L?|right/right/R?)
            printf '%s\n' min; return ;;
    esac

    origin=$shape
    if [ "$mode" = tile ]; then
        case "$shape/$arrow" in
            full/*|FT/up|FB/down|LF/left|RF/right) origin=free ;;
        esac
    fi
    case "$arrow/$origin" in
        up/LF) dest=LT ;; up/RF) dest=RT ;;
        up/LB) dest=LF ;; up/RB) dest=RF ;;
        up/FT) dest=FF ;; up/LT|up/RT) dest=$origin ;;
        up/FB) if [ "$edge" = bottom ]; then dest=FF; else dest=FT; fi ;;
        up/*) dest=FT ;;

        down/LF) dest=LB ;; down/RF) dest=RB ;;
        down/LT) dest=LF ;; down/RT) dest=RF ;;
        down/FT) dest=FF ;; down/LB|down/RB) dest=$origin ;;
        down/*) dest=FB ;;

        left/RF) dest=FF ;; left/RT) dest=FT ;; left/RB) dest=FB ;;
        left/FT) dest=LT ;; left/FB) dest=LB ;;
        left/LT|left/LB) dest=$origin ;; left/*) dest=LF ;;

        right/LF) dest=FF ;; right/LT) dest=FT ;; right/LB) dest=FB ;;
        right/FT) dest=RT ;; right/FB) dest=RB ;;
        right/RT|right/RB) dest=$origin ;; right/*) dest=RF ;;
    esac
    if [ "$mode" = float ] && [ "$shape" = "$dest" ]; then
        printf '%s\n' stay
    else
        printf '%s\n' "$dest"
    fi
)
layout_key_next() {   # layout_key_next PAD_EDGE|none MODE SHAPE ARROW -> as layout_key_place; a pad set free has no edge: the bottom's table, and no key sends a window to it
    [ "$1" = none ] || { layout_key_place "$@"; return; }
    _kn=$(layout_key_place bottom "$2" "$3" "$4") || return
    if [ "$_kn" != min ]; then echo "$_kn"; elif [ "$2" = float ]; then echo stay; else echo "$3"; fi
}
layout_window_at() {   # layout_window_at PLACE X Y W H -> "X Y W H" of PLACE on that area: L R F a column, T B F a row (FF fills it)
    case $1 in L?) _wx=$2; _ww=$(($4 / 2)) ;; R?) _wx=$(($2 + $4 / 2)); _ww=$(($4 - $4 / 2)) ;; *) _wx=$2; _ww=$4 ;; esac
    case $1 in ?T) _wy=$3; _wh=$(($5 / 2)) ;; ?B) _wy=$(($3 + $5 / 2)); _wh=$(($5 - $5 / 2)) ;; *) _wy=$3; _wh=$5 ;; esac
    echo "$_wx $_wy $_ww $_wh"
}
layout_window_said() {   # layout_window_said PLACE -> where the window is, in words
    case $1 in
        LF) echo "$(tl 'on the left half')" ;; RF) echo "$(tl 'on the right half')" ;; FT) echo "$(tl 'on the top half')" ;; FB) echo "$(tl 'on the bottom half')" ;;
        LT) echo "$(tl 'in the top left quarter')" ;; RT) echo "$(tl 'in the top right quarter')" ;; LB) echo "$(tl 'in the bottom left quarter')" ;; RB) echo "$(tl 'in the bottom right quarter')" ;;
        *) echo 'maximized' ;;
    esac
}
layout_window_near() { _wd=$(($1 - $2)); [ "${_wd#-}" -le 2 ]; }   # layout_window_near A B -- two pixels apart at most: a client's own rounding
layout_window_about() { _wd=$(($1 - $2)); [ "${_wd#-}" -le "$LAYOUT_PLACE_ROUND" ]; }   # layout_window_about A B -- at a place, give or take the rounding split between its sides
layout_window_fits() { [ "$1" -le $(($2 + 2)) ] && [ "$1" -ge $(($2 - $2 / 8)) ]; }   # layout_window_fits GOT WANT -- a size that fills its place: a terminal rounds itself down to whole cells (foot's 1918x537 for 1920x540), an eighth at most
layout_window_place() {   # layout_window_place RX RY RW RH X Y W H -> the place a floating window's rect sits at on that area, or free
    for _wp in FF LF RF FT FB LT RT LB RB; do
        # shellcheck disable=SC2046   # four numbers, split on purpose
        set -- "$1" "$2" "$3" "$4" "$5" "$6" "$7" "$8" $(layout_window_at "$_wp" "$5" "$6" "$7" "$8")
        if layout_window_about "$1" "$9" && layout_window_about "$2" "${10}" && layout_window_fits "$3" "${11}" && layout_window_fits "$4" "${12}"; then echo "$_wp"; return; fi
        set -- "$1" "$2" "$3" "$4" "$5" "$6" "$7" "$8"
    done
    echo free
}
layout_window_next() {   # layout_window_next KEY PLACE -> the place the key takes a window at PLACE to, or min
    case $1 in
        left|right) _wc=L; [ "$1" = left ] || _wc=R
            case $2 in ?T) echo "${_wc}T" ;; ?B) echo "${_wc}B" ;; *) echo "${_wc}F" ;; esac ;;
        up) case $2 in LF) echo LT ;; RF) echo RT ;; FB) echo FT ;; LB) echo LF ;; RB) echo RF ;; *) echo FF ;; esac ;;
        down) case $2 in FF|FT) echo FB ;; LF) echo LB ;; RF) echo RB ;; LT) echo LF ;; RT) echo RF ;; *) echo min ;; esac ;;
        max) echo FF ;;
        *) echo min ;;
    esac
}
# The place marks: _spark-shell.place.PLACE.ID and _spark-shell.area.X.Y.W.H.ID, the area the
# window was placed on; `desktop window refit` puts each placed window back after the area changes
layout_place_marks() { printf ', mark --add _spark-shell.place.%s.%s, mark --add _spark-shell.area.%s.%s.%s.%s.%s' "$1" "$2" "$3" "$4" "$5" "$6" "$2"; }   # layout_place_marks PLACE ID X Y W H -> the place and the area a window wears, after a command
layout_place_unmarks() { [ "$1" = - ] || { printf '%s\n' "$1" | tr ',' '\n' | grep . | sed 's/^/unmark /; s/$/, /' | tr -d '\n'; }; }   # layout_place_unmarks MARKS|- -> "unmark M, " for each of a comma list
LAYOUT_PLACE_SLACK=32   # twice the outer gap and more: how far sway itself may move a placed window when the area's corner moves
LAYOUT_PLACE_ROUND=16   # a client rounds its size down to its own grid, a terminal to whole cells: that much is split between the two sides, so the gaps stay even; a window shorter than that lost room and is resized back
layout_refit_soon() {   # layout_refit_soon [screen] -- a refit half a second on and again a second later: sway lays out a bar or a screen a moment after the command; only under a real sway. With screen, home is brought back into sight too
    wm_live || return 0
    ( sleep 0.5; sh "$REPO/spark-shell" desktop window refit "$@"; sleep 1; sh "$REPO/spark-shell" desktop window refit "$@" ) </dev/null >/dev/null 2>&1 &
}
layout_dialog_in_sight() {   # after layout_window read the tree: home's window in the middle of its screen again, where a screen made smaller or turned left a part of it outside, its keys and its answers with it
    _ld=$(jq -r '[.nodes[]? | select(.type == "output" and .name != "__i3") | .rect as $s | .. | objects
        | select(.app_id? == "spark-dialog" and .type? == "floating_con" and (.fullscreen_mode // 0) == 0)
        | select(.rect.x < $s.x or .rect.y < $s.y or .rect.x + .rect.width > $s.x + $s.width or .rect.y + .rect.height > $s.y + $s.height) | .id][0] // empty' "$TMP/tree" 2>/dev/null) || return 0
    [ -z "$_ld" ] || wm_on "con_id=$_ld" "move position center" >/dev/null 2>&1 || :
}
layout_window_refit() {   # layout_window_refit -- after layout_window read the tree: each placed window in sight at its place on the area as it is now; one that left it loses it
    jq -r '.nodes[]? | select(.type == "output" and .name != "__i3") | .current_workspace as $cw | .nodes[]? | select(.type == "workspace" and .name == $cw) | .rect as $a
        | .. | objects | select(.type == "con" or .type == "floating_con") | . as $c
        | [(.marks // [])[] | select(startswith("_spark-shell.place."))] as $p | select($p | length > 0)
        | [(.marks // [])[] | select(startswith("_spark-shell.area."))] as $q
        | "\(.id) \(.type) \(.fullscreen_mode // 0) \(.rect.x) \(.rect.y - (.deco_rect.height // 0)) \(.rect.width) \(.rect.height + (.deco_rect.height // 0)) \($p | join(",")) \(if ($q | length) == 0 then "-" else ($q | join(",")) end) \($a.x) \($a.y) \($a.width) \($a.height)"' "$TMP/tree" > "$TMP/refit" 2>/dev/null || :
    _rn=0; _rm=0; _rl=0   # windows wearing a place, moved, left their places
    while read -r _ri _rt _rf _rx _ry _rw _rh _rp _rq _ax _ay _aw _ah; do
        [ -n "${_ah:-}" ] || continue
        _rn=$((_rn + 1))
        _rk=${_rp%%,*}; _rk=${_rk#_spark-shell.place.}; _rk=${_rk%%.*}
        [ "$_rf" = 0 ] || continue   # full screen: left as it is, its place kept for when it leaves full screen
        case $_rk in FF|LF|RF|FT|FB|LT|RT|LB|RB) _rgo=1 ;; *) _rgo='' ;; esac
        [ "$_rt" = floating_con ] || _rgo=''   # tiled again: the tiling has it
        _rax=$_ax _ray=$_ay _raw=$_aw _rah=$_ah   # the area it was placed on: its own, else the area as it is now
        case ${_rq%%,*} in _spark-shell.area.*)
            # shellcheck disable=SC2046   # the mark's four numbers, split on purpose
            set -- $(printf '%s\n' "${_rq%%,*}" | awk -F. '{ print $3, $4, $5, $6 }')
            [ "$#" = 4 ] && _rax=$1 _ray=$2 _raw=$3 _rah=$4 ;;
        esac
        if [ -n "$_rgo" ]; then
            # a client's rounding, and sway's own move: the area can change and come back between two refits
            _rsx=$((2 + LAYOUT_PLACE_SLACK)); _rsy=$((2 + LAYOUT_PLACE_SLACK))
            if [ "$_rax $_ray $_raw $_rah" != "$_ax $_ay $_aw $_ah" ]; then
                _rd=$((_ax - _rax)); _rsx=$((_rsx + ${_rd#-})); _rd=$((_aw - _raw)); _rsx=$((_rsx + ${_rd#-}))
                _rd=$((_ay - _ray)); _rsy=$((_rsy + ${_rd#-})); _rd=$((_ah - _rah)); _rsy=$((_rsy + ${_rd#-}))
            fi
            # shellcheck disable=SC2046   # four numbers, split on purpose
            set -- $(layout_window_at "$_rk" "$_rax" "$_ray" "$_raw" "$_rah")
            _rd=$((_rx - $1)); [ "${_rd#-}" -le "$_rsx" ] || _rgo=''
            _rd=$((_ry - $2)); [ "${_rd#-}" -le "$_rsy" ] || _rgo=''
            layout_window_fits "$_rw" "$3" && layout_window_fits "$_rh" "$4" || _rgo=''   # resized by hand: its size is no longer its place's
        fi
        if [ -z "$_rgo" ]; then   # it left its place: the person's now
            _rc=$(layout_place_unmarks "$_rp,$_rq"); wm_on "con_id=$_ri" "${_rc%, }" </dev/null >/dev/null 2>&1 || :
            _rl=$((_rl + 1)); continue
        fi
        # shellcheck disable=SC2046   # four numbers, split on purpose
        set -- $(layout_window_at "$_rk" "$_ax" "$_ay" "$_aw" "$_ah")
        # a client that has settled on its own grid keeps the size it chose, and the pixels it left over are
        # split between the two sides; one that lost room is resized back to its place first
        _rdw=$(($3 - _rw)); _rdh=$(($4 - _rh)); _rtx=$1; _rty=$2; _rsp=''
        if [ "$_rdw" -ge 0 ] && [ "$_rdw" -le "$LAYOUT_PLACE_ROUND" ] && [ "$_rdh" -ge 0 ] && [ "$_rdh" -le "$LAYOUT_PLACE_ROUND" ]; then
            _rsp=1; _rtx=$(($1 + _rdw / 2)); _rty=$(($2 + _rdh / 2))
        fi
        if layout_window_near "$_rx" "$_rtx" && layout_window_near "$_ry" "$_rty" && layout_window_fits "$_rw" "$3" && layout_window_fits "$_rh" "$4"; then
            [ "$_rq" != - ] || wm_on "con_id=$_ri" "mark --add _spark-shell.area.$_ax.$_ay.$_aw.$_ah.$_ri" </dev/null >/dev/null 2>&1 || :   # there already
            continue
        fi
        _rc="move absolute position $_rtx $_rty, $(layout_place_unmarks "$_rq")mark --add _spark-shell.area.$_ax.$_ay.$_aw.$_ah.$_ri"
        [ -n "$_rsp" ] || _rc="resize set width $3 px height $4 px, $_rc"
        wm_on "con_id=$_ri" "$_rc" </dev/null >/dev/null 2>&1 && _rm=$((_rm + 1)) || :
    done < "$TMP/refit"
    [ "$_rm" = 0 ] || winpad_look
    if [ "$_rn" = 0 ]; then echo "$(tl 'no window in sight has a place the keys gave it')"; return 0; fi
    _rs=''
    case $_rm in 0) ;; 1) _rs='1 window is at its place again' ;; *) _rs="$_rm windows are at their places again" ;; esac
    case $_rl in 0) ;; 1) _rs="${_rs:+$_rs; }1 window that left its place stays where it is" ;; *) _rs="${_rs:+$_rs; }$_rl windows that left their places stay where they are" ;; esac
    echo "${_rs:-the windows the keys placed are at their places}"
}
# A new window: a sway rule marks it _spark-shell.new and runs `desktop window new`; on a
# workspace of placed windows and no tiled one it floats to the largest free place, else it tiles
layout_window_covered() {   # layout_window_covered FILE X Y W H -- a floating window of FILE (layout_window_new's lines) reaches more than 16 pixels into that place each way
    awk -v x="$2" -v y="$3" -v w="$4" -v h="$5" '$1 == "floating" {
        ix = (x + w < $3 + $5 ? x + w : $3 + $5) - (x > $3 ? x : $3); iy = (y + h < $4 + $6 ? y + h : $4 + $6) - (y > $4 ? y : $4)
        if (ix > 16 && iy > 16) found = 1 } END { exit !found }' "$1"
}
layout_window_new() {   # layout_window_new -- after layout_window read the tree: the window the rule marked new, floated to a free place, or left to the tiling
    jq -r 'def views: .. | objects | select(.pid? != null);
        def isnew: any((.marks // [])[]; . == "_spark-shell.new");
        [.. | objects | select(.type == "workspace") | select(any(views; isnew))][0] // empty | . as $w
        | [views | select(isnew)][0] as $n
        | (($n.app_id // "") as $app | ($n.type != "con") or (($n.fullscreen_mode // 0) != 0)
            or (["spark-dialog", "spark-preview", "spark-idle", "spark-winpad"] | any(. == $app))
            or any(($n.marks // [])[]; startswith("_spark-shell.") and . != "_spark-shell.new")
            or $w.name == "__i3_scratch" or $w.name == "idle" or ($w.name | startswith("idle "))) as $leave
        | "\(if $leave then "leave" else "new" end) \($n.id) \($w.rect.x) \($w.rect.y) \($w.rect.width) \($w.rect.height)",
          ($w.nodes[]? | views | select(.id != $n.id) | "tiled \(.id)"),
          ($w.floating_nodes[]? | select(.id != $n.id) | "floating \(.id) \(.rect.x) \(.rect.y - (.deco_rect.height // 0)) \(.rect.width) \(.rect.height + (.deco_rect.height // 0)) \([(.marks // [])[] | select(startswith("_spark-shell.place."))] | length)")' "$TMP/tree" > "$TMP/new" 2>/dev/null || :
    _nk=''; _ni=''; read -r _nk _ni _nx _ny _nw _nh < "$TMP/new" || :
    [ -n "$_ni" ] || refuse "$(tl 'no window opened just now')"
    _nc="[con_id=$_ni] unmark _spark-shell.new"; _ns='tiles'
    [ "$_nk" = new ] || _ns='stays as it opened'
    if [ "$_nk" = new ] && ! grep -q '^tiled ' "$TMP/new"; then
        _npl=''   # a window the keys placed: one that wears a place, or sits at one of the area
        while read -r _nt _ _fx _fy _fw _fh _fp; do
            [ "$_nt" = floating ] || continue
            if [ "$_fp" != 0 ] || [ "$(layout_window_place "$_fx" "$_fy" "$_fw" "$_fh" "$_nx" "$_ny" "$_nw" "$_nh")" != free ]; then _npl=1; break; fi
        done < "$TMP/new"
        if [ -n "$_npl" ]; then
            _nn=''
            for _np in LF RF FT FB LT RT LB RB; do
                # shellcheck disable=SC2046   # four numbers, split on purpose
                set -- $(layout_window_at "$_np" "$_nx" "$_ny" "$_nw" "$_nh")
                layout_window_covered "$TMP/new" "$@" || { _nn=$_np; break; }
            done
            if [ -n "$_nn" ]; then
                _nc="$_nc, floating enable, border ${BORDER:-normal 1}, resize set width $3 px height $4 px, move absolute position $1 $2$(layout_place_marks "$_nn" "$_ni" "$_nx" "$_ny" "$_nw" "$_nh")"; _ns="is $(layout_window_said "$_nn")"
            else
                _nc="$_nc, floating enable, border ${BORDER:-normal 1}, resize set width $((_nw * 2 / 3)) px height $((_nh * 2 / 3)) px, move position center"; _ns='floats at two thirds of the screen, centered: no place is free'
            fi
        fi
    fi
    wm_send "$_nc" >/dev/null 2>&1 || refuse "$(tl '%s refused: %s' "$WM_NAME" "$_nc")"
    winpad_look
    echo "$(tl 'the new window %s' "$_ns")"
}
layout_mark_from() { printf '%s\n' "$1" | tr ',' '\n' | sed -n 's/^_spark-shell\.from\.\(.*\)\.[0-9]*$/\1/p' | head -1; }   # layout_mark_from MARKS -> where a window that fills the screen came from: tiled, a place or X.Y.W.H
layout_output_toward() {   # layout_output_toward DIR X Y W H -> the name of the nearest screen that way from that area, or nothing
    wm_outputs 2>/dev/null | jq -r --arg d "$1" --argjson x "$2" --argjson y "$3" --argjson w "$4" --argjson h "$5" '[.[] | select(.active) | select(
        if $d == "left" then .rect.x + .rect.width <= $x elif $d == "right" then .rect.x >= $x + $w elif $d == "up" then .rect.y + .rect.height <= $y else .rect.y >= $y + $h end)]
        | (if $d == "left" then max_by(.rect.x + .rect.width) elif $d == "right" then min_by(.rect.x) elif $d == "up" then max_by(.rect.y + .rect.height) else min_by(.rect.y) end) | .name // empty' 2>/dev/null
}
layout_output_area() {   # layout_output_area NAME -> "X Y W H", the area of the workspace in sight on that screen, after layout_window read the tree
    jq -r --arg n "$1" '[.nodes[]? | select(.type == "output" and .name == $n) | .current_workspace as $cw | .nodes[]? | select(.type == "workspace" and .name == $cw) | .rect][0] // empty
        | "\(.x) \(.y) \(.width) \(.height)"' "$TMP/tree" 2>/dev/null
}
layout_window_beside() {   # layout_window_beside DIR PLACE -> the place beside PLACE that way on the same area: the other column, the other row; nothing past the last one
    case "$1 $2" in
        'left R'?) echo "L${2#?}" ;; 'right L'?) echo "R${2#?}" ;;
        'up '?B) echo "${2%?}T" ;; 'down '?T) echo "${2%?}B" ;;
    esac
}
layout_window_facing() {   # layout_window_facing DIR PLACE -> the place a window at PLACE takes on the screen that way: the side it comes in by, the rest of its place kept
    case "$1 $2" in
        'left L'?) echo "R${2#?}" ;; 'right R'?) echo "L${2#?}" ;;
        'up '?T) echo "${2%?}B" ;; 'down '?B) echo "${2%?}T" ;;
        *) echo "$2" ;;
    esac
}
# The move keys: a window at a place goes to the place beside it, then to the screen that way, where it
# comes in by the near side; a free window goes to that screen, in its middle and no larger than it, else
# a tenth of the area, and stops at the area's edge. The keyboard goes to the other screen with the
# window. One command a press: a key held runs this over itself, and each run acts whole on what it read
layout_window_move() {   # layout_window_move DIR -> the command and its words, after layout_window read the window; no command for a window that stays
    if [ "$_dtype" != floating_con ]; then _dc="move $1"; _ds="moved $1"; return; fi   # in the tiling the compositor moves it, across screens too
    _dtm=''; [ "$_dp" = free ] || _dtm=$_du   # a place a move key gives ends the tiling's mark, as a place key's second place does
    _dto=''; [ "$_dp" = free ] || _dto=$(layout_window_beside "$1" "$_dp")
    if [ -n "$_dto" ]; then
        # shellcheck disable=SC2046   # four numbers, split on purpose
        set -- $(layout_window_at "$_dto" "$_dax" "$_day" "$_daw" "$_dah")
        _dc="${_dtm}${_dun}resize set width $3 px height $4 px, move absolute position $1 $2$(layout_place_marks "$_dto" "$_did" "$_dax" "$_day" "$_daw" "$_dah")"; _ds=$(layout_window_said "$_dto"); return
    fi
    layout_window_over "$1" && return
    _dc=''; _ds="at the edge of the screen"
    [ "$_dp" = free ] && [ -z "$_dfs" ] || return 0   # at a place, or over the whole screen: nothing is that way
    # shellcheck disable=SC2086   # the box's four numbers, split on purpose
    set -- "$1" $_dr
    # a tenth along the way alone, to the area's edge at most; a box at that edge or past it stays
    case $1 in
        left) _dnx=$(($2 - _daw / 10)); [ "$_dnx" -ge "$_dax" ] || _dnx=$_dax; [ "$_dnx" -lt "$2" ] || return 0; _dny=$3 ;;
        right) _dnx=$(($2 + _daw / 10)); [ $((_dnx + $4)) -le $((_dax + _daw)) ] || _dnx=$((_dax + _daw - $4)); [ "$_dnx" -gt "$2" ] || return 0; _dny=$3 ;;
        up) _dny=$(($3 - _dah / 10)); [ "$_dny" -ge "$_day" ] || _dny=$_day; [ "$_dny" -lt "$3" ] || return 0; _dnx=$2 ;;
        *) _dny=$(($3 + _dah / 10)); [ $((_dny + $5)) -le $((_day + _dah)) ] || _dny=$((_day + _dah - $5)); [ "$_dny" -gt "$3" ] || return 0; _dnx=$2 ;;
    esac
    _dc="move absolute position $_dnx $_dny"; _ds="moved $1"
}
layout_window_over() {   # layout_window_over DIR -> the command and its words: a floating window to the screen that way, where it comes in by the near side at its place, or in the middle no larger than that screen; false when no screen is that way
    _dso=$(layout_output_toward "$1" "$_dax" "$_day" "$_daw" "$_dah")
    _dsa=''; [ -z "$_dso" ] || _dsa=$(layout_output_area "$_dso")
    [ -n "$_dsa" ] || return 1
    _dgo=''   # the place and the area it leaves, and a rect it came from: they are the other screen's; a place it came from is kept
    _difs=$IFS; IFS=,
    for _dm in $_dmk; do case $_dm in -|_spark-shell.from.[A-Za-z]*) ;; *) _dgo="${_dgo}unmark $_dm, " ;; esac; done
    IFS=$_difs
    case $_dso in *[!A-Za-z0-9_-]*) _dso=$1 ;; esac   # a name a command cannot carry bare: the way, which the compositor reads itself
    _dc="${_dfs}${_dtm}${_dgo}move container to output $_dso, focus"; _ds="on the next screen"
    [ -z "$_dfs" ] || return 0   # over the whole screen: its own size is not read, the compositor sets it down
    if [ "$_dp" != free ]; then
        _dto=$(layout_window_facing "$1" "$_dp")
        # shellcheck disable=SC2046,SC2086   # four numbers twice, split on purpose
        set -- $_dsa $(layout_window_at "$_dto" $_dsa)
        _dc="$_dc, resize set width $7 px height $8 px, move absolute position $5 $6$(layout_place_marks "$_dto" "$_did" "$1" "$2" "$3" "$4")"; return 0
    fi
    # shellcheck disable=SC2086   # the area's four numbers and the box's, split on purpose
    set -- $_dsa $_dr
    _dnw=$7; [ "$_dnw" -le "$3" ] || _dnw=$3
    _dnh=$8; [ "$_dnh" -le "$4" ] || _dnh=$4
    [ "$_dnw $_dnh" = "$7 $8" ] || _dc="$_dc, resize set width $_dnw px height $_dnh px"
    _dc="$_dc, move absolute position $(($1 + ($3 - _dnw) / 2)) $(($2 + ($4 - _dnh) / 2))"
}
# A double tap of Super+Ctrl+arrow: the window to the screen that way at once, as the move key's second step,
# with no step on its own screen first. A tiled window stays tiled, and one over the whole screen stays so
layout_window_send() {   # layout_window_send DIR -> the command and its words, after layout_window read the window; no command where no screen is that way
    if [ "$_dtype" != floating_con ] || [ -n "$_dfs" ]; then
        _dso=$(layout_output_toward "$1" "$_dax" "$_day" "$_daw" "$_dah")
        [ -n "$_dso" ] || { _dc=''; _ds="where it was: no screen is that way"; return 0; }
        case $_dso in *[!A-Za-z0-9_-]*) _dso=$1 ;; esac
        _dc="move container to output $_dso, focus"; _ds="on the next screen"; return 0
    fi
    _dtm=''; [ "$_dp" = free ] || _dtm=$_du
    layout_window_over "$1" || { _dc=''; _ds="where it was: no screen is that way"; }
}
layout_window_from() {   # layout_window_from WHERE -> the command and its words: back from the whole screen to WHERE, after layout_window read the window
    _dc="${_dfs}${_du}${_dun}"
    case $1 in
        tiled) _dc="${_dc}floating disable"; _ds=tiled ;;
        LF|RF|FT|FB|LT|RT|LB|RB)
            # shellcheck disable=SC2046   # four numbers, split on purpose
            set -- "$1" $(layout_window_at "$1" "$_dax" "$_day" "$_daw" "$_dah")
            _dc="${_dc}floating enable, border ${BORDER:-normal 1}, resize set width $4 px height $5 px, move absolute position $2 $3$(layout_place_marks "$1" "$_did" "$_dax" "$_day" "$_daw" "$_dah")"; _ds=$(layout_window_said "$1") ;;
        *)  # shellcheck disable=SC2046   # four numbers, split on purpose
            set -- $(printf '%s\n' "$1" | tr '.' ' ')
            if [ "$#" = 4 ]; then _dc="${_dc}floating enable, border ${BORDER:-normal 1}, resize set width $3 px height $4 px, move absolute position $1 $2"; _ds="back where it was"
            else _dc="${_dc}floating enable, border ${BORDER:-normal 1}, resize set width $((_daw * 2 / 3)) px height $((_dah * 2 / 3)) px, move position center"; _ds="floating"; fi ;;   # no rect to go back to: the float key's size
    esac
}
layout_window_group() {   # layout_window_group ID -> the other windows of the floating container window ID stands in, an ID a line; nothing for a window by itself; after layout_window read the tree
    jq -r --argjson i "$1" '[.. | objects | select(.type == "workspace" and .name != "__i3_scratch") | .floating_nodes[]?
        | select(.id != $i and ([.. | objects | select(.id? == $i)] | length) > 0)][0] // empty
        | .. | objects | select(.type? == "con" and ((.nodes // []) | length) == 0 and .id != $i and (.app_id != null or .window_properties != null or .pid != null)) | .id' "$TMP/tree" 2>/dev/null
}
layout_window_resize() {   # layout_window_resize left|right -- move a two-tile divider; elsewhere shrink or grow the focused width
    case $1 in left) _resize=shrink ;; right) _resize=grow ;; *) refuse "$(tl 'window resize takes left or right')" ;; esac
    # Sway resizes at the nearest horizontal split with siblings. At a binary split only
    # its right branch reverses the width operation. A floating subtree uses ordinary width.
    _target=$(jq -r '
        def target($right):
            if .focused and (.type == "con" or .type == "floating_con") then [.id, $right]
            else . as $parent
                | ((.nodes // [] | to_entries[]) | .key as $index | .value
                    | target(if $parent.layout == "splith" and ($parent.nodes | length) > 1
                        then ($parent.nodes | length) == 2 and $index == 1 else $right end)),
                  (.floating_nodes[]? | recurse(.nodes[]?) | select(.focused) | [.id, false])
            end;
        first(target(false)) | @tsv' "$TMP/tree") || refuse "$(tl 'cannot read the focused split')"
    [ -n "$_target" ] || refuse "$(tl 'no window has the focus')"
    set -- $_target   # numeric container ID and right-branch boolean
    if [ "$2" = true ]; then
        case $_resize in shrink) _resize=grow ;; grow) _resize=shrink ;; esac
    fi
    wm_on "con_id=$1" "resize $_resize width 10px" >/dev/null || refuse "$(tl '%s refused the resize' "$WM_NAME")"
}
# Super+q is sway's own kill, at once. sway marks the window first (a mark names one window), then runs `desktop window
# closing`: a window that still wears the mark did not close yet. A second press on that same window within
# LAYOUT_CLOSE_CS opens home at the windows, where its row offers to end the program. Nothing is ended by a key
LAYOUT_CLOSE_CS=500   # hundredths of a second between the two presses
layout_close_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-window.close"; }
layout_closing() {   # after Super+q
    _lcw=$(wm_tree | jq -r '[.. | objects | select((.marks? // []) | index("_spark_close")) | .id][0] // empty' 2>/dev/null) || _lcw=''
    [ -n "$_lcw" ] || { rm -f "$(layout_close_file)"; return 0; }   # it closed
    _lcn=$(layout_tap_now); _lci=''; _lct=0
    read -r _lci _lct 2>/dev/null < "$(layout_close_file)" || :
    case $_lct in ''|*[!0-9]*) _lct=0 ;; esac
    if [ "$_lci" = "$_lcw" ] && [ $((_lcn - _lct)) -le "$LAYOUT_CLOSE_CS" ]; then rm -f "$(layout_close_file)"; home_open window
    else printf '%s %s\n' "$_lcw" "$_lcn" > "$(layout_close_file)"; fi
}
layout_window() {   # layout_window float|left|right|up|down|max|min|toggle|restore|fit [ID] | move|focus|tap DIR | resize left|right | back | refit | new -- the focused window, or the window ID; every placed window in sight; the window just opened (the sway rule's); fit: a floating window larger than its screen (the pad's)
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS, which has its own window keys')"
    if [ "${1:-}" = closing ]; then wm_session || return 0; layout_closing; return 0; fi   # Super+q's second half: no word to a person, so none refused
    case ${1:-} in float|left|right|up|down|max|min|toggle|restore|refit|new|fit|move|focus|tap|resize|back) ;; *) refuse "$(tl 'window takes float, left, right, up, down, max, min, toggle, restore, move, focus, tap, resize, back or refit')" ;; esac
    wm_session || refuse "$(tl "moves the desktop's windows: run it inside it")"
    case $1 in refit|new|fit) ;; *) layout_key_lock ;; esac   # a key acts on what the press before it left
    wm_tree > "$TMP/tree" && [ -s "$TMP/tree" ] || refuse "$(tl '%s did not answer' "$WM_NAME")"   # the tree, its one question before the command: a press is waited on
    if [ "$1" = resize ]; then
        [ "$#" = 2 ] || refuse "$(tl 'window resize takes left or right')"
        layout_window_resize "$2"; return
    fi
    _dwid=${2:-}; _dmv=''
    [ "$1 $_dwid" != 'refit screen' ] || { layout_dialog_in_sight; _dwid=''; }   # a screen changed under it
    case $1 in move|focus|tap) case $_dwid in left|right|up|down) _dmv=$_dwid; _dwid='' ;; *) refuse "$(tl 'window %s takes left, right, up or down' "$1")" ;; esac ;; esac
    case $_dwid in *[!0-9]*) refuse "$(tl "window takes a window's ID, its digits, after the word")" ;; esac
    case $1 in restore) layout_window_restore "$_dwid"; return ;; refit) layout_window_refit; return ;; new) layout_window_new; return ;; fit) layout_window_fit; return ;; back) layout_window_back; return ;; tap) layout_window_tap "$_dmv"; return ;; esac
    # an arrow key while the pad has the keyboard is the pad's: along its edge it picks, away from it Ctrl brings the window back
    if [ -z "$_dwid" ]; then
        case $1 in left|right|up|down) _dpk=place; _dpd=$1 ;; move|focus) _dpk=$1; _dpd=$_dmv ;; *) _dpk='' ;; esac
        if [ -n "$_dpk" ] && winpad_owns >/dev/null; then winpad_arrow "$_dpk" "$_dpd"; return; fi
    fi
    [ "$1" != focus ] || { layout_window_focus "$_dmv"; return; }
    layout_window_do "$1"
}
# Float or tile (Super+Shift+space, the tile-or-float button on a title): a tiled window floats at its own size, the
# one its app asked for or the one it had the last time it floated, as large as its screen's area allows (the screen
# less the bar and the gaps), centered there. The window beside it in the tiling keeps a spot mark, and the window
# tiled again goes back to that spot. A window larger than its screen that sway floated or moved itself is made to fit
layout_float_fit() { _ffw=$1; [ "$_ffw" -le "$3" ] || _ffw=$3; _ffh=$2; [ "$_ffh" -le "$4" ] || _ffh=$4; echo "$_ffw $_ffh"; }   # layout_float_fit W H AW AH -> "W H", each side no larger than the area's
layout_window_spots() {   # layout_window_spots ID -> the window's spot marks, where it left the tiling: "MARK HOLDER SAME" a line, SAME 1 where the holder tiles on the window's own workspace; after layout_window read the tree
    jq -r --argjson i "$1" '([.. | objects | select(.type == "workspace") | select(any(.. | objects; .id? == $i))][0] // {}) as $w
        | [$w.nodes[]? | .. | objects | .id? // empty] as $tiles
        | .. | objects | select(.id? != null) | . as $c | (.marks // [])[] | select(startswith("_spark-shell.spot.") and endswith(".\($i)"))
        | "\(.) \($c.id) \(if ($tiles | index($c.id)) != null then 1 else 0 end)"' "$TMP/tree" 2>/dev/null || :
}
layout_window_float() {   # after layout_window_do read the window: the command that floats it from the tiling, and the spot it leaves marked
    if [ "$_dsz" != - ]; then   # the size it kept: _spark-shell.size.W.H.ID
        _dfz=${_dsz#_spark-shell.size.}; _dfbw=${_dfz%%.*}; _dfz=${_dfz#*.}; _dfbh=${_dfz%%.*}
    elif [ "$_dgw" -gt 0 ] && [ "$_dgh" -gt 0 ]; then   # the app's own, its frame and the band around it
        _dfbw=$((_dgw + _dfw)); _dfbh=$((_dgh + _dfh + _ddh))
    else _dfbw=$((_daw * 2 / 3)); _dfbh=$((_dah * 2 / 3)); fi   # none known: two thirds of the area
    case "$_dfbw.$_dfbh" in *[!0-9.]*|.*|*.) _dfbw=$((_daw * 2 / 3)); _dfbh=$((_dah * 2 / 3)) ;; esac
    # shellcheck disable=SC2046   # two numbers, split on purpose
    set -- $(layout_float_fit "$_dfbw" "$_dfbh" "$_daw" "$_dah")
    _dc="${_dfs}${_du}${_dun}floating enable, border ${BORDER:-normal 1}, resize set width $1 px height $2 px, move position center"; _ds=floating
    # its spot: the window before it, else the one after it, else the split it ended
    _dsp=$(jq -r --argjson i "$_did" 'def leaf: ((.nodes // []) | length) == 0;
        [.. | objects | select((.type == "workspace" or .type == "con") and any((.nodes // [])[]; .id == $i))][0] // empty
        | . as $p | .nodes as $n | ($n | map(.id) | index($i)) as $k
        | if $k > 0 and ($n[$k - 1] | leaf) then "after \($n[$k - 1].id)"
          elif $k < ($n | length) - 1 and ($n[$k + 1] | leaf) then "before \($n[$k + 1].id)"
          elif $p.type == "con" and $k > 0 and $k == ($n | length) - 1 then "in \($p.id)"
          else empty end' "$TMP/tree" 2>/dev/null) || _dsp=''
    for _dsx in $(layout_window_spots "$_did" | cut -d' ' -f1); do _dpre="${_dpre}unmark $_dsx; "; done   # an older one goes
    [ -z "$_dsp" ] || _dpre="${_dpre}[con_id=${_dsp#* }] mark --add _spark-shell.spot.${_dsp%% *}.$_did; "
}
layout_window_tile() {   # after layout_window_do read the window: the command that tiles it again at the spot it left, its size kept for the next float
    _dc="${_du}${_dun}floating disable"; _ds=tiled; _dsu=''
    while read -r _dsm _ _dss; do
        [ -n "${_dsm:-}" ] || continue
        _dpost="$_dpost; unmark $_dsm"
        if [ -z "$_dsu" ] && [ "$_dss" = 1 ]; then _dsu=$_dsm; fi
    done <<EOF
$(layout_window_spots "$_did")
EOF
    case $_dsu in   # a spot on another workspace, or one whose holder floats now, is passed over: the tiling takes it where it takes a new one
        _spark-shell.spot.before.*) _dc="$_dc, move container to mark $_dsu, swap container with mark $_dsu" ;;
        _spark-shell.spot.?*) _dc="$_dc, move container to mark $_dsu" ;;
    esac
    _dc="$_dc, mark --add _spark-shell.yours.$_did"   # tiled by the person: a new window's rule leaves it tiled
    [ "$_dsz" = - ] || _dc="$_dc, unmark $_dsz"
    [ "$_drw" -le 0 ] || [ "$_drh" -le 0 ] || _dc="$_dc, mark --add _spark-shell.size.$_drw.$((_drh + _ddh)).$_did"
}
layout_window_free() {   # layout_window_free ID -- the other tiled windows on window ID's workspace float where they stand, free: a window a place key took from the tiling leaves none under it (v0.176); their commands go first, in _dpre; after layout_window read the tree
    jq -r --argjson i "$1" '[.. | objects | select(.type == "workspace") | select(any(.nodes[]? | .. | objects; .id? == $i))][0] // empty
        | [.nodes[]? | .. | objects | select(.type? == "con" and ((.nodes // []) | length) == 0 and .id != $i)] | sort_by(.visible == true) | .[]
        | "\(.id) \(.rect.x) \(.rect.y - (.deco_rect.height // 0)) \(.rect.width) \(.rect.height + (.deco_rect.height // 0))"' "$TMP/tree" > "$TMP/free" 2>/dev/null || :
    while read -r _dfi _dfx _dfy _dfw2 _dfh2; do
        [ -n "${_dfh2:-}" ] || continue
        _dpre="${_dpre}[con_id=$_dfi] floating enable, border ${BORDER:-normal 1}, resize set width $_dfw2 px height $_dfh2 px, move absolute position $_dfx $_dfy; "
    done < "$TMP/free"
}
layout_window_fit() {   # after layout_window read the tree: the floating window _dwid names, else the focused one, no larger than its screen's area, centered there; one that fits stays where it is
    _fw=$(jq -r --arg id "$_dwid" '[.. | objects | select(.type == "workspace" and .name != "__i3_scratch") | . as $w | .floating_nodes[]?
        | select(if $id == "" then any(.. | objects; .focused? == true) else any(.. | objects; (.id? | tostring) == $id) end)
        | "\(.id) \(.fullscreen_mode // 0) \(.rect.width // 0) \((.rect.height // 0) + (.deco_rect.height // 0)) \([.. | objects | .app_id? // empty] | if length == 0 then "-" else join(",") end) \($w.rect.width) \($w.rect.height)"][0] // empty' "$TMP/tree" 2>/dev/null)
    [ -n "$_fw" ] || { echo "$(tl 'the window does not float on a screen: the tiling sizes it')"; return 0; }
    # shellcheck disable=SC2086   # the seven words, split on purpose
    set -- $_fw
    case ",$5," in *,spark-dialog,*|*,spark-preview,*|*,spark-idle,*) echo "$(tl 'the window places itself')"; return 0 ;; esac
    [ "$2" = 0 ] || { echo "$(tl 'the window fills the screen')"; return 0; }
    if [ "$3" -le $(($6 + 2)) ] && [ "$4" -le $(($7 + 2)) ]; then echo "$(tl 'the window fits its screen')"; return 0; fi
    # shellcheck disable=SC2046   # two numbers, split on purpose
    set -- "$1" $(layout_float_fit "$3" "$4" "$6" "$7")
    wm_on "con_id=$1" "resize set width $2 px height $3 px, move position center" >/dev/null 2>&1 || refuse "$(tl '%s refused: resize set width %s px height %s px' "$WM_NAME" "$2" "$3")"
    winpad_look
    echo "$(tl 'the window is as large as its screen allows, centered there')"
}
layout_window_do() {   # layout_window_do KIND -- the window _dwid names, else the focused one, after layout_window read the tree: KIND as layout_window takes it, or send (_dmv the way)
    # the window: ID TYPE FULL X Y W H TILED MARKS TITLE, the app's own size (its natural geometry) and the frame around
    # it, and the size mark it kept from the last time it floated; then its workspace's area and screen: one read of the tree
    _dw=$(jq -r --arg id "$_dwid" '[.nodes[]? | select(.type == "output") | .name as $o | .. | objects | select(.type? == "workspace") | .rect as $a
        | .. | objects | select((if $id == "" then .focused == true else (.id | tostring) == $id end) and (.type == "con" or .type == "floating_con"))
        | "\(.id) \(.type) \(.fullscreen_mode // 0) \(.rect.x // 0) \(.rect.y // 0) \(.rect.width // 0) \(.rect.height // 0) \([(.marks // [])[] | select(startswith("_spark-shell.tiled."))] | length) \([(.marks // [])[] | select(startswith("_spark-shell.place.") or startswith("_spark-shell.area.") or startswith("_spark-shell.from."))] | if length == 0 then "-" else join(",") end) \(.deco_rect.height // 0)"
        + " \(.geometry.width // 0) \(.geometry.height // 0) \(if .window_rect then (.rect.width // 0) - .window_rect.width else 0 end) \(if .window_rect then (.rect.height // 0) - .window_rect.height else 0 end) \([(.marks // [])[] | select(startswith("_spark-shell.size."))][0] // "-")"
        + " \($a.x) \($a.y) \($a.width) \($a.height) \($o)"][0] // empty' "$TMP/tree" 2>/dev/null)
    [ -n "$_dw" ] || refuse "$(tl 'no window has the focus')"
    set -- "$1" $_dw
    _dt=${9:-0}   # 1: the window keys floated it from the tiling (its _spark-shell.tiled mark)
    _dmk=${10:--}; _dun=$(layout_place_unmarks "$_dmk")   # the place it wore: every key gives another, or none
    _ddh=${11:-0}   # the title band above the rect: the window's box is both
    _dgw=${12:-0} _dgh=${13:-0} _dfw=${14:-0} _dfh=${15:-0} _dsz=${16:--}   # its own size, its frame, the size it kept
    _drw=$7 _drh=$8   # its rect's size, the box less the band
    _da="${17} ${18} ${19} ${20} ${21}"
    _dr="$5 $(($6 - _ddh)) $7 $(($8 + _ddh))"
    _dout=${_da##* }; _da=${_da% *}
    _dedge=$(winpad_edge_on "$_dout")   # the pad's edge on the window's screen, or none
    # shellcheck disable=SC2086   # four numbers, split on purpose
    set -- "$1" "$2" "$3" "$4" $_da   # KIND ID TYPE FULL X Y W H
    _did=$2; _dtype=$3; _dax=$5; _day=$6; _daw=$7; _dah=$8
    _dfs=''; [ "$4" = 0 ] || _dfs='fullscreen disable, '
    _dp=free   # where it sits: a floating window the keys move, not full screen
    # shellcheck disable=SC2086   # four numbers, split on purpose
    [ "$3" != floating_con ] || [ "$4" != 0 ] || _dp=$(layout_window_place $_dr "$5" "$6" "$7" "$8")
    _du=''; [ "$_dt" = 0 ] || _du="unmark _spark-shell.tiled.$2, "   # the float key, or the pad, ends what the tiling mark says
    _dpad=''; _dpre=''; _dpost=''; _dkeys=''; _dfree=''
    _dk=$1
    if [ "$_dk" = toggle ]; then   # the whole screen, or back where it came from
        _dk=max; _dfrom=$(layout_mark_from "$_dmk"); [ "$_dp" != FF ] || { _dk=from; [ -n "$_dfrom" ] || _dfrom=free; }   # one that fills it and wears no way back floats
    fi
    case $_dk in
        from) layout_window_from "$_dfrom" ;;
        move) layout_window_move "$_dmv" ;;
        send) layout_window_send "$_dmv" ;;
        float) if [ "$3" = floating_con ]; then layout_window_tile; else layout_window_float "$7" "$8"; fi ;;
        *) if [ -z "$_dwid" ] && [ "$_dk" != max ] && [ "$_dk" != min ]; then
                # an arrow on the focused window: the table, by the pad's edge on its screen, floating or tiled, and where it is
                _dmode=float; [ "$3" = floating_con ] || _dmode=tile
                _dshape=$_dp
                if [ "$4" != 0 ]; then _dshape=FF   # over the whole screen: as if maximized
                elif [ "$_dmode" = tile ]; then
                    # shellcheck disable=SC2086   # four numbers, split on purpose
                    _dshape=$(layout_window_place $_dr "$5" "$6" "$7" "$8")   # the tile's actual bounds: a half of the area, else the whole of it
                fi
                [ "$_dmode" = float ] || case $_dshape in LF|RF|FT|FB) ;; *) _dshape=full ;; esac
                _dn=$(layout_key_next "$_dedge" "$_dmode" "$_dshape" "$_dk"); _dfree=1
            else
                [ -z "$_dwid" ] || case $_dk in left|right|up|down) _dp=free ;; esac   # a window named by its ID goes to the half the word says
                _dn=$(layout_window_next "$_dk" "$_dp")
                [ -z "$_dwid" ] || case $_dk in up) _dn=FT ;; down) _dn=FB ;; esac
            fi
            if [ "$_dn" = stay ]; then
                _dc=''; _ds=$(layout_window_said "$_dp")
            elif [ "$_dn" = min ]; then
                _dk=$_dp; [ "$_dk" != free ] || { _dk=float; [ "$3" = floating_con ] || _dk=tiled; }   # the place it leaves, else floating or tiled
                [ "$_dt" = 0 ] || [ "$_dedge" != none ] || _dk=tiled   # floated from the tiling by a key: it tiles again when it comes back from a pad set free
                _ds=$(tl 'minimized: a click or Super+minus restores it'); _dpad=1
                [ -n "$_dwid" ] || { _dkeys=1; _ds=$(tl 'minimized and selected: Enter restores it, Esc leaves'); }   # a key: the keyboard goes to its entry
                # a window inside a floating container (a split or tabs key on a placed window): the compositor sends the
                # container whole, so each window in it is marked, and the group comes back floating as it left
                _dgrp=$(layout_window_group "$2")
                if [ -n "$_dgrp" ]; then
                    _dk=float
                    for _dg in $_dgrp; do _dpre="${_dpre}[con_id=$_dg] mark --add _spark-shell.min.float.$_dg; "; done
                    _ds=$(tl 'minimized with the windows beside it: a click or Super+minus restores them')
                fi
                _dc="${_dfs}${_du}${_dun}mark --add _spark-shell.min.$_dk.$2, move scratchpad"
            else
                _dtm=$_du; [ "$3" = floating_con ] || _dtm="mark --add _spark-shell.tiled.$2, "   # from the tiling: a second place a key gives it replaces the mark
                [ "$3" = floating_con ] || [ -z "$_dfree" ] || layout_window_free "$2"   # a place key's, from the tiling: no tile is left under it; the fill, max and a window named by its ID leave the tiling as it was
                _dfm=''   # the whole screen keeps where it came from, for the double-click back
                if [ "$_dn" = FF ]; then
                    _dfm=$_dp; [ "$_dfm" != free ] || { _dfm=$(printf '%s' "$_dr" | tr ' ' '.'); [ "$3" = floating_con ] || _dfm=tiled; }
                    [ "$_dfm" != FF ] || { _dfm=$(layout_mark_from "$_dmk"); [ "$_dfm" != FF ] || _dfm=''; }   # maximized already: where it came from stays what it was
                    [ -z "$_dfm" ] || _dfm=", mark --add _spark-shell.from.$_dfm.$2"
                fi
                # shellcheck disable=SC2046   # four numbers, split on purpose
                set -- "$@" $(layout_window_at "$_dn" "$5" "$6" "$7" "$8")
                _dc="${_dfs}${_dtm}${_dun}floating enable, border ${BORDER:-normal 1}, resize set width ${11} px height ${12} px, move absolute position $9 ${10}$(layout_place_marks "$_dn" "$2" "$5" "$6" "$7" "$8")$_dfm"; _ds=$(layout_window_said "$_dn")
            fi ;;
    esac
    if [ -n "$_dc" ]; then   # no command: a move key on a window at the edge, a place key on a window at its place
        wm_send "${_dpre}[con_id=$2] $_dc$_dpost" >/dev/null 2>&1 || refuse "$(tl '%s refused: %s' "$WM_NAME" "$_dc")"
        winpad_look
    fi
    if [ -n "$_dpad" ]; then   # the pad shows it, its entry with the keyboard after a key; and the bar's count
        if [ -n "$_dkeys" ]; then winpad_keys_to "$_did"; else winpad_wake; fi
        bar_redraw
    fi
    echo "$(tl 'the window is %s' "$_ds")"
}
layout_window_back() {   # the window before this one: the pad walks its order (a press within a second goes further); with no pad, the one before only
    if winpad_pid >/dev/null; then wm_tick spark-winpad.back >/dev/null 2>&1 || refuse "$(tl '%s did not answer' "$WM_NAME")"; echo "the window before"; return; fi
    _bi=$(jq -r 'def child(n; i): ([n.nodes[]?, n.floating_nodes[]?] | map(select(.id == i)) | .[0]);
        def leaf(n): (child(n; n.focus[0]?)) as $c | if $c == null then n else leaf($c) end;
        def prev(n): (child(n; n.focus[0]?)) as $c | (if $c == null then null else prev($c) end) as $d
            | if $d != null then $d elif (n.focus | length) >= 2 then leaf(child(n; n.focus[1])) else null end;
        [.. | objects | select(.type == "workspace" and .name != "__i3_scratch") | select([.. | objects | select(.focused == true)] | length > 0)][0] as $w
        | if $w == null then empty else (prev($w) | .id // empty) end' "$TMP/tree" 2>/dev/null)
    [ -n "$_bi" ] || refuse "$(tl 'no window came before')"
    wm_on "con_id=$_bi" focus >/dev/null 2>&1 || refuse "$(tl '%s refused: focus' "$WM_NAME")"
    echo "$(tl 'the window before')"
}
layout_window_restore() {   # layout_window_restore [ID [SCREEN]] -- the window ID from the pad, else the last one, back at the place it left, on SCREEN's workspace in sight, else the focused one; after layout_window read the tree
    _dfo=''; _dsa=''   # a screen named: the focus there first, as the pad's own click does, and its area
    if [ -n "${2:-}" ]; then
        case $2 in *[!A-Za-z0-9_.-]*) refuse "$(tl "window restore takes a screen's name")" ;; esac
        _dsa=$(layout_output_area "$2"); [ -n "$_dsa" ] || refuse "$(tl 'no screen %s' "$2")"
        _dfo="focus output \"$2\"; "
    fi
    # the window, its mark and the scratchpad's node it stands in: itself, or the floating container that went with it, and that node's box
    _dm=$(jq -r --arg id "${1:-}" '[.. | objects | select(.type == "workspace" and .name == "__i3_scratch") | .floating_nodes[]? | . as $top
        | .. | objects | select((.marks? | type) == "array") | . as $c
        | select($id == "" or (.id | tostring) == $id) | .marks[] | select(startswith("_spark-shell.min."))
        | "\($c.id) \(.) \($top.id) \($top.rect.width // 0) \(($top.rect.height // 0) + ($top.deco_rect.height // 0))"] | last // empty' "$TMP/tree" 2>/dev/null)
    [ -n "$_dm" ] || { [ -z "${1:-}" ] || refuse "$(tl 'window %s is not minimized' "$1")"; refuse "$(tl 'no minimized windows')"; }
    _di=''; _dmark=''; _dtop=''; _dbw=0; _dbh=0
    read -r _di _dmark _dtop _dbw _dbh <<EOF
$_dm
EOF
    _dk=${_dmark#_spark-shell.min.}; _dk=${_dk%%.*}
    _dc="unmark $_dmark, scratchpad show"
    if [ "$_dtop" != "$_di" ]; then   # in a container: the group comes back as it left, floating, and every mark in it goes
        _dpre=$(jq -r --argjson t "$_dtop" --argjson i "$_di" '[.. | objects | select(.type == "workspace" and .name == "__i3_scratch") | .floating_nodes[]? | select(.id == $t)
            | .. | objects | select((.marks? | type) == "array" and .id != $i) | . as $c | .marks[] | select(startswith("_spark-shell.min.")) | "[con_id=\($c.id)] unmark \(.); "] | join("")' "$TMP/tree" 2>/dev/null)
        wm_send "${_dfo}${_dpre}[con_id=$_di] $_dc" >/dev/null 2>&1 || refuse "$(tl '%s refused: %s' "$WM_NAME" "$_dc")"
        winpad_look
        bar_redraw
        if [ -n "$_dpre" ]; then echo "$(tl 'the windows are back, floating')"; else echo "$(tl 'the window is back, floating')"; fi
        return
    fi
    case $_dk in
        tiled) _dc="$_dc, floating disable"; _ds=tiled ;;
        float) _ds=floating
            # it keeps its box, no larger than the screen it comes back on: sway would give one that comes back on another
            # screen the size its app asked for, which may be another screen's (a 1350 pixels tall Firefox on a 1080 one)
            _da=$_dsa
            [ -n "$_da" ] || _da=$(jq -r '[.. | objects | select(.type == "workspace" and .name != "__i3_scratch") | select([.. | objects | select(.focused == true)] | length > 0)][0].rect // empty
                | "\(.width) \(.height)"' "$TMP/tree" 2>/dev/null) || _da=''
            [ -z "$_dsa" ] || _da=${_dsa#* * }
            case "$_dbw $_dbh $_da" in
                *[!0-9\ ]*|'0 '*|*' 0 '*|*' 0'|*' '|*'  '*) ;;   # no box or no area known: as sway shows it
                *) # shellcheck disable=SC2046,SC2086   # four numbers, split on purpose
                    set -- $(layout_float_fit "$_dbw" "$_dbh" $_da)
                    _dc="$_dc, resize set width $1 px height $2 px"
                    [ "$1 $2" = "$_dbw $_dbh" ] || _dc="$_dc, move position center" ;;
            esac ;;
        *) _da=$_dsa
            [ -n "$_da" ] || _da=$(jq -r '[.. | objects | select(.type == "workspace" and .name != "__i3_scratch") | select([.. | objects | select(.focused == true)] | length > 0)][0].rect // empty
                | "\(.x) \(.y) \(.width) \(.height)"' "$TMP/tree" 2>/dev/null)
            # the pad has the keyboard, so no window or workspace has the focus: the screen the compositor's focus is on, where the window shows
            [ -n "$_da" ] || { _dfn=$(wm_outputs | jq -r '[.[] | select(.focused)][0].name // empty' 2>/dev/null) || _dfn=''; [ -z "$_dfn" ] || _da=$(layout_output_area "$_dfn"); }
            [ -n "$_da" ] || refuse "$(tl 'no workspace has the focus')"
            # shellcheck disable=SC2046,SC2086   # four numbers, split on purpose
            set -- $(layout_window_at "$_dk" $_da)
            # shellcheck disable=SC2086   # four numbers, split on purpose
            _dc="$_dc, floating disable, floating enable, border ${BORDER:-normal 1}, resize set width $3 px height $4 px, move absolute position $1 $2$(layout_place_marks "$_dk" "$_di" $_da)"; _ds=$(layout_window_said "$_dk") ;;
    esac
    wm_send "${_dfo}[con_id=$_di] $_dc" >/dev/null 2>&1 || refuse "$(tl '%s refused: %s' "$WM_NAME" "$_dc")"
    winpad_look
    bar_redraw   # one window fewer on the pad
    echo "$(tl 'the window is back, %s' "$_ds")"
}
# One window key at a time: sway starts each press's run at once, and two runs that read the tree together would
# both take the same step. A press waits for the one before it to act, a second and a half at most; a lock its
# run left behind (refused, ended) is taken over at once. A lock that cannot be made refuses the press
layout_key_lockfile() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-window.lock"; }
layout_key_lock() {
    _klf=$(layout_key_lockfile); _kli=0
    while :; do
        _klr=0; lock_make "$_klf" "$$" || _klr=$?
        case $_klr in 0) break ;; 2) echo "$(tl "spark-shell: the %s's lock could not be written, so nothing was (%s)" window "$_klf")"; exit 1 ;; esac
        [ "$(lock_state "$_klf")" != gone ] || ! lock_clear "$_klf" gone "$$" || continue
        _kli=$((_kli + 1)); [ "$_kli" -lt 75 ] || { lock_drop "$_klf"; _kli=0; }
        sleep 0.02
    done
    _klock=1
}
layout_key_unlock() { [ -n "${_klock:-}" ] || return 0; _klock=''; _klp=''; { read -r _klp < "$(layout_key_lockfile)"; } 2>/dev/null || :; [ "$_klp" != "$$" ] || lock_drop "$(layout_key_lockfile)"; }
# Super+Ctrl+arrow as the default binding sends it (the table of 2026-11-28): where a screen is that way, two taps
# of the same arrow within LAYOUT_TAP_CS send the window there at once, and a tap alone acts when that time is up;
# where none is, a tap acts at once. One tap waits at a time, for the window or the pad's entry that had the keyboard:
# another arrow acts it first, and a change of focus, of the picked entry or of the screens drops it. `desktop window
# DIR` is the tap alone, at once, for a key of a person's own
LAYOUT_TAP_CS=30   # hundredths of a second between a pair's two taps, as each run starts
layout_tap_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-window.tap"; }
layout_tap_now() { _tun=''; read -r _tun _ 2>/dev/null < /proc/uptime || :; case $_tun in *[0-9].[0-9][0-9]) echo "${_tun%.*}${_tun#*.}" ;; *) echo 0 ;; esac; }   # hundredths of a second since boot: a clock no one sets, read with no program run
layout_tap_read() {   # layout_tap_read DIR -- after the tree was read: _town who has the keyboard (win:ID, or pad:ID:SCREEN, the entry picked), _tout its screen, _ttopo the screens as they stand, _tnb the screen DIR of it or nothing; false when no one has it. The screens asked once
    wm_outputs > "$TMP/outputs" 2>/dev/null || :
    if _tpo=$(winpad_owns); then
        # shellcheck disable=SC2086   # SCREEN ID EDGE, split on purpose
        set -- "$1" $_tpo
        _town="pad:$3:$2"; _tout=$2
    else
        _tw=$(jq -r '[.nodes[]? | select(.type == "output") | .name as $o | .. | objects | select(.focused? == true and (.type == "con" or .type == "floating_con")) | "\(.id) \($o)"][0] // empty' "$TMP/tree" 2>/dev/null) || _tw=''
        [ -n "$_tw" ] || { _ttopo=''; _tnb=''; return 1; }
        _town="win:${_tw%% *}"; _tout=${_tw#* }
    fi
    _tl=$(jq -r --arg n "$_tout" --arg d "$1" '[.[] | select(.active)] as $a
        | ([$a[] | "\(.name)@\(.rect.x),\(.rect.y),\(.rect.width),\(.rect.height)"] | join(";")),
          (([$a[] | select(.name == $n)][0].rect) as $r | if $r == null then "" else ([$a[] | select(if $d == "left" then .rect.x + .rect.width <= $r.x
              elif $d == "right" then .rect.x >= $r.x + $r.width elif $d == "up" then .rect.y + .rect.height <= $r.y else .rect.y >= $r.y + $r.height end)]
            | (if $d == "left" then max_by(.rect.x + .rect.width) elif $d == "right" then min_by(.rect.x) elif $d == "up" then max_by(.rect.y + .rect.height) else min_by(.rect.y) end) | .name // "") end)' "$TMP/outputs" 2>/dev/null) || _tl=''
    case $_tl in *"$NL"*) _ttopo=${_tl%%"$NL"*}; _tnb=${_tl#*"$NL"} ;; *) _ttopo=$_tl; _tnb='' ;; esac   # the toward screen as layout_output_toward finds it
}
layout_tap_single() {   # layout_tap_single DIR OWNER SCREENS -- a tap's own press, for the owner it was made for, while it still has the keyboard and the screens stand as they did
    [ "$2 $3" = "$_town $_ttopo" ] || { echo "$(tl 'the tap was for a window that no longer has the keyboard: nothing moved')"; return 0; }
    case $2 in
        pad:*) winpad_arrow place "$1" ;;
        *) _dwid=''; _dmv=''; layout_window_do "$1" ;;
    esac
}
layout_tap_send() {   # layout_tap_send DIR -- a pair: the window to the screen that way, _tnb; the pad's entry comes back there, with the keyboard
    case $_town in
        pad:*) _tid=${_town#pad:}; _tid=${_tid%%:*}
            layout_window_restore "$_tid" "$_tnb"
            winpad_order release || : ;;
        *) _dwid=''; _dmv=$1; layout_window_do send ;;
    esac
}
layout_window_tap() {   # layout_window_tap DIR -- after layout_window read the tree
    _tnow=$(layout_tap_now)
    layout_tap_read "$1" || refuse "$(tl 'no window has the focus')"
    _tf=$(layout_tap_file)
    if mv "$_tf" "$_tf.$$" 2>/dev/null; then   # a tap waits: this press's now
        _pd=''; _po=''; _pt=0; _ptopo=''
        read -r _pd _po _pt _ _ptopo 2>/dev/null < "$_tf.$$" || :
        rm -f "$_tf.$$"
        case $_pt in ''|*[!0-9]*) _pt=0 ;; esac
        if [ -n "$_tnb" ] && [ "$_pd $_po $_ptopo" = "$1 $_town $_ttopo" ] && [ $((_tnow - _pt)) -le "$LAYOUT_TAP_CS" ]; then
            layout_tap_send "$1"; return
        fi
        if [ -n "$_pd" ]; then   # another arrow, or a slow second tap: the one before acts first, as its own press, then this one on what it left
            layout_tap_single "$_pd" "$_po" "$_ptopo" >/dev/null
            wm_tree > "$TMP/tree" || refuse "$(tl '%s did not answer' "$WM_NAME")"
            layout_tap_read "$1" || refuse "$(tl 'no window has the focus')"
        fi
    fi
    if [ -z "$_tnb" ]; then layout_tap_single "$1" "$_town" "$_ttopo"; return; fi
    _tk=$$.$_tnow
    { printf '%s %s %s %s %s\n' "$1" "$_town" "$_tnow" "$_tk" "$_ttopo" > "$_tf.new.$$" && mv "$_tf.new.$$" "$_tf"; } 2>/dev/null || { layout_tap_single "$1" "$_town" "$_ttopo"; return; }
    layout_key_unlock   # the second tap comes while this one waits
    sleep 0.3   # LAYOUT_TAP_CS
    _pk=''; read -r _ _ _ _pk _ 2>/dev/null < "$_tf" || :
    [ "$_pk" = "$_tk" ] || return 0   # a second tap took it, or another arrow acted it
    mv "$_tf" "$_tf.$$" 2>/dev/null || return 0
    _pk=''; read -r _ _ _ _pk _ 2>/dev/null < "$_tf.$$" || :
    if [ "$_pk" != "$_tk" ]; then ln "$_tf.$$" "$_tf" 2>/dev/null || :; rm -f "$_tf.$$"; return 0; fi   # another's after all: left for it
    rm -f "$_tf.$$"
    layout_key_lock
    _two=$_town; _twt=$_ttopo
    wm_tree > "$TMP/tree" || refuse "$(tl '%s did not answer' "$WM_NAME")"
    layout_tap_read "$1" || { echo "$(tl 'the tap was for a window that no longer has the keyboard: nothing moved')"; return 0; }
    layout_tap_single "$1" "$_two" "$_twt"
}
# Super+arrow: the nearest window in sight that way, tiled or floating, on this screen or the next. A window is in
# sight by the part of it no floating window above covers, thinner strips than 24 pixels not counted; one covered
# whole, behind a tab or on the pad is passed over. In the tiling with no floating window on the workspace, or with
# a tab or a stack that way, the compositor moves the focus itself, as before. With no window that way the screen
# that way takes the focus, else it stays
layout_window_focus() {   # layout_window_focus DIR -- after layout_window read the tree
    _fg=$(jq -r --arg d "$1" '
        def box: [.rect.x, .rect.y - (.deco_rect.height // 0), .rect.x + .rect.width, .rect.y + .rect.height];
        def leaf: select((.type == "con" or .type == "floating_con") and ((.nodes // []) | length) == 0 and (.pid != null or .app_id != null or .window_properties != null));
        def minus($b): . as $a | ([$a[0], $b[0]] | max) as $x1 | ([$a[1], $b[1]] | max) as $y1 | ([$a[2], $b[2]] | min) as $x2 | ([$a[3], $b[3]] | min) as $y2
            | if $x1 >= $x2 or $y1 >= $y2 then [$a]
              else [[$a[0], $a[1], $a[2], $y1], [$a[0], $y2, $a[2], $a[3]], [$a[0], $y1, $x1, $y2], [$x2, $y1, $a[2], $y2]] end
            | map(select(.[2] - .[0] >= 24 and .[3] - .[1] >= 24));
        def seen($over): reduce $over[] as $c ([box]; map(minus($c)) | add // []);
        def area: (.[2] - .[0]) * (.[3] - .[1]);
        def spot: . as $p | (map(area) | add // 0) as $a
            | if $a == 0 then null else {x: (map(area * (.[0] + .[2]) / 2) | add / $a), y: (map(area * (.[1] + .[3]) / 2) | add / $a),
                x1: (map(.[0]) | min), y1: (map(.[1]) | min), x2: (map(.[2]) | max), y2: (map(.[3]) | max)} end;
        def mag: if . < 0 then -. else . end;
        def across: $d == "left" or $d == "right";
        def axis: if across then ["splith", "tabbed"] else ["splitv", "stacked"] end;
        def back: $d == "left" or $d == "up";
        # the deepest container of the axis that has a child that way of the one holding the window: its layout
        def way($f): if .id == $f then null
            else . as $n | ([(.nodes // []) | to_entries[] | select(any(.value | .. | objects; .id? == $f))][0]) as $e
                | if $e == null then null else
                    ($e.value | way($f)) as $deeper
                    | if $deeper != null then $deeper
                      elif ([$n.layout] | inside(axis)) and ((back and $e.key > 0) or ((back | not) and $e.key < (($n.nodes | length) - 1))) then $n.layout
                      else null end end end;
        [.nodes[]? | select(.type == "output" and .name != "__i3") | .current_workspace as $cw | .nodes[]? | select(.type == "workspace" and .name == $cw)
            | . as $w | ($w.floating_nodes // []) as $fl | ($fl | map(box)) as $boxes
            | ([$w.nodes[]? | .. | objects | leaf | select(.visible == true) | {id, focused, tiled: true, w: $w, floats: ($fl | length), p: seen($boxes), own: box}]
               + [$fl | to_entries[] | .key as $k | .value | .. | objects | leaf | select(.visible == true) | {id, focused, tiled: false, w: $w, floats: ($fl | length), p: seen($boxes[$k + 1:]), own: box}])[]
        ] as $all
        | ([$all[] | select(.focused)][0]) as $f
        | if $f == null then "sway"
          elif $f.tiled and ($f.floats == 0 or ([($f.w | way($f.id))] | inside(["tabbed", "stacked"]))) then "sway"
          else (($f.p | spot) // ($f.own | [.] | spot)) as $fs
            | [$all[] | select(.id != $f.id) | . + {s: (.p | spot)} | select(.s != null)
                | select(if $d == "right" then .s.x > $fs.x + 1 elif $d == "left" then .s.x < $fs.x - 1 elif $d == "down" then .s.y > $fs.y + 1 else .s.y < $fs.y - 1 end)
                | . + {rank: [(if across then (.s.y1 < $fs.y2 and .s.y2 > $fs.y1) else (.s.x1 < $fs.x2 and .s.x2 > $fs.x1) end | if . then 0 else 1 end),
                              (if across then .s.x - $fs.x else .s.y - $fs.y end | mag), (if across then .s.y - $fs.y else .s.x - $fs.x end | mag)]}]
            | if length == 0 then "none \($f.w.rect.x) \($f.w.rect.y) \($f.w.rect.width) \($f.w.rect.height)" else "con \(min_by(.rank).id)" end end' "$TMP/tree" 2>/dev/null) || _fg=sway
    case $_fg in
        sway) wm_send "focus $1" >/dev/null 2>&1 || refuse "$(tl '%s refused: focus %s' "$WM_NAME" "$1")"; echo "$(tl 'the focus moved %s' "$1")" ;;
        con\ *) wm_on "con_id=${_fg#con }" focus >/dev/null 2>&1 || refuse "$(tl '%s refused: focus' "$WM_NAME")"; echo "$(tl 'the focus moved %s' "$1")" ;;
        *)  # shellcheck disable=SC2086   # the area's four numbers, split on purpose
            _fo=$(layout_output_toward "$1" ${_fg#none })
            if [ -n "$_fo" ]; then
                case $_fo in *[!A-Za-z0-9_-]*) _fo=$1 ;; esac
                wm_send "focus output $_fo" >/dev/null 2>&1 || refuse "$(tl '%s refused: focus output %s' "$WM_NAME" "$_fo")"; echo "$(tl 'the focus is on the next screen')"
            else echo "$(tl 'the focus stays: no window in sight is %s of it' "$1")"; fi ;;
    esac
}

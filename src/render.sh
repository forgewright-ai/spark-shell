# shellcheck extended-analysis=false
# --------------------------------------------------------------- renders
# sets: DESKTOP_RENDERED MICRO_SCHEME MICRO_SETTINGS MIMEAPPS PICTURES_APP PICTURE_TYPES RENDERED USER_DIRS USER_DIRS_ROLES
# reads: CONFIG_DIR DISTRO HEX_KEYS INPUT_KEYS LANG_NOW MODE NEON NEON_OLD NL OS PANEL_KEYS POINTER_DIR POINTER_KEYS POINTER_SEEN POINTER_THEMES REPO ART_STILLS_CONF SCREENS_CONF SLOT_KEYS STATE_DIR TAB TERM_APP_RE TERM_CONFIG_REL TERM_DIALOG_REL TERM_NAME THEME_KEYS TMP WALL_COVER WALL_KEYS WIN_KEYS WM_CONFIG_REL WM_LINE WM_NAME
# a symlink for a file used as-is, a rendered file where a value is baked
# in. A file marked `rendered by spark-shell` is ours to render again; any
# other is yours and moves to <path>.bak. The first .bak stays for off; a
# later one goes beside it by its time, and a copy of one kept is dropped
changes=0
backup() {
    changes=$((changes + 1))
    if [ "$MODE" = dry ]; then row would "back up" "$1"; return; fi
    _bk=$1.bak
    if [ -e "$_bk" ] || [ -L "$_bk" ]; then
        for _bo in "$_bk" "$_bk".*; do
            [ -f "$1" ] && [ ! -L "$1" ] && [ -f "$_bo" ] && [ ! -L "$_bo" ] && cmp -s "$1" "$_bo" || continue
            rm -f "$1"; row "back" "up" "$1 -- kept already, as $_bo"; return
        done
        _bs=$1.bak.$(date +%Y%m%d%H%M%S); _bk=$_bs; _bn=1
        while [ -e "$_bk" ] || [ -L "$_bk" ]; do _bk=$_bs.$_bn; _bn=$((_bn + 1)); done
    fi
    mv "$1" "$_bk"
    row "back" "up" "$1 -> $_bk"
}
link_one() {   # link_one SRC DST
    if [ -L "$2" ] && [ "$(readlink "$2")" = "$1" ]; then ok rc "$2"; return; fi
    if [ -e "$2" ] && [ ! -L "$2" ]; then backup "$2"
    elif [ -L "$2" ]; then case $(readlink "$2") in "$REPO"/*) ;; *) backup "$2" ;; esac; fi
    changes=$((changes + 1))
    if [ "$MODE" = dry ]; then row would rc "$2"; return; fi
    mkdir -p "$(dirname "$2")"
    ln -sfn "$1" "$2"
    row link rc "$2"
}
sh_q() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"; }   # sh_q TEXT -> it as one word for sh, in single quotes
esc() { case $1 in *[\\\&\|]*) printf '%s' "$1" | sed -e 's/[\\&|]/\\&/g' ;; *) printf '%s' "$1" ;; esac; }   # esc TEXT -> it as a sed replacement
bar_mode() { if [ "$DESKTOP_BAR" = yes ]; then echo dock; else echo invisible; fi; }   # sway bar mode: shown, or there but never drawn
bar_tray_output() { if [ "$BAR_TRAY" = yes ]; then echo '*'; else echo none; fi; }   # sway's tray_output: every screen's bar, or none
bar_place() { if [ "$DESKTOP_BAR" != yes ]; then echo hidden; else echo "$BAR_POSITION"; fi; }   # -> top, bottom or hidden: the one place the bar's section and its verb say
bar_horizontal() {
    case $BAR_POSITION in
        left|right) case $(bar_style BAR_HORIZONTAL top) in bottom) echo bottom ;; *) echo top ;; esac ;;
        *) echo "$BAR_POSITION" ;;
    esac
}
bar_place_words() { case $1 in left|right) tl "$1" ;; top) echo "$(tl 'at the top of the screen')" ;; bottom) echo "$(tl 'at the bottom of the screen')" ;; *) echo hidden ;; esac; }
bar_font() {   # bar_font [SPEC] -- foot's FONT ("Face:size=N", or :pixelsize=N) in pango's words: "Face N", "Face Npx"; no size, 12
    _bf=${1:-$FONT}; face=${_bf%%:*}; opts=""; case $_bf in *:*) opts=${_bf#*:} ;; esac
    size=$(printf '%s' "$opts" | tr ':' '\n' | sed -n 's/^size=\([0-9.]*\)$/\1/p' | head -1)
    px=$(printf '%s' "$opts" | tr ':' '\n' | sed -n 's/^pixelsize=\([0-9.]*\)$/\1/p' | head -1)
    if [ -n "$size" ]; then printf '%s %s' "$face" "$size"; elif [ -n "$px" ]; then printf '%s %spx' "$face" "$px"; else printf '%s 12' "$face"; fi
}
# BAR_TEXT auto: the text size, larger on a screen over 1080 rows by the square root of its rows
# over 1080 (1440: 15%, 2160: 41%); the shortest screen decides. Outside a running sway it is the
# text size, and the bar's loop puts the screen's size on it once it runs
bar_line_font() {   # bar_line_font [SPEC] -- the bar's font in pango's words: FONT's face at BAR_TEXT's size (points), or at auto's
    _blf=$(bar_font "${1:-$(font_spec)}"); _bls=${_blf##* }; _blf=${_blf% *}; _blu=''
    case $_bls in *px) _blu=px; _bls=${_bls%px} ;; esac
    case ${BAR_TEXT:-auto} in auto) _bls=$(bar_auto_size "$_bls" "$(bar_screen_rows)") ;; *) _bls=$BAR_TEXT; _blu='' ;; esac
    printf '%s %s%s' "$_blf" "$_bls" "$_blu"
}
home_font() {   # home_font -> Home's font in pango's words: FONT's face, at HOME_TEXT's size, or FONT's own at auto (#a5-cascade part b);
    # HOME_TEXT is in FONT's own unit, points or pixels (FONT's :pixelsize=N), so auto's number and a size of its own agree
    _hmf=$(bar_font "$(font_spec)"); _hmu=''; case $_hmf in *px) _hmu=px ;; esac
    case ${HOME_TEXT:-auto} in auto) printf '%s' "$_hmf" ;; *) printf '%s %s%s' "${_hmf% *}" "$HOME_TEXT" "$_hmu" ;; esac
}
text_line_font() { (BAR_TEXT=auto; bar_line_font "$@"); }   # text_line_font [SPEC] -- the windows' titles and their buttons (sway's text): FONT at auto's size for the screen, as the bar's with BAR_TEXT auto; a bar size of yours stays the bar's and the pad's
bar_auto_size() {   # bar_auto_size SIZE ROWS -> SIZE as it is for 1080 rows or fewer (or none known), else SIZE times the square root of ROWS/1080, whole, 40 at most
    case $2 in ''|*[!0-9]*) printf '%s' "$1"; return 0 ;; esac
    [ "$2" -gt 1080 ] || { printf '%s' "$1"; return 0; }
    LC_ALL=C awk -v n="$1" -v h="$2" 'BEGIN { s = int(n * sqrt(h / 1080) + 0.5); if (s > 40) s = 40; if (s < n) s = n; print s }'
}
bar_screen_rows() {   # -> the rows of the shortest screen on, its shorter side after sway's scale, from a running sway; nothing outside one
    wm_live && wm_here && command -v jq >/dev/null 2>&1 || return 0
    wm_outputs | jq -r '[.[] | select(.active) | [.rect.width, .rect.height] | min] | min // empty' 2>/dev/null || :
}
render_expr() {   # -> the sed script that renders a template, one s command a line: BSD sed reads a -e script of 2048 bytes at most, and the idle watcher line alone passed it
    e="s|@HOME@|$(esc "$HOME")|g${NL}s|@USER@|$(esc "$(id -un)")|g${NL}s|@NAME@|$(esc "$(short_host)")|g${NL}s|@REPO@|$(esc "$REPO")|g"
    for k in $THEME_KEYS $SLOT_KEYS $HEX_KEYS $WALL_KEYS $PANEL_KEYS $WIN_KEYS $POINTER_KEYS; do
        eval "v=\$$k"
        # shellcheck disable=SC2154   # v is set by the eval above
        case $v in *[\\\&\|]*) v=$(esc "$v") ;; esac   # no subshell for the rest: a hundred keys pass here
        e="$e${NL}s|@$k@|$v|g"
    done
    _fs=$(font_spec)   # FONT as foot can draw it: the old face until Monaspace Neon is installed
    # foot's font is a list: a glyph Neon lacks (U+2304) comes from DejaVu Sans Mono before
    # fontconfig's own list, whose first is the proportional DejaVu Sans
    case $_fs in "$NEON"|"$NEON":*|'Monaspace '*) _ff="$_fs,$NEON_OLD${_fs#"${_fs%%:*}"}" ;; *) _ff=$_fs ;; esac   # each of the curated faces, as Neon
    e="$e${NL}s|@FONT@|$(esc "$_ff")|g"
    e="$e${NL}s|@BAND_GLYPHS@|$(esc "$(winpad_buttons)")|g${NL}s|@BAND_MIC@|$(esc "$(winpad_mic)")|g"
    e="$e${NL}s|@BAR_MODE@|$(bar_mode)|g${NL}s|@BAR_FONT@|$(esc "$(bar_font "$_fs")")|g${NL}s|@BAR_LINE_FONT@|$(esc "$(bar_line_font "$_fs")")|g${NL}s|@TEXT_LINE_FONT@|$(esc "$(text_line_font "$_fs")")|g"
    e="$e${NL}s|@BAR_POSITION@|$(bar_horizontal)|g${NL}s|@BAR_TRAY@|$(bar_tray_output)|g"
    # the bar's lines in sway's config: spark-bar's start, or sway's own bar where spark-bar draws none; the tray's host with the first alone
    _rbh='/^@BAR_HOST@/d'
    if sparkbar_draws; then e="$e${NL}s|^@BAR_OWN@||${NL}/^@BAR_SWAY@/d"; [ "$BAR_TRAY" != yes ] || _rbh='s|^@BAR_HOST@||'
    else e="$e${NL}/^@BAR_OWN@/d${NL}s|^@BAR_SWAY@||"; fi
    e="$e${NL}$_rbh${NL}s|@WM_LINE@|$WM_LINE|g"
    e="$e${NL}s|@FOOT_COLORS@|$(term_colors_section)|g${NL}s|@FOOT_FILL@|$(term_fill)|g${NL}s|@FOOT_SECURITY_SECTION@|$(term_security_section)|g${NL}s|@FOOT_SECURITY@|$(term_security)|g${NL}s|@TERM_APPS@|$(esc "$TERM_APP_RE")|g"
    if desktop_wanted; then e="$e${NL}s|@LAYOUT_SLOTS@|yes|g"; else e="$e${NL}s|@LAYOUT_SLOTS@|no|g"; fi   # sgr.sh: the five slots in foot only where the desktop's foot.ini sets them
    e="$e${NL}s|@SCREENS_CONF@|$(esc "$SCREENS_CONF")|g${NL}s|@ART_STILLS_CONF@|$(esc "$ART_STILLS_CONF")|g${NL}s|@IDLE_EXEC@|$(esc "$(idle_exec)")|g${NL}s|@LOCK_FALLBACK@|$(esc "$(wm_lock_fallback)")|g${NL}s|@KB_LAYOUT@|$(esc "$(kb_line layout)")|g${NL}s|@KB_VARIANT@|$(esc "$(kb_line variant)")|g"
    _rtc=$(input_sway TOUCHPAD_CLICK "$TOUCHPAD_CLICK")   # the touchpad's right click: a line only where one is chosen, before the keys' own
    if [ -n "$_rtc" ]; then e="$e${NL}s|^@TOUCHPAD_CLICK@$|$(wm_input_line touchpad click_method "$_rtc")|"; else e="$e${NL}s|^@TOUCHPAD_CLICK@$|# the touchpad's own right click|"; fi
    for k in $INPUT_KEYS; do
        eval "v=\$$k"
        e="$e${NL}s|@$k@|$(esc "$(wm_input_value "$(input_sway "$k" "$v")")")|g"
    done
    printf '%s' "$e"
}
render_sed() { printf '%s\n' "$1" > "$TMP/render.sed" && sed -f "$TMP/render.sed" "$2"; }   # render_sed SCRIPT SRC -> SRC through the script, from a file (never one -e line)
render_tmp() {   # render_tmp SRC DST -- the template through EXPR, every placeholder gone; 1 when it could not be written
    render_sed "$EXPR" "$1" > "$2" 2>"$TMP/store.why" || return 1
    case $1 in "$(wm_config_template)") python3 -I "$REPO/lib/home.py" render "$2" 2>"$TMP/store.why" || return 1 ;; esac
    if grep -q '@[A-Z_0-9]*@' "$2"; then
        printf 'spark-shell: %s: unrendered placeholder: %s\n' "$1" "$(grep -o '@[A-Z_0-9]*@' "$2" | head -1)" >&2
        exit 1
    fi
}
# a render changed by hand: each render's checksum is kept in the state, a line added for each, the last of a path its
# own; a file of ours that no longer matches was edited since, and is kept as .bak before the new render
render_sum() { set -- $({ cksum < "$1"; } 2>/dev/null); printf '%s' "${1:+$1-$2}"; }   # render_sum FILE -> its checksum and size
render_kept() {   # render_kept DST -> _rkd its kept checksum, _rkl the whole list
    _rkl=$NL$(cat "$STATE_DIR/renders" 2>/dev/null || :); _rkd=''
    case $_rkl in *"$NL$1$TAB"*) _rkd=${_rkl##*"$NL$1$TAB"}; _rkd=${_rkd%%"$NL"*} ;; esac
}
render_by_hand() { render_kept "$1"; [ -n "$_rkd" ] && [ "$_rkd" != "$(render_sum "$1")" ]; }   # render_by_hand DST -> true when DST is a render whose kept checksum it no longer has
render_sum_keep() {   # render_sum_keep DST -- its checksum now, in place of the one kept before
    [ "$MODE" != dry ] || return 0
    _rsk=$(render_sum "$1"); render_kept "$1"
    [ "$_rkd" != "$_rsk" ] || return 0
    [ -f "$STATE_DIR/renders" ] || { mkdir_private "$STATE_DIR"; (umask 077; : > "$STATE_DIR/renders"); } 2>/dev/null || return 0
    if [ "${#_rkl}" -lt 16384 ]; then { printf '%s\t%s\n' "$1" "$_rsk" >> "$STATE_DIR/renders"; } 2>/dev/null
    else write_whole "$STATE_DIR/renders" render_sums "$1" "$_rsk"; fi || :
}
render_sums() { awk -F '\t' -v p="$1" '$1 != p { if (!($1 in sum)) path[++n] = $1; sum[$1] = $2 } END { for (i = 1; i <= n; i++) print path[i] "\t" sum[path[i]] }' "$STATE_DIR/renders" && printf '%s\t%s\n' "$1" "$2"; }   # render_sums DST SUM -> the list with one line a path
render_one() {   # render_one SRC DST -- EXPR must be set
    render_tmp "$1" "$TMP/render" || { write_failed look "$2 could not be made$(store_said)"; return 0; }
    if [ -f "$2" ] && [ ! -L "$2" ] && cmp -s "$TMP/render" "$2"; then ok look "$2"; render_sum_keep "$2"; return; fi
    if [ -f "$2" ] && [ ! -L "$2" ] && { ! grep -q 'rendered by spark-shell' "$2" || render_by_hand "$2"; }; then backup "$2"; fi
    changes=$((changes + 1))
    if [ "$MODE" = dry ]; then row would look "$2"; return; fi
    render_put "$2" 2>"$TMP/store.why" || { file_unstage "$2"; write_failed look "$2 could not be written$(store_said)"; return 0; }
    render_sum_keep "$2"
    row render look "$2"
}
render_put() {   # render_put DST -- $TMP/render in its place, in one step; a link there is no file of ours and goes
    [ -d "${1%/*}" ] || mkdir -p "${1%/*}" || return 1
    [ ! -L "$1" ] || rm -f "$1"
    stage_clear "$1"
    cp "$TMP/render" "$_sgn" && chmod 0644 "$_sgn" && mv -f "$_sgn" "$1"
}

# what on renders and off hands back; sgr.sh is the prompt's color, sourced by the rc files
RENDERED=".config/spark-shell/sgr.sh .config/micro/colorschemes/spark-shell.micro"
# micro, the editor the families install (#231), wears that scheme: its settings.json names it where the person has no
# colorscheme of their own. A JSON file takes no marker, so what on did is kept beside it: "file" (it wrote the file)
# or "key" (it added the key to the person's own); off takes back that and nothing else
MICRO_SETTINGS=.config/micro/settings.json
MICRO_SCHEME=spark-shell
micro_spell() {
    command -v python3 >/dev/null 2>&1 || return 0
    _spell_dir=$HOME/.config/micro/plug/aspell
    case ${LANG_NOW:-en} in es|pt_BR) _spell_lang=$LANG_NOW ;; *) _spell_lang=en ;; esac
    if [ "$1" = off ]; then [ -f "$STATE_DIR/micro.aspell" ] || return 0
    elif [ "$MODE" != dry ] || [ -e "$HOME/$MICRO_SETTINGS" ]; then command -v aspell >/dev/null 2>&1 || return 0; fi
    if [ "$MODE" = dry ]; then
        if [ "$1" = off ]; then row would restore "$_spell_dir"
        elif [ ! -e "$_spell_dir" ]; then row would look "$_spell_dir"
        elif [ -f "$STATE_DIR/micro.aspell" ] && ! grep -qF "\"lang\", \"$_spell_lang\"" "$_spell_dir/aspell.lua" 2>/dev/null; then row would look "$_spell_dir"; fi
        return 0
    fi
    if _spell_change=$(python3 -I "$REPO/lib/micro_spell.py" "$1" "$_spell_dir" "$STATE_DIR/micro.aspell" "$_spell_lang" "${DISTRO:-}"); then
        [ "$_spell_change" != changed ] || row ok look "$_spell_dir"
    else write_failed look "$(tl 'could not set up spell checking in micro')"; fi
}
micro_record() { printf '%s/micro.settings' "$STATE_DIR"; }
micro_notes() {
    python3 -I "$REPO/lib/micro_notes.py" "$1" "$HOME/$MICRO_SETTINGS" "$STATE_DIR/micro.notes"
}
micro_notes_on() {
    [ ! -e "$STATE_DIR/micro.notes" ] && [ ! -L "$HOME/$MICRO_SETTINGS" ] || return 0
    command -v python3 >/dev/null 2>&1 || return 0
    if [ "$MODE" = dry ]; then
        [ ! -e "$HOME/.config/micro/plug/sparknotes" ] || return 0
        [ ! -f "$HOME/$MICRO_SETTINGS" ] || jq -e 'type == "object" and .sparknotes != false' "$HOME/$MICRO_SETTINGS" >/dev/null 2>&1 || return 0
        row would look "$HOME/.config/micro/plug/sparknotes"
    else micro_notes on || write_failed look "$(tl 'could not set up micro for notes')"; fi
}
micro_settings_on() {   # the row of on: micro's settings.json names our scheme, where the person names none
    _mss=$HOME/$MICRO_SETTINGS
    if [ -L "$_mss" ]; then   # a link (into your dotfiles, or to nothing): yours, never written through (red on #258)
        row ok look "$_mss is a link: left as it is"
    elif [ ! -e "$_mss" ]; then
        if [ "$MODE" = dry ]; then row would look "$_mss -- micro wears the terminal's colors"; return 0; fi
        mkdir -p "${_mss%/*}" && printf '{\n    "colorscheme": "%s"\n}\n' "$MICRO_SCHEME" > "$_mss" || { write_failed look "$_mss could not be written"; return 0; }
        mkdir_private "$STATE_DIR"; echo file > "$(micro_record)"
        row render look "$_mss"
    elif ! jq -e 'type == "object"' "$_mss" >/dev/null 2>&1; then
        row ok look "$_mss is not micro's JSON as on reads it: left as it is"
    elif jq -e 'has("colorscheme")' "$_mss" >/dev/null 2>&1; then
        if [ "$(jq -r '.colorscheme' "$_mss")" = "$MICRO_SCHEME" ]; then ok look "$_mss"
        else row ok look "$_mss -- micro keeps your colorscheme, $(jq -r '.colorscheme' "$_mss")"; fi
    else
        if [ "$MODE" = dry ]; then row would look "$_mss -- micro wears the terminal's colors (the rest of the file as it is)"; return 0; fi
        jq --arg s "$MICRO_SCHEME" '. + {colorscheme: $s}' "$_mss" > "$TMP/micro.json" && cat "$TMP/micro.json" > "$_mss" \
            || { write_failed look "$_mss could not be written"; return 0; }
        mkdir_private "$STATE_DIR"; echo key > "$(micro_record)"
        row render look "$_mss"
    fi
}
micro_settings_off() {   # what on wrote in micro's settings.json taken back: the file it made, or the key it added, while they say ours
    _mss=$HOME/$MICRO_SETTINGS; _msr=$(micro_record)
    _mss_check=$_mss
    if [ ! -f "$STATE_DIR/micro.notes" ]; then :
    elif [ "$MODE" = dry ]; then
        [ "$(micro_notes owns)" != yes ] || row would restore "$HOME/.config/micro/plug/sparknotes"
        micro_notes preview > "$TMP/micro.preview" || return 0
        [ ! -s "$TMP/micro.preview" ] || _mss_check=$TMP/micro.preview
    else
        micro_notes off || { write_failed look "$_mss could not be written"; return 0; }
    fi
    [ -f "$_msr" ] || return 0
    _msk=$(cat "$_msr")
    if [ -f "$_mss" ] && [ ! -L "$_mss" ] && [ "$(jq -r '.colorscheme // ""' "$_mss" 2>/dev/null)" = "$MICRO_SCHEME" ]; then
        if [ "$_msk" = file ] && jq -e --arg s "$MICRO_SCHEME" '. == {colorscheme: $s}' "$_mss_check" >/dev/null 2>&1; then
            if [ "$MODE" = dry ]; then row would restore "$_mss -- removed (spark-shell made it)"; return 0; fi
            rm -f "$_mss"; row ok restore "$_mss -- removed (spark-shell made it)"
        else
            if [ "$MODE" = dry ]; then row would restore "$_mss -- its colorscheme line removed, the rest yours"; return 0; fi
            jq 'del(.colorscheme)' "$_mss" > "$TMP/micro.json" && cat "$TMP/micro.json" > "$_mss" && row ok restore "$_mss -- its colorscheme line removed, the rest yours"
        fi
    fi
    [ "$MODE" = dry ] || rm -f "$_msr"
}
rc_files() { if [ "$OS" = Darwin ]; then echo ".zshrc .zprofile"; else echo ".bashrc .bash_profile"; fi; }
rc_tree() { if [ "$OS" = Darwin ]; then echo "$REPO/template/macos"; else echo "$REPO/template/linux"; fi; }
# the desktop's renders, only with DESKTOP=sway on Linux; off hands them
# back whatever the config says
DESKTOP_RENDERED="$TERM_CONFIG_REL $TERM_DIALOG_REL $WM_CONFIG_REL .local/share/applications/spark-shell-pictures.desktop .config/fontconfig/conf.d/50-spark-shell.conf .local/share/dbus-1/services/org.freedesktop.Notifications.service .local/share/dbus-1/services/org.freedesktop.ScreenSaver.service .config/xdg-desktop-portal/sway-portals.conf"   # fontconfig: the wifi bars' family, unhinted; the service file: the bus starts the notifications' server
desktop_na() {   # -> why this machine has no desktop of spark-shell's, or nothing: macOS draws its own, WSL has no seat and Windows draws it
    if [ "$OS" = Darwin ]; then echo "$(tl 'not on macOS, which has its own desktop')"; elif is_wsl; then echo "$(tl 'not on WSL, where Windows draws the desktop')"; fi
}
login_na() { if [ "$OS" = Darwin ]; then echo "$(tl 'not on macOS, which has its own login screen')"; elif is_wsl; then echo "$(tl 'not on WSL, which has no tty1 for a login screen')"; fi; }   # -> why no login screen here, or nothing
desktop_wanted() { [ -z "$(desktop_na)" ] && [ "$DESKTOP" = sway ]; }
desktop_tools() {   # -> the missing ones, if any (PATH or ~/.local/bin)
    _miss=''
    for t in $WM_NAME $TERM_NAME; do
        command -v "$t" >/dev/null 2>&1 || [ -x "$HOME/.local/bin/$t" ] || _miss="$_miss $t"
    done
    printf '%s' "$_miss"
}
pointer_apply() {   # the pointer row of `on desktop`: the two spark themes drawn under ~/.local/share/icons, again when the geometry changed
    if pointer_drawn; then ok pointer "spark-white and spark-black are in $POINTER_DIR"; return 0; fi
    if ! pointer_can; then skip pointer "python3 cannot draw the spark pointer here (spark needs python3 too): sway keeps its built-in cursors"; return 0; fi
    need pointer "draw the spark pointer, spark-white and spark-black, in $POINTER_DIR" || return 0
    if python3 -I "$REPO/lib/pointer.py" "$POINTER_DIR" 2>"$TMP/pointer.err" && pointer_drawn; then ok pointer "spark-white and spark-black drawn in $POINTER_DIR"
    else row todo pointer "lib/pointer.py failed: $(head -1 "$TMP/pointer.err" 2>/dev/null)"; acting=0; fi
}
pointer_off() {   # the two spark themes are spark-shell's own: gone with the desktop
    _had=0
    for _t in $POINTER_THEMES; do [ ! -d "$POINTER_DIR/$_t" ] || { _had=1; [ "$MODE" = dry ] || rm -rf "${POINTER_DIR:?}/$_t"; }; done
    [ "$MODE" = dry ] || rm -f "$POINTER_SEEN"
    [ "$_had" = 0 ] || { if [ "$MODE" = dry ]; then row would pointer "spark-white and spark-black removed from $POINTER_DIR"; else row ok pointer "spark-white and spark-black removed from $POINTER_DIR"; fi; }
}
desktop_reload() {   # desktop_reload [WHY] -- a running sway reads its new config (on, on desktop: the keys may have changed), under a cover so the wallpaper never goes black; WHY, its row's words
    [ "$MODE" = dry ] && return 0
    wm_session || return 0
    [ -f "$(wm_config_file)" ] || return 0
    wm_here || return 0
    wall_cover; [ -z "$WALL_COVER" ] || sleep 0.25   # drawn before the reload stops sway's own
    wm_reload >/dev/null 2>&1 || { wall_uncover; return 0; }
    wall_uncover
    sparkbar_again   # spark's bar outlives a reload: started again here, it runs this spark-shell and takes what changed
    winpad_again   # the bar may have started again: a pad keeping its strip starts after it, so the new bar is not inside that strip
    # a reload gives the gaps to new workspaces only: the ones open take them now
    [ -z "${GAPS_INNER:-}" ] || { wm_cmd "gaps inner all set $GAPS_INNER" >/dev/null 2>&1; wm_cmd "gaps outer all set $GAPS_OUTER" >/dev/null 2>&1; } || :
    [ -z "${BORDER:-}" ] || wm_act "tiling" "border $BORDER" >/dev/null 2>&1 || :   # and the windows open now their border (a reload gives it to new ones only)
    layout_refit_soon   # another gap, or a bar of sway's own come or gone: the windows the keys placed take their places on the new area
    if [ -n "${1:-}" ]; then row ok "$WM_NAME" "reloaded ($1)"; else row ok "$WM_NAME" "reloaded (~/$WM_CONFIG_REL)"; fi
}
wall_missing() {   # a todo row when the picture the config names is not there: a plain background instead
    if [ "$WALLPAPER" != none ] && [ "$WALLPAPER" != default ] && ! wall_color && ! wall_there; then
        row todo wallpaper "$(wall_path) is missing -- a plain background instead (spark-shell theme wallpaper PATH)"
    fi
}
# the home's folders: ~/.config/user-dirs.dirs written where there is none, so a program asked for
# the downloads folder makes no ~/Downloads of its own. A missing folder is made lowercase, in the
# person's language; a folder already there for its role (English, capitalized or another language's) is
# named as it is, so a language change later moves nothing. The desktop folder is the home
USER_DIRS=$HOME/.config/user-dirs.dirs
USER_DIRS_ROLES='DOWNLOAD:downloads PICTURES:pictures DOCUMENTS:documents MUSIC:music VIDEOS:videos'
user_dir_word() {   # user_dir_word CODE NAME -> the lowercase name of the folder NAME in language CODE (UTF-8; the source stays ASCII)
    case $1:$2 in
        pt*:downloads) printf 'downloads' ;; pt*:pictures) printf 'imagens' ;; pt*:documents) printf 'documentos' ;;
        pt*:music) printf 'm\303\272sica' ;; pt*:videos) printf 'v\303\255deos' ;;
        es*:downloads) printf 'descargas' ;; es*:pictures) printf 'im\303\241genes' ;; es*:documents) printf 'documentos' ;;
        es*:music) printf 'm\303\272sica' ;; es*:videos) printf 'v\303\255deos' ;;
        *) printf '%s' "$2" ;;
    esac
}
user_dir_of() {   # user_dir_of NAME -> the folder for its role: the first there of ~/NAME, ~/Name and its names in the languages, else the language's name
    _uc=$(printf '%s' "$1" | awk '{ print toupper(substr($0, 1, 1)) substr($0, 2) }')
    _un=$(user_dir_word "${LANG_NOW:-en}" "$1")
    for _uw in "$1" "$_uc" "$_un" "$(user_dir_word pt "$1")" "$(user_dir_word es "$1")"; do
        if [ -d "$HOME/$_uw" ]; then printf '%s\n' "$_uw"; return 0; fi
    done
    printf '%s\n' "$_un"
}
user_dirs_apply() {   # on desktop: ours rendered where no file is, its folders made where missing; one of yours kept whole
    if [ -f "$USER_DIRS" ] && ! grep -q 'rendered by spark-shell' "$USER_DIRS"; then ok folders "$USER_DIRS is yours: kept as it is"; return 0; fi
    { echo '# rendered by spark-shell: the user folders (#119)'
      echo 'XDG_DESKTOP_DIR="$HOME"'
      for _ur in $USER_DIRS_ROLES; do printf 'XDG_%s_DIR="$HOME/%s"\n' "${_ur%%:*}" "$(user_dir_of "${_ur#*:}")"; done
    } > "$TMP/user-dirs"
    if [ -f "$USER_DIRS" ] && cmp -s "$TMP/user-dirs" "$USER_DIRS"; then ok folders "$USER_DIRS"; return 0; fi
    changes=$((changes + 1))
    if [ "$MODE" = dry ]; then row would folders "$USER_DIRS: the downloads, pictures, documents, music and videos folders named"; return 0; fi
    for _ur in $USER_DIRS_ROLES; do mkdir -p "$HOME/$(user_dir_of "${_ur#*:}")"; done
    mkdir -p "$(dirname "$USER_DIRS")" && cp "$TMP/user-dirs" "$USER_DIRS" && chmod 0644 "$USER_DIRS"
    row render folders "$USER_DIRS: the downloads, pictures, documents, music and videos folders named"
}
user_dirs_off() {   # off desktop: ours goes, the folders stay (there was no file before ours); yours stays whole
    [ -f "$USER_DIRS" ] && grep -q 'rendered by spark-shell' "$USER_DIRS" || return 0
    if [ "$MODE" = dry ]; then row would folders "$USER_DIRS removed"; return 0; fi
    rm -f "$USER_DIRS"; row ok folders "$USER_DIRS removed (the folders stay)"
}
# home's view is the pictures' app where you chose none (the kinds it draws without a tool of its own; SVG stays the
# system's): a default in the data folder's mimeapps.list, which every mimeapps.list in ~/.config comes before
PICTURES_APP=spark-shell-pictures.desktop
PICTURE_TYPES='image/png image/jpeg image/gif image/webp image/bmp image/tiff'
MIMEAPPS=${XDG_DATA_HOME:-$HOME/.local/share}/applications/mimeapps.list
mimeapps_apply() {   # on desktop: ours rendered where no file is; one of yours kept whole (then your defaults there decide)
    if [ -f "$MIMEAPPS" ] && ! grep -q 'rendered by spark-shell' "$MIMEAPPS"; then ok pictures "$MIMEAPPS is yours: kept as it is"; return 0; fi
    { echo '# rendered by spark-shell: home views pictures, and links open in the browser and mail app it installed, where ~/.config/mimeapps.list names no app for them'
      echo '[Default Applications]'
      for _mt in $PICTURE_TYPES; do printf '%s=%s\n' "$_mt" "$PICTURES_APP"; done
      default_apps_links
    } > "$TMP/mimeapps"
    if [ -f "$MIMEAPPS" ] && cmp -s "$TMP/mimeapps" "$MIMEAPPS"; then ok pictures "$MIMEAPPS"; return 0; fi
    changes=$((changes + 1))
    if [ "$MODE" = dry ]; then row would pictures "$MIMEAPPS: home views pictures"; return 0; fi
    mkdir -p "${MIMEAPPS%/*}" && cp "$TMP/mimeapps" "$MIMEAPPS" && chmod 0644 "$MIMEAPPS"
    row render pictures "$MIMEAPPS: home views pictures"
}
mimeapps_off() {   # off desktop: ours goes; yours stays whole
    [ -f "$MIMEAPPS" ] && grep -q 'rendered by spark-shell' "$MIMEAPPS" || return 0
    if [ "$MODE" = dry ]; then row would pictures "$MIMEAPPS removed"; return 0; fi
    rm -f "$MIMEAPPS"; row ok pictures "$MIMEAPPS removed"
}
user_pictures() {   # -> the pictures folder the file names under your home (~/pictures, ~/Pictures), else ~/pictures: a screenshot's
    _up=$(sed -n 's|^XDG_PICTURES_DIR="\$HOME/\([A-Za-z0-9._ -]*\)"$|\1|p' "$USER_DIRS" 2>/dev/null | head -1)
    case $_up in ''|.*|*/*) echo "$HOME/pictures" ;; *) echo "$HOME/$_up" ;; esac
}
desktop_files() {   # the desktop's renders: foot's, the dialog's, sway's, the notifications' service file, the screens' file, the home's folders; a server that runs is told of a new look
    # Retire the old launcher only if our record and the shipped bytes agree.
    # Leave independently installed programs, dotfiles and edited entries alone.
    _old_entry=$HOME/.local/share/applications/spark-shell-tmux.desktop
    if [ -f "$_old_entry" ] && [ ! -L "$_old_entry" ]; then
        render_kept "$_old_entry"
        if [ -n "$_rkd" ] && [ "$_rkd" = "$(render_sum "$_old_entry")" ] &&
            [ "$(sha256_of "$_old_entry")" = 60bcb741ff02a9736dbfc3d4d807545016208a2a1ad7dcb025d941352d7ca7db ]; then
            if [ "$MODE" = dry ]; then row would restore "$_old_entry"
            else restore_one "$_old_entry"; fi
        fi
    fi
    for rel in $DESKTOP_RENDERED; do
        render_one "$REPO/template/$rel" "$HOME/$rel"
    done
    user_dirs_apply
    mimeapps_apply
    [ "$MODE" = dry ] || mkdir -p "$(wm_config_file).d"   # your own sway lines: the config reads the folder last
    [ "$MODE" = dry ] || [ -f "$SCREENS_CONF" ] || { mkdir -p "$CONFIG_DIR" && echo '# rendered by spark-shell: the screens, as spark-shell desktop screen set them' > "$SCREENS_CONF"; }   # the template includes it
    [ "$MODE" = dry ] || [ -f "$ART_STILLS_CONF" ] || { mkdir -p "$CONFIG_DIR" && art_stills_write < /dev/null; }   # and this, the screens' own stills
    [ "$MODE" = dry ] || notify_reload   # a new look reaches the next notification, with no login
}
desktop_look_apply() {   # on and on desktop: the renders, the pointer, and a running sway reloaded when its file changed (its keys may have)
    wall_missing
    wall_follow   # a shipped drawing under a palette not its own: drawn in that palette first, so the render names the picture
    _sc=$({ cksum < "$(wm_config_file)"; } 2>/dev/null || :)
    desktop_files
    pointer_apply
    if [ "$({ cksum < "$(wm_config_file)"; } 2>/dev/null || :)" != "$_sc" ]; then desktop_reload
    elif bar_stale; then desktop_reload "the bar starts again on this spark-shell"; fi   # after an update the bar still ran the old code until a logout: a reload starts it on the new
    look_burst   # the open terminals take the look too: after an upgrade, the slots their new shells draw in
}
look_inputs() { printf '%s %s %s' "$(winpad_cmd 2>/dev/null || echo -)" "$(voice_here && echo voice || echo -)" "$(sparkbar_cmd 2>/dev/null || echo -)"; }   # what the titles and the bar's lines are rendered from, beyond the look
desktop_apply() {   # on's desktop, first part: the renders and the desktop's own fetches; desktop_root_apply and desktop_models_apply follow in cmd_on
    _dai=$(look_inputs)
    plan_step "$(tl "the desktop's programs")"
    desktop_look_apply
    dialog_install
    home_stale
    wallpaper_install
    sparkbar_install
    winpad_install
    memory_install
}
desktop_root_apply() {   # on's desktop, second part: the steps that ask root, before the login screen and quiet boot
    seat_apply
    sound_apply
    media_apply
    bt_apply
    light_apply
    storage_apply
    network_permissions_apply
    wifi_keys_apply
    firewall_permissions_apply
    power_apply
    power_sleep_apply
    lock_pam_apply
    accounts_apply
}
desktop_models_apply() {   # on's desktop, last part: the big fetches after every root step, then what reads them
    semantic_install
    voice_install
    [ "$(look_inputs)" = "$_dai" ] || { EXPR=$(render_expr); desktop_look_apply; }   # a component came: the titles and the bar's lines follow (voice_here gives the bar its mic)
    sparkbar_session   # the bar first: the pad starts after it
    winpad_session
    memory_session
    motion_row
    mcp_apply   # may read the search model
    notify_apply
    hold_apply
}


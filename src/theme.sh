# shellcheck extended-analysis=false
# ---------------------------------------------- verbs: theme, font, quiet
# sets: MOTION_DIR MOTION_NOW THEME_COLOR_WORDS THEME_WORDS WORDS_TAKE
# reads: ANIMATION_NAMES CONFIG CONFIG_DIR CONSOLE_AGAIN CONSOLE_COLORS CONSOLE_RGB CONSOLE_UNIT FONT_FACES GALLERY_KEYS GLYPH_FAMILIES LOOKS_DIR LOOK_FORMAT MODE NEON NEON_OLD NL OS PALETTE_DIR PALETTE_MARK PALETTE_WHY PANEL_SEP PANEL_TICK PATH_REFUSED PM RENDERED REPO ROOT SCENE_MAKE SHOW_KEYS STATE_DIR TAB TERMINAL_SEEN TERM_PALETTE_FORMATS THEME_ENV THEME_FILE_PICTURE_MAX THEME_KEYS THEME_OWN_KEYS THEME_TRASH TMP WALL_NAMES WALL_SCENES WALL_SHIPPED
refuse_in() { echo "spark-shell $1: $2"; exit 1; }   # refuse_in VERB SENTENCE
seat_on() { _r=$(rc_files); _r=${_r%% *}; [ -L "$HOME/$_r" ] && [ "$(readlink "$HOME/$_r")" = "$(rc_tree)/$_r" ]; }
look_now() {   # after a palette change
    for _k in $THEME_KEYS; do unset "$_k"; done; theme_load   # never the palette loaded before
    wall_follow
    look_burst
    EXPR=$(render_expr)
    seat_on || return 0
    for rel in $RENDERED; do render_one "$REPO/template/$rel" "$HOME/$rel"; done
    prompt_render
    ! desktop_wanted || { wall_missing; desktop_files; apps_open_say; }
    [ "$MODE" = dry ] || theme_seen
}
prompt_render() {   # starship's config and its foot twin (16, 17: accent, muted)
    [ "$PROMPT" = starship ] || return 0
    render_one "$REPO/template/.config/starship.toml.$PROMPT_STYLE" "$HOME/.config/starship.toml"
    desktop_wanted || return 0
    _ex=$EXPR; EXPR="s|@ACCENT_STAR@|16|g${NL}s|@MUTED_STAR@|17|g${NL}$EXPR"
    render_one "$REPO/template/.config/starship.toml.$PROMPT_STYLE" "$HOME/.config/starship-foot.toml"
    EXPR=$_ex
}
verb_close() {   # verb_close SENTENCE -> a verb's last line
    if [ "$MODE" = dry ]; then dry_close
    elif [ "$failed" -gt 0 ]; then echo "$(tl 'Not all of it could be written: %s' "$failed_said")"
    elif [ "$todos" -gt 0 ]; then echo "$(tl 'Not all of it is done: the todo rows above say what is left.')"
    else echo "$1"; fi
}

THEME_WORDS='none show list save delete back wallpaper text transparency animation saver glyphs icons spacing family face workspaces motion picture gallery install preview variant screens rename duplicate restore color colors pointer clock pair portrait panel loop reel export check exhibition keep let publish online'   # no theme may be named one
cmd_theme() {   # cmd_theme [NAME|none|show|list|WORD ARG...|"WORDS"]
    if [ "${1:-}" = --device ]; then
        [ "$#" = 3 ] || return 1
        device_apply "$2" "$3"; return
    fi
    config_mend; [ -n "${THEME_LOCKED:-}" ] || config_load   # under the lock it is read already
    [ "$MODE" != dry ] || theme_dry_takes "$@"
    themes_settle
    case ${1:-show} in
        --login) refuse "$(tl 'choose login screen in theme')" ;;
        show) [ $# -le 1 ] || refuse_in theme "show takes no word"; theme_show; return ;;
        list) [ $# -le 1 ] || refuse_in theme "list takes no word"; theme_list; return ;;
        export) if [ $# -gt 1 ] || [ -z "$(theme_kind export)" ]; then
                if [ $# -lt 2 ] || [ $# -gt 3 ]; then echo "usage: spark-shell theme export NAME [$TERM_PALETTE_FORMATS|spark-theme]" >&2; return 1; fi
                if [ "${3:-}" = spark-theme ]; then theme_export_file "$2"; return; fi   # the theme itself, as a file to share
                palette_export "$2" "${3:-env}"; return
            fi ;;
        check) if [ $# -gt 1 ] || [ -z "$(theme_kind check)" ]; then shift; theme_check "$@"; return; fi ;;   # a theme file judged, nothing changed; a theme of yours named check (before it was a word): the bare word applies it
        publish) if [ $# -gt 1 ] || [ -z "$(theme_kind publish)" ]; then shift; theme_publish "$@"; return; fi ;;   # a theme of yours named publish (before it was a word): the bare word applies it
        # an exhibition's words, and as above: a theme of yours by one of them, from before it was a word, is used by the bare word
        exhibition) if [ $# -gt 1 ] || [ -z "$(theme_kind exhibition)" ]; then shift; theme_exhibition "$@"; return; fi ;;
        keep) if [ $# -gt 1 ] || [ -z "$(theme_kind keep)" ]; then shift; theme_keep "$@"; return; fi ;;
        let) if [ $# -gt 1 ] || [ -z "$(theme_kind let)" ]; then
                [ "${2:-}" = go ] || refuse_in theme "$(tl 'let go NAME -- which kept exhibition, or which of its works?')"
                shift 2; theme_let_go "$@"; return
            fi ;;
        online) if [ $# -gt 1 ] || [ -z "$(theme_kind online)" ]; then shift; theme_online "$@"; return; fi ;;
        # these ask, fetch or think first, and take the themes' lock themselves once they change one
        save) shift; theme_save "$@"; return ;;
        delete) shift; theme_delete "$@"; return ;;
        gallery) shift; theme_gallery "$@"; return ;;
        install) shift; [ -n "${LOGIN_ACCOUNT+set}" ] || pm_detect; theme_install "$@"; return ;;   # a newer one of the theme in use is worn again, the login screen too, whose step reads its account
        screens) shift; theme_screens "$@"; return ;;
        workspaces) refuse_in theme "the glyph family names the workspaces now -- spark-shell theme family stone, star or banner" ;;   # not a theme name
        # the words of v0.193's moves are gone: refused with the verb of today, never a palette's name or words for the model
        glyphs) refuse_in theme "$(tl "the bar's icons or names are spark-shell bar show icons, names or theme")" ;;
        icons) refuse_in theme "$(tl "home's icons or names are spark-shell home show icons, names or theme")" ;;
        spacing) refuse_in theme "$(tl "home's spacing is spark-shell home spacing none, groups or rows")" ;;
        rename|duplicate|restore|color|colors|pointer|clock|pair|portrait|panel|loop|reel|back|wallpaper|text|transparency|animation|saver|family|face|motion|picture|variant)
            # a theme of yours named saver (before v0.193 made it a word): the bare word applies it; with a name, the screensaver
            if [ "$1:$#" = saver:1 ] && theme_at saver && case $_tak in saved|look|yours) true ;; *) false ;; esac; then theme_locked theme_apply saver; return; fi
            if [ $# -gt 1 ] || [ "$1" = back ]; then theme_locked theme_change "$@"; else theme_change "$@"; fi   # bare, it is a question
            return ;;
    esac
    case "$*" in *' '*) theme_from_words "$*"; return ;; esac
    theme_locked theme_apply "$1"
}
theme_change() {   # theme_change WORD ARG... -- one of the theme's words that change it, alone with the themes
    case $1 in
        rename) shift; [ $# -ge 2 ] || refuse_in theme "rename NAME NEW -- which theme, and its new name?"; theme_rename "$@" ;;
        duplicate) shift; [ $# -ge 2 ] || refuse_in theme "duplicate NAME NEW -- which theme, and the new one's name?"; theme_duplicate "$@" ;;
        restore) shift; theme_restore "$@" ;;
        color) shift; theme_color "$@" ;;
        colors) shift; theme_colors "$@" ;;
        pointer) shift; theme_pointer "$@" ;;
        clock) jq_need; shift; theme_clock "$@" ;;
        pair) jq_need; shift; theme_pair "$@" ;;
        portrait) jq_need; shift; theme_portrait "$@" ;;
        panel) jq_need; shift; theme_panel "$@" ;;
        loop) shift; theme_loop "$@" ;;
        reel) shift; theme_reel "$@" ;;
        back) [ $# -le 1 ] || refuse_in theme "back takes no word"; theme_back ;;
        wallpaper) shift; theme_wallpaper "$@" ;;
        text) shift; theme_text "$@" ;;
        transparency) shift; theme_transparency "$@" ;;
        animation) shift; theme_animation "$@" ;;
        saver) shift; theme_saver "$@" ;;
        family) shift; theme_family "$@" ;;
        face) shift; theme_face "$@" ;;
        motion) shift; theme_motion "$@" ;;
        picture) shift; theme_picture "$@" ;;
        variant) jq_need; shift; theme_variant "$@" ;;
    esac
}
theme_dry_takes() {   # theme_dry_takes WORD... -- --dry-run shows what a theme, another variant or the look before would change; a word that would be done under it is refused
    case ${1:-show} in
        none|show|list|screens|gallery|exhibition|variant|back|check) return 0 ;;
        export) [ "${3:-}" = spark-theme ] || return 0 ;;
        *) case " $THEME_WORDS " in *" $1 "*) ;; *) case "$*" in *" "*) ;; *) return 0 ;; esac ;; esac ;;
    esac
    refuse_in theme "$1 takes no --dry-run, so nothing was done"
}
# what the look in use takes, in the shell at once and in the config together: a kill in between leaves the old look whole
look_take() { config_is "$1" "$2" || _ltk="$_ltk $1"; eval "$1=\$2"; export "${1?}"; }   # look_take KEY VALUE -- _ltk the config's lines that change with it
look_taken() {   # the config's lines for what look_take changed, in one step; 1 and one line with none of them written
    [ "$MODE" != dry ] && [ -n "$_ltk" ] || return 0
    set --
    for _k in $_ltk; do eval "_v=\$$_k"; set -- "$@" "$_k" "$_v"; done
    config_keep "$@"
}
# --- a component's own settings (#a5-cascade): THEME_OWN lists the keys the person set themselves, and a theme apply
# writes none of them. own_parse (src/config.sh) reads it and writes it
own_is() { case " ${THEME_OWN:-} " in *" $1 "*) ;; *) return 1 ;; esac; }   # own_is KEY -> 0 when the person made KEY their own
own_with() {   # own_with KEY add|drop -> _own: THEME_OWN with KEY added or taken off
    _oww=''
    for _owk in ${THEME_OWN:-}; do [ "$_owk" = "$1" ] || _oww="$_oww $_owk"; done
    [ "$2" != add ] || _oww="$_oww $1"
    own_parse "$_oww"
}
own_keep() {   # own_keep MARK KEY VALUE -- KEY set by the person: its line and THEME_OWN with MARK, one write under the lock
    own_first; own_first_said   # THEME_OWN's first line: what differed from the theme in use is marked yours first
    own_with "$1" add
    config_keep "$2" "$3" THEME_OWN "$_own" || return 1
    THEME_OWN=$_own; export THEME_OWN
}
own_follow() {   # own_follow KEY -- KEY back to the theme's value and off THEME_OWN, one write under the lock; 1 and why when it follows already
    own_first; own_first_said
    own_is "$1" || { echo "$(tl '%s follows the theme already' "$(own_word "$1")")"; return 1; }
    _ofv=$(theme_value_of "$1" "${THEME:-}" "$(theme_dir "${THEME:-}")")
    own_with "$1" drop
    if [ "$1" = TEXT_SIZE ]; then _ofw=$(font_with '' "$_ofv"); config_keep FONT "$_ofw" THEME_OWN "$_own" || return 1; FONT=$_ofw; export FONT
    elif [ "$1" = TEXT_FACE ]; then _ofw=$(font_with "$_ofv" ''); config_keep FONT "$_ofw" THEME_OWN "$_own" || return 1; FONT=$_ofw; export FONT
    else config_keep "$1" "$_ofv" THEME_OWN "$_own" || return 1; eval "$1=\$_ofv"; export "${1?}"; fi
    THEME_OWN=$_own; export THEME_OWN
}
own_said() { echo "$(tl '%s follows the theme' "$(own_word "$1")")"; }   # own_said KEY -> the receipt of own_follow
own_word() {   # own_word KEY -> the setting's name as its row says it
    case $1 in
        BAR_SHOW) tl 'bar show' ;; HOME_SHOW) tl 'home show' ;; PAD_SHOW) tl 'minimized windows show' ;; DIALOG_SPACING) tl 'app spacing' ;;
        DIALOG_ANIMATION) tl 'animation' ;; TEXT_SIZE) tl 'text size' ;; TEXT_FACE) tl 'font' ;; GLYPH_FAMILY) tl 'icon set' ;; ALPHA) tl 'transparency' ;;
    esac
}
own_words() {   # own_words KEYS -> their names, a comma between
    _owo=''
    for _owk in $1; do _owo="${_owo:+$_owo, }$(own_word "$_owk")"; done
    printf '%s' "$_owo"
}
look_show() {   # look_show DIRECTORY KEY -> icons or names, what a saved theme gives one of the three: its own key, else the
    # theme's SHOW for all three, else the old key through SHOW_KEYS (a theme saved before #a5-cascade part b: never rewritten)
    _lsv=$(look_get "$1" "$2"); [ -n "$_lsv" ] || _lsv=$(look_get "$1" SHOW)
    if [ -z "$_lsv" ]; then
        for _lsk in $SHOW_KEYS; do
            [ "${_lsk%%:*}" = "$2" ] || continue
            _lso=${_lsk#*:}; _lsw=${_lso#*:}; _lso=${_lso%%:*}; _lst=$(look_get "$1" "$_lso")
            [ -z "$_lst" ] || if [ "$_lst" = "$_lsw" ]; then _lsv=names; else _lsv=icons; fi
        done
    fi
    case $_lsv in icons|names) printf '%s' "$_lsv" ;; esac
}
theme_value_of() {   # theme_value_of KEY NAME DIRECTORY [given] -> what the theme gives KEY, else its default (given: nothing); DIRECTORY read only through look_ok
    _tvd=$3; [ -z "$_tvd" ] || look_ok "$_tvd" >/dev/null || _tvd=''
    if [ "$1" = DIALOG_ANIMATION ]; then theme_animation_for "$2" "$_tvd"; return; fi
    _tvv=''
    if [ -n "$_tvd" ]; then
        if [ "$1" = TEXT_SIZE ]; then
            _tvv=$(look_get "$_tvd" TEXT_SIZE)
            [ -n "$_tvv" ] || case $(look_get "$_tvd" FONT) in *size=[0-9]*) _tvv=$(look_get "$_tvd" FONT); _tvv=${_tvv##*size=}; _tvv=${_tvv%%[!0-9]*} ;; esac
        else case $1 in
            BAR_SHOW|HOME_SHOW|PAD_SHOW) _tvv=$(look_show "$_tvd" "$1") ;;
            TEXT_FACE) _tvv=$(look_get "$_tvd" FACE); [ -n "$_tvv" ] || { _tvv=$(look_get "$_tvd" FONT); _tvv=$(face_word "${_tvv%%:*}") || _tvv=''; } ;;   # format 1: a face of the five in its FONT
            *) _tvv=$(look_get "$_tvd" "$1") ;;
        esac; fi
    fi
    [ -n "$_tvv" ] || [ "${4:-}" != given ] || return 0
    # spark-shell's defaults, as config_load sets them (src/config.sh)
    [ -n "$_tvv" ] || case $1 in BAR_SHOW|HOME_SHOW|PAD_SHOW) _tvv=icons ;; DIALOG_SPACING) _tvv=groups ;; TEXT_SIZE) _tvv=11 ;; TEXT_FACE) _tvv=neon ;; GLYPH_FAMILY) _tvv=stone ;; ALPHA) _tvv=0.95 ;; esac
    printf '%s' "$_tvv"
}
own_first_said() { [ -z "$_own_first" ] || echo "$(tl 'kept as yours, the theme leaves them: %s' "$(own_words "$_own_first")")"; }   # the first marking, said where THEME_OWN's line is first written
own_now() { case $1 in TEXT_SIZE) look_font_size ;; TEXT_FACE) face_word "${FONT%%:*}" || : ;; *) eval "printf '%s' \"\${$1:-}\"" ;; esac; }   # own_now KEY -> its value in use
own_first() {   # -> _own_first: where THEME_OWN is first written (no line of it in the config: an apply or a setter), the keys whose value
    # differs from what the outgoing theme gives them: the person set those, so they stay theirs
    _own_first=''
    grep -q '^THEME_OWN=' "$CONFIG" 2>/dev/null && return 0
    _ofd=$(theme_dir "${THEME:-}")
    for _ofk in $THEME_OWN_KEYS; do
        _ofv=$(own_now "$_ofk"); [ -n "$_ofv" ] || continue   # empty follows the theme: an animation empty is the palette's own
        _oft=$(theme_value_of "$_ofk" "${THEME:-}" "$_ofd" given); [ -n "$_oft" ] || continue   # a key the theme gives no value never changed it
        [ "$_ofv" = "$_oft" ] || _own_first="${_own_first:+$_own_first }$_ofk"
    done
    own_parse "$_own_first ${THEME_OWN:-}"; _own_first=$_own; THEME_OWN=$_own; export THEME_OWN   # with what the load knew yours (a WINPAD_VIEW line)
    _ltk="${_ltk:-} THEME_OWN"   # in an apply: its line written with the apply's, even empty; a setter writes it itself
}
theme_animation_for() {   # NAME DIRECTORY -> the transition the theme requests
    if [ -n "$2" ]; then
        _taf=$(look_get "$2" ANIMATION)
        [ -z "$_taf" ] || { printf '%s' "$_taf"; return; }
        anim_for_palette "$(look_get "$2" PALETTE)"
    else anim_for_palette "$1"; fi
}
theme_apply() {   # theme_apply NAME|none [back] -- back keeps the history
    name=$1; _w=''; _ltk=''
    [ -n "$(theme_kind "$name")" ] || refuse_in theme "$(tl 'no palette named %s -- spark-shell theme list shows them' "$name")"
    _td=$(theme_dir "$name")
    if [ -n "$_td" ]; then _lw=$(look_ok "$_td") || refuse_in theme "$name cannot be used: $_lw. Nothing was changed"; fi
    [ "$name" = none ] || palette_render "$name" || refuse_in theme "$PALETTE_WHY"
    PALETTE_RENDERED=$name   # for theme_files
    pm_detect
    own_first
    if [ -n "$_td" ]; then
        _lfc=$(look_get "$_td" FACE); _lsz=$(look_get "$_td" TEXT_SIZE)
        ! own_is TEXT_SIZE || _lsz=$(look_font_size)   # the text size is yours: the theme brings its face alone
        for _k in WALLPAPER FONT POINTER; do
            _v=$(look_get "$_td" "$_k")
            [ "$_k:$_v" != WALLPAPER:picture ] || _v=$_td/$(look_get "$_td" PICTURE)
            [ "$_k" != FONT ] || [ -z "$_lfc$_lsz" ] || _v=$(font_with "$_lfc" "$_lsz")   # format 2: face and size
            [ "$_k" != FONT ] || case $_v:$FONT in "$NEON_OLD"*:"$NEON"*) _v="$NEON${_v#"$NEON_OLD"}" ;; esac   # the old face renamed, its size kept
            [ "$_k" != FONT ] || [ -z "$_v" ] || face_word "${_v%%:*}" >/dev/null || _v="${FONT%%:*}${_v#"${_v%%:*}"}"   # a curated face only; the size always
            [ "$_k" != FONT ] || [ -z "$_v" ] || ! own_is TEXT_SIZE || [ -n "$_lfc$(look_get "$_td" TEXT_SIZE)" ] || _v=$(FONT=$_v font_with '' "$(look_font_size)")   # format 1: its size is yours
            [ "$_k" != FONT ] || [ -z "$_v" ] || ! own_is TEXT_FACE || _v="${FONT%%:*}${_v#"${_v%%:*}"}"   # the face is yours: the theme brings its size alone
            [ -n "$_v" ] || [ "$_k" = POINTER ] || continue
            [ "$_k" != POINTER ] || grep -q '^POINTER=' "$_td/look.env" 2>/dev/null || continue   # no POINTER line: yours stays
            look_take "$_k" "$_v"
        done
        # its screensaver (v0.193), where one runs here; a theme saved before keeps yours
        _v=$(look_get "$_td" DISPLAY_SAVER); [ -z "$_v" ] || [ -n "$(saver_problem "$_v")" ] || look_take DISPLAY_SAVER "$_v"
    elif [ "$name" != none ] && [ "$OS" != Darwin ] && [ "$DESKTOP" = sway ] && ! wall_yours && _w=$(wall_for_palette "$name") && [ "$_w" != "$WALLPAPER" ]; then look_take WALLPAPER "$_w"   # the palette's drawing, unless a picture of yours
    elif [ "$name" = none ] && [ "${THEME:-none}" != none ] && ! art_wall_theirs && [ "${WALLPAPER:-default}" != default ]; then look_take WALLPAPER default   # leaving a theme for none, its picture goes with it (a theme of yours keeps its own in its folder): the plain ground; a picture or a color of yours stays. THEME is still the one left. None worn again (theme_wear) keeps a drawing you chose
    else _w=''; fi
    # every theme a whole look: what it does not name takes spark-shell's default, never the last theme's; what is yours stays
    # (THEME_OWN, #a5-cascade). Never WALLPAPER_MOTION: moving or still is yours, whatever the theme (v0.174.1)
    if [ "$name" != none ]; then
        for _k in ALPHA BAR_SHOW GLYPH_FAMILY HOME_SHOW PAD_SHOW DIALOG_SPACING; do own_is "$_k" || look_take "$_k" "$(theme_value_of "$_k" "$name" "$_td")"; done
        # no face of the five named: neon at the size in use; a face of your own, not of the five, stays
        own_is TEXT_FACE || [ -n "$(theme_value_of TEXT_FACE "$name" "$_td" given)" ] || ! face_word "${FONT%%:*}" >/dev/null || look_take FONT "$(font_with neon '')"
    fi
    # the animation the theme brings, unless it is yours (#a5-cascade: a none you chose is on THEME_OWN, the first apply marks one)
    [ "$name" = none ] || own_is DIALOG_ANIMATION || look_take DIALOG_ANIMATION "$(theme_animation_for "$name" "$_td")"
    look_take THEME "$name"
    look_taken || return 1
    case $_ltk in *' THEME') [ "$MODE" = dry ] || row ok config "THEME=$name ($CONFIG)" ;; esac
    [ -z "$_own_first" ] || [ "$MODE" = dry ] || row ok theme "$(tl 'kept as yours, the theme leaves them: %s' "$(own_words "$_own_first")")"   # the apply's own receipt names it as a row
    theme_files
    _painted=0
    look_now
    case "$_ltk " in *' BAR_SHOW '*|*' GLYPH_FAMILY '*) [ "$MODE" = dry ] || { bar_redraw; ! wm_session || bar_ws_names; } ;; esac
    case "$_ltk " in *' PAD_SHOW '*) [ "$MODE" = dry ] || ! winpad_pid >/dev/null || winpad_again ;; esac   # the pad drawn again with the theme's show
    if [ "$name" = none ]; then palette_off all; terminal_off
    else palette_boot; terminal_apply; fi
    console_now
    if [ "$_painted" -eq 1 ]; then echo "$(tl 'Repainted 1 open terminal.')"
    elif [ "$_painted" -gt 1 ]; then echo "$(tl 'Repainted %s open terminals.' "$_painted")"; fi
    [ "${2:-}" = back ] || [ "$MODE" = dry ] || [ "$name" = none ] || kept_note theme "$name" || :   # none: nothing to come back to
    if [ "$name" = none ]; then verb_close "No palette: the console and the terminal use their default colors."
    elif [ -n "$_td" ]; then verb_close "The theme is $(theme_words_of "$name"): $(theme_look_words). A program that is already running takes it when it starts again."
    else verb_close "The palette is $name${_w:+, with $_w}. A program that is already running takes it when it starts again."; fi
    [ "$failed" -eq 0 ]
}
theme_wear() { _twl=$(theme_apply "$THEME" 2>&1) || refuse_in theme "$1, but $(printf '%s\n' "$_twl" | tail -n 1 | sed 's/^spark-shell[a-z ]*: //; s/^Not all/not all/')"; }   # theme_wear DONE -- the theme in use put on again after a change of it, DONE what is done already
wall_now() {   # -> the wallpaper's word, a theme's own picture by its role (Landscape 1), or the picture's name
    _wn=$(wall_name)
    if [ -z "$_wn" ] && wall_of_theme "${WALLPAPER:-}"; then _wnd=${WALLPAPER%/*}; _wn=$(art_named "$WALLPAPER" "${_wnd##*/}"); fi
    [ -n "$_wn" ] || ! wall_video "${WALLPAPER:-}" || _wn=$(file_named "$WALLPAPER")   # a video by its own name, not its frame's
    printf '%s' "${_wn:-$(basename "$(wall_path)")}"
}
theme_look_words() { tl '%s, text %s, transparency %s%%' "$(wall_now)" "$(look_font_size)" "$(transparency_of "$ALPHA")"; }   # -> "skyline, text 12, transparency 15%"
theme_show() {
    if [ -z "$THEME" ]; then echo "$(tl 'theme  unset: the palette stays as it is (spark-shell theme list shows them)')"
    else echo "theme  $THEME ($CONFIG)"; fi
    if [ -f "$THEME_ENV" ]; then src=$THEME_ENV
    elif [ -n "$THEME" ] && [ "$THEME" != none ]; then src=$(palette_file "$THEME") || src=''
    else src=''; fi
    if [ -z "$src" ]; then echo "$(tl "  none: the console's and the terminal's default colors")"; return 0; fi
    for k in BG FG ACCENT MUTED; do printf '  %-8s %s\n' "$(printf '%s' "$k" | tr 'A-Z' 'a-z')" "$(palette_get "$src" "THEME_$k")"; done
    row8() { _l=''; for n in "$@"; do _l="$_l $(palette_get "$src" "THEME_ANSI_$n")"; done; printf '%s' "${_l# }"; }
    printf '  %-8s %s\n' ansi "$(row8 0 1 2 3 4 5 6 7)" bright "$(row8 8 9 10 11 12 13 14 15)"
    [ "$src" != "$THEME_ENV" ] || printf '  %-8s %s\n' files "theme.env and console-colors, written from the palette"
    [ "$OS" = Darwin ] || [ "$DESKTOP" != sway ] || printf '  %-8s %s\n' look "$(theme_look_words)"
    _td=$(theme_dir "$THEME"); [ -z "$_td" ] || { _ws=$(look_get "$_td" WORDS); printf '  %-8s %s\n' folder "$_td (from $(look_get "$_td" PALETTE)${_ws:+: \"$_ws\"})"; }
    ! command -v jq >/dev/null 2>&1 || printf '  %-8s %s\n' art "$(art_words "$THEME")"
}
theme_list() {
    _saved=$(theme_saved_lines)
    if [ -n "$_saved" ]; then
        echo "$(tl 'Saved themes (folders in %s):' "$PALETTE_DIR")"
        printf '%s\n' "$_saved" | while IFS="$TAB" read -r n _from _wl; do
            note="$_from $PANEL_SEP $_wl"; [ "$n" != "${THEME:-}" ] || note="$note, current"
            printf '  %-20s %s\n' "$n" "$note"
        done
    fi
    echo "Bundled themes:"
    { theme_facts; core_theme_ids; } | awk -F '\t' 'NF > 1 { if ($2 == "bundled") wall[$1] = $8; next } $1 in wall { printf "  %-20s %s\n", $1, (wall[$1] == "-" ? "" : wall[$1]) }'
    echo "$(tl 'The palettes (yours in %s come first):' "$PALETTE_DIR")"
    { echo none; palette_names; } | while IFS= read -r n; do
        note=''
        case $n in none) note="the console's and the terminal's default colors" ;; esac
        [ ! -f "$PALETTE_DIR/$n.env" ] || note=yours
        [ -n "$note" ] || wall_yours || note=$(wall_for_palette "$n") || note=''
        [ "$n" != "${THEME:-}" ] || note="${note:+$note, }current"
        printf '  %-20s %s\n' "$n" "$note"
    done
    if [ -s "$(kept_hist theme)" ]; then
        echo "$(tl 'The last looks (spark-shell theme back steps through them):')"
        kept_history theme | while IFS="$TAB" read -r _e _n; do [ "$_n" = none ] || printf '  %-20s %s\n' "$(theme_words_of "$_n")" "$(kept_when "$_e")"; done
    fi
    echo "$(tl 'spark-shell theme NAME uses one everywhere; theme save NAME keeps the look in use.')"
}
theme_save() {   # theme_save [NAME...] -- the look in use kept as a theme of yours; asked here, before the lock, when it would write over another
    name=$(layout_name_of "$*"); _tsw=''
    if [ -n "$name" ] && [ "$name" != "${THEME:-}" ] && [ "$(theme_kind "$name")" = saved ] && [ -t 0 ] && { : < /dev/tty; } 2>/dev/null; then
        printf 'write over the saved theme %s? [y/N] ' "$name" > /dev/tty; IFS= read -r _y < /dev/tty || _y=''
        case $_y in y|Y|yes) _tsw=over ;; *) refuse_in theme "$name kept as it was" ;; esac
    fi
    theme_locked theme_save_now "$name" "$_tsw"
}
theme_save_now() {   # theme_save_now NAME [over]
    name=$1
    [ -n "${THEME:-}" ] && [ "$THEME" != none ] || refuse_in theme "no palette is in use -- spark-shell theme NAME first"
    if [ -z "$name" ]; then case $(theme_kind "$THEME") in look) name=$THEME ;; *) refuse_in theme "save NAME -- a name for this look" ;; esac; fi
    case " $THEME_WORDS " in *" $name "*) refuse_in theme "$name is a word of spark-shell theme, so no theme can go by it" ;; esac
    [ -n "$(palette_file "$THEME")" ] || refuse_in theme "$(tl 'no palette named %s -- spark-shell theme list shows them' "$THEME")"
    case $(theme_kind "$name") in
        shipped|yours) refuse_in theme "$name is a palette's name -- give the theme another" ;;
        saved) [ "$name" = "$THEME" ] || [ "${2:-}" = over ] || refuse_in theme "$name is saved already -- spark-shell theme delete $name first, or another name" ;;
        *) ! dir_there "$PALETTE_DIR/$name" || refuse_in theme "$PALETTE_DIR/$name is there and is no theme -- move it, or another name" ;;
    esac
    look_write "$PALETTE_DIR/$name" || refuse_in theme "could not keep the look$(store_said)"
    echo "saved $name ($PALETTE_DIR/$name) -- spark-shell theme $name brings the look back"
    kept_note theme "$name" || :
}
look_write() {   # look_write DIR -- the look in use as the theme DIR, its pictures, loops, reels and family with it, and that theme in use: nothing is drawn again; 1 with nothing changed
    theme_load
    _lwn=${1##*/}; _lww=''; _ltk=''
    theme_at "$THEME" && [ -n "$_tap" ] && dir_stage "$1" || return 1
    _lws=$_tad; _lwp=$_tap
    _lwl="FORMAT=$LOOK_FORMAT${NL}PALETTE=$THEME"
    if [ -n "$_lws" ]; then
        _lwo=$(look_get "$_lws" PALETTE); _lwl="FORMAT=$LOOK_FORMAT${NL}PALETTE=${_lwo:-$THEME}"
        _lwo=$(look_get "$_lws" WORDS); _lwl="$_lwl${_lwo:+${NL}WORDS=$_lwo}"
    fi
    if wall_shipped "$WALLPAPER"; then _lwl="$_lwl${NL}WALLPAPER=$WALLPAPER${NL}DRAWING=$WALLPAPER"
    elif wall_there; then
        _lww=${WALLPAPER##*/}; ! wall_video "$WALLPAPER" || _lww=${_lww%.*}.jpg   # a video of yours: its first frame the picture, the video its loop beside it
        case ${_lws:+$WALLPAPER} in "$_lws"/*) _lwo=${_lws##*/}; case $_lww in "$_lwo"-*) _lww=$_lwn-${_lww#"$_lwo"-} ;; esac ;; esac   # the theme's own: copied with its folder
        _lwl="$_lwl${NL}WALLPAPER=picture${NL}PICTURE=$_lww"
    else _lwl="$_lwl${NL}WALLPAPER=$WALLPAPER"; fi
    _lwo=$(face_word "${FONT%%:*}") || _lwo=''; _lwl="$_lwl${_lwo:+${NL}FACE=$_lwo}"   # your own face stays out
    _lwo=$(look_font_size); case $_lwo in [6-9]|[1-3][0-9]|40) _lwl="$_lwl${NL}TEXT_SIZE=$_lwo" ;; esac   # only a size theme text sets
    _lwl="$_lwl${NL}ALPHA=$ALPHA${NL}POINTER=${POINTER:-}${NL}ANIMATION=$(anim_now)${NL}BAR_SHOW=$BAR_SHOW${NL}GLYPH_FAMILY=$GLYPH_FAMILY${NL}HOME_SHOW=$HOME_SHOW${NL}PAD_SHOW=$PAD_SHOW${NL}DIALOG_SPACING=$DIALOG_SPACING${NL}DISPLAY_SAVER=${DISPLAY_SAVER:-clock}"
    if look_write_files "$_lws" "$_lwp" "$_lwn" "$_dsn" && write_whole "$_dsn/look.env" printf '%s\n' "$_lwl" && dir_swap "$1"; then
        look_take THEME "$_lwn"; [ -z "$_lww" ] || look_take WALLPAPER "$1/$_lww"   # the folder's copy from now on
        if look_taken 2>"$TMP/store.why"; then
            dir_settle "$1"
            case "$_ltk " in *' WALLPAPER '*) ! desktop_wanted || desktop_file_apply ;; esac   # sway's file names the copy
            return 0
        fi
        dir_unswap "$1"
    fi
    dir_unstage "$1"; return 1
}
look_write_files() {   # look_write_files FOLDER PALETTE NAME NEWDIR -- the files of the look in use in NEWDIR: its theme's FOLDER (nothing for a palette's), its colors and its wallpaper
    { [ -z "$1" ] || theme_copy "$1" "$4" "$3"; } && cp "$2" "$4/palette.env" 2>"$TMP/store.why" || return 1
    # a look from the Gallery's theme loses its GALLERY key, so a newer one never goes over what the person changed; the mark keeps whose it was
    case ${1:+$(look_get "$1" GALLERY)} in ?*) write_whole "$4/.guest" echo gallery || return 1 ;; esac
    if wall_shipped "$WALLPAPER"; then
        _lwf=$(wall_path)
        for _lwe in png svg; do [ ! -f "${_lwf%.png}.$_lwe" ] || cp "${_lwf%.png}.$_lwe" "$4/wallpaper.$_lwe" 2>"$TMP/store.why" || return 1; done
    elif wall_video "$WALLPAPER" && wall_there; then _lwv=${WALLPAPER##*/}; _lwv=${_lwv%.*}   # its first frame as NAME.jpg and the video as NAME.mp4: the theme's picture and its loop
        cp "$(wall_path)" "$4/$_lwv.jpg" 2>"$TMP/store.why" && cp "$WALLPAPER" "$4/$_lwv.mp4" 2>"$TMP/store.why" || return 1
    elif wall_there; then case ${1:+$WALLPAPER} in "$1"/*) ;; *) cp "$WALLPAPER" "$4/${WALLPAPER##*/}" 2>"$TMP/store.why" || return 1 ;; esac
    fi
}
theme_named() {   # theme_named WORDS... -> the name of a theme here: the words as they are, else as a name is made of plain words (My Theme is my-theme); never another theme's
    [ -z "$(theme_kind "$*")" ] || { printf '%s' "$*"; return; }
    case "$*" in *[!A-Za-z0-9\ -]*) printf '%s' "$*" ;; *) layout_name_of "$*" ;; esac
}
theme_delete() {   # theme_delete NAME... -- a theme of yours, and what names it; asked here, before the lock
    name=$(theme_named "$@"); [ -n "$name" ] || refuse_in theme "delete NAME -- which theme?"
    theme_delete_ok "$name"
    kept_delete_ok theme "$name" || return 0
    theme_locked theme_delete_now "$name"
}
theme_delete_ok() {   # theme_delete_ok NAME -- refused unless it is a theme of yours that is not in use
    case $(theme_kind "$1") in
        saved|look) ;;
        shipped) refuse_in theme "$1 is a palette spark-shell ships, not a saved theme" ;;
        bundled) refuse_in theme "$1 belongs to the bundled gallery" ;;
        yours) refuse_in theme "$1 is a palette file of yours ($PALETTE_DIR/$1.env): remove the file to drop it" ;;
        *) refuse_in theme "no saved theme named $1 -- spark-shell theme list shows them" ;;
    esac
    [ "$1" != "${THEME:-}" ] || refuse_in theme "$1 is the theme in use -- spark-shell theme NAME another first"
}
theme_delete_now() {   # theme_delete_now NAME
    theme_delete_ok "$1"; _tdd=$(theme_dir "$1"); _ltk=''; _tdw=''
    case ${WALLPAPER:-} in "$_tdd"/*)   # its picture is the wallpaper: the one the theme in use brings takes its place
        _tdw=$WALLPAPER
        look_take WALLPAPER "$(theme_wallpaper_of "${THEME:-none}")"
        look_taken 2>"$TMP/store.why" || refuse_in theme "could not delete $1$(store_said)" ;;
    esac
    if [ -n "${THEME_UNDO:-}" ]; then   # the dialog's undo brings it back
        { mkdir_private "$THEME_TRASH" && rm -rf "${THEME_TRASH:?}/$1" && mv "$_tdd" "$THEME_TRASH/$1" && touch "$THEME_TRASH/$1" \
            && rm -rf "${THEME_TRASH:?}/$1/.wallpaper" "${THEME_TRASH:?}/$1/.families" \
            && { [ -z "$_tdw" ] || printf '%s\n%s\n' "$_tdw" "$WALLPAPER" > "$THEME_TRASH/$1/.wallpaper"; }; } 2>"$TMP/store.why"   # the undo's own notes, never ones the folder held: the wallpaper it was, and the one in its place
    else dir_drop "$_tdd"; fi || refuse_in theme "could not delete $1$(store_said)"
    families_drop "$1"
    [ -n "$(theme_kind "$1")" ] || kept_drop theme "$1" || :   # a name a bundled work still answers to (the copy of yours stood over it) stays among the last looks
    _tds=$(tl 'removed %s' "$1")
    [ -z "$_ltk" ] || look_apply "$_tds" || return 1
    echo "$_tds${_ltk:+; its picture was the wallpaper, $(wall_now) is now}"
}
theme_wallpaper_of() {   # theme_wallpaper_of NAME -> the WALLPAPER the theme brings, default when none
    _two=$(art_wall "$1"); [ "$_two" != picture ] || _two=$(theme_dir "$1")/$(look_get "$(theme_dir "$1")" PICTURE)
    if wall_value_ok "$_two"; then printf '%s' "$_two"; else printf default; fi
}
theme_restore() {   # theme_restore NAME -- a theme deleted from the dialog or the panel, back, and in its families again: its undo
    _trn=$(printf '%s' "$*" | tr -d '/'); case $_trn in ''|.*) _trn='' ;; esac
    [ -n "$_trn" ] && [ -d "$THEME_TRASH/$_trn" ] && theme_name_free "$_trn" >/dev/null || refuse_in theme "${_trn:-it} can no longer come back"
    mv "$THEME_TRASH/$_trn" "$PALETTE_DIR/$_trn" 2>"$TMP/store.why" || refuse_in theme "could not bring $_trn back$(store_said)"
    families_back "$_trn" || :
    _trw=$PALETTE_DIR/$_trn/.wallpaper; _ltk=''; _trs=$(tl '%s is back' "$_trn")
    if [ -f "$_trw" ]; then   # its wallpaper too, where the one put in its place still stands
        _tro=$(sed -n 1p "$_trw"); _trp=$(sed -n 2p "$_trw"); rm -f "$_trw"
        if [ "$_tro" = "$PALETTE_DIR/$_trn/${_tro##*/}" ] && [ -f "$_tro" ] && [ ! -L "$_tro" ] && [ "${WALLPAPER:-}" = "$_trp" ]; then   # a plain file of the theme's own folder
            look_take WALLPAPER "$_tro"; look_taken 2>/dev/null && look_apply "$_trs" || _ltk=''
        fi
    fi
    echo "$_trs"
}
# a family of yours names the themes that are its variants: it follows one that is renamed, deleted or brought back
families_files() { for _fnf in "$PALETTE_DIR"/*/family.json "$LOOKS_DIR"/*/family.json "$CONFIG_DIR"/families/*.json; do [ ! -f "$_fnf" ] || printf '%s\n' "$_fnf"; done; }   # -> the family files of yours
families_naming() { families_files | tr '\n' '\000' | xargs -0 grep -lF -e "\"$1\"" /dev/null 2>/dev/null; }   # families_naming NAME -> the family files of yours that hold the name
families_rename() {   # families_rename OLD NEW -- 1 when one that names OLD could not be written
    families_naming "$1" | ( _frr=0
        while IFS= read -r _frf; do [ "$_frf" != "$PALETTE_DIR/$1/family.json" ] || continue; write_whole "$_frf" jq --arg o "$1" --arg n "$2" '.variants |= map_values(if .theme == $o then .theme = $n else . end)' "$_frf" || _frr=1; done
        exit "$_frr" )
}
families_drop() {   # families_drop NAME -- it is no family's variant; where undo is offered, each is kept beside the theme
    families_naming "$1" | while IFS= read -r _frf; do
        [ -z "${THEME_UNDO:-}" ] || jq -r --arg o "$1" --arg f "$_frf" '.variants | to_entries[] | select(.value.theme == $o) | [$f, .key, (.value | tojson)] | join("\t")' "$_frf" >> "$THEME_TRASH/$1/.families" 2>/dev/null || :
        write_whole "$_frf" jq --arg o "$1" '.variants |= with_entries(select(.value.theme != $o))' "$_frf" || :
    done
}
families_back() {   # families_back NAME -- the families it was dropped from have it again, where they have no other by then
    _fbf=$PALETTE_DIR/$1/.families; [ -f "$_fbf" ] || return 0
    while IFS="$TAB" read -r _frf _frv _frj; do
        ! families_files | grep -qxF -- "$_frf" || write_whole "$_frf" jq --arg v "$_frv" --argjson j "$_frj" '.variants[$v] //= $j' "$_frf" || :
    done < "$_fbf"
    rm -f "$_fbf"
}
theme_stays() { tl 'its moving pictures stay here: a shared theme holds still ones'; }   # what an export and a publish say when a person's own loops or reels were left out
theme_export_file() {   # theme_export_file NAME -- the theme as NAME.spark-theme in the downloads folder: its look as a shared theme sets it, its colors, its pictures with no metadata, its family; of what moves, spark-shell's own alone: a person's loops and reels stay, said in the receipt
    case $(theme_kind "$1") in ''|none) refuse_in theme "no theme named $1 -- spark-shell theme list shows them" ;; esac
    _txd=$(theme_dir "$1"); [ -n "$_txd" ] || refuse_in theme "$1 is a palette, with no folder -- spark-shell theme export $1 kitty gives it for a terminal"
    case $1 in [a-z]*) ;; *) refuse_in theme "a theme file takes a name of a to z, 0 to 9 and - -- spark-shell theme duplicate $1 NEW first" ;; esac
    case $1 in *[!a-z0-9-]*) refuse_in theme "a theme file takes a name of a to z, 0 to 9 and - -- spark-shell theme duplicate $1 NEW first" ;; esac
    [ ${#1} -le 40 ] || refuse_in theme "a theme file takes a name of 40 letters at most -- spark-shell theme duplicate $1 NEW first"
    command -v python3 >/dev/null 2>&1 || refuse_in theme "python3 is not installed, and it writes a theme file"
    _txs=$TMP/theme.export/$1; rm -rf "$TMP/theme.export"
    _txf=$(palette_file "$1") || refuse_in theme "$(tl 'no palette named %s' "$1")"
    _txw=$(look_get "$_txd" WALLPAPER); _txp=''; [ "$_txw" != picture ] || _txp=$(look_get "$_txd" PICTURE)
    _txr=''; for _txe in "$_txd/$1-dialog-open.webp" "$_txd/$1-dialog-close.webp"; do [ ! -e "$_txe" ] || gallery_ours "$_txe" || _txr=stays; done   # the reels go together, or neither
    _txm=$_txr; _txl="FORMAT=$LOOK_FORMAT"
    for _txk in $GALLERY_KEYS; do
        case $_txk in FORMAT) continue ;; PICTURE) _txv=$_txp ;; *) _txv=$(look_get "$_txd" "$_txk") ;; esac
        [ "$_txk:$_txv:$_txr" != ANIMATION:own:stays ] || continue
        [ "$_txk" != FACE ] || [ -n "$_txv" ] || _txv=$(face_word "$(look_get "$_txd" FONT | sed 's/:.*//')") || _txv=''
        _txl="$_txl${_txv:+$NL$_txk=$_txv}"
    done
    { mkdir -p "$_txs" && cp "$_txf" "$_txs/palette.env" && printf '%s\n' "$_txl" > "$_txs/look.env"; } 2>"$TMP/store.why" || refuse_in theme "$1 could not be exported$(store_said)"
    for _txf in "$_txd"/*; do
        _txb=${_txf##*/}; [ -f "$_txf" ] && [ ! -L "$_txf" ] || continue
        case $_txb in
            "$1"-dialog-open.webp|"$1"-dialog-close.webp) [ -z "$_txr" ] || continue ;;
            "$1"-landscape-[1-9].mp4|"$1"-portrait.mp4) gallery_ours "$_txf" || { _txm=stays; continue; } ;;
        esac
        case $_txb in
            look.env|palette.env) ;;
            family.json) cp "$_txf" "$_txs/$_txb" 2>"$TMP/store.why" || refuse_in theme "$1 could not be exported$(store_said)" ;;
            "$1"-landscape-[1-9].mp4|"$1"-portrait.mp4|"$1"-dialog-open.webp|"$1"-dialog-close.webp|"$1"-landscape-[1-9].jpg|"$1"-landscape-[1-9].png|"$1"-portrait.jpg|"$1"-portrait.png|"$_txp")
                python3 -I "$REPO/lib/look.py" bare "$_txf" "$_txs/$_txb" 2>"$TMP/theme.why" || refuse_in theme "$1 cannot be shared: its $_txb is $(head -1 "$TMP/theme.why" | cut -c1-80)" ;;
            *) ;;   # a drawing's copy: the other side draws its own
        esac
    done
    if [ -f "$_txs/family.json" ]; then   # the variants every spark-shell has, and itself; a theme of the sender's own stays behind
        jq -r '.variants[].theme' "$_txs/family.json" 2>/dev/null | while IFS= read -r _txt; do
            [ "$_txt" != "$1" ] || continue; case $(theme_kind "$_txt") in shipped|bundled) ;; *) printf '%s\n' "$_txt" ;; esac; done > "$TMP/theme.gone"
        [ ! -s "$TMP/theme.gone" ] || { jq --rawfile gone "$TMP/theme.gone" '.variants |= with_entries(select(.value.theme as $t | ($gone | split("\n") | index([$t])) | not))' "$_txs/family.json" > "$TMP/theme.family" && mv "$TMP/theme.family" "$_txs/family.json"; }
    fi
    gallery_theme_ok "$_txs" "$1" > "$TMP/theme.why" || refuse_in theme "$1 cannot be shared: $(cat "$TMP/theme.why")"
    python3 -I "$REPO/lib/look.py" pack "$_txs" "$TMP/theme.export.tar" 2>"$TMP/theme.why" || refuse_in theme "$1 cannot be shared: $(head -1 "$TMP/theme.why")"
    _txo=$(downloads_keep "$TMP/theme.export.tar" "$1" spark-theme) || { [ -z "$_txo" ] || echo "$_txo"; refuse_in theme "the downloads folder cannot take $1.spark-theme"; }
    echo "$_txo${_txm:+ -- $(theme_stays)}"
    rm -rf "$TMP/theme.export" "$TMP/theme.export.tar"
}
theme_new_name() {   # theme_new_name WORDS... -- _tnn the name a new theme of yours takes, or one line and exit
    _tnn=$(layout_name_of "$*"); [ -n "$_tnn" ] || refuse_in theme "a theme's name is letters and digits"
    _tnw=$(theme_name_free "$_tnn") || refuse_in theme "$_tnw"
}
theme_copy() {   # theme_copy DIR NEWDIR NEW -- a theme's plain files alone in NEWDIR, its own (DIR's name-*) named NEW-*, its look and family saying so; 1 when one cannot be
    _tco=${1##*/}
    [ ! -f "$1/family.json" ] || command -v jq >/dev/null 2>&1 || { echo "$(tl "jq is not installed, and it reads a theme's family")" > "$TMP/store.why"; return 1; }
    for _tcf in "$1"/*; do
        [ -f "$_tcf" ] && [ ! -L "$_tcf" ] || continue
        _tcb=${_tcf##*/}; case $_tcb in "$_tco"-*) _tcb=$3-${_tcb#"$_tco"-} ;; esac
        cp "$_tcf" "$2/$_tcb" 2>"$TMP/store.why" || return 1
    done
    [ ! -f "$1/.guest" ] || cp "$1/.guest" "$2/.guest" 2>"$TMP/store.why" || return 1   # someone else's work stays theirs by any name (theme_source)
    [ ! -f "$2/look.env" ] || write_whole "$2/look.env" sed "s|^PICTURE=$_tco-|PICTURE=$3-|" "$2/look.env" || return 1
    [ -f "$2/family.json" ] || return 0
    # the family names the new theme and its files; a variant that is another theme stays. Its files' names alone: a new
    # name that begins with the old one (NAME-changed) is renamed once
    write_whole "$2/family.json" jq --arg o "$_tco" --arg l "$(theme_label "$_tco")" --arg n "$3" 'def ren: if type == "string" and startswith($o + "-") then $n + "-" + ltrimstr($o + "-") else . end;
        .variants |= map_values((if has("portrait") then .portrait |= ren else . end) | (if has("panels") then .panels |= map_values(map(map_values(ren))) else . end)
                                 | (if .theme == $o or .theme == $l then .theme = $n else . end))
        | .id = $n | .title = $n' "$2/family.json" \
        || ! jq -e '.variants | type == "object"' "$2/family.json" >/dev/null 2>&1   # one nothing reads goes along as it is
}
theme_make() {   # theme_make NEW CMD ARG... -- the theme NEW from what CMD ARG... puts in the folder it is given last; 1 with nothing there
    _tmd=$PALETTE_DIR/$1; shift
    if dir_stage "$_tmd" && "$@" "$_dsn" && dir_swap "$_tmd"; then dir_settle "$_tmd"; return 0; fi
    dir_unstage "$_tmd"; return 1
}
theme_editable() {   # -- _ted the folder of the theme in use to change: one of yours as it is; a bundled theme or a palette kept first as a look of its own, NAME-changed, until it is saved
    case $(theme_kind "${THEME:-none}") in
        saved|look) _ted=$(theme_dir "$THEME"); return 0 ;;
        none) refuse_in theme "no theme is in use -- spark-shell theme NAME first" ;;
        '') refuse_in theme "$THEME, the theme in use, is no longer here -- spark-shell theme NAME first" ;;
    esac
    _teo=$THEME
    look_write "$LOOKS_DIR/$(look_free "$(layout_name_of "$(theme_label "$THEME")" | cut -c1-24)-changed")" || refuse_in theme "could not keep the look to change$(store_said)"
    kept_note theme "$THEME" || :
    _ted=$(theme_dir "$THEME")
    look_set "$_ted" ORIGIN "$_teo" || :   # the theme it was: home says the look by it (Mars Conquest, changed) and offers it back; a shared theme never carries the line
}
theme_wall_adopt() {   # after theme_editable: the wallpaper in use is the theme's own from here, so its other screens' pictures show (a theme's companions follow its own wallpaper alone). A drawing, a color or the ground is said in its look; a picture of yours is copied in, and one a family could not name is given a name it can (NAME-landscape-1, or NAME-wallpaper beside a picture that holds that name). 1 and one line where it cannot be kept
    _twn=${_ted##*/}; _two=$(look_get "$_ted" WALLPAPER)
    _twi=''; case ${WALLPAPER:-default} in "$_ted"/?*) _twi=${WALLPAPER#"$_ted"/} ;; esac   # a file of its folder already
    if [ -z "$_twi" ] && { wall_color || wall_shipped "${WALLPAPER:-}" || [ "${WALLPAPER:-default}" = default ] || [ "${WALLPAPER:-}" = none ]; }; then
        [ "$_two" = "${WALLPAPER:-default}" ] || env_put "$_ted/look.env" WALLPAPER "${WALLPAPER:-default}" 2>"$TMP/store.why" || { echo "$(tl 'the theme could not keep the wallpaper%s' "$(store_said)")"; return 1; }
        return 0
    fi
    if [ -n "$_twi" ] && printf '%s\n' "$_twi" | grep -Eqx '[A-Za-z0-9][A-Za-z0-9_-]{0,63}[.](png|jpg|jpeg|webp|gif)'; then
        [ "$_two" = picture ] || env_put "$_ted/look.env" WALLPAPER picture PICTURE "$_twi" 2>"$TMP/store.why" || { echo "$(tl 'the theme could not keep the wallpaper%s' "$(store_said)")"; return 1; }
        return 0
    fi
    wall_there || { echo "$(tl 'the wallpaper in use cannot be read')"; return 1; }
    _twe=$(printf '%s' "${WALLPAPER##*.}" | tr 'A-Z' 'a-z'); [ "$_twe" != jpeg ] || _twe=jpg; [ "$_twe" != mp4 ] || _twe=jpg   # a video: its first frame, the video its loop beside it
    _twf=$_twn-landscape-1.$_twe
    for _twx in jpg png webp gif; do [ ! -e "$_ted/$_twn-landscape-1.$_twx" ] || _twf=$_twn-wallpaper.$_twe; done
    if wall_video "$WALLPAPER"; then
        { cp "$WALLPAPER" "$_ted/.new-${TMP##*/}" && mv -f "$_ted/.new-${TMP##*/}" "$_ted/${_twf%.*}.mp4"; } 2>"$TMP/store.why" || { rm -f "$_ted/.new-${TMP##*/}"; echo "$(tl 'the theme could not keep the wallpaper%s' "$(store_said)")"; return 1; }
    fi
    { cp "$(wall_path)" "$_ted/.new-${TMP##*/}" && mv -f "$_ted/.new-${TMP##*/}" "$_ted/$_twf"; } 2>"$TMP/store.why" || { rm -f "$_ted/.new-${TMP##*/}"; echo "$(tl 'the theme could not keep the wallpaper%s' "$(store_said)")"; return 1; }
    env_put "$_ted/look.env" WALLPAPER picture PICTURE "$_twf" 2>"$TMP/store.why" || { echo "$(tl 'the theme could not keep the wallpaper%s' "$(store_said)")"; return 1; }
    _ltk=''; look_take WALLPAPER "$_ted/$_twf"
    look_taken 2>"$TMP/store.why" || { echo "$(tl 'the theme could not keep the wallpaper%s' "$(store_said)")"; return 1; }
    [ -z "$_twi" ] || [ "$_twi" = "$_twf" ] || rm -f "$_ted/$_twi"   # its copy under the name a family could not say: one picture, one name
}
THEME_COLOR_WORDS='background:BG text:FG accent:ACCENT muted:MUTED black:ANSI_0 red:ANSI_1 green:ANSI_2 yellow:ANSI_3 blue:ANSI_4 magenta:ANSI_5 cyan:ANSI_6 white:ANSI_7 bright-black:ANSI_8 bright-red:ANSI_9 bright-green:ANSI_10 bright-yellow:ANSI_11 bright-blue:ANSI_12 bright-magenta:ANSI_13 bright-cyan:ANSI_14 bright-white:ANSI_15'   # the 20 colors by their words, in the palette's order
theme_color() {   # theme_color WORD COLOR -- one of the 20 colors of the theme in use; its contrast on the ground said when it reads poorly
    _tck=''; for _e in $THEME_COLOR_WORDS; do [ "${_e%%:*}" != "${1:-}" ] || _tck=THEME_${_e#*:}; done
    [ -n "$_tck" ] || refuse_in theme "color takes a color's word ($(printf '%s' "$THEME_COLOR_WORDS" | sed 's/:[A-Z_0-9]*//g; s/ /, /g')), then #rrggbb"
    _tcv=$(wall_hex "${2:-}") || refuse_in theme "$1 takes #rrggbb or a color's name"
    theme_editable
    env_put "$_ted/palette.env" "$_tck" "$_tcv" || refuse_in theme "could not keep $1$(store_said)"
    theme_wear "$1 is $_tcv"
    echo "$1 $_tcv$(color_contrast_said "$_ted/palette.env" "$_tck")"
}
color_contrast_said() {   # color_contrast_said PALETTE KEY -> ", 3.2:1 on the ground, hard to read" when text in that color, or on it, reads poorly; else nothing
    _ccb=$(palette_get "$1" THEME_BG)
    case $2 in THEME_ANSI_0|THEME_ANSI_8) return 0 ;; THEME_BG) _ccv=$(palette_get "$1" THEME_FG) ;; *) _ccv=$(palette_get "$1" "$2") ;; esac
    _ccr=$(hex_contrast "${_ccv#\#}" "${_ccb#\#}" 2>/dev/null) || return 0
    case $_ccr in ''|*[!0-9]*) return 0 ;; esac
    [ "$_ccr" -lt 450 ] || return 0
    printf ', %s.%s:1 on the background, hard to read' "$((_ccr / 100))" "$(( (_ccr % 100) / 10 ))"
}
theme_colors() {   # theme_colors NAME -- the theme in use in another theme's colors, the rest as it is
    _tcp=$(palette_file "${1:-}") || refuse_in theme "no theme named ${1:-?} -- spark-shell theme list shows them"
    theme_editable
    if [ "$_tcp" != "$_ted/palette.env" ]; then   # both files made before either is in place
        file_stage "$_ted/palette.env" cat "$_tcp" && file_stage "$_ted/look.env" env_with "$_ted/look.env" PALETTE "$1" && file_commit "$_ted/palette.env" && file_commit "$_ted/look.env" \
            || { file_unstage "$_ted/palette.env"; refuse_in theme "could not take the colors of $1$(store_said)"; }
    fi
    theme_wear "the colors are those of $1"
    echo "$(tl 'the colors of %s' "$(theme_title "$1")")"
}
theme_pointer() {   # theme_pointer NAME [SIZE]|default -- the pointer of the look in use: a cursor theme and its size, or spark's own
    case ${1:-} in '') echo "$(tl 'pointer %s %s default, or a cursor theme and its size' "${POINTER:-default}" "$PANEL_SEP")"; return ;; default) _tpv='' ;; *) _tpv=$1${2:+ $2} ;; esac
    pointer_ok "$_tpv" || refuse_in theme "pointer takes default, or a cursor theme's name and its size in pixels (Adwaita 32)"
    _tpd=''; case $(theme_kind "${THEME:-none}") in saved|look) _tpd=$(theme_dir "$THEME") ;; esac
    [ -z "$_tpd" ] || file_stage "$_tpd/look.env" env_with "$_tpd/look.env" POINTER "$_tpv" || refuse_in theme "could not keep the pointer$(store_said)"
    _ltk=''; look_take POINTER "$_tpv"
    look_taken 2>"$TMP/store.why" || { [ -z "$_tpd" ] || file_unstage "$_tpd/look.env"; refuse_in theme "could not keep the pointer$(store_said)"; }
    [ -z "$_tpd" ] || file_commit "$_tpd/look.env" || refuse_in theme "the pointer is ${_tpv:-default}, but the theme could not keep it$(store_said)"
    look_apply "the pointer is ${_tpv:-default}" || return 1
    echo "pointer ${_tpv:-default}"
}
theme_family_edit() {   # theme_family_edit JQ [JQ ARGS...] -- the theme in use's own family file changed by JQ ($me its name, $v its variant), made first with the theme its one variant; refused whole when it is no family this spark-shell reads
    theme_editable; _tff=$_ted/family.json; _tfn=${_ted##*/}; _tfj=$1; shift
    _tfa=$(art_of "$THEME"); _tfv=$(printf '%s' "$_tfa" | jq -r .variant)
    file_stage "$_tff" theme_family_lines "$@" --arg me "$_tfn" --arg v "$_tfv" "$_tfj" || refuse_in theme "could not change the theme's family$(store_said)"
    stage_of "$_tff"
    _tfw=$(family_why "$_sgn" "$_tff") || { file_unstage "$_tff"; refuse_in theme "not changed: $_tfw"; }
    file_commit "$_tff" || refuse_in theme "could not change the theme's family$(store_said)"
}
theme_family_lines() {   # theme_family_lines JQ ARGS... -> the family of the theme in use through them; its first family when it has none
    if [ -f "$_tff" ]; then jq "$@" "$_tff"
    else printf '%s' "$_tfa" | jq --arg n "$_tfn" '{format: 1, id: $n, title: $n, media, variants: {(.variant): {theme: $n}}}' | jq "$@"; fi
}
theme_clock() {   # theme_clock on|off -- the clock over the art on the idle screen and the lock
    case ${1:-} in on|off) ;; *) refuse_in theme "clock takes on or off" ;; esac
    theme_family_edit '.clock = ($c == "on")' --arg c "$1"
    echo "$(tl 'the clock over the art %s' "$1")"
}
theme_pair() {   # theme_pair NAME|none -- the theme in use's other variant: a theme here in the other light, or none
    case ${1:-} in '') refuse_in theme "pair takes a theme in the other light, or none" ;; none) _tpo=''; _tpw='' ;; *) _tpo=$1
        case $(theme_kind "$_tpo") in ''|none) refuse_in theme "no theme named $_tpo -- spark-shell theme list shows them" ;; esac
        _tpw=$(art_variant "$_tpo")
        [ "$_tpw" != "$(art_of "${THEME:-none}" | jq -r .variant)" ] || refuse_in theme "$_tpo is $_tpw too: a pair is one dark and one light" ;;
    esac
    theme_family_edit '.variants |= with_entries(select(.value.theme == $me)) | if $o == "" then . else .variants[$w] = {theme: $o} end' --arg o "$_tpo" --arg w "$_tpw"
    if [ -n "$_tpo" ]; then echo "its $_tpw variant is $_tpo -- spark-shell theme variant $_tpw"; else echo "$(tl 'no other variant')"; fi
}
theme_look_over() {   # theme_look_over FILE picture|loop|reel -- FILE with no metadata and checked, in the run's own folder (_tkt), _tke its kind. Nothing of the theme's is touched and no look is kept for a file that is refused
    _tkn=$(file_named "$1"); [ -f "$1" ] && [ -r "$1" ] || refuse_in theme "$_tkn not taken: not a file that can be read"
    command -v python3 >/dev/null 2>&1 || refuse_in theme "python3 is not installed, and it reads $_tkn"
    _tki='it is '; case $2 in loop) _tke=mp4 ;; reel) _tke=webp ;; *) _tki=''; _tke=$(printf '%s' "${1##*.}" | tr 'A-Z' 'a-z'); [ "$_tke" != jpeg ] || _tke=jpg ;; esac
    rm -rf "$TMP/take"; mkdir -p "$TMP/take"; _tkt=$TMP/take/taken.$_tke
    _tky=$(python3 -I "$REPO/lib/look.py" bare "$1" "$_tkt" "$2" 2>&1) || refuse_in theme "$_tkn not taken: $_tki$(art_media_why "$_tky")"
    case $2 in picture) _tky=$(gallery_picture_ok "$_tkt" "$THEME_FILE_PICTURE_MAX" 2>&1) ;; loop) _tky=$(art_media_ok "$_tkt" mp4) ;; reel) _tky=$(art_media_ok "$_tkt" webp) ;; esac || refuse_in theme "$_tkn not taken: ${_tky#its picture is }"   # a picture is the theme's own 4K still, as a theme file holds it
}
theme_take() {   # theme_take BASE -- the file looked over, beside the theme's own files (_tkw); _tkf the name it goes by, BASE.EXT
    _tkf=$1.$_tke
    find "$_ted" -maxdepth 1 \( -name '.new-*' -o -name '.was-*' \) -mtime +1 -exec rm -f {} + 2>/dev/null || :   # what a killed one left
    _tkw=$_ted/.new-${TMP##*/}; cp "$_tkt" "$_tkw" 2>/dev/null || { rm -f "$_tkw"; refuse_in theme "could not copy $_tkn"; }
}
theme_taken() { mv -f "$_tkw" "$_ted/$_tkf" || { rm -f "$_tkw"; refuse_in theme "could not put $_tkf in place"; }; }   # what theme_take took, by its name at once, over the one before
theme_picture_set() {   # theme_picture_set BASE JQ [JQ ARGS...] -- the picture taken (_tkf; empty: the role's goes) and the family changed by JQ together; the family refused, the picture is the one before
    _tps=$1; shift; _tpw=$_ted/.was-${TMP##*/}
    if [ -n "$_tkf" ]; then
        [ ! -f "$_ted/$_tkf" ] || ln "$_ted/$_tkf" "$_tpw" 2>/dev/null || cp "$_ted/$_tkf" "$_tpw" 2>/dev/null || { rm -f "$_tpw" "$_tkw"; refuse_in theme "could not keep $_tkf as it was"; }
        theme_taken
    fi
    if ! ( theme_family_edit "$@" ); then
        [ -z "$_tkf" ] || if [ -f "$_tpw" ]; then mv -f "$_tpw" "$_ted/$_tkf"; else rm -f "$_ted/$_tkf"; fi
        exit 1
    fi
    rm -f "$_tpw"; for _e in jpg png; do [ "$_tps.$_e" = "$_tkf" ] || rm -f "$_ted/$_tps.$_e"; done   # the role's older picture, which the family names no more
}
theme_wall_kind() {   # -> what the wallpaper in use is: ground, color, drawing, scene or picture
    case ${WALLPAPER:-default} in default|none) echo ground; return 0 ;; esac
    if wall_color; then echo color; elif wall_scene "$WALLPAPER"; then echo scene; elif wall_shipped "$WALLPAPER"; then echo drawing; else echo picture; fi
}
theme_wall_same() { case $(theme_wall_kind) in ground) printf '%s' "$(tl 'the background')" ;; color) tl 'the color %s' "$(wall_name)" ;; *) printf '%s' "$WALLPAPER" ;; esac; }   # -> the ground or the color, as a refusal says the wallpaper that is one thing on every screen
theme_portrait() {   # theme_portrait PICTURE|none -- the picture a turned screen shows, copied into the theme as NAME-portrait. It stands beside the wallpaper in use, which becomes the theme's own
    [ -n "${1:-}" ] || refuse_in theme "portrait takes a picture, or none"
    if [ "$1" != none ]; then
        case $(theme_wall_kind) in ground|color) refuse_in theme "a portrait screen takes its own picture beside a drawing or a picture, and the wallpaper is $(theme_wall_same), the same on every screen -- choose a drawing or a picture as the wallpaper first" ;; esac
    fi
    _tkf=''; [ "$1" = none ] || theme_look_over "$1" picture
    theme_editable
    if [ "$1" != none ]; then
        theme_wall_adopt > "$TMP/adopt.why" || refuse_in theme "$(file_named "$1") not taken: $(cat "$TMP/adopt.why")"
        theme_take "${_ted##*/}-portrait"
    fi
    theme_picture_set "${_ted##*/}-portrait" 'if $f == "" then del(.variants[$v].portrait) else .variants[$v].portrait = $f end' --arg f "$_tkf"
    if [ -n "$_tkf" ]; then _tpd="a portrait screen shows $_tkf"; else _tpd="a portrait screen shows the art fitted"; fi
    theme_wear "$_tpd"; echo "$_tpd"
}
theme_panel() {   # theme_panel 2|3 PICTURE|none -- the picture the second or third landscape screen from the left shows, copied in as NAME-landscape-N. The wallpaper in use leads, and becomes the theme's own picture; a screen with none of its own shows it
    case ${1:-} in 2|3) ;; *) refuse_in theme "panel takes 2 or 3, then a picture or none" ;; esac
    [ -n "${2:-}" ] || refuse_in theme "panel $1 takes a picture, or none"
    _tpo="second landscape"; [ "$1" = 2 ] || _tpo="third landscape"   # panels count the landscape screens: a turned one shows its portrait
    _tpd=$(theme_dir "${THEME:-none}"); _tpn=${_tpd##*/}; _tpl=''; [ -z "$_tpd" ] || [ "$(look_get "$_tpd" WALLPAPER)" != picture ] || _tpl=$(look_get "$_tpd" PICTURE)
    # the picture that leads is no panel beside itself: the one the theme names, or one of its own chosen as the wallpaper (it was gone with the panel)
    case $_tpl in "$_tpn-landscape-$1".*) refuse_in theme "$_tpl is the theme's own picture, which leads: it is no panel $1 beside itself" ;; esac
    case ${WALLPAPER:-} in "$_tpd/$_tpn-landscape-$1".*) [ -z "$_tpd" ] || refuse_in theme "${WALLPAPER##*/} is the theme's own picture, which leads: it is no panel $1 beside itself" ;; esac
    if [ "$2" = none ]; then
        # nothing of its own there, as the theme's family says it: said, and no look kept to change for it
        _tph=$(art_of "${THEME:-none}" | jq -r --argjson i "$1" '[.panels[]? | select(length >= $i) | select(.[$i - 1].landscape != null and .[$i - 1].landscape != .[0].landscape)] | length' 2>/dev/null) || _tph=0
        [ "${_tph:-0}" -gt 0 ] || { echo "$(tl 'the %s screen has no picture of its own: it shows the wallpaper' "$_tpo")"; return 0; }
    else
        case $(theme_wall_kind) in
            picture) ;;
            ground|color) refuse_in theme "the $_tpo screen takes its own picture beside a picture, and the wallpaper is $(theme_wall_same), the same on every screen -- choose a picture as the wallpaper first" ;;
            *) refuse_in theme "the $_tpo screen takes its own picture beside a picture, and the wallpaper is $WALLPAPER, a drawing made for every screen -- choose a picture as the wallpaper first" ;;
        esac
        case $(printf '%s' "${WALLPAPER##*.}" | tr 'A-Z' 'a-z') in jpg|jpeg|png) ;; *) refuse_in theme "the $_tpo screen takes its own picture beside a JPEG or a PNG, and the wallpaper is $(file_named "$WALLPAPER") -- choose a JPEG or a PNG as the wallpaper first" ;; esac
    fi
    _tkf=''; [ "$2" = none ] || theme_look_over "$2" picture
    theme_editable
    if [ "$2" != none ]; then theme_wall_adopt > "$TMP/adopt.why" || refuse_in theme "$(file_named "$2") not taken: $(cat "$TMP/adopt.why")"; fi
    _tpl=$(look_get "$_ted" PICTURE); _tpn=${_ted##*/}
    printf '%s\n' "$_tpl" | grep -Eqx '[A-Za-z0-9][A-Za-z0-9_-]{0,63}[.](png|jpg|jpeg)' || refuse_in theme "panels lead with the theme's picture, and $_tpl is no name for one -- letters, digits, - and _, then .jpg or .png"
    _tp2=''; _tp3=''; for _e in jpg png; do [ ! -f "$_ted/$_tpn-landscape-2.$_e" ] || _tp2=$_tpn-landscape-2.$_e; [ ! -f "$_ted/$_tpn-landscape-3.$_e" ] || _tp3=$_tpn-landscape-3.$_e; done
    [ "$_tp2" != "$_tpl" ] || _tp2=''; [ "$_tp3" != "$_tpl" ] || _tp3=''   # the picture that leads is in no place but the first
    [ "$2" = none ] || theme_take "$_tpn-landscape-$1"
    if [ "$1" = 2 ]; then _tp2=$_tkf; else _tp3=$_tkf; fi
    # the panels for three screens are written with either: a third screen plugged in beside a second with its own picture keeps
    # that picture, and a third with its own shows it whatever the second has; a place with none of its own shows the picture that leads
    theme_picture_set "$_tpn-landscape-$1" '.variants[$v].panels = ((if $p2 == "" then {} else {"2": [{landscape: $l}, {landscape: $p2}]} end)
            + (if $p2 == "" and $p3 == "" then {} else {"3": [{landscape: $l}, {landscape: (if $p2 == "" then $l else $p2 end)}, {landscape: (if $p3 == "" then $l else $p3 end)}]} end))
        | if .variants[$v].panels == {} then del(.variants[$v].panels) else . end' --arg l "$_tpl" --arg p2 "$_tp2" --arg p3 "$_tp3"
    if [ -z "$_tp2$_tp3" ]; then _tpd="no panels: each screen shows the art"
    elif [ -z "$_tp3" ]; then _tpd="the second landscape screen has its own picture"
    elif [ -z "$_tp2" ]; then _tpd="the third landscape screen has its own picture"
    else _tpd="the second and the third landscape screen have their own pictures"; fi
    theme_wear "$_tpd"; echo "$_tpd"
}
theme_picture_of() {   # theme_picture_of FOLDER WORD... -> the picture of the theme in FOLDER that one of the words names, by its file's name or its role (landscape-1); false for none
    _tpf=$1; shift
    for _tpw in "$@"; do
        [ -n "$_tpw" ] || continue
        for _tpp in "$_tpf"/*.jpg "$_tpf"/*.png; do
            [ -f "$_tpp" ] || continue
            _tpb=${_tpp##*/}; _tpb=${_tpb%.*}; case $_tpw in "$_tpb"|"${_tpb#"${_tpf##*/}"-}") printf '%s\n' "$_tpp"; return 0 ;; esac
        done
    done
    return 1
}
theme_loop() {   # theme_loop ROLE LOOP|none -- a loop for one of the theme's own pictures (landscape-1, portrait), copied in beside it
    _tlp=$(theme_picture_of "$(theme_dir "${THEME:-none}")" "${1:-}") || refuse_in theme "no picture of the theme's own is ${1:-?} -- spark-shell theme screens shows them"
    [ -n "${2:-}" ] || refuse_in theme "loop $1 takes an MP4, or none"
    [ "$2" = none ] || theme_look_over "$2" loop
    theme_editable; _tlp=$(theme_picture_of "$_ted" "$1") || refuse_in theme "no picture of the theme's own is $1 -- spark-shell theme screens shows them"
    if [ "$2" = none ]; then rm -f "${_tlp%.*}.mp4"; _tld='still'
    else _tlb=${_tlp##*/}; theme_take "${_tlb%.*}"; theme_taken; _tld='a loop'; fi
    theme_wear "${_tlp##*/}: $_tld"; echo "${_tlp##*/}: $_tld"
}
theme_reel() {   # theme_reel open|close REEL|none -- the dialog's own opening or closing for the theme, an animated WebP copied in as NAME-dialog-open; with both, it plays its own
    case ${1:-} in open|close) ;; *) refuse_in theme "reel takes open or close, then an animated WebP or none" ;; esac
    [ -n "${2:-}" ] || refuse_in theme "reel $1 takes an animated WebP, or none"
    [ "$2" = none ] || theme_look_over "$2" reel
    theme_editable; _trn=${_ted##*/}
    if [ "$2" = none ]; then rm -f "$_ted/$_trn-dialog-$1.webp"; _trs="no $1 reel"
    else theme_take "$_trn-dialog-$1"; theme_taken; _trs="the $1 reel set"; fi
    if [ -f "$_ted/$_trn-dialog-open.webp" ] && [ -f "$_ted/$_trn-dialog-close.webp" ]; then
        look_set "$_ted" ANIMATION own && config_locked config_edit DIALOG_ANIMATION own || refuse_in theme "$_trs, but the config still has the animation from before"; DIALOG_ANIMATION=own; export DIALOG_ANIMATION
        echo "$(tl 'the theme plays its own opening and closing')"
    else
        if [ "$(look_get "$_ted" ANIMATION)" = own ]; then
            _tra=$(anim_for_palette "$(look_get "$_ted" PALETTE)"); look_set "$_ted" ANIMATION "$_tra" && config_locked config_edit DIALOG_ANIMATION "$_tra" || refuse_in theme "$_trs, but the config still has the animation from before"
            DIALOG_ANIMATION=$_tra; export DIALOG_ANIMATION
        fi
        echo "$(tl '%s; the theme plays its own once both are there' "$_trs")"
    fi
}
theme_duplicate() {   # theme_duplicate NAME NEW... -- any theme as a new one of yours, to change: its folder copied, or a palette's look written
    _dpf=$1; shift
    _dpk=$(theme_kind "$_dpf"); [ -n "$_dpk" ] && [ "$_dpk" != none ] || refuse_in theme "no theme named $_dpf -- spark-shell theme list shows them"
    theme_new_name "$@"
    theme_make "$_tnn" theme_duplicate_files "$_dpf" "$_tnn" || refuse_in theme "could not copy $_dpf$(store_said)"
    echo "$_tnn is a copy of $(theme_label "$_dpf") -- spark-shell theme $_tnn uses it"
}
theme_duplicate_files() {   # theme_duplicate_files NAME NEW NEWDIR
    _dpd=$(theme_dir "$1")
    if [ -n "$_dpd" ]; then theme_copy "$_dpd" "$3" "$2"; return; fi
    _dpp=$(palette_file "$1") && cp "$_dpp" "$3/palette.env" 2>"$TMP/store.why" || return 1
    _dpw=$(wall_for_palette "$1" 2>/dev/null) || _dpw=''
    write_whole "$3/look.env" printf '%s\n' "FORMAT=$LOOK_FORMAT${NL}PALETTE=$1${_dpw:+${NL}WALLPAPER=$_dpw${NL}DRAWING=$_dpw}"
}
theme_rename() {   # theme_rename NAME NEW... -- a theme of yours by a new name: its folder and its own files, and what names it: the config, its families, the history
    _rnf=$1; shift
    case $(theme_kind "$_rnf") in
        saved) ;;
        look) refuse_in theme "$_rnf is not saved yet -- spark-shell theme save NAME keeps it" ;;
        shipped|bundled) refuse_in theme "$_rnf comes with spark-shell -- spark-shell theme duplicate $_rnf NEW makes it yours" ;;
        *) refuse_in theme "no theme of yours named $_rnf" ;;
    esac
    theme_new_name "$@"; _rnd=$(theme_dir "$_rnf"); _rnt=$PALETTE_DIR/$_tnn
    theme_make "$_tnn" theme_rename_files "$_rnd" "$_tnn" || refuse_in theme "could not rename $_rnf$(store_said)"
    _ltk=''
    [ "$_rnf" != "${THEME:-}" ] || look_take THEME "$_tnn"
    case $WALLPAPER in "$_rnd"/*) _rnw=${WALLPAPER#"$_rnd"/}; case $_rnw in "$_rnf"-*) _rnw=$_tnn-${_rnw#"$_rnf"-} ;; esac; look_take WALLPAPER "$_rnt/$_rnw" ;; esac
    look_taken 2>"$TMP/store.why" || { _rns=$(store_said); dir_drop "$_rnt" || :; refuse_in theme "could not rename $_rnf$_rns"; }   # the config first: what it names is always there
    kept_rename theme "$_rnf" "$_tnn" || :
    _rnw=''; families_rename "$_rnf" "$_tnn" || _rnw=$(store_said)
    dir_drop "$_rnd" || refuse_in theme "$_tnn is there, but $_rnf could not be removed$(store_said)"
    [ -z "$_ltk" ] || look_apply "renamed $_rnf to $_tnn" || return 1
    [ -z "$_rnw" ] || refuse_in theme "renamed $_rnf to $_tnn, but a family still names $_rnf$_rnw"
    echo "$(tl 'renamed %s to %s' "$_rnf" "$_tnn")"
}
theme_rename_files() { theme_copy "$1" "$3" "$2"; }   # theme_rename_files DIR NEW NEWDIR
theme_back() {   # one look further back each call
    _n=${THEME:-}
    while :; do
        _n=$(kept_back theme "$_n") || refuse_in theme "no look before this one in the last ten"
        [ "$_n" = none ] || ! theme_usable "$_n" >/dev/null || break   # gone looks, broken ones and none skipped
    done
    echo "$(tl 'back to %s' "$(theme_words_of "$_n")")"
    theme_apply "$_n" back
}
theme_place() {   # theme_place DIR NAME RECEIPT -- a theme from elsewhere, checked, saved as NAME, the look as it was: its use is the
    # person's own step. The gallery's own newer one goes over its older, and is worn again where that is the theme in use
    _tpw=''; [ -z "$(look_get "$1" GALLERY)" ] || [ -z "$(look_get "$PALETTE_DIR/$2" GALLERY)" ] || _tpw=newer
    [ -n "$_tpw" ] || ! dir_there "$PALETTE_DIR/$2" || refuse_in theme "$2 is taken -- another name"
    theme_make "$2" theme_place_files "$1" || refuse_in theme "could not put $2 in place$(store_said)"
    echo "$3"
    [ "$_tpw:$2" != "newer:${THEME:-}" ] || theme_apply "$2"
}
theme_place_files() {   # theme_place_files DIR NEWDIR -- DIR's files in NEWDIR, what moves judged again there: the bytes put in place are the bytes checked
    for _tpf in "$1"/* "$1/.guest"; do
        [ ! -e "$_tpf" ] || cp "$_tpf" "$2/${_tpf##*/}" 2>"$TMP/store.why" || return 1
        case $_tpf in *.mp4|*.webp) gallery_ours "$2/${_tpf##*/}" || return 1 ;; esac
    done
}
theme_wallpaper() {   # theme_wallpaper [PATH|DRAWING|COLOR|default]
    [ "$OS" != Darwin ] || refuse_in theme "not on macOS, which has its own desktop"
    theme_load   # for the ground's hex
    if [ -z "${1:-}" ]; then
        if [ "$WALLPAPER" = default ] || [ "$WALLPAPER" = none ]; then echo "wallpaper default -- the background, the palette's own color a shade darker ($(wall_ground)); it follows the palette"
        elif wall_color; then echo "wallpaper $WALLPAPER -- a plain color; a palette with a drawing of its own replaces it"
        elif wall_video "$WALLPAPER" && wall_there; then echo "wallpaper $WALLPAPER -- a video: it plays where the moving wallpaper is on, else its first frame stands"
        elif wall_there; then case $(wall_path) in "$REPO"/*|"$WALLPAPER") echo "wallpaper $WALLPAPER" ;; *) echo "wallpaper $WALLPAPER -- drawn in $THEME" ;; esac
        elif wall_video "$WALLPAPER"; then echo "wallpaper $WALLPAPER -- missing or its first frame not drawn, the background instead"
        else echo "wallpaper $(wall_path) -- missing, the background instead"; fi
        return
    fi
    [ $# -eq 1 ] || refuse_in theme "one wallpaper at a time: spark-shell theme wallpaper X"
    want=$(wall_word "$1")
    [ -n "$want" ] || refuse_in theme "$1 is not a readable file or a color. Give a picture's path, default (the background), one of the illustrations ($(wall_shipped_names | paste -sd ' ' - | sed 's/ /, /g')), #rrggbb or one of these colors: $(printf '%s' "$WALL_NAMES" | sed 's/ /, /g')"
    [ "$DESKTOP" = sway ] || refuse_in theme "DESKTOP=$DESKTOP -- spark-shell on desktop first"
    wall_value_ok "$want" || refuse_in theme "$PATH_REFUSED"   # the config would refuse it later
    case $want in   # the kinds spark-shell reads, read whole; another kind (SVG, AVIF, BMP) is the background drawer's to read
        /*.[Pp][Nn][Gg]|/*.[Jj][Pp][Gg]|/*.[Jj][Pp][Ee][Gg]|/*.[Ww][Ee][Bb][Pp]|/*.[Gg][Ii][Ff]) _pwy=$(pic_why "$want") || refuse_in theme "$_pwy" ;;
        /*.[Mm][Pp]4) _pwy=$(art_media_ok "$want" mp4) || refuse_in theme "$(file_named "$want"): $_pwy" ;;   # a video: the loop player's kind, and its first frame the still
        /*) [ -s "$want" ] || refuse_in theme "$(file_named "$want") is empty" ;;
    esac
    config_set WALLPAPER "$want"
    WALLPAPER=$want; export WALLPAPER
    wall_follow
    look_apply "the wallpaper is $want" || return 1
    _tr="the windows keep their transparency, $(transparency_of "$ALPHA")%"; [ "$(transparency_of "$ALPHA")" -ne 0 ] || _tr="the windows are solid (spark-shell theme transparency N)"
    if [ "$1" = none ]; then echo "$(tl 'the background is back: none is the background now, and %s' "$_tr")"
    elif [ "$want" = default ]; then echo "the background is back -- the palette's own color a shade darker, and it follows the palette"
    elif wall_color; then echo "$(tl 'a running sway shows %s now, and %s; a palette with a drawing of its own replaces it' "$want" "$_tr")"
    elif wall_shipped "$want"; then case $(wall_path) in "$REPO"/*) _dr='' ;; *) _dr=", drawn in $THEME" ;; esac; echo "a running sway shows $want now$_dr -- it follows the palette: a palette with a drawing of its own brings that one"
    elif wall_video "$want" && [ "${WALLPAPER_MOTION:-off}" != on ]; then echo "$(tl 'a running sway shows its first frame now, and %s; spark-shell theme motion on plays it' "$_tr")"
    elif wall_video "$want"; then echo "$(tl 'a running sway plays it now, and %s' "$_tr")"
    else echo "$(tl 'a running sway shows it now, and %s' "$_tr")"; fi
}
theme_text() {   # theme_text [N|bigger|smaller] -- the pointer follows
    _sz=$(look_font_size); [ -n "$_sz" ] || refuse_in theme "FONT=$FONT has no size to change (the config)"
    [ -n "${1:-}" ] || { echo "$(tl 'text %s %s the pointer %s pixels' "$_sz" "$PANEL_SEP" "$(pointer_size_for "$_sz")")"; return; }
    case $1 in bigger|smaller|theme) ;; [6-9]|[1-3][0-9]|40) ;; *) refuse_in theme "text takes a size, 6 to 40, bigger, smaller or theme" ;; esac
    text_step "$1" || exit 1
}
# The text size is every surface's: a step puts home's and the bar's own sizes back to auto, so they follow it, and
# keeps what they were; a step straight back to the size before (its undo) puts them back
text_sizes_file() { printf '%s' "$STATE_DIR/text-size.before"; }
text_sizes_follow() {   # text_sizes_follow FROM TO -- HOME_TEXT and BAR_TEXT auto, or as they were where TO undoes the step that made them so
    _tsh=auto; _tsb=auto; _tsf=$(text_sizes_file)
    if [ -f "$_tsf" ] && [ "$(sed -n 's/^SIZES=//p' "$_tsf")" = "$2 $1" ]; then
        _tsh=$(sed -n 's/^HOME_TEXT=//p' "$_tsf"); _tsb=$(sed -n 's/^BAR_TEXT=//p' "$_tsf"); rm -f "$_tsf"
    elif [ "$HOME_TEXT:$BAR_TEXT" != auto:auto ]; then
        mkdir -p "$STATE_DIR" && printf 'SIZES=%s %s\nHOME_TEXT=%s\nBAR_TEXT=%s\n' "$1" "$2" "$HOME_TEXT" "$BAR_TEXT" > "$_tsf" || :
    else rm -f "$_tsf"; fi
    [ "${_tsh:-auto}:${_tsb:-auto}" != "$HOME_TEXT:$BAR_TEXT" ] || return 0
    config_keep HOME_TEXT "${_tsh:-auto}" BAR_TEXT "${_tsb:-auto}" || return 1
    HOME_TEXT=${_tsh:-auto}; BAR_TEXT=${_tsb:-auto}; export HOME_TEXT BAR_TEXT
}
text_step() {   # text_step N|bigger|smaller|theme -> the receipt; 1 when refused
    _sz=$(look_font_size); [ -n "$_sz" ] || { echo "FONT=$FONT has no size to change (the config)"; return 1; }
    if [ "$1" = theme ]; then   # the theme's size again (#a5-cascade)
        own_follow TEXT_SIZE || return 1; text_sizes_follow "$_sz" "$(look_font_size)" || return 1; look_apply "the text is at the theme's size" || return 1
        own_said TEXT_SIZE; return 0
    fi
    case $1 in bigger) _new=$((_sz + 1)) ;; smaller) _new=$((_sz - 1)) ;; *) _new=$1 ;; esac
    [ "$_new" -ge 6 ] && [ "$_new" -le 40 ] || { echo "$(tl 'text size %s stays (6 to 40)' "$_sz")"; return 1; }
    _f=$(printf '%s' "$FONT" | sed "s/size=$_sz/size=$_new/")
    own_keep TEXT_SIZE FONT "$_f" || return 1; FONT=$_f; export FONT; text_sizes_follow "$_sz" "$_new" || return 1; look_apply "the text is at $_new" || return 1;   # the size yours now: a theme brings its face alone (#a5-cascade)
    echo "$(tl 'text at %s %s new windows and the bar take it; the pointer %s pixels' "$_new" "$PANEL_SEP" "$(pointer_size_for "$_new")")"
}
theme_face() {   # theme_face [neon|argon|xenon|radon|krypton]
    [ -n "${1:-}" ] || { echo "$(tl 'font %s %s neon, argon, xenon, radon or krypton' "$(face_word "${FONT%%:*}" || printf '%s' "${FONT%%:*}")" "$PANEL_SEP")"; return; }
    [ $# -eq 1 ] || refuse_in theme "face takes one word: neon, argon, xenon, radon or krypton"
    face_step "$1" || exit 1
}
face_step() {   # face_step NAME|theme -> the receipt; 1 when refused
    case " $FONT_FACES theme " in *" $1 "*) ;; *) echo "$(tl 'face takes neon, argon, xenon, radon or krypton')"; return 1 ;; esac
    [ "$OS" != Darwin ] || { echo "$(tl "on a Mac the text is Terminal.app's: spark-shell font FACE SIZE")"; return 1; }
    if [ "$1" = theme ]; then own_follow TEXT_FACE || return 1; look_apply "the text is in the theme's font" || return 1; own_said TEXT_FACE; return 0; fi   # the theme's face again
    _fn=$(face_name "$1")
    [ "${FONT%%:*}" != "$_fn" ] || ! config_is FONT "$FONT" || { echo "$(tl 'the text is in %s already' "$1")"; return 1; }
    _f="$_fn${FONT#"${FONT%%:*}"}"   # the face swapped, the rest kept
    own_keep TEXT_FACE FONT "$_f" || return 1; FONT=$_f; export FONT; look_apply "the text is in $1" || return 1   # the face yours now: a theme brings its size alone
    if [ "$1" = neon ] || face_ours "$1"; then echo "$(tl 'text in %s %s open terminals show it once reopened' "$1" "$PANEL_SEP")"
    else echo "$(tl 'text in %s %s from spark-shell on, which installs it; neon until then' "$1" "$PANEL_SEP")"; fi
}
theme_animation() {   # theme_animation [NAME|none|next|back] -- the dialog's transitions
    [ -n "${1:-}" ] || { echo "$(tl 'animation %s %s none, %s' "$(anim_now)" "$PANEL_SEP" "$(printf '%s' "$ANIMATION_NAMES" | sed 's/ /, /g')")"; return; }
    [ $# -eq 1 ] || refuse_in theme "animation takes one word"
    anim_step "$1" || exit 1
}
anim_step() {   # anim_step NAME|none|next|back -> the receipt; 1 when refused
    # shellcheck disable=SC2086   # the names, a word each, on purpose
    case $1 in
        next|back) _an=$(printf '%s\n' none $ANIMATION_NAMES | awk -v c="$(anim_now)" -v d="$1" '{ n[NR] = $0; if ($0 == c) i = NR } END { if (!i) i = 1; print n[d == "next" ? i % NR + 1 : (i + NR - 2) % NR + 1] }') ;;
        theme) own_follow DIALOG_ANIMATION || return 1; dialog_look; own_said DIALOG_ANIMATION; return 0 ;;
        own) anim_folder own '' >/dev/null || { echo "the theme has no opening and closing of its own -- spark-shell theme reel open|close FILE"; return 1; }; _an=own ;;
        *) case " none $ANIMATION_NAMES " in *" $1 "*) _an=$1 ;; *) echo "$(tl 'animation takes none, %s, next, back or theme' "$(printf '%s' "$ANIMATION_NAMES" | sed 's/ /, /g')")"; return 1 ;; esac ;;
    esac
    own_keep DIALOG_ANIMATION DIALOG_ANIMATION "$_an" || return 1; DIALOG_ANIMATION=$_an; export DIALOG_ANIMATION   # yours now: a theme leaves it (#a5-cascade)
    dialog_look   # a home that is open, in another window, closes with it
    if [ "$_an" = none ]; then echo "$(tl 'animation none %s the dialog opens and closes with no motion' "$PANEL_SEP")"; else echo "$(tl "animation %s %s from the dialog's next opening" "$_an" "$PANEL_SEP")"; fi
}
theme_family() {   # theme_family [stone|star|banner]
    [ -n "${1:-}" ] || { echo "$(tl 'icon set %s %s stone, star or banner' "$GLYPH_FAMILY" "$PANEL_SEP")"; return; }
    [ $# -eq 1 ] || refuse_in theme "family takes one word: stone, star or banner"
    family_step "$1" || exit 1
}
family_step() {   # family_step stone|star|banner|theme -> the receipt; 1 when refused
    case " $GLYPH_FAMILIES theme " in *" $1 "*) ;; *) echo "$(tl 'family takes stone, star or banner')"; return 1 ;; esac
    if [ "$1" = theme ]; then own_follow GLYPH_FAMILY || return 1   # the theme's icon set again
    else
        ! config_is GLYPH_FAMILY "$1" || { echo "$(tl 'the icon set is %s already' "$1")"; return 1; }
        own_keep GLYPH_FAMILY GLYPH_FAMILY "$1" || return 1; GLYPH_FAMILY=$1; export GLYPH_FAMILY   # yours now: a theme leaves it
    fi
    bar_redraw; ! wm_session || bar_ws_names
    dialog_look   # a home that is open takes the family too
    if [ "$1" = theme ]; then own_said GLYPH_FAMILY; else echo "$(tl 'icon set %s' "$1")"; fi
}
theme_saver() {   # theme_saver [NAME] -- what the idle screen shows behind its clock: the savers that run here, the one in use checked
    if [ -z "${1:-}" ]; then
        for _x in $(saver_list); do if [ "$_x" = "$DISPLAY_SAVER" ]; then echo "$PANEL_TICK $_x"; else echo "  $_x"; fi; done; return 0
    fi
    [ $# -eq 1 ] || refuse_in theme "saver takes one name: $(saver_list | sed 's/ /, /g')"
    _p=$(saver_problem "$1"); [ -z "$_p" ] || refuse_in theme "$_p"
    saver_step "$1" || exit 1   # the idle window reads it at start: nothing to restart
}
verb_moved() { printf '%s\n' "$(tl 'spark-shell %s is spark-shell %s now; the old words go in a later update' "$1" "$2")" >&2; }   # verb_moved OLD NEW -- a verb that moved (v0.193) still answers, and says where it went
# the loop cache; a player of yours is never stopped
MOTION_DIR=${XDG_CACHE_HOME:-$HOME/.cache}/spark-shell/motion
motion_names() { for _ms in "$REPO"/lib/motion_*.py; do [ -f "$_ms" ] || continue; _ms=${_ms##*/motion_}; printf '%s\n' "${_ms%.py}"; done; printf '%s\n' $WALL_SCENES; }   # -> the moving wallpapers, one a line
motion_has() { wall_scene "$1" || { wall_shipped "$1" && [ -f "$REPO/lib/motion_$1.py" ]; } || art_moves "$1" || { wall_video "$1" && [ -f "$1" ]; }; }   # motion_has WALLPAPER -> 0 when it moves
motion_missing() {   # -> the missing tools, or nothing
    _mm=''
    command -v mpv >/dev/null 2>&1 || _mm="$_mm mpv"
    if wall_scene "${WALLPAPER:-}"; then scene_ready || _mm="$_mm numpy"
    elif art_moves "${WALLPAPER:-}" || wall_video "${WALLPAPER:-}"; then :   # a loop of the theme's own or a video of yours: nothing to make
    else for _mt in python3 rsvg-convert; do command -v "$_mt" >/dev/null 2>&1 || _mm="$_mm $_mt"; done; fi
    wallpaper_cmd >/dev/null || _mm="$_mm spark-wallpaper"
    printf '%s' "${_mm# }"
}
motion_why() {   # -> why it cannot play, or nothing (after pm_detect)
    [ "$OS" != Darwin ] || { echo "$(tl "the moving wallpaper is the Linux desktop's: macOS has its own")"; return; }
    [ "$DESKTOP" = sway ] || { echo "$(tl "the moving wallpaper is the desktop's: spark-shell on desktop first")"; return; }
    _mw=$(motion_missing); [ -n "$_mw" ] || return 0
    echo "$(tl 'the moving wallpaper needs %s: spark-shell on desktop installs it' "$_mw")"
}
motion_want() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-motion.want"; }   # -> the loop's words file
motion_ours() {   # -> pids of players on our loops
    if command -v pgrep >/dev/null 2>&1; then { pgrep -u "$(id -u)" -f "spark-wallpaper .*$MOTION_DIR/"; pgrep -u "$(id -u)" -f "mpvpaper .*$MOTION_DIR/"; } 2>/dev/null || :; return 0; fi
    # no pgrep (a bare container): /proc
    _muid=$(id -u)
    grep -l -s -F "$MOTION_DIR/" /proc/[0-9]*/cmdline 2>/dev/null | while IFS= read -r _mc; do
        _mpid=${_mc#/proc/}; _mpid=${_mpid%/cmdline}
        { tr '\0' ' ' < "$_mc"; } 2>/dev/null | grep -Eq '(^|/)(spark-wallpaper|mpvpaper) -' || continue   # gone meanwhile: no file
        [ "$(awk '/^Uid:/ { print $2; exit }' "/proc/$_mpid/status" 2>/dev/null)" != "$_muid" ] || echo "$_mpid"
    done || :
}
motion_stop() {
    rm -f "$(motion_want)" "$(motion_want).put-off"
    for _mp in $(motion_ours); do kill "$_mp" 2>/dev/null || :; done
}
motion_play() {   # motion_play ARGS... -- in its own session; the loops that played go once the new ones draw over them
    _mpc=$(wallpaper_cmd) || return 0
    _mpo=$(motion_ours)
    apart "$_mpc" "$@" </dev/null >/dev/null 2>&1 &
    [ -z "$_mpo" ] || ( sleep 0.8; for _mp in $_mpo; do kill "$_mp" 2>/dev/null || :; done ) </dev/null >/dev/null 2>&1 3>&- 4<&- &   # ended first, they left the still between the two loops
}
motion_jobs() { _mjn=$(getconf _NPROCESSORS_ONLN 2>/dev/null) || _mjn=2; case $_mjn in ''|*[!0-9]*) _mjn=2 ;; esac; [ "$_mjn" -gt 1 ] && echo $((_mjn / 2)) || echo 1; }   # -> half the cores: a loop made with all of them starved the dialog (a page that did not come in time, v0.174.1)
motion_low() { if command -v ionice >/dev/null 2>&1; then nice -n 19 ionice -c 3 "$@"; else nice -n 19 "$@"; fi; }   # motion_low CMD... -- CMD at the lowest priority: the desktop first
motion_make() {   # motion_make DRAWING SEDFILE OUT -- SEDFILE empty: as drawn
    _md=$(mktemp -d "${TMPDIR:-/tmp}/spark-shell-motion.XXXXXX") || return 1
    if python3 -I "$REPO/lib/motion_$1.py" "$_md" >/dev/null 2>&1 && [ -f "$_md/f0000.svg" ] \
        && printf '%s\n' "$_md"/f*.svg | motion_low xargs -P "$(motion_jobs)" -n 32 sh -c 's=$1; shift; for f; do if [ -s "$s" ]; then sed -f "$s" "$f"; else cat "$f"; fi | rsvg-convert -o "${f%.svg}.png" || exit 1; done' _ "$2" \
        && motion_low mpv --no-config --really-quiet "mf://$_md/f*.png" --mf-fps=30 --vf=format=yuv420p --ovc=libx264 --ovcopts=crf=20,preset=medium --of=mp4 --o="$3.part" </dev/null >/dev/null 2>&1 \
        && [ -s "$3.part" ] && mv "$3.part" "$3"; then _mk=0; else _mk=1; rm -f "$3.part"; fi
    rm -rf "${_md:?}"
    return "$_mk"
}
scene_info() {   # scene_info SCENE WxH -> info JSON, cached
    _sik=$MOTION_DIR/info-$1-$2-$(cksum < "$SCENE_MAKE" | cut -d' ' -f1).json
    [ -s "$_sik" ] || { mkdir -p "$MOTION_DIR" && python3 -I "$SCENE_MAKE" --info --scene "$1" --size "$2" > "$_sik.new" 2>/dev/null && mv "$_sik.new" "$_sik"; } || { rm -f "$_sik.new"; return 1; }
    cat "$_sik"
}
scene_loop_size() {   # scene_loop_size SCENE WxH -> a pixel scene's grid, else WxH made even
    _sls=$(scene_info "$1" "$2" | jq -r 'if .kind == "pixel" and .grid != null then (.grid | if type == "array" then "\(.[0])x\(.[1])" else tostring end) else empty end' 2>/dev/null) || return 1
    [ -n "$_sls" ] || { _slw=${2%x*}; _slh=${2#*x}; _sls="$((_slw - _slw % 2))x$((_slh - _slh % 2))"; }
    printf '%s' "$_sls"
}
motion_make_scene() {   # motion_make_scene SCENE PALETTE_FILE WxH OUT [VIEW] -- a pixel scene lossless 4:4:4; VIEW 2 its second landscape
    _msf=$(scene_info "$1" "$3" | jq -r '.fps // empty' 2>/dev/null); [ -n "$_msf" ] || return 1
    if [ "$(scene_info "$1" "$3" | jq -r '.kind // empty' 2>/dev/null)" = pixel ]; then _msv='--vf=format=yuv444p --ovcopts=crf=0,preset=medium'; else _msv='--vf=format=yuv420p --ovcopts=crf=18,preset=medium'; fi
    _msd=$(mktemp -d "${TMPDIR:-/tmp}/spark-shell-motion.XXXXXX") || return 1
    # shellcheck disable=SC2086   # the encoder's words, split on purpose
    { motion_low python3 -I "$SCENE_MAKE" --raw --scene "$1" --size "$3" --view "${5:-1}" --jobs "$(motion_jobs)" "$2" 2>/dev/null || : > "$_msd/failed"; } \
        | motion_low mpv --no-config --really-quiet --demuxer=rawvideo --demuxer-rawvideo-w="${3%x*}" --demuxer-rawvideo-h="${3#*x}" --demuxer-rawvideo-mp-format=rgb24 --demuxer-rawvideo-fps="$_msf" - $_msv --ovc=libx264 --of=mp4 --o="$4.part" >/dev/null 2>&1 || : > "$_msd/failed"
    if [ ! -e "$_msd/failed" ] && [ -s "$4.part" ]; then mv "$4.part" "$4"; _mk=0; else rm -f "$4.part"; _mk=1; fi
    rm -rf "${_msd:?}"
    return "$_mk"
}
motion_screens() {   # -> NAME<tab>WxH per screen on, in pixels
    wm_outputs | jq -r '.[] | select(.active) | [.name, (((.rect.width * (.scale // 1)) | floor | tostring) + "x" + ((.rect.height * (.scale // 1)) | floor | tostring))] | @tsv' 2>/dev/null || :
}
MOTION_NOW=''   # from motion_follow: playing, making or nothing
motion_follow() {   # the look's loops playing or made; else ours stopped. While it decides, a raise it started waits for the loops it wants
    _mfd=$(motion_want).deciding; mkdir -p "${_mfd%/*}" 2>/dev/null && : > "$_mfd" 2>/dev/null || :
    _mfr=0; motion_follow_now || _mfr=$?
    rm -f "$_mfd"; return "$_mfr"
}
motion_follow_now() {
    MOTION_NOW=''
    [ "$OS" != Darwin ] && wm_up || return 0
    # moving or still alone (MOTION_STILLS_KEPT): each screen keeps the still it shows. Drawn again, each started the background
    # drawer anew with no cover over it, a black frame on a turned or a second screen at each switch (v0.174.1)
    if [ -n "${MOTION_STILLS_KEPT:-}" ] && art_plan_same; then _asl=''; else art_screens_follow; fi
    if [ "${WALLPAPER_MOTION:-off}" != on ] || ! motion_has "${WALLPAPER:-}" || [ -n "$(motion_missing)" ]; then motion_stop; return 0; fi
    if [ -z "$_asl" ]; then   # no screen of its own still to draw, which raises them: a reload or a look starts the drawer all the same
        ( TMP=$(mktemp -d "${TMPDIR:-/tmp}/spark-shell-motion.XXXXXX") || exit 0; trap 'rm -rf "$TMP"' EXIT; sleep 0.5; motion_raise ) </dev/null >/dev/null 2>&1 3>&- 4<&- &   # its own scratch, as art_screens_follow's; after a look's own output * (0.25 s)
    fi
    _mj=$(mktemp -d "${TMPDIR:-/tmp}/spark-shell-motion.XXXXXX") || return 0
    mkdir -p "$MOTION_DIR"
    if wall_video "$WALLPAPER"; then   # a video of yours, linked into the cache as a theme's loop is: on every screen, as a picture of yours is
        _mll=$MOTION_DIR/given-$(printf '%s' "$WALLPAPER" | cksum | cut -d' ' -f1).mp4
        ln -sf "$WALLPAPER" "$_mll" && printf '%s\tgiven\t*\n' "$_mll" > "$_mj/plan" && printf -- '--all\n%s\n' "$_mll" > "$_mj/args" || { rm -rf "${_mj:?}"; motion_stop; return 0; }
    elif _mlp=$(art_loops); then   # the theme's own loops, linked into the cache so they are ours to stop: a loop a screen, none to make
        printf '%s\n' "$_mlp" | while IFS="$TAB" read -r _mls _mln; do
            _mll=$MOTION_DIR/given-$(printf '%s' "$_mls" | cksum | cut -d' ' -f1).mp4
            ln -sf "$_mls" "$_mll" && printf '%s\tgiven\t%s\n' "$_mll" "$_mln"
        done > "$_mj/plan"
        awk -F '\t' '{ print "--screen"; print $3 "=" $1 }' "$_mj/plan" > "$_mj/args"
    elif art_moves "$WALLPAPER"; then   # a theme whose loops are on pictures no screen shows now (The Late Edition on one or two screens): the stills
        rm -rf "${_mj:?}"; motion_stop; MOTION_NOW=elsewhere; return 0
    elif wall_scene "$WALLPAPER"; then   # the plan: LOOP<tab>SIZE<tab>SCREEN a line
        _mpf=$(palette_file "${THEME:-}" 2>/dev/null) || { rm -rf "${_mj:?}"; motion_stop; return 0; }   # no palette: the still alone
        cp "$_mpf" "$_mj/palette.env"
        _msum=$(cat "$SCENE_MAKE" "$_mpf" | cksum | cut -d' ' -f1)
        art_screens | while IFS="$TAB" read -r _mn _ _ _ _ms _ _ _msm; do   # a loop a screen at its size, the second landscape its own view
            _msz=$(scene_loop_size "$WALLPAPER" "$_ms") || continue
            _mv=''; [ "$_msm" != scene2 ] || _mv=-2
            printf '%s\t%s\t%s\n' "$MOTION_DIR/$WALLPAPER-$_msum-$_msz$_mv.mp4" "$_msz$_mv" "$_mn"
        done > "$_mj/plan"
        [ -s "$_mj/plan" ] || { rm -rf "${_mj:?}"; motion_stop; return 0; }
        _mscale=smooth; [ "$(scene_info "$WALLPAPER" "$(motion_screens | awk -F '\t' 'NR == 1 { print $2 }')" | jq -r '.kind // empty' 2>/dev/null)" != pixel ] || _mscale=nearest
        { printf -- '--scale\n%s\n' "$_mscale"; awk -F '\t' '{ print "--screen"; print $3 "=" $1 }' "$_mj/plan"; } > "$_mj/args"
    else   # a drawing: one loop, every screen
        : > "$_mj/palette.sed"   # empty: the frames as drawn
        if [ -n "${THEME:-}" ] && [ "$THEME" != none ] && ! wall_own "$WALLPAPER" && _mpf=$(palette_file "$THEME"); then wall_recolor_sed "$REPO/gallery/wallpaper/$WALLPAPER.svg" "$_mpf" > "$_mj/palette.sed"; fi
        _msum=$(cat "$REPO/lib/motion_$WALLPAPER.py" "$_mj/palette.sed" | cksum | cut -d' ' -f1)
        printf '%s\tdrawing\t*\n' "$MOTION_DIR/$WALLPAPER-$_msum.mp4" > "$_mj/plan"
        # the loop is the drawing's first landscape: a screen with a view of its own (a portrait, a second landscape) keeps that still
        art_screens | awk -F '\t' '$8 == "drawn" || $8 == "drawing2" { own = 1; next } { keep[++n] = $1 } END { if (!own) exit 1; for (i = 1; i <= n; i++) print keep[i] }' > "$_mj/screens" \
            && { while IFS= read -r _mn; do printf -- '--screen\n%s=%s\n' "$_mn" "$MOTION_DIR/$WALLPAPER-$_msum.mp4"; done < "$_mj/screens"; } > "$_mj/args" \
            || printf -- '--all\n%s\n' "$MOTION_DIR/$WALLPAPER-$_msum.mp4" > "$_mj/args"
    fi
    if cmp -s "$_mj/args" "$(motion_want)" && [ -n "$(motion_ours)" ]; then rm -rf "${_mj:?}"; MOTION_NOW=playing; return 0; fi   # playing already
    mkdir -p "$(dirname "$(motion_want)")" && cp "$_mj/args" "$(motion_want)"
    if awk -F '\t' '{ print $1 }' "$_mj/plan" | while IFS= read -r _mf; do [ -f "$_mf" ] || exit 1; done; then
        # a look's wallpaper or a screen's still drawn anew covers a player started now: motion_raise starts it once drawn. The
        # old loops go now: kept, they showed through each time sway swapped its drawer (it ends the old before the new draws)
        if [ -z "$_asl" ] && [ "${WALL_BG:-}" = "$(wall_shown)" ]; then rm -f "$(motion_want).put-off"; motion_play_want
        else : > "$(motion_want).put-off"; for _mp in $(motion_ours); do kill "$_mp" 2>/dev/null || :; done; fi
        rm -rf "${_mj:?}"; MOTION_NOW=playing; return 0
    fi
    MOTION_NOW=making; rm -f "$(motion_want).put-off"   # the maker plays it
    [ ! -f "$MOTION_DIR/making" ] || ! pid_running "$(cat "$MOTION_DIR/making" 2>/dev/null)" || { rm -rf "${_mj:?}"; return 0; }   # the maker plays the newest want
    for _mp in $(motion_ours); do kill "$_mp" 2>/dev/null || :; done   # the old look's loops
    ( trap '' HUP; sh -c 'echo "$PPID"' > "$MOTION_DIR/making"
      _mok=1
      while IFS="$TAB" read -r _mf _msz _mn; do
          [ ! -f "$_mf" ] || continue
          if [ "$_msz" = drawing ]; then motion_make "$WALLPAPER" "$_mj/palette.sed" "$_mf" || _mok=0
          else motion_make_scene "$WALLPAPER" "$_mj/palette.env" "${_msz%-2}" "$_mf" "$(case $_msz in *-2) echo 2 ;; *) echo 1 ;; esac)" || _mok=0; fi
      done < "$_mj/plan"
      if [ "$_mok" = 1 ] && cmp -s "$_mj/args" "$(motion_want)"; then
          motion_play_want
          for _mo in "$MOTION_DIR/$WALLPAPER"-*.mp4; do grep -qF "$_mo" "$_mj/plan" || rm -f "$_mo"; done   # loops of another palette or size
      fi
      rm -f "$MOTION_DIR/making"; rm -rf "${_mj:?}" ) </dev/null >/dev/null 2>&1 3>&- 4<&- &
}
motion_raise() {   # our loops on top once the background drawer started anew (a look's wallpaper, a screen's still, a reload) has drawn: it covers a player started before, which pauses; one put off until then starts
    _mrh=$(getconf CLK_TCK 2>/dev/null) || _mrh=100
    _mrd=0; while [ -e "$(motion_want).deciding" ] && [ "$_mrd" -lt 20 ]; do sleep 0.1; _mrd=$((_mrd + 1)); done   # the loops wanted, once motion_follow has said them
    _mrp=''; [ ! -e "$(motion_want).put-off" ] || _mrp=1   # motion_follow put the start off until the drawer drew
    if _mrb=$(wm_background_pid) && _mrt=$(proc_ticks "$_mrb"); then
        if [ $(($(LC_ALL=C awk -v h="$_mrh" '{ printf "%d", $1 * h }' /proc/uptime) - _mrt)) -lt $((3 * _mrh)) ]; then
            wm_background_drawn "$_mrb" || :   # as soon as it drew: it waited 3 s, the most it takes, and the loop showed the still that long
            _mrt=$(LC_ALL=C awk -v h="$_mrh" '{ printf "%d", $1 * h }' /proc/uptime)
        else _mrt=$((_mrt + 3 * _mrh)); fi
    elif [ -z "$_mrp" ]; then return 0
    fi
    if [ -n "$_mrp" ]; then   # the loops wanted now, over whatever plays; never over a loop still being made, which the maker plays
        rm -f "$(motion_want).put-off"
        [ -f "$MOTION_DIR/making" ] && pid_running "$(cat "$MOTION_DIR/making" 2>/dev/null)" || motion_play_want
        return 0
    fi
    for _mp in $(motion_ours); do
        [ "$(proc_ticks "$_mp" || echo 0)" -lt "$_mrt" ] || continue   # a player that started before the drawer drew
        motion_play_want; return 0
    done
}
proc_ticks() { _ptk=$(sed 's/.*) //' "/proc/${1:-none}/stat" 2>/dev/null | awk '{ print $20 }') && [ -n "$_ptk" ] && printf '%s' "$_ptk"; }   # proc_ticks PID -> when it started, in clock ticks since boot; false for one gone (an empty answer broke a sum: theme ended in status 2)
motion_play_want() {
    [ -f "$(motion_want)" ] || return 0
    set --; while IFS= read -r _ma; do set -- "$@" "$_ma"; done < "$(motion_want)"
    motion_play "$@"
}
motion_row() {   # only when on
    [ "${WALLPAPER_MOTION:-off}" = on ] || return 0
    _mw=$(motion_why); if [ -z "$_mw" ]; then ok motion "the moving wallpaper is on: $(motion_names | grep -c '') wallpapers move"; else skip motion "$_mw"; fi
}
theme_motion() {   # theme_motion [on|off] -- the moving wallpaper
    [ -n "${1:-}" ] || { echo "$(tl 'moving wallpaper %s %s on or off; %s wallpapers move' "$WALLPAPER_MOTION" "$PANEL_SEP" "$(motion_names | grep -c '')")"; return; }
    [ $# -eq 1 ] || refuse_in theme "motion takes one word: on or off"
    motion_step "$1" || exit 1
}
motion_step() {   # motion_step on|off -> the receipt; 1 when refused
    case $1 in on|off) ;; *) echo "$(tl 'motion takes on or off')"; return 1 ;; esac
    ! config_is WALLPAPER_MOTION "$1" || { echo "$(tl 'the moving wallpaper is %s already' "$1")"; return 1; }
    if [ "$1" = on ]; then [ -n "${PM:-}" ] || pm_detect; _mw=$(motion_why); [ -z "$_mw" ] || { echo "$_mw"; return 1; }; fi
    config_set WALLPAPER_MOTION "$1" >/dev/null; WALLPAPER_MOTION=$1; export WALLPAPER_MOTION
    MOTION_STILLS_KEPT=1 motion_follow
    if [ "$1" = off ]; then echo "$(tl 'moving wallpaper off')"
    elif motion_has "$WALLPAPER"; then case $MOTION_NOW in making) echo "$(tl 'moving wallpaper on %s %s moves once its loop is made' "$PANEL_SEP" "$WALLPAPER")" ;; playing) echo "$(tl 'moving wallpaper on %s %s moves' "$PANEL_SEP" "$WALLPAPER")" ;; elsewhere) echo "$(tl 'moving wallpaper on %s no picture on a screen now has a loop' "$PANEL_SEP")" ;; *) echo "$(tl 'moving wallpaper on %s %s moves on the desktop' "$PANEL_SEP" "$WALLPAPER")" ;; esac
    else echo "$(tl 'moving wallpaper on %s %s is still; %s wallpapers move' "$PANEL_SEP" "$WALLPAPER" "$(motion_names | grep -c '')")"; fi
}
theme_transparency() {   # theme_transparency [N|more|less] -- 0 to 50, steps of 10
    _st=$(transparency_of "$ALPHA")
    [ -n "${1:-}" ] || { if [ "$_st" -eq 0 ]; then echo "$(tl 'transparency off')"; else echo "transparency $_st%"; fi; return; }
    case ${1%\%} in more|less|theme) ;; [0-9]|[1-4][0-9]|50) ;; *) refuse_in theme "transparency takes a percent, 0 to 50, or more or less" ;; esac
    alpha_step "${1%\%}" || exit 1
}
alpha_step() {   # alpha_step N|more|less|theme -> the receipt; 1 when refused
    if [ "$1" = theme ]; then own_follow ALPHA || return 1; look_apply "transparency is the theme's" || return 1; own_said ALPHA; return 0; fi   # the theme's transparency again
    case $1 in
        more) _d=-0.1 ;; less) _d=0.1 ;;
        *) _d=$(LC_ALL=C awk -v n="$1" 'BEGIN { printf "%.2f", 1 - n / 100 }'); _d=$(LC_ALL=C awk -v a="$ALPHA" -v v="$_d" 'BEGIN { printf "%.2f", v - a }') ;;
    esac
    _new=$(LC_ALL=C awk -v a="$ALPHA" -v d="$_d" 'BEGIN { v = a + d; if (v > 1) v = 1; if (v < 0.5) v = 0.5; s = sprintf("%.2f", v); sub(/0$/, "", s); print s }')
    ! config_is ALPHA "$_new" || { if [ "$1" = less ]; then echo "$(tl 'transparency is off already')"; elif [ "$1" = more ]; then echo "$(tl 'transparency stops at 50%')"; else echo "$(tl 'transparency is %s%% already' "$(transparency_of "$ALPHA")")"; fi; return 1; }
    own_keep ALPHA ALPHA "$_new" || return 1; ALPHA=$_new; export ALPHA; look_apply "transparency is $(transparency_of "$_new")%" || return 1   # yours now: a theme leaves it
    _st=$(transparency_of "$_new"); if [ "$_st" -eq 0 ]; then echo "$(tl 'transparency off')"; else echo "$(tl 'transparency at %s%%' "$_st")"; fi
}
look_small() {   # look_small PICTURE -> a small PNG, or the PNG itself
    if pic_small "$1" "$TMP/small.png"; then printf '%s' "$TMP/small.png"; return 0; fi
    case $(printf '%s' "${1##*.}" | tr 'A-Z' 'a-z') in png) printf '%s' "$1"; return 0 ;; esac
    [ -z "$(svg_tool)" ] || { echo "$(tl '%s could not be read' "${1##*/}")"; return 1; }
    echo "$(tl 'a picture is read through rsvg-convert (the %s package), which is not installed; a PNG is read without it' "$(svg_pkg)")"; return 1
}
# the picks are checked against the tool schema's lists
look_pick_ok() {   # look_pick_ok KIND VALUE -> 0 when listed or empty
    case $1:$2 in
        *:) return 0 ;;
        face:*) case " $FONT_FACES " in *" $2 "*) return 0 ;; esac ;;
        family:*) case " $GLYPH_FAMILIES " in *" $2 "*) return 0 ;; esac ;;
        animation:*) case " $ANIMATION_NAMES " in *" $2 "*) return 0 ;; esac ;;
        drawing:*) for _e in $WALL_SHIPPED; do [ "${_e%%:*}" != "$2" ] || return 0; done ;;
    esac
    return 1
}
look_pick_list() {   # look_pick_list KIND -> the list as a|b|c
    case $1 in face) _lpl=$FONT_FACES ;; family) _lpl=$GLYPH_FAMILIES ;; animation) _lpl=$ANIMATION_NAMES ;; drawing) _lpl=''; for _e in $WALL_SHIPPED; do _lpl="$_lpl ${_e%%:*}"; done ;; *) _lpl='' ;; esac
    _lpo=''; for _e in $_lpl; do _lpo="$_lpo|$_e"; done; printf '%s' "${_lpo#|}"
}
look_pick_why() { echo "$(tl '%s takes %s' "$1" "$(look_pick_list "$1" | sed 's/|/, /g; s/, \([a-z]*\)$/ or \1/')")"; }   # look_pick_why KIND -> "face takes neon, argon,... or krypton"
look_picks() {   # look_picks 'WORDS [KIND=V]...' -> _lpr the words, _lp_KIND each pick
    _lpr=$1; _lp_face=''; _lp_family=''; _lp_animation=''; _lp_drawing=''
    while :; do
        _lpw=${_lpr##* }; [ "$_lpw" != "$_lpr" ] || break
        case $_lpw in face=*|family=*|animation=*|drawing=*) ;; *) break ;; esac
        _lpk=${_lpw%%=*}; _lpv=${_lpw#*=}
        look_pick_ok "$_lpk" "$_lpv" || { look_pick_why "$_lpk"; return 1; }
        eval "_lp_$_lpk=\$_lpv"
        _lpr=${_lpr% *}
    done
}
anim_for_colors() {   # anim_for_colors PALETTE_FILE -> a piece by hue and ground
    awk -F= '{ v[$1] = $2; gsub(/["\r]/, "", v[$1]) }
        function hx(s, i) { return (index("0123456789abcdef", substr(s, i, 1)) - 1) * 16 + index("0123456789abcdef", substr(s, i + 1, 1)) - 1 }
        END { a = tolower(v["THEME_ACCENT"]); b = tolower(v["THEME_BG"]); sub(/^#/, "", a); sub(/^#/, "", b)
            dark = (hx(b, 1) * 299 + hx(b, 3) * 587 + hx(b, 5) * 114) / 1000 < 128
            r = hx(a, 1) / 255; g = hx(a, 3) / 255; bl = hx(a, 5) / 255
            mx = r; if (g > mx) mx = g; if (bl > mx) mx = bl; mn = r; if (g < mn) mn = g; if (bl < mn) mn = bl
            if (mx - mn < 0.12) { print (dark ? "moon" : "flight"); exit }
            if (mx == r) h = 60 * (g - bl) / (mx - mn); else if (mx == g) h = 60 * (2 + (bl - r) / (mx - mn)); else h = 60 * (4 + (r - g) / (mx - mn))
            if (h < 0) h += 360
            if (h < 40 || h >= 330) print (dark ? "embers" : "sun"); else if (h < 70) print "sun"; else if (h < 160) print "ripple"
            else if (h < 200) print "tide"; else if (h < 260) print (dark ? "moon" : "tide"); else print (dark ? "moon" : "flight") }' "$1"
}
look_picked() {   # look_picked PALETTE_FILE FACE FAMILY ANIMATION -> the rest of look.env
    _lpf=${2:-$(face_word "${FONT%%:*}")} || _lpf=''
    [ -z "$_lpf" ] || printf 'FACE=%s\n' "$_lpf"
    _lps=$(look_font_size); case $_lps in [6-9]|[1-3][0-9]|40) printf 'TEXT_SIZE=%s\n' "$_lps" ;; esac
    printf 'ALPHA=%s\nPOINTER=%s\nANIMATION=%s\nGLYPH_FAMILY=%s\n' "$ALPHA" "${POINTER:-}" "${4:-$(anim_for_colors "$1")}" "${3:-$GLYPH_FAMILY}"
}
theme_picture() {   # theme_picture PATH [face=F] [family=G] [animation=N]
    [ -n "${1:-}" ] || refuse_in theme "picture takes a picture's path"
    _lpy=$(look_picks "$*") || refuse_in theme "$_lpy"
    look_picks "$*"; set -- "$_lpr"
    _pp=$(wall_picture_ok "$1" picture) || refuse_in theme "${_pp#wallpaper: }"
    command -v python3 >/dev/null 2>&1 || refuse_in theme "python3 is not installed, and it reads the picture's colors"
    _small=$(look_small "$_pp") || refuse_in theme "$_small"
    name=$(look_free "$(basename "${_pp%.*}")"); _d=$LOOKS_DIR/$name
    dir_stage "$_d" || refuse_in theme "the look could not be made$(store_said)"
    write_whole "$_dsn/palette.env" python3 -I "$REPO/lib/look.py" palette "$_small" || { dir_unstage "$_d"; refuse_in theme "the picture's colors could not be read: $(head -1 "$TMP/store.why")"; }
    { cp "$_pp" "$_dsn/${_pp##*/}" 2>"$TMP/store.why" && write_whole "$_dsn/look.env" printf '%s\n' "FORMAT=$LOOK_FORMAT${NL}PALETTE=picture${NL}PICTURE=${_pp##*/}${NL}WALLPAPER=picture" "$(look_picked "$_dsn/palette.env" "$_lp_face" "$_lp_family" "$_lp_animation")" && dir_swap "$_d"; } \
        || { dir_unstage "$_d"; refuse_in theme "the look could not be made$(store_said)"; }
    echo "a theme from ${_pp##*/}: $name -- spark-shell theme save NAME keeps it, theme back returns"
    theme_apply "$name"
}
theme_from_words() {   # theme_from_words WORDS
    spark=$(spark_bin); [ -n "$spark" ] || refuse_in theme "spark is not installed -- spark reads the words (github.com/forgewright-ai/spark)"
    command -v python3 >/dev/null 2>&1 || refuse_in theme "python3 is not installed, and it makes the palette"
    [ "$OS" = Darwin ] || pm_detect; theme_load; SND=''
    printf 'theme> %s\n' "$1"
    PANEL_WORDS=$1
    WANT_ONLY=theme_words want_steps "$1" || :
    want_run
}
WORDS_TAKE='theme: words take a hue, then accent, warmth, contrast and light'
theme_words_step() {   # theme_words_step 'HUE accent=A warmth=W contrast=C light=L [face=F] [family=G] [animation=N] [drawing=D] [name=SLUG]' -> the receipt
    case $1 in *[!a-z0-9=\ -]*|'') echo "$WORDS_TAKE"; return 1 ;; esac   # nothing the case below reads as a pattern
    _wh=''; _wa=''; _ww=''; _wc=''; _wl=''; _wn=''; _lp_face=''; _lp_family=''; _lp_animation=''; _lp_drawing=''
    for _w in $1; do
        case $_w in
            accent=*) _wa=${_w#*=} ;; warmth=*) _ww=${_w#*=} ;; contrast=*) _wc=${_w#*=} ;; light=*) _wl=${_w#*=} ;; name=*) _wn=${_w#*=} ;;
            face=*|family=*|animation=*|drawing=*) _lpk=${_w%%=*}; _lpv=${_w#*=}; look_pick_ok "$_lpk" "$_lpv" || { look_pick_why "$_lpk"; return 1; }; eval "_lp_$_lpk=\$_lpv" ;;
            *=*) echo "$WORDS_TAKE"; return 1 ;;
            *) [ -z "$_wh" ] || { echo "$WORDS_TAKE"; return 1; }; _wh=$_w ;;
        esac
    done
    theme_words_apply "$_wh" "$_wa" "$_ww" "$_wc" "$_wl" "$_wn" "${PANEL_WORDS:-}" "$_lp_face" "$_lp_family" "$_lp_animation" "$_lp_drawing"
}
theme_words_apply() {   # theme_words_apply HUE ACCENT WARMTH CONTRAST LIGHT [NAME] [WORDS] [FACE] [FAMILY] [ANIMATION] [DRAWING] -> the receipt
    command -v python3 >/dev/null 2>&1 || { echo "python3 is not installed, and it makes the palette"; return 1; }
    if [ -n "${6:-}" ]; then _words=$(printf '%s' "$6" | tr '-' ' ')
    elif [ -n "${7:-}" ]; then _words=$7
    else _words="$1$([ "$2" = same ] || printf ' and %s' "$2"), $5"; fi
    name=$(look_free "$_words"); _d=$LOOKS_DIR/$name
    dir_stage "$_d" || { echo "$(tl 'the look could not be made%s' "$(store_said)")"; return 1; }
    write_whole "$_dsn/palette.env" python3 -I "$REPO/lib/look.py" words --hue "$1" --accent "$2" --warmth "$3" --contrast "$4" --light "$5" || { echo "$(tl 'no palette from those words: %s' "$(head -1 "$TMP/store.why")")"; dir_unstage "$_d"; return 1; }
    _lw=$WALLPAPER; [ -z "${11:-}" ] || [ "$OS" = Darwin ] || [ "$DESKTOP" != sway ] || wall_yours || _lw=${11}   # the drawing, unless yours is a picture
    { write_whole "$_dsn/look.env" printf '%s\n' "FORMAT=$LOOK_FORMAT${NL}PALETTE=words${NL}WORDS=$(printf '%s' "$_words" | tr -cd 'A-Za-z0-9 ,.-' | cut -c1-80)${NL}WALLPAPER=$_lw" "$(look_picked "$_dsn/palette.env" "${8:-}" "${9:-}" "${10:-}")" && dir_swap "$_d"; } \
        || { dir_unstage "$_d"; echo "$(tl 'the look could not be made%s' "$(store_said)")"; return 1; }
    _twl=$(theme_apply "$name" 2>&1) || { printf '%s\n' "$_twl" | tail -n 1; return 1; }
    echo "$(tl '%s is on %s spark-shell theme save NAME keeps it, theme back returns' "$(theme_words_of "$name")" "$PANEL_SEP")"
}


check_theme() {
    if [ -z "$THEME" ]; then chk theme ok "na (THEME unset: the palette stays as it is -- spark-shell theme NAME)"; return; fi
    if [ "$THEME" = none ]; then
        if [ -f "$THEME_ENV" ]; then chk theme fail "THEME=none, but theme.env is here" "spark-shell on"
        elif console_linux && palette_mine && { [ -e "$ROOT/$CONSOLE_UNIT" ] || [ -n "$(marked "$ROOT/etc/rc.local" "$PALETTE_MARK")" ]; }; then
            chk theme fail "THEME=none, but a palette is still set at boot" "spark-shell on"
        else chk theme ok "none: the console's and the terminal's default colors"; fi
        return
    fi
    if ! palette_render "$THEME"; then chk theme fail "THEME=$THEME: $PALETTE_WHY" "spark-shell theme list"; return; fi
    cmp -s "$TMP/theme.env" "$THEME_ENV" || { chk theme fail "$THEME: theme.env is not the palette's" "spark-shell on"; return; }
    if [ "$OS" = Darwin ]; then
        if [ "$(cat "$TERMINAL_SEEN" 2>/dev/null)" != "$(cksum < "$THEME_ENV" | cut -d' ' -f1) $(term_font)" ]; then
            chk theme warn "$THEME: Terminal.app's profile is not the palette's yet" "spark-shell on"; return
        fi
        terminal_has || { chk theme warn "$THEME: Terminal.app has no spark-shell profile" "spark-shell on"; return; }
        chk theme ok "$THEME: theme.env and Terminal.app's profile are current"; return
    fi
    if console_linux; then
        { cmp -s "$TMP/console-colors" "$CONSOLE_COLORS" && cmp -s "$TMP/console-colors.rgb" "$CONSOLE_RGB"; } \
            || { chk theme fail "$THEME: console-colors is not the palette's" "spark-shell on"; return; }
        palette_mine || { chk theme ok "$THEME: theme.env and the console's palette are current"; return; }   # another account's palette at boot is not this one's to check
        case $(init_shape) in
            systemd) unit_render
                { cmp -s "$TMP/unit" "$ROOT/$CONSOLE_UNIT" && unit_enabled spark-shell-console.service; } \
                    || { chk theme fail "$THEME: spark-shell-console.service does not set it at boot" "$CONSOLE_AGAIN"; return; } ;;
            runit) [ "$(marked "$ROOT/etc/rc.local" "$PALETTE_MARK")" = "$(palette_line)" ] \
                    || { chk theme fail "$THEME: no line in /etc/rc.local sets it at boot" "$CONSOLE_AGAIN"; return; } ;;
        esac
        if vt_here && [ "$(vt_live)" != "$(head -1 "$CONSOLE_RGB")" ]; then
            chk theme warn "$THEME: the console uses another palette until the next boot" "spark-shell on"; return
        fi
    fi
    chk theme ok "$THEME: theme.env and the console's palette are current"
}

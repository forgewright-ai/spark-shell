# shellcheck extended-analysis=false
# --- the config: the readers of the settings and the theme
# sets: ANIMATION_NAMES ANIM_PAINTED ANIM_PAIRED BAR_OLD_WORDS CONFIG_BAD CONFIG_MEND CONFIG_UNSET GLYPH_FAMILIES KB_RE LOOK_KEYS PATH_REFUSED PATH_SAID SAVER_NAMES SAVER_OWN SHOW_KEYS THEME_KEYS THEME_OWN_KEYS
# reads: BAR_LEVELS BAR_MODULES CONFIG CONFIG_DIR INPUT_KEYS LOOKS_DIR MODE OS PALETTE_DIR PANEL_CACHE REPO STATE_DIR TAB TERM_NAME TMP
GLYPH_FAMILIES='stone star banner'
# load_env FILE [env] -> each KEY=value exported; the file wins over the
# environment (sway's children inherit login's keys), `env` keeps a set key
load_env() {
    [ -f "$1" ] || return 0
    [ -r "$1" ] || { printf '%s\n' "$(tl 'spark-shell: %s cannot be read' "$1")" >&2; return 1; }
    cr=$(printf '\r')
    bad=$(LC_ALL=C grep -anEv '^[[:space:]]*(#|$)|^[A-Z_0-9]+=[^;`$()|&<>]*$' "$1" || true)   # -a: a NUL makes the file binary to grep, its lines unseen
    [ -z "$bad" ] || [ -z "$CONFIG_MEND" ] || [ "$1" != "$CONFIG" ] || bad=$(config_bad_lines "$bad")
    if [ -n "$bad" ]; then
        printf 'spark-shell: %s: refused, these lines are not KEY=value:\n%s\n' "$1" "$bad" >&2
        return 1
    fi
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line%"$cr"}   # a file written on Windows
        case $line in ''|'#'*|' '*|'	'*) continue ;; esac
        key=${line%%=*}
        val=${line#*=}
        case $val in *[';`$()|&<>']*) CONFIG_BAD="$CONFIG_BAD $key"; continue ;; esac   # a look's own, past config_bad_lines: as if it were not there
        case $val in \"*\") val=${val#\"}; val=${val%\"} ;; esac
        tilde='~'
        case $val in "$tilde"|"$tilde/"*) val=$HOME${val#"$tilde"} ;; esac
        [ -n "$val" ] || continue
        if [ "${2:-}" = env ]; then eval "cur=\${$key:-}"; [ -z "$cur" ] || continue; fi
        export "$key=$val"
    done < "$1"
}
# the keys spark-shell exports; a shell or desktop it starts gets them unset
CONFIG_UNSET='-u GALLERY_ONLINE -u THEME_OWN -u BAR_SHOW -u HOME_SHOW -u PAD_SHOW -u HOME_TEXT -u WINPAD_PINS -u PROMPT -u PROMPT_STYLE -u DESKTOP -u FONT -u WALLPAPER -u POINTER -u POINTER_TAP -u POINTER_SCROLL -u POINTER_SPEED -u MOUSE_SPEED -u MOUSE_ACCEL -u MOUSE_SCROLL -u MOUSE_SCROLL_SPEED -u MOUSE_PRIMARY -u TOUCHPAD_SPEED -u TOUCHPAD_TAP -u TOUCHPAD_SCROLL -u TOUCHPAD_SCROLL_SPEED -u TOUCHPAD_CLICK -u TOUCHPAD_TYPING_OFF -u TOUCHPAD_MOUSE_OFF -u KEY_REPEAT_DELAY -u KEY_REPEAT_RATE -u KEY_CAPS -u KEY_COMPOSE -u ALPHA -u THEME -u CONSOLE_FONT -u QUIET_LOGIN -u QUIET_BOOT -u DESKTOP_BAR -u BAR_POSITION -u BAR_TEXT -u BAR_TRAY -u BAR_PINS -u BAR_HIDE -u BAR_ORDER -u BAR_GAUGES -u BAR_OVERFLOW -u BAR_MOTION -u WINDOWS -u LOGIN -u DIALOG_SEMANTIC -u DIALOG_PREVIEWS -u CLIPBOARD_HISTORY -u DIALOG_ATTACH -u DIALOG_ATTACH_TYPES -u DIALOG_MODEL -u DIALOG_TALK -u DIALOG_ANIMATION -u DIALOG_ICONS -u DIALOG_SPACING -u BAR_GLYPHS -u BAR_WORKSPACES -u GLYPH_FAMILY -u WALLPAPER_MOTION -u DISPLAY_IDLE -u DISPLAY_LOCK -u DISPLAY_SAVER -u KEYBOARD -u KEYBOARD_INDEX -u KEYBOARD_BAND -u DO_NOT_DISTURB -u MEMORY_GUARD -u BATTERY_WARNING -u BATTERY_SHUTDOWN -u CLOCK_FORMAT -u WEEK_START -u WINPAD_PLACE -u WINPAD_WIDTH -u WINPAD_SIDE_WIDTH -u WINPAD_BAND -u WINPAD_VIEW -u WINPAD_HEIGHT -u VOICE -u VOICE_ENGINE -u VOICE_PREFIX -u VOICE_SUFFIX -u AI_ACCESS -u LANG_UI'

# short_host -> this machine's short name; on a Mac LocalHostName, by
# scutil's full path (/usr/sbin is not on every PATH; hostname -s moves)
short_host() {
    _host=
    [ "$OS" != Darwin ] || _host=$(/usr/sbin/scutil --get LocalHostName 2>/dev/null || true)
    [ -n "$_host" ] || _host=$(hostname -s 2>/dev/null || uname -n | cut -d. -f1)
    printf '%s' "$_host"
}

# a value no key takes refuses the config, but in a theme's verb (config_mend): there a look's key is its default, said
# once, or the verb that sets the key could never run. It stays in CONFIG_BAD until it is set
# the components' settings a theme gives a default for and the person may make their own (#a5-cascade): THEME_OWN lists
# those that are theirs, and a theme apply writes none of them. TEXT_SIZE stands for the size in FONT, TEXT_FACE for its face
THEME_OWN_KEYS='BAR_SHOW HOME_SHOW PAD_SHOW DIALOG_SPACING DIALOG_ANIMATION TEXT_SIZE TEXT_FACE GLYPH_FAMILY ALPHA'
# one choice on three pages (#a5-cascade, part b): show icons or names. Each new key, the key it replaces, and the old
# value that meant names. The one table: the config's load reads an old key through it, spark-shell on writes the new
# one once (config_renames), THEME_OWN and a saved theme read old names through it
SHOW_KEYS='BAR_SHOW:BAR_GLYPHS:words HOME_SHOW:DIALOG_ICONS:off PAD_SHOW:WINPAD_VIEW:titles'
# one parser for THEME_OWN, read and written: names of THEME_OWN_KEYS only, once each, in that list's order; anything
# else, a duplicate or an empty entry is dropped, never acted on
own_parse() {   # own_parse WORDS -> _own: the keys of THEME_OWN_KEYS among WORDS, once each; no process
    _own=''
    case $- in *f*) _opg='' ;; *) _opg=1; set -f ;; esac
    for _opk in $THEME_OWN_KEYS; do
        for _opw in $1; do
            case $_opw in BAR_GLYPHS) _opw=BAR_SHOW ;; DIALOG_ICONS) _opw=HOME_SHOW ;; esac   # an old name, as SHOW_KEYS has it
            [ "$_opw" != "$_opk" ] || { _own="${_own:+$_own }$_opk"; break; }
        done
    done
    [ -z "$_opg" ] || set +f
}
LOOK_KEYS='THEME WALLPAPER FONT ALPHA POINTER DIALOG_ANIMATION HOME_SHOW DIALOG_SPACING BAR_SHOW PAD_SHOW GLYPH_FAMILY WALLPAPER_MOTION DISPLAY_SAVER'
CONFIG_MEND=''
CONFIG_BAD=''
config_mend() { CONFIG_MEND=1; }   # this verb can set a look's key again, so a bad value of one does not stop it
config_bad() {   # config_bad KEY DEFAULT WHY -- KEY's value is none it takes
    eval "v=\$$1"
    # shellcheck disable=SC2154   # v is set by the eval above
    [ -n "$CONFIG_MEND" ] || { echo "spark-shell: $1=$v in $CONFIG: $3" >&2; exit 1; }
    case " ${CONFIG_SAID:-} " in *" $1 "*) ;; *) CONFIG_SAID="${CONFIG_SAID:-} $1"; echo "spark-shell: $1=$v in $CONFIG: $3 -- ${2:-its default} until it is set" >&2 ;; esac
    CONFIG_BAD="$CONFIG_BAD $1"; eval "$1=\$2"
}
config_bad_lines() {   # config_bad_lines "N:LINE..." -> the lines that are no look's key; a look's is read past
    printf '%s\n' "$1" | while IFS= read -r line; do
        key=${line#*:}; case " $LOOK_KEYS " in *" ${key%%=*} "*) echo "spark-shell: $CONFIG: line ${line%%:*} is not KEY=value -- its default until it is set" >&2 ;; *) printf '%s\n' "$line" ;; esac
    done
}
config_is() { eval "v=\$$1"; [ "$v" = "$2" ] && case " $CONFIG_BAD " in *" $1 "*) return 1 ;; esac; }   # config_is KEY VALUE -> the config's own KEY is VALUE, not a default in a bad value's place

# the shapes a look's values take: each lands in a line foot, sway or the
# idle screen parses, so no quote, comma, backslash or control character
font_ok() { case $1 in [A-Za-z0-9]*) ;; *) return 1 ;; esac; case $1 in *[!A-Za-z0-9\ :=.+_-]*|*size=[0-9][0-9][0-9][0-9]*) return 1 ;; esac; [ ${#1} -le 128 ]; }   # font_ok FONT -> 0 for a face and foot's options (Monaspace Neon:size=11)
alpha_ok() { case $1 in 0|1|0.[0-9]|0.[0-9][0-9]|1.0) return 0 ;; *) return 1 ;; esac; }   # alpha_ok ALPHA -> 0 for 0 to 1, two places at most
pointer_ok() { [ -z "$1" ] || printf '%s\n' "$1" | grep -qE '^[A-Za-z0-9._-]+( [1-9][0-9]{0,2})?$'; }   # pointer_ok POINTER -> 0 for nothing, or a cursor theme's NAME and its SIZE in pixels
path_ok() {   # path_ok PATH -> 0 for a full path a wallpaper may name: PATH_SAID's shape
    case $1 in /*) ;; *) return 1 ;; esac
    case $1 in *[';`$()|&<>']*|*\"*|*\'*|*\\*) return 1 ;; esac
    [ "$(printf '%s' "$1" | tr -d '\001-\037\177')" = "$1" ]
}
PATH_SAID="none of ; \` \$ ( ) | & < >, no quote, no backslash, no control character"
PATH_REFUSED='a path with one of ; ` $ ( ) | & < >, a quote, a backslash or a control character cannot be a wallpaper -- rename the picture'
wall_value_ok() { case $1 in default|none) return 0 ;; esac; wall_shipped "$1" || hex_rgb "$1" >/dev/null || path_ok "$1"; }   # wall_value_ok WALLPAPER -> 0 for default, none, a drawing's name, #rrggbb or a picture's full path in path_ok's shape

config_keys_load() {   # the window keys' short path: the file's values and the defaults of the three the keys read, as config_load gives them, the file not checked whole; the pad's place read and checked as there
    load_env "$CONFIG" || exit 1
    config_pad_names
    : "${WINPAD_PLACE:=bar}" "${DESKTOP_BAR:=yes}" "${BAR_POSITION:=top}"
    config_pad_place
}
config_pad_names() {   # a config from v0.142 or before names the pad's keys PAD_*: read here under the new names, written under them by spark-shell on
    for k in PLACE WIDTH SIDE_WIDTH HEIGHT VIEW BAND; do
        eval "v=\${PAD_$k:-}; w=\${WINPAD_$k:-}"; [ -z "$v" ] || [ -n "$w" ] || { eval "WINPAD_$k=\$v"; export "WINPAD_$k"; }
    done
}
config_show_names() {   # a config from before #a5-cascade part b names the three choices BAR_GLYPHS, DIALOG_ICONS and WINPAD_VIEW: read here
    # under their new names (icons or names) when the new one is not there; spark-shell on writes them once (config_renames)
    for _csn in $SHOW_KEYS; do
        _csk=${_csn%%:*}; _cso=${_csn#*:}; _csw=${_cso#*:}; _cso=${_cso%%:*}
        eval "_csv=\${$_csk:-}; _cst=\${$_cso:-}"
        [ -z "$_csv" ] && [ -n "$_cst" ] || continue
        if [ "$_cst" = "$_csw" ]; then eval "$_csk=names"; else eval "$_csk=icons"; fi
        export "${_csk?}"
    done
    # no theme ever set the pad's view, so a WINPAD_VIEW line is the person's: a theme leaves it (red, #201). Read from the
    # file's lines, as a second load finds PAD_SHOW set by the first
    case ${WINPAD_VIEW:-} in icons|titles) grep -q '^PAD_SHOW=' "$CONFIG" 2>/dev/null || { THEME_OWN="${THEME_OWN:-} PAD_SHOW"; export THEME_OWN; } ;; esac
}
config_pad_place() { [ "$WINPAD_PLACE" = bar ] || winpad_place_ok "$WINPAD_PLACE" || { echo "spark-shell: WINPAD_PLACE=$WINPAD_PLACE in $CONFIG: bar, or top, bottom, left or right and center, start, end or pixels along that edge (bottom center), or free X Y" >&2; exit 1; }; }
config_chose() {   # config_chose KEY -- this account chose KEY: its line in the config, or this run's screen (plan_take). One that never chose leaves the computer's login screen and quiet login and boot as they are (#513)
    grep -q "^$1=" "$CONFIG" 2>/dev/null && return 0
    case $1 in LOGIN) _ccr=3 ;; QUIET_LOGIN|QUIET_BOOT) _ccr=4 ;; *) return 1 ;; esac
    grep -qs "^$_ccr " "$TMP/plan.rows"
}
config_load() {
    CONFIG_BAD=''
    load_env "$CONFIG" || exit 1
    config_pad_names; config_show_names   # v0.142's PAD_VIEW, then WINPAD_VIEW, read as PAD_SHOW
    config_bar_codes   # v0.236's module codes read as today's words, from the file or from an older tree's update
    : "${PROMPT:=starship}"
    : "${PROMPT_STYLE:=minimal}"
    : "${DESKTOP:=none}"
    : "${FONT:=Monaspace Neon:size=11}"     # foot's spec, verbatim; drawn as font_spec says until the font is installed
    : "${WALLPAPER:=default}"               # the desktop's background: default (the forge), none, a full path or #rrggbb
    : "${POINTER:=}"                        # the pointer: "NAME [SIZE]", a cursor theme's name and its size in pixels (24); empty: the spark pointer by palette
    : "${ALPHA:=0.95}"                      # foot over a picture: 0..1, 1 = opaque
    : "${DESKTOP_BAR:=yes}"                # the bar on the desktop: yes (shown) or no (hidden)
    : "${BAR_POSITION:=top}"               # where the bar sits: top, bottom, left or right
    : "${BAR_TEXT:=auto}"                  # the bar's text size: auto (the text size, larger on a screen of many pixels) or 6 to 40
    : "${HOME_TEXT:=auto}"                 # Home's text size (#a5-cascade part b, Decided 1): auto (the text size) or 6 to 40
    : "${BAR_TRAY:=no}"                    # the apps' own icons (the tray) at the bar's end: yes or no
    : "${BAR_WORKSPACES:=5}"               # the workspaces that always have a place on the bar: 1 to 10
    : "${BAR_PINS:=volume}"                   # the levels whose control is on the bar, a space between, or none; a line that names a module with no level is v0.147's (bar_shown)
    : "${BAR_HIDE:=}"                      # the modules hidden from the bar, a space between
    : "${BAR_OVERFLOW:=media reminder pad brightness bluetooth wired wifi keyboard battery microphone volume}"   # the modules that leave a bar short of width, the first first; the time and the notifications never leave
    : "${BAR_MOTION:=yes}"                 # the bar's motion, a number's digits flowing to a new level: yes or no
    : "${WINDOWS:=split}"                  # how new windows sit on a workspace: split (side by side), tabs or stacked
    : "${LOGIN:=no}"                       # the login screen on tty1: yes or no
    case $WINDOWS in split|tabs|stacked) ;;
        *) echo "spark-shell: WINDOWS=$WINDOWS in $CONFIG: split, tabs or stacked" >&2; exit 1 ;; esac
    case $BAR_POSITION in top|bottom|left|right) ;; *) BAR_POSITION=top ;; esac
    case $BAR_TEXT in auto|[6-9]|[1-3][0-9]|40) ;; *) echo "spark-shell: BAR_TEXT=$BAR_TEXT in $CONFIG: auto, or a size from 6 to 40" >&2; exit 1 ;; esac
    case $HOME_TEXT in auto|[6-9]|[1-3][0-9]|40) ;; *) config_bad HOME_TEXT auto "auto, or a size from 6 to 40" ;; esac   # home's verbs mend it
    case $BAR_WORKSPACES in [1-9]|10) ;; *[!0-9]*) BAR_WORKSPACES=5 ;;   # a word: the glyph style this key held before v0.135
        *) echo "spark-shell: BAR_WORKSPACES=$BAR_WORKSPACES in $CONFIG: a count from 1 to 10" >&2; exit 1 ;; esac
    [ "$BAR_PINS" = none ] || words_in "$BAR_PINS" "$BAR_MODULES" || { echo "spark-shell: BAR_PINS=$BAR_PINS in $CONFIG: levels of the bar, a space between ($BAR_LEVELS), or none" >&2; exit 1; }
    words_in "$BAR_HIDE" "${BAR_MODULES#workspaces }" || { echo "spark-shell: BAR_HIDE=$BAR_HIDE in $CONFIG: modules of the bar, a space between (${BAR_MODULES#workspaces }), or nothing" >&2; exit 1; }
    words_in "$BAR_OVERFLOW" "${BAR_MODULES#workspaces }" || { echo "spark-shell: BAR_OVERFLOW=$BAR_OVERFLOW in $CONFIG: modules of the bar, a space between, the first to leave first (${BAR_MODULES#workspaces })" >&2; exit 1; }
    alpha_ok "$ALPHA" || config_bad ALPHA 0.95 "0 to 1 (0.95)"
    font_ok "$FONT" || config_bad FONT 'Monaspace Neon:size=11' "a face and its size as $TERM_NAME takes them (Monaspace Neon:size=11): letters, digits, spaces and : = . + _ -"
    wall_value_ok "$WALLPAPER" || config_bad WALLPAPER default "default, a drawing's name, #rrggbb or a picture's full path, with $PATH_SAID"
    case $DESKTOP in none|sway) ;;
        *) echo "spark-shell: DESKTOP=$DESKTOP in $CONFIG: none or sway" >&2; exit 1 ;; esac
    # the console's four: a palette's name, "FACE SIZE", and two switches
    : "${THEME:=}" "${CONSOLE_FONT:=}" "${QUIET_LOGIN:=no}" "${QUIET_BOOT:=no}"
    case $THEME in .*|*[!A-Za-z0-9._-]*) config_bad THEME '' "a palette's name or none (spark-shell theme list)" ;; esac
    # the theme in use is not in its place: a change of it was killed between its two steps
    if dir_there "$PALETTE_DIR/.$THEME.old" || dir_there "$LOOKS_DIR/.$THEME.old"; then themes_settle; fi
    # a picture of the theme's own that an update renamed (Atlas Awakening's, v0.165): the theme's picture, kept so once
    if [ ! -e "$WALLPAPER" ] && _cld=$(theme_dir "$THEME" 2>/dev/null) && [ -n "$_cld" ]; then
        case $WALLPAPER in "$_cld"/*)
            _clp=$(look_get "$_cld" PICTURE)
            if [ -n "$_clp" ] && [ -f "$_cld/$_clp" ]; then WALLPAPER=$_cld/$_clp; [ "$MODE" = dry ] || config_locked config_edit WALLPAPER "$WALLPAPER" 2>/dev/null || :; fi ;;
        esac
    fi
    if [ -n "$CONSOLE_FONT" ] && ! printf '%s' "$CONSOLE_FONT" | grep -qE '^[A-Za-z0-9._-]+ [0-9][0-9x.]*$'; then
        echo "spark-shell: CONSOLE_FONT=$CONSOLE_FONT in $CONFIG: FACE SIZE (spark-shell font list)" >&2; exit 1
    fi
    pointer_ok "$POINTER" || config_bad POINTER '' "a cursor theme's NAME and, after a space, its SIZE in pixels (spark-white 24, spark-black 32, Adwaita)"
    # the dialog's composer: plus and the file types it attaches, the model chip, talk
    : "${DIALOG_ATTACH:=yes}" "${DIALOG_ATTACH_TYPES:=txt md}" "${DIALOG_MODEL:=yes}" "${DIALOG_TALK:=yes}"
    : "${CLIPBOARD_HISTORY:=no}"   # the clipboard's history (A4): off until the person turns it on
    : "${DIALOG_SEMANTIC:=yes}"   # the dialog's rows ranked by meaning, with spark; no keeps the word search
    : "${DIALOG_PREVIEWS:=no}"   # show previews (#a6-home-redesign): what a row shows, by itself; no waits for Space
    : "${DIALOG_ANIMATION:=}"   # the dialog's transitions: a piece of gallery/animation, none, or empty for the palette's own
    [ -z "$DIALOG_ANIMATION" ] || case " none own $ANIMATION_NAMES " in *" $DIALOG_ANIMATION "*) ;; *) config_bad DIALOG_ANIMATION '' "none or one of $ANIMATION_NAMES" ;; esac
    : "${HOME_SHOW:=icons}"   # home's apps: each app's icon before its name, or the names alone; the dialog reads it each second
    case $HOME_SHOW in icons|names) ;; *) config_bad HOME_SHOW icons "icons or names" ;; esac
    : "${DIALOG_SPACING:=groups}"   # the space around the apps with their icons: none, groups, rows
    case $DIALOG_SPACING in none|groups|rows) ;; *) config_bad DIALOG_SPACING groups "none, groups or rows" ;; esac
    : "${BAR_SHOW:=icons}"   # the bar's modules: their icons, or their names
    case $BAR_SHOW in icons|names) ;; *) config_bad BAR_SHOW icons "icons or names" ;; esac
    : "${THEME_OWN:=}"   # the components' settings the person made, which a theme leaves alone (#a5-cascade)
    own_parse "$THEME_OWN"; THEME_OWN=$_own   # anything but the keys' names is dropped
    : "${GLYPH_FAMILY:=stone}"   # the theme's glyph family: the dialog's signs and waits, the bar's gauges and workspaces
    case " $GLYPH_FAMILIES " in *" $GLYPH_FAMILY "*) ;; *) config_bad GLYPH_FAMILY stone "stone, star or banner" ;; esac
    : "${GALLERY_ONLINE:=off}"   # Home may read the gallery from github.com: off asks first
    case $GALLERY_ONLINE in on|off) ;; *) config_bad GALLERY_ONLINE off "on or off" ;; esac
    : "${WALLPAPER_MOTION:=off}"   # a moving wallpaper where the drawing has one: on or off
    case $WALLPAPER_MOTION in on|off) ;; *) config_bad WALLPAPER_MOTION off "on or off" ;; esac
    : "${VOICE:=yes}"   # the ear on the terminal's band and under Super+Space held; no leaves it out
    : "${VOICE_ENGINE:=}"   # your own engine's command, speaking the ear's contract; empty: spark-ear
    : "${VOICE_PREFIX:=}" "${VOICE_SUFFIX:=}"   # typed before the first words and after the last, to open a prompt of your own
    : "${DO_NOT_DISTURB:=no}"   # the notifications kept out of sight, a critical one let through, across logins
    : "${MEMORY_GUARD:=yes}"   # the memory guard: one of your programs stopped before memory runs out, never the desktop's
    : "${BATTERY_WARNING:=yes}"   # the low battery warning: a notification at 15 percent and one at 5
    : "${BATTERY_SHUTDOWN:=yes}"   # at the battery's last level, a countdown of a minute, then a clean shut down
    # the pad: its place, its most width at the top, the bottom or floating (0: the screen's) and at a side,
    # its most height (0: as many rows as its windows need)
    config_pad_names
    : "${WINPAD_PLACE:=bar}" "${WINPAD_WIDTH:=0}" "${WINPAD_SIDE_WIDTH:=36}" "${WINPAD_HEIGHT:=0}"
    : "${WINPAD_PINS:=}"   # the apps pinned to the pad, their ids in order, a space between (#a4-pad-arrange): read as data, kept by winpad_pins
    config_pad_place
    winpad_width_ok "$WINPAD_WIDTH" 0 || { echo "spark-shell: WINPAD_WIDTH=$WINPAD_WIDTH in $CONFIG: pixels, 0 to 9999 (0: as wide as the screen allows)" >&2; exit 1; }
    winpad_width_ok "$WINPAD_SIDE_WIDTH" 36 || { echo "spark-shell: WINPAD_SIDE_WIDTH=$WINPAD_SIDE_WIDTH in $CONFIG: pixels, 36 to 9999" >&2; exit 1; }
    winpad_width_ok "$WINPAD_HEIGHT" 0 || { echo "spark-shell: WINPAD_HEIGHT=$WINPAD_HEIGHT in $CONFIG: pixels, 0 to 9999 (0: as many rows as needed)" >&2; exit 1; }
    # the pad's view: icons, one a window with its title on hover; titles, a slot a window with icon, app and title
    : "${PAD_SHOW:=icons}"   # the pad's windows: their apps' icons, or their names
    case $PAD_SHOW in icons|names) ;; *) config_bad PAD_SHOW icons "icons or names" ;; esac   # as its siblings: the pad's show verbs mend it (red, #201)
    # the pad's band: off (the handle alone) or on. A pad hands its band's color down as WINPAD_BAND to what it
    # runs, so a value the config does not hold is that color and falls back to off
    : "${WINPAD_BAND:=off}"
    case $WINPAD_BAND in on|off) ;;
        *) if grep -q '^WINPAD_BAND=' "$CONFIG" 2>/dev/null; then echo "spark-shell: WINPAD_BAND=$WINPAD_BAND in $CONFIG: on or off" >&2; exit 1; fi
           WINPAD_BAND=off ;;
    esac
    for k in QUIET_LOGIN QUIET_BOOT DESKTOP_BAR BAR_TRAY BAR_MOTION DIALOG_ATTACH DIALOG_MODEL DIALOG_TALK DIALOG_SEMANTIC DIALOG_PREVIEWS CLIPBOARD_HISTORY LOGIN DO_NOT_DISTURB MEMORY_GUARD BATTERY_WARNING BATTERY_SHUTDOWN VOICE; do
        eval "v=\$$k"
        case $v in yes|no) ;; *) echo "spark-shell: $k=$v in $CONFIG: yes or no" >&2; exit 1 ;; esac
    done
    # the display (minutes, 0 never) and the keyboard's layouts (xkb names, a variant after a plus)
    : "${DISPLAY_IDLE:=10}" "${DISPLAY_LOCK:=15}" "${DISPLAY_SAVER:=clock}" "${KEYBOARD:=}"
    for k in DISPLAY_IDLE DISPLAY_LOCK; do
        eval "v=\$$k"
        case $v in 0|[1-9]|[1-9][0-9]|[1-9][0-9][0-9]) ;; *) echo "spark-shell: $k=$v in $CONFIG: minutes, 0 to 999 (0: never)" >&2; exit 1 ;; esac
    done
    saver_known "$DISPLAY_SAVER" || config_bad DISPLAY_SAVER clock "clock, art, or one of $SAVER_NAMES"   # a look's key (v0.193): theme saver sets it again
    [ -z "$KEYBOARD" ] || printf '%s\n' "$KEYBOARD" | grep -qE "$KB_RE" || { echo "spark-shell: KEYBOARD=$KEYBOARD in $CONFIG: layouts by their xkb names, a space between, a variant after a plus (us us+intl)" >&2; exit 1; }
    : "${KEYBOARD_BAND:=on}"
    case $KEYBOARD_BAND in on|off) ;; *) echo "$(tl 'spark-shell: invalid %s in %s' KEYBOARD_BAND "$CONFIG")" >&2; exit 1 ;; esac
    : "${KEYBOARD_INDEX:=0}"
    case $KEYBOARD_INDEX in [0-9]) ;; *) echo "spark-shell: KEYBOARD_INDEX=$KEYBOARD_INDEX in $CONFIG: the layout in use, 0 for the first" >&2; exit 1 ;; esac
    printf '%s\n' "$DIALOG_ATTACH_TYPES" | grep -qE '^[a-z0-9]{1,8}( [a-z0-9]{1,8})*$' || { echo "spark-shell: DIALOG_ATTACH_TYPES=$DIALOG_ATTACH_TYPES in $CONFIG: file types in lower case, a space between (txt md)" >&2; exit 1; }
    # how far the AI may act for this account (A2): off, read only, or act with the person's approval
    : "${AI_ACCESS:=act}"
    case $AI_ACCESS in off|read|act) ;; *) echo "spark-shell: AI_ACCESS=$AI_ACCESS in $CONFIG: off, read or act" >&2; exit 1 ;; esac
    export AI_ACCESS
    : "${CLOCK_FORMAT:=24}" "${WEEK_START:=sunday}"
    case $CLOCK_FORMAT in 12|24) ;; *) refuse "CLOCK_FORMAT is 12 or 24" ;; esac
    case $WEEK_START in sunday|monday) ;; *) refuse "WEEK_START is sunday or monday" ;; esac
    export CLOCK_FORMAT WEEK_START
    : "${LANG_UI:=auto}"
    case $LANG_UI in auto|[[:lower:]][[:lower:]]|[[:lower:]][[:lower:]]_[[:upper:]][[:upper:]]) ;; *) refuse "LANG_UI is auto, or a language code such as en, es or pt_BR" ;; esac
    export LANG_UI
    # the mouse and the touchpad, each its own (v0.169): a config of before keeps its pointer settings for both
    : "${MOUSE_SPEED:=${POINTER_SPEED:-0}}" "${MOUSE_ACCEL:=adaptive}" "${MOUSE_SCROLL:=${POINTER_SCROLL:-off}}" "${MOUSE_SCROLL_SPEED:=1}" "${MOUSE_PRIMARY:=left}"
    : "${TOUCHPAD_SPEED:=${POINTER_SPEED:-0}}" "${TOUCHPAD_TAP:=${POINTER_TAP:-on}}" "${TOUCHPAD_SCROLL:=${POINTER_SCROLL:-off}}" "${TOUCHPAD_SCROLL_SPEED:=1}"
    : "${TOUCHPAD_CLICK:=standard}" "${TOUCHPAD_TYPING_OFF:=on}" "${TOUCHPAD_MOUSE_OFF:=off}"
    : "${KEY_REPEAT_DELAY:=600}" "${KEY_REPEAT_RATE:=25}" "${KEY_CAPS:=caps}" "${KEY_COMPOSE:=none}"
    for k in $INPUT_KEYS; do
        eval "v=\$$k"
        input_valid "$k" "$v" || { echo "$(tl 'spark-shell: invalid %s in %s' "$k" "$CONFIG")" >&2; exit 1; }
    done
    export $INPUT_KEYS
    export GALLERY_ONLINE THEME_OWN BAR_SHOW HOME_SHOW PAD_SHOW HOME_TEXT WINPAD_PINS PROMPT PROMPT_STYLE DESKTOP FONT WALLPAPER ALPHA THEME CONSOLE_FONT QUIET_LOGIN QUIET_BOOT DESKTOP_BAR BAR_POSITION BAR_TEXT BAR_TRAY BAR_WORKSPACES BAR_PINS BAR_HIDE BAR_OVERFLOW BAR_MOTION WINDOWS DIALOG_ATTACH DIALOG_ATTACH_TYPES DIALOG_MODEL DIALOG_TALK DIALOG_SEMANTIC DIALOG_PREVIEWS CLIPBOARD_HISTORY DIALOG_ANIMATION DIALOG_ICONS DIALOG_SPACING BAR_GLYPHS GLYPH_FAMILY WALLPAPER_MOTION LOGIN DISPLAY_IDLE DISPLAY_LOCK DISPLAY_SAVER KEYBOARD KEYBOARD_INDEX KEYBOARD_BAND POINTER DO_NOT_DISTURB MEMORY_GUARD BATTERY_WARNING BATTERY_SHUTDOWN VOICE VOICE_ENGINE VOICE_PREFIX VOICE_SUFFIX WINPAD_PLACE WINPAD_WIDTH WINPAD_SIDE_WIDTH WINPAD_BAND WINPAD_VIEW WINPAD_HEIGHT
}
words_in() { for _wi in $1; do case " $2 " in *" $_wi "*) ;; *) return 1 ;; esac; done; }   # words_in WORDS KNOWN -> 0 when each of WORDS is one of KNOWN
winpad_place_ok() { printf '%s\n' "$1" | grep -qE '^(bar|(top|bottom|left|right) (center|start|end|[0-9]{1,5})|free [0-9]{1,5} [0-9]{1,5})$'; }   # winpad_place_ok PLACE -> 0 for the bar, an edge and where along it (bottom center, left 300), or free X Y
winpad_width_ok() { case $1 in ''|*[!0-9]*|0?*) return 1 ;; 0) [ "$2" = 0 ] ;; *) [ "${#1}" -le 4 ] && [ "$1" -ge "$2" ] ;; esac; }   # winpad_width_ok N LEAST -> 0 for whole pixels, LEAST to 9999 (0 alone where LEAST is 0)
ANIMATION_NAMES='moon ripple tide embers sun flight atlas'   # gallery/animation's pieces, in the theme row's order; none is no motion
# the piece each palette brings with its drawing
ANIM_PAIRED="tokyonight-night:moon nord:tide everforest-dark:embers gruvbox-dark:sun catppuccin-mocha:moon dracula:embers rose-pine:ripple selenized-dark:tide solarized-light:sun catppuccin-latte:flight tokyonight-day:flight gruvbox-light:sun everforest-light:ripple rose-pine-dawn:sun selenized-light:tide one-light:flight"
anim_for_palette() { for _e in $ANIM_PAIRED; do [ "${_e%%:*}" != "$1" ] || { printf '%s' "${_e#*:}"; return 0; }; done; echo embers; }   # anim_for_palette PALETTE -> the piece it brings; embers for one with none
anim_palette() { _apd=$(theme_dir "${THEME:-}"); if [ -n "$_apd" ]; then look_get "$_apd" PALETTE; else printf '%s' "${THEME:-}"; fi; }   # -> the shipped palette under the theme in use: a saved theme's own, else the theme
dialog_transitions() {   # -> the piece's folder (its own painted reels, or drawn for the palette in use), else draw:PIECE for the dialog to draw itself; nothing for none
    _dtn=$(anim_now); [ "$_dtn" != none ] || return 0
    anim_folder "$_dtn" "$(anim_palette)" || [ "$_dtn" = own ] || printf 'draw:%s\n' "$_dtn"
}
ANIM_PAINTED='atlas:atlas-awakening'   # a piece painted for a theme: its reels in that theme's folder, THEME-dialog-open.webp and -close.webp
anim_folder() {   # anim_folder PIECE PALETTE -> where its reels are: the theme's own (own), a painted piece's, as THEME-dialog (its own colors), else the folder drawn for the palette; false for none
    if [ "$1" = own ]; then _afd=$(theme_dir "${THEME:-none}") && [ -n "$_afd" ] && [ -f "$_afd/${_afd##*/}-dialog-open.webp" ] && [ -f "$_afd/${_afd##*/}-dialog-close.webp" ] && printf '%s\n' "$_afd/${_afd##*/}-dialog"; return; fi
    for _afp in $ANIM_PAINTED; do
        [ "${_afp%%:*}" = "$1" ] || continue
        _afd=$(theme_dir "${_afp#*:}") && [ -f "$_afd/${_afp#*:}-dialog-open.webp" ] && { printf '%s\n' "$_afd/${_afp#*:}-dialog"; return 0; }
    done
    if [ -n "$2" ] && [ -f "$REPO/gallery/animation/$1/$2/open.gif" ]; then printf '%s\n' "$REPO/gallery/animation/$1/$2"
    else return 1; fi
}
anim_drawn() { [ -n "$1" ] && [ -f "$REPO/gallery/animation/${ANIMATION_NAMES%% *}/$1/open.gif" ]; }   # anim_drawn PALETTE -> true when the pieces were drawn ahead for it (the shipped palettes)
anim_now() {   # -> the piece the dialog plays: none with no palette, else the one set, else the palette's own
    _anp=$(anim_palette)
    if [ -z "$_anp" ] || [ "$_anp" = none ]; then printf none
    elif [ -n "${DIALOG_ANIMATION:-}" ]; then printf '%s' "$DIALOG_ANIMATION"
    else anim_for_palette "$_anp"; fi
}
SAVER_NAMES='spark starfield drift'   # lib/saver.py's list, in its order: what DISPLAY_SAVER takes besides the two drawn here
SAVER_OWN='clock art'   # drawn here, no python3: the clock alone, and the art with the clock over it
KB_RE='^[a-z]{2,10}(\+[a-z0-9_-]{1,24})?( [a-z]{2,10}(\+[a-z0-9_-]{1,24})?){0,7}$'   # one to eight layouts, a variant after a plus: us us+intl
# the bar's settings of v0.236 and before name the modules by their old codes (out, mic, lan ...). The first spark-shell on
# of a newer tree, the one update runs, writes them once in today's words, and the bar's undo too; a config with no old
# code is not touched, so a second run changes nothing. Until then every read takes an old code as its word: v0.236's
# update hands the new tree's on its own read of the config, old codes and defaults, and a file on wins no race for, or
# one with the terminal part off, is read the same way (config_bar_codes, arrange_read, panel_undo)
BAR_OLD_WORDS='due:reminder lan:wired bt:bluetooth light:brightness mic:microphone out:volume temp:temperature kb:keyboard bat:battery clock:time'
bar_worded() {   # bar_worded WORDS -> _ocd: WORDS, each old code (BAR_OLD_WORDS) as today's word, a space between; no process
    _ocd=''
    for _ocw in $1; do
        for _ocp in $BAR_OLD_WORDS; do [ "${_ocp%%:*}" != "$_ocw" ] || { _ocw=${_ocp#*:}; break; }; done
        _ocd="${_ocd:+$_ocd }$_ocw"
    done
}
config_bar_codes() {   # the bar's five keys as config_load has them, from the file or the environment, in today's words
    for _cbk in BAR_ORDER BAR_HIDE BAR_PINS BAR_GAUGES BAR_OVERFLOW; do
        eval "_cbv=\${$_cbk:-}"; [ -n "$_cbv" ] || continue
        bar_worded "$_cbv"; [ "$_ocd" != "$_cbv" ] || continue
        eval "$_cbk=\$_ocd"; export "${_cbk?}"
    done
}
config_bar_worded() {   # config_bar_worded FILE -> FILE's lines, each old code in the bar's five keys, or in a bar restore of the undo, in today's word;
    # the undo's steps of verbs that are gone as the steps of today's: pad-view and pad-band as pad-show and pad-header, the bar's
    # labels and text and theme glyphs as its view and size, home icons and theme icons as home's view, theme spacing as home's,
    # keyboard band as keyboard header, mouse and touchpad scroll as natural-scroll, touchpad click as right-click (v0.237);
    # the network's sections lan and bt as wired and bluetooth, bt remove as bluetooth forget (v0.238, group three);
    # a step of theme glyphs or icons with a value they never took goes, as it could not be taken back. A Windows line end is read past
    awk -v map="$BAR_OLD_WORDS" -v tab="$TAB" '
        BEGIN { n = split(map, p, " "); for (i = 1; i <= n; i++) { split(p[i], kv, ":"); m[kv[1]] = kv[2] }
                lab["on"] = "names"; lab["off"] = "icons"; lab["theme"] = "theme"; ico["on"] = "icons"; ico["off"] = "names"; ico["theme"] = "theme"
                gly["signs"] = "icons"; gly["words"] = "names" }
        function words(s, sep,   a, k, i, o, w) { k = split(s, a, sep); o = ""; for (i = 1; i <= k; i++) { w = a[i]; if (w in m) { w = m[w]; hit = 1 } o = o (i > 1 ? sep : "") w }; return o }
        function parts(s,   a, k, i, o) { k = split(s, a, "/"); o = ""; for (i = 1; i <= k; i++) o = o (i > 1 ? "/" : "") words(a[i], ","); return o }
        function step(sec, st,   o, i) { o = sec tab st; for (i = 3; i in f; i++) o = o tab f[i]; print o }   # the line with its section and step new, its words as they were
        /^BAR_(ORDER|HIDE|PINS|GAUGES|OVERFLOW)=/ {
            hit = 0; l = $0; sub(/\r$/, "", l); k = l; sub(/=.*/, "", k); v = substr(l, length(k) + 2); q = ""
            if (v ~ /^".*"$/ || v ~ /^\047.*\047$/) { q = substr(v, 1, 1); v = substr(v, 2, length(v) - 2) }
            gsub(/[ \t]+/, " ", v); sub(/^ /, "", v); sub(/ $/, "", v); w = words(v, " ")
            if (hit) print k "=" q w q; else print; next
        }
        { split($0, f, tab); a = f[2]; sub(/ .*/, "", a); v = substr(f[2], length(a) + 2) }
        f[1] == "bar" && a == "restore" { hit = 0; r = parts(v); if (!hit) { print; next }; step("bar", "restore " r); next }
        f[1] == "bar" && a == "pad-view" { sub(/^titles/, "names", v); step("bar", "pad-show " v); next }
        f[1] == "bar" && a == "pad-band" { step("bar", "pad-header " v); next }
        f[1] == "bar" && a == "labels" { if (v in lab) step("bar", "view " lab[v]); next }
        f[1] == "bar" && a == "text" { step("bar", "size " v); next }
        f[1] == "home" && a == "icons" { if (v in ico) step("home", "view " ico[v]); next }
        f[1] == "theme" && a == "glyphs" { if (v in gly) step("bar", "view " gly[v]); next }
        f[1] == "theme" && a == "icons" { if (v in ico) step("home", "view " ico[v]); next }
        f[1] == "theme" && a == "spacing" { step("home", "spacing " v); next }
        f[1] == "keyboard" && a == "band" { step("keyboard", "header " v); next }
        f[1] == "mouse" && a == "scroll" { step("mouse", "natural-scroll " v); next }
        f[1] == "touchpad" && a == "scroll" { step("touchpad", "natural-scroll " v); next }
        f[1] == "touchpad" && a == "click" { step("touchpad", "right-click " v); next }
        f[1] == "lan" { step("wired", f[2]); next }
        f[1] == "bt" { if (f[3] ~ /^bt /) f[3] = "bluetooth " substr(f[3], 4); step("bluetooth", a == "remove" ? "forget " v : f[2]); next }
        { print }' "$1"
}
# a sound change of v0.237 or before: its receipt kept as sound:out or sound-route:mic, its undo as out and mic with
# level N. Both take today's names once (group two): the receipts first, then each journal line its new section,
# step and words; a restore whose receipt is gone, or a step no tool takes now, is dropped, so no undo is offered that
# cannot run. Lines of other sections stay as they are
sound_receipts_worded() {
    for _srf in "$STATE_DIR"/operations/*.json; do
        [ -f "$_srf" ] || continue
        case $(jq -r '.kind // empty' "$_srf" 2>/dev/null) in sound:out|sound:mic|sound-route:out|sound-route:mic) ;; *) continue ;; esac
        write_whole "$_srf" jq -c '.kind |= (sub(":out$"; ":output") | sub(":mic$"; ":microphone"))' "$_srf" || return 1
    done
}
sound_worded() {   # stdin: an undo journal -> the same, its out and mic lines in today's words
    while IFS= read -r _swl; do
        _sws=${_swl%%"$TAB"*}; _swc=${_swl#*"$TAB"}; _swc=${_swc%%"$TAB"*}
        case $_sws in out) _swn=output ;; mic) _swn=microphone ;; *) printf '%s\n' "$_swl"; continue ;; esac
        case $_swn:$_swc in
            *:"level "*) _swv=${_swc#level }; case $_swv in ''|*[!0-9]*) continue ;; esac
                _swc="volume $_swv"; if [ "$_swn" = output ]; then _sww=$(tl 'output volume %d%%' "$_swv"); else _sww=$(tl 'microphone volume %d%%' "$_swv"); fi ;;
            output:mute) _sww=$(tl 'output muted') ;; output:unmute) _sww=$(tl 'output unmuted') ;;
            microphone:mute) _sww=$(tl 'microphone muted') ;; microphone:unmute) _sww=$(tl 'microphone unmuted') ;;
            *:"use "?*) if [ "$_swn" = output ]; then _sww=$(tl 'output %s' "${_swc#use }"); else _sww=$(tl 'microphone %s' "${_swc#use }"); fi ;;
            *:"restore "*) { receipt_get "${_swc#restore }" "sound:$_swn" || receipt_get "${_swc#restore }" "sound-route:$_swn"; } >/dev/null || continue
                _sww="$_swn restored" ;;
            *) continue ;;
        esac
        printf '%s\t%s\t%s\n' "$_swn" "$_swc" "$_sww"
    done
}
# the tools v0.238 and before named that have another name now (sound's in group two, the clock's and input's in group
# one, the network's in group three): old
# name, new name, and an argument that changed its key, old and new. A change asked of spark in words is kept in the
# journal as an @tool line with the tool's name: it takes the new one, and a line whose tool is gone now is dropped
undo_tool_names() { printf '%s' '{"out_restore":["output_restore"],"mic_restore":["microphone_restore"],"out_use":["output_use"],"mic_use":["microphone_use"],
"out_adjust":["output_adjust"],"mic_adjust":["microphone_adjust"],"out_mute":["output_mute"],"out_unmute":["output_unmute"],
"mic_mute":["microphone_mute"],"mic_unmute":["microphone_unmute"],"out_level":["output_volume","level","volume"],"mic_level":["microphone_volume","level","volume"],
"clock_auto":["time_auto"],"clock_date":["time_date"],"clock_format":["time_format"],"clock_time":["time_time"],"clock_week":["time_week"],"clock_zone":["time_zone"],
"keyboard_band":["keyboard_header"],"keyboard_screen":["keyboard_osk"],"keyboard_use":["keyboard_use","name","layout"],
"mouse_scroll":["mouse_natural_scroll"],"touchpad_scroll":["touchpad_natural_scroll"],"touchpad_click":["touchpad_right_click"],
"lan_address":["wired_address"],"lan_auto":["wired_auto"],"lan_dns":["wired_dns"],"lan_restore":["wired_restore"],
"bt_connect":["bluetooth_connect"],"bt_disconnect":["bluetooth_disconnect"],"bt_pair":["bluetooth_pair"],"bt_remove":["bluetooth_forget"],
"bt_scan":["bluetooth_scan"],"bt_power":["bluetooth_power"]}'; }
undo_tools_worded() {   # stdin: an undo journal -> the same, each @tool line by today's tool name and argument, one whose tool is gone dropped
    while IFS= read -r _utl; do
        case $_utl in "@tool$TAB"*) ;; *) printf '%s\n' "$_utl"; continue ;; esac
        _utc=${_utl#"@tool$TAB"}; _utr=''
        case $_utc in *"$TAB"*) _utr=${_utc#*"$TAB"}; _utc=${_utc%%"$TAB"*} ;; esac
        _utc=$(printf '%s' "$_utc" | jq -c --argjson t "$(undo_tool_names)" '($t[.name] // null) as $m | if $m == null then . else .name = $m[0]
            | if ($m | length) == 3 and (.arguments | has($m[1])) then .arguments |= (.[$m[2]] = .[$m[1]] | del(.[$m[1]])) else . end end' 2>/dev/null) || continue
        _utn=$(printf '%s' "$_utc" | jq -r '.name // empty' 2>/dev/null) || continue
        { [ -n "$_utn" ] && [ "$_utn" != undo_all ] && tool_spec "$_utn"; } || continue   # no such tool now: no undo is offered that cannot run
        printf '@tool\t%s%s\n' "$_utc" "${_utr:+$TAB$_utr}"
    done
}
undo_worded() {   # undo_worded FILE -> the journal in today's steps, the bar's, sound's and the renamed tools'; 1, and nothing, where a
    # step of it fails or it gives nothing for a journal that held lines: a failure never stands for an empty journal
    config_bar_worded "$1" > "$TMP/undo.w1" && sound_worded < "$TMP/undo.w1" > "$TMP/undo.w2" && undo_tools_worded < "$TMP/undo.w2" > "$TMP/undo.w3" || return 1
    [ -s "$TMP/undo.w3" ] || [ ! -s "$1" ] || return 1
    cat "$TMP/undo.w3"
}
sound_undo_words() {   # spark-shell on and update: the receipts and the undo of a sound change before group two in today's names, once
    [ "$MODE" != dry ] || return 0
    sound_receipts_worded || return 0
    _suu=$PANEL_CACHE/undo
    [ -f "$_suu" ] && ! sound_worded < "$_suu" | cmp -s - "$_suu" || return 0
    locked "$_suu.lock" undo 5 write_whole "$_suu" sound_undo_file "$_suu" || :
}
sound_undo_file() { sound_worded < "$1"; }   # sound_undo_file FILE -> FILE's journal in today's words, for write_whole
config_bar_words() {   # spark-shell on: the bar's settings and its undo in today's words, once
    sound_undo_words
    _cbw=''; _cbu=$PANEL_CACHE/undo
    [ -f "$CONFIG" ] && ! config_bar_worded "$CONFIG" | cmp -s - "$CONFIG" && _cbw=" $CONFIG"
    [ -f "$_cbu" ] && undo_worded "$_cbu" > "$TMP/undo.now" && ! cmp -s "$TMP/undo.now" "$_cbu" && _cbw="$_cbw $_cbu"   # a conversion that fails leaves the journal as it was
    [ -n "$_cbw" ] || return 0
    need config "$(tl "bar settings updated (%s)" "$CONFIG")" || return 0
    case $_cbw in *" $CONFIG"*) config_locked config_put config_bar_worded "$CONFIG" || exit 1 ;; esac
    case $_cbw in *" $_cbu"*) locked "$_cbu.lock" undo 5 write_whole "$_cbu" undo_worded "$_cbu" || exit 1 ;; esac
    ok config "$(tl "bar settings updated (%s)" "$CONFIG")"
}
config_renames() {   # spark-shell on: the pad's settings a config from v0.142 or before names PAD_*, written once under their WINPAD_* names
    [ -f "$CONFIG" ] && _crn=$(grep -cE '^PAD_(PLACE|WIDTH|SIDE_WIDTH|HEIGHT|VIEW|BAND)=' "$CONFIG") || return 0
    need config "$_crn settings of the pad take their WINPAD_ names, PAD_ before ($CONFIG)" || return 0
    config_locked config_put config_renamed || exit 1
    ok config "$_crn settings of the pad are WINPAD_ now ($CONFIG)"
}
config_renamed() {   # -> the config's lines, the pad's settings by their WINPAD_* names; one the config already holds under its new name keeps that line; the old one goes
    awk 'NR == FNR { if ($0 ~ /^WINPAD_[A-Z_]*=/) { k = $0; sub(/=.*/, "", k); have[k] = 1 }; next }
        /^PAD_(PLACE|WIDTH|SIDE_WIDTH|HEIGHT|VIEW|BAND)=/ { k = $0; sub(/=.*/, "", k); if (!(("WIN" k) in have)) print "WIN" $0; next }
        { print }' "$CONFIG" "$CONFIG"
}
home_size_auto_once() {   # spark-shell on, once: home's own size back to auto. Before v0.241 a step on home's size row showed
    # nothing until home opened again, so a number there could be set unseen; the bar's showed at once and stays. The record
    # is written before the reset, so an on that stops after it and runs again leaves a size chosen in between, as every later
    # on does; a fresh install writes the record and changes nothing
    [ "$MODE" != dry ] || return 0
    _hsa=$STATE_DIR/home-size-auto.once
    [ ! -e "$_hsa" ] || return 0
    mkdir -p "$STATE_DIR" && : > "$_hsa" || return 0
    [ -f "$CONFIG" ] && grep -q '^HOME_TEXT=[0-9]' "$CONFIG" || return 0
    config_set HOME_TEXT auto; HOME_TEXT=auto; export HOME_TEXT
}
config_show_renames() {   # spark-shell on: the three choices a config from before #a5-cascade part b names BAR_GLYPHS, DIALOG_ICONS and
    # WINPAD_VIEW, written once as BAR_SHOW, HOME_SHOW and PAD_SHOW (icons or names) through SHOW_KEYS; the old lines go in the same write
    [ -f "$CONFIG" ] && _csr=$(grep -cE '^(BAR_GLYPHS|DIALOG_ICONS|WINPAD_VIEW)=' "$CONFIG") || return 0
    need config "$_csr choices take their show names: icons or names ($CONFIG)" || return 0
    config_locked config_put config_show_renamed || exit 1
    ok config "$_csr choices are BAR_SHOW, HOME_SHOW and PAD_SHOW now ($CONFIG)"
}
config_show_renamed() {   # -> the config's lines with each old choice under its new name: its value unquoted, the old value that meant
    # names gives names and any other known one icons; a value outside the old ones is dropped (the default stands); a new key
    # already there wins, and its old line goes. A WINPAD_VIEW the person set puts PAD_SHOW on THEME_OWN in the same write, as
    # no theme ever set the pad's view (red, #201); with no THEME_OWN line yet, the line is the first marking's and PAD_SHOW
    _csown=''
    if ! grep -q '^PAD_SHOW=' "$CONFIG"; then
        case $(sed -n 's/^WINPAD_VIEW=//p' "$CONFIG" | tail -1 | tr -d "\"'") in
            icons|titles)
                if grep -q '^THEME_OWN=' "$CONFIG"; then own_parse "$(sed -n 's/^THEME_OWN=//p' "$CONFIG" | tail -1 | tr -d "\"'") PAD_SHOW"
                else own_first; own_parse "$_own_first PAD_SHOW"; fi
                _csown=$_own ;;
        esac
    fi
    awk -v table="$SHOW_KEYS" -v own="$_csown" '
        BEGIN { n = split(table, t, " "); for (i = 1; i <= n; i++) { split(t[i], f, ":"); newof[f[2]] = f[1]; named[f[2]] = f[3] }
                known["BAR_GLYPHS"] = " signs words "; known["DIALOG_ICONS"] = " on off "; known["WINPAD_VIEW"] = " icons titles " }
        NR == FNR { k = $0; sub(/=.*/, "", k); have[k] = 1; next }
        { k = $0; sub(/=.*/, "", k) }
        own != "" && k == "THEME_OWN" { if (!ownput) print "THEME_OWN=" own; ownput = 1; next }
        k in newof {
            v = substr($0, length(k) + 2); gsub(/^["\047]|["\047]$/, "", v)
            if (!(newof[k] in have) && index(known[k], " " v " ")) { print newof[k] "=" (v == named[k] ? "names" : "icons"); have[newof[k]] = 1 }
            next
        }
        { print }
        END { if (own != "" && !ownput) print "THEME_OWN=" own }' "$CONFIG" "$CONFIG"
}
# every change of the config holds its lock from its read to the move (#31): two changes at once read the same lines, so
# the second one's file dropped the first one's key, and both said ok
config_locked() { locked "$CONFIG.lock" config 3 "$@"; }   # config_locked CMD ARG... -- CMD run while holding the config's lock; 1 and one line when it is not free within 3 seconds
config_put() {   # config_put CMD ARG... -- what CMD prints becomes the config in one step; the caller holds the lock. SPARK_SHELL_CONFIG_HOLD=PATH (tests only) pauses before that step: PATH.here gets the lines, PATH.go ends the pause, and so do 10 seconds
    file_stage "$CONFIG" "$@" || { config_kept_not; return 1; }
    if [ -n "${SPARK_SHELL_CONFIG_HOLD:-}" ]; then
        stage_of "$CONFIG"; cp "$_sgn" "$SPARK_SHELL_CONFIG_HOLD.new" && mv "$SPARK_SHELL_CONFIG_HOLD.new" "$SPARK_SHELL_CONFIG_HOLD.here"; _cph=0
        until [ -e "$SPARK_SHELL_CONFIG_HOLD.go" ] || [ "$_cph" -ge 200 ]; do sleep 0.05; _cph=$((_cph + 1)); done
    fi
    file_commit "$CONFIG" || { config_kept_not; return 1; }
}
config_kept_not() { printf '%s\n' "$(tl 'spark-shell: the config could not be written, so nothing was%s (%s)' "$(store_said)" "$CONFIG")" >&2; }
config_edit() {   # config_edit KEY VALUE... -- under the lock: each KEY's line replaced or added, in one step
    if [ -f "$CONFIG" ]; then config_put env_with "$CONFIG" "$@"; else config_put config_first "$@"; fi
}
config_first() { echo '# spark-shell config -- KEY=value (config.example shows the keys)' && env_with "$CONFIG" "$@"; }   # config_first KEY VALUE... -> a first config's lines
config_takes() {   # config_takes KEY VALUE -> 0 when the config takes VALUE, or one line and 1: one load_env would refuse is never written
    case $2 in *[';`$()|&<>']*) printf 'spark-shell: %s=%s cannot be kept: a value holds none of ; ` $ ( ) | & < >\n' "$1" "$2" >&2; return 1 ;; esac
    [ "$(printf '%s' "$2" | tr -d '\001-\037\177')" = "$2" ] || { printf '%s\n' "$(tl 'spark-shell: %s cannot be kept: a value holds no control character, a new line included' "$1")" >&2; return 1; }   # a new line would be a second line of the config
    case $1 in
        FONT) font_ok "$2" || { printf 'spark-shell: FONT=%s cannot be kept: letters, digits, spaces and : = . + _ -\n' "$2" >&2; return 1; } ;;
        WALLPAPER) wall_value_ok "$2" || { printf 'spark-shell: WALLPAPER=%s cannot be kept: %s\n' "$2" "$PATH_SAID" >&2; return 1; } ;;
    esac
}
config_keep() {   # config_keep KEY VALUE... -- those lines of the config, together, under the lock; 1 and one line with none of them written
    _ckn=$#
    while [ "$_ckn" -ge 2 ]; do config_takes "$1" "$2" || return 1; set -- "$@" "$1" "$2"; shift 2; _ckn=$((_ckn - 2)); done
    mkdir -p "$CONFIG_DIR" && config_locked config_edit "$@"
}
config_set() {   # config_set KEY VALUE -- one line replaced or added, and its row; a value load_env would refuse is refused first
    config_keep "$1" "$2" || exit 1
    row ok config "$1=$2 ($CONFIG)"
}

THEME_KEYS="THEME_BG THEME_FG THEME_ACCENT THEME_MUTED THEME_ANSI_0 THEME_ANSI_1 THEME_ANSI_2 THEME_ANSI_3 THEME_ANSI_4 THEME_ANSI_5 THEME_ANSI_6 THEME_ANSI_7 THEME_ANSI_8 THEME_ANSI_9 THEME_ANSI_10 THEME_ANSI_11 THEME_ANSI_12 THEME_ANSI_13 THEME_ANSI_14 THEME_ANSI_15"


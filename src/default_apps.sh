# shellcheck extended-analysis=false
# --- default apps (#a5-browser-mail): one browser and one mail app, Firefox and Thunderbird, installed with the desktop
# where the person keeps them, in the theme's colors. This module names them and no other does; lib/default_apps.py is
# what touches a profile, and says there which ones. Nothing is written system-wide: no policy, no autoconfig
# sets: DEFAULT_APPS DEFAULT_APPS_PY DEFAULT_EDITOR LINK_SCHEMES
# reads: CONFIG LANG_PICK MIMEAPPS MODE PM REPO ROOT STATE_DIR TAB TMP
DEFAULT_APPS='firefox thunderbird'
DEFAULT_EDITOR=mousepad   # installed with the desktop as they are, with no row of its own: its look is src/editor.sh's
DEFAULT_APPS_PY=$REPO/lib/default_apps.py
LINK_SCHEMES='firefox:http firefox:https thunderbird:mailto'   # what is handed to each, and nothing else (rule 5)
default_app_name() { case $1 in firefox) echo firefox ;; thunderbird) echo thunderbird ;; mousepad) echo mousepad ;; esac; }   # default_app_name APP -> its name as a person reads it
default_app_wanted() {   # default_app_wanted APP -> 0 when the person keeps it: the browser's or the mail's row of on
    desktop_wanted || return 1
    case $1 in firefox) [ "$DESKTOP_BROWSER" = yes ] ;; thunderbird) [ "$DESKTOP_MAIL" = yes ] ;; mousepad) ;; esac
}
default_app_package() { case $1 in firefox) printf '%s' "$PKG_BROWSER" ;; thunderbird) printf '%s' "$PKG_MAIL" ;; mousepad) printf '%s' "$PKG_EDITOR" ;; esac; }   # default_app_package APP -> the family's packages, after pm_detect
default_app_py() {   # default_app_py VERB APP [on|off] -> _dad what it did and _daw why not; 1 when it was refused or failed
    mkdir_private "$STATE_DIR"
    _das=0
    _daj=$(python3 -I "$DEFAULT_APPS_PY" "$@" --home="$HOME" --config="${XDG_CONFIG_HOME:-$HOME/.config}" --state="$STATE_DIR" \
        --data="$REPO/template/default-apps" --root="${ROOT:-/}" --bg="#${HEX_BG:-}" --fg="#${HEX_FG:-}" --accent="#${HEX_ACCENT:-}" \
        --mono="$(default_apps_mono)" --lang="${LANG_PICK:-auto}" 2>/dev/null) || _das=1
    _dad=$(printf '%s' "$_daj" | jq -r '.did // "failed"' 2>/dev/null) || _dad=''
    _daw=$(printf '%s' "$_daj" | jq -r '.why // ""' 2>/dev/null | scrub_text) || _daw=''
    [ -n "$_dad" ] || { _dad=failed; _das=1; }
    return "$_das"
}
default_apps_read() {   # -> $TMP/default-apps: APP, can, follows and why not as a code, a line for each, both read at once
    python3 -I "$DEFAULT_APPS_PY" list --home="$HOME" --config="${XDG_CONFIG_HOME:-$HOME/.config}" --state="$STATE_DIR" --root="${ROOT:-/}" > "$TMP/default-apps" 2>/dev/null || :
}
default_app_why() {   # default_app_why CODE -> lib/default_apps.py's reason as a sentence; a system's own error as it is
    case $1 in
        '') ;;
        not-installed) tl 'it is not installed' ;;
        taken) tl 'it has a profile of yours' ;;
        no-profile) tl 'it has no profile yet: open it once first' ;;
        gone) tl 'its profile is gone' ;;
        open) tl 'it is open: close it first' ;;
        yours) tl 'its profile has a stylesheet of your own' ;;
        several) tl 'it has more than one profile, or no default one' ;;
        unreadable) tl 'its list of profiles cannot be read' ;;
        outside|link) tl 'its profile is not a plain folder in its own place' ;;
        color) tl 'the theme has a color that is not #rrggbb' ;;
        *) printf '%s' "$1" ;;
    esac
}
default_apps_mono() {   # -> the terminal's face, where the system lists it; else nothing, and the apps keep their own
    _dam=${FONT%%:*}
    ! command -v fc-list >/dev/null 2>&1 || ! fc-list : family 2>/dev/null | tr ',' '\n' | grep -qxF "$_dam" || printf '%s' "$_dam"
}
default_apps_ask() { for _dak in DESKTOP_BROWSER DESKTOP_MAIL; do grep -q "^$_dak=" "$CONFIG" 2>/dev/null || eval "$_dak=yes"; done; }   # on desktop asks for both, unless the config says no to one
default_apps_asked() { ( config_load; default_apps_ask; DESKTOP=sway; for _daa in $DEFAULT_APPS $DEFAULT_EDITOR; do ! default_app_wanted "$_daa" || default_app_package "$_daa"; echo; done ) 2>/dev/null | paste -sd ' ' -; }   # -> the packages on desktop names before its question
# shellcheck disable=SC2086   # the editor's packages, a word each
default_apps_install() {   # on, after the desktop's packages: each one kept, by itself, so that one a family cannot give stops nothing
    for _dai_app in $DEFAULT_APPS $DEFAULT_EDITOR; do
        default_app_wanted "$_dai_app" || continue
        _dap=$(default_app_package "$_dai_app"); _dan=$(default_app_name "$_dai_app"); _dam=''
        for _dapp in $_dap; do pkg_installed "$_dapp" || _dam="$_dam${_dam:+ }$_dapp"; done   # the editor's are several: its spelling and dictionaries
        if [ -z "$_dap" ]; then row todo packages "$(tl '%s: no package for it is known here' "$_dan")"
        elif [ -z "$_dam" ]; then ok packages "$_dan"
        elif [ "$MODE" = dry ]; then row would packages "install $_dam ($PM, sudo)"
        elif pkg_nobody; then row todo packages "$(tl '%s is still to install: spark-shell on at a terminal' "$_dan")"
        elif pkg_run pkg_install $_dam; then ok packages "$_dan"
        else row todo packages "$(tl '%s could not be installed, the rest goes on: %s' "$_dan" "$(pkg_said)")"; fi
    done
}
default_apps_apply() {   # on's desktop: a profile for each one kept, where the app has none, then the look
    [ "$MODE" != dry ] || default_apps_read
    for _daa in $DEFAULT_APPS; do
        default_app_wanted "$_daa" || continue
        if [ "$MODE" = dry ]; then
            ! grep -qx "$_daa$TAB.*${TAB}no-profile" "$TMP/default-apps" || row would look "$(tl '%s in the colors of your theme, where it has no profile yet' "$(default_app_name "$_daa")")"
            continue
        fi
        default_app_py make "$_daa" || :
        case $_dad in
            made) row render look "$(tl '%s opens in the colors of your theme' "$(default_app_name "$_daa")")" ;;
            none) [ "$_daw" = not-installed ] || ok look "$(tl '%s has a profile of yours: left as it is (spark-shell theme %s on)' "$(default_app_name "$_daa")" "$_daa")" ;;
            refused|failed) write_failed look "$(default_app_name "$_daa"): $(default_app_why "$_daw")" ;;
        esac
    done
    default_apps_wear
    default_apps_speak
}
default_apps_wear() {   # the theme's colors again in each profile whose row is on; the open apps whose colors changed are named, in a row and in $TMP/apps.open for the step's card
    if [ "$MODE" != dry ] && [ -s "$STATE_DIR/default-apps.json" ]; then
        for _daa in $DEFAULT_APPS; do
            default_app_py wear "$_daa" || :
            [ "$_dad" != worn ] || [ "$(printf '%s' "$_daj" | jq -r '.open' 2>/dev/null)" != true ] || apps_open_name "$(default_app_name "$_daa")"
            [ -z "$_daw" ] || row ok look "$(default_app_name "$_daa"): $(default_app_why "$_daw")"
        done
    fi
    apps_open_say colors   # with mousepad and mpv, named before by desktop_files
}
apps_open_name() { grep -qsxF "$1" "$TMP/apps.names" || printf '%s\n' "$1" >> "$TMP/apps.names"; }   # apps_open_name NAME -- an open app this step changed, for its card
apps_open_say() {   # apps_open_say colors|language -- the open apps named, in a row and in $TMP/apps.open for the step's card; the names taken
    [ -s "$TMP/apps.names" ] || return 0
    _aok=$1
    # shellcheck disable=SC2046   # the names, one word each
    set -- $(cat "$TMP/apps.names"); rm -f "$TMP/apps.names"
    case $# in 1) _aot=$1 ;; 2) _aot=$(tl '%s and %s' "$1" "$2") ;; *) _aot=$(tl '%s and %s more' "$1" $(($# - 1))) ;; esac
    case $_aok:$# in
        colors:1) _aob=$(tl 'new colors on its next start') ;;
        colors:*) _aob=$(tl 'new colors on their next start') ;;
        language:1) _aob=$(tl 'new language on its next start') ;;
        *) _aob=$(tl 'new language on their next start') ;;
    esac
    printf '%s\n%s\n' "$_aot" "$_aob" > "$TMP/apps.open"
    row ok look "$_aot: $_aob"
}
default_apps_open_card() {   # after a theme or language step: one card that names the open apps, which take the change on their next start; none else. A card wraps its words where a receipt line would cut them
    [ -s "$TMP/apps.open" ] || return 0
    notify_send --replaces x-spark-shell.apps "$(sed -n 1p "$TMP/apps.open")" "$(sed -n 2p "$TMP/apps.open")"
}
default_apps_speak() {   # spark-shell's language again in each profile whose row is on, written while the app is closed; an open app is named, and takes it when home starts it again (default_app_start) or at the next login
    [ "$MODE" != dry ] && [ -s "$STATE_DIR/default-apps.json" ] || return 0
    for _daa in $DEFAULT_APPS; do
        default_app_py speak "$_daa" || :
        [ -z "$_daw" ] || row ok look "$(default_app_name "$_daa"): $(default_app_why "$_daw")"
        [ "$(printf '%s' "$_daj" | jq -r '.open // false' 2>/dev/null)" != true ] || apps_open_name "$(default_app_name "$_daa")"
    done
    apps_open_say language
}
default_app_start() {   # default_app_start NAME -- before home starts an app: firefox or thunderbird, closed now, takes the language chosen while it was open
    case $(printf '%s' "$1" | tr '[:upper:]' '[:lower:]') in *firefox*) set -- firefox ;; *thunderbird*) set -- thunderbird ;; *) return 0 ;; esac
    default_app_wanted "$1" && [ -s "$STATE_DIR/default-apps.json" ] || return 0
    default_app_py speak "$1" >/dev/null 2>&1 || :
}
default_apps_off() {   # off desktop: the look gone; the apps, their profiles and what is in them stay
    [ -s "$STATE_DIR/default-apps.json" ] || return 0
    for _daa in $DEFAULT_APPS; do
        if [ "$MODE" = dry ]; then row would look "$(tl '%s in its own colors again; your profile stays' "$(default_app_name "$_daa")")"; continue; fi
        if default_app_py off "$_daa"; then row ok look "$(tl '%s in its own colors again; your profile stays' "$(default_app_name "$_daa")")"
        else write_failed look "$(default_app_name "$_daa"): $(default_app_why "$_daw")"; fi
    done
}
default_app_follows() { if default_app_py status "$1" && [ "$(printf '%s' "$_daj" | jq -r .follows)" = true ]; then echo on; else echo off; fi; }   # default_app_follows APP -> on or off
default_app_step() {   # default_app_step APP on|off -> the receipt; 1 when refused
    _dsn=$(default_app_name "$1")
    case ${2:-} in on|off) ;; *) echo "$(tl '%s takes on or off' "$1")"; return 1 ;; esac
    desktop_wanted || { echo "$_dsn: $(tl 'it follows the theme on the desktop: spark-shell on desktop')"; return 1; }
    theme_load >/dev/null 2>&1 || :
    default_app_py follow "$1" "$2" || { echo "$_dsn: $(default_app_why "$_daw")"; return 1; }
    case $_dad:$2 in
        kept:*) echo "$(tl '%s is %s already' "$(tl '%s follows the theme' "$_dsn")" "$(tl "$2")")"; return 1 ;;
        *:on) echo "$(tl '%s follows the theme from the next time it opens' "$_dsn")" ;;
        *) echo "$(tl '%s has its own colors from the next time it opens' "$_dsn")" ;;
    esac
}
default_apps_rows() {   # the theme page's rows: one for each that is installed; a row that cannot be turned on says why in place of its switch
    desktop_wanted || return 0
    [ -s "$TMP/default-apps" ] || default_apps_read
    while IFS=$TAB read -r _daa _dac _daf _daw; do
        [ "$_daw" = not-installed ] || printf -- '-\t%s\tshow\tapps||||app-%s\n' "$(default_app_name "$_daa")" "$_daa"
    done < "$TMP/default-apps"
}
default_apps_now() {   # -> APP, can, follows and why not in words, a line for each with tabs between, read now: those rows' steps
    default_apps_read
    while IFS=$TAB read -r _daa _dac _daf _daw; do printf '%s\t%s\t%s\t%s\n' "$_daa" "$_dac" "$_daf" "$(default_app_why "$_daw")"; done < "$TMP/default-apps"
}
default_apps_links() {   # -> the lines of mimeapps.list that give ours the links, each only where no other app here takes that kind
    for _dls in $LINK_SCHEMES; do
        default_app_wanted "${_dls%%:*}" || continue
        _dlt=x-scheme-handler/${_dls#*:}; _dlo=''; _dlm=''
        case ${_dls%%:*} in firefox) _dlg='*[Ff]irefox*' ;; *) _dlg='*[Tt]hunderbird*' ;; esac
        for _dld in "${ROOT:-}"/usr/local/share/applications "${ROOT:-}"/usr/share/applications "${ROOT:-}"/var/lib/snapd/desktop/applications "${ROOT:-}"/var/lib/flatpak/exports/share/applications "${MIMEAPPS%/*}"; do
            for _dlf in "$_dld"/*.desktop; do
                grep -qs "^MimeType=.*$_dlt\(;\|$\)" "$_dlf" || continue
                # shellcheck disable=SC2254   # a pattern, on purpose
                case ${_dlf##*/} in $_dlg) [ -n "$_dlo" ] || _dlo=${_dlf##*/} ;; *[Ff]irefox*|*[Tt]hunderbird*) ;; *) _dlm=1 ;; esac   # Firefox says it takes mail too: one of ours is never another app
            done
        done
        # given once, ours stays when another app comes later: that one's own question moves it
        [ -z "$_dlo" ] || { [ -n "$_dlm" ] && ! grep -qsxF "$_dlt=$_dlo" "$MIMEAPPS"; } || printf '%s=%s\n' "$_dlt" "$_dlo"
    done
}
link_attaches() {   # link_attaches ADDRESS -> 0 for a mail address with a field that attaches a file of this machine, or one spelled in % to hide its name: xdg-email would attach it
    printf '%s\n' "$1" | LC_ALL=C awk '{ $0 = tolower($0); if (!/^mailto:/ || !sub(/^[^?]*\?/, "")) exit 1
        n = split($0, f, /[&?;]/); for (i = 1; i <= n; i++) { sub(/=.*/, "", f[i]); if (f[i] ~ /attach|%/) exit 0 }; exit 1 }'
}
link_open() {   # link_open ADDRESS -- a web or mail address from the terminal to the person's app, as one argument; a file, data or script address, a mail with a file attached, or any other, opens nothing
    case ${1:-} in
        *[[:cntrl:][:space:]]*) ;;
        [Hh][Tt][Tt][Pp]://?*|[Hh][Tt][Tt][Pp][Ss]://?*|[Mm][Aa][Ii][Ll][Tt][Oo]:?*)
            ! link_attaches "$1" || { echo "$(tl 'a link cannot attach a file to a mail')" >&2; return 1; }
            # shellcheck disable=SC2046   # the language's words (lang_env), split on purpose
            ( apart env $(lang_env) xdg-open "$1" >/dev/null 2>&1 </dev/null & ); return 0 ;;
    esac
    echo "$(tl 'only a web or a mail address opens from here')" >&2
    return 1
}

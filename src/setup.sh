# shellcheck extended-analysis=false
# --- setup: on, off, status and check
# sets: LAYOUT_SEEN LETTERS_AWK SEEN
# reads: APPS CONFIG CONFIG_DIR DESKTOP_RENDERED DIALOG_BIN DIALOG_URL DISTRO FAMILIES_SAID LANG_FN LAYOUTS_DIR LOGIN_ETC LOGIN_LOCALE MICRO_RENDERED MODE NEON NEON_OLD NEON_SIZE NEON_VERSION OS PKG_GUARD PLAN_SHOWN PM PROGRAMS_SIZE PROVIDE_SECTIONS RENDERED REPO SCREENS_CONF SEMANTIC_MODEL SEMANTIC_SIZE SPARK_CONFIG_DIR TERM_NAME THEME_ENV TMP VERBOSE VOICE_SIZE WM_NAME YES
# `on` is the terminal seat, `on desktop` the seat and the desktop; `off
# desktop` takes the desktop back, `off` everything. The nouns are desktop
# and login; any other word is refused before a thing is touched.
noun_ok() {   # noun_ok on|off [WORD...]
    [ $# -gt 1 ] || return 0
    [ "$*" != "$1 desktop" ] && [ "$*" != "$1 login" ] || return 0
    [ "$*" != "on terminal" ] || return 0
    _v=$1; shift; _w=$*
    case $_w in *[!\ ]*) ;; *) _w="an empty word" ;; esac
    [ "$_v" != on ] || { echo "$(tl 'spark-shell on: %s is not known here (only desktop, login and terminal are)' "$_w")"; exit 1; }
    echo "$(tl 'spark-shell %s: %s is not known here (only desktop and login are)' "$_v" "$_w")"; exit 1
}
# on, on desktop and quiet boot on say what they change and ask first;
# --yes skips the question, --dry-run never asks. With no terminal and no
# --yes: one line and exit 1. The suite answers through stdin with
# SPARK_SHELL_TEST_TTY set.
asks() { [ "$MODE" = apply ] && [ "$YES" = 0 ]; }   # will this run ask?
ask_terminal() {   # before a word is printed: no terminal, one line and exit 1
    [ -t 0 ] || [ -n "${SPARK_SHELL_TEST_TTY:-}" ] || { echo "spark-shell: no terminal to ask on -- add --yes to go ahead"; exit 1; }
}
ask_continue() {   # the question; anything but y or yes stops here, nothing changed
    printf '\n%s' "$(tl 'Continue? [y/N] ')"
    if ! IFS= read -r _ans; then echo; _ans=''; fi
    ! answer_yes "$_ans" || return 0
    setup_cancel
}
setup_cancel() {
    case ${SPARK_SHELL_MOVED:-} in v*) echo "$(tl 'stopped')" ;; *) echo "$(tl 'spark-shell: nothing was changed.')" ;; esac
    exit 1
}
answer_yes() { case $1 in y|Y|yes|Yes|YES|s|S|si|Si|SI|sim|Sim|SIM|"$(printf 's\303\255')") return 0 ;; esac; return 1; }   # answer_yes ANSWER -- yes, si with its accent or sim: a person answers in the language they read
# clen(s): letters, not bytes. Run under LC_ALL=C, every awk (mawk, gawk, busybox, Apple's) sees bytes; a UTF-8
# continuation byte (128 to 191) starts no letter, so it is not counted. A locale's own count differs by awk (#499)
LETTERS_AWK='BEGIN { for (b = 128; b < 192; b++) CONT[sprintf("%c", b)] = 1 }
function clen(s,  i, n) { n = 0; for (i = 1; i <= length(s); i++) if (!(substr(s, i, 1) in CONT)) n++; return n }'
label_width() {   # label_width MIN LABEL... -> the column the labels' text starts at: the longest label and a space, MIN at least
    _lwm=$1; shift
    printf '%s\n' "$@" | LC_ALL=C awk -v w="$_lwm" "$LETTERS_AWK"' { n = clen($0) + 1; if (n > w) w = n } END { print w }'
}
row_wrap() {   # row_wrap HEAD COLUMN WORDS... -- HEAD, its words from COLUMN on (one space at least), wrapped within 80 under them
    _rwh=$1; _rwc=$2; shift 2
    printf '%s\n' "$*" | LC_ALL=C awk -v h="$_rwh" -v c="$_rwc" "$LETTERS_AWK"' {
        line = h " "; n = clen(line); while (n < c) { line = line " "; n++ }
        pad = sprintf("%" n "s", ""); col = n; first = 1
        for (i = 1; i <= NF; i++) {
            if (!first && n + 1 + clen($i) > 79) { print line; line = pad; n = col; first = 1 }
            if (first) { line = line $i; n += clen($i); first = 0 } else { line = line " " $i; n += 1 + clen($i) }
        }
        print line }'
}
warn_wrap() {   # warn_wrap LABEL WORDS... -- one row of a list, its words at column 2 + WARN_W (13 unless the list set it: label_width)
    _l=$1; shift
    if [ -n "${LANG_FN:-}" ]; then _lgt="part|$_l"; ! _tr "$_lgt" || _l=$_lgt; fi   # the label in the person's language, as a row says it (#514)
    row_wrap "  $_l" $((2 + ${WARN_W:-13})) "$@"
}
on_warning_fetches() {   # the rows of what on desktop fetches besides the packages, each with its size, then what they come to: no download is a surprise
    _owf=$NEON_SIZE
    if neon_pkg >/dev/null; then warn_wrap font "Monaspace's other faces from GitHub to your fonts, $(size_mb "$NEON_SIZE"), sha256 checked"
    else warn_wrap font "Monaspace Neon $NEON_VERSION and its other faces from GitHub to your fonts, $(size_mb "$NEON_SIZE"), sha256 checked"; fi
    if ( config_load; semantic_fetches ) >/dev/null 2>&1; then
        warn_wrap search "EmbeddingGemma 2 from Hugging Face, $(size_mb "$SEMANTIC_SIZE"), sha256 checked, for the dialog's search by meaning"
        _owf=$((_owf + SEMANTIC_SIZE))
    fi
    if wallpaper_target >/dev/null 2>&1; then   # the release has builds for this machine
        if ( config_load; [ "$VOICE" != no ] && [ -z "${VOICE_ENGINE:-}" ] ) >/dev/null 2>&1; then
            warn_wrap voice "the speech models from GitHub and Hugging Face (sherpa-onnx), $(size_mb "$VOICE_SIZE"), sha256 checked, for dictation"
            _owf=$((_owf + VOICE_SIZE))
        fi
        warn_wrap programs "spark-shell's own from its release (the dialog, bar and four more), $(size_mb "$PROGRAMS_SIZE"), sha256 checked"
        _owf=$((_owf + PROGRAMS_SIZE))
    fi
    warn_wrap 'in all' "about $(lang_num "$(LC_ALL=C awk -v b="$_owf" 'BEGIN { if (b < 950000000) printf "%d MB", (b + 500000) / 1000000; else printf "%.1f GB", b / 1000000000 }')") to fetch, the packages aside"
}
on_warning_boot() {   # on_warning_boot [desktop|login] -- before the question: the login screen and quiet boot this run applies because the config holds them, not because it was asked now
    [ "$OS" != Darwin ] || return 0
    _owb=$( config_load >/dev/null 2>&1
        _owl=no; [ "${1:-}" = login ] || ! login_wanted || _owl=yes   # on login names its own above
        _owq=no; [ "$QUIET_BOOT" != yes ] || [ -n "$(boot_refusal "$(boot_shape)")" ] || _owq=yes   # a boot it cannot quiet is a skip row of the run, as before
        printf '%s %s' "$_owl" "$_owq" ) || return 0
    case $_owb in 'no no') return 0 ;; esac
    printf '\n%s\n%s\n\n' "$(tl 'spark-shell on also applies these from your config')" "$(tl '(%s); they change how this machine starts:' "$CONFIG")"
    case $_owb in yes*) warn_wrap login "$(tl 'LOGIN=yes -- the login screen on tty1 at the next boot (sudo)')" ;; esac
    case $_owb in *' yes') warn_wrap boot "$(tl 'QUIET_BOOT=yes -- no boot menu, no kernel messages (sudo)')" ;; esac
    printf '\n%s\n' "$(tl 'spark-shell off puts both back and sets them to no.')"
}
on_warning() {   # on_warning [desktop|login] -- at the very start of on: what it changes, then the question
    noun_ok on "$@"
    asks || return 0
    pm_detect
    if [ "${1:-}" = login ]; then
        [ -z "$(desktop_na)" ] || return 0   # refused next, before anything
        ask_terminal
        [ "$VERBOSE" = 1 ] || { on_screen login; return 0; }
        printf '%s\n' 'spark-shell on login changes how this machine starts:' ''
        # shellcheck disable=SC2086
        [ -z "$PKG_LOGIN$PKG_DESKTOP" ] || warn_wrap packages $PKG_LOGIN $PKG_DESKTOP '(sudo)'
        [ "$PM" != pacman ] || warn_wrap upgrade 'missing packages require a full system upgrade; pacman asks before applying it'
        warn_wrap login 'tty1 shows the login screen from the next boot'
        warn_wrap '' 'tty2 keeps the console login (Alt+F2)'
        warn_wrap files "/$LOGIN_ETC, greetd's config.toml (sudo)"
        if [ "$DISTRO" = void ]; then
            warn_wrap groups "adds $LOGIN_ACCOUNT to _seatd (sudo)"
            warn_wrap power "lets $LOGIN_ACCOUNT run reboot and poweroff, nothing else (sudo)"
        fi
        printf '\n%s\n%s\n' 'spark-shell off login puts the console login back.' 'Packages stay.'
        on_warning_boot login
        ask_continue
        return 0
    fi
    if [ "${1:-}" = desktop ]; then
        [ -z "$(desktop_na)" ] || return 0   # refused next, before anything
    fi
    ask_terminal
    # a plain on: a signed release first, then the parts as rows (src/plan.sh). A config that cannot be read says its
    # own line here, before the move: the screen reads it with no voice
    if [ $# -eq 0 ]; then _owc=$(config_load 2>&1 >/dev/null) || { printf '%s\n' "$_owc" >&2; exit 1; }; on_move; plan_screen; ask_continue; return 0; fi
    [ "$VERBOSE" = 1 ] || { on_screen "$1"; return 0; }   # the screen's rows; -v says the lists below as before (#514)
    if [ "$OS" = Darwin ]; then
        printf '%s\n' 'spark-shell replaces your shell files, installs packages and' \
            'a font, and changes the Terminal.app colors and font.' 'spark-shell on --dry-run shows every change.'
    elif [ "${1:-}" = desktop ]; then
        printf '%s\n' 'spark-shell replaces your shell files, installs packages' \
            'and changes the console colors.' 'spark-shell on desktop --dry-run shows every change.'
    else
        printf '%s\n' 'spark-shell replaces your shell files, installs packages' \
            'and changes the console colors. spark-shell on --dry-run' 'shows every change.'
    fi
    if [ "${1:-}" = desktop ]; then
        printf '\n%s\n\n' "$(tl 'spark-shell changes how this machine works:')"
        # shellcheck disable=SC2086
        [ -z "$PKG_DESKTOP$PKG_SOUND" ] || warn_wrap packages $PKG_DESKTOP $PKG_SOUND '(sudo)'
        on_warning_fetches
        warn_wrap login 'logging in on tty1 starts the desktop'
        warn_wrap '' 'Alt+F2 is a plain shell'
        if [ "$DISTRO" = void ]; then
            warn_wrap groups 'adds you to _seatd and audio (sudo)'
            warn_wrap services 'turns on seatd at boot (sudo)'
            if [ -d "$SPARK_CONFIG_DIR/sv" ]; then warn_wrap sound "PipeWire runs from boot, under spark's supervisor, and ALSA programs play through it (sudo)"
            else warn_wrap sound 'PipeWire starts with the desktop, and ALSA programs play through it (sudo)'; fi
            warn_wrap power 'lets you suspend, restart and shut down, nothing else (sudo)'
            warn_wrap drives 'lets you mount and eject USB drives (polkit, sudo)'
        fi
        printf '\n%s\n%s\n' 'spark-shell off desktop puts the login back.' 'Packages stay.'
    fi
    on_warning_boot "${1:-}"
    [ "$PM" != pacman ] || printf '\n%s\n' 'On Arch, missing packages require a full system upgrade; pacman asks first.'
    ask_continue
}
on_screen() {   # on_screen desktop|login|terminal -- before a named on's question: the plain on's rows, as the config holds them, the part named kept (#514)
    _owc=$(config_load 2>&1 >/dev/null) || { printf '%s\n' "$_owc" >&2; exit 1; }
    plan_named "$1"
    plan_rows
    ask_continue
}
boot_warning() {   # boot_warning SHAPE -- before quiet boot on: what it changes, then the question
    asks || return 0
    ask_terminal
    printf '%s\n' 'spark-shell quiet boot on changes how this machine starts:' \
        'the boot menu is hidden, and the kernel and init are silent.'
    _bws=$(screen_alone "$1")
    if [ -z "$_bws" ]; then
        echo "$(tl 'a plain boot screen shows a loading line until the login screen')"
        echo "$(tl 'it installs %s,' "$(printf '%s' "$PKG_BOOT" | sed 's/ /, /g')")"
        echo "$(tl 'adds a GRUB settings file, a GRUB script and a plymouth theme,')"
        echo "$(tl 'and runs %s and %s (sudo)' "$(screen_image "$(screen_family "$1")")" "$(grub_mkconfig "$1")")"
    else
        case $1 in
            grub) echo "$(tl 'It adds a GRUB settings file and runs update-grub (sudo).')" ;;
            uki) echo "$(tl 'It edits the kernel command line and runs mkinitcpio -P (sudo).')" ;;
            void) echo "$(tl 'It edits the GRUB settings and the runit boot files (sudo).')" ;;
            archgrub|suse) echo "$(tl 'it adds lines at the end of the GRUB settings and runs %s (sudo)' "$(grub_mkconfig "$1")")" ;;
            fedora) echo "$(tl 'it adds quiet words to every boot entry with grubby (sudo)')" ;;
        esac
        [ "$1" != uki ] || echo "$_bws."
    fi
    echo "$(tl 'spark-shell quiet boot off puts it back.')"
    ask_continue
}
cmd_on() {   # cmd_on [desktop|login|terminal]
    config_bar_words   # before any read of the config, which refuses the old codes: update's on comes here first
    on_warning "$@"
    noun_ok on "$@"
    _ont=''; [ "${1:-}" != terminal ] || { _ont=1; shift; }   # the terminal, and only the parts the config already holds
    _onu=${SPARK_SHELL_UPDATING:-}; unset SPARK_SHELL_UPDATING   # update's on: nothing it starts inherits it
    [ -z "$_ont" ] || [ "$YES" = 0 ] || boot_hold   # on terminal --yes is how update runs on, also from a release before the mark: it never writes or rebuilds the boot
    [ "${1:-}" != desktop ] || [ -z "$(desktop_na)" ] || refuse "$(desktop_na)"
    [ "${1:-}" != login ] || [ -z "$(login_na)" ] || refuse_in login "$(login_na)"
    config_load
    kb_keep   # the keyboard this account had, recorded before anything of this run (#502)
    [ $# -gt 0 ] || [ -n "$_ont" ] || [ -n "$PLAN_SHOWN" ] || plan_unseen   # a plain on with no screen: the screen's marks
    plan_take
    on_config "$@"
    sudo_upfront
    [ "$MODE" = dry ] || run_verb="on${1:+ $1}"   # from here on it acts: a stop at a failure says the ways on (run_closing)
    rows_quiet
    loud && printf '== packages\n'
    plan_step "$(tl 'the packages')"
    on_packages "$@"
    if [ "$MODE" != dry ]; then
        case ${1:-} in login) config_set LOGIN yes ;; desktop) config_set DESKTOP sway ;; esac
        plan_write
        first_desktop_pins
    fi
    config_renames; config_show_renames
    # why the desktop's packages are not in the row above
    if _dna=$(desktop_na) && [ -n "$_dna" ]; then
        [ "$DESKTOP" != sway ] || skip desktop "$_dna"
    elif ! desktop_wanted; then
        skip desktop "DESKTOP=none (the config)"
    fi
    # the font after the packages, before anything renders FONT
    plan_step "$(tl 'the terminal')"
    neon_install
    neon_move
    faces_install
    private_dirs
    # notes' category colors went with the categories (#a5-notes-on-files): the file by its exact path
    if [ -f "$CONFIG_DIR/notes-colors" ] && [ ! -L "$CONFIG_DIR/notes-colors" ]; then
        if [ "$MODE" = dry ]; then row would notes "remove ${CONFIG_DIR#"$HOME"/}/notes-colors"; else rm -f -- "$CONFIG_DIR/notes-colors" && row ok notes "${CONFIG_DIR#"$HOME"/}/notes-colors removed"; fi
    fi
    loud && printf '\n== prompt\n'
    on_prompt
    loud && printf '\n== files\n'
    tree=$(rc_tree)
    for f in $(rc_files); do
        # An update may replace a missing link, but only an explicit on takes over a personal file.
        if [ -n "$_onu" ] && { [ -e "$HOME/$f" ] || [ -L "$HOME/$f" ]; } && ! link_ours "$HOME/$f"; then continue; fi
        link_one "$tree/$f" "$HOME/$f"
    done
    theme_files   # the palette first: every render reads theme.env
    render_all
    plan_step "$(plan_system_said)"
    if desktop_wanted; then desktop_root_apply; fi
    old_greetd_off   # the login screen, handed back to getty
    if login_wanted; then login_screen_apply; elif config_chose LOGIN; then login_screen_off; fi   # never chosen here: the computer's login screen stays as it is
    # spark-shell on PATH, so the prompt can call it
    link_one "$REPO/spark-shell" "$HOME/.local/bin/spark-shell"
    loud && printf '\n== console\n'
    if [ "$THEME" = none ]; then palette_off on; fi
    console_apply
    if desktop_wanted; then
        loud && printf '\n== desktop\n'
        plan_step "$(tl 'the large downloads: the search model and voice')"
        desktop_models_apply
    fi
    if [ "$MODE" = dry ]; then
        dry_close
    else
        theme_seen
        console_now
        root_list
        if [ "$changes" -eq 0 ] && [ "$todo" -eq 0 ]; then echo "$(tl 'Nothing to do')"
        elif [ -n "$PLAN_SHOWN" ]; then plan_end
        else on_next "$@"; fi
        [ -z "$_onu" ] || on_update_builds
    fi
}
on_update_builds() {   # update's on, at its end: a build the release pins that is not in place fails the update, in one line
    _oub=$(builds_off | sed 's/:.*//' | paste -sd',' - | sed 's/,/, /g'); [ -n "$_oub" ] || return 0
    echo "$(tl 'out of date:%s' " $_oub") -- spark-shell update" >&2
    run_verb=''   # on itself finished: no "stopped there" after this line
    exit 1
}
on_next() {   # on_next [desktop|login] -- on's last words, apart from what ran above: the next step, said whole
    printf '\n%s\n' "$(tl 'open a new shell (exec $SHELL): it reads your new shell files')"
    [ "${1:-}" != desktop ] || [ "$OS" = Darwin ] || wm_session || echo "$(tl 'then log out and log in on the first console (tty1) to start the desktop')"
}
on_config() {   # on_config [desktop|login] -- LOGIN=yes or DESKTOP=sway for this run; the config is written after the packages install
    if [ "${1:-}" = login ]; then
        if [ "$LOGIN" != yes ]; then
            if [ "$MODE" = dry ]; then row would config "LOGIN=yes ($CONFIG)"; else changes=$((changes + 1)); fi
        fi
        LOGIN=yes; export LOGIN
    fi
    if [ "${1:-}" = desktop ]; then
        if [ "$DESKTOP" != sway ]; then
            if [ "$MODE" = dry ]; then row would config "DESKTOP=sway ($CONFIG)"; else changes=$((changes + 1)); fi
        fi
        DESKTOP=sway; export DESKTOP
    fi
}
on_packages() {   # on_packages [desktop|login] -- the packages row: the lists installed, or a todo; a return of 1 ends the run (set -e) before any file changes
    pm_detect
    if [ "$PM" = brew ]; then
        if ! command -v brew >/dev/null 2>&1; then
            row todo packages "Homebrew is not installed: https://brew.sh (then run again)"
        elif brew bundle check --file "$REPO/distro/brewfile" --no-upgrade >/dev/null 2>&1; then
            ok packages "distro/brewfile satisfied"
        elif need packages "brew bundle --file distro/brewfile"; then
            brew bundle --file "$REPO/distro/brewfile" --no-upgrade
            ok packages "distro/brewfile satisfied"
        fi
    elif [ -z "$PM" ]; then
        row todo packages "no package list for this Linux: spark-shell knows $FAMILIES_SAID"
    else
        missing=''
        pkgs="$PKG_SHELL $PKG_CLI $PKG_CONSOLE"
        if desktop_wanted || login_wanted; then pkgs="$pkgs $PKG_DESKTOP"; fi
        if desktop_wanted; then pkgs="$pkgs $PKG_SOUND"; fi
        # a sound server already here stays until the person chooses its replacement: pacman asks before it removes one
        if [ "$PM" = pacman ] && desktop_wanted; then
            for _pair in pulseaudio:pipewire-pulse jack2:pipewire-jack; do
                _here=${_pair%:*}; _ours=${_pair#*:}
                pkg_installed "$_here" || continue
                pkgs=$(printf '%s\n' $pkgs | grep -vx "$_ours" | paste -sd ' ' -)
                row todo sound "$_here is installed, and $_ours takes its place -- sudo pacman -S $_ours (it asks before removing $_here)"
            done
        fi
        if login_wanted; then pkgs="$pkgs $PKG_LOGIN"; fi
        # shellcheck disable=SC2086
        for p in $pkgs; do pkg_installed "$p" || missing="$missing $p"; done
        _again="spark-shell on${*:+ $*}"
        if [ -z "$missing" ]; then ok packages "installed"
        elif sudo_deferred packages "$_again" "${missing# }"; then return 0
        elif pkg_nobody; then
            # nobody to type a password: on, on desktop and on login wait for
            # their packages, before the font, the renders and the large
            # downloads (#493); on terminal goes on, as update must
            _why='sudo once'; [ "$PM" != pacman ] || _why='pacman asks before it upgrades'
            if [ "$MODE" != dry ] && [ -z "$_ont" ]; then
                row todo packages "still to install:$missing -- $_again at a terminal ($_why)"
                echo "$(tl 'spark-shell: the packages are not in; setup stopped before changing shell or desktop files.')" >&2
                return 1
            fi
            row todo packages "still to install:$missing -- $_again at a terminal ($_why); the links and renders need no root, so they go on"
        else
            _install="install$missing ($PM, sudo)"
            [ "$PM" != pacman ] || _install="full system upgrade and install$missing (pacman -Syu --needed, sudo; pacman asks first)"
            case $PM in xbps|zypper) _install="$_install; where $PM says the system must be upgraded first, $(pkg_update_said) is offered, asking first" ;; esac
            if need packages "$_install"; then
                # shellcheck disable=SC2086
                packages_install "$_again" $missing || { [ -n "$_onu" ] && [ -z "$PKG_GUARD" ]; } || return 1
            fi
        fi
    fi
}
packages_install() {   # packages_install AGAIN PACKAGE... -- the missing packages installed: where the package manager's own answer is that the system must be upgraded first, the upgrade is offered and the install tried once more, never in a loop. 1, after the row that says why, when they are not in
    _pia=$1; shift
    _pis=0; pkg_install_on "$@" || _pis=$?
    if pkg_behind "$_pis"; then
        packages_upgrade "$_pia" "$_pis" "$@" || return 1
        _pis=0; pkg_install_on "$@" || _pis=$?
    fi
    if [ "$_pis" = 0 ]; then ok packages "installed"; return 0; fi
    case $PKG_GUARD in   # its own line, printed above, says what it found
        before) packages_stop "the firewall check stopped the install before $PM was asked -- once it passes, $_pia"; return 1 ;;
        after) packages_stop "the packages are in, and the firewall check after them did not pass -- once it does, $_pia"; return 1 ;;
    esac
    _pif=$(pkg_said)
    packages_stop "$PM could not install: $*${_pif:+ ($_pif)} -- once that is fixed, $_pia"
}
packages_upgrade() {   # packages_upgrade AGAIN STATUS PACKAGE... -- the full upgrade the package manager's STATUS asks for: offered at a real terminal alone, never under --yes (update's on too), our question first and the package manager's own after it. 1 when it is not offered, not wanted, or does not finish
    _pua=$1; _pus=$2; shift 2; _puc=$(pkg_update_said)
    if [ "$YES" != 0 ] || [ ! -t 0 ]; then
        packages_stop "$PM could not install: $* -- $_puc brings this system up to its repository; $_pua at a terminal, without --yes, offers it"; return 1
    fi
    printf '%s' "$(tl '%s could not install: %s. %s brings this system up to its repository; run it now? [y/N] ' "$PM" "$*" "$_puc")"
    IFS= read -r _pun || _pun=''
    answer_yes "$_pun" || { echo "$(tl 'spark-shell: nothing was changed.')"; return 1; }
    pkg_upgrade "$_pus" && return 0
    _puf=$(pkg_said)
    packages_stop "$_puc did not finish${_puf:+ ($_puf)} -- nothing of spark-shell's was changed; once that is fixed, $_pua"
}
packages_stop() {   # packages_stop WORDS -- the packages row of an install that is not in, and the run's last line; 1. An update's
    # on goes on past a package manager's no: the tree has moved, its links and renders follow it. A typed on stops, and a
    # firewall check that stopped the install stops any run
    row todo packages "$1"
    [ -z "${_onu:-}" ] || [ -n "$PKG_GUARD" ] || return 1
    echo "$(tl 'spark-shell: package installation failed; setup stopped before changing shell or desktop files.')" >&2
    return 1
}
on_prompt() {   # the prompt row: starship from the package manager alone, nothing downloaded. A skip, not a todo: Debian's dry-run still ends in Nothing to do
    if [ "$PROMPT" != starship ]; then skip prompt "PROMPT=$PROMPT (the config): the shell's own"
    elif command -v starship >/dev/null 2>&1 || [ -x "$HOME/.local/bin/starship" ]; then
        v=$(PATH=$HOME/.local/bin:$PATH starship --version 2>/dev/null | head -1)
        ok prompt "${v:-starship} draws the prompt"
    elif starship_listed; then skip prompt "starship comes with the packages above"
    else skip prompt "no starship package here: the shell's own prompt (the rc files draw it)"
    fi
}
cmd_off() {   # cmd_off [desktop|login]
    noun_ok off "$@"
    [ "${1:-}" != desktop ] || [ -z "$(desktop_na)" ] || refuse "$(desktop_na)"
    [ "${1:-}" != login ] || [ -z "$(login_na)" ] || refuse_in login "$(login_na)"
    config_load
    [ "$OS" = Darwin ] || pm_detect
    if [ "$MODE" = dry ]; then off_would "${1:-}"; return 0; fi
    run_verb="off${1:+ $1}"   # from here on it acts: a stop at a failure says how it goes on (run_closing)
    if [ "${1:-}" = login ]; then
        config_set LOGIN no
        LOGIN=no; export LOGIN
        login_screen_off
        off_keeps
        return 0
    fi
    if [ "${1:-}" = desktop ]; then
        config_set DESKTOP none
        DESKTOP=none; export DESKTOP
        off_boot_keys LOGIN   # the login screen exists only to start this desktop: it goes with it
        # shellcheck disable=SC2046   # a list of paths, a word each
        hand_back $(off_renders desktop)
        user_dirs_off
        mimeapps_off
        mozilla_hand_back off
        mpv_look_off
        art_stills_off
        portal_off
        pointer_off
        old_greetd_off
        login_screen_off
        seat_off
        sound_off
        light_off
        storage_off
        network_permissions_off
        wifi_keys_off
        firewall_permissions_off
        power_off
        power_sleep_off
        lock_pam_off
        accounts_off
        mcp_off
        semantic_off
        voice_off
        sparkbar_off
        memory_off
        media_off
        notify_off
        hold_off
        clipboard_off
        machine_off
        off_keeps
        return 0
    fi
    for f in $(rc_files) .local/bin/spark-shell; do   # the rc files, and spark-shell on PATH
        p=$HOME/$f
        ! link_ours "$p" || restore_one "$p"
    done
    # shellcheck disable=SC2046   # a list of paths, a word each
    hand_back $(off_renders)
    micro_hand_back
    mozilla_hand_back off
    [ "$OS" = Darwin ] || { user_dirs_off; mimeapps_off; mpv_look_off; art_stills_off; }
    portal_off
    [ "$OS" = Darwin ] || pointer_off
    old_greetd_off
    login_screen_off
    seat_off
    sound_off
    light_off
    storage_off
    network_permissions_off
    wifi_keys_off
    firewall_permissions_off
    power_off
    power_sleep_off
    lock_pam_off
    accounts_off
    mcp_off
    semantic_off
    [ "$OS" = Darwin ] || voice_off
    [ "$OS" = Darwin ] || sparkbar_off
    [ "$OS" = Darwin ] || memory_off
    [ "$OS" = Darwin ] || media_off
    [ "$OS" = Darwin ] || notify_off
    [ "$OS" = Darwin ] || hold_off
    [ "$OS" = Darwin ] || clipboard_off
    machine_off
    pm_detect
    off_boot_keys LOGIN QUIET_LOGIN QUIET_BOOT BOOT_SCREEN
    off_desktop_key
    off_voice_key
    console_off   # the palette, the font, the login screen and the boot, as they were
    # spark's hook line survives the hand-back when spark is installed here
    hook_line=''
    case $OS in
        Darwin) [ -r "$SPARK_CONFIG_DIR/hook.zsh" ] && hook_line='[[ -r ~/.config/spark/hook.zsh ]] && source ~/.config/spark/hook.zsh   # spark: the AI at the prompt' ;;
        *) [ -r "$SPARK_CONFIG_DIR/hook.bash" ] && hook_line='[ -r ~/.config/spark/hook.bash ] && . ~/.config/spark/hook.bash   # spark: the AI at the prompt' ;;
    esac
    if [ -n "$hook_line" ]; then
        case $OS in Darwin) rcf=$HOME/.zshrc ;; *) rcf=$HOME/.bashrc ;; esac
        if ! grep -q 'config/spark/hook\.' "$rcf" 2>/dev/null; then
            printf '%s\n' "$hook_line" >> "$rcf"
            row ok rc "$rcf -- spark's hook line kept"
        fi
    fi
    console_now
    off_keeps
    echo "$(tl 'open a new shell (exec $SHELL)')"
}

off_keeps() {   # an off's last words: what it leaves on purpose, the packages and the person's own settings
    echo "packages stay installed -- the package manager removes them if you want"
    _okk=$CONFIG; [ ! -f "$SCREENS_CONF" ] || _okk=$(tl '%s and %s (your screens as you arranged them)' "$_okk" "$SCREENS_CONF")
    [ ! -f "$CONFIG" ] && [ ! -f "$SCREENS_CONF" ] || echo "$(tl 'your settings stay: %s' "$_okk")"
}
off_boot_keys() {   # off_boot_keys KEY... -- a setting that changes how the machine boots goes with what it set up: a later on, --yes among them, never brings it back unasked
    for _obk in "$@"; do
        config_is "$_obk" yes || continue
        if [ "$MODE" = dry ]; then row would config "$_obk=no ($CONFIG)"; continue; fi
        config_set "$_obk" no
        eval "$_obk=no"
    done
}
off_desktop_key() {   # a bare off hands the desktop back, so the config stops asking for one: a later on sets up the terminal alone until a person asks again
    config_is DESKTOP sway || return 0
    if [ "$MODE" = dry ]; then row would config "DESKTOP=none ($CONFIG)"; return 0; fi
    config_set DESKTOP none   # the config alone: the rest of this run still hands back the desktop it found
}
off_voice_key() {   # a bare off puts VOICE back to its default, so the next screen starts from it
    config_is VOICE no || return 0
    if [ "$MODE" = dry ]; then row would config "VOICE=yes ($CONFIG)"; return 0; fi
    config_set VOICE yes
}
off_renders() {   # off_renders [desktop] -> the renders off hands back, off desktop's alone when asked: one list for the run and its dry run
    # alsa: the bar's default card; yazi, mako and micro: renders no longer made, their .bak yours
    [ "${1:-}" = desktop ] || printf '%s ' "$RENDERED" .config/starship.toml .config/yazi/theme.toml .config/mako/config "$MICRO_RENDERED"
    printf '%s ' "$DESKTOP_RENDERED" .config/starship-foot.toml .config/alsa/asoundrc
}
link_ours() { [ -L "$1" ] && case $(readlink "$1") in "$REPO"/*) return 0 ;; *) return 1 ;; esac; }   # link_ours PATH -- a link spark-shell made: only its own is handed back
# The dry run of off: would rows, nothing touched, by the same gates as
# the real run, and every step of it: each step says its own would row.
off_would() {   # off_would [desktop|login]
    if [ "${1:-}" = login ]; then
        [ "$LOGIN" = no ] || row would config "LOGIN=no ($CONFIG)"
        login_screen_off
        dry_close
        return 0
    fi
    mcp_off
    semantic_off
    [ "$OS" = Darwin ] || voice_off
    [ "$OS" = Darwin ] || sparkbar_off
    [ "$OS" = Darwin ] || memory_off
    [ "$OS" = Darwin ] || media_off
    [ "$OS" = Darwin ] || notify_off
    [ "$OS" = Darwin ] || hold_off
    [ "$OS" = Darwin ] || clipboard_off
    ! machine_there || row would machine "remove what the desktop told spark's prompt line ($(files_home "$(machine_dir)"))"
    if [ "${1:-}" = desktop ]; then
        [ "$DESKTOP" = none ] || row would config "DESKTOP=none ($CONFIG)"
        off_boot_keys LOGIN
        list=$(off_renders desktop)
    else
        for f in $(rc_files) .local/bin/spark-shell; do
            p=$HOME/$f
            ! link_ours "$p" || row would rc "$p"
        done
        # the one write off may do: spark's hook line into the rc file it leaves
        case $OS in Darwin) hook=hook.zsh; rcf=$HOME/.zshrc ;; *) hook=hook.bash; rcf=$HOME/.bashrc ;; esac
        if [ -r "$SPARK_CONFIG_DIR/$hook" ]; then
            after=$rcf; if [ -L "$rcf" ]; then case $(readlink "$rcf") in "$REPO"/*) after=$rcf.bak ;; esac; fi
            grep -q 'config/spark/hook\.' "$after" 2>/dev/null || row would rc "$rcf -- spark's hook line kept"
        fi
        list=$(off_renders)
        micro_hand_back
        mozilla_hand_back off
    fi
    for rel in $list; do
        p=$HOME/$rel
        [ -f "$p" ] && [ ! -L "$p" ] || continue
        grep -q 'rendered by spark-shell' "$p" 2>/dev/null || [ -e "$p.bak" ] || continue
        ! yours_since "$p" || row would keep "$p -- yours since: kept beside it by its time, nothing of yours removed"
        if [ -e "$p.bak" ]; then row would restore "$p -- back from ${p##*/}.bak"
        else row would restore "$p -- removed (no ${p##*/}.bak: there was no file before)"; fi
    done
    [ "$OS" = Darwin ] || { user_dirs_off; mimeapps_off; mpv_look_off; art_stills_off; pointer_off; }
    old_greetd_off
    login_screen_off
    seat_off
    sound_off
    light_off
    storage_off
    network_permissions_off
    wifi_keys_off
    firewall_permissions_off
    power_off
    power_sleep_off
    lock_pam_off
    accounts_off
    if [ "${1:-}" != desktop ]; then off_boot_keys LOGIN QUIET_LOGIN QUIET_BOOT BOOT_SCREEN; off_desktop_key; off_voice_key; pm_detect; console_off; fi
    dry_close
}

# `spark-shell follow`, run by the login profile, re-renders the user's
# files when theme.env changed since the last render (one cksum when not).
SEEN=${XDG_STATE_HOME:-$HOME/.local/state}/spark-shell/theme.seen
theme_sum() { if [ -f "$THEME_ENV" ]; then cksum < "$THEME_ENV" | cut -d' ' -f1; else echo none; fi; }
theme_seen() { mkdir_private "$(dirname "$SEEN")"; theme_sum > "$SEEN"; }
cmd_follow() {
    config_load
    [ "$(theme_sum)" != "$(cat "$SEEN" 2>/dev/null)" ] || return 0
    theme_load
    EXPR=$(render_expr)
    for rel in $RENDERED; do render_one "$REPO/template/$rel" "$HOME/$rel" >/dev/null; done
    prompt_render >/dev/null
    if desktop_wanted; then
        for rel in $DESKTOP_RENDERED; do render_one "$REPO/template/$rel" "$HOME/$rel" >/dev/null; done
        desktop_reload >/dev/null
    fi
    n=$changes
    theme_seen
    [ "$n" -eq 0 ] || echo "$(tl 'spark-shell: %s files updated for the new palette.' "$n")"
}

# The desktop's keys are the `# key: ` sentences in the sway template, one
# source (the README carries them verbatim and the suite holds it to them).
LAYOUT_SEEN=${XDG_STATE_HOME:-$HOME/.local/state}/spark-shell/desktop.seen
layout_keys() { python3 -I "$REPO/lib/home.py" keys "$(wm_config_template)"; }
status_next() {   # the first sentence that applies, as a next row; nothing off, no row
    if [ -z "$(spark_bin)" ]; then n=spark; s="Install spark, the local AI: github.com/forgewright-ai/spark."
    elif [ -n "$(desktop_na)" ]; then return 0
    elif [ "$DESKTOP" = none ]; then [ -d /dev/dri ] || return 0; n=desktop; s="spark-shell on desktop adds the desktop."
    elif [ -n "$(desktop_tools)" ]; then n=desktop; s="spark-shell on installs $WM_NAME and $TERM_NAME."
    elif [ ! -f "$(wm_config_file)" ] || [ ! -f "$(term_config_file)" ]; then n=desktop; s="spark-shell on writes the $WM_NAME and $TERM_NAME settings."
    elif seat_needed && ! seat_ready; then n=desktop; s="spark-shell on desktop at a terminal sets up seatd (sudo once)."
    elif seat_needed && ! id -Gn | tr ' ' '\n' | grep -qx _seatd; then n=desktop; s="Log out and in again: the _seatd group takes effect at the next login."
    else return 0; fi
    printf '  next  %-16s %s\n' "$n" "$s"
}

cmd_status() {
    config_load
    tree=$(rc_tree)
    printf '%s\n' "$(tl 'spark-shell status')"
    for f in $(rc_files); do
        p=$HOME/$f
        if [ -L "$p" ] && [ "$(readlink "$p")" = "$tree/$f" ]; then s="spark-shell's"
        elif [ -L "$p" ]; then s="a symlink elsewhere"
        elif [ -f "$p" ]; then grep -q 'config/spark/hook\.' "$p" 2>/dev/null && s="yours, with spark's hook" || s="yours"
        else s="absent"; fi
        # shellcheck disable=SC2088   # the tilde is display, not a path
        printf '  rc    %-16s %s\n' "~/$f" "$s"
    done
    pm_detect
    for t in starship fzf zoxide eza bat fd; do
        tool_here "$t" && s=yes || s=no
        printf '  tool  %-16s %s\n' "$t" "$s"
    done
    theme_load || true   # the wall row below names the ground's hex
    if s=$(desktop_na) && [ -n "$s" ]; then :
    elif [ "$DESKTOP" = none ]; then s="none (spark-shell on desktop)"
    elif [ -n "$(desktop_tools)" ]; then s="$WM_NAME: not installed --$(desktop_tools) (spark-shell on desktop)"
    elif [ ! -f "$(wm_config_file)" ] || [ ! -f "$(term_config_file)" ]; then s="$WM_NAME: settings not written (spark-shell on)"
    else _fs=$(font_spec); s="$WM_NAME: ready, $TERM_NAME uses $(fc-match -f '%{family}' "$_fs" 2>/dev/null || printf '%s' "${_fs%%:*}") (log in on tty1 to start it)"; fi
    printf '  desktop %-14s %s\n' "$DESKTOP" "$s"
    status_login
    n=$(ls -A "$LAYOUTS_DIR" 2>/dev/null | wc -l | tr -d ' ')   # a saved layout opens in a terminal
    if [ "$n" -gt 0 ]; then printf '  layouts %-14s %s\n' "$n saved" "$(ls -A "$LAYOUTS_DIR" | paste -sd ',' - | sed 's/,/, /g') (spark-shell layout NAME)"
    else printf '  layouts %-14s %s\n' none 'spark-shell layout "WORDS" makes one'; fi
    if [ "$OS" != Darwin ] && [ "$DESKTOP" = sway ]; then
        if apps_marked; then printf '  apps  %-16s %s\n' "$(grep -c '^[A-Za-z0-9]' "$APPS") allowed" "$(grep '^[A-Za-z0-9]' "$APPS" | sed 's/[: ].*//' | paste -sd',' - | sed 's/,/, /g') (spark-shell apps)"
        else printf '  apps  %-16s %s\n' all "every app with a desktop entry (spark-shell apps picks the allowed apps)"; fi
        if [ "$WALLPAPER" = none ]; then printf '  wall  %-16s %s\n' none "the palette's background (spark-shell theme wallpaper PATH|default)"
        elif wall_color; then printf '  wall  %-16s %s\n' color "$WALLPAPER, a plain color; a palette with a drawing of its own replaces it"
        elif [ "$WALLPAPER" = default ]; then printf '  wall  %-16s %s\n' default "the background, the palette's own color a shade darker ($(wall_ground)); it follows the palette"
        elif wall_there; then printf '  wall  %-16s %s\n' picture "$WALLPAPER"
        else printf '  wall  %-16s %s\n' missing "$(wall_path) is missing -- the palette's background color instead"; fi
        if [ "$DESKTOP_BAR" = yes ]; then printf '  bar   %-16s %s\n' shown "$(bar_place_words "$BAR_POSITION"): $(bar_names) (spark-shell bar off --desktop hides it)"
        else printf '  bar   %-16s %s\n' hidden "spark-shell bar on --desktop shows it"; fi
    fi
    theme_load || true
    slots="accent slot ${ACCENT_SLOT:-?}, muted slot ${MUTED_SLOT:-?} (SGR 1;${ACCENT_SGR:-?} / ${MUTED_SGR:-?})"
    [ -f "$THEME_ENV" ] && printf '  theme %-16s %s\n' "${THEME:-theme.env}" "in use: $slots (spark-shell theme NAME changes it)" \
                        || printf '  theme %-16s %s\n' "${THEME:-theme.env}" "none: the terminal's own 16 colors -- $slots"
    status_console
    status_next
}

cmd_check() {   # the setup's tests, a line each in the person's language; their record, in English, kept for system's check, and the exit read from it (#514)
    : > "$TMP/check.out"; rm -f "$TMP/check.rc"
    { cmd_check_lines; echo $? > "$TMP/check.rc"; } | cat   # a subshell, as before: a check that ends the shell (set -e, exit) ends it alone and the record is still kept. The exit is never the pipe's: it is read below
    [ ! -s "$TMP/check.out" ] || system_check_keep "$TMP/check.out"
    if [ -s "$TMP/check.rc" ] && ! grep -q '^FAIL ' "$TMP/check.out"; then return 0; fi
    return 1
}
# shellcheck disable=SC2059   # with -t the detail is a catalog message, its format: the catalog check holds its placeholders
chk() {   # chk [-t] NAME ok|warn|fail DETAIL [REMEDY [ARG...]] -- a check's row; a warn names its remedy and does not fail. The
    # record ($TMP/check.out, which system's check reads: the status word, the name, "na (", " -- " and the remedy) stays
    # English; the screen says the status word and the name in the person's language, and with -t the detail too, a
    # format the ARGs fill. The remedy, a command, is never translated (#514)
    _ckt=''; [ "$1" != -t ] || { _ckt=1; shift; }
    _ckn=$1; _cks=$2; _ckd=$3; _ckr=${4:-}; shift 3; [ $# -eq 0 ] || shift
    case $_cks in ok) _ckk=ok ;; warn) _ckk=warn ;; *) _ckk=FAIL; fails=$((fails + 1)) ;; esac
    _ckw=$_ckd
    if [ -n "$_ckt" ]; then
        [ $# -eq 0 ] || _ckd=$(printf "$_ckd" "$@")
        _ckw=$(tl "$_ckw" "$@")
    fi
    case $_ckk in ok) _ckx='' ;; *) _ckx=" -- $_ckr" ;; esac
    printf '%-6s %-12s %s%s\n' "$_ckk" "$_ckn" "$_ckd" "$_ckx" >> "$TMP/check.out"
    case $_ckk:$_ckd in ok:'na ('*) [ "$VERBOSE" = 1 ] || return 0 ;; esac   # a check that does not apply: in the record, on the screen with -v alone (#514)
    if [ -z "${LANG_FN:-}" ]; then printf '%-6s %-12s %s%s\n' "$_ckk" "$_ckn" "$_ckw" "$_ckx"
    else row_said "$_ckk" "$_ckn"; printf '%s %s %s%s\n' "$_rsk" "$_rsl" "$_ckw" "$_ckx"; fi
}
cmd_check_lines() {   # the checks, a row each; false when one fails
    config_load
    fails=0
    check_rc
    check_tools
    check_look
    check_theme
    check_art
    check_font
    check_quiet
    check_desktop
    check_compositor
    check_terminal
    check_pointer
    check_saver
    check_mcp
    check_login
    check_dialog
    check_builds
    check_semantic
    check_voice
    check_hold
    check_apps
    check_bar
    check_top
    memory_check
    [ "$OS" = Darwin ] || announce_check
    if [ "$OS" != Darwin ] && [ "$DESKTOP" = sway ]; then check_graphics; sound_check; media_check; notify_check; portal_check; bt_check; storage_check; wifi_keys_check; firewall_check; power_check; fi
    [ "$fails" = 0 ]
}
check_rc() {   # the rc files are spark-shell's links
    tree=$(rc_tree)
    rc_ok=1
    for f in $(rc_files); do
        [ -L "$HOME/$f" ] && [ "$(readlink "$HOME/$f")" = "$tree/$f" ] || rc_ok=0
    done
    [ "$rc_ok" = 1 ] && chk rc ok "the rc files are spark-shell's" || chk rc fail "an rc file is not spark-shell's" "spark-shell on"
}
check_tools() {   # the tools are on PATH; starship only where a package manager has it and the config asks; ~/.local/bin too: a non-login ssh shell has no such PATH
    miss=''
    pm_detect
    tools="fzf zoxide eza bat fd"
    if [ "$PROMPT" = starship ] && starship_listed; then tools="$tools starship"; fi
    for t in $tools; do
        tool_here "$t" || miss="$miss $t"
    done
    [ -z "$miss" ] && chk tools ok "$(printf '%s' "$tools" | sed 's/ /, /g')" || chk tools fail "missing:$miss" "spark-shell on"
}
check_look() {   # render freshness: what on would write vs what is on disk
    theme_load
    EXPR=$(render_expr)
    stale=''
    for rel in $RENDERED; do
        [ -f "$HOME/$rel" ] || { stale="$stale $rel"; continue; }
        render_sed "$EXPR" "$REPO/template/$rel" > "$TMP/chk"
        cmp -s "$TMP/chk" "$HOME/$rel" || stale="$stale $rel"
    done
    [ -z "$stale" ] && chk look ok "the settings files match the palette" || chk -t look fail 'out of date:%s' "spark-shell on" "$stale"
}
check_desktop() {   # the desktop's tools and rendered files, the seat, the font
    if [ "$OS" = Darwin ]; then chk desktop ok "na (macOS)"
    elif is_wsl; then chk desktop ok "na (WSL)"
    elif [ "$DESKTOP" = none ]; then chk desktop ok "na (DESKTOP=none)"
    elif [ -n "$(desktop_tools)" ]; then chk desktop fail "missing:$(desktop_tools)" "spark-shell on"
    else
        stale=''; render_failed=''
        for rel in $DESKTOP_RENDERED; do
            [ -f "$HOME/$rel" ] || { stale="$stale $rel"; continue; }
            # a broken renderer is a check result, not a stop
            if ! (render_tmp "$REPO/template/$rel" "$TMP/chk"); then
                render_failed="$render_failed $rel"
                continue
            fi
            cmp -s "$TMP/chk" "$HOME/$rel" || stale="$stale $rel"
        done
        if [ -n "$render_failed" ]; then chk desktop fail "cannot render:$render_failed" "check python3 and desktop-keys.json"
        elif [ -n "$stale" ]; then chk -t desktop fail 'out of date:%s' "spark-shell on" "$stale"
        elif ! command -v jq >/dev/null 2>&1; then chk desktop fail "jq is missing (a layout reads the model's answer with it)" "spark-shell on"
        elif seat_needed && ! seatd_on; then chk desktop fail "seatd does not start at boot (Void has no logind)" "spark-shell on desktop"
        elif seat_needed && ! in_group _seatd "$(id -un)"; then chk desktop fail "$(id -un) is not in the _seatd group" "spark-shell on desktop"
        elif [ "$(font_spec)" != "$FONT" ]; then chk desktop warn "$NEON is not installed, so $TERM_NAME draws $NEON_OLD" "spark-shell on"
        else chk desktop ok "$WM_NAME and $TERM_NAME are installed and up to date"; fi
    fi
}
check_compositor() {   # the compositor answers
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ]; then chk compositor ok "na (no desktop)"
    elif ! wm_here; then chk compositor fail "$WM_NAME is not installed" "spark-shell on desktop"
    elif ! wm_session; then chk compositor ok "$WM_NAME: no session here (log in on tty1)"
    elif _wv=$(wm_version | jq -r '.human_readable // empty' 2>/dev/null) && [ -n "$_wv" ]; then chk compositor ok "$WM_NAME $_wv answers"
    else chk compositor warn "$WM_NAME does not answer" "log in again"; fi
}
check_terminal() {   # the terminal is here
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ]; then chk terminal ok "na (no desktop)"
    elif ! term_here; then chk terminal fail "$TERM_NAME is not installed" "spark-shell on desktop"
    else _tv=$(term_version); chk terminal ok "$TERM_NAME${_tv:+ $_tv}, pictures over sixel"; fi
}
check_pointer() {   # the spark pointer is drawn
    if [ -n "$(desktop_na)" ] || [ "$DESKTOP" = none ]; then chk pointer ok "na (no desktop)"
    elif pointer_drawn; then chk pointer ok "spark-white and spark-black are drawn; sway shows $POINTER_NAME at $POINTER_SIZE"
    elif ! pointer_can; then chk pointer warn "python3 cannot draw the spark pointer here" "install python3, then spark-shell on desktop"
    else chk pointer fail "the spark pointer is not drawn" "spark-shell on desktop"; fi
}
check_saver() {   # the idle screen's saver can run
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ]; then chk saver ok "na (no desktop)"
    elif [ "$DISPLAY_SAVER" = clock ]; then chk saver ok "the idle screen shows the clock alone"
    elif [ "$DISPLAY_SAVER" = art ]; then chk saver ok "the idle screen shows the art, the clock over it, still"
    elif saver_can; then chk saver ok "the idle screen shows the $DISPLAY_SAVER screensaver"
    else chk saver warn "python3 cannot run the $DISPLAY_SAVER screensaver: the idle screen shows the clock" "install python3, or spark-shell theme saver clock"; fi
}
check_mcp() {   # the providers are on spark's MCP list
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ]; then chk mcp ok "na (no desktop)"
    elif ! mcp_spark >/dev/null; then chk mcp ok "na (spark has no MCP list before 1.90)"
    else _mn=$(mcp_mine | wc -w | tr -d ' '); _mt=$(printf '%s' "$PROVIDE_SECTIONS" | wc -w | tr -d ' ')
        if [ "$_mn" = "$_mt" ]; then chk mcp ok "the $_mt providers are on spark's MCP list"; else chk mcp warn "$_mn of $_mt providers on spark's MCP list" "spark-shell on desktop"; fi
    fi
}
check_login() {   # the login screen takes tty1 at boot
    if [ -n "$(login_na)" ] || [ "$LOGIN" != yes ]; then chk login ok "na (the console login, LOGIN=no)"
    elif ! greetd_here; then chk login fail "greetd is not installed" "spark-shell on login"
    else
        login_render; _f=$(login_files_differ); _lu=''
        if [ -e "$TMP/login/sudoers.unread" ]; then _lg=$_f; _f=''; for _lw in $_lg; do [ "$_lw" = sudoers ] || _f="$_f $_lw"; done; _lu="; $(in_english tl 'the sudoers file was not read')"; fi   # sudo asks a password to read it (#494); check's record is English (#514)
        if [ -n "$_f" ]; then chk -t login fail 'out of date:%s' "spark-shell on login" "$_f"
        elif [ "$DISTRO" = void ] && _ld=$(login_down) && [ -n "$_ld" ]; then chk -t login warn 'the login screen does not take tty1 at boot (%s)' "rm /$_ld" "/$_ld"   # a person's own off: tty1 has its getty
        elif ! login_switched; then chk login fail "the login screen does not take tty1 at boot" "spark-shell on login"
        elif _lt=$(login_target) && [ -n "$_lt" ] && [ "$_lt" != graphical.target ]; then chk -t login fail 'the login screen starts with graphical.target, and the default target is %s' "spark-shell on login" "$_lt"
        elif [ "$DISTRO" = void ] && ! in_group _seatd "$LOGIN_ACCOUNT"; then chk login fail "$LOGIN_ACCOUNT is not in the _seatd group" "spark-shell on login"
        elif login_locale_lost; then chk login warn "the desktop starts without the language of the system: nothing in greetd's PAM stack reads /$LOGIN_LOCALE" "spark-shell on login"
        else chk login ok "the login screen takes tty1 at boot, tty2 keeps the console login$_lu"; fi
    fi
}
check_dialog() {   # home runs only the build the release pins: the same repair as at the key
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ] || [ "$DIALOG_URL" = none ] || [ -n "${SPARK_SHELL_DIALOG:-}" ] || ! dialog_target >/dev/null; then chk dialog ok "na (no release build here)"
    elif ! _crt=$(release_tag); then chk dialog ok "na (this clone is past its release)"
    elif dialog_ok; then chk dialog ok "$DIALOG_BIN, the sha256 $_crt pins"
    else chk dialog fail "not the build $_crt pins, so home will not open" "spark-shell update"; fi
}
check_builds() {   # the wallpaper's loop, the bar and the pad are the builds the release pins (the dialog's row and the memory row say theirs)
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ] || [ "$DIALOG_URL" = none ] || ! wallpaper_target >/dev/null; then chk builds ok "na (no release build here)"; return 0; fi
    _cbo=''
    for _cbl in $(builds_off); do
        case $_cbl in spark-wallpaper:*|spark-bar:*|spark-winpad:*) ;; *) continue ;; esac
        case $_cbl in *:missing) _cbw="${_cbl%%:*} is not installed" ;; *) _cbw="${_cbl%%:*} is not the build its release pins" ;; esac
        _cbo="${_cbo:+$_cbo, }$_cbw"
    done
    if [ -n "$_cbo" ]; then chk builds warn "$_cbo" "spark-shell on desktop"; else chk builds ok "the wallpaper's loop, the bar and the pad are the builds the release pins, where it pins them"; fi
}
check_semantic() {   # the model is the one spark-shell pins: read whole for its sha256 here, never as home opens
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ]; then chk semantic ok "na (no desktop)"
    elif [ -z "$(spark_bin)" ]; then chk semantic ok "na (spark is not installed)"
    elif [ "$DIALOG_SEMANTIC" = no ]; then chk semantic ok "na (DIALOG_SEMANTIC=no)"
    elif ! semantic_engine >/dev/null; then chk semantic ok "na (spark's engine is not installed)"
    elif [ ! -f "$SEMANTIC_MODEL" ]; then chk semantic fail "the model is missing" "spark-shell on"
    elif ! semantic_model_ok; then chk semantic fail "the model is not the one spark-shell pins" "spark-shell on"
    else semantic_where; _cst='not running'; ! semantic_up || _cst="running at $SEMANTIC_SOCK"; chk semantic ok "$SEMANTIC_MODEL, the sha256 spark-shell pins, $_cst"; fi
}
check_apps() {   # the allowed apps are here
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ]; then chk apps ok "na (no desktop)"
    else
        sbom_entries; ne=$(wc -l < "$TMP/entries" | tr -d ' ')
        if apps_marked; then
            gone=''
            for n in $(grep '^[A-Za-z0-9]' "$APPS" | sed 's/[: ].*//'); do layout_on_path "$n" || grep -q "^$n	" "$TMP/entries" || gone="$gone $n"; done
            [ -z "$gone" ] && chk apps ok "$(grep -c '^[A-Za-z0-9]' "$APPS") allowed apps, $ne apps installed" || chk apps fail "allowed but not here:$gone" "spark-shell apps"
        else chk apps ok "$ne apps installed, all allowed (spark-shell apps chooses)"; fi
    fi
}
check_bar() {   # spark draws the status line
    spark=$(spark_bin)
    if [ -z "$spark" ]; then chk bar ok "na (spark not found -- the status line stays empty)"
    elif "$spark" bar line >/dev/null 2>&1; then chk bar ok "spark bar line works"
    else chk bar fail "spark bar line failed" "spark check"; fi
}
check_top() {   # the bar draws its blocks
    if [ "$OS" = Darwin ] || [ "$DESKTOP" = none ]; then chk top ok "na (no desktop)"
    elif [ "$DESKTOP_BAR" != yes ]; then chk top ok "hidden (spark-shell bar on --desktop shows it)"
    elif ! command -v jq >/dev/null 2>&1; then chk top warn "jq is not installed: the bar takes no clicks" "spark-shell on"
    elif line=$(REM_LOOK=1 bar_status --once 2>/dev/null) && printf '%s' "$line" | jq -e 'type == "array" and length > 0' >/dev/null 2>&1; then
        chk top ok "the bar draws $(printf '%s' "$line" | jq -r '[.[] | select(.name != "div" and .name != "menu") | .name] | unique | join(", ")')"
    else chk top fail "spark-shell bar status draws nothing" "spark-shell on"; fi
}


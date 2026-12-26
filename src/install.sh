# shellcheck extended-analysis=false
# --- a downloaded package installed from files, after a confirmation (the security reviewer's terms A, B, D, E and H,
# and "THE CUT OF THE PACKAGE QUESTION", 2026-12-25). Only a person's Enter on the file's own row in a folder of files
# starts it (files_install, a person's step): never search, recent, notes, a link, a notification or a model. With the
# switch "run downloaded programs" off (src/accounts.sh downloads_on) home says what the file is, as the fix has it,
# and reads nothing more. On: a .deb on Debian and Ubuntu, an .rpm on Fedora and openSUSE, for an administrator, opens
# the step's window: the package read as the person (lib/package_file.py), the question, a typed yes, sudo's password,
# then root's own copy installed (lib/step_root.sh step_package). The record keeps the last 50 runs, this account's.
# sets: INSTALL_DIR
# reads: OS PANEL_SEP PM REPO STATE_DIR TAB TMP
INSTALL_DIR=$STATE_DIR/system
install_said() {   # install_said NAME -> Enter's word for a package or program file's row: install for a package of this
    # system's family while the switch is on for this account; else open
    case $OS:$PM:$(printf '%s' "$1" | tr 'A-Z' 'a-z') in
        Linux:apt:*.deb|Linux:dnf:*.rpm|Linux:zypper:*.rpm) ! downloads_on "$(id -un)" || { echo install; return 0; } ;;
    esac
    echo open
}
install_away() {   # install_away PATH -> 0 when the file is on a drive or a network folder: copied to the computer first
    _iar=$(files_root_of "$1") || return 0
    [ "$_iar" = "$(files_home_root)" ] || return 0
    case $(stat -f -c %T "$1" 2>/dev/null) in nfs*|cifs|smb*|fuse*|9p|msdos|vfat|exfat|ntfs*|iso9660|udf) return 0 ;; esac
    return 1
}
install_loading() {   # install_loading PATH -> 0 while a browser still writes it: its NAME.part or NAME.crdownload beside it, or that name
    case $1 in *.part|*.crdownload|*.download|*.partial) return 0 ;; esac
    [ -e "$1.part" ] || [ -e "$1.crdownload" ]
}
install_refused() {   # install_refused PATH KIND -> the reply row's line for the outer file the terms refuse (C2), or nothing
    _irn=$(tl 'home does not run this file'); [ "$2" != package ] || _irn=$(tl 'home does not install this file')
    if [ "$(id -u)" = 0 ]; then echo "$_irn"; return 0; fi
    if install_away "$1"; then tl 'copy this file to your computer first'; echo; return 0; fi
    if install_loading "$1"; then tl 'this file is still downloading'; echo; return 0; fi
    [ -n "$(find "$1" -prune -user "$(id -u)" ! -perm -0002 ! -perm -4000 ! -perm -2000 2>/dev/null)" ] || echo "$_irn"   # yours, no one else may write it, no set id
}
install_enter() {   # install_enter ID PATH -- a person's Enter on a package or program file's row in a folder
    # the switch first, before anything inside the file is read: off, the file is what the fix says it is
    downloads_on "$(id -un)" || { files_open_with "$1" "$2"; return 0; }
    _iek=$(python3 -I "$REPO/lib/launch.py" "$OS" "$2" --what 2>/dev/null) || _iek=''
    case $_iek in package|program) ;; *) files_open_with "$1" "$2"; return 0 ;; esac   # a renamed text: opened as the fix opens it
    _ier=$(install_refused "$2" "$_iek")
    [ -z "$_ier" ] || { provide_refuse "$1" "$_ier"; return 0; }
    if [ "$_iek" = program ]; then install_found "$1" "$2"; return 0; fi
    _iem=$(python3 -I -c 'import sys; h = open(sys.argv[1], "rb").read(21); print("deb" if h.startswith(b"!<arch>\ndebian-binary") else "rpm" if h.startswith(b"\xed\xab\xee\xdb") else "")' "$2" 2>/dev/null) || _iem=''
    case $PM in pacman|xbps|'') provide_refuse "$1" "$(tl 'home does not install package files')"; return 0 ;; esac
    case $PM:$_iem in apt:deb|dnf:rpm|zypper:rpm) ;; *:deb|*:rpm) provide_refuse "$1" "$(tl 'this package is for another system')"; return 0 ;;
        *) provide_refuse "$1" "$(tl 'home does not install this file')"; return 0 ;; esac
    step_admin || { provide_refuse "$1" "$(tl 'needs an administrator')"; return 0; }
    _ieo=$(install_window "$2") || { provide_refuse "$1" "$_ieo"; return 0; }
    install_opened "$1" "$_ieo"
}
install_opened() {   # install_opened ID LINE -- the window opened: the dialog has stepped aside and closes; none (LINE empty): its window is open already, nothing happens
    if [ -z "$2" ]; then files_result "$1" ""; return 0; fi
    rpc_result "$1" "$(jq -cn '{opened: true} | {content: [{type: "text", text: tojson}], structuredContent: ., isError: false}')"
}
install_found() {   # install_found ID PATH -- a package found inside a program file (H): read as the person, within limits,
    # never as root and never while a folder is listed; nothing of the program runs. Then the package step on it, whole
    case $PM in apt|dnf|zypper) ;; *) provide_refuse "$1" "$(tl 'home cannot install from this program yet')"; return 0 ;; esac
    step_admin || { provide_refuse "$1" "$(tl 'needs an administrator')"; return 0; }
    ! install_open "$2" || { install_opened "$1" ''; return 0; }   # its window is open: nothing more
    mkdir_private "$INSTALL_DIR"
    for _ifd in "$INSTALL_DIR"/found.*; do   # one a cut-off run left: its window gone
        [ -d "$_ifd" ] && [ ! -L "$_ifd" ] || continue
        if [ -s "$_ifd/window" ]; then ! kill -0 "$(cat "$_ifd/window")" 2>/dev/null || continue
        elif [ -z "$(find "$_ifd" -prune -mmin +2 2>/dev/null)" ]; then continue; fi
        rm -rf -- "$_ifd"
    done
    _ifo=$(umask 077; mktemp -d "$INSTALL_DIR/found.XXXXXX") || { provide_refuse "$1" "$(tl 'home could not look inside this file')"; return 0; }
    _ifx=rpm; [ "$PM" != apt ] || _ifx=deb
    _ifw=$(python3 -I "$REPO/lib/package_file.py" find "$PM" "$2" "$_ifo/package.$_ifx" 2>/dev/null) || :
    found=''; licences=''; outer_sum=''; why=''
    eval "$_ifw"   # shell words package_file.py quoted, its own names alone
    if [ -z "$found" ]; then
        rm -rf -- "$_ifo"
        case $why in
            none) provide_refuse "$1" "$(tl 'home cannot install from this program yet')" ;;
            many) provide_refuse "$1" "$(tl 'this file holds more than one package')" ;;
            wrong) provide_refuse "$1" "$(tl 'the package in this file is for another system')" ;;
            notpkg) provide_refuse "$1" "$(tl 'home does not install this file')" ;;
            *) provide_refuse "$1" "$(tl 'home could not look inside this file')" ;;
        esac
        return 0
    fi
    _ieo=$(install_window "$found" "$2" "$outer_sum" "$licences") || { rm -rf -- "$_ifo"; provide_refuse "$1" "$_ieo"; return 0; }
    install_opened "$1" "$_ieo"
}
install_words() {   # install_words FILE -- the window's words in the person's language, for lib/package_file.py
    jq -n --arg title "$(tl 'install %s')" --arg update "$(tl 'update %s from %s to %s')" --arg prompt "$(tl 'type yes to %s: ')" \
        --arg noyes "$(tl '%s is not installed without a typed yes')" --arg notpkg "$(tl 'home does not install this file')" \
        --arg arch "$(tl 'this package is for another kind of computer')" --arg already "$(tl '%s is already installed')" \
        --arg newer "$(tl 'a newer %s is installed')" --arg removes "$(tl 'this package would remove or replace software on this computer')" \
        --arg needs "$(tl 'this package needs %s, which this system cannot get')" --arg look "$(tl 'home could not look inside this file')" \
        --arg found "$(tl 'home found one package inside %s')" --arg only "$(tl "home installs that package only: the installer's own steps are skipped")" \
        --arg lic "$(tl "the maker's license was not shown, and installing may mean you accept it")" \
        --arg licf "$(tl "the maker's license was not shown, and installing may mean you accept it: %s")" \
        --arg also "$(tl 'also installs %s')" --arg more "$(tl 'and %d more')" \
        --arg signed "$(tl 'signed by %s')" --arg unsigned "$(tl 'nobody this system knows signed it')" \
        --arg origin "$(tl "home does not know where this file came from: go on only if you got it yourself from the maker's own site")" \
        --arg service "$(tl 'this adds a service that runs all the time, with full control of this computer, and starts with it: %s')" \
        --arg scripts "$(tl 'its scripts run as root and can change anything on this computer')" \
        --arg later1 "$(tl 'this system tells what else it needs only after your password,')" --arg later2 "$(tl 'and home asks again if it needs more')" \
        --arg source "$(tl 'this package would add a software source or a signing key')" \
        --arg insources "$(tl "%s is in this system's software sources -- install it from there")" '
        {title: $title, "update-title": $update, prompt: $prompt, "no-yes": $noyes, "not-package": $notpkg, "other-arch": $arch,
         already: $already, newer: $newer, removes: $removes, needs: $needs, "cannot-look": $look, found: $found, only: $only,
         licence: $lic, "licence-files": $licf, also: $also, more: $more, signed: $signed, unsigned: $unsigned,
         origin: $origin, service: $service, scripts: $scripts, "needs-later-1": $later1, "needs-later-2": $later2,
         "adds-source": $source, "in-sources": $insources}' > "$1"
}
install_app() { printf 'spark-shell-step-%s' "$(printf '%s' "$1" | cksum | cut -d' ' -f1)"; }   # install_app PATH -> the window's app id: one window a file
install_open() {   # install_open PATH -> 0 while that file's step window is open: a second Enter does nothing
    _iop=$INSTALL_DIR/$(install_app "$1").pid
    [ -s "$_iop" ] && kill -0 "$(cat "$_iop")" 2>/dev/null
}
install_window() {   # install_window PATH [OUTER OUTER-SUM LICENCES] -> one line; the step's window for the package at PATH
    wm_up || { echo "$(tl 'a terminal window needs the desktop')"; return 1; }
    _iwa=$(install_app "${2:-$1}")
    ! install_open "${2:-$1}" || { echo ''; return 0; }   # its window is open: nothing more
    mkdir_private "$INSTALL_DIR"
    _iws=$(mktemp "$INSTALL_DIR/run.XXXXXX") || { echo "$(tl 'could not open a terminal')"; return 1; }
    _iww=$(mktemp "$INSTALL_DIR/words.XXXXXX") && install_words "$_iww" || { rm -f "$_iws" "$_iww"; echo "$(tl 'could not open a terminal')"; return 1; }
    _iwf=${2:-$1}
    {
        printf '%s=%s\n' lib "$(sh_word "$REPO/lib")" root "$(sh_word "$REPO/lib/step_root.sh")" pm "$PM" pkg "$(sh_word "$1")" \
            words "$(sh_word "$_iww")" facts "$(sh_word "$_iww.facts")" app "$_iwa" pidfile "$(sh_word "$INSTALL_DIR/$_iwa.pid")" \
            logs "$(sh_word "$INSTALL_DIR/install.XXXXXX")" sgr "$(sh_word "${SPARK_ACCENT_SGR:-1}")" \
            folder "$(sh_word "$(files_home "${_iwf%/*}")")" outer "$(sh_word "${2:+${2##*/}}")" outerpath "$(sh_word "${2:-}")" founddir "$(sh_word "${2:+${1%/*}}")" outersum "$(sh_word "${3:-}")" licences "$(sh_word "${4:-}")" \
            checking "$(sh_word "$(tl 'checking what it needs')")" press "$(sh_word "$(tl 'press Enter to close')")" \
            refused "$(sh_word "$(tl 'sudo refused: nothing was changed')")" stopped "$(sh_word "$(tl 'the step stopped: earlier changes stay')")" \
            changed "$(sh_word "$(tl 'the file changed after the question: nothing was changed')")" \
            bad "$(sh_word "$(tl 'the step was given something it does not take: nothing was changed')")" \
            installing "$(sh_word "$(tl 'installing %s')")" installed "$(sh_word "$(tl '%s is installed')")" updated "$(sh_word "$(tl '%s is updated')")" \
            newservice "$(sh_word "$(tl 'it added a service that starts with the computer: %s')")" newsource "$(sh_word "$(tl 'it added a software source: %s')")" \
            newkey "$(sh_word "$(tl 'it added a signing key: %s')")" takeout "$(sh_word "$(tl 'to take it out: %s')")" \
            unfinished "$(sh_word "$(tl 'the package tool was left unfinished -- run %s')")" \
            aftersteps "$(sh_word "$(tl "if it does not work, the installer's own steps may be needed")")" \
            alsoheading "$(sh_word "$(tl 'this also installs:')")" alsoprompt "$(sh_word "$(tl 'type yes to install these too: ')")" \
            notinstalled "$(sh_word "$(tl 'nothing was installed')")" removes "$(sh_word "$(tl 'this package would remove or replace software on this computer')")" \
            addssource "$(sh_word "$(tl 'this package would add a software source or a signing key')")" \
            needs "$(sh_word "$(tl 'this package needs %s, which this system cannot get')")"
    } > "$_iws"
    : > "$TMP/call.aside"   # the dialog steps aside now (a person's step that decides first, w)
    _wr=0; win_exec "$(term_run_bare "--app-id $_iwa sh $(sh_word "$REPO/lib/install_window.sh") $_iws")" || _wr=$?
    [ "$_wr" -ne 2 ] || { rm -f "$_iws" "$_iww"; echo "$(tl 'could not open a terminal')"; return 1; }
    [ "$_wr" -eq 0 ] || { echo "$(tl 'the terminal opened no window')"; return 1; }
    : > "$TMP/opened"; echo "$(tl 'opened a terminal: %s' "$(tl 'install %s' "${_iwf##*/}")")"
}
# --- the record (E, H5): the last 50 runs of this account, kept by lib/package_file.py in the account's own state
# folder (0600); shown to the person alone: no row, list or page of it reaches a model (provide_person_ok)
install_record() { python3 -I "$REPO/lib/package_file.py" record list 2>/dev/null || echo '[]'; }   # -> the runs, newest first
install_record_count() { provide_person_ok || { echo 0; return 0; }; install_record | jq 'length'; }
install_record_rows() {   # -> the record's list: a run a row, its ending and its day
    provide_person_ok || return 1
    install_record > "$TMP/install.record"
    jq -c '.[] | [.id, .name, .ended, (.when | tostring)] | @tsv' -r "$TMP/install.record" | while IFS="$TAB" read -r _irid _irn _ire _irw; do
        case $_ire in installed) _ire=$(tl installed) ;; stopped) _ire=$(tl 'run|stopped') ;; declined) _ire=$(tl 'run|not installed') ;; *) _ire=$(tl 'installing %s' "$_irn") ;; esac
        printf '%s\t%s\t%s\t%s\n' "$_irid" "$_irn" "$_ire" "$(files_when "$_irw")"
    done | scrub_text | jq -Rn --arg sep "$PANEL_SEP" '
        def b64: @base64 | gsub("="; "") | gsub("[+]"; "-") | gsub("/"; "_");
        [inputs | split("\t") | ("system:download:" + .[0]) as $id
            | {id: $id, sign: "blank", text: .[1], tool: null, more: [], columns: [.[2], .[3]], children: null, group: null, object: true,
               line: (.[1] + " " + $sep + " " + .[2] + " " + $sep + " " + .[3]), page: ("spark-shell://system/page/" + ($id | b64))}]
        | {title: "downloaded programs", state: "", rows: ., short: []}'
}
install_record_page() {   # install_record_page ID -> a run's page: day, name, folder, the file and its sum, how it ended, how to take it out
    provide_person_ok || return 1
    case $1 in ''|*[!0-9a-f]*) return 1 ;; esac
    install_record | jq -ce --arg id "$1" '.[] | select(.id == $id)' > "$TMP/install.run" || return 1
    _irn=$(jq -r .name "$TMP/install.run"); _irw=$(jq -r .when "$TMP/install.run")
    case $(jq -r .ended "$TMP/install.run") in installed) _ire=$(tl installed) ;; stopped) _ire=$(tl 'run|stopped') ;; declined) _ire=$(tl 'run|not installed') ;; *) _ire=$(tl 'installing %s' "$_irn") ;; esac
    {
        printf '%s\t%s\n' "$(tl when)" "$(lang_date '%e %b %Y' -d "@$_irw" 2>/dev/null || lang_date '%e %b %Y' -r "$_irw" 2>/dev/null)"
        printf '%s\t%s\n' "$(tl folder)" "$(jq -r .folder "$TMP/install.run")"
        printf '%s\t%s\n' "$(tl file)" "$(jq -r '.file // empty' "$TMP/install.run")"
        printf '%s\t%s\n' sha256 "$(jq -r '.file_sum // empty' "$TMP/install.run")"
        printf '%s\t%s\n' "$(tl package)" "$_irn"
        printf '%s\t%s\n' sha256 "$(jq -r .sum "$TMP/install.run")"
        printf '%s\t%s\n' "$(tl ended)" "$_ire"
    } | page_of "$_irn" '' > "$TMP/install.page"
    _iro=$(jq -r .takeout "$TMP/install.run")
    if [ "$(jq -r .ended "$TMP/install.run")" = installed ] && [ -n "$_iro" ]; then
        jq -c --arg t "$(tl 'to take it out: %s' "$_iro" | scrub_text)" '.lines += ["", $t]' "$TMP/install.page"
    else cat "$TMP/install.page"; fi
}

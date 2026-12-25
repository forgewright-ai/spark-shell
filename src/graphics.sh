# shellcheck extended-analysis=false
# ------------------------------------------------- can this machine draw?
# sets: GPU_VENDORS
# reads: BAR_SYS DISTRO
# A graphics card newer than the kernel, Mesa or its firmware leaves sway
# nothing to draw with. Behind the login screen and a quiet boot that was
# a blank screen with no words and no menu to leave it by (a 2026 laptop
# on Debian 13). It is asked before either is turned on, and said in words
# where sway did not start.
GPU_VENDORS='0x8086 0x1002 0x10de'   # Intel, AMD, NVIDIA: a real machine's cards. Nothing is said of a virtual one
gpu_card() {   # sets GPU_CARD: driven, VENDOR:DEVICE of the first card where the kernel drives none, or nothing where no such card is
    GPU_CARD=''
    for _gpd in "$BAR_SYS"/bus/pci/devices/*; do
        _gpv=''; _gpc=''; _gpi=''
        { IFS= read -r _gpv < "$_gpd/vendor" && IFS= read -r _gpc < "$_gpd/class" && IFS= read -r _gpi < "$_gpd/device"; } 2>/dev/null || continue
        case $_gpc in 0x03*) ;; *) continue ;; esac
        case " $GPU_VENDORS " in *" $_gpv "*) ;; *) continue ;; esac
        if [ -d "$_gpd/drm" ]; then GPU_CARD=driven; return 0; fi   # the boot's plain framebuffer (simpledrm) is no child of the card
        GPU_CARD=${GPU_CARD:-${_gpv#0x}:${_gpi#0x}}
    done
}
gpu_no_draw() {   # -> 0 when sway has no renderer on any card here that this account may open; over ssh it may open none, and nothing is said
    _gnd=1
    for _gpn in "${SPARK_SHELL_DEV:-/dev}"/dri/renderD*; do
        [ -r "$_gpn" ] && [ -w "$_gpn" ] || continue
        wm_no_draw "$_gpn" || return 1
        _gnd=0
    done
    return "$_gnd"
}
gpu_ask() {   # sets GPU_SAID, once a run: why the desktop cannot draw here, or nothing where it can or nothing here can tell
    [ -z "${GPU_ASKED:-}" ] || return 0
    GPU_SAID=''
    ! wm_up || { GPU_ASKED=1; return 0; }   # it draws now: the best proof there is
    gpu_card
    case $GPU_CARD in
        '') ;;
        driven) ! gpu_no_draw || GPU_SAID=$(tl 'sway cannot draw on this graphics card with the drivers installed here') ;;
        *) GPU_SAID=$(tl 'the kernel has no driver running for this graphics card (%s)' "$GPU_CARD") ;;
    esac
    ! command -v sway >/dev/null 2>&1 || GPU_ASKED=1   # asked again once the packages bring sway
}
gpu_do() {   # -> what brings a driver
    if [ "${DISTRO:-}" = debian ]; then echo "$(tl "install a newer kernel, Mesa and graphics firmware than your release came with, and restart")"
    else echo "$(tl 'update the system (the kernel, Mesa and the graphics firmware), and restart')"; fi
}
gpu_held() {   # gpu_held PART -> 0, with a todo row, where PART would hide a machine that cannot draw
    gpu_ask
    [ -n "$GPU_SAID" ] || return 1
    row todo "$1" "$(tl 'not turned on: %s' "$GPU_SAID") -- $(gpu_do), $(tl 'then spark-shell on')"; acting=0
}
check_graphics() {   # the graphics row of check, on a desktop machine that cannot draw
    gpu_ask
    [ -z "$GPU_SAID" ] || chk graphics fail "$(GPU_ASKED=''; in_english gpu_ask; printf '%s' "$GPU_SAID")" "$(in_english gpu_do)"   # check's record is English (#514)
}
# where sway did not start: words in place of a blank screen
way_back() {   # the way to a machine that starts in text, a line each
    printf '  %s\n' "$(tl 'Ctrl+Alt+F2 opens a console login. There:')"
    printf '  %-27s %s\n' 'spark-shell check' "$(tl 'says what is wrong')" \
        'spark-shell off login' "$(tl 'takes the login screen away')" \
        'spark-shell quiet boot off' "$(tl 'brings the boot menu and its messages back')"
}
desktop_lost() {   # desktop_lost LOG -- the desktop did not start: sway's own last errors, the likely reason and the way on
    printf '\n%s\n\n' "$(tl 'spark-shell: the desktop did not start.')"
    LC_ALL=C grep -aE '\[ERROR\]|rror:' "$1" 2>/dev/null | tail -3 | scrub_text | cut -c1-200 | sed 's/^/  /' || :   # sway's log can hold a window's own name: no escape of it reaches the console; -a: a byte that is no text makes the log binary to grep, its lines unseen
    GPU_ASKED=''; gpu_ask
    [ -z "$GPU_SAID" ] || printf '\n  %s\n  %s\n' "$GPU_SAID" "$(gpu_do)"
    printf '\n  %s\n\n' "$(tl 'all it said: %s' "$1")"
    way_back
    echo
}
login_lost() {   # -> the words the login screen's session shows when sway did not start, a file of its own beside it
    printf '%s\n\n' "$(tl 'spark-shell: the login screen did not start.')"
    printf '  %s\n  %s\n\n' "$(tl 'the usual cause is a graphics card newer than the drivers here:')" "$(gpu_do)"
    way_back
}

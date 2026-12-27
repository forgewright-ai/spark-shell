# shellcheck extended-analysis=false
# --- the dialog
# sets: DIALOG_BIN DIALOG_URL PATCH_SIGNER PROGRAMS_SIZE SEMANTIC_LOG SEMANTIC_MODEL SEMANTIC_SHA256 SEMANTIC_SIZE SEMANTIC_URL WALLPAPER_BIN
# reads: MODE OS REPO STATE_DIR TMP VERBOSE
DIALOG_BIN=${XDG_DATA_HOME:-$HOME/.local/share}/spark-shell/spark-dialog
DIALOG_URL=${SPARK_SHELL_DIALOG_URL:-https://github.com/forgewright-ai/spark-shell/releases/download}   # the release assets; file:// or none in the tests
# the embedding model, pinned by its sha256 and size
SEMANTIC_URL=${SPARK_SHELL_SEMANTIC_URL:-https://huggingface.co/ggml-org/embeddinggemma-2-GGUF/resolve/6ea3e3a309d12a4779cfda98b8c19800d2d5da71/embeddinggemma-2-Q8_0.gguf}   # the tests point it at a file:// one, or none
SEMANTIC_SHA256=2188ac1deca4b77dffefd603c2776a9d76d9d74ec01841392982ebb840b09135
SEMANTIC_SIZE=309855456   # bytes, 310 MB
PROGRAMS_SIZE=8200000   # the release's own programs together (dialog, bar, pad, guard, wallpaper, ear), as v0.219's were: a round figure for the consent screen, each pinned by its sha256 alone
SEMANTIC_MODEL=${XDG_DATA_HOME:-$HOME/.local/share}/spark-shell/models/embeddinggemma-2-Q8_0.gguf
SEMANTIC_LOG=$STATE_DIR/semantic.log
semantic_where() { SEMANTIC_RUN=${XDG_RUNTIME_DIR:+$XDG_RUNTIME_DIR/spark-shell}; SEMANTIC_RUN=${SEMANTIC_RUN:-$STATE_DIR}; SEMANTIC_SOCK=$SEMANTIC_RUN/semantic.sock; SEMANTIC_PID=$SEMANTIC_RUN/semantic.pid; }   # read when asked: XDG_RUNTIME_DIR is set after this file is read
dialog_target() { case $(uname -m) in x86_64|amd64) echo x86_64-linux-gnu ;; *) return 1 ;; esac; }   # -> the release's build for this machine, or false
dialog_want_sha() {   # -> the sha256 the release tag's tree pins for this machine, or nothing
    _dk=DIALOG_SHA256_$(dialog_target | tr 'a-z-' 'A-Z_'); _rt=$(release_tag) || return 0
    git -C "$REPO" show "$_rt:component/dialog/dialog.env" 2>/dev/null | sed -n "s/^$_dk=\([0-9a-f]\{64\}\)$/\1/p"
}
sha256_of() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }
dialog_ok() { [ -x "$DIALOG_BIN" ] && _dw=$(dialog_want_sha) && [ -n "$_dw" ] && [ "$(sha256_of "$DIALOG_BIN")" = "$_dw" ]; }   # the binary in place is the one the tree pins
tag_floor() {   # tag_floor [TEST] -> the newest signed tag at or behind HEAD, one TEST holds of when it is given; false when none
    for _tf in $(git -C "$REPO" tag -l 'v[0-9]*.[0-9]*' --merged HEAD --sort=-v:refname 2>/dev/null); do
        if "${1:-tag_signed}" "$_tf"; then printf '%s\n' "$_tf"; return 0; fi
    done
    return 1
}
release_fetch_kept() { mkdir -p "$STATE_DIR" 2>/dev/null && date +%s > "$STATE_DIR/release.fetched" 2>/dev/null || :; }   # a fetch that worked: when, for updates' age
release_fetched() { git -C "$REPO" tag -l 'v[0-9]*.[0-9]*' --sort=-v:refname 2>/dev/null | sed -n 1p; }   # -> the newest release tag this clone has fetched: system's updates row (here, where git is guarded)
release_fetch_time() {   # -> when this clone last fetched, in seconds since the epoch: update's stamp of a fetch that worked, else git's
    # FETCH_HEAD where it holds lines (git empties it before it connects, so a failed fetch leaves it empty), else its refs as cloned
    _rfs=$(sed -n 1p "$STATE_DIR/release.fetched" 2>/dev/null) || _rfs=""   # none yet: a bare failure would end the provider under set -e
    case $_rfs in ''|*[!0-9]*) ;; *) echo "$_rfs"; return 0 ;; esac
    for _rft in FETCH_HEAD packed-refs HEAD; do
        _rff=$(git -C "$REPO" rev-parse --git-path "$_rft" 2>/dev/null) || continue
        case $_rff in /*) ;; *) _rff=$REPO/$_rff ;; esac
        [ -s "$_rff" ] || continue
        stat -c %Y "$_rff" 2>/dev/null || stat -f %m "$_rff" 2>/dev/null || continue; return 0
    done
    date +%s
}
clone_tag() { tag_floor || git -C "$REPO" describe --tags --abbrev=0 --match 'v[0-9]*.[0-9]*' 2>/dev/null; }   # -> the release this clone is at: the signed tag, else the nearest
clone_commit() { git -C "$REPO" rev-parse -q --verify HEAD 2>/dev/null || :; }   # -> the commit the clone is at
release_day() { _rdt=$(git -C "$REPO" log -1 --format=%ct "v$1" 2>/dev/null) && [ -n "$_rdt" ] || return 0; { lang_date '%e %b %Y' -d "@$_rdt" 2>/dev/null || lang_date '%e %b %Y' -r "$_rdt" 2>/dev/null; } | sed 's/^ *//'; }   # release_day VERSION -> the day of its tag's commit, or nothing
release_tag() {   # -> clone_tag when it pins a dialog and its sources, including the shared theme, match; false otherwise
    _rt=$(clone_tag) || return 1
    git -C "$REPO" cat-file -e "$_rt:component/dialog/dialog.env" 2>/dev/null || return 1
    git -C "$REPO" diff --quiet "$_rt" -- component/dialog component/theme component/Cargo.toml component/Cargo.lock 2>/dev/null || return 1
    printf '%s\n' "$_rt"
}
# Two kinds of key in allowed-signers, by the principal that starts a line. A release key signs any release. A patch
# key, PATCH_SIGNER, signs a patch release (vX.Y.Z) and nothing else: it lives on a machine that tags fixes by a rule
# (test/tag.sh), so a vX.Y, a gallery or any other tag it signed is no signed tag here
PATCH_SIGNER=spark-shell-patch
tag_is_release() {   # tag_is_release TAG -- vX.Y, or vX.Y.Z from 1: plain numbers, no other part. No process: a read of the rows asks it
    case $1 in v[0-9]*.[0-9]*) ;; *) return 1 ;; esac
    case ${1#v} in *[!0-9.]*|*..*|*.|*.*.*.*) return 1 ;; esac
    _tir=${1#v}; case ${_tir%%.*} in 0|[1-9]*) ;; *) return 1 ;; esac
    _tir=${_tir#*.}; case ${_tir%%.*} in 0|[1-9]*) ;; *) return 1 ;; esac
    case $_tir in *.*) case ${_tir#*.} in [1-9]*) ;; *) return 1 ;; esac ;; esac
}
tag_is_patch() { case $1 in *.*.*) tag_is_release "$1" ;; *) return 1 ;; esac; }   # tag_is_patch TAG -- vX.Y.Z
signers_release() { grep -v "^$PATCH_SIGNER " "$REPO/allowed-signers" > "$TMP/signers.release" || :; printf '%s\n' "$TMP/signers.release"; }   # -> the file of the release keys alone
signers_for() { if tag_is_patch "$1"; then printf '%s\n' "$REPO/allowed-signers"; else signers_release; fi; }   # signers_for TAG -> the file of the keys that may have signed TAG: every key for a patch release, the release keys alone for any other tag
tag_verify() { git -C "$REPO" -c gpg.format=ssh -c "gpg.ssh.allowedSignersFile=${2:-$(signers_for "$1")}" -c gpg.program=false -c gpg.openpgp.program=false -c gpg.x509.program=false verify-tag "$1"; }   # tag_verify TAG [FILE] -- by the keys allowed-signers has for a tag of its kind, or by FILE's, alone: a signature of another kind gets no program
tag_signed() {   # tag_signed TAG -> 0 when TAG is a release's name, a key in allowed-signers signed it and the tag object names itself TAG
    tag_is_release "$1" && command -v ssh-keygen >/dev/null 2>&1 && [ -f "$REPO/allowed-signers" ] || return 1
    tag_verify "$1" >/dev/null 2>&1 || return 1
    [ "$(git -C "$REPO" cat-file tag "$1" 2>/dev/null | sed -n 's/^tag //p' | sed -n 1p)" = "$1" ]
}
tag_by_release_key() { tag_verify "$1" "$(signers_release)" >/dev/null 2>&1; }   # tag_by_release_key TAG -- of a signed TAG: a release key's, not a patch key's alone
tag_behind() { git -C "$REPO" merge-base --is-ancestor "$1" "$2" 2>/dev/null; }   # tag_behind A B -- B holds the commit A
patch_base() {   # patch_base TAG -> the release TAG patches: the newest one behind it that a release key signed; false when it is of another vX.Y, or of another history than this clone's
    for _pb in $(git -C "$REPO" tag -l 'v[0-9]*.[0-9]*' --merged "refs/tags/$1" --sort=-v:refname 2>/dev/null); do
        tag_signed "$_pb" && tag_by_release_key "$_pb" || continue
        case $_pb in "${1%.*}"|"${1%.*}".*) ;; *) return 1 ;; esac
        tag_behind "refs/tags/$_pb" HEAD || tag_behind HEAD "refs/tags/$_pb" || return 1
        printf '%s\n' "$_pb"; return 0
    done
    return 1
}
tag_trusted() { tag_signed "$1" && { tag_by_release_key "$1" || patch_base "$1" >/dev/null; }; }   # tag_trusted TAG -- signed, and a patch key's is on a release of its own vX.Y
patch_fits() {   # patch_fits TAG -- of a trusted TAG: a release key's, or nothing guarded differs from the release it patches, by this tree's list (test/lane.sh): what a patch key may tag is checked here, not only where it tags
    ! tag_by_release_key "$1" || return 0
    _pfb=$(patch_base "$1") || return 1
    case $(sh "$REPO/test/lane.sh" --base "refs/tags/$_pfb" --at "refs/tags/$1" 2>/dev/null | sed -n 's/^lane=//p') in fast|standard) return 0 ;; esac
    return 1
}
# The selected programs of this account, as in desktop_apply and login_screen_apply.
# Only the small release programs belong here, never optional models or system files.
release_programs() {
    if desktop_wanted; then
        echo dialog wallpaper bar winpad
        [ "$MEMORY_GUARD" != yes ] || echo guard
        [ "$VOICE" = no ] || [ -n "${VOICE_ENGINE:-}" ] || echo ear
    elif login_wanted; then echo dialog; fi
}
release_problem() {   # release_problem PROGRAM REASON -- the reason is translated, the command stays literal
    _retry='spark-shell update'
    row todo "$1" "$2 -- $_retry"
}
release_change() (   # release_change TAG [update mode] -- a trusted release, also when repairing the current one
    _old=$(git -C "$REPO" rev-parse --verify HEAD) || return 1
    _new=$(git -C "$REPO" rev-parse --verify "refs/tags/$1^{commit}") || return 1
    _dir=${DIALOG_BIN%/*}; _stage=''; _replace=''; _moved=''
    # The old files stay linked beside the replacements until every rename succeeds.
    trap 'release_finish $?' EXIT
    trap 'exit 129' HUP; trap 'exit 130' INT; trap 'exit 143' TERM
    # First setup installs programs only after the person accepts the plan.
    _apply=${2:-}
    if [ -z "$_apply" ]; then
        if seat_on && dialog_target >/dev/null; then config_load || return 1; _apply=on
        else _apply=clone; fi
    fi
    if [ "$_apply" != clone ]; then
        _selected=$(release_programs)
        if [ -n "$_selected" ] && ! _target=$(dialog_target); then
            release_problem spark-dialog "$(tl 'not available') ($(uname -m))"; return 1
        fi
        for _part in $_selected; do
            _name=spark-$_part
            _key=$(printf '%s_SHA256_%s' "$_part" "$_target" | tr 'a-z-' 'A-Z_')
            _pin=$(git -C "$REPO" show "$_new:component/$_part/$_part.env" 2>/dev/null | sed -n "s/^$_key=\\([0-9a-f]\\{64\\}\\)$/\\1/p")
            [ -n "$_pin" ] || { release_problem "$_name" "$(tl 'not available') ($1)"; return 1; }
            _file=$_dir/$_name
            if [ -x "$_file" ] && [ -f "$_file" ] && [ "$(sha256_of "$_file")" = "$_pin" ]; then continue; fi
            if [ -z "$_stage" ]; then
                mkdir_private "$_dir" && _stage=$(mktemp -d "$_dir/.update.XXXXXXXX") || { release_problem "$_name" "$(tl 'could not save %s' "$_file")"; return 1; }
            fi
            _next=$_stage/$_name
            fetching "$_part" "$_name ($1)"
            [ "$DIALOG_URL" != none ] && fetch_to "$DIALOG_URL/$1/$_name-$_target" "$_next" || { release_problem "$_name" "$(tl 'its files could not be fetched: %s' "$1")"; return 1; }
            [ "$(sha256_of "$_next")" = "$_pin" ] || { release_problem "$_name" "$(tl 'spark-shell: invalid %s in %s' sha256 "$_name")"; return 1; }
            chmod 755 "$_next" && [ ! -L "$_file" ] && { [ ! -e "$_file" ] || { [ -f "$_file" ] && ln "$_file" "$_next.old"; }; } \
                || { release_problem "$_name" "$(tl 'could not save %s' "$_file")"; return 1; }
            _replace="$_replace $_name:$_pin"
        done
    fi
    if [ "$_old" != "$_new" ]; then
        _moved=1
        git -C "$REPO" -c advice.detachedHead=false checkout -q --detach "$_new" 2>/dev/null || { echo "$(tl 'could not move the clone to %s' "$1")" >&2; return 1; }
    fi
    for _pair in $_replace; do
        _name=${_pair%:*}; _file=$_dir/$_name
        mv -f "$_stage/$_name" "$_file" && [ -f "$_file" ] && [ -x "$_file" ] && [ "$(sha256_of "$_file")" = "${_pair#*:}" ] \
            || { release_problem "$_name" "$(tl 'could not save %s' "$_file")"; return 1; }
    done
    return 0
)
release_finish() {   # release_finish STATUS -- keep a backup if putting a program back failed
    trap '' HUP INT TERM
    _keep=''; _failed=''
    if [ "$1" != 0 ]; then
        for _pair in $_replace; do
            _name=${_pair%:*}
            # A rename within this directory either happened or left the staged file in place.
            [ ! -e "$_stage/$_name" ] || continue
            _file=$_dir/$_name
            if [ -f "$_stage/$_name.old" ]; then
                # Keep the backup until the restored file has been checked against it.
                ln "$_stage/$_name.old" "$_stage/$_name.restore.old" && mv -f "$_stage/$_name.restore.old" "$_file" \
                    && [ ! -L "$_file" ] && [ -f "$_file" ] && cmp -s "$_stage/$_name.old" "$_file" && continue
            else rm -f "$_file" && [ ! -e "$_file" ] && [ ! -L "$_file" ] && continue; fi
            _keep=1; row todo "$_name" "$(tl 'could not save %s' "$_dir/$_name") ($_stage)"
        done
        if [ -n "$_moved" ]; then
            _head=$(clone_commit)
            if [ "$_head" = "$_new" ]; then
                git -C "$REPO" checkout -q --detach "$_old" 2>/dev/null || :
                _head=$(clone_commit)
            fi
            if [ "$_head" != "$_old" ]; then
                echo "$(tl 'could not move the clone to %s' "$_old")" >&2
                _failed=1
            fi
        fi
    fi
    [ -z "$_stage" ] || [ -n "$_keep" ] || rm -rf "$_stage"
    [ -z "$_keep$_failed" ] || exit 2   # incomplete rollback: plain on must stop
}

cmd_update() {   # the clone moves forward to the newest signed tag that holds its commit; then on terminal --yes when the seat is on
    REFUSE_AS=update
    # A replaced startup file rules out running on. Both off and a terminal alone
    # can leave DESKTOP=none: advance the clone for either, leaving their files alone.
    _update=clone
    if seat_on; then _update=on; fi
    if [ "$_update" = clone ] && { config_chose DESKTOP || config_chose LOGIN; }; then
        unset DESKTOP LOGIN   # no choice inherited from a running session
        config_load
        if desktop_wanted || login_wanted; then
            _update=programs
            config_bar_words   # keep the saved undo commands working
        fi
    else
        config_bar_words   # a clone without a recorded choice still migrates old bar codes
        config_load
    fi
    command -v git >/dev/null 2>&1 || refuse "$(tl 'git is not installed')"
    command -v ssh-keygen >/dev/null 2>&1 || refuse "$(tl "ssh-keygen is not installed: a release tag's signature cannot be read (the openssh package)")"
    [ -f "$REPO/allowed-signers" ] || refuse "$(tl 'no allowed-signers beside spark-shell: not a clone of spark-shell')"
    git -C "$REPO" rev-parse --git-dir >/dev/null 2>&1 || refuse "$(tl '%s is not a git clone' "$REPO")"
    [ "$(git -C "$REPO" rev-parse --is-shallow-repository 2>/dev/null)" != true ] || refuse "the clone is shallow, and a release is checked against its history -- nothing moved; git -C $REPO fetch --unshallow gets it"
    # a tag moved on origin fails the whole fetch: it stays as first seen, and is said
    _fo=$(LC_ALL=C git -C "$REPO" fetch origin 'refs/tags/*:refs/tags/*' 2>&1) && release_fetch_kept || {
        _moved=$(printf '%s\n' "$_fo" | sed -n 's/.*\[rejected\] *\([^ ]*\) .*would clobber existing tag.*/\1/p' | paste -sd' ' -)
        if [ -z "$_moved" ] && [ "$_update" = programs ]; then
            release_problem spark-shell "$(tl 'could not fetch the tags from origin')"; return 1
        fi
        [ -n "$_moved" ] || refuse "$(tl 'could not fetch the tags from origin')"
        echo "$(tl 'spark-shell update: %s moved on origin: the copy here stays' "$_moved")"
    }
    _here=$(tag_floor tag_trusted || echo none)
    _to=''; _skipped=''; _apart=''; _fenced=''
    for _t in $(git -C "$REPO" tag -l 'v[0-9]*.[0-9]*' --sort=-v:refname); do   # a release is a dotted name: gallery-v1 is not one
        [ "$_t" != "$_here" ] || break        # newest first: the rest are behind the clone's own
        if ! tag_trusted "$_t"; then _skipped="$_skipped $_t"
        elif ! tag_behind HEAD "refs/tags/$_t"; then _apart="$_apart $_t"   # not ahead of what is here: your own commits, or another repository's release
        elif ! patch_fits "$_t"; then _fenced="$_fenced $_t"
        else _to=$_t; break; fi
    done
    if [ -z "$_to" ]; then
        if [ -z "$_skipped$_apart$_fenced" ]; then
            _past=''; [ "$_here" = none ] || [ "$(git -C "$REPO" rev-parse HEAD)" = "$(git -C "$REPO" rev-parse "refs/tags/$_here^{commit}")" ] || _past=" (this clone is past it)"
            if [ "$_here" != none ] && [ -z "$_past" ] && [ "$MODE" != dry ] && [ "$_update" != clone ]; then
                patch_fits "$_here" && git -C "$REPO" diff --quiet HEAD -- component || { echo "$(tl 'this clone stays as it is')" >&2; return 1; }
                release_change "$_here" "$_update" || return 1
                if desktop_wanted; then home_stale; fi
            fi
            echo "$(tl 'spark-shell update: at %s, the newest release%s' "$_here" "$_past")"; return 0
        fi
        [ -z "$_apart" ] || refuse "signed, but not ahead of the commit this clone is at:$_apart -- nothing moved (commits of your own? git -C $REPO log HEAD --not --tags)"
        [ -z "$_fenced" ] || refuse "a patch that changes what only a release may:$_fenced -- nothing moved"
        refuse "the releases past $_here are not signed by a key in allowed-signers:$_skipped -- nothing moved"
    fi
    # a tag is up minutes before its release: a seat moved now would find no build
    if [ "$_update" != clone ] && ! release_up "$_to"; then
        refuse "$_to is signed, but its release is not published yet -- nothing moved; try again in a few minutes"
    fi
    _by=$(tag_verify "$_to" 2>&1 | sed -n 's/.*signature for \([^ ]*\) with.*/\1/p' | sed -n 1p)
    _note="${_skipped:+ (skipped, not a signed release:$_skipped)}${_apart:+ (skipped, not ahead of this clone:$_apart)}${_fenced:+ (skipped, a patch that changes what only a release may:$_fenced)}"
    [ -z "$(git -C "$REPO" status --porcelain --untracked-files=no 2>/dev/null)" ] || refuse "the clone has changes of its own (git -C $REPO status) -- nothing moved"   # the dry run too: it says what the run would do
    if [ "$MODE" = dry ]; then
        echo "spark-shell update: would move $_here -> $_to, signed by ${_by:-a key in allowed-signers}$_note"
        ! seat_on || echo "spark-shell update: then spark-shell on terminal --yes, from $_to"
        return 0
    fi
    release_change "$_to" "$_update" || return 1
    echo "$(tl 'spark-shell update: %s, signed by %s (was %s)%s' "$_to" "${_by:-a key in allowed-signers}" "$_here" "$_note")"
    if [ "$_update" = programs ] && desktop_wanted; then home_stale; fi
    [ "$_update" = on ] && seat_on || return 0
    rm -rf "$TMP"; trap - EXIT   # an exec runs no trap
    SPARK_SHELL_UPDATING=1; export SPARK_SHELL_UPDATING   # its on ends in 1 and a line where a build the release pins is not in place
    exec "$REPO/spark-shell" on terminal --yes     # the new tree applies what the config holds, never a part it did not have
}
release_newest() {   # -> the newest release tag on origin's own branches that a key in allowed-signers signed and that fits its kind; false when none
    for _rn in $(git -C "$REPO" tag -l 'v[0-9]*.[0-9]*' --sort=-v:refname); do
        [ -n "$(git -C "$REPO" for-each-ref --contains "refs/tags/$_rn" refs/remotes 2>/dev/null)" ] || continue   # another history's tag, signed by the same key, is not this clone's
        tag_trusted "$_rn" && patch_fits "$_rn" && { printf '%s\n' "$_rn"; return 0; }
    done
    return 1
}
release_key() { tag_verify "$1" 2>&1 | sed -n 's/.*signature for \([^ ]*\) with \(.* key [^ ]*\).*/\1 (\2)/p' | sed -n 1p; }   # release_key TAG -> who signed it and the key's fingerprint: "spark-shell-release (ED25519 key SHA256:...)"
on_move() {   # before the screen of a plain on: a clean clone moves to the newest signed release, by the allowed-signers it started with, and that tree's on runs. Anything else: one line, and on goes on from the clone as it is
    [ -z "${SPARK_SHELL_MOVED:-}" ] || return 0   # the tree it moved to
    _mstay=$(tl 'this clone stays as it is')
    command -v git >/dev/null 2>&1 && command -v ssh-keygen >/dev/null 2>&1 && [ -f "$REPO/allowed-signers" ] && git -C "$REPO" rev-parse --git-dir >/dev/null 2>&1 \
        || { echo "$(tl 'spark-shell: no signed release can be checked here (git, ssh-keygen and a clone are needed): %s' "$_mstay")"; return 0; }
    [ "$(git -C "$REPO" rev-parse --is-shallow-repository 2>/dev/null)" != true ] || { echo "$(tl 'spark-shell: the clone is shallow: %s' "$_mstay")"; return 0; }
    [ -z "$(git -C "$REPO" status --porcelain --untracked-files=no 2>/dev/null)" ] || { echo "$(tl 'spark-shell: the clone has changes of its own: %s' "$_mstay")"; return 0; }
    [ -n "$(git -C "$REPO" for-each-ref --contains HEAD refs/remotes refs/tags 2>/dev/null)" ] || { echo "$(tl 'spark-shell: the clone has commits of its own: %s' "$_mstay")"; return 0; }
    LC_ALL=C git -C "$REPO" fetch -q origin '+refs/heads/*:refs/remotes/origin/*' 'refs/tags/*:refs/tags/*' >/dev/null 2>&1 && release_fetch_kept || { echo "$(tl 'spark-shell: could not fetch the releases from origin: %s' "$_mstay")"; return 0; }
    _mto=$(release_newest) || { echo "$(tl 'spark-shell: no release signed by a key in allowed-signers: %s' "$_mstay")"; return 0; }
    if _mfl=$(tag_floor tag_trusted) && ! tag_behind "refs/tags/$_mfl" "refs/tags/$_mto"; then   # never below the release this clone already holds
        echo "$(tl 'spark-shell: origin offers %s, older than %s, which this clone holds: %s' "$_mto" "$_mfl" "$_mstay")"; return 0
    fi
    _mby=$(release_key "$_mto")
    if [ "$(git -C "$REPO" rev-parse HEAD)" = "$(git -C "$REPO" rev-parse "refs/tags/$_mto^{commit}")" ]; then
        echo "$(tl 'spark-shell: at %s, signed by %s' "$_mto" "$_mby")"; return 0
    fi
    release_up "$_mto" || { echo "$(tl 'spark-shell: %s is signed, but its release is not published yet: %s' "$_mto" "$_mstay")"; return 0; }
    release_change "$_mto" || {
        [ "$?" = 1 ] || return 1   # an incomplete rollback or a cancellation
        echo "$_mstay"; return 0
    }
    echo "$(tl 'spark-shell: moved to %s, signed by %s' "$_mto" "$_mby")"
    rm -rf "$TMP"; trap - EXIT   # an exec runs no trap
    SPARK_SHELL_MOVED=$_mto; export SPARK_SHELL_MOVED
    if [ "$VERBOSE" = 1 ]; then exec "$REPO/spark-shell" on --verbose; else exec "$REPO/spark-shell" on; fi
}
release_up() {   # release_up TAG -> 0 when TAG's release is published, or there is nothing to fetch here
    # its SBOM, uploaded last, a name no release changes: the dialog's build changed its own in v0.152, and a check by that
    # name kept every older install from moving
    dialog_target >/dev/null || return 0
    [ "$DIALOG_URL" != none ] || return 0
    command -v curl >/dev/null 2>&1 || return 0
    curl -fsIL --proto '=https,file' --proto-redir '=https' -o /dev/null "$DIALOG_URL/$1/spark-dialog.cdx.json" 2>/dev/null
}
dialog_install() {   # the dialog's row of on: in place as pinned, or fetched for the signed tag and checked
    _dt=$(dialog_target) || { skip dialog "no build for $(uname -m) yet: the desktop keys open nothing"; return 0; }
    _rt=$(release_tag) || { row todo dialog "this clone is past its release: the dialog comes with the next tag"; return 0; }
    _dw=$(dialog_want_sha); [ -n "$_dw" ] || { row todo dialog "$_rt pins no build for $_dt in component/dialog/dialog.env"; return 0; }
    if dialog_ok; then ok dialog "$DIALOG_BIN, the sha256 $_rt pins"; return 0; fi
    [ "$DIALOG_URL" != none ] || { skip dialog "no release to fetch it from (SPARK_SHELL_DIALOG_URL=none)"; return 0; }
    tag_signed "$_rt" || { row todo dialog "$_rt is not signed by a key in allowed-signers: no dialog installed"; return 0; }
    command -v curl >/dev/null 2>&1 || { row todo dialog "curl is not installed: the dialog cannot be fetched (spark-shell on installs it)"; return 0; }
    need dialog "fetch spark-dialog for $_rt and check its sha256" || return 0
    _df=$TMP/spark-dialog
    fetching dialog "spark-dialog for $_rt"
    fetch_to "$DIALOG_URL/$_rt/spark-dialog-$_dt" "$_df" || { row todo dialog "could not fetch spark-dialog for $_rt -- spark-shell on again"; return 0; }
    [ "$(sha256_of "$_df")" = "$_dw" ] || { rm -f "$_df"; row todo dialog "the spark-dialog fetched for $_rt is not the one the tree pins: not installed"; return 0; }
    mkdir -p "$(dirname "$DIALOG_BIN")" && cp "$_df" "$DIALOG_BIN.new" && chmod 755 "$DIALOG_BIN.new" && mv "$DIALOG_BIN.new" "$DIALOG_BIN" \
        || { rm -f "$DIALOG_BIN.new"; row todo dialog "could not write $DIALOG_BIN -- spark-shell on again"; acting=0; return 0; }
    row ok dialog "installed for $_rt ($DIALOG_BIN), sha256 checked"
}
home_stale() {   # on desktop, after the dialog's row: a home put away (in the scratchpad) whose process runs a build an
    # update replaced is closed, so the next Super+Space opens this one; a home on screen is left as it is. Home stays
    # running while it is put away, and the opener brings that window back, so an update never reached it before a logout
    wm_up || return 0
    _hs=$(wm_tree | jq -r 'first(.. | objects | select(.app_id? == "spark-dialog" and (.scratchpad_state // "none") != "none") | "\(.id) \(.pid)")' 2>/dev/null) || return 0
    _hsi=${_hs% *}; _hsp=${_hs#* }
    case $_hsi in ''|*[!0-9]*) return 0 ;; esac
    case $_hsp in ''|*[!0-9]*) return 0 ;; esac
    case $(readlink "/proc/$_hsp/exe" 2>/dev/null) in *' (deleted)') ;; *) return 0 ;; esac
    need dialog "close home, put away with the build before, so the next one opens this build" || return 0
    if wm_act "con_id=$_hsi" kill > /dev/null 2>&1; then ok dialog "home, put away with the build before, is closed: the next one opens this build"
    else row todo dialog "home put away runs the build before, and the compositor did not close it: close home, then open it again"; acting=0; fi
}
# --- the wallpaper loop
WALLPAPER_BIN=${XDG_DATA_HOME:-$HOME/.local/share}/spark-shell/spark-wallpaper
wallpaper_target() { case $(uname -m) in x86_64|amd64) echo x86_64-linux-gnu ;; *) return 1 ;; esac; }   # -> the release's build for this machine, or false
wallpaper_release_tag() {   # -> clone_tag when it pins a wallpaper loop and component/wallpaper/ is unchanged since; false otherwise
    _plr=$(clone_tag) || return 1
    git -C "$REPO" cat-file -e "$_plr:component/wallpaper/wallpaper.env" 2>/dev/null || return 1
    git -C "$REPO" diff --quiet "$_plr" -- component/wallpaper 2>/dev/null || return 1
    printf '%s\n' "$_plr"
}
wallpaper_want_sha() {   # -> the sha256 the release tag's tree pins for this machine, or nothing
    _plk=WALLPAPER_SHA256_$(wallpaper_target | tr 'a-z-' 'A-Z_'); _plr=$(wallpaper_release_tag) || return 0
    git -C "$REPO" show "$_plr:component/wallpaper/wallpaper.env" 2>/dev/null | sed -n "s/^$_plk=\([0-9a-f]\{64\}\)$/\1/p"
}
wallpaper_ok() { [ -x "$WALLPAPER_BIN" ] && _plw=$(wallpaper_want_sha) && [ -n "$_plw" ] && [ "$(sha256_of "$WALLPAPER_BIN")" = "$_plw" ]; }   # the binary in place is the one the tree pins
wallpaper_cmd() { [ -n "${SPARK_SHELL_WALLPAPER:-}" ] || SPARK_SHELL_WALLPAPER=${SPARK_SHELL_PLAYER:-}; if [ -n "${SPARK_SHELL_WALLPAPER:-}" ]; then [ -x "$SPARK_SHELL_WALLPAPER" ] && printf '%s' "$SPARK_SHELL_WALLPAPER"; elif wallpaper_ok; then printf '%s' "$WALLPAPER_BIN"; else return 1; fi; }   # -> SPARK_SHELL_WALLPAPER (another build, as it is), else the pinned player; false when none
wallpaper_install() {   # the wallpaper loop's row of on desktop: in place as pinned, or fetched for the signed tag and checked
    _plt=$(wallpaper_target) || { skip motion "no spark-wallpaper built for $(uname -m) yet: the wallpaper stays still"; return 0; }
    _plr=$(wallpaper_release_tag) || { row todo motion "this clone is past its release: spark-wallpaper comes with the next tag"; return 0; }
    _plw=$(wallpaper_want_sha); [ -n "$_plw" ] || { skip motion "$_plr pins no spark-wallpaper: the wallpaper stays still"; return 0; }
    if wallpaper_ok; then ok motion "$WALLPAPER_BIN, the sha256 $_plr pins"; return 0; fi
    [ "$DIALOG_URL" != none ] || { skip motion "no release to fetch it from (SPARK_SHELL_DIALOG_URL=none)"; return 0; }
    tag_signed "$_plr" || { row todo motion "$_plr is not signed by a key in allowed-signers: spark-wallpaper not installed"; return 0; }
    command -v curl >/dev/null 2>&1 || { row todo motion "curl is not installed: spark-wallpaper cannot be fetched (spark-shell on installs it)"; return 0; }
    need motion "fetch spark-wallpaper for $_plr and check its sha256" || return 0
    _plf=$TMP/spark-wallpaper
    fetching motion "spark-wallpaper for $_plr"
    fetch_to "$DIALOG_URL/$_plr/spark-wallpaper-$_plt" "$_plf" || { row todo motion "could not fetch spark-wallpaper for $_plr -- spark-shell on desktop again"; return 0; }
    [ "$(sha256_of "$_plf")" = "$_plw" ] || { rm -f "$_plf"; row todo motion "the spark-wallpaper fetched for $_plr is not the one the tree pins: not installed"; return 0; }
    mkdir -p "$(dirname "$WALLPAPER_BIN")" && cp "$_plf" "$WALLPAPER_BIN.new" && chmod 755 "$WALLPAPER_BIN.new" && mv "$WALLPAPER_BIN.new" "$WALLPAPER_BIN" \
        || { rm -f "$WALLPAPER_BIN.new"; row todo motion "could not write $WALLPAPER_BIN -- spark-shell on again"; acting=0; return 0; }
    row ok motion "spark-wallpaper installed for $_plr ($WALLPAPER_BIN), sha256 checked"
}
# The look for a home that is open: the dialog reads the file when it changes and wears it, whoever changed the theme
# (the prompt, a key, the bar, another section). A line a key: the colors as a theme step's answer gives them (six hex
# digits), the glyph family, the text's face in pango's words at home's own size, as cmd_dialog passes it, and its opening and closing as
# a theme step's answer names them (a folder, draw: and a piece, or nothing for none): home closed with the old theme's.
dialog_look_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-dialog.look"; }
dialog_look_lines() {
    printf 'HEX_FG=%s\nHEX_ACCENT=%s\nPANEL_MUTED=%s\nPANEL_BG=%s\nPANEL_HI=%s\nPANEL_BAND=%s\n' "$HEX_FG" "$HEX_ACCENT" "$PANEL_MUTED" "$PANEL_BG" "$PANEL_HI" "$PANEL_BAND"
    _dli=0; while [ "$_dli" -le 15 ]; do eval "printf 'HEX_ANSI_%s=%s\n' \"\$_dli\" \"\${HEX_ANSI_$_dli:-}\""; _dli=$((_dli + 1)); done
    printf 'GLYPH_FAMILY=%s\nFONT=%s\nTRANSITIONS=%s\n' "$(bar_style GLYPH_FAMILY stone)" "$(home_font)" "$(dialog_transitions 2>/dev/null | head -n 1)"
}
dialog_look() {   # the file written in one step from the theme and the config as they are now; quiet where it cannot be: home keeps the look it has
    [ "$MODE" = apply ] && [ "$OS" != Darwin ] || return 0
    ( theme_load 2>/dev/null || :; write_whole "$(dialog_look_file)" dialog_look_lines ) >/dev/null 2>&1 || :
}


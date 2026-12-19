#!/bin/sh
# test/gate.sh -- every check CI runs, on this machine, before a push (#155):
# the lint job's (privacy over the tree, ASCII docs, no hex color in a
# template, shellcheck), the dialog's (cargo fmt, clippy, test, the pty test
# against a release build), every python3 test ci.yml runs, read from ci.yml
# itself so a step added there runs here too, then the suite on this
# machine (a real Linux's is CI's, #194). One line a check; the first
# failure is named, with its log's end and its whole log kept in $TMPDIR,
# and the gate stops.
#   sh test/gate.sh           everything
#   sh test/gate.sh --quick   all but the two suites (the pre-push hook)
#   sh test/gate.sh --list    the checks, one a line; nothing runs
#   sh test/gate.sh --rust    the Rust alone, in minutes: fmt and clippy of every crate CI lints, each in its own folder
#                             so rustup takes its pinned toolchain, and the tests the gate runs; nothing that
#                             notifies or draws, so a builder runs it on the Mac before a prove (2026-12-18: a
#                             clippy run from the repo's root took the Mac's older rust and missed a lint for hours)
# Rust builds two jobs at a time unless CARGO_BUILD_JOBS says otherwise, and its
# steps are skipped under 3 GB available: a push gate's build of 16 rustc and
# 11 ld froze the box (2026-12-06). CI runs them.
set -eu
cd "$(dirname "$0")/.."
ci=.github/workflows/ci.yml
quick=''; list=''; rust_only=''
case ${1:-} in
    '') ;;
    --quick) quick=1 ;;
    --list) list=1 ;;
    --rust) rust_only=1 ;;
    *) echo "usage: sh test/gate.sh [--quick | --list | --rust]" >&2; exit 2 ;;
esac
logs=$(mktemp -d "${TMPDIR:-/tmp}/gate.XXXXXX")
trap 'rm -rf "$logs"' EXIT INT TERM
CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-2}; export CARGO_BUILD_JOBS
export SPARK_SHELL_NO_APPLY=1   # a test never touches this machine's terminal profile
# no check acts as root: on a machine whose sudo asks nothing, a test's theme step once wrote its own home into /etc/rc.local
mkdir "$logs/no-root"
for t in sudo doas; do printf '#!/bin/sh\nexit 1\n' > "$logs/no-root/$t"; chmod 755 "$logs/no-root/$t"; done
PATH=$logs/no-root:$PATH; export PATH

# the python3 tests ci.yml runs, each as written there (-I kept); dialog_pty
# takes the release build as its argument
py_tests() { grep -oE 'python3( -I)? test/[A-Za-z0-9_]+\.py' "$ci" | awk '!seen[$0]++'; }

# the MB available, or nothing where no meminfo says it (macOS): there the Rust steps always run
avail_mb() { [ -r "${GATE_PROC:-/proc}/meminfo" ] && awk '$1 == "MemAvailable:" {print int($2 / 1024); exit}' "${GATE_PROC:-/proc}/meminfo"; }
mb=$(avail_mb || true)
rust=1; [ -z "$mb" ] || [ "$mb" -ge 3072 ] || rust=''
rust_skip() { printf 'skip  the Rust steps and dialog_pty (%s MB available, under 3 GB; CI runs it)\n' "$mb"; }

checks() {
    printf '%s\n' privacy ascii templates shellcheck
    if [ -n "$rust" ]; then printf '%s\n' 'theme crate' 'keyboard crate' 'session crate' 'cargo fmt --check' 'cargo clippy' 'cargo test' 'cargo build --release'; py_tests
    else rust_skip; py_tests | grep -v 'dialog_pty\.py'; fi
    [ -n "$quick" ] || printf '%s\n' 'suite: this machine'
}
if [ -n "$list" ]; then checks; exit 0; fi

n=0
step() {   # step NAME COMMAND... -- one check: ok and on, or FAIL with the end of its log, the whole log kept, and exit 1
    n=$((n + 1))
    if "$@" > "$logs/$n.log" 2>&1; then printf 'ok    %s\n' "$_name"; return; fi
    printf 'FAIL  %s\n' "$_name"; tail -20 "$logs/$n.log" | sed 's/^/      /'
    # the logs go on exit; a failure that passes alone is read later from its kept copy
    kept=${TMPDIR:-/tmp}; kept=${kept%/}/gate-fail-$(printf '%s' "$_name" | sed 's,.*/,,; s/\.py$//; s/[^A-Za-z0-9_.-]/-/g')-$(date +%Y%m%d-%H%M%S).log
    cp "$logs/$n.log" "$kept" && printf '      the whole log: %s\n' "$kept"
    exit 1
}

# --- the Rust toolchain each crate pins, read where cargo runs. Where rustup is here it should have taken the pin,
# so another rustc stops the gate; where none is (Void's own rust on the box), the pin is not read: said, and on
rust_pin() {
    for c in theme keyboard session dialog wallpaper winpad guard ear bar; do
        pin=$(sed -n 's/^channel = "\(.*\)"$/\1/p' "component/$c/rust-toolchain.toml" 2>/dev/null) || pin=''   # set -e: a crate with no pin is not a stop
        have=$(cd "component/$c" && rustc --version 2>/dev/null | awk '{print $2}') || have=''
        [ -n "$pin" ] && [ "$have" != "$pin" ] || continue
        if command -v rustup >/dev/null 2>&1; then
            printf 'FAIL  the toolchain: rustc %s in component/%s, whose rust-toolchain.toml pins %s; rustup is here and did not take it\n' "${have:-none}" "$c" "$pin"
            printf '      (rustup toolchain install %s; and a cargo ahead of rustup'"'"'s in PATH bypasses the pin)\n' "$pin"
            exit 1
        fi
        printf 'warn  the toolchain: rustc %s here, the crates pin %s, and no rustup reads the pin; CI lints with %s\n' "${have:-none}" "$pin" "$pin"
        return 0
    done
}
# the dialog's tests write where XDG says (the audit, apps.json, the dialog's state, the vectors): a scratch home
# under the gate's logs, never the person's who runs it. HOME stays, for cargo and rustup
dialog_test() (
    h=$logs/home
    mkdir -p "$h/config" "$h/state" "$h/cache" "$h/data" "$h/run"
    chmod 700 "$h/run"
    cd component/dialog
    XDG_CONFIG_HOME=$h/config XDG_STATE_HOME=$h/state XDG_CACHE_HOME=$h/cache XDG_DATA_HOME=$h/data \
        XDG_RUNTIME_DIR=$h/run cargo test --locked
)
if [ -n "$rust_only" ]; then
    [ -n "$rust" ] || { rust_skip; exit 1; }
    rust_pin
    # fmt and clippy of each crate as ci.yml runs them; the tests only of the crates the whole gate tests here: the
    # others are the desktop's and the sound's (CI runs them). winpad is Linux's own: on macOS its Linux parts are
    # left out and clippy calls their helpers dead, so CI alone lints it there
    for c in theme keyboard session dialog wallpaper winpad guard ear bar; do
        if [ "$c" = winpad ] && [ "$(uname -s)" = Darwin ]; then printf 'skip  winpad crate (Linux only; CI lints it)\n'; continue; fi
        _name="$c crate: fmt and clippy"; step sh -c "cd component/$c && cargo fmt --check && cargo clippy --locked --all-targets -- -D warnings"
    done
    for c in theme keyboard session; do _name="$c crate: test"; step sh -c "cd component/$c && cargo test --locked"; done
    _name='dialog: test'; step dialog_test
    echo "gate: $n Rust checks passed (fmt and clippy of every crate, the tests the gate runs; the rest is gate.sh's and CI's)"
    exit 0
fi

# --- the lint job's checks, as ci.yml writes them
privacy() {
    terms=$(cat .privacy-terms "${SPARK_PRIVACY_TERMS:-${XDG_CONFIG_HOME:-$HOME/.config}/spark/privacy-terms}" 2>/dev/null \
            | sed 's/#.*//; s/^[[:space:]]*//; s/[[:space:]]*$//' | grep -v '^$' | sort -u | sed 's,[][\.*^$+?(){}|/],\\&,g' | paste -sd'|' -)
    if [ -n "$terms" ]; then   # a picture, a loop or a reel the list hits is read again by its parts: its coded data holds any short word by chance
        hits=$(git grep -l -i -w -E "$terms" -- . ':(exclude).privacy-terms' || true)
        if [ -n "$hits" ] && ! printf '%s\n' "$hits" | PRIVACY_TERMS=$terms python3 -I test/privacy_media.py; then echo "a listed word is in the tree"; return 1; fi
    fi
    hits=$(git grep -n -E '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' -- . | sed -E 's/[A-Za-z0-9._-]+@[A-Za-z0-9.-]+\.(service|socket|timer|target)//g' \
           | grep -E '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' | grep -v 'you@example.com' | cut -d: -f1 | sort -u || true)
    [ -z "$hits" ] || { printf '%s\n' "$hits"; echo "an e-mail address is in the tree"; return 1; }
    if git grep -l -E '\b(10\.[0-9]+\.[0-9]+\.[0-9]+|192\.168\.[0-9]+\.[0-9]+|172\.(1[6-9]|2[0-9]|3[01])\.[0-9]+\.[0-9]+)\b' -- .; then echo "a private IPv4 is in the tree"; return 1; fi
    if git grep -l -E '(^.|[^[:alnum:]/._-])/(home|Users)/[A-Za-z0-9_-]+' -- .; then echo "a home path naming a user is in the tree"; return 1; fi
}
ascii() {   # the file list of ci.yml's ascii step, read from it
    files=$(sed -n 's/^ *for f in \(.*\); do$/\1/p' "$ci" | head -1)
    [ -n "$files" ] || { echo "no file list in $ci's ascii step"; return 1; }
    tab=$(printf '\t')
    for f in $(eval "printf '%s\n' $files"); do
        if LC_ALL=C grep -n "[^ -~${tab}]" "$f"; then echo "non-ASCII in $f"; return 1; fi
    done
}
templates() { if grep -rnE '#[0-9a-fA-F]{6}' template; then echo "a hex color is in a template"; return 1; fi; }
shellcheck_ci() {   # ci.yml's shellcheck step, each of its calls as it is
    cmds=$(sed -n 's/^ *run: \(shellcheck -x .*\)$/\1/p; s/^ *\(shellcheck -x .*\)$/\1/p' "$ci")
    [ -n "$cmds" ] || { echo "no shellcheck step in $ci"; return 1; }
    printf '%s\n' "$cmds" | while IFS= read -r cmd; do eval "$cmd" || exit 1; done
}
_name=privacy; step privacy
_name=ascii; step ascii
_name=templates; step templates
# a missing shellcheck is said and skipped, as the pre-commit hook has it: it is the contributor's tool, not a
# user's package, and CI runs it on every push
if command -v shellcheck >/dev/null 2>&1; then _name=shellcheck; step shellcheck_ci; else printf 'skip  shellcheck (not found here; CI runs it)\n'; fi

# --- the Rust steps, with room for them; dialog_pty needs their release build
if [ -n "$rust" ]; then
rust_pin
# --- the shared theme
_name='theme crate'; step sh -c 'cd component/theme && cargo fmt --check && cargo clippy --locked --all-targets -- -D warnings && cargo test --locked'
# --- the session and its keyboard: the login screen's and the lock's one card, PAM's talk, the secure keyboard
_name='keyboard crate'; step sh -c 'cd component/keyboard && cargo fmt --check && cargo clippy --locked --all-targets -- -D warnings && cargo test --locked'
_name='session crate'; step sh -c 'cd component/session && cargo fmt --check && cargo clippy --locked --all-targets -- -D warnings && cargo test --locked'

# --- the dialog
_name='cargo fmt --check'; step sh -c 'cd component/dialog && cargo fmt --check'
_name='cargo clippy'; step sh -c 'cd component/dialog && cargo clippy --locked --all-targets -- -D warnings'
_name='cargo test'; step dialog_test
_name='cargo build --release'; step sh -c 'cd component/dialog && cargo build --locked --release'
else rust_skip; fi

# --- every python3 test of ci.yml
py_tests > "$logs/py"
while IFS= read -r t; do
    _name=$t
    # shellcheck disable=SC2086   # the line as ci.yml writes it: python3, -I maybe, the file
    case $t in *dialog_pty.py) [ -z "$rust" ] || step $t component/target/release/spark-dialog ;;
        *lang_leaks.py) step $t --source --quiet --known test/lang_leaks.known ;;   # as ci.yml runs it: the ratchet, not the whole render
        *) step $t ;; esac
done < "$logs/py"

[ -z "$quick" ] || { echo "gate: $n checks passed (the suites are not run with --quick)"; exit 0; }

# --- the suite on this machine; Linux's is CI's, on real distros (#194)
_name='suite: this machine'; step sh test/shell_test.sh
echo "gate: $n checks passed"

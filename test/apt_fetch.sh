#!/bin/sh
# test/apt_fetch.sh PACKAGE... -- CI's Ubuntu rows: the packages downloaded before they are installed, each try bounded.
# apt leaves a mirror that fails, not one that answers slowly: the priority-1 mirror served a .deb a minute and the
# install ran past its 20 minutes twice on 2026-12-23 (#448). So the download alone is tried with a limit; when it runs
# out, the first line of /etc/apt/mirrors.txt is dropped and the download tried again, apt keeping the .debs it already
# fetched and checked in this container (no apt-get update between: the image's docker-clean would delete them). After
# a second cut the next line goes too, and the last try has only the step's own limit. The install itself is the row's,
# after this, so dpkg is never cut halfway. One line names each mirror dropped and the seconds it took.
#   APT_FETCH_LIMIT  seconds a try may take (240)
#   APT_FETCH_LOG    a folder: the .debs after each try, name and time, as tryN (the proof's)
set -u
limit=${APT_FETCH_LIMIT:-240}
list=/etc/apt/mirrors.txt
[ -s "$list" ] || exit 0   # a row with no mirror list fetches as before
try=0
fetch() {   # fetch LIMIT -- one bounded download; LIMIT empty is none of our own
    try=$((try + 1)); _t0=$(date +%s); _rc=0; _lim=$1; shift   # the limit is the first word, never a package
    if [ -n "$_lim" ]; then
        timeout "$_lim" env DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y -qq --download-only "$@" >/tmp/apt-fetch.err 2>&1 || _rc=$?
    else
        env DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=3 install -y -qq --download-only "$@" >/tmp/apt-fetch.err 2>&1 || _rc=$?
    fi
    _took=$(( $(date +%s) - _t0 ))
    [ "$_rc" = 0 ] || [ "$_rc" = 124 ] || { echo "apt fetch: try $try ended $_rc, apt said:"; tail -5 /tmp/apt-fetch.err; }   # the install after says it again
    [ -z "${APT_FETCH_LOG:-}" ] || ls -l --time-style=+%s /var/cache/apt/archives/*.deb 2>/dev/null | awk '{ print $6, $7 }' > "$APT_FETCH_LOG/try$try" || :
}
drop() {   # drop -- the first mirror gone from the list, said with the seconds its try took
    _m=$(sed -n '1s/[[:space:]].*//p' "$list")
    sed -i 1d "$list"
    echo "apt fetch: dropped $_m after $_took s (try $try cut at its limit)"
}
pkgs="$*"
set -- "$limit"; for p in $pkgs; do set -- "$@" "$p"; done
fetch "$@"
if [ "$_rc" = 124 ]; then
    drop
    set -- "$limit"; for p in $pkgs; do set -- "$@" "$p"; done
    fetch "$@"
    if [ "$_rc" = 124 ]; then
        drop
        set -- ""; for p in $pkgs; do set -- "$@" "$p"; done
        fetch "$@"
    fi
fi
echo "apt fetch: $try tries, the last $_took s"
exit 0

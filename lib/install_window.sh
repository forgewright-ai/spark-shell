#!/bin/sh
# install_window.sh VALUES -- the package step's window (src/install.sh install_window): VALUES, the provider's file of
# shell words (the package, the words in the person's language, where the record and the log go), read and removed
# first. The package is read as the person (lib/package_file.py), the question asked, a typed yes taken, then sudo's
# password, and root's half (lib/step_root.sh step_package) runs with its output in a log this window shows. The
# window stays open at every ending; keys typed before the question and before "press Enter to close" are thrown
# away. Its band is set through the desktop, never through the terminal's title.
# shellcheck disable=SC1090,SC2154   # every name below that is not set here comes from VALUES
. "$1"; rm -f "$1"
set -u
echo "$$" > "$pidfile"
[ -z "$founddir" ] || echo "$$" > "$founddir/window"   # the package found inside a program file: its folder is this window's
SPARK_SHELL_TRIAL=$facts.trial; export SPARK_SHELL_TRIAL   # the person's trial run, made once for this window
trap 'rm -f "$words" "$facts" "$facts.trial" "$pidfile"; [ -z "$founddir" ] || rm -rf -- "$founddir"' EXIT
flush() { python3 -I -c 'import sys, termios
try:
    termios.tcflush(0, termios.TCIFLUSH)
except Exception:
    pass' 2>/dev/null || :; }   # keys pressed before now are thrown away: none answers a question it never saw
bandmark=''
band() {   # the window's band, set through the desktop: its own title_format and a mark the pad reads (winpad's
    # band_name), never the terminal's title, which the program inside could write
    b=$(printf '%s' "$1" | tr -d '"\\%<>&;,[]')
    [ -z "$bandmark" ] || swaymsg -q -- "unmark \"$bandmark\"" >/dev/null 2>&1 || :
    bandmark="_spark-shell.band.$app:$b"
    swaymsg -q -- "[app_id=\"$app\"] mark --add \"$bandmark\", title_format \"$b\"" >/dev/null 2>&1 || :
}
fmt() { f=$1; shift; printf "$f" "$@"; }   # a catalog's format: %s alone
red() { printf '\033[31m%s\033[0m\n' "$1"; }
acc() { printf '\033[%sm%s\033[0m\n' "$sgr" "$1"; }
end() { flush; printf '\n%s\n' "$press"; read -r _ || :; exit "${1:-1}"; }
plain() { python3 -I "$lib/package_file.py" lines; }   # a program's own lines, nothing in them that redraws or turns the window
title=''; name=''; full_name=''; version=''; band=''; prompt=''; no=''; end=''; update=''; later=''
m=$(python3 -I "$lib/package_file.py" meta "$pm" "$pkg" "$words"); mrc=$?
eval "$m"
[ -z "$band" ] || band "$band"
[ -z "$title" ] || printf '\033[1m%s\033[0m\n\n' "$title"
if [ "$mrc" -ne 0 ]; then red "${end:-$bad}"; band "${end:-$bad}"; end 1; fi
[ -n "$later" ] || printf '%s\n' "$checking"   # where the system tells only after the password, nothing is checked yet
if [ -n "$outer" ]; then q=$(python3 -I "$lib/package_file.py" question "$pm" "$pkg" "$words" "$facts" "$outer" "$licences"); qrc=$?
else q=$(python3 -I "$lib/package_file.py" question "$pm" "$pkg" "$words" "$facts"); qrc=$?; fi
printf '\033[H\033[2J\033[1m%s\033[0m\n\n' "$title"
if [ "$qrc" -ne 0 ]; then red "${q:-$bad}"; band "${q:-$bad}"; end 1; fi
printf '%s\n\n' "$q"
plan=''; sum=''; takeout_cmd=''
while IFS='=' read -r k v; do case $k in plan) plan=$v ;; sum) sum=$v ;; takeout) takeout_cmd=$(eval "printf '%s' $v") ;; esac; done < "$facts"
[ -t 0 ] || { printf '%s\n' "$no"; band "$no"; end 1; }   # typed on this window's own terminal: a pipe never stands for it
flush
printf '%s' "$prompt"; IFS= read -r y || y=''
case $y in yes|si|sim|"$(printf 's\303\255')") ;; *) printf '\n%s\n' "$no"; band "$no"; end 1 ;; esac
if [ -n "$outer" ]; then   # the program file the package was found in, as it was at the look
    now=$(python3 -I "$lib/package_file.py" sum "$outerpath") || now=''
    [ "$now" = "$outersum" ] || { printf '\n'; red "$changed"; band "$changed"; end 1; }
fi
# the run is recorded from the typed yes on
if [ -n "$outer" ]; then rid=$(python3 -I "$lib/package_file.py" record add "$name $version" "$folder" "$sum" "$takeout_cmd" "$$" "$outer" "$outersum")
else rid=$(python3 -I "$lib/package_file.py" record add "$name $version" "$folder" "$sum" "$takeout_cmd" "$$"); fi
ended() { python3 -I "$lib/package_file.py" record set "$rid" ended "$1" >/dev/null 2>&1 || :; }
s=; [ "$(id -u)" -eq 0 ] || s="sudo -n"
[ -z "$s" ] || sudo -v || { printf '\n%s\n' "$refused"; band "$refused"; ended stopped; end 1; }
log=$(mktemp "$logs") || { ended stopped; exit 1; }
python3 -I "$lib/package_file.py" record set "$rid" log "$log" >/dev/null 2>&1 || :
head() { printf '\033[H\033[2J\033[1m%s\033[0m\n\n' "$title"; }   # a clean window under the step's name
if [ -n "$later" ]; then head; printf '%s\n' "$checking"; else printf '\033[H\033[2J'; acc "$name"; fi
( $s sh "$root" package "$pm" "$$" "$pkg" "$sum" "$plan" "$full_name" </dev/null >>"$log" 2>&1; echo "$?" > "$log.rc" ) &
exec 3<&0   # this window's own terminal, for throwing away keys while its log is read
w=$!; n=0; how=''; last=''; also=''
refused() {   # a refusal: where the system told only after the password, on a clean window, then that nothing came of it
    last=$1
    [ -z "$later" ] || head
    red "$last"; band "$last"
    [ -z "$later" ] || printf '%s\n' "$notinstalled"
}
listed() {   # every name, a comma between, in rows of 72 set in by two, broken only at a comma
    printf '%s' "$also" | awk 'NF { n[++c] = $0 } END { row = ""; for (i = 1; i <= c; i++) { w = n[i] (i < c ? "," : "")
        if (row != "" && length(row) + 1 + length(w) > 70) { print "  " row; row = w } else row = (row == "" ? w : row " " w) }
        if (row != "") print "  " row }'
}
shown() { while IFS= read -r l; do case $l in
    @installing*) [ -z "$later" ] || { printf '\033[H\033[2J'; acc "$name"; }
        band "$(fmt "$installing" "$name")"; printf '%s\n' "$(fmt "$installing" "$name")" ;;
    @installed) if [ "$update" = yes ]; then last=$(fmt "$updated" "$name $version"); else last=$(fmt "$installed" "$name $version"); fi
        printf '\n'; acc "$last"; band "$last" ;;
    @stopped) last=$stopped; printf '\n'; red "$last"; band "$last" ;;
    '@new-service '*) acc "$(fmt "$newservice" "${l#@new-service }")" ;;
    '@new-source '*) acc "$(fmt "$newsource" "${l#@new-source }")" ;;
    '@new-key '*) acc "$(fmt "$newkey" "${l#@new-key }")" ;;
    '@unfinished '*) red "$(fmt "$unfinished" "${l#@unfinished }")" ;;
    @changed) last=$changed; red "$last"; band "$last" ;;
    @trial-changed|@trial-unread) refused "$bad" ;;
    @not-allowed|@bad-argument) last=$bad; red "$last"; band "$last" ;;
    @removes) refused "$removes" ;;
    @adds-source) refused "$addssource" ;;
    '@needs '*) refused "$(fmt "$needs" "${l#@needs }")" ;;
    @also-heading) also='' ;;
    '@also '*) also="$also${l#@also }
" ;;
    @second) head; printf '%s\n' "$alsoheading"; listed; printf '\n'; flush <&3; printf '%s' "$alsoprompt" ;;   # root's half reads the answer itself
    @not-installed) last=$notinstalled; printf '\n%s\n' "$last"; band "$last" ;;
    '@ended '*) how=${l#@ended }; ended "$how" ;;
    @*) ;;
    *) printf '%s\n' "$l" ;;
esac; done; }
while :; do
    e=; kill -0 "$w" 2>/dev/null || e=1
    c=$(wc -l < "$log"); c=$((c + 0))
    [ "$c" -le "$n" ] || { sed -n "$((n + 1)),${c}p" "$log" | plain > "$log.new"; shown < "$log.new"; n=$c; }
    [ -z "$e" ] || break
    sleep 0.5
done
rm -f "$log.new"
if [ "$how" = installed ]; then
    [ -z "$outer" ] || printf '%s\n' "$aftersteps"
    printf '%s\n' "$(fmt "$takeout" "$takeout_cmd")"
fi
[ -n "$how" ] || ended stopped
rm -f "$log" "$log.rc"
end 0

# shellcheck shell=sh disable=SC2154
# the exhibitions in Home (#a5-gallery-online), sourced by test/exhibition.sh with its release of two works: the
# question before the first request, exhibitions online, a keep as a job, what is kept in the gallery, and let go. Each page is read
# and each step taken as the dialog does it, with a person at the machine
mkdir -p "$U/quiet"; for f in notify-send osascript; do printf '#!/bin/sh\nexit 0\n' > "$U/quiet/$f"; chmod +x "$U/quiet/$f"; done   # a job that ends says so: never on this desktop
xg=spark-shell://theme/rows/gallery; xo=$xg/collection/online; XFROM=$X
XM() { ( SH=$U/c/spark-shell; PATH=$U/quiet:$PATH; SPARK_SHELL_GALLERY_URL=$XFROM; export PATH SPARK_SHELL_GALLERY_URL; mcp_person theme "$@" ); }
XR() { rq "$1" resources/read "$(jq -cn --arg u "$2" '{uri: $u}')"; }   # XR ID URI -- one page's read
XP() { ans "$1" | jq -r '.result.contents[0].text // "{}"' | jq -r "$2"; }   # XP ID FILTER -> of that page
XA() { ans "$1" | jq -r '.result.structuredContent | (.status // "ok") + ": " + .receipt'; }   # XA ID -> what that step said
xjob() {   # xjob NAME -- kept by a job, followed as its row's watch does: XSAID its receipt, XUNDO its undo, XJOB its id
    XM "$(call 1 theme_keep "$(jq -cn --arg n "$1" '{name: $n}')")"; XJOB=$(ans 1 | jq -r '.result.structuredContent.lit // "" | ltrimstr("theme:job:")'); XSAID=''; n=0
    while [ -z "$XSAID" ] && [ "$n" -lt 120 ]; do
        XM "$(call 2 theme_job "$(jq -cn --arg i "$XJOB" '{id: $i}')")"; XSAID=$(ans 2 | jq -r '.result.structuredContent.receipt // "no answer"'); n=$((n + 1)); [ -n "$XSAID" ] || sleep 0.25
    done
    XUNDO=$(ans 2 | jq -c '.result.structuredContent.undo // ""')
}
rm -rf "$xs/exhibition.git"; cp "$cfg" "$U/cfg"
XM "$(XR 1 "$xg")" "$(XR 2 "$xo")" "$(XR 3 spark-shell://theme/rows)"
[ "$(XP 1 '.rows[0] | .group + "/" + .text + ">" + .children')" = "exhibitions/online>$xo" ] && [ "$(XP 2 '[.rows[] | .text + "|" + .line + "|" + .tool.name] | join(" ")')" = 'open|this reads the Gallery from github.com|theme_online' ] && [ ! -e "$xs/exhibition.git" ] \
    && [ "$(XP 3 '[.rows[] | select(.id | test("gallery-online|settings:gallery"))] | length')" = 0 ] && ok "Home, exhibitions online: before a person says open it asks, and the Gallery is sent nothing" || bad "the question first" "$(XP 1 '.rows[0]') $(XP 2 .) $(ls "$xs")"
( SH=$U/c/spark-shell; export SPARK_SHELL_GALLERY_URL="$X"; mcp theme "$(call 1 theme_online '{"to":"on"}')" "$(call 2 theme_keep '{"name":"dawn"}')" "$(call 3 theme_let_go '{"name":"dawn"}')" )
[ "$(for n in 1 2 3; do ans "$n" | jq -r '.error.code'; done | sort -u)" = -32602 ] && cmp -s "$U/cfg" "$cfg" && xnone && ok "exhibitions online, keep and let go are a person's: a model's call is refused" || bad "a model keeps" "$(cat "$H/mcp.out")"
XM "$(call 1 theme_keep '{"name":"dawn"}')"; [ "$(XA 1)" = 'failed: theme: no exhibition or work named dawn is on the page now' ] && xnone && ok "Home: nothing is kept before a person said open" || bad "keep before open" "$(XA 1)"
# the page says only that the Gallery could not be reached, and every case after this one follows from the look: what
# git did is kept, its seconds, its exit and its first words, and said when it fails (#468). A line with no end: the
# look's 4 s ran out and git was stopped
xgit=$(command -v git); mkdir -p "$U/said"; cat > "$U/said/git" <<XGIT
#!/bin/sh
case " \$* " in *' ls-remote '*) w=ls-remote ;; *' fetch '*) w=fetch ;; *) exec "$xgit" "\$@" ;; esac
t=\$(date +%s); printf '%s began; ' "\$w" >> "$U/said/log"; rc=0; "$xgit" "\$@" 2> "$U/said/err" || rc=\$?
cat "$U/said/err" >&2; printf 'ended %s after %s s %s; ' "\$rc" "\$((\$(date +%s) - t))" "\$(head -1 "$U/said/err")" >> "$U/said/log"; exit "\$rc"
XGIT
chmod +x "$U/said/git"; : > "$U/said/log"
XM "$(call 1 theme_online '{"to":"on"}')"; ( PATH=$U/said:$PATH; XM "$(XR 1 "$xo")" "$(XR 2 spark-shell://theme/rows)" "$(XR 3 spark-shell://theme/preview/exhibition/low-tide)" "$(XR 4 spark-shell://theme/preview/exhibition/..)" "$(XR 5 spark-shell://theme/preview/exhibition/nothing)" )
[ "$(XP 1 '[.rows[] | .text + "=" + (.columns[0] | sub("^[0-9.]+"; "N")) + ":" + .tool.name + ":" + .tool.arguments.name] | join(" ")')" = 'keep the exhibition=N MB:theme_keep:dawn First Light=N MB:theme_keep:first-light Low Tide=N B:theme_keep:low-tide' ] \
    && [ "$(XP 1 '.state + "/" + .rows[0].group + "/" + .rows[0].line + "/" + (.rows[1].chip | length | tostring)')" = '/Dawn/Two works for a test./9' ] && xnone \
    && ok "Home, exhibitions online: the exhibition with its words, each work by its title, its colors and its size, and nothing kept" || bad "on now" "git: $(cat "$U/said/log") $(XP 1 .)"
[ "$(XP 3 '.title')" = 'Low Tide' ] && [ "$(XP 3 '(.picture // "") + (.say // "")' | grep -cE 'exhibition-[0-9a-f]+\.png$|^preview unavailable$')" = 1 ] && [ "$(for n in 4 5; do ans "$n" | jq -r '.error.code'; done | sort -u)" = -32002 ] \
    && ok "Home, exhibitions online: a work's small picture is the signed release's, and a name that is none has none" || bad "an online poster" "$(XP 3 .) $(ans 4) $(ans 5)"
[ "$(XP 2 '[.rows[] | select(.id == "theme:row:gallery-online") | .switch.on, .switch.turn_off.arguments.to] | map(tostring) | join(" ")')" = 'true off' ] && ok "theme settings: once a person said open, a switch takes it back" || bad "the switch" "$(XP 2 '.rows[] | select(.id | test("gallery"))')"
XFROM=$U/nowhere; XM "$(XR 1 "$xo")"
[ "$(XP 1 '.state + (.rows | length | tostring) + .rows[0].tool.name')" = 3theme_keep ] && ok "Home, exhibitions online: read again within ten minutes, it asks the Gallery nothing" || bad "a look each read" "$(XP 1 .)"
touch -t 202601010000 "$xs/exhibition.git"; XM "$(XR 1 "$xo")"
[ "$(XP 1 '.state + "|" + ([.rows[] | .text + ":" + (.tool.name // "-")] | join("|"))')" = 'the last ones seen|the Gallery could not be reached:-|keep the exhibition:-|First Light:-|Low Tide:-' ] \
    && ok "Home, exhibitions online: with no network it says so, and shows the last ones seen to look at only" || bad "on now offline" "$(XP 1 .)"
XFROM=$X; cp "$cfg" "$U/cfg"; xjob low-tide
[ "$XSAID" = 'Low Tide is kept, the look as it was' ] && [ "$XUNDO" = '{"name":"theme_let_go","arguments":{"name":"low-tide"}}' ] && [ "$(ls "$xd/works")" = low-tide ] && cmp -s "$U/cfg" "$cfg" && [ -z "$(ls "$xs/jobs" "${XDG_RUNTIME_DIR:-/nowhere}/spark-shell/jobs" 2>/dev/null | grep "$XJOB")" ] \
    && ok "Home: a work kept by a job is kept as the command keeps it, its receipt said once, let go its undo, the look as it was" || bad "keep in Home" "$XSAID $XUNDO $(ls "$xd/works")"
xjob dawn; XM "$(XR 1 "$xo")" "$(XR 2 "$xg")" "$(XR 3 "$xg/collection/kept/dawn")" "$(XR 4 "$xg/first-light")"
[ "$XSAID" = 'Dawn is kept, the look as it was' ] && [ "$XUNDO" = '""' ] && [ "$(XP 1 '[.rows[] | .text + ":" + (.columns[0] // .tool.name)] | join("|")')" = 'let the exhibition go:theme_let_go|First Light:kept|Low Tide:kept' ] \
    && ok "Home: the rest is kept, with no undo that would take the work kept before it, and exhibitions online says what is kept" || bad "keep the rest in Home" "$XSAID $XUNDO $(XP 1 .)"
[ "$(XP 2 '[.rows[] | select(.group == "Dawn") | .text + ":" + (.more[0].name // .tool.name)] | join("|")')" = 'First Light:theme_let_go|Low Tide:theme_let_go|let the exhibition go:theme_let_go' ] && [ "$(XP 3 '[.rows[] | .text + ":" + (.more[0].name // .tool.name)] | join("|")')" = 'First Light:theme_let_go|Low Tide:theme_let_go|let the exhibition go:theme_let_go' ] \
    && [ "$(XP 4 '.title + ":" + .rows[0].tool.name')" = 'First Light:theme_palette' ] && ok "Home, the gallery: a kept exhibition is a heading of the gallery's list, its works and let go under it; its works' pages as any theme's" || bad "kept in the gallery" "$(XP 2 '.rows[] | select(.group == "Dawn")') $(XP 3 .) $(XP 4 .rows[0])"
XM "$(call 1 theme_let_go '{"name":"dawn"}')" "$(call 2 theme_let_go '{"name":"dawn"}')" "$(call 3 theme_job '{"id":"../x"}')" "$(call 4 theme_keep '{"name":"../x"}')"
[ "$(XA 1)" = 'ok: let go: first-light, low-tide' ] && xnone && [ "$(XA 2)" = 'failed: theme: nothing named dawn is kept here' ] && [ "$(XA 3)" = 'failed: theme: no such job' ] && [ "$(XA 4)" = 'failed: theme: keep takes a name: lowercase letters, digits and -' ] \
    && ok "Home: let go takes it off this computer, and a name that is none is refused" || bad "let go in Home" "$(for n in 1 2 3 4; do XA "$n"; done)"
cp -R "$X" "$U/forged"; git -C "$U/forged" tag -d exhibition-v1 >/dev/null; git -C "$U/forged" -c gpg.format=ssh -c user.signingkey="$U/other" tag -s -m 'spark-shell-gallery exhibition-v1' exhibition-v1
XFROM=$U/forged; rm -rf "$xs/exhibition.git" "$xs/exhibition.tried"; XM "$(XR 1 "$xo")"
[ "$(XP 1 '[.rows[] | select(.muted) | .text] | join(" ")')" = "the gallery's exhibition-v1 is not signed by a key in allowed-signers: not taken" ] && [ "$(XP 1 '[.rows[] | select(.muted | not)] | length')" = 0 ] && ok "Home, exhibitions online: a release signed by another key shows its refusal and no work" || bad "on now forged" "$(XP 1 .)"
mkdir -p "$U/counted"; printf '#!/bin/sh\ncase "$*" in *ls-remote*) echo x >> "%s/asked" ;; esac\nexec "%s" "$@"\n' "$U" "$xgit" > "$U/counted/git"; chmod +x "$U/counted/git"
XFROM=$U/nowhere; rm -rf "$xs/exhibition.git" "$xs/exhibition.tried" "$U/asked"; ( PATH=$U/counted:$PATH; XM "$(XR 1 "$xo")"; XM "$(XR 2 "$xo")" )
[ "$(grep -c '' "$U/asked" 2>/dev/null)" = 1 ] && [ "$(XP 2 '[.rows[].text] | join("|")')" = 'the Gallery could not be reached' ] \
    && ok "Home, exhibitions online: a look that failed is not asked again on the next read, and its reason stands" || bad "a failed look asked again" "$(cat "$U/asked" 2>/dev/null | wc -l) $(XP 2 .)"
XFROM=$X; XM "$(call 1 theme_online '{"to":"off"}')"; XM "$(XR 1 "$xo")"
[ "$(XP 1 '.rows[0].tool.name')" = theme_online ] && [ ! -e "$xs/exhibition.git" ] && ok "theme settings: turned off, exhibitions online asks again and the Gallery is sent nothing" || bad "online off" "$(XP 1 .)"
cp "$U/cfg" "$cfg"; XS online off >/dev/null || :

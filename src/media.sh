# shellcheck extended-analysis=false
# --- media: what plays in any player that speaks MPRIS, and its controls
# sets: MEDIA_ACTIONS MEDIA_MPV_PLUGINS MEDIA_MPV_RECORD MEDIA_MPV_ROOT MEDIA_PLAYERS
# reads: MODE OS PANEL_DOT PANEL_SEP REPO STATE_DIR TAB TMP
# Native MPRIS owns discovery and controls; playerctl supplies change notifications.
# Titles are untrusted display words, never identities or command fragments.
MEDIA_ACTIONS='play pause toggle next previous stop'   # what a key, a click, a row or a tool asks of the player
media_here() { [ -z "${SPARK_SHELL_NO_PLAYERCTL:-}" ] && command -v playerctl >/dev/null 2>&1; }   # SPARK_SHELL_NO_PLAYERCTL: for the tests
media_native() { python3 "$REPO/lib/media.py" "$@"; }
# Native discovery carries the bus incarnation and unique owner beside display words.
# NAME<tab>STATUS<tab>TEXT<tab>REFERENCE<tab>SUPPORTED ACTIONS; playerctl only watches changes.
media_list() {
    media_here || return 0
    _mls=0; _mlj=$(media_native list 2>/dev/null) || _mls=$?
    if [ "$_mls" != 0 ] || ! printf '%s' "$_mlj" | jq -e 'type == "array"' >/dev/null 2>&1; then
        printf '%s' "$_mlj" | jq -er '.receipt' > "$TMP/media.problem" 2>/dev/null \
            || echo 'native media discovery was unavailable; refresh the players' > "$TMP/media.problem"
        return 0
    fi
    rm -f "$TMP/media.problem"
    printf '%s' "$_mlj" | jq -r '.[] | . as $p | .capabilities as $c |
        [([.artist, .title] | map(select(length > 0)) | join(" - "))] |
        [$p.name, $p.state, (.[0] | if length > 0 then . else $p.name end), $p.id,
         ([if $c.CanControl then
             (if $c.CanPlay then "play" else empty end), (if $c.CanPause then "pause" else empty end), "stop",
             (if $c.CanGoNext and $p.track != null then "next" else empty end),
             (if $c.CanGoPrevious and $p.track != null then "previous" else empty end)
           else empty end] | join(",") | if length > 0 then . else "-" end)] | join("\t")'
}
# the players by when they started to play, newest first (v0.176): a look that finds one playing that the last look did
# not puts it first. One that pauses keeps its place, one that is gone leaves the list, and one never seen to play
# stands after the others in playerctl's order. The names and their state are kept in MEDIA_PLAYERS, written only when
# they change; two players that start between two looks keep playerctl's order
MEDIA_PLAYERS=$STATE_DIR/media.players
media_order() {   # stdin: media_list's lines -> the same, newest to start first; the order kept for the next look
    mkdir_private "$STATE_DIR" 2>/dev/null || :
    _mok=/dev/null; [ ! -s "$MEDIA_PLAYERS" ] || _mok=$MEDIA_PLAYERS
    # a temp file of this writer's own beside it, then renamed: the status loop's subshells, a click's and a line's, share
    # its $$, so a name made of that is another writer's too. The awk says 3 when it wrote one
    _mot=$(mktemp "$MEDIA_PLAYERS.XXXXXX" 2>/dev/null) || _mot=''; _moc=0
    LC_ALL=C awk -F '\t' -v kept="$_mok" -v out="${_mot:-/dev/null}" '
        FILENAME == kept { if ($1 ~ /^[A-Za-z0-9_.-]+$/ && !(($1) in ks)) { k[++nk] = $1; ks[$1] = $2; ki[$1] = $3 }; was = was $0 "\n"; next }
        { line[++n] = $0; name[n] = $1; st[n] = $2; ref[n] = $4 }
        END {
            for (i = 1; i <= n; i++) if (st[i] == "Playing" && (ks[name[i]] != "Playing" || ki[name[i]] != ref[i])) { o[++m] = i; used[i] = 1 }
            for (j = 1; j <= nk; j++) for (i = 1; i <= n; i++) if (!used[i] && name[i] == k[j] && ki[name[i]] == ref[i]) { o[++m] = i; used[i] = 1 }
            for (i = 1; i <= n; i++) if (!used[i]) o[++m] = i
            now = ""; for (x = 1; x <= m; x++) { print line[o[x]]; now = now name[o[x]] "\t" st[o[x]] "\t" ref[o[x]] "\n" }
            if (now != was) { printf "%s", now > out; close(out); exit 3 }
        }' "$_mok" - || _moc=$?
    [ -n "$_mot" ] || return 0
    if [ "$_moc" = 3 ]; then mv -f "$_mot" "$MEDIA_PLAYERS" 2>/dev/null || rm -f "$_mot"; else rm -f "$_mot"; fi
}
media_pick() { awk -F '\t' '$2 == "Playing" { print; f = 1; exit } $2 == "Paused" && p == "" { p = $0 } END { if (!f && p != "") print p }'; }   # stdin: media_order's lines -> the one the bar shows: the newest that plays, else the one paused that played last
media_now() { media_list | media_order | media_pick; }   # -> the player the bar shows and the keys reach, as media_list says it; nothing when none plays or is paused
media_check() {   # the media row of check, on a desktop machine
    if ! media_here; then chk media warn "playerctl is not installed, so the bar shows nothing of what plays and the media keys do nothing" "spark-shell on desktop"
    elif [ -n "$(media_mpv_plugin)" ] && ! media_mpv_loads; then chk media warn "mpv does not load its MPRIS plugin, so the bar never shows what mpv plays" "spark-shell on desktop"
    else chk media ok "the bar shows what plays, and the media keys control it"; fi
}
# mpv is one of the players through its MPRIS plugin (mpv-mpris). Some families' packages link the plugin into mpv's
# system scripts folder; Void's and openSUSE's leave it in a library folder, where mpv never looks. On desktop links
# it into your own mpv scripts folder then, by a record, and off takes away the link the record names
MEDIA_MPV_PLUGINS='usr/lib/mpv-mpris/mpris.so usr/lib64/mpv-mpris/mpris.so usr/lib64/mpv/mpris.so usr/lib/mpv/mpris.so'
MEDIA_MPV_RECORD=$STATE_DIR/media.mpv   # the link on desktop made, a line: off removes that one and no other
MEDIA_MPV_ROOT=${SPARK_SHELL_MPV_ROOT:-}   # a package's files are read where they are, never under ROOT (the files spark-shell writes as root); SPARK_SHELL_MPV_ROOT=DIR (tests) prefixes them
media_mpv_plugin() {   # -> the plugin as the family's package installed it; nothing where it is not installed
    for _mpp in $MEDIA_MPV_PLUGINS; do [ ! -f "$MEDIA_MPV_ROOT/$_mpp" ] || { printf '%s\n' "$MEDIA_MPV_ROOT/$_mpp"; return 0; }; done
    for _mpp in "$MEDIA_MPV_ROOT"/usr/lib/*/mpv/mpris.so "$MEDIA_MPV_ROOT"/usr/lib/*/mpv-mpris/mpris.so; do [ ! -f "$_mpp" ] || { printf '%s\n' "$_mpp"; return 0; }; done   # under the architecture's own folder
}
media_mpv_link() { printf '%s\n' "${XDG_CONFIG_HOME:-$HOME/.config}/mpv/scripts/mpris.so"; }
media_mpv_loads() { [ -e "$MEDIA_MPV_ROOT/etc/mpv/scripts/mpris.so" ] || [ -e "$(media_mpv_link)" ]; }   # mpv loads the plugin: by the system's link, or by a file or a link in your folder
media_apply() {   # on desktop's media row: nothing where mpv loads the plugin already, where it is not installed, or where a link of yours stands
    ! media_mpv_loads || return 0
    _mas=$(media_mpv_plugin); [ -n "$_mas" ] || return 0
    _mal=$(media_mpv_link); [ ! -L "$_mal" ] || return 0
    changes=$((changes + 1))
    if [ "$MODE" = dry ]; then row would media "$_mal: mpv loads its MPRIS plugin, so the bar shows what it plays"; return 0; fi
    mkdir -p "${_mal%/*}" && ln -s "$_mas" "$_mal" || return 0
    mkdir_private "$STATE_DIR"; printf '%s\n' "$_mal" > "$MEDIA_MPV_RECORD"
    row link media "$_mal: mpv loads its MPRIS plugin, so the bar shows what it plays"
}
media_off() {   # off, off desktop: the link on desktop made goes, by its record; one you made stays
    [ -s "$MEDIA_MPV_RECORD" ] || return 0
    _mol=''; read -r _mol < "$MEDIA_MPV_RECORD" || :
    if [ "$MODE" = dry ]; then row would media "$_mol removed"; return 0; fi
    [ ! -L "$_mol" ] || rm -f "$_mol"
    rm -f "$MEDIA_MPV_RECORD"; row ok media "$_mol removed"
}
media_why() { if [ -s "$TMP/media.problem" ]; then cat "$TMP/media.problem"; elif media_here; then echo "nothing is playing"; else echo "playerctl is not installed (spark-shell on desktop)"; fi; }
# media_act ACTION -> one line, what the player was asked and its name; 1 when not done: no playerctl, no player, or a
# player that did not take it. The player is the one media_now names, else the first there is: a stopped one still plays.
# media_act player "REFERENCE to=ACTION" revalidates one selected native owner; the media
# keys stay with the newest to start
media_current() {   # ACTION -> the current native owner; a failure is a public explanation
    media_here || { media_why; return 1; }
    _mcl=$(media_list | media_order)
    _mcs=$(printf '%s\n' "$_mcl" | media_pick)
    [ -n "$_mcs" ] || _mcs=$(printf '%s\n' "$_mcl" | head -n 1)
    [ ! -s "$TMP/media.problem" ] || { media_why; return 1; }
    _mcr=$(printf '%s' "$_mcs" | cut -f4)
    [ -n "$_mcr" ] || { echo "nothing to $1: no player is running"; return 1; }
    printf '%s\n' "$_mcr"
}
media_preflight() {   # REFERENCE to=ACTION -> the same argument after native read-only validation
    case $1 in media:*' to='*) ;; *) echo 'select the exact native player from its current row'; return 1 ;; esac
    _mpa=${1##*to=}
    case " $MEDIA_ACTIONS " in *" $_mpa "*) ;; *) echo 'choose a supported media operation'; return 1 ;; esac
    media_here || { media_why; return 1; }
    _mps=0; _mpj=$(media_native check "${1%% *}" "$_mpa" 2>/dev/null) || _mps=$?
    if [ "$_mps" != 0 ] || ! printf '%s' "$_mpj" | jq -e '.status == "succeeded"' >/dev/null 2>&1; then
        printf '%s' "$_mpj" | jq -er '.receipt' 2>/dev/null || echo 'native media preflight was unavailable; refresh the player'
        return 1
    fi
    printf '%s\n' "$1"
}
media_act() {
    if [ "$1" = player ]; then
        _maref=${2%% *}; _mat=${2##*to=}
        case " $MEDIA_ACTIONS " in *" $_mat "*) ;; *) echo 'choose a supported media operation'; return 1 ;; esac
        media_here || { media_why; return 1; }
        case $_maref in media:*) ;; *) echo 'select the exact native player from its current row'; return 1 ;; esac
        set -- "$_mat"
    else
        case " $MEDIA_ACTIONS " in *" $1 "*) ;; *) echo "media takes $(printf '%s' "$MEDIA_ACTIONS" | sed 's/ /, /g')"; return 1 ;; esac
        _maref=$(media_current "$1") || { printf '%s\n' "$_maref"; return 1; }
    fi
    [ -n "$_maref" ] || { echo "nothing to $1: no player is running"; return 1; }
    printf unconfirmed > "$TMP/action.status" || return 1
    _mast=0; _maresult=$(media_native "$1" "$_maref" 2>/dev/null) || _mast=$?
    if [ "$_mast" != 0 ] || ! printf '%s' "$_maresult" | jq -e '.status == "succeeded"' >/dev/null 2>&1; then
        printf '%s' "$_maresult" | jq -er '.receipt' 2>/dev/null || echo 'the native media result was unavailable; refresh the player'
        printf '%s' "$_maresult" | jq -er 'if .status == "failed" or .status == "cancelled" then .status else "unconfirmed" end' > "$TMP/action.status" \
            || printf unconfirmed > "$TMP/action.status"
        return 1
    fi
    _map=${_maref##*:}; _map=${_map#org.mpris.MediaPlayer2.}
    case $1 in
        play) _maw=playing ;; pause) _maw=paused ;; stop) _maw=stopped ;; next) _maw='next track' ;; previous) _maw='previous track' ;;
        toggle) _maw=$(printf '%s' "$_maresult" | jq -r '.state | ascii_downcase') ;;
    esac
    printf succeeded > "$TMP/action.status" || return 1
    bar_redraw   # the player's own change follows: the bar's watcher draws it when it comes
    printf '%s\n' "$_maw $PANEL_SEP ${_map%%.*}"
}
# media_follow -> a line at each change of any player: a track, a pause, a player that came or went. It runs until
# its reader is gone and it writes again, so who starts it keeps its pid and ends it (bar_media_watch)
media_follow() { exec playerctl --all-players --no-messages --follow metadata --format '{{status}} {{artist}} {{title}}' 2>/dev/null; }
media_title() {   # the section's line: what plays, or why nothing shows
    _mtl=$(media_now); [ -n "$_mtl" ] || { echo "$(panel_col media)$(media_why)"; return 0; }
    _mts=playing; case $_mtl in *"${TAB}Paused${TAB}"*) _mts=paused ;; esac
    printf '%s\n' "$(panel_col media)$_mts $PANEL_SEP $(printf '%s' "$_mtl" | cut -f3 | cut_chars 44)"   # a title is a player's words: printed as they are, never read by echo
}
# Every visible control keeps the owner discovered for its row, including the primary player.
panel_rows_media() {
    _mra=$(media_list | media_order); _mrl=$(printf '%s\n' "$_mra" | media_pick)
    [ -n "$_mrl" ] || _mrl=$(printf '%s\n' "$_mra" | head -n 1)
    [ -n "$_mrl" ] || { printf -- '-\t%s\tshow\n' "$(media_why)"; return 0; }
    printf '%s\n' "$_mrl" | media_rows_of bar
    printf '%s\n' "$_mra" | while IFS= read -r _mro; do [ "$_mro" = "$_mrl" ] || [ -z "$_mro" ] || printf '%s\n' "$_mro" | media_rows_of player; done
}
media_rows_of() {
    IFS="$TAB" read -r _mrn _mrs _mrt _mri _mrc || return 0
    _mrt=$(printf '%s' "$_mrt" | cut_chars 44); _mrp=$(printf '%s' "${_mrn%%.*}" | cut_chars 14)
    _mrd=-; _mrw=play; [ "$_mrs" != Playing ] || { _mrd=$PANEL_DOT; _mrw=pause; }
    _mrlabel=$(printf '%s' "$_mrn / $_mrt" | tr '|' '/')
    _mrg=''; [ "$1" = bar ] || _mrg='other players'
    printf '%s\t%s\tshow\t%s|%s||%s\n' "$_mrd" "$_mrt" "$_mrg" "$_mrp" "$_mri"
    for _mro in "$_mrw" next previous stop; do
        case ,$_mrc, in *",$_mro,"*) printf -- '-\t%s\tplayer %s to=%s\t%s|%s\n' "$_mro" "$_mri" "$_mro" "$_mrg" "$_mrlabel" ;; esac
    done
}
layout_media() {   # layout_media [ACTION] -- spark-shell desktop media: what plays, or a step of MEDIA_ACTIONS
    [ "$OS" != Darwin ] || refuse "not on macOS, which has its own media keys"
    if [ "$#" = 0 ]; then
        _lml=$(media_list); [ -n "$_lml" ] || { media_why; return 0; }
        printf '%s\n' "$_lml" | awk -F '\t' '{ n = $1; sub(/[.].*/, "", n); printf "%s: %s (%s)\n", n, $3, tolower($2) }'
        return 0
    fi
    [ "$#" = 1 ] || refuse "media takes one of $(printf '%s' "$MEDIA_ACTIONS" | sed 's/ /, /g')"
    media_act "$1" || exit 1
}

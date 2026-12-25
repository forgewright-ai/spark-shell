# shellcheck extended-analysis=false
# --- media: what plays in any player that speaks MPRIS, and its controls
# sets: MEDIA_ACTIONS MEDIA_MPV_PLUGINS MEDIA_MPV_RECORD MEDIA_MPV_ROOT MEDIA_PLAYERS MPV_LOOK_PY
# reads: MODE OS PANEL_DOT PANEL_SEP REPO SCRUB_AWK STATE_DIR TAB TMP
# playerctl asks the players. It acts on the first it finds, so the player is chosen here: the one that plays, else the
# first paused one. A title is a page's or a file's own words: every field is scrubbed before anything draws or says it
MEDIA_ACTIONS='play pause toggle next previous stop'   # what a key, a click, a row or a tool asks of the player
media_here() { [ -z "${SPARK_SHELL_NO_PLAYERCTL:-}" ] && command -v playerctl >/dev/null 2>&1; }   # SPARK_SHELL_NO_PLAYERCTL: for the tests
# media_list -> a line a player with a track, in playerctl's order: NAME<tab>STATUS<tab>TEXT. NAME is the instance where
# playerctl gives one (two windows of one browser are two players), STATUS is Playing, Paused or Stopped, TEXT the artist
# and the title, the one of the two there is, or the player's own name. Nothing with no player or no playerctl
media_list() {
    media_here || return 0
    bar_timeout playerctl --all-players --no-messages metadata --format "{{playerInstance}}$TAB{{playerName}}$TAB{{status}}$TAB{{artist}}$TAB{{title}}" 2>/dev/null \
        | LC_ALL=C awk -F '\t' "$SCRUB_AWK"'
            { n = $1; if (n == "") n = $2; a = clean($4); t = clean($5)
              if (n !~ /^[A-Za-z0-9_.-]+$/ || $3 !~ /^(Playing|Paused|Stopped)$/) next   # a bus name is these letters alone
              if (a != "" && t != "") t = a " - " t; else if (t == "") t = a
              if (t == "") t = clean($2)
              if (t != "") printf "%s\t%s\t%s\n", n, $3, t }' || :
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
        FILENAME == kept { if ($1 ~ /^[A-Za-z0-9_.-]+$/ && !(($1) in ks)) { k[++nk] = $1; ks[$1] = $2 }; was = was $0 "\n"; next }
        { line[++n] = $0; name[n] = $1; st[n] = $2 }
        END {
            for (i = 1; i <= n; i++) if (st[i] == "Playing" && ks[name[i]] != "Playing") { o[++m] = i; used[i] = 1 }
            for (j = 1; j <= nk; j++) for (i = 1; i <= n; i++) if (!used[i] && name[i] == k[j]) { o[++m] = i; used[i] = 1 }
            for (i = 1; i <= n; i++) if (!used[i]) o[++m] = i
            now = ""; for (x = 1; x <= m; x++) { print line[o[x]]; now = now name[o[x]] "\t" st[o[x]] "\n" }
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
# mpv wears the theme: a marked block at the top of osc.conf (the OSC's colors) and of mpv.conf (the OSD's, the ground
# around the video). An option you set in either file stays yours and out of the block. mpv reads both when it starts,
# so an open one takes new colors at its next start. Its words stay English
MPV_LOOK_PY=$REPO/lib/mpv_look.py
mpv_look() {   # on desktop and a theme change, where mpv is installed
    command -v mpv >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1 || return 0
    _mlv=on; [ "$MODE" != dry ] || _mlv=dry
    python3 -I "$MPV_LOOK_PY" "$_mlv" "${XDG_CONFIG_HOME:-$HOME/.config}/mpv" --bg="#${HEX_BG:-}" --fg="#${HEX_FG:-}" \
        --accent="#${HEX_ACCENT:-}" --muted="#${HEX_MUTED:-}" > "$TMP/mpv.look" 2>/dev/null \
        || { write_failed look "mpv: $(tl 'the theme has a color that is not #rrggbb')"; return 0; }
    while IFS=$TAB read -r _mlf _mlw; do
        case $_mlv in dry) row would look "$_mlf" ;; *) row render look "$_mlf" ;; esac
    done < "$TMP/mpv.look"
    [ "$_mlv" = dry ] || [ ! -s "$TMP/mpv.look" ] || ! python3 -I "$MPV_LOOK_PY" running || : > "$TMP/mpv.open"   # an open one: the step's card names it (apps_open_say)
}
apps_open_say() {   # after a look change: an open mpv, which takes the new colors at its next start, in a row and in $TMP/apps.open for the step's card
    [ -e "$TMP/mpv.open" ] || return 0
    rm -f "$TMP/mpv.open"
    printf 'mpv\n%s\n' "$(tl 'new colors on its next start')" > "$TMP/apps.open"
    row ok look "mpv: $(tl 'new colors on its next start')"
}
apps_open_card() {   # after a theme step: one card when an open mpv takes the new colors at its next start; none else
    [ -s "$TMP/apps.open" ] || return 0
    notify_send --replaces x-spark-shell.apps "$(sed -n 1p "$TMP/apps.open")" "$(sed -n 2p "$TMP/apps.open")"
}
mpv_look_off() {   # off desktop: the blocks go, and a file left empty; your own lines and files stay
    command -v python3 >/dev/null 2>&1 || return 0
    _mlv=off; [ "$MODE" != dry ] || _mlv=dry-off
    python3 -I "$MPV_LOOK_PY" "$_mlv" "${XDG_CONFIG_HOME:-$HOME/.config}/mpv" > "$TMP/mpv.look" 2>/dev/null || return 0
    while IFS=$TAB read -r _mlf _mlw; do
        case $_mlv in dry-off) row would restore "$_mlf" ;; *) row ok restore "$_mlf -- spark-shell's colors taken out" ;; esac
    done < "$TMP/mpv.look"
}
# media_why [shell] -> why no player shows: nothing plays, or no playerctl and its fix, home's row or the shell's command
media_why() {
    if media_here; then tl 'nothing is playing'
    elif [ "${1:-}" = shell ]; then tl 'playerctl is not installed -- run spark-shell on desktop'
    else tl 'playerctl is not installed -- finish setup'; fi
    echo
}
# media_act ACTION -> one line, what the player was asked and its name; 1 when not done: no playerctl, no player, or a
# player that did not take it. The player is the one media_now names, else the first there is: a stopped one still plays.
# media_act player "NAME to=ACTION" asks one player by its name, as its row on the sound page does (v0.176; next,
# previous and stop since group two); the bar and the keys stay with the newest to start
media_act() {
    if [ "$1" = player ]; then
        _man=${2%% *}; _mat=${2##*to=}
        case " $MEDIA_ACTIONS " in *" $_mat "*) ;; *) echo "$(tl 'media takes %s' "$(printf '%s' "$MEDIA_ACTIONS" | sed 's/ /, /g')")"; return 1 ;; esac
        media_here || { media_why shell; return 1; }
        _mal=$(media_list | awk -F '\t' -v n="$_man" '$1 == n { print; exit }')
        [ -n "$_mal" ] || { echo "$(tl 'no player %s is running' "$(printf '%s' "$_man" | tr -cd 'A-Za-z0-9_.-' | cut_chars 40)")"; return 1; }
        _map=$_man; set -- "$_mat"
    else
        case " $MEDIA_ACTIONS " in *" $1 "*) ;; *) echo "$(tl 'media takes %s' "$(printf '%s' "$MEDIA_ACTIONS" | sed 's/ /, /g')")"; return 1 ;; esac
        media_here || { media_why shell; return 1; }
        _mal=$(media_now); _map=${_mal%%"$TAB"*}
    fi
    [ -n "$_map" ] || _map=$(bar_timeout playerctl --no-messages --list-all 2>/dev/null | sed -n '1p' | tr -cd 'A-Za-z0-9_.-')
    [ -n "$_map" ] || { echo "$(tl 'no player is running')"; return 1; }
    _mac=$1
    case $1 in
        play) _maw=$(tl 'playing') ;; pause) _maw=$(tl 'paused') ;; stop) _maw=$(tl 'stopped') ;; next) _maw=$(tl 'next track') ;; previous) _maw=$(tl 'previous track') ;;
        toggle) _mac=play-pause; _maw=$(tl 'playing'); case $_mal in *"${TAB}Playing${TAB}"*) _maw=$(tl 'paused') ;; esac ;;
    esac
    bar_timeout playerctl --no-messages --player "$_map" "$_mac" >/dev/null 2>&1 || { echo "$(tl '%s did not respond' "${_map%%.*}")"; return 1; }
    bar_redraw   # the player's own change follows: the bar's watcher draws it when it comes
    echo "$_maw $PANEL_SEP ${_map%%.*}"
}
# media_skips NAME -> 0 when the player can go to its previous and its next track: what MPRIS says (CanGoNext), and
# yes when nothing says (no dbus-send, no answer), as playerctl then tries
media_skips() {
    command -v dbus-send >/dev/null 2>&1 || return 0
    _msk=$(bar_timeout dbus-send --session --print-reply --dest="org.mpris.MediaPlayer2.$1" /org/mpris/MediaPlayer2 \
        org.freedesktop.DBus.Properties.Get string:org.mpris.MediaPlayer2.Player string:CanGoNext 2>/dev/null) || return 0
    case $_msk in *'boolean false'*) return 1 ;; esac
}
# media_follow -> a line at each change of any player: a track, a pause, a player that came or went. It runs until
# its reader is gone and it writes again, so who starts it keeps its pid and ends it (bar_media_watch)
media_follow() { exec playerctl --all-players --no-messages --follow metadata --format '{{status}} {{artist}} {{title}}' 2>/dev/null; }
media_title() {   # the section's line: what plays, or why nothing shows
    _mtl=$(media_now); [ -n "$_mtl" ] || { echo "$(panel_col media)$(media_why)"; return 0; }
    _mts=$(tl 'playing'); case $_mtl in *"${TAB}Paused${TAB}"*) _mts=$(tl 'paused') ;; esac
    printf '%s\n' "$(panel_col media)$_mts $PANEL_SEP $(printf '%s' "$_mtl" | cut -f3 | cut_chars 44)"   # a title is a player's words: printed as they are, never read by echo
}
# every player, one row each (group two): the one the bar shows first, then the others, newest to start first. A row
# is the player's title, its name a column, the dot while it plays; Enter plays or pauses it by its name, and the page
# gives it its skips and its stop (provide_rows). The SUFFIX field says whether it can skip: skip or noskip
panel_rows_media() {
    _mra=$(media_list | media_order); _mrl=$(printf '%s\n' "$_mra" | media_pick)
    [ -n "$_mrl" ] || { if media_here; then _mrk=none; else _mrk=fault; fi; printf -- '-\t%s\tshow\t||||%s\n' "$(media_why)" "$_mrk"; return 0; }
    printf '%s\n' "$_mrl" | media_row_of
    printf '%s\n' "$_mra" | while IFS= read -r _mro; do [ "$_mro" = "$_mrl" ] || [ -z "$_mro" ] || printf '%s\n' "$_mro" | media_row_of; done
}
media_row_of() {   # stdin: one player's line -> its row, acting on the player by its name; the name tells two players with one title apart
    IFS="$TAB" read -r _mrn _mrs _mrt || return 0
    _mrt=$(printf '%s' "$_mrt" | cut_chars 44); _mrp=$(printf '%s' "${_mrn%%.*}" | cut_chars 14)
    _mrd=-; _mrw=play; [ "$_mrs" != Playing ] || { _mrd=$PANEL_DOT; _mrw=pause; }
    _mrk=skip; media_skips "$_mrn" || _mrk=noskip
    printf '%s\t%s\tplayer %s to=%s\t|%s||%s|%s\n' "$_mrd" "$_mrt" "$_mrn" "$_mrw" "$_mrp" "$_mrk" "$_mrn"
}
layout_media() {   # layout_media [ACTION] -- spark-shell desktop media: what plays, or a step of MEDIA_ACTIONS
    [ "$OS" != Darwin ] || refuse "$(tl 'not on macOS -- use its media keys')"
    if [ "$#" = 0 ]; then
        _lml=$(media_list); [ -n "$_lml" ] || { media_why shell; return 0; }
        printf '%s\n' "$_lml" | awk -F '\t' -v p="$(tl 'playing')" -v a="$(tl 'paused')" -v s="$(tl 'stopped')" \
            '{ n = $1; sub(/[.].*/, "", n); w = ($2 == "Playing") ? p : ($2 == "Paused") ? a : s; printf "%s: %s (%s)\n", n, $3, w }'
        return 0
    fi
    [ "$#" = 1 ] || refuse "$(tl 'media takes one of %s' "$(printf '%s' "$MEDIA_ACTIONS" | sed 's/ /, /g')")"
    media_act "$1" || exit 1
}

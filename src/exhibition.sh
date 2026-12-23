# shellcheck extended-analysis=false
# --- the gallery's exhibitions: online, looked at, kept and let go
# sets: EXHIBITION_FIRST EXHIBITION_FLOOR EXHIBITION_GIT EXHIBITION_LOOK_BLOCKS
# reads: ANIM_PAINTED CONFIG CORE_DIR EXHIBITION_DIR GALLERY_URL LOOKS_DIR OS PALETTE_DIR REPO STATE_DIR TAB THEME_WORDS TMP
# a release of them is a tag exhibition-vN signed by the key that signs the gallery's. Its tree names every file of every
# work with its sha256. To look brings the small files alone; to keep fetches a work's files by the ids that tree names.
# EXHIBITION_DIR holds what was kept: works/NAME, a bundled theme like any other, and releases/TAG.git, the signed
# release that vouches for them, its signature checked at each read
EXHIBITION_FIRST=1   # no release under this one is taken, whatever the gallery offers
EXHIBITION_FLOOR=$STATE_DIR/exhibition.floor   # the newest seen on this computer
EXHIBITION_GIT=$STATE_DIR/exhibition.git   # the last one looked at
EXHIBITION_LOOK_BLOCKS=2048   # what a look may write, in ulimit's blocks: 1 MiB, or 2 where the shell counts by 1 KiB
exhibition_look() {   # exhibition_look [SECONDS] -> each of its two requests over in SECONDS, or 60; the newest release fetched to look at, checked and read (exhibition_read); one line and 1 when none can be had, 2 when the gallery could not be reached
    gallery_tools || return 1
    _xs=0; [ ! -e "$EXHIBITION_FLOOR" ] || _xs=$(release_num exhibition "$(sed -n 1p "$EXHIBITION_FLOOR" 2>/dev/null)") || { echo "$(tl "the exhibitions' floor (%s) names no release: remove it to start over" "$EXHIBITION_FLOOR")"; return 1; }
    gallery_git_within "${1:-60}" "$EXHIBITION_LOOK_BLOCKS" -C / ls-remote --tags --refs "$GALLERY_URL" 'refs/tags/exhibition-v*' > "$TMP/exhibition.refs" 2>"$TMP/gallery.err" \
        || { echo "$(tl 'the gallery could not be reached (%s): %s' "$(gallery_said)" "$(gallery_err)")"; return 2; }
    _xn=$(sed -n 's|^[0-9a-f]*[[:space:]]*refs/tags/exhibition-v\([1-9][0-9]\{0,5\}\)$|\1|p' "$TMP/exhibition.refs" | sort -rn | sed -n 1p)
    [ -n "$_xn" ] || { echo "$(tl 'the gallery has no exhibition now')"; return 1; }
    [ "$_xn" -ge "$EXHIBITION_FIRST" ] && [ "$_xn" -ge "$_xs" ] || { echo "$(tl 'the gallery offers %s, older than the %s seen before: not taken' "exhibition-v$_xn" "exhibition-v$([ "$_xs" -gt "$EXHIBITION_FIRST" ] && echo "$_xs" || echo "$EXHIBITION_FIRST")")"; return 1; }
    _xc=0; exhibition_fetch "exhibition-v$_xn" "$TMP/exhibition.git" "${1:-60}" && exhibition_read "$TMP/exhibition.git" "exhibition-v$_xn" || _xc=$?
    [ "$_xc" = 0 ] || { rm -rf "$TMP/exhibition.git"; return "$_xc"; }
    rm -rf "$EXHIBITION_GIT"; mv "$TMP/exhibition.git" "$EXHIBITION_GIT" || { echo "$(tl "the gallery's folder could not be made: %s" "$EXHIBITION_GIT")"; return 1; }
    [ "$_xn" = "$_xs" ] || { printf '%s\n' "exhibition-v$_xn" > "$EXHIBITION_FLOOR.new" && mv "$EXHIBITION_FLOOR.new" "$EXHIBITION_FLOOR"; }
}
exhibition_fetch() {   # exhibition_fetch TAG GIT SECONDS -- TAG and its small files alone in GIT, a new repository, which then has no source: a file it lacks is an error, never a request
    mkdir_private "$STATE_DIR"; rm -rf "$2"
    gallery_git -C "$STATE_DIR" init -q --bare "$2" >/dev/null 2>&1 && cp "$2/config" "$2/config.alone" || { echo "$(tl "the gallery's folder could not be made: %s" "$2")"; return 1; }
    gallery_git_within "$3" "$EXHIBITION_LOOK_BLOCKS" -C "$2" -c "remote.gallery.url=$GALLERY_URL" fetch -q --depth 1 --no-tags --filter=blob:limit=100k gallery "+refs/tags/$1:refs/tags/$1" >/dev/null 2>"$TMP/gallery.err" \
        || { echo "$(tl "the gallery's %s could not be fetched: %s" "$1" "$(gallery_err)")"; return 2; }
    mv "$2/config.alone" "$2/config"
}
exhibition_read() {   # exhibition_read GIT TAG -> GALLERY_TAG and GALLERY_TREE, $TMP/exhibition.list its files (EXHIBITION WORK PATH SHA256 BYTES) and $TMP/exhibition.json its exhibitions, once its signature and both hold; one line and 1 when not
    GALLERY_TAG=$2
    gallery_signed "$1" "$2" || { echo "$(tl "the gallery's %s is not signed by a key in allowed-signers: not taken" "$2")"; return 1; }
    gallery_blob "$1" exhibitions.tsv 102400 "$TMP/exhibition.tsv" && gallery_blob "$1" curation.json 102400 "$TMP/exhibition.json" || return 1
    [ "$(sed -n 1p "$TMP/exhibition.tsv")" = '# spark-shell exhibitions 1' ] || { echo "$(tl "the gallery's %s is of another format than this spark-shell reads -- spark-shell update" "$2")"; return 1; }
    sed 1d "$TMP/exhibition.tsv" > "$TMP/exhibition.list"
    _xb=$(awk -F '\t' '
        function bad(why) { print NR + 1 ": " why; exit }
        function name(n) { return n ~ /^[a-z][a-z0-9-]*$/ && length(n) <= 40 }
        NF != 5 { bad("not five fields") }
        !name($1) || !name($2) { bad("not a name") }
        $3 != "posters/" $2 ".jpg" && $3 !~ ("^works/" $2 "/(look\\.env|palette\\.env|family\\.json|" $2 "-((landscape-[1-9]|portrait)\\.(jpg|png|mp4)|dialog-(open|close)\\.webp))$") { bad("not a file of its work") }
        $4 !~ /^[0-9a-f]+$/ || length($4) != 64 || $5 !~ /^(0|[1-9][0-9]*)$/ || length($5) > 8 { bad("not a sha256 and a size") }
        seen[$3]++ { bad("a file named twice") }
        ($2 in show) && show[$2] != $1 { bad("a work in two exhibitions") }
        { show[$2] = $1 }' "$TMP/exhibition.list")
    [ -z "$_xb" ] || { echo "$(tl "the exhibitions' list is not as its format says (line %s)" "$_xb")"; return 1; }
    jq -e 'def plain($most): type == "string" and length >= 1 and length <= $most and (explode | all(. >= 32 and . <= 126));
        def name: plain(40) and test("^[a-z][a-z0-9-]*$");
        .format == 1 and (.exhibitions | type == "array" and all(.[];
            (.id | name) and (.title | plain(40)) and (.note | plain(160)) and (.authors | plain(80)) and (.status | IN("open", "closed")) and (.works | type == "array" and all(.[]; name))))' "$TMP/exhibition.json" >/dev/null 2>&1 \
        && [ "$(jq -r '.exhibitions[] | .id as $e | .works[] | $e + "\t" + .' "$TMP/exhibition.json" | LC_ALL=C sort)" = "$(cut -f1,2 "$TMP/exhibition.list" | LC_ALL=C sort -u)" ] \
        || { echo "$(tl "the exhibitions' own page does not name the works its list does")"; return 1; }
}
exhibition_works() { jq -r --arg n "$1" '.exhibitions[] | select(.status == "open") | if .id == $n then .works[] else (.works[] | select(. == $n)) end' "$TMP/exhibition.json"; }   # exhibition_works NAME -> the works NAME is, in the release read: an open exhibition's, or the one work
exhibition_title() { jq -r --arg n "$1" '[.exhibitions[] | select(.id == $n) | .title] | first // $n' "$TMP/exhibition.json"; }   # exhibition_title NAME -> an exhibition's title; a work by its name
exhibition_bytes() { awk -F '\t' -v works=" $* " 'index(works, " " $2 " ") && $3 ~ /^works\// { n += $5 } END { printf "%d", n }' "$TMP/exhibition.list"; }   # exhibition_bytes WORK... -> their size, as the list says it
exhibition_ships() { [ -f "$CORE_DIR/$1/look.env" ] && jq -e --arg n "$1" 'any(.exhibitions[]?; .works | index($n))' "$CORE_DIR/curation.json" >/dev/null 2>&1; }   # exhibition_ships WORK -> 0 for a work of an exhibition that comes with spark-shell
exhibition_state() {   # exhibition_state WORK -> what this computer has of it, or nothing
    if exhibition_ships "$1"; then tl 'comes with spark-shell'; elif [ -f "$EXHIBITION_DIR/works/$1/look.env" ]; then tl 'kept'; fi
}
theme_exhibition() {   # theme_exhibition -- the exhibitions that are open now: each with its works, their size and what is here
    [ $# -eq 0 ] || refuse_in theme "$(tl 'exhibition takes no word')"
    jq_need
    if exhibition_look > "$TMP/gallery.why"; then echo "$(tl 'The exhibitions at %s (%s), signed by a key in allowed-signers:' "$GALLERY_TAG" "$(gallery_said)")"
    else   # the last one checked, to look at alone
        _xw=$(gallery_why); _xt=$(exhibition_tag_in "$EXHIBITION_GIT") && exhibition_read "$EXHIBITION_GIT" "$_xt" >/dev/null || refuse_in theme "$_xw"
        echo "$_xw"; echo "$(tl 'The last exhibitions seen, %s:' "$GALLERY_TAG")"
    fi
    jq -r '.exhibitions[] | select(.status == "open") | .id' "$TMP/exhibition.json" | while IFS= read -r _xe; do
        _xo=$(exhibition_works "$_xe" | tr '\n' ' ')
        # shellcheck disable=SC2086   # names alone, checked
        printf '%s (%s), %s\n  %s\n' "$(exhibition_title "$_xe")" "$_xe" "$(files_size "$(exhibition_bytes $_xo)")" "$(jq -r --arg n "$_xe" '.exhibitions[] | select(.id == $n) | .note' "$TMP/exhibition.json")"
        for _xo in $_xo; do _xh=$(exhibition_state "$_xo"); printf '  %-20s %s%s\n' "$_xo" "$(files_size "$(exhibition_bytes "$_xo")")" "${_xh:+, $_xh}"; done
    done
    echo "$(tl 'spark-shell theme keep NAME keeps an exhibition or one of its works, the look as it was.')"
}
exhibition_word() {   # exhibition_word VERB WORD... -- one name after VERB, or refused
    [ $# -eq 2 ] || refuse_in theme "$(tl "%s takes one name: an exhibition's or a work's" "$1")"
    case $2 in [a-z]*) ;; *) refuse_in theme "$(tl '%s takes a name: lowercase letters, digits and -' "$1")" ;; esac
    case $2 in *[!a-z0-9-]*) refuse_in theme "$(tl '%s takes a name: lowercase letters, digits and -' "$1")" ;; esac
    jq_need
}
theme_keep() {   # theme_keep NAME -- an exhibition, or one of its works, fetched, checked and kept; the look as it was
    exhibition_word keep "$@"
    exhibition_look > "$TMP/gallery.why" || refuse_in theme "$(gallery_why)"
    locked "$STATE_DIR/exhibition.lock" "$(tl 'exhibitions')" 1 exhibition_keep "$1" || exit 1
}
exhibition_keep() {   # exhibition_keep NAME -- alone with what is kept, the release just read
    _xk=$(exhibition_works "$1" | tr '\n' ' '); [ -n "$_xk" ] || refuse_in theme "$(tl "the gallery's %s has no exhibition or work named %s -- spark-shell theme exhibition lists them" "$GALLERY_TAG" "$1")"
    exhibition_folder_ok || refuse_in theme "$(tl '%s or a folder in it is a link, and a link is never followed there' "$EXHIBITION_DIR")"
    _xm=''
    for _xo in $_xk; do
        ! exhibition_ships "$_xo" || continue
        ! exhibition_clash "$_xo" || refuse_in theme "$(tl "%s is the name of something of spark-shell's own, so no work is kept by it" "$_xo")"
        exhibition_whole "$_xo" || _xm="$_xm $_xo"
    done
    _xt=$(exhibition_title "$1")
    if [ -z "$_xm" ]; then echo "$(tl '%s is here already: nothing was fetched' "$_xt")"; return 0; fi
    # shellcheck disable=SC2086   # names alone, checked
    echo "$(tl 'keeping %s: %s from %s' "$_xt" "$(files_size "$(exhibition_bytes $_xm)")" "$(gallery_said)")"
    exhibition_vouch > "$TMP/gallery.why" || refuse_in theme "$(tl '%s was not kept: %s' "$_xt" "$(gallery_why)")"
    for _xo in $_xm; do
        exhibition_take "$_xo" > "$TMP/gallery.why" || { rm -rf "$EXHIBITION_DIR/.new"; exhibition_releases_tidy; refuse_in theme "$(tl '%s was not kept: %s' "$_xo" "$(gallery_why)")"; }
    done
    echo "$(tl '%s is kept, signed and its sha256s checked, the look as it was -- spark-shell theme let go %s lets it go' "$_xt" "$1")"
}
exhibition_folder_ok() { for _xd in "$EXHIBITION_DIR" "$EXHIBITION_DIR/works" "$EXHIBITION_DIR/releases" "$EXHIBITION_DIR/.new"; do [ ! -L "$_xd" ] || return 1; done; }
exhibition_clash() {   # exhibition_clash WORK -> 0 when spark-shell has that name for something of its own
    case " $THEME_WORDS none " in *" $1 "*) return 0 ;; esac
    [ -f "$REPO/gallery/theme/$1.env" ] || [ -e "$CORE_DIR/$1" ] || wall_shipped "$1"
}
exhibition_whole() {   # exhibition_whole WORK -> 0 when the one kept is the release's, every file
    [ -d "$EXHIBITION_DIR/works/$1" ] && [ ! -L "$EXHIBITION_DIR/works/$1" ] || return 1
    exhibition_files "$1" | { while IFS="$TAB" read -r _xp _xh _xz; do exhibition_file_ok "$EXHIBITION_DIR/works/$1/$_xp" "$_xh" "$_xz" || exit 1; done; }
}
exhibition_files() { awk -F '\t' -v work="$1" -v OFS='\t' '$2 == work && $3 ~ /^works\// { n = $3; sub(/.*\//, "", n); print n, $4, $5 }' "$TMP/exhibition.list"; }   # exhibition_files WORK -> FILE SHA256 BYTES of each, as the list says
exhibition_file_ok() { [ -f "$1" ] && [ ! -L "$1" ] && [ "$(wc -c < "$1" | tr -d ' ')" = "$3" ] && [ "$(sha256_of "$1")" = "$2" ]; }   # exhibition_file_ok FILE SHA256 BYTES -> 0 when it is that file: the size first
exhibition_vouch() {   # the release just read, beside the works it vouches for, and read again there
    mkdir_private "$EXHIBITION_DIR" && mkdir -p "$EXHIBITION_DIR/works" "$EXHIBITION_DIR/releases" && rm -rf "$EXHIBITION_DIR/.new" && cp -R "$EXHIBITION_GIT" "$EXHIBITION_DIR/.new" \
        && rm -rf "$EXHIBITION_DIR/releases/$GALLERY_TAG.git" && mv "$EXHIBITION_DIR/.new" "$EXHIBITION_DIR/releases/$GALLERY_TAG.git" || { echo "$(tl '%s could not be written' "$EXHIBITION_DIR")"; return 1; }
    exhibition_read "$EXHIBITION_DIR/releases/$GALLERY_TAG.git" "$GALLERY_TAG"
}
exhibition_take() {   # exhibition_take WORK -- its files fetched by the ids in the signed tree, each checked where it was written, judged as a theme file is, then put in place whole; one line and 1 with nothing changed
    _xv=$EXHIBITION_DIR/.new; rm -rf "$_xv"; mkdir -p "$_xv/$1" || { echo "$(tl '%s could not be written' "$EXHIBITION_DIR")"; return 1; }
    gallery_git -C "$EXHIBITION_DIR/releases/$GALLERY_TAG.git" ls-tree -r "$GALLERY_TREE" -- "works/$1/" > "$TMP/exhibition.tree" 2>/dev/null || :
    exhibition_files "$1" | cut -f1 | LC_ALL=C sort > "$TMP/exhibition.names"
    awk -F '\t' -v at="works/$1/" 'split($1, f, " ") == 3 && f[1] == "100644" && f[2] == "blob" && f[3] ~ /^[0-9a-f]+$/ && index($2, at) == 1 { print substr($2, length(at) + 1) "\t" f[3]; next } { print "?" }' "$TMP/exhibition.tree" | LC_ALL=C sort > "$TMP/exhibition.ids"
    [ "$(cut -f1 "$TMP/exhibition.ids")" = "$(cat "$TMP/exhibition.names")" ] || { echo "$(tl 'its files in the signed release are not the ones the list names')"; return 1; }
    gallery_git -C "$_xv" init -q --bare "$_xv/fetch.git" >/dev/null 2>&1 || { echo "$(tl '%s could not be written' "$EXHIBITION_DIR")"; return 1; }
    cut -f2 "$TMP/exhibition.ids" | gallery_git_within '' $(($(exhibition_bytes "$1") / 512 + 2048)) -C "$_xv/fetch.git" -c "remote.gallery.url=$GALLERY_URL" -c remote.gallery.promisor=true -c remote.gallery.partialclonefilter=blob:none -c fetch.negotiationAlgorithm=noop \
        fetch -q gallery --no-tags --no-write-fetch-head --recurse-submodules=no --filter=blob:none --stdin >/dev/null 2>"$TMP/gallery.err" || { echo "$(tl 'its files could not be fetched: %s' "$(gallery_err)")"; return 1; }
    exhibition_files "$1" > "$TMP/exhibition.files"
    while IFS="$TAB" read -r _xp _xh _xz; do
        gallery_git -C "$_xv/fetch.git" cat-file blob "$(awk -F '\t' -v n="$_xp" '$1 == n { print $2 }' "$TMP/exhibition.ids")" > "$_xv/$1/$_xp" 2>/dev/null && exhibition_file_ok "$_xv/$1/$_xp" "$_xh" "$_xz" \
            || { echo "$(tl '%s is not the file the list names: its size or its sha256 differs' "$_xp")"; return 1; }
    done < "$TMP/exhibition.files"
    rm -rf "$_xv/fetch.git"
    gallery_theme_ok "$_xv/$1" "$1" || return 1
    rm -rf "$EXHIBITION_DIR/works/$1"; mv "$_xv/$1" "$EXHIBITION_DIR/works/$1" || { echo "$(tl '%s could not be written' "$EXHIBITION_DIR")"; return 1; }
    rm -rf "$_xv"
}
exhibition_tag_in() {   # exhibition_tag_in GIT -> the one exhibition-vN it holds; false for none
    [ -d "$1" ] && [ ! -L "$1" ] || return 1
    _xg=$(gallery_git -C "$1" for-each-ref --format='%(refname:strip=2)' 'refs/tags/' 2>/dev/null)
    _xu=$(release_num exhibition "$_xg") && [ "$_xu" -ge "$EXHIBITION_FIRST" ] && printf '%s' "$_xg"
}
exhibition_release_read() {   # exhibition_release_read GIT -> a kept release read again as if just fetched: its objects hashed, its signature checked
    for _xi in "$1"/objects/pack/*.idx; do gallery_git -C "$1" verify-pack "$_xi" >/dev/null 2>&1 || return 1; done
    _xg=$(exhibition_tag_in "$1") && exhibition_read "$1" "$_xg" >/dev/null
}
exhibition_ours() (   # -> SHA256<tab>BYTES of every moving picture a kept release vouches for, read from the signed release alone
    # in a folder and a subshell of its own: a keep asks this of each work it takes, and goes on by the list and the
    # tree of the release it read, which an older kept release read here would replace
    TMP=$TMP/exhibition.ours; mkdir -p "$TMP" || exit 0
    for _xr in "$EXHIBITION_DIR"/releases/*.git; do
        exhibition_release_read "$_xr" || continue
        awk -F '\t' -v OFS='\t' '$3 ~ /\.(mp4|webp)$/ { print $4, $5 }' "$TMP/exhibition.list"
    done
)
exhibition_kept() {   # exhibition_kept NAME -> the works kept here that NAME is: an exhibition's, as a kept release says, or the one work
    { for _xr in "$EXHIBITION_DIR"/releases/*.git; do exhibition_release_read "$_xr" && awk -F '\t' -v n="$1" '$1 == n && !seen[$2]++ { print $2 }' "$TMP/exhibition.list" || :; done; printf '%s\n' "$1"; } \
        | LC_ALL=C sort -u | while IFS= read -r _xo; do [ ! -f "$EXHIBITION_DIR/works/$_xo/look.env" ] || printf '%s\n' "$_xo"; done
}
theme_let_go() {   # theme_let_go NAME -- a kept exhibition, or one kept work, off this computer; a work in use stays
    exhibition_word 'let go' "$@"
    exhibition_folder_ok || refuse_in theme "$(tl '%s or a folder in it is a link, and a link is never followed there' "$EXHIBITION_DIR")"
    theme_locked locked "$STATE_DIR/exhibition.lock" "$(tl 'exhibitions')" 1 exhibition_let_go "$1" || exit 1
}
exhibition_let_go() {   # exhibition_let_go NAME -- alone with the themes and with what is kept
    _xk=$(exhibition_kept "$1"); [ -n "$_xk" ] || refuse_in theme "$(tl 'nothing named %s is kept here' "$1")"
    _xl=''; _xy=''
    for _xo in $_xk; do
        if exhibition_used "$_xo"; then _xy="$_xy${_xy:+, }$_xo"; continue; fi
        rm -rf "$EXHIBITION_DIR/works/$_xo" || refuse_in theme "$(tl '%s could not be let go' "$_xo")"
        _xl="$_xl${_xl:+, }$_xo"
    done
    exhibition_releases_tidy
    [ -n "$_xl" ] || { echo "$(tl '%s stays: it is in use' "$_xy")"; return 0; }
    echo "$(tl 'let go: %s' "$_xl")${_xy:+. $(tl '%s stays: it is in use' "$_xy")}"
}
exhibition_used() {   # exhibition_used WORK -> 0 while the look, a theme of yours or Home's opening uses a file of it
    [ "${THEME:-}" != "$1" ] && [ "$(theme_origin "${THEME:-none}" || :)" != "$1" ] || return 0
    for _xp in $ANIM_PAINTED; do [ "${_xp#*:}" != "$1" ] || [ "$(anim_now)" != "${_xp%%:*}" ] || return 0; done
    for _xp in "$PALETTE_DIR"/*/look.env "$LOOKS_DIR"/*/look.env; do [ ! -f "$_xp" ] || ! grep -qF "$EXHIBITION_DIR/works/$1/" "$_xp" || return 0; done
    [ "$OS" != Darwin ] && [ -f "$CONFIG" ] && grep -qF "$EXHIBITION_DIR/works/$1/" "$CONFIG"   # a picture of it chosen for a screen; a Mac has its own desktop
}
exhibition_releases_tidy() {   # a release that vouches for no work kept here goes; one that cannot be read vouches for none; what a stopped keep left goes too
    rm -rf "$EXHIBITION_DIR/.new"
    for _xr in "$EXHIBITION_DIR"/releases/*.git; do
        [ -d "$_xr" ] || continue
        _xn=''; ! exhibition_release_read "$_xr" || for _xo in $(cut -f2 "$TMP/exhibition.list" | sort -u); do [ ! -d "$EXHIBITION_DIR/works/$_xo" ] || _xn=1; done
        [ -n "$_xn" ] || rm -rf "$_xr"
    done
}

# shellcheck extended-analysis=false
# --- the gallery
# sets: GALLERY_FIRST GALLERY_FLOOR GALLERY_FORMAT GALLERY_GIT GALLERY_GIT_RULES GALLERY_KEYS GALLERY_PICTURE_MAX GALLERY_PIXELS_MAX GALLERY_PUBLISH_MEANS GALLERY_PUBLISH_URL GALLERY_URL GALLERY_WALLS THEME_FILE_PICTURE_MAX
# reads: ANIMATION_NAMES CORE_DIR OS PALETTE_DIR PATH_REFUSED REPO STATE_DIR TAB THEME_KEYS THEME_WORDS TMP
# a release is a tag gallery-vN signed by a key in allowed-signers, read only through its
# tree's object id; one older than the floor is never taken. Data alone: no SVG, no GIF, no
# font, never code, and nothing it names runs.
GALLERY_URL=${SPARK_SHELL_GALLERY_URL:-https://github.com/forgewright-ai/spark-shell-gallery.git}   # the tests point it at a folder
GALLERY_PUBLISH_URL=https://github.com/forgewright-ai/spark-shell-gallery/upload/main/published   # GitHub's own upload page: it makes the pull request in the person's browser
GALLERY_PUBLISH_MEANS='it becomes public
your GitHub name is shown as its author
you state it is your own work
you give it to the public domain (CC0 1.0)
it appears after a check and a review'   # what publishing means, a line each: said before anything is written or opened, in the terminal and on Home's page alike
GALLERY_GIT=$STATE_DIR/gallery.git
GALLERY_FLOOR=$STATE_DIR/gallery.floor
GALLERY_FIRST=3   # no release under this one is taken, whatever the gallery offers
GALLERY_FORMAT=1
GALLERY_PICTURE_MAX=4194304   # bytes: 4 MiB a picture
GALLERY_PIXELS_MAX=7680x4320   # either way round
THEME_FILE_PICTURE_MAX=16777216   # a theme file's still: 16 MiB, its pictures in 4K
GALLERY_WALLS=${XDG_DATA_HOME:-$HOME/.local/share}/spark-shell/gallery   # the wallpapers installed from it
GALLERY_KEYS='FORMAT PALETTE WORDS WALLPAPER PICTURE FACE ALPHA ANIMATION GLYPH_FAMILY BAR_GLYPHS WALLPAPER_MOTION DIALOG_ICONS DIALOG_SPACING SHOW BAR_SHOW HOME_SHOW PAD_SHOW WINPAD_VIEW'   # what a shared theme may set: never the text size, the pointer or a file of the machine
gallery_why() { scrub_text < "$TMP/gallery.why" | sed -n 1p | cut_chars 200; }   # -> why, as one line of plain words: some are a file's own
GALLERY_GIT_RULES='-c protocol.allow=never -c protocol.https.allow=always -c protocol.file.allow=always -c core.hooksPath=/dev/null -c transfer.fsckObjects=true -c gc.auto=0 -c maintenance.auto=false -c gpg.ssh.program=ssh-keygen -c fetch.unpackLimit=1 -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=30'   # https or a folder, no hook, every object checked; no upkeep after a fetch (it rewrote the shallow file under the next one); a fetch in one file, so a limit on it holds; a source gone quiet is left
gallery_git() {   # git in an environment made from nothing: no config of the person's or the computer's and no proxy moves where it asks, no prompt, and a missing file is never asked for by itself
    # shellcheck disable=SC2086   # the rules are words
    env -i PATH="$PATH" HOME="$TMP" LC_ALL=C GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 GIT_NO_LAZY_FETCH=1 GIT_NO_REPLACE_OBJECTS=1 ${GALLERY_SECONDS:+timeout "$GALLERY_SECONDS"} git $GALLERY_GIT_RULES "$@"
}
gallery_git_within() (   # gallery_git_within SECONDS|'' BLOCKS ARG... -- gallery_git, over in SECONDS where timeout is, no file it writes past BLOCKS
    GALLERY_SECONDS=''; ! command -v timeout >/dev/null 2>&1 || GALLERY_SECONDS=$1
    ulimit -c 0; ulimit -f "$2"; shift 2
    gallery_git "$@"
)
gallery_ask() {   # git asking for the gallery's themes, through the person's own proxy where one is set
    # shellcheck disable=SC2086   # the rules are words
    GIT_TERMINAL_PROMPT=0 git $GALLERY_GIT_RULES "$@"
}
gallery_said() { case $GALLERY_URL in https://github.com/forgewright-ai/spark-shell-gallery.git) echo forgewright-ai/spark-shell-gallery ;; *) printf '%s' "$GALLERY_URL" ;; esac; }
release_num() { case ${2#"$1-v"} in [1-9]|[1-9][0-9]|[1-9][0-9][0-9]|[1-9][0-9][0-9][0-9]|[1-9][0-9][0-9][0-9][0-9]|[1-9][0-9][0-9][0-9][0-9][0-9]) [ "${2%%v*}" = "$1-" ] && printf '%s' "${2#"$1-v"}" ;; *) return 1 ;; esac; }   # release_num gallery|exhibition TAG -> its number, 1 to 999999; false for any other name
gallery_err() { head -1 "$TMP/gallery.err" | tr -d '\001-\037\177' | cut -c1-120; }   # -> git's first words, plain
gallery_signed() {   # gallery_signed GIT TAG -> 0 when a key in allowed-signers signed TAG in GIT, it names itself and a commit, and its message says "spark-shell-gallery TAG"; GALLERY_TREE its tree's object id
    _go=$(gallery_git -C "$1" rev-parse --verify -q "refs/tags/$2" 2>/dev/null) || return 1
    case $_go in *[!0-9a-f]*|'') return 1 ;; esac
    gallery_git -C "$1" -c gpg.format=ssh -c "gpg.ssh.allowedSignersFile=$(signers_for "$2")" -c gpg.program=false -c gpg.openpgp.program=false -c gpg.x509.program=false verify-tag "$_go" >/dev/null 2>&1 || return 1
    gallery_git -C "$1" cat-file tag "$_go" > "$TMP/gallery.tag" 2>/dev/null || return 1
    [ "$(sed -n 's/^tag //p' "$TMP/gallery.tag" | sed -n 1p)" = "$2" ] && [ "$(sed -n 's/^type //p' "$TMP/gallery.tag" | sed -n 1p)" = commit ] || return 1
    [ "$(sed -n '/^$/{n;p;q;}' "$TMP/gallery.tag")" = "spark-shell-gallery $2" ] || return 1
    GALLERY_TREE=$(gallery_git -C "$1" rev-parse --verify -q "$_go^{tree}" 2>/dev/null) || return 1
    case $GALLERY_TREE in *[!0-9a-f]*|'') return 1 ;; esac
}
gallery_tools() {   # git, ssh-keygen and the keys are here; one line and 1 when not
    command -v git >/dev/null 2>&1 || { echo "$(tl 'git is not installed, and it fetches the gallery')"; return 1; }
    command -v ssh-keygen >/dev/null 2>&1 || { echo "$(tl "ssh-keygen (openssh) is not installed, and it checks the gallery's signature")"; return 1; }
    [ -f "$REPO/allowed-signers" ] || { echo "$(tl 'no allowed-signers beside spark-shell: no key can vouch for the gallery')"; return 1; }
}
gallery_fetch() {   # -> GALLERY_TAG the newest signed release, GALLERY_TREE its tree, GALLERY_SKIPPED the newer unsigned ones; the index read and the floor raised; one line and 1 when none can be had
    gallery_tools || return 1
    _gf=gallery-v$GALLERY_FIRST; if [ -e "$GALLERY_FLOOR" ]; then _gf=$(sed -n 1p "$GALLERY_FLOOR" 2>/dev/null); release_num gallery "$_gf" >/dev/null || { echo "$(tl "the gallery's floor (%s) names no release: remove it to start over" "$GALLERY_FLOOR")"; return 1; }; fi
    [ "$(release_num gallery "$_gf")" -ge "$GALLERY_FIRST" ] || _gf=gallery-v$GALLERY_FIRST
    mkdir_private "$STATE_DIR"; [ -d "$GALLERY_GIT" ] || gallery_git -C "$STATE_DIR" init -q --bare "$GALLERY_GIT" >/dev/null 2>&1 || { echo "$(tl "the gallery's folder could not be made: %s" "$GALLERY_GIT")"; return 1; }
    gallery_ask -C "$GALLERY_GIT" ls-remote --tags --refs "$GALLERY_URL" 'refs/tags/gallery-v*' > "$TMP/gallery.refs" 2>"$TMP/gallery.err" || { echo "$(tl 'the gallery could not be reached (%s): %s' "$(gallery_said)" "$(gallery_err)")"; return 1; }
    GALLERY_TAG=''; GALLERY_TREE=''; GALLERY_SKIPPED=''
    for _gn in $(sed -n 's|^[0-9a-f]*[[:space:]]*refs/tags/gallery-v\([1-9][0-9]\{0,5\}\)$|\1|p' "$TMP/gallery.refs" | sort -rn | head -20); do   # newest first
        gallery_ask -C "$GALLERY_GIT" fetch -q --depth 1 --no-tags "$GALLERY_URL" "+refs/tags/gallery-v$_gn:refs/tags/gallery-v$_gn" >/dev/null 2>"$TMP/gallery.err" || { echo "$(tl "the gallery's gallery-v%s could not be fetched: %s" "$_gn" "$(gallery_err)")"; return 1; }
        if gallery_signed "$GALLERY_GIT" "gallery-v$_gn"; then GALLERY_TAG=gallery-v$_gn; break; fi
        GALLERY_SKIPPED="$GALLERY_SKIPPED gallery-v$_gn"
    done
    [ -n "$GALLERY_TAG" ] || { echo "$(tl 'the gallery (%s) has no release a key in allowed-signers signed%s' "$(gallery_said)" "${GALLERY_SKIPPED:+:$GALLERY_SKIPPED}")"; return 1; }
    [ "$(release_num gallery "$GALLERY_TAG")" -ge "$(release_num gallery "$_gf")" ] || { echo "$(tl 'the gallery offers %s, older than the %s seen before: not taken' "$GALLERY_TAG" "$_gf")"; return 1; }
    gallery_index || return 1
    [ "$GALLERY_TAG" = "$(sed -n 1p "$GALLERY_FLOOR" 2>/dev/null)" ] || { printf '%s\n' "$GALLERY_TAG" > "$GALLERY_FLOOR.new" && mv "$GALLERY_FLOOR.new" "$GALLERY_FLOOR"; }   # raised once the release holds
}
gallery_index() {   # -> $TMP/gallery.index: GALLERY_TAG's index.tsv past its format line, each line KIND NAME PATH BYTES SHA256; one line and 1 when it is not
    gallery_blob "$GALLERY_GIT" index.tsv 262144 "$TMP/gallery.index.tsv" || return 1
    [ "$(sed -n 1p "$TMP/gallery.index.tsv")" = "# spark-shell gallery $GALLERY_FORMAT" ] || { echo "the gallery's $GALLERY_TAG is of another format than this spark-shell reads -- spark-shell update"; return 1; }
    sed 1d "$TMP/gallery.index.tsv" > "$TMP/gallery.index"
    _gb=$(awk -F '\t' -v max="$GALLERY_PICTURE_MAX" '
        function bad(why) { print NR + 1 ": " why; exit }
        NF != 5 { bad("not five fields") }
        $1 != "theme" && $1 != "wallpaper" { bad("no such kind") }
        $2 !~ /^[a-z][a-z0-9-]*$/ || length($2) > 40 { bad("not a name") }
        $1 == "theme" && $3 !~ ("^themes/" $2 "/(look\\.env|palette\\.env|[A-Za-z0-9][A-Za-z0-9_-]*\\.(png|jpg|jpeg))$") { bad("not a theme file") }
        $1 == "wallpaper" && $3 !~ ("^wallpapers/" $2 "\\.(png|jpg|jpeg)$") { bad("not a wallpaper file") }
        length($3) > 120 || $4 !~ /^(0|[1-9][0-9]*)$/ || length($4) > 8 || $4 + 0 > max || $5 !~ /^[0-9a-f]+$/ || length($5) != 64 { bad("not a size and a sha256") }
        seen[$3]++ { bad("a file named twice") }
        kind[$2] != "" && kind[$2] != $1 { bad("a theme and a wallpaper of one name") }
        { kind[$2] = $1; n[$2]++; z[$2] += $4 }
        ($1 == "theme" && n[$2] > 3) || ($1 == "wallpaper" && n[$2] > 1) { bad("more files than its kind holds") }
        z[$2] > max + 16384 { bad("more bytes than its kind holds") }' "$TMP/gallery.index")
    [ -z "$_gb" ] || { echo "$(tl "the gallery's index is not as its format says (line %s)" "$_gb")"; return 1; }
}
gallery_blob() {   # gallery_blob GIT PATH MAX OUT -> the plain file at PATH in GALLERY_TREE of GIT in OUT, MAX bytes at most; one line and 1 when not
    _gl=$(gallery_git -C "$1" ls-tree "$GALLERY_TREE" -- "$2" 2>/dev/null)
    case $_gl in "100644 blob "*) ;; '') echo "$(tl "the gallery's %s has no %s" "$GALLERY_TAG" "$2")"; return 1 ;; *) echo "$(tl '%s is not a plain file in the gallery' "$2")"; return 1 ;; esac
    _gs=$(gallery_git -C "$1" cat-file -s "$GALLERY_TREE:$2" 2>/dev/null) && [ "$_gs" -le "$3" ] || { echo "$(tl '%s in the gallery is over %s bytes' "$2" "$3")"; return 1; }
    gallery_git -C "$1" cat-file blob "$GALLERY_TREE:$2" > "$4" 2>/dev/null || { echo "$(tl '%s could not be read from the gallery' "$2")"; return 1; }
}
gallery_take() {   # gallery_take NAME DIR -> the entry's files in DIR, each checked against its index line; GALLERY_KIND theme or wallpaper; one line and 1 when one is not
    awk -F '\t' -v n="$1" '$2 == n' "$TMP/gallery.index" > "$TMP/gallery.entry"
    [ -s "$TMP/gallery.entry" ] || { echo "$(tl 'the gallery has no theme or wallpaper named %s' "$1")"; return 1; }
    GALLERY_KIND=$(cut -f1 "$TMP/gallery.entry" | sed -n 1p)
    rm -rf "$2"; mkdir -p "$2"
    while IFS="$TAB" read -r _gk _gn _gp _gz _gh; do
        case ${_gp##*/} in look.env|palette.env) _gm=8192 ;; *) _gm=$GALLERY_PICTURE_MAX ;; esac
        gallery_blob "$GALLERY_GIT" "$_gp" "$_gm" "$2/${_gp##*/}" || return 1
        [ "$(wc -c < "$2/${_gp##*/}" | tr -d ' ')" = "$_gz" ] && [ "$(sha256_of "$2/${_gp##*/}")" = "$_gh" ] || { echo "$(tl "%s is not the file the gallery's index names: its size or its sha256 differs" "$_gp")"; return 1; }
    done < "$TMP/gallery.entry"
}
gallery_picture_ok() {   # gallery_picture_ok FILE [MAX] -> 0 for a PNG or a JPEG as its name says, within the size (MAX bytes, the gallery's by default) and the pixels allowed, read from its header before anything decodes it, and a PNG whose pixels are the ones its header says; else one line and 1
    [ -f "$1" ] && [ -r "$1" ] || { echo "$(tl 'its picture is not a file that can be read')"; return 1; }
    command -v python3 >/dev/null 2>&1 || { echo "python3 is not installed, and it reads a picture's header"; return 1; }
    _gpm=${2:-$GALLERY_PICTURE_MAX}
    [ "$(wc -c < "$1" | tr -d ' ')" -le "$_gpm" ] || { echo "$(tl 'its picture is over %s MiB' "$((_gpm / 1048576))")"; return 1; }
    _gq=$(python3 -I "$REPO/lib/look.py" picture "$1" 2>&1) || { echo "$(tl 'its picture is %s' "$(printf '%s' "$_gq" | tr -d '\001-\037\177' | cut -c1-80)")"; return 1; }
    set -- "$1" $_gq
    [ $# -ge 4 ] || { echo "$(tl 'its picture is not one that can be read')"; return 1; }
    case $(printf '%s' "${1##*.}" | tr 'A-Z' 'a-z'):$2 in png:png|jpg:jpeg|jpeg:jpeg) ;; *) echo "$(tl 'its picture is a %s named %s' "$2" "${1##*/}")"; return 1 ;; esac
    [ "$3" -ge 1 ] && [ "$4" -ge 1 ] && { { [ "$3" -le "${GALLERY_PIXELS_MAX%x*}" ] && [ "$4" -le "${GALLERY_PIXELS_MAX#*x}" ]; } || { [ "$4" -le "${GALLERY_PIXELS_MAX%x*}" ] && [ "$3" -le "${GALLERY_PIXELS_MAX#*x}" ]; }; } \
        || { echo "$(tl 'its picture is %sx%s, past %s' "$3" "$4" "$GALLERY_PIXELS_MAX")"; return 1; }
    _gq=$(python3 -I "$REPO/lib/look.py" whole "$1" 2>&1) || { echo "$(tl 'its picture is %s' "$(printf '%s' "$_gq" | tr -d '\001-\037\177' | cut -c1-80)")"; return 1; }   # within the size allowed, so its pixels are counted: a PNG holds what its header says
}
gallery_named() { case ${1:+$2} in "its picture "*) printf 'its %s %s\n' "$1" "${2#its picture }" ;; *) printf '%s\n' "$2" ;; esac; }   # gallery_named FILE WHY -> a picture's why with its file's name: a theme file may hold several; no FILE, WHY as it is
gallery_ours() {   # gallery_ours FILE -> 0 when FILE is one of our own moving pictures: a plain file whose size, read first, and sha256 are in gallery/core/ours.tsv or in a kept exhibition's signed release
    [ -f "$1" ] && [ ! -L "$1" ] || return 1
    _goz=$(wc -c < "$1" | tr -d ' ')
    { cat "$CORE_DIR/ours.tsv"; exhibition_ours; } | awk -F '\t' -v bytes="$_goz" '$2 == bytes { print $1 }' > "$TMP/gallery.ours"
    [ -s "$TMP/gallery.ours" ] && grep -qxF "$(sha256_of "$1")" "$TMP/gallery.ours"
}
gallery_theme_ok() {   # gallery_theme_ok DIR [NAME] -> 0 when a theme from the gallery holds data alone, as its format says; NAME's: a theme file's, its own stills, loops, reels and family too; else one line and 1
    [ -f "$1/look.env" ] && [ -f "$1/palette.env" ] || { echo "$(tl 'it has no look.env or no palette.env')"; return 1; }
    [ "$(cat "$1/look.env" "$1/palette.env" | LC_ALL=C tr -d '\n -~' | wc -c)" -eq 0 ] || { echo "$(tl 'its look.env or palette.env is not plain ASCII')"; return 1; }   # counted: to grep a NUL ends the line
    _gw=$(look_ok "$1") || { echo "$_gw"; return 1; }
    [ "$(look_get "$1" FORMAT)" = 2 ] || { echo "$(tl 'its look.env is not of format 2')"; return 1; }
    _gb=$(grep -Ev '^[[:space:]]*(#|$)' "$1/look.env" | cut -d= -f1 | awk -v ok=" $GALLERY_KEYS " '!/^[A-Z_0-9]+$/ || index(ok, " " $0 " ") == 0 { print "holds " $0 ", which a shared theme never sets"; exit } seen[$0]++ { print "names " $0 " twice"; exit }')
    [ -z "$_gb" ] || { echo "$(tl 'its look.env %s' "$_gb")"; return 1; }
    _gv=$(look_get "$1" WALLPAPER); case $_gv in ''|default|picture) ;; *) hex_rgb "$_gv" >/dev/null || wall_shipped "$_gv" || { echo "its WALLPAPER is not default, picture, #rrggbb or one of the drawings"; return 1; } ;; esac
    _gv=$(look_get "$1" ALPHA); case $_gv in ''|1|1.0|0.[5-9]|0.[5-9][0-9]) ;; *) echo "$(tl 'its ALPHA is not 0.5 to 1: a shared theme keeps windows readable')"; return 1 ;; esac
    _gb=$(awk -v keys=" $THEME_KEYS " '/^[[:space:]]*(#|$)/ { next }
        { k = $0; sub(/=.*/, "", k); v = substr($0, length(k) + 2)
          if (k !~ /^[A-Z_0-9]+$/ || index(keys, " " k " ") == 0 || v !~ /^#[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]$/ || seen[k]++) { print NR; b = 1; exit }
          n++ }
        END { if (!b && n != split(keys, a, " ")) print "count" }' "$1/palette.env")
    [ -z "$_gb" ] || { echo "its palette.env is not the twenty colors, each #rrggbb once"; return 1; }
    _gp=$(look_get "$1" PICTURE); _gn=${2:-}
    for _gf in "$1"/* "$1"/.[!.]* "$1"/..?*; do   # the names a plain * passes over too
        [ -e "$_gf" ] || [ -L "$_gf" ] || continue
        _gb=${_gf##*/}
        case $_gb in look.env|palette.env|"$_gp") continue ;; esac
        [ -n "$_gn" ] || { echo "$(tl 'it holds a file that is none of its own: %s' "$_gb")"; return 1; }
        case $_gb in *.mp4|*.webp) gallery_ours "$_gf" || { echo "$(tl "it holds %s, a moving picture that is not spark-shell's own: a shared theme holds still ones" "$_gb")"; return 1; } ;; esac
        case $_gb in
            family.json) _gw=$(family_why "$_gf") || { echo "$(tl 'its family.json: %s' "$_gw")"; return 1; } ;;
            "$_gn"-landscape-[1-9].jpg|"$_gn"-landscape-[1-9].png|"$_gn"-portrait.jpg|"$_gn"-portrait.png) _gw=$(gallery_picture_ok "$_gf" "$THEME_FILE_PICTURE_MAX") || { gallery_named "$_gb" "$_gw"; return 1; } ;;
            "$_gn"-landscape-[1-9].mp4|"$_gn"-portrait.mp4) [ -f "${_gf%.mp4}.jpg" ] || [ -f "${_gf%.mp4}.png" ] || { echo "$(tl 'its loop %s has no picture of its own' "$_gb")"; return 1; }
                _gw=$(art_media_ok "$_gf" mp4) || { echo "$(tl 'its loop %s: %s' "$_gb" "$_gw")"; return 1; } ;;
            "$_gn"-dialog-open.webp|"$_gn"-dialog-close.webp) _gw=$(art_media_ok "$_gf" webp) || { echo "$(tl 'its reel %s: %s' "$_gb" "$_gw")"; return 1; } ;;
            *) echo "$(tl 'it holds a file that is none of its own: %s' "$_gb")"; return 1 ;;
        esac
    done
    [ "$(look_get "$1" ANIMATION)" != own ] || { [ -f "$1/$_gn-dialog-open.webp" ] && [ -f "$1/$_gn-dialog-close.webp" ]; } || { echo "$(tl 'its ANIMATION is own, and it has no opening and closing of its own')"; return 1; }
    if [ "$(look_get "$1" WALLPAPER)" = picture ]; then _gw=$(gallery_picture_ok "$1/$_gp" ${_gn:+"$THEME_FILE_PICTURE_MAX"}) || { gallery_named "${_gn:+$_gp}" "$_gw"; return 1; }
    elif [ -n "$_gp" ]; then echo "$(tl 'it names a PICTURE its WALLPAPER does not use')"; return 1; fi
}
theme_gallery() {   # theme_gallery -- what the gallery's release offers: the themes and the wallpapers
    [ $# -eq 0 ] || refuse_in theme "gallery takes no word"
    gallery_fetch > "$TMP/gallery.why" || refuse_in theme "$(gallery_why)"
    echo "$(tl 'The gallery at %s (%s), signed by a key in allowed-signers:' "$GALLERY_TAG" "$(gallery_said)")"
    _gt=$(awk -F '\t' '$1 == "theme" && !s[$2]++ { print $2 }' "$TMP/gallery.index")
    if [ -n "$_gt" ]; then echo "Themes:"
        for _gn in $_gt; do
            _gd=$TMP/gallery.row; rm -rf "$_gd"; mkdir -p "$_gd"; gallery_blob "$GALLERY_GIT" "themes/$_gn/look.env" 8192 "$_gd/look.env" >/dev/null || continue
            _gl=''; for _gk in FACE GLYPH_FAMILY ANIMATION; do _gv=$(look_get "$_gd" "$_gk"); case $_gk:$_gv in FACE:*) look_pick_ok face "$_gv" || _gv='?' ;; GLYPH_FAMILY:*) look_pick_ok family "$_gv" || _gv='?' ;; ANIMATION:*) case " none $ANIMATION_NAMES " in *" $_gv "*) ;; *) _gv='?' ;; esac ;; esac; _gl="$_gl, ${_gv:-?}"; done
            _gv=$(look_get "$_gd" WALLPAPER); case $_gv in picture) _gv='a picture' ;; ''|default) _gv='the background' ;; *) hex_rgb "$_gv" >/dev/null || wall_shipped "$_gv" || _gv='?' ;; esac
            _gi=''; [ -z "$(look_get "$PALETTE_DIR/$_gn" GALLERY)" ] || _gi=", installed"
            printf '  %-20s %s%s\n' "$_gn" "${_gl#, }, $_gv" "$_gi"
        done
    fi
    _gt=$(awk -F '\t' '$1 == "wallpaper" { print $2 "\t" $3 "\t" $4 }' "$TMP/gallery.index")
    if [ -n "$_gt" ]; then echo "Wallpapers:"
        printf '%s\n' "$_gt" | while IFS="$TAB" read -r _gn _gp _gz; do
            _gi=''; [ ! -f "$GALLERY_WALLS/${_gp##*/}" ] || _gi=", installed"
            printf '  %-20s %s, %s KiB%s\n' "$_gn" "${_gp##*.}" "$((_gz / 1024))" "$_gi"
        done
    fi
    [ -z "$GALLERY_SKIPPED" ] || echo "$(tl 'Not taken, as no key in allowed-signers signed them:%s.' "$GALLERY_SKIPPED")"
    echo "$(tl 'spark-shell theme install NAME saves one, the look as it was.')"
}
theme_install() {   # theme_install NAME|FILE -- a theme or a wallpaper from the gallery, or a theme file; checked and saved, the look as it was
    [ $# -eq 1 ] || refuse_in theme "install takes one name or one theme file -- spark-shell theme gallery lists them"
    case $1 in *.spark-theme) theme_install_file "$1"; return ;; esac
    case $1 in [a-z]*) ;; *) refuse_in theme "install takes a gallery name: lowercase letters, digits and -" ;; esac
    case $1 in *[!a-z0-9-]*) refuse_in theme "install takes a gallery name: lowercase letters, digits and -" ;; esac
    [ ${#1} -le 40 ] || refuse_in theme "install takes a gallery name of 40 letters at most"
    case " $THEME_WORDS " in *" $1 "*) refuse_in theme "$1 is a word of spark-shell theme, so no theme can go by it" ;; esac
    case $1 in *-changed) refuse_in theme "$1 ends in -changed, the name of a change not saved, so no theme is installed by it" ;; esac
    gallery_fetch > "$TMP/gallery.why" || refuse_in theme "$(gallery_why)"
    cut -f2 "$TMP/gallery.index" | grep -qx -- "$1" || refuse_in theme "the gallery's $GALLERY_TAG has no theme or wallpaper named $1 -- spark-shell theme gallery lists them"
    _gd=$TMP/gallery.take
    gallery_take "$1" "$_gd" > "$TMP/gallery.why" || refuse_in theme "$1 from the gallery's $GALLERY_TAG was not installed: $(gallery_why)"
    if [ "$GALLERY_KIND" = wallpaper ]; then
        [ "$OS" != Darwin ] || refuse_in theme "$1 is a wallpaper, and macOS has its own desktop"
        [ "$DESKTOP" = sway ] || refuse_in theme "$1 is a wallpaper -- DESKTOP=$DESKTOP: spark-shell on desktop first"
        _gf=$(ls "$_gd"); gallery_picture_ok "$_gd/$_gf" > "$TMP/gallery.why" || refuse_in theme "$1 from the gallery's $GALLERY_TAG was not installed: $(gallery_why | sed 's/^its picture/the picture/')"
        mkdir -p "$GALLERY_WALLS"; cp "$_gd/$_gf" "$GALLERY_WALLS/$_gf.new" && mv "$GALLERY_WALLS/$_gf.new" "$GALLERY_WALLS/$_gf" || refuse_in theme "could not put $1 in place"
        wall_value_ok "$GALLERY_WALLS/$_gf" || refuse_in theme "$PATH_REFUSED"
        echo "$(tl "saved the wallpaper %s from the gallery's %s, signed and its sha256 checked -- spark-shell theme wallpaper %s uses it" "$1" "$GALLERY_TAG" "$GALLERY_WALLS/$_gf")"
        return 0
    fi
    case $(theme_kind "$1") in
        shipped|yours) refuse_in theme "$1 is a palette's name here: the gallery's $1 was not installed" ;;
        saved) [ -n "$(look_get "$PALETTE_DIR/$1" GALLERY)" ] || refuse_in theme "a saved theme of yours is named $1 -- spark-shell theme delete $1 first, or keep yours" ;;
    esac
    gallery_theme_ok "$_gd" > "$TMP/gallery.why" || refuse_in theme "$1 from the gallery's $GALLERY_TAG was not installed: $(gallery_why)"
    _gw=$(look_get "$_gd" WORDS | tr -cd 'A-Za-z0-9 ,.-' | cut -c1-80); [ -z "$(look_get "$_gd" WORDS)" ] || look_set "$_gd" WORDS "$_gw"   # the words held to the characters a look's name takes
    look_set "$_gd" PALETTE gallery; look_set "$_gd" GALLERY "$GALLERY_TAG"
    theme_locked theme_place "$_gd" "$1" "saved the theme $1 from the gallery's $GALLERY_TAG in your themes, signed and its sha256s checked -- spark-shell theme $1 uses it"
}
theme_arrives_ok() {   # theme_arrives_ok DIR NAME -> 0 when a theme that arrives as a file is one this spark-shell takes, on any machine: NAME is no word of spark-shell theme, no change not saved and no theme of spark-shell's own, and DIR holds data alone, as a theme file's format says; else one line and 1. The one judge of a theme file: install and check both ask it
    case " $THEME_WORDS " in *" $2 "*) echo "$2 is a word of spark-shell theme"; return 1 ;; esac
    case $2 in *-changed) echo "$2 is the name of a change not saved"; return 1 ;; esac
    case $(theme_kind "$2") in shipped|bundled) echo "$2 is a theme of spark-shell's own"; return 1 ;; esac
    gallery_theme_ok "$1" "$2"
}
theme_file_judged() {   # theme_file_judged FILE SAID -- a theme file (spark-shell theme export) read as data and judged (theme_arrives_ok): _gx its name as plain words, _gn its theme's name, $_gd/$_gn its files; refused as "FILE SAID: why"
    _gx=$(file_named "$1")
    [ -f "$1" ] && [ ! -L "$1" ] && [ -r "$1" ] || refuse_in theme "$_gx is not a theme file here"
    command -v python3 >/dev/null 2>&1 || refuse_in theme "python3 is not installed, and it reads a theme file"
    _gd=$TMP/theme.file; rm -rf "$_gd"; mkdir -p "$_gd"
    _gn=$(python3 -I "$REPO/lib/look.py" unpack "$1" "$_gd" 2>"$TMP/gallery.why") || refuse_in theme "$_gx $2: $(gallery_why)"
    theme_arrives_ok "$_gd/$_gn" "$_gn" > "$TMP/gallery.why" || refuse_in theme "$_gx $2: $(gallery_why)"
}
theme_check() {   # theme_check FILE -- a theme file judged as an install judges it, and nothing changed: no theme saved, no look touched. The same file gets the same answer on every machine
    [ $# -eq 1 ] || refuse_in theme "check takes one theme file -- spark-shell theme export NAME spark-theme writes one"
    theme_file_judged "$1" "does not pass"
    echo "$_gx passes: the theme $_gn, its files checked as an install checks them"
}
theme_source() {   # theme_source NAME -> where a saved theme came from: yours (made here), a theme file or the Gallery; nothing for a theme that is not a saved one
    [ "$(theme_kind "$1")" = saved ] || return 0
    _gsd=$(theme_dir "$1")
    if [ -n "$(look_get "$_gsd" GALLERY)" ] || [ -s "$_gsd/.guest" ]; then echo "the Gallery"
    elif [ -e "$_gsd/.guest" ]; then tl 'a theme file'; echo
    else echo "yours"; fi
}
theme_publish() {   # theme_publish NAME -- a theme you made (never one that came from a file or the Gallery: the person states it is their own work) offered to the Gallery, once the person has read what that means and said yes: its theme file written to the downloads folder and judged as an install judges it, then the Gallery's upload page opened in the browser. spark-shell sends nothing and holds no account: the pull request is the person's own, made in their browser
    [ $# -eq 1 ] || refuse_in theme "$(tl 'publish takes one theme of yours')"
    case $(theme_source "$1") in
        yours) ;;
        '') refuse_in theme "publish takes a theme of yours -- spark-shell theme save NAME keeps the look in use as one" ;;
        *) refuse_in theme "$(tl '%s came from %s: only a theme you made can be published' "$1" "$(theme_source "$1")")" ;;
    esac
    if [ -z "${THEME_PUBLISH_SAID:-}" ]; then   # Home's page said it and the person chose its step; a terminal says it here and asks
        tl 'Publishing %s to the Gallery means:' "$1"; echo; printf '%s\n' "$GALLERY_PUBLISH_MEANS" | sed 's/^/  /'
        step_yes "publish $1" || refuse_in theme "$(tl 'nothing was written and nothing was opened')"
    fi
    _gpw=$(theme_export_file "$1") || { printf '%s\n' "$_gpw" | tail -1; exit 1; }
    _gpf=$(printf '%s\n' "$_gpw" | sed -n 's/^saved //p' | tail -1)
    _gps=${_gpf%" -- $(theme_stays)"}; [ "$_gps" = "$_gpf" ] && _gpm='' || _gpm=yes; _gpf=$_gps   # the file's path alone, and whether something stayed
    theme_file_judged "$_gpf" "cannot be published"
    browser_open "$GALLERY_PUBLISH_URL" > "$TMP/gallery.why" || refuse_in theme "$_gpf is written, and $(gallery_why) -- $GALLERY_PUBLISH_URL takes it"
    tl "saved %s and opened the Gallery's page in the browser: add the file there and tick the statement" "$_gpf"; echo "${_gpm:+ -- $(theme_stays)}"
}
theme_install_file() {   # theme_install_file FILE -- a theme file: judged (theme_file_judged), then saved in your themes and not used
    theme_file_judged "$1" "was not installed"
    case $(theme_kind "$_gn") in
        '') ;;
        saved) refuse_in theme "a theme of yours is named $_gn -- spark-shell theme rename $_gn NEW first, then install it" ;;
        *) refuse_in theme "$_gn is a theme here already: $_gx was not installed" ;;
    esac
    _gw=$(look_get "$_gd/$_gn" WORDS | tr -cd 'A-Za-z0-9 ,.-' | cut -c1-80); [ -z "$(look_get "$_gd/$_gn" WORDS)" ] || look_set "$_gd/$_gn" WORDS "$_gw"
    : > "$_gd/$_gn/.guest"   # a theme someone else made: its family speaks for itself alone (family_for)
    theme_locked theme_place "$_gd/$_gn" "$_gn" "saved the theme $_gn from $_gx in your themes, its files checked -- spark-shell theme $_gn uses it"
}

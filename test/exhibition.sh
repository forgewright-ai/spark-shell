# shellcheck shell=sh disable=SC2154
# the gallery's exhibitions (#a5-gallery-online), sourced by test/shell_test.sh beside the gallery's tests, whose key,
# copy of the tree and commit names it uses: a release made here of two works, looked at, kept and let go; and each
# thing that must refuse one, which leaves nothing kept
fresh
export SPARK_SHELL_NO_APPLY=1
X=$U/shows; xd=$HOME/.local/share/spark-shell/exhibitions; xs=$HOME/.local/state/spark-shell; cfg=$HOME/.config/spark-shell/config
mkdir -p "$X/works/first-light" "$X/works/low-tide" "$X/posters" "$HOME/.config/spark-shell"; printf 'DESKTOP=sway\n' > "$cfg"
XS() { SPARK_SHELL_GALLERY_URL=$X sh "$U/c/spark-shell" theme "$@" </dev/null 2>&1; }
for f in "$REPO"/gallery/core/the-late-edition/*; do n=${f##*/}; cp "$f" "$X/works/first-light/$(printf '%s' "$n" | sed 's/^the-late-edition/first-light/')"; done
for f in look.env family.json; do sed 's/the-late-edition/first-light/g; s/The Late Edition/First Light/' "$X/works/first-light/$f" > "$U/f" && cp "$U/f" "$X/works/first-light/$f"; done
printf 'FORMAT=2\nPALETTE=picture\nWALLPAPER=picture\nPICTURE=low-tide-landscape-1.png\n' > "$X/works/low-tide/look.env"
for f in "$X"/works/first-light/*.jpg "$X"/works/first-light/*.mp4 "$X"/works/first-light/*.webp; do python3 -I "$REPO/lib/look.py" bare "$f" "$U/${f##*/}" && mv "$U/${f##*/}" "$f"; done   # no metadata, as a release holds them
cp "$G/themes/harbor/palette.env" "$X/works/low-tide/palette.env"; a_picture "$X/works/low-tide/low-tide-landscape-1.png"
for n in first-light low-tide; do a_picture "$X/posters/$n.png" && mv "$X/posters/$n.png" "$X/posters/$n.jpg"; done
# spark-shell in the copy ships none of the pictures of first-light, so only the signed release can make them ours
grep -v 'the-late-edition' "$REPO/gallery/core/ours.tsv" > "$U/c/gallery/core/ours.tsv"
xlist() {   # the list as the files are; xlist WORK SHOW -- WORK's lines under another exhibition's id
    { echo '# spark-shell exhibitions 1'
      (cd "$X" && for f in works/*/* posters/*; do n=${f#*/}; n=${n%%/*}; n=${n%.jpg}; printf 'dawn\t%s\t%s\t%s\t%s\n' "$n" "$f" "$(gsum "$f")" "$(wc -c < "$f" | tr -d ' ')"; done); } > "$X/exhibitions.tsv"
}
xpage() { printf '{"format": 1, "exhibitions": [{"id": "%s", "title": "Dawn", "note": "Two works for a test.", "status": "%s", "works": [%s], "authors": "spark-shell"}]}\n' "${1:-dawn}" "${2:-open}" "${3:-\"first-light\", \"low-tide\"}" > "$X/curation.json"; }
xtag() {   # xtag N [KEY [NAME]] -- the files as they are, committed and signed as exhibition-vN; NAME: the name the tag gives itself
    git -C "$X" add -A; git -C "$X" commit -q --allow-empty -m "v$1"
    git -C "$X" -c gpg.format=ssh -c user.signingkey="${2:-$U/key}" tag -s -m "spark-shell-gallery ${3:-exhibition-v$1}" "${3:-exhibition-v$1}"
    [ -z "${3:-}" ] || { git -C "$X" update-ref "refs/tags/exhibition-v$1" "$(git -C "$X" rev-parse "refs/tags/$3")"; git -C "$X" tag -d "$3" >/dev/null; }
}
xnone() { [ ! -d "$xd/works" ] || [ -z "$(ls -A "$xd/works")" ]; }   # nothing is kept
xno() {   # xno WHAT WORDS SAID -- keeping it is refused in WORDS, and nothing is kept
    rc=0; out=$(XS keep "${3:-dawn}") || rc=$?
    case $out in *"$2"*) ;; *) rc=said ;; esac
    if [ "$rc" = 1 ] && xnone; then ok "theme keep: $1 is refused, nothing kept"; else bad "keep: $1" "rc=$rc $out"; fi
}
git init -q -b main "$X"; git -C "$X" config uploadpack.allowFilter true; git -C "$X" config uploadpack.allowAnySHA1InWant true
# a name of its own, as the suite's other releases have: in a scratch HOME git guesses one from the host, and on the
# reference machine (no domain) it refused to commit, so no release was made and every page after it failed (2026-12-18)
git -C "$X" config user.name test; git -C "$X" config user.email you@example.com
xlist; xpage; xtag 1
cp "$cfg" "$U/cfg"; rc=0; out=$(XS exhibition) || rc=$?
[ "$rc" = 0 ] && [ "$(printf '%s\n' "$out" | sed -n 1p)" = "The exhibitions at exhibition-v1 ($X), signed by a key in allowed-signers:" ] && printf '%s\n' "$out" | grep -q '^Dawn (dawn), [0-9.]* MB$' && printf '%s\n' "$out" | grep -q '^  first-light  *[0-9.]* MB$' \
    && [ "$(cat "$xs/exhibition.floor")" = exhibition-v1 ] && [ "$(du -sk "$xs/exhibition.git" | cut -f1)" -le 2048 ] && [ ! -e "$xd" ] \
    && ok "theme exhibition: the open one, its works and their size, from the signed release; under 2 MiB written and nothing kept" || bad "theme exhibition" "rc=$rc $out"
id=$(git -C "$X" rev-parse exhibition-v1:works/first-light/first-light-landscape-2.mp4); rc=0; git -C "$xs/exhibition.git" cat-file blob "$id" >/dev/null 2>&1 || rc=$?
[ "$rc" != 0 ] && ! grep -q promisor "$xs/exhibition.git/config" && ok "theme exhibition: a large file was not fetched, and the copy has no source to ask for it" || bad "exhibition source" "$(cat "$xs/exhibition.git/config")"
printf '[url "/nowhere/"]\n\tinsteadOf = %s\n[gpg "ssh"]\n\tprogram = true\n' "$U/" > "$U/gitconfig"
rc=0; out=$(export GIT_CONFIG_GLOBAL="$U/gitconfig" GIT_SSH_COMMAND=false https_proxy=http://127.0.0.1:9; XS exhibition) || rc=$?
[ "$rc" = 0 ] && ok "theme exhibition: no git config and no proxy of the person's moves where it asks" || bad "exhibition environment" "rc=$rc $out"
rc=0; out=$(XS keep low-tide) || rc=$?
[ "$rc" = 0 ] && cmp -s "$X/works/low-tide/low-tide-landscape-1.png" "$xd/works/low-tide/low-tide-landscape-1.png" && [ "$(ls "$xd/works")" = low-tide ] && cmp -s "$U/cfg" "$cfg" \
    && ok "theme keep WORK: that work alone, its files as the release has them, every setting as it was" || bad "keep a work" "rc=$rc $out"
rc=0; out=$(XS keep dawn) || rc=$?
[ "$rc" = 0 ] && [ "$(printf '%s\n' "$out" | tail -1)" = "Dawn is kept, signed and its sha256s checked, the look as it was -- spark-shell theme let go dawn lets it go" ] && [ "$(ls "$xd/works" | tr '\n' ' ')" = 'first-light low-tide ' ] && [ ! -e "$xd/.new" ] && cmp -s "$U/cfg" "$cfg" \
    && XS list | grep -q '^  first-light ' && ok "theme keep EXHIBITION: what was missing is fetched, checked and kept, and the works are bundled themes" || bad "keep the exhibition" "rc=$rc $out $(ls -R "$xd" | head -20)"
out=$(XS keep dawn) || :
[ "$out" = 'Dawn is here already: nothing was fetched' ] && ok "theme keep: one kept already fetches nothing" || bad "keep twice" "$out"
# a kept moving picture is ours only by the release's signature
XS duplicate first-light mine >/dev/null || :
xours() { out=$(XS export mine spark-theme) || :; case $out in *'its moving pictures stay here'*) return 1 ;; *'saved '*) return 0 ;; *) return 2 ;; esac; }
rc=0; xours || rc=$?; [ "$rc" = 0 ] && ok "a kept work's moving pictures are ours, by the signed release beside it" || bad "kept is ours" "rc=$rc $out"
cp -R "$xd/releases" "$U/releases"; printf 'dawn\tfirst-light\tworks/first-light/x.mp4\t%s\t1\n' "$(gsum "$cfg")" > "$xd/exhibitions.tsv"
git -C "$xd/releases/exhibition-v1.git" update-ref -d refs/tags/exhibition-v1 && git -C "$xd/releases/exhibition-v1.git" -c user.name=test -c user.email=you@example.com -c gpg.format=ssh -c user.signingkey="$U/other" tag -s -m 'spark-shell-gallery exhibition-v1' exhibition-v1 "$(git -C "$X" rev-parse 'exhibition-v1^{commit}')"
git -C "$xd/releases/exhibition-v1.git" config gpg.ssh.program true
rc=0; xours || rc=$?; [ "$rc" = 1 ] && ok "a kept release signed by another key, its config saying any program may vouch, makes nothing ours" || bad "kept release forged" "rc=$rc $out"
rm -rf "$xd/releases" "$xd/exhibitions.tsv"; mv "$U/releases" "$xd/releases"
# no network: what is kept is whole, and the last one checked is there to look at
rc=0; out=$(X=$U/gone; XS exhibition) || rc=$?
[ "$rc" = 0 ] && printf '%s\n' "$out" | grep -q '^the gallery could not be reached' && printf '%s\n' "$out" | grep -q '^The last exhibitions seen, exhibition-v1:$' && printf '%s\n' "$out" | grep -q '^  low-tide .*, kept$' && ok "theme exhibition: with no network, the last one checked, and why" || bad "exhibition offline" "rc=$rc $out"
rc=0; out=$(X=$U/gone; XS first-light) || rc=$?
[ "$rc" = 0 ] && grep -qx 'THEME=first-light' "$cfg" && ok "a kept work is used with no network" || bad "kept offline" "rc=$rc $out"
out=$(X=$U/gone; XS let go dawn) || :
[ "$out" = 'let go: low-tide. first-light stays: it is in use' ] && [ "$(ls "$xd/works")" = first-light ] && [ -d "$xd/releases/exhibition-v1.git" ] && ok "theme let go: the work in use stays with the release that vouches for it, the rest leave, with no network" || bad "let go in use" "$out"
XS nord >/dev/null || :
if [ "$(uname -s)" != Darwin ]; then
    cp "$cfg" "$U/nord"; printf 'WALLPAPER=%s\n' "$xd/works/first-light/first-light-portrait.jpg" >> "$cfg"; out=$(XS let go first-light) || :; cp "$U/nord" "$cfg"
    [ "$out" = 'first-light stays: it is in use' ] && [ "$(ls "$xd/works")" = first-light ] && ok "theme let go: a work whose picture is the wallpaper stays" || bad "let go of a wallpaper" "$out"
fi
out=$(XS let go first-light) || :
[ "$out" = 'let go: first-light' ] && xnone && [ -z "$(ls -A "$xd/releases")" ] && ok "theme let go: the last work leaves, and its release with it" || bad "let go" "$out $(ls -R "$xd" | head)"
rc=0; xours || rc=$?; [ "$rc" = 1 ] && ok "let go, its moving pictures are no longer ours here" || bad "let go is not ours" "rc=$rc $out"
XS duplicate nord shared >/dev/null || :; out=$(XS export shared spark-theme) || :; shared=${out#saved }; XS delete shared >/dev/null || :
before=$(find "$xd" | sort); out=$(XS install "$shared") || :
[ -d "$HOME/.config/spark-shell/themes/shared" ] && [ "$(find "$xd" | sort)" = "$before" ] && ok "theme install writes nothing among the exhibitions" || bad "install beside exhibitions" "$out $(find "$xd")"
. "$REPO/test/exhibition_page.sh"
# what must be refused, each in a release of its own
xtag 2 "$U/other"; xno "a release signed by another key" "exhibition-v2 is not signed by a key in allowed-signers"; git -C "$X" tag -d exhibition-v2 >/dev/null
xtag 3 "$U/key" exhibition-v1x; xno "a signed tag under another name" "exhibition-v3 is not signed by a key in allowed-signers"; git -C "$X" tag -d exhibition-v3 >/dev/null
[ "$(cat "$xs/exhibition.floor")" = exhibition-v1 ] && ok "a refused release does not raise the floor" || bad "exhibition floor raised" "$(cat "$xs/exhibition.floor")"
cp "$X/exhibitions.tsv" "$U/list"
awk -F '\t' -v OFS='\t' '$3 ~ /low-tide-landscape-1/ { $4 = sprintf("%064d", 0) } { print }' "$U/list" > "$X/exhibitions.tsv"; xtag 4; xno "a file whose sha256 is not the list's" 'low-tide-landscape-1.png is not the file the list names' low-tide
awk -F '\t' -v OFS='\t' '$3 ~ /low-tide-landscape-1/ { $5 = $5 + 1 } { print }' "$U/list" > "$X/exhibitions.tsv"; xtag 5; xno "a file whose size is not the list's" 'low-tide-landscape-1.png is not the file the list names' low-tide
for f in 's|works/low-tide/look.env|works/low-tide/../look.env|' 's|works/low-tide/look.env|/etc/look.env|' 's|low-tide|..|' 's|^dawn|../dawn|' 's|low-tide/low-tide-landscape-1.png|low-tide/run.sh|'; do sed "$f" "$U/list" > "$X/exhibitions.tsv"; n=$((${n_:-5} + 1)); n_=$n; xtag "$n"; xno "a list changed by $f" "the exhibitions' list is not as its format says"; done
cp "$U/list" "$X/exhibitions.tsv"; xpage '../dawn'; xtag 11; xno "an exhibition's id that is no name" "own page does not name the works its list does"
xpage dawn open '"first-light"'; xtag 12; xno "a work the page does not name" "own page does not name the works its list does"
xpage dawn closed; xtag 13; xno "an exhibition that is closed" "has no exhibition or work named dawn"
mv "$X/works/low-tide" "$X/works/nord"; mv "$X/works/nord/low-tide-landscape-1.png" "$X/works/nord/nord-landscape-1.png"; mv "$X/posters/low-tide.jpg" "$X/posters/nord.jpg"; xlist; xpage dawn open '"first-light", "nord"'; xtag 14
xno "a work by the name of a theme of spark-shell's own" "nord is the name of something of spark-shell's own"
mv "$X/works/nord" "$X/works/low-tide"; mv "$X/works/low-tide/nord-landscape-1.png" "$X/works/low-tide/low-tide-landscape-1.png"; mv "$X/posters/nord.jpg" "$X/posters/low-tide.jpg"; xpage
rm -f "$X/works/low-tide/palette.env"; xlist; ln -s /etc/passwd "$X/works/low-tide/palette.env"; xtag 15; xno "a link in a work" 'its files in the signed release are not the ones the list names' low-tide
rm -f "$X/works/low-tide/palette.env"; cp "$G/themes/harbor/palette.env" "$X/works/low-tide/palette.env"; xlist; xtag 16
rm -rf "$xd"; mkdir -p "$U/elsewhere" "$xd"; ln -s "$U/elsewhere" "$xd/works"; rc=0; out=$(XS keep low-tide) || rc=$?
[ "$rc" = 1 ] && [ -z "$(ls -A "$U/elsewhere")" ] && ok "theme keep: a link in the place of its folder is not followed" || bad "keep through a link" "rc=$rc $out"; rm -rf "$xd"
git clone -q --bare "$X" "$U/oldshows" && git -C "$U/oldshows" config uploadpack.allowFilter true; git -C "$U/oldshows" tag -d exhibition-v16 >/dev/null
rc=0; out=$(X=$U/oldshows; XS keep low-tide) || rc=$?
[ "$rc" = 1 ] && [ "$out" = 'spark-shell theme: the gallery offers exhibition-v15, older than the exhibition-v16 seen before: not taken' ] && ok "theme keep: a release older than one seen before is refused" || bad "exhibition older" "rc=$rc $out"
mkdir -p "$X/works/many"; i=0; while [ "$i" -lt 30 ]; do dd if=/dev/urandom of="$X/works/many/$i" bs=1024 count=90 2>/dev/null; i=$((i + 1)); done; xtag 17
rc=0; out=$(XS keep low-tide) || rc=$?
case $out in *"the gallery's exhibition-v17 could not be fetched"*) ;; *) rc=said ;; esac
[ "$rc" = 1 ] && [ "$(du -sk "$xs/exhibition.git" | cut -f1)" -le 2048 ] && ok "theme exhibition: a release past what a look may write is cut" || bad "exhibition limit" "rc=$rc $out"
# an older release kept beside the one a keep reads (v99 sorts after v100): asking whether the first work's moving
# pictures are ours reads every kept release, and the next work is still taken by the list of the release being kept
rm -rf "$X/works/many" "$xd"; xlist; xpage; xtag 99; XS keep low-tide >/dev/null || :
mv "$X/works/low-tide" "$X/works/high-noon"; mv "$X/works/high-noon/low-tide-landscape-1.png" "$X/works/high-noon/high-noon-landscape-1.png"; mv "$X/posters/low-tide.jpg" "$X/posters/high-noon.jpg"
printf 'FORMAT=2\nPALETTE=picture\nWALLPAPER=picture\nPICTURE=high-noon-landscape-1.png\n' > "$X/works/high-noon/look.env"; xlist; xpage dawn open '"first-light", "high-noon"'; xtag 100
rc=0; out=$(XS keep dawn) || rc=$?
[ "$rc" = 0 ] && [ "$(ls "$xd/works" | tr '\n' ' ')" = 'first-light high-noon low-tide ' ] && [ "$(ls "$xd/releases" | tr '\n' ' ')" = 'exhibition-v100.git exhibition-v99.git ' ] && [ ! -e "$xd/.new" ] \
    && ok "theme keep: an older release kept beside it does not change the list the rest of the keep reads" || bad "keep beside an older release" "rc=$rc $out $(ls "$xd/works" "$xd/releases" 2>&1 | tr '\n' ' ')"

# shellcheck extended-analysis=false
# ------------------------------------------------- art: families and variants
# A family is one visual concept. Its variants, dark and light, are themes of
# their own, each with its own composition, never one picture inverted. A
# family file (gallery/family/ID.json, or yours in families/) says what a
# look.env cannot: the variants, the medium, whether the art may move, a
# portrait companion and the panels for two and three screens. A theme with no
# family is read from its own look.env, so every theme has the same shape. The
# file is data: jq reads it, each key is checked, and a picture it names is a
# plain PNG or JPEG in the variant's own folder.
# sets: ART_FORMAT ART_SCREENS ART_STILLS_CONF FAMILY_CORE FAMILY_MAX FAMILY_RULES SCENES_PIXEL
# reads: CONFIG_DIR CORE_DIR EXHIBITION_DIR LOOKS_DIR MODE OS PALETTE_DIR PANEL_SEP REPO STATE_DIR TAB THEME_FILE_PICTURE_MAX TMP WALL_CACHE WALL_SCENES WALL_SHIPPED
ART_FORMAT=1   # a newer format is refused, not half read
ART_STILLS_CONF=$CONFIG_DIR/stills.conf   # each screen's own still, as sway reads it at its start: drawn once, in the first frame
art_stills_off() {   # off, off desktop: the stills' file is spark-shell's own and goes; the screens as the person arranged them (screens.conf) stay
    [ -f "$ART_STILLS_CONF" ] || return 0
    if [ "$MODE" = dry ]; then row would stills "$ART_STILLS_CONF removed"; return 0; fi
    rm -f "$ART_STILLS_CONF"; row ok stills "$ART_STILLS_CONF removed"
}
FAMILY_CORE=$REPO/gallery/family
FAMILY_MAX=16384
SCENES_PIXEL='garoa horizon watch problem continue crossing'
FAMILY_RULES='
def text($n): type == "string" and length >= 1 and length <= $n and test("^[ -~]*$");
def picture: type == "string" and test("^[A-Za-z0-9][A-Za-z0-9_-]{0,63}[.](png|jpg|jpeg)$");
def extra($keys): keys_unsorted - $keys;
def panel: type == "object" and length >= 1 and (extra(["landscape", "portrait"]) | length == 0) and all(.[]; picture);
def problems:
  if type != "object" then ["it is not a JSON object"]
  elif (.format | type) != "number" then ["its format is not a number"]
  elif .format > $fmt then ["it was made by a newer spark-shell (format \(.format), this one reads \($fmt)) -- spark-shell update"]
  elif .format != $fmt then ["its format is not \($fmt)"]
  else [
    (extra(["format", "id", "title", "media", "note", "clock", "variants"])[] | "it has a key format \($fmt) has not: \(.)"),
    (if (.id | type == "string" and test("^[a-z][a-z0-9-]{0,39}$")) then empty else "its id is not lowercase letters, digits and dashes, 40 at most" end),
    (if (.title | text(40)) then empty else "its title is not plain text of 40 characters at most" end),
    (if (.media | IN("vector", "illustration", "cinematic", "pixel", "picture", "color")) then empty else "its media is not vector, illustration, cinematic, pixel, picture or color" end),
    (if has("note") and ((.note | text(160)) | not) then "its note is not plain text of 160 characters at most" else empty end),
    (if has("clock") and (.clock | type) != "boolean" then "its clock is not true or false" else empty end),
    (if (.variants | type) != "object" or (.variants | length) == 0 then "it has no variants"
     else (.variants | extra(["dark", "light"])[] | "it has a variant that is not dark or light: \(.)"),
          (.variants | to_entries[] | .key as $v | .value |
             if type != "object" then "its \($v) variant is not an object"
             else (extra(["theme", "portrait", "panels", "motion"])[] | "its \($v) variant has a key format \($fmt) has not: \(.)"),
                  (if (.theme | type == "string" and test("^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")) then empty else "its \($v) variant names no theme" end),
                  (if has("portrait") and ((.portrait | picture) | not) then "its \($v) portrait is not the name of a PNG or JPEG" else empty end),
                  (if has("motion") and ((.motion | IN("ambient", "still")) | not) then "its \($v) motion is not ambient or still" else empty end),
                  (if has("panels") | not then empty
                   elif (.panels | type) != "object" or (.panels | length) == 0 then "its \($v) panels are not panels for 2 or 3 screens"
                   else (.panels | extra(["2", "3"])[] | "its \($v) panels are for 2 or 3 screens, not \(.)"),
                        (.panels | to_entries[] | select(.key | IN("2", "3")) | .key as $n | .value |
                           if type != "array" or length != ($n | tonumber) then "its \($v) panels for \($n) screens are not \($n) panels"
                           elif all(.[]; panel) | not then "its \($v) panels for \($n) screens name something that is not a PNG or JPEG"
                           else empty end)
                   end)
             end)
     end)
  ] end;
problems | first // empty'
jq_need() { command -v jq >/dev/null 2>&1 || refuse_in theme "jq is not installed, and it reads a theme's family"; }   # before a word that reads or writes one
family_files() {   # -> the family files, yours first, one a line; an id once: a theme's own (family.json in its folder, its id the folder's name), then the shared
    for _ff in "$PALETTE_DIR"/*/family.json "$LOOKS_DIR"/*/family.json "$CORE_DIR"/*/family.json "$EXHIBITION_DIR"/works/*/family.json "$CONFIG_DIR"/families/*.json "$FAMILY_CORE"/*.json; do [ -f "$_ff" ] && printf '%s\n' "$_ff"; done \
        | awk -F/ '{ k = ($NF == "family.json") ? $(NF - 1) ".json" : $NF } !seen[k]++'
}
family_why() {   # family_why FILE [AS] -> nothing and 0 for a family this spark-shell reads (one about to be AS); else why in one line and 1
    [ -f "$1" ] && [ ! -L "$1" ] || { echo "$(tl 'it is not a plain file')"; return 1; }
    [ "$(wc -c < "$1" | tr -d ' ')" -le "$FAMILY_MAX" ] || { echo "$(tl 'it is over %s KiB' "$((FAMILY_MAX / 1024))")"; return 1; }
    [ "$(LC_ALL=C tr -d '\n\t -~' < "$1" | wc -c)" -eq 0 ] || { echo "$(tl 'it holds a byte that is not plain text')"; return 1; }   # counted: to grep a NUL ends the line
    command -v jq >/dev/null 2>&1 || { echo "$(tl 'jq is not installed, and it reads a family')"; return 1; }
    _fw=$(jq -r --argjson fmt "$ART_FORMAT" "$FAMILY_RULES" "$1" 2>/dev/null) || { echo "$(tl 'it is not JSON')"; return 1; }
    _fw=$(printf '%s\n' "$_fw" | scrub_text | sed -n 1p | cut_chars 200)   # a key of its own may be in it
    [ -z "$_fw" ] || { echo "$_fw"; return 1; }
    set -- "$1" "${2:-$1}"; _fi=${2##*/}; [ "$_fi" != family.json ] || { _fi=${2%/family.json}; _fi=${_fi##*/}.json; }
    [ "$_fi" = "$(jq -r .id "$1").json" ] || { echo "$(tl "its id is not its file's name")"; return 1; }
    # a theme's own names that theme among its variants: a theme that came from someone else speaks for itself alone
    [ "${2##*/}" != family.json ] || jq -e --arg t "${_fi%.json}" 'any(.variants[]; .theme == $t)' "$1" >/dev/null 2>&1 || { echo "$(tl 'it is in the folder of a theme it does not name')"; return 1; }
    # the themes it names are here, and each picture is a plain PNG or JPEG in its variant's folder
    jq -r '.variants | to_entries[] | .key as $v | .value as $x
        | ([$v, $x.theme, ""] | @tsv), ([$x.portrait // empty, ($x.panels // {} | .[][] | .[])] | unique[] | [$v, $x.theme, .] | @tsv)' "$1" > "$TMP/family.files" || { echo "$(tl 'it could not be read')"; return 1; }
    while IFS="$TAB" read -r _fv _ft _fp; do
        if [ "${2##*/}" = family.json ] && [ "$_ft" = "${_fi%.json}" ]; then _fd=${2%/family.json}   # its own theme: the folder it is in, there or on its way in
        else
            case $(theme_kind "$_ft") in ''|none) [ "${2##*/}" != family.json ] || continue   # the theme goes on without a variant that is gone
                echo "$(tl 'its %s variant names %s, which is no theme here' "$_fv" "$_ft")"; return 1 ;; esac
            [ -n "$_fp" ] || continue
            _fd=$(theme_dir "$_ft"); [ -n "$_fd" ] || { echo "$(tl 'its %s variant names %s, and %s has no folder to hold it' "$_fv" "$_fp" "$_ft")"; return 1; }
        fi
        [ -n "$_fp" ] || continue
        [ -f "$_fd/$_fp" ] && [ ! -L "$_fd/$_fp" ] || { echo "$(tl 'its %s variant names %s, which is not a plain file in the folder of %s' "$_fv" "$_fp" "$_ft")"; return 1; }
        _fq=$(gallery_picture_ok "$_fd/$_fp" "$THEME_FILE_PICTURE_MAX") || { echo "$(tl 'its %s variant names %s: %s' "$_fv" "$_fp" "${_fq#its picture is }")"; return 1; }
    done < "$TMP/family.files"
}
family_for() {   # family_for THEME -> the file of the family it is a variant of, or false; a theme from a file someone shared speaks for itself alone, whatever it names
    _fl=$(theme_label "$1")
    family_files | while IFS= read -r _ff; do
        case $_ff in */"$1"/family.json) ;; */family.json) [ ! -e "${_ff%/*}/.guest" ] || continue ;; esac
        grep -qF -e "\"$_fl\"" -e "\"core-$_fl\"" -e "\"$1\"" "$_ff" 2>/dev/null || continue   # no mention, no jq
        jq -e --arg t "$1" --arg l "$_fl" 'any(.variants[]?; (.theme? // "") as $k | $k == $t or $k == $l or ($k | ltrimstr("core-")) == $l)' "$_ff" >/dev/null 2>&1 || continue
        family_why "$_ff" >/dev/null || continue
        printf '%s\n' "$_ff"; break
    done | grep .
}
family_problems() {   # -> FILE<tab>why for each family file this spark-shell refuses
    family_files | while IFS= read -r _ff; do _fw=$(family_why "$_ff") || printf '%s\t%s\n' "$_ff" "$_fw"; done
}
check_art() {   # the family files are read; a refused one is named, never half used
    command -v jq >/dev/null 2>&1 || { chk art ok "na (no jq)"; return; }
    family_problems > "$TMP/art.refused"
    if [ -s "$TMP/art.refused" ]; then
        IFS="$TAB" read -r _caf _caw < "$TMP/art.refused"
        chk art warn "${_caf##*/} is not read: $_caw$([ "$(grep -c '' "$TMP/art.refused")" -lt 2 ] || printf ' (and %s more)' "$(($(grep -c '' "$TMP/art.refused") - 1))")" "correct or remove $_caf"
    else chk art ok "$(family_files | grep -c '') families, each read"; fi
}
art_wall() {   # art_wall THEME -> the wallpaper it brings: a drawing, a scene, picture, a color or default
    _awd=$(theme_dir "$1")
    if [ -n "$_awd" ]; then _aww=$(look_get "$_awd" WALLPAPER); printf '%s' "${_aww:-default}"; return 0; fi
    wall_for_palette "$(theme_label "$1")" || printf default
}
art_media() {   # art_media WALLPAPER -> vector, illustration, pixel, picture or color
    case $1 in picture) echo picture; return ;; esac
    if wall_scene "$1"; then case " $SCENES_PIXEL " in *" $1 "*) echo pixel ;; *) echo illustration ;; esac
    elif wall_shipped "$1"; then echo vector
    else echo color; fi
}
art_variant() {   # art_variant THEME -> dark or light, by its background
    _avp=$(palette_file "$1") || { echo dark; return 0; }
    awk -F= '$1 == "THEME_BG" { b = tolower($2); gsub(/[^0-9a-f]/, "", b) }
        function hx(s, i) { return (index("0123456789abcdef", substr(s, i, 1)) - 1) * 16 + index("0123456789abcdef", substr(s, i + 1, 1)) - 1 }
        END { print ((hx(b, 1) * 299 + hx(b, 3) * 587 + hx(b, 5) * 114) / 1000 < 128 ? "dark" : "light") }' "$_avp"
}
art_drawn() {   # art_drawn WALLPAPER VIEW -> 0 when a shipped drawing has its own view beside it: NAME-portrait.svg for a turned screen, NAME-2.svg for a second landscape
    case $1 in ''|*/*) return 1 ;; esac
    wall_shipped "$1" && ! wall_scene "$1" && [ -f "$REPO/gallery/wallpaper/$1-$2.svg" ]
}
scene_second() { scene_info "$1" 1920x1080 2>/dev/null | jq -e '(.views // [1]) | index(2) != null' >/dev/null 2>&1; }   # scene_second SCENE -> 0 when the scene draws a second landscape
art_views() {   # art_views WALLPAPER -> "PORTRAIT SECOND": authored (a scene's own), drawn (a drawing's own) or fitted; scene, drawing or none. A theme is three pictures: a portrait and two landscapes
    if wall_scene "$1"; then if scene_second "$1"; then echo "$(tl 'authored scene')"; else echo "$(tl 'authored none')"; fi; return 0; fi
    _avp=fitted; ! art_drawn "$1" portrait || _avp=drawn
    _avs=none; ! art_drawn "$1" 2 || _avs=drawing
    echo "$_avp $_avs"
}
art_of() {   # art_of THEME -> one line of JSON: its family, from the family file or, with none, from the theme itself
    _aw=$(art_wall "$1")
    _amv=still; ! motion_has "$_aw" || _amv=ambient
    _apt=$(art_views "$_aw"); _aov=${_apt#* }; _apt=${_apt% *}   # every scene draws its own portrait view, and a drawing may
    _awp=$(theme_dir "$1")/$(look_get "$(theme_dir "$1")" PICTURE); [ "$_aw" != picture ] || [ ! -f "${_awp%.*}.mp4" ] || _amv=ambient
    if _af=$(family_for "$1"); then
        jq -c --arg t "$1" --arg l "$(theme_label "$1")" --arg wall "$_aw" --arg mv "$_amv" --arg pt "$_apt" --arg sv "$_aov" '
            ([.variants | to_entries[] | select(.value.theme == $t or .value.theme == $l or (.value.theme | ltrimstr("core-")) == $l)] | first) as $me
            | {format, id, title, media, note: (.note // null), clock: (if has("clock") then .clock else true end), source: "family",
               variants: (.variants | map_values(.theme)), variant: $me.key, theme: $me.value.theme, wallpaper: $wall,
               motion: (if $me.value.motion == "still" then "still" else $mv end),
               portrait: (if $me.value.portrait then "authored" else $pt end), portrait_file: ($me.value.portrait // null),
               panels: ($me.value.panels // {}), second: (if ($me.value.panels // {}) == {} and $sv != "none" then $sv else null end),
               screens: ([1] + ($me.value.panels // {} | keys | map(tonumber)) + (if ($me.value.panels // {}) == {} and $sv != "none" then [2] else [] end))}' "$_af"
        return
    fi
    _av=$(art_variant "$1")
    jq -nc --arg t "$1" --arg l "$(theme_label "$1")" --arg wall "$_aw" --arg mv "$_amv" --arg pt "$_apt" --arg sv "$_aov" --arg v "$_av" --arg m "$(art_media "$_aw")" '
        {format: 1, id: $l, title: $l, media: $m, note: null, clock: true, source: "theme",
         variants: {($v): $t}, variant: $v, theme: $t, wallpaper: $wall, motion: $mv,
         portrait: $pt, portrait_file: null, panels: {}, second: (if $sv != "none" then $sv else null end),
         screens: ([1] + (if $sv != "none" then [2] else [] end))}'
}
art_words() {   # art_words THEME -> "everforest, dark (light: everforest-light), vector, still, portrait fitted"
    art_of "$1" | jq -r '.variant as $v | [.id, ($v + (.variants | to_entries | map(select(.key != $v) | " (" + .key + ": " + .value + ")") | join(""))), .media, .motion,
        ("portrait " + .portrait), (if .second then "a second landscape" elif (.screens | length) > 1 then "panels for " + (.screens[1:] | map(tostring) | join(" and ")) + " screens" else empty end)] | join(", ")'
}
theme_variant() {   # theme_variant [dark|light] -- the theme in use in its other variant
    [ -n "${THEME:-}" ] && [ "$THEME" != none ] || refuse_in theme "no theme is in use -- spark-shell theme NAME first"
    [ -n "$(theme_kind "$THEME")" ] || refuse_in theme "$THEME, the theme in use, is no longer here -- spark-shell theme NAME first"
    _tva=$(art_of "$THEME"); _tvn=$(printf '%s' "$_tva" | jq -r .variant)
    [ -n "${1:-}" ] || { printf 'variant %s %s %s\n' "$_tvn" "$PANEL_SEP" "$(printf '%s' "$_tva" | jq -r '.variants | keys | join(" or ")')"; return 0; }
    [ $# -eq 1 ] || refuse_in theme "variant takes one word: dark or light"
    case $1 in dark|light) ;; *) refuse_in theme "variant takes dark or light" ;; esac
    [ "$1" != "$_tvn" ] || { echo "$(tl '%s is the %s variant already' "$(theme_label "$THEME")" "$1")"; return 0; }
    _tvt=$(printf '%s' "$_tva" | jq -r --arg v "$1" '.variants[$v] // empty')
    [ -n "$_tvt" ] || refuse_in theme "$(theme_label "$THEME") has no $1 variant"
    theme_apply "$_tvt"
}
art_index() { dirs_cached art.index "$(THEME_DIRS) $LOOKS_DIR $FAMILY_CORE $CONFIG_DIR/families" art_index_now; }   # -> {THEME: {family, title, media, variant, variants}} for every theme here, kept until a theme or family file changes
family_shapes() {   # -> the families as one JSON array, read in one pass: each of the shape family_why asks for, a theme's own (own) for that theme alone. Their pictures are looked at when one is used
    family_files | tr '\n' '\000' | xargs -0 jq -Rnc --argjson fmt "$ART_FORMAT" --argjson max "$FAMILY_MAX" "${FAMILY_RULES%problems | first // empty}"'
        [reduce (inputs | [input_filename, .]) as [$f, $l] ({}; .[$f] += $l + "\n") | to_entries[]
         | (.key | split("/") | if .[-1] == "family.json" then {own: true, id: .[-2]} else {own: false, id: (.[-1] | rtrimstr(".json"))} end) as $at
         | .value | select(length <= $max and test("^[ -~\t\n]*$")) | (try fromjson catch null)
         | select(type == "object") | select((problems | length) == 0 and .id == $at.id and (($at.own | not) or any(.variants[]; .theme == $at.id)))
         | if $at.own then . + {own: .id} else . end]' /dev/null | jq -cs 'add // []'
}
art_index_now() {
    family_shapes > "$TMP/art.families"
    theme_facts | awk -F '\t' -v OFS='\t' -v drawn="$WALL_SHIPPED" -v scenes=" $WALL_SCENES " -v pixel=" $SCENES_PIXEL " '
        BEGIN { n = split(drawn, e, " "); for (i = 1; i <= n; i++) { split(e[i], d, ":"); vector[d[1]] = 1; if (!(d[2] in brings)) brings[d[2]] = d[1] } }
        {   # art_wall, then art_media of it
            w = $4 != "-" ? $8 : $3 in brings ? brings[$3] : "-"
            m = w == "picture" ? "picture" : index(pixel, " " w " ") ? "pixel" : index(scenes, " " w " ") ? "illustration" : w in vector ? "vector" : "color"
            print $1, $3, m, $5
        }' | jq -Rnc --slurpfile f "$TMP/art.families" '
        ([$f[0][] | . as $x | .variants | to_entries[] | select($x.own == null or .value.theme == $x.own) | {key: .value.theme, value: {family: $x.id, title: $x.title, media: $x.media, variant: .key,
            variants: ($x.variants | map_values(.theme))}}] | from_entries) as $fam
        | reduce (inputs | split("\t")) as [$k, $l, $m, $v] ({};
            .[$k] = ($fam[$k] // $fam[$l] // $fam["core-" + $l] // {family: null, title: $l, media: $m, variant: $v, variants: {($v): $k}}))'
}
art_mime() { case $(printf '%s' "${1##*.}" | tr 'A-Z' 'a-z') in jpg|jpeg) echo image/jpeg ;; *) echo image/png ;; esac; }   # art_mime FILE -> its data URI type
art_edges() {   # art_edges PICTURE #GROUND SCRATCH.png -> "#TOP #BOTTOM": the colors along its top and bottom, else the ground twice
    if pic_small "$1" "$3" && _aeg=$(python3 -I "$REPO/lib/look.py" edges "$3" 2>/dev/null); then printf '%s' "$_aeg"
    else printf '%s %s' "$2" "$2"; fi
    rm -f "$3"
}
theme_screens() {   # theme_screens -- what each screen shows, from the left
    [ $# -eq 0 ] || refuse_in theme "screens takes no word"
    [ "$OS" != Darwin ] || refuse_in theme "not on macOS, which has its own desktop"
    command -v jq >/dev/null 2>&1 && wm_up || refuse_in theme "the screens are the desktop's: run it inside it"
    theme_load
    _tsl=$(art_screens); [ -n "$_tsl" ] || refuse_in theme "sway shows no screen on"
    _tsn=$(printf '%s\n' "$_tsl" | grep -c ''); _tsd=$(theme_dir "${THEME:-none}")
    printf '%s\n' "$_tsl" | while IFS="$TAB" read -r _tsa _tsi _tst _tso _tss _tsr _tsf _tsm; do
        case ${WALLPAPER:-default} in default|none) _tsw="the background" ;; '#'*) _tsw="the color $WALLPAPER" ;; *) _tsw='' ;; esac
        if [ -z "$_tsw" ] && art_wall_theirs; then _tsw="your wallpaper as you set it"; fi
        if [ -z "$_tsw" ]; then
            case $_tsr:$_tsm in
                landscape:*) _tsw="the art"; [ -z "$_tsd" ] || case ${WALLPAPER:-} in "$_tsd"/?*) _tsw="the wallpaper (${WALLPAPER##*/})" ;; esac ;;   # a theme's own picture by its name
                panel*:scene2) _tsw="the scene's second view" ;;
                panel*:drawing2) _tsw="the drawing's second view" ;;
                portrait:drawn) _tsw="the illustration drawn for a portrait screen" ;;
                panel*) _tsw="$_tsr ($_tsf)" ;;
                chosen:*) _tsw="the wallpaper ($_tsf)" ;;
                portrait:fill) _tsw="its portrait ($_tsf)" ;;
                portrait:scene) _tsw="the scene drawn for a portrait screen" ;;
                *) _tsw="the art fitted, never cropped" ;;
            esac
        fi
        printf '%-10s %s of %s from the left, %s %s: %s\n' "$_tsa" "$_tst" "$_tsn" "$_tso" "$_tss" "$_tsw"
    done
}
art_fit() {   # art_fit PICTURE WxH "#TOP #BOTTOM" OUT -> the picture whole inside WxH, its own top and bottom colors carried on above and below it, a PNG; never cropped
    command -v base64 >/dev/null 2>&1 && command -v rsvg-convert >/dev/null 2>&1 && [ -f "$1" ] || return 1
    _afw=${2%x*}; _afh=${2#*x}; _aft=${3%% *}; _afb=${3##* }
    { printf '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="%s" height="%s">' "$_afw" "$_afh"
      printf '<rect width="%s" height="%s" fill="%s"/><rect y="%s" width="%s" height="%s" fill="%s"/>' "$_afw" "$((_afh / 2))" "$_aft" "$((_afh / 2))" "$_afw" "$((_afh - _afh / 2))" "$_afb"
      printf '<image width="%s" height="%s" preserveAspectRatio="xMidYMid meet" xlink:href="data:%s;base64,' "$_afw" "$_afh" "$(art_mime "$1")"
      base64 < "$1" | tr -d '\n'; printf '"/></svg>\n'; } > "$4.svg" && rsvg-convert -w "$_afw" -h "$_afh" -o "$4.new" "$4.svg" 2>/dev/null && mv "$4.new" "$4"; _afr=$?
    rm -f "$4.svg" "$4.new"; return "$_afr"
}
art_frame() {   # art_frame PICTURE WxH #GROUND #EDGE OUT -> the picture whole, as a screen with a hairline edge, centered on the ground
    command -v base64 >/dev/null 2>&1 && command -v rsvg-convert >/dev/null 2>&1 && [ -f "$1" ] || return 1
    _arw=${2%x*}; _arh=${2#*x}; _arm=$((_arh / 18)); _ari=$((_arh - 2 * _arm))
    set -- "$@" $(png_size "$1"); [ -n "${7:-}" ] || return 1
    _arpw=$((${6} * _ari / ${7})); _arx=$(((_arw - _arpw) / 2))
    { printf '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="%s" height="%s"><rect width="100%%" height="100%%" fill="%s"/>' "$_arw" "$_arh" "$3"
      printf '<image x="%s" y="%s" width="%s" height="%s" preserveAspectRatio="xMidYMid meet" xlink:href="data:%s;base64,' "$_arx" "$_arm" "$_arpw" "$_ari" "$(art_mime "$1")"
      base64 < "$1" | tr -d '\n'
      printf '"/><rect x="%s" y="%s" width="%s" height="%s" fill="none" stroke="%s" stroke-width="2"/></svg>\n' "$((_arx - 1))" "$((_arm - 1))" "$((_arpw + 2))" "$((_ari + 2))" "$4"; } > "$5.svg" \
        && rsvg-convert -w "$_arw" -h "$_arh" -o "$5.new" "$5.svg" 2>/dev/null && mv "$5.new" "$5"; _arr=$?
    rm -f "$5.svg" "$5.new"; return "$_arr"
}
art_strip() {   # art_strip OUT HEIGHT #GROUND PICTURE... -> the pictures side by side, each 16:9 at HEIGHT with a gap of the ground: a preview of panels
    command -v base64 >/dev/null 2>&1 && command -v rsvg-convert >/dev/null 2>&1 || return 1
    _aso=$1; _ash=$2; _asg=$3; shift 3; _asw=$((_ash * 16 / 9)); _asn=$#; _asgap=$((_ash / 24))
    _astw=$((_asn * _asw + (_asn - 1) * _asgap))
    { printf '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="%s" height="%s"><rect width="100%%" height="100%%" fill="%s"/>' "$_astw" "$_ash" "$_asg"
      _asx=0; for _asp; do
          printf '<image x="%s" width="%s" height="%s" preserveAspectRatio="xMidYMid meet" xlink:href="data:%s;base64,' "$_asx" "$_asw" "$_ash" "$(art_mime "$_asp")"
          base64 < "$_asp" | tr -d '\n'; printf '"/>'; _asx=$((_asx + _asw + _asgap))
      done; printf '</svg>\n'; } > "$_aso.svg" && rsvg-convert -w "$_astw" -h "$_ash" -o "$_aso.new" "$_aso.svg" 2>/dev/null && mv "$_aso.new" "$_aso"; _asr=$?
    rm -f "$_aso.svg" "$_aso.new"; return "$_asr"
}
# The screens: each one's place from the left, its turn and its size, and the
# picture the theme has for it. A family's panels are a row of landscape
# pictures: they go to the landscape screens in their order from the left, the
# set for that many landscape screens (or the largest smaller one), so a turned
# screen beside them never takes one's place; a screen past the set shows the
# art. A turned screen takes its place's panel portrait, the portrait
# companion, a scene's own portrait view, or the art fitted with its own edges
# carried on: never one picture stretched over turned screens, never a forced
# crop.
ART_SCREENS='
def pick($p; $tall): if $p == null then null elif $tall then ($p.portrait // null) else ($p.landscape // null) end;
[.[] | select(.active)
  | {name, id: ([.make, .model, .serial] | map(if . == null or . == "" then "Unknown" else . end) | join(" ")),
     x: .rect.x, y: .rect.y, tall: (.rect.height > .rect.width),
     size: "\((.rect.width * (.scale // 1)) | floor)x\((.rect.height * (.scale // 1)) | floor)"}]
| sort_by(.x, .y) | . as $all | length as $n
| ([.[] | select(.tall | not)] | length) as $k
| ($art.panels[$n | tostring] // null) as $set
| ([$art.panels | to_entries[] | select((.key | tonumber) <= $k)] | max_by(.key | tonumber) | .value) as $wide
| range(0; $n) as $i | $all[$i] as $o | ($i + 1) as $at
| ([$all[0:$i][] | select(.tall | not)] | length + 1) as $w
| (if $o.tall then ((if $set then pick($set[$i]; true) else null end) // $art.portrait_file)
   elif $wide then pick($wide[$w - 1]; false) else null end) as $file
| (if $o.tall and $file then ["portrait", $file, "fill"]
   elif $o.tall and $art.portrait == "authored" then ["portrait", "-", "scene"]
   elif $o.tall and $art.portrait == "drawn" then ["portrait", "-", "drawn"]
   elif $o.tall then ["fitted", "-", "fit"]
   elif $file then ["panel \($w) of \($wide | length)", $file, "fill"]
   elif $w == 2 and $wide == null and $art.second == "scene" then ["panel 2 of 2", "-", "scene2"]
   elif $w == 2 and $wide == null and $art.second == "drawing" then ["panel 2 of 2", "-", "drawing2"]
   else ["landscape", "-", "fill"] end) as $r
| [$o.name, $o.id, ($at | tostring), (if $o.tall then "portrait" else "landscape" end), $o.size] + $r | @tsv'
art_screens() {   # [OUTPUTS-JSON-FILE] -> NAME<tab>ID<tab>AT<tab>TURN<tab>WxH<tab>ROLE<tab>FILE<tab>MODE per screen on, from the left; FILE - for none (a tab is IFS white space: an empty field would vanish)
    _asa=$(art_of "${THEME:-none}")
    _asw=$(printf '%s' "$_asa" | jq -r .wallpaper); _asd=$(theme_dir "${THEME:-none}")
    case ${WALLPAPER:-default} in
        "$_asw") ;;
        "$_asd"/*) [ "$_asw" = picture ] || _asa='' ;;
        *) _asa='' ;;
    esac
    # another wallpaper than the theme's own: read from itself, no companion of the theme's; a scene or a drawing brings its own views
    [ -n "$_asa" ] || { _asq=$(art_views "${WALLPAPER:-}"); _asa=$(printf '{"panels": {}, "portrait_file": null, "portrait": "%s", "second": "%s"}' "${_asq% *}" "${_asq#* }"); }
    _asc=''; case ${WALLPAPER:-} in "$_asd"/?*) [ -z "$_asd" ] || _asc=${WALLPAPER#"$_asd"/} ;; esac   # a picture of the theme's own, chosen
    # the chosen picture is on a screen: where the panels leave it out, the first landscape screen's panel gives way to it
    if [ -n "${1:-}" ]; then cat "$1"; else wm_outputs; fi 2>/dev/null | jq -r --argjson art "$_asa" "$ART_SCREENS" 2>/dev/null \
        | awk -F '\t' -v OFS='\t' -v c="$_asc" '{ r[NR] = $0; f[NR] = $7; if ($7 == c) on = 1; if (!p && $4 == "landscape" && $6 ~ /^panel /) p = NR }
            END { for (i = 1; i <= NR; i++) { if (i == p && c != "" && !on) { $0 = r[i]; $6 = "chosen"; $7 = c; r[i] = $0 }; print r[i] } }' || :
}
art_stills() {   # -> the theme's own landscape pictures, full paths, one a line: its picture, then its panels'
    _ast=$(theme_dir "${THEME:-none}"); [ -n "$_ast" ] || return 0
    { printf '%s\n' "$(look_get "$_ast" PICTURE)"; ! command -v jq >/dev/null 2>&1 || art_of "$THEME" | jq -r '.panels[][] | .landscape // empty'; } \
        | awk 'NF && !seen[$0]++' | while IFS= read -r _asf; do [ ! -f "$_ast/$_asf" ] || printf '%s\n' "$_ast/$_asf"; done
}
art_still() {   # art_still NAME -> the theme's own landscape picture NAME (its file's name with or without the extension, or its role: landscape-2), full path; else false
    art_stills | while IFS= read -r _asf; do _asb=${_asf##*/}; case $1 in "$_asb"|"${_asb%.*}"|"$(art_role "$_asf")") printf '%s' "$_asf"; exit 0 ;; esac; done | grep .
}
art_role() {   # art_role FILE [THEME] -> its role in the theme (the one in use by default): its name without the extension and the theme's name before it (landscape-1)
    _arb=${1##*/}; _arb=${_arb%.*}; _arb=${_arb#"${2:-${THEME:-}}"-}; printf '%s' "$_arb"
}
art_named() {   # art_named FILE THEME -> a file the theme names by its role (THEME-landscape-1.jpg) as landscape 1; any other by its file name
    case ${1##*/} in "$2"-*) art_label "$1" "$2" ;; *) printf '%s' "${1##*/}" ;; esac
}
art_label() { art_role "$1" "${2:-}" | tr '_-' '  '; }   # art_label FILE [THEME] -> its role as the list says it, lowercase as every label: landscape 1
art_wall_theirs() {   # -> 0 when the wallpaper is a picture or a color of the person's own; a theme's own picture, in its folder, is the theme's
    _awt=$(theme_dir "${THEME:-none}")
    if [ -n "$_awt" ]; then case ${WALLPAPER:-} in "$_awt"/*) return 1 ;; esac; fi
    wall_yours || wall_color
}
file_named() { printf '%s' "${1##*/}" | tr -d '\001-\037\177' | cut_chars 80; }   # file_named PATH -> its name, as plain words: it may be a stranger's
pic_why() {   # pic_why FILE -> nothing and 0 for a whole picture a screen can show (a PNG, JPEG, WebP or GIF, none that takes too long to show); else "FILE is why" in one line and 1
    _pwn=$(file_named "$1"); [ -f "$1" ] && [ -r "$1" ] || { echo "$(tl '%s is not a file that can be read' "$_pwn")"; return 1; }
    pic_magic "$1" || { echo "$(tl '%s is not a PNG, a JPEG, a WebP or a GIF' "$_pwn")"; return 1; }
    command -v python3 >/dev/null 2>&1 || return 0   # its first bytes alone, then
    _pwo=$(python3 -I "$REPO/lib/look.py" shown "$1" 2>&1) || { echo "$_pwn is $(art_media_why "$_pwo")"; return 1; }
}
art_media_ok() {   # art_media_ok FILE mp4|webp -> nothing and 0 for a loop (an MP4 of one H.264 video, every byte of it in the file, 7680 by 4320 and 64 MiB at most) or a reel (an animated WebP of frames the size they say, 16 MiB at most); else why in one line and 1
    [ -f "$1" ] && [ ! -L "$1" ] && [ -r "$1" ] || { echo "$(tl 'it is not a plain file')"; return 1; }
    command -v python3 >/dev/null 2>&1 || { echo "python3 is not installed, and it reads a loop and a reel"; return 1; }
    _mos=$(wc -c < "$1" | tr -d ' ')
    case $2 in
        mp4) [ "$_mos" -le 67108864 ] || { echo "$(tl 'a loop is 64 MiB at most')"; return 1; }
            _moc=$(python3 -I "$REPO/lib/look.py" loop "$1" 2>&1) || { echo "$(tl 'it is %s' "$(art_media_why "$_moc")")"; return 1; }
            command -v ffprobe >/dev/null 2>&1 || return 0
            _moc=$(ffprobe -v error -protocol_whitelist file -select_streams v:0 -show_entries stream=codec_name,width,height -of csv=p=0 "$1" 2>/dev/null | head -1)
            case $_moc in h264,[0-9]*,[0-9]*) ;; *) echo "$(tl 'its video is not H.264')"; return 1 ;; esac
            _mow=${_moc#h264,}; _mow=${_mow%%,*}; _moh=${_moc##*,}
            [ "$_mow" -le 7680 ] && [ "$_moh" -le 7680 ] && [ $((_mow * _moh)) -le $((7680 * 4320)) ] || { echo "$(tl 'it is %sx%s, past 7680x4320' "${_mow}" "$_moh")"; return 1; } ;;
        webp) [ "$_mos" -le 16777216 ] || { echo "$(tl 'a reel is 16 MiB at most')"; return 1; }
            _moc=$(python3 -I "$REPO/lib/look.py" reel "$1" 2>&1) || { echo "$(tl 'it is %s' "$(art_media_why "$_moc")")"; return 1; } ;;
        *) echo "$(tl 'no such kind')"; return 1 ;;
    esac
}
art_media_why() { printf '%s\n' "$1" | scrub_text | sed -n 1p | cut_chars 120; }   # art_media_why WHAT look.py SAID -> its first line, as plain words
art_loop_of() {   # art_loop_of PICTURE -> the loop beside a picture of the theme's own (NAME.mp4 beside NAME.jpg), a plain MP4; else false
    _ald=$(theme_dir "${THEME:-none}"); [ -n "$_ald" ] || return 1
    case $1 in "$_ald"/*) ;; *) return 1 ;; esac
    _alf=${1%.*}.mp4
    [ -f "$_alf" ] && [ ! -L "$_alf" ] && [ "$(od -An -c -j4 -N4 "$_alf" | tr -d ' \n')" = ftyp ] && printf '%s' "$_alf"
}
art_moves() {   # art_moves PICTURE -> 0 when PICTURE is the theme's own and it, or another picture of the theme's, has its loop beside it: a panel's or a portrait's loop plays though the picture that leads has none
    art_loop_of "$1" >/dev/null && return 0
    _amd=$(theme_dir "${THEME:-none}"); [ -n "$_amd" ] || return 1
    case $1 in "$_amd"/*) ;; *) return 1 ;; esac
    for _amf in "$_amd"/*.mp4; do
        for _ame in jpg jpeg png; do [ ! -f "${_amf%.mp4}.$_ame" ] || ! art_loop_of "${_amf%.mp4}.$_ame" >/dev/null || return 0; done
    done
    return 1
}
art_loops() {   # -> LOOP<tab>SCREEN for each screen whose still has its loop beside it, as the screens plan them; false for none
    art_moves "${WALLPAPER:-}" || return 1
    _ald=$(theme_dir "${THEME:-none}")
    art_screens | while IFS="$TAB" read -r _aln _ali _ala _alt _als _alr _alx _alm; do
        [ "$_alm" = fill ] || continue
        if [ "$_alx" = - ]; then _alp=$WALLPAPER; else _alp=$_ald/$_alx; fi
        _all=$(art_loop_of "$_alp") && printf '%s\t%s\n' "$_all" "$_aln"
    done | grep .
}
art_plan_file() { printf '%s' "${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell-screens.plan"; }   # -> the screens as last drawn
art_view_file() {   # art_view_file drawn|drawing2 WxH -> a drawing's own view for a screen of that size: its portrait, or its second landscape
    case $1 in drawn) _avk=portrait ;; *) _avk=2 ;; esac
    printf '%s' "$WALL_CACHE/screens/${WALLPAPER:-none}-${THEME:-none}-$2-$_avk.png"
}
art_view_draw() {   # art_view_draw drawn|drawing2 WxH PALETTE_FILE OUT -> the drawing's view (NAME-portrait.svg, NAME-2.svg) in the palette, covering WxH, a PNG
    case $1 in drawn) _avk=portrait ;; *) _avk=2 ;; esac
    _avs=$REPO/gallery/wallpaper/$WALLPAPER-$_avk.svg; [ -f "$_avs" ] && command -v rsvg-convert >/dev/null 2>&1 || return 1
    { if [ -n "$3" ]; then wall_recolor "$_avs" "$3"; else cat "$_avs"; fi; } \
        | sed "/^<svg /{ s/ width=\"[0-9]*\"/ width=\"${2%x*}\"/; s/ height=\"[0-9]*\"/ height=\"${2#*x}\" preserveAspectRatio=\"xMidYMid slice\"/; }" > "$4.svg" \
        && rsvg-convert -w "${2%x*}" -h "${2#*x}" -o "$4.new" "$4.svg" 2>/dev/null && mv "$4.new" "$4"; _avr=$?
    rm -f "$4.svg" "$4.new"; return "$_avr"
}
art_fit_file() {   # art_fit_file WxH -> the art fitted for a screen of that size: a drawing by its name, a picture (a path) by a sum of it, never a path inside a file's name
    case ${WALLPAPER:-} in */*) _afk=picture-$(printf '%s' "$WALLPAPER" | cksum | cut -d' ' -f1) ;; *) _afk=${WALLPAPER:-none} ;; esac
    printf '%s' "$WALL_CACHE/screens/$_afk-${THEME:-none}-$1-fitted.png"   # -fitted: a -fit.png made before (a drawing cut in a band) is never read again
}
art_screen_file() {   # art_screen_file FILE MODE WxH -> the still a screen of the plan shows, when it is made; the lock takes these, never a loop
    case $2 in
        fill) case $1 in ""|-) return 0 ;; esac; { _asd=$(theme_dir "${THEME:-}"); [ -f "$_asd/$1" ] && printf '%s' "$_asd/$1"; } ;;
        scene) [ ! -f "$WALL_CACHE/$WALLPAPER-$THEME-$3.png" ] || printf '%s' "$WALL_CACHE/$WALLPAPER-$THEME-$3.png" ;;
        scene2) [ ! -f "$WALL_CACHE/$WALLPAPER-$THEME-$3-2.png" ] || printf '%s' "$WALL_CACHE/$WALLPAPER-$THEME-$3-2.png" ;;
        drawn|drawing2) _aqf=$(art_view_file "$2" "$3"); [ ! -f "$_aqf" ] || printf '%s' "$_aqf" ;;
        fit) _aqf=$(art_fit_file "$3"); [ ! -f "$_aqf" ] || printf '%s' "$_aqf" ;;
    esac
}
art_screen_stills() {   # -> NAME<tab>FILE for each screen with a still of its own made, as art_screens_follow gives them; none for a picture or a color of yours
    case ${WALLPAPER:-default} in default|none|'#'*) return 0 ;; esac
    ! art_wall_theirs || return 0
    art_screens 2>/dev/null | while IFS="$TAB" read -r _ssn _ _ _ _sss _ssr _ssx _ssm; do
        [ -n "$_ssn" ] && [ "$_ssr" != landscape ] || continue
        _ssf=$(art_screen_file "$_ssx" "$_ssm" "$_sss") && [ -n "$_ssf" ] && printf '%s\t%s\n' "$_ssn" "$_ssf"
    done
    return 0
}
art_stills_write() {   # art_stills_write < LINES -- the stills file sway includes at its start, written whole; none: it says so and holds no line
    # sway reads it as its own config: only a line wholly of this form, a name and a full path with no quote or backslash;
    # any other is never written (it would break sway's reading, or add a command), and is still sent live as before
    { echo '# rendered by spark-shell: each screen'"'"'s own still, drawn in the first frame (art_screens_follow writes it)'; grep -E '^output "[^"\\]+" bg "/[^"\\]+" fill$' || :; } > "$ART_STILLS_CONF.part" 2>/dev/null \
        && mv -f "$ART_STILLS_CONF.part" "$ART_STILLS_CONF" 2>/dev/null || rm -f "$ART_STILLS_CONF.part"
}
art_stills_lines() { grep -v '^#' "$ART_STILLS_CONF" 2>/dev/null || :; }   # -> its output lines
art_stills_prune() {   # before sway starts: a still whose picture is gone leaves the file, or sway stops on its line
    [ -f "$ART_STILLS_CONF" ] || return 0
    art_stills_lines | grep -E '^output "[^"\\]+" bg "/[^"\\]+" fill$' | while IFS= read -r _apl; do   # the shape art_stills_write keeps: a file written before it, or by hand, is held to it too
        _apf=${_apl#* bg \"}; _apf=${_apf%\" fill}; [ ! -f "$_apf" ] || printf '%s\n' "$_apl"
    done > "$ART_STILLS_CONF.keep" 2>/dev/null || return 0
    if [ "$(cat "$ART_STILLS_CONF.keep")" = "$(art_stills_lines)" ]; then rm -f "$ART_STILLS_CONF.keep"; else art_stills_write < "$ART_STILLS_CONF.keep"; rm -f "$ART_STILLS_CONF.keep"; fi
}
art_screens_follow() {   # each screen output * does not suit gets its own still: a panel, a portrait, a scene's portrait view or the art fitted; made in the background
    _asl=''   # the screens drawn anew below: none on every way out before that
    [ "$OS" != Darwin ] && wm_up && command -v jq >/dev/null 2>&1 || return 0
    _asp=$(art_screens); { printf '%s\n' "$_asp"; printf '%s %s\n' "${THEME:-}" "${WALLPAPER:-}"; } > "$(art_plan_file)" 2>/dev/null || :
    # no still of a screen's own below: the file holds none, so the next start draws output *'s alone
    case ${WALLPAPER:-default} in default|none|'#'*) [ -z "$(art_stills_lines)" ] || art_stills_write < /dev/null; return 0 ;; esac
    ! art_wall_theirs || { [ -z "$(art_stills_lines)" ] || art_stills_write < /dev/null; return 0; }   # a picture or a color of yours: on every screen as you set it
    _asl=$(printf '%s\n' "$_asp" | awk -F '\t' '$6 != "landscape"'); [ -n "$_asl" ] || { [ -z "$(art_stills_lines)" ] || art_stills_write < /dev/null; return 0; }
    _asd=$(theme_dir "${THEME:-}"); _asw=$(wall_path); [ -n "${HEX_BG:-}" ] || theme_load 2>/dev/null || :; _asg=$(wall_ground 2>/dev/null) || _asg='#000000'; _asf=$(palette_file "${THEME:-}" 2>/dev/null) || _asf=''
    # after a look change's own output * (wall_uncover sends it at 0.25 s), under its cover (gone at 0.85 s): no black frame, nothing
    # overwritten. Every screen in one command, as soon as that output *'s drawer is up: one a screen started a drawer each, and sway
    # ended each before it drew, the cover gone by then (a black frame)
    _asb=$(wm_background_pid || :); _ash=$(getconf CLK_TCK 2>/dev/null) || _ash=100   # a drawer under a second old is that output *'s
    _ast=$(proc_ticks "$_asb") || _ast=''   # gone since it was found (sway ends its drawer as it starts the next): none
    [ -n "$_asb" ] && [ -n "$_ast" ] && [ $(($(awk -v h="$_ash" '{ printf "%d", $1 * h }' /proc/uptime) - _ast)) -ge "$_ash" ] || _asb=up   # no drawer: none to wait for
    ( TMP=$(mktemp -d "${TMPDIR:-/tmp}/spark-shell-art.XXXXXX") || exit 0; trap 'rm -rf "$TMP"' EXIT   # its own scratch: the step's TMP is gone by now, and a helper writing there would leave a folder behind
      printf '%s\n' "$_asl" | while IFS="$TAB" read -r _asn _asi _asa _ast _ass _asr _asx _asm; do   # TMP dies with its step: the list in hand
          case $_asm in
              fill) [ -f "$_asd/$_asx" ] || continue
                  printf 'output "%s" bg "%s" fill\n' "$_asn" "$_asd/$_asx" ;;
              scene) [ -n "$_asf" ] && scene_ready || continue
                  _ssf=$WALL_CACHE/$WALLPAPER-$THEME-$_ass.png
                  [ -f "$_ssf" ] || { mkdir_state "$WALL_CACHE" && scene_still "$WALLPAPER" "$_asf" "$_ass" "$_ssf"; } >/dev/null 2>&1 || continue
                  printf 'output "%s" bg "%s" fill\n' "$_asn" "$_ssf" ;;
              scene2) [ -n "$_asf" ] && scene_ready || continue
                  _ssf=$WALL_CACHE/$WALLPAPER-$THEME-$_ass-2.png
                  [ -f "$_ssf" ] || { mkdir_state "$WALL_CACHE" && scene_still "$WALLPAPER" "$_asf" "$_ass" "$_ssf" 2; } >/dev/null 2>&1 || continue
                  printf 'output "%s" bg "%s" fill\n' "$_asn" "$_ssf" ;;
              drawn|drawing2) _ssf=$(art_view_file "$_asm" "$_ass")
                  [ -f "$_ssf" ] || { mkdir_state "$WALL_CACHE/screens" && art_view_draw "$_asm" "$_ass" "$_asf" "$_ssf"; } >/dev/null 2>&1 || continue
                  printf 'output "%s" bg "%s" fill\n' "$_asn" "$_ssf" ;;
              fit) [ -f "$_asw" ] || continue
                  _ssf=$(art_fit_file "$_ass")
                  [ -f "$_ssf" ] || { mkdir_state "$WALL_CACHE/screens" && art_fit "$_asw" "$_ass" "$(art_edges "$_asw" "$_asg" "$_ssf.edges.png")" "$_ssf"; } >/dev/null 2>&1 || continue
                  printf 'output "%s" bg "%s" fill\n' "$_asn" "$_ssf" ;;
          esac
      done > "$TMP/screens"
      # sway read the file at its start or reload (desktop --motion says so): the same lines are on screen already, sent again they
      # would end its drawer and start one more, a black frame (the sign-in blink, #a2-sign-in-blink)
      _asr=''; [ -z "${ART_STILLS_READ:-}" ] || [ "$(art_stills_lines)" != "$(cat "$TMP/screens")" ] || _asr=1
      [ "$(art_stills_lines)" = "$(cat "$TMP/screens")" ] || art_stills_write < "$TMP/screens"
      _asn=0; while [ -z "$_asr" ] && [ "$_asb" != up ] && [ "$_asn" -lt 7 ] && [ "$(wm_background_pid || :)" = "$_asb" ]; do sleep 0.1; _asn=$((_asn + 1)); done   # none comes from a reload or a screen
      [ -n "$_asr" ] || [ ! -s "$TMP/screens" ] || wm_send "$(paste -sd ';' "$TMP/screens")" >/dev/null 2>&1 || :
      sleep 0.1; motion_raise   # it waits for the drawer these lines started to draw
      # Making desktop art must never replace the system sign-in pictures.
    ) </dev/null >/dev/null 2>&1 3>&- 4<&- &   # each still starts the background drawer anew, over a loop already playing
}
art_plan_same() { [ "$(art_screens; printf '%s %s\n' "${THEME:-}" "${WALLPAPER:-}")" = "$(cat "$(art_plan_file)" 2>/dev/null)" ]; }   # -> 0 when the screens, the theme and the wallpaper are as last drawn
art_screens_changed() {   # on sway's output events: a screen came, went, moved or turned since the screens were last drawn, so every screen's still and loop again
    command -v jq >/dev/null 2>&1 && wm_up || return 0
    ! art_plan_same || return 0
    wm_send "output * bg $WALL_BG" >/dev/null 2>&1 || :   # a screen turned back to landscape: output * merges into each screen's own line
    motion_follow
    winpad_pid >/dev/null || layout_refit_soon screen   # the placed windows on the new area; a pad sends them there itself
}

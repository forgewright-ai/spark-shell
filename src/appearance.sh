# shellcheck extended-analysis=false
# sets: APPEARANCE_CURATION
# reads: CONFIG_DIR CORE_DIR DIALOG_BIN EXHIBITION_DIR FONT_FACES GALLERY_PUBLISH_MEANS GLYPH_FAMILIES LANG_DIR LOGIN_ETC OS PALETTE_DIR PANEL_SEP REPO ROOT SCENE_MAKE SCREEN_CALLED_JQ TAB TERM_NAME THEME_COLOR_WORDS THEME_KEYS THUMB_DIR TMP WALL_TYPES
appearance_gallery_entries() {   # the colors and the index go by file: a thousand themes pass what one argument holds. A row says a theme by its title (Mars Conquest); _label keeps the name the curation lists it by
    theme_chips theme > "$TMP/theme.chips"
    if [ "${1:-}" = plain ]; then : > "$TMP/theme.titles"; else theme_titles > "$TMP/theme.titles"; fi   # plain: the rows by their names, for a count of them
    {
        for gallery in "$CONFIG_DIR"/galleries/*.list; do
            [ -f "$gallery" ] || continue
            group=${gallery##*/}; group=${group%.list}
            case $group in ''|core|first-gallery|*[!a-z0-9-]*) continue ;; esac
            while IFS= read -r name || [ -n "$name" ]; do
                case $name in ''|.*|*[!A-Za-z0-9._-]*) continue ;; esac
                printf 'local\t%s\t%s\t%s\n' "$group" "$name" "$name"
            done < "$gallery"
        done
        while IFS="$TAB" read -r label id; do
            id=${id:-$label}
            # The private preview installed these variants under first-* keys.
            if [ "$id" != "$label" ]; then
                if [ -f "$PALETTE_DIR/$label/palette.env" ] || [ -f "$PALETTE_DIR/$label.env" ]; then id=$label
                elif [ -f "$PALETTE_DIR/first-$label/palette.env" ] &&
                    grep -qxF "first-$label" "$CONFIG_DIR/galleries/first-gallery.list" 2>/dev/null; then id=first-$label; fi
            fi
            printf 'core\t%s\t%s\t%s\n' "$(tl 'core')" "$id" "$label"
        done < "$CORE_DIR/themes.tsv"
        for _agw in "$EXHIBITION_DIR"/works/*/look.env; do _agw=${_agw%/look.env}; ! work_at "${_agw##*/}" || [ "$_wad" != "$_agw" ] || printf 'kept\t%s\t%s\t%s\n' "$(tl 'kept')" "${_agw##*/}" "${_agw##*/}"; done
        theme_saved_names | while IFS= read -r name; do printf 'saved\t%s\t%s\t%s\n' "$(tl 'saved themes')" "$name" "$name"; done
        palette_names | while IFS= read -r name; do printf 'palette\t%s\t%s\t%s\n' "$(tl 'palettes')" "$name" "$name"; done
    } | jq -Rn --arg tw1 "$(tl '1 theme')" --arg twn "$(tl '%s themes')" --arg ofyours "$(tl '%s (yours)')" --arg current "${THEME:-none}" --slurpfile c "$TMP/theme.chips" --rawfile t "$TMP/theme.titles" '
        $c[0] as $chips | [inputs | split("\t") | select(length == 4 and $chips[.[2]] != null)] as $entries
        | ($t | split("\n") | map(select(. != "") | split("\t") | {(.[0]): .[1]}) | add // {}) as $titles
        | (any($entries[]; .[0] == "local")) as $multiple
        | reduce $entries[] as [$kind,$group,$id,$label] ({seen:{}, labels:{}, rows:[]};
              # a theme of yours is listed whatever else has its name; under the name of a bundled work it says it is yours
              if (.seen[$id] and $kind != "saved") or ($kind == "palette" and .labels[$label]) then . else
                  (if .seen[$id] == "core" then ($ofyours | sub("%s"; $label)) else null end) as $mine |
                  .seen[$id] = $kind | .labels[$label] = true |
                  .rows += [{id: ("theme:entry:" + $id), text: ($mine // $titles[$id] // $label), _label: ($mine // $label), _kind: $kind, _room: $group, _twin: ($mine != null),
                      group: (if $kind == "core" and ($multiple | not) then null elif $kind == "local" then ($group | gsub("-";" ")) else $group end),
                      children: ("spark-shell://theme/rows/gallery/" + $id), page: ("spark-shell://theme/preview/" + $id), chip: $chips[$id],
                      sign: (if $id == $current then "dot" else "opens" end)}]   # the theme worn: the dot, and its chevron as every work
              end)
        | {title: "theme gallery", state: ((.rows | length) as $n | if $n == 1 then $tw1 else ($twn | sub("%s"; ($n | tostring))) end), rows: .rows, short: []}'
}

# The gallery (#a6-home-redesign, line 144: three levels, theme, the gallery, a work): one list of works under the
# headings of their collections, the exhibitions first, the one online and those that come with spark-shell, then the
# sections of the permanent collection, then your own: the exhibitions you kept, your lists and your themes. A work
# stands once, under the first collection that holds it. Looking changes nothing.
APPEARANCE_CURATION='
def tr: ($T[0][.] // .);
def fill($a): reduce (split("%%")[] | split("%d") | join("%s") | split("%s")) as $p ({o: "", i: 0, n: 0}; (if .n > 0 then .o += "%" else . end) | .o += $p[0] | reduce $p[1:][] as $q (.; .o += (($a[.i] // "%s") | tostring) + $q | .i += 1) | .n += 1) | .o;
def trf($a): tr | fill([$a]);
.rows as $all |
def onview($name): (($c[0].dispositions // {})[$name].status // "exhibited") == "exhibited";
def works($names): [$names[] as $name | $all[] | select(._label == $name)];
def lead($lead; $works): ([$works[] | select(._label == ($lead // ""))] + [$works[] | select(onview(._label))] + $works)[0];
def count($works): (($works | length) as $n | ((if $n == 1 then "%s work" else "%s works" end) | trf($n | tostring)));
def words($k; $now): ($idx[0][$k] // null) as $a   # the poster kind: the medium and the variant, and in use on the theme worn (group five)
    | if $a == null then null
      else ([({vector: "vector", illustration: "illustrated scene", cinematic: "cinematic illustration", pixel: "pixel scene", picture: "picture", color: "background"}[$a.media] // "background") | tr,
             ($T[0]["theme|" + $a.variant] // $a.variant)] + (if $now then ["in use" | tr] else [] end)) | join(" " + $sep + " ")
      end;
def keptrooms: [$kept | split("\n")[] | select(. != "") | split("\t")] as $k | [$k[] | .[0]] | unique | map(. as $i | {id: $i, title: ([$k[] | select(.[0] == $i) | .[1]][0]), works: [$k[] | select(.[0] == $i) | .[2]]});
def shown: del(._kind, ._room, ._label, ._twin) | .group = null | words(.id | ltrimstr("theme:entry:"); .sign == "dot") as $w | if $w == null then del(.line) else .line = $w end;
def under($title): [.[] | shown | .group = $title];
def collection($title; $state; $works):
    ([$works[] | select(onview(._label))] | length) as $nv
    | ($nv > 0 and $nv < ($works | length)) as $split
    | {title: $title, state: $state, short: [],
       rows: [$works[] | (onview(._label)) as $on | shown | .group = (if $split then (if $on then "on view" else "supporting" end) else null end)]
             | sort_by(if .group == "supporting" then 1 else 0 end)};
'
appearance_gallery() {
    art_index > "$TMP/theme.index"; exhibition_rooms > "$TMP/theme.rooms"
    appearance_gallery_entries | jq -c --slurpfile c "$CORE_DIR/curation.json" --slurpfile idx "$TMP/theme.index" --arg sep "$PANEL_SEP" --rawfile kept "$TMP/theme.rooms" --slurpfile T "$(lang_json)" "$APPEARANCE_CURATION"'
        [$c[0].sections[] as $s | works($s.works) as $w | {n: ($w | length), rows: ($w | under($s.title))}] as $sections
        | [($c[0].exhibitions // [])[] | select(.status == "open") as $e | (works($e.works) | map(select(._kind == "core"))) as $w | select(($w | length) > 0)   # one of them you kept is in your collection
            | $w | under($e.title)] as $shows
        | [keptrooms[] | . as $k | works($k.works) as $w | select(($w | length) > 0)
            | ($w | under($k.title) | map((.id | ltrimstr("theme:entry:")) as $n | .more = [{name: "theme_let_go", arguments: {name: $n}, said: "let go"}]))
              + [{id: ("theme:let-go:" + $k.id), group: $k.title, text: "let the exhibition go", tool: {name: "theme_let_go", arguments: {name: $k.id}}}]] as $keeps
        | {id: "theme:room:online", text: "online", group: "exhibitions", choice: true, columns: [], sign: "opens",
           children: "spark-shell://theme/rows/gallery/collection/online"} as $online
        | [$all[] | select(._kind == "saved" and (._twin | not))] as $saved
        | ([$all[] | select(._kind == "local") | ._room] | unique) as $locals
        | [$locals[] as $slug | [$all[] | select(._kind == "local" and ._room == $slug)] | under($slug | gsub("-"; " "))] as $custom
        | {title: "the gallery",
           state: (("%s works in %s sections" | tr | fill([([$sections[].n] | add // 0), ($sections | length)]))
                   + (if ($shows | length) > 0 then ", " + ((if ($shows | length) == 1 then "%s exhibition" else "%s exhibitions" end) | trf($shows | length | tostring)) else "" end)),
           rows: ([$online] + ($shows | add // []) + ([$sections[].rows] | add // []) + ($keeps | add // []) + ($custom | add // []) + ($saved | under("saved themes"))
                  | reduce .[] as $r ({seen: {}, out: []}; if .seen[$r.id] then . else .seen[$r.id] = true | .out += [$r] end) | .out),
           short: []}'
}

# One section, exhibition or collection of yours. A work keeps its id, preview,
# palette and apply, and a theme of yours keeps its precedence by name: under a bundled
# work's name it is that work here, and a row of its own in Your themes alone.
appearance_gallery_collection() {
    art_index > "$TMP/theme.index"; : > "$TMP/theme.rooms"; case $1 in kept/*) exhibition_rooms > "$TMP/theme.rooms" ;; esac
    appearance_gallery_entries | jq -ec --rawfile kept "$TMP/theme.rooms" --arg room "$1" --slurpfile c "$CORE_DIR/curation.json" --slurpfile idx "$TMP/theme.index" --arg sep "$PANEL_SEP" --slurpfile T "$(lang_json)" "$APPEARANCE_CURATION"'
        if ($room | startswith("permanent/")) then
            ($c[0].sections[] | select(.id == ($room | ltrimstr("permanent/")))) as $s
            | collection($s.title; $s.description; works($s.works))
          elif ($room | startswith("exhibition/")) then
            ($c[0].exhibitions // [] | .[] | select(.status == "open" and .id == ($room | ltrimstr("exhibition/")))) as $e
            | works($e.works) as $w | if ($w | length) > 0 then collection($e.title; $e.note; $w) else empty end
          elif ($room | startswith("kept/")) then
            (keptrooms[] | select(.id == ($room | ltrimstr("kept/")))) as $k
            | works($k.works) as $w | if ($w | length) > 0 then
                collection($k.title; count($w); $w)
                | .rows |= (map((.id | ltrimstr("theme:entry:")) as $n | .more = [{name: "theme_let_go", arguments: {name: $n}, said: "let go"}])
                    + [{id: ("theme:let-go:" + $k.id), group: "manage", text: "let the exhibition go", tool: {name: "theme_let_go", arguments: {name: $k.id}}}])
              else empty end
          elif $room == "saved" then
            [$all[] | select(._kind == "saved" and (._twin | not))] as $w | collection("saved themes"; count($w); $w)
          elif ($room | startswith("local/")) then
            ($room | ltrimstr("local/")) as $slug
            | [$all[] | select(._kind == "local" and ._room == $slug)] as $w
            | if ($w | length) > 0 then collection($slug | gsub("-"; " "); count($w); $w) else empty end
          else empty end'
}

# Your themes: the ways to make one, then every theme of yours, each with its page and its rename, duplicate and
# delete; the theme in use is checked.
# Colors: the 20 of the theme in use, each changed by its value, its swatch beside it; above them, another theme's
appearance_colors() {   # the 20 colors of the theme in use, each with the color it is read against (the ground; the text for the ground; none for the two blacks, which no text is written in); above them, another theme's colors and the theme's other variant
    _acp=$(palette_file "${THEME:-none}") || return 1
    _acv=none
    if command -v jq >/dev/null 2>&1; then
        _aco=$(art_of "$THEME" | jq -r '. as $a | [$a.variants | to_entries[] | select(.key != $a.variant) | .value] | first // ""' 2>/dev/null) || _aco=''
        [ -z "$_aco" ] || _acv=$(theme_title "$(appearance_theme_of "$_aco")")
    fi
    _acf=''; _acd=$(theme_dir "$THEME"); [ -z "$_acd" ] || _acf=$(look_get "$_acd" PALETTE 2>/dev/null) || _acf=''   # the theme whose colors are in use: the one theme_colors took, else the theme itself
    _acl=$(art_of "$THEME" | jq -r '.variant // "dark"' 2>/dev/null) || _acl=dark
    # the two picks' lists, as their pages list them: a pick's values come with it, so its pane holds them (group five)
    appearance_colors_from > "$TMP/colors.from" 2>/dev/null || echo '{"rows":[]}' > "$TMP/colors.from"
    appearance_pairs > "$TMP/colors.pairs" 2>/dev/null || echo '{"rows":[]}' > "$TMP/colors.pairs"
    for _e in $THEME_COLOR_WORDS; do printf '%s\t%s\t%s\n' "${_e%%:*}" "${_e#*:}" "$(palette_get "$_acp" "THEME_${_e#*:}")"; done \
        | jq -Rn --slurpfile T "$(lang_json)" --slurpfile from "$TMP/colors.from" --slurpfile pairs "$TMP/colors.pairs" --arg label "$(theme_title "$THEME")" --arg pair "$_acv" --arg palette "$(theme_title "${_acf:-$THEME}")" --arg light "$_acl" '[inputs | split("\t")] as $c
            | ["black","red","green","yellow","blue","magenta","cyan","white"] as $names
            | ([$c[] | select(.[1] == "BG") | .[2]] | first // "") as $ground | ([$c[] | select(.[1] == "FG") | .[2]] | first // "") as $ink
            | def listed($l; $tool): ($l[0].rows // []) as $r | if ($r | length) == 0 then {} else
                {step: {values: [$r[] | {shown: .text, sent: .tool.arguments.name} + (if .group then {group} else {} end)],
                        at: ([$r[].sign] | index("check") // 0), set: {name: $tool, arguments: {}}, key: "name", words: ["back", "next"], kind: "pick"}} end;
            {title: "colors", state: $label, short: [],
               rows: ([{id: "theme:colors:from", text: "palette", sign: "opens", choice: true, row_kind: "choice", columns: [$palette], children: "spark-shell://theme/rows/colors/from"}
                        + listed($from; "theme_colors"),   # a pick: the theme whose colors are in use, its list with it
                       {id: "theme:colors:pair", text: (if $light == "light" then "dark variant" else "light variant" end), sign: "opens", choice: true, row_kind: "choice",
                        columns: [if $pair == "none" then ($T[0]["variant|none"] // "none") else $pair end], children: "spark-shell://theme/rows/colors/pair"}
                        + listed($pairs; "theme_pair")]
                      + [$c[] | .[0] as $w | .[1] as $k | .[2] as $hex | ($k | ltrimstr("ANSI_") | tonumber? // null) as $i
                         | (if $k == "BG" then $ink elif $k == "ANSI_0" or $k == "ANSI_8" then "" else $ground end) as $on
                         | {id: ("theme:color:" + $k), group: (if $i == null then (if $k == "BG" or $k == "FG" then "base colors" else "accents" end) elif $i < 8 then "ansi regular" else "ansi bright" end),   # as the terminal palette has them
                            text: (if $i == null then ($T[0]["color|" + $w] // $w) else "\($i)  \($names[$i % 8] | $T[0][.] // .)" end),   # the number, then the name in the language: no catalog holds the two
                            swatch: $hex, columns: [$hex], tool: {name: "theme_color", arguments: {word: $w}, ask: ["color"]}}
                           + (if ($on | test("^#[0-9A-Fa-f]{6}$")) then {against: $on} else {} end)])}'
}
appearance_theme_of() {   # appearance_theme_of NAME -> the theme a family names: the name, or the curated work it is the label of (dracula is core-dracula)
    if [ -n "$(theme_kind "$1")" ]; then printf '%s' "$1"; elif [ -n "$(theme_kind "core-$1")" ]; then printf 'core-%s' "$1"; else printf '%s' "$1"; fi
}
# The desktop and the device share a picker. Machine choices are the approved
# palettes of the root step (device_palettes), never a same-named personal override.
appearance_colors_from() {
    _mode=${1:-desktop}
    _acu=''; if [ "$_mode" = desktop ]; then _acd=$(theme_dir "${THEME:-none}"); [ -z "$_acd" ] || _acu=$(look_get "$_acd" PALETTE 2>/dev/null) || _acu=''; _acu=${_acu:-${THEME:-none}}; fi   # the palette in use, checked
    appearance_gallery_entries | jq -c --slurpfile T "$(lang_json)" --arg mode "$_mode" --arg current "${2:-$_acu}" --arg rev "${3:-}" --arg palettes "$(device_palettes)" '
        ($palettes | split("\n") | map(split(" ") | select(length>1) | {(.[0]):.}) | add) as $allowed |
        {title: (if $mode=="desktop" then "palette" else "colors" end | $T[0][.] // .), state:"", short:[],
        rows: [.rows[] | select(._twin | not) | (.id | ltrimstr("theme:entry:")) as $n |
            if $mode=="desktop" then {id: ("theme:colors:" + $n), text, group, chip, page, quiet: true, sign: (if $n == $current then "check" else "blank" end), tool: {name: "theme_colors", arguments: {name: $n}}}
            else ._label as $key | select($allowed[$key] and $key!="none" and (._kind=="core" or ._kind=="palette")) |
                ($mode+"."+$key) as $choice | $allowed[$key] as $c |
                {id:("theme:device:"+$choice), text, group: "colors", chip:([$c[1],$c[2],$c[3],$c[5],$c[6],$c[7]] | map("#"+.)),
                 sign:(if $choice==$current then "check" else "blank" end),
                 page:("spark-shell://theme/device/"+$choice), object:true,
                 tool:{name:"theme_device",arguments:{name:$choice,expected:$rev}}}
            end]}'
}
appearance_device() (
    _rev=$(device_revision) || return 1
    device_read "$ROOT/$LOGIN_ETC"
    [ "$_rev" = "$(device_revision)" ] || return 1
    # theme's own: the theme worn now, any kind, in one step (own.NAME); kept as named, so a later desktop theme
    # leaves the machine as it is until the row is picked again
    _own=''; _ownw=$(tl 'wear a theme first')   # why the row cannot act, said in it as a muted row says
    case ${THEME:-none} in none) ;; *) _own=own.$THEME; (device_stage_own "$THEME" colors) || { _own=''; _ownw=$(tl "its colors cannot be read here"); } ;; esac   # the colors: a picture is drawn on Enter or F3
    case "$1" in
        device) appearance_colors_from colors "$DEVICE_CHOICE" "$_rev" > "$TMP/device.colors" || return 1   # one flat list (group five): none, the theme's own, then the approved palettes under colors
            jq -c --slurpfile T "$(lang_json)" --arg current "$DEVICE_CHOICE" --arg rev "$_rev" --arg own "$_own" --arg ownw "$_ownw" '
            ((($current|startswith("theme.")) or ($current|startswith("own.")) or ($own != "" and $current == $own))) as $mine
            | {title:"login screen",state:"",short:[],
               rows: ([{id:"theme:device:none",text:($T[0]["login screen|none"] // "none"),sign:(if $current=="none" then "check" else "blank" end),
                        page:"spark-shell://theme/device/none",object:true,tool:{name:"theme_device",arguments:{name:"none",expected:$rev}}},
                       ({id:"theme:device:theme",text:"theme\u0027s own",sign:(if $mine then "check" else "blank" end),
                         columns:[(if $mine then $current else $own end) | select(. != "") | split(".")[1]]}   # the theme it holds, or would
                        + (if $own != "" then {page:("spark-shell://theme/device/"+$own),object:true,tool:{name:"theme_device",arguments:{name:$own,expected:$rev}}}
                           elif $mine then {} else {muted:true,columns:[$ownw]} end))]
                      + .rows)}' "$TMP/device.colors" ;;
        *) return 1 ;;
    esac
)
appearance_device_preview() (   # the sign-in alone: lock and idle wear each person's own theme
    _which=${1%%/*}; _choice=${1#*/}
    [ "$_which" = sign-in ] || return 1
    device_stage "$_choice" || return 1
    _out=$TMP/device-$_choice-$_which.png
    _size=$(screens_json 2>/dev/null | jq -r 'first(.[] | select(.focused and .active) | "\(.rect.width)x\(.rect.height)") // empty' 2>/dev/null) || _size=''
    _size=${_size:-1366x900}
    _clock=$(clock_rows); _date=$(lang_date '%A %e %B' | tr -s ' ')
    # the sign-in is drawn before anyone is known: in the system's language, as the screen speaks it (device_lang)
    unset SPARK_UI_LANG SPARK_LANG LC_ALL LC_MESSAGES LANGUAGE LANG; device_lang "$LANG_DIR" "$ROOT"
    "${SPARK_SHELL_DIALOG:-$DIALOG_BIN}" device-preview "$_which" "$_out" "$_size" "$(bar_font "$(font_spec)")" "$_clock" "$_date" "$DISPLAY_SAVER" || return 1
    jq -cn --arg title "$(tl 'login screen')" --arg p "$_out" '{title:$title,picture:$p,full:true,facts:[$title]}'
)
# The wallpaper list's screens and loops (main's wallpaper page, group five): each connected screen that shows something
# of its own (a portrait screen, a second or a third one), by the name display gives it, with what it shows now and the
# way to give it a picture; a loop for each of the theme's own pictures. The first landscape screen is the wallpaper's:
# it has no row while it shows it. A screen says what is on it, never "none"; one that cannot take a picture is a fact
appearance_screens() {   # -> the rows of the screens and the loops, one JSON array
    _asd=$(theme_dir "${THEME:-none}"); _asn=${_asd##*/}; _asa=$(art_of "${THEME:-none}")
    _asw=$(wall_now); _ask=picture   # what the wallpaper is called, and its kind: ground, color, drawing, scene or picture
    case ${WALLPAPER:-default} in
        default|none) _asw='background'; _ask=ground ;;
        '#'*) _ask=color ;;
        *) if wall_scene "$WALLPAPER"; then _ask=scene; elif wall_shipped "$WALLPAPER"; then _ask=drawing; fi ;;
    esac
    _ast=''; ! art_wall_theirs || _ast=1   # a picture or a color of yours stands on every screen as you set it
    _asp=''; [ "$_ask" != picture ] || case $(printf '%s' "${WALLPAPER##*.}" | tr 'A-Z' 'a-z') in jpg|jpeg|png) _asp=1 ;; esac   # a second screen's picture goes beside a JPEG or a PNG
    _asc=''; case ${WALLPAPER:-} in "$_asd"/?*) [ -z "$_asd" ] || _asc=${WALLPAPER#"$_asd"/} ;; esac   # the theme's own picture chosen as the wallpaper
    : > "$TMP/theme.outputs"; ! wm_session || wm_outputs > "$TMP/theme.outputs" 2>/dev/null || :
    jq -e 'type == "array"' "$TMP/theme.outputs" >/dev/null 2>&1 || echo '[]' > "$TMP/theme.outputs"
    {
        art_screens "$TMP/theme.outputs" | while IFS="$TAB" read -r _sn _si _sa _st _ss _sr _sf _sm; do
            _sl=''; case $_sf in ''|-) ;; *) _sl=$(art_named "$_asd/$_sf" "$_asn") ;; esac
            printf 'screen\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$_sn" "$_sa" "$_st" "$_sr" "${_sf:--}" "$_sm" "${_sl:--}"
        done
        art_stills | while IFS= read -r _f; do [ -f "${_f%.*}.mp4" ] && _m=loop || _m=still; printf 'loop\t%s\t%s\t%s\n' "$(art_role "$_f")" "$(art_label "$_f")" "$_m"; done
        _p=$(printf '%s' "$_asa" | jq -r '.portrait_file // empty'); [ -z "$_p" ] || { [ -f "$_asd/${_p%.*}.mp4" ] && _m=loop || _m=still; printf 'loop\tportrait\tportrait\t%s\n' "$_m"; }
    } | jq -Rnc --slurpfile T "$(lang_json)" --argjson art "$_asa" --slurpfile screens "$TMP/theme.outputs" --arg wall "$_asw" --arg kind "$_ask" --arg theirs "$_ast" --arg lead "$_asp" --arg chosen "$_asc" '
        def outs: ($screens[0] // []) | if type == "array" then . else [] end
            | map(select(type == "object" and (.name | type) == "string" and (.name | test("^[A-Za-z0-9_.:-]{1,80}$"))));
        '"$SCREEN_CALLED_JQ"'
        def named($n): ([outs[] | select(.name == $n)] | first) as $o | if $o == null then $n else ($o | called) end;
        [inputs | split("\t")] as $in
        | [$in[] | select(.[0] == "screen") | {name: .[1], at: (.[2] | tonumber? // 0), tall: (.[3] == "portrait"), role: .[4],
              file: (if .[5] == "-" then "" else .[5] end), mode: .[6], label: (if .[7] == "-" then "" else .[7] end)}] as $scr
        | ([$scr[] | select(.tall | not)] | first) as $first
        | [$scr[] | select(.tall | not) | .name] as $wides   # panel N goes to the Nth landscape screen: a turned one takes none
        | ($kind == "ground" or $kind == "color") as $plain   # a color or the ground: one thing on every screen, and none takes a picture beside it
        | ($plain or $theirs != "") as $same   # as it stands, one thing on every screen: a picture of yours too, until a screen is given its own
        | def shows: if $same then $wall
              elif .mode == "scene" or .mode == "drawn" then $wall + ", " + ("drawn for a portrait screen" | tr)
              elif .mode == "scene2" or .mode == "drawing2" then $wall + ", " + ("its second view" | tr)
              elif .mode == "fit" then $wall + ", " + ("fitted" | tr)
              elif .role == "landscape" or .role == "chosen" or .file == "" or .file == $chosen then $wall
              else .label end;
          def its: ($same | not) and .mode == "fill" and .file != "" and .file != $chosen and (.role == "portrait" or (.role | startswith("panel")));   # a picture of the screen alone
          def away($tool; $args): if its then [{name: $tool, arguments: ($args + {path: "none"}), said: "take it away"}] else [] end;
          ([$scr[] | . as $s
              | select(($first != null and $s.name == $first.name and ($s | shows) == $wall) | not)
              | {id: ("theme:screen:" + $s.name), group: "each screen", text: (named($s.name) + (if $s.tall then " (" + ("portrait" | tr) + ")" else "" end)), columns: [$s | shows]}
                + (if $s.tall and ($plain | not) then
                       {sign: "opens", children: "spark-shell://files/rows", pick: {tool: "theme_portrait", types: ["jpg", "jpeg", "png"], arguments: {}}, more: ($s | away("theme_portrait"; {}))}
                   elif ($s.tall | not) and ($plain | not) and $first != null and $s.name != $first.name and $lead != "" and (($wides | index($s.name)) as $w | $w == 1 or $w == 2) then
                       ((($wides | index($s.name)) + 1) | tostring) as $p
                       | {sign: "opens", children: "spark-shell://files/rows", pick: {tool: "theme_panel", types: ["jpg", "jpeg", "png"], arguments: {n: $p}}, more: ($s | away("theme_panel"; {n: $p}))}
                   else {sign: "blank", row_kind: "fact", children: null, more: []} end)]   # it cannot take a picture: a fact, Enter does nothing
           + [$in[] | select(.[0] == "loop") | {id: ("theme:screens:loop:" + .[1]), group: "animated wallpapers", text: .[2], sign: "opens", columns: [.[3] | tr],
                 children: "spark-shell://files/rows", pick: {tool: "theme_loop", types: ["mp4"], arguments: {role: .[1]}},
                 more: (if .[3] == "loop" then [{name: "theme_loop", arguments: {role: .[1], path: "none"}, said: "take it away"}] else [] end)}])'
}
appearance_pairs() {   # the themes in the other light, and none: Enter pairs it
    _apv=$(art_of "${THEME:-none}" | jq -r .variant)
    art_index > "$TMP/theme.index"
    _apo=$(art_of "${THEME:-none}" | jq -r '. as $a | [$a.variants | to_entries[] | select(.key != $a.variant) | .value] | first // ""' 2>/dev/null) || _apo=''
    [ -z "$_apo" ] || _apo=$(appearance_theme_of "$_apo")
    appearance_gallery_entries | jq -c --slurpfile idx "$TMP/theme.index" --slurpfile T "$(lang_json)" --arg v "$_apv" --arg now "$_apo" '{title: (if $v == "light" then "dark variant" else "light variant" end), state: "", short: [],
        rows: ([{id: "theme:pair:none", text: ($T[0]["variant|none"] // "none"), sign: (if $now == "" then "check" else "blank" end), tool: {name: "theme_pair", arguments: {name: "none"}}}]
               + [.rows[] | select(._twin | not) | (.id | ltrimstr("theme:entry:")) as $n | select(($idx[0][$n].variant // "") != $v and ($idx[0][$n].variant // "") != "")
                  | {id: ("theme:pair:" + $n), text, chip, page, quiet: true, sign: (if $n == $now then "check" else "blank" end), tool: {name: "theme_pair", arguments: {name: $n}}}])}'
}
appearance_pointers() {   # default, then each cursor theme here at the size in use
    _aps=${POINTER##* }; case $_aps in ''|*[!0-9]*) _aps=24 ;; esac
    for _apd in "$HOME/.local/share/icons" "$HOME/.icons" /usr/local/share/icons /usr/share/icons; do
        for _apc in "$_apd"/*/cursors; do [ -d "$_apc" ] || continue; _apc=${_apc%/cursors}; printf '%s\n' "${_apc##*/}"; done
    done | LC_ALL=C sort -u | grep -E '^[A-Za-z0-9._-]+$' | jq -Rn --arg cur "${POINTER:-default}" --arg size "$_aps" '{title: "pointer", state: $cur, short: [],
        rows: ([{id: "theme:pointer:default", text: "default", sign: (if $cur == "default" then "check" else "blank" end),
                 tool: {name: "theme_pointer", arguments: {name: "default"}}}]
               + [inputs | {id: ("theme:pointer:" + .), text: ., columns: [$size + " px"], sign: (if ($cur | split(" ")[0]) == . then "check" else "blank" end),
                            tool: {name: "theme_pointer", arguments: {name: (. + " " + $size)}}}])}'
}
appearance_yours() {   # the look in use where it is not saved (save it, or put the theme it came from back), the ways to make a theme, each theme of yours (its page holds rename, duplicate and remove), then terminal default colors
    _ayk=$(theme_kind "${THEME:-none}"); _ayo=''; _ayt=''
    if [ "$_ayk" = look ] && _ayo=$(theme_origin "$THEME"); then _ayt=$(theme_title "$_ayo"); else _ayo=''; fi
    appearance_gallery_entries | jq -c --arg tw1 "$(tl '1 theme')" --arg twn "$(tl '%s themes')" --arg cur "${THEME:-none}" --arg label "$(theme_title "${THEME:-none}")" --arg types "$WALL_TYPES" --arg kind "$_ayk" --arg origin "$_ayo" --arg otitle "$_ayt" '
        [.rows[] | select(._kind == "saved")] as $mine
        | {title: "your themes", short: [],
           state: (($mine | length) as $n | if $n == 1 then $tw1 else ($twn | sub("%s"; ($n | tostring))) end),
           rows: ((if $kind == "look" then
                     [{id: "theme:look:save", group: "this look", text: "save it as a theme", tool: {name: "theme_save", arguments: {}, ask: ["name"]}}]
                     + (if $origin != "" then [{id: "theme:look:back", group: "this look", text: ("put " + $otitle + " back"), tool: {name: "theme_palette", arguments: {name: $origin}}}] else [] end)
                   else [{id: "theme:new:look", group: "new theme", text: "from the look in use", tool: {name: "theme_save", arguments: {}, ask: ["name"]}}] end)
                  + [{id: "theme:new:picture", group: "new theme", text: "from a picture", sign: "opens", children: "spark-shell://files/rows",
                      pick: {tool: "theme_picture", types: ($types | split(" "))}},
                     {id: "theme:new:file", group: "new theme", text: "from a theme file", sign: "opens", children: "spark-shell://files/rows",
                      pick: {tool: "theme_install", types: ["spark-theme"]}}]
                  + [$mine[] | del(._kind, ._room, ._label, ._twin) | .group = "yours"]   # a theme of yours opens its page and nothing else: rename, duplicate and remove are rows there
                  + [{id: "theme:none", group: "", text: "terminal default colors", sign: (if $cur == "none" then "dot" else "blank" end),
                      tool: {name: "theme_palette", arguments: {name: "none"}}}])}'   # the way back to no theme (theme none), which no other page offers: the last row, after a gap
}
# A theme's page says what is shown and nothing else: the dialog draws every row it is given. Apply, its terminal
# palette, its wallpaper per screen and its other variant; what it includes, one line each and only where the theme sets it (a
# theme that leaves the text as it is says nothing of the text); then what can be done with it.
appearance_detail() {
    _ad_kind=$(theme_kind "$1")
    case $_ad_kind in shipped|bundled|yours|saved|look) ;; *) return 1 ;; esac
    _ad_dir=$(theme_dir "$1")
    _ad_wall=''; _ad_face=''; _ad_family=''; _ad_alpha=''; _ad_size=''
    if [ -n "$_ad_dir" ]; then
        look_ok "$_ad_dir" >/dev/null || return 1
        _ad_wall=$(look_get "$_ad_dir" WALLPAPER)
        case $_ad_wall in
            picture) _ad_wall=$(art_named "$_ad_dir/$(look_get "$_ad_dir" PICTURE)" "${_ad_dir##*/}") ;;   # by its role: Landscape 1
            /*) _ad_wall=${_ad_wall##*/} ;;
            default|none) _ad_wall='background' ;;
        esac
        _ad_face=$(look_get "$_ad_dir" FACE); _ad_size=$(look_get "$_ad_dir" TEXT_SIZE)
        _ad_font=$(look_get "$_ad_dir" FONT)
        if [ -n "$_ad_font" ] && [ -z "$_ad_face$_ad_size" ]; then
            _ad_face=$(face_word "${_ad_font%%:*}" || :)
            _ad_size=$(FONT=$_ad_font look_font_size)
        fi
        _ad_family=$(look_get "$_ad_dir" GLYPH_FAMILY)
        _ad_alpha=$(look_get "$_ad_dir" ALPHA)
    elif ! wall_yours; then _ad_wall=$(wall_for_palette "$1" || :); fi
    _ad_anim=$(theme_animation_for "$1" "$_ad_dir")   # the theme's own piece, whatever plays now
    _ad_chip=$(palette_chip "$1") || return 1
    theme_titles > "$TMP/theme.titles"
    jq -cn --slurpfile T "$(lang_json)" --arg name "$1" --arg title "$(theme_title "$1")" --arg ref "$(appearance_palette_source "$1")" --arg current "${THEME:-none}" --arg chip "$_ad_chip" \
        --arg wall "$_ad_wall" --arg anim "$_ad_anim" --arg face "$_ad_face" --arg family "$_ad_family" --arg alpha "$_ad_alpha" --arg size "$_ad_size" \
        --arg sep "$PANEL_SEP" --rawfile t "$TMP/theme.titles" --argjson art "$(art_of "$1")" \
        --arg source "$(theme_source "$1")" \
        --argjson mine "$([ "$_ad_kind" = saved ] && echo true || echo false)" --argjson folder "$([ -n "$_ad_dir" ] && echo true || echo false)" \
        --argjson desktop "$([ "$OS" != Darwin ] && [ "$DESKTOP" = sway ] && echo true || echo false)" '
        def tr: ($T[0][.] // .);
        ($t | split("\n") | map(select(. != "") | split("\t") | {(.[0]): .[1]}) | add // {}) as $titles
        | def titled($n): $titles[$n] // $titles["core-" + $n] // ($n | ltrimstr("core-"));
          def fact($id; $label; $value): {id: ("theme:detail:" + $id), group: "includes", text: $label, columns: [$value]};
        ({vector: "vector", illustration: "illustrated scene", cinematic: "cinematic illustration", pixel: "pixel scene", picture: "picture", color: "background"}[$art.media] // "background") as $medium
        | ($name == $current) as $worn
        | ([$face, $size] | map(select(. != "")) | join(" ")) as $type
        # the poster kind: the medium, the variant, in use on the theme worn; carried by the first row, which the poster reads
        | ([($medium | tr), ($T[0]["theme|" + $art.variant] // $art.variant)] + (if $worn then ["in use" | tr] else [] end) | join(" " + $sep + " ")) as $kind
        | {title: $title, short: [], rows: (
            (if $worn then [] else [{id: ("theme:apply:" + $name), text: "apply theme", sign: "blank", quiet: false, chip: ($chip | split(" ")), line: $kind,
                 page: ("spark-shell://theme/preview/" + $name), tool: {name:"theme_palette",arguments:{name:$name}}}] end)   # the theme worn has no apply: its kind says in use
            + [{id:"theme:terminal-palette", text:"terminal palette", sign:"opens", children:("spark-shell://theme/rows/palette/"+$name),
                columns:[$ref | select(. != "") | if . == "custom" then ($T[0]["palette|custom"] // .) else . end]}
               + (if $worn then {chip: ($chip | split(" ")), line: $kind, page: ("spark-shell://theme/preview/" + $name)} else {} end)]
            + (if $desktop then [{id: "theme:compositions", text: "wallpaper", sign: "opens", columns: [$wall | select(. != "")],   # the wallpaper, and on each setup of screens
                  children: ("spark-shell://theme/rows/gallery/" + $name + "/art")}] else [] end)
            + [$art.variants | to_entries[] | select(.key != $art.variant)
               | {id: ("theme:variant:" + .key), text: (.key + " variant"), sign: "opens", columns: [titled(.value)], children: ("spark-shell://theme/rows/gallery/" + .value)}]
            + [(if $source != "" then fact("source"; "source"; (if $source == "yours" then ($T[0]["source|yours"] // "yours") else ($source | ascii_downcase) end)) else empty end),
               (if $type != "" then fact("type"; "font"; $type) else empty end),
               (if $family != "" then fact("glyphs"; "icon set"; $family) else empty end),
               (if $anim != "" then fact("motion"; "home motion"; (if $anim == "own" then "its own" else $anim end)) else empty end),
               (if $alpha != "" then fact("transparency"; "transparency"; ((1 - ($alpha | tonumber? // 1)) * 100 | round) as $p | if $p <= 0 then "off" else "\($p)%" end) else empty end)]   # one name with interface
            + (if $mine then
                 [{id: "theme:manage:rename", group: "manage", text: "rename", tool: {name: "theme_rename", arguments: {name: $name}, ask: ["to"]}},
                  {id: "theme:manage:duplicate", group: "manage", text: "duplicate", tool: {name: "theme_duplicate", arguments: {name: $name}, ask: ["to"]}},
                  {id: "theme:manage:delete", group: "manage", text: "remove", tool: {name: "theme_delete", arguments: {name: $name}}}]
               else [{id: "theme:manage:duplicate", group: "manage", text: "duplicate", tool: {name: "theme_duplicate", arguments: {name: $name}, ask: ["to"]}}] end)
            + (if $folder then [{id: "theme:manage:export", group: "manage", text: "export", tool: {name: "theme_export", arguments: {name: $name}}}] else [] end)
            + (if $source == "yours" and $folder then [{id: "theme:manage:publish", group: "manage", text: "publish", sign: "opens",
                  children: ("spark-shell://theme/rows/publish/" + $name)}] else [] end))}'
}
appearance_palette_source() {   # appearance_palette_source THEME -> where its terminal palette comes from, when not the theme's own: custom, from the wallpaper, from words, or another theme's name
    _aps_pal=$(palette_file "$1") || return 0
    _aps_dir=$(theme_dir "$1"); _aps_from=''; [ -z "$_aps_dir" ] || _aps_from=$(look_get "$_aps_dir" PALETTE)
    case $_aps_from in
        handpicked) echo custom; return ;;
        words) echo 'from words'; return ;;
        picture) echo 'from the wallpaper'; return ;;
    esac
    _aps_key=${_aps_from:-$(theme_label "$1")}
    case $_aps_key in ''|.*|*[!A-Za-z0-9._-]*) echo custom; return ;; esac
    _aps_stock=$REPO/gallery/theme/$_aps_key.env
    if [ -f "$_aps_stock" ] && { [ "$_aps_pal" = "$_aps_stock" ] || awk -F= -v keys="$THEME_KEYS" '
            {v=$2; gsub(/["\r]/,"",v); values[FILENAME,$1]=tolower(v)}
            END {n=split(keys,k," "); for(i=1;i<=n;i++) if (!((ARGV[1],k[i]) in values) || values[ARGV[1],k[i]]!=values[ARGV[2],k[i]]) exit 1}' "$_aps_stock" "$_aps_pal"; }; then
        [ -n "$_aps_from" ] && [ "$_aps_from" != "$1" ] && [ "$_aps_from" != "$(theme_label "$1")" ] || return 0   # its own palette: no value
        theme_title "$_aps_from"; echo; return
    fi
    [ -z "$_aps_dir" ] && [ -z "$_aps_from" ] && return 0   # a palette of its own, with no stock beside it
    echo custom
}
appearance_publish() {   # appearance_publish THEME -> what publishing a theme of yours means, said before anything is written or opened, then the one step that does it
    [ "$(theme_source "$1")" = yours ] && [ -n "$(theme_dir "$1")" ] || return 1
    jq -cn --arg name "$1" --arg label "$(theme_title "$1")" --arg means "$GALLERY_PUBLISH_MEANS" '
        {title: "publish", state: $label, rows: (
            [$means | split("\n") | to_entries[] | {id: "theme:publish:means-\(.key + 1)", group: "publishing means", text: .value}]   # the terms a person accepts, never help
            + [{id: "theme:publish:go", group: "", text: "export and open the gallery", tool: {name: "theme_publish", arguments: {name: $name}}}])}'   # the one row that does a thing, after a gap
}
appearance_art() {   # appearance_art THEME -> its wallpaper on each setup of screens: a landscape screen, a portrait screen and the panels its family has; each a preview, none applied
    case $(theme_kind "$1") in shipped|bundled|yours|saved|look) ;; *) return 1 ;; esac
    art_of "$1" | jq -c --arg name "$1" --arg label "$(theme_title "$1")" '
        ("spark-shell://theme/preview/" + $name) as $p
        | {title: "wallpaper", state: $label, short: [], rows: ([
            {id: "theme:art:landscape", text: "landscape screen", page: $p},
            {id: "theme:art:portrait", text: "portrait screen", page: ($p + "/portrait")}]
          + [.screens[1:][] | tostring as $n | {id: ("theme:art:panels-" + $n), text: ({"2": "two screens", "3": "three screens"}[$n]), page: ($p + "/panels-" + $n)}])}'
}

appearance_palette() (
    _colors=$(palette_export "$1" env) || return 1
    printf '%s\n' "$_colors" | jq -Rn --slurpfile T "$(lang_json)" --arg name "$1" --arg label "$(theme_title "$1")" --arg native "$TERM_NAME" '
        ["black","red","green","yellow","blue","magenta","cyan","white"] as $names
        | {BG:"background",FG:"text",ACCENT:"accent",MUTED:"muted"} as $roles
        | [inputs | select(startswith("THEME_")) | split("=") | (.[0] | ltrimstr("THEME_")) as $k | .[1] as $hex
            | (if $roles[$k] then null else ($k|ltrimstr("ANSI_")|tonumber) end) as $i
            | {id:("theme:color:"+$k), text:(if $roles[$k] then ($T[0]["color|" + $roles[$k]] // $roles[$k]) else ("\($i)  "+($names[$i%8] | $T[0][.] // .)) end),
               group:(if $i==null then (if $k=="BG" or $k=="FG" then "base colors" else "accents" end) elif $i<8 then "ansi regular" else "ansi bright" end),
               swatch:$hex, columns:[$hex], tool:{name:"theme_copy_color",arguments:{name:$name,key:$k}}}] as $colors
        | {title:"terminal palette",state:$label,rows:([
           ([["env","spark-shell .env"],[$native,($native+" .ini")],["kitty","kitty .conf"],["ghostty","Ghostty theme file"],["alacritty","Alacritty .toml"]]
            | map({name:"theme_export_palette",arguments:{name:$name,format:.[0]},said:.[1]}) as $f   # its five formats: its list on Enter, in its pane at full screen (group five)
            | {id:"theme:palette:export",text:"export palette",sign:"opens",tool:null,more:$f})]+$colors)}'
)

appearance_exports() {
    palette_file "$1" >/dev/null || return 1
    jq -cn --arg name "$1" --arg label "$(theme_title "$1")" --arg native "$TERM_NAME" '
        {title:"export palette",state:$label,rows:([["env","spark-shell .env"],[$native,($native+" .ini")],["kitty","kitty .conf"],
          ["ghostty","Ghostty theme file"],["alacritty","Alacritty .toml"]] | map({   # a format by its program and its file: one name each
          id:("theme:export:"+.[0]),text:.[1],tool:{name:"theme_export_palette",arguments:{name:$name,format:.[0]}}}))}'
}

appearance_copy_color() (
    case $2 in ''|*[!A-Z0-9_]*) return 1 ;; esac
    case " $THEME_KEYS " in *" THEME_$2 "*) ;; *) return 1 ;; esac
    _pal=$(palette_file "$1") || return 1
    _color=$(palette_get "$_pal" "THEME_$2")
    hex_rgb "$_color" >/dev/null || return 1
    if [ "$OS" = Darwin ]; then printf '%s' "$_color" | pbcopy
    else printf '%s' "$_color" | wm_copy; fi 2>/dev/null || { echo "$(tl 'clipboard unavailable: %s' "$_color")"; return 1; }
    printf 'copied %s\n' "$_color"
)

appearance_save_palette() (
    case $2 in env) _ext=env ;; "$TERM_NAME") _ext=$TERM_NAME.ini ;; kitty) _ext=kitty.conf ;; ghostty) _ext=ghostty ;; alacritty) _ext=toml ;; *) return 1 ;; esac
    _text=$(palette_export "$1" "$2") || return 1
    printf '%s\n' "$_text" > "$TMP/palette.keep" || return 1
    downloads_keep "$TMP/palette.keep" "$(theme_label "$1")" "$_ext"
)
downloads_keep() (   # downloads_keep FILE BASE EXT -- FILE as BASE.EXT in the downloads folder, never over another file (BASE-2.EXT, ...); "saved PATH"
    _dir=$(xdg-user-dir DOWNLOAD 2>/dev/null) || _dir=''
    case $_dir in /*) ;; *) _dir=$HOME/$(user_dir_of downloads) ;; esac
    mkdir -p "$_dir" || return 1
    _file=$(mktemp "$_dir/.spark-keep.XXXXXX") || return 1
    trap 'rm -f "$_file"' EXIT
    cat "$1" > "$_file" || return 1
    _base=$_dir/$2; _out=$_base.$3; _n=1
    while :; do
        if [ ! -e "$_out" ] && [ ! -L "$_out" ]; then
            ln "$_file" "$_out" 2>/dev/null && break
            { [ -e "$_out" ] || [ -L "$_out" ]; } || { echo "$(tl 'cannot save in %s' "$_dir")"; return 1; }
        fi
        if [ -f "$_out" ] && [ ! -L "$_out" ] && cmp -s "$_file" "$_out"; then break; fi
        _n=$((_n + 1)); _out=$_base-$_n.$3
    done
    printf 'saved %s\n' "$_out"
)

# A theme's own wallpaper, resolved without changing the active look.
appearance_preview() (
    _key=$1; _width=960; [ "${2:-}" != full ] || _width=1600
    _pal=$(palette_file "$_key") || return 1
    _dir=$(theme_dir "$_key"); _wall=''
    if [ -n "$_dir" ]; then
        look_ok "$_dir" >/dev/null || return 1
        _wall=$(look_get "$_dir" WALLPAPER)
    elif ! wall_yours; then _wall=$(wall_for_palette "$_key" || :); fi
    if [ "${3:-}" = current ]; then
        _wall=${WALLPAPER:-default}
        if [ -n "$_dir" ] && [ "$_wall" = "$_dir/$(look_get "$_dir" PICTURE)" ]; then _wall=picture; fi
    fi
    _wall=${_wall:-${WALLPAPER:-default}}
    _label=$_wall; _picture=''; _source=''; _kind=flat
    case $_wall in
        picture) _source=$_dir/$(look_get "$_dir" PICTURE); _label=$(art_named "$_source" "${_dir##*/}"); _kind=picture ;;   # by its role: Landscape 1
        /*) _source=$(wall_picture_ok "$_wall" picture) || _source=''; _label=${_wall##*/}; _kind=picture
            ! wall_video "$_wall" || _source=$(wall_video_still "$_wall")   # a video by its first frame
            if wall_of_theme "$_wall"; then _source=$_wall; _lpd=${_wall%/*}; _label=$(art_named "$_wall" "${_lpd##*/}"); fi ;;   # a theme's own, not under your home
        none|default|'#'*) ;;
        *) if wall_scene "$_wall"; then _kind=scene; _source=$SCENE_MAKE
           elif wall_shipped "$_wall"; then _kind=drawing; _source=$REPO/gallery/wallpaper/$_wall.svg
           else return 1; fi ;;
    esac
    _cache=$THUMB_DIR/themes
    # "shape": a picture's preview keeps its own shape (2026-12-15); the square ones made before are made again
    _stamp=$({ printf '%s\n' shape "$_wall" "$_source"; cat "$_pal"; } | cksum | cut -d' ' -f1)
    _out=$_cache/$_key-$_stamp-$_width.png
    if [ -s "$_out" ] && { [ -z "$_source" ] || { [ -f "$_source" ] && [ -z "$(find "$_source" -newer "$_out" 2>/dev/null)" ]; }; }; then _picture=$_out
    else
        _made=$TMP/theme-preview.png
        rm -f "$_made"
        case $_kind in
            scene) scene_still "$_wall" "$_pal" "${_width}x$((_width * 9 / 16))" "$_made" || : ;;
            drawing) if wall_recolor "$_source" "$_pal" > "$TMP/theme-preview.svg"; then svg_png "$TMP/theme-preview.svg" "$_made" "$_width" || :; fi
                if [ ! -s "$_made" ] && cmp -s "$_pal" "$REPO/gallery/theme/$(wall_palette_of "$_wall").env"; then _picture=$REPO/gallery/wallpaper/$_wall.png; fi ;;
            picture) if [ -f "$_source" ]; then
                    pic_png "$_source" "$_made" "$_width" || { case $_source in *.png) pic_magic "$_source" && _picture=$_source ;; esac; }
                fi ;;
            flat) if [ "${_wall#\#}" != "$_wall" ]; then _color=$_wall
                else HEX_BG=$(palette_get "$_pal" THEME_BG); HEX_BG=${HEX_BG#\#}; _color=$(wall_ground); fi
                printf '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="9"><rect width="16" height="9" fill="%s"/></svg>\n' "$_color" > "$TMP/theme-preview.svg"
                svg_png "$TMP/theme-preview.svg" "$_made" "$_width" || : ;;
        esac
        if [ -s "$_made" ]; then
            mkdir_state "$_cache"
            _tmp=$(mktemp "$_cache/.preview.XXXXXX") && cp "$_made" "$_tmp" && mv -f "$_tmp" "$_out" && _picture=$_out
            # this theme's previews of older stamps go: only this key's, a stamp all digits, at this width (red on #299)
            for _old in "$_cache/$_key"-*-"$_width.png"; do
                _ost=${_old#"$_cache/$_key"-}; _ost=${_ost%-"$_width.png"}
                case $_ost in ''|*[!0-9]*) ;; *) [ "$_old" = "$_out" ] || rm -f "$_old" ;; esac
            done
            [ -z "${_tmp:-}" ] || rm -f "$_tmp"
        fi
    fi
    jq -cn --arg title "$(theme_title "$_key")" --arg wall "$_label" --arg ref "$(palette_reference "$_key")" --arg picture "$_picture" --argjson full "$([ "$_width" = 1600 ] && echo true || echo false)" \
        '{title:$title, facts:[$wall,$ref], full:$full} + (if $picture != "" then {picture:$picture} else {say:"wallpaper preview unavailable"} end)'
)

# A composition's picture, made without changing the active look: a portrait
# companion, a scene's own portrait view or the art fitted, and panels in a row.
appearance_preview_art() (
    _key=$1; _role=$2; _h=540; [ "${3:-}" != full ] || _h=1080
    _pal=$(palette_file "$_key") || return 1
    _art=$(art_of "$_key") || return 1
    _dir=$(theme_dir "$_key"); _wall=$(printf '%s' "$_art" | jq -r .wallpaper)
    HEX_BG=$(palette_get "$_pal" THEME_BG); HEX_BG=${HEX_BG#\#}; _ground=$(wall_ground)
    case $_role in
        portrait) _file=$(printf '%s' "$_art" | jq -r '.portrait_file // empty')
            if [ -n "$_file" ]; then _say='its own portrait'; _how=file
            elif wall_scene "$_wall"; then _say='the scene drawn for a portrait screen'; _how=scene
            elif [ "$(printf '%s' "$_art" | jq -r .portrait)" = drawn ]; then _say='the illustration drawn for a portrait screen'; _how=drawn
            else _say='the art fitted, never cropped'; _how=fit; fi ;;
        panels-2|panels-3) _files=$(printf '%s' "$_art" | jq -r --arg n "${_role#panels-}" '.panels[$n] // [] | .[] | (.landscape // .portrait)')
            if [ -n "$_files" ]; then _say="${_role#panels-} panels, left to right"; _how=strip
            elif [ "$_role" = panels-2 ] && [ "$(printf '%s' "$_art" | jq -r '.second // empty')" != "" ]; then _say='its first and second landscape, left to right'; _how=second
            else return 1; fi ;;
        *) return 1 ;;
    esac
    _stamp=$({ printf '%s\n' "$_role" "$_art"; cat "$_pal"; } | cksum | cut -d' ' -f1)
    _out=$THUMB_DIR/themes/$_key-$_role-$_stamp-$_h.png; _picture=''
    if [ -s "$_out" ]; then _picture=$_out
    else
        _made=$TMP/theme-art.png; rm -f "$_made"
        case $_how in
            file) pic_png "$_dir/$_file" "$_made" "$_h" || : ;;
            scene) scene_still "$_wall" "$_pal" "$((_h * 9 / 32 * 2))x$_h" "$_made" || : ;;
            drawn) WALLPAPER=$_wall; art_view_draw drawn "$((_h * 9 / 32 * 2))x$_h" "$_pal" "$_made" || : ;;
            second) _land=$(appearance_preview "$_key" | jq -r '.picture // empty'); _two=$TMP/theme-art-2.png; rm -f "$_two"
                if wall_scene "$_wall"; then scene_still "$_wall" "$_pal" "$((_h * 16 / 9))x$_h" "$_two" 2 || :
                else WALLPAPER=$_wall; art_view_draw drawing2 "$((_h * 16 / 9))x$_h" "$_pal" "$_two" || :; fi
                [ -z "$_land" ] || [ ! -s "$_two" ] || art_strip "$_made" "$((_h / 2))" "$_ground" "$_land" "$_two" || : ;;
            fit) _land=$(appearance_preview "$_key" | jq -r '.picture // empty')
                [ -z "$_land" ] || art_fit "$_land" "$((_h * 9 / 32 * 2))x$_h" "$(art_edges "$_land" "$_ground" "$TMP/edges.png")" "$_made" || : ;;
            strip) set --; for _f in $_files; do set -- "$@" "$_dir/$_f"; done; art_strip "$_made" "$((_h / 2))" "$_ground" "$@" || : ;;
        esac
        # the poster is wide: a portrait screen in it is drawn as a screen, its edge in the muted color, on the ground
        if [ "$_role" = portrait ] && [ "${3:-}" != full ] && [ -s "$_made" ]; then
            art_frame "$_made" 960x540 "$_ground" "$(palette_get "$_pal" THEME_MUTED)" "$TMP/theme-art-framed.png" && mv "$TMP/theme-art-framed.png" "$_made" || :
        fi
        if [ -s "$_made" ]; then
            mkdir_state "$THUMB_DIR/themes"
            _tmp=$(mktemp "$THUMB_DIR/themes/.preview.XXXXXX") && cp "$_made" "$_tmp" && mv -f "$_tmp" "$_out" && _picture=$_out
            [ -z "${_tmp:-}" ] || rm -f "$_tmp"
        fi
    fi
    jq -cn --arg title "$(theme_title "$_key")" --arg say "$_say" --arg ref "$(palette_reference "$_key")" --arg picture "$_picture" \
        --argjson full "$([ "${3:-}" = full ] && echo true || echo false)" \
        '{title: $title, facts: [$say, $ref], full: $full} + (if $picture != "" then {picture: $picture} else {say: "preview unavailable"} end)'
)

appearance_sections() {   # stdin: the theme section's rows -> the same with the root's rows (group five): the gallery, the wallpaper (a pick of its list), its motion (a switch), the screensaver (a pick of five), the clock over the art (a switch, while art is the screensaver), the login screen (a pick; a fact for a standard account), then fonts and icons, interface, colors, your themes
    # the themes its page lists, counted from the same rows (a count of the folders said 3 themes over a page of two)
    _asn=$(appearance_gallery_entries plain < /dev/null | jq '[.rows[] | select(._kind == "saved")] | length' || :)
    _asy=$(tln "$_asn" '%s theme' '%s themes')
    [ "$_asn" != 0 ] || _asy=$(tl none)   # none, as layouts say none saved (#395)
    # a look in use by its own colors: the chips are read for the palettes, the bundled works and the saved themes,
    # so a look kept to change stood with no poster and under the name of its folder
    _asc=''; _ask=$(theme_kind "${THEME:-none}")
    if [ "$_ask" = look ]; then _asc=$(palette_chip "$THEME" 2>/dev/null) || _asc=''; _asy='not saved'; fi
    _device=$(device_read "$ROOT/$LOGIN_ETC"; printf '%s' "$DEVICE_CHOICE")
    _asdv=''; case $_device in colors.?*) _asdv=$(theme_title "${_device#colors.}") ;; esac   # the palette in use there, by the gallery's name
    _asad=false; [ "$OS" = Darwin ] || ! device_admin || _asad=true   # a standard account reads the login screen, a fact; a Mac has no login screen row
    _asmw=$(motion_why 2>/dev/null || :)   # the moving wallpaper cannot play here: its switch, while off, is dimmed, as theme_motion refuses it
    jq -c --slurpfile T "$(lang_json)" --arg mwhy "$_asmw" --arg device "$_device" --arg dtitle "$_asdv" --argjson admin "$_asad" --arg os "$OS" --arg label "$(theme_title "${THEME:-none}")" --arg yours "$_asy" --arg chip "$_asc" --arg active "${THEME:-none}" '
        .rows as $rows
        | ($chip | split(" ") | map(select(test("^#[0-9A-Fa-f]{6}$")))) as $own
        | def section($id;$text;$ids):
            [$ids[] as $id | $rows[] | select(.id==$id)] as $items
            | select($items|length>0)
            | {id:("theme:settings:"+$id), text:$text, sign:"opens", children:("spark-shell://theme/rows/settings/"+$id),
               members:[$items[].id], columns:[], choice:true};
          def moved($from; $to): [$rows[] | select(.id == $from) | .id = $to | .group = null | del(.line)];
        .rows |= map(if .id=="theme:gallery:open" and ($own | length) > 0 then .chip = $own else . end)
        | (if any(.rows[]; .id=="theme:gallery:open" and (.chip|length)>0) then .state=$label else . end)
        | .rows |= map(if .id=="theme:gallery:open" and $active!="none" and (.chip|length)>0
                     then .page="spark-shell://theme/current-wallpaper" | .columns=[$label] else . end)
        | [$rows[] | select(.group == "screensaver" and (.tool.name // "") == "theme_saver")] as $savers
        # the wallpaper, its motion, the screensaver and the clock are rows of this page now: none stays under its old id
        | .rows |= map(select((.id == "theme:wallpaper" or .id == "theme:row:wallpaper-motion" or .id == "theme:row:clock" or (.group == "screensaver" and (.tool.name // "") == "theme_saver")) | not))
        | .rows += ([$rows[] | select(.id == "theme:wallpaper")
                     | {id: "theme:settings:wallpaper", text: "wallpaper", sign: "opens", choice: true, row_kind: "choice", group: null,
                        columns: [.columns[0] // "" | if . == "default" or . == "" then "background" else . end], children: "spark-shell://theme/rows/wallpapers"}]   # a pick: its list is the wallpapers
                    + [moved("theme:row:wallpaper-motion"; "theme:settings:motion")[] | if $mwhy != "" and (.switch.on | not) then .muted = true else . end]
                    + (if ($savers | length) > 0 then
                         [{id: "theme:settings:saver", text: "screensaver", sign: "blank", group: null, row_kind: "choice",
                           step: {values: [$savers[] | {shown: .text, sent: .tool.arguments.name}], at: ([$savers[] | .sign == "check"] | index(true) // 0),
                                  set: {name: "theme_saver", arguments: {}}, key: "name", words: ["back", "next"], kind: "pick"}}]
                       else [] end)
                    + moved("theme:row:clock"; "theme:settings:clock")
                    + [(if $os!="Darwin" then
                         ((if $device=="none" then ($T[0]["login screen|none"] // "none") elif ($device|test("^(own|theme)[.]")) then "theme\u0027s own" elif $dtitle != "" then $dtitle else ($device|split(".")|last) end)) as $v
                         | {id:"theme:settings:device",text:"login screen",group:null,columns:[$v]}
                           + (if $admin then {sign:"opens",choice:true,row_kind:"choice",children:"spark-shell://theme/rows/device"} else {sign:"blank",row_kind:"fact"} end)
                       else empty end),
                    section("type";"fonts and icons";["theme:row:font","theme:row:text-size","theme:row:icon-set"]),
                    section("interface";"interface";["theme:row:transparency","theme:row:pointer","theme:row:dialog-motion"]),
                    section("gallery";"the gallery online";["theme:row:gallery-online"]),   # once a person said open
                    {id:"theme:settings:colors", text:"colors", sign:"opens", choice:true, columns:[], children:"spark-shell://theme/rows/colors"},
                    {id:"theme:settings:yours", text:"your themes", sign:"opens", row_kind:"goes", columns:[$yours],
                     children:"spark-shell://theme/rows/yours"}])'
}
# The type page shows each choice as what it is: a typeface installed here by its family's name, so a specimen never lies,
# and a glyph family by its own signs, its gauge pair twice and its thinking sign.
appearance_type() {   # -> {WORD: {face}} for each typeface here and {WORD: {sample}} for each glyph family
    {
        for _atf in $FONT_FACES; do ! appearance_face_here "$_atf" || printf '%s\tface\t%s\n' "$_atf" "$(face_name "$_atf")"; done
        for _atf in $GLYPH_FAMILIES; do ( family_set "$_atf"; printf '%s\tsample\t%s\n' "$_atf" "$FAM_ON$FAM_OFF$FAM_ON$FAM_OFF $FAM_THINK" ); done
    } | jq -Rnc '[inputs | split("\t") | {(.[0]): {(.[1]): .[2]}}] | add // {}'
}
appearance_face_here() {   # appearance_face_here neon -> 0 when it is installed, by spark-shell or otherwise
    case $1 in neon) neon_here; return ;; esac
    face_ours "$1" || { command -v fc-list >/dev/null 2>&1 && [ -n "$(fc-list "$(face_name "$1")" family 2>/dev/null)" ]; }
}
appearance_section() {
    jq -ec --arg key "theme:settings:$1" '
        .rows as $rows | ($rows[]|select(.id==$key)) as $s
        | {title:$s.text, rows:[$s.members[] as $id | $rows[] | select(.id==$id) | .group=null], short:[]}'
}

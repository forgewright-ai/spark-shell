# shellcheck extended-analysis=false
# --- lang: the person's words, from lang/CODE.po (English is the key: a message with no entry says itself)
# reads: CONFIG MODE PANEL_DOT REPO STATE_DIR
# sets: LANG_DIR LANG_FN LANG_NOW LANG_POINT
# The language is, in order: SPARK_LANG (a process's own word, as the suite sets it), LANG_UI in the config (en, es,
# pt_BR or auto), then the first of LC_ALL, LC_MESSAGES, LANGUAGE and LANG that names a language with a catalog (a
# region's own first: pt_BR.UTF-8 is pt_BR, es_MX.UTF-8 is es). No system locale
# needs to exist: the catalog is read here, never through gettext.
LANG_DIR=$REPO/lang
LANG_FN=''    # the generated catalog file; empty in English
LANG_NOW=en
LANG_POINT=.   # the decimal mark of the language: a size or a measure goes through lang_num
lang_have() {   # lang_have CODE -- a catalog for CODE is shipped; CODE is a language (es) or a language and its region (pt_BR)
    case $1 in [[:lower:]][[:lower:]]|[[:lower:]][[:lower:]]_[[:upper:]][[:upper:]]) [ -f "$LANG_DIR/$1.po" ] ;; *) return 1 ;; esac
}
lang_codes() {   # -> the codes with a catalog, one a line
    for _lgc in "$LANG_DIR"/*.po; do [ -f "$_lgc" ] || continue; _lgc=${_lgc##*/}; printf '%s\n' "${_lgc%.po}"; done
}
lang_from() {   # lang_from LOCALE -- sets LANG_NOW to the code of the catalog a locale names (pt_BR.UTF-8, es_MX.UTF-8, es, es:en), else en; no process
    LANG_NOW=en; _lgw=$1
    while [ -n "$_lgw" ]; do
        case $_lgw in *:*) _lgx=${_lgw%%:*}; _lgw=${_lgw#*:} ;; *) _lgx=$_lgw; _lgw='' ;; esac
        _lgx=${_lgx%%.*}; _lgx=${_lgx%%@*}
        if lang_have "$_lgx"; then LANG_NOW=$_lgx; return 0; fi   # the region's own catalog: pt_BR
        _lgx=${_lgx%%_*}
        case $_lgx in C|POSIX|'') continue ;; esac
        if lang_have "$_lgx"; then LANG_NOW=$_lgx; return 0; fi
        case $_lgx in en) return 0 ;; esac
    done
}
lang_resolve() {   # lang_resolve -- sets LANG_NOW to the code in use now; no process
    _lgr=${SPARK_LANG:-}
    if [ -z "$_lgr" ] && [ -r "$CONFIG" ]; then   # the config's word, read as text: this runs before the config is loaded
        while IFS= read -r _lgl || [ -n "$_lgl" ]; do
            case $_lgl in LANG_UI=*) _lgr=${_lgl#LANG_UI=} ;; esac
        done < "$CONFIG"
        case $_lgr in [[:lower:]][[:lower:]]|[[:lower:]][[:lower:]]_[[:upper:]][[:upper:]]) ;; *) _lgr='' ;; esac
    fi
    if [ -n "$_lgr" ]; then if lang_have "$_lgr"; then LANG_NOW=$_lgr; else LANG_NOW=en; fi; return 0; fi
    lang_from "${LC_ALL:-${LC_MESSAGES:-${LANGUAGE:-${LANG:-}}}}"
}
lang_build() {   # lang_build CODE -- sets _lgf to the generated catalog of CODE.po, in the state folder (made again when the .po is newer)
    _lgf=$STATE_DIR/lang/$1.sh
    if [ ! -f "$_lgf" ] || [ "$LANG_DIR/$1.po" -nt "$_lgf" ]; then
        mkdir_private "$STATE_DIR/lang"
        if awk -f "$LANG_DIR/po2sh.awk" "$LANG_DIR/$1.po" > "$_lgf.$$"; then mv "$_lgf.$$" "$_lgf"; else rm -f "$_lgf.$$"; return 1; fi
    fi
}
lang_json() {   # lang_json -> the path of a JSON file of the language's words (message -> words) for jq --slurpfile T, read as $T[0]; {} in English. A file, not an argument: the catalog is past the 128 KB one argument may be
    _lgj=$STATE_DIR/lang/${LANG_NOW:-en}.json
    [ -n "$LANG_FN" ] || _lgj=$STATE_DIR/lang/none.json
    if [ ! -f "$_lgj" ] || { [ -n "$LANG_FN" ] && [ "$LANG_DIR/$LANG_NOW.po" -nt "$_lgj" ]; }; then
        mkdir_private "$STATE_DIR/lang"
        # The Theme rows and their labels can request the same catalog
        # from opposite ends of one pipeline. Both shells share $$.
        _lgstage=$(mktemp "$_lgj.XXXXXX") || return 1
        if [ -z "$LANG_FN" ]; then echo '{}' > "$_lgstage"
        elif ! awk -f "$LANG_DIR/po2json.awk" "$LANG_DIR/$LANG_NOW.po" > "$_lgstage"; then
            _lgj=$STATE_DIR/lang/none.json; echo '{}' > "$_lgstage"
        fi
        mv -f "$_lgstage" "$_lgj"
    fi
    printf '%s\n' "$_lgj"
}
lang_init() {   # lang_init -- pick the language and load its words; SPARK_UI_LANG and SPARK_LANG_DIR tell the programs it starts
    LANG_FN=''; LANG_POINT=.; lang_resolve
    if [ "$LANG_NOW" != en ] && lang_build "$LANG_NOW"; then
        # shellcheck source=/dev/null   # generated from lang/CODE.po
        . "$_lgf"; LANG_FN=$_lgf
        _lgt='decimal point'; _tr "$_lgt" && LANG_POINT=$_lgt
    else LANG_NOW=en; fi
    SPARK_UI_LANG=$LANG_NOW; SPARK_LANG_DIR=$LANG_DIR
    export SPARK_UI_LANG SPARK_LANG_DIR
    [ -n "${LANG_SEEN+x}" ] || lang_chosen   # at the start: a language chosen before is the one this process started in
}
lang_chosen() { LANG_SEEN=''; _lgk=${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell.lang; [ ! -f "$_lgk" ] || IFS= read -r LANG_SEEN < "$_lgk" || :; }   # -> LANG_SEEN, the code lang_setting wrote last; no process
lang_follow() {   # lang_follow -- in a loop that outlives a language choice (the bar's lines and clicks, a page's provider): the words again when one was chosen since; 1 otherwise. No process
    _lgs=$LANG_SEEN; lang_chosen
    [ "$LANG_SEEN" != "$_lgs" ] || return 1
    lang_init
}
# shellcheck disable=SC2059   # the message is the format: the catalog check holds its placeholders
tl() {   # tl MESSAGE [ARGS] -> the message in the person's language; with ARGS, MESSAGE is a printf format
    _lgt=$1; shift
    if [ -n "$LANG_FN" ]; then _tr "$_lgt" || :; fi
    if [ $# -eq 0 ]; then printf '%s' "$_lgt"; else printf "$_lgt" "$@"; fi
}
# shellcheck disable=SC2059
tln() {   # tln N ONE MANY [ARGS] -> ONE or MANY as the language counts N, N its first %s, then ARGS
    _lgn=$1; _lgo=$2; _lgm=$3; shift 3
    if [ -n "$LANG_FN" ] && _trn "$_lgo"; then _lplural "$_lgn"; eval "_lgt=\$_lgp$_lgpi"
    elif [ "$_lgn" = 1 ]; then _lgt=$_lgo; else _lgt=$_lgm; fi
    printf "$_lgt" "$_lgn" "$@"
}
lang_num() {   # lang_num TEXT -> TEXT with the language's decimal mark where a point stands between two digits (467.4 GB, 467,4 GB); no process
    _lgq=$1
    if [ "${LANG_POINT:-.}" = . ]; then printf '%s' "$_lgq"; return; fi
    _lgo=''
    while case $_lgq in *[0-9].[0-9]*) : ;; *) false ;; esac; do
        _lgh=${_lgq%%[0-9].[0-9]*}; _lgk=${_lgq#"$_lgh"}
        _lgo="$_lgo$_lgh${_lgk%"${_lgk#?}"}$LANG_POINT"; _lgq=${_lgk#??}
    done
    printf '%s%s' "$_lgo" "$_lgq"
}
lang_names() {   # lang_names -- sets LANG_MON and LANG_DOW to the short month and weekday names in the language (Jan to Dec, Sun to Sat); no process
    LANG_MON='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'; LANG_DOW='Sun Mon Tue Wed Thu Fri Sat'
    [ -z "$LANG_FN" ] || { _lgt=$LANG_MON; _tr "$_lgt" || :; LANG_MON=$_lgt; _lgt=$LANG_DOW; _tr "$_lgt" || :; LANG_DOW=$_lgt; }
}
when_said() { lang_date "$2" -d "@$1" 2>/dev/null || lang_date "$2" -r "$1" 2>/dev/null; }   # when_said EPOCH FORMAT -> the date in the person's words (lang_date)
when_of() { date -d "@$1" "+$2" 2>/dev/null || date -r "$1" "+$2" 2>/dev/null; }   # when_of EPOCH FORMAT (GNU date, else BSD's)
lang_date() {   # lang_date FORMAT [DATE ARGS] -> date's words in the language: FORMAT is itself a message, its day and month names too (%a and %b by the short names of lang_names)
    _lgdf=$(tl "$1"); shift
    [ -n "$LANG_FN" ] || { LC_ALL=C date "$@" "+$_lgdf"; return; }
    lang_names
    _lgdq=$_lgdf; _lgdg=''
    while case $_lgdq in *%[ab]*) : ;; *) false ;; esac; do
        _lgdh=${_lgdq%%%[ab]*}; _lgdk=${_lgdq#"$_lgdh"}; _lgdc=${_lgdk#%}; _lgdq=${_lgdc#?}
        case $_lgdc in b*) _lgdg="$_lgdg$_lgdh~b%m~" ;; *) _lgdg="$_lgdg$_lgdh~a%w~" ;; esac
    done
    _lgdo=$(LC_ALL=C date "$@" "+$_lgdg$_lgdq") || return 1
    _lgdr=''
    for _lgdw in $_lgdo; do
        _lgdp=''   # what a translated format writes after a word ("%A, %d de %B"): set aside, so the word is found
        while case $_lgdw in *[,.\;:]) : ;; *) false ;; esac; do _lgdp=${_lgdw#"${_lgdw%?}"}$_lgdp; _lgdw=${_lgdw%?}; done
        case $_lgdw in
            '~b'*'~') _lgn=${_lgdw#'~b'}; _lgn=${_lgn%'~'}; _lgn=${_lgn#0}; set -- $LANG_MON; shift $((_lgn - 1)); _lgt=$1 ;;
            '~a'*'~') _lgn=${_lgdw#'~a'}; _lgn=${_lgn%'~'}; set -- $LANG_DOW; shift "$_lgn"; _lgt=$1 ;;
            *) _lgt=$_lgdw; _tr "$_lgdw" || : ;;
        esac
        _lgdr="${_lgdr:+$_lgdr }$_lgt$_lgdp"
    done
    printf '%s\n' "$_lgdr"
}
lang_name() {   # lang_name CODE -> the language's own name: English capitalized as English writes it, the others lowercase but a country's (the bytes of n with a tilde and e with a
    # circumflex kept out of the source); Brasil keeps its capital, the owner's word of 2026-12-06
    case $1 in en) echo English ;; es) printf 'espa\303\261ol\n' ;; pt_BR) printf 'portugu\303\252s (Brasil)\n' ;; *) echo "$1" ;; esac
}
lang_rows() {   # the language page: one row a language, the one in use marked, then follow the system
    for _lgc in en $(lang_codes | grep -vx en); do
        if [ "$_lgc" = "$LANG_NOW" ] && [ "${LANG_UI:-auto}" != auto ]; then _lgm=$PANEL_DOT; else _lgm=-; fi
        printf '%s\t%s\tuse %s\n' "$_lgm" "$(lang_name "$_lgc")" "$_lgc"
    done
    if [ "${LANG_UI:-auto}" = auto ]; then _lgm=$PANEL_DOT; else _lgm=-; fi
    printf '%s\t%s\tuse auto\n' "$_lgm" "$(tl 'follow the system')"
    printf -- '-\t%s\tshow\n' "$(tl 'dates, numbers and sizes follow the language')"
}
lang_setting() {   # lang_setting use CODE -- keep the language in the config; windows opened after it speak it
    case $1 in use) ;; *) echo "$(tl 'language takes use')"; return 1 ;; esac
    case $2 in auto|en) ;; *) lang_have "$2" || { echo "$(tl 'no language %s: auto, en or %s' "$2" "$(lang_codes | grep -vx en | paste -sd ' ' -)")"; return 1; } ;; esac
    if [ "$MODE" = dry ]; then echo "$(tl 'would set language %s' "$2")"; return 0; fi
    config_set LANG_UI "$2" >/dev/null || return 1
    LANG_UI=$2; export LANG_UI; lang_init
    # and every program and loop that stands open follows at its next tick: home, the bar, the pages' providers
    _lgk=${XDG_RUNTIME_DIR:-$STATE_DIR}/spark-shell.lang
    { [ -n "${XDG_RUNTIME_DIR:-}" ] || mkdir_private "$STATE_DIR"; } && write_whole "$_lgk" printf '%s\n' "$LANG_NOW" || :
    LANG_SEEN=$LANG_NOW; bar_redraw
    winpad_again   # the pad takes its words when it starts (#261, red): started again, as a new look starts it
    ! desktop_wanted || { theme_load; mousepad_entry; mousepad_settings on; } >/dev/null 2>&1 || :   # mousepad speaks it from its next start, its spelling too
    echo "language $2"
}
lang_ask() {   # -> a sentence for a model's brief when the person reads another language, nothing in English
    case $LANG_NOW in
        en) ;;
        es) printf ' The person reads Spanish: write every sentence of your answer for them in Spanish.' ;;
        pt_BR) printf ' The person reads Brazilian Portuguese: write every sentence of your answer for them in Brazilian Portuguese.' ;;
        *) printf ' The person reads %s (an ISO 639 code): write every sentence of your answer for them in it.' "$LANG_NOW" ;;
    esac
}

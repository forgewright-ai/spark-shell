# shellcheck extended-analysis=false
# --- lang: the person's words, from lang/CODE.po (English is the key: a message with no entry says itself)
# reads: REPO STATE_DIR
# sets: LANG_DIR LANG_FN LANG_NOW
# The language is, in order: SPARK_LANG (a process's own word, as the suite sets it), LANG_UI in the config (en, es or
# auto), then the first of LC_ALL, LC_MESSAGES, LANGUAGE and LANG that names a language with a catalog. No system locale
# needs to exist: the catalog is read here, never through gettext.
LANG_DIR=$REPO/lang
LANG_FN=''    # the generated catalog file; empty in English
LANG_NOW=en
lang_have() { [ -f "$LANG_DIR/$1.po" ]; }   # lang_have CODE -- a catalog for CODE is shipped
lang_codes() {   # -> the codes with a catalog, one a line
    for _lc in "$LANG_DIR"/*.po; do [ -f "$_lc" ] || continue; _lc=${_lc##*/}; printf '%s\n' "${_lc%.po}"; done
}
lang_from() {   # lang_from LOCALE -> the code of the catalog a locale names (es_MX.UTF-8, es, es:en), else en
    for _lw in $(printf '%s' "$1" | tr ':' ' '); do
        _lw=${_lw%%.*}; _lw=${_lw%%@*}; _lw=${_lw%%_*}
        case $_lw in C|POSIX|'') continue ;; esac
        if lang_have "$_lw"; then printf '%s\n' "$_lw"; return 0; fi
        case $_lw in en) printf 'en\n'; return 0 ;; esac
    done
    printf 'en\n'
}
lang_resolve() {   # lang_resolve -> the code in use now
    _lr=${SPARK_LANG:-}
    if [ -z "$_lr" ]; then   # the config's word, read as text: this runs before the config is loaded
        _lr=$(awk -F= '$1 == "LANG_UI" { v = substr($0, index($0, "=") + 1) } END { print v }' "$CONFIG" 2>/dev/null) || _lr=''
        case $_lr in [a-z][a-z]) ;; *) _lr='' ;; esac
    fi
    if [ -n "$_lr" ]; then if lang_have "$_lr"; then printf '%s\n' "$_lr"; else printf 'en\n'; fi; return 0; fi
    lang_from "${LC_ALL:-${LC_MESSAGES:-${LANGUAGE:-${LANG:-}}}}"
}
lang_build() {   # lang_build CODE -> the generated catalog of CODE.po, in the state folder (made again when the .po is newer)
    _lb=$STATE_DIR/lang/$1.sh
    if [ ! -f "$_lb" ] || [ "$LANG_DIR/$1.po" -nt "$_lb" ]; then
        mkdir_private "$STATE_DIR/lang"
        if awk -f "$LANG_DIR/po2sh.awk" "$LANG_DIR/$1.po" > "$_lb.$$"; then mv "$_lb.$$" "$_lb"; else rm -f "$_lb.$$"; return 1; fi
    fi
    printf '%s\n' "$_lb"
}
lang_init() {   # lang_init -- pick the language and load its words; SPARK_UI_LANG and SPARK_LANG_DIR tell the programs it starts
    LANG_NOW=$(lang_resolve); LANG_FN=''
    if [ "$LANG_NOW" != en ] && _lf=$(lang_build "$LANG_NOW"); then
        # shellcheck source=/dev/null   # generated from lang/CODE.po
        . "$_lf"; LANG_FN=$_lf
    else LANG_NOW=en; fi
    SPARK_UI_LANG=$LANG_NOW; SPARK_LANG_DIR=$LANG_DIR
    export SPARK_UI_LANG SPARK_LANG_DIR
}
# shellcheck disable=SC2059   # the message is the format: the catalog check holds its placeholders
t() {   # t MESSAGE [ARGS] -> the message in the person's language; with ARGS, MESSAGE is a printf format
    _lt=$1; shift
    if [ -n "$LANG_FN" ]; then _tr "$_lt" || :; fi
    if [ $# -eq 0 ]; then printf '%s' "$_lt"; else printf "$_lt" "$@"; fi
}
# shellcheck disable=SC2059
tn() {   # tn N ONE MANY [ARGS] -> ONE or MANY as the language counts N, N its first %s, then ARGS
    _ln=$1; _lo=$2; _lm=$3; shift 3
    if [ -n "$LANG_FN" ] && _trn "$_lo"; then _lplural "$_ln"; eval "_lt=\$_lp$_lpi"
    elif [ "$_ln" = 1 ]; then _lt=$_lo; else _lt=$_lm; fi
    printf "$_lt" "$_ln" "$@"
}
lang_date() {   # lang_date FORMAT [DATE ARGS] -> date's words in the language: FORMAT is itself a message, its day and month names too
    _ldf=$(t "$1"); shift
    _ldo=$(LC_ALL=C date "$@" "+$_ldf") || return 1
    [ -n "$LANG_FN" ] || { printf '%s\n' "$_ldo"; return 0; }
    _ldr=''
    for _ldw in $_ldo; do _lt=$_ldw; _tr "$_ldw" || :; _ldr="${_ldr:+$_ldr }$_lt"; done
    printf '%s\n' "$_ldr"
}
lang_name() {   # lang_name CODE -> the language's own name, lowercase (the bytes of n with a tilde, kept out of the source)
    case $1 in en) echo english ;; es) printf 'espa\303\261ol\n' ;; *) echo "$1" ;; esac
}
lang_rows() {   # the language page: one row a language, the one in use marked, then follow the system
    for _lc in en $(lang_codes | grep -vx en); do
        if [ "$_lc" = "$LANG_NOW" ] && [ "${LANG_UI:-auto}" != auto ]; then _lm=$PANEL_DOT; else _lm=-; fi
        printf '%s\t%s\tuse %s\n' "$_lm" "$(lang_name "$_lc")" "$_lc"
    done
    if [ "${LANG_UI:-auto}" = auto ]; then _lm=$PANEL_DOT; else _lm=-; fi
    printf '%s\t%s\tuse auto\n' "$_lm" "$(t 'follow the system')"
    printf -- '-\t%s\tshow\n' "$(t 'dates, numbers and sizes follow the language')"
}
lang_setting() {   # lang_setting use CODE -- keep the language in the config; windows opened after it speak it
    case $1 in use) ;; *) echo "language takes use"; return 1 ;; esac
    case $2 in auto|en) ;; *) lang_have "$2" || { echo "no language $2: auto, en or $(lang_codes | grep -vx en | paste -sd ' ' -)"; return 1; } ;; esac
    if [ "$MODE" = dry ]; then echo "would set language $2"; return 0; fi
    config_set LANG_UI "$2" >/dev/null || return 1
    LANG_UI=$2; export LANG_UI; lang_init
    echo "language $2"
}

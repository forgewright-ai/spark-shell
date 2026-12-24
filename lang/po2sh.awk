# po2sh.awk -- a gettext .po file as shell: _tr (message -> _lgt), _trn (message -> _lgp0, _lgp1, ...) and _lplural (N -> _lgpi)
# Reads the .po subset spark-shell writes: msgid, msgid_plural, msgstr, msgstr[N], quoted lines that continue, and the
# escapes \\ \" \n \t; a msgctxt makes the key CONTEXT|MESSAGE, as every reader keys it. A comment line (#) is skipped; a blank line ends an entry. No gettext tool is needed.
# Every message goes out single-quoted, and the plural rule is never copied: the header must name one of the rules the
# readers know (n != 1, n > 1, 0), and the shell for it is written here. Any other rule fails the generation.
function unq(s,   o, i, c, d) {
    s = substr(s, 2, length(s) - 2); o = ""
    for (i = 1; i <= length(s); i++) {
        c = substr(s, i, 1)
        if (c == "\\") { i++; d = substr(s, i, 1); o = o (d == "n" ? "\n" : d == "t" ? "\t" : d) } else o = o c
    }
    return o
}
function sq(s,   o, i, c) {   # a quote is closed, escaped and opened again; no other character means anything inside '...'
    o = ""
    for (i = 1; i <= length(s); i++) { c = substr(s, i, 1); o = o (c == "'" ? "'\\''" : c) }
    return "'" o "'"
}
function flush(   n, i, k, ok, hl, line) {
    if (started && hasctx) id = ctx "|" id
    if (started) {
        if (id == "" && !hasctx) {   # the header
            n = split(str[0], hl, "\n")
            for (i = 1; i <= n; i++) if (hl[i] ~ /^Plural-Forms:/ && (k = index(hl[i], "plural="))) {
                rule = substr(hl[i], k + 7); sub(/;.*/, "", rule); gsub(/[ \t]/, "", rule); seen = 1
                if (rule ~ /^\(.*\)$/) rule = substr(rule, 2, length(rule) - 2)
            }
        } else if (hasplural) {
            ok = 1; for (k = 0; k <= maxn; k++) if (str[k] == "") ok = 0
            if (ok) { line = "        " sq(id) ") "; for (k = 0; k <= maxn; k++) line = line "_lgp" k "=" sq(str[k]) "; "; pbuf = pbuf line ";;\n" }
        } else if (str[0] != "") sbuf = sbuf "        " sq(id) ") _lgt=" sq(str[0]) " ;;\n"
    }
    id = ""; ctx = ""; hasctx = 0; hasplural = 0; started = 0; maxn = 0
    for (k in str) delete str[k]
}
/^#/ { next }
/^[ \t]*$/ { flush(); next }
/^msgid_plural / { cur = "plural"; hasplural = 1; next }
/^msgctxt / { flush(); ctx = unq(substr($0, 9)); hasctx = 1; cur = "ctx"; next }   # a context: the message's key is CONTEXT|MESSAGE
/^msgid / { if (!hasctx) flush(); started = 1; cur = "id"; id = unq(substr($0, 7)); next }
/^msgstr\[[0-9]+\] / { cur = "str"; idx = $0; sub(/^msgstr\[/, "", idx); sub(/\].*/, "", idx); idx += 0; if (idx > maxn) maxn = idx; v = $0; sub(/^msgstr\[[0-9]+\] /, "", v); str[idx] = unq(v); next }
/^msgstr / { cur = "str"; idx = 0; str[0] = unq(substr($0, 8)); next }
/^"/ { v = unq($0); if (cur == "ctx") ctx = ctx v; else if (cur == "id") id = id v; else if (cur == "str") str[idx] = str[idx] v; next }
END {
    flush()
    if (!seen) rule = "n!=1"
    if (rule == "n!=1") pl = "case $1 in 1) _lgpi=0 ;; *) _lgpi=1 ;; esac"
    else if (rule == "n>1") pl = "case $1 in 0|1|-*) _lgpi=0 ;; *) _lgpi=1 ;; esac"
    else if (rule == "0") pl = "_lgpi=0"
    else { print "po2sh: " FILENAME ": the plural rule is not n != 1, n > 1 or 0" > "/dev/stderr"; exit 1 }
    print "_tr() {\n    case $1 in"
    printf "%s", sbuf
    print "        *) return 1 ;;\n    esac\n}"
    print "_trn() {\n    case $1 in"
    printf "%s", pbuf
    print "        *) return 1 ;;\n    esac\n}"
    print "_lplural() { " pl "; }"
}

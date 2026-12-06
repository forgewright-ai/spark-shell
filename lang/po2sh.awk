# po2sh.awk -- a gettext .po file as shell: _tr (message -> _lgt), _trn (message -> _lgp0, _lgp1, ...) and _lplural (N -> _lgpi)
# Reads the .po subset spark-shell writes: msgid, msgid_plural, msgstr, msgstr[N], quoted lines that continue, and the
# escapes \\ \" \n \t. A comment line (#) is skipped; a blank line ends an entry. No gettext tool is needed.
function unq(s,   o, i, c, d) {
    s = substr(s, 2, length(s) - 2); o = ""
    for (i = 1; i <= length(s); i++) {
        c = substr(s, i, 1)
        if (c == "\\") { i++; d = substr(s, i, 1); o = o (d == "n" ? "\n" : d == "t" ? "\t" : d) } else o = o c
    }
    return o
}
function sq(s) { gsub(/'/, "'\\''", s); return "'" s "'" }
function flush(   n, i, k, ok, hl, line) {
    if (started) {
        if (id == "") {   # the header
            n = split(str[0], hl, "\n")
            for (i = 1; i <= n; i++) if (hl[i] ~ /^Plural-Forms:/) { rule = hl[i]; sub(/.*plural=/, "", rule); sub(/;.*/, "", rule) }
        } else if (hasplural) {
            ok = 1; for (k = 0; k <= maxn; k++) if (str[k] == "") ok = 0
            if (ok) { line = "        " sq(id) ") "; for (k = 0; k <= maxn; k++) line = line "_lgp" k "=" sq(str[k]) "; "; pbuf = pbuf line ";;\n" }
        } else if (str[0] != "") sbuf = sbuf "        " sq(id) ") _lgt=" sq(str[0]) " ;;\n"
    }
    id = ""; hasplural = 0; started = 0; maxn = 0
    for (k in str) delete str[k]
}
/^#/ { next }
/^[ \t]*$/ { flush(); next }
/^msgid_plural / { cur = "plural"; hasplural = 1; next }
/^msgid / { flush(); started = 1; cur = "id"; id = unq(substr($0, 7)); next }
/^msgstr\[[0-9]+\] / { cur = "str"; idx = $0; sub(/^msgstr\[/, "", idx); sub(/\].*/, "", idx); idx += 0; if (idx > maxn) maxn = idx; v = $0; sub(/^msgstr\[[0-9]+\] /, "", v); str[idx] = unq(v); next }
/^msgstr / { cur = "str"; idx = 0; str[0] = unq(substr($0, 8)); next }
/^"/ { v = unq($0); if (cur == "id") id = id v; else if (cur == "str") str[idx] = str[idx] v; next }
END {
    flush()
    if (rule == "") rule = "n != 1"
    gsub(/n/, "$1", rule)
    print "_tr() {\n    case $1 in"
    printf "%s", sbuf
    print "        *) return 1 ;;\n    esac\n}"
    print "_trn() {\n    case $1 in"
    printf "%s", pbuf
    print "        *) return 1 ;;\n    esac\n}"
    print "_lplural() { _lgpi=$(( " rule " )); }"
}

# po2json.awk -- a gettext .po file as one JSON object, message -> translation (plural entries left out): jq programs read it as $T
# The same .po subset as po2sh.awk, a msgctxt keyed CONTEXT|MESSAGE. A message with no translation is left out.
function unq(s,   o, i, c, d) {
    s = substr(s, 2, length(s) - 2); o = ""
    for (i = 1; i <= length(s); i++) {
        c = substr(s, i, 1)
        if (c == "\\") { i++; d = substr(s, i, 1); o = o (d == "n" ? "\n" : d == "t" ? "\t" : d) } else o = o c
    }
    return o
}
BEGIN { for (i = 1; i < 32; i++) esc[sprintf("%c", i)] = sprintf("\\u%04x", i); esc["\\"] = "\\\\"; esc["\""] = "\\\"" }
function js(s,   o, i, c) {   # a JSON string: a backslash, a quote and every control character escaped, one character at a time
    o = ""
    for (i = 1; i <= length(s); i++) { c = substr(s, i, 1); o = o ((c in esc) ? esc[c] : c) }
    return "\"" o "\""
}
function flush() {
    if (started && hasctx) id = ctx "|" id
    if (started && id != "" && !hasplural && str != "") { out = out (n++ ? "," : "") js(id) ":" js(str) }
    id = ""; ctx = ""; hasctx = 0; str = ""; hasplural = 0; started = 0
}
/^#/ { next }
/^[ \t]*$/ { flush(); next }
/^msgid_plural / { cur = "plural"; hasplural = 1; next }
/^msgctxt / { flush(); ctx = unq(substr($0, 9)); hasctx = 1; cur = "ctx"; next }   # a context: the message's key is CONTEXT|MESSAGE
/^msgid / { if (!hasctx) flush(); started = 1; cur = "id"; id = unq(substr($0, 7)); next }
/^msgstr\[/ { cur = "plural"; next }
/^msgstr / { cur = "str"; str = unq(substr($0, 8)); next }
/^"/ { v = unq($0); if (cur == "ctx") ctx = ctx v; else if (cur == "id") id = id v; else if (cur == "str") str = str v; next }
END { flush(); print "{" out "}" }

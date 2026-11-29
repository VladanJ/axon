#!/usr/bin/env python3
"""Generate examples/md4c_text.axs: the HTML escaper + character-reference decoder, with the full
WHATWG HTML5 entity table extracted from md4c's entity.c. This is a faithful rewrite of the
escaping/entity foundation of md4c (https://github.com/mity/md4c, ~10k lines).

usage: python3 tools/gen_md4c_text.py /path/to/entity.c > examples/md4c_text.axs
"""
import re, sys

LOGIC = '''
// The HTML escaper + character-reference decoder, with the full entity table (generated).
module md4c_text

fn entities() -> List<List<Str>> {
    [
{ENTITIES}
    ]
}

// a persistent string map: a sorted list of [key, value] pairs, binary search (immutable).
fn map_get(m: List<List<Str>>, key: Str) -> Option<Str> { map_get_range(m: m, key: key, lo: 0, hi: m.len()) }

fn map_get_range(m: List<List<Str>>, key: Str, lo: Int, hi: Int) -> Option<Str> {
    if lo >= hi { None }
    else {
        let mid = lo + (hi - lo) / 2
        let k = m[mid][0]
        if k == key { Some(m[mid][1]) }
        else if k < key { map_get_range(m: m, key: key, lo: mid + 1, hi: hi) }
        else { map_get_range(m: m, key: key, lo: lo, hi: mid) }
    }
}

fn hex_digit(c: Int) -> Int {
    if c >= 48 && c <= 57 { c - 48 }
    else if c >= 97 && c <= 102 { c - 97 + 10 }
    else if c >= 65 && c <= 70 { c - 65 + 10 }
    else { -1 }
}

fn dec_val(s: Str, i: Int, acc: Int) -> Int {
    if i < s.len() && s[i] >= '0' && s[i] <= '9' { dec_val(s: s, i: i + 1, acc: acc * 10 + s[i].code() - 48) } else { acc }
}

fn dec_count(s: Str, i: Int) -> Int {
    if i < s.len() && s[i] >= '0' && s[i] <= '9' { 1 + dec_count(s, i + 1) } else { 0 }
}

fn hex_val(s: Str, i: Int, acc: Int) -> Int {
    if i < s.len() && hex_digit(s[i].code()) >= 0 { hex_val(s: s, i: i + 1, acc: acc * 16 + hex_digit(s[i].code())) } else { acc }
}

fn hex_count(s: Str, i: Int) -> Int {
    if i < s.len() && hex_digit(s[i].code()) >= 0 { 1 + hex_count(s, i + 1) } else { 0 }
}

fn find_semi(s: Str, i: Int) -> Int {
    if i >= s.len() { -1 }
    else if s[i] == ';' { i }
    else { find_semi(s, i + 1) }
}

fn num_ref(body: Str, i: Int, is_hex: Bool) -> Option<Str> {
    let n = if is_hex { hex_count(body, i) } else { dec_count(body, i) }
    if n == 0 { None }
    else {
        let cp = if is_hex { hex_val(s: body, i: i, acc: 0) } else { dec_val(s: body, i: i, acc: 0) }
        Some(str_from_code(cp))
    }
}

fn resolve(body: Str) -> Option<Str> {
    if body.len() >= 2 && body[0] == '#' {
        if body[1] == 'x' || body[1] == 'X' { num_ref(body, 2, true) }
        else { num_ref(body, 1, false) }
    } else { map_get(entities(), body) }
}

fn dec(s: Str, i: Int) -> Str {
    if i >= s.len() { "" }
    else if s[i] != '&' { s[i] + dec(s, i + 1) }
    else {
        let semi = find_semi(s, i + 1)
        if semi == -1 { "&" + dec(s, i + 1) }
        else {
            let r = resolve(s.slice(i + 1, semi))
            if r.is_some() { r.unwrap_or("") + dec(s, semi + 1) }
            else { "&" + dec(s, i + 1) }
        }
    }
}

fn decode_entities(s: Str) -> Str { dec(s, 0) }

fn escape_html(s: Str) -> Str {
    if s.len() == 0 { "" }
    else {
        let c = s[0]
        let rest = escape_html(s.slice(1, s.len()))
        if c == '&' { "&amp;" + rest }
        else if c == '<' { "&lt;" + rest }
        else if c == '>' { "&gt;" + rest }
        else if c == '"' { "&quot;" + rest }
        else if c == "'" { "&#x27;" + rest }
        else { c + rest }
    }
}

fn escape_char(c: Str) -> Str {
    if c == '&' { "&amp;" }
    else if c == '<' { "&lt;" }
    else if c == '>' { "&gt;" }
    else if c == '"' { "&quot;" }
    else if c == "'" { "&#x27;" }
    else { c }
}

fn escape_all(s: Str) -> Str {
    if s.len() == 0 { "" }
    else { escape_char(s[0]) + escape_all(s.slice(1, s.len())) }
}

fn is_letter(c: Str) -> Bool { (c >= "a" && c <= "z") || (c >= "A" && c <= "Z") }

fn find_char(s: Str, c: Str, i: Int) -> Int {
    if i >= s.len() { -1 }
    else if s[i] == c { i }
    else { find_char(s, c, i + 1) }
}

fn run_len(s: Str, i: Int, c: Str) -> Int {
    if i < s.len() && s[i] == c { 1 + run_len(s, i + 1, c) } else { 0 }
}

fn find_run(s: Str, i: Int, c: Str, n: Int) -> Int {
    if i >= s.len() { -1 }
    else if s[i] == c && run_len(s: s, i: i, c: c) >= n { i }
    else { find_run(s, i + 1, c, n) }
}

fn find_url_end(s: Str, i: Int, depth: Int) -> Int {
    if i >= s.len() { -1 }
    else if s[i] == '(' { find_url_end(s, i + 1, depth + 1) }
    else if s[i] == ')' && depth == 1 { i }
    else if s[i] == ')' { find_url_end(s, i + 1, depth - 1) }
    else { find_url_end(s, i + 1, depth) }
}

fn has_space(s: Str) -> Bool {
    if s.len() == 0 { false }
    else if s[0] == ' ' || s[0].code() == 10 { true }
    else { has_space(s.slice(1, s.len())) }
}

fn code_span(s: Str, i: Int, refs: List<List<Str>>) -> Str {
    let j = find_char(s: s, c: "`", i: i + 1)
    if j == -1 { "`" + inline_at(s, i + 1, refs) }
    else { "<code>" + escape_all(s.slice(i + 1, j)) + "</code>" + inline_at(s, j + 1, refs) }
}

fn is_html_start(s: Str, i: Int) -> Bool {
    i + 1 < s.len() && (is_letter(s[i + 1]) || s[i + 1] == "/" || s[i + 1] == "!" || s[i + 1] == "?")
}

fn raw_html(s: Str, i: Int, refs: List<List<Str>>) -> Str {
    let j = find_char(s: s, c: ">", i: i + 1)
    if j == -1 { escape_char('<') + inline_at(s, i + 1, refs) }
    else { s.slice(i, j + 1) + inline_at(s, j + 1, refs) }
}

fn link(s: Str, i: Int, refs: List<List<Str>>) -> Str {
    let close = find_char(s: s, c: "]", i: i + 1)
    if close == -1 { escape_char('[') + inline_at(s, i + 1, refs) }
    else if close + 1 < s.len() && s[close + 1] == "(" {
        let url_end = find_url_end(s: s, i: close + 3, depth: 1)
        if url_end == -1 || has_space(s.slice(close + 2, url_end)) { escape_char('[') + inline_at(s, i + 1, refs) }
        else {
            let text = s.slice(i + 1, close)
            let url = s.slice(close + 2, url_end)
            "<a href=\\"" + escape_url(url) + "\\\">" + inline(text, refs) + "</a>" + inline_at(s, url_end + 1, refs)
        }
    }
    else if close + 1 < s.len() && s[close + 1] == "[" {
        let label_end = find_char(s: s, c: "]", i: close + 2)
        if label_end == -1 { escape_char('[') + inline_at(s, i + 1, refs) }
        else {
            let text = s.slice(i + 1, close)
            let label_raw = s.slice(close + 2, label_end)
            let label = if label_raw == "" { text } else { label_raw }
            let url = ref_url(refs, label)
            if url == "" { escape_char('[') + inline_at(s, i + 1, refs) }
            else { "<a href=\\"" + escape_url(url) + "\\\">" + inline(text, refs) + "</a>" + inline_at(s, label_end + 1, refs) }
        }
    }
    else { escape_char('[') + inline_at(s, i + 1, refs) }
}

fn is_alnum(c: Str) -> Bool {
    (c >= "a" && c <= "z") || (c >= "A" && c <= "Z") || (c >= "0" && c <= "9")
}

fn is_punct(c: Str) -> Bool {
    let cp = c.code()
    (cp >= 33 && cp <= 47) || (cp >= 58 && cp <= 64) || (cp >= 91 && cp <= 96) || (cp >= 123 && cp <= 126)
}

fn hex_char(n: Int) -> Str { "0123456789ABCDEF"[n] }

fn percent_encode(c: Str) -> Str {
    let cp = c.code()
    "%" + hex_char(shr(cp, 4)) + hex_char(cp & 15)
}

fn url_safe(c: Str) -> Bool {
    is_alnum(c) || c == '~' || c == '-' || c == '_' || c == '.' || c == '+' || c == '!' || c == '*' ||
    c == '(' || c == ')' || c == ',' || c == '%' || c == '#' || c == '@' || c == '?' || c == '=' ||
    c == ';' || c == ':' || c == '/' || c == '$'
}

fn escape_url(s: Str) -> Str {
    if s.len() == 0 { "" }
    else {
        let c = s[0]
        let rest = escape_url(s.slice(1, s.len()))
        if c == '&' { "&amp;" + rest }
        else if url_safe(c) { c + rest }
        else { percent_encode(c) + rest }
    }
}

fn em_tag(n: Int) -> Str { if n == 1 { "em" } else { "strong" } }

fn emphasis(s: Str, i: Int, refs: List<List<Str>>) -> Str {
    let c = s[i]
    let run = run_len(s: s, i: i, c: c)
    if run >= 3 {
        let j = find_run(s: s, i: i + 3, c: c, n: 3)
        if j == -1 {
            let j2 = find_run(s: s, i: i + 2, c: c, n: 2)
            if j2 == -1 { escape_char(c) + inline_at(s, i + 1, refs) }
            else { "<strong>" + inline(s.slice(i + 2, j2), refs) + "</strong>" + inline_at(s, j2 + 2, refs) }
        }
        else { "<em><strong>" + inline(s.slice(i + 3, j), refs) + "</strong></em>" + inline_at(s, j + 3, refs) }
    }
    else {
        let n = if run >= 2 { 2 } else { 1 }
        let j = find_run(s: s, i: i + n, c: c, n: n)
        if j == -1 { escape_char(c) + inline_at(s, i + 1, refs) }
        else if c == '_' && i > 0 && is_alnum(s[i - 1]) && j + n < s.len() && is_alnum(s[j + n]) { escape_char(c) + inline_at(s, i + 1, refs) }
        else { "<" + em_tag(n) + ">" + inline(s.slice(i + n, j), refs) + "</" + em_tag(n) + ">" + inline_at(s, j + n, refs) }
    }
}

fn entity_at(s: Str, i: Int, refs: List<List<Str>>) -> Str {
    let semi = find_semi(s, i + 1)
    if semi == -1 { "&amp;" + inline_at(s, i + 1, refs) }
    else {
        let r = resolve(s.slice(i + 1, semi))
        if r.is_some() { escape_all(r.unwrap_or("")) + inline_at(s, semi + 1, refs) }
        else { "&amp;" + inline_at(s, i + 1, refs) }
    }
}

fn contains_at(s: Str) -> Bool {
    if s.len() == 0 { false }
    else if s[0] == '@' { true }
    else { contains_at(s.slice(1, s.len())) }
}

fn autolinkable(content: Str) -> Bool {
    if content.len() == 0 { false }
    else if content[0] == ' ' { false }
    else if content[0] == '@' || content[0] == ':' { true }
    else { autolinkable(content.slice(1, content.len())) }
}

fn is_autolink(s: Str, i: Int) -> Bool {
    let gt = find_char(s: s, c: ">", i: i + 1)
    if gt == -1 { false } else { autolinkable(s.slice(i + 1, gt)) }
}

fn autolink(s: Str, i: Int, refs: List<List<Str>>) -> Str {
    let gt = find_char(s: s, c: ">", i: i + 1)
    let content = s.slice(i + 1, gt)
    let href = if contains_at(content) { "mailto:" + content } else { content }
    "<a href=\\"" + escape_url(href) + "\\\">" + escape_all(content) + "</a>" + inline_at(s, gt + 1, refs)
}

fn image(s: Str, i: Int, refs: List<List<Str>>) -> Str {
    let close = find_char(s: s, c: "]", i: i + 2)
    if close == -1 || close + 1 >= s.len() || s[close + 1] != "(" { "!" + inline_at(s, i + 1, refs) }
    else {
        let url_end = find_url_end(s: s, i: close + 3, depth: 1)
        if url_end == -1 || has_space(s.slice(close + 2, url_end)) { "!" + inline_at(s, i + 1, refs) }
        else {
            let alt = s.slice(i + 2, close)
            let url = s.slice(close + 2, url_end)
            "<img src=\\"" + escape_url(url) + "\\\" alt=\\"" + escape_all(alt) + "\\\">" + inline_at(s, url_end + 1, refs)
        }
    }
}

fn inline_at(s: Str, i: Int, refs: List<List<Str>>) -> Str {
    if i >= s.len() { "" }
    else {
        let c = s[i]
        if c.code() == 92 && i + 1 < s.len() && s[i + 1].code() == 10 { "<br>\\n" + inline_at(s, i + 2, refs) }
        else if c.code() == 92 && i + 1 < s.len() && is_punct(s[i + 1]) { escape_char(s[i + 1]) + inline_at(s, i + 2, refs) }
        else if c == '`' { code_span(s, i, refs) }
        else if c == '!' && i + 1 < s.len() && s[i + 1] == '[' { image(s, i, refs) }
        else if c == '<' && is_autolink(s, i) { autolink(s, i, refs) }
        else if c == '<' && is_html_start(s, i) { raw_html(s, i, refs) }
        else if c == '[' { link(s, i, refs) }
        else if c == '*' || c == '_' { emphasis(s, i, refs) }
        else if c == '&' { entity_at(s, i, refs) }
        else { escape_char(c) + inline_at(s, i + 1, refs) }
    }
}

fn inline(s: Str, refs: List<List<Str>>) -> Str { inline_at(s, 0, refs) }

// --- block parser (paragraphs, ATX headings, thematic breaks, single-line block quotes)

fn hash_count(line: Str) -> Int {
    if line.len() == 0 || line[0] != '#' { 0 } else { 1 + hash_count(line.slice(1, line.len())) }
}

fn heading_level(line: Str) -> Option<Int> {
    let k = hash_count(line)
    if k == 0 || k > 6 { None }
    else if k == line.len() || line[k] == ' ' { Some(k) }
    else { None }
}

fn heading_text(line: Str) -> Str {
    let k = hash_count(line)
    if k < line.len() { line.slice(k + 1, line.len()).trim() } else { "" }
}

fn is_hr(line: Str) -> Bool {
    let t = line.trim()
    if t.len() < 3 { false }
    else if t[0] != '-' && t[0] != '*' && t[0] != '_' { false }
    else { same_char(s: t, c: t[0]) }
}

fn same_char(s: Str, c: Str) -> Bool {
    if s.len() == 0 { true }
    else if s[0] != c { false }
    else { same_char(s: s.slice(1, s.len()), c: c) }
}

fn is_block_start(line: Str) -> Bool {
    heading_level(line).is_some() || is_hr(line) || line.starts_with(">")
}

fn para_end(lines: List<Str>, i: Int) -> Int {
    if i >= lines.len() || lines[i] == "" || is_block_start(lines[i]) { i }
    else { para_end(lines, i + 1) }
}

fn para_text(lines: List<Str>, i: Int, end: Int) -> Str {
    if i >= end { "" }
    else if i == end - 1 { lines[i] }
    else { lines[i] + "\\n" + para_text(lines: lines, i: i + 1, end: end) }
}

fn strip_trailing(line: Str) -> Str {
    if line.len() > 0 && line[line.len() - 1] == ' ' { strip_trailing(line.slice(0, line.len() - 1)) } else { line }
}

fn strip_leading(line: Str) -> Str {
    if line.len() > 0 && (line[0] == ' ' || line[0].code() == 9) { strip_leading(line.slice(1, line.len())) } else { line }
}

fn hard_break(line: Str) -> Str {
    if line.len() >= 2 && line[line.len() - 1] == ' ' && line[line.len() - 2] == ' ' { "<br>" } else { "" }
}

fn para_html(lines: List<Str>, i: Int, end: Int) -> Str {
    if i >= end { "" }
    else {
        let l = strip_trailing(strip_leading(lines[i]))
        if i == end - 1 { l }
        else { l + hard_break(lines[i]) + "\\n" + para_html(lines: lines, i: i + 1, end: end) }
    }
}

fn fence_len(s: Str, c: Str) -> Int {
    if s.len() == 0 || s[0] != c { 0 } else { 1 + fence_len(s.slice(1, s.len()), c) }
}

fn fence_char(line: Str) -> Str {
    let t = line.trim()
    if t.len() >= 3 && (t[0] == '`' || t[0] == '~') && fence_len(s: t, c: t[0]) >= 3 { t[0] } else { "" }
}

fn fence_close(lines: List<Str>, i: Int, c: Str) -> Int {
    if i >= lines.len() { i }
    else if fence_char(lines[i]) == c { i }
    else { fence_close(lines, i + 1, c) }
}

fn fenced_block(lines: List<Str>, i: Int, refs: List<List<Str>>) -> Str {
    let c = fence_char(lines[i])
    let close = fence_close(lines, i + 1, c)
    let content = para_text(lines: lines, i: i + 1, end: close) + "\\n"
    let rest = if close < lines.len() { close + 1 } else { close }
    "<pre><code>" + content + "</code></pre>\\n" + blocks(lines, rest, refs)
}

fn setext_level(line: Str) -> Str {
    let t = line.trim()
    if t.len() == 0 { "" }
    else if t[0] == '=' && same_char(s: t, c: "=") { "h1" }
    else if t[0] == '-' && same_char(s: t, c: "-") { "h2" }
    else { "" }
}

fn quote_count(lines: List<Str>, i: Int) -> Int {
    if i < lines.len() && lines[i].starts_with(">") { 1 + quote_count(lines, i + 1) } else { 0 }
}

fn strip_quote(line: Str) -> Str {
    if line.len() > 1 && line[1] == ' ' { line.slice(2, line.len()) } else { line.slice(1, line.len()) }
}

fn quote_para_end(lines: List<Str>, i: Int, end: Int) -> Int {
    if i >= end || strip_quote(lines[i]) == "" { i }
    else { quote_para_end(lines, i + 1, end) }
}

fn quote_para_text(lines: List<Str>, i: Int, e: Int) -> Str {
    if i >= e { "" }
    else if i == e - 1 { strip_quote(lines[i]) }
    else { strip_quote(lines[i]) + "\\n" + quote_para_text(lines, i + 1, e) }
}

fn quote_blocks(lines: List<Str>, i: Int, end: Int, refs: List<List<Str>>) -> Str {
    if i >= end { "" }
    else if strip_quote(lines[i]) == "" { quote_blocks(lines, i + 1, end, refs) }
    else {
        let e = quote_para_end(lines, i, end)
        "<p>" + inline(quote_para_text(lines, i, e), refs) + "</p>\\n" + quote_blocks(lines, e, end, refs)
    }
}

fn list_level(line: Str) -> Int {
    if line.len() > 0 && line[0] == ' ' { 1 + list_level(line.slice(1, line.len())) } else { 0 }
}

fn is_ul_item(line: Str) -> Bool {
    let t = strip_leading(line)
    t.len() >= 2 && (t[0] == '-' || t[0] == '*' || t[0] == '+') && t[1] == ' '
}

fn is_ol_item(line: Str) -> Bool {
    let t = strip_leading(line)
    t.len() >= 3 && t[0] >= '1' && t[0] <= '9' && t[1] == '.'
}

fn item_kind(line: Str) -> Str { if is_ul_item(line) { "ul" } else { "ol" } }

fn item_text(line: Str) -> Str {
    let t = strip_leading(line)
    if is_ul_item(t) { t.slice(2, t.len()) }
    else {
        let dot = find_char(s: t, c: ".", i: 1)
        if dot + 1 >= t.len() { "" }
        else if t[dot + 1] == ' ' { t.slice(dot + 2, t.len()) }
        else { t.slice(dot + 1, t.len()) }
    }
}

fn skip_sub(lines: List<Str>, i: Int, parent_indent: Int) -> Int {
    if i >= lines.len() || list_level(lines[i]) <= parent_indent { i }
    else { skip_sub(lines, i + 1, parent_indent) }
}

fn nested_list(lines: List<Str>, i: Int, parent_indent: Int, refs: List<List<Str>>) -> Str {
    if i >= lines.len() { "" }
    else if list_level(lines[i]) > parent_indent && (is_ul_item(lines[i]) || is_ol_item(lines[i])) {
        let sub_indent = list_level(lines[i])
        let sub_kind = item_kind(lines[i])
        "<" + sub_kind + ">\\n" + list_items(lines: lines, i: i, kind: sub_kind, indent: sub_indent, refs: refs) + "</" + sub_kind + ">\\n"
    }
    else { "" }
}

fn list_items(lines: List<Str>, i: Int, kind: Str, indent: Int, refs: List<List<Str>>) -> Str {
    if i >= lines.len() { "" }
    else if item_kind(lines[i]) == kind && list_level(lines[i]) == indent {
        let sub = nested_list(lines: lines, i: i + 1, parent_indent: indent, refs: refs)
        "<li>" + inline(item_text(lines[i]), refs) + sub + "</li>\\n" + list_items(lines, skip_sub(lines: lines, i: i + 1, parent_indent: indent), kind, indent, refs)
    }
    else { "" }
}

fn list_end(lines: List<Str>, i: Int, kind: Str, indent: Int) -> Int {
    if i >= lines.len() { i }
    else if item_kind(lines[i]) == kind && list_level(lines[i]) == indent { list_end(lines, skip_sub(lines: lines, i: i + 1, parent_indent: indent), kind, indent) }
    else { i }
}

fn blocks(lines: List<Str>, i: Int, refs: List<List<Str>>) -> Str {
    if i >= lines.len() { "" }
    else if lines[i] == "" || is_ref_def(lines[i]) { blocks(lines, i + 1, refs) }
    else if heading_level(lines[i]).is_some() {
        let h = heading_level(lines[i]).unwrap_or(0)
        "<h" + to_str(h) + ">" + inline(heading_text(lines[i]), refs) + "</h" + to_str(h) + ">\\n" + blocks(lines, i + 1, refs)
    }
    else if is_hr(lines[i]) { "<hr>\\n" + blocks(lines, i + 1, refs) }
    else if fence_char(lines[i]) != "" { fenced_block(lines, i, refs) }
    else if lines[i].starts_with(">") {
        let n = quote_count(lines, i)
        "<blockquote>\\n" + quote_blocks(lines: lines, i: i, end: i + n, refs: refs) + "</blockquote>\\n" + blocks(lines, i + n, refs)
    }
    else if is_ul_item(lines[i]) || is_ol_item(lines[i]) {
        let tag = item_kind(lines[i])
        let ind = list_level(lines[i])
        "<" + tag + ">\\n" + list_items(lines: lines, i: i, kind: tag, indent: ind, refs: refs) + "</" + tag + ">\\n" + blocks(lines, list_end(lines: lines, i: i, kind: tag, indent: ind), refs)
    }
    else if i + 1 < lines.len() && setext_level(lines[i + 1]) != "" {
        "<" + setext_level(lines[i + 1]) + ">" + inline(lines[i], refs) + "</" + setext_level(lines[i + 1]) + ">\\n" + blocks(lines, i + 2, refs)
    }
    else {
        let end = para_end(lines, i)
        "<p>" + inline(para_html(lines, i, end), refs) + "</p>\\n" + blocks(lines, end, refs)
    }
}

fn ref_pair(line: Str) -> List<Str> {
    let t = strip_leading(line)
    if t.len() >= 3 && t[0] == '[' {
        let close = find_char(s: t, c: "]", i: 1)
        if close == -1 || close + 1 >= t.len() || t[close + 1] != ':' { ["", ""] }
        else { [t.slice(1, close), strip_leading(t.slice(close + 2, t.len()))] }
    }
    else { ["", ""] }
}

fn is_ref_def(line: Str) -> Bool { ref_pair(line)[0] != "" }

fn collect_refs(lines: List<Str>, i: Int) -> List<List<Str>> {
    if i >= lines.len() { [] }
    else {
        let p = ref_pair(lines[i])
        if p[0] != "" { push(collect_refs(lines, i + 1), p) } else { collect_refs(lines, i + 1) }
    }
}

fn ref_url(refs: List<List<Str>>, label: Str) -> Str {
    if refs.len() == 0 { "" }
    else if refs[0][0] == label { refs[0][1] }
    else { ref_url(refs.slice(1, refs.len()), label) }
}

fn md_to_html(s: Str) -> Str {
    let lines = s.split("\\n")
    blocks(lines, 0, collect_refs(lines, 0))
}

test map_get: map_get([["a", "1"], ["b", "2"]], "b") == Some("2")
test map_miss: map_get([["a", "1"], ["b", "2"]], "z") == None
test heading: md_to_html("# Hi") == "<h1>Hi</h1>\\n"
test hr: md_to_html("---") == "<hr>\\n"
test para: md_to_html("hello") == "<p>hello</p>\\n"
test quote: md_to_html("> q") == "<blockquote>\\n<p>q</p>\\n</blockquote>\\n"
test two_paras: md_to_html("a\\n\\nb") == "<p>a</p>\\n<p>b</p>\\n"
test inline_esc: md_to_html("x &amp; <y>") == "<p>x &amp; <y></p>\\n"
test fenced: md_to_html("```\\ncode\\n```") == "<pre><code>code\\n</code></pre>\\n"
test setext: md_to_html("head\\n===") == "<h1>head</h1>\\n"
test list_ul: md_to_html("- a\\n- b") == "<ul>\\n<li>a</li>\\n<li>b</li>\\n</ul>\\n"
test list_ol: md_to_html("1. a\\n2. b") == "<ol>\\n<li>a</li>\\n<li>b</li>\\n</ol>\\n"
test em: md_to_html("*em*") == "<p><em>em</em></p>\\n"
test strong: md_to_html("**s**") == "<p><strong>s</strong></p>\\n"
test code_span: md_to_html("`c`") == "<p><code>c</code></p>\\n"
test multi_quote: md_to_html("> x\\n>\\n> y") == "<blockquote>\\n<p>x</p>\\n<p>y</p>\\n</blockquote>\\n"
test hard_break: md_to_html("a  \\nb") == "<p>a<br>\\nb</p>\\n"
test nested_list: md_to_html("- a\\n  - b") == "<ul>\\n<li>a<ul>\\n<li>b</li>\\n</ul>\\n</li>\\n</ul>\\n"
test triple_em: md_to_html("***x***") == "<p><em><strong>x</strong></em></p>\\n"
test ref_link: md_to_html("[l][ref]\\n\\n[ref]: http://x") == "<p><a href=\\"http://x\\">l</a></p>\\n"

test decode_amp: decode_entities("&amp;") == "&"
test decode_lt: decode_entities("&lt;x&gt;") == "<x>"
test decode_num_dec: decode_entities("&#65;") == "A"
test decode_num_hex: decode_entities("&#x41;") == "A"
test decode_unknown: decode_entities("&nope;") == "&nope;"
test decode_no_semi: decode_entities("&amp") == "&amp"
test escape: escape_html("<b>&x</b>") == "&lt;b&gt;&amp;x&lt;/b&gt;"
test escape_quote: escape_html('"') == "&quot;"
test escape_apostrophe: escape_html("'") == "&#x27;"
'''

def extract_entities(path):
    src = open(path, encoding="utf-8", errors="replace").read()

    def esc(s):
        out = []
        for ch in s:
            if ch == "\\": out.append("\\\\")
            elif ch == '"': out.append('\\"')
            elif ch == "\n": out.append("\\n")
            elif ch == "\r": out.append("\\r")
            elif ch == "\t": out.append("\\t")
            else: out.append(ch)
        return "".join(out)

    out = []
    for m in re.finditer(r'\{ "&([A-Za-z0-9]+);", \{ (\d+), (\d+) \} \}', src):
        name, cp1, cp2 = m.group(1), int(m.group(2)), int(m.group(3))
        repl = chr(cp1) + (chr(cp2) if cp2 else "")
        out.append((name, esc(repl)))
    out.sort()  # the map requires sorted keys for binary search
    return out


def main():
    path = sys.argv[1]
    ents = extract_entities(path)
    lines = [f'        ["{n}", "{r}"],' for n, r in ents]
    print(LOGIC.replace("{ENTITIES}", "\n".join(lines)).rstrip() + "\n")


if __name__ == "__main__":
    main()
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
        else { c + rest }
    }
}

fn inline(s: Str) -> Str { escape_html(decode_entities(s)) }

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

fn blocks(lines: List<Str>, i: Int) -> Str {
    if i >= lines.len() { "" }
    else if lines[i] == "" { blocks(lines, i + 1) }
    else if heading_level(lines[i]).is_some() {
        let h = heading_level(lines[i]).unwrap_or(0)
        "<h" + to_str(h) + ">" + inline(heading_text(lines[i])) + "</h" + to_str(h) + ">\\n" + blocks(lines, i + 1)
    }
    else if is_hr(lines[i]) { "<hr>\\n" + blocks(lines, i + 1) }
    else if lines[i].starts_with(">") {
        let content = if lines[i].len() > 1 && lines[i][1] == ' ' { lines[i].slice(2, lines[i].len()) } else { lines[i].slice(1, lines[i].len()) }
        "<blockquote>\\n<p>" + inline(content) + "</p>\\n</blockquote>\\n" + blocks(lines, i + 1)
    }
    else {
        let end = para_end(lines, i)
        "<p>" + inline(para_text(lines, i, end)) + "</p>\\n" + blocks(lines, end)
    }
}

fn md_to_html(s: Str) -> Str { blocks(s.split("\\n"), 0) }

test map_get: map_get([["a", "1"], ["b", "2"]], "b") == Some("2")
test map_miss: map_get([["a", "1"], ["b", "2"]], "z") == None
test heading: md_to_html("# Hi") == "<h1>Hi</h1>\\n"
test hr: md_to_html("---") == "<hr>\\n"
test para: md_to_html("hello") == "<p>hello</p>\\n"
test quote: md_to_html("> q") == "<blockquote>\\n<p>q</p>\\n</blockquote>\\n"
test two_paras: md_to_html("a\\n\\nb") == "<p>a</p>\\n<p>b</p>\\n"
test inline_esc: md_to_html("x &amp; <y>") == "<p>x &amp; &lt;y&gt;</p>\\n"

test decode_amp: decode_entities("&amp;") == "&"
test decode_lt: decode_entities("&lt;x&gt;") == "<x>"
test decode_num_dec: decode_entities("&#65;") == "A"
test decode_num_hex: decode_entities("&#x41;") == "A"
test decode_unknown: decode_entities("&nope;") == "&nope;"
test decode_no_semi: decode_entities("&amp") == "&amp"
test escape: escape_html("<b>&x</b>") == "&lt;b&gt;&amp;x&lt;/b&gt;"
test escape_quote: escape_html('"') == "&quot;"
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
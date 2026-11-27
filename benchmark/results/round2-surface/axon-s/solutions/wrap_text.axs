fn wrap_text(text: Str, width: Int) -> List<Str>
    requires width >= 1
    ensures result.all(|l| l.len() >= 1 && l.len() <= width)
{
    var out: List<Str> = []
    var line = ""
    for w in text.split(" ") {
        if w != "" {
            let wl = w.len()
            if line == "" && wl <= width {
                line = w
            } else if line != "" && line.len() + 1 + wl <= width {
                line = line + " " + w
            } else if wl <= width {
                out.push(line)
                line = w
            } else {
                if line != "" { out.push(line) }
                var p = 0
                while p + width < wl {
                    out.push(w.slice(p, p + width))
                    p += width
                }
                line = w.slice(p, wl)
            }
        }
    }
    if line != "" { out.push(line) }
    out
}

test t1: wrap_text("the quick brown fox", 10) == ["the quick", "brown fox"]
test t2: wrap_text("abcdefgh ij", 3) == ["abc", "def", "gh", "ij"]
test t3: wrap_text("  ", 5) == []
test t4: wrap_text("a b", 1) == ["a", "b"]
test t5: wrap_text("ab abcdef", 3) == ["ab", "abc", "def"]
test t6: wrap_text("ab abcdefg x", 3) == ["ab", "abc", "def", "g x"]
test t7: wrap_text("", 3) == [] && wrap_text("héllo wörld", 5) == ["héllo", "wörld"]

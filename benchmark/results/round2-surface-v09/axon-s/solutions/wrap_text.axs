fn wrap_text(text: Str, width: Int) -> List<Str>
    requires width >= 1
    ensures result.all(|l| l.len() <= width && l.len() >= 1)
    domain width in 1..8
{
    var out: List<Str> = []
    var line = ""
    for w in text.split(" ") {
        if w != "" {
            if line == "" && w.len() <= width {
                line = w
            } else if line != "" && line.len() + 1 + w.len() <= width {
                line = line + " " + w
            } else if w.len() <= width {
                out.push(line)
                line = w
            } else {
                if line != "" { out.push(line) }
                var i = 0
                while i + width < w.len() {
                    out.push(w.slice(i, i + width))
                    i += width
                }
                line = w.slice(i, w.len())
            }
        }
    }
    if line != "" { out.push(line) }
    out
}

test e1: wrap_text("the quick brown fox", 10) == ["the quick", "brown fox"]
test e2: wrap_text("abcdefgh ij", 3) == ["abc", "def", "gh", "ij"]
test e3: wrap_text("  ", 5) == []
test e4: wrap_text("a b", 1) == ["a", "b"]
test e5: wrap_text("ab abcdef", 3) == ["ab", "abc", "def"]
test e6: wrap_text("x abcdefg y", 3) == ["x", "abc", "def", "g y"]
test e7: wrap_text("", 3) == [] && wrap_text("héllo wörld", 5) == ["héllo", "wörld"]

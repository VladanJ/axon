module wrap_text

fn wrap_text(text: Str, width: Int) -> List<Str>
requires width >= 1
ensures result.all(|l| l.len() >= 1 && l.len() <= width)
{
    let words = text.split(" ").filter(|w| w.len() > 0)
    var out: List<Str> = []
    var line = ""
    for w in words {
        let wl = w.len()
        if line.len() == 0 && wl <= width {
            line = w
        } else if line.len() > 0 && line.len() + 1 + wl <= width {
            line = line + " " + w
        } else if wl <= width {
            out = out.push(line)
            line = w
        } else {
            if line.len() > 0 {
                out = out.push(line)
            }
            var start = 0
            while wl - start > width {
                out = out.push(w.slice(start, start + width))
                start = start + width
            }
            line = w.slice(start, wl)
        }
    }
    if line.len() > 0 {
        out = out.push(line)
    }
    out
}

test ex1: wrap_text("the quick brown fox", 10) == ["the quick", "brown fox"]
test ex2: wrap_text("abcdefgh ij", 3) == ["abc", "def", "gh", "ij"]
test ex3: wrap_text("  ", 5) == []
test ex4: wrap_text("a b", 1) == ["a", "b"]
test ex5: wrap_text("", 5) == []
test ex6: wrap_text("abcdef", 3) == ["abc", "def"]
test ex7: wrap_text("ab abcdefg x", 3) == ["ab", "abc", "def", "g x"]

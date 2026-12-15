module solutions

fn wrap_text(text: Str, width: Int) -> List<Str>
    requires width >= 1
    ensures result.all(|line| line.len() <= width)
{
    var words = text.split(" ")
    var lines = []
    var current_line = ""
    for word in words {
        if word == "" {
            continue
        }
        if current_line == "" {
            if word.len() > width {
                var i = 0
                while i < word.len() {
                    if i + width < word.len() {
                        lines.push(word.slice(i, i + width))
                        i += width
                    } else {
                        current_line = word.slice(i, word.len())
                        break
                    }
                }
            } else {
                current_line = word
            }
        } else {
            if current_line.len() + 1 + word.len() <= width {
                current_line = current_line + " " + word
            } else {
                if word.len() > width {
                    lines.push(current_line)
                    var i = 0
                    while i < word.len() {
                        if i + width < word.len() {
                            lines.push(word.slice(i, i + width))
                            i += width
                        } else {
                            current_line = word.slice(i, word.len())
                            break
                        }
                    }
                } else {
                    lines.push(current_line)
                    current_line = word
                }
            }
        }
    }
    if current_line != "" {
        lines.push(current_line)
    }
    lines
}

test wrap_text1: wrap_text("the quick brown fox", 10) == ["the quick", "brown fox"]
test wrap_text2: wrap_text("abcdefgh ij", 3) == ["abc", "def", "gh", "ij"]
test wrap_text3: wrap_text("  ", 5) == []
test wrap_text4: wrap_text("a b", 1) == ["a", "b"]

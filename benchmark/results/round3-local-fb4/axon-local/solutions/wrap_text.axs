module solutions

fn wrap_text(text: Str, width: Int) -> List<Str>
requires width >= 1
{
    let words = text.split(" ")
    var lines: List<Str> = []
    var current_line: Str = ""

    for word in words {
        if current_line.len() == 0 {
            if word.len() <= width {
                current_line = word
            } else {
                lines = lines.push(word.slice(0, width))
                current_line = word.slice(width, word.len())
            }
        } else {
            if (current_line.len() + 1 + word.len()) <= width {
                current_line = current_line + " " + word
            } else {
                lines = lines.push(current_line)
                if word.len() <= width {
                    current_line = word
                } else {
                    lines = lines.push(word.slice(0, width))
                    current_line = word.slice(width, word.len())
                }
            }
        }
    }

    if current_line.len() > 0 {
        lines = lines.push(current_line)
    }

    lines
}

test wrap_text1: wrap_text("the quick brown fox", 10) == ["the quick", "brown fox"]
test wrap_text2: wrap_text("abcdefgh ij", 3) == ["abc", "def", "gh", "ij"]
test wrap_text3: wrap_text("  ", 5) == []
test wrap_text4: wrap_text("a b", 1) == ["a", "b"]

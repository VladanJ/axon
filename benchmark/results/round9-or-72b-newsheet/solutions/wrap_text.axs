module wrap_text

fn wrap_text(text: Str, width: Int) -> List<Str>
requires width >= 1
{
    var words = text.split(" ").filter(|w| w != "")
    var lines: List<Str> = []
    var current_line = ""

    for word in words {
        if current_line == "" {
            if word.len() <= width {
                current_line = word
            } else {
                for chunk in word.slice(0, width).split("") {
                    if chunk != "" {
                        lines.push(chunk)
                    }
                }
                current_line = word.slice(width, word.len())
            }
        } else {
            if current_line.len() + 1 + word.len() <= width {
                current_line = current_line + " " + word
            } else if word.len() <= width {
                lines.push(current_line)
                current_line = word
            } else {
                lines.push(current_line)
                for chunk in word.slice(0, width).split("") {
                    if chunk != "" {
                        lines.push(chunk)
                    }
                }
                current_line = word.slice(width, word.len())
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

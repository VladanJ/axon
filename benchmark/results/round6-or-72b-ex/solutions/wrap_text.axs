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
                for i in 0..word.len() step width {
                    let piece = word.slice(i, i + width)
                    lines.push(piece)
                }
                current_line = ""
            }
        } else {
            let next_line = current_line + " " + word
            if next_line.len() <= width {
                current_line = next_line
            } else {
                lines.push(current_line)
                if word.len() <= width {
                    current_line = word
                } else {
                    for i in 0..word.len() step width {
                        let piece = word.slice(i, i + width)
                        lines.push(piece)
                    }
                    current_line = ""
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

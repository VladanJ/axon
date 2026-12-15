module solutions

fn wrap_text(text: Str, width: Int) -> List<Str>
requires width >= 1
{
    var lines: List<Str> = []
    var current_line = ""
    for word in text.split(" ") {
        if word == "" {
            continue
        }
        if current_line == "" {
            if word.len() <= width {
                current_line = word
            } else {
                for i in 0..word.len() / width {
                    lines.push(word.slice(i * width, (i + 1) * width))
                }
                let last_piece = word.slice((word.len() / width) * width, word.len())
                if last_piece != "" {
                    current_line = last_piece
                }
            }
        } else {
            if current_line.len() + 1 + word.len() <= width {
                current_line = current_line + " " + word
            } else {
                lines.push(current_line)
                if word.len() <= width {
                    current_line = word
                } else {
                    for i in 0..word.len() / width {
                        lines.push(word.slice(i * width, (i + 1) * width))
                    }
                    let last_piece = word.slice((word.len() / width) * width, word.len())
                    if last_piece != "" {
                        current_line = last_piece
                    } else {
                        current_line = ""
                    }
                }
            }
        }
    }
    if current_line != "" {
        lines.push(current_line)
    }
    lines
}

test wrap1: wrap_text("the quick brown fox", 10) == ["the quick", "brown fox"]
test wrap2: wrap_text("abcdefgh ij", 3) == ["abc", "def", "gh", "ij"]
test wrap3: wrap_text("  ", 5) == []
test wrap4: wrap_text("a b", 1) == ["a", "b"]

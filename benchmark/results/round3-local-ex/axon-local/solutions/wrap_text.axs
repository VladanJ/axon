module solutions

fn wrap_text(text: Str, width: Int) -> List<Str>
    requires width >= 1
{
    var lines: List<Str> = []
    var current_line: Str = ""
    var words = text.split(" ")

    for word in words {
        if word == "" {
            continue
        }

        if current_line == "" && word.len() <= width {
            current_line = word
        } else if current_line != "" && (current_line.len() + 1 + word.len()) <= width {
            current_line = current_line + " " + word
        } else {
            if current_line != "" {
                lines = lines.push(current_line)
                current_line = ""
            }

            if word.len() <= width {
                current_line = word
            } else {
                var i = 0
                while i < word.len() {
                    let end = min(i + width, word.len())
                    lines = lines.push(word.slice(i, end))
                    i = end
                }
            }
        }
    }

    if current_line != "" {
        lines = lines.push(current_line)
    }

    lines
}

test wrap1: wrap_text("the quick brown fox", 10) == ["the quick", "brown fox"]
test wrap2: wrap_text("abcdefgh ij", 3) == ["abc", "def", "gh", "ij"]
test wrap3: wrap_text("  ", 5) == []
test wrap4: wrap_text("a b", 1) == ["a", "b"]

module wrap_text

fn wrap_text(text: Str, width: Int) -> List<Str> {
    var words = text.split(" ").filter(|w| w != "")
    var lines: List<Str> = []
    var current_line = ""
    for word in words {
        if current_line == "" && word.len() <= width {
            current_line = word
        } else if current_line != "" && current_line.len() + 1 + word.len() <= width {
            current_line = current_line + " " + word
        } else if word.len() <= width {
            lines = lines.push(current_line)
            current_line = word
        } else {
            if current_line != "" {
                lines = lines.push(current_line)
                current_line = ""
            }
            for i in 0..word.len() / width {
                lines = lines.push(word.slice(i * width, (i + 1) * width))
            }
            let last_chunk = word.slice((word.len() / width) * width, word.len())
            if last_chunk != "" {
                current_line = last_chunk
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

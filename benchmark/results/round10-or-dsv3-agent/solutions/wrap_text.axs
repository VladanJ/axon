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
                let pieces = split_word(word, width)
                for i in 0..pieces.len() - 1 {
                    lines.push(pieces[i])
                }
                current_line = pieces.last()
            }
        } else {
            if current_line.len() + 1 + word.len() <= width {
                current_line = current_line + " " + word
            } else {
                lines.push(current_line)
                if word.len() <= width {
                    current_line = word
                } else {
                    let pieces = split_word(word, width)
                    for i in 0..pieces.len() - 1 {
                        lines.push(pieces[i])
                    }
                    current_line = pieces.last()
                }
            }
        }
    }
    if current_line != "" {
        lines.push(current_line)
    }
    lines
}

fn split_word(word: Str, width: Int) -> List<Str>
requires word.len() > width && width >= 1
{
    var pieces: List<Str> = []
    var start = 0
    while start < word.len() {
        let end = min(start + width, word.len())
        pieces.push(word.slice(start, end))
        start = end
    }
    pieces
}

test wrap1: wrap_text("the quick brown fox", 10) == ["the quick", "brown fox"]
test wrap2: wrap_text("abcdefgh ij", 3) == ["abc", "def", "gh", "ij"]
test wrap3: wrap_text("  ", 5) == []
test wrap4: wrap_text("a b", 1) == ["a", "b"]

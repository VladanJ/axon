module wrap_text

fn split_words(text: Str) -> List<Str> {
    var words: List<Str> = []
    for word in text.split(" ") {
        if word != "" {
            words.push(word)
        }
    }
    words
}

fn wrap_text(text: Str, width: Int) -> List<Str>
requires width >= 1
{
    let words = split_words(text)
    var lines: List<Str> = []
    var current = ""
    
    for word in words {
        if word.len() <= width {
            if current == "" {
                current = word
            } else if (current.len() + 1 + word.len()) <= width {
                current = current + " " + word
            } else {
                lines.push(current)
                current = word
            }
        } else {
            if current != "" {
                lines.push(current)
                current = ""
            }
            var pos = 0
            while pos + width < word.len() {
                lines.push(word.slice(pos, pos + width))
                pos += width
            }
            current = word.slice(pos, word.len())
        }
    }
    
    if current != "" {
        lines.push(current)
    }
    
    lines
}

test example1: wrap_text("the quick brown fox", 10) == ["the quick", "brown fox"]
test example2: wrap_text("abcdefgh ij", 3) == ["abc", "def", "gh", "ij"]
test example3: wrap_text("  ", 5) == []
test example4: wrap_text("a b", 1) == ["a", "b"]

fn wrap_text(text: Str, width: Int) -> List<Str>
requires width >= 1
{
    if text == "" { return [] }
    
    let words = text.split(" ").filter(|w| w != "")
    if words.len() == 0 { return [] }
    
    var lines: List<Str> = []
    var current_line = ""
    
    for word in words {
        if word.len() <= width {
            if current_line == "" {
                current_line = word
            } else if current_line.len() + 1 + word.len() <= width {
                current_line = current_line + " " + word
            } else {
                lines = lines.push(current_line)
                current_line = word
            }
        } else {
            if current_line != "" {
                lines = lines.push(current_line)
                current_line = ""
            }
            
            var i = 0
            while i < word.len() {
                let end = min(i + width, word.len())
                let piece = word.slice(i, end)
                if end == word.len() {
                    current_line = piece
                } else {
                    lines = lines.push(piece)
                }
                i = end
            }
        }
    }
    
    if current_line != "" {
        lines = lines.push(current_line)
    }
    
    lines
}

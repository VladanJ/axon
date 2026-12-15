fn glob_match(pattern: Str, text: Str) -> Bool
{
    let mut p = 0;
    let mut t = 0;

    while p < pattern.len() && t < text.len() {
        let pc = pattern[p];
        let tc = text[t];

        if pc == '*' {
            // Try to match the rest of the pattern with the rest of the text
            while p < pattern.len() && pattern[p] == '*' {
                p = p + 1;
            }
            if p == pattern.len() {
                return true;
            }
            while t < text.len() {
                if glob_match(pattern.slice(p, pattern.len()), text.slice(t, text.len())) {
                    return true;
                }
                t = t + 1;
            }
            return false;
        } else if pc == '?' || pc == tc {
            p = p + 1;
            t = t + 1;
        } else if pc == '[' {
            let mut set_end = p + 1;
            let mut negated = false;
            if pattern[set_end] == '!' {
                negated = true;
                set_end = set_end + 1;
            }
            while set_end < pattern.len() && pattern[set_end] != ']' {
                set_end = set_end + 1;
            }
            if set_end == pattern.len() {
                return false;
            }
            let set = pattern.slice(p + 1, set_end);
            let matches_set = if negated {
                !set.contains(tc)
            } else {
                set.contains(tc)
            };
            if matches_set {
                p = set_end + 1;
                t = t + 1;
            } else {
                return false;
            }
        } else if pc == '\\' {
            p = p + 1;
            if p < pattern.len() && pattern[p] == tc {
                p = p + 1;
                t = t + 1;
            } else {
                return false;
            }
        } else {
            if pc == tc {
                p = p + 1;
                t = t + 1;
            } else {
                return false;
            }
        }
    }

    p == pattern.len() && t == text.len()
}

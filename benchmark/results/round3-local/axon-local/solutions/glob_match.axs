fn glob_match(pattern: Str, text: Str) -> Bool
{
    let mut p = 0;
    let mut t = 0;
    let plen = pattern.len();
    let tlen = text.len();

    while p < plen {
        let pc = pattern[p];
        if pc == '*' {
            while t < tlen {
                if glob_match(pattern.slice(p + 1, plen), text.slice(t, tlen)) {
                    return true;
                }
                t = t + 1;
            }
            return false;
        } else if pc == '?' {
            if t >= tlen {
                return false;
            }
            t = t + 1;
        } else if pc == '[' {
            let mut set_end = p + 1;
            let mut negated = false;
            if pattern[set_end] == '!' {
                negated = true;
                set_end = set_end + 1;
            }
            while set_end < plen && pattern[set_end] != ']' {
                set_end = set_end + 1;
            }
            if set_end >= plen {
                return false;
            }
            let set = pattern.slice(p + 1, set_end);
            let tc = text[t];
            let match_set = if negated {
                !set.contains(tc)
            } else {
                set.contains(tc)
            };
            if !match_set {
                return false;
            }
            t = t + 1;
            p = set_end;
        } else if pc == '\\' {
            if p + 1 >= plen {
                return false;
            }
            let next_pc = pattern[p + 1];
            if next_pc != text[t] {
                return false;
            }
            t = t + 1;
            p = p + 1;
        } else {
            if pc != text[t] {
                return false;
            }
            t = t + 1;
        }
        p = p + 1;
    }
    t == tlen
}

test match_1: glob_match("*.rs", "main.rs") == true
test match_2: glob_match("[!a-c]?", "dx") == true
test match_3: glob_match("\\*x", "*x") == true
test match_4: glob_match("[]]", "]") == true

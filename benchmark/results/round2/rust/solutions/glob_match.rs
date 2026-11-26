enum Tok {
    Lit(char),
    Any,
    Star,
    Set(bool, Vec<(char, char)>),
}

fn parse(p: &[char]) -> Option<Vec<Tok>> {
    let mut toks = Vec::new();
    let mut i = 0;
    while i < p.len() {
        match p[i] {
            '?' => { toks.push(Tok::Any); i += 1; }
            '*' => { toks.push(Tok::Star); i += 1; }
            '\\' => {
                if i + 1 >= p.len() { return None; }
                toks.push(Tok::Lit(p[i + 1]));
                i += 2;
            }
            '[' => {
                let mut j = i + 1;
                let mut neg = false;
                if j < p.len() && p[j] == '!' { neg = true; j += 1; }
                let start = j;
                if j < p.len() && p[j] == ']' { j += 1; }
                while j < p.len() && p[j] != ']' { j += 1; }
                if j >= p.len() { return None; }
                let set = &p[start..j];
                let mut ranges = Vec::new();
                let mut k = 0;
                while k < set.len() {
                    if k + 2 < set.len() && set[k + 1] == '-' {
                        ranges.push((set[k], set[k + 2]));
                        k += 3;
                    } else {
                        ranges.push((set[k], set[k]));
                        k += 1;
                    }
                }
                toks.push(Tok::Set(neg, ranges));
                i = j + 1;
            }
            c => { toks.push(Tok::Lit(c)); i += 1; }
        }
    }
    Some(toks)
}

pub fn glob_match(pattern: &str, text: &str) -> bool {
    let p: Vec<char> = pattern.chars().collect();
    let t: Vec<char> = text.chars().collect();
    let toks = match parse(&p) { Some(x) => x, None => return false };
    let n = t.len();
    // dp[j] = can toks[..i] match t[..j]
    let mut dp = vec![false; n + 1];
    dp[0] = true;
    for tok in &toks {
        let mut nd = vec![false; n + 1];
        match tok {
            Tok::Star => {
                let mut any = false;
                for j in 0..=n { any |= dp[j]; nd[j] = any; }
            }
            _ => {
                for j in 0..n {
                    if dp[j] {
                        let c = t[j];
                        let ok = match tok {
                            Tok::Lit(x) => *x == c,
                            Tok::Any => true,
                            Tok::Set(neg, r) => r.iter().any(|&(a, b)| a <= c && c <= b) != *neg,
                            Tok::Star => unreachable!(),
                        };
                        if ok { nd[j + 1] = true; }
                    }
                }
            }
        }
        dp = nd;
    }
    dp[n]
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert!(glob_match("*.rs", "main.rs"));
        assert!(glob_match("[!a-c]?", "dx"));
        assert!(!glob_match("[!a-c]?", "bx"));
        assert!(glob_match("\\*x", "*x"));
        assert!(!glob_match("\\*x", "ax"));
        assert!(glob_match("[]]", "]"));
        assert!(!glob_match("[]", "]"));
        assert!(!glob_match("[!]", "a"));
        assert!(glob_match("[!]]", "a"));
        assert!(glob_match("[a-]", "-"));
        assert!(glob_match("[-a]", "-"));
        assert!(glob_match("[\\]", "\\"));
        assert!(!glob_match("a\\", "a"));
        assert!(glob_match("", ""));
        assert!(glob_match("*", ""));
        assert!(glob_match("[*?[]", "["));
        assert!(glob_match("é?", "éü"));
        assert!(glob_match("a*b*c", "aXbYbc"));
    }
}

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
            '?' => toks.push(Tok::Any),
            '*' => toks.push(Tok::Star),
            '\\' => {
                i += 1;
                toks.push(Tok::Lit(*p.get(i)?));
            }
            '[' => {
                i += 1;
                let neg = p.get(i) == Some(&'!');
                if neg {
                    i += 1;
                }
                let mut items = Vec::new();
                if p.get(i) == Some(&']') {
                    items.push(']');
                    i += 1;
                }
                while *p.get(i)? != ']' {
                    items.push(p[i]);
                    i += 1;
                }
                let mut ranges = Vec::new();
                let mut j = 0;
                while j < items.len() {
                    if j + 2 < items.len() && items[j + 1] == '-' {
                        ranges.push((items[j], items[j + 2]));
                        j += 3;
                    } else {
                        ranges.push((items[j], items[j]));
                        j += 1;
                    }
                }
                toks.push(Tok::Set(neg, ranges));
            }
            c => toks.push(Tok::Lit(c)),
        }
        i += 1;
    }
    Some(toks)
}

fn matches_one(t: &Tok, c: char) -> bool {
    match t {
        Tok::Lit(l) => *l == c,
        Tok::Any => true,
        Tok::Star => false,
        Tok::Set(neg, ranges) => ranges.iter().any(|&(lo, hi)| lo <= c && c <= hi) != *neg,
    }
}

pub fn glob_match(pattern: &str, text: &str) -> bool {
    let p: Vec<char> = pattern.chars().collect();
    let Some(toks) = parse(&p) else {
        return false;
    };
    let t: Vec<char> = text.chars().collect();
    // dp[j]: tokens processed so far can match t[..j]
    let mut dp = vec![false; t.len() + 1];
    dp[0] = true;
    for tok in &toks {
        let mut next = vec![false; t.len() + 1];
        if let Tok::Star = tok {
            let mut reach = false;
            for j in 0..=t.len() {
                reach |= dp[j];
                next[j] = reach;
            }
        } else {
            for j in 0..t.len() {
                next[j + 1] = dp[j] && matches_one(tok, t[j]);
            }
        }
        dp = next;
    }
    dp[t.len()]
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    #[test]
    fn examples() {
        assert!(glob_match("*.rs", "main.rs"));
        assert!(glob_match("[!a-c]?", "dx"));
        assert!(glob_match("\\*x", "*x"));
        assert!(glob_match("[]]", "]"));
    }

    #[test]
    fn edges() {
        assert!(glob_match("", ""));
        assert!(!glob_match("", "a"));
        assert!(glob_match("*", ""));
        assert!(glob_match("**", "abc"));
        assert!(!glob_match("?", ""));
        assert!(glob_match("?", "é"));
        assert!(!glob_match("??", "é"));
        assert!(!glob_match("*.rs", "main.rsx"));
        assert!(glob_match("a*b*c", "aXbYbc"));
        assert!(!glob_match("a*b*c", "aXbYb"));
        assert!(!glob_match("\\*x", "ax"));
        assert!(glob_match("\\\\", "\\"));
        assert!(glob_match("\\a", "a"));
        assert!(!glob_match("a\\", "a"));
        assert!(!glob_match("a\\", "a\\"));
        assert!(!glob_match("[a", "a"));
        assert!(!glob_match("[a", "[a"));
        assert!(!glob_match("[]", "]"));
        assert!(!glob_match("[]", "[]"));
        assert!(!glob_match("[!]", "x"));
        assert!(!glob_match("[!]]", "]"));
        assert!(glob_match("[!]]", "x"));
        assert!(glob_match("[]a]", "a"));
        assert!(glob_match("[]-a]", "^"));
        assert!(glob_match("[a-]", "-"));
        assert!(glob_match("[-a]", "-"));
        assert!(glob_match("[!-a]", "b"));
        assert!(!glob_match("[!-a]", "-"));
        assert!(!glob_match("[a-c]", "d"));
        assert!(glob_match("[a-c]", "b"));
        assert!(glob_match("[a-c]", "c"));
        assert!(glob_match("[a-c]", "a"));
        assert!(!glob_match("[!a-c]", "a"));
        assert!(!glob_match("[c-a]", "b"));
        assert!(glob_match("[*?[\\]", "\\"));
        assert!(glob_match("[*?[\\]", "["));
        assert!(glob_match("[*?[\\]", "*"));
        assert!(!glob_match("[*?[\\]", "a"));
        assert!(glob_match("[\\]]", "\\]"));
        assert!(glob_match("[a-c-e]", "-"));
        assert!(glob_match("[a-c-e]", "e"));
        assert!(!glob_match("[a-c-e]", "d"));
        assert!(glob_match("[ab]x", "bx"));
        assert!(!glob_match("[ab]", "ab"));
        assert!(glob_match("[!!]", "a"));
        assert!(!glob_match("[!!]", "!"));
        assert!(!glob_match("[!]", "[!]"));
        assert!(glob_match("[α-ω]", "λ"));
        assert!(glob_match("a]", "a]"));
        assert!(glob_match("!", "!"));
        assert!(glob_match("-", "-"));
    }

    proptest! {
        #[test]
        fn literal_self(s in "[a-z.]{0,10}") {
            prop_assert!(glob_match(&s, &s));
            let star = format!("*{}*", s);
            let padded = format!("xx{}yy", s);
            prop_assert!(glob_match(&star, &padded));
        }

        #[test]
        fn question_len(s in "[a-zé]{0,10}", n in 0usize..12) {
            let p = "?".repeat(n);
            prop_assert_eq!(glob_match(&p, &s), s.chars().count() == n);
        }

        #[test]
        fn escaped(s in "[*?\\[\\]\\\\a]{0,8}") {
            let p: String = s.chars().flat_map(|c| ['\\', c]).collect();
            prop_assert!(glob_match(&p, &s));
        }
    }
}

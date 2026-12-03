module glob_match

type Tok = Lit(c: Int) | AnyOne | Star | Set(neg: Bool, los: List<Int>, his: List<Int>)

// Tokenizes the pattern; None when the pattern is invalid.
fn tokenize(p: Str) -> Option<List<Tok>>
{
    let n = p.len()
    var toks: List<Tok> = []
    var i = 0
    while i < n {
        let c = p[i]
        if c == "\\" {
            if i + 1 >= n {
                return None
            }
            toks = toks.push(Lit(c: p[i + 1].code()))
            i = i + 2
        } else if c == "?" {
            toks = toks.push(AnyOne)
            i = i + 1
        } else if c == "*" {
            toks = toks.push(Star)
            i = i + 1
        } else if c == "[" {
            var j = i + 1
            var neg = false
            if j < n && p[j] == "!" {
                neg = true
                j = j + 1
            }
            var los: List<Int> = []
            var his: List<Int> = []
            var first = true
            var closed = false
            while j < n && !closed decreases n - j {
                let d = p[j]
                if d == "]" && !first {
                    closed = true
                    j = j + 1
                } else if j + 2 < n && p[j + 1] == "-" && p[j + 2] != "]" {
                    los = los.push(d.code())
                    his = his.push(p[j + 2].code())
                    j = j + 3
                } else {
                    los = los.push(d.code())
                    his = his.push(d.code())
                    j = j + 1
                }
                first = false
            }
            if !closed {
                return None
            }
            toks = toks.push(Set(neg: neg, los: los, his: his))
            i = j
        } else {
            toks = toks.push(Lit(c: c.code()))
            i = i + 1
        }
    }
    Some(toks)
}

fn tok_matches(t: Tok, ch: Int) -> Bool
{
    match t {
        Lit(c) => c == ch,
        AnyOne => true,
        Star => true,
        Set(neg, los, his) => {
            var found = false
            for k in 0..los.len() {
                if k < his.len() && los[k] <= ch && ch <= his[k] {
                    found = true
                }
            }
            found != neg
        }
    }
}

fn is_star(t: Tok) -> Bool
{
    match t {
        Lit(c) => false,
        AnyOne => false,
        Star => true,
        Set(neg, los, his) => false
    }
}

fn glob_match(pattern: Str, text: Str) -> Bool
{
    match tokenize(pattern) {
        None => false,
        Some(toks) => {
            let m = text.len()
            let codes = text.chars().map(|s| s.code())
            // row[j]: do toks[i..] match text[j..]
            var row: List<Bool> = []
            for j in 0..m + 1 {
                row = row.push(j == m)
            }
            var i = toks.len() - 1
            while i >= 0 decreases i + 1 {
                let t = toks[i]
                var cur: List<Bool> = []
                for j in 0..m + 1 {
                    cur = cur.push(false)
                }
                if is_star(t) {
                    var j = m
                    while j >= 0 decreases j + 1 {
                        cur[j] = row[j] || (j < m && cur[j + 1])
                        j = j - 1
                    }
                } else {
                    for j in 0..m {
                        cur[j] = row[j + 1] && tok_matches(t, codes[j])
                    }
                }
                row = cur
                i = i - 1
            }
            row[0]
        }
    }
}

test ex1: glob_match("*.rs", "main.rs")
test ex2: glob_match("[!a-c]?", "dx")
test ex3: glob_match("\\*x", "*x")
test ex4: glob_match("[]]", "]")
test ex5: !glob_match("*.rs", "main.rc")
test ex6: !glob_match("[!a-c]?", "bx")
test ex7: !glob_match("\\*x", "ax")
test ex8: !glob_match("[abc", "a")
test ex9: !glob_match("ab\\", "ab")
test ex10: glob_match("", "")
test ex11: !glob_match("", "a")
test ex12: glob_match("*", "")
test ex13: glob_match("a*b*c", "aXXbYYc")
test ex14: !glob_match("a*b*c", "aXXbYY")
test ex15: glob_match("[a-]", "-")
test ex16: glob_match("[-a]", "-")
test ex17: glob_match("[!]]", "a")
test ex18: !glob_match("[!]]", "]")
test ex19: glob_match("[*?[\\]", "\\")
test ex20: glob_match("?", "é")
test ex21: !glob_match("?", "")
test ex22: glob_match("[]a]", "a")
test ex23: !glob_match("[]", "]")
test ex24: glob_match("\\[", "[")

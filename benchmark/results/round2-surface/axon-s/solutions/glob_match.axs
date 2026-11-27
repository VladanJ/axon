type Tok = Lit(c: Int) | One | Star | Set(neg: Bool, lo: List<Int>, hi: List<Int>)

fn parse_glob(p: Str) -> Option<List<Tok>> {
    let n = p.len()
    var toks: List<Tok> = []
    var i = 0
    var bad = false
    while !bad && i < n {
        let c = p[i]
        if c == "*" { toks.push(Star); i += 1 }
        else if c == "?" { toks.push(One); i += 1 }
        else if c == "\\" {
            if i + 1 >= n { bad = true; i = n } else { toks.push(Lit(p.code(i + 1))); i += 2 }
        } else if c == "[" {
            var j = i + 1
            var neg = false
            if j < n && p[j] == "!" { neg = true; j += 1 }
            var first = true
            var lo: List<Int> = []
            var hi: List<Int> = []
            while j < n && (first || p[j] != "]") {
                first = false
                if j + 2 < n && p[j + 1] == "-" && p[j + 2] != "]" {
                    lo.push(p.code(j))
                    hi.push(p.code(j + 2))
                    j += 3
                } else {
                    lo.push(p.code(j))
                    hi.push(p.code(j))
                    j += 1
                }
            }
            if j >= n { bad = true; i = n } else { toks.push(Set(neg: neg, lo: lo, hi: hi)); i = j + 1 }
        } else { toks.push(Lit(p.code(i))); i += 1 }
    }
    if bad { None } else { Some(toks) }
}

fn tok_matches(t: Tok, c: Int) -> Bool {
    match t {
        Lit(x) => x == c,
        One => true,
        Star => true,
        Set(neg, lo, hi) => {
            var found = false
            for k in 0..min(lo.len(), hi.len()) {
                if lo[k] <= c && c <= hi[k] { found = true }
            }
            found != neg
        },
    }
}

fn glob_match(pattern: Str, text: Str) -> Bool {
    match parse_glob(pattern) {
        None => false,
        Some(toks) => {
            let m = text.len()
            var dp: List<Bool> = []
            for j0 in 0..m + 1 { dp.push(j0 == 0) }
            for t in toks {
                var nd: List<Bool> = []
                match t {
                    Star => {
                        var acc = false
                        for j1 in 0..m + 1 {
                            acc = acc || dp[j1]
                            nd.push(acc)
                        }
                    },
                    Lit(x) => {
                        nd.push(false)
                        for j2 in 0..m { nd.push(dp[j2] && x == text.code(j2)) }
                    },
                    One => {
                        nd.push(false)
                        for j3 in 0..m { nd.push(dp[j3]) }
                    },
                    Set(neg, lo, hi) => {
                        nd.push(false)
                        for j4 in 0..m { nd.push(dp[j4] && tok_matches(t, text.code(j4))) }
                    },
                }
                dp = nd
            }
            dp[m]
        },
    }
}

test t1: glob_match("*.rs", "main.rs")
test t2: glob_match("[!a-c]?", "dx")
test t3: glob_match("\\*x", "*x")
test t4: glob_match("[]]", "]")
test t5: !glob_match("\\*x", "ax") && !glob_match("[abc", "a") && !glob_match("ab\\", "ab") && !glob_match("[!]", "a")
test t6: glob_match("[!]]", "a") && !glob_match("[!]]", "]") && glob_match("[-a]", "-") && glob_match("[a-]", "-") && !glob_match("[a-c]", "-")
test t7: glob_match("[*?[\\]", "\\") && glob_match("[*?[\\]", "[") && glob_match("", "") && !glob_match("", "a") && glob_match("*", "") && glob_match("a*b*c", "aXXbYc") && !glob_match("a*b*c", "aXXbY")
test t8: glob_match("é?", "éü") && glob_match("[à-ä]", "â") && !glob_match("?", "") && glob_match("[]-a]", "_") && glob_match("**", "xyz")

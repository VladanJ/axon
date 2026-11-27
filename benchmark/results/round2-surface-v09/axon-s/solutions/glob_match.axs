// Token kinds: 0 literal (lo), 1 '?', 2 '*', 3 set (neg, ranges from rs[a..b] as lo/hi pairs)
type Tok { kind: Int, lit: Str, neg: Bool, los: List<Str>, his: List<Str> }

fn tok_matches(t: Tok, c: Str) -> Bool {
    if t.kind == 0 { return t.lit == c }
    if t.kind == 1 { return true }
    if t.kind == 2 { return false }
    var hit = false
    for k in 0..t.los.len() {
        if t.los[k] <= c && c <= t.his[k] { hit = true }
    }
    hit != t.neg
}

fn glob_match(pattern: Str, text: Str) -> Bool {
    let p = pattern
    let n = p.len()
    var toks: List<Tok> = []
    let empty: List<Str> = []
    var i = 0
    while i < n {
        let c = p[i]
        if c == "\\" {
            if i + 1 >= n { return false }
            toks.push(Tok(kind: 0, lit: p[i + 1], neg: false, los: empty, his: empty))
            i += 2
        } else if c == "?" {
            toks.push(Tok(kind: 1, lit: "", neg: false, los: empty, his: empty))
            i += 1
        } else if c == "*" {
            toks.push(Tok(kind: 2, lit: "", neg: false, los: empty, his: empty))
            i += 1
        } else if c == "[" {
            var j = i + 1
            var neg = false
            if j < n && p[j] == "!" { neg = true; j += 1 }
            var los: List<Str> = []
            var his: List<Str> = []
            var first = true
            var closed = false
            while j < n {
                let d = p[j]
                if d == "]" && !first { closed = true; break }
                first = false
                if j + 2 < n && p[j + 1] == "-" && p[j + 2] != "]" {
                    los.push(d)
                    his.push(p[j + 2])
                    j += 3
                } else {
                    los.push(d)
                    his.push(d)
                    j += 1
                }
            }
            if !closed { return false }
            toks.push(Tok(kind: 3, lit: "", neg: neg, los: los, his: his))
            i = j + 1
        } else {
            toks.push(Tok(kind: 0, lit: c, neg: false, los: empty, his: empty))
            i += 1
        }
    }
    let m = toks.len()
    let tl = text.len()
    // dp[j] = toks[0..k] matches text[0..j]
    var dp: List<Bool> = []
    for j in 0..tl + 1 { dp.push(j == 0) }
    for k in 0..m {
        let t = toks[k]
        var nd: List<Bool> = []
        for j in 0..tl + 1 {
            if t.kind == 2 {
                nd.push(dp[j] || (j > 0 && nd[j - 1]))
            } else {
                nd.push(j > 0 && dp[j - 1] && tok_matches(t, text[j - 1]))
            }
        }
        dp = nd
    }
    dp[tl]
}

test e1: glob_match("*.rs", "main.rs")
test e2: glob_match("[!a-c]?", "dx")
test e3: glob_match("\\*x", "*x")
test e4: glob_match("[]]", "]")
test e5: !glob_match("\\*x", "ax") && !glob_match("[abc", "a") && !glob_match("ab\\", "ab") && !glob_match("[!]", "!")
test e6: glob_match("[a-]", "-") && glob_match("[-a]", "-") && glob_match("[!]]", "a") && !glob_match("[!]]", "]")
test e7: glob_match("", "") && !glob_match("", "a") && glob_match("*", "") && glob_match("a*b*c", "aXbYc") && !glob_match("a*b", "ac")
test e8: glob_match("[*?[\\]", "\\") && glob_match("[*?[\\]", "[") && glob_match("?", "é") && !glob_match("??", "é")
test e9: glob_match("[a-c-e]", "-") && glob_match("[a-c-e]", "e") && !glob_match("[a-c-e]", "d") && glob_match("[]-a]", "^")
test e10: glob_match("a\\b", "ab") && glob_match("*\\?", "x?") && !glob_match("*\\?", "xy") && glob_match("[a-z]*[0-9]", "q12") && !glob_match("[z-a]", "m")
test e11: glob_match("**a", "a") && glob_match("[!x]", "é") && !glob_match("[!x]", "") && glob_match("?*?", "ab") && !glob_match("?*?", "a")

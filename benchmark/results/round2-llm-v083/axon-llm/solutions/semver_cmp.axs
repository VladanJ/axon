module semver_cmp

fn ident_chars_ok(s: Str) -> Bool
{
    s.len() > 0 && s.chars().all(|c| is_alnum(c) || c == "-")
}

fn all_digits(s: Str) -> Bool
{
    s.len() > 0 && s.chars().all(|c| is_digit(c))
}

fn numeric_ok(s: Str) -> Bool
{
    all_digits(s) && (s.len() == 1 || s[0] != "0")
}

// Parses a version into [major, minor, patch, pre1, pre2, ...]; [] when invalid.
fn parse_version(v: Str) -> List<Str>
{
    var main = v
    let plus = v.find("+")
    match plus {
        Some(p) => {
            let build = v.slice(p + 1, v.len())
            if !build.split(".").all(|id| ident_chars_ok(id)) {
                return []
            }
            main = v.slice(0, p)
        },
        None => {}
    }
    var core = main
    var pre: List<Str> = []
    match main.find("-") {
        Some(p) => {
            let prs = main.slice(p + 1, main.len())
            let ids = prs.split(".")
            for id in ids {
                if !ident_chars_ok(id) {
                    return []
                }
                if all_digits(id) && !numeric_ok(id) {
                    return []
                }
            }
            pre = ids
            core = main.slice(0, p)
        },
        None => {}
    }
    let nums = core.split(".")
    if nums.len() != 3 {
        return []
    }
    if !nums.all(|x| numeric_ok(x)) {
        return []
    }
    nums + pre
}

// Compares digit strings without leading zeros.
fn cmp_num(a: Str, b: Str) -> Int
ensures result >= -1 && result <= 1
{
    if a.len() < b.len() { -1 }
    else if a.len() > b.len() { 1 }
    else if a < b { -1 }
    else if a > b { 1 }
    else { 0 }
}

fn cmp_ident(a: Str, b: Str) -> Int
ensures result >= -1 && result <= 1
{
    let an = all_digits(a)
    let bn = all_digits(b)
    if an && bn { cmp_num(a, b) }
    else if an { -1 }
    else if bn { 1 }
    else if a < b { -1 }
    else if a > b { 1 }
    else { 0 }
}

fn semver_cmp(a: Str, b: Str) -> Int
ensures result >= -1 && result <= 2
{
    let pa = parse_version(a)
    let pb = parse_version(b)
    if pa.len() == 0 || pb.len() == 0 {
        return 2
    }
    for i in 0..3 {
        let c = cmp_num(pa[i], pb[i])
        if c != 0 {
            return c
        }
    }
    let na = pa.len() - 3
    let nb = pb.len() - 3
    if na == 0 && nb == 0 {
        return 0
    }
    if na == 0 {
        return 1
    }
    if nb == 0 {
        return -1
    }
    var i = 0
    while i < na && i < nb {
        let c = cmp_ident(pa[3 + i], pb[3 + i])
        if c != 0 {
            return c
        }
        i = i + 1
    }
    if na < nb { -1 } else if na > nb { 1 } else { 0 }
}

test ex1: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test ex2: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
test ex3: semver_cmp("1.0.0+x", "1.0.0+y") == 0
test ex4: semver_cmp("01.0.0", "1.0.0") == 2
test ex5: semver_cmp("1.0.0-alpha", "1.0.0-alpha.1") == -1
test ex6: semver_cmp("1.0.0-beta.2", "1.0.0-beta.11") == -1
test ex7: semver_cmp("1.0.0-rc.1", "1.0.0-beta.11") == 1
test ex8: semver_cmp("2.0.0", "10.0.0") == -1
test ex9: semver_cmp("1.0.0-01", "1.0.0") == 2
test ex10: semver_cmp("1.0.0-0a", "1.0.0-0a") == 0
test ex11: semver_cmp("1.0.0+", "1.0.0") == 2
test ex12: semver_cmp("1.0.0-", "1.0.0") == 2
test ex13: semver_cmp("1.0.0-a..b", "1.0.0") == 2
test ex14: semver_cmp("1.0", "1.0.0") == 2
test ex15: semver_cmp("1.0.0-x-y+b-1.007", "1.0.0-x-y") == 0
test ex16: semver_cmp("1.0.0-B", "1.0.0-a") == -1
test ex17: semver_cmp("1.0.0+a+b", "1.0.0") == 2
test ex18: semver_cmp("1.2.3", "1.2.3") == 0
test ex19: semver_cmp("1.0.0--", "1.0.0-a") == -1
test ex20: semver_cmp("1.0.0-alpha", "1.0.0-alpha0") == -1

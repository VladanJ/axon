type Ver { major: Int, minor: Int, patch: Int, pre: List<Str> }

fn ident_ok(s: Str) -> Bool {
    if s.len() == 0 { return false }
    for c in s.chars() {
        if !(c.is_digit() || c.is_alpha() || c == "-") { return false }
    }
    true
}

fn numeric_ok(s: Str) -> Bool {
    s.is_digit() && (s.len() == 1 || s[0] != "0")
}

fn parse_ver(v: Str) -> Option<Ver> {
    var core = v
    match v.find("+") {
        Some(i) => {
            let build = v.slice(i + 1, v.len())
            for b in build.split(".") {
                if !ident_ok(b) { return None }
            }
            core = v.slice(0, i)
        },
        None => {},
    }
    var main = core
    var pre: List<Str> = []
    match core.find("-") {
        Some(j) => {
            let ps = core.slice(j + 1, core.len())
            for p in ps.split(".") {
                if !ident_ok(p) { return None }
                if p.is_digit() && !numeric_ok(p) { return None }
                pre.push(p)
            }
            main = core.slice(0, j)
        },
        None => {},
    }
    let parts = main.split(".")
    if parts.len() != 3 { return None }
    for p in parts {
        if !numeric_ok(p) || p.len() > 18 { return None }
    }
    Some(Ver(major: parts[0].parse_int().unwrap_or(0), minor: parts[1].parse_int().unwrap_or(0), patch: parts[2].parse_int().unwrap_or(0), pre: pre))
}

fn cmp_int(a: Int, b: Int) -> Int {
    if a < b { -1 } else if a > b { 1 } else { 0 }
}

fn cmp_str(a: Str, b: Str) -> Int {
    if a < b { -1 } else if a > b { 1 } else { 0 }
}

fn cmp_ident(a: Str, b: Str) -> Int {
    let an = a.is_digit()
    let bn = b.is_digit()
    if an && bn {
        if a.len() != b.len() { cmp_int(a: a.len(), b: b.len()) } else { cmp_str(a, b) }
    } else if an { -1 } else if bn { 1 } else { cmp_str(a, b) }
}

fn semver_cmp(a: Str, b: Str) -> Int
    ensures result >= -1 && result <= 2
{
    let pa = parse_ver(a)
    let pb = parse_ver(b)
    match pa {
        None => 2,
        Some(x) => match pb {
            None => 2,
            Some(y) => {
                var r = cmp_int(a: x.major, b: y.major)
                if r == 0 { r = cmp_int(a: x.minor, b: y.minor) }
                if r == 0 { r = cmp_int(a: x.patch, b: y.patch) }
                if r == 0 {
                    let la = x.pre.len()
                    let lb = y.pre.len()
                    if la == 0 && lb > 0 { r = 1 }
                    else if la > 0 && lb == 0 { r = -1 }
                    else {
                        var k = 0
                        while r == 0 && k < min(la, lb) {
                            r = cmp_ident(a: x.pre[k], b: y.pre[k])
                            k += 1
                        }
                        if r == 0 { r = cmp_int(a: la, b: lb) }
                    }
                }
                r
            },
        },
    }
}

test t1: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test t2: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
test t3: semver_cmp("1.0.0+x", "1.0.0+y") == 0
test t4: semver_cmp("01.0.0", "1.0.0") == 2
test t5: semver_cmp("1.0.0-alpha.beta", "1.0.0-beta") == -1 && semver_cmp("1.0.0-beta.2", "1.0.0-beta.11") == -1 && semver_cmp("1.0.0-rc.1", "1.0.0") == -1 && semver_cmp("1.0.0-alpha", "1.0.0-alpha.1") == -1
test t6: semver_cmp("1.0.0-", "1.0.0") == 2 && semver_cmp("1.0.0+", "1.0.0") == 2 && semver_cmp("1.0", "1.0.0") == 2 && semver_cmp("1.0.0-01", "1.0.0") == 2 && semver_cmp("1.0.0-a..b", "1.0.0") == 2
test t7: semver_cmp("1.0.0-0a", "1.0.0-00a") == 1 && semver_cmp("1.0.0+001", "1.0.0") == 0 && semver_cmp("1.0.0-x-y+b-c.01", "1.0.0-x-y") == 0 && semver_cmp("2.0.0", "10.0.0") == -1
test t8: semver_cmp("1.0.0+a+b", "1.0.0") == 2 && semver_cmp("1.0.0-a_b", "1.0.0") == 2 && semver_cmp("1.0.0", "1.0.0 ") == 2 && semver_cmp("1.2.3", "1.2.3") == 0 && semver_cmp("1.0.0-B", "1.0.0-a") == -1

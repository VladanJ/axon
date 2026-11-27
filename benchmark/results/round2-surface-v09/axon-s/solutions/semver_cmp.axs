type Ver { major: Int, minor: Int, patch: Int, pre: List<Str> }

fn ident_chars_ok(s: Str) -> Bool {
    if s.len() == 0 { return false }
    for c in s.chars() {
        if !(c.is_alnum() || c == "-") { return false }
    }
    true
}

fn is_num(s: Str) -> Bool {
    s.len() > 0 && s.is_digit()
}

fn num_ok(s: Str) -> Bool {
    is_num(s) && (s.len() == 1 || s[0] != "0")
}

fn parse_ver(s: Str) -> Option<Ver> {
    var core = s
    var build = ""
    var has_build = false
    match s.find("+") {
        Some(i) => { core = s.slice(0, i); build = s.slice(i + 1, s.len()); has_build = true }
        None => {}
    }
    if has_build {
        for id in build.split(".") {
            if !ident_chars_ok(id) { return None }
        }
    }
    var main = core
    var pre: List<Str> = []
    match core.find("-") {
        Some(i) => {
            main = core.slice(0, i)
            let pre_s = core.slice(i + 1, core.len())
            for id in pre_s.split(".") {
                if !ident_chars_ok(id) { return None }
                if is_num(id) && !num_ok(id) { return None }
                pre.push(id)
            }
        }
        None => {}
    }
    let parts = main.split(".")
    if parts.len() != 3 { return None }
    for p in parts {
        if !num_ok(p) || p.len() > 18 { return None }
    }
    Some(Ver(major: parts[0].parse_int().unwrap_or(0), minor: parts[1].parse_int().unwrap_or(0),
             patch: parts[2].parse_int().unwrap_or(0), pre: pre))
}

fn cmp_int(a: Int, b: Int) -> Int {
    if a < b { -1 } else if a > b { 1 } else { 0 }
}

fn cmp_ident(a: Str, b: Str) -> Int {
    let na = is_num(a)
    let nb = is_num(b)
    if na && nb {
        if a.len() != b.len() { return cmp_int(a: a.len(), b: b.len()) }
        if a < b { -1 } else if a > b { 1 } else { 0 }
    } else if na { -1 } else if nb { 1 }
    else if a < b { -1 } else if a > b { 1 } else { 0 }
}

fn semver_cmp(a: Str, b: Str) -> Int
    ensures result >= -1 && result <= 2
{
    match parse_ver(a) {
        None => 2,
        Some(va) => match parse_ver(b) {
            None => 2,
            Some(vb) => {
                if va.major != vb.major { return cmp_int(a: va.major, b: vb.major) }
                if va.minor != vb.minor { return cmp_int(a: va.minor, b: vb.minor) }
                if va.patch != vb.patch { return cmp_int(a: va.patch, b: vb.patch) }
                let pa = va.pre
                let pb = vb.pre
                if pa.len() == 0 && pb.len() == 0 { return 0 }
                if pa.len() == 0 { return 1 }
                if pb.len() == 0 { return -1 }
                for i in 0..min(pa.len(), pb.len()) {
                    let c = cmp_ident(a: pa[i], b: pb[i])
                    if c != 0 { return c }
                }
                cmp_int(a: pa.len(), b: pb.len())
            }
        }
    }
}

test e1: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test e2: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
test e3: semver_cmp("1.0.0+x", "1.0.0+y") == 0
test e4: semver_cmp("01.0.0", "1.0.0") == 2
test e5: semver_cmp("1.0.0-alpha.beta", "1.0.0-beta") == -1 && semver_cmp("1.0.0-beta.2", "1.0.0-beta.11") == -1 && semver_cmp("1.0.0-rc.1", "1.0.0") == -1
test e6: semver_cmp("1.0.0-alpha", "1.0.0-alpha.1") == -1 && semver_cmp("2.0.0", "1.9.9") == 1 && semver_cmp("1.10.0", "1.9.0") == 1
test e7: semver_cmp("1.0.0-", "1.0.0") == 2 && semver_cmp("1.0.0+", "1.0.0") == 2 && semver_cmp("1.0.0-01", "1.0.0") == 2 && semver_cmp("1.0.0-a..b", "1.0.0") == 2
test e8: semver_cmp("1.0", "1.0.0") == 2 && semver_cmp("1.0.0.0", "1.0.0") == 2 && semver_cmp("1.0.0+001", "1.0.0") == 0 && semver_cmp("1.0.0-0a", "1.0.0-0") == 1
test e9: semver_cmp("1.0.0-x-y+b-1.2", "1.0.0-x-y") == 0 && semver_cmp("1.0.0+a+b", "1.0.0") == 2 && semver_cmp("a.b.c", "1.0.0") == 2 && semver_cmp("1.0.0-Z", "1.0.0-a") == -1
test e10: semver_cmp("1.0.0", "1.0.0-x") == 1 && semver_cmp(" 1.0.0", "1.0.0") == 2 && semver_cmp("1.0.0-é", "1.0.0") == 2 && semver_cmp("-1.0.0", "1.0.0") == 2

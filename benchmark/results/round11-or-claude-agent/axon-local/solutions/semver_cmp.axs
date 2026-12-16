module semver_cmp

type Version {
    major: Int,
    minor: Int,
    patch: Int,
    prerelease: List<Str>,
    has_prerelease: Bool
}

fn is_digit(c: Str) -> Bool
requires c.len() == 1
{
    c.code() >= 48 && c.code() <= 57
}

fn is_alpha_char(c: Str) -> Bool
requires c.len() == 1
{
    (c.code() >= 65 && c.code() <= 90) || (c.code() >= 97 && c.code() <= 122)
}

fn is_valid_prerelease_char(c: Str) -> Bool
requires c.len() == 1
{
    is_digit(c) || is_alpha_char(c) || c == "-"
}

fn is_numeric_identifier(s: Str) -> Bool {
    if s.len() == 0 { return false }
    var i = 0
    while i < s.len() {
        if !is_digit(s[i]) { return false }
        i += 1
    }
    true
}

fn has_leading_zero(s: Str) -> Bool {
    s.len() > 1 && s[0] == "0"
}

fn parse_numeric_identifier(s: Str) -> Option<Int> {
    if s.len() == 0 { return None }
    if has_leading_zero(s) { return None }
    if !is_numeric_identifier(s) { return None }
    s.parse_int()
}

fn is_valid_prerelease_identifier(s: Str) -> Bool {
    if s.len() == 0 { return false }
    var i = 0
    while i < s.len() {
        if !is_valid_prerelease_char(s[i]) { return false }
        i += 1
    }
    if is_numeric_identifier(s) && has_leading_zero(s) { return false }
    true
}

fn is_valid_build_identifier(s: Str) -> Bool {
    if s.len() == 0 { return false }
    var i = 0
    while i < s.len() {
        if !is_valid_prerelease_char(s[i]) { return false }
        i += 1
    }
    true
}

fn parse_version(s: Str) -> Option<Version> {
    let plus_parts = s.split("+")
    if plus_parts.len() > 2 { return None }
    
    let base = plus_parts[0]
    
    if plus_parts.len() == 2 {
        let build_parts = plus_parts[1].split(".")
        var i = 0
        while i < build_parts.len() {
            if !is_valid_build_identifier(build_parts[i]) { return None }
            i += 1
        }
    }
    
    let minus_parts = base.split("-")
    if minus_parts.len() > 2 { return None }
    
    let version_part = minus_parts[0]
    let dot_parts = version_part.split(".")
    if dot_parts.len() != 3 { return None }
    
    let major_opt = parse_numeric_identifier(dot_parts[0])
    let minor_opt = parse_numeric_identifier(dot_parts[1])
    let patch_opt = parse_numeric_identifier(dot_parts[2])
    
    match major_opt {
        None => return None,
        Some(major) => {
            match minor_opt {
                None => return None,
                Some(minor) => {
                    match patch_opt {
                        None => return None,
                        Some(patch) => {
                            if minus_parts.len() == 1 {
                                return Some(Version(major: major, minor: minor, patch: patch, 
                                                   prerelease: [], has_prerelease: false))
                            }
                            
                            let prerelease_parts = minus_parts[1].split(".")
                            var j = 0
                            while j < prerelease_parts.len() {
                                if !is_valid_prerelease_identifier(prerelease_parts[j]) { 
                                    return None 
                                }
                                j += 1
                            }
                            
                            return Some(Version(major: major, minor: minor, patch: patch,
                                               prerelease: prerelease_parts, has_prerelease: true))
                        }
                    }
                }
            }
        }
    }
    
    None
}

fn compare_prerelease_identifiers(a: Str, b: Str) -> Int {
    let a_numeric = is_numeric_identifier(a)
    let b_numeric = is_numeric_identifier(b)
    
    if a_numeric && b_numeric {
        match a.parse_int() {
            None => 0,
            Some(a_val) => {
                match b.parse_int() {
                    None => 0,
                    Some(b_val) => {
                        if a_val < b_val { -1 } else if a_val > b_val { 1 } else { 0 }
                    }
                }
            }
        }
    } else if a_numeric {
        -1
    } else if b_numeric {
        1
    } else {
        if a < b { -1 } else if a > b { 1 } else { 0 }
    }
}

fn compare_prereleases(a: List<Str>, b: List<Str>) -> Int {
    var i = 0
    while i < a.len() && i < b.len() {
        let cmp = compare_prerelease_identifiers(a[i], b[i])
        if cmp != 0 { return cmp }
        i += 1
    }
    
    if a.len() < b.len() { -1 } else if a.len() > b.len() { 1 } else { 0 }
}

fn semver_cmp(a: Str, b: Str) -> Int {
    let a_ver = parse_version(a)
    let b_ver = parse_version(b)
    
    match a_ver {
        None => return 2,
        Some(av) => {
            match b_ver {
                None => return 2,
                Some(bv) => {
                    if av.major < bv.major { return -1 }
                    if av.major > bv.major { return 1 }
                    if av.minor < bv.minor { return -1 }
                    if av.minor > bv.minor { return 1 }
                    if av.patch < bv.patch { return -1 }
                    if av.patch > bv.patch { return 1 }
                    
                    if !av.has_prerelease && !bv.has_prerelease { return 0 }
                    if !av.has_prerelease && bv.has_prerelease { return 1 }
                    if av.has_prerelease && !bv.has_prerelease { return -1 }
                    
                    return compare_prereleases(av.prerelease, bv.prerelease)
                }
            }
        }
    }
    
    2
}

test example1: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test example2: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
test example3: semver_cmp("1.0.0+x", "1.0.0+y") == 0
test example4: semver_cmp("01.0.0", "1.0.0") == 2

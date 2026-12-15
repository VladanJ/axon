module solutions

type Version {
    major: Int,
    minor: Int,
    patch: Int,
    prerelease: Option<List<Str>>,
}

fn parse_version(s: Str) -> Option<Version> {
    let parts = s.split("-")
    if parts.len() > 2 { return None }
    
    let main_part = parts[0]
    let prerelease_part = if parts.len() == 2 { Some(parts[1]) } else { None }
    
    let version_parts = main_part.split(".")
    if version_parts.len() != 3 { return None }
    
    let major_str = version_parts[0]
    let minor_str = version_parts[1]
    let patch_str = version_parts[2]
    
    match (major_str.parse_int(), minor_str.parse_int(), patch_str.parse_int()) {
        (Some(major), Some(minor), Some(patch)) => {
            if major < 0 || minor < 0 || patch < 0 { return None }
            
            let prerelease_list = match prerelease_part {
                Some(pr) => {
                    let pr_parts = pr.split(".")
                    let mut valid_pr = true
                    for prp in pr_parts {
                        if prp == "" { valid_pr = false; break }
                        for c in prp.chars() {
                            if !c.is_digit() && !c.is_alpha() && c != '-' { valid_pr = false; break }
                        }
                        if !valid_pr { break }
                    }
                    if valid_pr { Some(pr_parts) } else { None }
                },
                None => None,
            }
            
            Some(Version(major: major, minor: minor, patch: patch, prerelease: prerelease_list))
        },
        _ => None
    }
}

fn compare_identifiers(a: Str, b: Str) -> Int {
    let a_is_numeric = a.all(|c| c.is_digit())
    let b_is_numeric = b.all(|c| c.is_digit())
    
    if a_is_numeric && b_is_numeric {
        match (a.parse_int(), b.parse_int()) {
            (Some(a_num), Some(b_num)) => {
                if a_num < b_num { -1 } else if a_num > b_num { 1 } else { 0 }
            },
            _ => 0
        }
    } else if a_is_numeric {
        -1
    } else if b_is_numeric {
        1
    } else {
        if a < b { -1 } else if a > b { 1 } else { 0 }
    }
}

fn compare_prerelease(a: List<Str>, b: List<Str>) -> Int {
    let min_len = min(a.len(), b.len())
    
    for i in 0..min_len {
        match compare_identifiers(a[i], b[i]) {
            -1 => return -1,
            1 => return 1,
            _ => continue
        }
    }
    
    if a.len() < b.len() { -1 } else if a.len() > b.len() { 1 } else { 0 }
}

fn semver_cmp(a: Str, b: Str) -> Int {
    match (parse_version(a), parse_version(b)) {
        (Some(v_a), Some(v_b)) => {
            if v_a.major < v_b.major { -1 }
            else if v_a.major > v_b.major { 1 }
            else if v_a.minor < v_b.minor { -1 }
            else if v_a.minor > v_b.minor { 1 }
            else if v_a.patch < v_b.patch { -1 }
            else if v_a.patch > v_b.patch { 1 }
            else {
                match (v_a.prerelease, v_b.prerelease) {
                    (None, None) => 0,
                    (Some(_), None) => 1,
                    (None, Some(_)) => -1,
                    (Some(pr_a), Some(pr_b)) => compare_prerelease(pr_a, pr_b)
                }
            }
        },
        _ => 2
    }
}

test cmp1: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test cmp2: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
test cmp3: semver_cmp("1.0.0+x", "1.0.0+y") == 0
test cmp4: semver_cmp("01.0.0", "1.0.0") == 2

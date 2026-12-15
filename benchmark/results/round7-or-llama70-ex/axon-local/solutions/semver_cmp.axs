module semver

fn semver_cmp(a: Str, b: Str) -> Int
    ensures result == -1 || result == 0 || result == 1 || result == 2
{
    let a_parts = a.split("-")
    let b_parts = b.split("-")
    let a_version = a_parts[0].split(".")
    let b_version = b_parts[0].split(".")
    let a_prerelease = if a_parts.len() > 1 { Some(a_parts[1]) } else { None }
    let b_prerelease = if b_parts.len() > 1 { Some(b_parts[1]) } else { None }
    let a_build = if a_parts.len() > 2 { Some(a_parts[2]) } else { None }
    let b_build = if b_parts.len() > 2 { Some(b_parts[2]) } else { None }

    if !is_valid_version(a_version) || !is_valid_version(b_version) {
        return 2
    }

    let a_major = a_version[0].parse_int().unwrap_or(-1)
    let a_minor = a_version[1].parse_int().unwrap_or(-1)
    let a_patch = a_version[2].parse_int().unwrap_or(-1)
    let b_major = b_version[0].parse_int().unwrap_or(-1)
    let b_minor = b_version[1].parse_int().unwrap_or(-1)
    let b_patch = b_version[2].parse_int().unwrap_or(-1)

    if a_major != b_major {
        return if a_major < b_major { -1 } else { 1 }
    } else if a_minor != b_minor {
        return if a_minor < b_minor { -1 } else { 1 }
    } else if a_patch != b_patch {
        return if a_patch < b_patch { -1 } else { 1 }
    }

    if a_prerelease.is_none() && b_prerelease.is_none() {
        return 0
    } else if a_prerelease.is_none() {
        return 1
    } else if b_prerelease.is_none() {
        return -1
    }

    let a_prerelease_parts = a_prerelease.unwrap().split(".")
    let b_prerelease_parts = b_prerelease.unwrap().split(".")

    let result = compare_prerelease(a_prerelease_parts, b_prerelease_parts)
    return result
}

fn is_valid_version(version: List<Str>) -> Bool {
    if version.len() != 3 {
        return false
    }
    let major = version[0].parse_int()
    let minor = version[1].parse_int()
    let patch = version[2].parse_int()
    if major.is_none() || minor.is_none() || patch.is_none() {
        return false
    }
    let major_str = version[0]
    let minor_str = version[1]
    let patch_str = version[2]
    if major_str.len() > 1 && major_str[0] == '0' {
        return false
    }
    if minor_str.len() > 1 && minor_str[0] == '0' {
        return false
    }
    if patch_str.len() > 1 && patch_str[0] == '0' {
        return false
    }
    return true
}

fn compare_prerelease(a: List<Str>, b: List<Str>) -> Int {
    let len = min(a.len(), b.len())
    for i in 0..len {
        let a_part = a[i]
        let b_part = b[i]
        if a_part == b_part {
            continue
        }
        if is_numeric(a_part) && is_numeric(b_part) {
            let a_num = a_part.parse_int().unwrap_or(-1)
            let b_num = b_part.parse_int().unwrap_or(-1)
            if a_num < b_num {
                return -1
            } else {
                return 1
            }
        } else if is_numeric(a_part) {
            return -1
        } else if is_numeric(b_part) {
            return 1
        } else {
            if a_part < b_part {
                return -1
            } else {
                return 1
            }
        }
    }
    if a.len() < b.len() {
        return -1
    } else if a.len() > b.len() {
        return 1
    }
    return 0
}

fn is_numeric(s: Str) -> Bool {
    for c in s.chars() {
        if !is_digit(c) {
            return false
        }
    }
    return true
}

fn is_digit(c: Str) -> Bool {
    match c.code() {
        48..=57 => true,
        _ => false,
    }
}

test valid_version: semver_cmp("1.0.0", "1.0.0") == 0
test invalid_version: semver_cmp("01.0.0", "1.0.0") == 2
test prerelease: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test prerelease_equal: semver_cmp("1.0.0-alpha", "1.0.0-alpha") == 0
test prerelease_greater: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha") == 1
test build: semver_cmp("1.0.0+a", "1.0.0+b") == 0

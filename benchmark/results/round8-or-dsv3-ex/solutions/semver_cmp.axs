module solutions

fn semver_cmp(a: Str, b: Str) -> Int {
    fn is_valid_version(s: Str) -> Bool {
        let parts = s.split("+")
        if parts.len() > 2 { return false }
        let version_prerelease = parts[0]
        let version_prerelease_parts = version_prerelease.split("-")
        if version_prerelease_parts.len() > 2 { return false }
        let version = version_prerelease_parts[0]
        let version_parts = version.split(".")
        if version_parts.len() != 3 { return false }
        for part in version_parts {
            if part.len() == 0 || (part.len() > 1 && part[0] == '0') || !part.chars().all(|c| c.is_digit()) {
                return false
            }
        }
        if version_prerelease_parts.len() == 2 {
            let prerelease = version_prerelease_parts[1]
            let prerelease_parts = prerelease.split(".")
            for part in prerelease_parts {
                if part.len() == 0 || !part.chars().all(|c| c.is_alnum() || c == '-') {
                    return false
                }
                if part.chars().all(|c| c.is_digit()) && (part.len() > 1 && part[0] == '0') {
                    return false
                }
            }
        }
        true
    }

    fn compare_prerelease(a: Str, b: Str) -> Int {
        let a_parts = a.split(".")
        let b_parts = b.split(".")
        let min_len = min(a_parts.len(), b_parts.len())
        for i in 0..min_len {
            let a_part = a_parts[i]
            let b_part = b_parts[i]
            if a_part.chars().all(|c| c.is_digit()) && b_part.chars().all(|c| c.is_digit()) {
                let a_num = a_part.parse_int().unwrap_or(0)
                let b_num = b_part.parse_int().unwrap_or(0)
                if a_num < b_num { return -1 }
                if a_num > b_num { return 1 }
            } else {
                if a_part < b_part { return -1 }
                if a_part > b_part { return 1 }
            }
        }
        if a_parts.len() < b_parts.len() { return -1 }
        if a_parts.len() > b_parts.len() { return 1 }
        0
    }

    if !is_valid_version(a) || !is_valid_version(b) { return 2 }

    let a_parts = a.split("+")[0].split("-")
    let b_parts = b.split("+")[0].split("-")

    let a_version = a_parts[0]
    let b_version = b_parts[0]

    let a_version_parts = a_version.split(".")
    let b_version_parts = b_version.split(".")

    for i in 0..3 {
        let a_num = a_version_parts[i].parse_int().unwrap_or(0)
        let b_num = b_version_parts[i].parse_int().unwrap_or(0)
        if a_num < b_num { return -1 }
        if a_num > b_num { return 1 }
    }

    let a_has_prerelease = a_parts.len() == 2
    let b_has_prerelease = b_parts.len() == 2

    if !a_has_prerelease && b_has_prerelease { return 1 }
    if a_has_prerelease && !b_has_prerelease { return -1 }
    if a_has_prerelease && b_has_prerelease {
        let cmp = compare_prerelease(a_parts[1], b_parts[1])
        if cmp != 0 { return cmp }
    }

    0
}

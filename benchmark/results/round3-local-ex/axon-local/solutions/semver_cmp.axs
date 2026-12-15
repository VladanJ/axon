module semver_cmp

fn semver_cmp(a: Str, b: Str) -> Int {
    let parse_version = |v: Str| {
        let parts = v.split(".")
        if parts.len() < 3 || parts.len() > 4 {
            return None
        }
        let major = parts[0].parse_int()
        let minor = parts[1].parse_int()
        let patch = parts[2].parse_int()
        if major.is_none() || minor.is_none() || patch.is_none() {
            return None
        }
        let prerelease = if parts.len() == 4 { Some(parts[3]) } else { None }
        Some((major.unwrap(), minor.unwrap(), patch.unwrap(), prerelease))
    }

    let a_version = parse_version(a)
    let b_version = parse_version(b)

    if a_version.is_none() || b_version.is_none() {
        return 2
    }

    let (a_major, a_minor, a_patch, a_prerelease) = a_version.unwrap()
    let (b_major, b_minor, b_patch, b_prerelease) = b_version.unwrap()

    if a_major != b_major {
        return if a_major > b_major { 1 } else { -1 }
    }
    if a_minor != b_minor {
        return if a_minor > b_minor { 1 } else { -1 }
    }
    if a_patch != b_patch {
        return if a_patch > b_patch { 1 } else { -1 }
    }

    if a_prerelease.is_none() && b_prerelease.is_some() {
        return 1
    }
    if a_prerelease.is_some() && b_prerelease.is_none() {
        return -1
    }
    if a_prerelease.is_none() && b_prerelease.is_none() {
        return 0
    }

    let a_prerelease_parts = a_prerelease.unwrap().split(".")
    let b_prerelease_parts = b_prerelease.unwrap().split(".")

    let compare_identifiers = |a: Str, b: Str| {
        let a_is_numeric = a.all(|c| c.is_digit())
        let b_is_numeric = b.all(|c| c.is_digit())
        if a_is_numeric && b_is_numeric {
            let a_num = a.parse_int()
            let b_num = b.parse_int()
            if a_num > b_num {
                return 1
            }
            if a_num < b_num {
                return -1
            }
            return 0
        }
        if a_is_numeric {
            return -1
        }
        if b_is_numeric {
            return 1
        }
        if a < b {
            return -1
        }
        if a > b {
            return 1
        }
        return 0
    }

    let len = a_prerelease_parts.len().min(b_prerelease_parts.len())
    for i in 0..len {
        let cmp = compare_identifiers(a_prerelease_parts[i], b_prerelease_parts[i])
        if cmp != 0 {
            return cmp
        }
    }

    if a_prerelease_parts.len() > b_prerelease_parts.len() {
        return 1
    }
    if a_prerelease_parts.len() < b_prerelease_parts.len() {
        return -1
    }

    return 0
}

module solutions

fn semver_cmp(a: Str, b: Str) -> Int {
    fn parse_version(s: Str) -> Option<(Int, Int, Int, List<Str>, List<Str>)> {
        let parts = s.split("+")
        let version_part = parts[0]
        let build_part = if parts.len() > 1 { parts[1] } else { "" }
        let version_parts = version_part.split("-")
        let main_part = version_parts[0]
        let prerelease_part = if version_parts.len() > 1 { version_parts[1] } else { "" }
        let main_numbers = main_part.split(".")
        if main_numbers.len() != 3 { return None }
        let major = main_numbers[0].parse_int()
        let minor = main_numbers[1].parse_int()
        let patch = main_numbers[2].parse_int()
        if major.is_none() || minor.is_none() || patch.is_none() { return None }
        if main_numbers[0].len() > 1 && main_numbers[0][0] == '0' { return None }
        if main_numbers[1].len() > 1 && main_numbers[1][0] == '0' { return None }
        if main_numbers[2].len() > 1 && main_numbers[2][0] == '0' { return None }
        let prerelease_ids = prerelease_part.split(".")
        for id in prerelease_ids {
            if id == "" { return None }
            if id.chars().all(|c| c.is_digit()) && id.len() > 1 && id[0] == '0' { return None }
            if !id.chars().all(|c| c.is_alnum() || c == '-') { return None }
        }
        let build_ids = build_part.split(".")
        for id in build_ids {
            if id == "" { return None }
            if !id.chars().all(|c| c.is_alnum() || c == '-') { return None }
        }
        Some((major.unwrap(), minor.unwrap(), patch.unwrap(), prerelease_ids, build_ids))
    }

    fn compare_prerelease(a: List<Str>, b: List<Str>) -> Int {
        let min_len = min(a.len(), b.len())
        for i in 0..min_len {
            let a_id = a[i]
            let b_id = b[i]
            if a_id.chars().all(|c| c.is_digit()) && b_id.chars().all(|c| c.is_digit()) {
                let a_num = a_id.parse_int().unwrap()
                let b_num = b_id.parse_int().unwrap()
                if a_num < b_num { return -1 }
                if a_num > b_num { return 1 }
            } else if a_id.chars().all(|c| c.is_digit()) {
                return -1
            } else if b_id.chars().all(|c| c.is_digit()) {
                return 1
            } else {
                if a_id < b_id { return -1 }
                if a_id > b_id { return 1 }
            }
        }
        if a.len() < b.len() { return -1 }
        if a.len() > b.len() { return 1 }
        0
    }

    let a_parsed = parse_version(a)
    let b_parsed = parse_version(b)
    if a_parsed.is_none() || b_parsed.is_none() { return 2 }
    let (a_major, a_minor, a_patch, a_prerelease, _) = a_parsed.unwrap()
    let (b_major, b_minor, b_patch, b_prerelease, _) = b_parsed.unwrap()
    if a_major < b_major { return -1 }
    if a_major > b_major { return 1 }
    if a_minor < b_minor { return -1 }
    if a_minor > b_minor { return 1 }
    if a_patch < b_patch { return -1 }
    if a_patch > b_patch { return 1 }
    if a_prerelease.len() == 0 && b_prerelease.len() > 0 { return 1 }
    if a_prerelease.len() > 0 && b_prerelease.len() == 0 { return -1 }
    if a_prerelease.len() == 0 && b_prerelease.len() == 0 { return 0 }
    compare_prerelease(a_prerelease, b_prerelease)
}

test semver_cmp_alpha: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test semver_cmp_alpha_beta: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
test semver_cmp_build: semver_cmp("1.0.0+x", "1.0.0+y") == 0
test semver_cmp_invalid: semver_cmp("01.0.0", "1.0.0") == 2

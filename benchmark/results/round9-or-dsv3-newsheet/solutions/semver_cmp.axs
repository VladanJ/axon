module solutions

fn semver_cmp(a: Str, b: Str) -> Int {
    fn parse_version(v: Str) -> Option<(Int, Int, Int, Str, Str)> {
        let parts = v.split("+")
        let main_part = parts[0]
        let build_part = if parts.len() > 1 { parts[1] } else { "" }
        
        let main_parts = main_part.split("-")
        let version_part = main_parts[0]
        let prerelease_part = if main_parts.len() > 1 { main_parts[1] } else { "" }
        
        let version_numbers = version_part.split(".")
        if version_numbers.len() != 3 { return None }
        
        match (version_numbers[0].parse_int(), version_numbers[1].parse_int(), version_numbers[2].parse_int()) {
            (Some(major), Some(minor), Some(patch)) => {
                if version_numbers[0].starts_with("0") && version_numbers[0].len() > 1 { return None }
                if version_numbers[1].starts_with("0") && version_numbers[1].len() > 1 { return None }
                if version_numbers[2].starts_with("0") && version_numbers[2].len() > 1 { return None }
                Some((major, minor, patch, prerelease_part, build_part))
            }
            _ => None
        }
    }
    
    fn compare_prerelease(a: Str, b: Str) -> Int {
        let a_parts = a.split(".")
        let b_parts = b.split(".")
        
        for i in 0..min(a_parts.len(), b_parts.len()) {
            let a_part = a_parts[i]
            let b_part = b_parts[i]
            
            let a_num = a_part.parse_int()
            let b_num = b_part.parse_int()
            
            match (a_num, b_num) {
                (Some(a_n), Some(b_n)) => {
                    if a_n < b_n { return -1 }
                    if a_n > b_n { return 1 }
                }
                (Some(_), None) => return -1,
                (None, Some(_)) => return 1,
                (None, None) => {
                    if a_part < b_part { return -1 }
                    if a_part > b_part { return 1 }
                }
            }
        }
        
        if a_parts.len() < b_parts.len() { -1 }
        else if a_parts.len() > b_parts.len() { 1 }
        else { 0 }
    }
    
    match (parse_version(a), parse_version(b)) {
        (Some((a_major, a_minor, a_patch, a_prerelease, _)), Some((b_major, b_minor, b_patch, b_prerelease, _))) => {
            if a_major < b_major { -1 }
            else if a_major > b_major { 1 }
            else {
                if a_minor < b_minor { -1 }
                else if a_minor > b_minor { 1 }
                else {
                    if a_patch < b_patch { -1 }
                    else if a_patch > b_patch { 1 }
                    else {
                        if a_prerelease == "" && b_prerelease != "" { 1 }
                        else if a_prerelease != "" && b_prerelease == "" { -1 }
                        else { compare_prerelease(a_prerelease, b_prerelease) }
                    }
                }
            }
        }
        _ => 2
    }
}

test semver_cmp1: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test semver_cmp2: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
test semver_cmp3: semver_cmp("1.0.0+x", "1.0.0+y") == 0
test semver_cmp4: semver_cmp("01.0.0", "1.0.0") == 2

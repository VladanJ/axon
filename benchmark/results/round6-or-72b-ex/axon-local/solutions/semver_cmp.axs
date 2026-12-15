module semver_cmp

type Version {
    major: Int,
    minor: Int,
    patch: Int,
    pre: List<Str>,
    build: List<Str>
}

fn parse_version(s: Str) -> Option<Version> {
    let parts = s.split("-")
    let main = parts[0].split("+")
    let main_parts = main[0].split(".")
    if main_parts.len() != 3 { return None }
    let major = main_parts[0].parse_int()
    let minor = main_parts[1].parse_int()
    let patch = main_parts[2].parse_int()
    if major.is_none() || minor.is_none() || patch.is_none() { return None }
    let major = major.unwrap()
    let minor = minor.unwrap()
    let patch = patch.unwrap()
    if major < 0 || minor < 0 || patch < 0 { return None }
    if major > 0 && major.to_str().len() > 1 && major.to_str()[0] == '0' { return None }
    if minor > 0 && minor.to_str().len() > 1 && minor.to_str()[0] == '0' { return None }
    if patch > 0 && patch.to_str().len() > 1 && patch.to_str()[0] == '0' { return None }
    let pre = if parts.len() > 1 { parts[1].split(".") } else { [] }
    let build = if main.len() > 1 { main[1].split(".") } else { [] }
    for p in pre {
        if p == "" { return None }
        if p.parse_int().is_some() {
            let n = p.parse_int().unwrap()
            if n < 0 || n.to_str().len() > 1 && n.to_str()[0] == '0' { return None }
        } else {
            for c in p.chars() {
                if !c.is_alnum() && c != '-' { return None }
            }
        }
    }
    for b in build {
        if b == "" { return None }
        for c in b.chars() {
            if !c.is_alnum() && c != '-' { return None }
        }
    }
    Some(Version { major, minor, patch, pre, build })
}

fn compare_pre(pre1: List<Str>, pre2: List<Str>) -> Int {
    let len1 = pre1.len()
    let len2 = pre2.len()
    for i in 0..min(len1, len2) {
        let p1 = pre1[i]
        let p2 = pre2[i]
        let n1 = p1.parse_int()
        let n2 = p2.parse_int()
        if n1.is_some() && n2.is_some() {
            let n1 = n1.unwrap()
            let n2 = n2.unwrap()
            if n1 < n2 { return -1 }
            if n1 > n2 { return 1 }
        } else if n1.is_some() {
            return -1
        } else if n2.is_some() {
            return 1
        } else {
            if p1 < p2 { return -1 }
            if p1 > p2 { return 1 }
        }
    }
    if len1 < len2 { return -1 }
    if len1 > len2 { return 1 }
    0
}

fn semver_cmp(a: Str, b: Str) -> Int {
    let v1 = parse_version(a)
    let v2 = parse_version(b)
    if v1.is_none() || v2.is_none() { return 2 }
    let v1 = v1.unwrap()
    let v2 = v2.unwrap()
    if v1.major < v2.major { return -1 }
    if v1.major > v2.major { return 1 }
    if v1.minor < v2.minor { return -1 }
    if v1.minor > v2.minor { return 1 }
    if v1.patch < v2.patch { return -1 }
    if v1.patch > v2.patch { return 1 }
    if v1.pre.len() == 0 && v2.pre.len() > 0 { return 1 }
    if v1.pre.len() > 0 && v2.pre.len() == 0 { return -1 }
    let pre_cmp = compare_pre(v1.pre, v2.pre)
    if pre_cmp != 0 { return pre_cmp }
    0
}

test semver_cmp_1: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test semver_cmp_2: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
test semver_cmp_3: semver_cmp("1.0.0+x", "1.0.0+y") == 0
test semver_cmp_4: semver_cmp("01.0.0", "1.0.0") == 2
test semver_cmp_5: semver_cmp("1.0.0", "1.0.0") == 0
test semver_cmp_6: semver_cmp("1.0.0-rc.1", "1.0.0-rc.2") == -1
test semver_cmp_7: semver_cmp("1.0.0-rc.1+build.1", "1.0.0-rc.1+build.2") == 0
test semver_cmp_8: semver_cmp("1.0.0-rc.1+build.1", "1.0.0-rc.1") == 0
test semver_cmp_9: semver_cmp("1.0.0-rc.1", "1.0.0-rc.1+build.1") == 0
test semver_cmp_10: semver_cmp("1.0.0-rc.1", "1.0.0-rc.2") == -1
test semver_cmp_11: semver_cmp("1.0.0-rc.1", "1.0.0-rc.1.1") == -1
test semver_cmp_12: semver_cmp("1.0.0-rc.1.1", "1.0.0-rc.1.1.1") == -1
test semver_cmp_13: semver_cmp("1.0.0-rc.1.1.1", "1.0.0-rc.1.1.1") == 0
test semver_cmp_14: semver_cmp("1.0.0-rc.1.1.1", "1.0.0-rc.1.1.2") == -1
test semver_cmp_15: semver_cmp("1.0.0-rc.1.1.2", "1.0.0-rc.1.1.1") == 1
test semver_cmp_16: semver_cmp("1.0.0-rc.1.1.2", "1.0.0-rc.1.1.2") == 0
test semver_cmp_17: semver_cmp("1.0.0-rc.1.1.2", "1.0.0-rc.1.1.3") == -1
test semver_cmp_18: semver_cmp("1.0.0-rc.1.1.3", "1.0.0-rc.1.1.2") == 1
test semver_cmp_19: semver_cmp("1.0.0-rc.1.1.3", "1.0.0-rc.1.1.3") == 0
test semver_cmp_20: semver_cmp("1.0.0-rc.1.1.3", "1.0.0-rc.1.1.4") == -1
test semver_cmp_21: semver_cmp("1.0.0-rc.1.1.4", "1.0.0-rc.1.1.3") == 1
test semver_cmp_22: semver_cmp("1.0.0-rc.1.1.4", "1.0.0-rc.1.1.4") == 0
test semver_cmp_23: semver_cmp("1.0.0-rc.1.1.4", "1.0.0-rc.1.1.5") == -1
test semver_cmp_24: semver_cmp("1.0.0-rc.1.1.5", "1.0.0-rc.1.1.4") == 1
test semver_cmp_25: semver_cmp("1.0.0-rc.1.1.5", "1.0.0-rc.1.1.5") == 0
test semver_cmp_26: semver_cmp("1.0.0-rc.1.1.5", "1.0.0-rc.1.1.6") == -1
test semver_cmp_27: semver_cmp("1.0.0-rc.1.1.6", "1.0.0-rc.1.1.5") == 1
test semver_cmp_28: semver_cmp("1.0.0-rc.1.1.6", "1.0.0-rc.1.1.6") == 0
test semver_cmp_29: semver_cmp("1.0.0-rc.1.1.6", "1.0.0-rc.1.1.7") == -1
test semver_cmp_30: semver_cmp("1.0.0-rc.1.1.7", "1.0.0-rc.1.1.6") == 1
test semver_cmp_31: semver_cmp("1.0.0-rc.1.1.7", "1.0.0-rc.1.1.7") == 0
test semver_cmp_32: semver_cmp("1.0.0-rc.1.1.7", "1.0.0-rc.1.1.8") == -1
test semver_cmp_33: semver_cmp("1.0.0-rc.1.1.8", "1.0.0-rc.1.1.7") == 1
test semver_cmp_34: semver_cmp("1.0.0-rc.1.1.8", "1.0.0-rc.1.1.8") == 0
test semver_cmp_35: semver_cmp("1.0.0-rc.1.1.8", "1.0.0-rc.1.1.9") == -1
test semver_cmp_36: semver_cmp("1.0.0-rc.1.1.9", "1.0.0-rc.1.1.8") == 1
test semver_cmp_37: semver_cmp("1.0.0-rc.1.1.9", "1.0.0-rc.1.1.9") == 0
test semver_cmp_38: semver_cmp("1.0.0-rc.1.1.9", "1.0.0-rc.1.1.10") == -1
test semver_cmp_39: semver_cmp("1.0.0-rc.1.1.10", "1.0.0-rc.1.1.9") == 1
test semver_cmp_40: semver_cmp("1.0.0-rc.1.1.10", "1.0.0-rc.1.1.10") == 0
test semver_cmp_41: semver_cmp("1.0.0-rc.1.1.10", "1.0.0-rc.1.1.11") == -1
test semver_cmp_42: semver_cmp("1.0.0-rc.1.1.11", "1.0.0-rc.1.1.10") == 1
test semver_cmp_43: semver_cmp("1.0.0-rc.1.1.11", "1.0.0-rc.1.1.11") == 0
test semver_cmp_44: semver_cmp("1.0.0-rc.1.1.11", "1.0.0-rc.1.1.12") == -1
test semver_cmp_45: semver_cmp("1.0.0-rc.1.1.12", "1.0.0-rc.1.1.11") == 1
test semver_cmp_46: semver_cmp("1.0.0-rc.1.1.12", "1.0.0-rc.1.1.12") == 0
test semver_cmp_47: semver_cmp("1.0.0-rc.1.1.12", "1.0.0-rc.1.1.13") == -1
test semver_cmp_48: semver_cmp("1.0.0-rc.1.1.13", "1.0.0-rc.1.1.12") == 1
test semver_cmp_49: semver_cmp("1.0.0-rc.1.1.13", "1.0.0-rc.1.1.13") == 0
test semver_cmp_50: semver_cmp("1.0.0-rc.1.1.13", "1.0.0-rc.1.1.14") == -1
test semver_cmp_51: semver_cmp("1.0.0-rc.1.1.14", "1.0.0-rc.1.1.13") == 1
test semver_cmp_52: semver_cmp("1.0.0-rc.1.1.14", "1.0.0-rc.1.1.14") == 0
test semver_cmp_53: semver_cmp("1.0.0-rc.1.1.14", "1.0.0-rc.1.1.15") == -1
test semver_cmp_54: semver_cmp("1.0.0-rc.1.1.15", "1.0.0-rc.1.1.14") == 1
test semver_cmp_55: semver_cmp("1.0.0-rc.1.1.15", "1.0.0-rc.1.1.15") == 0
test semver_cmp_56: semver_cmp("1.0.0-rc.1.1.15", "1.0.0-rc.1.1.16") == -1
test semver_cmp_57: semver_cmp("1.0.0-rc.1.1.16", "1.0.0-rc.1.1.15") == 1
test semver_cmp_58: semver_cmp("1.0.0-rc.1.1.16", "1.0.0-rc.1.1.16") == 0
test semver_cmp_59: semver_cmp("1.0.0-rc.1.1.16", "1.0.0-rc.1.1.17") == -1
test semver_cmp_60: semver_cmp("1.0.0-rc.1.1.17", "1.0.0-rc.1.1.16") == 1
test semver_cmp_61: semver_cmp("1.0.0-rc.1.1.17", "1.0.0-rc.1.1.17") == 0
test semver_cmp_62: semver_cmp("1.0.0-rc.1.1.17", "1.0.0-rc.1.1.18") == -1
test semver_cmp_63: semver_cmp("1.0.0-rc.1.1.18", "1.0.0-rc.1.1.17") == 1
test semver_cmp_64: semver_cmp("1.0.0-rc.1.1.18", "1.0.0-rc.1.1.18") == 0
test semver_cmp_65: semver_cmp("1.0.0-rc.1.1.18", "1.0.0-rc.1.1.19") == -1
test semver_cmp_66: semver_cmp("1.0.0-rc.1.1.19", "1.0.0-rc.1.1.18") == 1
test semver_cmp_67: semver_cmp("1.0.0-rc.1.1.19", "1.0.0-rc.1.1.19") == 0
test semver_cmp_68: semver_cmp("1.0.0-rc.1.1.19", "1.0.0-rc.1.1.20") == -1
test semver_cmp_69: semver_cmp("1.0.0-rc.1.1.20", "1.0.0-rc.1.1.19") == 1
test semver_cmp_70: semver_cmp("1.0.0-rc.1.1.20", "1.0.0-rc.1.1.20") == 0
test semver_cmp_71: semver_cmp("1.0.0-rc.1.1.20", "1

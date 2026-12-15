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
    let main = parts[0]
    let pre = if parts.len() > 1 { parts[1].split("+")[0].split(".") } else { [] }
    let build = if parts.len() > 1 && parts[1].contains("+") { parts[1].split("+")[1].split(".") } else { [] }

    let main_parts = main.split(".")
    if main_parts.len() != 3 {
        return None
    }

    let major = main_parts[0].parse_int()
    let minor = main_parts[1].parse_int()
    let patch = main_parts[2].parse_int()

    match (major, minor, patch) {
        (Some(major), Some(minor), Some(patch)) => {
            if major < 0 || minor < 0 || patch < 0 {
                return None
            }
            if major.to_str().len() != main_parts[0].len() || minor.to_str().len() != main_parts[1].len() || patch.to_str().len() != main_parts[2].len() {
                return None
            }
            Some(Version { major, minor, patch, pre, build })
        },
        _ => None
    }
}

fn compare_pre(pre1: List<Str>, pre2: List<Str>) -> Int {
    let len1 = pre1.len()
    let len2 = pre2.len()
    let min_len = min(len1, len2)

    for i in 0..min_len {
        let id1 = pre1[i]
        let id2 = pre2[i]

        if id1.parse_int().is_some() && id2.parse_int().is_some() {
            let num1 = id1.parse_int().unwrap()
            let num2 = id2.parse_int().unwrap()
            if num1 != num2 {
                return if num1 < num2 { -1 } else { 1 }
            }
        } else if id1.parse_int().is_some() {
            return -1
        } else if id2.parse_int().is_some() {
            return 1
        } else {
            if id1 < id2 {
                return -1
            } else if id1 > id2 {
                return 1
            }
        }
    }

    if len1 != len2 {
        return if len1 < len2 { -1 } else { 1 }
    }

    0
}

fn semver_cmp(a: Str, b: Str) -> Int {
    let v1 = parse_version(a)
    let v2 = parse_version(b)

    match (v1, v2) {
        (Some(v1), Some(v2)) => {
            if v1.major != v2.major {
                return if v1.major < v2.major { -1 } else { 1 }
            }
            if v1.minor != v2.minor {
                return if v1.minor < v2.minor { -1 } else { 1 }
            }
            if v1.patch != v2.patch {
                return if v1.patch < v2.patch { -1 } else { 1 }
            }

            if v1.pre.len() == 0 && v2.pre.len() > 0 {
                return 1
            }
            if v1.pre.len() > 0 && v2.pre.len() == 0 {
                return -1
            }

            let pre_cmp = compare_pre(v1.pre, v2.pre)
            if pre_cmp != 0 {
                return pre_cmp
            }

            0
        },
        (None, Some(_)) | (Some(_), None) => 2,
        (None, None) => 2
    }
}

test semver_cmp_1: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test semver_cmp_2: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
test semver_cmp_3: semver_cmp("1.0.0+x", "1.0.0+y") == 0
test semver_cmp_4: semver_cmp("01.0.0", "1.0.0") == 2
test semver_cmp_5: semver_cmp("1.0.0", "1.0.0") == 0
test semver_cmp_6: semver_cmp("1.0.0-alpha", "1.0.0-alpha") == 0
test semver_cmp_7: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.1") == 0
test semver_cmp_8: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.2") == -1
test semver_cmp_9: semver_cmp("1.0.0-alpha.2", "1.0.0-alpha.1") == 1
test semver_cmp_10: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.1.1") == -1
test semver_cmp_11: semver_cmp("1.0.0-alpha.1.1", "1.0.0-alpha.1") == 1
test semver_cmp_12: semver_cmp("1.0.0-alpha.1.1", "1.0.0-alpha.1.2") == -1
test semver_cmp_13: semver_cmp("1.0.0-alpha.1.2", "1.0.0-alpha.1.1") == 1
test semver_cmp_14: semver_cmp("1.0.0-alpha.1.1", "1.0.0-alpha.1.1") == 0
test semver_cmp_15: semver_cmp("1.0.0-alpha.1.1", "1.0.0-alpha.1.1.1") == -1
test semver_cmp_16: semver_cmp("1.0.0-alpha.1.1.1", "1.0.0-alpha.1.1") == 1
test semver_cmp_17: semver_cmp("1.0.0-alpha.1.1.1", "1.0.0-alpha.1.1.1") == 0
test semver_cmp_18: semver_cmp("1.0.0-alpha.1.1.1", "1.0.0-alpha.1.1.2") == -1
test semver_cmp_19: semver_cmp("1.0.0-alpha.1.1.2", "1.0.0-alpha.1.1.1") == 1
test semver_cmp_20: semver_cmp("1.0.0-alpha.1.1.1", "1.0.0-alpha.1.1.1") == 0
test semver_cmp_21: semver_cmp("1.0.0-alpha.1.1.1", "1.0.0-alpha.1.1.1.1") == -1
test semver_cmp_22: semver_cmp("1.0.0-alpha.1.1.1.1", "1.0.0-alpha.1.1.1") == 1
test semver_cmp_23: semver_cmp("1.0.0-alpha.1.1.1.1", "1.0.0-alpha.1.1.1.1") == 0
test semver_cmp_24: semver_cmp("1.0.0-alpha.1.1.1.1", "1.0.0-alpha.1.1.1.2") == -1
test semver_cmp_25: semver_cmp("1.0.0-alpha.1.1.1.2", "1.0.0-alpha.1.1.1.1") == 1
test semver_cmp_26: semver_cmp("1.0.0-alpha.1.1.1.1", "1.0.0-alpha.1.1.1.1") == 0
test semver_cmp_27: semver_cmp("1.0.0-alpha.1.1.1.1", "1.0.0-alpha.1.1.1.1.1") == -1
test semver_cmp_28: semver_cmp("1.0.0-alpha.1.1.1.1.1", "1.0.0-alpha.1.1.1.1") == 1
test semver_cmp_29: semver_cmp("1.0.0-alpha.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1") == 0
test semver_cmp_30: semver_cmp("1.0.0-alpha.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.2") == -1
test semver_cmp_31: semver_cmp("1.0.0-alpha.1.1.1.1.2", "1.0.0-alpha.1.1.1.1.1") == 1
test semver_cmp_32: semver_cmp("1.0.0-alpha.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1") == 0
test semver_cmp_33: semver_cmp("1.0.0-alpha.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1") == -1
test semver_cmp_34: semver_cmp("1.0.0-alpha.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1") == 1
test semver_cmp_35: semver_cmp("1.0.0-alpha.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1") == 0
test semver_cmp_36: semver_cmp("1.0.0-alpha.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.2") == -1
test semver_cmp_37: semver_cmp("1.0.0-alpha.1.1.1.1.1.2", "1.0.0-alpha.1.1.1.1.1.1") == 1
test semver_cmp_38: semver_cmp("1.0.0-alpha.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1") == 0
test semver_cmp_39: semver_cmp("1.0.0-alpha.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1") == -1
test semver_cmp_40: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1") == 1
test semver_cmp_41: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1") == 0
test semver_cmp_42: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.2") == -1
test semver_cmp_43: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.2", "1.0.0-alpha.1.1.1.1.1.1.1") == 1
test semver_cmp_44: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1") == 0
test semver_cmp_45: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1") == -1
test semver_cmp_46: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1") == 1
test semver_cmp_47: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1") == 0
test semver_cmp_48: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.2") == -1
test semver_cmp_49: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.2", "1.0.0-alpha.1.1.1.1.1.1.1.1") == 1
test semver_cmp_50: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1") == 0
test semver_cmp_51: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1.1") == -1
test semver_cmp_52: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1") == 1
test semver_cmp_53: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1.1") == 0
test semver_cmp_54: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1.2") == -1
test semver_cmp_55: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.2", "1.0.0-alpha.1.1.1.1.1.1.1.1.1") == 1
test semver_cmp_56: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1.1") == 0
test semver_cmp_57: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1.1.1") == -1
test semver_cmp_58: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1.1") == 1
test semver_cmp_59: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1.1.1") == 0
test semver_cmp_60: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1.1.2") == -1
test semver_cmp_61: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1.2", "1.0.0-alpha.1.1.1.1.1.1.1.1.1.1") == 1
test semver_cmp_62: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1.1.1") == 0
test semver_cmp_63: semver_cmp("1.0.0-alpha.1.1.1.1.1.1.1.1.1.1", "1.0.0-alpha.1.1.1.1.1.1.1.1.1.1.1") == -1
test

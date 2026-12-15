module semver_cmp

type VersionPart = Numeric(value: Int) | Alphanumeric(value: Str)

fn parse_numeric(s: Str) -> Option<Int> {
    if s.len() > 0 && s[0] == '0' && s.len() > 1 {
        None
    } else {
        s.parse_int()
    }
}

fn parse_version_part(s: Str) -> VersionPart {
    match parse_numeric(s) {
        Some(n) => Numeric(value: n),
        None => Alphanumeric(value: s)
    }
}

fn parse_version(s: Str) -> Option<(Int, Int, Int, List<VersionPart>, List<Str>)> {
    let parts = s.split("+")
    let main = parts[0]
    let build = if parts.len() > 1 { parts[1].split(".") } else { [] }
    let core_parts = main.split("-")
    let (version, prerelease) = if core_parts.len() > 1 {
        (core_parts[0], core_parts.slice(1, core_parts.len()).map(parse_version_part))
    } else {
        (core_parts[0], [])
    }
    let version_parts = version.split(".")
    if version_parts.len() != 3 {
        return None
    }
    match (parse_numeric(version_parts[0]), parse_numeric(version_parts[1]), parse_numeric(version_parts[2])) {
        (Some(major), Some(minor), Some(patch)) => Some((major, minor, patch, prerelease, build)),
        _ => None
    }
}

fn compare_prerelease(a: List<VersionPart>, b: List<VersionPart>) -> Int {
    let len = min(a.len(), b.len())
    for i in 0..len {
        match (a[i], b[i]) {
            (Numeric(value: x), Numeric(value: y)) => if x != y { return if x < y { -1 } else { 1 } },
            (Alphanumeric(value: x), Alphanumeric(value: y)) => if x != y { return if x < y { -1 } else { 1 } },
            (Numeric(_), Alphanumeric(_)) => return -1,
            (Alphanumeric(_), Numeric(_)) => return 1
        }
    }
    if a.len() != b.len() { return if a.len() < b.len() { -1 } else { 1 } }
    0
}

fn semver_cmp(a: Str, b: Str) -> Int {
    match (parse_version(a), parse_version(b)) {
        (Some((ma, mi, pa, pra, _)), Some((mb, mi, pb, prb, _))) => {
            if ma != mb { return if ma < mb { -1 } else { 1 } }
            if mi != mi { return if mi < mi { -1 } else { 1 } }
            if pa != pb { return if pa < pb { -1 } else { 1 } }
            if pra.len() == 0 && prb.len() == 0 { return 0 }
            if pra.len() == 0 { return 1 }
            if prb.len() == 0 { return -1 }
            compare_prerelease(pra, prb)
        },
        _ => 2
    }
}

test cmp1: semver_cmp("1.0.0-alpha", "1.0.0") == -1
test cmp2: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta") == -1
test cmp3: semver_cmp("1.0.0+x", "1.0.0+y") == 0
test cmp4: semver_cmp("01.0.0", "1.0.0") == 2
test cmp5: semver_cmp("1.0.0", "1.0.0") == 0
test cmp6: semver_cmp("1.0.0-alpha", "1.0.0-alpha") == 0
test cmp7: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.1") == 0
test cmp8: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.2") == -1
test cmp9: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.01") == 2
test cmp10: semver_cmp("1.0.0-alpha.1", "1.0.0-beta") == -1
test cmp11: semver_cmp("1.0.0-beta", "1.0.0-alpha") == 1
test cmp12: semver_cmp("1.0.0-beta", "1.0.0-beta") == 0
test cmp13: semver_cmp("1.0.0-beta.1", "1.0.0-beta.2") == -1
test cmp14: semver_cmp("1.0.0-beta.2", "1.0.0-beta.1") == 1
test cmp15: semver_cmp("1.0.0-beta.1", "1.0.0-beta.1.0") == -1
test cmp16: semver_cmp("1.0.0-beta.1.0", "1.0.0-beta.1") == 1
test cmp17: semver_cmp("1.0.0", "1.0.0-rc.1") == 1
test cmp18: semver_cmp("1.0.0-rc.1", "1.0.0") == -1
test cmp19: semver_cmp("1.0.0", "1.0.0+build.1") == 0
test cmp20: semver_cmp("1.0.0+build.1", "1.0.0+build.2") == 0
test cmp21: semver_cmp("1.0.0+build.1", "1.0.0") == 0
test cmp22: semver_cmp("1.0.0-alpha+build.1", "1.0.0-alpha+build.2") == 0
test cmp23: semver_cmp("1.0.0-alpha+build.1", "1.0.0-alpha") == 0
test cmp24: semver_cmp("1.0.0-alpha", "1.0.0-alpha+build.1") == 0
test cmp25: semver_cmp("1.0.0-alpha", "1.0.0-alpha.1") == -1
test cmp26: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha") == 1
test cmp27: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.2") == -1
test cmp28: semver_cmp("1.0.0-alpha.2", "1.0.0-alpha.1") == 1
test cmp29: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.1.0") == -1
test cmp30: semver_cmp("1.0.0-alpha.1.0", "1.0.0-alpha.1") == 1
test cmp31: semver_cmp("1.0.0-alpha.1", "1.0.0-beta") == -1
test cmp32: semver_cmp("1.0.0-beta", "1.0.0-alpha.1") == 1
test cmp33: semver_cmp("1.0.0-beta", "1.0.0-beta") == 0
test cmp34: semver_cmp("1.0.0-beta.1", "1.0.0-beta.2") == -1
test cmp35: semver_cmp("1.0.0-beta.2", "1.0.0-beta.1") == 1
test cmp36: semver_cmp("1.0.0-beta.1", "1.0.0-beta.1.0") == -1
test cmp37: semver_cmp("1.0.0-beta.1.0", "1.0.0-beta.1") == 1
test cmp38: semver_cmp("1.0.0", "1.0.0-rc.1") == 1
test cmp39: semver_cmp("1.0.0-rc.1", "1.0.0") == -1
test cmp40: semver_cmp("1.0.0", "1.0.0+build.1") == 0
test cmp41: semver_cmp("1.0.0+build.1", "1.0.0+build.2") == 0
test cmp42: semver_cmp("1.0.0+build.1", "1.0.0") == 0
test cmp43: semver_cmp("1.0.0-alpha+build.1", "1.0.0-alpha+build.2") == 0
test cmp44: semver_cmp("1.0.0-alpha+build.1", "1.0.0-alpha") == 0
test cmp45: semver_cmp("1.0.0-alpha", "1.0.0-alpha+build.1") == 0
test cmp46: semver_cmp("1.0.0-alpha", "1.0.0-alpha.1") == -1
test cmp47: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha") == 1
test cmp48: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.2") == -1
test cmp49: semver_cmp("1.0.0-alpha.2", "1.0.0-alpha.1") == 1
test cmp50: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.1.0") == -1
test cmp51: semver_cmp("1.0.0-alpha.1.0", "1.0.0-alpha.1") == 1
test cmp52: semver_cmp("1.0.0-alpha.1", "1.0.0-beta") == -1
test cmp53: semver_cmp("1.0.0-beta", "1.0.0-alpha.1") == 1
test cmp54: semver_cmp("1.0.0-beta", "1.0.0-beta") == 0
test cmp55: semver_cmp("1.0.0-beta.1", "1.0.0-beta.2") == -1
test cmp56: semver_cmp("1.0.0-beta.2", "1.0.0-beta.1") == 1
test cmp57: semver_cmp("1.0.0-beta.1", "1.0.0-beta.1.0") == -1
test cmp58: semver_cmp("1.0.0-beta.1.0", "1.0.0-beta.1") == 1
test cmp59: semver_cmp("1.0.0", "1.0.0-rc.1") == 1
test cmp60: semver_cmp("1.0.0-rc.1", "1.0.0") == -1
test cmp61: semver_cmp("1.0.0", "1.0.0+build.1") == 0
test cmp62: semver_cmp("1.0.0+build.1", "1.0.0+build.2") == 0
test cmp63: semver_cmp("1.0.0+build.1", "1.0.0") == 0
test cmp64: semver_cmp("1.0.0-alpha+build.1", "1.0.0-alpha+build.2") == 0
test cmp65: semver_cmp("1.0.0-alpha+build.1", "1.0.0-alpha") == 0
test cmp66: semver_cmp("1.0.0-alpha", "1.0.0-alpha+build.1") == 0
test cmp67: semver_cmp("1.0.0-alpha", "1.0.0-alpha.1") == -1
test cmp68: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha") == 1
test cmp69: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.2") == -1
test cmp70: semver_cmp("1.0.0-alpha.2", "1.0.0-alpha.1") == 1
test cmp71: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.1.0") == -1
test cmp72: semver_cmp("1.0.0-alpha.1.0", "1.0.0-alpha.1") == 1
test cmp73: semver_cmp("1.0.0-alpha.1", "1.0.0-beta") == -1
test cmp74: semver_cmp("1.0.0-beta", "1.0.0-alpha.1") == 1
test cmp75: semver_cmp("1.0.0-beta", "1.0.0-beta") == 0
test cmp76: semver_cmp("1.0.0-beta.1", "1.0.0-beta.2") == -1
test cmp77: semver_cmp("1.0.0-beta.2", "1.0.0-beta.1") == 1
test cmp78: semver_cmp("1.0.0-beta.1", "1.0.0-beta.1.0") == -1
test cmp79: semver_cmp("1.0.0-beta.1.0", "1.0.0-beta.1") == 1
test cmp80: semver_cmp("1.0.0", "1.0.0-rc.1") == 1
test cmp81: semver_cmp("1.0.0-rc.1", "1.0.0") == -1
test cmp82: semver_cmp("1.0.0", "1.0.0+build.1") == 0
test cmp83: semver_cmp("1.0.0+build.1", "1.0.0+build.2") == 0
test cmp84: semver_cmp("1.0.0+build.1", "1.0.0") == 0
test cmp85: semver_cmp("1.0.0-alpha+build.1", "1.0.0-alpha+build.2") == 0
test cmp86: semver_cmp("1.0.0-alpha+build.1", "1.0.0-alpha") == 0
test cmp87: semver_cmp("1.0.0-alpha", "1.0.0-alpha+build.1") == 0
test cmp88: semver_cmp("1.0.0-alpha", "1.0.0-alpha.1") == -1
test cmp89: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha") == 1
test cmp90: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.2") == -1
test cmp91: semver_cmp("1.0.0-alpha.2", "1.0.0-alpha.1") == 1
test cmp92: semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.1.0") == -1
test cmp93: semver_cmp("1.0.0-alpha.1.0", "1.0.0-alpha.1") == 1
test cmp94: semver_cmp("1.0.0-alpha.1", "1.0.0-beta") == -1
test cmp95: semver_cmp("1.0.0-beta", "1.0.0-alpha.1") == 1
test cmp96: semver_cmp("1.0.0-beta", "1.0.0-beta") == 0
test cmp97: semver_cmp("1.0.0-beta.1", "1.0.0-beta.2") == -1
test cmp98: semver_cmp("1.0.0-beta.2", "1.0.0-beta.1") == 1
test cmp99: semver_cmp("1.0.0-beta.1", "1.0.0-beta.1.0") == -1
test cmp100: semver_cmp("1.0.0-beta.1.0", "1.0.0-beta.1") == 1

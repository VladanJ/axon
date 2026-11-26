use std::cmp::Ordering;

enum Ident {
    Num(u64),
    Alpha(String),
}

struct Version {
    core: [u64; 3],
    pre: Vec<Ident>,
}

fn valid_ident(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
}

fn is_digits(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|c| c.is_ascii_digit())
}

fn parse_numeric(s: &str) -> Option<u64> {
    if !is_digits(s) || (s.len() > 1 && s.starts_with('0')) {
        return None;
    }
    s.parse().ok()
}

fn parse(v: &str) -> Option<Version> {
    let (rest, build) = match v.split_once('+') {
        Some((r, b)) => (r, Some(b)),
        None => (v, None),
    };
    if let Some(b) = build {
        if !b.split('.').all(valid_ident) {
            return None;
        }
    }
    let (core_s, pre_s) = match rest.split_once('-') {
        Some((c, p)) => (c, Some(p)),
        None => (rest, None),
    };
    let parts: Vec<&str> = core_s.split('.').collect();
    if parts.len() != 3 {
        return None;
    }
    let core = [
        parse_numeric(parts[0])?,
        parse_numeric(parts[1])?,
        parse_numeric(parts[2])?,
    ];
    let mut pre = Vec::new();
    if let Some(p) = pre_s {
        for id in p.split('.') {
            if !valid_ident(id) {
                return None;
            }
            if is_digits(id) {
                pre.push(Ident::Num(parse_numeric(id)?));
            } else {
                pre.push(Ident::Alpha(id.to_string()));
            }
        }
    }
    Some(Version { core, pre })
}

fn cmp_ident(a: &Ident, b: &Ident) -> Ordering {
    match (a, b) {
        (Ident::Num(x), Ident::Num(y)) => x.cmp(y),
        (Ident::Num(_), Ident::Alpha(_)) => Ordering::Less,
        (Ident::Alpha(_), Ident::Num(_)) => Ordering::Greater,
        (Ident::Alpha(x), Ident::Alpha(y)) => x.as_bytes().cmp(y.as_bytes()),
    }
}

fn cmp_version(a: &Version, b: &Version) -> Ordering {
    a.core.cmp(&b.core).then_with(|| {
        match (a.pre.is_empty(), b.pre.is_empty()) {
            (true, true) => Ordering::Equal,
            (true, false) => Ordering::Greater,
            (false, true) => Ordering::Less,
            (false, false) => {
                for (x, y) in a.pre.iter().zip(b.pre.iter()) {
                    let o = cmp_ident(x, y);
                    if o != Ordering::Equal {
                        return o;
                    }
                }
                a.pre.len().cmp(&b.pre.len())
            }
        }
    })
}

pub fn semver_cmp(a: &str, b: &str) -> i64 {
    match (parse(a), parse(b)) {
        (Some(x), Some(y)) => match cmp_version(&x, &y) {
            Ordering::Less => -1,
            Ordering::Equal => 0,
            Ordering::Greater => 1,
        },
        _ => 2,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    #[test]
    fn examples() {
        assert_eq!(semver_cmp("1.0.0-alpha", "1.0.0"), -1);
        assert_eq!(semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta"), -1);
        assert_eq!(semver_cmp("1.0.0+x", "1.0.0+y"), 0);
        assert_eq!(semver_cmp("01.0.0", "1.0.0"), 2);
    }

    #[test]
    fn spec_chain() {
        let chain = [
            "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
            "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0", "1.0.1", "1.1.0",
            "2.0.0", "2.0.10", "10.0.0",
        ];
        for i in 0..chain.len() {
            for j in 0..chain.len() {
                let e = (i as i64 - j as i64).signum();
                assert_eq!(semver_cmp(chain[i], chain[j]), e, "{} {}", chain[i], chain[j]);
            }
        }
    }

    #[test]
    fn misc() {
        assert_eq!(semver_cmp("1.0.0-a-b", "1.0.0-a-b+c"), 0);
        assert_eq!(semver_cmp("1.0.0-Z", "1.0.0-a"), -1);
        assert_eq!(semver_cmp("1.0.0-1a", "1.0.0-2"), 1);
        assert_eq!(semver_cmp("1.0.0-0", "1.0.0--"), -1);
        assert_eq!(semver_cmp("1.0.0-ab", "1.0.0-abc"), -1);
        assert_eq!(semver_cmp("1.0.0-01a", "1.0.0-01a"), 0);
        assert_eq!(semver_cmp("1.0.0+01", "1.0.0"), 0);
        assert_eq!(semver_cmp("0.0.0", "0.0.0"), 0);
        assert_eq!(semver_cmp("999999999.0.0", "99999999.0.0"), 1);
        assert_eq!(semver_cmp("1.0.0----", "1.0.0---"), 1);
    }

    #[test]
    fn invalid() {
        for s in [
            "", "1", "1.0", "1.0.0.0", "1.0.0-", "1.0.0+", "1.0.0-01", "1.0.0-a..b", "1.0.0-a.",
            "1.0.0+a..b", "1.0.0+a+b", "1.00.0", "1.0.00", "a.0.0", "1.0.0-a_b", "1.0.0+a_b",
            " 1.0.0", "1.0.0 ", "v1.0.0", "-1.0.0", "+1.0.0", "1..0", "1.0.0-+a", "1.0.0-é",
            "1.+0.0", "1.0.0-.a",
        ] {
            assert_eq!(semver_cmp(s, "1.0.0"), 2, "{s:?}");
            assert_eq!(semver_cmp("1.0.0", s), 2, "{s:?}");
        }
    }

    proptest! {
        #[test]
        fn antisymmetric(a in "[0-2]\\.[0-2]\\.[0-2](-[0-9a-b]{1,2}(\\.[0-9a-b]{1,2}){0,2})?(\\+[0-9a-z]{1,3})?",
                         b in "[0-2]\\.[0-2]\\.[0-2](-[0-9a-b]{1,2}(\\.[0-9a-b]{1,2}){0,2})?(\\+[0-9a-z]{1,3})?") {
            let x = semver_cmp(&a, &b);
            let y = semver_cmp(&b, &a);
            if x == 2 { prop_assert_eq!(y, 2); } else { prop_assert_eq!(x, -y); }
            prop_assert_eq!(semver_cmp(&a, &a) == 2, x == 2 && semver_cmp(&b, &b) != 2 || semver_cmp(&a, &a) == 2);
        }

        #[test]
        fn numeric_core(a in 0u64..1000, b in 0u64..1000) {
            let x = semver_cmp(&format!("1.{a}.0"), &format!("1.{b}.0"));
            prop_assert_eq!(x, (a as i64 - b as i64).signum());
            let y = semver_cmp(&format!("1.0.0-{a}"), &format!("1.0.0-{b}"));
            prop_assert_eq!(y, (a as i64 - b as i64).signum());
        }
    }
}

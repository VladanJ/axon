use std::cmp::Ordering;

fn ident_ok(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
}

fn is_num(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|c| c.is_ascii_digit())
}

fn num_ok(s: &str) -> bool {
    is_num(s) && (s == "0" || !s.starts_with('0'))
}

struct V { core: [u64; 3], pre: Vec<String> }

fn parse(s: &str) -> Option<V> {
    let (rest, build) = match s.find('+') {
        Some(i) => (&s[..i], Some(&s[i + 1..])),
        None => (s, None),
    };
    if let Some(b) = build {
        if !b.split('.').all(ident_ok) { return None; }
    }
    let (core, pre) = match rest.find('-') {
        Some(i) => (&rest[..i], Some(&rest[i + 1..])),
        None => (rest, None),
    };
    let parts: Vec<&str> = core.split('.').collect();
    if parts.len() != 3 || !parts.iter().all(|p| num_ok(p)) { return None; }
    let mut c = [0u64; 3];
    for i in 0..3 { c[i] = parts[i].parse().ok()?; }
    let mut pv = Vec::new();
    if let Some(p) = pre {
        for id in p.split('.') {
            if !ident_ok(id) { return None; }
            if is_num(id) && !num_ok(id) { return None; }
            pv.push(id.to_string());
        }
    }
    Some(V { core: c, pre: pv })
}

fn cmp_id(a: &str, b: &str) -> Ordering {
    match (is_num(a), is_num(b)) {
        (true, true) => (a.len(), a).cmp(&(b.len(), b)),
        (true, false) => Ordering::Less,
        (false, true) => Ordering::Greater,
        (false, false) => a.cmp(b),
    }
}

pub fn semver_cmp(a: &str, b: &str) -> i64 {
    let (x, y) = match (parse(a), parse(b)) {
        (Some(x), Some(y)) => (x, y),
        _ => return 2,
    };
    let mut o = x.core.cmp(&y.core);
    if o == Ordering::Equal {
        o = match (x.pre.is_empty(), y.pre.is_empty()) {
            (true, true) => Ordering::Equal,
            (true, false) => Ordering::Greater,
            (false, true) => Ordering::Less,
            (false, false) => {
                let mut r = Ordering::Equal;
                for (p, q) in x.pre.iter().zip(y.pre.iter()) {
                    r = cmp_id(p, q);
                    if r != Ordering::Equal { break; }
                }
                if r == Ordering::Equal { x.pre.len().cmp(&y.pre.len()) } else { r }
            }
        };
    }
    match o { Ordering::Less => -1, Ordering::Equal => 0, Ordering::Greater => 1 }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert_eq!(semver_cmp("1.0.0-alpha", "1.0.0"), -1);
        assert_eq!(semver_cmp("1.0.0-alpha.1", "1.0.0-alpha.beta"), -1);
        assert_eq!(semver_cmp("1.0.0+x", "1.0.0+y"), 0);
        assert_eq!(semver_cmp("01.0.0", "1.0.0"), 2);
        assert_eq!(semver_cmp("1.0.0-", "1.0.0"), 2);
        assert_eq!(semver_cmp("1.0.0+", "1.0.0"), 2);
        assert_eq!(semver_cmp("1.0.0-a..b", "1.0.0"), 2);
        assert_eq!(semver_cmp("1.0.0-01", "1.0.0"), 2);
        assert_eq!(semver_cmp("1.0.0-0a", "1.0.0-01a"), 1);
        assert_eq!(semver_cmp("1.0.0+01", "1.0.0"), 0);
        assert_eq!(semver_cmp("1.0.0-a-b+c-d", "1.0.0-a-b"), 0);
        assert_eq!(semver_cmp("1.0.0+a+b", "1.0.0"), 2);
        assert_eq!(semver_cmp("1.0", "1.0.0"), 2);
        assert_eq!(semver_cmp("1.10.0", "1.9.0"), 1);
        assert_eq!(semver_cmp("1.0.0-beta.11", "1.0.0-beta.2"), 1);
        assert_eq!(semver_cmp("1.0.0-alpha", "1.0.0-alpha.1"), -1);
        assert_eq!(semver_cmp("1.0.0-rc.1", "1.0.0-beta.11"), 1);
        assert_eq!(semver_cmp("1.0.0-1", "1.0.0-a"), -1);
    }
}

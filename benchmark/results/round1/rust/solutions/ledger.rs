fn parse_amount(s: &str) -> Option<i64> {
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let t = s.trim_start_matches('0');
    if t.is_empty() {
        return None;
    }
    t.parse::<i64>().ok()
}

pub fn ledger(commands: &[String]) -> Vec<i64> {
    let mut bal: i64 = 0;
    let mut rej: i64 = 0;
    for c in commands {
        let parts: Vec<&str> = c.split(' ').collect();
        let ok = if parts.len() == 2 {
            match (parts[0], parse_amount(parts[1])) {
                ("deposit", Some(x)) => {
                    bal += x;
                    true
                }
                ("withdraw", Some(x)) => {
                    if bal >= x {
                        bal -= x;
                        true
                    } else {
                        false
                    }
                }
                ("fee", Some(x)) => {
                    bal -= x;
                    true
                }
                _ => false,
            }
        } else {
            false
        };
        if !ok {
            rej += 1;
        }
    }
    vec![bal, rej]
}

#[cfg(test)]
mod tests {
    use super::*;
    fn v(x: &[&str]) -> Vec<String> {
        x.iter().map(|s| s.to_string()).collect()
    }
    #[test]
    fn ex() {
        assert_eq!(ledger(&v(&["deposit 100", "withdraw 30", "fee 5"])), vec![65, 0]);
        assert_eq!(ledger(&v(&["withdraw 1", "deposit 0", "deposit -5"])), vec![0, 3]);
        assert_eq!(ledger(&v(&["deposit 10", "withdraw  5", "fee 20"])), vec![-10, 1]);
        assert_eq!(ledger(&v(&[])), vec![0, 0]);
        assert_eq!(ledger(&v(&["deposit 007", "deposit +5", " fee 1", "fee 1 ", "Deposit 1", "withdraw 7"])), vec![0, 4]);
    }
}

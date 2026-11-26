fn parse_amount(s: &str) -> Option<i64> {
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let v: i64 = s.parse().ok()?;
    if v > 0 {
        Some(v)
    } else {
        None
    }
}

pub fn ledger(commands: &[String]) -> Vec<i64> {
    let mut balance: i64 = 0;
    let mut rejected: i64 = 0;
    for cmd in commands {
        let ok = match cmd.split_once(' ') {
            Some((verb, amt)) => match parse_amount(amt) {
                Some(x) => match verb {
                    "deposit" => {
                        balance += x;
                        true
                    }
                    "withdraw" if balance >= x => {
                        balance -= x;
                        true
                    }
                    "fee" => {
                        balance -= x;
                        true
                    }
                    _ => false,
                },
                None => false,
            },
            None => false,
        };
        if !ok {
            rejected += 1;
        }
    }
    vec![balance, rejected]
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn l(v: &[&str]) -> Vec<i64> {
        let v: Vec<String> = v.iter().map(|s| s.to_string()).collect();
        ledger(&v)
    }

    #[test]
    fn examples() {
        assert_eq!(l(&["deposit 100", "withdraw 30", "fee 5"]), vec![65, 0]);
        assert_eq!(l(&["withdraw 1", "deposit 0", "deposit -5"]), vec![0, 3]);
        assert_eq!(l(&["deposit 10", "withdraw  5", "fee 20"]), vec![-10, 1]);
        assert_eq!(l(&[]), vec![0, 0]);
    }

    #[test]
    fn edge_cases() {
        assert_eq!(l(&["deposit 10", "withdraw 10"]), vec![0, 0]);
        assert_eq!(l(&["deposit 10", "withdraw 11"]), vec![10, 1]);
        assert_eq!(l(&["fee 3", "withdraw 1"]), vec![-3, 1]);
        assert_eq!(l(&["deposit 007"]), vec![7, 0]);
        assert_eq!(l(&["deposit 000"]), vec![0, 1]);
        assert_eq!(l(&["deposit +5"]), vec![0, 1]);
        assert_eq!(l(&["deposit"]), vec![0, 1]);
        assert_eq!(l(&["deposit "]), vec![0, 1]);
        assert_eq!(l(&[" deposit 5"]), vec![0, 1]);
        assert_eq!(l(&["deposit 5 "]), vec![0, 1]);
        assert_eq!(l(&["deposit 5 5"]), vec![0, 1]);
        assert_eq!(l(&["Deposit 5"]), vec![0, 1]);
        assert_eq!(l(&["deposit\t5"]), vec![0, 1]);
        assert_eq!(l(&["deposit 5x"]), vec![0, 1]);
        assert_eq!(l(&["steal 5"]), vec![0, 1]);
        assert_eq!(l(&["fee 0"]), vec![0, 1]);
        assert_eq!(l(&["withdraw 0"]), vec![0, 1]);
        assert_eq!(l(&["deposit 99999999999999999999999"]), vec![0, 1]);
        assert_eq!(l(&["deposit 5", "fee 2", "withdraw 3"]), vec![0, 0]);
    }

    proptest! {
        #[test]
        fn deposits_sum(xs in proptest::collection::vec(1i64..1000, 0..20)) {
            let cmds: Vec<String> = xs.iter().map(|x| format!("deposit {x}")).collect();
            prop_assert_eq!(ledger(&cmds), vec![xs.iter().sum(), 0]);
        }
    }
}

use std::collections::VecDeque;

fn parse_num(s: &str) -> Option<i64> {
    if s.is_empty() || !s.bytes().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let t = s.trim_start_matches('0');
    if t.is_empty() {
        return None;
    }
    t.parse().ok()
}

fn parse(cmd: &str) -> Option<(bool, i64, i64)> {
    let parts: Vec<&str> = cmd.split(' ').collect();
    if parts.len() != 3 {
        return None;
    }
    let is_buy = match parts[0] {
        "buy" => true,
        "sell" => false,
        _ => return None,
    };
    Some((is_buy, parse_num(parts[1])?, parse_num(parts[2])?))
}

pub fn fifo_profit(commands: &[String]) -> Vec<i64> {
    let mut lots: VecDeque<(i64, i64)> = VecDeque::new();
    let mut held: i64 = 0;
    let mut profit: i64 = 0;
    let mut rejected: i64 = 0;
    for cmd in commands {
        match parse(cmd) {
            None => rejected += 1,
            Some((true, q, p)) => {
                lots.push_back((q, p));
                held += q;
            }
            Some((false, q, p)) => {
                if q > held {
                    rejected += 1;
                    continue;
                }
                held -= q;
                let mut left = q;
                while left > 0 {
                    let Some(front) = lots.front_mut() else {
                        break;
                    };
                    let take = left.min(front.0);
                    profit += take * (p - front.1);
                    front.0 -= take;
                    left -= take;
                    if front.0 == 0 {
                        lots.pop_front();
                    }
                }
            }
        }
    }
    vec![profit, held, rejected]
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn run(cmds: &[&str]) -> Vec<i64> {
        let v: Vec<String> = cmds.iter().map(|s| s.to_string()).collect();
        fifo_profit(&v)
    }

    #[test]
    fn examples() {
        assert_eq!(run(&["buy 10 5", "buy 5 8", "sell 12 10"]), vec![54, 3, 0]);
        assert_eq!(run(&["sell 1 1"]), vec![0, 0, 1]);
        assert_eq!(run(&["buy 3 2", "sell 3 1", "buy 0 1"]), vec![-3, 0, 1]);
        assert_eq!(run(&[]), vec![0, 0, 0]);
    }

    #[test]
    fn malformed() {
        for c in [
            "buy  1 1", " buy 1 1", "buy 1 1 ", "buy 1", "buy 1 1 1", "Buy 1 1", "buy +1 1",
            "buy 1 -1", "buy 1 0", "buy 00 1", "buy 1 1.0", "buy a 1", "", "sell 1 0",
            "buy\t1 1", "hold 1 1", "buy 1 ", "buy ١ 1",
        ] {
            assert_eq!(run(&[c]), vec![0, 0, 1], "{c:?}");
        }
        assert_eq!(run(&["buy 007 0002", "sell 0003 0005"]), vec![9, 4, 0]);
        assert_eq!(run(&["buy 0000000000000000000000001 1"]), vec![0, 1, 0]);
    }

    #[test]
    fn partial_lots() {
        assert_eq!(
            run(&["buy 2 1", "buy 2 3", "sell 1 5", "sell 4 5", "sell 2 5", "sell 1 2"]),
            vec![9, 0, 1]
        );
        assert_eq!(run(&["buy 2 10", "buy 3 20", "sell 3 15", "sell 2 30"]), vec![10 - 5 + 20, 0, 0]);
        assert_eq!(run(&["buy 5 1", "sell 6 1", "sell 5 2"]), vec![5, 0, 1]);
    }

    proptest! {
        #[test]
        fn unit_model(ops in proptest::collection::vec((any::<bool>(), 1i64..5, 1i64..10), 0..20)) {
            let mut units: VecDeque<i64> = VecDeque::new();
            let (mut profit, mut rej) = (0i64, 0i64);
            let cmds: Vec<String> = ops.iter().map(|&(b, q, p)| {
                if b {
                    for _ in 0..q { units.push_back(p); }
                } else if (q as usize) > units.len() {
                    rej += 1;
                } else {
                    for _ in 0..q { profit += p - units.pop_front().unwrap(); }
                }
                format!("{} {} {}", if b { "buy" } else { "sell" }, q, p)
            }).collect();
            prop_assert_eq!(fifo_profit(&cmds), vec![profit, units.len() as i64, rej]);
        }
    }
}

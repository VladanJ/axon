use std::collections::VecDeque;

fn parse_num(s: &str) -> Option<i64> {
    if s.is_empty() || !s.bytes().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let t = s.trim_start_matches('0');
    if t.is_empty() {
        return None;
    }
    t.parse::<i64>().ok()
}

pub fn fifo_profit(commands: &[String]) -> Vec<i64> {
    let mut lots: VecDeque<(i64, i64)> = VecDeque::new();
    let mut held: i64 = 0;
    let mut profit: i64 = 0;
    let mut rejected: i64 = 0;
    for cmd in commands {
        let parts: Vec<&str> = cmd.split(' ').collect();
        let parsed = if parts.len() == 3 {
            match (parse_num(parts[1]), parse_num(parts[2])) {
                (Some(q), Some(p)) => Some((parts[0], q, p)),
                _ => None,
            }
        } else {
            None
        };
        match parsed {
            Some(("buy", q, p)) => {
                lots.push_back((q, p));
                held += q;
            }
            Some(("sell", q, p)) if q <= held => {
                let mut rem = q;
                while rem > 0 {
                    let front = lots.front_mut().unwrap();
                    let take = rem.min(front.0);
                    profit += take * (p - front.1);
                    front.0 -= take;
                    rem -= take;
                    if front.0 == 0 {
                        lots.pop_front();
                    }
                }
                held -= q;
            }
            _ => rejected += 1,
        }
    }
    vec![profit, held, rejected]
}

#[cfg(test)]
mod tests {
    use super::*;
    fn f(x: &[&str]) -> Vec<i64> {
        fifo_profit(&x.iter().map(|s| s.to_string()).collect::<Vec<_>>())
    }
    #[test]
    fn ex() {
        assert_eq!(f(&["buy 10 5", "buy 5 8", "sell 12 10"]), vec![54, 3, 0]);
        assert_eq!(f(&["sell 1 1"]), vec![0, 0, 1]);
        assert_eq!(f(&["buy 3 2", "sell 3 1", "buy 0 1"]), vec![-3, 0, 1]);
        assert_eq!(f(&[]), vec![0, 0, 0]);
        assert_eq!(f(&["buy 007 01", "buy  1 1", "Buy 1 1", "buy 1 1 ", "buy +1 1", "sell 7 1"]), vec![0, 0, 4]);
    }
}

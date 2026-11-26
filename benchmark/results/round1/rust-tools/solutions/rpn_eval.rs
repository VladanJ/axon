fn parse_num(tok: &str) -> Option<i64> {
    let digits = tok.strip_prefix('-').unwrap_or(tok);
    if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    tok.parse().ok()
}

pub fn rpn_eval(expr: &str) -> Vec<i64> {
    let mut stack: Vec<i64> = Vec::new();
    for tok in expr.split(' ').filter(|t| !t.is_empty()) {
        match tok {
            "+" | "-" | "*" | "/" => {
                let (Some(b), Some(a)) = (stack.pop(), stack.pop()) else {
                    return vec![];
                };
                let r = match tok {
                    "+" => a.checked_add(b),
                    "-" => a.checked_sub(b),
                    "*" => a.checked_mul(b),
                    _ => a.checked_div(b),
                };
                match r {
                    Some(v) => stack.push(v),
                    None => return vec![],
                }
            }
            _ => match parse_num(tok) {
                Some(v) => stack.push(v),
                None => return vec![],
            },
        }
    }
    if stack.len() == 1 {
        stack
    } else {
        vec![]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    #[test]
    fn examples() {
        let none = Vec::<i64>::new();
        assert_eq!(rpn_eval("3 4 + 2 *"), vec![14]);
        assert_eq!(rpn_eval("-7 2 /"), vec![-3]);
        assert_eq!(rpn_eval("1 +"), none);
        assert_eq!(rpn_eval("  5  "), vec![5]);
        assert_eq!(rpn_eval("10 3 -"), vec![7]);
        assert_eq!(rpn_eval("3 10 -"), vec![-7]);
        assert_eq!(rpn_eval("7 -2 /"), vec![-3]);
        assert_eq!(rpn_eval("7 2 /"), vec![3]);
        assert_eq!(rpn_eval("6 3 /"), vec![2]);
        assert_eq!(rpn_eval("2 3 *"), vec![6]);
        assert_eq!(rpn_eval("1 0 /"), none);
        assert_eq!(rpn_eval(""), none);
        assert_eq!(rpn_eval("   "), none);
        assert_eq!(rpn_eval("1 2"), none);
        assert_eq!(rpn_eval("+"), none);
        assert_eq!(rpn_eval("-"), none);
        assert_eq!(rpn_eval("+5"), none);
        assert_eq!(rpn_eval("--5"), none);
        assert_eq!(rpn_eval("5-"), none);
        assert_eq!(rpn_eval("1 2 %"), none);
        assert_eq!(rpn_eval("1\t2 +"), none);
        assert_eq!(rpn_eval("1 2 ++"), none);
        assert_eq!(rpn_eval("1 2 + +"), none);
        assert_eq!(rpn_eval("-0"), vec![0]);
        assert_eq!(rpn_eval("007"), vec![7]);
        assert_eq!(rpn_eval("5 1 2 + 4 * + 3 -"), vec![14]);
    }

    proptest! {
        #[test]
        fn binary_ops(a in -1000i64..1000, b in -1000i64..1000, sp in 1usize..4) {
            let s = " ".repeat(sp);
            prop_assert_eq!(rpn_eval(&format!("{a}{s}{b}{s}+")), vec![a + b]);
            prop_assert_eq!(rpn_eval(&format!("{a}{s}{b}{s}-")), vec![a - b]);
            prop_assert_eq!(rpn_eval(&format!("{a}{s}{b}{s}*")), vec![a * b]);
            if b != 0 {
                prop_assert_eq!(rpn_eval(&format!("{a}{s}{b}{s}/")), vec![a / b]);
            } else {
                prop_assert_eq!(rpn_eval(&format!("{a}{s}{b}{s}/")), Vec::<i64>::new());
            }
        }
    }
}

fn parse_num(t: &str) -> Option<i64> {
    let d = t.strip_prefix('-').unwrap_or(t);
    if d.is_empty() || !d.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    t.parse::<i64>().ok()
}

pub fn rpn_eval(expr: &str) -> Vec<i64> {
    let mut st: Vec<i64> = Vec::new();
    for t in expr.split(' ').filter(|t| !t.is_empty()) {
        match t {
            "+" | "-" | "*" | "/" => {
                if st.len() < 2 {
                    return vec![];
                }
                let b = st.pop().unwrap();
                let a = st.pop().unwrap();
                let r = match t {
                    "+" => a.checked_add(b),
                    "-" => a.checked_sub(b),
                    "*" => a.checked_mul(b),
                    _ => {
                        if b == 0 {
                            None
                        } else {
                            a.checked_div(b)
                        }
                    }
                };
                match r {
                    Some(r) => st.push(r),
                    None => return vec![],
                }
            }
            _ => match parse_num(t) {
                Some(x) => st.push(x),
                None => return vec![],
            },
        }
    }
    if st.len() == 1 {
        st
    } else {
        vec![]
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn ex() {
        assert_eq!(rpn_eval("3 4 + 2 *"), vec![14]);
        assert_eq!(rpn_eval("-7 2 /"), vec![-3]);
        assert_eq!(rpn_eval("1 +"), Vec::<i64>::new());
        assert_eq!(rpn_eval("  5  "), vec![5]);
        assert_eq!(rpn_eval("5 3 -"), vec![2]);
        assert_eq!(rpn_eval(""), Vec::<i64>::new());
        assert_eq!(rpn_eval("1 2"), Vec::<i64>::new());
        assert_eq!(rpn_eval("1 0 /"), Vec::<i64>::new());
        assert_eq!(rpn_eval("+5"), Vec::<i64>::new());
        assert_eq!(rpn_eval("1\t2 +"), Vec::<i64>::new());
        assert_eq!(rpn_eval("-0"), vec![0]);
    }
}

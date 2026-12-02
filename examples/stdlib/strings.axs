// The string library from stdlib.axs (v0.65 split, ToDo P1-3).
module strings


pub fn starts_with(s: Str, pre: Str) -> Bool { s.len() >= pre.len() && s.slice(0, pre.len()) == pre }

pub fn ends_with(s: Str, suf: Str) -> Bool { s.len() >= suf.len() && s.slice(s.len() - suf.len(), s.len()) == suf }

pub fn contains(s: Str, sub: Str) -> Bool {
    if sub.len() > s.len() { false }
    else if s.slice(0, sub.len()) == sub { true }
    else if s.len() == 0 { false }
    else { contains(s.slice(1, s.len()), sub) }
}

pub fn count_sub(s: Str, sub: Str) -> Int
requires sub.len() > 0
ensures result >= 0
{
    if sub.len() > s.len() { 0 }
    else if s.slice(0, sub.len()) == sub { 1 + count_sub(s.slice(sub.len(), s.len()), sub) }
    else if s.len() == 0 { 0 }
    else { count_sub(s.slice(1, s.len()), sub) }
}

pub fn replace(s: Str, old: Str, new: Str) -> Str {
    if old.len() == 0 || s.len() < old.len() { s }
    else if s.slice(0, old.len()) == old { new + replace(s.slice(old.len(), s.len()), old, new) }
    else { s[0] + replace(s.slice(1, s.len()), old, new) }
}

pub fn split_on(s: Str, sep: Str) -> List<Str> { split_acc(s, sep, [], "") }

pub fn split_acc(s: Str, sep: Str, acc: List<Str>, cur: Str) -> List<Str> {
    if sep.len() == 0 { [s] }
    else if s.len() == 0 { push(acc, cur) }
    else if s.len() >= sep.len() && s.slice(0, sep.len()) == sep { split_acc(s.slice(sep.len(), s.len()), sep, push(acc, cur), "") }
    else { split_acc(s.slice(1, s.len()), sep, acc, cur + s[0]) }
}

pub fn join(xs: List<Str>, sep: Str) -> Str {
    if xs.len() == 0 { "" } else if xs.len() == 1 { xs[0] } else { xs[0] + sep + join(xs.slice(1, xs.len()), sep) }
}

pub fn reverse_str(s: Str) -> Str { if s.len() == 0 { "" } else { reverse_str(s.slice(1, s.len())) + s[0] } }

pub fn is_palindrome(s: Str) -> Bool { s == reverse_str(s) }

// expect: E_TYPE  (T declares Show only; max needs Ord)
module cb09
fn bad<T: Show>(xs: List<T>) -> T
requires xs.len() > 0
{ if xs[0] > xs[0] { xs[0] } else { xs[0] } }

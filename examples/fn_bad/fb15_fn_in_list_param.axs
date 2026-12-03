// expect: E_TYPE  (a list of functions in a signature)
module fb15
fn bad(fs: List<Fn(Int) -> Int>) -> Int { fs.len() }

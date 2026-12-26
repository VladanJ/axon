// v0.103: locals and parameters that have the name of a function.
// A local that is a function is what `f(x)` calls. Any other local does not hide the function.
module local_names

pub fn size(n: Int) -> Int
    requires 0 <= n && n < 1000
    ensures result == n + 1
{ n + 1 }

type Box { size: Int }

/// Calls its parameter, not the function above.
pub fn through(size: Fn(Int) -> Int, x: Int) -> Int { size(x) }

/// The same function with another name for its parameter: the same hash.
pub fn through_f(f: Fn(Int) -> Int, x: Int) -> Int { f(x) }

/// Another function that looks the same: it calls `size`.
pub fn direct(f: Fn(Int) -> Int, x: Int) -> Int
    requires 0 <= x && x < 1000
{ size(x) }

/// The parameter is a number, so this calls the function.
pub fn number(size: Int) -> Int
    requires 0 <= size && size < 1000
{ size(size) + size }

pub fn local(n: Int) -> Int
    requires 0 <= n && n < 1000
{ let size = 3; size(n) + size }

pub fn from_call(n: Int) -> Int
    requires 0 <= n && n < 900
{ let size = size(n); size(size) }

pub fn local_function(n: Int) -> Int
    requires 0 <= n && n < 1000
{ let size = |k: Int| k * 10; size(n) }

pub fn in_pattern(o: Option<Int>) -> Int
    requires match o { Some(k) => 0 <= k && k < 1000, None => true }
{ match o { Some(size) => size(size) - size, None => 0 } }

pub fn in_loop(xs: List<Int>) -> Int
    requires xs.len() < 1000
{
    var size = 0;
    for x in xs { size = size(xs.len()); }
    size
}

/// The name of a field is no call.
pub fn field_name(b: Box) -> Int { b.size }

/// A local may also have the name of a builtin.
pub fn builtin(xs: List<Int>) -> Int
    requires xs.len() < 1000
{ let len = 100; xs.len() + len }

test through_calls_its_parameter: through(|n| n * 10, 2) == 20
test direct_calls_the_function: direct(|n| n * 10, 2) == 3
test a_number_hides_nothing: number(4) == 9
test a_local_number: local(4) == 8
test from_a_call: from_call(4) == 6
test a_local_function: local_function(4) == 40
test in_a_pattern: in_pattern(Some(4)) == 1
test in_a_loop: in_loop([7, 7, 7]) == 4
test a_field: field_name(Box(size: 5)) == 5
test a_builtin: builtin([1, 2]) == 102

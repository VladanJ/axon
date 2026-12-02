// Expected error: E_TYPE — the record field is a Str, not an Int.
module gb15

type Box<T> { value: T }

fn unbox_int(b: Box<Int>) -> Int { b.value }

test t: unbox_int(Box(value: "hi")) == 0

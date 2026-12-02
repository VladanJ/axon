// A helper library for the negative suite: `secret` is not pub.
module lib

pub fn add1(x: Int) -> Int { x + 1 }

fn secret(x: Int) -> Int { x * 2 }

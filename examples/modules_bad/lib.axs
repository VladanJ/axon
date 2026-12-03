// A helper library for the negative suite: `secret` is not pub.
module lib

pub fn add1(x: Int) -> Int { x + 1 }

fn secret(x: Int) -> Int { x * 2 }

type Shape = Circle(r: Int) | Square(s: Int)

pub fn area(s: Shape) -> Int { match s { Circle(r) => r * r, Square(s_) => s_ * s_ } }

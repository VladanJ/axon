// stb_ds's string hash (stbds_hash_string), rewritten in Axon with 64-bit wraparound.
// Bit-for-bit identical to the C: FNV-rotate accumulation + Thomas Wang's 64-to-32-bit mix.
module stbds_hash

fn mask(x: Int) -> Int { x & 18446744073709551615 }

fn rotl(x: Int, n: Int) -> Int { mask(shl(x, n) + shr(x, (64 - n))) }
fn rotr(x: Int, n: Int) -> Int { mask(shr(x, n) + shl(x, (64 - n))) }

fn hash_loop(s: Str, i: Int, h: Int) -> Int {
    if i >= s.len() { h }
    else { hash_loop(s, i + 1, mask(rotl(h, 9) + s[i].code())) }
}

fn hash_string(s: Str, seed: Int) -> Int {
    let h = hash_loop(s, 0, mask(seed))
    let a = mask(h ^ seed)
    let b = mask(mask(~a) + shl(a, 18))
    let c = mask(b ^ rotr(b, 31))
    let d = mask(c * 21)
    let e = mask(d ^ rotr(d, 11))
    let f = mask(e + shl(e, 6))
    let g = mask(f ^ rotr(f, 22))
    mask(g + seed)
}

test hash_empty: hash_string("", 826366246) == 826366246
test hash_a: hash_string("a", 826366246) == 8184820472915324296
test hash_hello: hash_string("hello", 826366246) == 1407367859680537314
test hash_empty_seed0: hash_string("", 0) == 0

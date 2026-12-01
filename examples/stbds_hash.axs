// stb_ds's string hash (stbds_hash_string), rewritten in Axon with U64 (wrapping, like C's size_t).
// Bit-for-bit identical to the C: FNV-rotate accumulation + Thomas Wang's 64-to-32-bit mix.
module stbds_hash

fn rotl(x: U64, n: Int) -> U64
requires n > 0 && n < 64
{ shl(x, n) + shr(x, 64 - n) }

fn rotr(x: U64, n: Int) -> U64
requires n > 0 && n < 64
{ shr(x, n) + shl(x, 64 - n) }

fn hash_loop(s: Str, i: Int, h: U64) -> U64 {
    if i >= s.len() { h }
    else { hash_loop(s, i + 1, rotl(h, 9) + to_u64(s[i].code())) }
}

fn hash_string(s: Str, seed: U64) -> U64 {
    let h = hash_loop(s, 0, seed)
    let a = h ^ seed
    let b = ~a + shl(a, 18)
    let c = b ^ rotr(b, 31)
    let d = c * 21u64
    let e = d ^ rotr(d, 11)
    let f = e + shl(e, 6)
    let g = f ^ rotr(f, 22)
    g + seed
}

test hash_empty: hash_string("", 826366246u64) == 826366246u64
test hash_a: hash_string("a", 826366246u64) == 8184820472915324296u64
test hash_hello: hash_string("hello", 826366246u64) == 1407367859680537314u64
test hash_empty_seed0: hash_string("", 0u64) == 0u64

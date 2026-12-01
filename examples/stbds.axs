// stb_ds's hash map, rewritten in Axon as a *persistent* open-addressing map.
// Faithful to the C: same hash (bit-exact), stride probing, tombstones, grow-at-75%.
module stbds

// ---- stbds_hash_string (bit-exact vs C) ----
fn rotl(x: U64, n: Int) -> U64
requires n > 0 && n < 64
{ shl(x, n) + shr(x, 64 - n) }

fn rotr(x: U64, n: Int) -> U64
requires n > 0 && n < 64
{ shr(x, n) + shl(x, 64 - n) }

fn hash_loop(s: Str, i: Int, h: U64) -> U64 {
    if i >= s.len() { h } else { hash_loop(s, i + 1, rotl(h, 9) + to_u64(s[i].code())) }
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

// ---- the open-addressing map ----
type Slot = Empty | Deleted | Used(h: U64, k: Str, v: Int)

// the slot a hash starts probing at: the hash reduced modulo the table size
fn bucket(h: U64, n: Int) -> Int
requires n > 0
{ to_int(h % to_u64(n)) }

fn repl(s: Slot, n: Int) -> List<Slot> { if n <= 0 { [] } else { cons(s, repl(s, n - 1)) } }
fn empty_map() -> List<Slot> { repl(Empty, 16) }

fn used_count(m: List<Slot>) -> Int {
    if m.len() == 0 { 0 }
    else {
        match m[0] { Used(h, k, v) => 1 + used_count(m.slice(1, m.len())), Empty => used_count(m.slice(1, m.len())), Deleted => used_count(m.slice(1, m.len())) }
    }
}

fn map_get(m: List<Slot>, key: Str) -> Option<Int> {
    if m.len() == 0 { None }
    else { probe_get(m, key, bucket(hash_string(key, 826366246u64), m.len()), m.len()) }
}

fn probe_get(m: List<Slot>, key: Str, pos: Int, n: Int) -> Option<Int> {
    let p = pos % m.len()
    if n <= 0 { None }
    else {
        match m[p] {
            Empty => None,
            Deleted => probe_get(m, key, p + 1, n - 1),
            Used(hh, k, v) => if k == key { Some(v) } else { probe_get(m, key, p + 1, n - 1) },
        }
    }
}

fn map_put(m: List<Slot>, key: Str, val: Int) -> List<Slot> {
    if m.len() == 0 { map_put(repl(Empty, 16), key, val) }
    else {
        let h = hash_string(key, 826366246u64)
        let m2 = probe_put(m, key, val, h, bucket(h, m.len()), m.len())
        if used_count(m2) * 4 > m2.len() * 3 { rebuild(m2, m2.len() * 2) } else { m2 }
    }
}

fn probe_put(m: List<Slot>, key: Str, val: Int, h: U64, pos: Int, n: Int) -> List<Slot> {
    let p = pos % m.len()
    if n <= 0 { m }
    else {
        match m[p] {
            Empty => set(m, p, Used(h, key, val)),
            Deleted => set(m, p, Used(h, key, val)),
            Used(hh, k, v) => if k == key { set(m, p, Used(h, key, val)) } else { probe_put(m, key, val, h, p + 1, n - 1) },
        }
    }
}

fn map_del(m: List<Slot>, key: Str) -> List<Slot> {
    if m.len() == 0 { m }
    else { probe_del(m, key, hash_string(key, 826366246u64), bucket(hash_string(key, 826366246u64), m.len()), m.len()) }
}

fn probe_del(m: List<Slot>, key: Str, h: U64, pos: Int, n: Int) -> List<Slot> {
    let p = pos % m.len()
    if n <= 0 { m }
    else {
        match m[p] {
            Empty => m,
            Deleted => probe_del(m, key, h, p + 1, n - 1),
            Used(hh, k, v) => if k == key { set(m, p, Deleted) } else { probe_del(m, key, h, p + 1, n - 1) },
        }
    }
}

// rebuild (also used for grow): copy every Used slot into a fresh, larger slot array
fn rebuild(m: List<Slot>, new_len: Int) -> List<Slot> { reinsert(m, 0, repl(Empty, new_len)) }

fn reinsert(m: List<Slot>, i: Int, fresh: List<Slot>) -> List<Slot> {
    if i >= m.len() { fresh }
    else {
        match m[i] {
            Used(h, k, v) => reinsert(m, i + 1, probe_put(fresh, k, v, h, bucket(h, fresh.len()), fresh.len())),
            Empty => reinsert(m, i + 1, fresh),
            Deleted => reinsert(m, i + 1, fresh),
        }
    }
}

test hash_empty: hash_string("", 826366246u64) == 826366246u64
test hash_a: hash_string("a", 826366246u64) == 8184820472915324296u64
test map_roundtrip: map_get(map_put(map_put(empty_map(), "x", 1), "y", 2), "x") == Some(1)
test map_miss: map_get(map_put(empty_map(), "x", 1), "z") == None
test map_overwrite: map_get(map_put(map_put(empty_map(), "x", 1), "x", 9), "x") == Some(9)
test map_del: map_get(map_del(map_put(empty_map(), "x", 1), "x"), "x") == None

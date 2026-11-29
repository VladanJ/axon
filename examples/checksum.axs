// Real checksums, rewritten in Axon. CRC-32 and Adler-32 from zlib; FNV-1a from the FNV reference.
// Verified against Python's zlib.crc32 / zlib.adler32 and the published FNV test vectors.
module checksum

fn codes(s: Str) -> List<Int> {
    if s.len() == 0 { [] } else { cons(s[0].code(), codes(s.slice(1, s.len()))) }
}

// ---- CRC-32 (reflected, polynomial 0xEDB88320, init/final ~0) ----
fn crc32(bytes: List<Int>) -> Int { crc32_acc(bytes, 0, 0xffffffff) }

fn crc32_acc(bytes: List<Int>, i: Int, crc: Int) -> Int {
    if i >= bytes.len() { (~crc) & 0xffffffff }
    else { crc32_acc(bytes, i + 1, crc8((crc ^ bytes[i]) & 0xffffffff)) }
}

fn crc8(crc: Int) -> Int { crc8_loop(crc, 0) }

fn crc8_loop(crc: Int, k: Int) -> Int {
    if k >= 8 { crc }
    else { crc8_loop((shr(crc, 1) ^ (0xedb88320 & (0 - (crc & 1)))) & 0xffffffff, k + 1) }
}

// ---- Adler-32 (mod 65521, largest prime < 2^16) ----
fn adler32(bytes: List<Int>) -> Int { adler_acc(bytes, 0, 1, 0) }

fn adler_acc(bytes: List<Int>, i: Int, s1: Int, s2: Int) -> Int {
    if i >= bytes.len() { shl(s2, 16) | s1 }
    else {
        let n1 = (s1 + bytes[i]) % 65521
        adler_acc(bytes, i + 1, n1, (s2 + n1) % 65521)
    }
}

// ---- FNV-1a 64-bit ----
fn fnv1a(bytes: List<Int>) -> Int { fnv_acc(bytes, 0, 0xcbf29ce484222325) }

fn fnv_acc(bytes: List<Int>, i: Int, h: Int) -> Int {
    if i >= bytes.len() { h }
    else { fnv_acc(bytes, i + 1, ((h ^ bytes[i]) & 0xffffffffffffffff) * 0x100000001b3 & 0xffffffffffffffff) }
}

test crc32_empty: crc32([]) == 0
test crc32_hello: crc32(codes("hello")) == 907060870
test crc32_world: crc32(codes("The quick brown fox jumps over the lazy dog")) == 1095738169
test adler32_empty: adler32([]) == 1
test adler32_hello: adler32(codes("hello")) == 103547413
test fnv1a_empty: fnv1a([]) == 0xcbf29ce484222325
test fnv1a_hello: fnv1a(codes("hello")) == 0xa430d84680aabd0b
